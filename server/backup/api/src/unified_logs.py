"""
Module de logs centralisés O-GMIT v10.18
Agrège tous les logs du système (API, Agents macOS, PWA, Dashboard)
avec filtrage par niveau, source, et période.

Niveaux de log:
- DEBUG: Détails techniques pour le développement
- INFO: Événements normaux du système
- WARNING: Situations anormales mais non critiques
- ERROR: Erreurs qui nécessitent attention

Sources:
- api: Serveur API FastAPI
- dashboard: Dashboard Streamlit
- agent_macos: Agent macOS natif
- pwa: Agent Web PWA
- system: Événements système (démarrage, arrêt, etc.)
"""

import os
import json
import threading
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Literal
from enum import Enum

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


# Chemin du fichier de logs centralisés
UNIFIED_LOGS_FILE = os.environ.get("UNIFIED_LOGS_PATH", "/app/data/unified_logs.json")

# Lock pour accès concurrent
_logs_lock = threading.RLock()

# Nombre maximum d'entrées (rotation automatique)
MAX_LOG_ENTRIES = 50000

# Types de niveaux et sources
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
LogSource = Literal["api", "dashboard", "agent_macos", "pwa", "system"]

# Constantes pour validation
VALID_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR"}
VALID_SOURCES = {"api", "dashboard", "agent_macos", "pwa", "system"}

# Structure par défaut
_DEFAULT_STRUCTURE = {
    "version": "2.0",
    "created_at": None,
    "entries": []
}


