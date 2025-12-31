-- =============================================================================
-- PREP_TASKS.DB - Base des tâches B2 Prep
-- =============================================================================
-- Stocke les tâches importées depuis B1 et leur progression dans le workflow.
-- Chaque tâche représente un job B1 (carte mémoire) à traiter.
--
-- Version: 1.0.0
-- Date: 2025-12-13
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Table: tasks
-- -----------------------------------------------------------------------------
-- Une tâche = un job B1 importé dans B2 pour traitement (scan, proxy, etc.)
--
-- STATUTS (10 valeurs, dimension unique):
--   READY              - Importée, prête pour scan
--   SCANNING           - Scan en cours (worker-meta)
--   SCANNED            - Scan terminé, prête pour queue proxy
--   QUEUED             - En queue proxy, attend un worker
--   PROXYING           - Génération proxy en cours (worker-proxy)
--   DONE               - Toutes les étapes terminées avec succès
--   DONE_WITH_ERRORS   - Terminée mais avec des erreurs partielles
--   PAUSED             - Mise en pause par l'utilisateur (hors transcode)
--   PAUSED_MID_TRANSCODE - FFmpeg gelé (SIGSTOP), reprise possible
--   ERROR              - Erreur bloquante
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tasks (
    -- Identifiant unique B2
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Référence B1 (immutable après import)
    b1_job_id TEXT NOT NULL UNIQUE,           -- ex: "job_1765628853_cbb9c1e1"
    b1_signature TEXT NOT NULL,               -- ex: "13925123907_0d2500ba6f025e23"

    -- Métadonnées projet (from B1)
    project_name TEXT NOT NULL,               -- ex: "DEMO-PROJECT"
    shoot_date TEXT NOT NULL,                 -- ex: "2025-12-13"
    operator_name TEXT,                       -- ex: "REMI"
    camera_name TEXT,                         -- ex: "FX3"
    card_label TEXT,                          -- ex: "Untitled_01"
    source_path TEXT NOT NULL,                -- Chemin relatif vers les rushes

    -- Compteurs B1 (pour vérification intégrité)
    b1_expected_files INTEGER DEFAULT 0,
    b1_expected_size INTEGER DEFAULT 0,       -- En bytes

    -- Statut workflow (dimension unique)
    status TEXT NOT NULL DEFAULT 'READY'
        CHECK(status IN ('READY', 'SCANNING', 'SCANNED', 'QUEUED',
                         'PROXYING', 'DONE', 'DONE_WITH_ERRORS',
                         'PAUSED', 'PAUSED_MID_TRANSCODE', 'ERROR')),

    -- Statut avant pause (pour restauration)
    status_before_pause TEXT,

    -- Progression scan
    scan_started_at TEXT,
    scan_completed_at TEXT,
    scan_error TEXT,

    -- Progression proxy
    proxy_started_at TEXT,
    proxy_completed_at TEXT,
    proxy_error TEXT,

    -- Compteurs fichiers (mis à jour après scan)
    files_total INTEGER DEFAULT 0,            -- Total fichiers découverts
    files_video_master INTEGER DEFAULT 0,     -- Vidéos à transcoder
    files_camera_proxy INTEGER DEFAULT 0,     -- Proxies créés par la caméra (ex: SUB/ Sony)
    files_audio INTEGER DEFAULT 0,
    files_photo INTEGER DEFAULT 0,
    files_symbiote INTEGER DEFAULT 0,         -- XML, SRT, etc.
    files_system INTEGER DEFAULT 0,           -- .DS_Store, etc.
    files_unknown INTEGER DEFAULT 0,          -- Fichiers non classifiés

    -- Progression proxy
    proxies_total INTEGER DEFAULT 0,          -- = files_video_master
    proxies_completed INTEGER DEFAULT 0,
    proxies_failed INTEGER DEFAULT 0,
    proxies_skipped INTEGER DEFAULT 0,        -- Déjà existants/dédupliqués

    -- Progression organisation photos/sons
    photos_organized INTEGER DEFAULT 0,       -- Photos copiées vers PHOTOS/
    sounds_organized INTEGER DEFAULT 0,       -- Sons copiés vers SOUNDS/

    -- Worker assigné (NULL si aucun)
    assigned_worker_id INTEGER,
    assigned_at TEXT,

    -- Timestamps
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Index pour requêtes fréquentes
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_b1_job_id ON tasks(b1_job_id);
CREATE INDEX IF NOT EXISTS idx_tasks_b1_signature ON tasks(b1_signature);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_name, shoot_date);
CREATE INDEX IF NOT EXISTS idx_tasks_assigned_worker ON tasks(assigned_worker_id);

-- -----------------------------------------------------------------------------
-- Table: task_history
-- -----------------------------------------------------------------------------
-- Journal des changements de statut pour audit et debugging.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS task_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL,
    changed_by TEXT,                          -- 'user', 'worker_1', 'api', etc.
    message TEXT,                             -- Contexte optionnel
    created_at TEXT NOT NULL DEFAULT (datetime('now')),

    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_task_history_task ON task_history(task_id);
CREATE INDEX IF NOT EXISTS idx_task_history_date ON task_history(created_at);

-- -----------------------------------------------------------------------------
-- Trigger: updated_at automatique
-- -----------------------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS tasks_updated_at
    AFTER UPDATE ON tasks
    FOR EACH ROW
BEGIN
    UPDATE tasks SET updated_at = datetime('now') WHERE id = OLD.id;
END;
