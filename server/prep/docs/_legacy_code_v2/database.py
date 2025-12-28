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

Configuration: Voir /shared/config/settings.yaml

v2.1 - 2025-12-10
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

from config import get_prep_config

logger = logging.getLogger(__name__)


def _get_data_dir() -> str:
    """Récupère le dossier data depuis la config centralisée."""
    # Priorité: variable d'env > config
    if os.environ.get("DATA_DIR"):
        return os.environ["DATA_DIR"]
    prep_config = get_prep_config()
    return prep_config.data_dir


# Chemin de la base de données (évalué au chargement du module)
DATA_DIR = _get_data_dir()
DB_PATH = os.path.join(DATA_DIR, "prep_index.db")


# =============================================================================
# ENUMS
# =============================================================================

class TaskStatus(Enum):
    """Statuts des tâches de préparation - Workflow manuel v2"""
    # États d'attente (workflow manuel)
    PENDING = "PENDING"           # Tâche créée, attend action utilisateur
    SYNCED = "SYNCED"             # Sync B1 OK, prête pour Scan
    SCANNED = "SCANNED"           # Scan terminé, prête pour Metadata
    EXTRACTED = "EXTRACTED"       # Metadata terminée, prête pour Proxy

    # États en cours (traitement actif)
    SCANNING = "SCANNING"         # Scan + Filter + Hash en cours
    EXTRACTING = "EXTRACTING"     # Extraction métadonnées en cours
    PROXYING = "PROXYING"         # Génération proxies en cours
    PAUSED_MID_TRANSCODE = "PAUSED_MID_TRANSCODE"  # FFmpeg en pause (SIGSTOP)

    # États finaux
    COMPLETED = "COMPLETED"       # Toutes étapes terminées avec succès
    COMPLETED_WITH_ERRORS = "COMPLETED_WITH_ERRORS"  # Terminé mais erreurs sur certains fichiers

    # États spéciaux
    PAUSED = "PAUSED"             # Mis en pause par utilisateur (queue)
    ERROR = "ERROR"               # Erreur bloquante

    # Legacy (rétrocompatibilité)
    HASHING = "HASHING"           # Ancien statut, redirigé vers SCANNING
    VERIFYING = "VERIFYING"       # Ancien statut
    SUCCESS = "SUCCESS"           # Ancien statut, redirigé vers COMPLETED
    WARNING = "WARNING"           # Ancien statut, redirigé vers COMPLETED_WITH_ERRORS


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


class PipelineMode(Enum):
    """Modes de fonctionnement du pipeline B2"""
    MANUAL = "MANUAL"           # Chaque étape = 1 clic utilisateur
    SEMI_AUTO = "SEMI_AUTO"     # 1 bouton "Traiter" par tâche (Scan→Proxy auto)
    FULL_AUTO = "FULL_AUTO"     # Tout automatique (sync B1, scan, proxy)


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
    project_name TEXT,                  -- Nom du projet (depuis B1)

    -- Priorité et statut
    priority INTEGER DEFAULT 1,
    status TEXT DEFAULT 'PENDING',
    error_message TEXT,

    -- Infos B1 (attendu avant scan)
    expected_files INTEGER DEFAULT 0,   -- Nombre fichiers annoncé par B1
    expected_size INTEGER DEFAULT 0,    -- Taille totale annoncée par B1 (bytes)

    -- Statistiques (mises à jour pendant le traitement)
    total_files INTEGER DEFAULT 0,      -- TOUS les fichiers trouvés par scan
    rush_count INTEGER DEFAULT 0,       -- Fichiers vidéo master (avec proxy)
    audio_count INTEGER DEFAULT 0,      -- Fichiers audio (WAV, MP3, etc.)
    photo_count INTEGER DEFAULT 0,      -- Fichiers photo (JPG, DNG, etc.)
    symbiote_count INTEGER DEFAULT 0,   -- Fichiers métadonnées (XML, etc.)
    parasite_count INTEGER DEFAULT 0,   -- Fichiers ignorés (ZIP, .DS_Store, etc.)
    other_count INTEGER DEFAULT 0,      -- Fichiers divers (proxy cam, unknown, etc.)
    duplicate_count INTEGER DEFAULT 0,
    proxy_generated INTEGER DEFAULT 0,
    proxy_copied INTEGER DEFAULT 0,
    proxy_error INTEGER DEFAULT 0,

    -- Commande worker (pour pause/resume/kill FFmpeg)
    -- NULL = aucune commande, PAUSE = SIGSTOP, RESUME = SIGCONT, KILL = tuer tâche
    worker_command TEXT,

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
    resolution TEXT,                    -- "3840x2160" (legacy, gardé pour compatibilité)
    width INTEGER,                      -- Largeur en pixels
    height INTEGER,                     -- Hauteur en pixels
    codec_video TEXT,
    codec_audio TEXT,
    color_profile TEXT,                 -- "S-Log3", "Rec709", "HLG" (simplifié pour affichage)
    timecode_start TEXT,                -- "01:00:00:00"
    audio_channels INTEGER,
    audio_sample_rate INTEGER,
    bit_depth INTEGER,

    -- Métadonnées colorimétrie (valeurs brutes FFprobe pour FFmpeg)
    color_primaries TEXT,               -- bt709, bt2020, etc.
    color_transfer TEXT,                -- bt709, smpte2084, arib-std-b67, etc.
    color_space TEXT,                   -- bt709, bt2020nc, bt2020c, etc.
    color_range TEXT,                   -- tv (limited), pc (full)

    -- Métadonnées vidéo avancées
    pix_fmt TEXT,                       -- yuv420p, yuv420p10le, etc.
    profile TEXT,                       -- Main, Main 10, High, etc.
    level TEXT,                         -- 5.1, 51, etc.
    field_order TEXT,                   -- progressive, tt, bb, tb, bt
    sample_aspect_ratio TEXT,           -- 1:1, etc.
    display_aspect_ratio TEXT,          -- 16:9, etc.
    avg_bitrate INTEGER,                -- Bitrate moyen en bps

    -- Métadonnées audio avancées
    audio_bitrate INTEGER,              -- Bitrate audio en bps
    audio_bit_depth INTEGER,            -- Profondeur bits audio (16, 24, etc.)

    -- Métadonnées conteneur
    container_format TEXT,              -- mov, mxf, mp4, etc.
    creation_time TEXT,                 -- Date création fichier (si présente)
    encoder TEXT,                       -- Encodeur utilisé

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
-- TABLE: pipeline_config
-- Configuration du mode de fonctionnement (Manuel/Semi-Auto/Full-Auto)
-- =============================================================================
CREATE TABLE IF NOT EXISTS pipeline_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),  -- Une seule ligne
    mode TEXT DEFAULT 'MANUAL',              -- MANUAL, SEMI_AUTO, FULL_AUTO
    auto_sync_enabled BOOLEAN DEFAULT 0,     -- Sync B1 automatique (FULL_AUTO)
    auto_sync_interval INTEGER DEFAULT 60,   -- Intervalle sync B1 en secondes
    max_concurrent_scans INTEGER DEFAULT 3,  -- Scans parallèles max
    last_auto_sync TEXT,                     -- Timestamp dernier sync auto
    last_mode_change TEXT,                   -- Timestamp dernier changement mode
    updated_at TEXT,
    updated_by TEXT                          -- 'user' ou 'system'
);

