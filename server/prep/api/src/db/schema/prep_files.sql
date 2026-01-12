-- =============================================================================
-- PREP_FILES.DB - Base des fichiers B2 Prep
-- =============================================================================
-- Stocke la connaissance des fichiers découverts lors du scan:
-- - Métadonnées techniques (ffprobe)
-- - Classification (VIDEO_MASTER, AUDIO, etc.)
-- - État des proxies générés
-- - Fichiers symbiotes (XML, SRT, etc.)
--
-- Cette base est INDÉPENDANTE de B1 files_index.db.
-- B2 construit sa propre connaissance des fichiers.
--
-- Version: 1.0.0
-- Date: 2025-12-13
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Table: files
-- -----------------------------------------------------------------------------
-- Tous les fichiers découverts lors du scan d'une tâche.
-- Classification déterminée automatiquement par worker-meta.
--
-- CLASSIFICATIONS:
--   VIDEO_MASTER   - Vidéo source haute qualité (à transcoder)
--   CAMERA_PROXY   - Proxy créé par la caméra (ex: SUB/ Sony)
--   VIDEO_UNKNOWN  - Vidéo nécessitant clarification
--   AUDIO          - Fichiers audio (.wav, .mp3, etc.)
--   PHOTO          - Images (.jpg, .raw, .arw, etc.)
--   SYMBIOTE       - Métadonnées (.xml, .srt, .ale, etc.)
--   SYSTEM         - Fichiers système (.ds_store, thumbs.db)
--   UNKNOWN        - Non classifié
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Référence tâche parente
    task_id INTEGER NOT NULL,

    -- Identification fichier
    filename TEXT NOT NULL,
    relative_path TEXT NOT NULL,              -- Chemin relatif depuis source_path
    absolute_path TEXT NOT NULL,              -- Chemin complet sur NAS

    -- Propriétés fichier
    file_size INTEGER NOT NULL DEFAULT 0,     -- Bytes
    file_hash TEXT,                           -- Hash pour déduplication
    mime_type TEXT,

    -- Classification
    classification TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK(classification IN ('VIDEO_MASTER', 'CAMERA_PROXY', 'VIDEO_UNKNOWN',
                                  'AUDIO', 'PHOTO', 'SYMBIOTE', 'SYSTEM', 'UNKNOWN')),
    classification_reason TEXT,               -- Explication de la classification

    -- Métadonnées vidéo (ffprobe) - NULL si non-vidéo
    duration_ms INTEGER,
    width INTEGER,
    height INTEGER,
    framerate TEXT,                           -- ex: "23.976", "25"
    codec_name TEXT,                          -- ex: "h264", "hevc"
    codec_profile TEXT,                       -- ex: "High", "Main 10"
    pix_fmt TEXT,                        -- ex: "yuv420p", "yuv420p10le"
    bit_depth INTEGER,
    color_space TEXT,                         -- ex: "bt709", "bt2020"
    color_transfer TEXT,                      -- ex: "smpte2084" (HDR)
    bitrate INTEGER,                          -- bps

    -- v12.9.0: Métadonnées temporelles (pour B4 Edit)
    timecode_start TEXT,                      -- ex: "14:32:17:09" (choisi selon priorité)
    timecode_end TEXT,                        -- Calculé: start + duration
    datetime_recorded TEXT,                   -- ISO: "2024-12-25T14:32:17Z" (fallback si pas de TC)
    -- v4.2.0: Source du timecode (pour traçabilité)
    timecode_source TEXT,                     -- 'metadata', 'ltc_audio', 'bwf', 'xml_sidecar'
    -- v4.2.1: Stockage des deux sources de timecode
    timecode_metadata TEXT,                   -- Timecode depuis métadonnées (rtmd/format_tags)
    timecode_ltc TEXT,                        -- Timecode depuis audio LTC
    -- v4.2.2: Canal contenant le signal LTC (pour séparation audio B4)
    ltc_channel INTEGER,                      -- 0=left, 1=right, NULL=pas de LTC

    -- Métadonnées audio
    audio_codec TEXT,
    audio_channels INTEGER,
    audio_sample_rate INTEGER,

    -- Timestamps création fichier
    file_created_at TEXT,
    file_modified_at TEXT,

    -- Timestamps système
    discovered_at TEXT NOT NULL DEFAULT (datetime('now')),
    analyzed_at TEXT,

    UNIQUE(task_id, relative_path)
);

