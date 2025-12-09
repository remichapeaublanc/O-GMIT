"""
Routes Cards - O-GMIT API v10.18
Registre des cartes pour détection de doublons

v10.18: Logs unifiés pour identification et enregistrement cartes

v10.17.8: Cache _available_cards persistant
- Sauvegarde/chargement automatique depuis available_cards.json
- Survit aux redémarrages de l'API

v10.17.1: Intégration du système SQLite (card_identity.py + files_index.py)
- /api/cards/identify utilise maintenant card_identity.identify_card()
- Support du seuil 1% pour éviter les faux positifs
- Détection RESUMABLE via find_failed_job_for_card()
- Double enregistrement JSON + SQLite pour compatibilité
"""
import os
import json
import logging
from typing import Dict, Optional, List, Any

from fastapi import APIRouter, Depends, HTTPException, status

from auth import verify_token, check_permission
from unified_logs import log as unified_log

# ============================================================
# v12.4: MIGRATION card_registry.py → files_index.py
# ============================================================
# ANCIEN CODE (commenté pour rollback si nécessaire):
# from card_registry import (
#     cleanup_old_entries as cleanup_card_registry,
#     compute_card_signature  # Utilisé comme fallback pour générer une signature
# )
#
# ROLLBACK: Décommenter les lignes ci-dessus et commenter la ligne ci-dessous
# ============================================================

# Nouveau système SQLite v10.15 (prioritaire pour identification)
from card_identity import identify_card, register_completed_card, CardStatus
import files_index

# v12.4: compute_card_signature migré dans files_index.py
from files_index import compute_card_signature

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

# v10.17.8: Cache persistant des cartes disponibles
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
AVAILABLE_CARDS_FILE = os.path.join(DATA_DIR, "available_cards.json")

_available_cards: Dict[str, Dict[str, Any]] = {}


def _load_available_cards():
    """Charge le cache depuis le fichier JSON au démarrage."""
    global _available_cards
    if os.path.exists(AVAILABLE_CARDS_FILE):
        try:
            with open(AVAILABLE_CARDS_FILE, "r", encoding="utf-8") as f:
                _available_cards = json.load(f)
            logger.info(f"Cache cartes chargé: {len(_available_cards)} entrée(s)")
        except Exception as e:
            logger.warning(f"Erreur chargement cache cartes: {e}")
            _available_cards = {}


def _save_available_cards():
    """Sauvegarde le cache dans le fichier JSON."""
    try:
        with open(AVAILABLE_CARDS_FILE, "w", encoding="utf-8") as f:
            json.dump(_available_cards, f, indent=2, ensure_ascii=False)
        logger.debug(f"Cache cartes sauvegardé: {len(_available_cards)} entrée(s)")
    except Exception as e:
        logger.error(f"Erreur sauvegarde cache cartes: {e}")


# Charger le cache au démarrage du module
_load_available_cards()


# ============================================================
# ENDPOINTS DÉPRÉCIÉS v12.3
# Ces endpoints utilisaient le système JSON (card_registry)
# qui a été supprimé au profit de SQLite (files_index)
# ============================================================

@router.post("/check-v2")
def api_check_card_v2(req: CardCheckRequest, token_info: Dict = Depends(verify_token)):
    """
    DÉPRÉCIÉ v12.3: Utilisez /api/cards/identify à la place.

    Cet endpoint retourne toujours NEW pour compatibilité.
    """
    logger.warning(f"⚠️ Endpoint déprécié /check-v2 appelé par {token_info['name']}")
    return {
        "status": "NEW",
        "deprecated": True,
        "message": "Utilisez /api/cards/identify à la place"
    }


