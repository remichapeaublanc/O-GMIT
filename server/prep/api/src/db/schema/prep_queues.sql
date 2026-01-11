-- =============================================================================
-- PREP_QUEUES.DB - Base des queues et workers B2 Prep
-- =============================================================================
-- Gère les files d'attente de fichiers à traiter et l'état des workers.
-- Séparé des tâches pour permettre des opérations atomiques rapides.
--
-- Version: 1.0.0
-- Date: 2025-12-13
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Table: file_queue
-- -----------------------------------------------------------------------------
-- Queue des fichiers vidéo en attente de génération proxy.
-- Un fichier = une entrée dans la queue (plus granulaire que task_queue).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS file_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Référence tâche parente
    task_id INTEGER NOT NULL,

    -- Référence fichier dans prep_files.db
    file_id INTEGER NOT NULL,

    -- Priorité (plus petit = plus prioritaire)
    priority INTEGER DEFAULT 100,

    -- Statut queue
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK(status IN ('PENDING', 'ASSIGNED', 'PROCESSING', 'DONE', 'FAILED', 'SKIPPED')),

    -- Worker assigné
    assigned_worker_id INTEGER,
    assigned_at TEXT,

    -- Timestamps
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    started_at TEXT,
    completed_at TEXT,

    -- Résultat
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,

    -- v4.0: Worker Strategy - Classification et fallback
    pipeline_type TEXT DEFAULT 'GPU'
        CHECK(pipeline_type IN ('GPU', 'HYBRID')),
    codec_source TEXT,                            -- 'hevc', 'h264_8bit', 'h264_10bit', 'prores', etc.
    duration_seconds REAL,                        -- Durée fichier source (pour timeout et tri SJF)
    strategy_used TEXT                            -- 'GPU_FULL', 'HYBRID', 'CPU_ULTRAFAST' (après encodage)
        CHECK(strategy_used IN ('GPU_FULL', 'HYBRID', 'CPU_ULTRAFAST') OR strategy_used IS NULL),
    fallback_count INTEGER DEFAULT 0,             -- Nombre de fallbacks avant succès
    quality_level TEXT DEFAULT 'OPTIMAL'          -- 'OPTIMAL' (1080p HEVC), 'REDUCED' (720p HEVC), 'DEGRADED' (720p H264)
        CHECK(quality_level IN ('OPTIMAL', 'REDUCED', 'DEGRADED'))
);

CREATE INDEX IF NOT EXISTS idx_file_queue_status ON file_queue(status);
CREATE INDEX IF NOT EXISTS idx_file_queue_task ON file_queue(task_id);
CREATE INDEX IF NOT EXISTS idx_file_queue_priority ON file_queue(priority, created_at);
CREATE INDEX IF NOT EXISTS idx_file_queue_worker ON file_queue(assigned_worker_id);

-- -----------------------------------------------------------------------------
-- Table: workers_state
-- -----------------------------------------------------------------------------
-- État des workers proxy (1 à 3 workers possibles).
-- Chaque worker a son propre état indépendant.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS workers_state (
    -- Worker ID (1, 2, ou 3)
    id INTEGER PRIMARY KEY CHECK(id BETWEEN 1 AND 3),

    -- Activation
    enabled INTEGER NOT NULL DEFAULT 0,       -- 0=désactivé, 1=activé

    -- État opérationnel
    status TEXT NOT NULL DEFAULT 'DISABLED'
        CHECK(status IN ('DISABLED', 'STANDBY', 'WORKING', 'PAUSED')),

    -- Pause individuelle (indépendant de global_pause)
    paused INTEGER NOT NULL DEFAULT 0,

    -- Tâche en cours (NULL si idle)
    current_task_id INTEGER,
    current_file_id INTEGER,
    current_file_name TEXT,

    -- Progression encodage en cours
    encoding_percent REAL DEFAULT 0,
    encoding_speed REAL DEFAULT 0,            -- ex: 2.5 = 2.5x temps réel
    encoding_eta_seconds INTEGER DEFAULT 0,

    -- PID FFmpeg (pour SIGSTOP/SIGCONT)
    ffmpeg_pid INTEGER,

    -- Commande en attente (PAUSE, RESUME, KILL)
    pending_command TEXT CHECK(pending_command IN ('PAUSE', 'RESUME', 'KILL') OR pending_command IS NULL),

    -- Statistiques session
    files_processed INTEGER DEFAULT 0,
    files_failed INTEGER DEFAULT 0,
    total_processing_time_ms INTEGER DEFAULT 0,

    -- Heartbeat
    last_heartbeat TEXT,
    last_error TEXT,

    -- Timestamps
    started_at TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),

    -- v4.0: Worker Strategy - Préférences par worker
    preferred_pipeline TEXT DEFAULT 'GPU'
        CHECK(preferred_pipeline IN ('GPU', 'HYBRID', 'ANY')),
    default_pinning TEXT DEFAULT '14-15'          -- CPU cores par défaut (taskset)
);

