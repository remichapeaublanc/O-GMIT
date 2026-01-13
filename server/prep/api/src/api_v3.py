"""
O-GMIT B2 Prep - API Router
============================
Routeur API principal utilisant l'architecture 3 bases de données.

Version: 3.2.0
Date: 2025-12-28

v3.2.0: Notification B1 via EventBus pour PROXY_READY/FAILED

Endpoints:
    /api/tasks           - CRUD tâches (protégé par token)
    /api/workers         - Gestion workers (protégé par token)
    /api/config          - Configuration pipeline (protégé par token)
    /api/files           - Fichiers et proxies (protégé par token)

Authentification:
    - Routes publiques: /api/health, /api/stats (monitoring)
    - Routes protégées: toutes les autres (X-API-Token requis)
    - Routes admin: /debug/reset, kill-ffmpeg, delete tasks (admin requis)
"""

import os
import sys
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException, Query, Depends, Body
from pydantic import BaseModel, Field

from version import __version__

# =============================================================================
# EVENTBUS INTEGRATION (v3.2.0)
# =============================================================================
_eventbus_available = False
_eventbus = None

def _init_eventbus():
    """Initialise l'EventBus si disponible."""
    global _eventbus_available, _eventbus

    shared_path = "/app/mnt_shared"
    if shared_path not in sys.path:
        sys.path.insert(0, shared_path)

    try:
        from messaging import get_event_bus
        _eventbus = get_event_bus()
        _eventbus_available = True
        logging.getLogger(__name__).info("EventBus initialisé pour notifications B1 (api_v3)")
    except ImportError as e:
        logging.getLogger(__name__).debug(f"Module messaging non disponible: {e}")
        _eventbus_available = False
    except Exception as e:
        logging.getLogger(__name__).error(f"Erreur init EventBus: {e}")
        _eventbus_available = False

# Initialiser au chargement du module
_init_eventbus()

from db import (
    get_db,
    TaskStatus,
    PipelineMode,
    WorkerStatus,
    FileClassification,
)
from auth import verify_token, verify_token_optional, require_admin, check_permission

logger = logging.getLogger(__name__)

# Router FastAPI - préfixe /api (plus de /v3)
router = APIRouter(prefix="/api", tags=["api"])


# =============================================================================
# MODÈLES PYDANTIC
# =============================================================================

class TaskCreate(BaseModel):
    """Création de tâche depuis B1."""
    b1_job_id: str
    b1_signature: str
    project_name: str
    shoot_date: str
    source_path: str
    operator_name: Optional[str] = None
    camera_name: Optional[str] = None
    card_label: Optional[str] = None
    b1_expected_files: int = 0
    b1_expected_size: int = 0


class TaskResponse(BaseModel):
    """Réponse tâche."""
    id: int
    b1_job_id: str
    b1_signature: str
    project_name: str
    shoot_date: str
    source_path: str
    operator_name: Optional[str]
    camera_name: Optional[str]
    status: str
    files_total: int
    files_video_master: int
    proxies_total: int
    proxies_completed: int
    proxies_failed: int
    assigned_worker_id: Optional[int]
    created_at: str
    updated_at: str


class ConfigUpdate(BaseModel):
    """Mise à jour configuration."""
    pipeline_mode: Optional[str] = None
    global_pause: Optional[bool] = None
    active_workers_count: Optional[int] = Field(None, ge=1, le=3)
    active_ffmpeg_profile: Optional[str] = None


class WorkerProgressUpdate(BaseModel):
    """Mise à jour progression worker."""
    percent: float = Field(ge=0, le=100)
    speed: float = Field(ge=0)
    eta_seconds: int = Field(ge=0)
    file_name: Optional[str] = None


class ScanProgress(BaseModel):
    """Progression du scan."""
    task_id: int
    current: int
    total: int


class ScanResult(BaseModel):
    """Résultat du scan (format unifié)."""
    task_id: int
    # Format API: liste simple de fichiers
    files: Optional[List[Dict[str, Any]]] = None
    # Format worker-meta: listes par catégorie
    source_path: Optional[str] = None
    video_masters: Optional[List[Dict[str, Any]]] = None
    camera_proxies: Optional[List[Dict[str, Any]]] = None
    video_unknown: Optional[List[Dict[str, Any]]] = None
    audio_files: Optional[List[Dict[str, Any]]] = None
    photo_files: Optional[List[Dict[str, Any]]] = None
    symbiotes: Optional[List[Dict[str, Any]]] = None
    system_files: Optional[List[Dict[str, Any]]] = None
    unknown_files: Optional[List[Dict[str, Any]]] = None  # Fichiers non classifiés
    total_scanned: Optional[int] = None
    total_size_bytes: Optional[int] = None
    scan_errors: Optional[List[str]] = None
    error: Optional[str] = None


class ProxyResult(BaseModel):
    """Résultat génération proxy."""
    file_id: int
    success: bool
    proxy_size: Optional[int] = None
    duration_ms: Optional[int] = None
    speed: Optional[float] = None
    error: Optional[str] = None
    worker_id: Optional[int] = None  # v4.0: ID du worker qui a généré le proxy


# =============================================================================
# HEALTH & INFO
# =============================================================================

