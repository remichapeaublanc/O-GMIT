"""
O-GMIT Brique 2 (Prep) - Module de gestion des chemins
v12.1.0 - Compatibilité avec chemins Brique 1 (legacy /nas/ et nouveau /app/mnt_data/)

Ce module gère la conversion des chemins reçus de Brique 1 vers le format
utilisable dans le container Docker de Brique 2.

Mapping:
    - /nas/PROJECT/...          -> /app/mnt_data/PROJECT/...  (legacy)
    - /app/mnt_data/PROJECT/... -> /app/mnt_data/PROJECT/...  (nouveau, inchangé)
    - PROJECT/RUSHES/...        -> /app/mnt_data/PROJECT/RUSHES/...  (relatif)
"""
import os
import logging

logger = logging.getLogger(__name__)

# Point de montage des données dans le container Docker
# Correspond à: /volume1/O-GMIT_Data:/app/mnt_data dans docker-compose.yml
DATA_MOUNT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")

# Préfixe legacy utilisé par Brique 1 avant v12.1
LEGACY_PREFIX = "/nas"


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

    # Déjà au bon format
    if path.startswith(DATA_MOUNT + "/") or path == DATA_MOUNT:
        return path

    # Format legacy /nas/... -> /app/mnt_data/...
    if path.startswith(LEGACY_PREFIX + "/"):
        rel_path = path[len(LEGACY_PREFIX):].lstrip("/")
        converted = os.path.join(DATA_MOUNT, rel_path)
        logger.debug(f"Conversion legacy: {path} -> {converted}")
        return converted

    if path.startswith(LEGACY_PREFIX) and len(path) > len(LEGACY_PREFIX):
        rel_path = path[len(LEGACY_PREFIX):].lstrip("/")
        converted = os.path.join(DATA_MOUNT, rel_path)
        logger.debug(f"Conversion legacy: {path} -> {converted}")
        return converted

    # Chemin relatif -> absolu
    if not path.startswith("/"):
        converted = os.path.join(DATA_MOUNT, path)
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

    # Supprimer le préfixe Docker
    if path.startswith(DATA_MOUNT + "/"):
        return path[len(DATA_MOUNT) + 1:]

    if path.startswith(DATA_MOUNT):
        return path[len(DATA_MOUNT):].lstrip("/")

    # Supprimer le préfixe legacy
    if path.startswith(LEGACY_PREFIX + "/"):
        return path[len(LEGACY_PREFIX) + 1:]

    if path.startswith(LEGACY_PREFIX):
        return path[len(LEGACY_PREFIX):].lstrip("/")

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
