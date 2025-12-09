import os
import time
import requests
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

API_URL = os.environ.get("API_BASE_URL", "http://localhost:9001")
AGENT_ID = os.environ.get("AGENT_ID", "unknown_agent")
API_TOKEN = os.environ.get("API_TOKEN", "")
TIMEOUT = float(os.environ.get("API_TIMEOUT", "10"))

# v12.4: CORRECTION A-03 - Circuit breaker pour éviter spam requêtes si serveur down
_consecutive_failures = 0
_circuit_open_until = 0.0
_CIRCUIT_THRESHOLD = 5  # Ouvrir après 5 échecs consécutifs
_CIRCUIT_COOLDOWN = 30  # Pause 30 secondes


def _post(endpoint: str, payload: dict) -> Optional[dict]:
    """
    Envoi POST avec authentification via header X-API-Token
    """
    url = f"{API_URL}{endpoint}"
    headers = {}

    # Ajouter le token si configuré (v9.0 Beta Auth)
    if API_TOKEN:
        headers["X-API-Token"] = API_TOKEN

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=TIMEOUT + 5)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 401:
            logger.error(f"❌ ERREUR AUTHENTIFICATION: Token API invalide ou manquant!")
            logger.error(f"   Vérifiez la variable API_TOKEN dans le fichier .env")
        else:
            logger.debug(f"Erreur API ({url}) : {e}")
        return None
    except Exception as e:
        logger.debug(f"Erreur API ({url}) : {e}")
        return None


def update_drives(drives_list: List[Dict[str, Any]]):
    endpoint = "/api/agent/drives"
    payload = {"agent_id": AGENT_ID, "drives": drives_list}
    return _post(endpoint, payload) is not None


def claim_job(job_id: str) -> Optional[dict]:
    endpoint = f"/api/jobs/claim/{job_id}"
    response = _post(endpoint, {})
    if response and response.get("status") == "success":
        return response.get("job")
    return None


def update_job_status(job_id: str, status: str, error: Optional[str] = None, **kwargs):
    endpoint = f"/api/jobs/update/{job_id}"
    payload = {
        "status": status,
        "error_message": error
    }
    payload.update(kwargs)
    return _post(endpoint, payload) is not None


def get_state_from_api() -> Optional[dict]:
    """
    Récupère l'état global depuis l'API (endpoint public)
    Note: /api/state est public donc pas besoin de token,
    mais on l'envoie quand même pour cohérence (serveur l'ignore)

    v12.4: CORRECTION A-03 - Circuit breaker pour éviter spam si serveur down
    Après 5 échecs consécutifs, pause de 30 secondes avant de réessayer.
    """
    global _consecutive_failures, _circuit_open_until

    # Circuit ouvert = skip requête
    if time.time() < _circuit_open_until:
        logger.debug("Circuit breaker actif, skip poll")
        return None

    try:
        headers = {}
        if API_TOKEN:
            headers["X-API-Token"] = API_TOKEN

        # AGT-M03: Timeout explicite pour poll_server (evite blocage infini)
        response = requests.get(f"{API_URL}/api/state", headers=headers, timeout=TIMEOUT)
        if response.status_code == 200:
            # Succès = reset compteur et log si récupération après échecs
            if _consecutive_failures > 0:
                logger.info(f"✅ Connexion API rétablie après {_consecutive_failures} échecs")
            _consecutive_failures = 0
            return response.json()

    except requests.exceptions.Timeout:
        _consecutive_failures += 1
        logger.debug(f"AGT-M03: Timeout poll serveur ({_consecutive_failures}/{_CIRCUIT_THRESHOLD})")
    except requests.exceptions.ConnectionError:
        _consecutive_failures += 1
        logger.debug(f"AGT-M03: Serveur inaccessible ({_consecutive_failures}/{_CIRCUIT_THRESHOLD})")
    except Exception as e:
        _consecutive_failures += 1
        logger.debug(f"AGT-M03: Erreur poll serveur: {e} ({_consecutive_failures}/{_CIRCUIT_THRESHOLD})")

    # Ouvrir circuit si trop d'échecs
    if _consecutive_failures >= _CIRCUIT_THRESHOLD:
        _circuit_open_until = time.time() + _CIRCUIT_COOLDOWN
        logger.warning(f"⚠️ Circuit breaker activé: pause {_CIRCUIT_COOLDOWN}s après {_consecutive_failures} échecs consécutifs")

    return None


