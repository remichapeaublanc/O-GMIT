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
    get_client_config
)
from models import AddEntryRequest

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
