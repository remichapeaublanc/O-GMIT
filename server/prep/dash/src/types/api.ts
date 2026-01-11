// Types pour l'API O-GMIT Prep (Brique 2) - Workflow Manuel v2
//
// WORKFLOW SIMPLIFIÉ À 3 ÉTAPES:
//   1. SYNC    - Récupération des jobs depuis B1
//   2. SCAN    - Classification + FFprobe (métadonnées incluses)
//   3. PROXY   - Génération des proxies vidéo
//
// L'étape "Metadata" est maintenant fusionnée avec "Scan" dans le worker-meta.

// =============================================================================
// STATUTS DES TÂCHES PREP - WORKFLOW MANUEL
// =============================================================================

export type TaskStatus =
  // États d'attente (workflow manuel)
  | 'PENDING'           // Tâche créée, aucune étape lancée
  | 'SYNCED'            // Sync B1 OK, prête pour Scan
  | 'READY'             // Prête (alias SYNCED)
  | 'SCANNED'           // Scan + Metadata terminés, prête pour Proxy
  | 'EXTRACTED'         // [LEGACY] Alias de SCANNED (rétrocompatibilité)
  | 'NEEDS_REVIEW'      // Scan terminé, certains fichiers nécessitent validation
  // États en cours
  | 'SCANNING'          // Scan + Classification + Metadata en cours
  | 'EXTRACTING'        // [LEGACY] Alias de SCANNING
  | 'QUEUED'            // En queue pour proxy, worker va la prendre
  | 'PROXYING'          // Génération proxy en cours
  | 'PAUSED_MID_TRANSCODE'  // FFmpeg en pause (SIGSTOP), reprise possible
  // États finaux
  | 'COMPLETED'         // Toutes étapes terminées
  | 'DONE'              // Alias COMPLETED (API v3)
  | 'COMPLETED_WITH_ERRORS'  // Terminé mais certains fichiers en erreur
  | 'DONE_WITH_ERRORS'  // Alias COMPLETED_WITH_ERRORS (API v3)
  // États spéciaux
  | 'PAUSED'            // Mis en pause par l'utilisateur (queue)
  | 'ERROR';            // Erreur bloquante

export type RushStatus =
  | 'PENDING'           // En attente
  | 'QUEUED'            // En queue pour proxy
  | 'PROCESSING'        // Proxy en cours
  | 'SUCCESS'           // Proxy généré
  | 'ERROR'             // Erreur
  | 'SKIPPED';          // Ignoré (non vidéo)

export type FileType =
  | 'rush'              // Fichier vidéo principal
  | 'photo'             // Photo
  | 'metadata'          // Fichier métadonnées (XML, BIM, etc.)
  | 'system'            // Fichier système (.DS_Store, etc.)
  | 'other';            // Autre

// v4.1: Priorités dynamiques (0-5)
// 0 = Pause (jamais traité), 1-5 = actif (5 = max)
export type Priority = 0 | 1 | 2 | 3 | 4 | 5;
export const PRIORITY_LABELS: Record<Priority, string> = {
  0: 'PAUSE',
  1: 'TRÈS BAS',
  2: 'BAS',
  3: 'NORMAL',
  4: 'HAUT',
  5: 'URGENT'
};

// Couleurs des pastilles de priorité (TailwindCSS)
export const PRIORITY_COLORS: Record<Priority, string> = {
  0: 'bg-gray-400 text-gray-800',
  1: 'bg-green-200 text-green-800',
  2: 'bg-green-300 text-green-800',
  3: 'bg-green-400 text-white',
  4: 'bg-green-500 text-white',
  5: 'bg-green-600 text-white'
};

// Configuration des priorités
export interface PriorityConfig {
  disable_guest_proxies: boolean;
  priority_operators: string[];
  priority_cameras: string[];
}

// =============================================================================
// INTERFACES
// =============================================================================

export interface PrepTask {
  id: string;
  job_id?: string;              // ID du job Brique 1
  source_path: string;          // Chemin des rushes
  source_type: string;          // backup, manual
  status: TaskStatus;           // Statut workflow manuel