-- Initialiser la config pipeline (mode MANUAL par défaut)
INSERT OR IGNORE INTO pipeline_config (id, mode, updated_at)
VALUES (1, 'MANUAL', datetime('now'));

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
-- TABLE: workers_state
-- État persistant des workers (survit aux redémarrages API)
-- Architecture multi-workers v1.0 - 2025-12-12
-- =============================================================================
CREATE TABLE IF NOT EXISTS workers_state (
    worker_id       INTEGER PRIMARY KEY,        -- 1, 2 ou 3
    enabled         BOOLEAN DEFAULT 0,          -- Worker activé par l'utilisateur
    paused          BOOLEAN DEFAULT 0,          -- En pause (individuelle)
    last_heartbeat  TEXT,                       -- Dernier signe de vie (ISO timestamp)
    current_task_id TEXT,                       -- Tâche en cours (ou NULL)
    current_file    TEXT,                       -- Fichier en cours d'encodage
    encoding_speed  REAL,                       -- Vitesse d'encodage actuelle (x temps réel)
    encoding_percent REAL,                      -- Progression encodage (0-100)
    encoding_eta    INTEGER,                    -- ETA en secondes
    updated_at      TEXT,
    FOREIGN KEY (current_task_id) REFERENCES tasks(id) ON DELETE SET NULL
);

-- Initialisation des 3 workers (Worker 1 activé par défaut)
INSERT OR IGNORE INTO workers_state (worker_id, enabled, updated_at) VALUES (1, 1, datetime('now'));
INSERT OR IGNORE INTO workers_state (worker_id, enabled, updated_at) VALUES (2, 0, datetime('now'));
INSERT OR IGNORE INTO workers_state (worker_id, enabled, updated_at) VALUES (3, 0, datetime('now'));


-- =============================================================================
-- TABLE: global_settings
-- Paramètres globaux (pause globale, nombre workers actifs, etc.)
-- =============================================================================
CREATE TABLE IF NOT EXISTS global_settings (
    key         TEXT PRIMARY KEY,
    value       TEXT,
    updated_at  TEXT DEFAULT (datetime('now'))
);

-- Initialisation des paramètres globaux
INSERT OR IGNORE INTO global_settings (key, value) VALUES ('global_pause', 'false');
INSERT OR IGNORE INTO global_settings (key, value) VALUES ('active_workers_count', '1');


-- Index pour workers
CREATE INDEX IF NOT EXISTS idx_workers_enabled ON workers_state(enabled);
CREATE INDEX IF NOT EXISTS idx_tasks_assigned_worker ON tasks(assigned_worker_id) WHERE assigned_worker_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_tasks_queue_priority ON tasks(status, priority, assigned_worker_id, created_at)
    WHERE status IN ('QUEUED', 'SCANNED', 'EXTRACTED');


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

    REQUIRED_TABLES = {'tasks', 'rushes', 'symbiotes', 'proxies', 'queue_state', 'pipeline_config', 'workers_state', 'global_settings'}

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

    # Migration: ajouter les nouvelles colonnes si elles n'existent pas
    _migrate_schema()

    logger.info(f"Base de données initialisée: {DB_PATH}")


def _migrate_schema() -> None:
    """
    Ajoute les nouvelles colonnes aux tables existantes (migration).
    SQLite supporte ADD COLUMN mais pas DROP COLUMN.
    """
    migrations = [
        # Colonnes ajoutées pour récupérer plus d'infos depuis B1
        ("tasks", "project_name", "TEXT"),
        ("tasks", "expected_files", "INTEGER DEFAULT 0"),
        ("tasks", "expected_size", "INTEGER DEFAULT 0"),
        ("tasks", "parasite_count", "INTEGER DEFAULT 0"),
        # Colonnes ajoutées pour métadonnées complètes (v0.4.1)
        ("rushes", "width", "INTEGER"),
        ("rushes", "height", "INTEGER"),
        ("rushes", "color_primaries", "TEXT"),
        ("rushes", "color_transfer", "TEXT"),
        ("rushes", "color_space", "TEXT"),
        ("rushes", "color_range", "TEXT"),
        ("rushes", "pix_fmt", "TEXT"),
        ("rushes", "profile", "TEXT"),
        ("rushes", "level", "TEXT"),
        ("rushes", "field_order", "TEXT"),
        ("rushes", "sample_aspect_ratio", "TEXT"),
        ("rushes", "display_aspect_ratio", "TEXT"),
        ("rushes", "avg_bitrate", "INTEGER"),
        ("rushes", "audio_bitrate", "INTEGER"),
        ("rushes", "audio_bit_depth", "INTEGER"),
        ("rushes", "container_format", "TEXT"),
        ("rushes", "creation_time", "TEXT"),
        ("rushes", "encoder", "TEXT"),
        # v2.2 - Comptage détaillé des fichiers (2025-12-10)
        ("tasks", "audio_count", "INTEGER DEFAULT 0"),
        ("tasks", "photo_count", "INTEGER DEFAULT 0"),
        ("tasks", "other_count", "INTEGER DEFAULT 0"),
        # v2.3 - Commande worker pour pause/resume/kill (2025-12-10)
        ("tasks", "worker_command", "TEXT"),
        # v2.4 - Architecture multi-workers (2025-12-12)
        ("tasks", "assigned_worker_id", "INTEGER"),  # Worker traitant cette tâche (NULL = non assignée)
    ]

    with get_connection() as conn:
        # Récupérer les colonnes existantes des tables
        existing_tasks_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
        }
        existing_rushes_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(rushes)").fetchall()
        }

        for table, column, col_type in migrations:
            existing_columns = existing_tasks_columns if table == "tasks" else existing_rushes_columns
            if column not in existing_columns:
                try:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
                    logger.info(f"Migration: colonne {table}.{column} ajoutée")
                except Exception as e:
                    logger.warning(f"Migration {table}.{column}: {e}")

        conn.commit()


