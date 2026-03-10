import os
import json
import threading
import logging
import time
import shutil
import datetime
from typing import Dict, Any, List, Optional, Literal

# v11.2: Types pour le système de traçabilité
HistoryActionType = Literal[
    # Authentification
    "LOGIN", "LOGOUT", "SESSION_EXPIRED",
    # Cycle de vie du job
    "JOB_CREATED", "JOB_CLAIMED", "JOB_STARTED",
    "JOB_PAUSED", "JOB_RESUMED", "JOB_CANCELLED",
    # Transfert et vérification
    "TRANSFER_COMPLETE", "VERIFICATION_STARTED", "VERIFIED_OK", "CORRUPTED",
    "REVERIFY_REQUESTED", "REPAIR_REQUESTED", "REPAIR_COMPLETE",
    # Archivage et suppression
    "JOB_ARCHIVED", "JOB_UNARCHIVED", "JOB_DELETED",
    # Métadonnées
    "METADATA_UPDATED",
    # Éjection
    "EJECT_REQUESTED", "EJECTED",
    # Cartes
    "CARD_DETECTED", "CARD_REMOVED",
    # Agent
    "AGENT_CONNECTED", "AGENT_DISCONNECTED",
    # Erreurs
    "ERROR", "STATUS_CHANGED"
]

ActorType = Literal["user", "agent", "system", "pwa"]

log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=log_level, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# v10.18: Import des timeouts configurables
# v12.6: Ajout sessions et cleanup intervalles
try:
    from constants import (
        CANCELLING_AUTO_TIMEOUT,
        CLEANUP_INACTIVE_AGENTS_TIMEOUT,
        DASHBOARD_SESSION_TIMEOUT,
        PWA_SESSION_TIMEOUT,
        BACKUP_INTERVAL_SECONDS,
        PWA_JOBS_CLEANUP_INTERVAL,
        TEMP_FOLDERS_CLEANUP_INTERVAL,
        TEMP_FOLDERS_CLEANUP_TIMEOUT
    )
except ImportError:
    CANCELLING_AUTO_TIMEOUT = 30
    CLEANUP_INACTIVE_AGENTS_TIMEOUT = 3600
    DASHBOARD_SESSION_TIMEOUT = 15
    PWA_SESSION_TIMEOUT = 30
    BACKUP_INTERVAL_SECONDS = 86400
    PWA_JOBS_CLEANUP_INTERVAL = 60
    TEMP_FOLDERS_CLEANUP_INTERVAL = 3600
    TEMP_FOLDERS_CLEANUP_TIMEOUT = 86400

# v11.5.3: Timeout pour considérer un job PWA comme "fantôme"
# Après ce délai sans heartbeat (updated_at), le job est marqué FAILED
# v12.1: Réduit de 300s à 30s pour permettre reprise rapide après fermeture onglet
PWA_JOB_TIMEOUT = int(os.environ.get("PWA_JOB_TIMEOUT", "30"))  # 30 secondes par défaut

# v11.5.4: Timeout pour nettoyer les dossiers temp orphelins
# v12.6: Valeurs chargées depuis constants.py (TEMP_FOLDERS_CLEANUP_*)
TEMP_FOLDER_CLEANUP_TIMEOUT = TEMP_FOLDERS_CLEANUP_TIMEOUT  # Alias pour compatibilité
TEMP_FOLDER_CLEANUP_INTERVAL = TEMP_FOLDERS_CLEANUP_INTERVAL  # Alias pour compatibilité

# Import lazy du cache pour éviter import circulaire
_progress_cache = None

# v11.3: Import lazy du SSE manager pour éviter import circulaire
_sse_manager = None

def _get_sse_manager():
    """Import lazy du SSE manager."""
    global _sse_manager
    if _sse_manager is None:
        try:
            from sse_manager import get_sse_manager, EventType
            _sse_manager = {
                'manager': get_sse_manager,
                'EventType': EventType
            }
        except ImportError as e:
            logger.warning(f"⚠️ SSE Manager non disponible: {e}")
            _sse_manager = {'manager': None, 'EventType': None}
    return _sse_manager


def _broadcast_sse(event_type_name: str, data: Dict[str, Any], target_agent_id: str = None):
    """
    v11.3: Broadcast un événement SSE de manière thread-safe.

    Appelé depuis le code synchrone de state.py.
    """
    sse = _get_sse_manager()
    if not sse['manager']:
        return

    try:
        manager = sse['manager']()
        EventType = sse['EventType']

        # Convertir le nom en EventType
        try:
            event_type = EventType(event_type_name)
        except ValueError:
            event_type = EventType.JOB_UPDATED

        # Utiliser la version synchrone du broadcast
        manager.broadcast_sync(event_type, data, target_agent_id)
    except Exception as e:
        logger.debug(f"⚠️ Erreur broadcast SSE: {e}")


def _get_cache():
    """Import lazy du cache manager."""
    global _progress_cache
    if _progress_cache is None:
        try:
            from progress_cache import get_cache_manager, cache_write_event
            _progress_cache = {
                'manager': get_cache_manager,
                'write_event': cache_write_event
            }
        except ImportError:
            _progress_cache = {'manager': None, 'write_event': None}
    return _progress_cache

STATE_FILE = os.environ.get("STATE_FILE_PATH", "/app/data/tasks.json")
BACKUP_DIR = os.path.join(os.path.dirname(STATE_FILE), "backups")


def makedirs_open(path: str, mode: int = 0o777) -> None:
    """Crée un dossier avec permissions ouvertes (777)."""
    if os.path.exists(path):
        try:
            os.chmod(path, mode)
        except Exception:
            pass
        return
    parts_to_create = []
    current = path
    while current and not os.path.exists(current):
        parts_to_create.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    for dir_path in reversed(parts_to_create):
        try:
            os.mkdir(dir_path)
            os.chmod(dir_path, mode)
        except FileExistsError:
            try:
                os.chmod(dir_path, mode)
            except Exception:
                pass


# RLock pour éviter le Deadlock (Acquis v8.6.2)
STATE_LOCK = threading.RLock()

# v11.0.10: Tracking des sessions dashboard actives (en mémoire uniquement)
# Structure: {session_id: {"token_name": str, "role": str, "last_seen": float}}
_dashboard_sessions: Dict[str, Dict[str, Any]] = {}
# v12.6: DASHBOARD_SESSION_TIMEOUT importé depuis constants.py

# v11.1: Tracking des sessions PWA actives (agents web connectés)
# Structure: {session_id: {"token_name": str, "role": str, "last_seen": float, "user_agent": str}}
_pwa_sessions: Dict[str, Dict[str, Any]] = {}
# v12.6: PWA_SESSION_TIMEOUT importé depuis constants.py