-- Initialiser les 3 workers avec préférences v4.0 (optimisé 2026-01-11)
-- Worker 1: MIXTE (ANY) - Prend TOUTES les tâches, fallback cascade GPU→HYBRID→CPU
-- Worker 2: GPU_FULL - Production HEVC uniquement, fallback cascade en cas d'erreur
-- Worker 3: DÉSACTIVÉ (GPU saturé au-delà de 2 sessions simultanées)
INSERT OR IGNORE INTO workers_state (id, enabled, status, preferred_pipeline, default_pinning)
    VALUES (1, 1, 'STANDBY', 'ANY', '0-13');
INSERT OR IGNORE INTO workers_state (id, enabled, status, preferred_pipeline, default_pinning)
    VALUES (2, 1, 'STANDBY', 'GPU', '14-15');
INSERT OR IGNORE INTO workers_state (id, enabled, status, preferred_pipeline, default_pinning)
    VALUES (3, 0, 'DISABLED', 'GPU', '14-15');

-- -----------------------------------------------------------------------------
-- Table: global_config
-- -----------------------------------------------------------------------------
-- Configuration globale du système de queues et pipeline.
-- Une seule ligne (id=1).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS global_config (
    id INTEGER PRIMARY KEY CHECK(id = 1),

    -- Mode pipeline
    pipeline_mode TEXT NOT NULL DEFAULT 'MANUAL'
        CHECK(pipeline_mode IN ('MANUAL', 'SEMI_AUTO', 'FULL_AUTO')),

    -- Pause globale (arrête tous les workers)
    global_pause INTEGER NOT NULL DEFAULT 0,

    -- Nombre de workers actifs (1 à 3)
    active_workers_count INTEGER NOT NULL DEFAULT 1
        CHECK(active_workers_count BETWEEN 1 AND 3),

    -- Profil FFmpeg actif
    active_ffmpeg_profile TEXT DEFAULT 'dev_current',

    -- Auto-sync depuis B1 (pour FULL_AUTO)
    auto_sync_enabled INTEGER NOT NULL DEFAULT 0,
    auto_sync_interval_seconds INTEGER DEFAULT 300,
    last_auto_sync TEXT,

    -- Statistiques globales
    total_tasks_processed INTEGER DEFAULT 0,
    total_files_processed INTEGER DEFAULT 0,
    total_processing_time_ms INTEGER DEFAULT 0,

    -- Timestamps
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Initialiser la config (une seule ligne)
INSERT OR IGNORE INTO global_config (id) VALUES (1);

-- -----------------------------------------------------------------------------
-- Table: ffmpeg_profiles
-- -----------------------------------------------------------------------------
-- Profils d'encodage FFmpeg configurables.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ffmpeg_profiles (
    id TEXT PRIMARY KEY,                      -- ex: 'dev_current', 'standard_720p'
    name TEXT NOT NULL,                       -- Nom affichable
    description TEXT,

    -- Paramètres vidéo
    resolution TEXT NOT NULL,                 -- ex: '960x540', '1280x720'
    codec TEXT NOT NULL DEFAULT 'libx264',
    preset TEXT NOT NULL DEFAULT 'ultrafast',
    crf INTEGER NOT NULL DEFAULT 26,
    tune TEXT DEFAULT 'fastdecode',
    pix_fmt TEXT DEFAULT 'yuv420p',

    -- Paramètres audio
    audio_codec TEXT DEFAULT 'copy',
    audio_bitrate TEXT,

    -- Container
    container TEXT NOT NULL DEFAULT 'mov',

    -- Métadonnées
    is_default INTEGER DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Profils par défaut (CPU)
INSERT OR IGNORE INTO ffmpeg_profiles (id, name, description, resolution, codec, preset, crf, is_default)
VALUES
    ('ultrafast_test', 'Ultra-Rapide (Test)', 'Pour tests workflow', '640x360', 'libx264', 'ultrafast', 35, 0),
    ('dev_current', 'Dev Synology', 'Référence développement', '960x540', 'libx264', 'ultrafast', 26, 1),
    ('standard_720p', 'Standard 720p', 'Review et montage', '1280x720', 'libx264', 'fast', 23, 0),
    ('high_quality', 'Haute Qualité', 'Qualité maximale', '1280x720', 'libx264', 'medium', 20, 0);

-- Profils QSV (Intel Quick Sync Video) - Serveur Orico CF56 Pro
INSERT OR IGNORE INTO ffmpeg_profiles (id, name, description, resolution, codec, preset, crf, is_default)
VALUES
    ('production_qsv', 'Production Orico (QSV)', '720p HEVC QSV - Requiert Intel GPU', '1280x720', 'hevc_qsv', 'veryfast', 25, 0),
    ('production_h264_qsv', 'Production H264 (QSV)', '720p H264 QSV - Alternative compatible', '1280x720', 'h264_qsv', 'veryfast', 23, 0);

-- -----------------------------------------------------------------------------
-- Table: priority_config (v4.1)
-- -----------------------------------------------------------------------------
-- Configuration du système de priorités dynamiques pour les tâches.
-- Permet de définir les opérateurs/caméras prioritaires et les règles.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS priority_config (
    key TEXT PRIMARY KEY,
    value TEXT,                           -- JSON pour les listes
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Valeurs par défaut
INSERT OR IGNORE INTO priority_config (key, value) VALUES
    ('disable_guest_proxies', 'false'),   -- Si true: invités à priorité 0 (pause)
    ('priority_operators', '[]'),         -- Liste JSON des opérateurs +1
    ('priority_cameras', '[]');           -- Liste JSON des caméras +1

-- Trigger: updated_at automatique pour priority_config
CREATE TRIGGER IF NOT EXISTS priority_config_updated_at
    AFTER UPDATE ON priority_config
    FOR EACH ROW
BEGIN
    UPDATE priority_config SET updated_at = datetime('now') WHERE key = OLD.key;
END;

-- -----------------------------------------------------------------------------
-- Trigger: updated_at automatique pour global_config
-- -----------------------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS global_config_updated_at
    AFTER UPDATE ON global_config
    FOR EACH ROW
BEGIN
    UPDATE global_config SET updated_at = datetime('now') WHERE id = 1;
END;

-- -----------------------------------------------------------------------------
-- Trigger: updated_at automatique pour workers_state
-- -----------------------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS workers_state_updated_at
    AFTER UPDATE ON workers_state
    FOR EACH ROW
BEGIN
    UPDATE workers_state SET updated_at = datetime('now') WHERE id = OLD.id;
END;

-- -----------------------------------------------------------------------------
-- Table: workers_meta_state
-- -----------------------------------------------------------------------------
-- État des workers metadata/scan (1 à 2 workers possibles).
-- Architecture identique aux workers proxy pour redondance.
-- Si un worker tombe, l'autre peut continuer.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS workers_meta_state (
    -- Worker Meta ID (1 ou 2)
    id INTEGER PRIMARY KEY CHECK(id BETWEEN 1 AND 2),

    -- Activation
    enabled INTEGER NOT NULL DEFAULT 0,       -- 0=désactivé, 1=activé

    -- État opérationnel
    status TEXT NOT NULL DEFAULT 'DISABLED'
        CHECK(status IN ('DISABLED', 'STANDBY', 'SCANNING', 'PAUSED')),

    -- Pause individuelle (indépendant de global_pause)
    paused INTEGER NOT NULL DEFAULT 0,

    -- Tâche en cours (NULL si idle)
    current_task_id INTEGER,
    current_folder TEXT,

    -- Statistiques session
    tasks_scanned INTEGER DEFAULT 0,
    files_found INTEGER DEFAULT 0,
    scan_errors INTEGER DEFAULT 0,

    -- Heartbeat
    last_heartbeat TEXT,
    last_error TEXT,

    -- Timestamps
    started_at TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Initialiser les 2 workers-meta (les deux activés par défaut pour parallélisme)
-- v3.4.0: Worker 2 activé par défaut pour permettre le scan parallèle
INSERT OR IGNORE INTO workers_meta_state (id, enabled, status) VALUES (1, 1, 'STANDBY');
INSERT OR IGNORE INTO workers_meta_state (id, enabled, status) VALUES (2, 1, 'STANDBY');

-- -----------------------------------------------------------------------------
-- Trigger: updated_at automatique pour workers_meta_state
-- -----------------------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS workers_meta_state_updated_at
    AFTER UPDATE ON workers_meta_state
    FOR EACH ROW
BEGIN
    UPDATE workers_meta_state SET updated_at = datetime('now') WHERE id = OLD.id;
END;