@router.get("/health")
async def health():
    """Health check."""
    return {
        "status": "ok",
        "version": __version__,
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/system/stats")
async def get_system_stats():
    """
    Statistiques système (CPU, GPU, espace disque, températures, réseau).

    v4.3: Ajout températures et stats réseau.
    Lit les stats depuis le fichier JSON généré par le daemon host.
    Ce fichier est mis à jour toutes les 5 secondes par system_stats_daemon.sh.
    """
    import json
    from pathlib import Path

    stats_file = Path("/app/data/system_stats.json")

    try:
        if stats_file.exists():
            with open(stats_file, "r") as f:
                data = json.load(f)
            return {
                "status": "ok",
                "cpu_percent": data.get("cpu_percent", 0),
                "gpu_percent": data.get("gpu_percent", 0),
                "disk_used_bytes": data.get("disk_used_bytes", 0),
                "disk_total_bytes": data.get("disk_total_bytes", 0),
                # v4.3: Températures
                "temp_cpu": data.get("temp_cpu"),
                "temp_mb": data.get("temp_mb"),
                "temp_nvme": data.get("temp_nvme"),
                # v4.3: Réseau (bytes cumulés depuis boot)
                "net_rx_bytes": data.get("net_rx_bytes", 0),
                "net_tx_bytes": data.get("net_tx_bytes", 0),
                # v4.3: Débit réseau instantané (bytes/s)
                "net_rx_speed": data.get("net_rx_speed", 0),
                "net_tx_speed": data.get("net_tx_speed", 0),
                "timestamp": data.get("timestamp"),
            }
        else:
            # Fallback: stats de base depuis /proc/loadavg
            loadavg = open("/proc/loadavg").read().split()
            load1 = float(loadavg[0])
            # Nombre de CPUs
            num_cpus = os.cpu_count() or 1
            cpu_percent = (load1 / num_cpus) * 100

            return {
                "status": "partial",
                "cpu_percent": round(cpu_percent, 1),
                "gpu_percent": None,
                "disk_used_bytes": None,
                "disk_total_bytes": None,
                "temp_cpu": None,
                "temp_mb": None,
                "temp_nvme": None,
                "net_rx_bytes": None,
                "net_tx_bytes": None,
                "net_rx_speed": None,
                "net_tx_speed": None,
                "timestamp": datetime.utcnow().isoformat(),
                "message": "Stats file not found, using fallback"
            }
    except Exception as e:
        logger.error(f"Error reading system stats: {e}")
        return {
            "status": "error",
            "cpu_percent": None,
            "gpu_percent": None,
            "disk_used_bytes": None,
            "disk_total_bytes": None,
            "temp_cpu": None,
            "temp_mb": None,
            "temp_nvme": None,
            "net_rx_bytes": None,
            "net_tx_bytes": None,
            "net_rx_speed": None,
            "net_tx_speed": None,
            "error": str(e)
        }


@router.get("/stats")
async def get_stats():
    """Statistiques combinées."""
    db = get_db()
    return db.get_combined_stats()


# =============================================================================
# TÂCHES
# =============================================================================

@router.get("/tasks")
async def list_tasks(
    status: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    token_info: Dict = Depends(verify_token)
):
    """Liste les tâches. Nécessite authentification."""
    db = get_db()

    if status:
        try:
            task_status = TaskStatus(status)
            tasks = db.tasks.get_tasks_by_status(task_status)
        except ValueError:
            raise HTTPException(400, f"Invalid status: {status}")
    else:
        tasks = db.tasks.get_all_tasks()

    return {
        "tasks": [_task_to_dict(t) for t in tasks[:limit]],
        "total": len(tasks)
    }


@router.get("/tasks/{task_id}")
async def get_task(task_id: int, token_info: Dict = Depends(verify_token)):
    """Récupère une tâche. Nécessite authentification."""
    db = get_db()
    task = db.tasks.get_task(task_id)

    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    return _task_to_dict(task)


@router.post("/tasks")
async def create_task(data: TaskCreate, token_info: Dict = Depends(verify_token)):
    """Crée une nouvelle tâche. Nécessite authentification. v4.1: Calcul priorité auto."""
    db = get_db()

    # Vérifier si la tâche existe déjà
    if db.tasks.task_exists_by_signature(data.b1_signature):
        existing = db.tasks.get_task_by_b1_job_id(data.b1_job_id)
        return {
            "status": "exists",
            "task_id": existing.id if existing else None,
            "message": "Task already exists"
        }

    # v4.1: Récupérer config priorités pour calcul initial
    priority_config = db.queues.get_priority_config()

    task_id = db.tasks.create_task(
        b1_job_id=data.b1_job_id,
        b1_signature=data.b1_signature,
        project_name=data.project_name,
        shoot_date=data.shoot_date,
        source_path=data.source_path,
        operator_name=data.operator_name,
        camera_name=data.camera_name,
        card_label=data.card_label,
        b1_expected_files=data.b1_expected_files,
        b1_expected_size=data.b1_expected_size,
        priority_config=priority_config,
    )

    return {
        "status": "created",
        "task_id": task_id,
        "message": "Task created successfully"
    }


@router.post("/tasks/{task_id}/scan")
async def start_scan(task_id: int, token_info: Dict = Depends(verify_token)):
    """
    Démarre le scan d'une tâche. Nécessite authentification.

    Accepte les tâches en READY ou ERROR (pour relancer après erreur).
    """
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    # Autoriser READY ou ERROR (pour relancer)
    if task.status not in (TaskStatus.READY, TaskStatus.ERROR):
        raise HTTPException(400, f"Task not in READY or ERROR status: {task.status.value}")

    # Si ERROR, remettre en READY d'abord
    if task.status == TaskStatus.ERROR:
        # IMPORTANT: Nettoyer l'assignation worker au cas où
        db.tasks.clear_assignment(task_id)
        db.update_task_status(task_id, TaskStatus.READY, message="Reset for rescan")

    if db.tasks.start_scan(task_id):
        return {"status": "scanning", "message": "Scan started"}
    else:
        raise HTTPException(500, "Failed to start scan")


@router.post("/tasks/{task_id}/queue")
async def queue_for_proxy(task_id: int, token_info: Dict = Depends(verify_token)):
    """
    Met une tâche en queue pour génération proxy. Nécessite authentification.

    Accepte les tâches en SCANNED ou ERROR (pour relancer après erreur).
    """
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    # Autoriser SCANNED ou ERROR (pour relancer)
    if task.status not in (TaskStatus.SCANNED, TaskStatus.ERROR):
        raise HTTPException(400, f"Task not in SCANNED or ERROR status: {task.status.value}")

    # Si ERROR, remettre en SCANNED d'abord (pour que queue_for_proxy fonctionne)
    if task.status == TaskStatus.ERROR:
        # Vérifier que la tâche a des fichiers vidéo (a été scannée avant l'erreur)
        if task.files_video_master == 0:
            raise HTTPException(400, "Task has no video files to proxy. Please scan first.")
        # IMPORTANT: Nettoyer l'assignation worker pour permettre le claim
        db.tasks.clear_assignment(task_id)
        db.update_task_status(task_id, TaskStatus.SCANNED, message="Reset for re-proxy")
        logger.info(f"Task {task_id} reset from ERROR to SCANNED for re-proxy")

    # Queue la tâche
    if db.tasks.queue_for_proxy(task_id):
        # Ajouter les fichiers à la file
        count = db.queue_task_files(task_id)
        return {
            "status": "queued",
            "files_queued": count,
            "message": f"Task queued with {count} files"
        }
    else:
        raise HTTPException(500, "Failed to queue task")


@router.post("/tasks/{task_id}/pause")
async def pause_task(task_id: int, token_info: Dict = Depends(verify_token)):
    """Met une tâche en pause. Nécessite authentification."""
    db = get_db()

    if db.tasks.pause_task(task_id):
        return {"status": "paused", "message": "Task paused"}
    else:
        raise HTTPException(400, "Cannot pause task")


@router.post("/tasks/{task_id}/resume")
async def resume_task(task_id: int, token_info: Dict = Depends(verify_token)):
    """Reprend une tâche en pause. Nécessite authentification."""
    db = get_db()

    if db.tasks.resume_task(task_id):
        return {"status": "resumed", "message": "Task resumed"}
    else:
        raise HTTPException(400, "Cannot resume task")


@router.get("/tasks/{task_id}/history")
async def get_task_history(task_id: int, token_info: Dict = Depends(verify_token)):
    """Récupère l'historique d'une tâche. Nécessite authentification."""
    db = get_db()

    history = db.tasks.get_task_history(task_id)
    return {
        "task_id": task_id,
        "history": [
            {
                "old_status": h.old_status,
                "new_status": h.new_status,
                "changed_by": h.changed_by,
                "message": h.message,
                "timestamp": h.created_at
            }
            for h in history
        ]
    }


# =============================================================================
# CONFIGURATION
# =============================================================================

@router.get("/config")
async def get_config(token_info: Optional[Dict] = Depends(verify_token_optional)):
    """Récupère la configuration globale. Auth optionnelle (workers internes)."""
    db = get_db()
    config = db.queues.get_config()

    return {
        "pipeline_mode": config.pipeline_mode.value,
        "global_pause": config.global_pause,
        "active_workers_count": config.active_workers_count,
        "active_ffmpeg_profile": config.active_ffmpeg_profile,
        "auto_sync_enabled": config.auto_sync_enabled,
    }


@router.post("/config")
async def update_config(data: ConfigUpdate, token_info: Dict = Depends(verify_token)):
    """Met à jour la configuration. Nécessite authentification."""
    db = get_db()

    updates = {}
    if data.pipeline_mode:
        try:
            updates["pipeline_mode"] = PipelineMode(data.pipeline_mode)
        except ValueError:
            raise HTTPException(400, f"Invalid pipeline mode: {data.pipeline_mode}")

    if data.global_pause is not None:
        updates["global_pause"] = data.global_pause

    if data.active_workers_count is not None:
        updates["active_workers_count"] = data.active_workers_count

    if data.active_ffmpeg_profile:
        updates["active_ffmpeg_profile"] = data.active_ffmpeg_profile

    config = db.queues.update_config(**updates)

    return {
        "status": "updated",
        "config": {
            "pipeline_mode": config.pipeline_mode.value,
            "global_pause": config.global_pause,
            "active_workers_count": config.active_workers_count,
        }
    }


@router.post("/config/pause")
async def set_global_pause(pause: bool = True, token_info: Dict = Depends(verify_token)):
    """Active/désactive la pause globale. Nécessite authentification."""
    db = get_db()
    db.queues.set_global_pause(pause)
    return {"global_pause": pause}


# =============================================================================
# PRIORITÉS (v4.1)
# =============================================================================

@router.get("/priority/config")
async def get_priority_config(token_info: Dict = Depends(verify_token)):
    """
    Récupère la configuration des priorités.

    Returns:
        - disable_guest_proxies: bool
        - priority_operators: List[str]
        - priority_cameras: List[str]
    """
    db = get_db()
    return db.queues.get_priority_config()


@router.put("/priority/config")
async def update_priority_config(
    config: Dict[str, Any],
    token_info: Dict = Depends(verify_token)
):
    """
    Met à jour la configuration des priorités et recalcule toutes les tâches.

    Body:
        - disable_guest_proxies: bool (optionnel)
        - priority_operators: List[str] (optionnel)
        - priority_cameras: List[str] (optionnel)

    Returns:
        - config: nouvelle configuration
        - tasks_recalculated: nombre de tâches mises à jour
    """
    db = get_db()

    # Mettre à jour la config
    new_config = db.queues.update_priority_config(**config)

    # Recalculer toutes les tâches en attente
    count = db.tasks.recalculate_all_priorities(new_config)

    return {
        "config": new_config,
        "tasks_recalculated": count
    }


@router.get("/priority/operators")
async def get_available_operators(token_info: Dict = Depends(verify_token)):
    """
    Liste les opérateurs disponibles pour la configuration des priorités.

    Returns:
        Liste des noms d'opérateurs depuis operators.json
    """
    db = get_db()
    return {"operators": db.queues.get_available_operators()}


@router.get("/priority/cameras")
async def get_available_cameras(token_info: Dict = Depends(verify_token)):
    """
    Liste les caméras disponibles pour la configuration des priorités.

    Returns:
        Liste des noms de caméras depuis cameras.json
    """
    db = get_db()
    return {"cameras": db.queues.get_available_cameras()}


@router.put("/tasks/{task_id}/priority-offset")
async def update_task_priority_offset(
    task_id: int,
    delta: int,
    token_info: Dict = Depends(verify_token)
):
    """
    Modifie l'offset de priorité d'une tâche (+1 ou -1).

    Args:
        task_id: ID de la tâche
        delta: +1 pour augmenter, -1 pour diminuer

    Returns:
        - task_id: ID de la tâche
        - new_priority: nouvelle priorité calculée
    """
    if delta not in (-1, 1):
        raise HTTPException(status_code=400, detail="delta must be +1 or -1")

    db = get_db()
    priority_config = db.queues.get_priority_config()
    new_priority = db.tasks.update_task_priority_offset(task_id, delta, priority_config)

    if new_priority is None:
        raise HTTPException(status_code=404, detail="Task not found")

    return {
        "task_id": task_id,
        "new_priority": new_priority
    }


# =============================================================================
# WORKERS
# =============================================================================

@router.get("/workers")
async def list_workers(token_info: Dict = Depends(verify_token)):
    """Liste les workers et leur état. Nécessite authentification."""
    db = get_db()
    return db.queues.get_workers_summary()


@router.get("/workers/{worker_id}")
async def get_worker(worker_id: int, token_info: Dict = Depends(verify_token)):
    """Récupère l'état d'un worker. Nécessite authentification."""
    db = get_db()
    worker = db.queues.get_worker(worker_id)

    if not worker:
        raise HTTPException(404, f"Worker not found: {worker_id}")

    return _worker_to_dict(worker)


@router.post("/workers/{worker_id}/claim")
async def worker_claim_task(worker_id: int):
    """
    Un worker réclame la prochaine tâche disponible.

    Cette opération est ATOMIQUE - évite les race conditions.
    """
    db = get_db()

    # Vérifier le worker
    worker = db.queues.get_worker(worker_id)
    if not worker:
        raise HTTPException(404, f"Worker not found: {worker_id}")

    if not worker.enabled:
        raise HTTPException(400, f"Worker {worker_id} is disabled")

    if worker.paused:
        raise HTTPException(400, f"Worker {worker_id} is paused")

    if worker.current_task_id:
        raise HTTPException(400, f"Worker {worker_id} already has task {worker.current_task_id}")

    # Claim atomique
    task = db.claim_task_for_worker(worker_id)

    if not task:
        return {
            "status": "no_task",
            "message": "No task available"
        }

    return {
        "status": "claimed",
        "task": _task_to_dict(task)
    }


@router.post("/workers/{worker_id}/release")
async def worker_release_task(
    worker_id: int,
    new_status: Optional[str] = None,
    error: Optional[str] = None
):
    """
    Un worker libère sa tâche actuelle.

    Args:
        worker_id: ID du worker
        new_status: Statut souhaité (COMPLETED, COMPLETED_WITH_ERRORS, ERROR, QUEUED)
        error: Message d'erreur (optionnel)
    """
    db = get_db()

    worker = db.queues.get_worker(worker_id)
    if not worker or not worker.current_task_id:
        raise HTTPException(400, f"Worker {worker_id} has no task")

    task_id = worker.current_task_id

    # v3.2.0: Récupérer la tâche pour notifier B1
    task = db.tasks.get_task(task_id)
    b1_job_id = task.b1_job_id if task else None

    # Gérer le nouveau statut explicitement
    if new_status == "ERROR":
        # Tâche annulée ou en erreur - marquer comme ERROR
        db.tasks.update_status(
            task_id, TaskStatus.ERROR,
            changed_by=f"worker_{worker_id}",
            message=error or "Annulée",
            proxy_error=error or "Erreur lors de la génération des proxies"
        )
        # IMPORTANT: Nettoyer l'assignation pour permettre un re-claim après re-queue
        db.tasks.clear_assignment(task_id)
        db.queues.clear_worker_task(worker_id)
        logger.info(f"Task {task_id} released as ERROR by worker {worker_id}")
        # v3.2.0: Notifier B1 de l'échec
        if b1_job_id:
            _notify_b1_proxy_status(
                b1_job_id=b1_job_id,
                task_id=task_id,
                status="FAILED",
                error=error or "Erreur lors de la génération des proxies"
            )
    elif new_status == "QUEUED":
        # Remettre en queue (worker désactivé)
        db.tasks.release_from_worker(task_id, worker_id)
        db.queues.clear_worker_task(worker_id)
        logger.info(f"Task {task_id} released back to QUEUED by worker {worker_id}")
    elif new_status == "COMPLETED_WITH_ERRORS":
        # Terminée avec des erreurs
        db.tasks.complete_proxy(task_id, error=None)  # La méthode détecte les erreurs via proxies_failed
        db.queues.clear_worker_task(worker_id)
        logger.info(f"Task {task_id} completed with errors by worker {worker_id}")
        # v3.2.0: Notifier B1 (avec erreurs partielles)
        if b1_job_id:
            _notify_b1_proxy_status(
                b1_job_id=b1_job_id,
                task_id=task_id,
                status="READY_WITH_ERRORS",
                error="Certains proxies ont échoué"
            )
    else:
        # Comportement par défaut : terminée normalement ou selon l'erreur
        db.release_task_from_worker(worker_id, task_id, error)
        # v3.2.0: Notifier B1 du succès
        if b1_job_id and not error:
            _notify_b1_proxy_status(
                b1_job_id=b1_job_id,
                task_id=task_id,
                status="READY"
            )

    return {
        "status": "released",
        "task_id": task_id,
        "new_status": new_status,
        "error": error
    }


@router.post("/workers/{worker_id}/progress")
async def worker_update_progress(worker_id: int, data: WorkerProgressUpdate):
    """Met à jour la progression d'un worker."""
    db = get_db()

    db.queues.update_worker_progress(
        worker_id=worker_id,
        percent=data.percent,
        speed=data.speed,
        eta_seconds=data.eta_seconds
    )

    if data.file_name:
        worker = db.queues.get_worker(worker_id)
        if worker and worker.current_task_id:
            db.queues.set_worker_current_task(
                worker_id=worker_id,
                task_id=worker.current_task_id,
                file_name=data.file_name
            )

    return {"status": "updated"}


@router.post("/workers/{worker_id}/heartbeat")
async def worker_heartbeat(
    worker_id: int,
    ffmpeg_pid: Optional[int] = None,
    data: Optional[Dict[str, Any]] = Body(default=None)
):
    """
    Enregistre un heartbeat de worker avec données de progression.

    Retourne l'état du worker pour lui permettre de savoir:
    - S'il est activé
    - S'il est en pause
    - Si la pause globale est active
    - S'il y a une commande en attente (PAUSE, RESUME, KILL)

    Le worker doit vérifier task_command et exécuter l'action correspondante
    sur son processus FFmpeg local.
    """
    db = get_db()

    # DEBUG: Log des données reçues pour diagnostic
    if data:
        logger.info(f"[HB] Worker {worker_id} data: speed={data.get('encoding_speed')}, percent={data.get('encoding_percent')}, file={data.get('current_file')}")
    else:
        logger.debug(f"[HB] Worker {worker_id} - no data received")

    # Accepter ffmpeg_pid depuis query param OU body JSON
    pid = ffmpeg_pid
    if data:
        if pid is None:
            pid = data.get("ffmpeg_pid")

        # IMPORTANT: Sauvegarder les données de progression si présentes
        encoding_speed = data.get("encoding_speed")
        encoding_percent = data.get("encoding_percent")
        encoding_eta = data.get("encoding_eta")
        current_file = data.get("current_file")

        # Mettre à jour la progression si des données sont envoyées
        if encoding_percent is not None or encoding_speed is not None or encoding_eta is not None:
            db.queues.update_worker_progress(
                worker_id=worker_id,
                percent=encoding_percent or 0,
                speed=encoding_speed or 0,
                eta_seconds=encoding_eta or 0
            )

        # Mettre à jour le fichier en cours si présent
        if current_file:
            worker = db.queues.get_worker(worker_id)
            if worker and worker.current_task_id:
                db.queues.set_worker_current_task(
                    worker_id=worker_id,
                    task_id=worker.current_task_id,
                    file_name=current_file
                )

    # Enregistrer le heartbeat avec le PID FFmpeg
    db.queues.worker_heartbeat(worker_id, pid)

    # Récupérer l'état du worker et la config
    worker = db.queues.get_worker(worker_id)
    config = db.queues.get_config()

    if not worker:
        return {
            "status": "ok",
            "worker_enabled": False,
            "worker_paused": False,
            "global_pause": config.global_pause if config else False,
            "task_command": None,
        }

    # Récupérer et effacer la commande en attente (atomique)
    pending_command = db.queues.get_and_clear_worker_command(worker_id)

    return {
        "status": "ok",
        "worker_enabled": worker.enabled,
        "worker_paused": worker.paused,
        "global_pause": config.global_pause if config else False,
        "task_command": pending_command,  # PAUSE, RESUME, KILL ou None
        "default_pinning": worker.default_pinning,  # v4.0.2: CPU pinning depuis DB
    }


@router.post("/workers/{worker_id}/pause")
async def pause_worker(worker_id: int, token_info: Dict = Depends(verify_token)):
    """
    Met un worker en pause. Nécessite authentification.

    v4.1: Si le worker travaille sur une tâche, envoie SIGSTOP à FFmpeg
    et met la tâche en PAUSED_MID_TRANSCODE (synchronisé avec pause-ffmpeg).
    """
    db = get_db()

    worker = db.queues.get_worker(worker_id)
    if not worker:
        raise HTTPException(404, f"Worker {worker_id} not found")

    # Si le worker travaille sur une tâche, envoyer PAUSE à FFmpeg
    if worker.status == WorkerStatus.WORKING and worker.current_task_id:
        # Envoyer la commande PAUSE au worker (sera traitée au prochain heartbeat)
        if not db.queues.set_worker_command(worker_id, "PAUSE"):
            raise HTTPException(500, "Failed to set PAUSE command")

        # Mettre la tâche en PAUSED_MID_TRANSCODE
        db.update_task_status(worker.current_task_id, TaskStatus.PAUSED_MID_TRANSCODE)

        # v4.1: Marquer aussi le worker comme pausé pour l'UI
        db.queues.pause_worker(worker_id)

        logger.info(f"Worker {worker_id} paused with FFmpeg SIGSTOP for task {worker.current_task_id}")
        return {
            "status": "paused",
            "worker_id": worker_id,
            "task_id": worker.current_task_id,
            "message": "FFmpeg paused (SIGSTOP)"
        }
    else:
        # Worker pas en train de travailler, juste marquer comme pausé
        if db.queues.pause_worker(worker_id):
            return {"status": "paused", "worker_id": worker_id}
        else:
            raise HTTPException(400, f"Cannot pause worker {worker_id}")


@router.post("/workers/{worker_id}/resume")
async def resume_worker(worker_id: int, token_info: Dict = Depends(verify_token)):
    """
    Reprend un worker en pause. Nécessite authentification.

    v4.1: Si le worker a une tâche en PAUSED_MID_TRANSCODE, envoie SIGCONT
    et remet la tâche en PROXYING (synchronisé avec resume-ffmpeg).
    """
    db = get_db()

    worker = db.queues.get_worker(worker_id)
    if not worker:
        raise HTTPException(404, f"Worker {worker_id} not found")

    # Si le worker a une tâche pausée, envoyer RESUME à FFmpeg
    if worker.current_task_id:
        task = db.tasks.get_task(worker.current_task_id)
        if task and task.status == TaskStatus.PAUSED_MID_TRANSCODE:
            # Envoyer la commande RESUME au worker
            if not db.queues.set_worker_command(worker_id, "RESUME"):
                raise HTTPException(500, "Failed to set RESUME command")

            # Remettre la tâche en PROXYING
            db.update_task_status(worker.current_task_id, TaskStatus.PROXYING)

            # Démarquer le worker comme pausé
            db.queues.resume_worker(worker_id)

            logger.info(f"Worker {worker_id} resumed with FFmpeg SIGCONT for task {worker.current_task_id}")
            return {
                "status": "resumed",
                "worker_id": worker_id,
                "task_id": worker.current_task_id,
                "message": "FFmpeg resumed (SIGCONT)"
            }

    # Worker sans tâche pausée, juste démarquer comme pausé
    if db.queues.resume_worker(worker_id):
        return {"status": "resumed", "worker_id": worker_id}
    else:
        raise HTTPException(400, f"Cannot resume worker {worker_id}")


@router.post("/workers/{worker_id}/stop")
async def stop_worker(worker_id: int, token_info: Dict = Depends(verify_token)):
    """
    Arrête un worker: tue FFmpeg, met la tâche en ERROR, désactive le worker.
    Nécessite authentification.

    v4.1: Nouveau endpoint pour arrêt complet d'un worker.
    """
    db = get_db()

    worker = db.queues.get_worker(worker_id)
    if not worker:
        raise HTTPException(404, f"Worker {worker_id} not found")

    task_id = worker.current_task_id

    # Si le worker travaille sur une tâche, envoyer KILL à FFmpeg
    if worker.status == WorkerStatus.WORKING and task_id:
        # Envoyer la commande KILL au worker
        if not db.queues.set_worker_command(worker_id, "KILL"):
            raise HTTPException(500, "Failed to set KILL command")

        # Mettre la tâche en ERROR
        db.update_task_status(task_id, TaskStatus.ERROR)

        logger.info(f"Worker {worker_id} stopped: KILL sent for task {task_id}")

    # Désactiver le worker (ne prendra plus de tâches)
    db.queues.disable_worker(worker_id)

    return {
        "status": "stopped",
        "worker_id": worker_id,
        "task_id": task_id,
        "message": "Worker stopped and disabled"
    }


@router.post("/workers/{worker_id}/disable")
async def disable_worker(worker_id: int, token_info: Dict = Depends(verify_token)):
    """Désactive complètement un worker (sans arrêter la tâche en cours). Nécessite authentification."""
    db = get_db()

    if db.queues.disable_worker(worker_id):
        return {"status": "disabled", "worker_id": worker_id}
    else:
        raise HTTPException(400, f"Cannot disable worker {worker_id}")


@router.post("/workers/{worker_id}/enable")
async def enable_worker(worker_id: int, token_info: Dict = Depends(verify_token)):
    """Réactive un worker désactivé. Nécessite authentification."""
    db = get_db()

    if db.queues.enable_worker(worker_id):
        return {"status": "enabled", "worker_id": worker_id}
    else:
        raise HTTPException(400, f"Cannot enable worker {worker_id}")


# =============================================================================
# FICHIERS & PROXIES
# =============================================================================

@router.get("/tasks/{task_id}/files")
async def list_task_files(
    task_id: int,
    classification: Optional[str] = None,
    token_info: Optional[Dict] = Depends(verify_token_optional)
):
    """Liste les fichiers d'une tâche. Auth optionnelle (workers internes)."""
    db = get_db()

    if classification:
        try:
            clf = FileClassification(classification)
            files = db.files.get_files_by_task(task_id, clf)
        except ValueError:
            raise HTTPException(400, f"Invalid classification: {classification}")
    else:
        files = db.files.get_files_by_task(task_id)

    return {
        "task_id": task_id,
        "files": [_file_to_dict(f) for f in files],
        "total": len(files)
    }


@router.get("/tasks/{task_id}/proxies")
async def list_task_proxies(task_id: int, token_info: Dict = Depends(verify_token)):
    """Liste les proxies d'une tâche. Nécessite authentification."""
    db = get_db()
    proxies = db.files.get_proxies_by_task(task_id)

    return {
        "task_id": task_id,
        "proxies": [_proxy_to_dict(p) for p in proxies],
        "total": len(proxies)
    }


@router.get("/tasks/{task_id}/organization")
async def get_task_organization(task_id: int, token_info: Dict = Depends(verify_token)):
    """
    Recupere le statut d'organisation photos/sons d'une tache.

    Retourne les compteurs de photos et sons organises,
    ainsi que les chemins de destination.
    """
    from organizer_service import get_organization_status
    return get_organization_status(task_id)


@router.post("/tasks/{task_id}/organize")
async def organize_task(task_id: int, token_info: Dict = Depends(verify_token)):
    """
    Declenche l'organisation des photos/sons d'une tache.

    Cette action copie les fichiers photos vers PHOTOS/ et
    les fichiers audio vers SOUNDS/ avec structure miroir.
    """
    from organizer_service import organize_task_files, OrganizationResult
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    result = organize_task_files(task_id)

    return {
        "status": "organized",
        "task_id": task_id,
        "photos": {
            "total": result.photos_total,
            "organized": result.photos_organized,
            "errors": result.photos_errors,
        },
        "sounds": {
            "total": result.sounds_total,
            "organized": result.sounds_organized,
            "errors": result.sounds_errors,
        },
        "errors": result.errors[:10] if result.errors else [],
    }


# =============================================================================
# WORKER-META (Scan)
# =============================================================================

@router.get("/scan/queue")
async def get_scan_queue(limit: int = Query(1, ge=1, le=10)):
    """
    Récupère les tâches en attente de scan.

    Worker-meta appelle cet endpoint pour récupérer du travail.

    Comportement selon le mode pipeline:
    - MANUAL: Retourne uniquement les tâches SCANNING (démarrées manuellement par l'utilisateur)
    - SEMI_AUTO: Retourne uniquement les tâches SCANNING (démarrées par l'utilisateur via "Traiter")
    - FULL_AUTO: Auto-démarre les tâches READY → SCANNING, puis les retourne

    Le worker-meta ne doit traiter que les tâches avec statut SCANNING.
    """
    db = get_db()
    config = db.queues.get_config()

    # En mode FULL_AUTO uniquement : auto-démarrer les tâches READY
    # v4.1: Respecter les priorités pour que les tâches importantes soient scannées en premier
    if config.pipeline_mode == PipelineMode.FULL_AUTO and not config.global_pause:
        ready_tasks = db.tasks.get_tasks_by_status(TaskStatus.READY, limit=limit, order_by_priority=True)
        for task in ready_tasks:
            db.tasks.update_status(
                task.id,
                TaskStatus.SCANNING,
                changed_by="worker_meta",
                message="Auto-start scan (FULL_AUTO)"
            )
            logger.info(f"[FULL_AUTO] Task {task.id} auto-started: READY → SCANNING")

    # Retourner uniquement les tâches avec statut SCANNING
    # (soit démarrées manuellement, soit auto-démarrées ci-dessus)
    # v4.1: Tri par priorité pour que worker-meta traite les tâches importantes en premier
    tasks = db.tasks.get_tasks_by_status(TaskStatus.SCANNING, limit=limit, order_by_priority=True)

    return {
        "tasks": [
            {
                "task_id": str(t.id),
                "source_path": t.source_path,
                "project_name": t.project_name,
                "operator_name": t.operator_name,
                "camera_name": t.camera_name,
            }
            for t in tasks
        ],
        "count": len(tasks)
    }


@router.post("/scan/progress")
async def update_scan_progress(data: ScanProgress):
    """Met à jour la progression du scan d'une tâche."""
    db = get_db()

    task = db.tasks.get_task(data.task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {data.task_id}")

    # Stocker la progression (pourrait être dans task ou cache)
    # Pour l'instant on log juste
    logger.debug(f"Scan progress task {data.task_id}: {data.current}/{data.total}")

    return {"status": "ok", "task_id": data.task_id}


@router.post("/worker-meta/heartbeat")
async def worker_meta_heartbeat(
    current_task: Optional[str] = Query(None)
):
    """
    Heartbeat du worker-meta (scan).

    Retourne si le worker doit s'arrêter.

    NOTE: Endpoint legacy, conservé pour rétrocompatibilité.
    Nouveaux workers utilisent /scan/workers/{id}/heartbeat
    """
    db = get_db()
    config = db.queues.get_config()

    return {
        "status": "ok",
        "stop_requested": config.global_pause,
        "timestamp": datetime.utcnow().isoformat()
    }


# =============================================================================
# WORKERS-META MULTI-WORKERS (Architecture redondante v1.0)
# =============================================================================
# Comme les workers proxy, les workers-meta ont maintenant:
# - Un WORKER_META_ID (1 ou 2)
# - Un système claim/release atomique
# - Redondance: si un worker tombe, l'autre continue
# =============================================================================

@router.post("/scan/workers/{worker_id}/heartbeat")
async def scan_worker_heartbeat(worker_id: int):
    """
    Heartbeat d'un worker-meta (scan).

    Retourne l'état du worker pour lui permettre de savoir:
    - S'il est activé
    - S'il est en pause
    - Si la pause globale est active
    """
    if worker_id not in (1, 2):
        raise HTTPException(400, "Worker ID must be 1 or 2")

    db = get_db()

    # Enregistrer le heartbeat et récupérer l'état
    worker = db.queues.meta_worker_heartbeat(worker_id)

    if not worker:
        # Premier démarrage - le worker n'existe pas encore
        # Le schema SQL devrait l'avoir créé, mais on gère le cas
        return {
            "worker_enabled": False,
            "worker_paused": False,
            "global_pause": True,
            "message": "Worker not initialized"
        }

    config = db.queues.get_config()

    return {
        "worker_enabled": worker.enabled,
        "worker_paused": worker.paused,
        "global_pause": config.global_pause,
        "current_task_id": worker.current_task_id,
        "status": worker.status.value,
        "timestamp": datetime.utcnow().isoformat()
    }


@router.post("/scan/workers/{worker_id}/claim")
async def scan_worker_claim(worker_id: int):
    """
    Un worker-meta réclame la prochaine tâche SCANNING disponible.

    Cette opération est ATOMIQUE - évite les race conditions entre workers.

    Le worker doit:
    1. Appeler cet endpoint pour obtenir une tâche
    2. Scanner le dossier
    3. Appeler /scan/result pour soumettre les résultats
    4. Appeler /scan/workers/{id}/release pour libérer la tâche
    """
    if worker_id not in (1, 2):
        raise HTTPException(400, "Worker ID must be 1 or 2")

    db = get_db()

    # Vérifier le worker
    worker = db.queues.get_meta_worker(worker_id)
    if not worker:
        raise HTTPException(404, f"Worker not found: {worker_id}")

    if not worker.enabled:
        return {
            "status": "disabled",
            "message": f"Worker {worker_id} is disabled"
        }

    if worker.paused:
        return {
            "status": "paused",
            "message": f"Worker {worker_id} is paused"
        }

    if worker.current_task_id:
        return {
            "status": "busy",
            "message": f"Worker {worker_id} already has task {worker.current_task_id}",
            "task_id": worker.current_task_id
        }

    # Vérifier pause globale
    config = db.queues.get_config()
    if config.global_pause:
        return {
            "status": "global_pause",
            "message": "Global pause is active"
        }

    # Chercher une tâche SCANNING non assignée
    # (déjà démarrée par l'utilisateur ou auto-démarrée en FULL_AUTO)
    # v4.1: Tri par priorité pour que les tâches importantes soient scannées en premier
    tasks = db.tasks.get_tasks_by_status(TaskStatus.SCANNING, limit=10, order_by_priority=True)

    # Filtrer les tâches déjà assignées à un autre worker
    available_task = None
    for task in tasks:
        # Vérifier si cette tâche est déjà claim par un autre worker-meta
        all_workers = db.queues.get_all_meta_workers()
        is_claimed = any(
            w.current_task_id == task.id and w.id != worker_id
            for w in all_workers
        )
        if not is_claimed:
            available_task = task
            break

    if not available_task:
        return {
            "status": "no_task",
            "message": "No SCANNING task available"
        }

    # Claim la tâche
    success = db.queues.claim_scan_task(
        worker_id,
        available_task.id,
        available_task.source_path
    )

    if not success:
        return {
            "status": "claim_failed",
            "message": "Failed to claim task (race condition?)"
        }

    logger.info(f"Worker-meta {worker_id} claimed task {available_task.id}")

    return {
        "status": "claimed",
        "task": {
            "id": available_task.id,
            "source_path": available_task.source_path,
            "project_name": available_task.project_name,
            "shoot_date": available_task.shoot_date,
        }
    }


@router.post("/scan/workers/{worker_id}/release")
async def scan_worker_release(
    worker_id: int,
    success: bool = Query(True),
    files_found: int = Query(0),
    error: Optional[str] = Query(None)
):
    """
    Un worker-meta libère sa tâche actuelle.

    Args:
        worker_id: ID du worker-meta (1 ou 2)
        success: True si le scan a réussi
        files_found: Nombre de fichiers trouvés
        error: Message d'erreur si échec (ex: "Dossier non trouvé")

    Comportement:
    - success=True: Tâche passe en SCANNED (si /scan/result a été appelé)
    - success=False: Tâche passe en ERROR avec le message d'erreur
    """
    if worker_id not in (1, 2):
        raise HTTPException(400, "Worker ID must be 1 or 2")

    db = get_db()

    worker = db.queues.get_meta_worker(worker_id)
    if not worker or not worker.current_task_id:
        raise HTTPException(400, f"Worker {worker_id} has no task to release")

    task_id = worker.current_task_id

    # Si erreur, mettre la tâche en ERROR
    if not success:
        db.tasks.update_status(
            task_id,
            TaskStatus.ERROR,
            changed_by=f"worker_meta_{worker_id}",
            message=error or "Scan failed"
        )
        # Enregistrer l'erreur dans la tâche
        db.tasks.set_scan_error(task_id, error or "Scan failed")
        logger.warning(f"Task {task_id} marked as ERROR: {error}")

    # Libérer le worker
    db.queues.release_scan_task(worker_id, success, files_found, error)

    return {
        "status": "released",
        "task_id": task_id,
        "success": success,
        "error": error
    }


@router.get("/scan/workers")
async def get_scan_workers():
    """Retourne l'état de tous les workers-meta."""
    db = get_db()
    return db.queues.get_meta_workers_summary()


@router.post("/scan/workers/{worker_id}/enable")
async def enable_scan_worker(worker_id: int, enabled: bool = Query(True)):
    """Active/désactive un worker-meta."""
    if worker_id not in (1, 2):
        raise HTTPException(400, "Worker ID must be 1 or 2")

    db = get_db()
    success = db.queues.set_meta_worker_enabled(worker_id, enabled)

    if not success:
        raise HTTPException(500, f"Failed to update worker {worker_id}")

    action = "enabled" if enabled else "disabled"
    logger.info(f"Worker-meta {worker_id} {action}")

    return {
        "status": "ok",
        "worker_id": worker_id,
        "enabled": enabled
    }


def _convert_worker_meta_file(f: Dict, classification: str, source_path: str) -> Dict:
    """Convertit un fichier du format worker-meta au format API."""
    # file_path = chemin absolu dans worker-meta
    abs_path = f.get("file_path", "")
    # Calculer le chemin relatif par rapport au source_path
    rel_path = abs_path.replace(source_path, "").lstrip("/") if source_path else abs_path

    return {
        "filename": f.get("filename", ""),
        "relative_path": rel_path,
        "absolute_path": abs_path,
        "file_size": f.get("file_size", 0),
        "classification": classification,
        "classification_reason": f.get("reason", ""),
        "metadata": {
            # Dimensions et durée
            "duration_ms": f.get("duration_ms"),
            "width": f.get("width"),
            "height": f.get("height"),
            "framerate": f.get("framerate"),
            # Codec vidéo
            "codec_name": f.get("codec_video"),
            "codec_profile": f.get("codec_profile"),
            "pix_fmt": f.get("pix_fmt"),
            "bit_depth": f.get("bit_depth"),
            "bitrate": f.get("avg_bitrate"),
            # Couleur
            "color_space": f.get("color_space"),
            "color_transfer": f.get("color_transfer"),
            # Audio
            "audio_codec": f.get("codec_audio"),
            "audio_channels": f.get("audio_channels"),
            "audio_sample_rate": f.get("audio_sample_rate"),
            # v12.9.0: Métadonnées temporelles pour B4 Edit
            "timecode_start": f.get("timecode_start"),
            "timecode_end": f.get("timecode_end"),
            "datetime_recorded": f.get("datetime_recorded"),
            # v4.2.0: Source du timecode (traçabilité LTC)
            "timecode_source": f.get("timecode_source"),
            # v4.2.1: Stockage des deux sources de timecode
            "timecode_metadata": f.get("timecode_metadata"),
            "timecode_ltc": f.get("timecode_ltc"),
            # v4.2.2: Canal contenant le signal LTC
            "ltc_channel": f.get("ltc_channel"),
            # v3.3.0: Dates fichier système (os.stat)
            "file_created_at": f.get("file_created_at"),
            "file_modified_at": f.get("file_modified_at"),
        }
    }


@router.post("/scan/result")
async def submit_scan_result(data: ScanResult):
    """
    Soumet le résultat d'un scan (appelé par worker-meta).

    Accepte deux formats:
    - Format API: {task_id, files: [...]}
    - Format worker-meta: {task_id, video_masters: [...], camera_proxies: [...], ...}
    """
    db = get_db()

    task = db.tasks.get_task(data.task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {data.task_id}")

    # Détecter le format et normaliser
    if data.files is not None:
        # Format API standard
        all_files = data.files
    else:
        # Format worker-meta: convertir les listes par catégorie
        all_files = []
        source_path = data.source_path or task.source_path

        for f in (data.video_masters or []):
            all_files.append(_convert_worker_meta_file(f, "VIDEO_MASTER", source_path))
        for f in (data.camera_proxies or []):
            all_files.append(_convert_worker_meta_file(f, "CAMERA_PROXY", source_path))
        for f in (data.video_unknown or []):
            all_files.append(_convert_worker_meta_file(f, "VIDEO_UNKNOWN", source_path))
        for f in (data.audio_files or []):
            all_files.append(_convert_worker_meta_file(f, "AUDIO", source_path))
        for f in (data.photo_files or []):
            all_files.append(_convert_worker_meta_file(f, "PHOTO", source_path))
        for f in (data.symbiotes or []):
            all_files.append(_convert_worker_meta_file(f, "SYMBIOTE", source_path))
        for f in (data.system_files or []):
            all_files.append(_convert_worker_meta_file(f, "SYSTEM", source_path))
        for f in (data.unknown_files or []):
            all_files.append(_convert_worker_meta_file(f, "UNKNOWN", source_path))

    # Compter par classification
    counts = {clf.value: 0 for clf in FileClassification}

    for file_data in all_files:
        classification = FileClassification(file_data.get("classification", "UNKNOWN"))
        counts[classification.value] += 1

        # Ajouter le fichier
        file_id = db.files.add_file(
            task_id=data.task_id,
            filename=file_data["filename"],
            relative_path=file_data.get("relative_path", ""),
            absolute_path=file_data.get("absolute_path", ""),
            file_size=file_data.get("file_size", 0),
            classification=classification,
            classification_reason=file_data.get("classification_reason"),
            file_hash=file_data.get("file_hash"),
        )

        # Métadonnées si présentes
        meta = file_data.get("metadata", {})
        if meta:
            db.files.update_file_metadata(
                file_id=file_id,
                # Dimensions et durée
                duration_ms=meta.get("duration_ms"),
                width=meta.get("width"),
                height=meta.get("height"),
                framerate=meta.get("framerate"),
                # Codec vidéo
                codec_name=meta.get("codec_name"),
                codec_profile=meta.get("codec_profile"),
                pix_fmt=meta.get("pix_fmt"),
                bit_depth=meta.get("bit_depth"),
                bitrate=meta.get("bitrate"),
                # Couleur
                color_space=meta.get("color_space"),
                color_transfer=meta.get("color_transfer"),
                # Audio
                audio_codec=meta.get("audio_codec"),
                audio_channels=meta.get("audio_channels"),
                audio_sample_rate=meta.get("audio_sample_rate"),
                # v12.9.0: Métadonnées temporelles
                timecode_start=meta.get("timecode_start"),
                timecode_end=meta.get("timecode_end"),
                datetime_recorded=meta.get("datetime_recorded"),
                # v4.2.0: Source du timecode (traçabilité LTC)
                timecode_source=meta.get("timecode_source"),
                # v4.2.1: Stockage des deux sources de timecode
                timecode_metadata=meta.get("timecode_metadata"),
                timecode_ltc=meta.get("timecode_ltc"),
                # v4.2.2: Canal contenant le signal LTC
                ltc_channel=meta.get("ltc_channel"),
                # v3.3.0: Dates fichier système
                file_created_at=meta.get("file_created_at"),
                file_modified_at=meta.get("file_modified_at"),
            )

    # Terminer le scan
    db.tasks.complete_scan(
        task_id=data.task_id,
        files_total=len(all_files),
        files_video_master=counts.get("VIDEO_MASTER", 0),
        files_camera_proxy=counts.get("CAMERA_PROXY", 0),
        files_audio=counts.get("AUDIO", 0),
        files_photo=counts.get("PHOTO", 0),
        files_symbiote=counts.get("SYMBIOTE", 0),
        files_system=counts.get("SYSTEM", 0),
        files_unknown=counts.get("UNKNOWN", 0),
        error=data.error or ("; ".join(data.scan_errors) if data.scan_errors else None)
    )

    return {
        "status": "scan_completed",
        "task_id": data.task_id,
        "files_total": len(all_files),
        "counts": counts
    }


@router.post("/proxy/result")
async def submit_proxy_result(data: ProxyResult):
    """Soumet le résultat d'une génération proxy."""
    db = get_db()

    # Récupérer le proxy existant
    file = db.files.get_file(data.file_id)
    if not file:
        raise HTTPException(404, f"File not found: {data.file_id}")

    config = db.queues.get_config()
    proxy = db.files.get_proxy_by_file(data.file_id, config.active_ffmpeg_profile)

    if not proxy:
        raise HTTPException(404, f"Proxy not found for file: {data.file_id}")

    # Mettre à jour le proxy
    db.files.complete_proxy_generation(
        proxy_id=proxy.id,
        success=data.success,
        proxy_size=data.proxy_size,
        duration_ms=data.duration_ms,
        speed=data.speed,
        error_message=data.error,
        worker_id=data.worker_id  # v4.0: ID du worker
    )

    # Mettre à jour l'entrée dans la file_queue
    db.queues.complete_queue_by_file_id(
        file_id=data.file_id,
        success=data.success,
        error_message=data.error
    )

    # Mettre à jour les compteurs de la tâche
    # IMPORTANT: Ne pas incrémenter si le proxy était déjà traité (évite doublons comme 3/2)
    task = db.tasks.get_task(file.task_id)
    if task:
        already_counted = proxy.status in ("DONE", "FAILED", "SKIPPED")

        if not already_counted:
            completed = task.proxies_completed + (1 if data.success else 0)
            failed = task.proxies_failed + (0 if data.success else 1)
            db.tasks.update_proxy_progress(
                task_id=file.task_id,
                proxies_completed=completed,
                proxies_failed=failed
            )
        else:
            completed = task.proxies_completed
            failed = task.proxies_failed

        # Vérifier si la tâche est terminée
        if completed + failed >= task.proxies_total:
            db.tasks.complete_proxy(file.task_id)

    return {
        "status": "proxy_completed" if data.success else "proxy_failed",
        "file_id": data.file_id,
        "proxy_id": proxy.id  # v4.0: Retourné pour cache dedup
    }


@router.get("/queue/files")
async def get_file_queue(task_id: Optional[int] = None, token_info: Dict = Depends(verify_token)):
    """Récupère la file d'attente des fichiers. Nécessite authentification."""
    db = get_db()

    stats = db.queues.get_queue_stats(task_id)
    pending = db.queues.get_pending_count(task_id)

    return {
        "pending": pending,
        "stats": stats
    }


@router.post("/workers/{worker_id}/claim-file")
async def worker_claim_file(worker_id: int, task_id: int):
    """Un worker réclame le prochain fichier d'une tâche."""
    db = get_db()

    result = db.queues.claim_next_file(worker_id, task_id)

    if not result:
        return {
            "status": "no_file",
            "message": "No pending files for this task"
        }

    file = db.files.get_file(result["file_id"])

    return {
        "status": "claimed",
        "queue_id": result["queue_id"],
        "file": _file_to_dict(file) if file else None
    }


# =============================================================================
# PROFILS FFMPEG
# =============================================================================

@router.get("/profiles")
async def list_profiles(token_info: Optional[Dict] = Depends(verify_token_optional)):
    """Liste les profils FFmpeg. Auth optionnelle (workers internes)."""
    db = get_db()
    profiles = db.queues.get_all_profiles()
    config = db.queues.get_config()

    return {
        "profiles": [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "resolution": p.resolution,
                "codec": p.codec,
                "preset": p.preset,
                "crf": p.crf,
                "is_default": p.is_default,
            }
            for p in profiles
        ],
        "active_profile": config.active_ffmpeg_profile
    }


@router.post("/profiles/{profile_id}/activate")
async def activate_profile(profile_id: str, token_info: Dict = Depends(verify_token)):
    """Active un profil FFmpeg. Nécessite authentification."""
    db = get_db()

    if db.queues.set_active_profile(profile_id):
        return {"status": "activated", "profile_id": profile_id}
    else:
        raise HTTPException(404, f"Profile not found: {profile_id}")


# =============================================================================
# SYNCHRONISATION B1
# =============================================================================

class AutoSyncConfig(BaseModel):
    """Configuration auto-sync."""
    enabled: bool
    interval_seconds: int = Field(300, ge=30, le=3600)


@router.get("/sync/status")
async def get_sync_status(token_info: Dict = Depends(verify_token)):
    """Récupère le statut de synchronisation B1. Nécessite authentification."""
    db = get_db()
    config = db.queues.get_config()

    # Vérifier si B1 est accessible
    from brique1_sync_v3 import check_backup_api_health
    health = await check_backup_api_health()

    return {
        "auto_sync_enabled": config.auto_sync_enabled,
        "auto_sync_interval_seconds": config.auto_sync_interval_seconds,
        "last_sync": config.last_auto_sync,
        "pipeline_mode": config.pipeline_mode.value,
        "b1_api": health
    }


@router.post("/sync/now")
async def trigger_sync(token_info: Dict = Depends(verify_token)):
    """
    Déclenche une synchronisation immédiate depuis B1. Nécessite authentification.

    Fonctionne quel que soit le mode (MANUAL, SEMI_AUTO, FULL_AUTO).
    """
    from brique1_sync_v3 import sync_all_verified_jobs, check_backup_api_health

    # Vérifier si B1 est accessible
    health = await check_backup_api_health()
    if not health.get("available"):
        raise HTTPException(503, f"B1 API not available: {health.get('error')}")

    # Lancer la synchronisation
    report = await sync_all_verified_jobs()

    # Mettre à jour le timestamp
    db = get_db()
    db.queues.update_config(last_auto_sync=datetime.utcnow().isoformat())

    return {
        "status": "synced",
        "report": report
    }


@router.post("/sync/config")
async def update_auto_sync_config(data: AutoSyncConfig, token_info: Dict = Depends(verify_token)):
    """
    Configure l'auto-sync depuis B1. Nécessite authentification.

    L'auto-sync fonctionne uniquement en mode SEMI_AUTO ou FULL_AUTO.
    En mode MANUAL, il faut utiliser /sync/now manuellement.
    """
    db = get_db()

    db.queues.update_config(
        auto_sync_enabled=data.enabled,
        auto_sync_interval_seconds=data.interval_seconds
    )

    config = db.queues.get_config()

    return {
        "status": "updated",
        "auto_sync_enabled": config.auto_sync_enabled,
        "auto_sync_interval_seconds": config.auto_sync_interval_seconds,
        "pipeline_mode": config.pipeline_mode.value,
        "note": "Auto-sync only works in SEMI_AUTO or FULL_AUTO modes"
    }


@router.get("/orchestrator/status")
async def get_orchestrator_status(token_info: Dict = Depends(verify_token)):
    """Récupère le statut de l'orchestrateur. Nécessite authentification."""
    from orchestrator_v3 import get_orchestrator

    orchestrator = get_orchestrator()
    db = get_db()
    config = db.queues.get_config()

    return {
        "running": orchestrator._running,
        "poll_interval": orchestrator._poll_interval,
        "last_sync_time": orchestrator._last_sync_time.isoformat() if orchestrator._last_sync_time else None,
        "pipeline_mode": config.pipeline_mode.value,
        "auto_sync_enabled": config.auto_sync_enabled,
        "global_pause": config.global_pause,
    }


@router.post("/orchestrator/force-sync")
async def force_orchestrator_sync(token_info: Dict = Depends(verify_token)):
    """Force l'orchestrateur à synchroniser au prochain cycle. Nécessite authentification."""
    from orchestrator_v3 import get_orchestrator

    orchestrator = get_orchestrator()
    orchestrator.force_sync_now()

    return {"status": "sync_scheduled", "message": "Sync will occur on next poll cycle"}


# =============================================================================
# TASK ACTIONS (compatibilité dashboard)
# =============================================================================

@router.post("/tasks/{task_id}/process")
async def process_task(task_id: int, token_info: Dict = Depends(verify_token)):
    """
    Lance le traitement complet d'une tâche (scan puis proxy).
    Nécessite authentification.

    Utilisé en mode SEMI_AUTO quand l'utilisateur clique "Traiter".
    Accepte aussi les tâches ERROR pour les relancer.
    """
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    # Si ERROR ou DONE_WITH_ERRORS, déterminer la meilleure action de reprise
    if task.status in (TaskStatus.ERROR, TaskStatus.DONE_WITH_ERRORS):
        # IMPORTANT: Nettoyer l'assignation worker pour permettre le re-claim
        db.tasks.clear_assignment(task_id)

        # Si la tâche n'a jamais été scannée (files_total == 0), relancer le scan
        if task.files_total == 0:
            db.update_task_status(task_id, TaskStatus.READY, message="Reset for rescan after error")
            if db.tasks.start_scan(task_id):
                return {
                    "status": "processing",
                    "message": "Error task reset, scan restarted",
                    "task_id": str(task_id),
                    "next_step": "scan"
                }
            else:
                raise HTTPException(500, "Failed to restart scan")
        # Si déjà scannée, relancer les proxies
        else:
            # v4.1: Nettoyer les entrées FAILED en double dans file_queue
            # pour éviter les incohérences de comptage
            db.queues.cleanup_failed_duplicates(task_id)

            # Recalculer les compteurs de proxies
            db.tasks.recalculate_proxy_counts(task_id)

            db.update_task_status(task_id, TaskStatus.SCANNED, message="Reset for re-proxy after error")
            if db.tasks.queue_for_proxy(task_id):
                count = db.queue_task_files(task_id)
                return {
                    "status": "processing",
                    "message": f"Error task reset, proxy restarted with {count} files",
                    "task_id": str(task_id),
                    "next_step": "proxy"
                }
            else:
                raise HTTPException(500, "Failed to restart proxy")

    # Si READY, lancer le scan
    if task.status == TaskStatus.READY:
        if db.tasks.start_scan(task_id):
            return {
                "status": "processing",
                "message": "Scan started, proxy will follow",
                "task_id": str(task_id),
                "next_step": "scan"
            }
        else:
            raise HTTPException(500, "Failed to start scan")

    # Si SCANNED, lancer le proxy
    elif task.status == TaskStatus.SCANNED:
        if db.tasks.queue_for_proxy(task_id):
            count = db.queue_task_files(task_id)
            return {
                "status": "processing",
                "message": f"Proxy generation started with {count} files",
                "task_id": str(task_id),
                "next_step": "proxy"
            }
        else:
            raise HTTPException(500, "Failed to queue for proxy")

    # Si déjà en cours
    elif task.status in (TaskStatus.SCANNING, TaskStatus.QUEUED, TaskStatus.PROXYING):
        return {
            "status": "already_processing",
            "message": f"Task already in {task.status.value}",
            "task_id": str(task_id)
        }

    else:
        raise HTTPException(400, f"Cannot process task in status {task.status.value}")


@router.post("/tasks/{task_id}/archive")
async def archive_task(task_id: int, token_info: Dict = Depends(verify_token)):
    """Archive une tâche terminée. Nécessite authentification."""
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    # Vérifier que la tâche peut être archivée
    if task.status not in (TaskStatus.DONE, TaskStatus.DONE_WITH_ERRORS, TaskStatus.ERROR):
        raise HTTPException(400, f"Cannot archive task in status {task.status.value}")

    # Marquer comme archivée (on utilise un flag ou on supprime)
    db.tasks.archive_task(task_id)

    return {"status": "archived", "task_id": task_id}


@router.delete("/tasks/{task_id}")
async def delete_task(
    task_id: int,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_admin())
):
    """
    Supprime une tâche et ses fichiers associés.
    🔒 ADMIN REQUIS - Cette action est réservée aux administrateurs.
    """
    logger.warning(f"🔴 [ADMIN] Task {task_id} deletion by {token_info.get('name')}")
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    # Supprimer les fichiers et proxies associés
    db.files.delete_files_by_task(task_id)
    db.queues.clear_task_queue(task_id)
    db.tasks.delete_task(task_id)

    return {"status": "deleted", "task_id": task_id}


@router.post("/tasks/{task_id}/pause-ffmpeg")
async def pause_task_ffmpeg(task_id: int, token_info: Dict = Depends(verify_token)):
    """
    Demande la pause FFmpeg via le système de commandes.
    Nécessite authentification.

    Le worker recevra la commande PAUSE lors du prochain heartbeat
    et enverra SIGSTOP à son processus FFmpeg local.

    Reprise possible avec resume-ffmpeg (commande RESUME → SIGCONT).
    """
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    if task.status != TaskStatus.PROXYING:
        raise HTTPException(400, f"Task not in PROXYING status: {task.status.value}")

    # Trouver le worker qui traite cette tâche
    if not task.assigned_worker_id:
        raise HTTPException(400, "Task has no assigned worker")

    worker = db.queues.get_worker(task.assigned_worker_id)
    if not worker:
        raise HTTPException(400, f"Worker {task.assigned_worker_id} not found")

    if worker.status != WorkerStatus.WORKING:
        raise HTTPException(400, f"Worker not working: {worker.status.value}")

    # Envoyer la commande PAUSE au worker
    if not db.queues.set_worker_command(task.assigned_worker_id, "PAUSE"):
        raise HTTPException(500, "Failed to set PAUSE command")

    logger.info(f"Sent PAUSE command to worker {task.assigned_worker_id} for task {task_id}")

    # Mettre la tâche en PAUSED_MID_TRANSCODE (pas PAUSED!)
    # PAUSED_MID_TRANSCODE = FFmpeg gelé, reprise possible avec resume-ffmpeg
    # PAUSED = pause générique hors transcode
    db.update_task_status(task_id, TaskStatus.PAUSED_MID_TRANSCODE)

    return {
        "status": "pause_requested",
        "message": "PAUSE command sent - FFmpeg will pause on next heartbeat",
        "task_id": task_id,
        "worker_id": task.assigned_worker_id
    }


@router.post("/tasks/{task_id}/resume-ffmpeg")
async def resume_task_ffmpeg(task_id: int, token_info: Dict = Depends(verify_token)):
    """
    Demande la reprise FFmpeg via le système de commandes.
    Nécessite authentification.

    Le worker recevra la commande RESUME lors du prochain heartbeat
    et enverra SIGCONT à son processus FFmpeg local.
    """
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    # Vérifier PAUSED_MID_TRANSCODE (pas PAUSED!)
    if task.status != TaskStatus.PAUSED_MID_TRANSCODE:
        raise HTTPException(400, f"Task not in PAUSED_MID_TRANSCODE status: {task.status.value}")

    # Trouver le worker qui traite cette tâche
    if not task.assigned_worker_id:
        raise HTTPException(400, "Task has no assigned worker")

    worker = db.queues.get_worker(task.assigned_worker_id)
    if not worker:
        raise HTTPException(400, f"Worker {task.assigned_worker_id} not found")

    # Envoyer la commande RESUME au worker
    if not db.queues.set_worker_command(task.assigned_worker_id, "RESUME"):
        raise HTTPException(500, "Failed to set RESUME command")

    logger.info(f"Sent RESUME command to worker {task.assigned_worker_id} for task {task_id}")

    # Remettre la tâche en PROXYING
    db.update_task_status(task_id, TaskStatus.PROXYING)

    return {
        "status": "resume_requested",
        "message": "RESUME command sent - FFmpeg will resume on next heartbeat",
        "task_id": task_id,
        "worker_id": task.assigned_worker_id
    }


@router.post("/tasks/{task_id}/kill-ffmpeg")
async def kill_task_ffmpeg(
    task_id: int,
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_admin())
):
    """
    Demande l'arrêt FFmpeg via le système de commandes.
    🔒 ADMIN REQUIS - Cette action est réservée aux administrateurs.

    Le worker recevra la commande KILL lors du prochain heartbeat
    et enverra SIGKILL à son processus FFmpeg local, puis libérera la tâche.
    """
    logger.warning(f"🔴 [ADMIN] Kill FFmpeg for task {task_id} by {token_info.get('name')}")
    db = get_db()

    task = db.tasks.get_task(task_id)
    if not task:
        raise HTTPException(404, f"Task not found: {task_id}")

    if task.status not in (TaskStatus.PROXYING, TaskStatus.PAUSED_MID_TRANSCODE):
        raise HTTPException(400, f"Task not in PROXYING or PAUSED_MID_TRANSCODE status: {task.status.value}")

    # Message d'erreur pour les tâches arrêtées manuellement
    manual_stop_error = "Arrêté manuellement par l'utilisateur"

    # Trouver le worker qui traite cette tâche
    if not task.assigned_worker_id:
        # Pas de worker assigné, on peut directement mettre en ERROR
        db.update_task_status(
            task_id, TaskStatus.ERROR,
            message="Killed by user (no worker)",
            proxy_error=manual_stop_error
        )
        return {
            "status": "killed",
            "message": "Task set to ERROR (no worker assigned)",
            "task_id": task_id
        }

    worker = db.queues.get_worker(task.assigned_worker_id)
    if not worker:
        # Worker non trouvé, on peut directement mettre en ERROR
        db.update_task_status(
            task_id, TaskStatus.ERROR,
            message="Killed by user (worker not found)",
            proxy_error=manual_stop_error
        )
        return {
            "status": "killed",
            "message": "Task set to ERROR (worker not found)",
            "task_id": task_id
        }

    # Envoyer la commande KILL au worker
    if not db.queues.set_worker_command(task.assigned_worker_id, "KILL"):
        raise HTTPException(500, "Failed to set KILL command")

    logger.info(f"Sent KILL command to worker {task.assigned_worker_id} for task {task_id}")

    # Mettre la tâche en ERROR immédiatement
    db.update_task_status(
        task_id, TaskStatus.ERROR,
        message="Killed by user",
        proxy_error=manual_stop_error
    )

    return {
        "status": "kill_requested",
        "message": "KILL command sent - FFmpeg will be terminated on next heartbeat",
        "task_id": task_id,
        "worker_id": task.assigned_worker_id
    }