_HAS_DONE_BOOT_BACKUP = False


# --- THREAD DE BACKUP AUTOMATIQUE 24H (v9.1) ---
def _backup_loop():
    """Boucle infinie qui déclenche un backup toutes les 24h."""
    logger.info(f"⏰ Démarrage du cycle de Backup Automatique ({BACKUP_INTERVAL_SECONDS}s).")
    while True:
        # v12.6: Intervalle configurable via constants.yaml
        time.sleep(BACKUP_INTERVAL_SECONDS)
        trigger_manual_backup("auto_daily")


# Lancement du thread au chargement du module
# Daemon=True pour qu'il se coupe quand l'API s'arrête
backup_thread = threading.Thread(target=_backup_loop, daemon=True)
backup_thread.start()


# --- THREAD DE CLEANUP JOBS PWA FANTÔMES (v11.5.3) ---
def _cleanup_stale_pwa_jobs_loop():
    """
    v11.5.3: CORRECTION INCOH-02 - Nettoie jobs PWA abandonnés.

    Détecte les jobs PWA qui n'ont pas été mis à jour depuis PWA_JOB_TIMEOUT
    et les marque comme FAILED avec error_message explicite.

    Un job PWA est considéré "fantôme" si:
    - source == "Agent Web"
    - status == "RUNNING" ou "PAUSED"
    - updated_at > PWA_JOB_TIMEOUT secondes

    Boucle infinie qui s'exécute toutes les 60 secondes.
    """
    logger.info(f"⏰ Démarrage cleanup jobs PWA (timeout={PWA_JOB_TIMEOUT}s)")

    while True:
        # v12.6: Intervalle configurable via constants.yaml
        time.sleep(PWA_JOBS_CLEANUP_INTERVAL)

        try:
            current_time = time.time()
            jobs_cleaned = 0

            with STATE_LOCK:
                state = _read_state()

                for job in state["jobs"]:
                    # Filtrer uniquement jobs PWA en cours
                    if job.get("source") != "Agent Web":
                        continue

                    if job["status"] not in ["RUNNING", "PAUSED"]:
                        continue

                    # Vérifier timeout
                    last_update = job.get("updated_at", 0)
                    elapsed = current_time - last_update

                    if elapsed > PWA_JOB_TIMEOUT:
                        job_id = job["id"]
                        progress = job.get("progress", 0)
                        upload_id = job.get("upload_id", "N/A")

                        logger.warning(
                            f"🧹 [CLEANUP] Job PWA fantôme détecté: {job_id} "
                            f"(upload={upload_id}, progress={progress}%, "
                            f"last_update={elapsed:.0f}s ago)"
                        )

                        # Marquer comme FAILED
                        job["status"] = "FAILED"
                        job["error_message"] = (
                            f"Session PWA expirée (timeout heartbeat: {elapsed:.0f}s). "
                            f"L'onglet/navigateur a probablement été fermé pendant le transfert."
                        )
                        job["updated_at"] = current_time

                        # Ajouter entrée historique
                        add_history_entry(
                            job_id=job_id,
                            action="ERROR",
                            actor_type="system",
                            actor_name="cleanup_pwa_jobs",
                            details={
                                "reason": "pwa_timeout",
                                "timeout_seconds": int(elapsed),
                                "previous_status": "RUNNING" if job["status"] == "RUNNING" else "PAUSED",
                                "progress": progress
                            }
                        )

                        jobs_cleaned += 1

                if jobs_cleaned > 0:
                    _save_state(state)
                    logger.info(f"🧹 {jobs_cleaned} job(s) PWA fantôme(s) nettoyé(s)")

                    # Broadcast SSE pour chaque job nettoyé
                    for job in state["jobs"]:
                        if job.get("status") == "FAILED" and "Session PWA expirée" in job.get("error_message", ""):
                            _broadcast_sse("JOB_UPDATED", {"job_id": job["id"]})

        except Exception as e:
            logger.error(f"❌ Erreur cleanup jobs PWA: {e}", exc_info=True)


# Lancement du thread au chargement du module
_pwa_cleanup_thread = threading.Thread(target=_cleanup_stale_pwa_jobs_loop, daemon=True)
_pwa_cleanup_thread.start()


# --- THREAD DE CLEANUP DOSSIERS TEMP ORPHELINS (v11.5.4) ---
def _cleanup_orphan_temp_folders_loop():
    """
    v11.5.4: Nettoie les dossiers temp orphelins de .uploads_temp/.

    Un dossier est considéré "orphelin" si:
    - Il existe depuis plus de TEMP_FOLDER_CLEANUP_TIMEOUT secondes
    - Le job correspondant n'existe plus OU est terminé (VERIFIED_OK, CANCELLED, FAILED, etc.)

    Boucle infinie qui s'exécute toutes les TEMP_FOLDER_CLEANUP_INTERVAL secondes.
    """
    import shutil

    # Chemin du dossier temp uploads - cohérent avec upload.py
    # Utilise UPLOADS_DIR défini dans docker-compose.yml (ligne 103)
    UPLOADS_TEMP_DIR = os.environ.get("UPLOADS_DIR", "/app/mnt_data/.uploads_temp")

    logger.info(f"⏰ Démarrage cleanup dossiers temp (timeout={TEMP_FOLDER_CLEANUP_TIMEOUT}s, interval={TEMP_FOLDER_CLEANUP_INTERVAL}s)")

    while True:
        time.sleep(TEMP_FOLDER_CLEANUP_INTERVAL)

        try:
            if not os.path.exists(UPLOADS_TEMP_DIR):
                continue

            current_time = time.time()
            folders_cleaned = 0
            bytes_freed = 0

            # Lister tous les sous-dossiers upl_*
            for folder_name in os.listdir(UPLOADS_TEMP_DIR):
                folder_path = os.path.join(UPLOADS_TEMP_DIR, folder_name)

                # Ignorer si ce n'est pas un dossier ou pas un upload
                if not os.path.isdir(folder_path) or not folder_name.startswith("upl_"):
                    continue

                # Vérifier l'âge du dossier (basé sur mtime)
                try:
                    folder_mtime = os.path.getmtime(folder_path)
                    folder_age = current_time - folder_mtime

                    if folder_age < TEMP_FOLDER_CLEANUP_TIMEOUT:
                        continue  # Trop récent, on garde

                    # Vérifier si le job correspondant est encore actif
                    upload_id = folder_name  # Le dossier s'appelle upl_XXXXX
                    job_active = _is_upload_job_active(upload_id)

                    if job_active:
                        continue  # Job encore actif, on garde

                    # Calculer la taille avant suppression
                    folder_size = _get_folder_size(folder_path)

                    # Supprimer le dossier orphelin
                    shutil.rmtree(folder_path)
                    folders_cleaned += 1
                    bytes_freed += folder_size

                    logger.info(
                        f"🧹 [CLEANUP] Dossier temp orphelin supprimé: {folder_name} "
                        f"(âge={folder_age/3600:.1f}h, taille={folder_size/1024/1024:.1f}MB)"
                    )

                except Exception as e:
                    logger.warning(f"⚠️ Erreur nettoyage dossier {folder_name}: {e}")

            if folders_cleaned > 0:
                logger.info(
                    f"🧹 {folders_cleaned} dossier(s) temp orphelin(s) supprimé(s), "
                    f"{bytes_freed/1024/1024:.1f} MB libérés"
                )

        except Exception as e:
            logger.error(f"❌ Erreur cleanup dossiers temp: {e}", exc_info=True)


