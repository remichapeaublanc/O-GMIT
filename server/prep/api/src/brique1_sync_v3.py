"""
O-GMIT Brique 2 - Synchronisation avec Brique 1 (v3)
====================================================
Récupère les jobs VERIFIED_OK depuis l'API Backup
et crée les tâches de préparation correspondantes.

Version 3: Utilise la nouvelle architecture DatabaseManager.

Configuration: Voir /shared/config/settings.yaml section "prep.backup_api"
"""

import httpx
import logging
import re
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path

from db import get_db, TaskStatus
from config import get_prep_config

logger = logging.getLogger(__name__)


class Brique1SyncError(Exception):
    """Erreur de synchronisation avec Brique 1"""
    pass


class B1SyncConfig:
    """
    Configuration pour la synchronisation B1.

    Utilise get_prep_config() pour les valeurs centralisées,
    avec fallback sur variables d'environnement.
    """

    def __init__(self):
        prep_config = get_prep_config()

        # URL et timeout depuis config centralisée
        self.backup_api_url = prep_config.backup_api_url
        self.backup_api_timeout = float(prep_config.backup_api_timeout)

        # Token API (pas dans PrepConfig, reste en env)
        self.backup_api_token = os.environ.get("BACKUP_API_TOKEN", "")

        # Priorité depuis config centralisée
        self.default_priority = prep_config.default_priority

        # Mount point pour conversion de chemins
        self.data_mount = prep_config.data_mount


def get_sync_config() -> B1SyncConfig:
    """Retourne la configuration de sync."""
    return B1SyncConfig()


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
    config = get_sync_config()
    url = f"{config.backup_api_url}/api/state"
    headers = {}

    if config.backup_api_token:
        headers["X-API-Token"] = config.backup_api_token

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

            logger.info(
                f"Récupéré {len(verified_jobs)} jobs VERIFIED_OK "
                f"depuis Brique 1 (sur {len(all_jobs)} total)"
            )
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
    config = get_sync_config()
    url = f"{config.backup_api_url}/api/jobs/{job_id}"
    headers = {}

    if config.backup_api_token:
        headers["X-API-Token"] = config.backup_api_token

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
        Dict avec operator_name, camera_name, shoot_date, project_name (peuvent être None)
    """
    result = {
        "operator_name": None,
        "camera_name": None,
        "shoot_date": None,
        "project_name": None,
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

        # Chercher le nom du projet (dossier parent de RUSHES)
        if rushes_idx and rushes_idx > 0:
            result["project_name"] = parts[rushes_idx - 1]

        # Extraire depuis le nom du dossier final
        folder_name = parts[-1] if parts else ""
        # Pattern: Untitled_01_FX3_REMI_2025-12-09 ou similaire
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


def to_local_path(raw_path: str, data_mount: Optional[str] = None) -> str:
    """
    Convertit un chemin B1 vers le format local Docker.

    B1 utilise /volume1/... (NAS), Docker monte en data_mount (défaut /app/mnt_data/...).

    Args:
        raw_path: Chemin brut depuis B1
        data_mount: Point de montage Docker. Si None, utilise config.

    Returns:
        Chemin converti pour Docker
    """
    if not raw_path:
        return raw_path

    # Récupérer le mount point depuis config si non fourni
    if data_mount is None:
        data_mount = get_prep_config().data_mount

    # S'assurer que data_mount se termine par /
    if not data_mount.endswith("/"):
        data_mount = data_mount + "/"

    # Préfixes NAS connus à convertir
    nas_prefixes = [
        "/volume1/O-GMIT_Server/",  # Chemin NAS Synology
        "/Volumes/O-GMIT_Server/",  # Chemin macOS mount
    ]

    for nas_prefix in nas_prefixes:
        if raw_path.startswith(nas_prefix):
            return raw_path.replace(nas_prefix, data_mount, 1)

    return raw_path


def sync_job_to_task(job: Dict[str, Any]) -> Optional[int]:
    """
    Convertit un job Brique 1 en tâche Brique 2 (v3).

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
    db = get_db()
    job_id = job.get("id") or job.get("job_id")

    if not job_id:
        logger.warning("Job sans ID, ignoré")
        return None

    # Vérifier si cette tâche existe déjà (via b1_job_id)
    existing = db.tasks.get_task_by_b1_job_id(job_id)
    if existing:
        logger.debug(f"Tâche déjà existante pour job {job_id}")
        return None

    # Extraire les informations du job
    raw_path = job.get("final_path") or job.get("destination_path") or job.get("dest_path")

    # Récupérer les valeurs de l'API B1
    operator_name = job.get("cadreur") or job.get("operator_name") or job.get("operator")
    camera_name = job.get("camera") or job.get("camera_name")
    shoot_date = job.get("shoot_date")
    project_name = job.get("project_name")

    # Infos fichiers depuis B1
    # Pour les jobs DELTA, utiliser transferred_files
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
        if not project_name:
            project_name = path_info["project_name"]

    if not raw_path:
        logger.warning(f"Job {job_id} sans chemin destination, ignoré")
        return None

    # Convertir le chemin vers format Docker
    source_path = to_local_path(raw_path)
    if source_path != raw_path:
        logger.debug(f"Job {job_id}: chemin converti {raw_path} -> {source_path}")

    # Générer une signature unique pour ce job
    b1_signature = f"b1_{job_id}_{job.get('created_at', '')}"

    # Date de tournage par défaut
    if not shoot_date:
        shoot_date = datetime.now().strftime("%Y-%m-%d")

    # Projet par défaut
    if not project_name:
        project_name = "UNKNOWN_PROJECT"

    # Créer la tâche avec toutes les infos B1
    # v4.1: Récupérer la config priorités pour calcul initial correct
    priority_config = db.queues.get_priority_config()

    try:
        task_id = db.tasks.create_task(
            b1_job_id=job_id,
            b1_signature=b1_signature,
            project_name=project_name,
            shoot_date=shoot_date,
            source_path=source_path,
            operator_name=operator_name,
            camera_name=camera_name,
            card_label=job.get("card_label") or job.get("source_name"),
            b1_expected_files=expected_files,
            b1_expected_size=expected_size,
            priority_config=priority_config,
        )

        logger.info(
            f"Tâche créée: {task_id} depuis job {job_id} "
            f"({operator_name}/{camera_name}, {expected_files} fichiers attendus) -> READY"
        )
        return task_id

    except Exception as e:
        logger.error(f"Erreur création tâche pour job {job_id}: {e}")
        return None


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


