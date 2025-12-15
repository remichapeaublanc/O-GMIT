"""
O-GMIT Brique 2 - Rushes Preparation API
=========================================
API FastAPI pour la préparation des rushes avec:
- Webhook depuis Brique 1 (push notification)
- Déduplication par deep_hash
- Mode manuel (pause, retry, skip)
- Export CSV
- Vérification miroir RUSHES ↔ PROXIES

Port: 9002
Version: 2.0.0

v2.0 - 2025-12-08
"""

import os
import asyncio
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import database as db
from pipeline import (
    create_task_from_webhook,
    create_manual_task,
    check_task_completion,
    run_proxy_step,
)
from brique1_sync import sync_all_verified_jobs, check_backup_api_health
from config import get_prep_config, get_api_port
import database as db_module  # Pour accéder aux statuts

# Configuration logging
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s - [API] - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Configuration centralisée (depuis shared/config/settings.yaml)
VERSION = "2.1.0"  # v2.1: FFmpeg profiles configurables
_config = get_prep_config()
DATA_DIR = _config.data_dir
DASH_DIR = os.environ.get("DASH_DIR", "/app/dash")  # Spécifique au container
NAS_ROOT = _config.data_mount


# =============================================================================
# Lifespan
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestion du cycle de vie de l'application."""
    # Startup
    logger.info("Démarrage Brique 2 - Rushes Preparation API v2/v3")
    db.init_database()

    # Démarrer l'orchestrateur pipeline v2 (pour API v2)
    from orchestrator import start_orchestrator, stop_orchestrator
    await start_orchestrator()
    logger.info("Pipeline Orchestrator v2 démarré")

    # Démarrer l'orchestrateur pipeline v3 (pour API v3 - nouvelle architecture)
    try:
        from orchestrator_v3 import start_orchestrator as start_v3, stop_orchestrator as stop_v3
        await start_v3()
        logger.info("Pipeline Orchestrator v3 démarré")
        _v3_orchestrator_running = True
    except ImportError as e:
        logger.warning(f"Orchestrator v3 non disponible: {e}")
        _v3_orchestrator_running = False

    yield

    # Shutdown
    await stop_orchestrator()
    logger.info("Pipeline Orchestrator v2 arrêté")

    # Arrêter v3 si démarré
    try:
        from orchestrator_v3 import stop_orchestrator as stop_v3
        await stop_v3()
        logger.info("Pipeline Orchestrator v3 arrêté")
    except Exception:
        pass

    logger.info("Arrêt Brique 2 - Rushes Preparation API")


# =============================================================================
# Application FastAPI
# =============================================================================

app = FastAPI(
    title="O-GMIT Prep API v2",
    version=VERSION,
    description="API de préparation des rushes vidéo avec déduplication",
    lifespan=lifespan,
)

# =============================================================================
# CORS - Configuration depuis settings.yaml et network.yaml
# =============================================================================
# Ref: AUDIT_B2_HARDCODED_2025-12-11.md - P1 Sécurité
# Les origines CORS sont chargées depuis la configuration centralisée.
# Fallback minimal si la configuration n'est pas disponible.

def _load_cors_origins() -> list:
    """
    Charge les origines CORS depuis la configuration centralisée.

    Sources (dans l'ordre):
    1. network.yaml: nas_ip + ports des dashboards/PWA
    2. settings.yaml: cors.extra_origins pour origines supplémentaires

    Returns:
        Liste des origines autorisées
    """
    from config import get_settings, get_network

    origins = []

    try:
        settings = get_settings()
        network = get_network()

        # 1. Récupérer l'IP du NAS depuis network.yaml
        nas_ip = network.get("network", {}).get("nas_ip", "192.168.1.200")

        # 2. Récupérer les ports depuis network.yaml
        ports = network.get("ports", {})

        # Ports des interfaces qui appellent l'API B2 Prep
        # - B2 Dash (8502): Dashboard principal de B2
        # - B1 Dash (8501): Peut ouvrir des liens vers B2
        # - B0 Hub (8000): Control center unifié
        interface_ports = [
            ports.get("prep", {}).get("dash", 8502),    # Dashboard B2
            ports.get("backup", {}).get("dash", 8501),  # Dashboard B1
            ports.get("hub", 8000),                      # Hub B0
        ]

        for port in interface_ports:
            origins.append(f"http://{nas_ip}:{port}")

        # 3. Ajouter les origines supplémentaires depuis settings.yaml
        cors_config = settings.get("cors", {})
        extra_origins = cors_config.get("extra_origins", [])
        origins.extend(extra_origins)

        logger.info(f"CORS B2: {len(origins)} origines chargées depuis config")
        logger.debug(f"CORS origins: {origins}")

    except Exception as e:
        logger.warning(f"Erreur chargement CORS config: {e}, utilisation fallback")
        # Fallback minimal sécurisé
        origins = [
            "http://192.168.1.200:8502",  # Dashboard B2
            "http://192.168.1.200:8501",  # Dashboard B1
            "http://192.168.1.200:8000",  # Hub B0
        ]

    return origins


# Charger les origines CORS au démarrage
_CORS_ORIGINS = _load_cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Token"],
)


# =============================================================================
# API v3 Router (nouvelle architecture 3 bases de données)
# =============================================================================
# Les endpoints /api/v3/* utilisent la nouvelle architecture:
# - prep_tasks.db : Tâches importées depuis B1
# - prep_queues.db : Files d'attente et workers
# - prep_files.db : Fichiers et proxies

try:
    from api_v3 import router as api_v3_router
    app.include_router(api_v3_router)
    logger.info("API v3 router mounted at /api/v3")
except ImportError as e:
    logger.warning(f"API v3 not available: {e}")


# =============================================================================
# Pydantic Models
# =============================================================================

class WebhookPayload(BaseModel):
    """Payload reçu depuis Brique 1 webhook."""
    job_id: str
    final_path: str
    operator_name: Optional[str] = None
    camera_name: Optional[str] = None
    shoot_date: Optional[str] = None
    total_files: Optional[int] = None


class ManualTaskCreate(BaseModel):
    """Création manuelle d'une tâche."""
    source_path: str
    operator_name: Optional[str] = None
    camera_name: Optional[str] = None
    shoot_date: Optional[str] = None
    priority: int = 1


class RushProxyUpdate(BaseModel):
    """Mise à jour du statut proxy d'un rush."""
    proxy_status: str
    proxy_id: Optional[str] = None
    proxy_error: Optional[str] = None


class ProxyCreate(BaseModel):
    """Création d'une entrée proxy."""
    rush_id: str
    proxy_path: str
    proxy_size: int
    generation_type: str  # "generated" | "copied"
    copied_from_proxy_id: Optional[str] = None
    generation_duration_ms: Optional[int] = None


class PriorityUpdate(BaseModel):
    """Mise à jour de la priorité."""
    priority: int


class EncodingProgressData(BaseModel):
    """Données de progression d'encodage FFmpeg envoyées par le worker."""
    task_id: Optional[str] = None
    rush_id: Optional[str] = None
    current_file: Optional[str] = None
    progress_percent: float = 0.0       # Pourcentage du fichier en cours (0-100)
    progress_eta_seconds: float = 0.0   # ETA en secondes
    encoding_speed: float = 0.0         # Vitesse d'encodage (1.0 = temps réel)
    source_duration_ms: int = 0         # Durée du fichier source


class ManualAction(BaseModel):
    """Action manuelle sur un rush."""
    action: str  # "RETRY" | "SKIP" | "FORCE"
    notes: Optional[str] = None


# =============================================================================
# Endpoints Health
# =============================================================================

@app.get("/health")
async def health():
    """Health check."""
    return {
        "status": "healthy",
        "version": VERSION,
        "timestamp": datetime.now().isoformat()
    }


@app.get("/api/info")
async def get_info():
    """Informations sur la Brique 2."""
    stats = db.get_dashboard_stats()
    return {
        "name": "Rushes Preparation",
        "version": VERSION,
        "description": "Classification, extraction métadonnées, génération proxies avec déduplication",
        "stats": stats,
    }


# =============================================================================
# Endpoints Sync (depuis Brique 1)
# =============================================================================

