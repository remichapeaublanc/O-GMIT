"""
O-GMIT Brique 2 - Synchronisation avec Brique 1
=================================================
Récupère les jobs VERIFIED_OK depuis l'API Backup
et crée les tâches de préparation correspondantes.
"""

import os
import httpx
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

import database as db
import paths  # v12.1: Module de conversion des chemins

logger = logging.getLogger(__name__)

# Configuration depuis variables d'environnement
BACKUP_API_URL = os.environ.get("BACKUP_API_URL", "http://ogmit-backup-api:9001")
BACKUP_API_TOKEN = os.environ.get("BACKUP_API_TOKEN", "")
SYNC_TIMEOUT = int(os.environ.get("SYNC_TIMEOUT", "10"))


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
    url = f"{BACKUP_API_URL}/api/state"
    headers = {}

    if BACKUP_API_TOKEN:
        headers["X-API-Token"] = BACKUP_API_TOKEN

    try:
        async with httpx.AsyncClient(timeout=SYNC_TIMEOUT) as client:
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
        logger.warning(f"Impossible de se connecter à Brique 1: {BACKUP_API_URL}")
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
    url = f"{BACKUP_API_URL}/api/jobs/{job_id}"
    headers = {}

    if BACKUP_API_TOKEN:
        headers["X-API-Token"] = BACKUP_API_TOKEN

    try:
        async with httpx.AsyncClient(timeout=SYNC_TIMEOUT) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()

    except Exception as e:
        logger.error(f"Erreur récupération job {job_id}: {e}")
        return None


def sync_job_to_task(job: Dict[str, Any]) -> Optional[str]:
    """
    Convertit un job Brique 1 en tâche Brique 2.

    Args:
        job: Données du job Brique 1

    Returns:
        ID de la tâche créée ou None si déjà existante
    """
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
    # Note: Les noms de champs peuvent varier selon l'API Brique 1
    # IMPORTANT: final_path contient le chemin complet avec le nom du dossier caméra
    # destination_path est le dossier parent (niveau opérateur) - ne contient pas les fichiers
    raw_path = job.get("final_path") or job.get("destination_path") or job.get("dest_path")
    operator_name = job.get("operator_name") or job.get("operator")
    camera_name = job.get("camera_name") or job.get("camera")
    shoot_date = job.get("shoot_date")
    backup_date = job.get("completed_at") or job.get("created_at")
    agent_token = job.get("device_id") or job.get("agent_token")

    if not raw_path:
        logger.warning(f"Job {job_id} sans chemin destination, ignoré")
        return None

    # v12.1: Convertir le chemin Brique 1 vers le format local Docker
    # Gère les formats legacy (/nas/...) et nouveau (/app/mnt_data/...)
    source_path = paths.to_local_path(raw_path)
    if source_path != raw_path:
        logger.info(f"Job {job_id}: chemin converti {raw_path} -> {source_path}")

    # Créer la tâche
    # Note: db.create_task() n'accepte pas backup_date et agent_token
    # Ces infos sont déjà stockées dans le job Brique 1, pas besoin de les dupliquer
    task_id = db.create_task(
        source_path=source_path,
        source_type="backup",  # Indique que ça vient de Brique 1
        job_id=job_id,
        operator_name=operator_name,
        camera_name=camera_name,
        shoot_date=shoot_date,
        priority=1,  # Priorité normale
    )

    logger.info(f"Tâche créée: {task_id} depuis job {job_id} ({operator_name}/{camera_name})")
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
    priority: int = 1,
) -> str:
    """
    Crée une tâche manuelle (mode sans Brique 1).

    Args:
        source_path: Chemin du dossier source
        operator_name: Nom du cadreur
        camera_name: Nom de la caméra
        shoot_date: Date de tournage
        priority: Niveau de priorité

    Returns:
        ID de la tâche créée
    """
    task_id = db.create_task(
        source_path=source_path,
        job_id=None,  # Pas de lien avec Brique 1
        operator_name=operator_name,
        camera_name=camera_name,
        shoot_date=shoot_date,
        backup_date=datetime.now().isoformat(),
        agent_token=None,
        priority=priority,
    )

    logger.info(f"Tâche manuelle créée: {task_id} ({source_path})")
    return task_id


async def check_backup_api_health() -> Dict[str, Any]:
    """
    Vérifie si l'API Brique 1 est accessible.

    Returns:
        Statut de l'API
    """
    url = f"{BACKUP_API_URL}/api/health"

    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()

            return {
                "available": True,
                "url": BACKUP_API_URL,
                "status": data.get("status", "unknown"),
                "version": data.get("version", "unknown"),
            }

    except httpx.ConnectError:
        return {
            "available": False,
            "url": BACKUP_API_URL,
            "error": "Connection refused",
        }
    except Exception as e:
        return {
            "available": False,
            "url": BACKUP_API_URL,
            "error": str(e),
        }