def send_verification_request(job_id: str, manifest_data: dict) -> bool:
    endpoint = f"/api/jobs/verify/{job_id}"
    logger.info(f"Envoi du manifeste de vérification pour le job {job_id}...")

    result = _post(endpoint, manifest_data)

    if result and result.get("status") in ["verification_started", "started"]:
        logger.info(f"Serveur a accepté la vérification : {result.get('message', 'OK')}")
        return True
    else:
        logger.error(f"Echec envoi manifeste : {result}")
        return False


def send_reverify_request(job_id: str, manifest_data: dict) -> bool:
    """
    v10.18.2: Envoie le manifest pour re-vérification d'un job CORRUPTED.

    Le serveur comparera ce manifest avec les fichiers sur le NAS:
    - Si tout OK → VERIFIED_OK (faux négatif corrigé)
    - Si erreurs → REPAIR_NEEDED avec liste des fichiers à recopier
    """
    endpoint = f"/api/jobs/reverify/{job_id}"
    logger.info(f"🔄 Envoi du manifeste pour REVERIFY job {job_id}...")

    result = _post(endpoint, manifest_data)

    if result and result.get("status") in ["reverify_started", "started"]:
        logger.info(f"Serveur a accepté la re-vérification : {result.get('message', 'OK')}")
        return True
    else:
        logger.error(f"Echec envoi manifest REVERIFY : {result}")
        return False


# --- MODIFICATION v8.5.2 : Ajout de job_id ---
def check_duplicate_request(job_id: str, mountpoint: str, signature: str) -> dict:
    endpoint = "/api/jobs/check"
    payload = {
        "agent_id": AGENT_ID,
        "drive_mountpoint": mountpoint,
        "signature": signature,
        "job_id": job_id  # On passe l'ID pour que le serveur s'ignore lui-même
    }

    result = _post(endpoint, payload)

    if not result:
        return {"status": "NEW"}

    return result


# --- v10.15 : Nouvel endpoint d'identification de carte ---
def identify_card_request(files: List[Dict], project_name: str, signature: str = None) -> dict:
    """
    Identifie une carte via le nouvel endpoint v10.15.

    Args:
        files: Liste des fichiers avec {path, size, quick_hash/xxhash64}
        project_name: Nom du projet
        signature: Signature de la carte (v10.15.2 - pour détecter les jobs FAILED)

    Returns:
        {
            "status": "NEW" | "EXACT_MATCH" | "PARTIAL_MATCH" | "RESUMABLE",
            "new_files": [...] si PARTIAL_MATCH,
            "new_files_count": N,
            "existing_files_count": N,
            "user_message": "...",
            "prompt_required": bool,
            "previous_card": {...} si RESUMABLE
        }
    """
    endpoint = "/api/cards/identify"
    payload = {
        "files": files,
        "project_name": project_name,
        "source": "agent"
    }
    # v10.15.2: Ajouter la signature pour détecter les jobs FAILED existants
    if signature:
        payload["signature"] = signature

    result = _post(endpoint, payload)

    if not result:
        # En cas d'erreur, considérer comme nouvelle carte (sécurité)
        logger.warning("Identification carte échouée - traitement comme nouvelle carte")
        return {"status": "NEW", "new_files": files, "new_files_count": len(files)}

    return result


def register_card_request(
    card_id: str,
    files: List[Dict],
    project_name: str,
    cadreur: str,
    camera: str,
    shoot_date: str
) -> bool:
    """
    Enregistre une carte après transfert réussi (v10.15).

    Returns:
        True si succès
    """
    endpoint = "/api/cards/register-v2"
    payload = {
        "card_id": card_id,
        "files": files,
        "project_name": project_name,
        "cadreur": cadreur,
        "camera": camera,
        "shoot_date": shoot_date,
        "source": "agent"
    }

    result = _post(endpoint, payload)

    if result and result.get("status") == "success":
        logger.info(f"✅ Carte enregistrée: {result.get('files_indexed', 0)} fichiers indexés")
        return True
    else:
        logger.error(f"Erreur enregistrement carte: {result}")
        return False


# --- v10.15.4 : Endpoints pour scan automatique des cartes ---

def notify_card_available(scan_result: dict) -> dict:
    """
    v10.15.4: Notifie le serveur qu'une carte scannée est disponible.

    Appelé automatiquement après le scan d'une nouvelle carte.
    Le serveur stocke cette information pour que le Dashboard puisse
    afficher les cartes disponibles et leurs statuts.

    Args:
        scan_result: Résultat du scan {
            "mountpoint": str,
            "status": "AVAILABLE" | "RESUME_AVAILABLE" | "DELTA_AVAILABLE" | "DUPLICATE",
            "signature": str,
            "total_files": int,
            "total_size": int,
            "failed_job_id": str (si RESUME_AVAILABLE),
            "failed_job_path": str (si RESUME_AVAILABLE),
            "new_files_count": int (si DELTA_AVAILABLE),
            ...
        }

    Returns:
        Réponse de l'API ou {"status": "error"} si échec
    """
    endpoint = "/api/cards/notify-available"
    payload = {
        "agent_id": AGENT_ID,
        **scan_result
    }

    result = _post(endpoint, payload)

    if result:
        logger.debug(f"Notification carte: {scan_result.get('status')} -> {result.get('status')}")
        return result

    logger.warning(f"Échec notification carte {scan_result.get('mountpoint')}")
    return {"status": "error"}