# =============================================================================
# PIPELINE STATUS (compatibilité dashboard)
# =============================================================================

@router.get("/pipeline/status")
async def get_pipeline_status(token_info: Dict = Depends(verify_token)):
    """Récupère le statut complet du pipeline. Nécessite authentification."""
    db = get_db()
    config = db.queues.get_config()
    stats = db.get_combined_stats()

    # Compter les tâches par statut
    all_tasks = db.tasks.get_all_tasks()
    status_counts = {}
    for status in TaskStatus:
        status_counts[status.value.lower()] = sum(1 for t in all_tasks if t.status == status)

    # Compter les workers actifs
    workers = db.queues.get_workers_summary()
    scans_running = sum(1 for t in all_tasks if t.status == TaskStatus.SCANNING)

    return {
        "mode": config.pipeline_mode.value,
        "auto_sync_enabled": config.auto_sync_enabled,
        "last_auto_sync": config.last_auto_sync,
        "last_mode_change": None,  # Non implémenté
        "tasks": {
            "synced": status_counts.get("ready", 0),
            "scanning": status_counts.get("scanning", 0),
            "scanned": status_counts.get("scanned", 0),
            "queued": status_counts.get("queued", 0),
            "proxying": status_counts.get("proxying", 0),
            "paused": status_counts.get("paused", 0),
            "completed": status_counts.get("done", 0) + status_counts.get("done_with_errors", 0),
            "error": status_counts.get("error", 0),
        },
        "proxy_queue": {
            "queued": db.queues.get_pending_count(),
            "processing": sum(1 for t in all_tasks if t.status == TaskStatus.PROXYING),
        },
        "scans_running": scans_running,
        "max_concurrent_scans": 1,  # Configurable
        "global_pause": config.global_pause,
    }


