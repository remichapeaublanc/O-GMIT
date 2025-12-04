"""
O-GMIT SSE Routes v11.3.0
Endpoints Server-Sent Events pour communication temps réel.

Endpoints:
- GET /api/stream : Stream SSE principal (tous les événements)
- GET /api/stream/stats : Statistiques des connexions SSE
"""

import asyncio
import logging
import uuid
from typing import Optional, Set

from fastapi import APIRouter, Request, Query, Header, HTTPException
from fastapi.responses import StreamingResponse

from auth import get_token_info
from sse_manager import get_sse_manager, EventType

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["SSE"])


@router.get("/stream")
async def sse_stream(
    request: Request,
    client_type: str = Query(default="dashboard", description="Type de client: dashboard, agent, pwa"),
    agent_id: Optional[str] = Query(default=None, description="ID de l'agent (requis si client_type=agent)"),
    filters: Optional[str] = Query(default=None, description="Types d'événements à recevoir (comma-separated)"),
    token: Optional[str] = Query(default=None, description="Token d'authentification (pour EventSource)"),
    x_api_token: str = Header(None, alias="X-API-Token"),
    x_dashboard_session: Optional[str] = Header(None, alias="X-Dashboard-Session"),
    x_pwa_session: Optional[str] = Header(None, alias="X-PWA-Session"),
):
    """
    Stream SSE pour recevoir les événements en temps réel.

    Ce endpoint maintient une connexion persistante et envoie les événements
    au fur et à mesure qu'ils se produisent.

    Authentification (l'un des deux):
    - Header X-API-Token: Token d'authentification
    - Query param token: Token d'auth (pour EventSource qui ne supporte pas les headers)

    Query params:
    - client_type: "dashboard", "agent", ou "pwa"
    - agent_id: ID de l'agent (obligatoire si client_type=agent)
    - filters: Types d'événements à recevoir (ex: "job_updated,command")
    - token: Token d'auth (alternative au header pour EventSource)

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
    # Authentification - accepter header OU query param
    auth_token = x_api_token or token
    token_info = get_token_info(auth_token)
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