  // v4.1: Priorités dynamiques
  calculated_priority: Priority;  // Priorité finale (0-5)
  priority_offset: number;        // Ajustement manuel
  is_guest: boolean;              // True si opérateur invité (nom-XX)

  // Legacy (rétrocompatibilité)
  priority?: Priority;            // Déprécié, utiliser calculated_priority

  // Métadonnées
  operator_name?: string;       // Nom du cadreur
  camera_name?: string;         // Nom de la caméra
  shoot_date?: string;          // Date de tournage

  // Stats fichiers (depuis B1)
  expected_files?: number;      // Nombre fichiers annoncé par B1
  expected_size?: number;       // Taille totale annoncée par B1 (bytes)
  project_name?: string;        // Nom du projet depuis B1

  // Stats fichiers (après scan) - comptage détaillé
  total_files?: number;         // Nombre total après scan
  rush_count?: number;          // Vidéos master (nécessitant proxy)
  video_proxy_count?: number;   // Vidéos déjà proxy (ignorées)
  audio_count?: number;         // Fichiers audio (WAV, MP3, etc.)
  photo_count?: number;         // Fichiers photo (JPG, DNG, etc.)
  symbiote_count?: number;      // Fichiers métadonnées (XML, SRT, etc.)
  parasite_count?: number;      // Fichiers système ignorés (.DS_Store, etc.)
  unknown_count?: number;       // Fichiers non classifiés
  other_count?: number;         // Fichiers divers (proxy cam, unknown, etc.)
  total_size?: number;          // Taille totale en bytes

  // Progression proxy
  proxy_queued?: number;        // En queue
  proxy_success?: number;       // Générés avec succès
  proxy_error?: number;         // Erreurs proxy

  // Timestamps
  created_at: string;
  started_at?: string;
  completed_at?: string;
  updated_at?: string;

  // Erreurs
  error_message?: string;
  scan_error_message?: string;    // Message d'erreur du scan
  proxy_error_message?: string;   // Message d'erreur proxy

  // Étape actuelle (pour affichage)
  current_step?: 'sync' | 'scan' | 'extract' | 'proxy';
  current_file?: string;        // Fichier en cours de traitement
}

export interface PrepRush {
  id: string;
  task_id: string;
  filename: string;
  relative_path: string;
  file_type: FileType;
  size: number;
  hash?: string;

  // Métadonnées techniques (FFprobe)
  duration_ms?: number;
  width?: number;
  height?: number;
  fps?: number;
  codec?: string;
  bitrate?: number;

  // Métadonnées caméra
  timecode?: string;
  record_date?: string;
  camera_model?: string;

  // Proxy
  proxy_status: RushStatus;
  proxy_path?: string;
  proxy_error?: string;

  created_at: string;
}

// Stats par catégorie (en attente, en cours, terminées, total)
export interface CategoryStats {
  tasks: number;
  files: number;
  rushes: number;
  proxies: number;
  size_bytes: number;
}

export interface PrepStats {
  // Stats par catégorie (nouveau format)
  pending?: CategoryStats;
  running?: CategoryStats;
  completed?: CategoryStats;
  totals?: CategoryStats;

  // Stats par statut (legacy)
  task_stats: Record<string, number>;

  // Stats proxy (format dynamique)
  proxy_stats: Record<string, number>;

  // État de la queue
  queue_paused: boolean;

  // Tâches récentes (pour affichage rapide)
  recent_tasks?: PrepTask[];
}

export interface SyncReport {
  timestamp: string;
  total_verified_jobs: number;
  tasks_created: number;
  tasks_skipped: number;
  errors: number;
}

// =============================================================================
// HELPERS - STATUS
// =============================================================================

// Statuts considérés comme "en cours"
// Note: EXTRACTING est legacy (alias de SCANNING dans le nouveau workflow)
// QUEUED = en queue proxy, considéré comme "en cours" car traitement imminent
const RUNNING_STATUSES: TaskStatus[] = ['SCANNING', 'EXTRACTING', 'QUEUED', 'PROXYING'];

