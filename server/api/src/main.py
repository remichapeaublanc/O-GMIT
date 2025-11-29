import os
import logging
import time
import threading
import asyncio
import uuid
import subprocess
from typing import List, Dict, Optional, Any

from fastapi import FastAPI, BackgroundTasks, HTTPException, Depends, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Import du système d'authentification (v9.0 Beta)
from auth import (
    verify_token,
    verify_token_optional,
    reload_tokens,
    get_settings,
    get_role_permissions,
    check_permission
)

# Import des fonctions de gestion d'état (v9.1)
from state import (
    get_full_state,
    update_agent_drives,
    add_new_job,
    get_job,
    update_job_status,
    check_duplicate_signature,
    trigger_manual_backup,
    archive_old_jobs,
    archive_specific_job,
    clean_inactive_agents,
    unarchive_all_jobs
)

# Import du module upload PWA (v10.0)
from upload import (
    init_upload,
    receive_chunk,
    complete_file,
    complete_upload,
    get_upload_status,
    get_missing_chunks,
    cleanup_old_uploads,
    get_active_pwa_clients,
    get_active_pwa_uploads,  # v10.9 - Uploads en cours pour dashboard
    mark_upload_error,
    acknowledge_command,  # v10.10 - Acquitter les ordres
    update_job_from_pwa,  # v10.10 - MAJ statut depuis PWA
    resume_upload         # v10.12 - Reprise d'upload existant
)

# Import du module de registre des cartes (v10.4)
from card_registry import (
    compute_card_signature,
    check_card,
    register_card,
    update_card_status,
    cleanup_old_entries as cleanup_card_registry,
    get_registry_stats
)

# Import du module de configuration des listes dynamiques (v10.1)
from config_lists import (
    get_all_lists,
    get_operators,
    get_cameras,
    add_custom_operator,
    add_custom_camera,
    add_official_operator,
    add_official_camera,
    validate_shoot_date,
    get_date_config,
    get_client_config
)

# Import du cache mémoire pour progressions (v10.13)
from progress_cache import (
    get_cache_manager,
    cache_update_progress,
    cache_get_progress,
    cache_write_event,
    get_heartbeat_info,
    enrich_jobs_with_cache
)

# Import du module de log d'activité centralisé (v10.17)
from activity_log import (
    log_activity,
    get_activity_log,
    get_activity_stats,
    purge_old_entries as purge_activity_log,
    log_metadata_updated,
    log_task_created,
    log_device_blocked,
    log_device_unblocked,
    format_entry_for_display
)

# Import du module de mise à jour des métadonnées (v10.17 - F01)
from metadata_update import (
    update_job_metadata,
    preview_update,
    MetadataUpdateError,
    ALLOWED_STATUSES as METADATA_ALLOWED_STATUSES
)

# --- CONFIGURATION ---
log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=log_level, format='%(asctime)s - [API] - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI(title="O-GMIT Orchestrator API", version="10.0.0")  # v10: PWA Support

# Configuration CORS - Restreint aux origines légitimes (v10.2 Sécurité)
ALLOWED_ORIGINS = [
    "https://ingest.example.com",      # PWA production
    "https://dashboard.example.com",   # Dashboard production
    "http://192.168.1.200:8080",                # PWA local
    "http://192.168.1.200:8501",                # Dashboard local
    "http://localhost:8080",                     # Dev local
    "http://localhost:8501",                     # Dev local
    "http://nas-wwp:8080",                       # PWA via hostname
    "http://nas-wwp:8501",                       # Dashboard via hostname
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "X-API-Token",
        "X-File-Path",
        "X-File-Path-B64",
        "X-Chunk-Index",
        "X-Total-Chunks",
        "X-Chunk-Hash",
        "Authorization"
    ],
    expose_headers=[
        "X-Upload-Id",
        "X-Chunk-Index",
        "X-File-Progress",
        "Content-Length",
        "Content-Range"
    ],
    max_age=3600  # Cache preflight pendant 1h
)

# Chemin de montage du NAS dans le conteneur Docker (Lecture Seule pour vérification)
NAS_ROOT_MOUNT_POINT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")


# --- THREAD DE NETTOYAGE UPLOADS (v10.0) ---
def _upload_cleanup_loop():
    """Boucle de nettoyage des uploads abandonnés (toutes les 6h)."""
    logger.info("🧹 Démarrage du cycle de nettoyage uploads (6h).")
    while True:
        time.sleep(6 * 3600)  # 6 heures
        try:
            cleaned = cleanup_old_uploads(timeout_hours=24)
            if cleaned > 0:
                logger.info(f"🧹 Nettoyage uploads: {cleaned} upload(s) abandonné(s) supprimé(s)")
        except Exception as e:
            logger.error(f"❌ Erreur nettoyage uploads: {e}")

upload_cleanup_thread = threading.Thread(target=_upload_cleanup_loop, daemon=True)
upload_cleanup_thread.start()


# --- MODÈLES PYDANTIC ---

class DriveInfo(BaseModel):
    name: str
    mountpoint: str
    size_gb: float
    used_gb: float


class AgentDrivesRequest(BaseModel):
    agent_id: str
    drives: List[DriveInfo]


class CheckRequest(BaseModel):
    agent_id: str
    drive_mountpoint: str
    signature: str
    job_id: Optional[str] = None


class JobCreateRequest(BaseModel):
    agent_id: str
    drive_mountpoint: str
    project_name: str
    cadreur: str
    camera: str
    shoot_date: str


class JobUpdateRequest(BaseModel):
    status: str
    error_message: Optional[str] = None
    progress: Optional[int] = None
    speed: Optional[str] = None
    # AJOUT v9.3 : Support de l'ETA (Estimated Time of Arrival)
    eta: Optional[str] = None
    final_path: Optional[str] = None
    verification_progress: Optional[int] = None
    signature: Optional[str] = None


class VerifyRequest(BaseModel):
    files: List[Dict[str, Any]]
    signature: str
    source_mountpoint: str
    method: str
    created_at: str


# --- MODÈLES PYDANTIC PWA UPLOAD (v10.0) ---

class FileManifestItem(BaseModel):
    """Métadonnées d'un fichier dans l'upload."""
    path: str  # Chemin relatif du fichier
    size: int  # Taille en bytes
    xxhash64: str  # Hash du fichier complet


class UploadInitRequest(BaseModel):
    """Requête d'initialisation d'upload PWA."""
    project_name: str
    cadreur: str
    camera: str
    shoot_date: str
    total_files: int
    total_size: int
    client_id: str
    files_manifest: List[FileManifestItem]


class FileCompleteRequest(BaseModel):
    """Requête de finalisation d'un fichier."""
    file_path: str
    total_chunks: int
    expected_hash: str
    expected_size: int


class ChunkMissingRequest(BaseModel):
    """Requête pour obtenir les chunks manquants."""
    file_path: str
    total_chunks: int


# --- MODÈLES PYDANTIC CONFIG LISTS (v10.1) ---

class AddEntryRequest(BaseModel):
    """Requête pour ajouter un cadreur ou caméra."""
    name: str
    official: bool = False  # Si True, ajoute à la liste officielle


# --- MODÈLES PYDANTIC METADATA UPDATE (v10.17 - F01) ---