def _is_upload_job_active(upload_id: str) -> bool:
    """Vérifie si un job lié à un upload est encore actif (RUNNING/PAUSED)."""
    try:
        with STATE_LOCK:
            state = _read_state()
            for job in state.get("jobs", []):
                if job.get("upload_id") == upload_id:
                    status = job.get("status", "")
                    # Actif = en cours de transfert
                    return status in ["RUNNING", "PAUSED", "PENDING"]
        return False
    except Exception as e:
        # v12.8.0: Logger l'erreur au lieu de la masquer
        logger.warning(f"⚠️ Erreur vérification job actif pour upload {upload_id}: {e}")
        return True  # En cas d'erreur, on garde le dossier par précaution


def _get_folder_size(folder_path: str) -> int:
    """Calcule la taille totale d'un dossier en bytes."""
    total_size = 0
    try:
        for dirpath, dirnames, filenames in os.walk(folder_path):
            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                if os.path.isfile(filepath):
                    total_size += os.path.getsize(filepath)
    except Exception as e:
        # v12.8.0: Logger l'erreur au lieu de la masquer
        logger.debug(f"Erreur calcul taille dossier {folder_path}: {e}")
    return total_size


# Lancement du thread de cleanup des dossiers temp
_temp_cleanup_thread = threading.Thread(target=_cleanup_orphan_temp_folders_loop, daemon=True)
_temp_cleanup_thread.start()


# -----------------------------------------------

def _ensure_backup_dir():
    if not os.path.exists(BACKUP_DIR):
        try:
            makedirs_open(BACKUP_DIR)
        except Exception as e:
            logger.error(f"Err mkdir backup: {e}")


def _perform_backup(label: str = "manual"):
    if not os.path.exists(STATE_FILE): return
    _ensure_backup_dir()
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_filename = f"tasks.{label}.{timestamp}.json"
    backup_path = os.path.join(BACKUP_DIR, backup_filename)
    try:
        shutil.copy2(STATE_FILE, backup_path)
        logger.info(f"✅ Backup effectué : {backup_filename}")
    except Exception as e:
        logger.error(f"❌ Échec du backup ({label}) : {e}")


def _read_state() -> dict:
    global _HAS_DONE_BOOT_BACKUP
    if not _HAS_DONE_BOOT_BACKUP and os.path.exists(STATE_FILE):
        with STATE_LOCK:
            if not _HAS_DONE_BOOT_BACKUP:
                _ensure_backup_dir()
                try:
                    shutil.copy2(STATE_FILE, os.path.join(BACKUP_DIR, "tasks.boot_last.json"))
                    logger.info("🛡️  Backup de démarrage (Boot) effectué.")
                except Exception as e:
                    logger.error(f"Échec backup boot: {e}")
                _HAS_DONE_BOOT_BACKUP = True

    if not os.path.exists(STATE_FILE):
        return {"jobs": [], "drives": {}, "heartbeats": {}}
    try:
        with open(STATE_FILE, 'r') as f:
            data = json.load(f)
            if "heartbeats" not in data: data["heartbeats"] = {}
            if "drives" not in data: data["drives"] = {}
            if "jobs" not in data: data["jobs"] = []
            return data
    except json.JSONDecodeError:
        return {"jobs": [], "drives": {}, "heartbeats": {}}


def _save_state(state: dict):
    """
    Sauvegarde atomique de l'etat avec protection contre la corruption.
    API-M04: Utilise fsync et validation JSON avant remplacement.
    """
    dir_name = os.path.dirname(STATE_FILE)
    tmp_file = os.path.join(dir_name, "tasks.tmp.json")

    try:
        # Ecrire dans fichier temporaire avec fsync pour garantir l'ecriture
        with open(tmp_file, 'w') as f:
            json.dump(state, f, indent=4)
            f.flush()
            os.fsync(f.fileno())  # API-M04: Force ecriture sur disque

        # Verifier que le JSON est valide avant remplacement
        with open(tmp_file, 'r') as f:
            json.load(f)  # Leve une exception si JSON invalide

        # Remplacement atomique
        os.replace(tmp_file, STATE_FILE)

    except json.JSONDecodeError as e:
        logger.error(f"❌ API-M04: JSON invalide apres ecriture: {e}")
        # Ne pas remplacer le fichier original si le nouveau est corrompu
        if os.path.exists(tmp_file):
            os.remove(tmp_file)
    except Exception as e:
        logger.error(f"❌ Erreur sauvegarde state: {e}")
        # Nettoyer le fichier temporaire en cas d'erreur
        if os.path.exists(tmp_file):
            try:
                os.remove(tmp_file)
            except OSError:
                pass


# --- Fonctions Publiques ---

def get_full_state() -> dict:
    """
    Retourne l'état complet avec nettoyage automatique des jobs bloqués.
    v11.0.0 BUG01: Filtre les jobs masqués (visible: false) pour qu'ils
    disparaissent effectivement de l'interface.
    """
    with STATE_LOCK:
        state = _read_state()
        # v10.17.23: Auto-timeout des jobs CANCELLING sans réponse agent
        _timeout_cancelling_jobs(state)
        # v11.0.0 BUG01: Filtrer les jobs masqués (visible: false)
        state["jobs"] = [j for j in state.get("jobs", []) if j.get("visible", True)]
        return state