// Statuts où l'on peut lancer une étape (workflow 3 étapes)
// Note: 'extract' est conservé pour rétrocompatibilité mais redirige vers 'scan'
const ACTIONABLE_STATUSES: Record<string, TaskStatus[]> = {
  scan: ['PENDING', 'SYNCED', 'ERROR', 'NEEDS_REVIEW'],
  extract: ['SCANNED', 'ERROR'],  // [LEGACY] Alias de scan
  proxy: ['SCANNED', 'EXTRACTED', 'NEEDS_REVIEW', 'ERROR'],  // EXTRACTED = SCANNED (legacy)
};

export const isRunningStatus = (status: TaskStatus | string): boolean =>
  RUNNING_STATUSES.includes(status as TaskStatus);

export const isErrorStatus = (status: TaskStatus | string): boolean =>
  status === 'ERROR' || status === 'COMPLETED_WITH_ERRORS' || status === 'DONE_WITH_ERRORS';

export const isCompletedStatus = (status: TaskStatus | string): boolean =>
  status === 'COMPLETED' || status === 'DONE';

export const isPendingStatus = (status: TaskStatus | string): boolean =>
  ['PENDING', 'SYNCED', 'READY', 'SCANNED', 'EXTRACTED', 'NEEDS_REVIEW'].includes(status);

export const isPausedStatus = (status: TaskStatus | string): boolean =>
  status === 'PAUSED';

export const isPausedMidTranscode = (status: TaskStatus | string): boolean =>
  status === 'PAUSED_MID_TRANSCODE';

export const canStartStep = (status: TaskStatus | string, step: 'scan' | 'extract' | 'proxy'): boolean =>
  ACTIONABLE_STATUSES[step]?.includes(status as TaskStatus) ?? false;

// =============================================================================
// HELPERS - DISPLAY
// =============================================================================

export const getStatusColor = (status: TaskStatus | string): string => {
  switch (status) {
    case 'COMPLETED':
    case 'DONE': return 'text-emerald-400';
    case 'COMPLETED_WITH_ERRORS':
    case 'DONE_WITH_ERRORS': return 'text-orange-400';
    case 'SCANNING':
    case 'EXTRACTING':
    case 'PROXYING': return 'text-blue-400';
    case 'PAUSED_MID_TRANSCODE': return 'text-yellow-400';  // FFmpeg en pause
    case 'SYNCED':
    case 'READY':
    case 'SCANNED':
    case 'EXTRACTED': return 'text-cyan-400';
    case 'PAUSED': return 'text-yellow-400';
    case 'ERROR': return 'text-red-400';
    case 'PENDING':
    default: return 'text-gray-400';
  }
};

export const getStatusBgColor = (status: TaskStatus | string): string => {
  switch (status) {
    case 'COMPLETED':
    case 'DONE': return 'bg-emerald-500/20 border-emerald-500/30';
    case 'COMPLETED_WITH_ERRORS':
    case 'DONE_WITH_ERRORS': return 'bg-orange-500/20 border-orange-500/30';
    case 'SCANNING':
    case 'EXTRACTING':
    case 'PROXYING': return 'bg-blue-500/20 border-blue-500/30';
    case 'PAUSED_MID_TRANSCODE': return 'bg-yellow-500/20 border-yellow-500/30';  // FFmpeg en pause
    case 'SYNCED':
    case 'READY':
    case 'SCANNED':
    case 'EXTRACTED': return 'bg-cyan-500/20 border-cyan-500/30';
    case 'PAUSED': return 'bg-yellow-500/20 border-yellow-500/30';
    case 'ERROR': return 'bg-red-500/20 border-red-500/30';
    case 'PENDING':
    default: return 'bg-gray-500/20 border-gray-500/30';
  }
};