@app.post("/api/sync")
async def sync_from_backup(background_tasks: BackgroundTasks):
    """
    Synchronise les jobs VERIFIED_OK depuis Brique 1.
    Crée des tâches pour les jobs non encore traités.
    """
    logger.info("Synchronisation manuelle depuis Brique 1 demandée")

    # Vérifier d'abord si l'API Backup est accessible
    health = await check_backup_api_health()
    if not health.get("available"):
        raise HTTPException(
            status_code=503,
            detail=f"API Backup non accessible: {health.get('error', 'unknown')}"
        )

    # Synchroniser les jobs
    report = await sync_all_verified_jobs()

    # Lancer le pipeline pour chaque nouvelle tâche
    if report.get("tasks_created", 0) > 0:
        # Les tâches sont créées, le pipeline sera lancé automatiquement
        # via le worker ou les appels suivants
        logger.info(f"Sync: {report['tasks_created']} nouvelles tâches créées")

    return {
        "status": "completed",
        "message": f"Sync terminée: {report.get('tasks_created', 0)} tâches créées",
        "report": report
    }


@app.get("/api/sync/status")
async def get_sync_status():
    """Vérifie le statut de la connexion avec Brique 1."""
    health = await check_backup_api_health()
    return health


# =============================================================================
# Endpoints Webhook (depuis Brique 1)
# =============================================================================

@app.post("/api/webhook/backup-complete")
async def webhook_backup_complete(payload: WebhookPayload):
    """
    Webhook appelé par Brique 1 quand un job passe en VERIFIED_OK.
    Crée une tâche en statut SYNCED (workflow manuel v2).

    L'utilisateur doit ensuite cliquer sur "Scan" dans le dashboard.
    """
    logger.info(f"Webhook reçu: job={payload.job_id}, path={payload.final_path}")

    # Créer la tâche (statut SYNCED)
    task_id = create_task_from_webhook(
        job_id=payload.job_id,
        final_path=payload.final_path,
        operator_name=payload.operator_name,
        camera_name=payload.camera_name,
        shoot_date=payload.shoot_date,
    )

    if not task_id:
        # Tâche déjà existante pour ce job_id
        return {
            "status": "skipped",
            "message": f"Tâche déjà existante pour job {payload.job_id}"
        }

    return {
        "status": "accepted",
        "task_id": task_id,
        "message": "Tâche créée - En attente de scan (workflow manuel)"
    }


# =============================================================================
# Endpoints Tasks
# =============================================================================

@app.get("/api/v2/tasks")
async def list_tasks(
    status: Optional[str] = None,
    limit: int = Query(default=100, le=500),
    offset: int = 0
):
    """Liste toutes les tâches."""
    tasks = db.get_all_tasks(status=status, limit=limit, offset=offset)
    return {"tasks": tasks, "count": len(tasks)}


@app.get("/api/v2/tasks/{task_id}")
async def get_task(task_id: str):
    """Récupère une tâche par son ID."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Tâche non trouvée")
    return {"task": task}


@app.post("/api/v2/tasks")
async def create_task(payload: ManualTaskCreate):
    """
    Crée une tâche manuelle en statut SYNCED (workflow manuel v2).

    L'utilisateur doit ensuite cliquer sur "Scan" dans le dashboard.
    """
    task_id = create_manual_task(
        source_path=payload.source_path,
        operator_name=payload.operator_name,
        camera_name=payload.camera_name,
        shoot_date=payload.shoot_date,
        priority=payload.priority,
    )

    return {
        "status": "created",
        "task_id": task_id,
        "message": "Tâche créée - En attente de scan (workflow manuel)"
    }


@app.patch("/api/v2/tasks/{task_id}/priority")
async def update_task_priority(task_id: str, payload: PriorityUpdate):
    """Met à jour la priorité d'une tâche."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Tâche non trouvée")

    db.update_task_priority(task_id, payload.priority)
    return {"status": "updated", "priority": payload.priority}


@app.get("/api/v2/tasks/{task_id}/report")
async def get_task_report(task_id: str):
    """Génère un rapport complet pour une tâche."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Tâche non trouvée")

    verification = db.verify_mirror(task_id)
    rushes = db.get_rushes_by_task(task_id)

    return {
        "task": task,
        "verification": verification,
        "rushes_count": len(rushes),
    }


@app.get("/api/v2/tasks/{task_id}/verify-mirror")
async def verify_task_mirror(task_id: str):
    """Vérifie la correspondance RUSHES ↔ PROXIES."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Tâche non trouvée")

    result = db.verify_mirror(task_id)
    return result


# =============================================================================
# Endpoints Rushes
# =============================================================================

@app.get("/api/v2/rushes/{rush_id}")
async def get_rush(rush_id: str):
    """Récupère un rush par son ID."""
    rush = db.get_rush(rush_id)
    if not rush:
        raise HTTPException(status_code=404, detail="Rush non trouvé")
    return rush


@app.get("/api/v2/tasks/{task_id}/rushes")
async def get_task_rushes(
    task_id: str,
    proxy_status: Optional[str] = None,
    is_duplicate: Optional[bool] = None
):
    """Liste les rushes d'une tâche."""
    rushes = db.get_rushes_by_task(
        task_id,
        proxy_status=proxy_status,
        is_duplicate=is_duplicate
    )
    return {"rushes": rushes, "count": len(rushes)}


@app.post("/api/v2/rushes/{rush_id}/action")
async def set_rush_manual_action(rush_id: str, payload: ManualAction):
    """Définit une action manuelle sur un rush (RETRY, SKIP, FORCE)."""
    rush = db.get_rush(rush_id)
    if not rush:
        raise HTTPException(status_code=404, detail="Rush non trouvé")

    if payload.action not in ["RETRY", "SKIP", "FORCE"]:
        raise HTTPException(status_code=400, detail="Action invalide")

    db.update_rush_manual_action(rush_id, payload.action, payload.notes)

    # Si RETRY, remettre en queue
    if payload.action == "RETRY":
        db.update_rush_proxy_status(rush_id, "QUEUED")

    return {"status": "updated", "action": payload.action}


# =============================================================================
# Endpoints Proxy Queue
# =============================================================================

@app.get("/api/v2/proxy/queue")
async def get_proxy_queue(limit: int = Query(default=50, le=200)):
    """Récupère la file d'attente des proxies."""
    queue = db.get_proxy_queue(limit=limit)
    paused = db.is_queue_paused()
    return {"queue": queue, "count": len(queue), "paused": paused}


@app.get("/api/v2/proxy/by-hash/{deep_hash}")
async def get_proxy_by_hash(deep_hash: str):
    """Récupère le proxy existant pour un hash."""
    proxy = db.get_proxy_for_hash(deep_hash)
    if not proxy:
        raise HTTPException(status_code=404, detail="Aucun proxy pour ce hash")
    return proxy


@app.get("/api/v2/queue/status")
async def get_queue_status():
    """Récupère le statut de la queue."""
    paused = db.is_queue_paused()
    return {"paused": paused}


@app.post("/api/v2/queue/pause")
async def pause_queue():
    """Met la queue en pause."""
    db.set_queue_paused(True, by="user")
    return {"status": "paused"}


@app.post("/api/v2/queue/resume")
async def resume_queue():
    """Reprend la queue."""
    db.set_queue_paused(False, by="user")
    return {"status": "resumed"}


# =============================================================================
# Endpoints Worker (internes)
# =============================================================================

@app.patch("/api/v2/worker/rushes/{rush_id}/proxy")
async def worker_update_rush_proxy(rush_id: str, payload: RushProxyUpdate):
    """Met à jour le statut proxy d'un rush (appelé par le worker)."""
    db.update_rush_proxy_status(
        rush_id,
        payload.proxy_status,
        proxy_id=payload.proxy_id
    )
    return {"status": "updated"}


@app.post("/api/v2/worker/proxies")
async def worker_create_proxy(payload: ProxyCreate):
    """Crée une entrée proxy (appelé par le worker)."""
    proxy_id = db.create_proxy(
        rush_id=payload.rush_id,
        proxy_path=payload.proxy_path,
        proxy_size=payload.proxy_size,
        generation_type=payload.generation_type,
        copied_from_proxy_id=payload.copied_from_proxy_id,
        generation_duration_ms=payload.generation_duration_ms,
    )
    return {"proxy_id": proxy_id}


