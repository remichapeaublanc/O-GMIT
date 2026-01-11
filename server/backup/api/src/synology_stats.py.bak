"""
Module d'intégration avec l'API Synology DSM
O-GMIT v10.17 - Statistiques système réelles du NAS

Ce module utilise l'API Web Synology (SYNO.Core.System.Utilization)
pour récupérer les vraies statistiques CPU, RAM et réseau du NAS,
contrairement à /proc qui ne montre que les stats du conteneur Docker.

Référence: https://kb.synology.com/DG/DSM_Login_Web_API_Guide
"""

import os
import time
import logging
import threading
import requests
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# Configuration Synology (depuis variables d'environnement)
# Fallback localhost = échec explicite si non configuré
SYNOLOGY_HOST = os.environ.get("SYNOLOGY_HOST", "localhost")
SYNOLOGY_PORT = os.environ.get("SYNOLOGY_PORT", "65010")
SYNOLOGY_USER = os.environ.get("SYNOLOGY_USER", "ogmit_service")
SYNOLOGY_PASS = os.environ.get("SYNOLOGY_PASS", "")
SYNOLOGY_HTTPS = os.environ.get("SYNOLOGY_HTTPS", "false").lower() == "true"

# Cache pour éviter trop de requêtes
_stats_cache = {
    "data": None,
    "timestamp": 0,
    "sid": None,
    "sid_timestamp": 0
}
_cache_lock = threading.RLock()

# Durée de vie du cache (secondes)
CACHE_TTL = 3  # Stats rafraîchies toutes les 3 secondes max
SID_TTL = 3600  # Session valide 1 heure


def _get_base_url() -> str:
    """Construit l'URL de base de l'API Synology."""
    protocol = "https" if SYNOLOGY_HTTPS else "http"
    return f"{protocol}://{SYNOLOGY_HOST}:{SYNOLOGY_PORT}"


def _login() -> Optional[str]:
    """
    Authentification auprès de l'API Synology.
    Retourne le SID (Session ID) ou None en cas d'échec.
    """
    global _stats_cache

    # Vérifier si on a un SID valide en cache
    with _cache_lock:
        if _stats_cache["sid"] and (time.time() - _stats_cache["sid_timestamp"]) < SID_TTL:
            return _stats_cache["sid"]

    if not SYNOLOGY_PASS:
        logger.warning("⚠️ SYNOLOGY_PASS non configuré - stats Synology désactivées")
        return None

    try:
        url = f"{_get_base_url()}/webapi/entry.cgi"
        params = {
            "api": "SYNO.API.Auth",
            "version": "3",
            "method": "login",
            "account": SYNOLOGY_USER,
            "passwd": SYNOLOGY_PASS,
            "session": "OGMITStats",
            "format": "sid"
        }

        resp = requests.get(url, params=params, timeout=5, verify=False)
        data = resp.json()

        if data.get("success"):
            sid = data["data"]["sid"]
            with _cache_lock:
                _stats_cache["sid"] = sid
                _stats_cache["sid_timestamp"] = time.time()
            logger.info("✅ Connexion API Synology réussie")
            return sid
        else:
            error_code = data.get("error", {}).get("code", "?")
            logger.error(f"❌ Échec connexion Synology: code {error_code}")
            return None

    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Erreur connexion Synology: {e}")
        return None
    except Exception as e:
        logger.error(f"❌ Erreur inattendue login Synology: {e}")
        return None


def _fetch_utilization(sid: str) -> Optional[Dict[str, Any]]:
    """
    Récupère les statistiques d'utilisation via l'API Synology.

    Args:
        sid: Session ID obtenu via _login()

    Returns:
        Dict avec cpu, memory, network ou None en cas d'échec
    """
    try:
        url = f"{_get_base_url()}/webapi/entry.cgi"
        params = {
            "api": "SYNO.Core.System.Utilization",
            "version": "1",
            "method": "get",
            "_sid": sid
        }

        resp = requests.get(url, params=params, timeout=5, verify=False)
        data = resp.json()

        if data.get("success"):
            return data.get("data", {})
        else:
            error_code = data.get("error", {}).get("code", "?")
            # Code 105 = session expirée, on invalide le cache
            if error_code == 105:
                with _cache_lock:
                    _stats_cache["sid"] = None
                logger.warning("⚠️ Session Synology expirée, reconnexion nécessaire")
            else:
                logger.error(f"❌ Erreur API Utilization: code {error_code}")
            return None

    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Erreur requête Synology: {e}")
        return None
    except Exception as e:
        logger.error(f"❌ Erreur inattendue Synology: {e}")
        return None