export const getStatusLabel = (status: TaskStatus | string): string => {
  switch (status) {
    case 'PENDING': return 'En attente';
    case 'SYNCED':
    case 'READY': return 'Synchronisé';
    case 'SCANNED': return 'Scanné';  // Scan + Metadata terminés
    case 'EXTRACTED': return 'Scanné';  // [LEGACY] Alias de SCANNED
    case 'NEEDS_REVIEW': return 'À vérifier';  // Fichiers nécessitent validation
    case 'SCANNING': return 'Scan...';  // Scan + Classification + Metadata
    case 'EXTRACTING': return 'Scan...';  // [LEGACY] Alias de SCANNING
    case 'PROXYING': return 'Proxies...';
    case 'PAUSED_MID_TRANSCODE': return 'Pause FFmpeg';  // FFmpeg en pause SIGSTOP
    case 'COMPLETED':
    case 'DONE': return 'Terminé';
    case 'COMPLETED_WITH_ERRORS':
    case 'DONE_WITH_ERRORS': return 'Terminé (erreurs)';
    case 'PAUSED': return 'En pause';
    case 'ERROR': return 'Erreur';
    default: return status;
  }
};

export const getPriorityColor = (priority: Priority): string => {
  switch (priority) {
    case 0: return 'text-red-400';      // URGENT
    case 1: return 'text-orange-400';   // HIGH
    case 2: return 'text-gray-400';     // NORMAL
    case 3: return 'text-blue-400';     // LOW
    case 4: return 'text-purple-400';   // BATCH
    default: return 'text-gray-400';
  }
};

export const getRushStatusColor = (status: RushStatus): string => {
  switch (status) {
    case 'SUCCESS': return 'text-emerald-400';
    case 'PROCESSING': return 'text-blue-400';
    case 'QUEUED': return 'text-cyan-400';
    case 'ERROR': return 'text-red-400';
    case 'PENDING': return 'text-gray-400';
    case 'SKIPPED': return 'text-gray-500';
    default: return 'text-gray-400';
  }
};

// =============================================================================
// HELPERS - FORMAT
// =============================================================================

export const formatBytes = (bytes?: number | null): string => {
  if (bytes === undefined || bytes === null || isNaN(bytes)) return '0 o';
  if (bytes >= 1e12) return `${(bytes / 1e12).toFixed(1)} To`;
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} Go`;
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} Mo`;
  if (bytes >= 1e3) return `${(bytes / 1e3).toFixed(1)} Ko`;
  return `${bytes} o`;
};

