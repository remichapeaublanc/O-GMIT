"""
Routes Cards - O-GMIT API v10.17
Registre des cartes pour détection de doublons
"""
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from auth import verify_token, check_permission
from card_registry import (
    check_card,
    register_card,
    update_card_status,
    cleanup_old_entries as cleanup_card_registry,
    get_registry_stats
)
from models import CardCheckRequest, CardRegisterRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cards", tags=["Cards"])


@router.post("/check-v2")
def api_check_card_v2(req: CardCheckRequest, token_info: Dict = Depends(verify_token)):
    """
    Vérifie si une carte (ou ses fichiers) existe déjà.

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


@router.post("/register")
def api_register_card(req: CardRegisterRequest, token_info: Dict = Depends(verify_token)):
    """Enregistre une carte après upload réussi."""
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


@router.post("/update-status")
def api_update_card_status(
    signature: str,
    new_status: str,
    job_id: Optional[str] = None,
    token_info: Dict = Depends(verify_token)
):
    """Met à jour le statut d'une carte (ex: après réparation)."""
    logger.info(f"Mise à jour carte {signature[:16]}... -> {new_status} par {token_info['name']}")

    success = update_card_status(signature, new_status, job_id)

    if success:
        return {"status": "success"}
    else:
        raise HTTPException(status_code=404, detail="Carte non trouvée")


@router.get("/stats")
def api_get_card_stats(token_info: Dict = Depends(verify_token)):
    """Retourne les statistiques du registre de cartes."""
    return get_registry_stats()


@router.post("/cleanup")
def api_cleanup_card_registry(token_info: Dict = Depends(verify_token)):
    """
    Force le nettoyage des anciennes entrées du registre.
    Requires: Permission can_reload_config
    """
    if not check_permission(token_info, "can_reload_config"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_reload_config"
        )

    removed = cleanup_card_registry()
    return {"status": "success", "removed_count": removed}
