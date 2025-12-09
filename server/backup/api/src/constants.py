"""
Module de chargement des constantes centralisées
O-GMIT v10.14.2 - Configuration centralisée

Ce module charge les constantes depuis /config/constants.yaml
et les expose comme variables Python pour une utilisation facile.

Usage:
    from constants import CHUNK_SIZE, UPLOAD_TIMEOUT_HOURS, QUICK_HASH_SAMPLE_SIZE
"""

import os
import yaml
import logging

logger = logging.getLogger(__name__)

# Chemin du fichier de constantes
CONFIG_DIR = os.environ.get("CONFIG_FILE_PATH", "/app/config").replace("/settings.yaml", "")
if CONFIG_DIR.endswith("settings.yaml"):
    CONFIG_DIR = os.path.dirname(CONFIG_DIR)
CONSTANTS_FILE = os.path.join(CONFIG_DIR, "constants.yaml")

# Cache des constantes
_constants_cache = None


def _load_constants() -> dict:
    """Charge les constantes depuis le fichier YAML."""
    global _constants_cache

    if _constants_cache is not None:
        return _constants_cache

    if not os.path.exists(CONSTANTS_FILE):
        logger.warning(f"Fichier constants.yaml non trouvé: {CONSTANTS_FILE}, utilisation des valeurs par défaut")
        _constants_cache = {}
        return _constants_cache

    try:
        with open(CONSTANTS_FILE, 'r', encoding='utf-8') as f:
            _constants_cache = yaml.safe_load(f) or {}
            logger.info(f"Constantes chargées depuis {CONSTANTS_FILE}")
            return _constants_cache
    except Exception as e:
        logger.error(f"Erreur lecture constants.yaml: {e}")
        _constants_cache = {}
        return _constants_cache


def get_constant(section: str, key: str, default=None):
    """
    Récupère une constante depuis le fichier de configuration.

    Args:
        section: Section dans le YAML (ex: "upload", "hash")
        key: Clé dans la section (ex: "chunk_size_bytes")
        default: Valeur par défaut si non trouvée

    Returns:
        Valeur de la constante ou default
    """
    constants = _load_constants()
    section_data = constants.get(section, {})
    return section_data.get(key, default)


# =============================================================================
# CONSTANTES EXPOSÉES - Compatibilité avec le code existant
# =============================================================================

# Upload
CHUNK_SIZE_DEFAULT = get_constant("upload", "chunk_size_bytes", 60 * 1024 * 1024)
UPLOAD_TIMEOUT_HOURS = get_constant("upload", "timeout_hours", 24)
MAX_UPLOAD_SIZE_GB = get_constant("upload", "max_size_gb", 500)
MAX_CONCURRENT_UPLOADS = get_constant("upload", "max_concurrent", 10)

# Hash
QUICK_HASH_SAMPLE_SIZE = get_constant("hash", "sample_size_bytes", 1024 * 1024)
QUICK_HASH_THRESHOLD = get_constant("hash", "threshold_bytes", 50 * 1024 * 1024)

# State
WAL_COMPACTION_INTERVAL = get_constant("state", "wal_compaction_interval", 300)
PROGRESS_UPDATE_THRESHOLD = get_constant("state", "progress_update_threshold", 5)

# Polling
PWA_POLLING_INTERVAL = get_constant("polling", "pwa_interval", 1.5)
DASHBOARD_POLLING_INTERVAL = get_constant("polling", "dashboard_interval", 2.5)
AGENT_POLLING_INTERVAL = get_constant("polling", "agent_interval", 2.0)

# Timeouts (v10.18: configuration centralisée)
# Agent macOS - réseau local filaire (stable)
AGENT_MACOS_DISCONNECTION_TIMEOUT = get_constant("timeouts", "agent_macos", {}).get("disconnection", 20) \
    if isinstance(get_constant("timeouts", "agent_macos", {}), dict) else 20

# Agent PWA - WiFi/Internet (moins stable)
# v12.1: Réduit de 45s à 10s pour affichage "Déconnecté" plus réactif
AGENT_PWA_DISCONNECTION_TIMEOUT = get_constant("timeouts", "agent_pwa", {}).get("disconnection", 10) \
    if isinstance(get_constant("timeouts", "agent_pwa", {}), dict) else 10

# Auto-annulation des jobs CANCELLING sans réponse
CANCELLING_AUTO_TIMEOUT = get_constant("timeouts", "cancelling", {}).get("auto_cancel", 30) \
    if isinstance(get_constant("timeouts", "cancelling", {}), dict) else 30

# Nettoyage des agents inactifs
CLEANUP_INACTIVE_AGENTS_TIMEOUT = get_constant("timeouts", "cleanup", {}).get("inactive_agents", 3600) \
    if isinstance(get_constant("timeouts", "cleanup", {}), dict) else 3600

# Rétrocompatibilité avec l'ancien nom
DISCONNECTION_TIMEOUT = AGENT_PWA_DISCONNECTION_TIMEOUT

# ETA (pour info, utilisé principalement par l'agent)
ETA_SMOOTHING_ALPHA = get_constant("eta", "smoothing_alpha", 0.05)
ETA_MIN_SAMPLE_INTERVAL = get_constant("eta", "min_sample_interval", 0.5)
ETA_WARMUP_SAMPLES = get_constant("eta", "warmup_samples", 10)

# Fichiers ignorés (v10.17.12: harmonisation avec agents)
IGNORED_DIRS = set(get_constant("ignored", "directories", [
    ".Spotlight-V100", ".fseventsd", ".Trashes",
    "System Volume Information", "$RECYCLE.BIN"
]))
IGNORED_FILES = set(get_constant("ignored", "files", [
    ".DS_Store", ".localized", "Thumbs.db", "desktop.ini"
]))
IGNORED_PREFIXES = set(get_constant("ignored", "prefixes", [".", "._"]))
IGNORE_VOLUMES = set(get_constant("ignored", "volumes", [
    "Macintosh HD", "Time Machine", "O-GMIT_tests", "docker"
]))

# Cache
CONFIG_LISTS_CACHE_TTL = get_constant("cache", "config_lists_ttl", 120)
STATE_CACHE_TTL = get_constant("cache", "state_ttl", 5)

# v10.19: Scan progression transferts en cours
TRANSFER_SCAN_INTERVAL = get_constant("transfer_scan", "interval_seconds", 10)  # Intervalle entre les scans


def reload_constants():
    """Force le rechargement des constantes depuis le fichier."""
    global _constants_cache
    _constants_cache = None
    _load_constants()
    logger.info("Constantes rechargées")