@contextmanager
def get_connection():
    """Context manager pour les connexions SQLite avec auto-commit."""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()  # Auto-commit si pas d'exception
    except Exception:
        conn.rollback()
        raise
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
    project_name: Optional[str] = None,
    expected_files: int = 0,
    expected_size: int = 0,
    priority: int = 1,
) -> str:
    """Crée une nouvelle tâche de préparation.

    Args:
        source_path: Chemin du dossier source
        source_type: Type de source (backup, manual)
        job_id: ID du job B1 (si sync depuis B1)
        operator_name: Nom du cadreur
        camera_name: Nom de la caméra
        shoot_date: Date de tournage
        manufacturer: Fabricant caméra
        project_name: Nom du projet (depuis B1)
        expected_files: Nombre de fichiers attendu (depuis B1)
        expected_size: Taille totale attendue en bytes (depuis B1)
        priority: Niveau de priorité
    """
    task_id = _generate_id("task")
    now = _now()

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO tasks (
                id, source_type, job_id, source_path,
                operator_name, camera_name, shoot_date, manufacturer,
                project_name, expected_files, expected_size,
                priority, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            task_id, source_type, job_id, source_path,
            operator_name, camera_name, shoot_date, manufacturer,
            project_name, expected_files, expected_size,
            priority, TaskStatus.PENDING.value, now, now
        ))
        conn.commit()

    logger.info(f"Tâche créée: {task_id} (source: {source_path}, expected={expected_files} fichiers)")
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

    # Statuts qui démarrent le traitement
    start_statuses = [TaskStatus.SCANNING.value]

    # Statuts finaux (terminés)
    final_statuses = [
        TaskStatus.COMPLETED.value,
        TaskStatus.COMPLETED_WITH_ERRORS.value,
        TaskStatus.ERROR.value,
        # Legacy
        TaskStatus.SUCCESS.value,
        TaskStatus.WARNING.value,
    ]

    with get_connection() as conn:
        if status in start_statuses:
            conn.execute("""
                UPDATE tasks SET status = ?, started_at = COALESCE(started_at, ?), updated_at = ?
                WHERE id = ?
            """, (status, now, now, task_id))
        elif status in final_statuses:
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
    """Met à jour les statistiques proxy d'une tâche.

    ATTENTION: Cette fonction NE recalcule PAS total_files, rush_count, etc.
    Ces valeurs sont définies par update_task_scan_stats() lors du scan
    et ne doivent pas être écrasées lors de la génération des proxies.

    Cette fonction met à jour UNIQUEMENT:
    - duplicate_count, proxy_generated, proxy_copied, proxy_error
    """
    with get_connection() as conn:
        stats = conn.execute("""
            SELECT
                SUM(CASE WHEN is_duplicate = 1 THEN 1 ELSE 0 END) as duplicate_count,
                SUM(CASE WHEN proxy_status = 'SUCCESS' THEN 1 ELSE 0 END) as proxy_generated,
                SUM(CASE WHEN proxy_status = 'COPIED' THEN 1 ELSE 0 END) as proxy_copied,
                SUM(CASE WHEN proxy_status = 'ERROR' THEN 1 ELSE 0 END) as proxy_error
            FROM rushes WHERE task_id = ?
        """, (task_id,)).fetchone()

        conn.execute("""
            UPDATE tasks SET
                duplicate_count = ?,
                proxy_generated = ?,
                proxy_copied = ?,
                proxy_error = ?,
                updated_at = ?
            WHERE id = ?
        """, (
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
# WORKER COMMANDS (pause/resume/kill FFmpeg)
# =============================================================================

def set_task_worker_command(task_id: str, command: str) -> None:
    """
    Définit une commande pour le worker FFmpeg.

    Args:
        task_id: ID de la tâche
        command: PAUSE (SIGSTOP), RESUME (SIGCONT), KILL (tuer tâche)
    """
    valid_commands = ("PAUSE", "RESUME", "KILL")
    if command not in valid_commands:
        raise ValueError(f"Commande invalide: {command}. Valides: {valid_commands}")

    with get_connection() as conn:
        conn.execute("""
            UPDATE tasks SET worker_command = ?, updated_at = ?
            WHERE id = ?
        """, (command, _now(), task_id))
        conn.commit()

    logger.info(f"Commande worker {command} définie pour tâche {task_id}")


def get_task_worker_command(task_id: str) -> Optional[str]:
    """
    Récupère la commande worker en attente pour une tâche.

    Returns:
        Commande (PAUSE, RESUME, KILL) ou None si aucune
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT worker_command FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        return row["worker_command"] if row else None


def clear_task_worker_command(task_id: str) -> None:
    """Efface la commande worker après exécution."""
    with get_connection() as conn:
        conn.execute("""
            UPDATE tasks SET worker_command = NULL, updated_at = ?
            WHERE id = ?
        """, (_now(), task_id))
        conn.commit()


def get_current_proxying_task() -> Optional[Dict[str, Any]]:
    """
    Récupère la tâche actuellement en cours de génération proxy.
    Utilisé pour cibler les commandes pause/resume/kill.

    Returns:
        La tâche en statut PROXYING ou PAUSED_MID_TRANSCODE, ou None
    """
    with get_connection() as conn:
        row = conn.execute("""
            SELECT * FROM tasks
            WHERE status IN ('PROXYING', 'PAUSED_MID_TRANSCODE')
            ORDER BY started_at DESC
            LIMIT 1
        """).fetchone()
        return dict(row) if row else None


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
    width: Optional[int] = None,
    height: Optional[int] = None,
    codec_video: Optional[str] = None,
    codec_audio: Optional[str] = None,
    color_profile: Optional[str] = None,
    timecode_start: Optional[str] = None,
    audio_channels: Optional[int] = None,
    audio_sample_rate: Optional[int] = None,
    bit_depth: Optional[int] = None,
    # Colorimétrie (valeurs brutes FFprobe)
    color_primaries: Optional[str] = None,
    color_transfer: Optional[str] = None,
    color_space: Optional[str] = None,
    color_range: Optional[str] = None,
    # Vidéo avancé
    pix_fmt: Optional[str] = None,
    profile: Optional[str] = None,
    level: Optional[str] = None,
    field_order: Optional[str] = None,
    sample_aspect_ratio: Optional[str] = None,
    display_aspect_ratio: Optional[str] = None,
    avg_bitrate: Optional[int] = None,
    # Audio avancé
    audio_bitrate: Optional[int] = None,
    audio_bit_depth: Optional[int] = None,
    # Conteneur
    container_format: Optional[str] = None,
    creation_time: Optional[str] = None,
    encoder: Optional[str] = None,
    # Métadonnées
    metadata_source: Optional[str] = None,
    metadata_confidence: Optional[str] = None,
) -> None:
    """Met à jour les métadonnées d'un rush (toutes les colonnes extraites par FFprobe)."""
    with get_connection() as conn:
        conn.execute("""
            UPDATE rushes SET
                duration_ms = COALESCE(?, duration_ms),
                framerate = COALESCE(?, framerate),
                resolution = COALESCE(?, resolution),
                width = COALESCE(?, width),
                height = COALESCE(?, height),
                codec_video = COALESCE(?, codec_video),
                codec_audio = COALESCE(?, codec_audio),
                color_profile = COALESCE(?, color_profile),
                timecode_start = COALESCE(?, timecode_start),
                audio_channels = COALESCE(?, audio_channels),
                audio_sample_rate = COALESCE(?, audio_sample_rate),
                bit_depth = COALESCE(?, bit_depth),
                color_primaries = COALESCE(?, color_primaries),
                color_transfer = COALESCE(?, color_transfer),
                color_space = COALESCE(?, color_space),
                color_range = COALESCE(?, color_range),
                pix_fmt = COALESCE(?, pix_fmt),
                profile = COALESCE(?, profile),
                level = COALESCE(?, level),
                field_order = COALESCE(?, field_order),
                sample_aspect_ratio = COALESCE(?, sample_aspect_ratio),
                display_aspect_ratio = COALESCE(?, display_aspect_ratio),
                avg_bitrate = COALESCE(?, avg_bitrate),
                audio_bitrate = COALESCE(?, audio_bitrate),
                audio_bit_depth = COALESCE(?, audio_bit_depth),
                container_format = COALESCE(?, container_format),
                creation_time = COALESCE(?, creation_time),
                encoder = COALESCE(?, encoder),
                metadata_source = COALESCE(?, metadata_source),
                metadata_confidence = COALESCE(?, metadata_confidence),
                updated_at = ?
            WHERE id = ?
        """, (
            duration_ms, framerate, resolution, width, height,
            codec_video, codec_audio, color_profile, timecode_start,
            audio_channels, audio_sample_rate, bit_depth,
            color_primaries, color_transfer, color_space, color_range,
            pix_fmt, profile, level, field_order,
            sample_aspect_ratio, display_aspect_ratio, avg_bitrate,
            audio_bitrate, audio_bit_depth,
            container_format, creation_time, encoder,
            metadata_source, metadata_confidence, _now(), rush_id
        ))
        conn.commit()


def copy_metadata_from_duplicate(rush_id: str, original_id: str) -> None:
    """Copie les métadonnées d'un rush original vers un doublon (toutes les colonnes)."""
    with get_connection() as conn:
        original = conn.execute(
            """SELECT duration_ms, framerate, resolution, width, height,
                      codec_video, codec_audio, color_profile, timecode_start,
                      audio_channels, audio_sample_rate, bit_depth,
                      color_primaries, color_transfer, color_space, color_range,
                      pix_fmt, profile, level, field_order,
                      sample_aspect_ratio, display_aspect_ratio, avg_bitrate,
                      audio_bitrate, audio_bit_depth,
                      container_format, creation_time, encoder
               FROM rushes WHERE id = ?""",
            (original_id,)
        ).fetchone()

        if original:
            conn.execute("""
                UPDATE rushes SET
                    duration_ms = ?, framerate = ?, resolution = ?, width = ?, height = ?,
                    codec_video = ?, codec_audio = ?, color_profile = ?, timecode_start = ?,
                    audio_channels = ?, audio_sample_rate = ?, bit_depth = ?,
                    color_primaries = ?, color_transfer = ?, color_space = ?, color_range = ?,
                    pix_fmt = ?, profile = ?, level = ?, field_order = ?,
                    sample_aspect_ratio = ?, display_aspect_ratio = ?, avg_bitrate = ?,
                    audio_bitrate = ?, audio_bit_depth = ?,
                    container_format = ?, creation_time = ?, encoder = ?,
                    metadata_source = 'copied', metadata_confidence = 'COPIED',
                    updated_at = ?
                WHERE id = ?
            """, (
                original["duration_ms"], original["framerate"], original["resolution"],
                original["width"], original["height"],
                original["codec_video"], original["codec_audio"], original["color_profile"],
                original["timecode_start"], original["audio_channels"],
                original["audio_sample_rate"], original["bit_depth"],
                original["color_primaries"], original["color_transfer"],
                original["color_space"], original["color_range"],
                original["pix_fmt"], original["profile"], original["level"], original["field_order"],
                original["sample_aspect_ratio"], original["display_aspect_ratio"], original["avg_bitrate"],
                original["audio_bitrate"], original["audio_bit_depth"],
                original["container_format"], original["creation_time"], original["encoder"],
                _now(), rush_id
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
# WORKER-META: EXTRACTION QUEUE
# =============================================================================

def get_extraction_queue(limit: int = 10) -> List[Dict[str, Any]]:
    """
    Récupère les rushes en attente d'extraction metadata.

    Retourne les rushes dont:
    - La tâche est en statut EXTRACTING
    - Le rush n'a pas encore de métadonnées (duration_ms est NULL)
    - Le rush n'est pas en erreur d'extraction

    Args:
        limit: Nombre max de rushes à retourner

    Returns:
        Liste de rushes avec id, source_path, filename, task_id
    """
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT r.id, r.source_path, r.filename, r.task_id, r.is_duplicate, r.duplicate_of_id
            FROM rushes r
            JOIN tasks t ON r.task_id = t.id
            WHERE t.status = 'EXTRACTING'
              AND r.duration_ms IS NULL
              AND r.metadata_source IS NULL
            ORDER BY t.priority ASC, r.created_at ASC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(row) for row in rows]


def mark_rush_extracting(rush_id: str) -> None:
    """Marque un rush comme en cours d'extraction."""
    with get_connection() as conn:
        conn.execute("""
            UPDATE rushes SET metadata_source = 'extracting', updated_at = ?
            WHERE id = ?
        """, (_now(), rush_id))
        conn.commit()


def check_task_extraction_complete(task_id: str) -> bool:
    """
    Vérifie si tous les rushes d'une tâche ont été extraits.
    Si oui, passe la tâche en EXTRACTED.

    Returns:
        True si extraction complète
    """
    with get_connection() as conn:
        # Compter les rushes sans métadonnées
        pending = conn.execute("""
            SELECT COUNT(*) FROM rushes
            WHERE task_id = ? AND duration_ms IS NULL AND metadata_source != 'error'
        """, (task_id,)).fetchone()[0]

        if pending == 0:
            # Tous les rushes sont extraits
            conn.execute("""
                UPDATE tasks SET status = 'EXTRACTED', updated_at = ?
                WHERE id = ? AND status = 'EXTRACTING'
            """, (_now(), task_id))
            conn.commit()

            # Mettre à jour les stats
            update_task_stats(task_id)
            logger.info(f"Tâche {task_id}: extraction complète -> EXTRACTED")
            return True

        return False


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

    WORKFLOW MANUEL: Seuls les rushes en status 'QUEUED' sont retournés.
    Les rushes 'PENDING' attendent que l'utilisateur clique sur "Proxy"
    pour être mis en 'QUEUED'.
    """
    # Vérifier si la queue est en pause
    if is_queue_paused():
        return []

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT r.*, t.priority, t.operator_name, t.camera_name
            FROM rushes r
            JOIN tasks t ON r.task_id = t.id
            WHERE r.proxy_status = 'QUEUED'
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
    """
    Récupère les statistiques globales pour le dashboard.

    Retourne 4 catégories de stats:
    - pending: tâches en attente (SYNCED, SCANNED, EXTRACTED)
    - running: tâches en cours (SCANNING, EXTRACTING, PROXYING)
    - completed: tâches terminées (COMPLETED, COMPLETED_WITH_ERRORS)
    - totals: totaux globaux

    Chaque catégorie contient: tasks, files, rushes, proxies, size_bytes
    """
    with get_connection() as conn:
        # Définir les groupes de statuts
        pending_statuses = ('PENDING', 'SYNCED', 'SCANNED', 'EXTRACTED', 'PAUSED')
        running_statuses = ('SCANNING', 'EXTRACTING', 'PROXYING')
        completed_statuses = ('COMPLETED', 'COMPLETED_WITH_ERRORS')

        # Stats par catégorie
        def get_category_stats(statuses):
            placeholders = ','.join('?' * len(statuses))
            row = conn.execute(f"""
                SELECT
                    COUNT(*) as tasks,
                    COALESCE(SUM(total_files), 0) as files,
                    COALESCE(SUM(rush_count), 0) as rushes,
                    COALESCE(SUM(proxy_generated + proxy_copied), 0) as proxies,
                    0 as size_bytes
                FROM tasks WHERE status IN ({placeholders})
            """, statuses).fetchone()
            return {
                "tasks": row["tasks"] or 0,
                "files": row["files"] or 0,
                "rushes": row["rushes"] or 0,
                "proxies": row["proxies"] or 0,
                "size_bytes": row["size_bytes"] or 0,
            }

        pending_stats = get_category_stats(pending_statuses)
        running_stats = get_category_stats(running_statuses)
        completed_stats = get_category_stats(completed_statuses)

        # Totaux globaux
        totals_row = conn.execute("""
            SELECT
                COUNT(*) as tasks,
                COALESCE(SUM(total_files), 0) as files,
                COALESCE(SUM(rush_count), 0) as rushes,
                COALESCE(SUM(proxy_generated + proxy_copied), 0) as proxies
            FROM tasks
        """).fetchone()

        total_size = conn.execute(
            "SELECT COALESCE(SUM(file_size), 0) FROM rushes"
        ).fetchone()[0]

        # Tâches par statut (pour compatibilité)
        task_stats = conn.execute("""
            SELECT status, COUNT(*) as count FROM tasks GROUP BY status
        """).fetchall()

        # Rushes par statut proxy
        proxy_stats = conn.execute("""
            SELECT proxy_status, COUNT(*) as count FROM rushes GROUP BY proxy_status
        """).fetchall()

        # État de la queue
        queue_paused = is_queue_paused()

        # Tâches récentes
        recent = conn.execute("""
            SELECT id, source_path, operator_name, camera_name, status, priority, created_at
            FROM tasks ORDER BY created_at DESC LIMIT 10
        """).fetchall()

        return {
            # Nouvelles stats par catégorie
            "pending": pending_stats,
            "running": running_stats,
            "completed": completed_stats,
            "totals": {
                "tasks": totals_row["tasks"] or 0,
                "files": totals_row["files"] or 0,
                "rushes": totals_row["rushes"] or 0,
                "proxies": totals_row["proxies"] or 0,
                "size_bytes": total_size or 0,
            },
            # Legacy (compatibilité)
            "task_stats": {row["status"]: row["count"] for row in task_stats},
            "proxy_stats": {row["proxy_status"]: row["count"] for row in proxy_stats},
            "queue_paused": queue_paused,
            "recent_tasks": [dict(row) for row in recent],
        }


# =============================================================================
# WORKFLOW UNIFIÉ v2.0 (Scan + Classification + Métadonnées)
# =============================================================================

def get_tasks_for_scan(limit: int = 1) -> List[Dict[str, Any]]:
    """
    Récupère les tâches en attente de scan (workflow manuel v2).

    Retourne les tâches en statut SCANNING, ordonnées par priorité.
    Le statut SCANNING est posé par l'endpoint /api/v2/tasks/{id}/scan
    quand l'utilisateur clique sur le bouton "Scan" du dashboard.
    """
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id as task_id, source_path, operator_name, camera_name, shoot_date, priority
            FROM tasks
            WHERE status = 'SCANNING'
            ORDER BY priority ASC, created_at ASC
            LIMIT ?
        """, (limit,)).fetchall()

        return [dict(row) for row in rows]


def create_rush_from_scan(
    task_id: str,
    file_data: Dict[str, Any],
    category: str = "video_master"
) -> Optional[str]:
    """
    Crée un rush à partir des données du scan unifié (worker-meta).

    Args:
        task_id: ID de la tâche
        file_data: Dict avec toutes les infos du fichier (classification + métadonnées)
        category: "video_master", "video_unknown", "audio"

    Returns:
        rush_id si créé, None si erreur
    """
    import hashlib

    rush_id = _generate_id("rush")
    file_path = file_data.get("file_path", "")
    file_size = file_data.get("file_size", 0)

    # Générer un pseudo-hash basé sur path + size (pour compatibilité schéma)
    # Note: pas de vraie déduplication, juste un identifiant unique
    hash_input = f"{file_path}:{file_size}".encode('utf-8')
    pseudo_hash = hashlib.sha256(hash_input).hexdigest()[:32]

    # Résolution combinée si width/height présents
    width = file_data.get("width")
    height = file_data.get("height")
    resolution = f"{width}x{height}" if width and height else file_data.get("resolution")

    with get_connection() as conn:
        try:
            conn.execute("""
                INSERT INTO rushes (
                    id, task_id, deep_hash, file_size, source_path, relative_path,
                    filename, extension, category,
                    -- Métadonnées vidéo
                    width, height, duration_ms, framerate, resolution,
                    codec_video, codec_audio, color_profile,
                    -- Métadonnées avancées
                    color_primaries, color_transfer, color_space,
                    audio_channels, audio_sample_rate,
                    container_format, avg_bitrate, creation_time, timecode_start,
                    -- Statut
                    proxy_status, metadata_source, metadata_confidence,
                    first_seen_at, created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?,
                    ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?
                )
            """, (
                rush_id, task_id, pseudo_hash, file_size, file_path, file_path,
                file_data.get("filename"),
                file_data.get("extension"),
                category,
                # Métadonnées vidéo
                width,
                height,
                file_data.get("duration_ms"),
                file_data.get("framerate"),
                resolution,
                file_data.get("codec_video"),
                file_data.get("codec_audio"),
                file_data.get("color_profile"),
                # Métadonnées avancées
                file_data.get("color_primaries"),
                file_data.get("color_transfer"),
                file_data.get("color_space"),
                file_data.get("audio_channels"),
                file_data.get("audio_sample_rate"),
                file_data.get("container_format"),
                file_data.get("avg_bitrate"),
                file_data.get("creation_time"),
                file_data.get("timecode_start"),
                # Statut initial
                "PENDING" if category == "video_master" else "SKIPPED",
                "ffprobe" if width else "extension",
                "RELIABLE" if width else "LOW",
                _now(), _now(), _now()
            ))

            # Mettre à jour le compteur de rushes
            conn.execute("""
                UPDATE tasks SET rush_count = rush_count + 1, updated_at = ?
                WHERE id = ?
            """, (_now(), task_id))

            return rush_id

        except sqlite3.IntegrityError as e:
            logger.debug(f"Rush déjà existant: {e}")
            return None
        except sqlite3.Error as e:
            logger.error(f"Erreur SQLite création rush: {e}")
            return None
        except Exception as e:
            logger.error(f"Erreur inattendue création rush: {e}")
            return None


def create_symbiote_from_scan(task_id: str, file_data: Dict[str, Any]) -> Optional[str]:
    """Crée un symbiote à partir des données du scan."""
    symbiote_id = _generate_id("sym")

    # Calculer relative_path depuis source_path
    source_path = file_data.get("file_path", "")
    filename = file_data.get("filename", "")
    relative_path = file_data.get("relative_path", filename)

    # Déterminer le type de symbiote depuis l'extension
    ext = file_data.get("extension", "")
    symbiote_type = ext.lstrip(".").upper() if ext else None

    with get_connection() as conn:
        try:
            conn.execute("""
                INSERT INTO symbiotes (
                    id, task_id, rush_id, source_path, relative_path,
                    filename, extension, file_size, symbiote_type, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbiote_id,
                task_id,
                None,  # rush_id - liaison ultérieure
                source_path,
                relative_path,
                filename,
                ext,
                file_data.get("file_size", 0),
                symbiote_type,
                _now()
            ))
            return symbiote_id
        except sqlite3.IntegrityError:
            return None


def update_task_scan_stats(
    task_id: str,
    total_scanned: int,
    total_size_bytes: int,
    video_masters_count: int,
    video_proxies_count: int,
    video_unknown_count: int,
    audio_count: int,
    photo_count: int,
    symbiote_count: int,
    scan_errors: List[str] = None
) -> None:
    """Met à jour les statistiques de scan d'une tâche.

    Stocke le comptage détaillé dans les colonnes dédiées:
    - rush_count: vidéos master uniquement (nécessitant proxy)
    - audio_count: fichiers audio
    - photo_count: fichiers photo
    - symbiote_count: fichiers métadonnées (XML, SRT, etc.)
    - parasite_count: fichiers système ignorés (.DS_Store, etc.)
    - other_count: fichiers divers (proxy caméra, unknown, etc.)

    total_files = somme de toutes les catégories
    """
    # rush_count = masters uniquement (vidéos nécessitant proxy)
    # other_count = proxy caméra + unknown (ne nécessitent pas de proxy)
    other_total = video_proxies_count + video_unknown_count

    with get_connection() as conn:
        conn.execute("""
            UPDATE tasks SET
                total_files = ?,
                rush_count = ?,
                audio_count = ?,
                photo_count = ?,
                symbiote_count = ?,
                parasite_count = ?,
                other_count = ?,
                expected_size = ?,
                updated_at = ?
            WHERE id = ?
        """, (
            total_scanned,
            video_masters_count,  # Uniquement les vidéos master
            audio_count,
            photo_count,
            symbiote_count,
            0,  # parasite_count sera mis à jour séparément si besoin
            other_total,  # proxy caméra + unknown
            total_size_bytes,
            _now(),
            task_id
        ))


def update_task_progress(task_id: str, current: int, total: int) -> None:
    """Met à jour la progression du scan."""
    with get_connection() as conn:
        progress = int((current / total) * 100) if total > 0 else 0
        conn.execute("""
            UPDATE tasks SET
                scan_progress = ?,
                updated_at = ?
            WHERE id = ?
        """, (progress, _now(), task_id))


# =============================================================================
# PIPELINE CONFIGURATION (Modes Manuel/Semi-Auto/Full-Auto)
# =============================================================================

def get_pipeline_mode() -> str:
    """
    Récupère le mode actuel du pipeline.

    Returns:
        str: MANUAL, SEMI_AUTO, ou FULL_AUTO
    """
    with get_connection() as conn:
        row = conn.execute("SELECT mode FROM pipeline_config WHERE id = 1").fetchone()
        return row["mode"] if row else PipelineMode.MANUAL.value


def set_pipeline_mode(mode: str, by: str = "user") -> bool:
    """
    Change le mode du pipeline.

    Args:
        mode: MANUAL, SEMI_AUTO, ou FULL_AUTO
        by: 'user' ou 'system'

    Returns:
        True si changement effectué
    """
    valid_modes = [m.value for m in PipelineMode]
    if mode not in valid_modes:
        logger.error(f"Mode invalide: {mode}. Valides: {valid_modes}")
        return False

    now = _now()

    with get_connection() as conn:
        # Récupérer l'ancien mode pour le log
        old_row = conn.execute("SELECT mode FROM pipeline_config WHERE id = 1").fetchone()
        old_mode = old_row["mode"] if old_row else "UNKNOWN"

        # Mettre à jour
        conn.execute("""
            UPDATE pipeline_config SET
                mode = ?,
                last_mode_change = ?,
                updated_at = ?,
                updated_by = ?
            WHERE id = 1
        """, (mode, now, now, by))
        conn.commit()

    logger.info(f"Pipeline mode changé: {old_mode} → {mode} (par {by})")
    return True


def get_pipeline_config() -> Dict[str, Any]:
    """
    Récupère la configuration complète du pipeline.

    Returns:
        Dict avec mode, auto_sync_enabled, auto_sync_interval, etc.
    """
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM pipeline_config WHERE id = 1").fetchone()
        if row:
            return dict(row)

        # Fallback si pas de config (ne devrait pas arriver)
        return {
            "mode": PipelineMode.MANUAL.value,
            "auto_sync_enabled": False,
            "auto_sync_interval": 60,
            "max_concurrent_scans": 3,
            "last_auto_sync": None,
            "last_mode_change": None,
        }


def update_pipeline_config(
    auto_sync_enabled: Optional[bool] = None,
    auto_sync_interval: Optional[int] = None,
    max_concurrent_scans: Optional[int] = None,
    by: str = "user"
) -> bool:
    """
    Met à jour les paramètres du pipeline.

    Args:
        auto_sync_enabled: Activer/désactiver sync auto B1
        auto_sync_interval: Intervalle sync en secondes
        max_concurrent_scans: Nombre max de scans parallèles
        by: 'user' ou 'system'
    """
    now = _now()

    with get_connection() as conn:
        conn.execute("""
            UPDATE pipeline_config SET
                auto_sync_enabled = COALESCE(?, auto_sync_enabled),
                auto_sync_interval = COALESCE(?, auto_sync_interval),
                max_concurrent_scans = COALESCE(?, max_concurrent_scans),
                updated_at = ?,
                updated_by = ?
            WHERE id = 1
        """, (auto_sync_enabled, auto_sync_interval, max_concurrent_scans, now, by))
        conn.commit()

    logger.info(f"Pipeline config mise à jour par {by}")
    return True


def update_last_auto_sync() -> None:
    """Met à jour le timestamp du dernier sync automatique."""
    with get_connection() as conn:
        conn.execute("""
            UPDATE pipeline_config SET last_auto_sync = ? WHERE id = 1
        """, (_now(),))
        conn.commit()


def get_tasks_ready_for_scan(limit: int = 3) -> List[Dict[str, Any]]:
    """
    Récupère les tâches SYNCED prêtes pour le scan (mode auto).

    En mode AUTO/SEMI_AUTO, l'orchestrateur utilise cette fonction
    pour trouver les tâches à passer en SCANNING.

    Args:
        limit: Nombre max de tâches (respecte max_concurrent_scans)

    Returns:
        Liste des tâches en statut SYNCED
    """
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, source_path, operator_name, camera_name, shoot_date, priority
            FROM tasks
            WHERE status = 'SYNCED'
            ORDER BY priority ASC, created_at ASC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(row) for row in rows]


def get_tasks_ready_for_proxy() -> List[Dict[str, Any]]:
    """
    Récupère les tâches SCANNED prêtes pour la génération de proxies.

    En mode AUTO/SEMI_AUTO, l'orchestrateur utilise cette fonction
    pour trouver les tâches dont les rushes doivent être mis en queue.

    Returns:
        Liste des tâches en statut SCANNED avec rush_count > 0
    """
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, source_path, rush_count, operator_name, camera_name
            FROM tasks
            WHERE status = 'SCANNED' AND rush_count > 0
            ORDER BY priority ASC, created_at ASC
        """).fetchall()
        return [dict(row) for row in rows]


def get_tasks_scanned_no_rushes() -> List[Dict[str, Any]]:
    """
    Récupère les tâches SCANNED sans rushes (à compléter directement).

    En mode AUTO, ces tâches passent directement en COMPLETED
    car elles n'ont pas de vidéos master à transformer en proxy.

    Returns:
        Liste des tâches en statut SCANNED avec rush_count = 0
    """
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, source_path, total_files
            FROM tasks
            WHERE status = 'SCANNED' AND (rush_count IS NULL OR rush_count = 0)
            ORDER BY created_at ASC
        """).fetchall()
        return [dict(row) for row in rows]


def get_running_scans_count() -> int:
    """Compte les tâches actuellement en scan."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE status = 'SCANNING'"
        ).fetchone()
        return row[0] if row else 0


def get_pipeline_status() -> Dict[str, Any]:
    """
    Récupère l'état complet du pipeline pour le dashboard.

    Returns:
        Dict avec mode, stats par étape, queue, etc.
    """
    config = get_pipeline_config()

    with get_connection() as conn:
        # Compter les tâches par statut pertinent
        counts = {}
        for status in ['SYNCED', 'SCANNING', 'SCANNED', 'PROXYING', 'PAUSED', 'COMPLETED', 'ERROR']:
            row = conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE status = ?", (status,)
            ).fetchone()
            counts[status.lower()] = row[0] if row else 0

        # Queue proxy
        proxy_queued = conn.execute(
            "SELECT COUNT(*) FROM rushes WHERE proxy_status = 'QUEUED'"
        ).fetchone()[0]
        proxy_processing = conn.execute(
            "SELECT COUNT(*) FROM rushes WHERE proxy_status = 'PROCESSING'"
        ).fetchone()[0]

    return {
        "mode": config["mode"],
        "auto_sync_enabled": config["auto_sync_enabled"],
        "last_auto_sync": config["last_auto_sync"],
        "last_mode_change": config["last_mode_change"],
        "tasks": counts,
        "proxy_queue": {
            "queued": proxy_queued,
            "processing": proxy_processing,
        },
        "scans_running": counts.get("scanning", 0),
        "max_concurrent_scans": config["max_concurrent_scans"],
    }


