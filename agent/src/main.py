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
    from modules.poller import poll_server
    from api_client import update_drives
except ImportError as e:
    logging.critical(f"Erreur d'importation : {e}. L'installation semble corrompue.")
    sys.exit(1)

AGENT_ID = os.environ.get("AGENT_ID", "Unknown-Agent")


async def main_loop():
    logging.info(f"🚀 Agent O-GMIT démarré. ID: {AGENT_ID}")
    logging.info(f"📡 Cerveau (API) : {os.environ.get('API_BASE_URL')}")

    while True:
        try:
            # 1. Scan du matériel (Disques)
            drives = get_available_drives()

            # 2. Envoi de l'état au serveur
            if update_drives(drives):
                pass  # Succès silencieux
            else:
                logging.warning("Impossible de contacter le serveur (Heartbeat échoué).")

            # 3. Polling des tâches (Commandes du serveur)
            await poll_server(AGENT_ID, drives)

        except Exception as e:
            logging.error(f"Crash dans la boucle principale : {e}", exc_info=True)

        # Rythme cardiaque (2 secondes)
        await asyncio.sleep(2)


if __name__ == "__main__":
    try:
        # Lancement de la boucle asynchrone
        asyncio.run(main_loop())
    except KeyboardInterrupt:
        logging.warning("Arrêt manuel de l'agent (Ctrl+C).")
        sys.exit(0)