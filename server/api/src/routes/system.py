"""
Routes System - O-GMIT API v10.17
Statistiques système du serveur (stockage uniquement)
"""
import os
import time
import logging
from typing import Dict

from fastapi import APIRouter, Depends

from auth import verify_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/system", tags=["System"])

# Chemin de montage NAS
NAS_MOUNT_PATH = os.environ.get("NAS_MOUNT", "/app/mnt_data")


def _get_storage_stats(path: str = None) -> Dict:
    """Récupère les stats de stockage via os.statvfs."""
    if path is None:
        path = NAS_MOUNT_PATH

    try:
        if not os.path.exists(path):
            return {"error": f"Chemin non trouvé: {path}"}

        stat = os.statvfs(path)
        total = stat.f_blocks * stat.f_frsize
        free = stat.f_bavail * stat.f_frsize
        used = total - free

        def human_size(size):
            for unit in ['o', 'Ko', 'Mo', 'Go', 'To']:
                if abs(size) < 1024.0:
                    return f"{size:.1f} {unit}"
                size /= 1024.0
            return f"{size:.1f} Po"

        return {
            "total_bytes": total,
            "used_bytes": used,
            "free_bytes": free,
            "percent_used": round(used / total * 100, 1) if total > 0 else 0,
            "human_total": human_size(total),
            "human_used": human_size(used),
            "human_free": human_size(free)
        }
    except Exception as e:
        return {"error": str(e)}


@router.get("/stats")
def api_get_system_stats(token_info: Dict = Depends(verify_token)):
    """
    Récupère les statistiques système du serveur.
    Pour le moment: stockage uniquement.
    """
    return {
        "timestamp": time.time(),
        "storage": _get_storage_stats(),
        "source": "storage_only"
    }
