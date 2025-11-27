import os
import requests
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

API_URL = os.environ.get("API_BASE_URL", "http://localhost:9000")
AGENT_ID = os.environ.get("AGENT_ID", "unknown_agent")
API_TOKEN = os.environ.get("API_TOKEN", "")
TIMEOUT = float(os.environ.get("API_TIMEOUT", "10"))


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
    """
    try:
        headers = {}
        if API_TOKEN:
            headers["X-API-Token"] = API_TOKEN

        # AGT-M03: Timeout explicite pour poll_server (evite blocage infini)
        response = requests.get(f"{API_URL}/api/state", headers=headers, timeout=TIMEOUT)
        if response.status_code == 200:
            return response.json()
    except requests.exceptions.Timeout:
        logger.debug("AGT-M03: Timeout lors du poll serveur")
    except requests.exceptions.ConnectionError:
        logger.debug("AGT-M03: Serveur inaccessible")
    except Exception as e:
        logger.debug(f"AGT-M03: Erreur poll serveur: {e}")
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