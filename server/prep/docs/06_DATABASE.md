# Base de donnees Media Index
## 9. Base de données Media Index

### 9.1 Schéma SQLite

```sql
-- media_index.db
-- Base de données des rushes indexés par la Brique 2

-- ═══════════════════════════════════════════════════════
-- TABLE PRINCIPALE : RUSHES
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS rushes (
    -- Identification
    id TEXT PRIMARY KEY,                    -- UUID unique
    content_hash TEXT NOT NULL,             -- xxHash64 complet
    quick_hash TEXT NOT NULL,               -- xxHash64 partiel
    original_path TEXT NOT NULL,            -- Chemin absolu
    original_filename TEXT NOT NULL,

    -- Contexte Brique 1
    project_name TEXT NOT NULL,
    cadreur TEXT NOT NULL,
    camera_label TEXT,
    shoot_date TEXT NOT NULL,               -- YYYY-MM-DD
    card_folder TEXT,
    backup_job_id TEXT,

    -- Technique vidéo
    duration_seconds REAL,
    width INTEGER,
    height INTEGER,
    fps REAL,
    fps_exact TEXT,
    codec TEXT,
    codec_profile TEXT,
    bitrate_mbps REAL,
    bit_depth INTEGER,
    chroma_subsampling TEXT,

    -- Couleur
    color_primaries TEXT,
    color_transfer TEXT,
    color_matrix TEXT,
    color_range TEXT,

    -- Orientation
    rotation INTEGER DEFAULT 0,
    is_vertical INTEGER DEFAULT 0,
    aspect_ratio TEXT,

    -- Timecode
    timecode_start TEXT,
    timecode_source TEXT,
    timecode_confidence REAL,

    -- Audio
    audio_tracks INTEGER DEFAULT 0,
    audio_codec TEXT,
    audio_channels TEXT,
    audio_sample_rate INTEGER,

    -- Caméra (sidecar)
    camera_manufacturer TEXT,
    camera_model TEXT,
    lens TEXT,
    iso INTEGER,
    shutter_angle REAL,
    white_balance INTEGER,

    -- GPS
    gps_latitude REAL,
    gps_longitude REAL,
    gps_altitude REAL,

    -- Dates
    creation_time TEXT,
    modification_time TEXT,
    indexed_at TEXT NOT NULL,

    -- Doublons
    is_duplicate INTEGER DEFAULT 0,
    duplicate_of TEXT,
    duplicate_reason TEXT,

    -- Proxy
    proxy_path TEXT,
    proxy_status TEXT DEFAULT 'pending',    -- pending, processing, done, failed
    proxy_generated_at TEXT,

    -- Organisation
    symlink_path TEXT,
    edit_name TEXT,

    -- Qualité données
    metadata_quality REAL,

    -- Classification
    file_type TEXT NOT NULL,                -- RUSH_VIDEO, RUSH_AUDIO, etc.
    classification_confidence REAL
);

-- Index pour recherches rapides
CREATE INDEX IF NOT EXISTS idx_rushes_hash ON rushes(content_hash);
CREATE INDEX IF NOT EXISTS idx_rushes_project ON rushes(project_name);
CREATE INDEX IF NOT EXISTS idx_rushes_date ON rushes(shoot_date);
CREATE INDEX IF NOT EXISTS idx_rushes_cadreur ON rushes(cadreur);
CREATE INDEX IF NOT EXISTS idx_rushes_proxy ON rushes(proxy_status);
CREATE INDEX IF NOT EXISTS idx_rushes_duplicate ON rushes(is_duplicate);

-- ═══════════════════════════════════════════════════════
-- TABLE : FICHIERS IGNORÉS (pour audit)
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS ignored_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    filename TEXT NOT NULL,
    size_bytes INTEGER,
    file_type TEXT NOT NULL,                -- CAMERA_PROXY, SYSTEM_FILE, etc.
    reason TEXT,                            -- Raison de l'exclusion
    indexed_at TEXT NOT NULL
);

-- ═══════════════════════════════════════════════════════
-- TABLE : MÉTADONNÉES INCERTAINES
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS metadata_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rush_id TEXT NOT NULL,
    field_name TEXT NOT NULL,
    source1 TEXT NOT NULL,
    value1 TEXT,
    source2 TEXT NOT NULL,
    value2 TEXT,
    resolved_value TEXT,
    resolution_method TEXT,                 -- "priority", "average", "manual"
    FOREIGN KEY (rush_id) REFERENCES rushes(id)
);

-- ═══════════════════════════════════════════════════════
-- TABLE : JOBS DE PROXY
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS proxy_jobs (
    id TEXT PRIMARY KEY,
    rush_id TEXT NOT NULL,
    input_path TEXT NOT NULL,
    output_path TEXT NOT NULL,
    status TEXT DEFAULT 'pending',

    -- Stats
    started_at TEXT,
    completed_at TEXT,
    duration_seconds REAL,
    input_size_bytes INTEGER,
    output_size_bytes INTEGER,
    fps_achieved REAL,

    -- Erreurs
    error_message TEXT,
    retries INTEGER DEFAULT 0,

    FOREIGN KEY (rush_id) REFERENCES rushes(id)
);

CREATE INDEX IF NOT EXISTS idx_proxy_jobs_status ON proxy_jobs(status);
CREATE INDEX IF NOT EXISTS idx_proxy_jobs_rush ON proxy_jobs(rush_id);

-- ═══════════════════════════════════════════════════════
-- TABLE : BATCHES (pour reporting)
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS proxy_batches (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    completed_at TEXT,

    total_rushes INTEGER,
    proxies_generated INTEGER,
    proxies_failed INTEGER,
    proxies_skipped INTEGER,

    total_input_size_bytes INTEGER,
    total_output_size_bytes INTEGER,
    processing_time_seconds REAL,

    trigger_type TEXT,                      -- "manual", "scheduled", "event"
    report_path TEXT
);

-- ═══════════════════════════════════════════════════════
-- VUE : RUSHES AVEC STATS
-- ═══════════════════════════════════════════════════════

CREATE VIEW IF NOT EXISTS rushes_summary AS
SELECT
    project_name,
    shoot_date,
    cadreur,
    COUNT(*) as total_rushes,
    SUM(duration_seconds) / 3600 as total_hours,
    SUM(CASE WHEN proxy_status = 'done' THEN 1 ELSE 0 END) as proxies_done,
    SUM(CASE WHEN is_duplicate = 1 THEN 1 ELSE 0 END) as duplicates
FROM rushes
WHERE file_type = 'RUSH_VIDEO'
GROUP BY project_name, shoot_date, cadreur
ORDER BY shoot_date, cadreur;
```

### 9.2 Séparation des bases de données

Pour garantir l'indépendance des briques :

```
/volume1/O-GMIT_Server/data/
├── files_index.db       ← Brique 1 (backup, signatures cartes)
├── media_index.db       ← Brique 2 (rushes, métadonnées, proxies)
├── notes.db             ← Brique 3 (future, annotations cadreurs)
└── tasks.json           ← Brique 1 (jobs de transfert)
```

**Règle** : Chaque brique ne lit/écrit QUE sa propre base de données.
La communication se fait par événements (Redis ou fichier JSON).

---