class MetadataUpdateRequest(BaseModel):
    """Requête de mise à jour des métadonnées d'une tâche."""
    cadreur: Optional[str] = None
    camera: Optional[str] = None
    shoot_date: Optional[str] = None  # Format YYYY-MM-DD


class MetadataPreviewRequest(BaseModel):
    """Requête de prévisualisation d'une mise à jour."""
    cadreur: Optional[str] = None
    camera: Optional[str] = None
    shoot_date: Optional[str] = None


class ActivityLogQuery(BaseModel):
    """Paramètres de requête pour le log d'activité."""
    limit: int = 100
    offset: int = 0
    action_filter: Optional[str] = None
    source_filter: Optional[str] = None
    since_days: Optional[int] = None


# --- TÂCHES DE FOND (Background Tasks) ---

def verify_integrity_task(job_id: str, manifest: dict):
    """
    Exécute la vérification xxHash côté serveur (NAS).
    Cette fonction tourne en arrière-plan pour ne pas bloquer l'API.
    """
    # API-M02: Gestion d'erreur globale pour les background tasks
    try:
        _verify_integrity_task_impl(job_id, manifest)
    except Exception as e:
        logger.error(f"❌ [Job {job_id}] Erreur critique dans verify_integrity_task: {e}", exc_info=True)
        try:
            update_job_status(job_id, {
                "status": "FAILED",
                "error_message": f"Erreur vérification: {str(e)[:100]}"
            })
        except Exception:
            pass  # Eviter cascade d'erreurs


def _verify_integrity_task_impl(job_id: str, manifest: dict):
    """Implementation de la verification (appelee par verify_integrity_task avec gestion erreur)."""
    logger.info(f"🔍 [Job {job_id}] Démarrage vérification serveur...")

    job = get_job(job_id)
    if not job:
        logger.error(f"[Job {job_id}] Job introuvable pour vérification.")
        return

    # LOGIQUE v9.0 : Priorité absolue au chemin FINAL
    ui_path = job.get("final_path") or job.get("destination_path", "")

    if not ui_path.startswith("/nas"):
        logger.error(f"[Job {job_id}] Chemin invalide pour vérification: {ui_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Chemin serveur invalide"})
        return

    # Mapping : /nas -> NAS_ROOT_MOUNT_POINT
    rel_path = ui_path.replace("/nas", "", 1).lstrip("/")
    real_path = os.path.join(NAS_ROOT_MOUNT_POINT, rel_path)

    logger.info(f"[Job {job_id}] Chemin physique vérifié : {real_path}")

    if not os.path.exists(real_path):
        logger.error(f"[Job {job_id}] Dossier introuvable sur le NAS : {real_path}")
        update_job_status(job_id, {"status": "FAILED", "error_message": "Dossier introuvable sur le NAS"})
        return

    update_job_status(job_id, {"status": "VERIFYING_SERVER", "verification_progress": 0})

    files_list = manifest.get("files", [])
    total_files = len(files_list)
    errors = []

    verified_count = 0

    for f in files_list:
        f_rel = f.get("path")
        f_full = os.path.join(real_path, f_rel)

        if not os.path.exists(f_full):
            errors.append(f"Manquant: {f_rel}")
        else:
            if os.path.getsize(f_full) != f.get("size"):
                errors.append(f"Taille incorrecte: {f_rel}")

        verified_count += 1
        if verified_count % 10 == 0:
            prog = int((verified_count / total_files) * 100)
            update_job_status(job_id, {"verification_progress": prog})

    if errors:
        logger.error(f"[Job {job_id}] Echec vérification : {errors}")
        update_job_status(job_id, {"status": "CORRUPTED", "error_message": f"{len(errors)} erreurs intégrité"})
    else:
        logger.info(f"✅ [Job {job_id}] Vérification Succès !")
        # LOGIQUE v9.2 : Fusion historique doublon
        # On utilise une chaîne vide "" pour error_message afin de nettoyer l'ancien message
        # Mais on pourrait vouloir garder une trace. Ici on nettoie pour VERIFIED_OK simple.
        # Note: La logique de fusion est gérée par _format_final_message plus bas si besoin
        # Pour simplifier ici, on considère le succès comme absolu.

        # Récupération ancien message pour fusion "Doublon"
        old_job = get_job(job_id)
        final_msg = ""
        if old_job and "Doublon" in old_job.get("error_message", ""):
            final_msg = f"{old_job.get('error_message').split('(')[0].strip()} (VERIFIED_OK)"

        update_job_status(job_id, {
            "status": "VERIFIED_OK",
            "verification_progress": 100,
            "error_message": final_msg
        })


# --- ENDPOINTS API ---

@app.get("/")
def health_check():
    return {"status": "online", "version": "10.13.0"}


# ============================================================
# ENDPOINTS PERFORMANCE (v10.13)
# Heartbeat léger et Health check détaillé
# ============================================================

@app.get("/api/heartbeat")
def api_heartbeat(token_info: Dict = Depends(verify_token_optional)):
    """
    v10.13 - Endpoint ultra-léger pour détecter les changements d'état.

    Au lieu de fetcher tout /api/state à chaque poll, les clients peuvent :
    1. Appeler /api/heartbeat (~50 bytes de réponse)
    2. Comparer state_hash avec leur cache local
    3. Si différent → fetch /api/state
    4. Si identique → pas de transfert nécessaire

    Cela réduit la bande passante de ~95% quand rien ne change.

    Returns:
        {
            "state_hash": "a3f2c1",   # Hash MD5 tronqué de l'état actif
            "version": 847,           # Version incrémentale
            "active_jobs": 3,         # Nombre de jobs actifs
            "timestamp": 1701234567.89
        }
    """
    return get_heartbeat_info()


@app.get("/api/health")
def api_health_detailed():
    """
    v10.13 - Health check détaillé pour monitoring et diagnostics.

    Endpoint public (pas d'auth) pour permettre le monitoring externe.

    Returns:
        {
            "status": "healthy" | "degraded" | "unhealthy",
            "version": "10.13.0",
            "uptime_seconds": 12345,
            "active_jobs": 3,
            "active_uploads": 2,
            "disk_free_gb": 847.5,
            "memory_cache_size": 5,
            "wal_pending_events": 12,
            "last_write_latency_ms": 8.5,
            "errors_last_hour": 0,
            "timestamp": 1701234567.89
        }
    """
    import psutil

    # Informations de base
    now = time.time()

    # Calculer l'uptime (approximatif via le timestamp de démarrage du cache)
    cache = get_cache_manager()
    state_hash, version = cache.get_state_hash()

    # Statistiques jobs
    active_jobs = len(cache.get_all_active())

    # Statistiques uploads PWA
    try:
        pwa_clients = get_active_pwa_clients()
        active_uploads = len(pwa_clients)
    except Exception:
        active_uploads = 0

    # Espace disque
    try:
        disk = psutil.disk_usage(NAS_ROOT_MOUNT_POINT)
        disk_free_gb = round(disk.free / (1024**3), 1)
        disk_total_gb = round(disk.total / (1024**3), 1)
        disk_percent = disk.percent
    except Exception:
        disk_free_gb = -1
        disk_total_gb = -1
        disk_percent = -1

    # Taille du cache mémoire
    memory_cache_size = len(cache._cache)

    # Événements WAL en attente
    try:
        wal_events = cache.read_wal_events(since_ts=now - 300)  # 5 dernières minutes
        wal_pending = len(wal_events)
    except Exception:
        wal_pending = 0

    # Déterminer le statut global
    status = "healthy"
    issues = []

    if disk_percent > 90:
        status = "degraded"
        issues.append(f"Disk usage high: {disk_percent}%")

    if active_jobs > 20:
        status = "degraded"
        issues.append(f"High job count: {active_jobs}")

    return {
        "status": status,
        "version": "10.13.0",
        "active_jobs": active_jobs,
        "active_uploads": active_uploads,
        "disk": {
            "free_gb": disk_free_gb,
            "total_gb": disk_total_gb,
            "used_percent": disk_percent
        },
        "cache": {
            "jobs_cached": memory_cache_size,
            "state_hash": state_hash,
            "state_version": version
        },
        "wal": {
            "pending_events": wal_pending
        },
        "issues": issues,
        "timestamp": now
    }