def _timeout_cancelling_jobs(state: dict, timeout_seconds: int = None):
    """
    v10.17.23: Passe automatiquement les jobs CANCELLING à CANCELLED
    si l'agent n'a pas répondu dans le délai imparti.

    v10.18: Timeout configurable via constants.yaml

    Cela évite les jobs "zombies" quand l'agent PWA/macOS n'est plus connecté.

    Args:
        state: État actuel (modifié in-place si nécessaire)
        timeout_seconds: Délai avant passage automatique à CANCELLED (défaut: CANCELLING_AUTO_TIMEOUT)
    """
    if timeout_seconds is None:
        timeout_seconds = CANCELLING_AUTO_TIMEOUT
    now = time.time()
    changed = False

    for job in state.get("jobs", []):
        if job.get("status") != "CANCELLING":
            continue

        # Vérifier depuis combien de temps le job est en CANCELLING
        updated_at = job.get("updated_at", 0)
        elapsed = now - updated_at

        if elapsed > timeout_seconds:
            job["status"] = "CANCELLED"
            job["error_message"] = f"Annulation automatique (agent non répondu après {timeout_seconds}s)"
            job["updated_at"] = now
            job["command"] = None  # Effacer la commande
            changed = True
            logger.info(f"⏱️ Job {job.get('id')} auto-annulé (timeout CANCELLING: {elapsed:.0f}s > {timeout_seconds}s)")

    if changed:
        _save_state(state)


def trigger_manual_backup(label: str = "user_req") -> bool:
    with STATE_LOCK: _perform_backup(label)
    return True


def archive_old_jobs(hours: int = 24, force_all_success: bool = False) -> int:
    """
    v11.2.1: Archive UNIQUEMENT les jobs VERIFIED_OK (succès complet).

    Les jobs en erreur (FAILED, CANCELLED, CORRUPTED, DISCONNECTED),
    en pause (PAUSED), ou nécessitant une action (REPAIR_NEEDED)
    ne sont JAMAIS archivés automatiquement - ils doivent être
    traités manuellement par l'utilisateur.

    Args:
        hours: Délai minimum avant archivage (défaut 24h)
        force_all_success: Si True, archive tous les VERIFIED_OK immédiatement
    """
    count = 0
    now = time.time()
    limit_seconds = hours * 3600

    with STATE_LOCK:
        state = _read_state()
        changed = False
        for job in state.get("jobs", []):
            if job.get("archived", False): continue

            status = job.get("status")
            updated_at = job.get("updated_at", 0)

            if status == "VERIFIED_OK":
                # Si on force tout OU si c'est vieux
                if force_all_success or (now - updated_at > limit_seconds):
                    job["archived"] = True
                    changed = True
                    count += 1

        if changed:
            _save_state(state)
            logger.info(f"🧹 Nettoyage : {count} jobs archivés (Force={force_all_success}).")
    return count


# --- NOUVEAU v9.7 : Archivage intelligent à double niveau ---
def archive_specific_job(job_id: str) -> bool:
    """
    Gestion intelligente de l'archivage à double niveau :
    1. Si tâche PAS ENCORE archivée → archived: true (va dans Historique)
    2. Si tâche DÉJÀ archivée → visible: false (masquée définitivement)
    """
    with STATE_LOCK:
        state = _read_state()
        for job in state.get("jobs", []):
            if job.get("id") == job_id:
                if job.get("archived", False):
                    # NIVEAU 2 : Déjà archivée → Masquer définitivement
                    job["visible"] = False
                    _save_state(state)
                    logger.info(f"🗑️ Job {job_id} masqué définitivement (visible: false).")
                else:
                    # NIVEAU 1 : Pas encore archivée → Archiver
                    job["archived"] = True
                    _save_state(state)
                    logger.info(f"🗑️ Job {job_id} archivé (archived: true).")
                return True
    return False


def delete_job_permanently(job_id: str) -> dict:
    """
    v10.19: Supprime définitivement un job du fichier JSON.

    ATTENTION: Cette action est irréversible !
    À utiliser uniquement pour les jobs bloqués (DELTA_DETECTED, DUPLICATE_DETECTED,
    PRESCAN_NEW, etc.) qui ne peuvent pas être nettoyés autrement.

    Sécurités:
    - Ne supprime PAS les fichiers sur le NAS (seulement l'entrée JSON)
    - Crée un backup avant suppression
    - Log l'action pour traçabilité

    Returns:
        {"success": bool, "message": str, "deleted_job": dict|None}
    """
    with STATE_LOCK:
        state = _read_state()
        jobs = state.get("jobs", [])

        # Trouver le job
        job_to_delete = None
        job_index = -1
        for i, job in enumerate(jobs):
            if job.get("id") == job_id:
                job_to_delete = job.copy()
                job_index = i
                break

        if job_index == -1:
            return {"success": False, "message": "Job non trouvé", "deleted_job": None}

        # Backup avant suppression
        _perform_backup(f"before_delete_{job_id[:20]}")

        # Supprimer le job
        del jobs[job_index]
        _save_state(state)

        logger.warning(f"🗑️ Job {job_id} SUPPRIMÉ DÉFINITIVEMENT du JSON "
                      f"(status: {job_to_delete.get('status')}, "
                      f"source: {job_to_delete.get('drive_mountpoint', 'N/A')})")

        return {
            "success": True,
            "message": f"Job {job_id} supprimé définitivement",
            "deleted_job": job_to_delete
        }


def update_agent_drives(agent_id: str, drives: List[Dict[str, Any]]):
    with STATE_LOCK:
        state = _read_state()
        state["drives"][agent_id] = drives
        state["heartbeats"][agent_id] = time.time()
        _save_state(state)


def add_new_job(job: Dict[str, Any]) -> bool:
    # Ne pas écraser created_at/updated_at s'ils sont déjà fournis (ex: PWA upload)
    if "created_at" not in job:
        job["created_at"] = time.time()
    if "updated_at" not in job:
        job["updated_at"] = time.time()
    job["archived"] = False

    with STATE_LOCK:
        state = _read_state()
        state["jobs"].append(job)
        _save_state(state)

    # v10.13: Écrire événement WAL pour nouveau job
    cache = _get_cache()
    if cache['write_event']:
        cache['write_event'](job.get('id', 'unknown'), 'START', {
            'project_name': job.get('project_name'),
            'cadreur': job.get('cadreur'),
            'status': job.get('status', 'PENDING')
        })

    return True


def get_job(job_id: str) -> Optional[Dict[str, Any]]:
    with STATE_LOCK:
        state = _read_state()
        for job in state.get("jobs", []):
            if job.get("id") == job_id: return job
        return None


