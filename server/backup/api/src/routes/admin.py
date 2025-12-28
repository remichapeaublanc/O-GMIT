"""
Routes Admin - O-GMIT API v10.17.9
Endpoints d'administration (backup, nettoyage, tokens, logs)

v10.17.9: Notification B2 via EventBus lors d'archivage/suppression
v10.17.8: Ajout endpoint /api/admin/logs pour lecture des logs API
"""
import os
import sys
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks

from auth import verify_token, reload_tokens, check_permission

# =============================================================================
# EVENTBUS INTEGRATION (v10.17.9)
# =============================================================================
_eventbus_available = False
_eventbus = None

def _init_eventbus():
    """Initialise l'EventBus si disponible."""
    global _eventbus_available, _eventbus

    shared_path = "/app/mnt_shared"
    if shared_path not in sys.path:
        sys.path.insert(0, shared_path)

    try:
        from messaging import get_event_bus
        _eventbus = get_event_bus()
        _eventbus_available = True
        logging.getLogger(__name__).info("EventBus initialisé pour notifications B2 (admin)")
    except ImportError as e:
        logging.getLogger(__name__).warning(f"Module messaging non disponible: {e}")
        _eventbus_available = False
    except Exception as e:
        logging.getLogger(__name__).error(f"Erreur init EventBus: {e}")
        _eventbus_available = False

# Initialiser au chargement du module
_init_eventbus()

# BLOC-01: Import SSE pour broadcast après block/unblock
try:
    from sse_manager import get_sse_manager, EventType
    SSE_AVAILABLE = True
except ImportError:
    SSE_AVAILABLE = False
    get_sse_manager = None

from state import (
    trigger_manual_backup,
    archive_old_jobs,
    archive_specific_job,
    clean_inactive_agents,
    unarchive_all_jobs,
    unarchive_specific_job,
    delete_job_permanently,
    add_history_entry  # v11.2: Traçabilité
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.post("/backup")
def admin_backup(token_info: Dict = Depends(verify_token)):
    """Déclenche un backup manuel de l'état."""
    # v12.7.0: SEC - Vérification permission admin
    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté un backup sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour effectuer un backup"
        )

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
    # v12.7.0: SEC - Vérification permission admin
    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté un nettoyage sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour archiver les jobs"
        )

    logger.info(f"Admin clean triggered by {token_info['name']}")
    count = archive_old_jobs(hours, force_all_success=force_all)
    return {"status": "success", "archived_count": count}


@router.post("/archive/{job_id}")
def admin_archive_job_endpoint(job_id: str, token_info: Dict = Depends(verify_token)):
    """Archive un job spécifique."""
    # v12.7.0: SEC - Vérification permission admin
    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté d'archiver {job_id} sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour archiver un job"
        )

    logger.info(f"Admin archive job {job_id} by {token_info['name']}")

    # v11.2: Traçabilité - Archivage
    add_history_entry(
        job_id=job_id,
        action="JOB_ARCHIVED",
        actor_type="user",
        actor_name=token_info.get("name", "Inconnu")
    )

    success = archive_specific_job(job_id)
    if success:
        # Note: L'archivage est purement cosmétique (affichage dans B1).
        # Le job et ses fichiers existent toujours, B2 doit les traiter normalement.
        # Pas de notification vers B2 pour un archivage.
        return {"status": "success"}
    raise HTTPException(status_code=404, detail="Job not found")


@router.post("/clean_agents")
def admin_clean_agents(timeout: int = 3600, token_info: Dict = Depends(verify_token)):
    """
    Nettoie les agents inactifs.
    Par défaut: 3600s = 1 heure.
    """
    # v12.7.0: SEC - Vérification permission admin
    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté de nettoyer les agents sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour nettoyer les agents"
        )

    logger.info(f"Admin clean agents triggered by {token_info['name']} (timeout={timeout}s)")
    count = clean_inactive_agents(timeout_seconds=timeout)
    return {"status": "success", "cleaned_count": count}


@router.post("/unarchive")
def admin_unarchive_all(token_info: Dict = Depends(verify_token)):
    """
    DÉVELOPPEMENT UNIQUEMENT.
    Remet visible: true sur tous les jobs masqués.
    """
    # v12.7.0: SEC - Vérification permission admin (endpoint sensible!)
    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté unarchive_all sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour dé-archiver tous les jobs"
        )

    logger.info(f"Admin unarchive all triggered by {token_info['name']} (DEV)")
    count = unarchive_all_jobs()
    return {"status": "success", "unarchived_count": count}