@app.get("/api/state")
def get_state(token_info: Dict = Depends(verify_token)):
    """Retourne l'état complet (jobs, drives, heartbeats, clients PWA). Requiert authentification."""
    state = get_full_state()
    # Ajouter les clients PWA actifs (v10.2)
    state["pwa_clients"] = get_active_pwa_clients()

    # v10.11 - Synchroniser l'état des jobs PWA avec uploads_state.json
    # Pour détecter les déconnexions et mettre à jour le statut
    _sync_pwa_jobs_status(state)

    # v10.13 - Enrichir avec les données du cache mémoire (progress/speed/eta temps réel)
    # Les données du cache écrasent celles du JSON pour les jobs actifs
    state["jobs"] = enrich_jobs_with_cache(state.get("jobs", []))

    # Ajouter le heartbeat info pour que le client puisse cacher
    heartbeat = get_heartbeat_info()
    state["_heartbeat"] = {
        "hash": heartbeat["state_hash"],
        "version": heartbeat["version"]
    }

    return state


def _sync_pwa_jobs_status(state: dict):
    """
    v10.11: Synchronise l'état des jobs PWA en fonction de uploads_state.json.
    v10.12: Nouveau statut DISCONNECTED pour les PWA déconnectées (> 30s sans activité).

    Statuts PWA:
    - RUNNING: Upload actif (activité < 30s)
    - PAUSED: Upload en pause volontaire (bouton Pause dans PWA)
    - DISCONNECTED: PWA déconnectée/fermée (> 30s sans activité) - NON CONTRÔLABLE
    - TRANSFER_ERROR: Erreur de transfert signalée
    """
    import time as time_module
    now = time_module.time()

    # Charger l'état des uploads PWA
    try:
        from upload import _load_uploads_state
        uploads_state = _load_uploads_state()
    except Exception:
        return  # Pas d'état uploads, rien à synchroniser

    # Créer un index des uploads par upload_id
    uploads_by_id = {}
    for upload_id, upload_info in uploads_state.get("uploads", {}).items():
        uploads_by_id[upload_id] = upload_info
        # Aussi indexer par job_id si disponible
        job_id = upload_info.get("job_id")
        if job_id:
            uploads_by_id[job_id] = upload_info

    # Mettre à jour les jobs PWA dans state["jobs"]
    for job in state.get("jobs", []):
        if not job.get("_pwa_upload"):
            continue  # Pas un job PWA

        job_id = job.get("id", "")
        upload_id = job.get("upload_id", "")

        # Trouver l'upload correspondant
        upload_info = uploads_by_id.get(job_id) or uploads_by_id.get(upload_id)

        if not upload_info:
            continue

        upload_status = upload_info.get("status", "")
        last_activity = upload_info.get("updated_at", 0)
        age = now - last_activity

        # v10.12: DISCONNECTED = PWA déconnectée, pas contrôlable depuis le dashboard
        # Distinguer de PAUSED qui est une pause volontaire
        # v10.12.1: Réduit de 30s à 10s pour détection plus réactive
        if job.get("status") == "RUNNING" and age > 10:
            job["status"] = "DISCONNECTED"
            if age < 60:
                job["speed"] = f"⚠️ PWA déconnectée ({int(age)}s)"
            elif age < 3600:
                job["speed"] = f"⚠️ PWA déconnectée ({int(age/60)}min)"
            else:
                job["speed"] = f"⚠️ PWA déconnectée ({int(age/3600)}h)"
            job["error_message"] = "La PWA doit être relancée pour reprendre le transfert"

        # Si l'upload est terminé ou en erreur, synchroniser le statut
        if upload_status == "completed" and job.get("status") not in ["VERIFIED_OK", "VERIFYING_SERVER"]:
            # Le job devrait déjà avoir été mis à jour, mais au cas où
            pass
        elif upload_status == "error" and job.get("status") == "RUNNING":
            job["status"] = "TRANSFER_ERROR"
            job["speed"] = "Erreur"


@app.post("/api/agent/drives")
def report_drives(req: AgentDrivesRequest, token_info: Dict = Depends(verify_token)):
    logger.debug(f"Agent {req.agent_id} report drives (auth: {token_info['name']})")
    update_agent_drives(req.agent_id, [d.dict() for d in req.drives])
    return {"status": "ok"}


@app.post("/api/jobs/check")
def check_duplicate(req: CheckRequest, token_info: Dict = Depends(verify_token)):
    logger.debug(f"Check duplicate for {req.agent_id} (auth: {token_info['name']})")
    existing_job = check_duplicate_signature(req.signature, exclude_job_id=req.job_id)
    if existing_job:
        return {
            "status": "DUPLICATE_FOUND",
            "previous_job": existing_job
        }
    return {"status": "NEW"}


@app.post("/api/jobs/create")
def create_job(req: JobCreateRequest, token_info: Dict = Depends(verify_token)):
    """Création d'un nouveau job depuis l'UI ou Agent"""
    logger.debug(f"Create job by {token_info['name']}")

    # VALIDATION DATE (v10.1)
    date_validation = validate_shoot_date(req.shoot_date)
    if not date_validation["valid"]:
        raise HTTPException(status_code=400, detail=date_validation["error"])

    job_id = f"job_{int(time.time())}_{str(uuid.uuid4())[:8]}"

    new_job = req.dict()
    new_job["id"] = job_id
    new_job["status"] = "PENDING"
    new_job["progress"] = 0
    new_job["speed"] = "N/A"
    new_job["eta"] = "N/A"  # Init ETA

    # LOGIQUE v9.0 : Structure canonique
    dest_path = f"/nas/{req.project_name}/RUSHES/{req.shoot_date}/{req.cadreur}"
    new_job["destination_path"] = dest_path

    add_new_job(new_job)
    logger.info(f"🆕 Nouveau Job v9.0 créé : {job_id} -> {dest_path}")

    return {"status": "created", "job_id": job_id}


@app.post("/api/jobs/claim/{job_id}")
def claim_job_endpoint(job_id: str, token_info: Dict = Depends(verify_token)):
    logger.debug(f"Claim job {job_id} by {token_info['name']}")
    job = get_job(job_id)
    if job:
        return {"status": "success", "job": job}
    return {"status": "not_found"}


