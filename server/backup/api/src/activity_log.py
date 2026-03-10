"""
Module de gestion du log d'activité centralisé
O-GMIT v10.17 - F01 Mise à jour dynamique cadreur/caméra

Ce module gère un fichier JSON centralisé qui enregistre toutes les actions
importantes effectuées sur le système, quelle que soit la source
(dashboard, agent web PWA, agent macOS).

Actions loguées:
- DASHBOARD_START / DASHBOARD_STOP
- TASK_CREATED / TASK_COMPLETED / TASK_FAILED / TASK_CANCELLED
- METADATA_UPDATED (mise à jour cadreur/caméra/date avec déplacement fichiers)
- UPLOAD_STARTED / UPLOAD_COMPLETED (PWA)
- AGENT_CONNECTED / AGENT_DISCONNECTED
- CONFIG_CHANGED (modification settings)
- DEVICE_BLOCKED / DEVICE_UNBLOCKED
"""

import os
import json
import threading
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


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


# Chemin du fichier de log d'activité
ACTIVITY_LOG_FILE = os.environ.get("ACTIVITY_LOG_PATH", "/app/data/activity_log.json")

# Lock pour accès concurrent
_activity_lock = threading.RLock()

# Structure de base du fichier
_DEFAULT_STRUCTURE = {
    "version": "1.0",
    "entries": []
}

# Nombre maximum d'entrées à conserver (évite que le fichier grossisse indéfiniment)
MAX_ENTRIES = 10000

# Actions valides
VALID_ACTIONS = {
    "DASHBOARD_START",
    "DASHBOARD_STOP",
    "TASK_CREATED",
    "TASK_COMPLETED",
    "TASK_FAILED",
    "TASK_CANCELLED",
    "METADATA_UPDATED",
    "UPLOAD_STARTED",
    "UPLOAD_COMPLETED",
    "UPLOAD_FAILED",
    "AGENT_CONNECTED",
    "AGENT_DISCONNECTED",
    "CONFIG_CHANGED",
    "DEVICE_BLOCKED",
    "DEVICE_UNBLOCKED",
}

# Sources valides
VALID_SOURCES = {
    "dashboard",
    "pwa",
    "agent_macos",
    "api",
    "system"
}


def _ensure_log_file() -> Dict[str, Any]:
    """
    S'assure que le fichier de log existe et retourne son contenu.
    Crée le fichier avec la structure par défaut si inexistant.
    """
    try:
        if not os.path.exists(ACTIVITY_LOG_FILE):
            # Créer le répertoire parent si nécessaire
            makedirs_open(os.path.dirname(ACTIVITY_LOG_FILE))
            # Créer le fichier avec la structure par défaut
            with open(ACTIVITY_LOG_FILE, 'w', encoding='utf-8') as f:
                json.dump(_DEFAULT_STRUCTURE, f, indent=2, ensure_ascii=False)
            logger.info(f"📋 Fichier activity_log.json créé: {ACTIVITY_LOG_FILE}")
            return _DEFAULT_STRUCTURE.copy()

        with open(ACTIVITY_LOG_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            # Assurer que la structure est valide
            if "entries" not in data:
                data["entries"] = []
            if "version" not in data:
                data["version"] = "1.0"
            return data
    except json.JSONDecodeError:
        logger.error(f"❌ Fichier activity_log.json corrompu, réinitialisation")
        return _DEFAULT_STRUCTURE.copy()
    except Exception as e:
        logger.error(f"❌ Erreur lecture activity_log.json: {e}")
        return _DEFAULT_STRUCTURE.copy()


def _save_log(data: Dict[str, Any]) -> bool:
    """
    Sauvegarde le fichier de log de manière atomique.
    """
    try:
        dir_name = os.path.dirname(ACTIVITY_LOG_FILE)
        tmp_file = os.path.join(dir_name, "activity_log.tmp.json")

        # Écrire dans fichier temporaire
        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())

        # Vérifier que le JSON est valide
        with open(tmp_file, 'r', encoding='utf-8') as f:
            json.load(f)

        # Remplacement atomique
        os.replace(tmp_file, ACTIVITY_LOG_FILE)
        return True

    except Exception as e:
        logger.error(f"❌ Erreur sauvegarde activity_log.json: {e}")
        # Nettoyer le fichier temporaire
        if os.path.exists(tmp_file):
            try:
                os.remove(tmp_file)
            except OSError:
                pass
        return False