# =============================================================================
# WORKERS STATE (Architecture Multi-Workers v1.0)
# =============================================================================

def get_all_workers() -> List[Dict[str, Any]]:
    """
    Récupère l'état de tous les workers.

    Returns:
        Liste des workers avec leur état complet
    """
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT w.*, t.source_path as task_source_path, t.operator_name, t.camera_name,
                   t.rush_count as task_files_total,
                   (SELECT COUNT(*) FROM rushes r WHERE r.task_id = w.current_task_id
                    AND r.proxy_status IN ('SUCCESS', 'COPIED')) as task_files_completed
            FROM workers_state w
            LEFT JOIN tasks t ON w.current_task_id = t.id
            ORDER BY w.worker_id ASC
        """).fetchall()
        return [dict(row) for row in rows]


def get_worker_state(worker_id: int) -> Optional[Dict[str, Any]]:
    """Récupère l'état d'un worker spécifique."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM workers_state WHERE worker_id = ?", (worker_id,)
        ).fetchone()
        return dict(row) if row else None


def set_worker_enabled(worker_id: int, enabled: bool) -> bool:
    """
    Active ou désactive un worker.

    Si désactivation d'un worker avec tâche en cours:
    - La tâche est remise en queue (assigned_worker_id = NULL)
    - Le worker termine son fichier en cours avant de s'arrêter

    Returns:
        True si mise à jour effectuée
    """
    now = _now()
    with get_connection() as conn:
        # Vérifier si le worker existe
        existing = conn.execute(
            "SELECT current_task_id FROM workers_state WHERE worker_id = ?", (worker_id,)
        ).fetchone()

        if not existing:
            return False

        # Si désactivation et tâche en cours, la remettre en queue
        if not enabled and existing["current_task_id"]:
            conn.execute("""
                UPDATE tasks SET assigned_worker_id = NULL, status = 'QUEUED', updated_at = ?
                WHERE id = ? AND assigned_worker_id = ?
            """, (now, existing["current_task_id"], worker_id))

            conn.execute("""
                UPDATE workers_state SET current_task_id = NULL, current_file = NULL,
                    encoding_speed = NULL, encoding_percent = NULL, encoding_eta = NULL
                WHERE worker_id = ?
            """, (worker_id,))

        conn.execute("""
            UPDATE workers_state SET enabled = ?, updated_at = ?
            WHERE worker_id = ?
        """, (1 if enabled else 0, now, worker_id))
        conn.commit()

    logger.info(f"Worker {worker_id} {'activé' if enabled else 'désactivé'}")
    return True