CREATE INDEX IF NOT EXISTS idx_files_task ON files(task_id);
CREATE INDEX IF NOT EXISTS idx_files_classification ON files(classification);
CREATE INDEX IF NOT EXISTS idx_files_hash ON files(file_hash);

-- -----------------------------------------------------------------------------
-- Table: proxies
-- -----------------------------------------------------------------------------
-- Proxies générés pour les fichiers VIDEO_MASTER.
-- Un fichier source peut avoir plusieurs versions proxy (différents profils).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS proxies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Référence fichier source
    file_id INTEGER NOT NULL,
    task_id INTEGER NOT NULL,

    -- Fichier proxy généré
    proxy_filename TEXT NOT NULL,
    proxy_path TEXT NOT NULL,                 -- Chemin complet du proxy
    proxy_size INTEGER,                       -- Bytes

    -- Profil utilisé
    ffmpeg_profile_id TEXT NOT NULL,

    -- Statut génération
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK(status IN ('PENDING', 'GENERATING', 'DONE', 'FAILED', 'SKIPPED')),

    -- Résultat génération
    generation_started_at TEXT,
    generation_completed_at TEXT,
    generation_duration_ms INTEGER,
    generation_speed REAL,                    -- x temps réel
    worker_id INTEGER,

    -- Erreur éventuelle
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,

    -- Hash pour déduplication cross-tâches
    source_hash TEXT,
    proxy_hash TEXT,

    -- Lien avec proxy existant (si dédupliqué)
    deduplicated_from_id INTEGER,

    -- Timestamps
    created_at TEXT NOT NULL DEFAULT (datetime('now')),

    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE,
    UNIQUE(file_id, ffmpeg_profile_id)
);

CREATE INDEX IF NOT EXISTS idx_proxies_file ON proxies(file_id);
CREATE INDEX IF NOT EXISTS idx_proxies_task ON proxies(task_id);
CREATE INDEX IF NOT EXISTS idx_proxies_status ON proxies(status);
CREATE INDEX IF NOT EXISTS idx_proxies_source_hash ON proxies(source_hash);

-- -----------------------------------------------------------------------------
-- Table: symbiotes
-- -----------------------------------------------------------------------------
-- Fichiers symbiotes associés à un fichier vidéo source.
-- Un symbiote est un fichier métadonnées lié (même nom de base).
-- Ex: A001C001.xml est symbiote de A001C001.MP4
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS symbiotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Fichier symbiote
    file_id INTEGER NOT NULL,                 -- Référence dans files

    -- Fichier vidéo parent (si identifié)
    parent_video_id INTEGER,                  -- Référence dans files

    -- Type de symbiote
    symbiote_type TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK(symbiote_type IN ('XML_METADATA', 'SIDECAR', 'SUBTITLE', 'ALE', 'EDL', 'BIM', 'UNKNOWN')),

    -- Timestamps
    linked_at TEXT NOT NULL DEFAULT (datetime('now')),

    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_video_id) REFERENCES files(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_symbiotes_file ON symbiotes(file_id);
CREATE INDEX IF NOT EXISTS idx_symbiotes_parent ON symbiotes(parent_video_id);

-- -----------------------------------------------------------------------------
-- Table: deduplication_cache
-- -----------------------------------------------------------------------------
-- Cache des hashes pour déduplication rapide cross-tâches.
-- Permet d'éviter de re-générer un proxy si la source est identique.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS deduplication_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Hash du fichier source
    source_hash TEXT NOT NULL UNIQUE,

    -- Référence vers le proxy existant
    proxy_id INTEGER NOT NULL,
    proxy_path TEXT NOT NULL,

    -- Infos pour vérification
    source_size INTEGER,
    source_duration_ms INTEGER,

    -- Timestamps
    cached_at TEXT NOT NULL DEFAULT (datetime('now')),
    last_used_at TEXT,
    use_count INTEGER DEFAULT 1,

    FOREIGN KEY (proxy_id) REFERENCES proxies(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_dedup_hash ON deduplication_cache(source_hash);