def log_activity(
    action: str,
    actor: str,
    source: str,
    details: Optional[Dict[str, Any]] = None
) -> bool:
    """
    Enregistre une nouvelle entrée dans le log d'activité.

    Args:
        action: Type d'action (doit être dans VALID_ACTIONS)
        actor: Nom de l'auteur de l'action (ex: "Remi", "Agent: MacBookPro-Remi")
        source: Source de l'action (dashboard, pwa, agent_macos, api, system)
        details: Dictionnaire de détails spécifiques à l'action

    Returns:
        True si l'entrée a été enregistrée avec succès
    """
    # Validation
    if action not in VALID_ACTIONS:
        logger.warning(f"⚠️ Action non reconnue: {action}")
        # On enregistre quand même mais on log un warning

    if source not in VALID_SOURCES:
        logger.warning(f"⚠️ Source non reconnue: {source}")
        source = "api"  # Fallback

    # Créer l'entrée
    entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "action": action,
        "actor": actor or "Inconnu",
        "source": source,
        "details": details or {}
    }

    with _activity_lock:
        data = _ensure_log_file()

        # Ajouter l'entrée au début (plus récent en premier)
        data["entries"].insert(0, entry)

        # Limiter le nombre d'entrées
        if len(data["entries"]) > MAX_ENTRIES:
            # Garder les MAX_ENTRIES plus récentes
            data["entries"] = data["entries"][:MAX_ENTRIES]
            logger.info(f"📋 Activity log truncated to {MAX_ENTRIES} entries")

        success = _save_log(data)

        if success:
            logger.debug(f"📋 Activity logged: {action} by {actor} ({source})")

        return success


def get_activity_log(
    limit: int = 100,
    offset: int = 0,
    action_filter: Optional[str] = None,
    source_filter: Optional[str] = None,
    since_days: Optional[int] = None
) -> Dict[str, Any]:
    """
    Récupère les entrées du log d'activité avec filtres optionnels.

    Args:
        limit: Nombre maximum d'entrées à retourner
        offset: Nombre d'entrées à sauter (pagination)
        action_filter: Filtrer par type d'action
        source_filter: Filtrer par source
        since_days: Filtrer les entrées des N derniers jours

    Returns:
        {
            "total": int,
            "filtered": int,
            "entries": [...],
            "has_more": bool
        }
    """
    with _activity_lock:
        data = _ensure_log_file()
        entries = data.get("entries", [])
        total = len(entries)

        # Appliquer les filtres
        filtered_entries = entries

        if action_filter:
            filtered_entries = [e for e in filtered_entries if e.get("action") == action_filter]

        if source_filter:
            filtered_entries = [e for e in filtered_entries if e.get("source") == source_filter]

        if since_days is not None and since_days > 0:
            from datetime import timedelta
            cutoff = datetime.utcnow() - timedelta(days=since_days)
            cutoff_iso = cutoff.isoformat() + "Z"
            filtered_entries = [e for e in filtered_entries if e.get("timestamp", "") >= cutoff_iso]

        filtered_count = len(filtered_entries)

        # Pagination
        paginated = filtered_entries[offset:offset + limit]
        has_more = (offset + limit) < filtered_count

        return {
            "total": total,
            "filtered": filtered_count,
            "entries": paginated,
            "has_more": has_more
        }


def get_activity_stats() -> Dict[str, Any]:
    """
    Retourne des statistiques sur le log d'activité.
    """
    with _activity_lock:
        data = _ensure_log_file()
        entries = data.get("entries", [])

        if not entries:
            return {
                "total_entries": 0,
                "actions_count": {},
                "sources_count": {},
                "oldest_entry": None,
                "newest_entry": None
            }

        # Compter par action
        actions_count = {}
        for entry in entries:
            action = entry.get("action", "UNKNOWN")
            actions_count[action] = actions_count.get(action, 0) + 1

        # Compter par source
        sources_count = {}
        for entry in entries:
            source = entry.get("source", "unknown")
            sources_count[source] = sources_count.get(source, 0) + 1

        return {
            "total_entries": len(entries),
            "actions_count": actions_count,
            "sources_count": sources_count,
            "oldest_entry": entries[-1].get("timestamp") if entries else None,
            "newest_entry": entries[0].get("timestamp") if entries else None
        }


def purge_old_entries(days: int = 30) -> int:
    """
    Supprime les entrées plus anciennes que N jours.

    Args:
        days: Nombre de jours de rétention

    Returns:
        Nombre d'entrées supprimées
    """
    from datetime import timedelta

    with _activity_lock:
        data = _ensure_log_file()
        entries = data.get("entries", [])
        original_count = len(entries)

        if not entries:
            return 0

        cutoff = datetime.utcnow() - timedelta(days=days)
        cutoff_iso = cutoff.isoformat() + "Z"

        # Garder uniquement les entrées récentes
        data["entries"] = [e for e in entries if e.get("timestamp", "") >= cutoff_iso]

        removed_count = original_count - len(data["entries"])

        if removed_count > 0:
            _save_log(data)
            logger.info(f"📋 Purged {removed_count} old activity log entries (> {days} days)")

        return removed_count