@router.post("/unarchive/{job_id}")
def admin_unarchive_job(job_id: str, token_info: Dict = Depends(verify_token)):
    """
    v11.0.1: Dé-archive un job spécifique.
    Remet archived: false pour faire remonter le job dans "Aujourd'hui".
    """
    # v12.7.0: SEC - Vérification permission admin
    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté de dé-archiver {job_id} sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour dé-archiver un job"
        )

    logger.info(f"🔄 Dé-archivage job {job_id} par {token_info['name']}")

    # v11.2: Traçabilité - Dé-archivage
    add_history_entry(
        job_id=job_id,
        action="JOB_UNARCHIVED",
        actor_type="user",
        actor_name=token_info.get("name", "Inconnu")
    )

    success = unarchive_specific_job(job_id)
    if success:
        return {"status": "success", "job_id": job_id, "message": "Job dé-archivé"}
    else:
        raise HTTPException(status_code=404, detail="Job non trouvé ou non archivé")


@router.delete("/job/{job_id}")
def admin_delete_job(job_id: str, token_info: Dict = Depends(verify_token)):
    """
    v10.19: Supprime définitivement un job du fichier JSON.

    ATTENTION: Action irréversible !
    À utiliser uniquement pour les jobs bloqués qui ne peuvent pas être nettoyés autrement.

    Statuts typiques pour suppression:
    - DELTA_DETECTED (bloqué en attente de décision)
    - DUPLICATE_DETECTED (bloqué en attente de décision)
    - PRESCAN_NEW (agent non connecté ou erreur)
    - PENDING (jamais démarré)

    Sécurités:
    - Requiert permission admin
    - Ne supprime PAS les fichiers sur le NAS
    - Crée un backup automatique avant suppression
    - Log complet de l'action

    Returns:
        {"status": "deleted", "job_id": str, "deleted_job": dict}
    """
    # Vérifier permission admin
    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté de supprimer un job sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour supprimer un job"
        )

    logger.warning(f"🗑️ Demande de suppression job {job_id} par {token_info['name']}")

    # v11.2: Traçabilité - Suppression définitive
    # Note: On ajoute l'entrée AVANT la suppression, car après le job n'existe plus
    add_history_entry(
        job_id=job_id,
        action="JOB_DELETED",
        actor_type="user",
        actor_name=token_info.get("name", "Inconnu"),
        details={"reason": "Suppression définitive demandée par admin"}
    )

    result = delete_job_permanently(job_id)

    if not result["success"]:
        raise HTTPException(status_code=404, detail=result["message"])

    # v10.17.9: Notifier B2 de la suppression pour synchronisation
    deleted_job = result.get("deleted_job", {})
    _notify_b2_job_event(
        "JOB_DELETED",
        job_id,
        token_info.get("name", "Inconnu"),
        extra_payload={
            "final_path": deleted_job.get("final_path") or deleted_job.get("destination_path"),
            "project_name": deleted_job.get("project_name"),
            "cadreur": deleted_job.get("cadreur"),
            "camera": deleted_job.get("camera"),
        }
    )

    return {
        "status": "deleted",
        "job_id": job_id,
        "deleted_job": result["deleted_job"],
        "message": f"Job supprimé définitivement par {token_info['name']}"
    }