@router.get("/pipeline/mode")
async def get_pipeline_mode(token_info: Dict = Depends(verify_token)):
    """Récupère le mode du pipeline. Nécessite authentification."""
    db = get_db()
    config = db.queues.get_config()
    return {"mode": config.pipeline_mode.value}


@router.post("/pipeline/mode")
async def set_pipeline_mode_endpoint(
    mode: str,
    stop_current_task: bool = False,
    token_info: Dict = Depends(verify_token)
):
    """
    Change le mode du pipeline. Nécessite authentification.

    Comportement de chaque mode:
    - MANUAL: Pas d'auto-sync, tout manuel
    - SEMI_AUTO: Auto-sync B1, utilisateur déclenche le traitement
    - FULL_AUTO: Auto-sync B1 + traitement automatique complet
    """
    db = get_db()

    try:
        new_mode = PipelineMode(mode)
    except ValueError:
        raise HTTPException(400, f"Invalid pipeline mode: {mode}")

    config = db.queues.get_config()
    old_mode = config.pipeline_mode

    # Utiliser set_pipeline_mode() qui gère aussi auto_sync_enabled
    new_config = db.queues.set_pipeline_mode(new_mode)

    # Forcer un sync immédiat si on passe en mode avec auto-sync
    sync_triggered = False
    if new_mode in (PipelineMode.SEMI_AUTO, PipelineMode.FULL_AUTO):
        from orchestrator_v3 import get_orchestrator
        orchestrator = get_orchestrator()
        orchestrator.force_sync_now()
        sync_triggered = True
        logger.info(f"Mode changed to {new_mode.value}, forcing immediate B1 sync")

    return {
        "status": "updated",
        "old_mode": old_mode.value,
        "new_mode": new_mode.value,
        "auto_sync_enabled": new_config.auto_sync_enabled,
        "sync_triggered": sync_triggered,
        "message": f"Pipeline mode changed from {old_mode.value} to {new_mode.value}"
    }