@app.post("/api/v2/worker/tasks/{task_id}/check-completion")
async def worker_check_task_completion(task_id: str):
    """Vérifie si une tâche est complète (appelé par le worker)."""
    is_complete = check_task_completion(task_id)
    return {"complete": is_complete}


# Variables globales pour le heartbeat du worker
_worker_last_heartbeat: Optional[str] = None
_worker_current_file: Optional[str] = None
_worker_stop_requested: bool = False

# Variables globales pour la progression d'encodage FFmpeg
_encoding_progress: Optional[Dict[str, Any]] = None
_encoding_progress_timestamp: Optional[str] = None


@app.post("/api/v2/worker/heartbeat")
async def worker_heartbeat(
    current_file: Optional[str] = None,
    worker_type: Optional[str] = Query(default="proxy", description="Type de worker: proxy ou meta"),
    progress_data: Optional[EncodingProgressData] = None
):
    """
    Reçoit un heartbeat du worker (appelé toutes les 5-10s par le worker).
    Retourne stop_requested=True si l'arrêt a été demandé.

    Args:
        current_file: Fichier en cours de traitement (query param)
        worker_type: "proxy" (défaut) ou "meta"
        progress_data: Données de progression FFmpeg (body JSON, optionnel)
            - task_id: ID de la tâche
            - rush_id: ID du rush en cours
            - current_file: Nom du fichier en cours
            - progress_percent: Pourcentage (0-100)
            - progress_eta_seconds: ETA en secondes
            - encoding_speed: Vitesse (1.0 = temps réel)
            - source_duration_ms: Durée du fichier source
    """
    global _worker_last_heartbeat, _worker_current_file
    global _worker_meta_last_heartbeat, _worker_meta_current_file
    global _encoding_progress, _encoding_progress_timestamp
    from datetime import datetime

    now = datetime.now().isoformat()

    if worker_type == "meta":
        _worker_meta_last_heartbeat = now
        _worker_meta_current_file = current_file
    else:
        _worker_last_heartbeat = now
        _worker_current_file = current_file

        # Stocker les données de progression si fournies
        if progress_data:
            _encoding_progress = {
                "task_id": progress_data.task_id,
                "rush_id": progress_data.rush_id,
                "current_file": progress_data.current_file or current_file,
                "progress_percent": progress_data.progress_percent,
                "progress_eta_seconds": progress_data.progress_eta_seconds,
                "encoding_speed": progress_data.encoding_speed,
                "source_duration_ms": progress_data.source_duration_ms,
            }
            _encoding_progress_timestamp = now
            logger.debug(
                f"Progress update: {progress_data.current_file} - "
                f"{progress_data.progress_percent:.1f}% "
                f"ETA: {progress_data.progress_eta_seconds:.0f}s "
                f"Speed: {progress_data.encoding_speed:.2f}x"
            )

    return {"status": "ok", "stop_requested": _worker_stop_requested}


@app.get("/api/v2/worker/status")
async def get_worker_status():
    """
    Retourne l'état du worker avec les données de progression d'encodage.

    Inclut:
    - running: True si le worker est actif
    - last_heartbeat: Timestamp du dernier heartbeat
    - current_file: Fichier en cours de traitement
    - stop_requested: True si l'arrêt est demandé
    - encoding_progress: Données de progression FFmpeg (si disponibles)
        - task_id: ID de la tâche
        - rush_id: ID du rush en cours
        - current_file: Nom du fichier
        - progress_percent: Pourcentage (0-100)
        - progress_eta_seconds: ETA en secondes
        - encoding_speed: Vitesse d'encodage
        - source_duration_ms: Durée du fichier source
        - timestamp: Quand ces données ont été reçues
    """
    from datetime import datetime

    if _worker_last_heartbeat is None:
        return {
            "running": False,
            "last_heartbeat": None,
            "current_file": None,
            "encoding_progress": None,
            "message": "Worker jamais démarré"
        }

    last_hb = datetime.fromisoformat(_worker_last_heartbeat)
    now = datetime.now()
    delta = (now - last_hb).total_seconds()

    # Le worker est considéré actif si heartbeat < 30 secondes
    is_running = delta < 30

    # Préparer les données de progression (seulement si worker actif)
    progress_info = None
    if is_running and _encoding_progress and _encoding_progress_timestamp:
        progress_delta = (now - datetime.fromisoformat(_encoding_progress_timestamp)).total_seconds()
        # La progression est valide si elle a moins de 30 secondes
        if progress_delta < 30:
            progress_info = {
                **_encoding_progress,
                "timestamp": _encoding_progress_timestamp,
                "age_seconds": int(progress_delta)
            }

    return {
        "running": is_running,
        "last_heartbeat": _worker_last_heartbeat,
        "seconds_since_heartbeat": int(delta),
        "current_file": _worker_current_file if is_running else None,
        "stop_requested": _worker_stop_requested,
        "encoding_progress": progress_info,
        "message": "Worker actif" if is_running else f"Worker inactif (dernier heartbeat il y a {int(delta)}s)"
    }


@app.post("/api/v2/worker/stop")
async def request_worker_stop():
    """
    Demande l'arrêt gracieux du worker.
    Le worker s'arrêtera à son prochain heartbeat (dans les 5-10 secondes).
    """
    global _worker_stop_requested
    _worker_stop_requested = True
    return {"status": "stop_requested", "message": "Arrêt du worker demandé"}


@app.post("/api/v2/worker/allow")
async def allow_worker():
    """
    Réinitialise le flag d'arrêt pour permettre au worker de redémarrer.
    À appeler avant de relancer le container worker.
    """
    global _worker_stop_requested
    _worker_stop_requested = False
    return {"status": "allowed", "message": "Worker autorisé à fonctionner"}


# =============================================================================
# Endpoints Worker Commands (Pause/Resume/Kill FFmpeg)
# =============================================================================

@app.get("/api/v2/tasks/{task_id}/worker-command")
async def get_task_worker_command(task_id: str):
    """
    Récupère la commande en attente pour une tâche (utilisé par le worker).
    Retourne PAUSE, RESUME, KILL ou null.
    """
    command = db.get_task_worker_command(task_id)
    return {"task_id": task_id, "command": command}


@app.delete("/api/v2/tasks/{task_id}/worker-command")
async def clear_task_worker_command(task_id: str):
    """Efface la commande worker après exécution."""
    db.clear_task_worker_command(task_id)
    return {"status": "cleared"}


class TaskStatusUpdate(BaseModel):
    """Mise à jour du statut d'une tâche."""
    status: str
    error_message: Optional[str] = None