def update_job_status(job_id: str, updates: Dict[str, Any]) -> bool:
    """
    Met à jour le statut d'un job.

    v10.13: Utilise le cache mémoire pour progress/speed/eta.
    N'écrit sur disque que pour les changements importants :
    - Changement de statut
    - Changement de progress > 5%
    - error_message
    - final_path
    - command
    """
    cache = _get_cache()

    # Séparer les updates volatiles (cache) des updates persistants (disque)
    volatile_keys = {'progress', 'speed', 'eta'}

    volatile_updates = {k: v for k, v in updates.items() if k in volatile_keys and v is not None}
    # v11.5.4: Permettre command=None pour effacer la commande (ack-command)
    persistent_updates = {k: v for k, v in updates.items() if k not in volatile_keys and (v is not None or k == "command")}

    # v11.3.4: Debug logging pour tracer le flux
    logger.debug(f"update_job_status({job_id}): updates={updates}, volatile={volatile_updates}, persistent={persistent_updates}")

    # v10.13.1: Toujours mettre à jour le cache mémoire pour les données volatiles
    should_persist = False
    cache_manager = cache.get('manager')
    if cache_manager:
        try:
            manager_instance = cache_manager()
            if volatile_updates:
                should_persist = manager_instance.update_progress(
                    job_id=job_id,
                    progress=volatile_updates.get('progress'),
                    speed=volatile_updates.get('speed'),
                    eta=volatile_updates.get('eta'),
                    status=updates.get('status')
                )
        except Exception as e:
            logger.warning(f"⚠️ Erreur mise à jour cache: {e}")
            # Fallback: écrire sur disque si le cache échoue
            should_persist = True

    # Si pas de changements persistants et pas de changement significatif, ne pas écrire
    # MAIS si le cache n'est pas disponible, on doit écrire sur disque
    if not persistent_updates and not should_persist and cache_manager:
        return True  # Cache mis à jour, pas besoin d'écrire sur disque

    # v10.13.1: Si le cache n'est pas disponible, inclure les données volatiles pour écriture disque
    if not cache_manager and volatile_updates:
        persistent_updates.update(volatile_updates)

    # Écrire sur disque seulement si nécessaire
    with STATE_LOCK:
        state = _read_state()
        job_found = False
        for job in state.get("jobs", []):
            if job.get("id") == job_id:
                # (Logique Anti-Zombie inchangée)
                current_status = job.get("status")
                new_status = updates.get("status")
                logger.info(f"🔄 update_job_status: {job_id} current={current_status} -> new={new_status}")
                if current_status == "CANCELLING" and new_status in ["RUNNING", "PAUSED"]:
                    logger.info(f"🚫 Anti-zombie: blocking {new_status} while CANCELLING")
                    updates.pop("status", None)
                    persistent_updates.pop("status", None)
                if current_status == "PAUSING" and new_status == "RUNNING":
                    logger.info(f"🚫 Anti-zombie: blocking RUNNING while PAUSING")
                    updates.pop("status", None)
                    persistent_updates.pop("status", None)

                # v11.5.3: Effacer la commande quand le job atteint un statut final
                # Cela évite que la commande CANCELLING reste active sur un job CANCELLED
                # et empêche la reprise ultérieure
                FINAL_STATUSES = {"CANCELLED", "FAILED", "VERIFIED_OK", "CORRUPTED", "TRANSFER_ERROR"}
                if new_status in FINAL_STATUSES and job.get("command") is not None:
                    logger.info(f"🧹 Effacement commande '{job.get('command')}' (statut final: {new_status})")
                    updates["command"] = None
                    persistent_updates["command"] = None

                # STAB-03: Protection contre race condition sur les commandes
                # Ne pas ecraser une commande si une plus recente existe deja
                if "command" in updates and updates["command"] is not None:
                    existing_cmd = job.get("command")
                    existing_cmd_time = job.get("command_time", 0)
                    new_cmd_time = time.time()

                    # Si une commande prioritaire existe (CANCEL > autres)
                    if existing_cmd == "CANCELLING" and updates["command"] != "CANCELLING":
                        logger.debug(f"STAB-03: Commande {updates['command']} ignoree (CANCELLING en cours)")
                        updates.pop("command", None)
                        persistent_updates.pop("command", None)
                    else:
                        # Ajouter timestamp de la commande
                        updates["command_time"] = new_cmd_time
                        persistent_updates["command_time"] = new_cmd_time

                # Appliquer les updates persistants
                for key, value in persistent_updates.items():
                    # v11.5.3: Permettre None pour "command" (effacement)
                    if value is not None or key == "command":
                        job[key] = value

                # v10.13: Inclure progress dans le JSON seulement si changement significatif
                if should_persist and 'progress' in volatile_updates:
                    job['progress'] = volatile_updates['progress']

                job["updated_at"] = time.time()
                job_found = True

                # v10.13: Écrire événement WAL pour les changements de statut
                if new_status and new_status != current_status and cache['write_event']:
                    event_type = "STATUS"
                    if new_status in ["VERIFIED_OK", "COMPLETED"]:
                        event_type = "END"
                    elif new_status in ["FAILED", "CORRUPTED", "TRANSFER_ERROR", "CANCELLED"]:
                        event_type = "ERROR"
                    cache['write_event'](job_id, event_type, {
                        "old_status": current_status,
                        "new_status": new_status
                    })

                # NOUVEAU v9.7 : Auto-archivage des échecs réparés
                if new_status == "VERIFIED_OK":
                    signature = job.get("signature")
                    if signature:
                        _auto_archive_failed_duplicates(state, job_id, signature, job.get("created_at", 0))

                # v11.3: Broadcast SSE pour les changements de statut
                if new_status and new_status != current_status:
                    _broadcast_sse("job_updated", {
                        "id": job_id,
                        "status": new_status,
                        "previous_status": current_status,
                        "progress": job.get("progress", 0),
                        "error_message": job.get("error_message"),
                        "updated_at": job.get("updated_at")
                    })

                break

        if job_found and (persistent_updates or should_persist):
            _save_state(state)
            return True
        return job_found


def check_duplicate_signature(signature: str, exclude_job_id: str = None) -> Optional[Dict[str, Any]]:
    if not signature: return None
    with STATE_LOCK:
        state = _read_state()
        for job in reversed(state.get("jobs", [])):
            if exclude_job_id and job.get("id") == exclude_job_id: continue
            if job.get("signature") == signature: return job
    return None


