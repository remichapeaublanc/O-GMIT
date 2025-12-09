"""
O-GMIT Brique 2 - Database Module
==================================
Schéma optimisé pour :
- Déduplication par deep_hash (signature fichier améliorée)
- Gestion des doublons avec copie de proxy
- Support 1M+ fichiers avec index optimisés
- Export CSV minimal

Tables:
- tasks: Tâches de préparation (1 par carte/dossier)
- rushes: Fichiers vidéo/audio indexés avec métadonnées
- symbiotes: Fichiers métadonnées associés (XML, SRT, etc.)
- proxies: Index des proxies générés

v2.0 - 2025-12-08
"""

import os
import sqlite3
import json
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path
from contextlib import contextmanager
from enum import Enum
import logging
import csv
import io

logger = logging.getLogger(__name__)

# Chemin de la base de données
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
DB_PATH = os.path.join(DATA_DIR, "prep_index.db")


# =============================================================================
# ENUMS
# =============================================================================

class TaskStatus(Enum):
    """Statuts des tâches de préparation"""
    PENDING = "PENDING"           # En attente de traitement
    SCANNING = "SCANNING"         # Scan des fichiers en cours
    HASHING = "HASHING"           # Calcul des signatures
    EXTRACTING = "EXTRACTING"     # Extraction métadonnées
    PROXYING = "PROXYING"         # Génération proxies en cours
    VERIFYING = "VERIFYING"       # Vérification miroir
    SUCCESS = "SUCCESS"           # Terminé avec succès
    WARNING = "WARNING"           # Terminé avec avertissements
    ERROR = "ERROR"               # Échec
    PAUSED = "PAUSED"             # Mis en pause manuellement


class TaskSource(Enum):
    """Source de création de la tâche"""
    WEBHOOK = "webhook"           # Notification depuis Brique 1
    POLL = "poll"                 # Polling Brique 1
    MANUAL = "manual"             # Création manuelle


class RushCategory(Enum):
    """Catégorie de fichier rush"""
    VIDEO = "video"
    AUDIO = "audio"


class ProxyStatus(Enum):
    """Statuts de génération proxy"""
    PENDING = "PENDING"           # En attente
    QUEUED = "QUEUED"             # Dans la file d'attente
    PROCESSING = "PROCESSING"     # En cours de génération
    SUCCESS = "SUCCESS"           # Généré avec succès
    COPIED = "COPIED"             # Copié depuis un doublon
    SKIPPED = "SKIPPED"           # Ignoré (action manuelle)
    ERROR = "ERROR"               # Erreur de génération


class MetadataConfidence(Enum):
    """Niveaux de confiance des métadonnées"""
    CERTAIN = "CERTAIN"           # FFprobe + sidecar concordants
    RELIABLE = "RELIABLE"         # FFprobe seul, données complètes
    UNCERTAIN = "UNCERTAIN"       # Sidecar seul OU FFprobe partiel
    COPIED = "COPIED"             # Copiées depuis un doublon
    ABSENT = "ABSENT"             # Aucune source disponible


class Priority(Enum):
    """Niveaux de priorité"""
    URGENT = 0      # P0 - Traitement immédiat
    FIFO = 1        # P1 - Ordre d'arrivée (défaut)
    BATCH = 2       # P2 - Traitement différé


# =============================================================================
# SCHÉMA SQL
# =============================================================================

