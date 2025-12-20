"""
O-GMIT SSE Routes v11.3.0
Endpoints Server-Sent Events pour communication temps réel.

Endpoints:
- GET /api/stream : Stream SSE principal (tous les événements)
- GET /api/stream/stats : Statistiques des connexions SSE
- POST /api/sse/token : Génère un token SSE éphémère (SEC D-01)
"""

import asyncio
import logging
import uuid
import time
from typing import Optional, Set, Dict

from fastapi import APIRouter, Request, Query, Header, HTTPException, Depends
from fastapi.responses import StreamingResponse

from auth import get_token_info, verify_token
from sse_manager import get_sse_manager, EventType

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["SSE"])


# ============================================================
# SEC D-01: Tokens SSE éphémères
# ============================================================
# Structure: {sse_token: {"real_token": xxx, "expires_at": timestamp, "token_info": {...}}}
_sse_tokens: Dict[str, Dict] = {}
SSE_TOKEN_VALIDITY_SECONDS = 300  # 5 minutes


def _cleanup_expired_sse_tokens():
    """Nettoie les tokens SSE expirés."""
    now = time.time()
    expired = [k for k, v in _sse_tokens.items() if v["expires_at"] < now]
    for k in expired:
        del _sse_tokens[k]
    if expired:
        logger.debug(f"[SSE] Nettoyé {len(expired)} token(s) SSE expiré(s)")


def _get_token_info_from_sse_token(sse_token: str) -> Optional[Dict]:
    """
    Vérifie un token SSE éphémère et retourne les infos du vrai token.
    Retourne None si token invalide ou expiré.
    """
    _cleanup_expired_sse_tokens()

    if sse_token not in _sse_tokens:
        return None

    token_data = _sse_tokens[sse_token]
    if token_data["expires_at"] < time.time():
        del _sse_tokens[sse_token]
        return None

    return token_data["token_info"]


@router.post("/sse/token")
async def create_sse_token(
    token_info: Dict = Depends(verify_token)
):
    """
    SEC D-01: Génère un token SSE éphémère.

    Ce token temporaire (valide 5 minutes) peut être utilisé pour la connexion SSE
    à la place du vrai token, évitant ainsi d'exposer le token principal dans l'URL.

    Usage:
    1. Appeler POST /api/sse/token avec le vrai token dans X-API-Token
    2. Utiliser le sse_token retourné dans GET /api/stream?sse_token=xxx

    Returns:
        {
            "sse_token": "xxx",
            "expires_in": 300,
            "valid_until": 1234567890
        }
    """
    sse_token = f"sse_{uuid.uuid4().hex}"
    expires_at = time.time() + SSE_TOKEN_VALIDITY_SECONDS

    _sse_tokens[sse_token] = {
        "token_info": token_info,
        "expires_at": expires_at
    }

    logger.info(f"[SSE] Token éphémère généré pour {token_info.get('name')} (valide {SSE_TOKEN_VALIDITY_SECONDS}s)")

    return {
        "sse_token": sse_token,
        "expires_in": SSE_TOKEN_VALIDITY_SECONDS,
        "valid_until": int(expires_at)
    }