@router.post("/register")
def api_register_card(req: CardRegisterRequest, token_info: Dict = Depends(verify_token)):
    """
    DÉPRÉCIÉ v12.3: Utilisez /api/cards/register-v2 à la place.

    Cet endpoint redirige vers register-v2.
    """
    logger.warning(f"⚠️ Endpoint déprécié /register appelé par {token_info['name']}")

    # Redirection vers register-v2 via l'appel SQLite
    try:
        success = register_completed_card(
            card_id=req.signature,
            files=req.files,
            metadata={
                "project_name": req.project_name,
                "cadreur": req.cadreur,
                "camera": req.camera,
                "shoot_date": req.shoot_date,
                "source": "pwa"
            }
        )
        if success:
            return {"status": "success", "signature": req.signature, "migrated_to": "register-v2"}
        else:
            raise HTTPException(status_code=500, detail="Erreur enregistrement carte")
    except Exception as e:
        logger.error(f"Erreur migration /register -> /register-v2: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/update-status")
def api_update_card_status(
    signature: str,
    new_status: str,
    job_id: Optional[str] = None,
    token_info: Dict = Depends(verify_token)
):
    """
    DÉPRÉCIÉ v12.3: Non supporté avec SQLite.

    Retourne une erreur indiquant que l'endpoint n'est plus disponible.
    """
    logger.warning(f"⚠️ Endpoint déprécié /update-status appelé par {token_info['name']}")
    raise HTTPException(
        status_code=410,  # Gone
        detail="Endpoint déprécié v12.3 - Le système JSON a été supprimé"
    )


@router.get("/stats")
def api_get_card_stats(token_info: Dict = Depends(verify_token)):
    """v12.3: Retourne les statistiques du système SQLite."""
    try:
        sqlite_stats = files_index.get_index_stats()
    except Exception as e:
        sqlite_stats = {"error": str(e)}

    return {
        "sqlite_index": sqlite_stats,
        "version": "v12.3"
    }


# ============================================================
# v12.4: ENDPOINT DÉSACTIVÉ - card_registry.py déprécié
# ============================================================
# Cet endpoint nettoyait le fichier JSON card_hashes.json qui n'est
# plus utilisé depuis la migration vers SQLite (files_index.py).
# Le nettoyage SQLite est automatique via files_index.cleanup_old_entries()
#
# ROLLBACK: Décommenter le code ci-dessous ET réactiver l'import
# cleanup_old_entries dans la section imports en haut du fichier
# ============================================================
#
# @router.post("/cleanup")
# def api_cleanup_card_registry(token_info: Dict = Depends(verify_token)):
#     """
#     Force le nettoyage des anciennes entrées du registre.
#     Requires: Permission can_reload_config
#     """
#     if not check_permission(token_info, "can_reload_config"):
#         raise HTTPException(
#             status_code=status.HTTP_403_FORBIDDEN,
#             detail="Permission requise: can_reload_config"
#         )
#
#     removed = cleanup_card_registry()
#     return {"status": "success", "removed_count": removed}
#
# ============================================================


# ============================================================
# ENDPOINTS v10.15+ POUR AGENT MACOS
# ============================================================

