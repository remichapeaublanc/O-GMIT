"""
O-GMIT Brique 2 - Synchronisation avec Brique 1
=================================================
Récupère les jobs VERIFIED_OK depuis l'API Backup
et crée les tâches de préparation correspondantes.

Configuration: Voir /shared/config/settings.yaml section "prep.backup_api"
"""

import httpx
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

import database as db
import paths  # v12.1: Module de conversion des chemins
from config import get_prep_config

logger = logging.getLogger(__name__)


class Brique1SyncError(Exception):
    """Erreur de synchronisation avec Brique 1"""
    pass


async def fetch_verified_jobs() -> List[Dict[str, Any]]:
    """
    Récupère tous les jobs VERIFIED_OK depuis l'API Brique 1.

    L'API Brique 1 utilise /api/state qui retourne:
    {
        "jobs": [...],
        "archived_jobs": [...],
        ...
    }

    Returns:
        Liste des jobs avec statut VERIFIED_OK
    """
    config = get_prep_config()
    url = f"{config.backup_api_url}/api/state"
    headers = {}

    # Token d'authentification (optionnel, depuis env pour sécurité)
    import os
    backup_token = os.environ.get("BACKUP_API_TOKEN", "")
    if backup_token:
        headers["X-API-Token"] = backup_token

    try:
        async with httpx.AsyncClient(timeout=config.backup_api_timeout) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()

            data = response.json()

            # Récupérer les jobs actifs et archivés
            active_jobs = data.get("jobs", [])
            archived_jobs = data.get("archived_jobs", [])
            all_jobs = active_jobs + archived_jobs

            # Filtrer uniquement les VERIFIED_OK
            verified_jobs = [
                job for job in all_jobs
                if job.get("status") == "VERIFIED_OK"
            ]

            logger.info(f"Récupéré {len(verified_jobs)} jobs VERIFIED_OK depuis Brique 1 (sur {len(all_jobs)} total)")
            return verified_jobs

    except httpx.ConnectError:
        logger.warning(f"Impossible de se connecter à Brique 1: {config.backup_api_url}")
        return []
    except httpx.HTTPStatusError as e:
        logger.error(f"Erreur HTTP Brique 1: {e.response.status_code}")
        return []
    except Exception as e:
        logger.error(f"Erreur sync Brique 1: {e}")
        return []


