import asyncio
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from dotenv import load_dotenv

# AGT-M01: Ajouter le repertoire src au path pour les imports
# Permet de lancer l'agent depuis n'importe quel repertoire
_src_dir = os.path.dirname(os.path.abspath(__file__))
if _src_dir not in sys.path:
    sys.path.insert(0, _src_dir)

# Chargement des variables d'environnement (.env généré par le Wizard)
load_dotenv()

# --- CONFIGURATION DU LOGGING (BOÎTE NOIRE) ---
# On récupère le niveau de log (INFO par défaut)
log_level_str = os.environ.get("LOG_LEVEL", "INFO").upper()
log_level = getattr(logging, log_level_str, logging.INFO)

# Création du logger racine
root_logger = logging.getLogger()
root_logger.setLevel(log_level)

# Format des logs : Date - Module - Niveau - Message
formatter = logging.Formatter('%(asctime)s - [%(name)s] - %(levelname)s - %(message)s')

# 1. Handler Console (Ce que l'utilisateur voit)
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(formatter)
root_logger.addHandler(console_handler)

# 2. Handler Fichier (La Boîte Noire) - Uniquement si activé
if os.environ.get("LOG_TO_FILE") == "TRUE":
    try:
        # Rotation : 5 Mo max par fichier, garde 3 archives (agent.log, agent.log.1, ...)
        file_handler = RotatingFileHandler(
            "agent.log",
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding='utf-8'
        )
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
        # On loggue le démarrage pour marquer le début du fichier
        root_logger.info("📝 Logging fichier ACTIVÉ (Mode Boîte Noire).")
    except Exception as e:
        root_logger.error(f"Impossible de créer le fichier de log : {e}")

# --- DÉMARRAGE DE L'AGENT ---
# On importe les modules après la config des logs pour qu'ils en héritent
try:
    from modules.scanner import get_available_drives
    from modules.poller import poll_server, stop_workers_for_mountpoint
    from modules.card_scanner import (
        CardScanner,
        CardScanStatus,
        init_card_scanner,
        get_card_scanner
    )
    from api_client import (
        update_drives,
        notify_card_available,
        update_failed_job_to_resume_available,
        update_corrupted_job_to_repair_available,  # v10.18.2
        notify_card_removed,
        get_project_name_from_server,
        notify_agent_disconnect
    )
except ImportError as e:
    logging.critical(f"Erreur d'importation : {e}. L'installation semble corrompue.")
    sys.exit(1)

AGENT_ID = os.environ.get("AGENT_ID", "Unknown-Agent")

# v10.17.6: Le project_name sera récupéré depuis le serveur au démarrage
# La variable d'environnement PROJECT_NAME n'est plus utilisée
DEFAULT_PROJECT_NAME = None  # Sera initialisé dans main_loop()

# v10.18: Intervalle de polling configurable (défaut: 2 secondes)
POLLING_INTERVAL = float(os.environ.get("POLLING_INTERVAL", "2"))


async def handle_card_scan_result(scan_result):
    """
    v10.15.4: Gère le résultat d'un scan automatique de carte.

    Cette fonction est appelée automatiquement quand une nouvelle carte est détectée.
    Elle notifie le serveur et met à jour les jobs FAILED si nécessaire.
    """
    status = scan_result.status
    mountpoint = scan_result.mountpoint

    logging.info(f"📋 Carte scannée: {mountpoint} -> {status.value}")

    # Convertir en dict pour l'API
    result_dict = scan_result.to_dict()

    # Cas 1a: Carte correspond à un job FAILED → Mettre à jour le job
    if status == CardScanStatus.RESUME_AVAILABLE and scan_result.failed_job_id:
        logging.info(f"🔄 Reprise détectée! Job FAILED: {scan_result.failed_job_id}")

        # Mettre à jour le job FAILED → RESUME_AVAILABLE
        success = await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: update_failed_job_to_resume_available(
                scan_result.failed_job_id,
                mountpoint
            )
        )

        if success:
            logging.info(f"✅ Job {scan_result.failed_job_id} mis à jour: RESUME_AVAILABLE")
        else:
            logging.warning(f"⚠️ Impossible de mettre à jour le job {scan_result.failed_job_id}")

    # Cas 1b: v10.18.2: Carte correspond à un job CORRUPTED → REPAIR_AVAILABLE
    elif status == CardScanStatus.REPAIR_AVAILABLE and scan_result.failed_job_id:
        logging.info(f"🔧 Réparation détectée! Job CORRUPTED: {scan_result.failed_job_id}")

        # Mettre à jour le job CORRUPTED → REPAIR_AVAILABLE
        success = await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: update_corrupted_job_to_repair_available(
                scan_result.failed_job_id,
                mountpoint
            )
        )

        if success:
            logging.info(f"✅ Job {scan_result.failed_job_id} mis à jour: REPAIR_AVAILABLE")
        else:
            logging.warning(f"⚠️ Impossible de mettre à jour le job {scan_result.failed_job_id}")

    # Cas 2: Notifier le serveur de la carte disponible (pour tous les cas)
    await asyncio.get_running_loop().run_in_executor(
        None,
        lambda: notify_card_available(result_dict)
    )


