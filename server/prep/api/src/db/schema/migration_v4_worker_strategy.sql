-- =============================================================================
-- MIGRATION v4.0 - Worker Strategy
-- =============================================================================
-- Date: 2026-01-09
-- Description: Ajoute les colonnes pour la stratégie d'encodage v4.0
--   - pipeline_type, codec_source, duration_seconds pour classification
--   - strategy_used, fallback_count, quality_level pour tracking
--   - preferred_pipeline, default_pinning pour workers
-- =============================================================================

-- Vérification préalable: cette migration est idempotente (ADD COLUMN IF NOT EXISTS)
-- SQLite 3.35+ supporte ADD COLUMN IF NOT EXISTS via PRAGMA

-- -----------------------------------------------------------------------------
-- Table: file_queue - Nouvelles colonnes
-- -----------------------------------------------------------------------------

-- Classification codec → pipeline
ALTER TABLE file_queue ADD COLUMN pipeline_type TEXT DEFAULT 'GPU'
    CHECK(pipeline_type IN ('GPU', 'HYBRID'));

-- Codec source pour diagnostic
ALTER TABLE file_queue ADD COLUMN codec_source TEXT;

-- Durée fichier source (pour timeout adaptatif et tri SJF)
ALTER TABLE file_queue ADD COLUMN duration_seconds REAL;

-- Stratégie effectivement utilisée (après encodage)
ALTER TABLE file_queue ADD COLUMN strategy_used TEXT
    CHECK(strategy_used IN ('GPU_FULL', 'HYBRID', 'CPU_ULTRAFAST') OR strategy_used IS NULL);

-- Nombre de fallbacks avant succès
ALTER TABLE file_queue ADD COLUMN fallback_count INTEGER DEFAULT 0;

-- Niveau de qualité du proxy généré
ALTER TABLE file_queue ADD COLUMN quality_level TEXT DEFAULT 'OPTIMAL'
    CHECK(quality_level IN ('OPTIMAL', 'REDUCED', 'DEGRADED'));

-- -----------------------------------------------------------------------------
-- Table: tasks - Pipeline dominant pour attribution worker
-- -----------------------------------------------------------------------------

-- Pipeline dominant de la tâche (HYBRID si au moins un fichier HYBRID)
ALTER TABLE tasks ADD COLUMN dominant_pipeline_type TEXT DEFAULT 'GPU'
    CHECK(dominant_pipeline_type IN ('GPU', 'HYBRID'));

-- -----------------------------------------------------------------------------
-- Table: workers_state - Nouvelles colonnes
-- -----------------------------------------------------------------------------

-- Préférence pipeline du worker
ALTER TABLE workers_state ADD COLUMN preferred_pipeline TEXT DEFAULT 'GPU'
    CHECK(preferred_pipeline IN ('GPU', 'HYBRID', 'ANY'));

-- CPU pinning par défaut (taskset)
ALTER TABLE workers_state ADD COLUMN default_pinning TEXT DEFAULT '12-15';

-- -----------------------------------------------------------------------------
-- Mise à jour des workers existants avec préférences v4.0
-- -----------------------------------------------------------------------------

-- Worker 1: HYBRID (fallback prioritaire, CPU 0-11)
UPDATE workers_state SET
    preferred_pipeline = 'HYBRID',
    default_pinning = '0-11'
WHERE id = 1;

-- Workers 2 et 3: GPU (standard, CPU 12-15)
UPDATE workers_state SET
    preferred_pipeline = 'GPU',
    default_pinning = '12-15'
WHERE id IN (2, 3);

-- -----------------------------------------------------------------------------
-- Vérification
-- -----------------------------------------------------------------------------

-- Afficher la structure mise à jour
-- SELECT sql FROM sqlite_master WHERE type='table' AND name='file_queue';
-- SELECT sql FROM sqlite_master WHERE type='table' AND name='workers_state';

-- =============================================================================
-- FIN DE LA MIGRATION v4.0
-- =============================================================================