@app.patch("/api/v2/tasks/{task_id}/status")
async def update_task_status(task_id: str, payload: TaskStatusUpdate):
    """Met à jour le statut d'une tâche (utilisé par le worker)."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    db.update_task_status(task_id, payload.status, error_message=payload.error_message)
    return {"status": "updated", "new_status": payload.status}


@app.post("/api/v2/tasks/{task_id}/pause-ffmpeg")
async def pause_task_ffmpeg(task_id: str):
    """
    Envoie une commande PAUSE à FFmpeg (SIGSTOP).
    Le worker vérifie cette commande toutes les 0.5s pendant l'encodage.

    Effet: FFmpeg est gelé immédiatement, le fichier proxy est préservé.
    Reprise possible via resume-ffmpeg.
    """
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    if task["status"] != "PROXYING":
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de pauser: la tâche n'est pas en cours d'encodage (status: {task['status']})"
        )

    db.set_task_worker_command(task_id, "PAUSE")
    return {
        "status": "command_sent",
        "command": "PAUSE",
        "message": "Commande PAUSE envoyée au worker (SIGSTOP)"
    }


@app.post("/api/v2/tasks/{task_id}/resume-ffmpeg")
async def resume_task_ffmpeg(task_id: str):
    """
    Envoie une commande RESUME à FFmpeg (SIGCONT).
    Reprend l'encodage là où il s'était arrêté.
    """
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    if task["status"] != "PAUSED_MID_TRANSCODE":
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de reprendre: la tâche n'est pas en pause FFmpeg (status: {task['status']})"
        )

    db.set_task_worker_command(task_id, "RESUME")
    return {
        "status": "command_sent",
        "command": "RESUME",
        "message": "Commande RESUME envoyée au worker (SIGCONT)"
    }


@app.post("/api/v2/tasks/{task_id}/kill")
async def kill_task(task_id: str):
    """
    Envoie une commande KILL à FFmpeg et arrête TOUTE la tâche.

    Effet:
    - FFmpeg est terminé (SIGTERM)
    - Le fichier proxy en cours est supprimé
    - La TÂCHE ENTIÈRE passe en ERROR "Arrêté par l'utilisateur"
    - Le worker passe à la PROCHAINE TÂCHE (pas au fichier suivant)

    La tâche peut être relancée plus tard si nécessaire.
    """
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    # On peut kill une tâche en cours (PROXYING ou PAUSED_MID_TRANSCODE)
    allowed = ["PROXYING", "PAUSED_MID_TRANSCODE"]
    if task["status"] not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de kill: la tâche n'est pas en cours (status: {task['status']})"
        )

    db.set_task_worker_command(task_id, "KILL")
    return {
        "status": "command_sent",
        "command": "KILL",
        "message": "Commande KILL envoyée - la tâche passera en ERROR"
    }


# =============================================================================
# Endpoints FFmpeg Profiles (v2.1)
# =============================================================================
# Gestion des profils d'encodage FFmpeg pour la génération des proxies.
# Les profils sont définis dans shared/config/ffmpeg_profiles.yaml
# L'utilisateur peut sélectionner le profil actif via le dashboard.

import yaml

# Variable globale pour le profil actif (fallback: défaut du YAML)
_active_ffmpeg_profile: Optional[str] = None


def _load_ffmpeg_profiles_yaml() -> Dict[str, Any]:
    """Charge le fichier ffmpeg_profiles.yaml."""
    config_dir = os.environ.get("CONFIG_DIR", "/app/config")
    profiles_path = os.path.join(config_dir, "ffmpeg_profiles.yaml")

    if os.path.exists(profiles_path):
        try:
            with open(profiles_path, "r") as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.error(f"Erreur lecture ffmpeg_profiles.yaml: {e}")
            return {}
    else:
        logger.warning(f"Fichier ffmpeg_profiles.yaml non trouvé: {profiles_path}")
        return {}


def _get_default_profile_id() -> str:
    """Récupère l'ID du profil par défaut depuis le YAML."""
    data = _load_ffmpeg_profiles_yaml()
    return data.get("default_profile", "dev_current")


class FFmpegProfileSelect(BaseModel):
    """Sélection d'un profil FFmpeg."""
    profile_id: str


@app.get("/api/v2/ffmpeg/profiles")
async def list_ffmpeg_profiles():
    """
    Liste tous les profils FFmpeg disponibles.

    Retourne:
    - profiles: Liste des profils avec leur configuration
    - active_profile: ID du profil actuellement actif
    - hardware_required: Map des profils nécessitant du hardware spécifique
    """
    data = _load_ffmpeg_profiles_yaml()
    profiles_dict = data.get("profiles", {})

    # Convertir en liste avec l'ID inclus
    profiles_list = []
    for profile_id, profile_data in profiles_dict.items():
        profiles_list.append({
            "id": profile_id,
            "name": profile_data.get("name", profile_id),
            "description": profile_data.get("description", ""),
            "codec": profile_data.get("codec", "libx264"),
            "preset": profile_data.get("preset", "ultrafast"),
            "resolution": profile_data.get("resolution", "960x540"),
            "quality": profile_data.get("quality", 26),
            "hwaccel": profile_data.get("hwaccel", "none"),
            "container": profile_data.get("container", "mov"),
        })

    # Récupérer le profil actif
    global _active_ffmpeg_profile
    active = _active_ffmpeg_profile or _get_default_profile_id()

    return {
        "profiles": profiles_list,
        "active_profile": active,
        "default_profile": data.get("default_profile", "dev_current"),
        "hardware_required": data.get("hardware_required", {}),
        "metadata": data.get("metadata", {}),
    }


@app.get("/api/v2/ffmpeg/profile")
async def get_active_ffmpeg_profile():
    """
    Récupère l'ID du profil FFmpeg actuellement actif.

    Ce endpoint est utilisé par le worker pour savoir quel profil utiliser.
    """
    global _active_ffmpeg_profile
    active = _active_ffmpeg_profile or _get_default_profile_id()

    # Charger les détails du profil
    data = _load_ffmpeg_profiles_yaml()
    profiles = data.get("profiles", {})
    profile_data = profiles.get(active, {})

    return {
        "active_profile": active,
        "profile_name": profile_data.get("name", active),
        "profile_description": profile_data.get("description", ""),
        "hwaccel": profile_data.get("hwaccel", "none"),
    }


@app.post("/api/v2/ffmpeg/profile")
async def set_active_ffmpeg_profile(payload: FFmpegProfileSelect):
    """
    Définit le profil FFmpeg actif pour les prochaines générations de proxy.

    ATTENTION: Si un profil QSV est sélectionné sur un hardware sans Intel GPU,
    les tâches de génération de proxy échoueront avec une erreur explicite.
    L'utilisateur sera informé de l'incompatibilité.

    Args:
        profile_id: ID du profil à activer (doit exister dans ffmpeg_profiles.yaml)
    """
    global _active_ffmpeg_profile

    # Vérifier que le profil existe
    data = _load_ffmpeg_profiles_yaml()
    profiles = data.get("profiles", {})

    if payload.profile_id not in profiles:
        available = list(profiles.keys())
        raise HTTPException(
            status_code=400,
            detail=f"Profil '{payload.profile_id}' non trouvé. Disponibles: {available}"
        )

    profile_data = profiles[payload.profile_id]
    old_profile = _active_ffmpeg_profile or _get_default_profile_id()

    # Avertissement si profil QSV sélectionné
    hwaccel = profile_data.get("hwaccel", "none")
    warning = None
    if hwaccel == "qsv":
        warning = (
            "ATTENTION: Ce profil utilise Intel Quick Sync Video (QSV). "
            "Si le serveur n'a pas de GPU Intel compatible, les tâches échoueront. "
            "Testez avec une courte vidéo avant de lancer des jobs volumineux."
        )
        logger.warning(f"Profil QSV sélectionné: {payload.profile_id} - {warning}")

    # Activer le profil
    _active_ffmpeg_profile = payload.profile_id
    logger.info(f"Profil FFmpeg changé: {old_profile} -> {payload.profile_id}")

    return {
        "status": "updated",
        "old_profile": old_profile,
        "new_profile": payload.profile_id,
        "profile_name": profile_data.get("name", payload.profile_id),
        "warning": warning,
    }


@app.get("/api/v2/ffmpeg/profile/{profile_id}")
async def get_ffmpeg_profile_details(profile_id: str):
    """
    Récupère les détails complets d'un profil FFmpeg.

    Retourne tous les paramètres d'encodage pour le profil spécifié.
    """
    data = _load_ffmpeg_profiles_yaml()
    profiles = data.get("profiles", {})

    if profile_id not in profiles:
        raise HTTPException(
            status_code=404,
            detail=f"Profil '{profile_id}' non trouvé"
        )

    profile_data = profiles[profile_id]

    # Ajouter l'ID au retour
    return {
        "id": profile_id,
        **profile_data,
        "is_active": profile_id == (_active_ffmpeg_profile or _get_default_profile_id()),
    }


# =============================================================================
# Endpoints Multi-Workers v1.0 (Architecture parallèle)
# =============================================================================
# Gestion des workers parallèles pour le traitement des tâches.
# Chaque worker (1, 2, 3) traite UNE tâche complète à la fois.
# Le nombre de workers actifs est configurable par l'utilisateur.


class WorkersActiveCountPayload(BaseModel):
    """Définition du nombre de workers actifs."""
    count: int = Field(..., ge=1, le=3, description="Nombre de workers (1, 2 ou 3)")