def find_failed_job_for_card(signature: str = None, anchor_hash: str = None) -> Optional[Dict[str, Any]]:
    """
    v10.15.2: Cherche un job FAILED ou TRANSFER_ERROR pour une carte donnée.

    Utilisé pour détecter si un transfert précédent a échoué et permettre la reprise
    (mode RESUME) plutôt que de proposer DELTA ou DUPLICATE_DETECTED.

    Args:
        signature: Signature de la carte (préféré)
        anchor_hash: Hash d'ancrage de la carte (fallback)

    Returns:
        Le job FAILED le plus récent correspondant, ou None
    """
    if not signature and not anchor_hash:
        return None

    # v10.19.6: Statuts d'erreur uniquement (RESUME_AVAILABLE/REPAIR_AVAILABLE n'existent plus)
    # Les jobs FAILED restent FAILED, les jobs CORRUPTED restent CORRUPTED
    # Le flag source_card_available indique si la carte est disponible pour reprise/réparation
    # v12.1: RUNNING retiré car causait des faux positifs (détection RESUMABLE sur jobs actifs)
    # Les jobs PWA orphelins passent en DISCONNECTED via le timeout de heartbeat
    FAILED_STATUSES = {"FAILED", "TRANSFER_ERROR", "CORRUPTED", "CANCELLED", "DISCONNECTED"}

    logger.info(f"🔍 find_failed_job_for_card: signature={signature}, anchor_hash={anchor_hash}")

    with STATE_LOCK:
        state = _read_state()
        jobs = state.get("jobs", [])
        logger.info(f"🔍 Recherche dans {len(jobs)} jobs...")
        # Parcourir du plus récent au plus ancien
        for job in reversed(jobs):
            # v11.1.0: Ignorer uniquement les jobs supprimés (visible=false)
            # Les jobs archivés restent détectables pour permettre reprise/réparation
            # L'utilisateur doit explicitement supprimer un job pour l'ignorer définitivement
            if job.get("visible") is False:
                continue

            status = job.get("status", "")
            if status not in FAILED_STATUSES:
                continue

            job_sig = job.get("signature")
            job_anchor = job.get("anchor_hash")
            job_id = job.get("id")
            logger.debug(f"🔍 Candidat: {job_id} status={status} sig={job_sig} anchor={job_anchor}")

            # Vérifier par signature (plus fiable)
            if signature and job_sig == signature:
                logger.info(f"✅ Job FAILED trouvé par signature: {job_id}")
                return job

            # Vérifier par anchor_hash si pas de signature
            if anchor_hash and job_anchor == anchor_hash:
                logger.info(f"✅ Job FAILED trouvé par anchor_hash: {job_id}")
                return job

    logger.info(f"❌ Aucun job FAILED trouvé pour cette carte")
    return None


def clean_inactive_agents(timeout_seconds: int = None) -> int:
    """
    Supprime les agents inactifs du JSON (heartbeat timeout > timeout_seconds).
    v10.18: Par défaut utilise CLEANUP_INACTIVE_AGENTS_TIMEOUT (1 heure).
    Retourne le nombre d'agents nettoyés.
    """
    if timeout_seconds is None:
        timeout_seconds = CLEANUP_INACTIVE_AGENTS_TIMEOUT
    count = 0
    now = time.time()

    with STATE_LOCK:
        state = _read_state()
        heartbeats = state.get("heartbeats", {})
        drives = state.get("drives", {})

        # Liste des agents à supprimer
        agents_to_remove = []

        for agent_id, last_seen in heartbeats.items():
            if (now - last_seen) > timeout_seconds:
                agents_to_remove.append(agent_id)

        # Suppression des heartbeats et drives
        for agent_id in agents_to_remove:
            heartbeats.pop(agent_id, None)
            drives.pop(agent_id, None)
            count += 1

        if count > 0:
            _save_state(state)
            logger.info(f"🧹 Nettoyage agents : {count} agent(s) inactif(s) supprimé(s) (timeout > {timeout_seconds}s).")

    return count


def block_device_jobs(device_id: str = None, local_ip: str = None) -> int:
    """
    v10.14.1: Envoie la commande BLOCK à tous les jobs actifs d'un device.
    Appelée automatiquement quand un admin bloque un device.

    Args:
        device_id: Fingerprint du device
        local_ip: IP locale du device

    Returns:
        Nombre de jobs bloqués
    """
    if not device_id and not local_ip:
        return 0

    active_statuses = {'RUNNING', 'PAUSED', 'PAUSING', 'RESUMING', 'PENDING', 'VERIFYING_SERVER'}
    blocked_count = 0

    with STATE_LOCK:
        state = _read_state()
        for job in state.get("jobs", []):
            # Vérifier si le job appartient au device (par fingerprint OU par IP)
            job_device_id = job.get("device_id")
            job_local_ip = job.get("local_ip")

            matches_device = (device_id and job_device_id == device_id)
            matches_ip = (local_ip and local_ip != "unknown" and job_local_ip == local_ip)

            if not (matches_device or matches_ip):
                continue

            # Vérifier si le job est actif
            if job.get("status") not in active_statuses:
                continue

            # Vérifier si pas déjà archivé/masqué
            if job.get("archived", False) or not job.get("visible", True):
                continue

            # Envoyer la commande BLOCK
            job["command"] = "BLOCK"
            job["command_time"] = time.time()
            job["status"] = "BLOCKED"
            blocked_count += 1
            logger.warning(f"🚫 Job {job.get('id')} bloqué (device: {device_id}, IP: {local_ip})")

        if blocked_count > 0:
            _save_state(state)

    return blocked_count


def unblock_device_jobs(device_id: str = None, local_ip: str = None) -> int:
    """
    v10.15.1: Remet les jobs BLOCKED d'un device en CANCELLED.

    Appelé quand un admin débloque un device pour que les jobs
    puissent être archivés/supprimés normalement.

    Args:
        device_id: Fingerprint du device
        local_ip: IP locale du device

    Returns:
        Nombre de jobs mis à jour
    """
    if not device_id and not local_ip:
        return 0

    updated_count = 0

    with STATE_LOCK:
        state = _read_state()
        for job in state.get("jobs", []):
            # Seulement les jobs BLOCKED
            if job.get("status") != "BLOCKED":
                continue

            # Vérifier si le job appartient au device
            job_device_id = job.get("device_id")
            job_local_ip = job.get("local_ip")

            matches_device = (device_id and job_device_id == device_id)
            matches_ip = (local_ip and local_ip != "unknown" and job_local_ip == local_ip)

            if not (matches_device or matches_ip):
                continue

            # Changer le statut en CANCELLED
            job["status"] = "CANCELLED"
            job["error_message"] = "Agent débloqué - tâche annulée"
            job["cancelled_by"] = "unblock"
            job["command"] = None
            updated_count += 1
            logger.info(f"✅ Job {job.get('id')} débloqué -> CANCELLED")

        if updated_count > 0:
            _save_state(state)

    return updated_count


