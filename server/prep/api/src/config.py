"""
O-GMIT Brique 2 - Configuration Centralisée
============================================
Charge la configuration depuis le fichier partagé settings.yaml
et fournit des valeurs par défaut sûres.

IMPORTANT: Ce module est la source de vérité pour toutes les
configurations de la Brique 2. Ne pas hardcoder de valeurs ailleurs.
"""

import os
import yaml
import logging
from pathlib import Path
from typing import Any, Dict, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# =============================================================================
# CHEMINS DE CONFIGURATION
# =============================================================================
# Stratégie de recherche (ordre de priorité) :
#   1. /app/config/ - Chemin Docker standard (mount depuis docker-compose)
#   2. CONFIG_DIR env - Permet surcharge pour tests ou environnements spéciaux
#
# NOTE: Les chemins NAS directs (/volume1/...) ont été supprimés pour permettre
# la migration vers d'autres serveurs. La configuration doit passer par les
# volumes Docker ou la variable d'environnement CONFIG_DIR.
# Ref: AUDIT_B2_HARDCODED_2025-12-11.md - P0 CRITIQUE
# =============================================================================

CONFIG_PATHS = [
    "/app/config/settings.yaml",                                     # Docker mount standard
    os.environ.get("CONFIG_DIR", "/app/config") + "/settings.yaml",  # Env avec fallback
]

NETWORK_PATHS = [
    "/app/config/network.yaml",                                      # Docker mount standard
    os.environ.get("CONFIG_DIR", "/app/config") + "/network.yaml",   # Env avec fallback
]

CONSTANTS_PATHS = [
    "/app/config/constants.yaml",                                    # Docker mount standard
    os.environ.get("CONFIG_DIR", "/app/config") + "/constants.yaml", # Env avec fallback
]

# =============================================================================
# FONCTIONS DE CHARGEMENT
# =============================================================================

def _load_yaml(paths: list) -> Dict[str, Any]:
    """Charge le premier fichier YAML trouvé parmi les chemins."""
    for path in paths:
        if path and os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f) or {}
                    logger.info(f"Config chargée depuis {path}")
                    return data
            except Exception as e:
                logger.warning(f"Erreur lecture config {path}: {e}")
    return {}


# Cache des configurations chargées
_settings_cache: Optional[Dict[str, Any]] = None
_network_cache: Optional[Dict[str, Any]] = None
_constants_cache: Optional[Dict[str, Any]] = None


def get_settings() -> Dict[str, Any]:
    """Retourne la configuration settings.yaml (avec cache)."""
    global _settings_cache
    if _settings_cache is None:
        _settings_cache = _load_yaml(CONFIG_PATHS)
    return _settings_cache


def get_network() -> Dict[str, Any]:
    """Retourne la configuration network.yaml (avec cache)."""
    global _network_cache
    if _network_cache is None:
        _network_cache = _load_yaml(NETWORK_PATHS)
    return _network_cache


def get_constants() -> Dict[str, Any]:
    """Retourne la configuration constants.yaml (avec cache)."""
    global _constants_cache
    if _constants_cache is None:
        _constants_cache = _load_yaml(CONSTANTS_PATHS)
    return _constants_cache


def reload_config():
    """Force le rechargement de toutes les configurations."""
    global _settings_cache, _network_cache, _constants_cache
    _settings_cache = None
    _network_cache = None
    _constants_cache = None
    logger.info("Cache de configuration vidé")


# =============================================================================
# CONFIGURATION PREP (Brique 2)
# =============================================================================

@dataclass
class PrepConfig:
    """Configuration centralisée pour Brique 2 Prep."""

    # Chemins
    data_mount: str = "/app/mnt_data"
    proxy_root: str = "/app/mnt_data/PROXIES"
    photos_root: str = "/app/mnt_data/PHOTOS"
    sounds_root: str = "/app/mnt_data/SOUNDS"
    data_dir: str = "/app/data"

    # API Backup (B1)
    backup_api_url: str = "http://ogmit-backup-api:9001"
    backup_api_timeout: int = 10

    # Priorité par défaut
    default_priority: int = 2  # NORMAL

    # FFmpeg
    ffmpeg_hwaccel: str = "cpu"
    ffmpeg_resolution: str = "1280x720"
    ffmpeg_codec: str = "libx265"
    ffmpeg_quality: int = 25
    ffmpeg_container: str = "mov"
    ffmpeg_suffix: str = "_Proxy"
    ffmpeg_timeout: int = 600  # 10 minutes

    # Polling (dashboard)
    dashboard_poll_interval_ms: int = 5000