@router.get("/pipeline/config")
async def get_pipeline_config(token_info: Dict = Depends(verify_token)):
    """Récupère la configuration du pipeline. Nécessite authentification."""
    db = get_db()
    config = db.queues.get_config()

    return {
        "id": 1,
        "mode": config.pipeline_mode.value,
        "auto_sync_enabled": config.auto_sync_enabled,
        "auto_sync_interval": config.auto_sync_interval_seconds,
        "max_concurrent_scans": 1,
        "last_auto_sync": config.last_auto_sync,
        "last_mode_change": None,
        "updated_at": None,
        "updated_by": None,
    }


@router.patch("/pipeline/config")
async def patch_pipeline_config(
    auto_sync_enabled: Optional[bool] = None,
    auto_sync_interval: Optional[int] = None,
    max_concurrent_scans: Optional[int] = None,
    token_info: Dict = Depends(verify_token)
):
    """Met à jour la configuration du pipeline. Nécessite authentification."""
    db = get_db()

    updates = {}
    if auto_sync_enabled is not None:
        updates["auto_sync_enabled"] = auto_sync_enabled
    if auto_sync_interval is not None:
        updates["auto_sync_interval_seconds"] = auto_sync_interval

    config = db.queues.update_config(**updates)

    return {
        "status": "updated",
        "config": {
            "id": 1,
            "mode": config.pipeline_mode.value,
            "auto_sync_enabled": config.auto_sync_enabled,
            "auto_sync_interval": config.auto_sync_interval_seconds,
            "max_concurrent_scans": 1,
            "last_auto_sync": config.last_auto_sync,
            "last_mode_change": None,
            "updated_at": None,
            "updated_by": None,
        }
    }