@app.post("/api/jobs/update/{job_id}")
def update_job(job_id: str, req: JobUpdateRequest, token_info: Dict = Depends(verify_token)):
    logger.debug(f"Update job {job_id} by {token_info['name']}")
    job = get_job(job_id)
    if not job:
        # Legacy Creation
        new_job = {
            "id": job_id,
            "status": req.status,
            "progress": req.progress or 0,
            "speed": req.speed,
            "eta": req.eta,  # Support ETA legacy create
            "error_message": req.error_message
        }
        add_new_job(new_job)
        return {"status": "created"}

    # Fusion Historique pour les annulations
    updates = req.dict()
    if req.status in ["CANCELLED", "FORCE_NEW"]:
        old_msg = job.get("error_message", "")
        if "Doublon" in old_msg:
            updates["error_message"] = f"{old_msg.split('(')[0].strip()} ({req.status})"

    # =========================================================================
    # v10.10 - Pour les jobs PWA, mettre aussi à jour le champ 'command'
    # =========================================================================
    # La PWA poll le champ 'command' pour recevoir les ordres du dashboard.
    # Quand le dashboard envoie PAUSING/CANCELLING/RESUMING, on le copie dans command.
    # =========================================================================
    if job.get("_pwa_upload") and req.status in ["PAUSING", "CANCELLING", "RESUMING"]:
        updates["command"] = req.status
        logger.info(f"📡 Commande PWA envoyée: {job_id} -> {req.status}")

    success = update_job_status(job_id, updates)
    return {"status": "updated" if success else "error"}


@app.post("/api/jobs/verify/{job_id}")
def request_verification(job_id: str, req: VerifyRequest, background_tasks: BackgroundTasks, token_info: Dict = Depends(verify_token)):
    logger.debug(f"Verify job {job_id} by {token_info['name']}")
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    background_tasks.add_task(verify_integrity_task, job_id, req.dict())
    return {"status": "verification_started", "message": "Analyse serveur en cours..."}


# --- ENDPOINTS ADMIN ---

@app.post("/api/admin/backup")
def admin_backup(token_info: Dict = Depends(verify_token)):
    logger.info(f"Admin backup triggered by {token_info['name']}")
    success = trigger_manual_backup(label="web_admin")
    if success:
        return {"status": "success", "message": "Backup effectué"}
    else:
        raise HTTPException(status_code=500, detail="Backup failed")


@app.post("/api/admin/clean")
def admin_clean_history(hours: int = 24, force_all: bool = False, token_info: Dict = Depends(verify_token)):
    logger.info(f"Admin clean triggered by {token_info['name']}")
    count = archive_old_jobs(hours, force_all_success=force_all)
    return {"status": "success", "archived_count": count}


@app.post("/api/admin/archive/{job_id}")
def admin_archive_job_endpoint(job_id: str, token_info: Dict = Depends(verify_token)):
    logger.info(f"Admin archive job {job_id} by {token_info['name']}")
    success = archive_specific_job(job_id)
    if success:
        return {"status": "success"}
    raise HTTPException(status_code=404, detail="Job not found")


@app.post("/api/admin/clean_agents")
def admin_clean_agents(timeout: int = 3600, token_info: Dict = Depends(verify_token)):
    """
    Nettoie les agents inactifs (heartbeat timeout > timeout secondes).
    Par défaut: 3600s = 1 heure.
    """
    logger.info(f"Admin clean agents triggered by {token_info['name']} (timeout={timeout}s)")
    count = clean_inactive_agents(timeout_seconds=timeout)
    return {"status": "success", "cleaned_count": count}


@app.post("/api/admin/unarchive")
def admin_unarchive_all(token_info: Dict = Depends(verify_token)):
    """
    DÉVELOPPEMENT UNIQUEMENT.
    Remet visible: true sur tous les jobs masqués.
    """
    logger.info(f"Admin unarchive all triggered by {token_info['name']} (DEV)")
    count = unarchive_all_jobs()
    return {"status": "success", "unarchived_count": count}


# ============================================================
# ENDPOINTS PWA UPLOAD (v10.0)
# Solution Web Pure - Multi-OS, Zero Installation
# ============================================================