@router.post("/identify")
def api_identify_card(
    req: CardIdentifyRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.17.1: Identifie une carte via card_identity.py (SQLite).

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
    files = req.files or []
    project_name = req.project_name or "UNKNOWN"
    signature = req.signature
    source = getattr(req, 'source', 'agent')

    logger.info(f"🔍 Identification carte par {token_info['name']}: {len(files)} fichiers, projet: {project_name} (source: {source})")
    logger.info(f"🔑 Signature reçue: {signature[:32] if signature else 'None'}...")

    # v10.17.1: Utiliser le nouveau système card_identity.py (SQLite)
    # Il gère automatiquement la détection RESUMABLE via find_failed_job_for_card
    try:
        result = identify_card(
            files=files,
            project_name=project_name,
            source=source,
            check_resumable=True,
            signature=signature
        )

        # Convertir le résultat en format API attendu par l'agent
        response = {
            "status": result.status.value,
            "new_files_count": result.new_count,
            "existing_files_count": result.existing_count,
            "user_message": result.user_message,
            "anchor_hash": result.anchor_hash,
            "check_time_ms": result.check_time_ms
        }

        # Déterminer prompt_required selon le statut
        if result.status == CardStatus.NEW:
            response["prompt_required"] = False
            response["new_files"] = result.new_files or files
        elif result.status == CardStatus.EXACT_MATCH:
            response["prompt_required"] = True
            response["previous_card"] = result.previous_card
            response["new_files"] = []
        elif result.status == CardStatus.PARTIAL_MATCH:
            response["prompt_required"] = True
            response["new_files"] = result.new_files or []
        elif result.status == CardStatus.RESUMABLE:
            response["prompt_required"] = True
            response["new_files"] = result.new_files or files
            # Format failed_job pour compatibilité agent macOS
            if result.previous_card:
                job_id = result.previous_card.get("job_id") or result.card_id
                final_path = result.previous_card.get("final_path")
                progress = result.previous_card.get("progress", 0)

                logger.info(f"🔍 RESUMABLE - job_id: {job_id}, final_path: {final_path}, progress: {progress}%")

                # v10.17.2: Envoyer BOTH formats pour compatibilité agent macOS
                # L'agent lit "previous_card" avec "job_id" et "final_path"
                # v11.3.5: Ajouter upload_id pour la PWA
                upload_id = result.previous_card.get("upload_id")
                response["previous_card"] = {
                    "job_id": job_id,
                    "upload_id": upload_id,  # v11.3.5: Nécessaire pour reprise PWA
                    "project_name": result.previous_card.get("project_name"),
                    "cadreur": result.previous_card.get("cadreur"),
                    "camera": result.previous_card.get("camera"),
                    "status": result.previous_card.get("status", "FAILED"),
                    "final_path": final_path,
                    "error_message": result.previous_card.get("error_message", ""),
                    "progress": progress
                }
                # Aussi envoyer previous_path directement pour compatibilité
                response["previous_path"] = final_path

                # Format legacy "failed_job" (pour ancienne version de l'agent)
                response["failed_job"] = {
                    "id": job_id,
                    "status": result.previous_card.get("status", "FAILED"),
                    "project_name": result.previous_card.get("project_name"),
                    "cadreur": result.previous_card.get("cadreur"),
                    "camera": result.previous_card.get("camera"),
                    "destination_path": final_path,
                    "error_message": result.previous_card.get("error_message", "")
                }

        logger.info(f"✅ Identification: {result.status.value} ({result.check_time_ms:.1f}ms) - "
                   f"{response.get('existing_files_count')} existants, {response.get('new_files_count')} nouveaux")

        # v10.18: Log unifié pour identification de carte
        unified_log(
            level="INFO",
            source="api",
            message=f"Carte identifiée: {result.status.value} ({len(files)} fichiers)",
            actor=token_info.get("name"),
            category="card",
            details={
                "status": result.status.value,
                "total_files": len(files),
                "existing_files": response.get('existing_files_count', 0),
                "new_files": response.get('new_files_count', 0),
                "project": project_name
            }
        )
        return response

    except Exception as e:
        # v12.3: Plus de fallback JSON - erreur claire pour debugging
        logger.error(f"❌ Erreur identification carte (SQLite): {e}")

        # Tentative de récupération minimale via check_duplicate_signature (state.py)
        # pour les jobs RESUMABLE uniquement
        RESUMABLE_STATUSES = ["FAILED", "TRANSFER_ERROR", "CORRUPTED", "CANCELLED"]
        if signature:
            try:
                existing_job = check_duplicate_signature(signature, exclude_job_id=None)
                if existing_job and existing_job.get("status") in RESUMABLE_STATUSES:
                    logger.info(f"🔄 Job RESUMABLE trouvé via state.py: {existing_job.get('id')}")
                    return {
                        "status": "RESUMABLE",
                        "failed_job": {
                            "id": existing_job.get("id"),
                            "status": existing_job.get("status"),
                            "project_name": existing_job.get("project_name"),
                            "cadreur": existing_job.get("cadreur"),
                            "camera": existing_job.get("camera"),
                            "destination_path": existing_job.get("destination_path"),
                            "error_message": existing_job.get("error_message")
                        },
                        "user_message": f"Reprise possible ({existing_job.get('status')})",
                        "prompt_required": True,
                        "new_files": files,
                        "new_files_count": len(files)
                    }
            except Exception as e2:
                logger.warning(f"⚠️ Erreur vérification RESUMABLE: {e2}")

        # v12.3: En cas d'erreur SQLite, traiter comme nouvelle carte (sécurité)
        # L'utilisateur pourra toujours détecter un doublon au moment de l'enregistrement
        logger.warning(f"⚠️ Fallback: carte traitée comme NEW suite à erreur SQLite")
        return {
            "status": "NEW",
            "new_files": files,
            "new_files_count": len(files),
            "existing_files_count": 0,
            "user_message": "Nouvelle carte (erreur identification - traitement par défaut)",
            "prompt_required": False,
            "error": str(e)
        }


@router.post("/register-v2")
def api_register_card_v2(
    req: CardRegisterV2Request,
    token_info: Dict = Depends(verify_token)
):
    """
    v12.3: Enregistre une carte après transfert réussi.

    Enregistrement unique dans SQLite (système JSON supprimé).
    """
    card_id = req.card_id
    files = req.files
    project_name = req.project_name or "UNKNOWN"
    cadreur = req.cadreur or "UNKNOWN"
    camera = req.camera or "UNKNOWN"
    shoot_date = req.shoot_date or "UNKNOWN"
    source = req.source or "agent"

    logger.info(f"📝 Enregistrement carte v2 par {token_info['name']}: {len(files or [])} fichiers")

    if not files:
        raise HTTPException(status_code=400, detail="Liste de fichiers requise")

    # Calculer la signature si card_id non fourni
    signature = card_id
    if not signature:
        signature = compute_card_signature(files)

    # v12.3: Enregistrement unique dans SQLite (JSON supprimé)
    try:
        success_sqlite = register_completed_card(
            card_id=signature,
            files=files,
            metadata={
                "project_name": project_name,
                "cadreur": cadreur,
                "camera": camera,
                "shoot_date": shoot_date,
                "source": source
            }
        )
        if success_sqlite:
            logger.info(f"✅ Carte enregistrée dans SQLite: {signature[:16]}...")
            # v10.18: Log unifié pour enregistrement carte
            unified_log(
                level="INFO",
                source="api",
                message=f"Carte enregistrée: {len(files)} fichiers indexés ({project_name}/{cadreur})",
                actor=token_info.get("name"),
                category="card",
                details={
                    "files_count": len(files),
                    "project": project_name,
                    "cadreur": cadreur,
                    "camera": camera
                }
            )
            return {
                "status": "success",
                "signature": signature,
                "files_indexed": len(files)
            }
        else:
            raise HTTPException(status_code=500, detail="Erreur enregistrement SQLite")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erreur enregistrement carte: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur enregistrement carte: {str(e)}")


@router.post("/notify-available")
def api_notify_card_available(
    req: CardNotifyAvailableRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.15.4: Notification qu'une carte scannée est disponible.
    v10.17.4: Enrichissement des données pour DUPLICATE (job original).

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
    failed_job_progress = req.failed_job_progress
    new_files_count = req.new_files_count
    existing_files_count = req.existing_files_count  # v10.17.4
    previous_card_id = req.previous_card_id

    logger.info(f"Carte disponible: {agent_id} - {mountpoint} ({card_status})")
    logger.debug(f"notify-available: status={card_status}, "
                f"new_files={new_files_count}, existing_files={existing_files_count}, "
                f"failed_job_id={failed_job_id}")

    key = f"{agent_id}:{mountpoint}"
    card_data = {
        "agent_id": agent_id,
        "mountpoint": mountpoint,
        "status": card_status,
        "signature": signature,
        "total_files": total_files,
        "total_size": total_size,
        "failed_job_id": failed_job_id,
        "failed_job_path": failed_job_path,
        "failed_job_progress": failed_job_progress,
        "new_files_count": new_files_count,
        "existing_files_count": existing_files_count,  # v10.17.4
        "previous_card_id": previous_card_id,
        "notified_at": __import__("time").time()
    }

    # v10.17.4: Pour DUPLICATE, utiliser les métadonnées envoyées par l'agent
    if card_status == "DUPLICATE":
        card_data["original_job"] = {
            "id": previous_card_id,
            "project_name": req.previous_job_project,
            "cadreur": req.previous_job_cadreur,
            "camera": req.previous_job_camera,
            "shoot_date": req.previous_job_date,
            "final_path": req.previous_job_path
        }
        # Si on a le job_id, essayer de récupérer le final_path depuis le job
        if previous_card_id:
            from state import get_job
            original_job = get_job(previous_card_id)
            if original_job:
                card_data["original_job"]["status"] = original_job.get("status")
                card_data["original_job"]["final_path"] = original_job.get("final_path")
                logger.info(f"📋 DUPLICATE: job {previous_card_id} ({original_job.get('status')})")
            else:
                logger.info(f"📋 DUPLICATE: métadonnées depuis agent (job {previous_card_id} non trouvé)")

    _available_cards[key] = card_data
    _save_available_cards()  # v10.17.8: Persistance
    logger.debug(f"Carte stockée: {key} -> {card_status} (total: {len(_available_cards)})")

    # v10.19.6: Pour FAILED_JOB_FOUND (carte avec job FAILED/CORRUPTED associé),
    # ajouter source_card_available au job sans changer son statut
    # Le job reste FAILED/CORRUPTED jusqu'à correction effective (Règle N°2)
    # Note: RESUME_AVAILABLE/REPAIR_AVAILABLE sont legacy, on accepte aussi pour rétrocompat
    if card_status in ("FAILED_JOB_FOUND", "RESUME_AVAILABLE", "REPAIR_AVAILABLE") and failed_job_id:
        from state import update_job_status, get_job
        job = get_job(failed_job_id)
        if job:
            update_job_status(failed_job_id, {
                "source_card_available": True,
                "source_card_agent_id": agent_id,
                "source_card_mountpoint": mountpoint
            })
            logger.info(f"📎 Job {failed_job_id}: source_card_available=True (carte {mountpoint})")

    return {"status": "ok", "message": f"Carte {mountpoint} enregistrée"}


@router.post("/notify-removed")
def api_notify_card_removed(
    req: CardNotifyRemovedRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.15.4: Notification qu'une carte a été retirée.
    v10.19.6: Retire le flag source_card_available du job associé (le statut ne change pas).
    """
    agent_id = req.agent_id
    mountpoint = req.mountpoint

    logger.info(f"Carte retirée: {agent_id} - {mountpoint}")

    key = f"{agent_id}:{mountpoint}"
    card_info = _available_cards.get(key)

    if card_info:
        # v10.19.2: Retirer source_card_available du job (la carte n'est plus disponible)
        failed_job_id = card_info.get("failed_job_id")
        if failed_job_id:
            from state import get_job, update_job_status

            current_job = get_job(failed_job_id)
            if current_job:
                current_status = current_job.get("status", "")
                SUCCESS_STATUSES = {"VERIFIED_OK", "EJECTED", "COMPLETED", "RUNNING"}

                if current_status not in SUCCESS_STATUSES:
                    # v10.19.2: Ne plus changer le statut, juste retirer source_card_available
                    update_job_status(failed_job_id, {
                        "source_card_available": False,
                        "source_card_agent_id": None,
                        "source_card_mountpoint": None
                    })
                    logger.info(f"📎 Job {failed_job_id}: source_card_available=False (carte retirée)")

        del _available_cards[key]
        _save_available_cards()  # v10.17.8: Persistance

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
    if to_remove:
        for k in to_remove:
            logger.debug(f"Carte expirée supprimée: {k}")
            del _available_cards[k]
        _save_available_cards()  # v10.17.8: Persistance après nettoyage

    cards_list = list(_available_cards.values())
    logger.debug(f"/cards/available: {len(cards_list)} carte(s) pour {token_info['name']}")

    return {
        "status": "ok",
        "cards": cards_list
    }
