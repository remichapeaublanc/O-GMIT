"""
O-GMIT Brique 2 (Prep) - Module de gestion des chemins
v12.2.0 - Compatibilité avec chemins Brique 1 (legacy /nas/ et nouveau /app/mnt_data/)

Ce module gère la conversion des chemins reçus de Brique 1 vers le format
utilisable dans le container Docker de Brique 2.

Mapping:
    - /nas/PROJECT/...          -> /app/mnt_data/PROJECT/...  (legacy)
    - /app/mnt_data/PROJECT/... -> /app/mnt_data/PROJECT/...  (nouveau, inchangé)
    - PROJECT/RUSHES/...        -> /app/mnt_data/PROJECT/RUSHES/...  (relatif)

Configuration: Voir /shared/config/settings.yaml section "paths"
"""
import os
import logging
from config import get_settings

logger = logging.getLogger(__name__)


def _get_data_mount() -> str:
    """Récupère le point de montage depuis la config centralisée."""
    # Priorité: variable d'env > settings.yaml > défaut
    if os.environ.get("NAS_ROOT_MOUNT_POINT"):
        return os.environ["NAS_ROOT_MOUNT_POINT"]
    settings = get_settings()
    return settings.get("paths", {}).get("data_mount", "/app/mnt_data")


def _get_legacy_prefix() -> str:
    """Récupère le préfixe legacy depuis la config centralisée."""
    settings = get_settings()
    return settings.get("paths", {}).get("legacy_prefix", "/nas")


# Cache des valeurs pour éviter de relire le YAML à chaque appel
_data_mount_cache = None
_legacy_prefix_cache = None


def get_data_mount() -> str:
    """Retourne le point de montage des données (avec cache)."""
    global _data_mount_cache
    if _data_mount_cache is None:
        _data_mount_cache = _get_data_mount()
    return _data_mount_cache


def get_legacy_prefix() -> str:
    """Retourne le préfixe legacy (avec cache)."""
    global _legacy_prefix_cache
    if _legacy_prefix_cache is None:
        _legacy_prefix_cache = _get_legacy_prefix()
    return _legacy_prefix_cache


def to_local_path(path: str) -> str:
    """
    Convertit un chemin Brique 1 (legacy ou nouveau) vers le chemin local Docker.

    Args:
        path: Chemin reçu de Brique 1 (/nas/..., /app/mnt_data/..., ou relatif)

    Returns:
        Chemin utilisable dans le container Docker (/app/mnt_data/...)

    Examples:
        >>> to_local_path("/nas/PROJECT/RUSHES/2025-12-08/REMI/Folder")
        '/app/mnt_data/PROJECT/RUSHES/2025-12-08/REMI/Folder'

        >>> to_local_path("/app/mnt_data/PROJECT/RUSHES/2025-12-08/REMI/Folder")
        '/app/mnt_data/PROJECT/RUSHES/2025-12-08/REMI/Folder'

        >>> to_local_path("PROJECT/RUSHES/2025-12-08/REMI/Folder")
        '/app/mnt_data/PROJECT/RUSHES/2025-12-08/REMI/Folder'
    """
    if not path:
        return ""

    data_mount = get_data_mount()
    legacy_prefix = get_legacy_prefix()

    # Déjà au bon format
    if path.startswith(data_mount + "/") or path == data_mount:
        return path

    # Format legacy /nas/... -> /app/mnt_data/...
    if path.startswith(legacy_prefix + "/"):
        rel_path = path[len(legacy_prefix):].lstrip("/")
        converted = os.path.join(data_mount, rel_path)
        logger.debug(f"Conversion legacy: {path} -> {converted}")
        return converted

    if path.startswith(legacy_prefix) and len(path) > len(legacy_prefix):
        rel_path = path[len(legacy_prefix):].lstrip("/")
        converted = os.path.join(data_mount, rel_path)
        logger.debug(f"Conversion legacy: {path} -> {converted}")
        return converted

    # Chemin relatif -> absolu
    if not path.startswith("/"):
        converted = os.path.join(data_mount, path)
        logger.debug(f"Conversion relatif: {path} -> {converted}")
        return converted

    # Autre chemin absolu inconnu - on le garde tel quel
    logger.warning(f"Chemin non reconnu, gardé tel quel: {path}")
    return path


def to_display_path(path: str) -> str:
    """
    Convertit un chemin local vers un chemin d'affichage (sans préfixes techniques).

    Args:
        path: Chemin local (/app/mnt_data/..., /nas/..., ou autre)

    Returns:
        Chemin relatif pour affichage UI (PROJECT/RUSHES/...)

    Examples:
        >>> to_display_path("/app/mnt_data/PROJECT/RUSHES/2025-12-08/REMI/Folder")
        'PROJECT/RUSHES/2025-12-08/REMI/Folder'
    """
    if not path:
        return ""

    data_mount = get_data_mount()
    legacy_prefix = get_legacy_prefix()

    # Supprimer le préfixe Docker
    if path.startswith(data_mount + "/"):
        return path[len(data_mount) + 1:]

    if path.startswith(data_mount):
        return path[len(data_mount):].lstrip("/")

    # Supprimer le préfixe legacy
    if path.startswith(legacy_prefix + "/"):
        return path[len(legacy_prefix) + 1:]

    if path.startswith(legacy_prefix):
        return path[len(legacy_prefix):].lstrip("/")

    # Déjà un chemin relatif ou autre
    return path


def exists(path: str) -> bool:
    """
    Vérifie si un chemin existe après conversion.

    Args:
        path: Chemin (peut être /nas/, /app/mnt_data/, ou relatif)

    Returns:
        True si le chemin converti existe sur le filesystem
    """
    local_path = to_local_path(path)
    return os.path.exists(local_path)


# Alias au niveau module pour compatibilité legacy (lecture seule)
# ATTENTION: Ces valeurs sont évaluées à l'import, utiliser get_data_mount() pour les cas dynamiques
DATA_MOUNT = get_data_mount()
LEGACY_PREFIX = get_legacy_prefix()