# =============================================================================
# DÉDUPLICATION (v3.3.0 - Optimisation proxies)
# =============================================================================

class DedupAddRequest(BaseModel):
    """Requête d'ajout au cache de déduplication."""
    source_hash: str
    proxy_id: int
    proxy_path: str
    source_size: int
    source_duration_ms: Optional[int] = None


@router.get("/dedup/check")
async def check_dedup_cache(
    hash: str = Query(..., description="Hash SHA256 du fichier source")
):
    """
    Vérifie si un proxy existe déjà pour ce hash source.

    Endpoint PUBLIC (appelé par workers internes).

    Returns:
        - found: true si proxy existe
        - proxy_path: chemin du proxy existant (si trouvé)
        - proxy_id: ID du proxy (si trouvé)
    """
    db = get_db()

    result = db.files.check_deduplication(hash)

    if result:
        logger.debug(f"Dedup cache HIT: {hash[:16]}... -> {result['proxy_path']}")
        return {
            "found": True,
            "proxy_id": result["proxy_id"],
            "proxy_path": result["proxy_path"]
        }

    logger.debug(f"Dedup cache MISS: {hash[:16]}...")
    return {"found": False}


@router.post("/dedup/add")
async def add_to_dedup_cache(request: DedupAddRequest):
    """
    Ajoute un proxy au cache de déduplication après génération réussie.

    Endpoint PUBLIC (appelé par workers internes).

    Args:
        source_hash: Hash SHA256 du fichier source
        proxy_id: ID du proxy généré
        proxy_path: Chemin du proxy
        source_size: Taille du fichier source en bytes
        source_duration_ms: Durée du fichier source en ms (optionnel)
    """
    db = get_db()

    try:
        db.files.add_to_dedup_cache(
            source_hash=request.source_hash,
            proxy_id=request.proxy_id,
            proxy_path=request.proxy_path,
            source_size=request.source_size,
            source_duration_ms=request.source_duration_ms
        )

        logger.info(f"Dedup cache ADD: {request.source_hash[:16]}... -> {request.proxy_path}")

        return {
            "status": "added",
            "source_hash": request.source_hash,
            "proxy_id": request.proxy_id
        }

    except Exception as e:
        logger.error(f"Erreur ajout cache dedup: {e}")
        raise HTTPException(500, f"Failed to add to dedup cache: {e}")


@router.get("/dedup/stats")
async def get_dedup_stats(token_info: Dict = Depends(verify_token)):
    """
    Retourne les statistiques de déduplication. Nécessite authentification.
    """
    db = get_db()
    stats = db.files.get_global_stats()

    return {
        "cached_entries": stats.get("deduplication", {}).get("cached_entries", 0),
        "total_uses": stats.get("deduplication", {}).get("total_uses", 0),
        "estimated_savings": stats.get("deduplication", {}).get("total_uses", 0)  # Chaque use = 1 proxy évité
    }


# =============================================================================
# WORKERS (endpoints compatibilité dashboard)
# =============================================================================

@router.post("/workers/active-count")
async def set_workers_active_count(count: int, token_info: Dict = Depends(verify_token)):
    """Définit le nombre de workers actifs. Nécessite authentification."""
    db = get_db()

    if count < 1 or count > 3:
        raise HTTPException(400, "Count must be between 1 and 3")

    # set_active_workers_count gère tout : update config + sync enabled/disabled
    config = db.queues.set_active_workers_count(count)

    return {
        "status": "updated",
        "active_count": config.active_workers_count,
        "message": f"{config.active_workers_count} worker(s) actif(s)",
    }


@router.post("/workers/pause-all")
async def pause_all_workers(token_info: Dict = Depends(verify_token)):
    """Met tous les workers en pause globale. Nécessite authentification."""
    db = get_db()
    db.queues.set_global_pause(True)

    return {"status": "paused", "message": "All workers paused"}


@router.post("/workers/resume-all")
async def resume_all_workers(token_info: Dict = Depends(verify_token)):
    """Reprend tous les workers. Nécessite authentification."""
    db = get_db()
    db.queues.set_global_pause(False)

    return {"status": "resumed", "message": "All workers resumed"}


# =============================================================================
# FFMPEG PROFILES (endpoints compatibilité dashboard)
# =============================================================================

# Import pour détection hardware VAAPI/QSV
from proxy_factory import check_qsv_available, check_vaapi_available
import yaml

# Cache pour éviter de relire le YAML à chaque requête
_ffmpeg_profiles_cache = None
_ffmpeg_profiles_cache_time = None
_hardware_available_cache = None

def _load_ffmpeg_profiles_yaml() -> Dict:
    """Charge les profils FFmpeg depuis le fichier YAML avec cache."""
    global _ffmpeg_profiles_cache, _ffmpeg_profiles_cache_time
    import time

    config_path = os.path.join(os.environ.get("CONFIG_DIR", "/app/config"), "ffmpeg_profiles.yaml")

    # Cache valide 60 secondes
    current_time = time.time()
    if _ffmpeg_profiles_cache and _ffmpeg_profiles_cache_time and (current_time - _ffmpeg_profiles_cache_time) < 60:
        return _ffmpeg_profiles_cache

    try:
        with open(config_path, "r") as f:
            data = yaml.safe_load(f) or {}
        _ffmpeg_profiles_cache = data
        _ffmpeg_profiles_cache_time = current_time
        return data
    except Exception as e:
        logging.getLogger(__name__).warning(f"Impossible de charger ffmpeg_profiles.yaml: {e}")
        return {"profiles": {}, "hardware_required": {}, "metadata": {}}

