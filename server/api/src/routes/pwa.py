"""
Routes PWA - O-GMIT API v11.1
Endpoints dédiés aux agents web (PWA)

v11.1: Heartbeat pour tracking des sessions PWA actives
v11.5.3: SECURITY-01 - Heartbeat vérifie si device est bloqué
"""
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Header, Request

from auth import verify_token
from blocked_devices import is_device_blocked
from state import register_pwa_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pwa", tags=["PWA"])


@router.post("/heartbeat")
def pwa_heartbeat(
    request: Request,
    token_info: Dict = Depends(verify_token),
    x_pwa_session: str = Header(..., alias="X-PWA-Session"),
    x_device_fingerprint: Optional[str] = Header(None, alias="X-Device-Fingerprint")
):
    """
    Heartbeat pour les agents web (PWA).

    La PWA doit appeler cet endpoint toutes les 10 secondes pour signaler
    qu'elle est connectée et prête à envoyer des fichiers.

    Headers requis:
        X-PWA-Session: ID unique de session (généré côté client)
        X-API-Token: Token d'authentification
        X-Device-Fingerprint: (optionnel) Empreinte unique du device

    Returns:
        {
            "status": "ok",
            "session_id": "xxx",
            "blocked": false,
            "block_reason": null
        }

    v11.5.3: SECURITY-01 - Vérifie si le device est bloqué
    Si bloqué, retourne blocked=true + raison pour que la PWA arrête les uploads
    """
    # Récupérer le User-Agent et IP pour info
    user_agent = request.headers.get("User-Agent", "")[:100]  # Limiter la taille
    client_ip = request.client.host if request.client else None

    # Enregistrer la session
    register_pwa_session(
        session_id=x_pwa_session,
        token_name=token_info.get("name", "Anonyme"),
        role=token_info.get("role", "team"),
        user_agent=user_agent
    )

    # ============================================================
    # v11.5.3: SECURITY-01 - Vérifier si device bloqué
    # ============================================================
    is_blocked = False
    block_reason = None

    if x_device_fingerprint:
        device_blocked, block_info = is_device_blocked(
            device_id=x_device_fingerprint,
            local_ip=client_ip
        )

        if device_blocked:
            is_blocked = True
            block_reason = block_info.get("reason", "Bloqué par un administrateur") if block_info else "Bloqué par un administrateur"

            logger.warning(
                f"🚫 [SECURITY] Device bloqué détecté via heartbeat: "
                f"device={x_device_fingerprint[:16]}..., session={x_pwa_session[:8]}, "
                f"reason={block_reason}"
            )
    # ============================================================

    return {
        "status": "ok",
        "session_id": x_pwa_session[:8],
        "blocked": is_blocked,
        "block_reason": block_reason
    }
