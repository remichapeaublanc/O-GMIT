"""
Routes Uploads PWA - O-GMIT API v10.17
Gestion des uploads depuis le navigateur (PWA)
"""
import base64
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from pydantic import BaseModel

from auth import verify_token
from config_lists import validate_shoot_date
from upload import (
    init_upload,
    receive_chunk,
    complete_file,
    complete_upload,
    get_upload_status,
    get_missing_chunks,
    mark_upload_error,
    acknowledge_command,
    update_job_from_pwa,
    resume_upload
)
from models import (
    UploadInitRequest,
    FileCompleteRequest,
    ChunkMissingRequest
)
# v10.18: Logs centralisés
from unified_logs import log_upload, info, warning, error

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/uploads", tags=["Uploads"])


# Modèles locaux (utilisés uniquement dans ce fichier)
class UploadErrorRequest(BaseModel):
    error_message: str
    current_file_index: Optional[int] = None
    uploaded_bytes: Optional[int] = None


class PWAStatusUpdate(BaseModel):
    status: str
    progress: Optional[int] = None
    speed: Optional[str] = None
    eta: Optional[str] = None


# ============================================================
# ENDPOINTS UPLOAD
# ============================================================

@router.post("/init")
def pwa_upload_init(req: UploadInitRequest, token_info: Dict = Depends(verify_token)):
    """
    Initialise un nouvel upload depuis le navigateur (PWA).
    """
    logger.info(f"🌐 PWA Upload init by {token_info['name']}: {req.project_name} ({req.total_files} fichiers)")

    # Validation date
    date_validation = validate_shoot_date(req.shoot_date)
    if not date_validation["valid"]:
        raise HTTPException(status_code=400, detail=date_validation["error"])

    # v11.5.2: Vérifier si le device est bloqué
    if req.client_id:
        from blocked_devices import is_device_blocked
        is_blocked, block_info = is_device_blocked(device_id=req.client_id, local_ip=None)
        if is_blocked:
            logger.warning(f"🚫 Tentative upload par device bloqué: {req.client_id}")
            reason = block_info.get("reason", "Aucune raison fournie") if block_info else "Aucune raison fournie"
            raise HTTPException(
                status_code=403,
                detail=f"Votre appareil a été bloqué par un administrateur. Raison: {reason}"
            )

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
            token_name=token_info.get('name', 'Anonyme'),
            token_role=token_info.get('role', 'team'),
            device_id=req.device_id,  # v11.5.3
            local_ip=req.local_ip,    # v11.5.3
            session_id=req.session_id,  # v11.5.3
            signature=req.signature  # v11.3.5: Pour détection RESUMABLE
        )

        # v10.18: Log centralisé
        log_upload("INFO", "pwa",
                   f"Upload initialisé: {req.project_name}/{req.cadreur} ({req.total_files} fichiers, {req.total_size // (1024*1024):.1f} MB)",
                   client_id=req.client_id,
                   job_id=result.get("job_id"),
                   details={"total_files": req.total_files, "total_size": req.total_size})

        return result
    except ValueError as e:
        log_upload("WARNING", "pwa", f"Upload rejeté: {str(e)}", client_id=req.client_id)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur init upload: {e}")
        log_upload("ERROR", "pwa", f"Erreur init upload: {str(e)}", client_id=req.client_id)
        raise HTTPException(status_code=500, detail="Erreur serveur lors de l'initialisation")