def unarchive_specific_job(job_id: str) -> bool:
    """
    v11.0.1: Dé-archive un job spécifique (archived: false).
    Permet à l'utilisateur de récupérer une tâche archivée par erreur.

    Returns:
        True si le job a été dé-archivé, False sinon
    """
    with STATE_LOCK:
        state = _read_state()
        for job in state.get("jobs", []):
            if job.get("id") == job_id:
                if job.get("archived", False):
                    job["archived"] = False
                    _save_state(state)
                    logger.info(f"🔄 Job {job_id} dé-archivé (archived: false)")
                    return True
                else:
                    logger.warning(f"⚠️ Job {job_id} n'était pas archivé")
                    return False
        logger.warning(f"⚠️ Job {job_id} non trouvé pour dé-archivage")
        return False


def unarchive_all_jobs() -> int:
    """
    FONCTION DE DÉVELOPPEMENT UNIQUEMENT.
    Remet visible: true sur tous les jobs masqués.
    Utile pour tester sans modifier le JSON manuellement.
    Retourne le nombre de jobs rendus visibles.
    """
    count = 0
    with STATE_LOCK:
        state = _read_state()
        for job in state.get("jobs", []):
            if not job.get("visible", True):
                job["visible"] = True
                count += 1

        if count > 0:
            _save_state(state)
            logger.info(f"🔄 Dé-archivage : {count} job(s) rendu(s) visible(s) (DEV).")

    return count


def _auto_archive_failed_duplicates(state: dict, current_job_id: str, signature: str, current_created_at: float):
    """
    Archive automatiquement les jobs échoués avec la même signature
    que le job actuel qui vient de réussir (réparation).
    Fonction privée appelée uniquement par update_job_status().

    Note v9.7: Cette fonction est côté serveur uniquement.
    Aucun impact sur le code agent déjà déployé aux beta testeurs.

    Note v10.15.3: Cette logique reste utile pour le cas où l'utilisateur
    choisit "FORCE_NEW" (nouveau transfert) au lieu de "RESUME" (reprise).
    Dans ce cas, le nouveau job réussit et l'ancien FAILED est archivé.
    Si l'utilisateur choisit "RESUME", le même job est réutilisé et cette
    fonction ne trouvera pas de doublon à archiver (ce qui est correct).
    """
    failed_statuses = {"FAILED", "CORRUPTED", "FAILED_EJECT"}
    archived_count = 0

    for job in state.get("jobs", []):
        # Ignorer le job actuel
        if job.get("id") == current_job_id:
            continue

        # Vérifier : même signature + status échoué + plus ancien + pas encore archivé
        if (job.get("signature") == signature and
            job.get("status") in failed_statuses and
            job.get("created_at", 0) < current_created_at and
            not job.get("archived", False)):

            job["archived"] = True
            archived_count += 1
            logger.info(f"🗑️ Auto-archivage du job échoué {job.get('id')} (réparé avec succès par {current_job_id})")

    if archived_count > 0:
        logger.info(f"✅ {archived_count} job(s) échoué(s) auto-archivé(s) suite à réparation réussie")


def handle_agent_disconnect(agent_id: str) -> dict:
    """
    v10.18: Gère la déconnexion propre d'un agent.

    Appelé quand l'agent macOS s'arrête (Ctrl+C, SIGTERM, etc.).
    Cette fonction:
    1. Remet tous les jobs RESUME_AVAILABLE de cet agent en FAILED
    2. Supprime les heartbeats de l'agent
    3. Supprime les drives de l'agent

    Args:
        agent_id: ID de l'agent qui se déconnecte

    Returns:
        {
            "jobs_reset": N,     # Nombre de jobs RESUME_AVAILABLE → FAILED
            "agent_cleaned": bool # True si l'agent a été nettoyé
        }
    """
    jobs_reset = 0
    agent_cleaned = False

    with STATE_LOCK:
        state = _read_state()

        # v10.19.6: Retirer source_card_available des jobs de cet agent
        # Les statuts RESUME_AVAILABLE/REPAIR_AVAILABLE n'existent plus
        # On retire juste le flag source_card_available car la carte n'est plus accessible
        for job in state.get("jobs", []):
            if job.get("agent_id") != agent_id:
                continue

            # Si le job avait source_card_available, le retirer
            if job.get("source_card_available"):
                job["source_card_available"] = False
                job["source_card_agent_id"] = None
                job["source_card_mountpoint"] = None
                job["updated_at"] = time.time()
                jobs_reset += 1
                logger.info(f"📎 Job {job.get('id')}: source_card_available=False (agent déconnecté)")

        # 2. Supprimer les heartbeats et drives de l'agent
        if agent_id in state.get("heartbeats", {}):
            del state["heartbeats"][agent_id]
            agent_cleaned = True
            logger.info(f"🧹 Heartbeat supprimé pour {agent_id}")

        if agent_id in state.get("drives", {}):
            del state["drives"][agent_id]
            logger.info(f"🧹 Drives supprimés pour {agent_id}")

        # Sauvegarder si des modifications ont été faites
        if jobs_reset > 0 or agent_cleaned:
            _save_state(state)

    logger.info(f"🔌 Agent {agent_id} déconnecté: {jobs_reset} job(s) mis à jour (source_card_available=false)")

    return {
        "jobs_reset": jobs_reset,
        "agent_cleaned": agent_cleaned
    }


def clear_source_card_for_old_jobs(agent_id: str, mountpoint: str, exclude_job_id: str = None) -> int:
    """
    v10.19.7: Réinitialise source_card_available sur les anciens jobs d'une même carte.

    Quand un nouveau job est créé pour une carte, les anciens jobs de cette carte
    ne doivent plus afficher "Carte détectée" car la carte est maintenant utilisée
    par le nouveau job.

    Args:
        agent_id: ID de l'agent
        mountpoint: Point de montage de la carte (ex: /Volumes/SD_Card)
        exclude_job_id: ID du nouveau job à exclure (optionnel)

    Returns:
        Nombre de jobs mis à jour
    """
    jobs_cleared = 0

    with STATE_LOCK:
        state = _read_state()

        for job in state.get("jobs", []):
            # Même agent et même carte
            if job.get("agent_id") != agent_id:
                continue
            if job.get("drive_mountpoint") != mountpoint:
                continue
            # Ne pas toucher au nouveau job
            if exclude_job_id and job.get("id") == exclude_job_id:
                continue
            # Réinitialiser le flag si présent
            if job.get("source_card_available"):
                job["source_card_available"] = False
                job["source_card_agent_id"] = None
                job["source_card_mountpoint"] = None
                job["updated_at"] = time.time()
                jobs_cleared += 1
                logger.info(f"📎 Job {job.get('id')}: source_card_available=False (nouveau job créé)")

        if jobs_cleared > 0:
            _save_state(state)
            logger.info(f"🧹 {jobs_cleared} ancien(s) job(s) nettoyé(s) pour {mountpoint}")

    return jobs_cleared