@router.post("/reverify/{job_id}")
def admin_reverify_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.18.2: Re-vérifie l'intégrité d'un job depuis le NAS.

    Utile pour:
    - Jobs marqués CORRUPTED à tort (après correction de bug)
    - Vérification après réparation manuelle
    - Validation sans le manifeste source

    Scanne le dossier NAS et vérifie que tous les fichiers sont lisibles.
    """
    from routes.jobs_verify import reverify_from_nas
    from state import get_job

    logger.info(f"🔄 Admin reverify job {job_id} by {token_info['name']}")

    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Vérifier que le job a un chemin final
    final_path = job.get("final_path") or job.get("destination_path")
    if not final_path:
        raise HTTPException(status_code=400, detail="Job sans chemin de destination")

    # Lancer la re-vérification en arrière-plan
    background_tasks.add_task(reverify_from_nas, job_id)

    return {
        "status": "reverify_started",
        "job_id": job_id,
        "message": f"Re-vérification lancée pour {final_path}"
    }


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


# ============================================================
# ENDPOINT LOGS (v10.17.8)
# ============================================================

DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
LOG_FILE = os.path.join(DATA_DIR, "api.log")


@router.get("/logs")
def api_get_logs(
    lines: int = Query(default=100, ge=1, le=1000, description="Nombre de lignes à retourner"),
    level: Optional[str] = Query(default=None, description="Filtrer par niveau (INFO, WARNING, ERROR)"),
    search: Optional[str] = Query(default=None, description="Rechercher dans les logs"),
    token_info: Dict = Depends(verify_token)
):
    """
    v10.17.8: Retourne les dernières lignes du fichier de logs API.

    - lines: Nombre de lignes (défaut 100, max 1000)
    - level: Filtrer par niveau (INFO, WARNING, ERROR, DEBUG)
    - search: Rechercher une chaîne dans les logs

    Requires: Permission can_view_debug (admin)
    """
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    if not os.path.exists(LOG_FILE):
        return {
            "status": "ok",
            "lines": [],
            "total_lines": 0,
            "message": "Fichier de logs non encore créé"
        }

    try:
        # Lire le fichier de logs
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            all_lines = f.readlines()

        # Filtrer par niveau si demandé
        if level:
            level_upper = level.upper()
            all_lines = [l for l in all_lines if f" - {level_upper} - " in l]

        # Filtrer par recherche si demandé
        if search:
            search_lower = search.lower()
            all_lines = [l for l in all_lines if search_lower in l.lower()]

        # Prendre les N dernières lignes
        result_lines = all_lines[-lines:]

        return {
            "status": "ok",
            "lines": [l.rstrip() for l in result_lines],
            "total_lines": len(all_lines),
            "returned_lines": len(result_lines),
            "log_file": LOG_FILE
        }

    except Exception as e:
        logger.error(f"Erreur lecture logs: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lecture fichier logs: {str(e)}"
        )


@router.get("/logs/files")
def api_list_log_files(token_info: Dict = Depends(verify_token)):
    """
    v10.17.8: Liste les fichiers de logs disponibles (avec rotation).
    """
    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    log_files = []
    base_name = LOG_FILE

    # Fichier principal
    if os.path.exists(base_name):
        log_files.append({
            "name": os.path.basename(base_name),
            "path": base_name,
            "size_bytes": os.path.getsize(base_name),
            "size_human": _format_size(os.path.getsize(base_name))
        })

    # Fichiers de rotation (.1, .2, .3)
    for i in range(1, 4):
        rotated = f"{base_name}.{i}"
        if os.path.exists(rotated):
            log_files.append({
                "name": os.path.basename(rotated),
                "path": rotated,
                "size_bytes": os.path.getsize(rotated),
                "size_human": _format_size(os.path.getsize(rotated))
            })

    return {
        "status": "ok",
        "files": log_files,
        "total_size_human": _format_size(sum(f["size_bytes"] for f in log_files))
    }


# ============================================================
# ENDPOINTS BLOCAGE DE DEVICES (v11.5.2)
# ============================================================

from pydantic import BaseModel


class BlockDeviceRequest(BaseModel):
    """Requête pour bloquer un device."""
    device_id: str
    local_ip: Optional[str] = None
    reason: Optional[str] = "Bloqué par l'administrateur"


@router.post("/devices/block")
def admin_block_device(
    req: BlockDeviceRequest,
    token_info: Dict = Depends(verify_token)
):
    """
    v11.5.2: Bloque un device (PWA ou macOS) pour empêcher les uploads futurs.

    Utilisation:
    - Bloquer un utilisateur abusif
    - Bloquer un device compromis
    - Option "nucléaire" pour admin

    Le device_id peut être:
    - Pour PWA: device_id (fingerprint du navigateur)
    - Pour macOS: session_id ou agent_id

    Requires: Permission can_reload_config (admin)
    """
    from blocked_devices import block_device

    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté de bloquer un device sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour bloquer un device"
        )

    logger.warning(f"🚫 Blocage device {req.device_id} par {token_info['name']}")

    try:
        block_device(
            device_id=req.device_id,
            local_ip=req.local_ip,
            reason=req.reason,
            blocked_by=token_info.get("name", "Inconnu")
        )

        # BLOC-01: Notifier le Dashboard via SSE pour refresh des icônes
        if SSE_AVAILABLE and get_sse_manager:
            try:
                manager = get_sse_manager()
                manager.broadcast_sync(
                    EventType.ADMIN_EVENT,
                    {"action": "device_blocked", "device_id": req.device_id}
                )
            except Exception as e:
                logger.debug(f"SSE broadcast error (non-bloquant): {e}")

        return {
            "status": "blocked",
            "device_id": req.device_id,
            "reason": req.reason,
            "blocked_by": token_info["name"],
            "message": f"Device {req.device_id} bloqué avec succès"
        }

    except Exception as e:
        logger.error(f"❌ Erreur blocage device: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur lors du blocage: {str(e)}")


@router.post("/devices/unblock/{device_id}")
def admin_unblock_device(
    device_id: str,
    token_info: Dict = Depends(verify_token)
):
    """
    v11.5.2: Débloque un device précédemment bloqué.

    Requires: Permission can_reload_config (admin)
    """
    from blocked_devices import unblock_device

    if not check_permission(token_info, "can_reload_config"):
        logger.warning(f"❌ {token_info['name']} a tenté de débloquer un device sans permission")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission admin requise pour débloquer un device"
        )

    logger.info(f"✅ Déblocage device {device_id} par {token_info['name']}")

    try:
        success = unblock_device(device_id, unblocked_by=token_info.get("name", "Inconnu"))

        if not success:
            raise HTTPException(status_code=404, detail="Device non trouvé dans la liste des bloqués")

        # BLOC-01: Notifier le Dashboard via SSE pour refresh des icônes
        if SSE_AVAILABLE and get_sse_manager:
            try:
                manager = get_sse_manager()
                manager.broadcast_sync(
                    EventType.ADMIN_EVENT,
                    {"action": "device_unblocked", "device_id": device_id}
                )
            except Exception as e:
                logger.debug(f"SSE broadcast error (non-bloquant): {e}")

        return {
            "status": "unblocked",
            "device_id": device_id,
            "unblocked_by": token_info["name"],
            "message": f"Device {device_id} débloqué avec succès"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Erreur déblocage device: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur lors du déblocage: {str(e)}")


@router.get("/devices/blocked")
def admin_list_blocked_devices(token_info: Dict = Depends(verify_token)):
    """
    v11.5.2: Liste tous les devices bloqués.

    Requires: Permission can_view_debug (admin)
    """
    from blocked_devices import get_all_blocked

    if not check_permission(token_info, "can_view_debug"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission requise: can_view_debug"
        )

    try:
        blocked_devices = get_all_blocked()

        return {
            "status": "ok",
            "blocked_devices": blocked_devices,
            "total_blocked": len(blocked_devices)
        }

    except Exception as e:
        logger.error(f"❌ Erreur listage devices bloqués: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur lors de la récupération: {str(e)}")


def _format_size(size_bytes: int) -> str:
    """Formate une taille en bytes en format lisible."""
    if size_bytes < 1024:
        return f"{size_bytes} o"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} Ko"
    else:
        return f"{size_bytes / (1024 * 1024):.1f} Mo"


# =============================================================================
# HELPER: NOTIFICATION B2 (v10.17.9)
# =============================================================================

def _notify_b2_job_event(
    event_type: str,
    job_id: str,
    actor: str,
    extra_payload: Optional[Dict] = None
) -> None:
    """
    Notifie B2 d'un événement sur un job via EventBus.

    Note: JOB_ARCHIVED n'est PAS notifié (archivage = affichage seulement dans B1,
    le job existe toujours et B2 doit le traiter normalement).

    Args:
        event_type: Type d'événement (JOB_DELETED, JOB_PATH_CHANGED)
        job_id: ID du job concerné
        actor: Nom de l'utilisateur qui a effectué l'action
        extra_payload: Données supplémentaires (optionnel)
    """
    if not _eventbus_available or not _eventbus:
        logger.debug(f"EventBus non disponible, notification B2 ignorée: {event_type}")
        return

    try:
        from messaging import EventType as MsgEventType, EventSource

        # Mapper le type d'événement
        # Note: JOB_ARCHIVED n'est PAS notifié à B2 (archivage = affichage seulement)
        event_type_map = {
            "JOB_DELETED": MsgEventType.JOB_DELETED,
            "JOB_PATH_CHANGED": MsgEventType.JOB_PATH_CHANGED,
        }

        msg_event_type = event_type_map.get(event_type)
        if not msg_event_type:
            logger.warning(f"Type d'événement inconnu: {event_type}")
            return

        # Construire le payload
        payload = {
            "job_id": job_id,
            "event": event_type,
            "actor": actor,
        }
        if extra_payload:
            payload.update(extra_payload)

        # URL du webhook B2
        prep_webhook_url = os.environ.get(
            "PREP_WEBHOOK_URL",
            "http://ogmit-prep-api:9002/api/webhook/events"
        )

        # Publier l'événement
        event_id = _eventbus.publish(
            event_type=msg_event_type,
            source=EventSource.B1_BACKUP,
            target=EventSource.B2_PREP,
            payload=payload,
            target_url=prep_webhook_url,
        )

        logger.info(
            f"[Job {job_id}] Événement {event_type} publié vers B2 "
            f"(event_id={event_id[:8]}...)"
        )

    except Exception as e:
        logger.warning(f"Erreur notification B2 pour {event_type}: {e}")
