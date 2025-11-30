"""
Fonctions pour les statistiques système NAS
"""
import time
import logging
import requests

logger = logging.getLogger(__name__)

# Cache pour éviter trop de requêtes API
_system_stats_cache = {
    "data": None,
    "timestamp": 0
}


def fetch_system_stats(api_url: str, get_auth_headers: callable, force_refresh: bool = False) -> dict:
    """
    Récupère les statistiques système via l'API.
    Cache de 5 secondes pour éviter trop de requêtes.

    Args:
        api_url: URL de base de l'API
        get_auth_headers: Fonction retournant les headers d'auth
        force_refresh: Force le rafraîchissement du cache

    Returns:
        dict avec: storage, network, system
    """
    global _system_stats_cache

    cache_ttl = 5  # secondes
    current_time = time.time()

    # Utiliser le cache si valide
    if not force_refresh and _system_stats_cache["data"]:
        if current_time - _system_stats_cache["timestamp"] < cache_ttl:
            return _system_stats_cache["data"]

    try:
        resp = requests.get(
            f"{api_url}/api/system/stats",
            headers=get_auth_headers(),
            timeout=3
        )
        if resp.status_code == 200:
            data = resp.json()
            _system_stats_cache["data"] = data
            _system_stats_cache["timestamp"] = current_time
            return data
    except Exception as e:
        logger.debug(f"Erreur fetch_system_stats: {e}")

    # Fallback: retourner le cache même expiré, ou erreur
    if _system_stats_cache["data"]:
        return _system_stats_cache["data"]

    return {"error": "Impossible de récupérer les stats système"}


def format_bytes_speed(bytes_per_sec: int) -> str:
    """Formate un débit en bytes/sec en format lisible."""
    if bytes_per_sec < 1024:
        return f"{bytes_per_sec} o/s"
    elif bytes_per_sec < 1024 * 1024:
        return f"{bytes_per_sec / 1024:.1f} Ko/s"
    elif bytes_per_sec < 1024 * 1024 * 1024:
        return f"{bytes_per_sec / (1024 * 1024):.1f} Mo/s"
    else:
        return f"{bytes_per_sec / (1024 * 1024 * 1024):.2f} Go/s"
