"""
Routes Health & Heartbeat - O-GMIT B1 Backup API
Endpoints de monitoring et vérification de santé
"""
import time
import logging
from typing import Dict

from fastapi import APIRouter, Depends
import psutil

from auth import verify_token_optional
from progress_cache import get_cache_manager, get_heartbeat_info
from upload import get_active_pwa_clients
from constants import API_VERSION

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

# Import de la config NAS (définie dans main.py, on utilise une valeur par défaut)
NAS_ROOT_MOUNT_POINT = "/app/mnt_data"


@router.get("/")
def health_check():
    """Check basique de santé."""
    return {"status": "online", "version": API_VERSION}


@router.get("/api/heartbeat")
def api_heartbeat(token_info: Dict = Depends(verify_token_optional)):
    """
    Endpoint ultra-léger pour détecter les changements d'état.

    Retourne un hash de l'état pour permettre le cache côté client.
    """
    return get_heartbeat_info()


@router.get("/api/health")
def api_health_detailed():
    """
    Health check détaillé pour monitoring et diagnostics.
    Endpoint public (pas d'auth) pour permettre le monitoring externe.
    """
    now = time.time()

    # Cache et état
    cache = get_cache_manager()
    state_hash, version = cache.get_state_hash()
    active_jobs = len(cache.get_all_active())

    # Uploads PWA
    try:
        pwa_clients = get_active_pwa_clients()
        active_uploads = len(pwa_clients)
    except Exception:
        active_uploads = 0

    # Espace disque
    try:
        disk = psutil.disk_usage(NAS_ROOT_MOUNT_POINT)
        disk_free_gb = round(disk.free / (1024**3), 1)
        disk_total_gb = round(disk.total / (1024**3), 1)
        disk_percent = disk.percent
    except Exception:
        disk_free_gb = -1
        disk_total_gb = -1
        disk_percent = -1

    # Taille du cache mémoire
    memory_cache_size = len(cache._cache)

    # Événements WAL
    try:
        wal_events = cache.read_wal_events(since_ts=now - 300)
        wal_pending = len(wal_events)
    except Exception:
        wal_pending = 0

    # Statut global
    status = "healthy"
    issues = []

    if disk_percent > 90:
        status = "degraded"
        issues.append(f"Disk usage high: {disk_percent}%")

    if active_jobs > 20:
        status = "degraded"
        issues.append(f"High job count: {active_jobs}")

    return {
        "status": status,
        "version": API_VERSION,
        "active_jobs": active_jobs,
        "active_uploads": active_uploads,
        "disk": {
            "free_gb": disk_free_gb,
            "total_gb": disk_total_gb,
            "used_percent": disk_percent
        },
        "cache": {
            "jobs_cached": memory_cache_size,
            "state_hash": state_hash,
            "state_version": version
        },
        "wal": {
            "pending_events": wal_pending
        },
        "issues": issues,
        "timestamp": now
    }
