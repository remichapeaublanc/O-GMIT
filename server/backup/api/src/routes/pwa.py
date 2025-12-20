"""
Routes PWA - O-GMIT API v11.1
Endpoints dédiés aux agents web (PWA)

v11.1: Heartbeat pour tracking des sessions PWA actives
v11.5.3: SECURITY-01 - Heartbeat vérifie si device est bloqué
SEC CRIT-06: Device fingerprint dans le body (plus sécurisé)
"""
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Header, Request, Body
from pydantic import BaseModel

from auth import verify_token
from blocked_devices import is_device_blocked
from state import register_pwa_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pwa", tags=["PWA"])


# SEC CRIT-06: Modèle pour le body heartbeat
class HeartbeatBody(BaseModel):
    session_id: Optional[str] = None
    device_fingerprint: Optional[str] = None
    local_ip: Optional[str] = None


@router.post("/heartbeat")
async def pwa_heartbeat(
    request: Request,
    token_info: Dict = Depends(verify_token),
    x_pwa_session: str = Header(..., alias="X-PWA-Session"),
    # SEC CRIT-06: Header conservé pour rétrocompatibilité, mais body est préféré
    x_device_fingerprint: Optional[str] = Header(None, alias="X-Device-Fingerprint")
):
    """
    Heartbeat pour les agents web (PWA).

    La PWA doit appeler cet endpoint toutes les 10 secondes pour signaler
    qu'elle est connectée et prête à envoyer des fichiers.

    Headers requis:
        X-PWA-Session: ID unique de session (généré côté client)
        X-API-Token: Token d'authentification

    Body (préféré - SEC CRIT-06):
        {
            "session_id": "xxx",
            "device_fingerprint": "fp_xxx",
            "local_ip": "192.168.x.x"
        }

    Returns:
        {
            "status": "ok",
            "session_id": "xxx",
            "blocked": false,
            "block_reason": null
        }

    v11.5.3: SECURITY-01 - Vérifie si le device est bloqué
    SEC CRIT-06: Device fingerprint lu depuis body (plus sécurisé que header)
    """
    # SEC CRIT-06: Essayer de lire le body JSON
    body_data = {}
    try:
        body_data = await request.json()
    except Exception:
        pass  # Body vide ou invalide - utiliser les headers

    # Récupérer le User-Agent et IP pour info
    user_agent = request.headers.get("User-Agent", "")[:100]  # Limiter la taille
    client_ip = request.client.host if request.client else None

    # SEC CRIT-06: Prioriser le body sur le header pour le fingerprint
    device_fingerprint = body_data.get("device_fingerprint") or x_device_fingerprint
    body_local_ip = body_data.get("local_ip")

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

    if device_fingerprint:
        # Utiliser l'IP du body si fournie, sinon l'IP de la requête
        check_ip = body_local_ip or client_ip
        device_blocked, block_info = is_device_blocked(
            device_id=device_fingerprint,
            local_ip=check_ip
        )

        if device_blocked:
            is_blocked = True
            block_reason = block_info.get("reason", "Bloqué par un administrateur") if block_info else "Bloqué par un administrateur"

            logger.warning(
                f"🚫 [SECURITY] Device bloqué détecté via heartbeat: "
                f"device={device_fingerprint[:16]}..., session={x_pwa_session[:8]}, "
                f"reason={block_reason}"
            )
    # ============================================================

    return {
        "status": "ok",
        "session_id": x_pwa_session[:8],
        "blocked": is_blocked,
        "block_reason": block_reason
    }