class WorkerHeartbeatPayload(BaseModel):
    """Données de heartbeat d'un worker."""
    current_task_id: Optional[str] = None
    current_file: Optional[str] = None
    encoding_speed: Optional[float] = None
    encoding_percent: Optional[float] = None
    encoding_eta: Optional[int] = None


@app.get("/api/v2/workers")
async def get_workers_status():
    """
    Récupère l'état de tous les workers pour le dashboard.

    Retourne pour chaque worker:
    - id: 1, 2 ou 3
    - status: DISABLED, STANDBY, WORKING, PAUSED
    - enabled: bool
    - paused: bool (pause individuelle)
    - current_task: Info sur la tâche en cours (si applicable)
    - encoding_speed, encoding_percent, encoding_eta: Progression

    + Informations globales:
    - global_pause: Pause globale active
    - active_count: Nombre de workers activés
    - queue_length: Tâches en attente d'un worker
    """
    summary = db.get_workers_summary()
    return summary


@app.post("/api/v2/workers/active-count")
async def set_workers_active_count(payload: WorkersActiveCountPayload):
    """
    Définit le nombre de workers actifs (1, 2 ou 3).

    Active les N premiers workers et désactive les autres.
    Si un worker désactivé a une tâche en cours, elle est remise en queue.

    Args:
        count: Nombre de workers à activer (1, 2 ou 3)
    """
    try:
        changes = db.set_active_workers_count(payload.count)
        return {
            "status": "updated",
            "active_count": payload.count,
            "message": f"{payload.count} worker(s) activé(s)",
            "changes": changes,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v2/workers/{worker_id}/enable")
async def enable_worker(worker_id: int, enabled: bool = True):
    """
    Active ou désactive un worker spécifique.

    Si désactivation d'un worker avec tâche en cours:
    - La tâche est remise en queue
    - Le worker termine son fichier en cours avant de s'arrêter

    Args:
        worker_id: ID du worker (1, 2 ou 3)
        enabled: True pour activer, False pour désactiver
    """
    if worker_id < 1 or worker_id > 3:
        raise HTTPException(status_code=400, detail="worker_id doit être 1, 2 ou 3")

    success = db.set_worker_enabled(worker_id, enabled)
    if not success:
        raise HTTPException(status_code=404, detail=f"Worker {worker_id} non trouvé")

    return {
        "status": "updated",
        "worker_id": worker_id,
        "enabled": enabled,
        "message": f"Worker {worker_id} {'activé' if enabled else 'désactivé'}",
    }


@app.post("/api/v2/workers/{worker_id}/pause")
async def pause_worker(worker_id: int):
    """
    Met un worker en pause individuelle.

    Le worker finit son fichier en cours puis attend.
    La tâche reste assignée au worker.

    Args:
        worker_id: ID du worker (1, 2 ou 3)
    """
    if worker_id < 1 or worker_id > 3:
        raise HTTPException(status_code=400, detail="worker_id doit être 1, 2 ou 3")

    success = db.set_worker_paused(worker_id, True)
    if not success:
        raise HTTPException(status_code=404, detail=f"Worker {worker_id} non trouvé")

    return {
        "status": "paused",
        "worker_id": worker_id,
        "message": f"Worker {worker_id} en pause",
    }


@app.post("/api/v2/workers/{worker_id}/resume")
async def resume_worker(worker_id: int):
    """
    Reprend un worker en pause.

    Args:
        worker_id: ID du worker (1, 2 ou 3)
    """
    if worker_id < 1 or worker_id > 3:
        raise HTTPException(status_code=400, detail="worker_id doit être 1, 2 ou 3")

    success = db.set_worker_paused(worker_id, False)
    if not success:
        raise HTTPException(status_code=404, detail=f"Worker {worker_id} non trouvé")

    return {
        "status": "resumed",
        "worker_id": worker_id,
        "message": f"Worker {worker_id} repris",
    }


@app.post("/api/v2/workers/pause-all")
async def pause_all_workers():
    """
    Active la pause globale pour tous les workers.

    Tous les workers finissent leur fichier en cours puis attendent.
    """
    db.set_global_pause(True)
    return {
        "status": "paused",
        "message": "Pause globale activée - tous les workers en pause",
    }


@app.post("/api/v2/workers/resume-all")
async def resume_all_workers():
    """
    Désactive la pause globale.

    Les workers reprennent leur travail (sauf s'ils ont une pause individuelle).
    """
    db.set_global_pause(False)
    return {
        "status": "resumed",
        "message": "Pause globale désactivée - workers peuvent reprendre",
    }


@app.post("/api/v2/workers/{worker_id}/heartbeat")
async def worker_heartbeat_v2(worker_id: int, payload: WorkerHeartbeatPayload):
    """
    Reçoit le heartbeat d'un worker et retourne son état.

    Ce endpoint est appelé toutes les 5s par chaque worker.
    Il permet au worker de:
    - Signaler qu'il est actif
    - Mettre à jour sa progression
    - Recevoir les commandes (pause, resume, kill)

    Args:
        worker_id: ID du worker (1, 2 ou 3)
        payload: Données de progression

    Returns:
        - worker_enabled: bool - Si le worker est activé
        - worker_paused: bool - Pause individuelle
        - global_pause: bool - Pause globale
        - task_command: str ou None - Commande à exécuter (PAUSE, RESUME, KILL)
    """
    if worker_id < 1 or worker_id > 3:
        raise HTTPException(status_code=400, detail="worker_id doit être 1, 2 ou 3")

    state = db.update_worker_heartbeat(
        worker_id=worker_id,
        current_task_id=payload.current_task_id,
        current_file=payload.current_file,
        encoding_speed=payload.encoding_speed,
        encoding_percent=payload.encoding_percent,
        encoding_eta=payload.encoding_eta,
    )

    return state


@app.post("/api/v2/workers/{worker_id}/claim-task")
async def worker_claim_task(worker_id: int):
    """
    Réclame la prochaine tâche disponible pour un worker.

    L'attribution est atomique (pas de race condition).
    Règles de priorité:
    1. Priorité P0 (urgente) > P1 > P2 > P3
    2. À priorité égale: FIFO (plus ancienne d'abord)

    Args:
        worker_id: ID du worker (1, 2 ou 3)

    Returns:
        - task: La tâche assignée (ou null si aucune dispo)
        - assigned: bool - True si une tâche a été assignée
    """
    if worker_id < 1 or worker_id > 3:
        raise HTTPException(status_code=400, detail="worker_id doit être 1, 2 ou 3")

    # Vérifier que le worker est enabled et pas en pause
    worker = db.get_worker_state(worker_id)
    if not worker:
        raise HTTPException(status_code=404, detail=f"Worker {worker_id} non trouvé")

    if not worker["enabled"]:
        return {"task": None, "assigned": False, "reason": "Worker désactivé"}

    if worker["paused"]:
        return {"task": None, "assigned": False, "reason": "Worker en pause"}

    if db.is_global_pause():
        return {"task": None, "assigned": False, "reason": "Pause globale active"}

    # Réclamer une tâche
    task = db.claim_task_for_worker(worker_id)

    if task:
        return {
            "task": task,
            "assigned": True,
            "message": f"Tâche {task['id']} assignée (P{task['priority']})",
        }
    else:
        return {
            "task": None,
            "assigned": False,
            "reason": "Aucune tâche disponible",
        }


@app.post("/api/v2/workers/{worker_id}/release-task")
async def worker_release_task(
    worker_id: int,
    task_id: str = Query(...),
    new_status: str = Query(default="QUEUED"),
):
    """
    Libère une tâche d'un worker (fin normale, erreur, ou désactivation).

    Args:
        worker_id: ID du worker
        task_id: ID de la tâche à libérer
        new_status: Nouveau statut (QUEUED, COMPLETED, ERROR)
    """
    if worker_id < 1 or worker_id > 3:
        raise HTTPException(status_code=400, detail="worker_id doit être 1, 2 ou 3")

    valid_statuses = ["QUEUED", "COMPLETED", "COMPLETED_WITH_ERRORS", "ERROR"]
    if new_status not in valid_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"new_status invalide: {new_status}. Valides: {valid_statuses}"
        )

    success = db.release_task_from_worker(worker_id, task_id, new_status)

    if not success:
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de libérer: tâche {task_id} n'est pas assignée au worker {worker_id}"
        )

    return {
        "status": "released",
        "task_id": task_id,
        "new_status": new_status,
        "message": f"Tâche libérée -> {new_status}",
    }


