"""
Routes Jobs - O-GMIT API v10.19.8
Gestion des jobs de transfert (création, mise à jour, vérification)

v10.19.8: Notification B2 via EventBus lors de modification métadonnées
v10.19.7: Le serveur calcule final_path à la création du job
         Respect de ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md: "Le Serveur décide, l'Agent obéit"
"""
import os
import sys
import re
import time
import uuid
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks

# =============================================================================
# EVENTBUS INTEGRATION (v10.19.8)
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
        logging.getLogger(__name__).info("EventBus initialisé pour notifications B2 (jobs)")
    except ImportError as e:
        logging.getLogger(__name__).debug(f"Module messaging non disponible: {e}")
        _eventbus_available = False
    except Exception as e:
        logging.getLogger(__name__).error(f"Erreur init EventBus: {e}")
        _eventbus_available = False

# Initialiser au chargement du module
_init_eventbus()

# Chemin de montage NAS dans le container Docker
NAS_MOUNT_PATH = os.environ.get("NAS_MOUNT", "/app/mnt_data")

# v12.1: Import module paths pour chemins uniformes
import paths

from auth import verify_token, check_permission
from state import (
    get_job,
    add_new_job,
    update_job_status,
    check_duplicate_signature,
    update_agent_drives,
    handle_agent_disconnect,
    clear_source_card_for_old_jobs,  # v10.19.7
    add_history_entry  # v11.2: Traçabilité
)

# v11.5.3: Import validation project_name (principe "Le Serveur décide")
from upload import validate_project_name

# v11.3: Import SSE manager pour les commandes instantanées
try:
    from sse_manager import get_sse_manager, EventType
    SSE_AVAILABLE = True
except ImportError:
    SSE_AVAILABLE = False
    get_sse_manager = None
