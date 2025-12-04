"""
Routes Auth - O-GMIT API v11.4
Endpoints d'authentification pour PWA et agents
"""
import logging
from typing import Dict

from fastapi import APIRouter, Depends

from auth import verify_token
from config_lists import get_client_config

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/validate")
def api_validate_token(token_info: Dict = Depends(verify_token)):
    """
    Valide un token API et retourne les informations associées.

    Utilisé par la PWA pour:
    - Vérifier que le token est valide
    - Récupérer le nom du projet associé
    - Obtenir les permissions de l'utilisateur

    Returns:
        {
            "valid": true,
            "name": "Nom du token",
            "role": "operator|admin",
            "project_name": "DEMO-PROJECT",
            "permissions": {...}
        }
    """
    # Récupérer la config client pour le project_name
    client_config = get_client_config()

    logger.info(f"Token validé: {token_info.get('name')} (role: {token_info.get('role')})")

    return {
        "valid": True,
        "name": token_info.get("name"),
        "role": token_info.get("role"),
        "project_name": client_config.get("project_name"),
        "permissions": token_info.get("permissions", {}),
        # URLs depuis settings.yaml (source de vérité)
        "server_url": client_config.get("urls", {}).get("api")
    }


@router.get("/validate")
def api_validate_token_get(token_info: Dict = Depends(verify_token)):
    """
    Version GET de /validate (pour compatibilité).
    """
    client_config = get_client_config()

    return {
        "valid": True,
        "name": token_info.get("name"),
        "role": token_info.get("role"),
        "project_name": client_config.get("project_name"),
        "permissions": token_info.get("permissions", {}),
        "server_url": client_config.get("urls", {}).get("api")
    }