def load_prep_config() -> PrepConfig:
    """
    Charge la configuration Prep depuis les fichiers partagés.

    Priorité:
    1. Variables d'environnement
    2. settings.yaml
    3. Valeurs par défaut

    Returns:
        PrepConfig avec toutes les valeurs
    """
    config = PrepConfig()
    settings = get_settings()
    network = get_network()
    constants = get_constants()

    # --- Chemins ---
    paths_config = settings.get("paths", {})
    config.data_mount = os.environ.get(
        "NAS_ROOT_MOUNT_POINT",
        paths_config.get("data_mount", config.data_mount)
    )
    config.data_dir = os.environ.get(
        "DATA_DIR",
        config.data_dir
    )

    # --- Configuration Prep ---
    prep_config = settings.get("prep", {})

    config.proxy_root = os.environ.get(
        "PROXY_ROOT",
        prep_config.get("proxy_root", config.proxy_root)
    )

    config.photos_root = os.environ.get(
        "PHOTOS_ROOT",
        prep_config.get("photos_root", config.photos_root)
    )

    config.sounds_root = os.environ.get(
        "SOUNDS_ROOT",
        prep_config.get("sounds_root", config.sounds_root)
    )

    config.default_priority = prep_config.get("default_priority", config.default_priority)

    # --- API Backup ---
    backup_config = prep_config.get("backup_api", {})

    # URL: Variable d'env > settings.yaml > construction depuis network.yaml > défaut
    if os.environ.get("BACKUP_API_URL"):
        config.backup_api_url = os.environ["BACKUP_API_URL"]
    elif backup_config.get("url"):
        config.backup_api_url = backup_config["url"]
    else:
        # Construire depuis network.yaml si disponible
        ports = network.get("ports", {}).get("backup", {})
        if ports.get("api"):
            # En Docker, on utilise le nom du container
            containers = network.get("containers", {}).get("backup", {})
            container_name = containers.get("api", "ogmit-backup-api")
            config.backup_api_url = f"http://{container_name}:{ports['api']}"

    config.backup_api_timeout = int(os.environ.get(
        "SYNC_TIMEOUT",
        str(backup_config.get("timeout_seconds", config.backup_api_timeout))
    ))

    # --- FFmpeg ---
    ffmpeg_config = prep_config.get("ffmpeg", {})
    config.ffmpeg_hwaccel = ffmpeg_config.get("hwaccel", config.ffmpeg_hwaccel)
    config.ffmpeg_resolution = ffmpeg_config.get("resolution", config.ffmpeg_resolution)
    config.ffmpeg_codec = ffmpeg_config.get("codec", config.ffmpeg_codec)
    config.ffmpeg_quality = ffmpeg_config.get("quality", config.ffmpeg_quality)
    config.ffmpeg_container = ffmpeg_config.get("container", config.ffmpeg_container)
    config.ffmpeg_suffix = ffmpeg_config.get("suffix", config.ffmpeg_suffix)
    config.ffmpeg_timeout = ffmpeg_config.get("timeout", config.ffmpeg_timeout)

    # --- Polling ---
    polling_config = constants.get("polling", {})
    dashboard_interval = polling_config.get("dashboard_interval", 5.0)  # secondes
    config.dashboard_poll_interval_ms = int(dashboard_interval * 1000)

    return config


# =============================================================================
# PORTS & NETWORK
# =============================================================================

def get_api_port() -> int:
    """Retourne le port de l'API Prep."""
    network = get_network()
    ports = network.get("ports", {}).get("prep", {})
    return int(os.environ.get("API_PORT", ports.get("api", 9002)))


def get_nas_ip() -> str:
    """Retourne l'IP du NAS."""
    network = get_network()
    return network.get("network", {}).get("nas_ip", "10.10.1.1")


def get_all_interfaces() -> list:
    """Retourne toutes les interfaces réseau Unraid."""
    network = get_network()
    return network.get("network", {}).get("all_interfaces", ["10.10.1.1", "192.168.0.1"])


def get_cors_origins() -> list:
    """
    Construit la liste des origines CORS depuis network.yaml.
    Inclut toutes les interfaces Unraid + localhost + Docker.
    v13.0: Support multi-interface Unraid
    """
    network = get_network()
    origins = []

    # Récupérer toutes les IPs et les ports B2
    all_ips = get_all_interfaces()
    ports = network.get("ports", {}).get("prep", {})
    api_port = ports.get("api", 9002)
    dash_port = ports.get("dash", 8502)

    # Développement local
    origins.extend([
        f"http://localhost:{dash_port}",
        f"http://127.0.0.1:{dash_port}",
        f"http://localhost:{api_port}",
    ])

    # Toutes les interfaces Unraid
    for ip in all_ips:
        origins.append(f"http://{ip}:{dash_port}")
        origins.append(f"http://{ip}:{api_port}")

    # Docker interne
    origins.extend([
        "http://ogmit-prep-dash",
        "http://ogmit-prep-dash:80",
        "http://b2-prep-dash",
        "http://b2-prep-dash:80",
    ])

    return origins


# =============================================================================
# INSTANCE GLOBALE
# =============================================================================

# Configuration globale chargée une fois au démarrage
PREP_CONFIG: Optional[PrepConfig] = None


def get_prep_config() -> PrepConfig:
    """Retourne la configuration Prep (singleton)."""
    global PREP_CONFIG
    if PREP_CONFIG is None:
        PREP_CONFIG = load_prep_config()
        logger.info(f"Configuration Prep chargée:")
        logger.info(f"  - data_mount: {PREP_CONFIG.data_mount}")
        logger.info(f"  - proxy_root: {PREP_CONFIG.proxy_root}")
        logger.info(f"  - photos_root: {PREP_CONFIG.photos_root}")
        logger.info(f"  - sounds_root: {PREP_CONFIG.sounds_root}")
        logger.info(f"  - backup_api_url: {PREP_CONFIG.backup_api_url}")
        logger.info(f"  - ffmpeg_hwaccel: {PREP_CONFIG.ffmpeg_hwaccel}")
    return PREP_CONFIG
