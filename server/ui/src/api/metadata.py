"""
Fonctions API pour la modification des métadonnées (v10.17 - F01)
"""
import logging
import requests

logger = logging.getLogger(__name__)


def preview_metadata_update(api_url: str, get_auth_headers: callable, job_id: str,
                            cadreur: str = None, camera: str = None, shoot_date: str = None):
    """
    Prévisualise une mise à jour de métadonnées sans l'exécuter.

    Args:
        api_url: URL de base de l'API
        get_auth_headers: Fonction retournant les headers d'auth
        job_id: ID du job à modifier
        cadreur: Nouveau nom du cadreur (optionnel)
        camera: Nouveau nom de caméra (optionnel)
        shoot_date: Nouvelle date de tournage YYYY-MM-DD (optionnel)

    Returns:
        dict avec:
        - valid: bool
        - changes: list des changements prévus
        - error: message d'erreur si valid=False
    """
    try:
        payload = {}
        if cadreur is not None:
            payload["cadreur"] = cadreur
        if camera is not None:
            payload["camera"] = camera
        if shoot_date is not None:
            payload["shoot_date"] = shoot_date

        resp = requests.post(
            f"{api_url}/api/jobs/{job_id}/metadata/preview",
            json=payload,
            headers=get_auth_headers(),
            timeout=5
        )
        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 403:
            return {"valid": False, "error": "Permission refusée", "error_code": "FORBIDDEN"}
        else:
            return {"valid": False, "error": f"Erreur API: {resp.status_code}", "error_code": "API_ERROR"}
    except Exception as e:
        return {"valid": False, "error": str(e), "error_code": "NETWORK_ERROR"}


def execute_metadata_update(api_url: str, get_auth_headers: callable, job_id: str,
                            cadreur: str = None, camera: str = None, shoot_date: str = None):
    """
    Exécute la mise à jour des métadonnées et le déplacement des fichiers.

    Args:
        api_url: URL de base de l'API
        get_auth_headers: Fonction retournant les headers d'auth
        job_id: ID du job à modifier
        cadreur: Nouveau nom du cadreur (optionnel)
        camera: Nouveau nom de caméra (optionnel)
        shoot_date: Nouvelle date de tournage YYYY-MM-DD (optionnel)

    Returns:
        dict avec:
        - success: bool
        - changes: list des changements effectués
        - error: message d'erreur si success=False
    """
    try:
        payload = {}
        if cadreur is not None:
            payload["cadreur"] = cadreur
        if camera is not None:
            payload["camera"] = camera
        if shoot_date is not None:
            payload["shoot_date"] = shoot_date

        resp = requests.patch(
            f"{api_url}/api/jobs/{job_id}/metadata",
            json=payload,
            headers=get_auth_headers(),
            timeout=30  # Timeout plus long car déplacement de fichiers
        )
        if resp.status_code == 200:
            return resp.json()
        else:
            error_detail = resp.json().get("detail", "Erreur inconnue") if resp.text else "Erreur inconnue"
            return {"success": False, "error": error_detail}
    except Exception as e:
        return {"success": False, "error": str(e)}


def fetch_activity_log(api_url: str, get_auth_headers: callable, limit: int = 50, days: int = 7):
    """
    Récupère le log d'activité formaté.

    Args:
        api_url: URL de base de l'API
        get_auth_headers: Fonction retournant les headers d'auth
        limit: Nombre max d'entrées
        days: Nombre de jours à récupérer

    Returns:
        dict avec entries et total
    """
    try:
        resp = requests.get(
            f"{api_url}/api/activity-log/formatted",
            params={"limit": limit, "days": days},
            headers=get_auth_headers(),
            timeout=5
        )
        if resp.status_code == 200:
            return resp.json()
    except:
        pass
    return {"entries": [], "total": 0}