def get_synology_stats(force_refresh: bool = False) -> Optional[Dict[str, Any]]:
    """
    Récupère les statistiques système du NAS Synology.

    Utilise un cache pour éviter de surcharger l'API.

    Returns:
        {
            "cpu": {
                "user_load": float,      # % CPU utilisateur
                "system_load": float,    # % CPU système
                "total_load": float      # % CPU total
            },
            "memory": {
                "total_bytes": int,
                "used_bytes": int,
                "available_bytes": int,
                "percent_used": float
            },
            "network": {
                "rx_bytes_sec": int,     # Débit descendant (octets/s)
                "tx_bytes_sec": int      # Débit montant (octets/s)
            },
            "source": "synology_api"
        }
        ou None si l'API n'est pas disponible
    """
    global _stats_cache

    # Vérifier le cache
    with _cache_lock:
        if not force_refresh and _stats_cache["data"]:
            if (time.time() - _stats_cache["timestamp"]) < CACHE_TTL:
                return _stats_cache["data"]

    # Authentification
    sid = _login()
    if not sid:
        return None

    # Récupérer les stats
    raw_data = _fetch_utilization(sid)
    if not raw_data:
        # Réessayer avec nouvelle session
        with _cache_lock:
            _stats_cache["sid"] = None
        sid = _login()
        if sid:
            raw_data = _fetch_utilization(sid)

    if not raw_data:
        return None

    # Parser et normaliser les données
    try:
        result = _parse_utilization_data(raw_data)

        # Mettre en cache
        with _cache_lock:
            _stats_cache["data"] = result
            _stats_cache["timestamp"] = time.time()

        return result

    except Exception as e:
        logger.error(f"❌ Erreur parsing stats Synology: {e}")
        return None


def _parse_utilization_data(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse les données brutes de l'API Synology.

    L'API retourne des structures comme:
    - cpu: {"user_load": 5, "system_load": 3, ...}
    - memory: {"real_usage": 45, "avail_real": 2048000, ...}
    - network: [{"device": "eth0", "rx": 1234, "tx": 567}, ...]
    """
    result = {
        "source": "synology_api",
        "timestamp": time.time()
    }

    # CPU
    cpu_data = raw.get("cpu", {})
    user_load = cpu_data.get("user_load", 0)
    system_load = cpu_data.get("system_load", 0)
    other_load = cpu_data.get("other_load", 0)

    result["cpu"] = {
        "user_load": user_load,
        "system_load": system_load,
        "other_load": other_load,
        "total_load": user_load + system_load + other_load
    }

    # Mémoire
    mem_data = raw.get("memory", {})
    # L'API peut retourner real_usage (%) ou des valeurs absolues
    real_usage = mem_data.get("real_usage", 0)  # Pourcentage
    avail_real = mem_data.get("avail_real", 0)  # Ko disponibles
    total_real = mem_data.get("total_real", 0)  # Ko total

    # Si on a total_real, calculer les bytes
    if total_real > 0:
        total_bytes = total_real * 1024
        avail_bytes = avail_real * 1024
        used_bytes = total_bytes - avail_bytes
        percent = round(used_bytes / total_bytes * 100, 1) if total_bytes > 0 else real_usage
    else:
        # Fallback: utiliser le pourcentage directement
        total_bytes = 0
        avail_bytes = 0
        used_bytes = 0
        percent = real_usage

    result["memory"] = {
        "total_bytes": total_bytes,
        "used_bytes": used_bytes,
        "available_bytes": avail_bytes,
        "percent_used": percent
    }

    # Réseau - L'API retourne les débits en Ko/s directement
    net_data = raw.get("network", [])
    total_rx = 0
    total_tx = 0

    if isinstance(net_data, list):
        for iface in net_data:
            # Ignorer loopback
            device = iface.get("device", "")
            if device == "lo":
                continue
            # rx/tx sont en Ko/s selon la doc
            total_rx += iface.get("rx", 0)
            total_tx += iface.get("tx", 0)

    # Convertir Ko/s en octets/s pour cohérence
    result["network"] = {
        "rx_bytes_sec": total_rx * 1024,  # Ko/s -> octets/s
        "tx_bytes_sec": total_tx * 1024,
        "rx_kbps": total_rx,  # Garder aussi en Ko/s
        "tx_kbps": total_tx
    }

    return result


def is_synology_available() -> bool:
    """
    Vérifie si l'API Synology est configurée et accessible.
    """
    if not SYNOLOGY_PASS:
        return False

    sid = _login()
    return sid is not None


def logout():
    """
    Déconnexion propre de l'API Synology.
    À appeler lors de l'arrêt de l'application.
    """
    global _stats_cache

    with _cache_lock:
        sid = _stats_cache.get("sid")
        if not sid:
            return

    try:
        url = f"{_get_base_url()}/webapi/entry.cgi"
        params = {
            "api": "SYNO.API.Auth",
            "version": "1",
            "method": "logout",
            "session": "OGMITStats",
            "_sid": sid
        }
        requests.get(url, params=params, timeout=2, verify=False)
        logger.info("✅ Déconnexion API Synology effectuée")
    except:
        pass
    finally:
        with _cache_lock:
            _stats_cache["sid"] = None
            _stats_cache["data"] = None