@router.post("/{upload_id}/chunk")
async def pwa_upload_chunk(
    upload_id: str,
    request: Request,
    token_info: Dict = Depends(verify_token)
):
    """
    Reçoit un chunk de fichier.

    Headers requis:
        X-File-Path-B64: chemin relatif encodé en Base64
        X-File-Path: (legacy) chemin relatif non encodé
        X-Chunk-Index: index du chunk (0-based)
        X-Total-Chunks: nombre total de chunks
        X-Chunk-Hash: (optionnel) hash xxhash64 du chunk
    """
    # Récupérer le chemin du fichier
    file_path_b64 = request.headers.get("X-File-Path-B64")
    file_path = request.headers.get("X-File-Path")

    if file_path_b64:
        try:
            file_path = base64.b64decode(file_path_b64).decode('utf-8')
        except Exception as e:
            logger.warning(f"Erreur décodage Base64 file_path: {e}")

    chunk_index_str = request.headers.get("X-Chunk-Index")
    total_chunks_str = request.headers.get("X-Total-Chunks")
    chunk_hash = request.headers.get("X-Chunk-Hash")

    if not file_path or not chunk_index_str or not total_chunks_str:
        raise HTTPException(
            status_code=400,
            detail="Headers manquants: X-File-Path-B64/X-File-Path, X-Chunk-Index, X-Total-Chunks"
        )

    try:
        chunk_index = int(chunk_index_str)
        total_chunks = int(total_chunks_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="X-Chunk-Index et X-Total-Chunks doivent être des entiers")

    chunk_data = await request.body()
    if not chunk_data:
        raise HTTPException(status_code=400, detail="Corps de requête vide")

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


@router.post("/{upload_id}/complete-file")
def pwa_complete_file(upload_id: str, req: FileCompleteRequest, token_info: Dict = Depends(verify_token)):
    """Finalise un fichier : assemble les chunks et vérifie l'intégrité."""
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


@router.post("/{upload_id}/complete")
def pwa_complete_upload(
    upload_id: str,
    background_tasks: BackgroundTasks,
    token_info: Dict = Depends(verify_token)
):
    """Finalise l'upload complet : déplace vers destination et crée le job."""
    try:
        result = complete_upload(upload_id)

        if result["status"] == "success":
            job_data = result["job_data"]
            logger.info(f"✅ PWA Upload finalisé: {upload_id} -> Job {job_data['id']}")
            # Log unifié - upload PWA complété (PAS de category= car log_upload l'ajoute déjà)
            log_upload("INFO", "pwa", f"Upload complété: {job_data.get('project_name', '?')}/{job_data.get('cadreur', '?')}",
                       client_id=None, job_id=job_data.get('id'),
                       details={"final_path": job_data.get("final_path")})

        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur finalisation upload: {e}")
        raise HTTPException(status_code=500, detail="Erreur serveur lors de la finalisation")


@router.get("/{upload_id}/status")
def pwa_upload_status(upload_id: str, token_info: Dict = Depends(verify_token)):
    """Récupère le statut d'un upload en cours."""
    result = get_upload_status(upload_id)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")
    return result


@router.post("/{upload_id}/missing-chunks")
def pwa_get_missing_chunks(upload_id: str, req: ChunkMissingRequest, token_info: Dict = Depends(verify_token)):
    """Retourne la liste des chunks manquants pour un fichier."""
    missing = get_missing_chunks(upload_id, req.file_path, req.total_chunks)
    return {
        "file_path": req.file_path,
        "total_chunks": req.total_chunks,
        "missing_chunks": missing,
        "missing_count": len(missing),
        "complete": len(missing) == 0
    }


@router.post("/{upload_id}/error")
def pwa_upload_error(upload_id: str, req: UploadErrorRequest, token_info: Dict = Depends(verify_token)):
    """Signale une erreur d'upload côté client."""
    try:
        result = mark_upload_error(upload_id, req.error_message, req.current_file_index, req.uploaded_bytes)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur signalement erreur upload: {e}")
        raise HTTPException(status_code=500, detail="Erreur serveur")


# ============================================================
# ENDPOINTS COMMUNICATION PWA ↔ DASHBOARD
# ============================================================

