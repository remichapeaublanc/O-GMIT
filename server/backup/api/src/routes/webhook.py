"""
Routes Webhook - O-GMIT API v1.0.0
Endpoints pour recevoir les événements des autres briques.

v1.0.0: Réception événements B2 (PROXY_READY, PROXY_FAILED)
"""
import os
import sys
import logging
from typing import Optional, Dict, Any

from fastapi import APIRouter, HTTPException, Request, Header

from state import get_job, update_job_status

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/webhook", tags=["webhook"])

# =============================================================================
# EVENTBUS INTEGRATION
# =============================================================================
_eventbus_available = False
_eventbus = None

def _init_eventbus():
    """Initialise l'EventBus si disponible."""
    global _eventbus_available, _eventbus

    shared_path = "/app/mnt_shared"
    if shared_path not in sys.path:
        sys.path.insert(0, shared_path)

    try:
        from messaging import get_event_bus
        _eventbus = get_event_bus()
        _eventbus_available = True
        logger.info("EventBus initialisé pour réception events B2 (webhook)")
    except ImportError as e:
        logger.debug(f"Module messaging non disponible: {e}")
        _eventbus_available = False
    except Exception as e:
        logger.error(f"Erreur init EventBus: {e}")
        _eventbus_available = False

# Initialiser au chargement du module
_init_eventbus()


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.post("/prep-events")
async def receive_prep_event(
    request: Request,
    x_event_id: Optional[str] = Header(None, alias="X-Event-ID"),
    x_event_type: Optional[str] = Header(None, alias="X-Event-Type"),
    x_event_source: Optional[str] = Header(None, alias="X-Event-Source"),
):
    """
    Reçoit les événements depuis B2 Prep.

    Événements supportés:
    - PROXY_READY: Proxies générés avec succès
    - PROXY_FAILED: Échec génération proxy

    Headers:
    - X-Event-ID: ID unique de l'événement (pour idempotence)
    - X-Event-Type: Type d'événement
    - X-Event-Source: Source (B2_PREP)
    """
    try:
        from messaging import get_event_bus
        bus = get_event_bus()
    except ImportError:
        logger.warning("messaging module not available, processing event directly")
        data = await request.json()
        return await _process_event_directly(data)

    # Récupérer l'event_id
    data = await request.json()
    event_id = x_event_id or data.get("event_id")

    if not event_id:
        raise HTTPException(400, "Missing event_id (header X-Event-ID or body)")

    # Vérification idempotence
    if bus.is_already_processed(event_id):
        logger.debug(f"Event {event_id[:8]}... already processed, skipping")
        return {
            "status": "already_processed",
            "event_id": event_id
        }

    # Traiter l'événement selon son type
    event_type = x_event_type or data.get("event_type")
    payload = data.get("payload", {})

    try:
        if event_type == "PROXY_READY":
            result = await _handle_proxy_ready(payload)
        elif event_type == "PROXY_FAILED":
            result = await _handle_proxy_failed(payload)
        else:
            logger.warning(f"Unknown event type: {event_type}")
            result = {"status": "ignored", "reason": f"Unknown event type: {event_type}"}

        # Marquer comme traité (idempotence)
        bus.record_processed(event_id, "B1_BACKUP")

        return {
            "status": "processed",
            "event_id": event_id,
            "event_type": event_type,
            "result": result
        }

    except Exception as e:
        logger.error(f"Error processing event {event_id[:8]}...: {e}")
        raise HTTPException(500, f"Error processing event: {str(e)}")


# =============================================================================
# HANDLERS
# =============================================================================

async def _handle_proxy_ready(payload: dict) -> dict:
    """
    Traite un événement PROXY_READY (proxies générés avec succès).

    Met à jour le champ prep_status du job B1.
    """
    b1_job_id = payload.get("b1_job_id")
    status = payload.get("status", "READY")  # READY ou READY_WITH_ERRORS

    if not b1_job_id:
        return {"status": "skipped", "reason": "Missing b1_job_id"}

    job = get_job(b1_job_id)
    if not job:
        return {"status": "not_found", "reason": f"Job {b1_job_id} not found"}

    # Mapper le statut B2 vers prep_status
    if status == "READY_WITH_ERRORS":
        prep_status = "warning"
    else:
        prep_status = "ready"

    # Mettre à jour le job
    success = update_job_status(b1_job_id, {"prep_status": prep_status})

    if success:
        logger.info(f"Job {b1_job_id} prep_status updated to '{prep_status}'")
        return {"status": "updated", "job_id": b1_job_id, "prep_status": prep_status}
    else:
        logger.warning(f"Failed to update prep_status for job {b1_job_id}")
        return {"status": "error", "reason": "Failed to update job"}


async def _handle_proxy_failed(payload: dict) -> dict:
    """
    Traite un événement PROXY_FAILED (échec génération proxy).

    Met à jour le champ prep_status du job B1.
    """
    b1_job_id = payload.get("b1_job_id")
    error = payload.get("error", "Unknown error")

    if not b1_job_id:
        return {"status": "skipped", "reason": "Missing b1_job_id"}

    job = get_job(b1_job_id)
    if not job:
        return {"status": "not_found", "reason": f"Job {b1_job_id} not found"}

    # Mettre à jour le job avec statut erreur
    success = update_job_status(b1_job_id, {
        "prep_status": "error",
        "prep_error": error
    })

    if success:
        logger.info(f"Job {b1_job_id} prep_status updated to 'error': {error}")
        return {"status": "updated", "job_id": b1_job_id, "prep_status": "error"}
    else:
        logger.warning(f"Failed to update prep_status for job {b1_job_id}")
        return {"status": "error", "reason": "Failed to update job"}


async def _process_event_directly(data: dict) -> dict:
    """
    Fallback: traite l'événement directement sans EventBus.

    Utilisé si le module messaging n'est pas disponible.
    """
    event_type = data.get("event_type")
    payload = data.get("payload", {})

    if event_type == "PROXY_READY":
        result = await _handle_proxy_ready(payload)
    elif event_type == "PROXY_FAILED":
        result = await _handle_proxy_failed(payload)
    else:
        result = {"status": "ignored", "reason": f"Unknown event type: {event_type}"}

    return {
        "status": "processed_directly",
        "event_type": event_type,
        "result": result
    }