# =============================================================================
# Endpoints Worker-Meta v2.0 (scan + classification + métadonnées unifié)
# =============================================================================
# Le worker-meta gère maintenant:
# 1. Scan du dossier source
# 2. Classification par extension (VIDEO, AUDIO, PHOTO, SYMBIOTE, SYSTEM)
# 3. FFprobe UNIQUE par fichier vidéo (classification + métadonnées complètes)
# 4. Envoi des résultats à l'API
#
# Workflow simplifié: Sync → Scan+Meta → Proxies (3 étapes au lieu de 4)

# Heartbeat séparé pour le worker-meta
_worker_meta_last_heartbeat: Optional[str] = None
_worker_meta_current_task: Optional[str] = None


@app.get("/api/v2/scan/queue")
async def get_scan_queue(limit: int = Query(default=1, le=10)):
    """
    Récupère les tâches en attente de scan (workflow unifié).
    Utilisé par le worker-meta v2.0.

    Retourne les tâches en statut SYNCED ou PENDING.
    """
    tasks = db.get_tasks_for_scan(limit=limit)
    return {"tasks": tasks, "count": len(tasks)}


class ScanResultPayload(BaseModel):
    """Résultat complet du scan unifié (classification + métadonnées)."""
    task_id: str
    source_path: str
    video_masters: List[Dict[str, Any]]
    video_proxies: List[Dict[str, Any]]
    video_unknown: List[Dict[str, Any]]
    audio_files: List[Dict[str, Any]]
    photo_files: List[Dict[str, Any]]
    symbiotes: List[Dict[str, Any]]
    total_scanned: int
    total_size_bytes: int
    scan_errors: List[str] = []