async def fetch_job_details(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Récupère les détails d'un job spécifique depuis Brique 1.

    Args:
        job_id: ID du job

    Returns:
        Détails du job ou None
    """
    config = get_prep_config()
    url = f"{config.backup_api_url}/api/jobs/{job_id}"
    headers = {}

    import os
    backup_token = os.environ.get("BACKUP_API_TOKEN", "")
    if backup_token:
        headers["X-API-Token"] = backup_token

    try:
        async with httpx.AsyncClient(timeout=config.backup_api_timeout) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()

    except Exception as e:
        logger.error(f"Erreur récupération job {job_id}: {e}")
        return None


def extract_info_from_path(path: str) -> Dict[str, Optional[str]]:
    """
    Extrait les métadonnées depuis le chemin du dossier.

    Pattern attendu: ...RUSHES/{date}/{operator}/{folder_name}
    Folder pattern: {seq}_{camera}_{operator}_{date}

    Args:
        path: Chemin complet du dossier

    Returns:
        Dict avec operator_name, camera_name, shoot_date (peuvent être None)
    """
    import re
    from pathlib import Path

    result = {
        "operator_name": None,
        "camera_name": None,
        "shoot_date": None,
    }

    if not path:
        return result

    parts = Path(path).parts

    # Chercher RUSHES dans le chemin
    try:
        rushes_idx = None
        for i, part in enumerate(parts):
            if part.upper() == "RUSHES":
                rushes_idx = i
                break

        if rushes_idx is not None and len(parts) > rushes_idx + 2:
            # Pattern: RUSHES / date / operator / folder_name
            potential_date = parts[rushes_idx + 1]
            potential_operator = parts[rushes_idx + 2]

            # Valider la date (format YYYY-MM-DD)
            if re.match(r"^\d{4}-\d{2}-\d{2}$", potential_date):
                result["shoot_date"] = potential_date

            # L'opérateur est le dossier après la date (ex: REMI, TOM)
            if potential_operator and not potential_operator.startswith("Untitled"):
                result["operator_name"] = potential_operator

        # Extraire depuis le nom du dossier final
        folder_name = parts[-1] if parts else ""
        # Pattern: Untitled_01_FX3_REMI_2025-12-09 ou similaire
        # Ou: {seq}_{camera}_{operator}_{date}
        folder_match = re.match(
            r"^(?:Untitled_)?(\d+)_([A-Z0-9]+)_([A-Za-z]+)_(\d{4}-\d{2}-\d{2})$",
            folder_name
        )
        if folder_match:
            _, camera, operator, date = folder_match.groups()
            if not result["camera_name"]:
                result["camera_name"] = camera
            if not result["operator_name"]:
                result["operator_name"] = operator
            if not result["shoot_date"]:
                result["shoot_date"] = date

    except Exception as e:
        logger.debug(f"Erreur extraction info depuis chemin {path}: {e}")

    return result


def sync_job_to_task(job: Dict[str, Any]) -> Optional[str]:
    """
    Convertit un job Brique 1 en tâche Brique 2.

    Récupère le maximum d'informations depuis B1:
    - cadreur (operator_name)
    - camera
    - shoot_date
    - project_name
    - total_files (expected_files)
    - total_size (expected_size)

    Args:
        job: Données du job Brique 1

    Returns:
        ID de la tâche créée ou None si déjà existante
    """
    config = get_prep_config()
    job_id = job.get("id") or job.get("job_id")

    if not job_id:
        logger.warning("Job sans ID, ignoré")
        return None

    # Vérifier si cette tâche existe déjà
    existing = db.get_task_by_job_id(job_id)
    if existing:
        logger.debug(f"Tâche déjà existante pour job {job_id}")
        return None

    # Extraire les informations du job
    # IMPORTANT: final_path contient le chemin complet avec le nom du dossier caméra
    # destination_path est le dossier parent (niveau opérateur) - ne contient pas les fichiers
    raw_path = job.get("final_path") or job.get("destination_path") or job.get("dest_path")

    # Récupérer les valeurs de l'API B1
    # B1 utilise "cadreur" pour le nom du cadreur
    operator_name = job.get("cadreur") or job.get("operator_name") or job.get("operator")
    camera_name = job.get("camera") or job.get("camera_name")
    shoot_date = job.get("shoot_date")
    project_name = job.get("project_name")

    # Infos fichiers depuis B1
    # v12.6: Pour les jobs DELTA, utiliser transferred_files (fichiers réellement copiés)
    # car total_files représente le total de la carte, pas les fichiers dans le dossier
    if job.get("delta_mode"):
        expected_files = job.get("transferred_files", 0) or job.get("total_files", 0) or 0
        expected_size = job.get("transferred_size", 0) or job.get("total_size", 0) or 0
    else:
        expected_files = job.get("total_files", 0) or 0
        expected_size = job.get("total_size", 0) or 0

    # Si métadonnées manquantes, extraire depuis le chemin
    if raw_path and (not operator_name or not camera_name or not shoot_date):
        path_info = extract_info_from_path(raw_path)
        if not operator_name:
            operator_name = path_info["operator_name"]
        if not camera_name:
            camera_name = path_info["camera_name"]
        if not shoot_date:
            shoot_date = path_info["shoot_date"]

    if not raw_path:
        logger.warning(f"Job {job_id} sans chemin destination, ignoré")
        return None

    # v12.1: Convertir le chemin Brique 1 vers le format local Docker
    source_path = paths.to_local_path(raw_path)
    if source_path != raw_path:
        logger.debug(f"Job {job_id}: chemin converti {raw_path} -> {source_path}")

    # Créer la tâche avec toutes les infos B1
    task_id = db.create_task(
        source_path=source_path,
        source_type="backup",
        job_id=job_id,
        operator_name=operator_name,
        camera_name=camera_name,
        shoot_date=shoot_date,
        project_name=project_name,
        expected_files=expected_files,
        expected_size=expected_size,
        priority=config.default_priority,
    )

    # Workflow manuel: passer en SYNCED pour attendre action utilisateur
    db.update_task_status(task_id, "SYNCED")

    logger.info(
        f"Tâche créée: {task_id} depuis job {job_id} "
        f"({operator_name}/{camera_name}, {expected_files} fichiers attendus) -> SYNCED"
    )
    return task_id


async def sync_all_verified_jobs() -> Dict[str, Any]:
    """
    Synchronise tous les jobs VERIFIED_OK vers des tâches Brique 2.

    Returns:
        Rapport de synchronisation
    """
    jobs = await fetch_verified_jobs()

    created = 0
    skipped = 0
    errors = 0

    for job in jobs:
        try:
            task_id = sync_job_to_task(job)
            if task_id:
                created += 1
            else:
                skipped += 1
        except Exception as e:
            logger.error(f"Erreur sync job {job.get('id')}: {e}")
            errors += 1

    report = {
        "timestamp": datetime.now().isoformat(),
        "total_verified_jobs": len(jobs),
        "tasks_created": created,
        "tasks_skipped": skipped,
        "errors": errors,
    }

    logger.info(f"Sync terminée: {created} créées, {skipped} ignorées, {errors} erreurs")
    return report


def create_manual_task(
    source_path: str,
    operator_name: Optional[str] = None,
    camera_name: Optional[str] = None,
    shoot_date: Optional[str] = None,
    priority: Optional[int] = None,
) -> str:
    """
    Crée une tâche manuelle (mode sans Brique 1).

    Args:
        source_path: Chemin du dossier source
        operator_name: Nom du cadreur
        camera_name: Nom de la caméra
        shoot_date: Date de tournage
        priority: Niveau de priorité (utilise config si non spécifié)

    Returns:
        ID de la tâche créée
    """
    config = get_prep_config()

    task_id = db.create_task(
        source_path=source_path,
        job_id=None,  # Pas de lien avec Brique 1
        operator_name=operator_name,
        camera_name=camera_name,
        shoot_date=shoot_date,
        backup_date=datetime.now().isoformat(),
        agent_token=None,
        priority=priority if priority is not None else config.default_priority,
    )

    logger.info(f"Tâche manuelle créée: {task_id} ({source_path})")
    return task_id


async def check_backup_api_health() -> Dict[str, Any]:
    """
    Vérifie si l'API Brique 1 est accessible.

    Returns:
        Statut de l'API
    """
    config = get_prep_config()
    url = f"{config.backup_api_url}/api/health"

    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()

            return {
                "available": True,
                "url": config.backup_api_url,
                "status": data.get("status", "unknown"),
                "version": data.get("version", "unknown"),
            }

    except httpx.ConnectError:
        return {
            "available": False,
            "url": config.backup_api_url,
            "error": "Connection refused",
        }
    except Exception as e:
        return {
            "available": False,
            "url": config.backup_api_url,
            "error": str(e),
        }


def create_task_from_folder(source_path: str) -> Optional[str]:
    """
    Crée une tâche depuis un dossier sélectionné manuellement.

    Extrait automatiquement les métadonnées depuis le chemin du dossier:
    - operator_name (cadreur)
    - camera_name
    - shoot_date

    Cette fonction est utilisée par le sélecteur de dossier dans le dashboard
    pour créer des tâches sans passer par B1.

    Args:
        source_path: Chemin du dossier source

    Returns:
        ID de la tâche créée ou None si erreur
    """
    import os
    from pathlib import Path

    if not source_path:
        logger.error("source_path vide")
        return None

    # Vérifier si le dossier existe (si accessible depuis l'API)
    # Note: en Docker, le chemin peut être différent du chemin local

    # Extraire les infos depuis le chemin
    path_info = extract_info_from_path(source_path)

    config = get_prep_config()

    # Créer la tâche
    task_id = db.create_task(
        source_path=source_path,
        source_type="manual",
        job_id=None,  # Pas de lien avec B1
        operator_name=path_info.get("operator_name"),
        camera_name=path_info.get("camera_name"),
        shoot_date=path_info.get("shoot_date"),
        priority=config.default_priority,
    )

    # Passer en SYNCED pour le workflow
    db.update_task_status(task_id, "SYNCED")

    logger.info(
        f"Tâche manuelle créée depuis dossier: {task_id} "
        f"(op={path_info.get('operator_name')}, cam={path_info.get('camera_name')}) -> SYNCED"
    )
    return task_id