@router.post("/{upload_id}/ack-command")
def pwa_acknowledge_command(upload_id: str, token_info: Dict = Depends(verify_token)):
    """Acquitte une commande reçue (PAUSE, CANCEL, etc.)."""
    success = acknowledge_command(upload_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")
    return {"status": "acknowledged", "upload_id": upload_id}


@router.post("/{upload_id}/update-status")
def pwa_update_status(upload_id: str, req: PWAStatusUpdate, token_info: Dict = Depends(verify_token)):
    """Met à jour le statut du job depuis la PWA."""
    logger.info(f"📥 PWA update-status reçu: {upload_id} -> {req.status} (by {token_info['name']})")
    success = update_job_from_pwa(
        upload_id,
        req.status,
        progress=req.progress,
        speed=req.speed,
        eta=req.eta
    )
    if not success:
        logger.warning(f"❌ PWA update-status échoué: upload {upload_id} introuvable")
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")
    logger.info(f"✅ PWA update-status OK: {upload_id} -> {req.status}")
    return {"status": "updated", "upload_id": upload_id, "new_status": req.status}


@router.post("/{upload_id}/resume")
def pwa_resume_upload(upload_id: str, token_info: Dict = Depends(verify_token)):
    """Reprend un upload existant au lieu d'en créer un nouveau."""

    # ============================================================
    # v11.5.3: CORRECTION API-02 - Vérifier device bloqué
    # Un device bloqué ne peut pas reprendre un upload existant
    # ============================================================
    from upload import _load_uploads_state
    state = _load_uploads_state()
    upload_info = state["uploads"].get(upload_id)

    if upload_info and upload_info.get("client_id"):
        from blocked_devices import is_device_blocked
        is_blocked, block_info = is_device_blocked(
            device_id=upload_info["client_id"],
            local_ip=upload_info.get("local_ip")
        )

        if is_blocked:
            reason = block_info.get("reason", "Aucune raison fournie") if block_info else "Aucune raison fournie"
            blocked_by = block_info.get("blocked_by", "admin") if block_info else "admin"

            logger.warning(
                f"🚫 [SECURITY] Device bloqué tente reprise upload: "
                f"device={upload_info['client_id']}, upload={upload_id}, "
                f"blocked_by={blocked_by}, reason={reason}"
            )

            raise HTTPException(
                status_code=403,
                detail=f"Votre appareil a été bloqué par un administrateur. Raison: {reason}"
            )
    # ============================================================

    result = resume_upload(upload_id, token_info["name"])

    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")

    if result["status"] == "expired":
        raise HTTPException(status_code=410, detail=result.get("message", "Upload expiré"))

    return result


# ============================================================
# ENDPOINTS REPAIR PWA (v11.1.2)
# ============================================================

class RepairInitRequest(BaseModel):
    """Requête pour initialiser un repair ciblé."""
    files_manifest: list  # Liste des fichiers à réparer [{path, size, xxhash64}, ...]


@router.get("/{upload_id}/corrupted-files")
def pwa_get_corrupted_files(upload_id: str, token_info: Dict = Depends(verify_token)):
    """
    v11.1.2: Récupère la liste des fichiers corrompus pour un upload/job.

    Retourne la liste des fichiers à réparer depuis le job associé.
    Utilisé par la PWA pour savoir quels fichiers re-uploader.
    """
    from state import get_job
    from upload import get_upload_status

    # Récupérer l'upload pour trouver le job_id
    upload_status = get_upload_status(upload_id)

    if upload_status["status"] == "not_found":
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")

    job_id = upload_status.get("job_id")
    if not job_id:
        raise HTTPException(status_code=400, detail="Upload sans job associé")

    # Récupérer le job
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} introuvable")

    # Vérifier que le job est dans un état réparable
    status = job.get("status", "")
    if status not in ["CORRUPTED", "REPAIR_NEEDED", "REPAIR_AVAILABLE"]:
        return {
            "status": "not_repairable",
            "job_status": status,
            "message": f"Le job n'est pas dans un état réparable (statut: {status})",
            "corrupted_files": []
        }

    # Récupérer les fichiers corrompus
    corrupted_files = job.get("corrupted_files", [])

    logger.info(f"🔧 [REPAIR] PWA récupère {len(corrupted_files)} fichiers corrompus pour {upload_id}")

    return {
        "status": "repairable",
        "job_id": job_id,
        "job_status": status,
        "corrupted_files": corrupted_files,
        "corrupted_count": len(corrupted_files),
        "total_files": job.get("total_files", 0),
        "final_path": job.get("final_path") or job.get("destination_path")
    }