def set_worker_paused(worker_id: int, paused: bool) -> bool:
    """
    Met en pause ou reprend un worker.

    Returns:
        True si mise à jour effectuée
    """
    now = _now()
    with get_connection() as conn:
        result = conn.execute("""
            UPDATE workers_state SET paused = ?, updated_at = ?
            WHERE worker_id = ?
        """, (1 if paused else 0, now, worker_id))
        conn.commit()

    logger.info(f"Worker {worker_id} {'en pause' if paused else 'repris'}")
    return result.rowcount > 0


def update_worker_heartbeat(
    worker_id: int,
    current_task_id: Optional[str] = None,
    current_file: Optional[str] = None,
    encoding_speed: Optional[float] = None,
    encoding_percent: Optional[float] = None,
    encoding_eta: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Met à jour le heartbeat d'un worker et retourne son état.

    Cette fonction est appelée périodiquement par chaque worker
    pour signaler qu'il est actif et mettre à jour sa progression.

    Returns:
        Dict avec:
        - worker_enabled: bool
        - worker_paused: bool
        - global_pause: bool
        - task_command: str ou None (PAUSE, RESUME, KILL)
    """
    now = _now()

    with get_connection() as conn:
        # Mettre à jour le heartbeat
        conn.execute("""
            UPDATE workers_state SET
                last_heartbeat = ?,
                current_task_id = COALESCE(?, current_task_id),
                current_file = ?,
                encoding_speed = ?,
                encoding_percent = ?,
                encoding_eta = ?,
                updated_at = ?
            WHERE worker_id = ?
        """, (now, current_task_id, current_file, encoding_speed,
              encoding_percent, encoding_eta, now, worker_id))

        # Récupérer l'état du worker
        worker = conn.execute(
            "SELECT enabled, paused FROM workers_state WHERE worker_id = ?", (worker_id,)
        ).fetchone()

        # Récupérer la pause globale
        global_pause_row = conn.execute(
            "SELECT value FROM global_settings WHERE key = 'global_pause'"
        ).fetchone()
        global_pause = global_pause_row["value"] == "true" if global_pause_row else False

        # Récupérer la commande de tâche si tâche en cours
        task_command = None
        if current_task_id:
            task_row = conn.execute(
                "SELECT worker_command FROM tasks WHERE id = ?", (current_task_id,)
            ).fetchone()
            task_command = task_row["worker_command"] if task_row else None

        conn.commit()

    return {
        "worker_enabled": bool(worker["enabled"]) if worker else False,
        "worker_paused": bool(worker["paused"]) if worker else False,
        "global_pause": global_pause,
        "task_command": task_command,
    }


def claim_task_for_worker(worker_id: int) -> Optional[Dict[str, Any]]:
    """
    Réclame atomiquement la prochaine tâche disponible pour un worker.

    RÈGLES D'ATTRIBUTION (dans l'ordre):
    1. Tâches en status QUEUED ou SCANNED (prêtes pour proxy)
    2. Non assignées (assigned_worker_id IS NULL)
    3. Triées par priorité ASC (P0=0 avant P1=1, etc.)
    4. À priorité égale, FIFO (created_at ASC)

    L'opération est atomique pour éviter les race conditions
    entre plusieurs workers.

    Returns:
        La tâche assignée ou None si aucune disponible
    """
    now = _now()

    with get_connection() as conn:
        # Requête atomique: UPDATE + SELECT dans une transaction
        # Cherche et assigne la prochaine tâche disponible
        task = conn.execute("""
            UPDATE tasks
            SET
                assigned_worker_id = ?,
                status = 'PROXYING',
                started_at = COALESCE(started_at, ?),
                updated_at = ?
            WHERE id = (
                SELECT id FROM tasks
                WHERE status IN ('QUEUED', 'SCANNED', 'EXTRACTED')
                  AND assigned_worker_id IS NULL
                  AND rush_count > 0
                ORDER BY priority ASC, created_at ASC
                LIMIT 1
            )
            RETURNING *
        """, (worker_id, now, now)).fetchone()

        if task:
            # Mettre à jour l'état du worker
            conn.execute("""
                UPDATE workers_state SET current_task_id = ?, updated_at = ?
                WHERE worker_id = ?
            """, (task["id"], now, worker_id))

            # Mettre les rushes en queue si nécessaire
            conn.execute("""
                UPDATE rushes SET proxy_status = 'QUEUED', proxy_queued_at = ?, updated_at = ?
                WHERE task_id = ? AND proxy_status = 'PENDING'
            """, (now, now, task["id"]))

            conn.commit()

            task_dict = dict(task)
            logger.info(f"Worker {worker_id} a réclamé tâche {task['id']} (priorité P{task['priority']})")
            return task_dict

        conn.commit()
        return None


def release_task_from_worker(worker_id: int, task_id: str, new_status: str = "QUEUED") -> bool:
    """
    Libère une tâche d'un worker (quand désactivé, erreur, ou terminé).

    Args:
        worker_id: ID du worker qui libère la tâche
        task_id: ID de la tâche à libérer
        new_status: Nouveau statut de la tâche (QUEUED, COMPLETED, ERROR)

    Returns:
        True si libération effectuée
    """
    now = _now()

    with get_connection() as conn:
        # Vérifier que le worker possède bien cette tâche
        task = conn.execute(
            "SELECT assigned_worker_id FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()

        if not task or task["assigned_worker_id"] != worker_id:
            return False

        # Libérer la tâche
        if new_status == "QUEUED":
            # Remettre en queue (garder assigned_worker_id = NULL)
            conn.execute("""
                UPDATE tasks SET assigned_worker_id = NULL, status = ?, updated_at = ?
                WHERE id = ?
            """, (new_status, now, task_id))
        else:
            # Terminé ou erreur (garder l'historique du worker)
            conn.execute("""
                UPDATE tasks SET status = ?, completed_at = ?, updated_at = ?
                WHERE id = ?
            """, (new_status, now, now, task_id))

        # Nettoyer l'état du worker
        conn.execute("""
            UPDATE workers_state SET
                current_task_id = NULL,
                current_file = NULL,
                encoding_speed = NULL,
                encoding_percent = NULL,
                encoding_eta = NULL,
                updated_at = ?
            WHERE worker_id = ?
        """, (now, worker_id))

        conn.commit()

    logger.info(f"Worker {worker_id} a libéré tâche {task_id} -> {new_status}")
    return True


def get_enabled_workers_count() -> int:
    """Compte le nombre de workers activés."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM workers_state WHERE enabled = 1"
        ).fetchone()
        return row[0] if row else 0