async def main_loop():
    global DEFAULT_PROJECT_NAME

    logging.info(f"🚀 Agent O-GMIT démarré. ID: {AGENT_ID}")
    logging.info(f"📡 Cerveau (API) : {os.environ.get('API_BASE_URL')}")

    # v10.17.6: Récupérer le project_name depuis le serveur
    # Cela garantit que l'agent utilise le même project_name que le serveur
    # pour une identification correcte des cartes (DELTA, DUPLICATE, etc.)
    DEFAULT_PROJECT_NAME = get_project_name_from_server(fallback="Unknown")
    logging.info(f"📋 Projet actif: {DEFAULT_PROJECT_NAME}")

    # v10.15.4: Initialiser le scanner de cartes avec callback
    card_scanner = init_card_scanner(
        api_notify_func=handle_card_scan_result,
        project_name=DEFAULT_PROJECT_NAME
    )

    # Garder trace des cartes précédemment vues pour détecter les retraits
    previous_mountpoints = set()

    # v10.17.7: Compteur pour réessayer de récupérer le project_name
    project_name_retry_counter = 0

    while True:
        try:
            # 1. Scan du matériel (Disques)
            drives = get_available_drives()
            current_mountpoints = {d["mountpoint"] for d in drives}

            # 2. Envoi de l'état au serveur (Heartbeat)
            if update_drives(drives):
                # v10.17.7: Si le project_name est "Unknown", réessayer de le récupérer
                # On réessaie toutes les 30 secondes (15 cycles de 2s)
                if DEFAULT_PROJECT_NAME == "Unknown":
                    project_name_retry_counter += 1
                    if project_name_retry_counter >= 15:  # ~30 secondes
                        project_name_retry_counter = 0
                        new_project_name = get_project_name_from_server(fallback="Unknown")
                        if new_project_name != "Unknown":
                            DEFAULT_PROJECT_NAME = new_project_name
                            card_scanner.set_project_name(new_project_name)
                            logging.info(f"✅ Projet récupéré du serveur: {DEFAULT_PROJECT_NAME}")
            else:
                logging.warning("Impossible de contacter le serveur (Heartbeat échoué).")

            # 3. v10.15.4: Détecter les cartes retirées
            # v10.17.2: Arrêter immédiatement les workers concernés
            removed_cards = previous_mountpoints - current_mountpoints
            for mp in removed_cards:
                logging.info(f"📤 Carte retirée: {mp}")

                # v10.17.2: Arrêter les workers immédiatement (avant de notifier le serveur)
                # Cela évite que le worker continue à envoyer des updates pendant ~30s
                await stop_workers_for_mountpoint(mp)

                await asyncio.get_running_loop().run_in_executor(
                    None,
                    lambda mp=mp: notify_card_removed(mp)
                )

            previous_mountpoints = current_mountpoints

            # 4. v10.15.4: Scanner les nouvelles cartes automatiquement
            # Le scanner gère lui-même le cache des cartes déjà scannées
            new_scans = await card_scanner.check_new_cards(drives)
            if new_scans:
                for scan in new_scans:
                    logging.debug(f"Nouveau scan: {scan.mountpoint} -> {scan.status.value}")

            # 5. Polling des tâches (Commandes du serveur)
            await poll_server(AGENT_ID, drives)

        except Exception as e:
            logging.error(f"Crash dans la boucle principale : {e}", exc_info=True)

        # v10.18: Rythme cardiaque configurable via POLLING_INTERVAL (défaut: 2s)
        await asyncio.sleep(POLLING_INTERVAL)


def shutdown_handler():
    """
    v10.18: Gère l'arrêt propre de l'agent.

    Notifie le serveur que l'agent se déconnecte pour que:
    - Les jobs RESUME_AVAILABLE soient remis en FAILED
    - Les heartbeats/drives soient nettoyés
    - Le cache des cartes disponibles soit nettoyé
    """
    logging.info("🔌 Notification de déconnexion au serveur...")
    try:
        success = notify_agent_disconnect()
        if success:
            logging.info("✅ Serveur notifié de la déconnexion")
        else:
            logging.warning("⚠️ Impossible de notifier le serveur de la déconnexion")
    except Exception as e:
        logging.warning(f"⚠️ Erreur lors de la notification de déconnexion: {e}")


if __name__ == "__main__":
    try:
        # Lancement de la boucle asynchrone
        asyncio.run(main_loop())
    except KeyboardInterrupt:
        logging.warning("Arrêt manuel de l'agent (Ctrl+C).")
        # v10.18: Notifier le serveur avant de quitter
        shutdown_handler()
        sys.exit(0)