SCHEMA = """
-- =============================================================================
-- TABLE: tasks
-- Tâches de préparation (1 par carte mémoire ou dossier manuel)
-- =============================================================================
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,

    -- Source de la tâche
    source_type TEXT NOT NULL,          -- webhook, poll, manual
    job_id TEXT,                        -- Référence Brique 1 (NULL si manuel)
    source_path TEXT NOT NULL,          -- Chemin du dossier source

    -- Contexte tournage
    operator_name TEXT,
    camera_name TEXT,
    shoot_date TEXT,
    manufacturer TEXT,                  -- RED, SONY, GOPRO, etc.

    -- Priorité et statut
    priority INTEGER DEFAULT 1,
    status TEXT DEFAULT 'PENDING',
    error_message TEXT,

    -- Statistiques (mises à jour pendant le traitement)
    total_files INTEGER DEFAULT 0,
    rush_count INTEGER DEFAULT 0,
    symbiote_count INTEGER DEFAULT 0,
    duplicate_count INTEGER DEFAULT 0,
    proxy_generated INTEGER DEFAULT 0,
    proxy_copied INTEGER DEFAULT 0,
    proxy_error INTEGER DEFAULT 0,

    -- Timestamps
    created_at TEXT,
    started_at TEXT,
    completed_at TEXT,
    updated_at TEXT
);

-- =============================================================================
-- TABLE: rushes
-- Fichiers vidéo/audio avec métadonnées et statut proxy
-- =============================================================================
CREATE TABLE IF NOT EXISTS rushes (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,

    -- Identité fichier
    deep_hash TEXT NOT NULL,            -- Signature fichier (début + milieu + fin + taille)
    file_size INTEGER NOT NULL,
    source_path TEXT NOT NULL,          -- Chemin complet du fichier source
    relative_path TEXT NOT NULL,        -- Chemin relatif dans le dossier tâche
    filename TEXT NOT NULL,
    extension TEXT,
    category TEXT,                      -- video, audio

    -- Déduplication
    is_duplicate BOOLEAN DEFAULT 0,
    duplicate_of_id TEXT,               -- Référence au rush original (self-ref)
    first_seen_at TEXT,                 -- Quand ce hash a été vu pour la 1ère fois

    -- Métadonnées techniques (extraites par FFprobe)
    duration_ms INTEGER,
    framerate TEXT,                     -- "23.976", "25", "29.97"
    resolution TEXT,                    -- "3840x2160"
    codec_video TEXT,
    codec_audio TEXT,
    color_profile TEXT,                 -- "S-Log3", "Rec709", "HLG"
    timecode_start TEXT,                -- "01:00:00:00"
    audio_channels INTEGER,
    audio_sample_rate INTEGER,
    bit_depth INTEGER,

    -- Fiabilité des métadonnées
    metadata_source TEXT,               -- ffprobe, sidecar, both, copied
    metadata_confidence TEXT,

    -- Statut proxy
    proxy_status TEXT DEFAULT 'PENDING',
    proxy_id TEXT,                      -- FK vers proxies.id
    proxy_queued_at TEXT,               -- Quand ajouté à la queue

    -- Actions manuelles
    manual_action TEXT,                 -- NULL, RETRY, SKIP, FORCE
    manual_notes TEXT,

    -- Timestamps
    created_at TEXT,
    updated_at TEXT,

    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
    FOREIGN KEY (duplicate_of_id) REFERENCES rushes(id) ON DELETE SET NULL
);

-- =============================================================================
-- TABLE: symbiotes
-- Fichiers métadonnées associés (XML, SRT, ALE, etc.)
-- =============================================================================
CREATE TABLE IF NOT EXISTS symbiotes (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    rush_id TEXT,                       -- Référence au rush associé (si identifiable)

    -- Identité fichier
    source_path TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    filename TEXT NOT NULL,
    extension TEXT,
    file_size INTEGER,

    -- Type de symbiote
    symbiote_type TEXT,                 -- xml, srt, ale, bim, etc.

    -- Timestamps
    created_at TEXT,

    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
    FOREIGN KEY (rush_id) REFERENCES rushes(id) ON DELETE SET NULL
);

-- =============================================================================
-- TABLE: proxies
-- Index des fichiers proxy générés
-- =============================================================================
CREATE TABLE IF NOT EXISTS proxies (
    id TEXT PRIMARY KEY,
    rush_id TEXT NOT NULL,

    -- Fichier proxy
    proxy_path TEXT NOT NULL,           -- Chemin complet du proxy
    proxy_size INTEGER,

    -- Source de génération
    generation_type TEXT NOT NULL,      -- generated, copied
    copied_from_proxy_id TEXT,          -- Si copié, référence au proxy source
    generation_duration_ms INTEGER,     -- Temps de génération (pour stats)

    -- Métadonnées copiées (pour export autonome sans jointure)
    metadata_snapshot TEXT,             -- JSON avec métadonnées du rush

    -- Timestamps
    created_at TEXT,

    FOREIGN KEY (rush_id) REFERENCES rushes(id) ON DELETE CASCADE,
    FOREIGN KEY (copied_from_proxy_id) REFERENCES proxies(id) ON DELETE SET NULL
);

-- =============================================================================
-- TABLE: queue_state
-- État de la file d'attente (pour mode pause/resume)
-- =============================================================================
CREATE TABLE IF NOT EXISTS queue_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),  -- Une seule ligne
    is_paused BOOLEAN DEFAULT 0,
    paused_at TEXT,
    paused_by TEXT,                     -- 'user' ou 'system'
    resume_at TEXT
);

-- Initialiser l'état de la queue
INSERT OR IGNORE INTO queue_state (id, is_paused) VALUES (1, 0);

-- =============================================================================
-- INDEX pour performance (1M+ fichiers)
-- =============================================================================
CREATE INDEX IF NOT EXISTS idx_rushes_deep_hash ON rushes(deep_hash);
CREATE INDEX IF NOT EXISTS idx_rushes_task_id ON rushes(task_id);
CREATE INDEX IF NOT EXISTS idx_rushes_is_duplicate ON rushes(is_duplicate);
CREATE INDEX IF NOT EXISTS idx_rushes_proxy_status ON rushes(proxy_status);
CREATE INDEX IF NOT EXISTS idx_rushes_proxy_queued ON rushes(proxy_status, proxy_queued_at);

CREATE INDEX IF NOT EXISTS idx_symbiotes_task_id ON symbiotes(task_id);
CREATE INDEX IF NOT EXISTS idx_symbiotes_rush_id ON symbiotes(rush_id);

CREATE INDEX IF NOT EXISTS idx_proxies_rush_id ON proxies(rush_id);
CREATE INDEX IF NOT EXISTS idx_proxies_path ON proxies(proxy_path);

CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_priority ON tasks(priority, created_at);
CREATE INDEX IF NOT EXISTS idx_tasks_job_id ON tasks(job_id);

-- =============================================================================
-- PRAGMA pour performance
-- =============================================================================
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA cache_size=10000;
PRAGMA temp_store=MEMORY;
"""