async def check_backup_api_health() -> Dict[str, Any]:
    """
    Vérifie si l'API Brique 1 est accessible.

    Returns:
        Statut de l'API
    """
    config = get_sync_config()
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


def create_task_from_folder(source_path: str) -> Optional[int]:
    """
    Crée une tâche depuis un dossier sélectionné manuellement.

    Extrait automatiquement les métadonnées depuis le chemin du dossier.

    Args:
        source_path: Chemin du dossier source

    Returns:
        ID de la tâche créée ou None si erreur
    """
    db = get_db()

    if not source_path:
        logger.error("source_path vide")
        return None

    # Extraire les infos depuis le chemin
    path_info = extract_info_from_path(source_path)

    # Générer une signature unique
    import hashlib
    sig_base = f"manual_{source_path}_{datetime.now().isoformat()}"
    b1_signature = hashlib.sha256(sig_base.encode()).hexdigest()[:16]

    # v4.1: Récupérer la config priorités pour calcul initial correct
    priority_config = db.queues.get_priority_config()

    try:
        task_id = db.tasks.create_task(
            b1_job_id=None,  # Pas de lien avec B1
            b1_signature=b1_signature,
            project_name=path_info.get("project_name") or "MANUAL_TASK",
            shoot_date=path_info.get("shoot_date") or datetime.now().strftime("%Y-%m-%d"),
            source_path=source_path,
            operator_name=path_info.get("operator_name"),
            camera_name=path_info.get("camera_name"),
            card_label=None,
            b1_expected_files=0,
            b1_expected_size=0,
            priority_config=priority_config,
        )

        logger.info(
            f"Tâche manuelle créée depuis dossier: {task_id} "
            f"(op={path_info.get('operator_name')}, cam={path_info.get('camera_name')}) -> READY"
        )
        return task_id

    except Exception as e:
        logger.error(f"Erreur création tâche manuelle: {e}")
        return None