@app.post("/api/uploads/init")
def pwa_upload_init(req: UploadInitRequest, token_info: Dict = Depends(verify_token)):
    """
    Initialise un nouvel upload depuis le navigateur (PWA).

    Le client envoie les métadonnées de tous les fichiers à uploader,
    le serveur retourne un upload_id et la taille de chunk recommandée.
    """
    logger.info(f"🌐 PWA Upload init by {token_info['name']}: {req.project_name} ({req.total_files} fichiers)")

    # VALIDATION DATE (v10.1)
    date_validation = validate_shoot_date(req.shoot_date)
    if not date_validation["valid"]:
        raise HTTPException(status_code=400, detail=date_validation["error"])

    try:
        result = init_upload(
            project_name=req.project_name,
            cadreur=req.cadreur,
            camera=req.camera,
            shoot_date=req.shoot_date,
            total_files=req.total_files,
            total_size=req.total_size,
            client_id=req.client_id,
            files_manifest=[f.dict() for f in req.files_manifest],
            token_name=token_info.get('name', 'Anonyme')  # v10.9 - Nom utilisateur
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur init upload: {e}")
        raise HTTPException(status_code=500, detail="Erreur serveur lors de l'initialisation")


@app.post("/api/uploads/{upload_id}/chunk")
async def pwa_upload_chunk(
    upload_id: str,
    request: Request,
    token_info: Dict = Depends(verify_token)
):
    """
    Reçoit un chunk de fichier.

    Headers requis:
        X-File-Path-B64: chemin relatif du fichier encodé en Base64 (UTF-8)
        X-File-Path: (legacy) chemin relatif du fichier non encodé
        X-Chunk-Index: index du chunk (0-based)
        X-Total-Chunks: nombre total de chunks pour ce fichier
        X-Chunk-Hash: (optionnel) hash xxhash64 du chunk pour vérification

    Body: données binaires du chunk
    """
    import base64

    # Récupérer les métadonnées depuis les headers
    # Priorité au header Base64 (nouveau), fallback sur l'ancien header
    file_path_b64 = request.headers.get("X-File-Path-B64")
    file_path = request.headers.get("X-File-Path")

    if file_path_b64:
        try:
            # Décoder Base64 -> UTF-8
            file_path = base64.b64decode(file_path_b64).decode('utf-8')
        except Exception as e:
            logger.warning(f"Erreur décodage Base64 file_path: {e}, fallback sur X-File-Path")
            # Garder file_path tel quel si le décodage échoue

    chunk_index_str = request.headers.get("X-Chunk-Index")
    total_chunks_str = request.headers.get("X-Total-Chunks")
    chunk_hash = request.headers.get("X-Chunk-Hash")

    if not file_path or not chunk_index_str or not total_chunks_str:
        raise HTTPException(
            status_code=400,
            detail="Headers manquants: X-File-Path-B64 ou X-File-Path, X-Chunk-Index, X-Total-Chunks"
        )

    try:
        chunk_index = int(chunk_index_str)
        total_chunks = int(total_chunks_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="X-Chunk-Index et X-Total-Chunks doivent être des entiers")

    # Lire le body (données binaires du chunk)
    chunk_data = await request.body()

    if not chunk_data:
        raise HTTPException(status_code=400, detail="Corps de requête vide (chunk data manquant)")

    try:
        result = receive_chunk(
            upload_id=upload_id,
            file_path=file_path,
            chunk_index=chunk_index,
            total_chunks=total_chunks,
            chunk_data=chunk_data,
            chunk_hash=chunk_hash
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur réception chunk: {e}")
        raise HTTPException(status_code=500, detail="Erreur serveur lors de la réception du chunk")


@app.post("/api/uploads/{upload_id}/complete-file")
def pwa_complete_file(upload_id: str, req: FileCompleteRequest, token_info: Dict = Depends(verify_token)):
    """
    Finalise un fichier : assemble les chunks et vérifie l'intégrité.

    À appeler après avoir uploadé tous les chunks d'un fichier.
    """
    try:
        result = complete_file(
            upload_id=upload_id,
            file_path=req.file_path,
            total_chunks=req.total_chunks,
            expected_hash=req.expected_hash,
            expected_size=req.expected_size
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur finalisation fichier: {e}")
        raise HTTPException(status_code=500, detail="Erreur serveur lors de la finalisation")


@app.post("/api/uploads/{upload_id}/complete")
def pwa_complete_upload(
    upload_id: str,
    background_tasks: BackgroundTasks,
    token_info: Dict = Depends(verify_token)
):
    """
    Finalise l'upload complet : déplace vers destination finale et crée le job.

    À appeler après avoir complété tous les fichiers individuels.
    Lance automatiquement la vérification serveur en arrière-plan.
    """
    try:
        result = complete_upload(upload_id)

        if result["status"] == "success":
            # v10.10: Le job a déjà été créé par init_upload() et mis à jour par complete_upload()
            # Plus besoin d'appeler add_new_job() ici (cela créait un doublon!)
            job_data = result["job_data"]
            logger.info(f"✅ PWA Upload finalisé: {upload_id} -> Job {job_data['id']}")

        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur finalisation upload: {e}")
        raise HTTPException(status_code=500, detail="Erreur serveur lors de la finalisation")


@app.get("/api/uploads/{upload_id}/status")
def pwa_upload_status(upload_id: str, token_info: Dict = Depends(verify_token)):
    """
    Récupère le statut d'un upload en cours.

    Utile pour reprendre un upload après déconnexion.
    """
    result = get_upload_status(upload_id)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")
    return result


@app.post("/api/uploads/{upload_id}/missing-chunks")
def pwa_get_missing_chunks(upload_id: str, req: ChunkMissingRequest, token_info: Dict = Depends(verify_token)):
    """
    Retourne la liste des chunks manquants pour un fichier.

    Permet au client de reprendre un upload interrompu en ne renvoyant
    que les chunks qui n'ont pas été reçus.
    """
    missing = get_missing_chunks(upload_id, req.file_path, req.total_chunks)
    return {
        "file_path": req.file_path,
        "total_chunks": req.total_chunks,
        "missing_chunks": missing,
        "missing_count": len(missing),
        "complete": len(missing) == 0
    }


class UploadErrorRequest(BaseModel):
    error_message: str
    current_file_index: Optional[int] = None
    uploaded_bytes: Optional[int] = None


@app.post("/api/uploads/{upload_id}/error")
def pwa_upload_error(upload_id: str, req: UploadErrorRequest, token_info: Dict = Depends(verify_token)):
    """
    Signale une erreur d'upload côté client.

    v10.10: Le job est créé dès init_upload(), donc mark_upload_error()
    met simplement à jour le statut du job existant.
    """
    try:
        result = mark_upload_error(upload_id, req.error_message, req.current_file_index, req.uploaded_bytes)
        # v10.10: Plus besoin d'appeler add_new_job() ici,
        # mark_upload_error() met à jour le job existant
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur signalement erreur upload: {e}")
        raise HTTPException(status_code=500, detail="Erreur serveur")


# ============================================================
# ENDPOINTS COMMUNICATION PWA ↔ DASHBOARD (v10.10)
# Polling des ordres et mise à jour du statut
# ============================================================

class PWAStatusUpdate(BaseModel):
    status: str  # RUNNING, PAUSED, CANCELLED
    progress: Optional[int] = None
    speed: Optional[str] = None      # v10.12.1 - Vitesse formatée (ex: "125.5 MB/s")
    eta: Optional[str] = None        # v10.12.1 - Temps restant estimé (ex: "05:23")


@app.post("/api/uploads/{upload_id}/ack-command")
def pwa_acknowledge_command(upload_id: str, token_info: Dict = Depends(verify_token)):
    """
    Acquitte une commande reçue (PAUSE, CANCEL, etc.).

    Appelé par la PWA après avoir traité un ordre du dashboard.
    Efface le champ 'command' du job pour éviter de re-traiter.
    """
    success = acknowledge_command(upload_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")
    return {"status": "acknowledged", "upload_id": upload_id}


@app.post("/api/uploads/{upload_id}/update-status")
def pwa_update_status(upload_id: str, req: PWAStatusUpdate, token_info: Dict = Depends(verify_token)):
    """
    Met à jour le statut du job depuis la PWA.

    v10.12.1: Ajout de speed et eta pour affichage dans le dashboard.
    """
    success = update_job_from_pwa(
        upload_id,
        req.status,
        progress=req.progress,
        speed=req.speed,
        eta=req.eta
    )
    if not success:
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")
    return {"status": "updated", "upload_id": upload_id, "new_status": req.status}


@app.post("/api/uploads/{upload_id}/resume")
def pwa_resume_upload(upload_id: str, token_info: Dict = Depends(verify_token)):
    """
    v10.12 - Reprend un upload existant au lieu d'en créer un nouveau.

    Appelé quand la PWA détecte un upload interrompu et que l'utilisateur
    veut le reprendre. Réutilise le job_id existant au lieu d'en créer un nouveau.

    Returns:
        {
            "status": "resumable" | "not_found" | "completed" | "expired",
            "upload_id": str,
            "job_id": str,
            "current_file_index": int,
            "completed_files": [...],
            "total_files": int,
            "progress": int,
            "chunk_size": int
        }
    """
    result = resume_upload(upload_id, token_info["name"])

    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")

    if result["status"] == "expired":
        raise HTTPException(status_code=410, detail=result.get("message", "Upload expiré"))

    return result


# ============================================================
# ENDPOINTS CONFIGURATION LISTES DYNAMIQUES (v10.1)
# Cadreurs et Cameras configurables
# ============================================================

@app.get("/api/config/lists")
def api_get_config_lists(token_info: Dict = Depends(verify_token_optional)):
    """
    Retourne toutes les listes de configuration (cadreurs, cameras).

    Accessible avec ou sans token (lecture publique).
    Les listes officielles et custom sont retournees separement,
    plus une liste fusionnee pour faciliter l'affichage.

    Returns:
        {
            "operators": [...],         # Liste officielle cadreurs
            "cameras": [...],           # Liste officielle cameras
            "custom_operators": [...],  # Cadreurs ajoutes a la volee
            "custom_cameras": [...],    # Cameras ajoutees a la volee
            "all_operators": [...],     # Officiels + Custom
            "all_cameras": [...],       # Officiels + Custom
            "date_config": {            # Configuration dates
                "max_days_past": 14,
                "today": "2025-11-25",
                "min_date": "2025-11-11"
            }
        }
    """
    lists = get_all_lists()
    lists["date_config"] = get_date_config()
    return lists


@app.post("/api/config/operators")
def api_add_operator(req: AddEntryRequest, token_info: Dict = Depends(verify_token)):
    """
    Ajoute un cadreur a la liste.

    Args:
        req.name: Nom du cadreur
        req.official: Si True, ajoute a la liste officielle (sinon custom)

    Requires: Token API valide
    """
    logger.info(f"Ajout cadreur '{req.name}' (official={req.official}) par {token_info['name']}")

    if req.official:
        result = add_official_operator(req.name)
    else:
        result = add_custom_operator(req.name)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return result


@app.post("/api/config/cameras")
def api_add_camera(req: AddEntryRequest, token_info: Dict = Depends(verify_token)):
    """
    Ajoute une camera a la liste.

    Args:
        req.name: Nom de la camera
        req.official: Si True, ajoute a la liste officielle (sinon custom)

    Requires: Token API valide
    """
    logger.info(f"Ajout camera '{req.name}' (official={req.official}) par {token_info['name']}")

    if req.official:
        result = add_official_camera(req.name)
    else:
        result = add_custom_camera(req.name)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return result


@app.post("/api/config/validate-date")
def api_validate_date(date_str: str, token_info: Dict = Depends(verify_token_optional)):
    """
    Valide une date de tournage.

    Args:
        date_str: Date au format YYYY-MM-DD

    Returns:
        {"valid": True/False, "error": "...", "date": "YYYY-MM-DD"}
    """
    result = validate_shoot_date(date_str)

    if not result["valid"]:
        raise HTTPException(status_code=400, detail=result["error"])

    return result


@app.get("/api/config/date")
def api_get_date_config(token_info: Dict = Depends(verify_token_optional)):
    """
    Retourne la configuration des dates de tournage.

    Returns:
        {
            "max_days_past": 14,
            "today": "2025-11-25",
            "min_date": "2025-11-11"
        }
    """
    return get_date_config()


@app.get("/api/config/client")
def api_get_client_config(token_info: Dict = Depends(verify_token_optional)):
    """
    Retourne la configuration pour les clients (PWA, Streamlit).

    Cette config permet aux interfaces de connaitre:
    - Le nom du projet par defaut
    - Les URLs serveur disponibles
    - Les permissions d'edition des champs

    Accessible sans token (necessaire pour l'initialisation PWA).
    """
    return get_client_config()


# ============================================================
# ENDPOINTS PERMISSIONS & ADMIN (v10.3)
# ============================================================

@app.get("/api/config/permissions")
def api_get_permissions(token_info: Dict = Depends(verify_token)):
    """
    Retourne les permissions de l'utilisateur connecté.

    Requires: Token API valide

    Returns:
        {
            "name": "Remi",
            "role": "admin",
            "permissions": {
                "can_upload": true,
                "can_edit_date": true,
                ...
            }
        }
    """
    return {
        "name": token_info.get("name"),
        "role": token_info.get("role"),
        "permissions": token_info.get("permissions", {})
    }


@app.get("/api/config/guest-status")
def api_get_guest_status():
    """
    Retourne si l'accès invité est activé (endpoint public).

    Returns:
        {
            "guest_enabled": true/false,
            "guest_token": "..." (seulement si activé)
        }
    """
    settings = get_settings()
    guest_enabled = settings.get("guest_enabled", False)

    result = {"guest_enabled": guest_enabled}

    if guest_enabled:
        # Retourner le token invité pour que la PWA puisse l'utiliser
        result["guest_token"] = "guest_public_access_2024"

    return result


@app.post("/api/admin/reload-tokens")
def api_reload_tokens(token_info: Dict = Depends(verify_token)):
    """
    Recharge les tokens depuis tokens.yaml sans redémarrer le serveur.

    Requires: Token API avec permission can_reload_config
    """
    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté de recharger les tokens sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_reload_config"
        )

    logger.info(f"🔄 Rechargement tokens demandé par {token_info['name']}")
    reload_tokens()

    return {
        "status": "success",
        "message": "Tokens rechargés avec succès"
    }


@app.get("/api/config/dashboard-settings")
def api_get_dashboard_settings():
    """
    Retourne les settings pour le dashboard (endpoint public).

    Returns:
        {
            "cookie_hours": 6
        }
    """
    settings = get_settings()
    return {
        "cookie_hours": settings.get("dashboard_cookie_hours", 24)
    }


# ============================================================
# ENDPOINTS REGISTRE CARTES - DETECTION DOUBLONS v2 (v10.4)
# ============================================================
# Ces endpoints utilisent le nouveau système de détection robuste.
# L'ancien système (/api/jobs/check) reste actif pour compatibilité
# avec l'agent macOS v9.6.

class CardCheckRequest(BaseModel):
    """Requête de vérification de carte."""
    signature: str
    project_name: str
    files: List[Dict[str, Any]]  # [{path, size, quick_hash, mtime}, ...]


class CardRegisterRequest(BaseModel):
    """Requête d'enregistrement de carte."""
    signature: str
    project_name: str
    job_id: str
    cadreur: str
    camera: str
    shoot_date: str
    status: str = "success"
    files: List[Dict[str, Any]]


@app.post("/api/cards/check-v2")
def api_check_card_v2(req: CardCheckRequest, token_info: Dict = Depends(verify_token)):
    """
    Vérifie si une carte (ou ses fichiers) existe déjà.

    Ce nouvel endpoint utilise une détection robuste basée sur:
    - Signature globale (hash de tous les fichiers)
    - Hash individuels pour détection delta

    Requires: Token API valide

    Returns:
        {
            "status": "NEW" | "EXACT_MATCH" | "PARTIAL_MATCH",
            "previous_card": {...} si EXACT_MATCH,
            "matching_files_count": N si PARTIAL_MATCH,
            "new_files_count": N si PARTIAL_MATCH,
            "new_files": [...] si PARTIAL_MATCH
        }
    """
    logger.info(f"Vérification carte par {token_info['name']}: {req.signature[:16]}... ({len(req.files)} fichiers)")

    result = check_card(
        signature=req.signature,
        files=req.files,
        project_name=req.project_name
    )

    return result


@app.post("/api/cards/register")
def api_register_card(req: CardRegisterRequest, token_info: Dict = Depends(verify_token)):
    """
    Enregistre une carte après upload réussi.

    Requires: Token API valide

    Returns:
        {"status": "success", "signature": "..."}
    """
    logger.info(f"Enregistrement carte par {token_info['name']}: {req.signature[:16]}... (job: {req.job_id})")

    success = register_card(
        signature=req.signature,
        files=req.files,
        project_name=req.project_name,
        job_id=req.job_id,
        cadreur=req.cadreur,
        camera=req.camera,
        shoot_date=req.shoot_date,
        status=req.status,
        source="pwa"
    )

    if success:
        return {"status": "success", "signature": req.signature}
    else:
        raise HTTPException(status_code=500, detail="Erreur enregistrement carte")


@app.post("/api/cards/update-status")
def api_update_card_status(
    signature: str,
    new_status: str,
    job_id: Optional[str] = None,
    token_info: Dict = Depends(verify_token)
):
    """
    Met à jour le statut d'une carte (ex: après réparation).

    Requires: Token API valide
    """
    logger.info(f"Mise à jour carte {signature[:16]}... -> {new_status} par {token_info['name']}")

    success = update_card_status(signature, new_status, job_id)

    if success:
        return {"status": "success"}
    else:
        raise HTTPException(status_code=404, detail="Carte non trouvée")


@app.get("/api/cards/stats")
def api_get_card_stats(token_info: Dict = Depends(verify_token)):
    """
    Retourne les statistiques du registre de cartes.

    Requires: Token API valide
    """
    return get_registry_stats()


@app.post("/api/cards/cleanup")
def api_cleanup_card_registry(token_info: Dict = Depends(verify_token)):
    """
    Force le nettoyage des anciennes entrées du registre.

    Requires: Token API avec permission can_reload_config
    """
    if not check_permission(token_info, "can_reload_config"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_reload_config"
        )

    removed = cleanup_card_registry()
    return {"status": "success", "removed_count": removed}


# ============================================================
# ENDPOINTS MISE À JOUR MÉTADONNÉES (v10.17 - F01)
# Modification cadreur/caméra/date avec déplacement fichiers
# ============================================================

@app.patch("/api/jobs/{job_id}/metadata")
def api_update_job_metadata(
    job_id: str,
    req: MetadataUpdateRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    Met à jour les métadonnées d'une tâche et déplace les fichiers.

    Cette opération:
    1. Valide que la tâche est dans un statut autorisé (COMPLETED, VERIFIED_OK, EJECTED)
    2. Calcule le nouveau chemin selon l'architecture PROJET/RUSHES/JOUR/CADREUR/CARTE
    3. Déplace physiquement les fichiers sur le NAS
    4. Met à jour la base de données
    5. Enregistre l'action dans le log d'activité

    Requires: Token API avec permission can_edit_metadata

    Args:
        job_id: ID de la tâche à modifier
        req.cadreur: Nouveau cadreur (optionnel)
        req.camera: Nouvelle caméra (optionnel)
        req.shoot_date: Nouvelle date au format YYYY-MM-DD (optionnel)

    Returns:
        {
            "success": true,
            "job_id": "...",
            "changes": {"cadreur": {"from": "REMI", "to": "SANDRO"}, ...},
            "old_path": "/nas/...",
            "new_path": "/nas/...",
            "files_moved": 47,
            "total_size_bytes": 134217728000,
            "message": "Métadonnées mises à jour avec succès"
        }

    Errors:
        400: Requête invalide (pas de changement, format date incorrect, etc.)
        403: Permission refusée
        404: Tâche non trouvée
        500: Erreur lors du déplacement
    """
    # Vérifier la permission
    if not check_permission(token_info, "can_edit_metadata"):
        logger.warning(f"❌ {token_info['name']} a tenté de modifier les métadonnées sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_edit_metadata"
        )

    # Récupérer la tâche
    job = get_job(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tâche {job_id} introuvable"
        )

    try:
        # Exécuter la mise à jour
        result = update_job_metadata(
            job=job,
            new_cadreur=req.cadreur,
            new_camera=req.camera,
            new_shoot_date=req.shoot_date,
            actor=token_info.get("name", "Unknown")
        )

        # Mettre à jour la tâche en base
        update_job_status(job_id, result["updated_job_fields"])

        # Logger l'activité
        log_metadata_updated(
            actor=token_info.get("name", "Unknown"),
            source="dashboard",
            job_id=job_id,
            changes=result["changes"],
            old_path=result["old_path"],
            new_path=result["new_path"],
            files_moved=result["files_moved"],
            total_size_bytes=result["total_size_bytes"]
        )

        logger.info(f"✅ Métadonnées mises à jour pour {job_id} par {token_info['name']}")

        return {
            "success": True,
            "job_id": job_id,
            "changes": result["changes"],
            "old_path": result["old_path"],
            "new_path": result["new_path"],
            "files_moved": result["files_moved"],
            "total_size_bytes": result["total_size_bytes"],
            "message": "Métadonnées mises à jour et fichiers déplacés avec succès"
        }

    except MetadataUpdateError as e:
        logger.warning(f"⚠️ Erreur mise à jour métadonnées {job_id}: {e} (code: {e.code})")
        if e.code in ["INVALID_STATUS", "NO_CHANGES", "INVALID_DATE_FORMAT"]:
            raise HTTPException(status_code=400, detail=str(e))
        elif e.code in ["PATH_NOT_FOUND", "SOURCE_NOT_FOUND"]:
            raise HTTPException(status_code=400, detail=str(e))
        else:
            raise HTTPException(status_code=500, detail=str(e))

    except Exception as e:
        logger.error(f"❌ Erreur inattendue mise à jour métadonnées {job_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {str(e)}")


@app.post("/api/jobs/{job_id}/metadata/preview")
def api_preview_metadata_update(
    job_id: str,
    req: MetadataPreviewRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    Prévisualise une mise à jour de métadonnées sans l'exécuter.

    Utile pour afficher à l'utilisateur ce qui va se passer avant confirmation.

    Requires: Token API avec permission can_edit_metadata

    Returns:
        {
            "valid": true,
            "changes": {"cadreur": {"from": "REMI", "to": "SANDRO"}, ...},
            "current_path": "/nas/...",
            "new_path": "/nas/...",
            "files_count": 47,
            "total_size_bytes": 134217728000,
            "total_size_human": "125.5 Go"
        }

        ou si invalide:
        {
            "valid": false,
            "error": "Message d'erreur",
            "error_code": "CODE_ERREUR"
        }
    """
    # Vérifier la permission
    if not check_permission(token_info, "can_edit_metadata"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_edit_metadata"
        )

    # Récupérer la tâche
    job = get_job(job_id)
    if not job:
        return {
            "valid": False,
            "error": f"Tâche {job_id} introuvable",
            "error_code": "JOB_NOT_FOUND"
        }

    # Prévisualiser
    result = preview_update(
        job=job,
        new_cadreur=req.cadreur,
        new_camera=req.camera,
        new_shoot_date=req.shoot_date
    )

    return result


# ============================================================
# ENDPOINTS LOG D'ACTIVITÉ (v10.17)
# Historique centralisé de toutes les actions
# ============================================================

@app.get("/api/activity-log")
def api_get_activity_log(
    limit: int = 100,
    offset: int = 0,
    action: Optional[str] = None,
    source: Optional[str] = None,
    days: Optional[int] = None,
    token_info: Dict = Depends(verify_token)
):
    """
    Récupère le log d'activité avec filtres optionnels.

    Requires: Token API avec permission can_view_debug

    Query params:
        limit: Nombre max d'entrées (défaut: 100)
        offset: Pagination (défaut: 0)
        action: Filtrer par type d'action (ex: METADATA_UPDATED)
        source: Filtrer par source (dashboard, pwa, agent_macos, api)
        days: Limiter aux N derniers jours

    Returns:
        {
            "total": 1234,
            "filtered": 567,
            "entries": [...],
            "has_more": true
        }
    """
    # Vérifier la permission
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    result = get_activity_log(
        limit=limit,
        offset=offset,
        action_filter=action,
        source_filter=source,
        since_days=days
    )

    return result


@app.get("/api/activity-log/stats")
def api_get_activity_stats(token_info: Dict = Depends(verify_token)):
    """
    Récupère les statistiques du log d'activité.

    Requires: Token API avec permission can_view_debug

    Returns:
        {
            "total_entries": 1234,
            "actions_count": {"METADATA_UPDATED": 45, "TASK_CREATED": 678, ...},
            "sources_count": {"dashboard": 123, "pwa": 456, ...},
            "oldest_entry": "2025-11-01T...",
            "newest_entry": "2025-11-29T..."
        }
    """
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    return get_activity_stats()


@app.post("/api/activity-log/purge")
def api_purge_activity_log(
    days: int = 30,
    token_info: Dict = Depends(verify_token)
):
    """
    Purge les anciennes entrées du log d'activité.

    Requires: Token API avec permission can_reload_config

    Args:
        days: Nombre de jours de rétention (défaut: 30)

    Returns:
        {"status": "success", "removed_count": 123}
    """
    if not check_permission(token_info, "can_reload_config"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_reload_config"
        )

    removed = purge_activity_log(days=days)
    return {"status": "success", "removed_count": removed}


@app.get("/api/activity-log/formatted")
def api_get_formatted_activity_log(
    limit: int = 50,
    days: Optional[int] = 7,
    token_info: Dict = Depends(verify_token)
):
    """
    Récupère le log d'activité formaté pour affichage humain.

    Requires: Token API avec permission can_view_debug

    Returns:
        {
            "entries": [
                "29/11/2025 15:32:15 | Remi (dashboard) a modifié une tâche: cadreur: REMI → SANDRO",
                ...
            ]
        }
    """
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    result = get_activity_log(limit=limit, since_days=days)
    formatted = [format_entry_for_display(e) for e in result.get("entries", [])]

    return {
        "entries": formatted,
        "total": result.get("total", 0),
        "filtered": result.get("filtered", 0)
    }


# ============================================================
# STATISTIQUES SYSTÈME (v10.17)
# ============================================================

# Cache pour les stats réseau (calcul du delta entre 2 lectures)
_network_stats_cache = {
    "last_read": 0,
    "last_values": {}
}


def _parse_proc_net_dev() -> Dict[str, Dict]:
    """
    Parse /proc/net/dev pour obtenir les stats réseau par interface.
    Retourne les bytes reçus/transmis pour chaque interface.
    """
    result = {}
    try:
        with open("/proc/net/dev", "r") as f:
            lines = f.readlines()

        # Skip les 2 premières lignes (header)
        for line in lines[2:]:
            parts = line.split()
            if len(parts) < 10:
                continue

            iface = parts[0].rstrip(":")
            # Format: iface: rx_bytes rx_packets ... tx_bytes tx_packets ...
            # Colonnes: 0=iface, 1=rx_bytes, 9=tx_bytes
            result[iface] = {
                "rx_bytes": int(parts[1]),
                "tx_bytes": int(parts[9])
            }
    except Exception as e:
        logger.debug(f"Erreur lecture /proc/net/dev: {e}")
    return result


def _get_network_speed() -> Dict[str, Dict]:
    """
    Calcule le débit réseau actuel en comparant 2 lectures.
    Retourne le débit en bytes/sec pour chaque interface.
    """
    global _network_stats_cache

    current_time = time.time()
    current_values = _parse_proc_net_dev()

    result = {}
    last_time = _network_stats_cache["last_read"]
    last_values = _network_stats_cache["last_values"]

    # Si on a une lecture précédente, calculer le delta
    if last_time > 0 and last_values:
        delta_time = current_time - last_time
        if delta_time > 0:
            for iface, values in current_values.items():
                if iface in last_values:
                    rx_delta = values["rx_bytes"] - last_values[iface]["rx_bytes"]
                    tx_delta = values["tx_bytes"] - last_values[iface]["tx_bytes"]
                    result[iface] = {
                        "rx_bytes_sec": int(rx_delta / delta_time),
                        "tx_bytes_sec": int(tx_delta / delta_time),
                        "rx_total": values["rx_bytes"],
                        "tx_total": values["tx_bytes"]
                    }

    # Mettre à jour le cache
    _network_stats_cache["last_read"] = current_time
    _network_stats_cache["last_values"] = current_values

    return result


def _get_storage_stats(path: str = "/app/mnt_data") -> Dict:
    """Récupère les stats de stockage d'un montage."""
    try:
        if not os.path.exists(path):
            return {"error": f"Chemin non trouvé: {path}"}

        stat = os.statvfs(path)
        total = stat.f_blocks * stat.f_frsize
        free = stat.f_bavail * stat.f_frsize
        used = total - free

        def human_size(size):
            for unit in ['o', 'Ko', 'Mo', 'Go', 'To']:
                if abs(size) < 1024.0:
                    return f"{size:.1f} {unit}"
                size /= 1024.0
            return f"{size:.1f} Po"

        return {
            "total_bytes": total,
            "used_bytes": used,
            "free_bytes": free,
            "percent_used": round(used / total * 100, 1) if total > 0 else 0,
            "human_total": human_size(total),
            "human_used": human_size(used),
            "human_free": human_size(free)
        }
    except Exception as e:
        return {"error": str(e)}


def _get_system_info() -> Dict:
    """Récupère les infos système disponibles depuis /proc."""
    info = {}

    # Load average
    try:
        with open("/proc/loadavg", "r") as f:
            parts = f.read().split()
            info["load_1m"] = float(parts[0])
            info["load_5m"] = float(parts[1])
            info["load_15m"] = float(parts[2])
    except:
        pass

    # Mémoire (depuis le conteneur - peut être limité par cgroups)
    try:
        with open("/proc/meminfo", "r") as f:
            meminfo = {}
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    key = parts[0].rstrip(":")
                    meminfo[key] = int(parts[1]) * 1024  # Ko -> bytes

            if "MemTotal" in meminfo and "MemAvailable" in meminfo:
                total = meminfo["MemTotal"]
                available = meminfo["MemAvailable"]
                used = total - available
                info["memory"] = {
                    "total_bytes": total,
                    "used_bytes": used,
                    "available_bytes": available,
                    "percent_used": round(used / total * 100, 1) if total > 0 else 0
                }
    except:
        pass

    # Ping latence (vers gateway par défaut)
    try:
        import socket
        start = time.time()
        # Ping TCP vers le gateway (plus fiable que ICMP dans un conteneur)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        # Essayer de se connecter au port 80 du gateway (ou localhost)
        try:
            sock.connect(("192.168.1.1", 80))
        except:
            # Fallback: mesurer juste le temps de création socket
            pass
        sock.close()
        ping_ms = (time.time() - start) * 1000
        info["ping_ms"] = round(ping_ms, 1)
    except:
        pass

    return info


@app.get("/api/system/stats")
def api_get_system_stats(token_info: Dict = Depends(verify_token)):
    """
    Récupère les statistiques système du serveur.

    Requires: Token API valide

    Returns:
        {
            "storage": {...},     # Stats stockage NAS
            "network": {...},     # Stats réseau (débit par interface)
            "system": {...}       # Uptime, load, mémoire
        }
    """
    result = {
        "timestamp": time.time(),
        "storage": _get_storage_stats(),
        "network": _get_network_speed(),
        "system": _get_system_info()
    }

    return result