"""
O-GMIT Brique 4 - Configuration Centralisée
============================================
Charge la configuration depuis le fichier partagé settings.yaml
et fournit des valeurs par défaut sûres.

IMPORTANT: Ce module est la source de vérité pour toutes les
configurations de la Brique 4. Ne pas hardcoder de valeurs ailleurs.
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

CONFIG_PATHS = [
    "/app/config/settings.yaml",
    os.environ.get("CONFIG_DIR", "/app/config") + "/settings.yaml",
]

NETWORK_PATHS = [
    "/app/config/network.yaml",
    os.environ.get("CONFIG_DIR", "/app/config") + "/network.yaml",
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


def reload_config():
    """Force le rechargement de toutes les configurations."""
    global _settings_cache, _network_cache
    _settings_cache = None
    _network_cache = None
    logger.info("Cache de configuration vidé")


# =============================================================================
# CONFIGURATION EDIT (Brique 4)
# =============================================================================

@dataclass
class EditConfig:
    """Configuration centralisée pour Brique 4 Edit."""

    # Chemins montés dans Docker
    data_mount: str = "/app/mnt_data"
    data_dir: str = "/app/data"

    # Chemin de montage SMB sur macOS (pour les fichiers XML/Premiere)
    # L'utilisateur configure ce chemin selon son point de montage SMB local
    macos_smb_mount: str = "/Volumes/O-GMIT_Data"

    # Chemins des bases de données partagées (lecture seule)
    # Note: ./shared/data est monté sur /app/data dans docker-compose
    shared_data_dir: str = "/app/data"
    b1_files_db: str = "/app/data/files_index.db"
    b1_tasks_json: str = "/app/data/tasks.json"  # v3.1.2: Source de vérité pour les jobs B1
    b2_prep_db: str = "/app/data/prep_files.db"
    b2_tasks_db: str = "/app/data/prep_tasks.db"
    b3_notes_db: str = "/app/data/notes_b3.db"

    # Dossiers de sortie des fichiers générés
    # Construits dynamiquement: data_mount + project_folder + subdir
    xml_output_dir: str = "/app/mnt_data/XML_Exports"
    jsx_output_dir: str = "/app/mnt_data/Scripts_JSX"

    # Dossier templates JSX
    jsx_templates_dir: str = "/app/templates/jsx"

    # Dossier projet (pour construire les chemins complets)
    project_folder: str = ""

    # API URLs des autres briques (pour health checks)
    backup_api_url: str = "http://ogmit-backup-api:9001"
    prep_api_url: str = "http://ogmit-prep-api:9002"
    notes_api_url: str = "http://ogmit-notes-api:9003"

    # Paramètres XML FCP7
    xml_default_timebase: int = 25
    xml_default_ntsc: bool = False

    # Paramètres JSX
    jsx_default_lut: str = ""
    jsx_mute_audio_default: bool = True


def load_edit_config() -> EditConfig:
    """
    Charge la configuration Edit depuis les fichiers partagés.

    Priorité:
    1. Variables d'environnement
    2. settings.yaml
    3. Valeurs par défaut

    Returns:
        EditConfig avec toutes les valeurs
    """
    config = EditConfig()
    settings = get_settings()
    network = get_network()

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
    # Chemin SMB macOS (configurable pour l'utilisateur final)
    config.macos_smb_mount = os.environ.get(
        "MACOS_SMB_MOUNT",
        paths_config.get("macos_smb_mount", config.macos_smb_mount)
    )

    # --- Chemins des bases de données partagées ---
    # Note: ./shared/data est monté sur /app/data dans docker-compose
    config.shared_data_dir = os.environ.get(
        "SHARED_DATA_DIR",
        os.environ.get("DATA_DIR", config.shared_data_dir)
    )

    # Construire les chemins des BDD depuis shared_data_dir
    shared_dir = config.shared_data_dir
    config.b1_files_db = os.environ.get(
        "B1_FILES_DB",
        os.path.join(shared_dir, "files_index.db")
    )
    # v3.1.2: tasks.json = source de vérité pour les jobs B1 (opérateurs)
    config.b1_tasks_json = os.environ.get(
        "B1_TASKS_JSON",
        os.path.join(shared_dir, "tasks.json")
    )
    config.b2_prep_db = os.environ.get(
        "B2_PREP_DB",
        os.path.join(shared_dir, "prep_files.db")
    )
    config.b2_tasks_db = os.environ.get(
        "B2_TASKS_DB",
        os.path.join(shared_dir, "prep_tasks.db")
    )
    config.b3_notes_db = os.environ.get(
        "B3_NOTES_DB",
        os.path.join(shared_dir, "notes_b3.db")
    )

    # --- Configuration Edit ---
    edit_config = settings.get("edit", {})
    project_config = settings.get("project", {})

    # Récupérer le dossier projet depuis settings.yaml
    config.project_folder = os.environ.get(
        "PROJECT_FOLDER",
        project_config.get("folder", "")
    )

    # Construire les chemins de sortie:
    # - Si project_folder défini: data_mount/project_folder/subdir
    # - Sinon: data_mount/subdir (fallback pour rétrocompatibilité)
    xml_subdir = edit_config.get("xml_output_subdir", "XML_Exports")
    jsx_subdir = edit_config.get("jsx_output_subdir", "Scripts_JSX")

    if config.project_folder:
        default_xml_dir = os.path.join(config.data_mount, config.project_folder, xml_subdir)
        default_jsx_dir = os.path.join(config.data_mount, config.project_folder, jsx_subdir)
    else:
        # Fallback: chemin direct sans dossier projet
        default_xml_dir = os.path.join(config.data_mount, xml_subdir)
        default_jsx_dir = os.path.join(config.data_mount, jsx_subdir)

    config.xml_output_dir = os.environ.get("XML_OUTPUT_DIR", default_xml_dir)
    config.jsx_output_dir = os.environ.get("JSX_OUTPUT_DIR", default_jsx_dir)

    config.jsx_templates_dir = os.environ.get(
        "JSX_TEMPLATES_DIR",
        edit_config.get("jsx_templates_dir", config.jsx_templates_dir)
    )

    # --- API URLs ---
    api_config = edit_config.get("apis", {})

    # Construire URLs depuis network.yaml si disponible
    ports = network.get("ports", {})
    containers = network.get("containers", {})

    # B1 Backup API
    if os.environ.get("BACKUP_API_URL"):
        config.backup_api_url = os.environ["BACKUP_API_URL"]
    elif api_config.get("backup_url"):
        config.backup_api_url = api_config["backup_url"]
    else:
        backup_port = ports.get("backup", {}).get("api", 9001)
        backup_container = containers.get("backup", {}).get("api", "ogmit-backup-api")
        config.backup_api_url = f"http://{backup_container}:{backup_port}"

    # B2 Prep API
    if os.environ.get("PREP_API_URL"):
        config.prep_api_url = os.environ["PREP_API_URL"]
    elif api_config.get("prep_url"):
        config.prep_api_url = api_config["prep_url"]
    else:
        prep_port = ports.get("prep", {}).get("api", 9002)
        prep_container = containers.get("prep", {}).get("api", "ogmit-prep-api")
        config.prep_api_url = f"http://{prep_container}:{prep_port}"

    # B3 Notes API
    if os.environ.get("NOTES_API_URL"):
        config.notes_api_url = os.environ["NOTES_API_URL"]
    elif api_config.get("notes_url"):
        config.notes_api_url = api_config["notes_url"]
    else:
        notes_port = ports.get("notes", {}).get("api", 9003)
        notes_container = containers.get("notes", {}).get("api", "ogmit-notes-api")
        config.notes_api_url = f"http://{notes_container}:{notes_port}"

    # --- Paramètres XML ---
    xml_config = edit_config.get("xml", {})
    config.xml_default_timebase = xml_config.get("default_timebase", config.xml_default_timebase)
    config.xml_default_ntsc = xml_config.get("default_ntsc", config.xml_default_ntsc)

    # --- Paramètres JSX ---
    jsx_config = edit_config.get("jsx", {})
    config.jsx_default_lut = jsx_config.get("default_lut", config.jsx_default_lut)
    config.jsx_mute_audio_default = jsx_config.get("mute_audio_default", config.jsx_mute_audio_default)

    return config


# =============================================================================
# PORTS & NETWORK
# =============================================================================

def get_api_port() -> int:
    """Retourne le port de l'API Edit."""
    network = get_network()
    ports = network.get("ports", {}).get("edit", {})
    return int(os.environ.get("API_PORT", ports.get("api", 9004)))


