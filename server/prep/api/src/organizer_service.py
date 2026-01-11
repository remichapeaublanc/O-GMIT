"""
O-GMIT Brique 2 - Organizer Service
====================================
Duplication des photos et sons vers leurs dossiers respectifs.

Les fichiers sont copiés depuis RUSHES/ vers PHOTOS/ ou SOUNDS/
avec une structure miroir identique.

Exemple:
    Source: /PROJECT/RUSHES/2025-12-28/TOM/task/photo.ARW
    Target: /PROJECT/PHOTOS/2025-12-28/TOM/task/photo.ARW

Version: 1.0.0
Date: 2025-12-28
"""

import os
import shutil
import logging
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
from dataclasses import dataclass

from config import get_prep_config
from db import get_db
from db.models import FileClassification

logger = logging.getLogger(__name__)


def makedirs_open(path: str, mode: int = 0o777) -> None:
    """
    Crée un dossier avec permissions ouvertes (0o777).
    Permet la suppression via SMB par l'utilisateur 'remi'.
    """
    if os.path.exists(path):
        return

    parts_to_create = []
    current = path
    while current and not os.path.exists(current):
        parts_to_create.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent

    for dir_path in reversed(parts_to_create):
        try:
            os.mkdir(dir_path)
            os.chmod(dir_path, mode)
        except FileExistsError:
            pass


@dataclass
class OrganizationResult:
    """Resultat de l'organisation d'une tache."""
    task_id: int
    photos_total: int = 0
    photos_organized: int = 0
    photos_errors: int = 0
    sounds_total: int = 0
    sounds_organized: int = 0
    sounds_errors: int = 0
    errors: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []


def get_organized_path(
    source_path: str,
    target_root: str,
    source_marker: str = "RUSHES"
) -> str:
    """
    Genere le chemin de destination en structure miroir.

    Transformation: RUSHES -> PHOTOS ou SOUNDS

    Args:
        source_path: Chemin absolu du fichier source
        target_root: Dossier racine de destination (ex: /app/mnt_data/PHOTOS)
        source_marker: Marqueur dans le chemin source (defaut: RUSHES)

    Returns:
        Chemin absolu de destination

    Example:
        source: /app/mnt_data/PROJECT/RUSHES/2025-12-28/TOM/task/photo.ARW
        target_root: /app/mnt_data/PHOTOS
        result: /app/mnt_data/PROJECT/PHOTOS/2025-12-28/TOM/task/photo.ARW
    """
    source = Path(source_path)
    parts = source.parts

    # Chercher l'index de RUSHES (insensible a la casse)
    rushes_idx = None
    for i, part in enumerate(parts):
        if part.upper() == source_marker.upper():
            rushes_idx = i
            break

    if rushes_idx is None:
        # Fallback: pas de RUSHES trouve, utiliser un chemin simple
        logger.warning(f"'{source_marker}' non trouve dans {source_path}, fallback")
        target_root_path = Path(target_root)
        return str(target_root_path / source.name)

    # Extraire le nom du dossier cible (PHOTOS ou SOUNDS) depuis target_root
    target_folder_name = Path(target_root).name

    # Reconstruire: tout avant RUSHES + PHOTOS/SOUNDS + tout apres RUSHES
    before_rushes = parts[:rushes_idx]
    after_rushes = parts[rushes_idx + 1:]

    # Construire le nouveau chemin
    organized_path = Path(*before_rushes) / target_folder_name / Path(*after_rushes)

    return str(organized_path)


