"""
Routes System - O-GMIT API v11.0.4
Statistiques système du serveur (stockage + fichiers indexés)
v1.1.0 - 2026-01-10: Ajout stats Unraid (CPU, GPU, températures, réseau)
"""
import os
import time
import json
import sqlite3
import logging
from typing import Dict
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends

from auth import verify_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/system", tags=["System"])

# Configuration
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
DB_FILE = os.path.join(DATA_DIR, "files_index.db")

# Chemin de montage NAS
NAS_MOUNT_PATH = os.environ.get("NAS_MOUNT", "/app/mnt_data")

# Fichier de stats système Unraid (généré par daemon sur l'hôte)
SYSTEM_STATS_FILE = Path(DATA_DIR) / "system_stats.json"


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


def _get_real_data_size() -> int:
    """
    Calcule la taille réelle des données sur disque (tous les projets).
    Exclut les dossiers système (@eaDir, #recycle, .uploads_temp, etc.)
    """
    try:
        if not os.path.exists(NAS_MOUNT_PATH):
            return 0

        total_size = 0
        excluded_dirs = {'@eaDir', '#recycle', '.uploads_temp'}

        for entry in os.scandir(NAS_MOUNT_PATH):
            # Ignorer les fichiers cachés et dossiers système
            if entry.name.startswith('.') or entry.name in excluded_dirs:
                continue

            if entry.is_dir():
                # Calculer la taille du dossier projet
                for root, dirs, files in os.walk(entry.path):
                    # Exclure les sous-dossiers système
                    dirs[:] = [d for d in dirs if d not in excluded_dirs and not d.startswith('.')]
                    for f in files:
                        if not f.startswith('.'):
                            try:
                                total_size += os.path.getsize(os.path.join(root, f))
                            except (OSError, IOError):
                                pass

        return total_size
    except Exception as e:
        logger.error(f"Erreur calcul taille réelle: {e}")
        return 0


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

        # Taille réelle sur disque
        real_size = _get_real_data_size()

        return {
            "total_files": total_files or 0,
            "total_size": total_size or 0,
            "total_size_human": _human_size(total_size or 0),
            "real_size": real_size,
            "real_size_human": _human_size(real_size),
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
            "real_size": None,
            "real_size_human": "-",
            "today_files": None,
            "today_size": None,
            "today_size_human": "-",
            "error": str(e)
        }


def _get_unraid_stats() -> Dict:
    """
    Lit les stats système Unraid depuis le fichier JSON partagé.
    Ce fichier est mis à jour toutes les 5 secondes par system_stats_daemon.sh.

    Returns:
        {
            "cpu_percent": float,
            "gpu_percent": float,
            "temp_cpu": float | None,
            "temp_mb": float | None,
            "temp_nvme": float | None,
            "net_rx_speed": int (bytes/s),
            "net_tx_speed": int (bytes/s),
            "disk_used_bytes": int,
            "disk_total_bytes": int,
            "timestamp": str
        }
    """
    try:
        if SYSTEM_STATS_FILE.exists():
            with open(SYSTEM_STATS_FILE, "r") as f:
                data = json.load(f)
            return {
                "cpu_percent": data.get("cpu_percent", 0),
                "gpu_percent": data.get("gpu_percent", 0),
                "temp_cpu": data.get("temp_cpu"),
                "temp_mb": data.get("temp_mb"),
                "temp_nvme": data.get("temp_nvme"),
                "net_rx_speed": data.get("net_rx_speed", 0),
                "net_tx_speed": data.get("net_tx_speed", 0),
                "disk_used_bytes": data.get("disk_used_bytes", 0),
                "disk_total_bytes": data.get("disk_total_bytes", 0),
                "timestamp": data.get("timestamp"),
            }
        else:
            return {"error": "Stats file not found"}
    except Exception as e:
        logger.error(f"Erreur lecture stats Unraid: {e}")
        return {"error": str(e)}


@router.get("/stats")
def api_get_system_stats(token_info: Dict = Depends(verify_token)):
    """
    Récupère les statistiques système du serveur.

    - storage: Espace disque NAS
    - files: Statistiques fichiers indexés (total + aujourd'hui)
    - unraid: Stats système Unraid (CPU, GPU, températures, réseau)
    """
    return {
        "timestamp": time.time(),
        "storage": _get_storage_stats(),
        "files": _get_files_stats(),
        "unraid": _get_unraid_stats()
    }