def _check_hardware_status() -> Dict[str, bool]:
    """Vérifie la disponibilité du hardware (VAAPI, QSV, CUDA) avec cache."""
    global _hardware_available_cache

    # Cache la détection (ne change pas en runtime)
    if _hardware_available_cache is None:
        vaapi_available = check_vaapi_available()
        _hardware_available_cache = {
            "vaapi_available": vaapi_available,
            "qsv_available": vaapi_available,  # Alias pour compatibilité (VAAPI = QSV sur Linux)
            "cuda_available": False,  # TODO: implémenter si besoin
        }
        logging.getLogger(__name__).info(f"Hardware détecté: VAAPI={'disponible' if vaapi_available else 'non disponible'}")

    return _hardware_available_cache


@router.get("/ffmpeg/profiles")
async def get_ffmpeg_profiles(token_info: Optional[Dict] = Depends(verify_token_optional)):
    """Liste tous les profils FFmpeg avec détection hardware. Auth optionnelle (workers internes)."""
    db = get_db()
    profiles = db.queues.get_all_profiles()
    config = db.queues.get_config()

    # Charger les données YAML pour récupérer hwaccel
    yaml_data = _load_ffmpeg_profiles_yaml()
    yaml_profiles = yaml_data.get("profiles", {})
    hardware_required = yaml_data.get("hardware_required", {})
    metadata = yaml_data.get("metadata", {})

    # Vérifier le hardware disponible
    hardware_status = _check_hardware_status()

    # Trouver le profil par défaut
    default_profile = next((p.id for p in profiles if p.is_default), "proxy_h265_720p")

    return {
        "profiles": [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "codec": p.codec,
                "preset": p.preset,
                "resolution": p.resolution,
                "quality": p.crf,
                "hwaccel": yaml_profiles.get(p.id, {}).get("hwaccel", "none"),
                "container": yaml_profiles.get(p.id, {}).get("container", "mov"),
            }
            for p in profiles
        ],
        "active_profile": config.active_ffmpeg_profile,
        "default_profile": default_profile,
        "hardware_required": hardware_required,
        "hardware_status": hardware_status,
        "metadata": metadata,
    }


@router.get("/ffmpeg/profile")
async def get_active_ffmpeg_profile(token_info: Optional[Dict] = Depends(verify_token_optional)):
    """Récupère le profil FFmpeg actif avec info hardware. Auth optionnelle (workers internes)."""
    db = get_db()
    config = db.queues.get_config()
    profiles = db.queues.get_all_profiles()

    # Charger les données YAML pour récupérer hwaccel
    yaml_data = _load_ffmpeg_profiles_yaml()
    yaml_profiles = yaml_data.get("profiles", {})
    hardware_status = _check_hardware_status()

    active = next((p for p in profiles if p.id == config.active_ffmpeg_profile), None)
    active_hwaccel = yaml_profiles.get(config.active_ffmpeg_profile, {}).get("hwaccel", "none")

    return {
        "active_profile": config.active_ffmpeg_profile,
        "profile_name": active.name if active else "Unknown",
        "profile_description": active.description if active else "",
        "hwaccel": active_hwaccel,
        "hardware_status": hardware_status,
    }


@router.post("/ffmpeg/profile")
async def set_active_ffmpeg_profile_compat(profile_id: str, token_info: Dict = Depends(verify_token)):
    """Définit le profil FFmpeg actif (compatibilité dashboard). Nécessite authentification."""
    db = get_db()

    if db.queues.set_active_profile(profile_id):
        profiles = db.queues.get_all_profiles()
        profile = next((p for p in profiles if p.id == profile_id), None)

        return {
            "status": "activated",
            "old_profile": None,
            "new_profile": profile_id,
            "profile_name": profile.name if profile else profile_id,
            "warning": None,
        }
    else:
        raise HTTPException(404, f"Profile not found: {profile_id}")


# =============================================================================
# BACKUP HEALTH (compatibilité dashboard)
# =============================================================================

@router.get("/backup/health")
async def get_backup_health():
    """Vérifie la santé de l'API B1."""
    from brique1_sync_v3 import check_backup_api_health
    return await check_backup_api_health()


# =============================================================================
# WEBHOOKS - Communication inter-briques
# =============================================================================
# Ces endpoints reçoivent les événements des autres briques.
# Utilise le système EventBus pour l'idempotence et la traçabilité.
# =============================================================================

from fastapi import Request, Header

@router.post("/webhook/events")
async def receive_event(
    request: Request,
    x_event_id: Optional[str] = Header(None, alias="X-Event-ID"),
    x_event_type: Optional[str] = Header(None, alias="X-Event-Type"),
    x_event_source: Optional[str] = Header(None, alias="X-Event-Source"),
):
    """
    Endpoint unifié pour recevoir les événements inter-briques.

    Headers requis:
    - X-Event-ID: UUID unique pour idempotence
    - X-Event-Type: Type d'événement (JOB_VERIFIED, etc.)
    - X-Event-Source: Brique source (B1_BACKUP, etc.)

    Body JSON:
    {
        "event_id": "...",
        "event_type": "JOB_VERIFIED",
        "source": "B1_BACKUP",
        "payload": {...},
        "created_at": "..."
    }
    """
    import sys
    import os

    # Ajouter shared au path si nécessaire
    shared_path = "/app/mnt_shared"
    if shared_path not in sys.path:
        sys.path.insert(0, shared_path)

    try:
        from messaging import get_event_bus, EventType
    except ImportError:
        # Fallback si le module n'est pas disponible
        logger.warning("messaging module not available, processing event directly")
        data = await request.json()
        return await _process_event_directly(data)

    bus = get_event_bus()

    # Récupérer l'event_id depuis header ou body
    data = await request.json()
    event_id = x_event_id or data.get("event_id")

    if not event_id:
        raise HTTPException(400, "Missing event_id (header X-Event-ID or body)")

    # Vérification idempotence
    if bus.is_already_processed(event_id):
        logger.debug(f"Event {event_id[:8]}... already processed, skipping")
        return {
            "status": "already_processed",
            "event_id": event_id
        }

    # Traiter l'événement selon son type
    event_type = x_event_type or data.get("event_type")
    payload = data.get("payload", {})

    try:
        if event_type == "JOB_VERIFIED":
            result = await _handle_job_verified(payload)
        elif event_type == "JOB_DELETED":
            result = await _handle_job_deleted(payload)
        elif event_type == "JOB_PATH_CHANGED":
            result = await _handle_job_path_changed(payload)
        else:
            logger.warning(f"Unknown event type: {event_type}")
            result = {"status": "ignored", "reason": f"Unknown event type: {event_type}"}

        # Marquer comme traité (idempotence)
        bus.record_processed(event_id, "B2_PREP")

        return {
            "status": "processed",
            "event_id": event_id,
            "event_type": event_type,
            "result": result
        }

    except Exception as e:
        logger.error(f"Error processing event {event_id[:8]}...: {e}")
        raise HTTPException(500, f"Error processing event: {str(e)}")


@router.post("/webhook/backup-complete")
async def webhook_backup_complete(request: Request):
    """
    Endpoint legacy pour rétrocompatibilité avec B1.

    B1 appelle cet endpoint quand un job passe en VERIFIED_OK.
    Redirige vers le système d'événements unifié.
    """
    data = await request.json()

    # Convertir en format événement
    job_id = data.get("job_id")
    if not job_id:
        raise HTTPException(400, "Missing job_id")

    payload = {
        "job_id": job_id,
        "final_path": data.get("final_path"),
        "operator_name": data.get("operator_name") or data.get("cadreur"),
        "camera_name": data.get("camera_name") or data.get("camera"),
        "shoot_date": data.get("shoot_date"),
        "total_files": data.get("total_files", 0),
        "total_size": data.get("total_size", 0),
    }

    result = await _handle_job_verified(payload)

    return {
        "status": "received",
        "job_id": job_id,
        "result": result
    }


async def _handle_job_verified(payload: dict) -> dict:
    """
    Traite un événement JOB_VERIFIED (job B1 vérifié OK).

    Crée une tâche B2 si elle n'existe pas déjà.
    """
    from pipeline import create_task_from_webhook

    job_id = payload.get("job_id")
    final_path = payload.get("final_path")

    if not job_id or not final_path:
        return {"status": "skipped", "reason": "Missing job_id or final_path"}

    # Créer la tâche via pipeline.py
    task_id = create_task_from_webhook(
        job_id=job_id,
        final_path=final_path,
        operator_name=payload.get("operator_name"),
        camera_name=payload.get("camera_name"),
        shoot_date=payload.get("shoot_date"),
        total_files=payload.get("total_files", 0),
        total_size=payload.get("total_size", 0),
    )

    if task_id:
        logger.info(f"Task {task_id} created from JOB_VERIFIED event (job: {job_id})")
        return {"status": "created", "task_id": task_id}
    else:
        return {"status": "exists", "reason": "Task already exists for this job"}


async def _handle_job_deleted(payload: dict) -> dict:
    """
    Traite un événement JOB_DELETED (job B1 supprimé/archivé).

    Marque la tâche B2 correspondante comme orpheline pour qu'elle ne soit
    plus traitée et ne génère plus d'erreurs de chemin non trouvé.
    """
    job_id = payload.get("job_id")

    if not job_id:
        return {"status": "skipped", "reason": "Missing job_id"}

    db = get_db()
    task = db.tasks.get_task_by_b1_job_id(job_id)

    if not task:
        return {"status": "not_found", "reason": f"No task for job {job_id}"}

    # Marquer la tâche comme orpheline (ERROR avec message explicite)
    event = payload.get("event", "JOB_DELETED")
    actor = payload.get("actor", "B1")

    db.tasks.update_status(
        task.id,
        TaskStatus.ERROR,
        changed_by="event_bus",
        message=f"Job B1 {event.lower()} par {actor}",
        scan_error=f"Tâche orpheline: le job B1 {job_id} a été supprimé/archivé"
    )

    logger.info(f"Task {task.id} marked as orphan (B1 job {job_id} {event.lower()} by {actor})")

    return {"status": "marked_orphan", "task_id": task.id, "event": event}


async def _handle_job_path_changed(payload: dict) -> dict:
    """
    Traite un événement JOB_PATH_CHANGED (chemin du job B1 modifié).

    Met à jour le source_path de la tâche B2 pour éviter les erreurs
    de "dossier non trouvé".
    """
    job_id = payload.get("job_id")
    old_path = payload.get("old_path")
    new_path = payload.get("new_path")

    if not job_id or not new_path:
        return {"status": "error", "reason": "Missing job_id or new_path in payload"}

    db = get_db()
    task = db.tasks.get_task_by_b1_job_id(job_id)

    if not task:
        return {"status": "not_found", "reason": f"No task for job {job_id}"}

    # Mettre à jour le chemin
    old_source_path = task.source_path
    db.tasks.update_source_path(task.id, new_path)

    logger.info(
        f"Task {task.id} source_path updated: {old_source_path} → {new_path} "
        f"(B1 job {job_id})"
    )

    return {
        "status": "path_updated",
        "task_id": task.id,
        "old_path": old_source_path,
        "new_path": new_path
    }


async def _process_event_directly(data: dict) -> dict:
    """
    Fallback: traite l'événement directement sans EventBus.

    Utilisé si le module messaging n'est pas disponible.
    """
    event_type = data.get("event_type")
    payload = data.get("payload", {})

    if event_type == "JOB_VERIFIED":
        result = await _handle_job_verified(payload)
    elif event_type == "JOB_DELETED":
        result = await _handle_job_deleted(payload)
    elif event_type == "JOB_PATH_CHANGED":
        result = await _handle_job_path_changed(payload)
    else:
        result = {"status": "ignored", "reason": f"Unknown event type: {event_type}"}

    return {
        "status": "processed_directly",
        "event_type": event_type,
        "result": result
    }


# =============================================================================
# HELPERS
# =============================================================================

def _task_to_dict(task) -> dict:
    """Convertit une Task en dict pour la réponse API."""
    return {
        "id": task.id,
        "b1_job_id": task.b1_job_id,
        "b1_signature": task.b1_signature,
        "project_name": task.project_name,
        "shoot_date": task.shoot_date,
        "source_path": task.source_path,
        "operator_name": task.operator_name,
        "camera_name": task.camera_name,
        "card_label": task.card_label,
        "status": task.status.value,
        # Données B1 (attendues avant scan)
        "b1_expected_files": task.b1_expected_files,
        "b1_expected_size": task.b1_expected_size,
        # Compteurs après scan
        "files_total": task.files_total,
        "files_video_master": task.files_video_master,
        "files_camera_proxy": task.files_camera_proxy,
        "files_audio": task.files_audio,
        "files_photo": task.files_photo,
        "files_symbiote": task.files_symbiote,
        "files_system": task.files_system,
        "files_unknown": task.files_unknown,
        # Progression proxy
        "proxies_total": task.proxies_total,
        "proxies_completed": task.proxies_completed,
        "proxies_failed": task.proxies_failed,
        "proxies_skipped": task.proxies_skipped,
        "assigned_worker_id": task.assigned_worker_id,
        # Priorités (v4.1)
        "priority_offset": task.priority_offset,
        "calculated_priority": task.calculated_priority,
        "is_guest": task.is_guest,
        # Erreurs
        "scan_error": task.scan_error,
        "proxy_error": task.proxy_error,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
    }


