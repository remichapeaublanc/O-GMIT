"""
Routes Admin - O-GMIT API v10.17
Endpoints d'administration (backup, nettoyage, tokens)
"""
import logging
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, status

from auth import verify_token, reload_tokens, check_permission
from state import (
    trigger_manual_backup,
    archive_old_jobs,
    archive_specific_job,
    clean_inactive_agents,
    unarchive_all_jobs
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.post("/backup")
def admin_backup(token_info: Dict = Depends(verify_token)):
    """Déclenche un backup manuel de l'état."""
    logger.info(f"Admin backup triggered by {token_info['name']}")
    success = trigger_manual_backup(label="web_admin")
    if success:
        return {"status": "success", "message": "Backup effectué"}
    else:
        raise HTTPException(status_code=500, detail="Backup failed")


@router.post("/clean")
def admin_clean_history(
    hours: int = 24,
    force_all: bool = False,
    token_info: Dict = Depends(verify_token)
):
    """Archive les anciens jobs terminés."""
    logger.info(f"Admin clean triggered by {token_info['name']}")
    count = archive_old_jobs(hours, force_all_success=force_all)
    return {"status": "success", "archived_count": count}


@router.post("/archive/{job_id}")
def admin_archive_job_endpoint(job_id: str, token_info: Dict = Depends(verify_token)):
    """Archive un job spécifique."""
    logger.info(f"Admin archive job {job_id} by {token_info['name']}")
    success = archive_specific_job(job_id)
    if success:
        return {"status": "success"}
    raise HTTPException(status_code=404, detail="Job not found")


@router.post("/clean_agents")
def admin_clean_agents(timeout: int = 3600, token_info: Dict = Depends(verify_token)):
    """
    Nettoie les agents inactifs.
    Par défaut: 3600s = 1 heure.
    """
    logger.info(f"Admin clean agents triggered by {token_info['name']} (timeout={timeout}s)")
    count = clean_inactive_agents(timeout_seconds=timeout)
    return {"status": "success", "cleaned_count": count}


@router.post("/unarchive")
def admin_unarchive_all(token_info: Dict = Depends(verify_token)):
    """
    DÉVELOPPEMENT UNIQUEMENT.
    Remet visible: true sur tous les jobs masqués.
    """
    logger.info(f"Admin unarchive all triggered by {token_info['name']} (DEV)")
    count = unarchive_all_jobs()
    return {"status": "success", "unarchived_count": count}


@router.post("/reload-tokens")
def api_reload_tokens(token_info: Dict = Depends(verify_token)):
    """
    Recharge les tokens depuis tokens.yaml sans redémarrer le serveur.
    Requires: Permission can_reload_config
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