def get_cors_origins() -> list:
    """
    Construit la liste des origines CORS depuis network.yaml.

    Inclut:
    - URLs locales (localhost)
    - URLs NAS (IP depuis network.yaml)
    - URLs Docker internes
    - URLs publiques (si configurées)
    """
    network = get_network()
    origins = []

    # Récupérer IP NAS et ports depuis network.yaml
    nas_ip = network.get("network", {}).get("nas_ip", "192.168.1.100")
    ports = network.get("ports", {}).get("edit", {})
    api_port = ports.get("api", 9004)
    dash_port = ports.get("dash", 8504)

    # Développement local
    origins.extend([
        f"http://localhost:{dash_port}",
        f"http://127.0.0.1:{dash_port}",
        f"http://localhost:{api_port}",
    ])

    # NAS IP (dynamique depuis config)
    origins.extend([
        f"http://{nas_ip}:{dash_port}",
        f"http://{nas_ip}:{api_port}",
    ])

    # Docker interne
    origins.extend([
        "http://ogmit-edit-dash",
        "http://ogmit-edit-dash:80",
    ])

    # URLs publiques si configurées
    public_urls = network.get("public_urls", {}).get("edit", {})
    if public_urls.get("api"):
        origins.append(public_urls["api"])
    if public_urls.get("dash"):
        origins.append(public_urls["dash"])

    return origins


# =============================================================================
# INSTANCE GLOBALE
# =============================================================================

EDIT_CONFIG: Optional[EditConfig] = None


def get_edit_config() -> EditConfig:
    """Retourne la configuration Edit (singleton)."""
    global EDIT_CONFIG
    if EDIT_CONFIG is None:
        EDIT_CONFIG = load_edit_config()
        logger.info("Configuration Edit chargée:")
        logger.info(f"  - data_mount: {EDIT_CONFIG.data_mount}")
        logger.info(f"  - project_folder: {EDIT_CONFIG.project_folder}")
        logger.info(f"  - macos_smb_mount: {EDIT_CONFIG.macos_smb_mount}")
        logger.info(f"  - xml_output_dir: {EDIT_CONFIG.xml_output_dir}")
        logger.info(f"  - jsx_output_dir: {EDIT_CONFIG.jsx_output_dir}")
        logger.info(f"  - b1_files_db: {EDIT_CONFIG.b1_files_db}")
        logger.info(f"  - b1_tasks_json: {EDIT_CONFIG.b1_tasks_json}")
        logger.info(f"  - b2_prep_db: {EDIT_CONFIG.b2_prep_db}")
        logger.info(f"  - b3_notes_db: {EDIT_CONFIG.b3_notes_db}")
    return EDIT_CONFIG