# v10.19.5: Fonctions supprimées selon SPECIFICATIONS_NETTOYAGE_REACT.md
# - update_failed_job_to_resume_available() → L'API gère source_card_available via notify_card_available
# - update_corrupted_job_to_repair_available() → Idem
# L'agent ne doit plus changer le statut des jobs FAILED/CORRUPTED


def notify_card_removed(mountpoint: str) -> bool:
    """
    v10.15.4: Notifie le serveur qu'une carte a été retirée.

    Permet au Dashboard de savoir que la carte n'est plus disponible
    et éventuellement de mettre à jour l'état d'un job RESUME_AVAILABLE.

    Args:
        mountpoint: Point de montage de la carte retirée

    Returns:
        True si succès
    """
    endpoint = "/api/cards/notify-removed"
    payload = {
        "agent_id": AGENT_ID,
        "mountpoint": mountpoint
    }

    result = _post(endpoint, payload)

    if result and result.get("status") == "ok":
        logger.debug(f"Carte retirée notifiée: {mountpoint}")
        return True

    return False


# --- v10.17.6 : Récupération configuration serveur ---

def get_client_config() -> Optional[dict]:
    """
    v10.17.6: Récupère la configuration client depuis le serveur.

    Cette fonction permet à l'agent macOS de récupérer dynamiquement
    le project_name configuré sur le serveur, au lieu de dépendre
    d'une variable d'environnement locale.

    Returns:
        {
            "project_name": "DEMO-PROJECT",
            "projects": [...],
            "server_urls": [...],
            ...
        }
        ou None si erreur
    """
    try:
        headers = {}
        if API_TOKEN:
            headers["X-API-Token"] = API_TOKEN

        response = requests.get(f"{API_URL}/api/config/client", headers=headers, timeout=TIMEOUT)
        if response.status_code == 200:
            config = response.json()
            logger.info(f"✅ Configuration serveur récupérée: project_name='{config.get('project_name')}'")
            return config
    except requests.exceptions.Timeout:
        logger.warning("Timeout lors de la récupération de la configuration serveur")
    except requests.exceptions.ConnectionError:
        logger.warning("Serveur inaccessible pour la récupération de la configuration")
    except Exception as e:
        logger.warning(f"Erreur récupération config serveur: {e}")

    return None


def get_project_name_from_server(fallback: str = "Unknown") -> str:
    """
    v10.17.6: Récupère le project_name depuis le serveur.

    Cette fonction est une version simplifiée de get_client_config()
    qui retourne directement le project_name.

    Args:
        fallback: Valeur de repli si le serveur est inaccessible

    Returns:
        Le project_name du serveur ou la valeur de repli
    """
    config = get_client_config()
    if config and config.get("project_name"):
        return config["project_name"]

    logger.warning(f"⚠️ Impossible de récupérer project_name du serveur, utilisation de '{fallback}'")
    return fallback


# --- v10.18: Notification de déconnexion de l'agent ---

def notify_agent_disconnect() -> bool:
    """
    v10.18: Notifie le serveur que l'agent se déconnecte proprement.

    Appelé lors de l'arrêt de l'agent (Ctrl+C, SIGTERM, etc.).
    Le serveur doit:
    - Remettre tous les jobs RESUME_AVAILABLE de cet agent en FAILED
    - Supprimer les cartes disponibles associées à cet agent
    - Nettoyer les heartbeats

    Returns:
        True si la notification a réussi
    """
    endpoint = "/api/agent/disconnect"
    payload = {
        "agent_id": AGENT_ID
    }

    logger.info(f"🔌 Notification de déconnexion au serveur...")

    try:
        result = _post(endpoint, payload)
        if result and result.get("status") == "ok":
            logger.info(f"✅ Serveur notifié de la déconnexion")
            return True
        else:
            logger.warning(f"⚠️ Réponse inattendue du serveur: {result}")
            return False
    except Exception as e:
        logger.warning(f"⚠️ Impossible de notifier le serveur: {e}")
        return False