def _ensure_log_file() -> Dict[str, Any]:
    """Charge ou crée le fichier de logs."""
    try:
        if not os.path.exists(UNIFIED_LOGS_FILE):
            makedirs_open(os.path.dirname(UNIFIED_LOGS_FILE))
            data = _DEFAULT_STRUCTURE.copy()
            data["created_at"] = datetime.utcnow().isoformat() + "Z"
            data["entries"] = []
            with open(UNIFIED_LOGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info(f"📋 Fichier unified_logs.json créé: {UNIFIED_LOGS_FILE}")
            return data

        with open(UNIFIED_LOGS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if "entries" not in data:
                data["entries"] = []
            return data
    except json.JSONDecodeError:
        logger.error("❌ Fichier unified_logs.json corrompu, réinitialisation")
        data = _DEFAULT_STRUCTURE.copy()
        data["created_at"] = datetime.utcnow().isoformat() + "Z"
        data["entries"] = []
        return data
    except Exception as e:
        logger.error(f"❌ Erreur lecture unified_logs.json: {e}")
        data = _DEFAULT_STRUCTURE.copy()
        data["entries"] = []
        return data


def _save_logs(data: Dict[str, Any]) -> bool:
    """Sauvegarde atomique du fichier de logs."""
    try:
        dir_name = os.path.dirname(UNIFIED_LOGS_FILE)
        tmp_file = os.path.join(dir_name, "unified_logs.tmp.json")

        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())

        # Vérifier intégrité
        with open(tmp_file, 'r', encoding='utf-8') as f:
            json.load(f)

        os.replace(tmp_file, UNIFIED_LOGS_FILE)
        return True
    except Exception as e:
        logger.error(f"❌ Erreur sauvegarde unified_logs.json: {e}")
        return False


def log(
    level: LogLevel,
    source: LogSource,
    message: str,
    actor: Optional[str] = None,
    category: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    job_id: Optional[str] = None,
    client_id: Optional[str] = None
) -> bool:
    """
    Enregistre une entrée de log.

    Args:
        level: Niveau de log (DEBUG, INFO, WARNING, ERROR)
        source: Source du log (api, dashboard, agent_macos, pwa, system)
        message: Message principal du log
        actor: Qui a déclenché l'action (nom utilisateur, nom agent, etc.)
        category: Catégorie métier (auth, upload, job, config, etc.)
        details: Détails supplémentaires (dict libre)
        job_id: ID du job concerné (si applicable)
        client_id: ID du client/agent concerné (si applicable)

    Returns:
        True si le log a été enregistré
    """
    # Validation
    if level not in VALID_LEVELS:
        level = "INFO"
    if source not in VALID_SOURCES:
        source = "api"

    entry = {
        "id": f"log_{int(datetime.utcnow().timestamp() * 1000)}_{hash(message) % 10000:04d}",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "level": level,
        "source": source,
        "message": message,
        "actor": actor,
        "category": category,
        "details": details,
        "job_id": job_id,
        "client_id": client_id
    }

    # Nettoyer les None
    entry = {k: v for k, v in entry.items() if v is not None}

    with _logs_lock:
        data = _ensure_log_file()
        data["entries"].insert(0, entry)

        # Rotation si nécessaire
        if len(data["entries"]) > MAX_LOG_ENTRIES:
            data["entries"] = data["entries"][:MAX_LOG_ENTRIES]

        return _save_logs(data)


def get_logs(
    limit: int = 100,
    offset: int = 0,
    level: Optional[str] = None,
    source: Optional[str] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    job_id: Optional[str] = None,
    client_id: Optional[str] = None,
    since_hours: Optional[int] = None,
    since_days: Optional[int] = None
) -> Dict[str, Any]:
    """
    Récupère les logs avec filtres.

    Args:
        limit: Nombre max d'entrées à retourner
        offset: Pagination
        level: Filtrer par niveau (DEBUG, INFO, WARNING, ERROR)
        source: Filtrer par source (api, dashboard, agent_macos, pwa, system)
        category: Filtrer par catégorie métier
        search: Recherche texte dans message
        job_id: Filtrer par job ID
        client_id: Filtrer par client ID
        since_hours: Logs des N dernières heures
        since_days: Logs des N derniers jours

    Returns:
        {
            "total": int,
            "filtered": int,
            "entries": [...],
            "has_more": bool,
            "levels_count": {DEBUG: X, INFO: Y, ...},
            "sources_count": {api: X, pwa: Y, ...}
        }
    """
    with _logs_lock:
        data = _ensure_log_file()
        entries = data.get("entries", [])
        total = len(entries)

        # Calculer cutoff temporel
        cutoff_iso = None
        if since_hours:
            cutoff = datetime.utcnow() - timedelta(hours=since_hours)
            cutoff_iso = cutoff.isoformat() + "Z"
        elif since_days:
            cutoff = datetime.utcnow() - timedelta(days=since_days)
            cutoff_iso = cutoff.isoformat() + "Z"

        # Appliquer les filtres
        filtered = entries

        if cutoff_iso:
            filtered = [e for e in filtered if e.get("timestamp", "") >= cutoff_iso]

        if level:
            # Supporter niveau minimum (ex: WARNING = WARNING + ERROR)
            if level == "ERROR":
                filtered = [e for e in filtered if e.get("level") == "ERROR"]
            elif level == "WARNING":
                filtered = [e for e in filtered if e.get("level") in ("WARNING", "ERROR")]
            elif level == "INFO":
                filtered = [e for e in filtered if e.get("level") in ("INFO", "WARNING", "ERROR")]
            # DEBUG = tout

        if source:
            filtered = [e for e in filtered if e.get("source") == source]

        if category:
            filtered = [e for e in filtered if e.get("category") == category]

        if job_id:
            filtered = [e for e in filtered if e.get("job_id") == job_id]

        if client_id:
            filtered = [e for e in filtered if e.get("client_id") == client_id]

        if search:
            search_lower = search.lower()
            filtered = [e for e in filtered if search_lower in e.get("message", "").lower()]

        filtered_count = len(filtered)

        # Compter par niveau et source (sur les entrées filtrées)
        levels_count = {"DEBUG": 0, "INFO": 0, "WARNING": 0, "ERROR": 0}
        sources_count = {"api": 0, "dashboard": 0, "agent_macos": 0, "pwa": 0, "system": 0}

        for e in filtered:
            lvl = e.get("level", "INFO")
            if lvl in levels_count:
                levels_count[lvl] += 1
            src = e.get("source", "api")
            if src in sources_count:
                sources_count[src] += 1

        # Pagination
        paginated = filtered[offset:offset + limit]
        has_more = (offset + limit) < filtered_count

        return {
            "total": total,
            "filtered": filtered_count,
            "entries": paginated,
            "has_more": has_more,
            "levels_count": levels_count,
            "sources_count": sources_count
        }


def get_logs_stats() -> Dict[str, Any]:
    """Retourne des statistiques globales sur les logs."""
    with _logs_lock:
        data = _ensure_log_file()
        entries = data.get("entries", [])

        if not entries:
            return {
                "total_entries": 0,
                "levels_count": {},
                "sources_count": {},
                "categories_count": {},
                "oldest_entry": None,
                "newest_entry": None,
                "errors_last_hour": 0,
                "warnings_last_hour": 0
            }

        levels_count = {}
        sources_count = {}
        categories_count = {}

        # Stats dernière heure
        one_hour_ago = (datetime.utcnow() - timedelta(hours=1)).isoformat() + "Z"
        errors_last_hour = 0
        warnings_last_hour = 0

        for entry in entries:
            # Compter par niveau
            lvl = entry.get("level", "INFO")
            levels_count[lvl] = levels_count.get(lvl, 0) + 1

            # Compter par source
            src = entry.get("source", "api")
            sources_count[src] = sources_count.get(src, 0) + 1

            # Compter par catégorie
            cat = entry.get("category")
            if cat:
                categories_count[cat] = categories_count.get(cat, 0) + 1

            # Erreurs/warnings dernière heure
            ts = entry.get("timestamp", "")
            if ts >= one_hour_ago:
                if lvl == "ERROR":
                    errors_last_hour += 1
                elif lvl == "WARNING":
                    warnings_last_hour += 1

        return {
            "total_entries": len(entries),
            "levels_count": levels_count,
            "sources_count": sources_count,
            "categories_count": categories_count,
            "oldest_entry": entries[-1].get("timestamp") if entries else None,
            "newest_entry": entries[0].get("timestamp") if entries else None,
            "errors_last_hour": errors_last_hour,
            "warnings_last_hour": warnings_last_hour
        }


def purge_old_logs(days: int = 7) -> int:
    """Supprime les logs plus anciens que N jours."""
    with _logs_lock:
        data = _ensure_log_file()
        entries = data.get("entries", [])
        original_count = len(entries)

        if not entries:
            return 0

        cutoff = datetime.utcnow() - timedelta(days=days)
        cutoff_iso = cutoff.isoformat() + "Z"

        data["entries"] = [e for e in entries if e.get("timestamp", "") >= cutoff_iso]
        removed = original_count - len(data["entries"])

        if removed > 0:
            _save_logs(data)
            logger.info(f"📋 Purged {removed} old log entries (> {days} days)")

        return removed


def clear_all_logs() -> bool:
    """Vide tous les logs (action admin)."""
    with _logs_lock:
        data = _DEFAULT_STRUCTURE.copy()
        data["created_at"] = datetime.utcnow().isoformat() + "Z"
        data["entries"] = []
        return _save_logs(data)


# === Fonctions helper par niveau ===

def debug(source: LogSource, message: str, **kwargs) -> bool:
    """Log niveau DEBUG."""
    return log("DEBUG", source, message, **kwargs)


def info(source: LogSource, message: str, **kwargs) -> bool:
    """Log niveau INFO."""
    return log("INFO", source, message, **kwargs)


def warning(source: LogSource, message: str, **kwargs) -> bool:
    """Log niveau WARNING."""
    return log("WARNING", source, message, **kwargs)


def error(source: LogSource, message: str, **kwargs) -> bool:
    """Log niveau ERROR."""
    return log("ERROR", source, message, **kwargs)


# === Fonctions helper par catégorie métier ===

def log_auth(level: LogLevel, source: LogSource, message: str, actor: str = None, **kwargs) -> bool:
    """Log lié à l'authentification."""
    return log(level, source, message, actor=actor, category="auth", **kwargs)


def log_job(level: LogLevel, source: LogSource, message: str, job_id: str, actor: str = None, **kwargs) -> bool:
    """Log lié aux jobs/tâches."""
    return log(level, source, message, actor=actor, category="job", job_id=job_id, **kwargs)


def log_upload(level: LogLevel, source: LogSource, message: str, client_id: str = None, job_id: str = None, **kwargs) -> bool:
    """Log lié aux uploads."""
    return log(level, source, message, category="upload", client_id=client_id, job_id=job_id, **kwargs)


def log_config(level: LogLevel, source: LogSource, message: str, actor: str = None, **kwargs) -> bool:
    """Log lié à la configuration."""
    return log(level, source, message, actor=actor, category="config", **kwargs)


def log_system(level: LogLevel, message: str, **kwargs) -> bool:
    """Log système."""
    return log(level, "system", message, category="system", **kwargs)


def log_agent(level: LogLevel, source: LogSource, message: str, client_id: str, **kwargs) -> bool:
    """Log lié aux agents (connexion, déconnexion, heartbeat)."""
    return log(level, source, message, category="agent", client_id=client_id, **kwargs)