def format_entry_for_display(entry: Dict[str, Any]) -> str:
    """
    Formate une entrée pour affichage lisible par un humain.

    Args:
        entry: Entrée du log

    Returns:
        Chaîne formatée pour affichage
    """
    timestamp = entry.get("timestamp", "")
    action = entry.get("action", "UNKNOWN")
    actor = entry.get("actor", "Inconnu")
    source = entry.get("source", "?")
    details = entry.get("details", {})

    # Formater le timestamp
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        time_str = dt.strftime("%d/%m/%Y %H:%M:%S")
    except:
        time_str = timestamp

    # Formater le message selon l'action
    if action == "METADATA_UPDATED":
        changes = details.get("changes", {})
        change_parts = []
        for field, change in changes.items():
            change_parts.append(f"{field}: {change.get('from')} → {change.get('to')}")
        changes_str = ", ".join(change_parts) if change_parts else "modifications"
        return f"{time_str} | {actor} ({source}) a modifié une tâche: {changes_str}"

    elif action == "TASK_CREATED":
        project = details.get("project_name", "?")
        cadreur = details.get("cadreur", "?")
        camera = details.get("camera", "?")
        return f"{time_str} | {actor} ({source}) a créé une tâche: {project} / {cadreur} / {camera}"

    elif action == "TASK_COMPLETED":
        job_id = details.get("job_id", "?")
        return f"{time_str} | {actor} ({source}) - Tâche terminée: {job_id}"

    elif action == "TASK_FAILED":
        job_id = details.get("job_id", "?")
        error = details.get("error", "?")
        return f"{time_str} | {actor} ({source}) - Tâche échouée: {job_id} ({error})"

    elif action == "UPLOAD_STARTED":
        project = details.get("project_name", "?")
        return f"{time_str} | {actor} ({source}) a démarré un upload: {project}"

    elif action == "UPLOAD_COMPLETED":
        project = details.get("project_name", "?")
        return f"{time_str} | {actor} ({source}) - Upload terminé: {project}"

    elif action == "DEVICE_BLOCKED":
        device_id = details.get("device_id", "?")
        return f"{time_str} | {actor} ({source}) a bloqué le device: {device_id}"

    elif action == "DEVICE_UNBLOCKED":
        device_id = details.get("device_id", "?")
        return f"{time_str} | {actor} ({source}) a débloqué le device: {device_id}"

    elif action == "DASHBOARD_START":
        version = details.get("version", "?")
        return f"{time_str} | {actor} ({source}) - Dashboard démarré (v{version})"

    else:
        # Format générique
        return f"{time_str} | {action} | {actor} ({source}) | {details}"


# Fonctions helper pour les actions courantes

def log_task_created(
    actor: str,
    source: str,
    job_id: str,
    project_name: str,
    cadreur: str,
    camera: str,
    shoot_date: str,
    agent_id: Optional[str] = None
) -> bool:
    """Helper pour logger la création d'une tâche."""
    return log_activity(
        action="TASK_CREATED",
        actor=actor,
        source=source,
        details={
            "job_id": job_id,
            "project_name": project_name,
            "cadreur": cadreur,
            "camera": camera,
            "shoot_date": shoot_date,
            "agent_id": agent_id
        }
    )


def log_task_completed(actor: str, source: str, job_id: str, final_path: str) -> bool:
    """Helper pour logger la complétion d'une tâche."""
    return log_activity(
        action="TASK_COMPLETED",
        actor=actor,
        source=source,
        details={
            "job_id": job_id,
            "final_path": final_path
        }
    )


def log_task_failed(actor: str, source: str, job_id: str, error: str) -> bool:
    """Helper pour logger l'échec d'une tâche."""
    return log_activity(
        action="TASK_FAILED",
        actor=actor,
        source=source,
        details={
            "job_id": job_id,
            "error": error
        }
    )


def log_metadata_updated(
    actor: str,
    source: str,
    job_id: str,
    changes: Dict[str, Dict[str, str]],
    old_path: str,
    new_path: str,
    files_moved: int,
    total_size_bytes: int
) -> bool:
    """Helper pour logger une mise à jour de métadonnées avec déplacement."""
    return log_activity(
        action="METADATA_UPDATED",
        actor=actor,
        source=source,
        details={
            "job_id": job_id,
            "changes": changes,
            "old_path": old_path,
            "new_path": new_path,
            "files_moved": files_moved,
            "total_size_bytes": total_size_bytes
        }
    )


def log_device_blocked(actor: str, device_id: str, reason: Optional[str] = None) -> bool:
    """Helper pour logger le blocage d'un device."""
    return log_activity(
        action="DEVICE_BLOCKED",
        actor=actor,
        source="dashboard",
        details={
            "device_id": device_id,
            "reason": reason
        }
    )


def log_device_unblocked(actor: str, device_id: str) -> bool:
    """Helper pour logger le déblocage d'un device."""
    return log_activity(
        action="DEVICE_UNBLOCKED",
        actor=actor,
        source="dashboard",
        details={
            "device_id": device_id
        }
    )
