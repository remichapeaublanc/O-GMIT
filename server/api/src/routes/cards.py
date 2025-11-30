"""
Routes Cards - O-GMIT API v10.17
Registre des cartes pour détection de doublons

v10.17.1: Ajout des endpoints manquants pour l'agent macOS:
- /api/cards/identify (alias de /api/cards/check-v2)
- /api/cards/register-v2 (alias de /api/cards/register)
- /api/cards/notify-available (notification carte disponible)
- /api/cards/notify-removed (notification carte retirée)
"""
import logging
from typing import Dict, Optional, List, Any

from fastapi import APIRouter, Depends, HTTPException, status

from auth import verify_token, check_permission
from card_registry import (
    check_card,
    register_card,
    update_card_status,
    cleanup_old_entries as cleanup_card_registry,
    get_registry_stats
)
from state import check_duplicate_signature
from models import (
    CardCheckRequest,
    CardRegisterRequest,
    CardIdentifyRequest,
    CardRegisterV2Request,
    CardNotifyAvailableRequest,
    CardNotifyRemovedRequest
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cards", tags=["Cards"])

# Cache des cartes disponibles signalées par les agents
_available_cards: Dict[str, Dict[str, Any]] = {}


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


# ============================================================
# ENDPOINTS v10.15+ POUR AGENT MACOS
# ============================================================

@router.post("/identify")
def api_identify_card(
    req: CardIdentifyRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.15: Identifie une carte via sa liste de fichiers.

    Utilisé par l'agent macOS pour détecter:
    - Cartes nouvelles (NEW)
    - Cartes déjà transférées (EXACT_MATCH)
    - Cartes partiellement transférées (PARTIAL_MATCH)
    - Jobs FAILED reprenables (RESUMABLE)

    Args:
        files: Liste des fichiers avec {path, size, quick_hash/xxhash64}
        project_name: Nom du projet
        signature: Signature de la carte (optionnel, pour détecter jobs FAILED)
        source: Source de la requête ("agent" ou "pwa")

    Returns:
        {
            "status": "NEW" | "EXACT_MATCH" | "PARTIAL_MATCH" | "RESUMABLE",
            "new_files": [...] si PARTIAL_MATCH,
            "new_files_count": N,
            "existing_files_count": N,
            "user_message": "...",
            "prompt_required": bool,
            "previous_card": {...} si match existant,
            "failed_job": {...} si RESUMABLE
        }
    """
    files = req.files
    project_name = req.project_name
    signature = req.signature

    logger.info(f"Identification carte par {token_info['name']}: {len(files or [])} fichiers")

    # Si signature fournie, vérifier d'abord s'il y a un job en échec/annulé avec cette signature
    # Statuts reprenables: FAILED, TRANSFER_ERROR, CORRUPTED, CANCELLED (annulé par l'utilisateur)
    RESUMABLE_STATUSES = ["FAILED", "TRANSFER_ERROR", "CORRUPTED", "CANCELLED", "RESUME_AVAILABLE"]
    if signature:
        existing_job = check_duplicate_signature(signature, exclude_job_id=None)
        if existing_job and existing_job.get("status") in RESUMABLE_STATUSES:
            logger.info(f"Job FAILED trouvé pour signature {signature[:16]}...: {existing_job.get('id')}")
            return {
                "status": "RESUMABLE",
                "failed_job": {
                    "id": existing_job.get("id"),
                    "status": existing_job.get("status"),
                    "project_name": existing_job.get("project_name"),
                    "cadreur": existing_job.get("cadreur"),
                    "camera": existing_job.get("camera"),
                    "shoot_date": existing_job.get("shoot_date"),
                    "destination_path": existing_job.get("destination_path"),
                    "error_message": existing_job.get("error_message")
                },
                "user_message": f"Reprise possible du transfert échoué ({existing_job.get('status')})",
                "prompt_required": True,
                "new_files": files,
                "new_files_count": len(files or [])
            }

    # Sinon, utiliser le système de check_card standard
    if not files:
        return {
            "status": "NEW",
            "new_files": [],
            "new_files_count": 0,
            "user_message": "Aucun fichier à transférer"
        }

    # Construire une signature si non fournie
    if not signature:
        from card_registry import compute_card_signature
        signature = compute_card_signature(files)

    result = check_card(
        signature=signature,
        files=files,
        project_name=project_name or "UNKNOWN"
    )

    # Enrichir la réponse pour l'agent
    status_val = result.get("status", "NEW")

    if status_val == "NEW":
        return {
            "status": "NEW",
            "new_files": files,
            "new_files_count": len(files),
            "existing_files_count": 0,
            "user_message": "Nouvelle carte - transfert complet",
            "prompt_required": False
        }
    elif status_val == "EXACT_MATCH":
        return {
            "status": "EXACT_MATCH",
            "previous_card": result.get("previous_card"),
            "new_files": [],
            "new_files_count": 0,
            "existing_files_count": len(files),
            "user_message": "Carte déjà transférée intégralement",
            "prompt_required": True
        }
    elif status_val == "PARTIAL_MATCH":
        new_files = result.get("new_files", [])
        return {
            "status": "PARTIAL_MATCH",
            "new_files": new_files,
            "new_files_count": len(new_files),
            "existing_files_count": result.get("matching_files_count", 0),
            "user_message": f"{len(new_files)} nouveaux fichiers détectés",
            "prompt_required": True
        }

    return result


@router.post("/register-v2")
def api_register_card_v2(
    req: CardRegisterV2Request,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.15: Enregistre une carte après transfert réussi.

    Version améliorée de /register avec support de card_id explicite.
    """
    card_id = req.card_id
    files = req.files
    project_name = req.project_name
    cadreur = req.cadreur
    camera = req.camera
    shoot_date = req.shoot_date
    source = req.source

    logger.info(f"Enregistrement carte v2 par {token_info['name']}: {len(files or [])} fichiers")

    if not files:
        raise HTTPException(status_code=400, detail="Liste de fichiers requise")

    # Calculer la signature si card_id non fourni
    signature = card_id
    if not signature:
        from card_registry import compute_card_signature
        signature = compute_card_signature(files)

    success = register_card(
        signature=signature,
        files=files,
        project_name=project_name or "UNKNOWN",
        job_id=card_id or signature[:16],
        cadreur=cadreur or "UNKNOWN",
        camera=camera or "UNKNOWN",
        shoot_date=shoot_date or "UNKNOWN",
        status="success",
        source=source
    )

    if success:
        return {
            "status": "success",
            "signature": signature,
            "files_indexed": len(files)
        }
    else:
        raise HTTPException(status_code=500, detail="Erreur enregistrement carte")


@router.post("/notify-available")
def api_notify_card_available(
    req: CardNotifyAvailableRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.15.4: Notification qu'une carte scannée est disponible.

    Appelé par l'agent macOS après le scan automatique d'une carte.
    Le Dashboard peut utiliser cette info pour afficher les cartes disponibles.
    """
    agent_id = req.agent_id
    mountpoint = req.mountpoint
    card_status = req.status
    signature = req.signature
    total_files = req.total_files
    total_size = req.total_size
    failed_job_id = req.failed_job_id
    failed_job_path = req.failed_job_path
    new_files_count = req.new_files_count

    logger.info(f"Carte disponible: {agent_id} - {mountpoint} ({card_status})")

    key = f"{agent_id}:{mountpoint}"
    _available_cards[key] = {
        "agent_id": agent_id,
        "mountpoint": mountpoint,
        "status": card_status,
        "signature": signature,
        "total_files": total_files,
        "total_size": total_size,
        "failed_job_id": failed_job_id,
        "failed_job_path": failed_job_path,
        "new_files_count": new_files_count,
        "notified_at": __import__("time").time()
    }

    return {"status": "ok", "message": f"Carte {mountpoint} enregistrée"}


@router.post("/notify-removed")
def api_notify_card_removed(
    req: CardNotifyRemovedRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.15.4: Notification qu'une carte a été retirée.
    """
    agent_id = req.agent_id
    mountpoint = req.mountpoint

    logger.info(f"Carte retirée: {agent_id} - {mountpoint}")

    key = f"{agent_id}:{mountpoint}"
    if key in _available_cards:
        del _available_cards[key]

    return {"status": "ok"}


@router.get("/available")
def api_get_available_cards(token_info: Dict = Depends(verify_token)):
    """
    v10.15.4: Retourne la liste des cartes disponibles signalées par les agents.
    """
    # Nettoyer les entrées vieilles de plus de 5 minutes
    import time
    cutoff = time.time() - 300

    to_remove = [k for k, v in _available_cards.items() if v.get("notified_at", 0) < cutoff]
    for k in to_remove:
        del _available_cards[k]

    return {
        "status": "ok",
        "cards": list(_available_cards.values())
    }