export const formatDuration = (ms?: number | null): string => {
  if (!ms) return '-';
  const seconds = Math.floor(ms / 1000);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);

  if (hours > 0) {
    return `${hours}:${String(minutes % 60).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
  }
  return `${minutes}:${String(seconds % 60).padStart(2, '0')}`;
};

export const formatDate = (value?: string | null): string => {
  if (!value) return '-';
  const date = new Date(value);
  if (isNaN(date.getTime())) return '-';
  return date.toLocaleString('fr-FR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  });
};

export const formatDateShort = (value?: string | null): string => {
  if (!value) return '-';
  const date = new Date(value);
  if (isNaN(date.getTime())) return '-';
  return date.toLocaleString('fr-FR', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit'
  });
};

// =============================================================================
// STEP HELPERS - WORKFLOW 3 ÉTAPES
// =============================================================================
// Le workflow est maintenant simplifié à 3 étapes:
//   1. SYNC   - Récupération des jobs depuis B1
//   2. SCAN   - Classification + FFprobe (métadonnées incluses) via worker-meta
//   3. PROXY  - Génération des proxies vidéo via worker-proxy
//
// L'ancienne étape 'extract' est conservée pour rétrocompatibilité mais
// redirige vers 'scan' car les métadonnées sont maintenant extraites
// pendant le scan.

export type Step = 'sync' | 'scan' | 'extract' | 'proxy';

// Workflow visuel: 3 étapes (extract masqué car fusionné avec scan)
export const STEPS: Step[] = ['sync', 'scan', 'proxy'];

// Tous les steps pour rétrocompatibilité API
export const ALL_STEPS: Step[] = ['sync', 'scan', 'extract', 'proxy'];

export const getStepLabel = (step: Step): string => {
  switch (step) {
    case 'sync': return 'Sync';
    case 'scan': return 'Scan';  // Inclut maintenant classification + metadata
    case 'extract': return 'Scan';  // [LEGACY] Alias de scan
    case 'proxy': return 'Proxy';
  }
};

export const getStepFromStatus = (status: TaskStatus): Step | null => {
  switch (status) {
    case 'PENDING': return null;
    case 'SYNCED':
    case 'READY': return 'sync';
    case 'SCANNING': return 'scan';
    case 'EXTRACTING': return 'scan';  // [LEGACY] = SCANNING
    case 'SCANNED': return 'scan';
    case 'EXTRACTED': return 'scan';   // [LEGACY] = SCANNED
    case 'NEEDS_REVIEW': return 'scan';
    case 'PROXYING': return 'proxy';
    case 'COMPLETED':
    case 'COMPLETED_WITH_ERRORS': return 'proxy';
    default: return null;
  }
};

export const isStepCompleted = (status: TaskStatus, step: Step): boolean => {
  // Une étape est complétée quand on est au moins au statut d'attente suivant
  // SYNCED = sync terminé, SCANNED = scan terminé (inclut metadata)
  // Note: 'extract' est considéré terminé en même temps que 'scan'
  const stepOrder: Record<Step, number> = { sync: 1, scan: 2, extract: 2, proxy: 3 };
  const statusOrder: Record<TaskStatus, number> = {
    PENDING: 0,
    SYNCED: 1,            // sync terminé
    READY: 1,             // alias SYNCED
    SCANNING: 1.5,
    EXTRACTING: 1.5,      // [LEGACY] = SCANNING
    SCANNED: 2,           // scan + metadata terminés
    EXTRACTED: 2,         // [LEGACY] = SCANNED
    NEEDS_REVIEW: 2,      // scan terminé mais review nécessaire
    QUEUED: 2.25,         // en queue proxy
    PROXYING: 2.5,
    PAUSED_MID_TRANSCODE: 2.5,  // FFmpeg en pause pendant proxy
    COMPLETED: 3,         // proxy terminé
    DONE: 3,              // alias COMPLETED
    COMPLETED_WITH_ERRORS: 3,
    DONE_WITH_ERRORS: 3,  // alias COMPLETED_WITH_ERRORS
    PAUSED: 0,            // On ne sait pas où on en est
    ERROR: 0,
  };
  return statusOrder[status] >= stepOrder[step];
};

export const isStepRunning = (status: TaskStatus, step: Step): boolean => {
  switch (step) {
    case 'scan': return status === 'SCANNING' || status === 'EXTRACTING';
    case 'extract': return status === 'SCANNING' || status === 'EXTRACTING';  // [LEGACY]
    case 'proxy': return status === 'PROXYING' || status === 'PAUSED_MID_TRANSCODE';
    default: return false;
  }
};

export const getNextStep = (status: TaskStatus): Step | null => {
  // Workflow 3 étapes: sync → scan → proxy
  switch (status) {
    case 'PENDING':
    case 'SYNCED':
    case 'READY': return 'scan';
    case 'SCANNED':
    case 'EXTRACTED':       // [LEGACY] = SCANNED
    case 'NEEDS_REVIEW': return 'proxy';
    default: return null;
  }
};

// =============================================================================
// ENCODING PROGRESS - Progression FFmpeg en temps réel
// =============================================================================

/**
 * Données de progression d'encodage FFmpeg pour un fichier.
 * Envoyées par le worker via heartbeat toutes les ~10 secondes.
 */
export interface EncodingProgress {
  task_id: string | null;           // ID de la tâche
  rush_id: string | null;           // ID du rush en cours
  current_file: string | null;      // Nom du fichier en cours
  progress_percent: number;         // Pourcentage (0-100)
  progress_eta_seconds: number;     // ETA fichier en cours (secondes)
  task_global_eta_seconds: number;  // v4.0.1: ETA global tâche (secondes)
  encoding_speed: number;           // Vitesse (1.0 = temps réel, 2.0 = 2x)
  source_duration_ms: number;       // Durée du fichier source
  timestamp: string;                // Timestamp de la mise à jour
  age_seconds: number;              // Âge des données en secondes
}

/**
 * État du worker proxy avec progression d'encodage.
 */
export interface WorkerStatus {
  running: boolean;
  last_heartbeat: string | null;
  seconds_since_heartbeat: number;
  current_file: string | null;
  stop_requested: boolean;
  // v12.8.0: Map par task_id pour supporter plusieurs workers en parallèle
  encoding_progress: Record<string, EncodingProgress>;
  message: string;
}

/**
 * Progression globale d'une tâche (tous les fichiers).
 */
export interface TaskProgress {
  task_id: string;
  // Compteurs
  total_files: number;              // Nombre total de fichiers à encoder
  completed_files: number;          // Fichiers terminés
  current_file_index: number;       // Index du fichier en cours (1-based)
  // Progression fichier en cours
  current_file: EncodingProgress | null;
  // Progression globale calculée
  global_percent: number;           // Pourcentage global (0-100)
  global_eta_seconds: number;       // ETA global estimé
}

// =============================================================================
// HELPERS - ENCODING PROGRESS FORMAT
// =============================================================================

/**
 * Formate l'ETA en format lisible (ex: "2:34" ou "1:23:45")
 */
export const formatETA = (seconds?: number | null): string => {
  if (seconds === undefined || seconds === null || seconds <= 0) return '-';

  const secs = Math.floor(seconds);
  const mins = Math.floor(secs / 60);
  const hours = Math.floor(mins / 60);

  if (hours > 0) {
    return `${hours}:${String(mins % 60).padStart(2, '0')}:${String(secs % 60).padStart(2, '0')}`;
  }
  return `${mins}:${String(secs % 60).padStart(2, '0')}`;
};

/**
 * Formate la vitesse d'encodage (ex: "2.3x")
 */
export const formatSpeed = (speed?: number | null): string => {
  if (speed === undefined || speed === null || speed <= 0) return '-';
  return `${speed.toFixed(1)}x`;
};

/**
 * Calcule la progression globale d'une tâche.
 *
 * @param completedFiles Nombre de fichiers terminés
 * @param totalFiles Nombre total de fichiers
 * @param currentFilePercent Pourcentage du fichier en cours (0-100)
 * @returns Pourcentage global (0-100)
 */
export const calculateGlobalProgress = (
  completedFiles: number,
  totalFiles: number,
  currentFilePercent: number = 0
): number => {
  if (totalFiles <= 0) return 0;

  // Progression = (fichiers terminés + progression fichier en cours) / total
  const progress = ((completedFiles + (currentFilePercent / 100)) / totalFiles) * 100;
  return Math.min(100, Math.max(0, progress));
};

/**
 * Estime l'ETA global basé sur la vitesse moyenne.
 *
 * @param completedFiles Nombre de fichiers terminés
 * @param totalFiles Nombre total de fichiers
 * @param avgDurationMs Durée moyenne des fichiers (ms)
 * @param currentSpeed Vitesse d'encodage actuelle
 * @param currentFileEta ETA du fichier en cours (secondes)
 * @returns ETA global estimé en secondes
 */
export const estimateGlobalETA = (
  completedFiles: number,
  totalFiles: number,
  avgDurationMs: number,
  currentSpeed: number,
  currentFileEta: number = 0
): number => {
  if (totalFiles <= 0 || currentSpeed <= 0) return 0;

  const remainingFiles = totalFiles - completedFiles - 1; // -1 pour le fichier en cours

  // Temps estimé pour les fichiers restants (en secondes)
  const avgEncodingTime = (avgDurationMs / 1000) / currentSpeed;
  const remainingTime = remainingFiles * avgEncodingTime;

  return currentFileEta + remainingTime;
};