from config_lists import validate_shoot_date
from models import (
    DriveInfo,
    AgentDrivesRequest,
    AgentDisconnectRequest,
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
# v10.18: Import logs centralisés
from unified_logs import log_job, log_auth, info, warning, error

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Jobs"])


# ============================================================
# HELPERS
# ============================================================

def _calculate_final_path(
    project_name: str,
    shoot_date: str,
    cadreur: str,
    camera: str,
    drive_mountpoint: str
) -> str:
    """
    v10.19.7: Calcule le chemin final complet pour un nouveau job.

    Selon ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md (Règle N°1):
    "Le Serveur décide, l'Agent obéit."

    Le serveur calcule le chemin de destination avec incrément automatique
    si un dossier du même nom existe déjà.

    Format: {DATA_MOUNT}/{project}/RUSHES/{date}/{cadreur}/{volume}_{idx}_{camera}_{cadreur}_{date}

    Args:
        project_name: Nom du projet
        shoot_date: Date de tournage (YYYY-MM-DD)
        cadreur: Nom du cadreur
        camera: Nom de la caméra
        drive_mountpoint: Point de montage de la carte (ex: /Volumes/SD_Card)

    Returns:
        Chemin complet au format stockage (v12.1: plus de /nas/)
    """
    # Extraire le nom du volume et le nettoyer
    raw_volume_name = os.path.basename(drive_mountpoint)
    # Supprimer les suffixes numériques comme "SD_Card 1" → "SD_Card"
    match = re.match(r"^(.*?) \d+$", raw_volume_name)
    clean_vol_name = match.group(1) if match else raw_volume_name

    # Dossier parent (cadreur) - v12.2: Ajout niveau CREW pour Agent macOS
    parent_rel_path = f"{project_name}/RUSHES/{shoot_date}/CREW/{cadreur}"
    parent_local_path = os.path.join(NAS_MOUNT_PATH, parent_rel_path)

    # Template du nom de dossier final
    folder_template = f"{clean_vol_name}_{{idx:02d}}_{camera}_{cadreur}_{shoot_date}"

    # Trouver le premier index libre
    idx = 1
    while True:
        folder_name = folder_template.format(idx=idx)
        full_local_path = os.path.join(parent_local_path, folder_name)
        if not os.path.exists(full_local_path):
            # Chemin libre trouvé
            # v12.1: Utilise paths.build_final_path() au lieu de /nas/
            final_path = os.path.join(NAS_MOUNT_PATH, parent_rel_path, folder_name)
            logger.info(f"📂 final_path calculé: {final_path} (idx={idx})")
            return final_path
        idx += 1
        # Sécurité: éviter boucle infinie
        if idx > 999:
            logger.error(f"❌ Trop d'incréments pour {folder_template}")
            raise ValueError(f"Impossible de trouver un chemin libre pour {clean_vol_name}")


# ============================================================
# ENDPOINTS AGENT
# ============================================================

@router.post("/api/agent/drives")
def report_drives(req: AgentDrivesRequest, token_info: Dict = Depends(verify_token)):
    """Mise à jour des disques d'un agent."""
    logger.debug(f"Agent {req.agent_id} report drives (auth: {token_info['name']})")
    update_agent_drives(req.agent_id, [d.dict() for d in req.drives])
    return {"status": "ok"}


@router.post("/api/agent/disconnect")
def agent_disconnect(req: AgentDisconnectRequest, token_info: Dict = Depends(verify_token)):
    """
    v10.18: Notification de déconnexion propre d'un agent.

    Appelé par l'agent macOS lors de son arrêt (Ctrl+C, SIGTERM, etc.).
    Le serveur:
    - Remet tous les jobs RESUME_AVAILABLE de cet agent en FAILED
    - Supprime les heartbeats et drives de l'agent
    - Nettoie le cache des cartes disponibles

    Returns:
        {
            "status": "ok",
            "jobs_reset": N,     # Nombre de jobs RESUME_AVAILABLE → FAILED
            "agent_cleaned": bool
        }
    """
    logger.info(f"🔌 Agent {req.agent_id} signale sa déconnexion (auth: {token_info['name']})")

    # 1. Traiter la déconnexion dans state.py
    result = handle_agent_disconnect(req.agent_id)

    # 2. Nettoyer le cache des cartes disponibles pour cet agent
    try:
        from routes.cards import _available_cards, _save_available_cards
        keys_to_remove = [k for k in _available_cards if k.startswith(f"{req.agent_id}:")]
        for key in keys_to_remove:
            del _available_cards[key]
            logger.debug(f"🧹 Carte retirée du cache: {key}")
        if keys_to_remove:
            _save_available_cards()
            logger.info(f"🧹 {len(keys_to_remove)} carte(s) retirée(s) du cache disponible")
    except Exception as e:
        logger.warning(f"⚠️ Erreur nettoyage cache cartes: {e}")

    # 3. Log centralisé (utiliser info car pas de job_id spécifique)
    info("agent_macos",
         f"Agent déconnecté: {result['jobs_reset']} job(s) remis en FAILED",
         actor=token_info.get("name"),
         category="system",
         details={"agent_id": req.agent_id})

    return {
        "status": "ok",
        "jobs_reset": result["jobs_reset"],
        "agent_cleaned": result["agent_cleaned"]
    }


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

    # v11.5.3: Valider et normaliser le project_name (principe "Le Serveur décide")
    validated_project_name = validate_project_name(req.project_name)

    # Validation date
    date_validation = validate_shoot_date(req.shoot_date)
    if not date_validation["valid"]:
        raise HTTPException(status_code=400, detail=date_validation["error"])

    job_id = f"job_{int(time.time())}_{str(uuid.uuid4())[:8]}"

    new_job = req.dict()
    new_job["id"] = job_id
    # v11.5.3: Utiliser le project_name validé
    new_job["project_name"] = validated_project_name
    # v10.18.1: Stocker le nom de l'utilisateur du token pour traçabilité
    new_job["token_name"] = token_info.get("name", "Inconnu")
    # v10.19.6: Statut initial toujours PENDING
    # Selon ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md:
    # - PRESCAN_NEW n'existe pas comme statut
    # - Le flag prescan_validated indique que l'agent ne doit pas re-identifier
    # - delta_mode indique de copier uniquement les nouveaux fichiers
    new_job["status"] = "PENDING"
    # Le flag prescan_validated est déjà dans new_job via req.dict()
    # delta_mode est déjà dans new_job via req.dict()
    new_job["progress"] = 0
    new_job["speed"] = "N/A"
    new_job["eta"] = "N/A"

    # Structure canonique - dossier parent
    # v11.5.3: Utilise validated_project_name
    # v12.1: Utilise paths.build_destination_path() au lieu de /nas/
    dest_path = paths.build_destination_path(validated_project_name, req.shoot_date, req.cadreur)
    new_job["destination_path"] = dest_path

    # v10.19.7: Le serveur calcule final_path (chemin complet avec incrément)
    # Selon ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md: "Le Serveur décide, l'Agent obéit"
    # L'agent recevra ce chemin et l'utilisera directement, sans le recalculer
    try:
        final_path = _calculate_final_path(
            project_name=validated_project_name,  # v11.5.3
            shoot_date=req.shoot_date,
            cadreur=req.cadreur,
            camera=req.camera,
            drive_mountpoint=req.drive_mountpoint
        )
        new_job["final_path"] = final_path
    except Exception as e:
        logger.error(f"❌ Erreur calcul final_path: {e}")
        raise HTTPException(status_code=500, detail=f"Erreur calcul chemin destination: {e}")

    # v10.19: Récupérer total_files et total_size depuis le cache des cartes scannées
    # Ces infos viennent du manifest calculé par l'agent lors du scan de la carte
    try:
        from routes.cards import _available_cards
        card_key = f"{req.agent_id}:{req.drive_mountpoint}"
        card_info = _available_cards.get(card_key)
        if card_info:
            new_job["total_files"] = card_info.get("total_files", 0)
            new_job["total_size"] = card_info.get("total_size", 0)
            new_job["signature"] = card_info.get("signature", "")
            logger.info(f"📊 Infos manifest récupérées: {new_job['total_files']} fichiers, "
                       f"{new_job['total_size'] / 1e9:.2f} Go")
        else:
            logger.debug(f"Pas de carte dans le cache pour {card_key}")
            new_job["total_files"] = 0
            new_job["total_size"] = 0
    except Exception as e:
        logger.warning(f"Erreur récupération infos carte: {e}")
        new_job["total_files"] = 0
        new_job["total_size"] = 0

    add_new_job(new_job)
    mode_info = " (mode DELTA)" if req.delta_mode else ""
    # v10.19.7: Log avec final_path complet
    logger.info(f"🆕 Nouveau Job créé{mode_info} : {job_id} -> {final_path}")

    # v11.2: Traçabilité - Ajouter l'entrée dans l'historique du job
    add_history_entry(
        job_id=job_id,
        action="JOB_CREATED",
        actor_type="user",
        actor_name=token_info.get("name", "Inconnu"),
        details={
            "project_name": validated_project_name,  # v11.5.3
            "cadreur": req.cadreur,
            "camera": req.camera,
            "shoot_date": req.shoot_date,
            "delta_mode": req.delta_mode,
            "final_path": final_path
        }
    )

    # v10.19.7: Réinitialiser source_card_available sur les anciens jobs de cette carte
    # Évite que les anciens jobs affichent "Carte détectée" alors qu'un nouveau job est en cours
    cleared = clear_source_card_for_old_jobs(req.agent_id, req.drive_mountpoint, exclude_job_id=job_id)
    if cleared > 0:
        logger.info(f"🧹 {cleared} ancien(s) job(s) nettoyé(s) (source_card_available=false)")

    # Log dans l'historique d'activité (legacy)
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

    # v10.18: Log centralisé
    log_job(
        "INFO", source,
        f"Nouveau job créé{mode_info}: {req.project_name}/{req.cadreur}/{req.camera}",
        actor=token_info.get("name"),
        job_id=job_id,
        details={"final_path": final_path, "shoot_date": req.shoot_date}
    )

    return {"status": "created", "job_id": job_id}


@router.post("/api/jobs/claim/{job_id}")
def claim_job_endpoint(job_id: str, token_info: Dict = Depends(verify_token)):
    """Récupère les infos d'un job pour le traiter."""
    logger.debug(f"Claim job {job_id} by {token_info['name']}")
    job = get_job(job_id)
    if job:
        # v11.2: Traçabilité - Agent claim le job
        add_history_entry(
            job_id=job_id,
            action="JOB_CLAIMED",
            actor_type="agent",
            actor_name=token_info.get("name", "Inconnu"),
            details={"agent_id": job.get("agent_id")}
        )
        return {"status": "success", "job": job}
    return {"status": "not_found"}


@router.post("/api/jobs/update/{job_id}")
def update_job(
    job_id: str,
    req: JobUpdateRequest,
    background_tasks: BackgroundTasks,
    token_info: Dict = Depends(verify_token)
):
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

    # v10.17.23: Tracer qui annule le job (admin vs agent)
    # v11.2.2: TOUJOURS définir cancelled_by pour empêcher les reprises automatiques
    if req.status in ["CANCEL", "CANCELLING", "CANCELLED"]:
        # Si le token est admin (dashboard), marquer comme annulé par admin
        if token_info.get("role") == "admin":
            updates["cancelled_by"] = "admin"
            logger.info(f"🛑 Job {job_id} annulé par admin: {token_info.get('name')}")

            # v11.3: Envoyer commande SSE immédiate
            if SSE_AVAILABLE and get_sse_manager:
                try:
                    manager = get_sse_manager()
                    # Pour les jobs PWA: broadcast à tous (la PWA filtre par job_id)
                    # Pour les agents macOS: cibler l'agent spécifique
                    is_pwa_job = job.get("_pwa_upload", False)
                    agent_id = job.get("agent_id") if not is_pwa_job else None

                    manager.broadcast_sync(
                        event_type=EventType.COMMAND,
                        data={
                            "command": "CANCELLING",
                            "job_id": job_id,
                            "timestamp": time.time()
                        },
                        target_agent_id=agent_id  # None pour PWA = broadcast à tous
                    )
                    target_info = agent_id if agent_id else "tous (PWA)"
                    logger.info(f"📡 SSE: Commande CANCELLING envoyée à {target_info}")
                except Exception as e:
                    logger.debug(f"⚠️ Erreur envoi SSE: {e}")
        else:
            # v11.2.2: Même pour les agents, marquer l'annulation pour éviter les reprises auto
            updates["cancelled_by"] = token_info.get("name", "agent")
            logger.info(f"🛑 Job {job_id} annulé par: {token_info.get('name')}")

        # v11.2: Traçabilité - Annulation
        add_history_entry(
            job_id=job_id,
            action="JOB_CANCELLED",
            actor_type="user",
            actor_name=token_info.get("name", "Inconnu"),
            details={"progress": job.get("progress", 0), "previous_status": job.get("status")}
        )

    # v11.2: Traçabilité - Pause
    if req.status in ["PAUSE", "PAUSING", "PAUSED"]:
        add_history_entry(
            job_id=job_id,
            action="JOB_PAUSED",
            actor_type="user",
            actor_name=token_info.get("name", "Inconnu"),
            details={"progress": job.get("progress", 0)}
        )

        # v11.3: Envoyer commande SSE immédiate
        if SSE_AVAILABLE and get_sse_manager:
            try:
                manager = get_sse_manager()
                # Pour les jobs PWA: broadcast à tous (la PWA filtre par job_id)
                # Pour les agents macOS: cibler l'agent spécifique
                is_pwa_job = job.get("_pwa_upload", False)
                agent_id = job.get("agent_id") if not is_pwa_job else None

                manager.broadcast_sync(
                    event_type=EventType.COMMAND,
                    data={
                        "command": "PAUSING",
                        "job_id": job_id,
                        "timestamp": time.time()
                    },
                    target_agent_id=agent_id  # None pour PWA = broadcast à tous
                )
                target_info = agent_id if agent_id else "tous (PWA)"
                logger.info(f"📡 SSE: Commande PAUSING envoyée à {target_info}")
            except Exception as e:
                logger.debug(f"⚠️ Erreur envoi SSE PAUSE: {e}")

    # v11.2: Traçabilité - Reprise
    if req.status in ["RESUME", "RESUMING"]:
        add_history_entry(
            job_id=job_id,
            action="JOB_RESUMED",
            actor_type="user",
            actor_name=token_info.get("name", "Inconnu"),
            details={"progress": job.get("progress", 0)}
        )

        # v11.3: Envoyer commande SSE immédiate
        if SSE_AVAILABLE and get_sse_manager:
            try:
                manager = get_sse_manager()
                # Pour les jobs PWA: broadcast à tous (la PWA filtre par job_id)
                # Pour les agents macOS: cibler l'agent spécifique
                is_pwa_job = job.get("_pwa_upload", False)
                agent_id = job.get("agent_id") if not is_pwa_job else None

                manager.broadcast_sync(
                    event_type=EventType.COMMAND,
                    data={
                        "command": "RESUMING",
                        "job_id": job_id,
                        "timestamp": time.time()
                    },
                    target_agent_id=agent_id  # None pour PWA = broadcast à tous
                )
                target_info = agent_id if agent_id else "tous (PWA)"
                logger.info(f"📡 SSE: Commande RESUMING envoyée à {target_info}")
            except Exception as e:
                logger.debug(f"⚠️ Erreur envoi SSE RESUME: {e}")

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
            # v10.18: Log centralisé
            log_job("INFO", source, f"Job terminé et vérifié: {job.get('project_name')}/{job.get('cadreur')}",
                    actor=actor, job_id=job_id, details={"final_path": job.get("destination_path", "")})
            # v11.2: Traçabilité
            add_history_entry(
                job_id=job_id,
                action="VERIFIED_OK",
                actor_type="agent" if source == "agent_macos" else "pwa",
                actor_name=actor,
                details={"final_path": job.get("final_path") or job.get("destination_path")}
            )

        elif new_status in ["FAILED", "CORRUPTED", "TRANSFER_ERROR"]:
            # Ne pas logger comme erreur si c'était une annulation volontaire
            was_cancelled = old_status in ["CANCELLED", "CANCELLING"] or "annul" in (req.error_message or "").lower() or "Arrêt utilisateur" in (req.error_message or "")
            if not was_cancelled:
                log_task_failed(
                    actor=actor,
                    source=source,
                    job_id=job_id,
                    error=req.error_message or new_status
                )
                # v10.18: Log centralisé - vraie erreur uniquement
                log_job("ERROR", source, f"Job échoué ({new_status}): {req.error_message or 'Erreur inconnue'}",
                        actor=actor, job_id=job_id, details={"status": new_status})

            # v11.2: Traçabilité - Échec ou Corruption
            action = "CORRUPTED" if new_status == "CORRUPTED" else "ERROR"
            add_history_entry(
                job_id=job_id,
                action=action,
                actor_type="agent" if source == "agent_macos" else "pwa",
                actor_name=actor,
                details={
                    "status": new_status,
                    "error_message": req.error_message,
                    "progress": job.get("progress", 0)
                }
            )

        elif new_status in ["CANCELLED", "CANCELLING"]:
            # v10.18: Log centralisé pour annulation (WARNING, pas ERROR)
            cancelled_by = updates.get("cancelled_by", "agent")
            log_job("INFO", source, f"Job annulé par {cancelled_by}",
                    actor=actor, job_id=job_id)

        elif new_status == "RUNNING":
            # v10.18: Log début de transfert (une seule fois)
            # Différencier premier démarrage vs reprise
            if old_status == "PENDING":
                log_job("INFO", source, f"Transfert démarré: {job.get('project_name')}/{job.get('cadreur')}/{job.get('camera')}",
                        actor=actor, job_id=job_id)
                # v11.2: Traçabilité - Démarrage
                add_history_entry(
                    job_id=job_id,
                    action="JOB_STARTED",
                    actor_type="agent" if source == "agent_macos" else "pwa",
                    actor_name=actor
                )
            # v10.18.2: Ajout de REPAIR_AVAILABLE pour les jobs CORRUPTED
            elif old_status in ["RESUME_AVAILABLE", "REPAIR_AVAILABLE", "FAILED", "PAUSED"]:
                log_job("INFO", source, f"Transfert repris: {job.get('project_name')}/{job.get('cadreur')}/{job.get('camera')}",
                        actor=actor, job_id=job_id)
                # v11.2: Traçabilité - Reprise auto par agent
                add_history_entry(
                    job_id=job_id,
                    action="JOB_RESUMED",
                    actor_type="agent" if source == "agent_macos" else "pwa",
                    actor_name=actor,
                    details={"previous_status": old_status}
                )

        elif new_status == "REVERIFY":
            # v10.19: Lancer automatiquement la re-vérification depuis le NAS
            # Cela permet au bouton "Re-vérifier" du dashboard de fonctionner
            # sans avoir besoin du manifest source (scan direct des fichiers NAS)
            from routes.jobs_verify import reverify_from_nas
            logger.info(f"🔄 Lancement REVERIFY automatique pour job {job_id} par {actor}")
            background_tasks.add_task(reverify_from_nas, job_id)
            log_job("INFO", source, f"Re-vérification lancée depuis le NAS",
                    actor=actor, job_id=job_id)
            # v11.2: Traçabilité - Re-vérification demandée
            add_history_entry(
                job_id=job_id,
                action="REVERIFY_REQUESTED",
                actor_type="user",
                actor_name=actor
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


@router.post("/api/jobs/reverify/{job_id}")
def request_reverify(
    job_id: str,
    req: VerifyRequest,
    background_tasks: BackgroundTasks,
    token_info: Dict = Depends(verify_token)
):
    """
    v10.18.2: Re-vérifie un job CORRUPTED avec un nouveau manifest de la carte.

    Appelé par l'agent après avoir recalculé le manifest de la carte source.
    Si tout est OK → VERIFIED_OK (faux négatif corrigé)
    Si erreurs persistent → REPAIR_NEEDED avec liste des fichiers à recopier
    """
    from routes.jobs_verify import reverify_with_manifest_task

    logger.info(f"🔄 REVERIFY job {job_id} by {token_info['name']}")
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Vérifier que le job a un chemin final
    final_path = job.get("final_path") or job.get("destination_path")
    if not final_path:
        raise HTTPException(status_code=400, detail="Job sans chemin de destination")

    background_tasks.add_task(reverify_with_manifest_task, job_id, req.dict())
    return {"status": "reverify_started", "message": "Re-vérification avec manifest source en cours..."}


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

        # v10.19.8: Notifier B2 du changement de chemin
        old_path = result.get("old_path", "")
        new_path = result.get("new_path", "")
        if old_path and new_path and old_path != new_path:
            _notify_b2_path_changed(
                job_id=job_id,
                old_path=old_path,
                new_path=new_path,
                actor=token_info['name']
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


# =============================================================================
# HELPER: NOTIFICATION B2 (v10.19.8)
# =============================================================================

def _notify_b2_path_changed(
    job_id: str,
    old_path: str,
    new_path: str,
    actor: str
) -> None:
    """
    Notifie B2 d'un changement de chemin pour synchronisation.

    Args:
        job_id: ID du job concerné
        old_path: Ancien chemin
        new_path: Nouveau chemin
        actor: Nom de l'utilisateur qui a effectué l'action
    """
    if not _eventbus_available or not _eventbus:
        logger.debug(f"EventBus non disponible, notification B2 ignorée: JOB_PATH_CHANGED")
        return

    try:
        from messaging import EventType as MsgEventType, EventSource

        payload = {
            "job_id": job_id,
            "old_path": old_path,
            "new_path": new_path,
            "actor": actor,
        }

        # URL du webhook B2
        prep_webhook_url = os.environ.get(
            "PREP_WEBHOOK_URL",
            "http://ogmit-prep-api:9002/api/webhook/events"
        )

        event_id = _eventbus.publish(
            event_type=MsgEventType.JOB_PATH_CHANGED,
            source=EventSource.B1_BACKUP,
            target=EventSource.B2_PREP,
            payload=payload,
            target_url=prep_webhook_url,
        )

        logger.info(
            f"[Job {job_id}] JOB_PATH_CHANGED publié vers B2 "
            f"({old_path} → {new_path}, event_id={event_id[:8]}...)"
        )

    except Exception as e:
        logger.warning(f"Erreur notification B2 pour JOB_PATH_CHANGED: {e}")