def organize_file(
    source_path: str,
    target_root: str
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Copie un fichier vers sa destination (structure miroir).

    Args:
        source_path: Chemin absolu du fichier source
        target_root: Dossier racine de destination

    Returns:
        Tuple (success, destination_path, error_message)
    """
    if not os.path.exists(source_path):
        return False, None, f"Fichier source non trouve: {source_path}"

    # Calculer le chemin de destination
    dest_path = get_organized_path(source_path, target_root)

    # Verifier si le fichier existe deja
    if os.path.exists(dest_path):
        # Verifier la taille pour s'assurer que c'est le meme fichier
        source_size = os.path.getsize(source_path)
        dest_size = os.path.getsize(dest_path)
        if source_size == dest_size:
            logger.debug(f"Fichier deja present: {dest_path}")
            return True, dest_path, None
        else:
            # Tailles differentes, remplacer
            logger.info(f"Fichier existant avec taille differente, remplacement: {dest_path}")

    # Creer le dossier de destination (permissions ouvertes pour SMB)
    dest_dir = os.path.dirname(dest_path)
    try:
        makedirs_open(dest_dir)
    except OSError as e:
        return False, None, f"Impossible de creer le dossier: {dest_dir} - {e}"

    # Copier le fichier (preserve les metadonnees)
    try:
        shutil.copy2(source_path, dest_path)
        logger.info(f"Fichier copie: {os.path.basename(source_path)} -> {dest_path}")
        return True, dest_path, None
    except (OSError, IOError) as e:
        return False, None, f"Erreur copie: {e}"


def organize_task_files(task_id: int) -> OrganizationResult:
    """
    Organise tous les fichiers AUDIO et PHOTO d'une tache.

    Cette fonction:
    1. Recupere tous les fichiers AUDIO et PHOTO de la tache
    2. Copie chaque fichier vers son dossier respectif (PHOTOS/ ou SOUNDS/)
    3. Met a jour les compteurs dans la tache

    Args:
        task_id: ID de la tache a traiter

    Returns:
        OrganizationResult avec les statistiques
    """
    config = get_prep_config()
    db = get_db()

    result = OrganizationResult(task_id=task_id)

    # Recuperer la tache
    task = db.tasks.get_task(task_id)
    if not task:
        result.errors.append(f"Tache non trouvee: {task_id}")
        return result

    # Recuperer les fichiers de la tache
    files = db.files.get_files_by_task(task_id)

    # Filtrer par classification
    photo_files = [f for f in files if f.classification == FileClassification.PHOTO]
    audio_files = [f for f in files if f.classification == FileClassification.AUDIO]

    result.photos_total = len(photo_files)
    result.sounds_total = len(audio_files)

    logger.info(f"[Task {task_id}] Organisation: {result.photos_total} photos, {result.sounds_total} sons")

    # Organiser les photos
    for file in photo_files:
        success, dest_path, error = organize_file(
            file.absolute_path,
            config.photos_root
        )
        if success:
            result.photos_organized += 1
        else:
            result.photos_errors += 1
            result.errors.append(f"Photo {file.filename}: {error}")

    # Organiser les sons
    for file in audio_files:
        success, dest_path, error = organize_file(
            file.absolute_path,
            config.sounds_root
        )
        if success:
            result.sounds_organized += 1
        else:
            result.sounds_errors += 1
            result.errors.append(f"Audio {file.filename}: {error}")

    # Mettre a jour les compteurs dans la tache
    db.tasks.update_organization_progress(
        task_id=task_id,
        photos_organized=result.photos_organized,
        sounds_organized=result.sounds_organized
    )

    logger.info(
        f"[Task {task_id}] Organisation terminee: "
        f"{result.photos_organized}/{result.photos_total} photos, "
        f"{result.sounds_organized}/{result.sounds_total} sons"
    )

    if result.errors:
        logger.warning(f"[Task {task_id}] Erreurs: {len(result.errors)}")
        for error in result.errors[:5]:  # Max 5 erreurs logguees
            logger.warning(f"  - {error}")

    return result


def get_organization_status(task_id: int) -> Dict[str, Any]:
    """
    Recupere le statut d'organisation d'une tache.

    Args:
        task_id: ID de la tache

    Returns:
        Dict avec les statistiques d'organisation
    """
    config = get_prep_config()
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        return {"error": f"Tache non trouvee: {task_id}"}

    return {
        "task_id": task_id,
        "photos": {
            "total": task.files_photo,
            "organized": task.photos_organized,
            "pending": task.files_photo - task.photos_organized,
            "destination": config.photos_root,
        },
        "sounds": {
            "total": task.files_audio,
            "organized": task.sounds_organized,
            "pending": task.files_audio - task.sounds_organized,
            "destination": config.sounds_root,
        },
        "complete": (
            task.photos_organized >= task.files_photo and
            task.sounds_organized >= task.files_audio
        ),
    }
