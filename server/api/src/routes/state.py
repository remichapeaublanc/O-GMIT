"""
Routes State - O-GMIT API v10.17
Endpoint principal pour récupérer l'état complet du système
"""
import time
import logging
from typing import Dict

from fastapi import APIRouter, Depends

from auth import verify_token
from state import get_full_state
from upload import get_active_pwa_clients, _load_uploads_state
from progress_cache import get_heartbeat_info, enrich_jobs_with_cache

logger = logging.getLogger(__name__)

router = APIRouter(tags=["State"])


@router.get("/api/state")
def get_state(token_info: Dict = Depends(verify_token)):
    """
    Retourne l'état complet (jobs, drives, heartbeats, clients PWA).
    Requiert authentification.
    """
    state = get_full_state()

    # Ajouter les clients PWA actifs
    state["pwa_clients"] = get_active_pwa_clients()

    # Synchroniser l'état des jobs PWA
    _sync_pwa_jobs_status(state)

    # Enrichir avec les données du cache mémoire
    state["jobs"] = enrich_jobs_with_cache(state.get("jobs", []))

    # Ajouter le heartbeat info pour le cache client
    heartbeat = get_heartbeat_info()
    state["_heartbeat"] = {
        "hash": heartbeat["state_hash"],
        "version": heartbeat["version"]
    }

    return state


def _sync_pwa_jobs_status(state: dict):
    """
    Synchronise l'état des jobs PWA en fonction de uploads_state.json.

    Statuts PWA:
    - RUNNING: Upload actif (activité < 10s)
    - PAUSED: Upload en pause volontaire
    - DISCONNECTED: PWA déconnectée (> 10s sans activité)
    - TRANSFER_ERROR: Erreur de transfert signalée
    """
    now = time.time()

    # Charger l'état des uploads PWA
    try:
        uploads_state = _load_uploads_state()
    except Exception:
        return

    # Index des uploads
    uploads_by_id = {}
    for upload_id, upload_info in uploads_state.get("uploads", {}).items():
        uploads_by_id[upload_id] = upload_info
        job_id = upload_info.get("job_id")
        if job_id:
            uploads_by_id[job_id] = upload_info

    # Mise à jour des jobs PWA
    for job in state.get("jobs", []):
        if not job.get("_pwa_upload"):
            continue

        job_id = job.get("id", "")
        upload_id = job.get("upload_id", "")
        upload_info = uploads_by_id.get(job_id) or uploads_by_id.get(upload_id)

        if not upload_info:
            continue

        upload_status = upload_info.get("status", "")
        last_activity = upload_info.get("updated_at", 0)
        age = now - last_activity

        # Détection déconnexion (> 10s sans activité)
        if job.get("status") == "RUNNING" and age > 10:
            job["status"] = "DISCONNECTED"
            if age < 60:
                job["speed"] = f"⚠️ PWA déconnectée ({int(age)}s)"
            elif age < 3600:
                job["speed"] = f"⚠️ PWA déconnectée ({int(age/60)}min)"
            else:
                job["speed"] = f"⚠️ PWA déconnectée ({int(age/3600)}h)"
            job["error_message"] = "La PWA doit être relancée pour reprendre le transfert"

        # Synchronisation des erreurs
        if upload_status == "error" and job.get("status") == "RUNNING":
            job["status"] = "TRANSFER_ERROR"
            job["speed"] = "Erreur"
