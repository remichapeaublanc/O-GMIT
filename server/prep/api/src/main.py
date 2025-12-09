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
    run_pipeline,
    create_task_from_webhook,
    create_manual_task,
    check_task_completion,
)
from brique1_sync import sync_all_verified_jobs, check_backup_api_health

# Configuration logging
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s - [API] - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Configuration
VERSION = "2.0.0"
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
DASH_DIR = os.environ.get("DASH_DIR", "/app/dash")
NAS_ROOT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")


# =============================================================================
# Lifespan
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestion du cycle de vie de l'application."""
    # Startup
    logger.info("Démarrage Brique 2 - Rushes Preparation API v2")
    db.init_database()
    yield
    # Shutdown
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

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
async def webhook_backup_complete(
    payload: WebhookPayload,
    background_tasks: BackgroundTasks
):
    """
    Webhook appelé par Brique 1 quand un job passe en VERIFIED_OK.
    Crée une tâche et lance le pipeline en background.
    """
    logger.info(f"Webhook reçu: job={payload.job_id}, path={payload.final_path}")

    # Créer la tâche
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

    # Lancer le pipeline en background avec asyncio.create_task
    # (background_tasks.add_task ne fonctionne pas bien avec les fonctions async)
    asyncio.create_task(
        run_pipeline(
            task_id=task_id,
            source_path=payload.final_path,
        )
    )

    return {
        "status": "accepted",
        "task_id": task_id,
        "message": "Pipeline démarré en arrière-plan"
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
async def create_task(
    payload: ManualTaskCreate,
    background_tasks: BackgroundTasks
):
    """Crée une tâche manuelle et lance le pipeline."""
    task_id = create_manual_task(
        source_path=payload.source_path,
        operator_name=payload.operator_name,
        camera_name=payload.camera_name,
        shoot_date=payload.shoot_date,
        priority=payload.priority,
    )

    # Lancer le pipeline en background avec asyncio.create_task
    asyncio.create_task(
        run_pipeline(
            task_id=task_id,
            source_path=payload.source_path,
        )
    )

    return {
        "status": "created",
        "task_id": task_id,
        "message": "Pipeline démarré en arrière-plan"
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
# Endpoints Actions sur les Tâches (pour Dashboard)
# =============================================================================

@app.post("/api/tasks/{task_id}/classify")
async def start_classification(task_id: str, background_tasks: BackgroundTasks):
    """
    Lance la classification et le hashing d'une tâche.
    Appelé depuis le dashboard pour démarrer le traitement.
    """
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    if task["status"] not in ("PENDING", "ERROR"):
        return {
            "status": "skipped",
            "message": f"Tâche déjà en cours ou terminée (status: {task['status']})"
        }

    # Lancer le pipeline en background avec asyncio.create_task
    asyncio.create_task(
        run_pipeline(
            task_id=task_id,
            source_path=task["source_path"],
        )
    )

    return {
        "status": "started",
        "message": "Classification démarrée"
    }


@app.post("/api/tasks/{task_id}/extract")
async def start_extraction(task_id: str):
    """
    Lance l'extraction des métadonnées pour une tâche.
    Note: Dans le flux normal, l'extraction est incluse dans le pipeline.
    Cet endpoint permet de relancer uniquement l'extraction.
    """
    from pipeline import extract_metadata

    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    db.update_task_status(task_id, "EXTRACTING")

    try:
        stats = extract_metadata(task_id)
        db.update_task_stats(task_id)
        return {
            "status": "completed",
            "stats": stats
        }
    except Exception as e:
        db.update_task_status(task_id, "ERROR", error_message=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/tasks/{task_id}/proxy/start")
async def start_proxy_generation(task_id: str):
    """
    Met tous les rushes d'une tâche en file d'attente proxy.
    Le worker externe traitera la queue.
    """
    from pipeline import queue_for_proxy

    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    db.update_task_status(task_id, "PROXYING")

    queued_count = queue_for_proxy(task_id)
    db.update_task_stats(task_id)

    return {
        "status": "queued",
        "queued_count": queued_count,
        "message": f"{queued_count} rushes en file d'attente proxy"
    }


@app.post("/api/tasks/{task_id}/pause")
async def pause_task(task_id: str):
    """Met une tâche en pause."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    db.update_task_status(task_id, "PAUSED")
    return {"status": "paused"}


@app.post("/api/tasks/{task_id}/resume")
async def resume_task(task_id: str, background_tasks: BackgroundTasks):
    """Reprend une tâche en pause."""
    task = db.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Tâche non trouvée: {task_id}")

    if task["status"] != "PAUSED":
        return {"status": "skipped", "message": "Tâche non en pause"}

    # Reprendre là où on en était
    asyncio.create_task(
        run_pipeline(
            task_id=task_id,
            source_path=task["source_path"],
        )
    )

    return {"status": "resumed"}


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
    uvicorn.run(app, host="0.0.0.0", port=9002)