def _worker_to_dict(worker) -> dict:
    """Convertit un Worker en dict pour la réponse API."""
    return {
        "id": worker.id,
        "enabled": worker.enabled,
        "status": worker.status.value,
        "paused": worker.paused,
        "current_task_id": worker.current_task_id,
        "current_file_name": worker.current_file_name,
        "encoding_percent": worker.encoding_percent,
        "encoding_speed": worker.encoding_speed,
        "encoding_eta_seconds": worker.encoding_eta_seconds,
        "ffmpeg_pid": worker.ffmpeg_pid,
        "files_processed": worker.files_processed,
        "files_failed": worker.files_failed,
        "last_heartbeat": worker.last_heartbeat,
    }


def _file_to_dict(file) -> dict:
    """Convertit un File en dict pour la réponse API."""
    return {
        "id": file.id,
        "task_id": file.task_id,
        "filename": file.filename,
        "relative_path": file.relative_path,
        "absolute_path": file.absolute_path,
        "file_size": file.file_size,
        "classification": file.classification.value,
        "duration_ms": file.duration_ms,
        "width": file.width,
        "height": file.height,
        "framerate": file.framerate,
        "codec_name": file.codec_name,
        # v4.3.0: Ajout bitrate pour règle "remux si <= 1080p ET <= 25 Mbps"
        "bitrate": file.bitrate,
    }


def _proxy_to_dict(proxy) -> dict:
    """Convertit un Proxy en dict pour la réponse API."""
    return {
        "id": proxy.id,
        "file_id": proxy.file_id,
        "task_id": proxy.task_id,
        "proxy_filename": proxy.proxy_filename,
        "proxy_path": proxy.proxy_path,
        "proxy_size": proxy.proxy_size,
        "status": proxy.status.value,
        "ffmpeg_profile_id": proxy.ffmpeg_profile_id,
        "generation_duration_ms": proxy.generation_duration_ms,
        "generation_speed": proxy.generation_speed,
    }


# =============================================================================
# DEBUG / DEVELOPMENT ENDPOINTS
# SEC: Ces endpoints sont désactivés par défaut en production.
# Activer avec: DEBUG_ENDPOINTS_ENABLED=true
# =============================================================================

DEBUG_ENDPOINTS_ENABLED = os.environ.get("DEBUG_ENDPOINTS_ENABLED", "").lower() == "true"

@router.post("/debug/reset")
async def debug_reset_database(
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_admin())
):
    """
    [DEV ONLY] Réinitialise complètement les bases de données B2.
    🔒 ADMIN REQUIS - Cette action est réservée aux administrateurs.
    🔒 GATED - Nécessite DEBUG_ENDPOINTS_ENABLED=true

    ATTENTION: Supprime TOUTES les tâches, fichiers, proxies et queue.
    À utiliser uniquement pendant le développement/tests.
    """
    # SEC: Gate debug endpoints in production
    if not DEBUG_ENDPOINTS_ENABLED:
        raise HTTPException(
            status_code=403,
            detail="Debug endpoints are disabled. Set DEBUG_ENDPOINTS_ENABLED=true to enable."
        )
    logger.warning(f"🔴 [ADMIN] Database reset initiated by {token_info.get('name')} ({token_info.get('role')})")
    db = get_db()

    results = {
        "tasks_deleted": 0,
        "files_deleted": 0,
        "proxies_deleted": 0,
        "queue_deleted": 0,
        "workers_reset": 0,
    }

    try:
        # 1. Vider la file_queue
        with db.queues._get_conn() as conn:
            cursor = conn.execute("DELETE FROM file_queue")
            results["queue_deleted"] = cursor.rowcount
            conn.commit()

        # 2. Vider les proxies
        with db.files._get_conn() as conn:
            cursor = conn.execute("DELETE FROM proxies")
            results["proxies_deleted"] = cursor.rowcount
            conn.commit()

        # 3. Vider les fichiers
        with db.files._get_conn() as conn:
            cursor = conn.execute("DELETE FROM files")
            results["files_deleted"] = cursor.rowcount
            conn.commit()

        # 4. Vider les symbiotes
        with db.files._get_conn() as conn:
            conn.execute("DELETE FROM symbiotes")
            conn.commit()

        # 5. Vider les tâches
        with db.tasks._get_conn() as conn:
            cursor = conn.execute("DELETE FROM tasks")
            results["tasks_deleted"] = cursor.rowcount
            # Vider aussi l'historique
            conn.execute("DELETE FROM task_history")
            conn.commit()

        # 6. Remettre les workers en STANDBY
        with db.queues._get_conn() as conn:
            cursor = conn.execute("""
                UPDATE workers_state
                SET status = 'STANDBY',
                    current_task_id = NULL,
                    current_file_id = NULL,
                    current_file_name = NULL,
                    encoding_percent = 0,
                    encoding_speed = 0,
                    encoding_eta_seconds = 0,
                    last_heartbeat = NULL
                WHERE enabled = 1
            """)
            results["workers_reset"] = cursor.rowcount
            conn.commit()

        logger.warning(f"[DEBUG] Database reset: {results}")

        return {
            "status": "reset_complete",
            "message": "Toutes les données B2 ont été supprimées",
            "deleted": results
        }

    except Exception as e:
        logger.error(f"[DEBUG] Reset failed: {e}")
        raise HTTPException(500, f"Reset failed: {str(e)}")


@router.post("/debug/reset-tasks")
async def debug_reset_tasks_only(
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_admin())
):
    """
    [DEV ONLY] Reset "soft" : réinitialise les tâches et fichiers, préserve le cache de déduplication.
    🔒 ADMIN REQUIS - Cette action est réservée aux administrateurs.
    🔒 GATED - Nécessite DEBUG_ENDPOINTS_ENABLED=true

    PRÉSERVE:
    - prep_files.db : deduplication_cache (hash → chemin proxy)
    - prep_queues.db : global_config, ffmpeg_profiles
    - Fichiers proxy sur disque (PROXIES/)

    EFFACE:
    - prep_tasks.db : tasks, task_history
    - prep_files.db : files, proxies, symbiotes (entrées BDD seulement)
    - prep_queues.db : file_queue
    - Nettoie workers_state.current_task_id

    Permet de réimporter les tâches depuis B1. Lors de la génération proxy,
    le worker vérifiera le cache de déduplication et copiera les proxies
    existants au lieu de les régénérer (~50ms vs plusieurs minutes).
    """
    # SEC: Gate debug endpoints in production
    if not DEBUG_ENDPOINTS_ENABLED:
        raise HTTPException(
            status_code=403,
            detail="Debug endpoints are disabled. Set DEBUG_ENDPOINTS_ENABLED=true to enable."
        )

    logger.warning(f"🟠 [ADMIN] Tasks-only reset initiated by {token_info.get('name')} ({token_info.get('role')})")
    db = get_db()

    results = {
        "tasks_deleted": 0,
        "history_deleted": 0,
        "files_deleted": 0,
        "proxies_deleted": 0,
        "symbiotes_deleted": 0,
        "queue_cleared": 0,
        "workers_reset": 0,
        "dedup_cache_preserved": 0,
    }

    try:
        # 1. Vider la file_queue
        with db.queues._get_conn() as conn:
            cursor = conn.execute("DELETE FROM file_queue")
            results["queue_cleared"] = cursor.rowcount
            conn.commit()

        # 2. Nettoyer les workers proxy (enlever current_task_id)
        with db.queues._get_conn() as conn:
            cursor = conn.execute("""
                UPDATE workers_state
                SET status = 'STANDBY',
                    current_task_id = NULL,
                    current_file_id = NULL,
                    current_file_name = NULL,
                    encoding_percent = 0,
                    encoding_speed = 0,
                    encoding_eta_seconds = 0
                WHERE current_task_id IS NOT NULL
            """)
            results["workers_reset"] = cursor.rowcount

            # 2b. Nettoyer les scan workers (workers_meta_state)
            cursor = conn.execute("""
                UPDATE workers_meta_state
                SET status = 'STANDBY',
                    current_task_id = NULL,
                    current_folder = NULL
                WHERE current_task_id IS NOT NULL
            """)
            results["scan_workers_reset"] = cursor.rowcount
            conn.commit()

        # 3. Vider proxies, symbiotes, files (dans cet ordre pour les FK)
        with db.files._get_conn() as conn:
            cursor = conn.execute("DELETE FROM proxies")
            results["proxies_deleted"] = cursor.rowcount
            cursor = conn.execute("DELETE FROM symbiotes")
            results["symbiotes_deleted"] = cursor.rowcount
            cursor = conn.execute("DELETE FROM files")
            results["files_deleted"] = cursor.rowcount
            # NE PAS toucher à deduplication_cache !
            conn.commit()

        # 4. Vider les tâches et l'historique
        with db.tasks._get_conn() as conn:
            cursor = conn.execute("DELETE FROM tasks")
            results["tasks_deleted"] = cursor.rowcount
            cursor = conn.execute("DELETE FROM task_history")
            results["history_deleted"] = cursor.rowcount
            conn.commit()

        # 5. Compter le cache de déduplication préservé
        with db.files._get_conn() as conn:
            results["dedup_cache_preserved"] = conn.execute(
                "SELECT COUNT(*) FROM deduplication_cache"
            ).fetchone()[0]

        logger.warning(f"[DEBUG] Tasks-only reset: {results}")

        return {
            "status": "reset_tasks_complete",
            "message": f"Réinitialisation effectuée. Cache de déduplication préservé ({results['dedup_cache_preserved']} entrées).",
            "deleted": {
                "tasks": results["tasks_deleted"],
                "history": results["history_deleted"],
                "files": results["files_deleted"],
                "proxies": results["proxies_deleted"],
                "symbiotes": results["symbiotes_deleted"],
                "queue": results["queue_cleared"],
                "workers_reset": results["workers_reset"],
                "scan_workers_reset": results["scan_workers_reset"],
            },
            "preserved": {
                "dedup_cache": results["dedup_cache_preserved"],
                "proxy_files_on_disk": "Non supprimés (PROXIES/)"
            }
        }

    except Exception as e:
        logger.error(f"[DEBUG] Tasks reset failed: {e}")
        raise HTTPException(500, f"Tasks reset failed: {str(e)}")


@router.post("/debug/reindex-dedup")
async def debug_reindex_dedup_cache(
    token_info: Dict = Depends(verify_token),
    _: None = Depends(require_admin())
):
    """
    [ADMIN] Reconstruit le cache de déduplication depuis les proxies existants.

    Scanne la table proxies et ajoute au cache tous les proxies DONE
    qui ont un source_hash valide. Utile après un reset ou une migration.

    Returns:
        Dict avec statistiques de réindexation
    """
    logger.warning(f"🔄 [ADMIN] Reindex dedup cache initiated by {token_info.get('username', 'unknown')}")

    try:
        db = get_db()
        result = db.files.reindex_dedup_cache()

        return {
            "status": "reindex_complete",
            "message": f"Cache de déduplication reconstruit: {result['entries_added']} entrées ajoutées",
            "details": result
        }

    except Exception as e:
        logger.error(f"[DEBUG] Reindex dedup failed: {e}")
        raise HTTPException(500, f"Reindex dedup failed: {str(e)}")


# =============================================================================
# HELPER: NOTIFICATION B1 (v3.2.0)
# =============================================================================

def _notify_b1_proxy_status(
    b1_job_id: str,
    task_id: int,
    status: str,
    error: Optional[str] = None
) -> None:
    """
    Notifie B1 du statut de génération proxy.

    Args:
        b1_job_id: ID du job B1 correspondant
        task_id: ID de la tâche B2
        status: Statut (READY, READY_WITH_ERRORS, FAILED)
        error: Message d'erreur (optionnel)
    """
    if not _eventbus_available or not _eventbus:
        logger.debug(f"EventBus non disponible, notification B1 ignorée: PROXY_{status}")
        return

    try:
        from messaging import EventType as MsgEventType, EventSource

        # Mapper le statut vers le type d'événement
        if status == "FAILED":
            event_type = MsgEventType.PROXY_FAILED
        else:
            event_type = MsgEventType.PROXY_READY

        payload = {
            "b1_job_id": b1_job_id,
            "task_id": task_id,
            "status": status,  # READY, READY_WITH_ERRORS, FAILED
        }
        if error:
            payload["error"] = error

        # URL du webhook B1
        backup_webhook_url = os.environ.get(
            "BACKUP_WEBHOOK_URL",
            "http://ogmit-backup-api:9001/api/webhook/prep-events"
        )

        event_id = _eventbus.publish(
            event_type=event_type,
            source=EventSource.B2_PREP,
            target=EventSource.B1_BACKUP,
            payload=payload,
            target_url=backup_webhook_url,
        )

        logger.info(
            f"[Task {task_id}] PROXY_{status} publié vers B1 "
            f"(job={b1_job_id}, event_id={event_id[:8]}...)"
        )

    except Exception as e:
        logger.warning(f"Erreur notification B1 pour PROXY_{status}: {e}")