# =============================================================================
# CONNEXION ET INITIALISATION
# =============================================================================

def init_database() -> None:
    """
    Initialise la base de données et crée les tables si nécessaires.

    Robustesse: vérifie que toutes les tables requises existent,
    même si le fichier DB existait déjà (vide ou corrompu).
    """
    os.makedirs(DATA_DIR, exist_ok=True)

    REQUIRED_TABLES = {'tasks', 'rushes', 'symbiotes', 'proxies', 'queue_state'}

    with get_connection() as conn:
        # Vérifier les tables existantes
        existing = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}

        missing = REQUIRED_TABLES - existing

        if missing:
            logger.info(f"Tables manquantes détectées: {missing} - Création du schéma...")
            conn.executescript(SCHEMA)
            conn.commit()

            # Vérification post-création
            existing_after = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
            still_missing = REQUIRED_TABLES - existing_after

            if still_missing:
                logger.error(f"ERREUR: Tables toujours manquantes après init: {still_missing}")
                raise RuntimeError(f"Échec création tables: {still_missing}")

            logger.info(f"Base de données créée avec succès: {REQUIRED_TABLES}")
        else:
            logger.info(f"Base de données OK: {len(existing)} tables existantes")

    logger.info(f"Base de données initialisée: {DB_PATH}")


@contextmanager
def get_connection():
    """Context manager pour les connexions SQLite."""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def _now() -> str:
    """Retourne le timestamp actuel en ISO format."""
    return datetime.now().isoformat()


def _generate_id(prefix: str = "prep") -> str:
    """Génère un ID unique."""
    import uuid
    return f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"


# =============================================================================
# CRUD TASKS
# =============================================================================

def create_task(
    source_path: str,
    source_type: str = "manual",
    job_id: Optional[str] = None,
    operator_name: Optional[str] = None,
    camera_name: Optional[str] = None,
    shoot_date: Optional[str] = None,
    manufacturer: Optional[str] = None,
    priority: int = 1,
) -> str:
    """Crée une nouvelle tâche de préparation."""
    task_id = _generate_id("task")
    now = _now()

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO tasks (
                id, source_type, job_id, source_path,
                operator_name, camera_name, shoot_date, manufacturer,
                priority, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            task_id, source_type, job_id, source_path,
            operator_name, camera_name, shoot_date, manufacturer,
            priority, TaskStatus.PENDING.value, now, now
        ))
        conn.commit()

    logger.info(f"Tâche créée: {task_id} (source: {source_path})")
    return task_id


def get_task(task_id: str) -> Optional[Dict[str, Any]]:
    """Récupère une tâche par son ID."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        return dict(row) if row else None


def get_task_by_job_id(job_id: str) -> Optional[Dict[str, Any]]:
    """Récupère une tâche par son job_id Brique 1."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM tasks WHERE job_id = ?", (job_id,)
        ).fetchone()
        return dict(row) if row else None


