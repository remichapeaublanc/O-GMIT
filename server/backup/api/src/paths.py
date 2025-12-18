"""
O-GMIT - Module de gestion des chemins
======================================
v12.1.0 - Migration vers chemins réels

Ce module centralise toutes les fonctions de manipulation des chemins
pour garantir la cohérence entre les briques et faciliter la migration.

Règles:
- En interne (DB, JSON, logs): utiliser les chemins Docker (/app/mnt_data/...)
- En affichage (UI): masquer le préfixe, afficher PROJECT/RUSHES/...
- Migration: convertir automatiquement les anciens chemins /nas/...
"""

import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Configuration par défaut (sera surchargée par settings.yaml)
DATA_MOUNT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")
LEGACY_PREFIX = "/nas"


def init_from_settings(settings: dict) -> None:
    """
    Initialise les chemins depuis la configuration settings.yaml.
    À appeler au démarrage de l'application.
    """
    global DATA_MOUNT, LEGACY_PREFIX

    paths_config = settings.get("paths", {})
    DATA_MOUNT = paths_config.get("data_mount", DATA_MOUNT)
    LEGACY_PREFIX = paths_config.get("legacy_prefix", LEGACY_PREFIX)

    logger.info(f"[PATHS] Initialisé: DATA_MOUNT={DATA_MOUNT}, LEGACY_PREFIX={LEGACY_PREFIX}")


def to_storage_path(path: str) -> str:
    """
    Convertit un chemin (legacy ou relatif) en chemin de stockage Docker.

    Exemples:
        /nas/PROJECT/RUSHES/... -> /app/mnt_data/PROJECT/RUSHES/...
        PROJECT/RUSHES/...      -> /app/mnt_data/PROJECT/RUSHES/...
        /app/mnt_data/...       -> /app/mnt_data/... (inchangé)
    """
    if not path:
        return ""

    # Déjà au bon format
    if path.startswith(DATA_MOUNT):
        return path

    # Ancien format /nas/...
    if path.startswith(LEGACY_PREFIX + "/"):
        rel_path = path[len(LEGACY_PREFIX):].lstrip("/")
        return os.path.join(DATA_MOUNT, rel_path)

    if path.startswith(LEGACY_PREFIX):
        rel_path = path[len(LEGACY_PREFIX):].lstrip("/")
        return os.path.join(DATA_MOUNT, rel_path)

    # Chemin relatif (sans préfixe)
    if not path.startswith("/"):
        return os.path.join(DATA_MOUNT, path)

    # Autre chemin absolu - retourner tel quel
    return path


def to_display_path(path: str) -> str:
    """
    Convertit un chemin de stockage en chemin d'affichage pour l'UI.
    Masque le préfixe technique pour ne montrer que le chemin projet.

    Exemples:
        /app/mnt_data/PROJECT/RUSHES/... -> PROJECT/RUSHES/...
        /nas/PROJECT/RUSHES/...          -> PROJECT/RUSHES/...
        PROJECT/RUSHES/...               -> PROJECT/RUSHES/... (inchangé)
    """
    if not path:
        return ""

    # Supprimer le préfixe Docker
    if path.startswith(DATA_MOUNT + "/"):
        return path[len(DATA_MOUNT) + 1:]
    if path.startswith(DATA_MOUNT):
        return path[len(DATA_MOUNT):].lstrip("/")

    # Supprimer l'ancien préfixe /nas
    if path.startswith(LEGACY_PREFIX + "/"):
        return path[len(LEGACY_PREFIX) + 1:]
    if path.startswith(LEGACY_PREFIX):
        return path[len(LEGACY_PREFIX):].lstrip("/")

    # Déjà un chemin relatif
    return path


def from_legacy_path(legacy_path: str) -> str:
    """
    Convertit un ancien chemin /nas/... vers le nouveau format /app/mnt_data/...
    Utilisé pour la migration des données existantes.

    Exemples:
        /nas/PROJECT/RUSHES/... -> /app/mnt_data/PROJECT/RUSHES/...
    """
    if not legacy_path:
        return ""

    if legacy_path.startswith(LEGACY_PREFIX + "/"):
        rel_path = legacy_path[len(LEGACY_PREFIX) + 1:]
        return os.path.join(DATA_MOUNT, rel_path)

    if legacy_path.startswith(LEGACY_PREFIX):
        rel_path = legacy_path[len(LEGACY_PREFIX):].lstrip("/")
        return os.path.join(DATA_MOUNT, rel_path)

    return legacy_path


def is_legacy_path(path: str) -> bool:
    """
    Vérifie si un chemin utilise l'ancien format /nas/...
    """
    if not path:
        return False
    return path.startswith(LEGACY_PREFIX + "/") or path == LEGACY_PREFIX


def build_destination_path(project_name: str, shoot_date: str, cadreur: str, crew_type: str = "CREW") -> str:
    """
    Construit le chemin de destination pour un transfert.

    Format: /app/mnt_data/{PROJECT}/RUSHES/{DATE}/{CREW_TYPE}/{CADREUR}

    Args:
        project_name: Nom du projet (ex: DEMO-PROJECT)
        shoot_date: Date de tournage (ex: 2025-12-08)
        cadreur: Nom du cadreur (ex: REMI)
        crew_type: Type d'équipe - "CREW" (Agent macOS) ou "GUESTS" (PWA invités)

    Returns:
        Chemin complet de destination
    """
    return os.path.join(DATA_MOUNT, project_name, "RUSHES", shoot_date, crew_type, cadreur)


def build_final_path(project_name: str, shoot_date: str, cadreur: str, folder_name: str, crew_type: str = "CREW") -> str:
    """
    Construit le chemin final d'un dossier de transfert.

    Format: /app/mnt_data/{PROJECT}/RUSHES/{DATE}/{CREW_TYPE}/{CADREUR}/{FOLDER}

    Args:
        project_name: Nom du projet
        shoot_date: Date de tournage
        cadreur: Nom du cadreur
        folder_name: Nom du dossier (ex: Untitled_01_FX3_REMI_2025-12-08)
        crew_type: Type d'équipe - "CREW" (Agent macOS) ou "GUESTS" (PWA invités)

    Returns:
        Chemin complet final
    """
    return os.path.join(DATA_MOUNT, project_name, "RUSHES", shoot_date, crew_type, cadreur, folder_name)


def get_relative_path(full_path: str) -> str:
    """
    Extrait le chemin relatif depuis un chemin complet.
    Équivalent à to_display_path mais avec un nom plus explicite.
    """
    return to_display_path(full_path)


def normalize_path(path: str) -> str:
    """
    Normalise un chemin en le convertissant au format de stockage.
    Gère automatiquement les anciens formats et les chemins relatifs.
    """
    return to_storage_path(path)
