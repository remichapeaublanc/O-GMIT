"""
Routes Config - O-GMIT API v10.17
Configuration des listes dynamiques, dates, permissions
"""
import logging
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException

from auth import verify_token, verify_token_optional, get_settings
from config_lists import (
    get_all_lists,
    add_custom_operator,
    add_custom_camera,
    add_official_operator,
    add_official_camera,
    validate_shoot_date,
    get_date_config,
    get_client_config,
    add_guest_email
)
from constants import (
    AGENT_MACOS_DISCONNECTION_TIMEOUT,
    AGENT_PWA_DISCONNECTION_TIMEOUT,
    CANCELLING_AUTO_TIMEOUT,
    CLEANUP_INACTIVE_AGENTS_TIMEOUT,
    AGENT_POLLING_INTERVAL,
    PWA_POLLING_INTERVAL,
    DASHBOARD_POLLING_INTERVAL,
    get_pwa_constants
)
from models import AddEntryRequest, GuestEmailRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/config", tags=["Config"])


@router.get("/lists")
def api_get_config_lists(token_info: Dict = Depends(verify_token_optional)):
    """
    Retourne toutes les listes de configuration (cadreurs, cameras).
    Accessible avec ou sans token (lecture publique).
    """
    lists = get_all_lists()
    lists["date_config"] = get_date_config()
    return lists


@router.post("/operators")
def api_add_operator(req: AddEntryRequest, token_info: Dict = Depends(verify_token)):
    """Ajoute un cadreur à la liste."""
    logger.info(f"Ajout cadreur '{req.name}' (official={req.official}) par {token_info['name']}")

    if req.official:
        result = add_official_operator(req.name)
    else:
        result = add_custom_operator(req.name)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return result


@router.post("/cameras")
def api_add_camera(req: AddEntryRequest, token_info: Dict = Depends(verify_token)):
    """Ajoute une camera à la liste."""
    logger.info(f"Ajout camera '{req.name}' (official={req.official}) par {token_info['name']}")

    if req.official:
        result = add_official_camera(req.name)
    else:
        result = add_custom_camera(req.name)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return result


@router.post("/validate-date")
def api_validate_date(date_str: str, token_info: Dict = Depends(verify_token_optional)):
    """Valide une date de tournage (format YYYY-MM-DD)."""
    result = validate_shoot_date(date_str)

    if not result["valid"]:
        raise HTTPException(status_code=400, detail=result["error"])

    return result


@router.get("/date")
def api_get_date_config(token_info: Dict = Depends(verify_token_optional)):
    """Retourne la configuration des dates de tournage."""
    return get_date_config()


@router.get("/client")
def api_get_client_config(token_info: Dict = Depends(verify_token_optional)):
    """
    Retourne la configuration pour les clients (PWA, Dashboard).
    Accessible sans token (nécessaire pour l'initialisation PWA).
    """
    return get_client_config()


@router.get("/permissions")
def api_get_permissions(token_info: Dict = Depends(verify_token)):
    """Retourne les permissions de l'utilisateur connecté."""
    return {
        "name": token_info.get("name"),
        "role": token_info.get("role"),
        "permissions": token_info.get("permissions", {})
    }


@router.get("/guest-status")
def api_get_guest_status():
    """
    Retourne si l'accès invité est activé (endpoint public).
    """
    settings = get_settings()
    guest_enabled = settings.get("guest_enabled", False)

    result = {"guest_enabled": guest_enabled}

    if guest_enabled:
        result["guest_token"] = "guest_public_access_2024"

    return result


@router.get("/dashboard-settings")
def api_get_dashboard_settings():
    """Retourne les settings pour le dashboard (endpoint public)."""
    settings = get_settings()
    return {
        "cookie_hours": settings.get("dashboard_cookie_hours", 24)
    }


@router.get("/timeouts")
def api_get_timeouts():
    """
    v10.18: Retourne tous les timeouts configurables (endpoint public).
    Utilisé par le Dashboard, la PWA et les agents pour synchroniser les délais.
    """
    return {
        "timeouts": {
            "agent_macos": {
                "disconnection": AGENT_MACOS_DISCONNECTION_TIMEOUT,
                "description": "Délai avant de considérer un agent macOS déconnecté (secondes)"
            },
            "agent_pwa": {
                "disconnection": AGENT_PWA_DISCONNECTION_TIMEOUT,
                "description": "Délai avant de considérer un agent PWA déconnecté (secondes)"
            },
            "cancelling": {
                "auto_cancel": CANCELLING_AUTO_TIMEOUT,
                "description": "Délai avant auto-annulation d'un job CANCELLING (secondes)"
            },
            "cleanup": {
                "inactive_agents": CLEANUP_INACTIVE_AGENTS_TIMEOUT,
                "description": "Délai avant suppression d'un agent inactif (secondes)"
            }
        },
        "polling": {
            "agent_macos": AGENT_POLLING_INTERVAL,
            "pwa": PWA_POLLING_INTERVAL,
            "dashboard": DASHBOARD_POLLING_INTERVAL
        }
    }


@router.get("/constants")
def api_get_pwa_constants():
    """
    v12.6: Retourne toutes les constantes centralisées pour la PWA (endpoint public).

    Cet endpoint permet à la PWA de charger les constantes depuis l'API
    au lieu de les avoir hardcodées dans config.js.

    Constantes retournées:
    - upload: chunk_size, timeout, max_size, max_concurrent
    - hash: sample_size, threshold
    - ignored: directories, files, prefixes
    - pwa: retry, heartbeat, duplicate_history
    - timeouts: pwa_disconnection, cancelling_auto_cancel
    """
    return get_pwa_constants()


@router.post("/guest-email")
def api_add_guest_email(req: GuestEmailRequest, token_info: Dict = Depends(verify_token_optional)):
    """
    v13.6.0: Enregistre l'email d'un invité après un transfert réussi.
    Accessible avec ou sans token (les invités utilisent le token public).
    """
    logger.info(f"Enregistrement email invite: {req.email[:3]}*** (cadreur: {req.cadreur_nom})")

    result = add_guest_email(req.email, req.cadreur_nom, req.camera)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return result