def get_all_tasks(
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    """Récupère toutes les tâches avec filtrage optionnel."""
    with get_connection() as conn:
        if status:
            rows = conn.execute("""
                SELECT * FROM tasks
                WHERE status = ?
                ORDER BY priority ASC, created_at DESC
                LIMIT ? OFFSET ?
            """, (status, limit, offset)).fetchall()
        else:
            rows = conn.execute("""
                SELECT * FROM tasks
                ORDER BY priority ASC, created_at DESC
                LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()
        return [dict(row) for row in rows]


def update_task_status(
    task_id: str,
    status: str,
    error_message: Optional[str] = None,
) -> None:
    """Met à jour le statut d'une tâche."""
    now = _now()

    with get_connection() as conn:
        if status == TaskStatus.SCANNING.value:
            conn.execute("""
                UPDATE tasks SET status = ?, started_at = ?, updated_at = ?
                WHERE id = ?
            """, (status, now, now, task_id))
        elif status in [TaskStatus.SUCCESS.value, TaskStatus.WARNING.value, TaskStatus.ERROR.value]:
            conn.execute("""
                UPDATE tasks SET status = ?, error_message = ?, completed_at = ?, updated_at = ?
                WHERE id = ?
            """, (status, error_message, now, now, task_id))
        else:
            conn.execute("""
                UPDATE tasks SET status = ?, error_message = ?, updated_at = ?
                WHERE id = ?
            """, (status, error_message, now, task_id))
        conn.commit()


def update_task_stats(task_id: str) -> None:
    """Recalcule et met à jour les statistiques d'une tâche."""
    with get_connection() as conn:
        stats = conn.execute("""
            SELECT
                COUNT(*) as rush_count,
                SUM(CASE WHEN is_duplicate = 1 THEN 1 ELSE 0 END) as duplicate_count,
                SUM(CASE WHEN proxy_status = 'SUCCESS' THEN 1 ELSE 0 END) as proxy_generated,
                SUM(CASE WHEN proxy_status = 'COPIED' THEN 1 ELSE 0 END) as proxy_copied,
                SUM(CASE WHEN proxy_status = 'ERROR' THEN 1 ELSE 0 END) as proxy_error
            FROM rushes WHERE task_id = ?
        """, (task_id,)).fetchone()

        symbiote_count = conn.execute(
            "SELECT COUNT(*) FROM symbiotes WHERE task_id = ?", (task_id,)
        ).fetchone()[0]

        total_files = (stats["rush_count"] or 0) + (symbiote_count or 0)

        conn.execute("""
            UPDATE tasks SET
                total_files = ?,
                rush_count = ?,
                symbiote_count = ?,
                duplicate_count = ?,
                proxy_generated = ?,
                proxy_copied = ?,
                proxy_error = ?,
                updated_at = ?
            WHERE id = ?
        """, (
            total_files,
            stats["rush_count"] or 0,
            symbiote_count or 0,
            stats["duplicate_count"] or 0,
            stats["proxy_generated"] or 0,
            stats["proxy_copied"] or 0,
            stats["proxy_error"] or 0,
            _now(),
            task_id
        ))
        conn.commit()


def update_task_priority(task_id: str, priority: int) -> None:
    """Met à jour la priorité d'une tâche."""
    with get_connection() as conn:
        conn.execute("""
            UPDATE tasks SET priority = ?, updated_at = ?
            WHERE id = ?
        """, (priority, _now(), task_id))
        conn.commit()


# =============================================================================
# CRUD RUSHES
# =============================================================================

def create_rush(
    task_id: str,
    deep_hash: str,
    file_size: int,
    source_path: str,
    relative_path: str,
    filename: str,
    extension: str,
    category: str,
) -> str:
    """Crée un nouveau rush dans la base."""
    rush_id = _generate_id("rush")
    now = _now()

    # Vérifier si ce hash existe déjà (déduplication)
    existing = get_rush_by_hash(deep_hash)
    is_duplicate = existing is not None
    duplicate_of_id = existing["id"] if existing else None
    first_seen_at = existing["first_seen_at"] if existing else now

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO rushes (
                id, task_id, deep_hash, file_size, source_path, relative_path,
                filename, extension, category, is_duplicate, duplicate_of_id,
                first_seen_at, proxy_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            rush_id, task_id, deep_hash, file_size, source_path, relative_path,
            filename, extension, category, is_duplicate, duplicate_of_id,
            first_seen_at, ProxyStatus.PENDING.value, now, now
        ))
        conn.commit()

    if is_duplicate:
        logger.debug(f"Rush doublon détecté: {filename} (original: {duplicate_of_id})")

    return rush_id


def create_rushes_batch(task_id: str, rushes: List[Dict[str, Any]]) -> int:
    """Crée plusieurs rushes en batch avec détection de doublons."""
    now = _now()
    count = 0

    with get_connection() as conn:
        for r in rushes:
            rush_id = _generate_id("rush")
            deep_hash = r["deep_hash"]

            # Vérifier doublon
            existing = conn.execute(
                "SELECT id, first_seen_at FROM rushes WHERE deep_hash = ? LIMIT 1",
                (deep_hash,)
            ).fetchone()

            is_duplicate = existing is not None
            duplicate_of_id = existing["id"] if existing else None
            first_seen_at = existing["first_seen_at"] if existing else now

            conn.execute("""
                INSERT INTO rushes (
                    id, task_id, deep_hash, file_size, source_path, relative_path,
                    filename, extension, category, is_duplicate, duplicate_of_id,
                    first_seen_at, proxy_status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                rush_id, task_id, deep_hash, r["file_size"], r["source_path"],
                r["relative_path"], r["filename"], r["extension"], r["category"],
                is_duplicate, duplicate_of_id, first_seen_at,
                ProxyStatus.PENDING.value, now, now
            ))
            count += 1

        conn.commit()

    logger.info(f"Créé {count} rushes pour tâche {task_id}")
    return count


def get_rush(rush_id: str) -> Optional[Dict[str, Any]]:
    """Récupère un rush par son ID."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM rushes WHERE id = ?", (rush_id,)
        ).fetchone()
        return dict(row) if row else None


def get_rush_by_hash(deep_hash: str) -> Optional[Dict[str, Any]]:
    """Récupère le premier rush avec ce hash (l'original)."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM rushes WHERE deep_hash = ? ORDER BY first_seen_at ASC LIMIT 1",
            (deep_hash,)
        ).fetchone()
        return dict(row) if row else None


def get_rushes_by_task(
    task_id: str,
    proxy_status: Optional[str] = None,
    is_duplicate: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """Récupère tous les rushes d'une tâche."""
    with get_connection() as conn:
        query = "SELECT * FROM rushes WHERE task_id = ?"
        params = [task_id]

        if proxy_status:
            query += " AND proxy_status = ?"
            params.append(proxy_status)

        if is_duplicate is not None:
            query += " AND is_duplicate = ?"
            params.append(1 if is_duplicate else 0)

        query += " ORDER BY relative_path"
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]


