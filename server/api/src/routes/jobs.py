"""
Routes Jobs - O-GMIT API v10.17
Gestion des jobs de transfert (création, mise à jour, vérification)
"""
import time
import uuid
import logging
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks

from auth import verify_token, check_permission
from state import (
    get_job,
    add_new_job,
    update_job_status,
    check_duplicate_signature,
    update_agent_drives
)
from config_lists import validate_shoot_date
from models import (
    DriveInfo,
    AgentDrivesRequest,
    CheckRequest,
    JobCreateRequest,
    JobUpdateRequest,
    VerifyRequest,
    MetadataUpdateRequest,
    MetadataPreviewRequest
)
from metadata_update import (
    update_job_metadata,
    preview_update,
    MetadataUpdateError,
    ALLOWED_STATUSES as METADATA_ALLOWED_STATUSES
)
from activity_log import (
    log_metadata_updated,
    log_task_created,
    log_task_completed,
    log_task_failed
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Jobs"])


# ============================================================
# ENDPOINTS AGENT
# ============================================================

@router.post("/api/agent/drives")
def report_drives(req: AgentDrivesRequest, token_info: Dict = Depends(verify_token)):
    """Mise à jour des disques d'un agent."""
    logger.debug(f"Agent {req.agent_id} report drives (auth: {token_info['name']})")
    update_agent_drives(req.agent_id, [d.dict() for d in req.drives])
    return {"status": "ok"}


@router.post("/api/jobs/check")
def check_duplicate(req: CheckRequest, token_info: Dict = Depends(verify_token)):
    """Vérifie si une carte est déjà connue (doublon)."""
    logger.debug(f"Check duplicate for {req.agent_id} (auth: {token_info['name']})")
    existing_job = check_duplicate_signature(req.signature, exclude_job_id=req.job_id)
    if existing_job:
        return {
            "status": "DUPLICATE_FOUND",
            "previous_job": existing_job
        }
    return {"status": "NEW"}


@router.post("/api/jobs/create")
def create_job(req: JobCreateRequest, token_info: Dict = Depends(verify_token)):
    """Création d'un nouveau job depuis l'UI ou Agent."""
    logger.debug(f"Create job by {token_info['name']}")

    # Validation date
    date_validation = validate_shoot_date(req.shoot_date)
    if not date_validation["valid"]:
        raise HTTPException(status_code=400, detail=date_validation["error"])

    job_id = f"job_{int(time.time())}_{str(uuid.uuid4())[:8]}"

    new_job = req.dict()
    new_job["id"] = job_id
    # v10.17.10: Statut initial selon le mode et la validation pré-scan
    # - DELTA: mode delta explicite (nouveaux fichiers uniquement)
    # - PRESCAN_NEW: pré-scan a validé NEW, skip re-identification dans le worker
    # - PENDING: pas de pré-scan, le worker fera l'identification
    if req.delta_mode:
        new_job["status"] = "DELTA"
    elif req.prescan_validated:
        new_job["status"] = "PRESCAN_NEW"
    else:
        new_job["status"] = "PENDING"
    new_job["progress"] = 0
    new_job["speed"] = "N/A"
    new_job["eta"] = "N/A"

    # Structure canonique
    dest_path = f"/nas/{req.project_name}/RUSHES/{req.shoot_date}/{req.cadreur}"
    new_job["destination_path"] = dest_path

    add_new_job(new_job)
    mode_info = " (mode DELTA)" if req.delta_mode else ""
    logger.info(f"🆕 Nouveau Job créé{mode_info} : {job_id} -> {dest_path}")

    # Log dans l'historique d'activité
    source = "pwa" if req.agent_id and req.agent_id.startswith("pwa_") else "agent_macos"
    log_task_created(
        actor=token_info.get("name", "Inconnu"),
        source=source,
        job_id=job_id,
        project_name=req.project_name,
        cadreur=req.cadreur,
        camera=req.camera,
        shoot_date=req.shoot_date,
        agent_id=req.agent_id
    )

    return {"status": "created", "job_id": job_id}


@router.post("/api/jobs/claim/{job_id}")
def claim_job_endpoint(job_id: str, token_info: Dict = Depends(verify_token)):
    """Récupère les infos d'un job pour le traiter."""
    logger.debug(f"Claim job {job_id} by {token_info['name']}")
    job = get_job(job_id)
    if job:
        return {"status": "success", "job": job}
    return {"status": "not_found"}


@router.post("/api/jobs/update/{job_id}")
def update_job(job_id: str, req: JobUpdateRequest, token_info: Dict = Depends(verify_token)):
    """Mise à jour du statut/progression d'un job."""
    logger.debug(f"Update job {job_id} by {token_info['name']}")
    job = get_job(job_id)

    if not job:
        # Legacy Creation
        new_job = {
            "id": job_id,
            "status": req.status,
            "progress": req.progress or 0,
            "speed": req.speed,
            "eta": req.eta,
            "error_message": req.error_message
        }
        add_new_job(new_job)
        return {"status": "created"}

    # Fusion historique pour annulations
    updates = req.dict()
    if req.status in ["CANCELLED", "FORCE_NEW"]:
        old_msg = job.get("error_message", "")
        if "Doublon" in old_msg:
            updates["error_message"] = f"{old_msg.split('(')[0].strip()} ({req.status})"

    # Commandes PWA
    if job.get("_pwa_upload") and req.status in ["PAUSING", "CANCELLING", "RESUMING"]:
        updates["command"] = req.status
        logger.info(f"📡 Commande PWA envoyée: {job_id} -> {req.status}")

    # Détecter les changements de statut importants pour le log d'activité
    old_status = job.get("status", "")
    new_status = req.status

    success = update_job_status(job_id, updates)

    # Log des événements importants
    if success and new_status and new_status != old_status:
        source = "pwa" if job.get("_pwa_upload") else "agent_macos"
        actor = token_info.get("name", "Inconnu")

        if new_status == "VERIFIED_OK":
            log_task_completed(
                actor=actor,
                source=source,
                job_id=job_id,
                final_path=job.get("destination_path", "")
            )
        elif new_status in ["FAILED", "CORRUPTED", "TRANSFER_ERROR"]:
            log_task_failed(
                actor=actor,
                source=source,
                job_id=job_id,
                error=req.error_message or new_status
            )

    return {"status": "updated" if success else "error"}


@router.post("/api/jobs/verify/{job_id}")
def request_verification(
    job_id: str,
    req: VerifyRequest,
    background_tasks: BackgroundTasks,
    token_info: Dict = Depends(verify_token)
):
    """Démarre la vérification d'intégrité en arrière-plan."""
    from routes.jobs_verify import verify_integrity_task

    logger.debug(f"Verify job {job_id} by {token_info['name']}")
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    background_tasks.add_task(verify_integrity_task, job_id, req.dict())
    return {"status": "verification_started", "message": "Analyse serveur en cours..."}


# ============================================================
# ENDPOINTS METADATA UPDATE (v10.17 - F01)
# ============================================================

@router.patch("/api/jobs/{job_id}/metadata")
def api_update_job_metadata(
    job_id: str,
    req: MetadataUpdateRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    Met à jour les métadonnées d'une tâche terminée avec succès.
    Déplace physiquement les fichiers si nécessaire.

    Requires: Permission can_edit_metadata
    """
    # Vérifier la permission
    if not check_permission(token_info, "can_edit_metadata"):
        logger.warning(f"❌ {token_info['name']} n'a pas la permission can_edit_metadata")
        raise HTTPException(
            status_code=403,
            detail="Permission requise: can_edit_metadata"
        )

    # Vérifier que le job existe
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Tâche non trouvée")

    # Vérifier le statut
    if job.get("status") not in METADATA_ALLOWED_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Modification impossible: statut {job.get('status')} non autorisé. "
                   f"Statuts autorisés: {', '.join(METADATA_ALLOWED_STATUSES)}"
        )

    # Préparer les modifications
    changes = {}
    if req.cadreur and req.cadreur != job.get("cadreur"):
        changes["cadreur"] = req.cadreur
    if req.camera and req.camera != job.get("camera"):
        changes["camera"] = req.camera
    if req.shoot_date and req.shoot_date != job.get("shoot_date"):
        changes["shoot_date"] = req.shoot_date

    if not changes:
        return {
            "status": "no_change",
            "message": "Aucune modification détectée"
        }

    # Exécuter la modification
    try:
        result = update_job_metadata(
            job=job,
            new_cadreur=changes.get("cadreur"),
            new_camera=changes.get("camera"),
            new_shoot_date=changes.get("shoot_date"),
            actor=token_info['name']
        )

        # CRITIQUE: Appliquer les modifications au job dans state
        updated_fields = result.get("updated_job_fields", {})
        if updated_fields:
            success = update_job_status(job_id, updated_fields)
            if not success:
                logger.error(f"❌ Échec mise à jour job {job_id} après déplacement fichiers!")
                raise HTTPException(
                    status_code=500,
                    detail="Les fichiers ont été déplacés mais la mise à jour du job a échoué"
                )
            logger.info(f"✅ Job {job_id} mis à jour: {list(updated_fields.keys())}")

        # Logger l'activité
        log_metadata_updated(
            actor=token_info['name'],
            source="dashboard",
            job_id=job_id,
            changes=result.get("changes", {}),
            old_path=result.get("old_path", ""),
            new_path=result.get("new_path", ""),
            files_moved=result.get("files_moved", 0),
            total_size_bytes=result.get("total_size_bytes", 0)
        )

        return {
            "status": "success",
            "message": "Métadonnées mises à jour avec succès",
            "changes": changes,
            "old_path": result.get("old_path"),
            "new_path": result.get("new_path"),
            "files_moved": result.get("files_moved", 0)
        }

    except MetadataUpdateError as e:
        logger.error(f"❌ Erreur modification métadonnées {job_id}: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Erreur inattendue modification {job_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Erreur serveur: {str(e)}")


@router.post("/api/jobs/{job_id}/metadata/preview")
def api_preview_metadata_update(
    job_id: str,
    req: MetadataPreviewRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    Prévisualise les changements sans les appliquer.

    Requires: Permission can_edit_metadata
    """
    if not check_permission(token_info, "can_edit_metadata"):
        raise HTTPException(
            status_code=403,
            detail="Permission requise: can_edit_metadata"
        )

    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Tâche non trouvée")

    if job.get("status") not in METADATA_ALLOWED_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Modification impossible: statut {job.get('status')} non autorisé"
        )

    # Préparer les modifications
    changes = {}
    if req.cadreur and req.cadreur != job.get("cadreur"):
        changes["cadreur"] = req.cadreur
    if req.camera and req.camera != job.get("camera"):
        changes["camera"] = req.camera
    if req.shoot_date and req.shoot_date != job.get("shoot_date"):
        changes["shoot_date"] = req.shoot_date

    if not changes:
        return {
            "has_changes": False,
            "message": "Aucune modification détectée"
        }

    # Prévisualiser
    try:
        preview = preview_update(
            job=job,
            new_cadreur=changes.get("cadreur"),
            new_camera=changes.get("camera"),
            new_shoot_date=changes.get("shoot_date")
        )
        # Retourner directement le résultat de preview_update
        # qui contient: valid, changes, current_path, new_path, files_count, total_size_human
        return preview
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