@app.post("/api/v2/scan/result")
async def submit_scan_result(payload: ScanResultPayload):
    """
    Reçoit les résultats du scan unifié du worker-meta v2.0.

    Ce endpoint:
    1. Crée les entrées rushes pour tous les fichiers classifiés
    2. Stocke les métadonnées extraites (pour les VIDEO_MASTER)
    3. Met à jour le statut de la tâche → SCANNED_WITH_META
    4. Prépare les masters pour la file d'attente proxy
    """
    task = db.get_task(payload.task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {payload.task_id}")

    logger.info(f"Résultat scan reçu pour {payload.task_id}: "
                f"{len(payload.video_masters)} masters, "
                f"{len(payload.video_proxies)} proxies, "
                f"{len(payload.video_unknown)} unknown")

    # Créer les rushes pour les VIDEO_MASTER (avec métadonnées)
    masters_created = 0
    for master in payload.video_masters:
        logger.debug(f"Création rush pour master: {master.get('filename', 'unknown')}")
        rush_id = db.create_rush_from_scan(
            task_id=payload.task_id,
            file_data=master,
            category="video_master"
        )
        logger.info(f"Rush créé: {rush_id} pour {master.get('filename', 'unknown')}")
        if rush_id:
            masters_created += 1
        else:
            logger.warning(f"Échec création rush pour: {master.get('filename', 'unknown')}")

    # Créer les rushes pour VIDEO_UNKNOWN (nécessitent review manuelle)
    unknowns_created = 0
    for unknown in payload.video_unknown:
        rush_id = db.create_rush_from_scan(
            task_id=payload.task_id,
            file_data=unknown,
            category="video_unknown"
        )
        if rush_id:
            unknowns_created += 1

    # Créer les rushes audio (si traitement audio activé)
    audios_created = 0
    for audio in payload.audio_files:
        rush_id = db.create_rush_from_scan(
            task_id=payload.task_id,
            file_data=audio,
            category="audio"
        )
        if rush_id:
            audios_created += 1

    # Créer les symbiotes (métadonnées liées)
    symbiotes_created = 0
    for symbiote in payload.symbiotes:
        db.create_symbiote_from_scan(
            task_id=payload.task_id,
            file_data=symbiote
        )
        symbiotes_created += 1

    # Mettre à jour les statistiques de la tâche
    db.update_task_scan_stats(
        task_id=payload.task_id,
        total_scanned=payload.total_scanned,
        total_size_bytes=payload.total_size_bytes,
        video_masters_count=len(payload.video_masters),
        video_proxies_count=len(payload.video_proxies),
        video_unknown_count=len(payload.video_unknown),
        audio_count=len(payload.audio_files),
        photo_count=len(payload.photo_files),
        symbiote_count=len(payload.symbiotes),
        scan_errors=payload.scan_errors
    )

    # Mettre à jour le statut de la tâche
    # SCANNED_WITH_META = prêt pour génération proxy (ou review si unknowns)
    if len(payload.video_unknown) > 0:
        new_status = "NEEDS_REVIEW"  # Des fichiers nécessitent une review
    else:
        new_status = "SCANNED"  # Prêt pour proxies

    db.update_task_status(payload.task_id, new_status)

    return {
        "status": "success",
        "task_id": payload.task_id,
        "new_status": new_status,
        "created": {
            "video_masters": masters_created,
            "video_unknown": unknowns_created,
            "audio": audios_created,
            "symbiotes": symbiotes_created
        },
        "needs_review": len(payload.video_unknown) > 0
    }


@app.post("/api/v2/scan/progress")
async def update_scan_progress(task_id: str = Query(...), current: int = Query(...), total: int = Query(...)):
    """Met à jour la progression du scan."""
    db.update_task_progress(task_id, current, total)
    return {"status": "ok"}


# Legacy endpoint pour rétrocompatibilité
@app.get("/api/v2/extract/queue")
async def get_extraction_queue(limit: int = Query(default=10, le=50)):
    """
    [LEGACY] Récupère la file d'attente d'extraction metadata.
    Redirige vers le nouveau workflow scan unifié.
    """
    # Dans le nouveau workflow, l'extraction est faite pendant le scan
    # Cet endpoint retourne une liste vide
    return {"rushes": [], "count": 0, "message": "Deprecated: use /api/v2/scan/queue"}


class MetadataResult(BaseModel):
    """Résultat d'extraction metadata."""
    rush_id: str
    success: bool
    metadata: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


@app.post("/api/v2/extract/result")
async def submit_extraction_result(payload: MetadataResult):
    """
    Reçoit le résultat d'extraction du worker-meta.
    Met à jour les métadonnées du rush et vérifie si la tâche est complète.

    Le worker-meta extrait toutes les métadonnées FFprobe disponibles:
    - Basiques: duration_ms, framerate, resolution, width, height, codecs
    - Colorimétrie: color_primaries, color_transfer, color_space, color_range, color_profile
    - Vidéo avancé: pix_fmt, profile, level, field_order, aspect ratios, bitrate
    - Audio: channels, sample_rate, bitrate, bit_depth
    - Conteneur: format, creation_time, encoder
    """
    rush = db.get_rush(payload.rush_id)
    if not rush:
        raise HTTPException(status_code=404, detail="Rush non trouvé")

    if payload.success and payload.metadata:
        m = payload.metadata  # Alias pour lisibilité

        # Mise à jour de TOUTES les métadonnées extraites
        db.update_rush_metadata(
            rush_id=payload.rush_id,
            # Métadonnées basiques
            duration_ms=m.get("duration_ms"),
            framerate=m.get("framerate"),
            resolution=m.get("resolution"),
            width=m.get("width"),
            height=m.get("height"),
            codec_video=m.get("codec_video"),
            codec_audio=m.get("codec_audio"),
            color_profile=m.get("color_profile"),
            timecode_start=m.get("timecode_start"),
            audio_channels=m.get("audio_channels"),
            audio_sample_rate=m.get("audio_sample_rate"),
            bit_depth=m.get("bit_depth"),
            # Colorimétrie (valeurs brutes pour FFmpeg)
            color_primaries=m.get("color_primaries"),
            color_transfer=m.get("color_transfer"),
            color_space=m.get("color_space"),
            color_range=m.get("color_range"),
            # Vidéo avancé
            pix_fmt=m.get("pix_fmt"),
            profile=m.get("profile"),
            level=m.get("level"),
            field_order=m.get("field_order"),
            sample_aspect_ratio=m.get("sample_aspect_ratio"),
            display_aspect_ratio=m.get("display_aspect_ratio"),
            avg_bitrate=m.get("avg_bitrate"),
            # Audio avancé
            audio_bitrate=m.get("audio_bitrate"),
            audio_bit_depth=m.get("audio_bit_depth"),
            # Conteneur
            container_format=m.get("container_format"),
            creation_time=m.get("creation_time"),
            encoder=m.get("encoder"),
            # Source
            metadata_source="ffprobe",
            metadata_confidence="RELIABLE",
        )
    else:
        # Marquer comme erreur d'extraction
        db.update_rush_metadata(
            rush_id=payload.rush_id,
            metadata_source="error",
            metadata_confidence="FAILED",
        )

    # Vérifier si la tâche est complète
    task_complete = db.check_task_extraction_complete(rush["task_id"])

    return {
        "status": "updated",
        "task_complete": task_complete
    }


@app.get("/api/v2/worker-meta/status")
async def get_worker_meta_status():
    """Retourne l'état du worker-meta."""
    from datetime import datetime

    if _worker_meta_last_heartbeat is None:
        return {
            "running": False,
            "last_heartbeat": None,
            "current_file": None,
            "message": "Worker-meta jamais démarré"
        }

    last_hb = datetime.fromisoformat(_worker_meta_last_heartbeat)
    now = datetime.now()
    delta = (now - last_hb).total_seconds()

    is_running = delta < 30

    return {
        "running": is_running,
        "last_heartbeat": _worker_meta_last_heartbeat,
        "seconds_since_heartbeat": int(delta),
        "current_file": _worker_meta_current_file if is_running else None,
        "message": "Worker-meta actif" if is_running else f"Worker-meta inactif"
    }


# =============================================================================
# Endpoints Pipeline (Modes Manuel/Semi-Auto/Full-Auto)
# =============================================================================

class PipelineModeUpdate(BaseModel):
    """Mise à jour du mode pipeline."""
    mode: str  # MANUAL, SEMI_AUTO, FULL_AUTO
    stop_current_task: bool = False  # Si True, pause immédiate


class PipelineConfigUpdate(BaseModel):
    """Mise à jour de la configuration pipeline."""
    auto_sync_enabled: Optional[bool] = None
    auto_sync_interval: Optional[int] = None
    max_concurrent_scans: Optional[int] = None


@app.get("/api/v2/pipeline/mode")
async def get_pipeline_mode():
    """
    Récupère le mode actuel du pipeline.

    Returns:
        mode: MANUAL, SEMI_AUTO, ou FULL_AUTO
    """
    mode = db.get_pipeline_mode()
    return {"mode": mode}


@app.post("/api/v2/pipeline/mode")
async def set_pipeline_mode(payload: PipelineModeUpdate):
    """
    Change le mode du pipeline.

    Modes disponibles:
    - MANUAL: Chaque étape nécessite un clic utilisateur
    - SEMI_AUTO: Un bouton "Traiter" lance Scan→Proxy automatiquement
    - FULL_AUTO: Tout automatique (sync B1, scan, proxy)

    Options:
    - stop_current_task: Si True et passage vers MANUAL, pause les tâches en cours
    """
    valid_modes = ["MANUAL", "SEMI_AUTO", "FULL_AUTO"]
    if payload.mode not in valid_modes:
        raise HTTPException(
            status_code=400,
            detail=f"Mode invalide: {payload.mode}. Valides: {valid_modes}"
        )

    old_mode = db.get_pipeline_mode()

    # Si on passe vers MANUAL et stop_current_task=True, pauser les tâches en cours
    if payload.mode == "MANUAL" and payload.stop_current_task:
        # Pauser les tâches SCANNING et PROXYING
        tasks_scanning = db.get_all_tasks(status="SCANNING")
        tasks_proxying = db.get_all_tasks(status="PROXYING")

        for task in tasks_scanning + tasks_proxying:
            db.update_task_status(task["id"], "PAUSED")
            logger.info(f"Tâche {task['id']} mise en pause (transition {old_mode}→MANUAL)")

    # Changer le mode
    success = db.set_pipeline_mode(payload.mode, by="user")

    if not success:
        raise HTTPException(status_code=500, detail="Erreur lors du changement de mode")

    return {
        "status": "updated",
        "old_mode": old_mode,
        "new_mode": payload.mode,
        "message": f"Mode changé: {old_mode} → {payload.mode}"
    }


@app.get("/api/v2/pipeline/config")
async def get_pipeline_config():
    """
    Récupère la configuration complète du pipeline.

    Inclut:
    - mode: Mode actuel
    - auto_sync_enabled: Sync B1 automatique activé
    - auto_sync_interval: Intervalle sync en secondes
    - max_concurrent_scans: Nombre max de scans parallèles
    - last_auto_sync: Dernier sync automatique
    - last_mode_change: Dernier changement de mode
    """
    config = db.get_pipeline_config()
    return config


@app.patch("/api/v2/pipeline/config")
async def update_pipeline_config(payload: PipelineConfigUpdate):
    """
    Met à jour la configuration du pipeline.

    Paramètres modifiables:
    - auto_sync_enabled: Activer/désactiver sync auto B1
    - auto_sync_interval: Intervalle en secondes (min 30, max 600)
    - max_concurrent_scans: Nombre max de scans parallèles (1-10)
    """
    # Validation des valeurs
    if payload.auto_sync_interval is not None:
        if payload.auto_sync_interval < 30 or payload.auto_sync_interval > 600:
            raise HTTPException(
                status_code=400,
                detail="auto_sync_interval doit être entre 30 et 600 secondes"
            )

    if payload.max_concurrent_scans is not None:
        if payload.max_concurrent_scans < 1 or payload.max_concurrent_scans > 10:
            raise HTTPException(
                status_code=400,
                detail="max_concurrent_scans doit être entre 1 et 10"
            )

    success = db.update_pipeline_config(
        auto_sync_enabled=payload.auto_sync_enabled,
        auto_sync_interval=payload.auto_sync_interval,
        max_concurrent_scans=payload.max_concurrent_scans,
        by="user"
    )

    if not success:
        raise HTTPException(status_code=500, detail="Erreur lors de la mise à jour")

    return {"status": "updated", "config": db.get_pipeline_config()}


@app.get("/api/v2/pipeline/status")
async def get_pipeline_status():
    """
    Récupère l'état complet du pipeline pour le dashboard.

    Inclut:
    - mode: Mode actuel
    - tasks: Compteurs par statut (synced, scanning, scanned, proxying, etc.)
    - proxy_queue: État de la queue proxy
    - scans_running: Nombre de scans en cours
    """
    return db.get_pipeline_status()


@app.post("/api/v2/tasks/{task_id}/process")
async def process_task(task_id: str, background_tasks: BackgroundTasks):
    """
    Lance le traitement complet d'une tâche (mode SEMI_AUTO).

    Ce endpoint:
    1. Lance le scan si la tâche est en SYNCED
    2. L'orchestrateur enchaînera automatiquement avec la génération proxy

    Utilisé par le bouton "Traiter" du dashboard en mode Semi-Auto.
    """
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    current_mode = db.get_pipeline_mode()

    # Vérifier que le mode permet cette action
    if current_mode == "FULL_AUTO":
        raise HTTPException(
            status_code=400,
            detail="En mode FULL_AUTO, les tâches sont traitées automatiquement"
        )

    # Selon le statut actuel, lancer l'étape appropriée
    if task["status"] == "SYNCED":
        # Lancer le scan (l'orchestrateur enchaînera avec proxy)
        db.update_task_status(task_id, "SCANNING")
        return {
            "status": "processing",
            "message": "Scan lancé - le traitement se poursuivra automatiquement",
            "task_id": task_id
        }
    elif task["status"] == "SCANNED":
        # Lancer directement les proxies
        from pipeline import run_proxy_step
        report = run_proxy_step(task_id)
        return {
            "status": "processing",
            "message": f"Génération proxy lancée - {report.get('queued_count', 0)} rushes en queue",
            "task_id": task_id
        }
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de traiter: statut actuel '{task['status']}' (attendu: SYNCED ou SCANNED)"
        )


