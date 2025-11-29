"""
Routes System - O-GMIT API v10.17
Statistiques système du serveur (stockage, réseau, CPU, RAM)
"""
import os
import time
import socket
import logging
from typing import Dict

from fastapi import APIRouter, Depends

from auth import verify_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/system", tags=["System"])

# Chemin de montage NAS
NAS_MOUNT_PATH = os.environ.get("NAS_MOUNT", "/app/mnt_data")

# Cache pour les stats réseau
_network_stats_cache = {
    "last_read": 0,
    "last_values": {}
}


def _parse_proc_net_dev() -> Dict[str, Dict]:
    """Parse /proc/net/dev pour obtenir les stats réseau."""
    result = {}
    try:
        with open("/proc/net/dev", "r") as f:
            lines = f.readlines()

        for line in lines[2:]:
            parts = line.split()
            if len(parts) < 10:
                continue

            iface = parts[0].rstrip(":")
            result[iface] = {
                "rx_bytes": int(parts[1]),
                "tx_bytes": int(parts[9])
            }
    except Exception as e:
        logger.debug(f"Erreur lecture /proc/net/dev: {e}")
    return result


def _get_network_speed() -> Dict[str, Dict]:
    """Calcule le débit réseau actuel."""
    global _network_stats_cache

    current_time = time.time()
    current_values = _parse_proc_net_dev()

    result = {}
    last_time = _network_stats_cache["last_read"]
    last_values = _network_stats_cache["last_values"]

    if last_time > 0 and last_values:
        delta_time = current_time - last_time
        if delta_time > 0:
            for iface, values in current_values.items():
                if iface in last_values:
                    rx_delta = values["rx_bytes"] - last_values[iface]["rx_bytes"]
                    tx_delta = values["tx_bytes"] - last_values[iface]["tx_bytes"]
                    result[iface] = {
                        "rx_bytes_sec": int(rx_delta / delta_time),
                        "tx_bytes_sec": int(tx_delta / delta_time),
                        "rx_total": values["rx_bytes"],
                        "tx_total": values["tx_bytes"]
                    }

    _network_stats_cache["last_read"] = current_time
    _network_stats_cache["last_values"] = current_values

    return result


def _get_storage_stats(path: str = None) -> Dict:
    """Récupère les stats de stockage."""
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


def _get_system_info() -> Dict:
    """Récupère les infos système depuis /proc."""
    info = {}

    # Load average
    try:
        with open("/proc/loadavg", "r") as f:
            parts = f.read().split()
            info["load_1m"] = float(parts[0])
            info["load_5m"] = float(parts[1])
            info["load_15m"] = float(parts[2])
    except:
        pass

    # Mémoire
    try:
        with open("/proc/meminfo", "r") as f:
            meminfo = {}
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    key = parts[0].rstrip(":")
                    meminfo[key] = int(parts[1]) * 1024

            if "MemTotal" in meminfo and "MemAvailable" in meminfo:
                total = meminfo["MemTotal"]
                available = meminfo["MemAvailable"]
                used = total - available
                info["memory"] = {
                    "total_bytes": total,
                    "used_bytes": used,
                    "available_bytes": available,
                    "percent_used": round(used / total * 100, 1) if total > 0 else 0
                }
    except:
        pass

    # Ping latence
    try:
        start = time.time()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        try:
            sock.connect(("192.168.1.1", 80))
        except:
            pass
        sock.close()
        ping_ms = (time.time() - start) * 1000
        info["ping_ms"] = round(ping_ms, 1)
    except:
        pass

    return info


@router.get("/stats")
def api_get_system_stats(token_info: Dict = Depends(verify_token)):
    """
    Récupère les statistiques système du serveur.

    Returns:
        {
            "storage": {...},
            "network": {...},
            "system": {...}
        }
    """
    return {
        "timestamp": time.time(),
        "storage": _get_storage_stats(),
        "network": _get_network_speed(),
        "system": _get_system_info()
    }