def set_active_workers_count(count: int) -> Dict[str, Any]:
    """
    Définit le nombre de workers actifs.

    Active les N premiers workers et désactive les autres.
    Si réduction, les tâches en cours sont remises en queue.

    Args:
        count: Nombre de workers à activer (1, 2 ou 3)

    Returns:
        Dict avec workers modifiés
    """
    if count < 1 or count > 3:
        raise ValueError("count doit être entre 1 et 3")

    now = _now()
    changes = {"enabled": [], "disabled": []}

    with get_connection() as conn:
        # Activer/désactiver les workers selon le count
        for worker_id in range(1, 4):
            should_enable = worker_id <= count

            current = conn.execute(
                "SELECT enabled, current_task_id FROM workers_state WHERE worker_id = ?",
                (worker_id,)
            ).fetchone()

            if not current:
                continue

            was_enabled = bool(current["enabled"])

            if should_enable and not was_enabled:
                # Activer
                conn.execute("""
                    UPDATE workers_state SET enabled = 1, updated_at = ?
                    WHERE worker_id = ?
                """, (now, worker_id))
                changes["enabled"].append(worker_id)

            elif not should_enable and was_enabled:
                # Désactiver et libérer la tâche
                if current["current_task_id"]:
                    conn.execute("""
                        UPDATE tasks SET assigned_worker_id = NULL, status = 'QUEUED', updated_at = ?
                        WHERE id = ?
                    """, (now, current["current_task_id"]))

                conn.execute("""
                    UPDATE workers_state SET enabled = 0, current_task_id = NULL,
                        current_file = NULL, encoding_speed = NULL, encoding_percent = NULL,
                        encoding_eta = NULL, updated_at = ?
                    WHERE worker_id = ?
                """, (now, worker_id))
                changes["disabled"].append(worker_id)

        # Mettre à jour le setting global
        conn.execute("""
            INSERT OR REPLACE INTO global_settings (key, value, updated_at)
            VALUES ('active_workers_count', ?, ?)
        """, (str(count), now))

        conn.commit()

    logger.info(f"Workers actifs: {count} (activés: {changes['enabled']}, désactivés: {changes['disabled']})")
    return changes