def update_rush_metadata(
    rush_id: str,
    duration_ms: Optional[int] = None,
    framerate: Optional[str] = None,
    resolution: Optional[str] = None,
    codec_video: Optional[str] = None,
    codec_audio: Optional[str] = None,
    color_profile: Optional[str] = None,
    timecode_start: Optional[str] = None,
    audio_channels: Optional[int] = None,
    audio_sample_rate: Optional[int] = None,
    bit_depth: Optional[int] = None,
    metadata_source: Optional[str] = None,
    metadata_confidence: Optional[str] = None,
) -> None:
    """Met à jour les métadonnées d'un rush."""
    with get_connection() as conn:
        conn.execute("""
            UPDATE rushes SET
                duration_ms = COALESCE(?, duration_ms),
                framerate = COALESCE(?, framerate),
                resolution = COALESCE(?, resolution),
                codec_video = COALESCE(?, codec_video),
                codec_audio = COALESCE(?, codec_audio),
                color_profile = COALESCE(?, color_profile),
                timecode_start = COALESCE(?, timecode_start),
                audio_channels = COALESCE(?, audio_channels),
                audio_sample_rate = COALESCE(?, audio_sample_rate),
                bit_depth = COALESCE(?, bit_depth),
                metadata_source = COALESCE(?, metadata_source),
                metadata_confidence = COALESCE(?, metadata_confidence),
                updated_at = ?
            WHERE id = ?
        """, (
            duration_ms, framerate, resolution, codec_video, codec_audio,
            color_profile, timecode_start, audio_channels, audio_sample_rate,
            bit_depth, metadata_source, metadata_confidence, _now(), rush_id
        ))
        conn.commit()


