"""
Routes PWA - O-GMIT API v11.1
Endpoints dédiés aux agents web (PWA)

v11.1: Heartbeat pour tracking des sessions PWA actives
"""
import logging
from typing import Dict

from fastapi import APIRouter, Depends, Header, Request

from auth import verify_token
from state import register_pwa_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pwa", tags=["PWA"])


@router.post("/heartbeat")
def pwa_heartbeat(
    request: Request,
    token_info: Dict = Depends(verify_token),
    x_pwa_session: str = Header(..., alias="X-PWA-Session")
):
    """
    Heartbeat pour les agents web (PWA).

    La PWA doit appeler cet endpoint toutes les 10 secondes pour signaler
    qu'elle est connectée et prête à envoyer des fichiers.

    Headers requis:
        X-PWA-Session: ID unique de session (généré côté client)
        X-API-Token: Token d'authentification

    Returns:
        {"status": "ok", "session_id": "xxx"}
    """
    # Récupérer le User-Agent pour info
    user_agent = request.headers.get("User-Agent", "")[:100]  # Limiter la taille

    # Enregistrer la session
    register_pwa_session(
        session_id=x_pwa_session,
        token_name=token_info.get("name", "Anonyme"),
        role=token_info.get("role", "team"),
        user_agent=user_agent
    )

    return {
        "status": "ok",
        "session_id": x_pwa_session[:8]
    }
