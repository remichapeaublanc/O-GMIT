"""
Routes System - O-GMIT API v11.0.4
Statistiques système du serveur (stockage + fichiers indexés)
"""
import os
import time
import sqlite3
import logging
from typing import Dict
from datetime import datetime

from fastapi import APIRouter, Depends

from auth import verify_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/system", tags=["System"])

# Configuration
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
DB_FILE = os.path.join(DATA_DIR, "files_index.db")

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


def _human_size(size_bytes: int) -> str:
    """Formate une taille en bytes en format lisible."""
    if size_bytes is None:
        return "-"
    for unit in ['o', 'Ko', 'Mo', 'Go', 'To']:
        if abs(size_bytes) < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} Po"


def _get_files_stats() -> Dict:
    """
    Récupère les statistiques des fichiers indexés depuis SQLite.

    Returns:
        {
            "total_files": N,
            "total_size": N (bytes),
            "total_size_human": "XX Go",
            "today_files": N,
            "today_size": N (bytes),
            "today_size_human": "XX Go"
        }
    """
    try:
        if not os.path.exists(DB_FILE):
            return {
                "total_files": 0,
                "total_size": 0,
                "total_size_human": "0 o",
                "today_files": 0,
                "today_size": 0,
                "today_size_human": "0 o"
            }

        conn = sqlite3.connect(DB_FILE, timeout=10.0)
        cursor = conn.cursor()

        # Stats totales
        cursor.execute("SELECT COUNT(*), COALESCE(SUM(size), 0) FROM files")
        total_files, total_size = cursor.fetchone()

        # Stats aujourd'hui
        cursor.execute("""
            SELECT COUNT(*), COALESCE(SUM(size), 0)
            FROM files
            WHERE date(created_at) = date('now')
        """)
        today_files, today_size = cursor.fetchone()

        conn.close()

        return {
            "total_files": total_files or 0,
            "total_size": total_size or 0,
            "total_size_human": _human_size(total_size or 0),
            "today_files": today_files or 0,
            "today_size": today_size or 0,
            "today_size_human": _human_size(today_size or 0)
        }
    except Exception as e:
        logger.error(f"Erreur récupération stats fichiers: {e}")
        return {
            "total_files": None,
            "total_size": None,
            "total_size_human": "-",
            "today_files": None,
            "today_size": None,
            "today_size_human": "-",
            "error": str(e)
        }


@router.get("/stats")
def api_get_system_stats(token_info: Dict = Depends(verify_token)):
    """
    Récupère les statistiques système du serveur.

    - storage: Espace disque NAS
    - files: Statistiques fichiers indexés (total + aujourd'hui)
    """
    return {
        "timestamp": time.time(),
        "storage": _get_storage_stats(),
        "files": _get_files_stats()
    }