def copy_metadata_from_duplicate(rush_id: str, original_id: str) -> None:
    """Copie les métadonnées d'un rush original vers un doublon."""
    with get_connection() as conn:
        original = conn.execute(
            """SELECT duration_ms, framerate, resolution, codec_video, codec_audio,
                      color_profile, timecode_start, audio_channels, audio_sample_rate, bit_depth
               FROM rushes WHERE id = ?""",
            (original_id,)
        ).fetchone()

        if original:
            conn.execute("""
                UPDATE rushes SET
                    duration_ms = ?, framerate = ?, resolution = ?, codec_video = ?,
                    codec_audio = ?, color_profile = ?, timecode_start = ?,
                    audio_channels = ?, audio_sample_rate = ?, bit_depth = ?,
                    metadata_source = 'copied', metadata_confidence = 'COPIED',
                    updated_at = ?
                WHERE id = ?
            """, (
                original["duration_ms"], original["framerate"], original["resolution"],
                original["codec_video"], original["codec_audio"], original["color_profile"],
                original["timecode_start"], original["audio_channels"],
                original["audio_sample_rate"], original["bit_depth"], _now(), rush_id
            ))
            conn.commit()
            logger.debug(f"Métadonnées copiées de {original_id} vers {rush_id}")


def update_rush_proxy_status(
    rush_id: str,
    proxy_status: str,
    proxy_id: Optional[str] = None,
) -> None:
    """Met à jour le statut proxy d'un rush."""
    now = _now()
    with get_connection() as conn:
        if proxy_status == ProxyStatus.QUEUED.value:
            conn.execute("""
                UPDATE rushes SET proxy_status = ?, proxy_queued_at = ?, updated_at = ?
                WHERE id = ?
            """, (proxy_status, now, now, rush_id))
        else:
            conn.execute("""
                UPDATE rushes SET proxy_status = ?, proxy_id = ?, updated_at = ?
                WHERE id = ?
            """, (proxy_status, proxy_id, now, rush_id))
        conn.commit()


def update_rush_manual_action(rush_id: str, action: str, notes: Optional[str] = None) -> None:
    """Définit une action manuelle sur un rush."""
    with get_connection() as conn:
        conn.execute("""
            UPDATE rushes SET manual_action = ?, manual_notes = ?, updated_at = ?
            WHERE id = ?
        """, (action, notes, _now(), rush_id))
        conn.commit()


# =============================================================================
# CRUD SYMBIOTES
# =============================================================================

def create_symbiote(
    task_id: str,
    source_path: str,
    relative_path: str,
    filename: str,
    extension: str,
    file_size: int,
    symbiote_type: Optional[str] = None,
    rush_id: Optional[str] = None,
) -> str:
    """Crée un nouveau symbiote."""
    symbiote_id = _generate_id("sym")

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO symbiotes (
                id, task_id, rush_id, source_path, relative_path,
                filename, extension, file_size, symbiote_type, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            symbiote_id, task_id, rush_id, source_path, relative_path,
            filename, extension, file_size, symbiote_type, _now()
        ))
        conn.commit()

    return symbiote_id


def create_symbiotes_batch(task_id: str, symbiotes: List[Dict[str, Any]]) -> int:
    """Crée plusieurs symbiotes en batch."""
    now = _now()
    count = 0

    with get_connection() as conn:
        for s in symbiotes:
            symbiote_id = _generate_id("sym")
            conn.execute("""
                INSERT INTO symbiotes (
                    id, task_id, source_path, relative_path,
                    filename, extension, file_size, symbiote_type, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbiote_id, task_id, s["source_path"], s["relative_path"],
                s["filename"], s["extension"], s["file_size"],
                s.get("symbiote_type"), now
            ))
            count += 1
        conn.commit()

    logger.info(f"Créé {count} symbiotes pour tâche {task_id}")
    return count


# =============================================================================
# CRUD PROXIES
# =============================================================================

def create_proxy(
    rush_id: str,
    proxy_path: str,
    proxy_size: int,
    generation_type: str,
    copied_from_proxy_id: Optional[str] = None,
    generation_duration_ms: Optional[int] = None,
) -> str:
    """Crée un nouveau proxy dans l'index."""
    proxy_id = _generate_id("proxy")

    # Récupérer les métadonnées du rush pour le snapshot
    rush = get_rush(rush_id)
    metadata_snapshot = json.dumps({
        "filename": rush["filename"] if rush else None,
        "duration_ms": rush["duration_ms"] if rush else None,
        "resolution": rush["resolution"] if rush else None,
        "codec_video": rush["codec_video"] if rush else None,
        "framerate": rush["framerate"] if rush else None,
    }) if rush else None

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO proxies (
                id, rush_id, proxy_path, proxy_size, generation_type,
                copied_from_proxy_id, generation_duration_ms, metadata_snapshot, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            proxy_id, rush_id, proxy_path, proxy_size, generation_type,
            copied_from_proxy_id, generation_duration_ms, metadata_snapshot, _now()
        ))
        conn.commit()

    return proxy_id