@router.post("/{upload_id}/repair")
def pwa_init_repair(
    upload_id: str,
    req: RepairInitRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    v11.1.2: Initialise un repair ciblé pour les fichiers corrompus.

    1. Vérifie que le job est réparable (CORRUPTED, REPAIR_NEEDED)
    2. Reset les fichiers corrompus dans completed_files
    3. Met à jour le statut du job en RUNNING
    4. Retourne les infos pour que la PWA puisse uploader uniquement les corrompus

    La PWA doit ensuite:
    - Uploader les chunks des fichiers corrompus via /chunk
    - Finaliser chaque fichier via /complete-file
    - Appeler /complete quand tous les fichiers sont réparés
    """
    from state import get_job, update_job_status
    from upload import get_upload_status, _load_uploads_state, _save_uploads_state, _uploads_lock

    # Récupérer l'upload
    upload_status = get_upload_status(upload_id)

    if upload_status["status"] == "not_found":
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")

    job_id = upload_status.get("job_id")
    if not job_id:
        raise HTTPException(status_code=400, detail="Upload sans job associé")

    # Récupérer le job
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} introuvable")

    # Vérifier que le job est réparable
    status = job.get("status", "")
    if status not in ["CORRUPTED", "REPAIR_NEEDED", "REPAIR_AVAILABLE"]:
        raise HTTPException(
            status_code=400,
            detail=f"Job non réparable (statut: {status}). Statuts autorisés: CORRUPTED, REPAIR_NEEDED, REPAIR_AVAILABLE"
        )

    # Extraire les paths des fichiers à réparer
    repair_paths = set(f.get("path") for f in req.files_manifest if f.get("path"))

    if not repair_paths:
        raise HTTPException(status_code=400, detail="Aucun fichier à réparer fourni")

    logger.info(f"🔧 [REPAIR] PWA init repair pour {upload_id}: {len(repair_paths)} fichiers")

    # Reset les fichiers corrompus dans l'état de l'upload
    with _uploads_lock:
        state = _load_uploads_state()
        upload_info = state["uploads"].get(upload_id)

        if not upload_info:
            raise HTTPException(status_code=404, detail=f"État upload {upload_id} introuvable")

        # Retirer les fichiers corrompus de completed_files
        completed_files = set(upload_info.get("completed_files", []))
        files_removed = completed_files.intersection(repair_paths)
        completed_files -= repair_paths
        upload_info["completed_files"] = list(completed_files)

        # Retirer les chunks des fichiers corrompus
        received_chunks = upload_info.get("received_chunks", {})
        for path in repair_paths:
            if path in received_chunks:
                del received_chunks[path]

        upload_info["status"] = "repairing"
        upload_info["repair_files"] = list(repair_paths)
        upload_info["updated_at"] = __import__("time").time()

        _save_uploads_state(state)

    # Mettre à jour le statut du job
    update_job_status(job_id, {
        "status": "RUNNING",
        "progress": 0,
        "speed": "Réparation...",
        "eta": f"{len(repair_paths)} fichiers à réparer",
        "error_message": "",
        "command": None
    })

    # Log
    log_upload("INFO", "pwa",
               f"REPAIR initialisé: {len(repair_paths)} fichiers à re-uploader",
               client_id=None, job_id=job_id,
               details={"files_removed": list(files_removed)[:5], "total_repair": len(repair_paths)})

    return {
        "status": "repair_started",
        "upload_id": upload_id,
        "job_id": job_id,
        "repair_files_count": len(repair_paths),
        "files_to_repair": list(repair_paths),
        "message": f"Repair initialisé - {len(repair_paths)} fichiers à re-uploader"
    }