# =============================================================================
# GLOBAL SETTINGS
# =============================================================================

def get_global_setting(key: str) -> Optional[str]:
    """Récupère un paramètre global."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT value FROM global_settings WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else None


def set_global_setting(key: str, value: str) -> None:
    """Définit un paramètre global."""
    with get_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO global_settings (key, value, updated_at)
            VALUES (?, ?, ?)
        """, (key, value, _now()))
        conn.commit()


def is_global_pause() -> bool:
    """Vérifie si la pause globale est active."""
    value = get_global_setting("global_pause")
    return value == "true"


def set_global_pause(paused: bool) -> None:
    """Active ou désactive la pause globale."""
    set_global_setting("global_pause", "true" if paused else "false")
    logger.info(f"Pause globale {'activée' if paused else 'désactivée'}")


def get_workers_summary() -> Dict[str, Any]:
    """
    Récupère un résumé de l'état des workers pour le dashboard.

    Returns:
        Dict avec:
        - workers: Liste des workers avec leur état
        - global_pause: bool
        - active_count: int
        - queue_length: int
    """
    workers = get_all_workers()

    with get_connection() as conn:
        # Queue length (tâches en attente d'un worker)
        queue_row = conn.execute("""
            SELECT COUNT(*) FROM tasks
            WHERE status IN ('QUEUED', 'SCANNED', 'EXTRACTED')
              AND assigned_worker_id IS NULL
              AND rush_count > 0
        """).fetchone()
        queue_length = queue_row[0] if queue_row else 0

    # Enrichir les données workers
    workers_data = []
    for w in workers:
        worker_data = {
            "id": w["worker_id"],
            "enabled": bool(w["enabled"]),
            "paused": bool(w["paused"]),
            "last_heartbeat": w["last_heartbeat"],
            "encoding_speed": w["encoding_speed"],
            "encoding_percent": w["encoding_percent"],
            "encoding_eta": w["encoding_eta"],
            "current_file": w["current_file"],
        }

        # Status calculé
        if not w["enabled"]:
            worker_data["status"] = "DISABLED"
        elif w["paused"]:
            worker_data["status"] = "PAUSED"
        elif w["current_task_id"]:
            worker_data["status"] = "WORKING"
        else:
            worker_data["status"] = "STANDBY"

        # Info tâche en cours
        if w["current_task_id"]:
            worker_data["current_task"] = {
                "id": w["current_task_id"],
                "source_path": w["task_source_path"],
                "operator_name": w["operator_name"],
                "camera_name": w["camera_name"],
                "files_total": w["task_files_total"] or 0,
                "files_completed": w["task_files_completed"] or 0,
            }
        else:
            worker_data["current_task"] = None

        workers_data.append(worker_data)

    return {
        "workers": workers_data,
        "global_pause": is_global_pause(),
        "active_count": get_enabled_workers_count(),
        "queue_length": queue_length,
    }