def get_proxy(proxy_id: str) -> Optional[Dict[str, Any]]:
    """Récupère un proxy par son ID."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM proxies WHERE id = ?", (proxy_id,)
        ).fetchone()
        return dict(row) if row else None


def get_proxy_by_rush(rush_id: str) -> Optional[Dict[str, Any]]:
    """Récupère le proxy associé à un rush."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM proxies WHERE rush_id = ?", (rush_id,)
        ).fetchone()
        return dict(row) if row else None


def get_proxy_for_hash(deep_hash: str) -> Optional[Dict[str, Any]]:
    """
    Récupère le proxy existant pour un hash donné.
    Utile pour savoir si on peut copier un proxy pour un doublon.
    """
    with get_connection() as conn:
        row = conn.execute("""
            SELECT p.* FROM proxies p
            JOIN rushes r ON p.rush_id = r.id
            WHERE r.deep_hash = ? AND r.proxy_status IN ('SUCCESS', 'COPIED')
            ORDER BY p.created_at ASC
            LIMIT 1
        """, (deep_hash,)).fetchone()
        return dict(row) if row else None


# =============================================================================
# FILE D'ATTENTE PROXY
# =============================================================================

def get_proxy_queue(limit: int = 50) -> List[Dict[str, Any]]:
    """
    Récupère les rushes en attente de proxy, triés par priorité.
    Gère la logique de copie pour les doublons.
    """
    # Vérifier si la queue est en pause
    if is_queue_paused():
        return []

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT r.*, t.priority, t.operator_name, t.camera_name
            FROM rushes r
            JOIN tasks t ON r.task_id = t.id
            WHERE r.proxy_status IN ('PENDING', 'QUEUED')
              AND (r.manual_action IS NULL OR r.manual_action NOT IN ('SKIP'))
              AND t.status NOT IN ('PAUSED', 'ERROR')
            ORDER BY t.priority ASC, r.proxy_queued_at ASC NULLS LAST, r.created_at ASC
            LIMIT ?
        """, (limit,)).fetchall()

        return [dict(row) for row in rows]


def is_queue_paused() -> bool:
    """Vérifie si la queue est en pause."""
    with get_connection() as conn:
        row = conn.execute("SELECT is_paused FROM queue_state WHERE id = 1").fetchone()
        return row["is_paused"] == 1 if row else False


def set_queue_paused(paused: bool, by: str = "user") -> None:
    """Met en pause ou reprend la queue."""
    now = _now()
    with get_connection() as conn:
        if paused:
            conn.execute("""
                UPDATE queue_state SET is_paused = 1, paused_at = ?, paused_by = ?
                WHERE id = 1
            """, (now, by))
        else:
            conn.execute("""
                UPDATE queue_state SET is_paused = 0, resume_at = ?
                WHERE id = 1
            """, (now,))
        conn.commit()

    logger.info(f"Queue {'pausée' if paused else 'reprise'} par {by}")


# =============================================================================
# VÉRIFICATION MIROIR RUSHES ↔ PROXIES
# =============================================================================

def verify_mirror(task_id: str) -> Dict[str, Any]:
    """
    Vérifie la correspondance entre rushes et proxies pour une tâche.

    Returns:
        {
            "complete": bool,
            "total_rushes": int,
            "total_proxies": int,
            "missing_proxies": [rush_ids...],
            "orphan_proxies": [proxy_ids...],
            "errors": [rush_ids avec proxy_status ERROR]
        }
    """
    with get_connection() as conn:
        # Rushes sans proxy
        missing = conn.execute("""
            SELECT id, filename FROM rushes
            WHERE task_id = ? AND proxy_status NOT IN ('SUCCESS', 'COPIED', 'SKIPPED')
        """, (task_id,)).fetchall()

        # Proxies orphelins (rush supprimé)
        orphans = conn.execute("""
            SELECT p.id FROM proxies p
            LEFT JOIN rushes r ON p.rush_id = r.id
            WHERE r.task_id = ? AND r.id IS NULL
        """, (task_id,)).fetchall()

        # Rushes en erreur
        errors = conn.execute("""
            SELECT id, filename FROM rushes
            WHERE task_id = ? AND proxy_status = 'ERROR'
        """, (task_id,)).fetchall()

        # Stats
        total_rushes = conn.execute(
            "SELECT COUNT(*) FROM rushes WHERE task_id = ?", (task_id,)
        ).fetchone()[0]

        total_proxies = conn.execute("""
            SELECT COUNT(*) FROM proxies p
            JOIN rushes r ON p.rush_id = r.id
            WHERE r.task_id = ?
        """, (task_id,)).fetchone()[0]

        return {
            "complete": len(missing) == 0 and len(errors) == 0,
            "total_rushes": total_rushes,
            "total_proxies": total_proxies,
            "missing_proxies": [{"id": r["id"], "filename": r["filename"]} for r in missing],
            "orphan_proxies": [r["id"] for r in orphans],
            "errors": [{"id": r["id"], "filename": r["filename"]} for r in errors],
        }


# =============================================================================
# EXPORT CSV
# =============================================================================

def export_task_csv(task_id: str) -> str:
    """
    Exporte les données d'une tâche en CSV minimal.
    Colonnes: filename, proxy_path, duration, resolution, codec
    """
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT r.filename, p.proxy_path, r.duration_ms, r.resolution, r.codec_video
            FROM rushes r
            LEFT JOIN proxies p ON r.proxy_id = p.id
            WHERE r.task_id = ?
            ORDER BY r.relative_path
        """, (task_id,)).fetchall()

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["filename", "proxy_path", "duration_seconds", "resolution", "codec"])

        for row in rows:
            duration_sec = round(row["duration_ms"] / 1000, 2) if row["duration_ms"] else ""
            writer.writerow([
                row["filename"],
                row["proxy_path"] or "",
                duration_sec,
                row["resolution"] or "",
                row["codec_video"] or ""
            ])

        return output.getvalue()


