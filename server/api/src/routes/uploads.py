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
            token_role=token_info.get('role', 'team')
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


@router.post("/{upload_id}/resume")
def pwa_resume_upload(upload_id: str, token_info: Dict = Depends(verify_token)):
    """Reprend un upload existant au lieu d'en créer un nouveau."""
    result = resume_upload(upload_id, token_info["name"])

    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")

    if result["status"] == "expired":
        raise HTTPException(status_code=410, detail=result.get("message", "Upload expiré"))

    return result