# =============================================================================
# Endpoints Export
# =============================================================================

@app.get("/api/v2/tasks/{task_id}/export/csv")
async def export_task_csv(task_id: str):
    """Exporte une tâche en CSV."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Tâche non trouvée")

    csv_content = db.export_task_csv(task_id)

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="prep_task_{task_id}.csv"'
        }
    )


@app.get("/api/v2/export/csv")
async def export_all_csv():
    """Exporte tous les rushes en CSV."""
    csv_content = db.export_all_csv()

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="prep_all_rushes.csv"'
        }
    )


# =============================================================================
# Endpoints Dashboard Stats
# =============================================================================

@app.get("/api/v2/stats")
async def get_dashboard_stats():
    """Récupère les statistiques globales pour le dashboard."""
    return db.get_dashboard_stats()


# Legacy endpoints (compatibilité avec l'ancienne API)
@app.get("/api/dashboard/stats")
async def dashboard_stats_legacy():
    """Statistiques pour le dashboard (legacy)."""
    return db.get_dashboard_stats()


@app.get("/api/tasks")
async def list_tasks_legacy(
    status: Optional[str] = Query(None, description="Filtrer par statut"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Liste toutes les tâches (legacy endpoint)."""
    tasks = db.get_all_tasks(status=status, limit=limit, offset=offset)
    return {"tasks": tasks, "count": len(tasks)}


@app.get("/api/tasks/{task_id}")
async def get_task_legacy(task_id: str):
    """Récupère une tâche par son ID (legacy endpoint)."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    rushes = db.get_rushes_by_task(task_id)

    return {
        "task": task,
        "rushes": rushes,
        "rushes_count": len(rushes),
    }


# =============================================================================
# Endpoints Workflow Manuel (Dashboard B2)
# =============================================================================

@app.post("/api/v2/tasks/{task_id}/scan")
async def start_scan_step(task_id: str):
    """
    Lance l'étape SCAN via worker-meta.
    Met la tâche en SCANNING - le worker-meta la traitera.

    Workflow manuel v2: Sync → Scan (worker-meta) → Proxy
    Le worker-meta fait scan + classification + extraction metadata en une passe.

    Statuts autorisés: SYNCED, PENDING, ERROR
    """
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    allowed_statuses = ["SYNCED", "PENDING", "ERROR"]
    if task["status"] not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de lancer scan: statut actuel '{task['status']}', autorisés: {allowed_statuses}"
        )

    # Passer en SCANNING - le worker-meta récupèrera cette tâche
    db.update_task_status(task_id, "SCANNING")

    return {
        "status": "started",
        "message": "Scan démarré (worker-meta)",
        "task_id": task_id
    }


@app.post("/api/v2/tasks/{task_id}/proxy")
async def start_proxy_step(task_id: str, background_tasks: BackgroundTasks):
    """
    Lance l'étape PROXY (mise en queue pour génération).
    Le worker-proxy externe traitera la queue.

    Workflow manuel v2: Sync → Scan (worker-meta) → Proxy (ce endpoint)

    Statuts autorisés: SCANNED, ERROR
    """
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    allowed_statuses = ["SCANNED", "ERROR"]
    if task["status"] not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de lancer proxy: statut actuel '{task['status']}', autorisés: {allowed_statuses}"
        )

    # Vérifier qu'il y a des rushes à traiter
    rush_count = task.get("rush_count", 0) or 0
    if rush_count == 0:
        raise HTTPException(
            status_code=400,
            detail="Aucun rush vidéo dans cette tâche - génération de proxy impossible"
        )

    # Exécuter directement (rapide - juste mise en queue)
    report = run_proxy_step(task_id)

    if report["success"]:
        return {
            "status": "queued",
            "message": f"{report['queued_count']} rushes en file d'attente proxy",
            "task_id": task_id,
            "queued_count": report["queued_count"]
        }
    else:
        raise HTTPException(status_code=500, detail=report["error"])


@app.post("/api/v2/tasks/{task_id}/pause")
async def pause_task_v2(task_id: str):
    """Met une tâche en pause."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    # On ne peut pas pauser une tâche déjà terminée
    final_statuses = ["COMPLETED", "COMPLETED_WITH_ERRORS", "SUCCESS", "WARNING"]
    if task["status"] in final_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de pauser: tâche déjà terminée (status: {task['status']})"
        )

    db.update_task_status(task_id, "PAUSED")
    return {"status": "paused", "task_id": task_id}


@app.post("/api/v2/tasks/{task_id}/resume")
async def resume_task_v2(task_id: str):
    """
    Reprend une tâche en pause.
    Retourne au dernier statut d'attente approprié.
    """
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    if task["status"] != "PAUSED":
        return {"status": "skipped", "message": "Tâche non en pause"}

    # Déterminer le statut de reprise basé sur l'avancement
    rushes = db.get_rushes_by_task(task_id)
    if not rushes:
        # Pas encore de rushes = revenir à SYNCED
        new_status = "SYNCED"
    else:
        # Vérifier si les métadonnées sont extraites
        has_metadata = any(r.get("duration_ms") for r in rushes)
        if not has_metadata:
            new_status = "SCANNED"
        else:
            # Vérifier si les proxies sont en cours
            in_proxy_queue = any(r.get("proxy_status") in ("QUEUED", "PROCESSING") for r in rushes)
            if in_proxy_queue:
                new_status = "PROXYING"
            else:
                new_status = "EXTRACTED"

    db.update_task_status(task_id, new_status)
    return {"status": "resumed", "task_id": task_id, "new_status": new_status}


@app.post("/api/v2/tasks/{task_id}/archive")
async def archive_task(task_id: str):
    """Archive une tâche terminée."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    final_statuses = ["COMPLETED", "COMPLETED_WITH_ERRORS", "SUCCESS", "WARNING", "ERROR"]
    if task["status"] not in final_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Seules les tâches terminées peuvent être archivées (status: {task['status']})"
        )

    # TODO: Ajouter un champ 'archived' dans la table tasks
    # Pour l'instant, on ne fait rien de spécial
    return {"status": "archived", "task_id": task_id}


# =============================================================================
# Endpoints Legacy (rétrocompatibilité avec ancien dashboard)
# =============================================================================

@app.post("/api/tasks/{task_id}/classify")
async def start_classification_legacy(task_id: str, background_tasks: BackgroundTasks):
    """
    [LEGACY] Lance la classification. Redirige vers le nouveau workflow.
    """
    return await start_scan_step(task_id, background_tasks)


@app.post("/api/tasks/{task_id}/extract")
async def start_extraction_legacy(task_id: str, background_tasks: BackgroundTasks):
    """
    [LEGACY] Lance l'extraction. Redirige vers le nouveau workflow.
    """
    return await start_extract_step(task_id, background_tasks)


@app.post("/api/tasks/{task_id}/proxy/start")
async def start_proxy_legacy(task_id: str, background_tasks: BackgroundTasks):
    """
    [LEGACY] Lance les proxies. Redirige vers le nouveau workflow.
    """
    return await start_proxy_step(task_id, background_tasks)


@app.post("/api/tasks/{task_id}/pause")
async def pause_task_legacy(task_id: str):
    """[LEGACY] Met une tâche en pause."""
    return await pause_task_v2(task_id)


@app.post("/api/tasks/{task_id}/resume")
async def resume_task_legacy(task_id: str):
    """[LEGACY] Reprend une tâche en pause."""
    return await resume_task_v2(task_id)


# =============================================================================
# Dashboard (fichiers statiques)
# =============================================================================

@app.get("/")
async def dashboard():
    """Sert le dashboard HTML."""
    dash_path = os.path.join(DASH_DIR, "index.html")
    if os.path.exists(dash_path):
        return FileResponse(dash_path)
    return {"message": "Dashboard non trouvé", "path": dash_path}


# Monter les fichiers statiques si le dossier existe
if os.path.exists(DASH_DIR):
    app.mount("/static", StaticFiles(directory=DASH_DIR), name="static")


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=get_api_port())