def export_all_csv() -> str:
    """Exporte tous les rushes en CSV minimal."""
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT r.filename, p.proxy_path, r.duration_ms, r.resolution, r.codec_video,
                   t.operator_name, t.camera_name, t.shoot_date
            FROM rushes r
            LEFT JOIN proxies p ON r.proxy_id = p.id
            JOIN tasks t ON r.task_id = t.id
            ORDER BY t.shoot_date, r.relative_path
        """).fetchall()

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "filename", "proxy_path", "duration_seconds", "resolution", "codec",
            "operator", "camera", "shoot_date"
        ])

        for row in rows:
            duration_sec = round(row["duration_ms"] / 1000, 2) if row["duration_ms"] else ""
            writer.writerow([
                row["filename"],
                row["proxy_path"] or "",
                duration_sec,
                row["resolution"] or "",
                row["codec_video"] or "",
                row["operator_name"] or "",
                row["camera_name"] or "",
                row["shoot_date"] or ""
            ])

        return output.getvalue()


# =============================================================================
# STATISTIQUES DASHBOARD
# =============================================================================

def get_dashboard_stats() -> Dict[str, Any]:
    """Récupère les statistiques globales pour le dashboard."""
    with get_connection() as conn:
        # Tâches par statut
        task_stats = conn.execute("""
            SELECT status, COUNT(*) as count FROM tasks GROUP BY status
        """).fetchall()

        # Rushes par statut proxy
        proxy_stats = conn.execute("""
            SELECT proxy_status, COUNT(*) as count FROM rushes GROUP BY proxy_status
        """).fetchall()

        # Totaux
        total_rushes = conn.execute("SELECT COUNT(*) FROM rushes").fetchone()[0]
        total_proxies = conn.execute("SELECT COUNT(*) FROM proxies").fetchone()[0]
        total_duplicates = conn.execute(
            "SELECT COUNT(*) FROM rushes WHERE is_duplicate = 1"
        ).fetchone()[0]

        # État de la queue
        queue_paused = is_queue_paused()

        # Tâches récentes
        recent = conn.execute("""
            SELECT id, source_path, operator_name, camera_name, status, priority, created_at
            FROM tasks ORDER BY created_at DESC LIMIT 10
        """).fetchall()

        return {
            "task_stats": {row["status"]: row["count"] for row in task_stats},
            "proxy_stats": {row["proxy_status"]: row["count"] for row in proxy_stats},
            "totals": {
                "rushes": total_rushes,
                "proxies": total_proxies,
                "duplicates": total_duplicates,
            },
            "queue_paused": queue_paused,
            "recent_tasks": [dict(row) for row in recent],
        }