# =============================================================================
# v11.0.10: GESTION DES SESSIONS DASHBOARD
# =============================================================================

def register_dashboard_session(session_id: str, token_name: str, role: str) -> None:
    """
    Enregistre ou met à jour une session dashboard.
    Appelé à chaque requête /api/state depuis le dashboard.
    """
    global _dashboard_sessions
    _dashboard_sessions[session_id] = {
        "token_name": token_name,
        "role": role,
        "last_seen": time.time()
    }


def get_active_dashboard_sessions() -> List[Dict[str, Any]]:
    """
    Retourne la liste des sessions dashboard actives.
    Nettoie automatiquement les sessions expirées.
    """
    global _dashboard_sessions
    now = time.time()

    # Nettoyer les sessions expirées
    expired = [sid for sid, data in _dashboard_sessions.items()
               if now - data["last_seen"] > DASHBOARD_SESSION_TIMEOUT]
    for sid in expired:
        del _dashboard_sessions[sid]

    # Retourner les sessions actives avec temps relatif
    active = []
    for session_id, data in _dashboard_sessions.items():
        age = now - data["last_seen"]
        active.append({
            "session_id": session_id[:8],  # Masquer partiellement l'ID
            "token_name": data["token_name"],
            "role": data["role"],
            "last_seen_ago": round(age, 1)
        })

    # Trier par dernière activité (plus récent en premier)
    active.sort(key=lambda x: x["last_seen_ago"])

    return active


# =============================================================================
# SESSIONS PWA (v11.1)
# =============================================================================

def register_pwa_session(session_id: str, token_name: str, role: str, user_agent: str = "") -> None:
    """
    Enregistre ou met à jour une session PWA (agent web).
    Appelé à chaque heartbeat depuis la PWA.
    """
    global _pwa_sessions
    _pwa_sessions[session_id] = {
        "token_name": token_name,
        "role": role,
        "user_agent": user_agent,
        "last_seen": time.time()
    }


def get_active_pwa_sessions() -> List[Dict[str, Any]]:
    """
    Retourne la liste des sessions PWA actives.
    Nettoie automatiquement les sessions expirées.
    """
    global _pwa_sessions
    now = time.time()

    # Nettoyer les sessions expirées
    expired = [sid for sid, data in _pwa_sessions.items()
               if now - data["last_seen"] > PWA_SESSION_TIMEOUT]
    for sid in expired:
        del _pwa_sessions[sid]

    # Retourner les sessions actives avec temps relatif
    active = []
    for session_id, data in _pwa_sessions.items():
        age = now - data["last_seen"]
        active.append({
            "session_id": session_id[:8],  # Masquer partiellement l'ID
            "token_name": data["token_name"],
            "role": data["role"],
            "last_seen_ago": round(age, 1)
        })

    # Trier par dernière activité (plus récent en premier)
    active.sort(key=lambda x: x["last_seen_ago"])

    return active


# =============================================================================
# v11.2: SYSTÈME DE TRAÇABILITÉ - HISTORIQUE DES ACTIONS
# =============================================================================

def add_history_entry(
    job_id: str,
    action: str,
    actor_type: str = "system",
    actor_name: str = None,
    actor_id: str = None,
    session_id: str = None,
    details: Dict[str, Any] = None
) -> bool:
    """
    v11.2: Ajoute une entrée dans l'historique d'un job.

    Cette fonction est le point central de traçabilité. Chaque action
    importante sur un job doit passer par ici.

    Args:
        job_id: ID du job concerné
        action: Type d'action (voir HistoryActionType)
        actor_type: "user", "agent", "system", ou "pwa"
        actor_name: Nom de l'acteur (token_name pour user, agent_id pour agent)
        actor_id: ID technique de l'acteur (optionnel)
        session_id: ID de session Dashboard/PWA (optionnel)
        details: Dictionnaire avec des détails supplémentaires (optionnel)

    Returns:
        True si l'entrée a été ajoutée, False sinon

    Example:
        add_history_entry(
            job_id="job_xxx",
            action="JOB_PAUSED",
            actor_type="user",
            actor_name="Rémi",
            session_id="abc123",
            details={"progress": 45}
        )
    """
    entry = {
        "timestamp": datetime.datetime.now().isoformat(),
        "action": action,
        "actor": {
            "type": actor_type
        }
    }

    # Ajouter les infos de l'acteur selon le type
    if actor_name:
        if actor_type == "user" or actor_type == "pwa":
            entry["actor"]["token_name"] = actor_name
        elif actor_type == "agent":
            entry["actor"]["agent_id"] = actor_name

    if actor_id:
        entry["actor"]["id"] = actor_id

    if session_id:
        entry["actor"]["session_id"] = session_id[:8] if len(session_id) > 8 else session_id

    # Ajouter les détails si présents
    if details:
        entry["details"] = details

    with STATE_LOCK:
        state = _read_state()
        for job in state.get("jobs", []):
            if job.get("id") == job_id:
                # Initialiser l'historique si absent
                if "history" not in job:
                    job["history"] = []

                # Ajouter l'entrée
                job["history"].append(entry)

                # Limiter la taille de l'historique (garder les 100 dernières entrées)
                if len(job["history"]) > 100:
                    job["history"] = job["history"][-100:]

                _save_state(state)
                logger.debug(f"📝 Historique {job_id}: {action} par {actor_type}:{actor_name}")
                return True

        logger.warning(f"⚠️ add_history_entry: job {job_id} non trouvé")
        return False


def get_job_history(job_id: str) -> List[Dict[str, Any]]:
    """
    v11.2: Récupère l'historique complet d'un job.

    Args:
        job_id: ID du job

    Returns:
        Liste des entrées d'historique (plus récent en dernier)
    """
    with STATE_LOCK:
        state = _read_state()
        for job in state.get("jobs", []):
            if job.get("id") == job_id:
                return job.get("history", [])
    return []


def create_history_actor_from_token(token_info: Dict[str, Any], session_id: str = None) -> Dict[str, Any]:
    """
    v11.2: Crée un dictionnaire actor à partir d'un token_info.

    Fonction utilitaire pour extraire les infos d'acteur depuis le token_info
    retourné par verify_token().

    Args:
        token_info: Dict avec name, role, permissions
        session_id: ID de session optionnel

    Returns:
        Dict avec actor_type, actor_name, session_id
    """
    return {
        "actor_type": "user",
        "actor_name": token_info.get("name", "Unknown"),
        "session_id": session_id
    }