@router.get("/stream")
async def sse_stream(
    request: Request,
    client_type: str = Query(default="dashboard", description="Type de client: dashboard, agent, pwa"),
    agent_id: Optional[str] = Query(default=None, description="ID de l'agent (requis si client_type=agent)"),
    filters: Optional[str] = Query(default=None, description="Types d'événements à recevoir (comma-separated)"),
    token: Optional[str] = Query(default=None, description="Token d'authentification (legacy, éviter en prod)"),
    sse_token: Optional[str] = Query(default=None, description="Token SSE éphémère (préféré - SEC D-01)"),
    x_api_token: str = Header(None, alias="X-API-Token"),
    x_dashboard_session: Optional[str] = Header(None, alias="X-Dashboard-Session"),
    x_pwa_session: Optional[str] = Header(None, alias="X-PWA-Session"),
):
    """
    Stream SSE pour recevoir les événements en temps réel.

    Ce endpoint maintient une connexion persistante et envoie les événements
    au fur et à mesure qu'ils se produisent.

    Authentification (par ordre de priorité - SEC D-01):
    1. Query param sse_token: Token SSE éphémère (RECOMMANDÉ - obtenu via POST /api/sse/token)
    2. Header X-API-Token: Token d'authentification réel
    3. Query param token: Token d'auth (LEGACY - éviter, token visible dans URL/logs)

    Query params:
    - client_type: "dashboard", "agent", ou "pwa"
    - agent_id: ID de l'agent (obligatoire si client_type=agent)
    - filters: Types d'événements à recevoir (ex: "job_updated,command")
    - sse_token: Token SSE éphémère (préféré)
    - token: Token d'auth legacy (éviter)

    Événements:
    - job_created: Nouveau job créé
    - job_updated: Job modifié
    - job_progress: Progression d'un job
    - job_deleted: Job supprimé
    - command: Commande pour un agent (CANCEL, PAUSE, etc.)
    - agent_connected: Agent connecté
    - agent_disconnected: Agent déconnecté
    - state_sync: Synchronisation complète de l'état
    - ping: Keep-alive (toutes les 30s)
    """
    # SEC D-01: Authentification par ordre de priorité
    token_info = None

    # 1. Token SSE éphémère (préféré)
    if sse_token:
        token_info = _get_token_info_from_sse_token(sse_token)
        if token_info:
            logger.debug(f"[SSE] Auth via token éphémère pour {token_info.get('name')}")

    # 2. Header X-API-Token
    if not token_info and x_api_token:
        token_info = get_token_info(x_api_token)

    # 3. Query param token (legacy - log un warning)
    if not token_info and token:
        token_info = get_token_info(token)
        if token_info:
            logger.warning(f"[SSE] Auth via token URL (legacy) pour {token_info.get('name')} - préférer sse_token")

    if not token_info:
        raise HTTPException(status_code=401, detail="Token invalide")

    # Validation
    if client_type == "agent" and not agent_id:
        raise HTTPException(status_code=400, detail="agent_id requis pour client_type=agent")

    # Générer un ID client unique
    session_id = x_dashboard_session or x_pwa_session or str(uuid.uuid4())
    client_id = f"{client_type}_{session_id[:8]}_{uuid.uuid4().hex[:6]}"

    # Parser les filtres
    filter_set: Set[str] = set()
    if filters:
        filter_set = set(f.strip() for f in filters.split(",") if f.strip())

    # Enregistrer le client
    manager = get_sse_manager()
    client = await manager.register_client(
        client_id=client_id,
        client_type=client_type,
        agent_id=agent_id,
        filters=filter_set
    )

    logger.info(f"🔌 SSE stream ouvert: {client_id} (type={client_type}, token={token_info.get('name')})")

    async def event_generator():
        """Génère les événements SSE."""
        try:
            async for event in manager.client_event_generator(client):
                # Vérifier si le client est toujours connecté
                if await request.is_disconnected():
                    break
                yield event
        except asyncio.CancelledError:
            pass
        finally:
            await manager.unregister_client(client_id)
            logger.info(f"🔌 SSE stream fermé: {client_id}")

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Désactive le buffering nginx
            "Access-Control-Allow-Origin": "*",
        }
    )


@router.get("/stream/stats")
async def sse_stats(
    x_api_token: str = Header(None, alias="X-API-Token"),
):
    """
    Retourne les statistiques des connexions SSE.

    Nécessite un token admin.
    """
    token_info = get_token_info(x_api_token)
    if not token_info:
        raise HTTPException(status_code=401, detail="Token invalide")

    if token_info.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Accès admin requis")

    manager = get_sse_manager()
    stats = manager.get_stats()
    stats["connected_agents_sse"] = manager.get_connected_agents()

    return stats


@router.post("/stream/broadcast")
async def broadcast_event(
    request: Request,
    x_api_token: str = Header(None, alias="X-API-Token"),
):
    """
    Broadcast manuel d'un événement (pour tests/debug).

    Nécessite un token admin.

    Body JSON:
    {
        "event_type": "job_updated",
        "data": {...},
        "target_agent_id": null  // optionnel
    }
    """
    token_info = get_token_info(x_api_token)
    if not token_info:
        raise HTTPException(status_code=401, detail="Token invalide")

    if token_info.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Accès admin requis")

    body = await request.json()

    event_type_str = body.get("event_type", "job_updated")
    try:
        event_type = EventType(event_type_str)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"event_type invalide: {event_type_str}")

    data = body.get("data", {})
    target_agent_id = body.get("target_agent_id")

    manager = get_sse_manager()
    await manager.broadcast(
        event_type=event_type,
        data=data,
        target_agent_id=target_agent_id
    )

    return {"status": "ok", "event_type": event_type_str}
