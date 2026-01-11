// Service API pour O-GMIT Prep (Brique 2) - API v3 Multi-Workers
// v13.0: Utilise le module d'authentification partagé
import type { PrepTask, PrepRush, PrepStats, SyncReport, WorkerStatus as TypesWorkerStatus, EncodingProgress } from '../types/api';

// =============================================================================
// AUTH - Module partagé (SSO cookies cross-briques)
// =============================================================================
import {
  getToken,
  setToken,
  clearToken,
  isAuthenticated,
  getUserName,
  setUserName,
  getUserRole,
  setUserRole,
  validateToken,
  login,
  logout,
} from '../shared/auth';
import type { AuthResponse } from '../shared/auth';

// Re-exports pour compatibilité avec le code existant
export {
  getToken,
  setToken,
  clearToken,
  isAuthenticated,
  getUserName,
  setUserName,
  getUserRole,
  setUserRole,
  validateToken,
  login,
  logout,
};
export type { AuthResponse };

// =============================================================================
// CONFIGURATION B2
// =============================================================================

const API_BASE = '/api';

// =============================================================================
// FETCH WRAPPER
// =============================================================================

class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
    this.name = 'ApiError';
  }
}

// v1.1.0: Timeout par défaut pour les requêtes API (15 secondes)
const DEFAULT_TIMEOUT = 15000;

async function apiFetch<T>(
  endpoint: string,
  options?: RequestInit & { timeout?: number }
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options?.headers as Record<string, string>),
  };

  if (token) {
    headers['X-API-Token'] = token;
  }

  // v1.1.0: AbortController pour timeout
  const controller = new AbortController();
  const timeout = options?.timeout ?? DEFAULT_TIMEOUT;
  const timeoutId = setTimeout(() => controller.abort(), timeout);

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      headers,
      signal: controller.signal,
    });
  } catch (error) {
    clearTimeout(timeoutId);
    if (error instanceof Error && error.name === 'AbortError') {
      throw new ApiError(`Timeout après ${timeout / 1000}s`, 408);
    }
    throw new ApiError('Connexion au serveur perdue', 0);
  } finally {
    clearTimeout(timeoutId);
  }

  if (response.status === 401) {
    clearToken();
    throw new ApiError('Session expirée', 401);
  }

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Erreur serveur' }));
    throw new ApiError(error.detail || `Erreur ${response.status}`, response.status);
  }

  return response.json();
}

// =============================================================================
// DATA TRANSFORMERS - API v3 vers format Dashboard
// =============================================================================

// Interface brute de l'API v3
interface ApiV3Task {
  id: number;
  b1_job_id: string | null;
  b1_signature: string | null;
  project_name: string | null;
  shoot_date: string | null;
  source_path: string;
  operator_name: string | null;
  camera_name: string | null;
  card_label: string | null;
  status: string;
  // Données B1 (attendues avant scan)
  b1_expected_files: number;
  b1_expected_size: number;
  // Compteurs après scan
  files_total: number;
  files_video_master: number;
  files_video_proxy: number;
  files_audio: number;
  files_photo: number;
  files_symbiote: number;
  files_system: number;
  files_unknown: number;
  // Progression proxy
  proxies_total: number;
  proxies_completed: number;
  proxies_failed: number;
  proxies_skipped: number;
  assigned_worker_id: number | null;
  // Priorités (v4.1)
  priority_offset: number;
  calculated_priority: number;
  is_guest: boolean;
  // Erreurs
  scan_error: string | null;
  proxy_error: string | null;
  created_at: string;
  updated_at: string;
}

// Transforme une tâche API v3 vers le format PrepTask attendu par le dashboard
function transformTask(apiTask: ApiV3Task): PrepTask {
  return {
    // IDs convertis en string
    id: String(apiTask.id),
    job_id: apiTask.b1_job_id || undefined,

    // Métadonnées
    source_path: apiTask.source_path,
    source_type: 'backup',
    status: apiTask.status as PrepTask['status'],

    // v4.1: Priorités dynamiques
    calculated_priority: (apiTask.calculated_priority ?? 2) as PrepTask['calculated_priority'],
    priority_offset: apiTask.priority_offset ?? 0,
    is_guest: apiTask.is_guest ?? false,
    priority: (apiTask.calculated_priority ?? 2) as PrepTask['calculated_priority'], // Legacy

    // Infos projet
    operator_name: apiTask.operator_name || undefined,
    camera_name: apiTask.camera_name || undefined,
    shoot_date: apiTask.shoot_date || undefined,
    project_name: apiTask.project_name || undefined,

    // Données B1 (attendues avant scan)
    expected_files: apiTask.b1_expected_files,
    expected_size: apiTask.b1_expected_size,

    // Stats fichiers - mapping des noms v3 vers v2
    total_files: apiTask.files_total,
    rush_count: apiTask.files_video_master,
    video_proxy_count: apiTask.files_video_proxy,
    audio_count: apiTask.files_audio,
    photo_count: apiTask.files_photo,
    symbiote_count: apiTask.files_symbiote,
    parasite_count: apiTask.files_system,
    unknown_count: apiTask.files_unknown,

    // Stats proxy - mapping des noms v3 vers v2
    proxy_queued: apiTask.proxies_total - apiTask.proxies_completed - apiTask.proxies_failed,
    proxy_success: apiTask.proxies_completed,
    proxy_error: apiTask.proxies_failed,

    // Timestamps
    created_at: apiTask.created_at,
    updated_at: apiTask.updated_at,

    // Messages d'erreur
    scan_error_message: apiTask.scan_error || undefined,
    proxy_error_message: apiTask.proxy_error || undefined,
  };
}

// =============================================================================
// TASKS - LIST & DETAILS (API v3)
// =============================================================================

export const fetchTasks = async (): Promise<{ tasks: PrepTask[] }> => {
  const response = await apiFetch<{ tasks: ApiV3Task[] }>('/tasks');
  return {
    tasks: response.tasks.map(transformTask),
  };
};

export const fetchTask = async (taskId: string): Promise<PrepTask> => {
  const response = await apiFetch<ApiV3Task>(`/tasks/${taskId}`);
  return transformTask(response);
};

// Interface brute des fichiers depuis l'API
interface ApiFile {
  id: number;
  task_id: number;
  filename: string;
  relative_path: string;
  classification: string;
  file_size: number;
  duration_ms: number | null;
  width: number | null;
  height: number | null;
  framerate: string | null;
  codec_name: string | null;
}

// Interface brute des proxies depuis l'API
interface ApiProxy {
  id: number;
  file_id: number;
  task_id: number;
  status: string;
  proxy_filename: string | null;
  proxy_path: string | null;
}

export const fetchTaskFiles = (taskId: string): Promise<{ files: ApiFile[]; total: number }> =>
  apiFetch(`/tasks/${taskId}/files`);

export const fetchTaskProxies = (taskId: string): Promise<{ proxies: ApiProxy[]; total: number }> =>
  apiFetch(`/tasks/${taskId}/proxies`);

// Alias pour compatibilité
export const fetchTaskRushes = fetchTaskFiles;

// =============================================================================
// STATS (avec transformation API v3)
// =============================================================================

// Interface brute de l'API v3 pour stats
interface ApiV3Stats {
  tasks: {
    by_status: Record<string, number>;
    total_tasks: number;
    total_files: number;
    total_videos: number;
    proxies_completed: number;
    proxies_failed: number;
  };
  config: {
    pipeline_mode: string;
    global_pause: boolean;
    active_workers: number;
  };
  workers: {
    active_count: number;
    global_pause: boolean;
    workers: Array<{
      id: number;
      enabled: boolean;
      status: string;
      paused: boolean;
      current_task_id: number | null;
      current_file_name: string | null;
      encoding_percent: number;
      encoding_speed: number;
      encoding_eta_seconds: number;
    }>;
    counts: {
      working: number;
      standby: number;
      paused: number;
    };
    queue_pending: number;
  };
  files: {
    files: Record<string, { count: number; size_bytes: number }>;
    proxies: Record<string, { count: number; size_bytes: number }>;
  };
  queue: {
    pending: number;
    stats: Record<string, number>;
  };
}

function transformStats(apiStats: ApiV3Stats): PrepStats {
  // Calculer les stats par catégorie depuis les données API v3
  const proxyPending = apiStats.queue?.pending || 0;
  const proxyCompleted = apiStats.tasks?.proxies_completed || 0;
  const proxyFailed = apiStats.tasks?.proxies_failed || 0;

  // Stats par catégorie depuis l'API (si disponibles)
  const byCategory = (apiStats.tasks as Record<string, unknown>)?.by_category as {
    pending?: { tasks: number; files: number; rushes: number; proxies: number };
    running?: { tasks: number; files: number; rushes: number; proxies: number };
    completed?: { tasks: number; files: number; rushes: number; proxies: number };
  } | undefined;

  return {
    // Stats par statut (task_stats)
    task_stats: apiStats.tasks?.by_status || {},

    // Stats proxy
    proxy_stats: {
      PENDING: proxyPending,
      QUEUED: proxyPending,  // Alias
      PROCESSING: apiStats.workers?.counts?.working || 0,
      SUCCESS: proxyCompleted,
      ERROR: proxyFailed,
    },

    // État de la queue (global_pause)
    queue_paused: apiStats.config?.global_pause || false,

    // Stats par catégorie (pour Sidebar) - utilise les données API si disponibles
    pending: {
      tasks: byCategory?.pending?.tasks ?? ((apiStats.tasks?.by_status?.READY || 0) + (apiStats.tasks?.by_status?.SCANNED || 0)),
      files: byCategory?.pending?.files ?? 0,
      rushes: byCategory?.pending?.rushes ?? 0,
      proxies: byCategory?.pending?.proxies ?? 0,
      size_bytes: 0,
    },
    running: {
      tasks: byCategory?.running?.tasks ?? ((apiStats.tasks?.by_status?.SCANNING || 0) +
             (apiStats.tasks?.by_status?.PROXYING || 0) +
             (apiStats.tasks?.by_status?.QUEUED || 0)),
      files: byCategory?.running?.files ?? 0,
      rushes: byCategory?.running?.rushes ?? 0,
      proxies: byCategory?.running?.proxies ?? 0,
      size_bytes: 0,
    },
    completed: {
      tasks: byCategory?.completed?.tasks ?? (apiStats.tasks?.by_status?.DONE || 0),
      files: byCategory?.completed?.files ?? 0,
      rushes: byCategory?.completed?.rushes ?? 0,
      proxies: byCategory?.completed?.proxies ?? 0,
      size_bytes: 0,
    },
    totals: {
      tasks: apiStats.tasks?.total_tasks || 0,
      files: apiStats.tasks?.total_files || 0,
      rushes: apiStats.tasks?.total_videos || 0,
      proxies: proxyCompleted + proxyFailed,
      size_bytes: Object.values(apiStats.files?.files || {}).reduce((sum, f) => sum + f.size_bytes, 0),
    },
  };
}

export const fetchStats = async (): Promise<PrepStats> => {
  const response = await apiFetch<ApiV3Stats>('/stats');
  return transformStats(response);
};

// =============================================================================
// SYNC FROM BACKUP (B1)
// =============================================================================

export const syncFromBackup = async (): Promise<SyncReport> => {
  const response = await apiFetch<{ status: string; report: { timestamp: string; total_verified_jobs: number; tasks_created: number; tasks_skipped: number; errors: number } }>('/sync/now', { method: 'POST' });
  return {
    timestamp: response.report?.timestamp || new Date().toISOString(),
    total_verified_jobs: response.report?.total_verified_jobs || 0,
    tasks_created: response.report?.tasks_created || 0,
    tasks_skipped: response.report?.tasks_skipped || 0,
    errors: response.report?.errors || 0,
  };
};

export const syncNow = (): Promise<{ status: string; message: string }> =>
  apiFetch('/sync/now', { method: 'POST' });

// =============================================================================
// WORKFLOW ACTIONS - API v3 (scan → queue)
// =============================================================================

// Lancer le scan + metadata (étape 1)
export const startScan = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/tasks/${taskId}/scan`, { method: 'POST' });

// Mettre en queue proxy (étape 2 après scan)
export const startProxy = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/tasks/${taskId}/queue`, { method: 'POST' });

// Alias
export const queueTask = startProxy;

// Traiter une tâche (utilisé en mode semi-auto/auto)
export const processTask = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/tasks/${taskId}/process`, { method: 'POST' });

// =============================================================================
// TASK CONTROL
// =============================================================================

export const pauseTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/tasks/${taskId}/pause`, { method: 'POST' });

export const resumeTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/tasks/${taskId}/resume`, { method: 'POST' });

export const archiveTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/tasks/${taskId}/archive`, { method: 'POST' });

export const deleteTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/tasks/${taskId}`, { method: 'DELETE' });

// =============================================================================
// FFMPEG CONTROL (Pause/Resume/Kill pendant génération proxy)
// =============================================================================

// Pause FFmpeg (SIGSTOP) - gèle immédiatement, reprise possible
export const pauseFFmpeg = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/tasks/${taskId}/pause-ffmpeg`, { method: 'POST' });

// Resume FFmpeg (SIGCONT) - reprend là où on en était
export const resumeFFmpeg = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/tasks/${taskId}/resume-ffmpeg`, { method: 'POST' });

// Kill FFmpeg - arrête FFmpeg et met la tâche en ERROR
export const killTask = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/tasks/${taskId}/kill-ffmpeg`, { method: 'POST' });

// =============================================================================
// PIPELINE MODE (MANUAL / SEMI_AUTO / FULL_AUTO)
// =============================================================================

export type PipelineMode = 'MANUAL' | 'SEMI_AUTO' | 'FULL_AUTO';

export const fetchPipelineMode = (): Promise<{ mode: PipelineMode }> =>
  apiFetch('/pipeline/mode');

export const setPipelineMode = (params: PipelineMode | { mode: PipelineMode; stop_current_task?: boolean }): Promise<{ status: string; mode: PipelineMode; message?: string }> => {
  const mode = typeof params === 'string' ? params : params.mode;
  const stopCurrentTask = typeof params === 'object' ? params.stop_current_task : undefined;
  const queryParams = new URLSearchParams({ mode });
  if (stopCurrentTask !== undefined) {
    queryParams.set('stop_current_task', String(stopCurrentTask));
  }
  return apiFetch(`/pipeline/mode?${queryParams.toString()}`, {
    method: 'POST',
  });
};

// =============================================================================
// FFMPEG PROFILES
// =============================================================================

export interface FFmpegProfile {
  id: string;
  name: string;
  description: string;
  codec: string;
  resolution: string;
  bitrate: string;
  hwaccel: string;  // 'qsv', 'cpu', 'nvenc', etc.
  preset?: string;   // 'ultrafast', 'medium', etc.
  quality?: number;  // CRF value
}

// Interface brute de l'API pour les profils
interface ApiFFmpegProfile {
  id: string;
  name: string;
  description: string;
  resolution: string;
  codec: string;
  preset?: string;
  crf?: number;
  is_default?: boolean;
}

export const fetchFFmpegProfiles = async (): Promise<{ profiles: FFmpegProfile[]; active: string; active_profile: string }> => {
  const res = await apiFetch<{ profiles: ApiFFmpegProfile[]; active_profile: string }>('/profiles');
  // Transformer les profils API vers le format attendu par le dashboard
  const profiles: FFmpegProfile[] = res.profiles.map(p => ({
    id: p.id,
    name: p.name,
    description: p.description,
    codec: p.codec,
    resolution: p.resolution,
    bitrate: '',  // Non fourni par l'API
    hwaccel: p.codec.includes('qsv') ? 'qsv' : 'cpu',
    preset: p.preset,
    quality: p.crf,
  }));
  return { profiles, active: res.active_profile, active_profile: res.active_profile };
};

export const fetchActiveFFmpegProfile = (): Promise<{ profile_id: string; profile: FFmpegProfile }> =>
  apiFetch('/profiles');

export const setActiveFFmpegProfile = (profileId: string): Promise<{ status: string; profile_id: string; profile_name?: string; warning?: string }> =>
  apiFetch(`/profiles/${profileId}/activate`, {
    method: 'POST',
  });

// =============================================================================
// MULTI-WORKERS MANAGEMENT (API v3)
// =============================================================================

// Interface pour la tâche courante d'un worker
export interface WorkerCurrentTask {
  id: number;
  source_path: string;
  operator_name: string | null;
  files_total: number;
  files_completed: number;
}

// Interface pour un worker (format utilisé par WorkersPanel)
export interface WorkerInfo {
  id: number;
  enabled: boolean;
  status: 'WORKING' | 'STANDBY' | 'PAUSED' | 'DISABLED';
  paused: boolean;
  current_task_id: number | null;
  current_task?: WorkerCurrentTask | null;
  current_file_name: string | null;  // Nom du fichier en cours (API: current_file_name)
  encoding_percent: number | null;
  encoding_speed: number | null;
  encoding_eta_seconds: number | null;  // ETA en secondes (API: encoding_eta_seconds)
  task_global_eta_seconds: number | null;  // v4.0.1: ETA global de la tâche
  ffmpeg_pid?: number | null;
  last_heartbeat?: string | null;
}

// Interface résumé des workers (format utilisé par Sidebar/WorkersPanel)
export interface WorkersSummary {
  workers: WorkerInfo[];
  global_pause: boolean;
  active_count: number;
  queue_length: number;
  // v4.1: ETA global pour tous les fichiers en attente
  global_speed: number;
  global_eta_seconds: number;
}

// Interface brute de l'API v3 pour workers
interface ApiV3Worker {
  id: number;
  enabled: boolean;
  status: string;
  paused: boolean;
  current_task_id: number | null;
  current_file_name: string | null;
  encoding_percent: number;
  encoding_speed: number;
  encoding_eta_seconds: number;
  task_global_eta_seconds: number;  // v4.0.1: ETA global de la tâche
}

// Transforme les données workers de l'API v3
function transformWorker(apiWorker: ApiV3Worker): WorkerInfo {
  // v4.1: Déterminer le status d'affichage correct
  // Priorité: disabled > paused > status API
  let displayStatus = apiWorker.status as WorkerInfo['status'];

  // Un worker disabled doit toujours afficher 'DISABLED'
  if (!apiWorker.enabled) {
    displayStatus = 'DISABLED';
  }
  // Un worker pausé en train de travailler doit afficher 'PAUSED'
  else if (apiWorker.paused && apiWorker.status === 'WORKING') {
    displayStatus = 'PAUSED';
  }

  return {
    id: apiWorker.id,
    enabled: apiWorker.enabled,
    status: displayStatus,
    paused: apiWorker.paused,
    current_task_id: apiWorker.current_task_id,
    current_file_name: apiWorker.current_file_name,
    encoding_percent: apiWorker.encoding_percent,
    encoding_speed: apiWorker.encoding_speed,
    encoding_eta_seconds: apiWorker.encoding_eta_seconds,
    task_global_eta_seconds: apiWorker.task_global_eta_seconds,  // v4.0.1
  };
}

// Interface interne pour les anciennes fonctions
export interface WorkersStatus {
  workers: WorkerInfo[];
  active_count: number;
  max_workers: number;
  total_idle: number;
  total_busy: number;
  total_paused: number;
  total_offline: number;
}

// Récupérer le résumé workers (format utilisé par Sidebar/WorkersPanel)
// C'est la fonction principale utilisée par App.tsx
export const fetchWorkersStatus = async (): Promise<WorkersSummary> => {
  const response = await apiFetch<{
    workers: {
      workers: ApiV3Worker[];
      global_pause: boolean;
      active_count: number;
      queue_pending: number;
      global_speed: number;  // v4.1
      global_eta_seconds: number;  // v4.1
    };
  }>('/stats');

  return {
    workers: response.workers?.workers?.map(transformWorker) || [],
    global_pause: response.workers?.global_pause || false,
    active_count: response.workers?.active_count || 0,
    queue_length: response.workers?.queue_pending || 0,
    global_speed: response.workers?.global_speed || 0,  // v4.1
    global_eta_seconds: response.workers?.global_eta_seconds || 0,  // v4.1
  };
};

// Récupérer le statut d'un worker spécifique par ID
export const fetchWorkerById = (workerId: number): Promise<WorkerInfo> =>
  apiFetch(`/workers/${workerId}`);

// Récupérer le statut worker pour App.tsx (format WorkerStatus de types/api.ts)
// v12.8.0: Retourne les infos de TOUS les workers actifs avec encoding_progress par task_id
export const fetchWorkerStatus = async (): Promise<TypesWorkerStatus | null> => {
  try {
    const summary = await fetchWorkersStatus();
    // v12.8.0: Collecter TOUS les workers actifs (pas seulement le premier)
    const workingWorkers = summary.workers.filter((w: WorkerInfo) => w.status === 'WORKING');

    // Construire le map encoding_progress par task_id
    const encodingProgressMap: Record<string, EncodingProgress> = {};
    for (const worker of workingWorkers) {
      const taskId = worker.current_task_id?.toString();
      if (taskId && worker.encoding_percent !== null) {
        encodingProgressMap[taskId] = {
          task_id: taskId,
          rush_id: null,
          current_file: worker.current_file_name,
          progress_percent: worker.encoding_percent || 0,
          progress_eta_seconds: worker.encoding_eta_seconds || 0,
          task_global_eta_seconds: worker.task_global_eta_seconds || 0,  // v4.0.1
          encoding_speed: worker.encoding_speed || 0,
          source_duration_ms: 0,
          timestamp: new Date().toISOString(),
          age_seconds: 0,
        };
      }
    }

    if (workingWorkers.length === 0) {
      return {
        running: false,
        last_heartbeat: null,
        seconds_since_heartbeat: 0,
        current_file: null,
        stop_requested: summary.global_pause,
        encoding_progress: {},
        message: 'Aucun worker actif',
      };
    }

    // Prendre le premier worker pour les infos générales (rétrocompatibilité)
    const firstWorker = workingWorkers[0];

    return {
      running: true,
      last_heartbeat: firstWorker.last_heartbeat || null,
      seconds_since_heartbeat: 0,
      current_file: firstWorker.current_file_name,
      stop_requested: summary.global_pause || firstWorker.paused,
      encoding_progress: encodingProgressMap,
      message: `${workingWorkers.length} worker(s) actif(s)`,
    };
  } catch {
    return null;
  }
};

// Définir le nombre de workers actifs (API attend query param)
export const setWorkersActiveCount = (count: number): Promise<{ status: string; active_count: number; message?: string }> =>
  apiFetch(`/workers/active-count?count=${count}`, {
    method: 'POST',
  });

// Pause un worker spécifique
export const pauseWorker = (workerId: number): Promise<{ status: string; worker_id: number }> =>
  apiFetch(`/workers/${workerId}/pause`, { method: 'POST' });

// Resume un worker spécifique
export const resumeWorker = (workerId: number): Promise<{ status: string; worker_id: number }> =>
  apiFetch(`/workers/${workerId}/resume`, { method: 'POST' });

// Désactive un worker (sans arrêter la tâche en cours)
export const disableWorker = (workerId: number): Promise<{ status: string; worker_id: number }> =>
  apiFetch(`/workers/${workerId}/disable`, { method: 'POST' });

// v4.1: Arrête un worker (tue FFmpeg, met tâche en ERROR, désactive le worker)
export const stopWorkerProcess = (workerId: number): Promise<{ status: string; worker_id: number; task_id?: number; message: string }> =>
  apiFetch(`/workers/${workerId}/stop`, { method: 'POST' });

// Réactive un worker désactivé
export const enableWorker = (workerId: number): Promise<{ status: string; worker_id: number }> =>
  apiFetch(`/workers/${workerId}/enable`, { method: 'POST' });

// Pause tous les workers
export const pauseAllWorkers = (): Promise<{ status: string; paused_count: number }> =>
  apiFetch('/workers/pause-all', { method: 'POST' });

// Resume tous les workers
export const resumeAllWorkers = (): Promise<{ status: string; resumed_count: number }> =>
  apiFetch('/workers/resume-all', { method: 'POST' });

// =============================================================================
// LEGACY COMPATIBILITY (mappage vers nouvelles fonctions)
// =============================================================================

// Ces fonctions redirigent vers les nouvelles API multi-workers
export const pauseProxyQueue = pauseAllWorkers;
export const resumeProxyQueue = resumeAllWorkers;

export const fetchProxyQueue = (): Promise<{ queue: PrepRush[]; paused: boolean }> =>
  apiFetch('/queue/files');

// Ancien WorkerStatus (single worker) - compatibilité
export interface LegacyWorkerStatus {
  running: boolean;
  last_heartbeat: string | null;
  seconds_since_heartbeat?: number;
  current_file: string | null;
  stop_requested?: boolean;
  message: string;
}

// Transforme le nouveau format multi-workers vers l'ancien format (legacy)
export const fetchLegacyWorkerStatus = async (): Promise<LegacyWorkerStatus> => {
  const summary = await fetchWorkersStatus();
  const workingWorker = summary.workers.find((w: WorkerInfo) => w.status === 'WORKING');
  const anyWorker = summary.workers[0];
  const workingCount = summary.workers.filter((w: WorkerInfo) => w.status === 'WORKING').length;
  const pausedCount = summary.workers.filter((w: WorkerInfo) => w.status === 'PAUSED').length;

  return {
    running: workingCount > 0,
    last_heartbeat: workingWorker?.last_heartbeat || anyWorker?.last_heartbeat || null,
    current_file: workingWorker?.current_file_name || null,
    stop_requested: summary.global_pause || pausedCount > 0,
    message: workingCount > 0
      ? `${workingCount} worker(s) actif(s)`
      : pausedCount > 0
        ? `${pausedCount} worker(s) en pause`
        : 'Aucun worker actif',
  };
};

// Ancien stopWorker/allowWorker - redirige vers pause/resume all
export const stopWorker = pauseAllWorkers;
export const allowWorker = resumeAllWorkers;

// =============================================================================
// HEALTH CHECK
// =============================================================================

export const checkHealth = (): Promise<{ status: string; version: string; timestamp: string }> =>
  apiFetch('/health');

export const checkBackupHealth = (): Promise<{ available: boolean; url: string; status?: string; error?: string }> =>
  apiFetch('/backup/health');

// =============================================================================
// SYSTEM STATS (CPU, GPU, Disk) - v4.2
// =============================================================================

export interface SystemStats {
  status: 'ok' | 'partial' | 'error';
  cpu_percent: number | null;
  gpu_percent: number | null;
  disk_used_bytes: number | null;
  disk_total_bytes: number | null;
  // v4.3: Températures (en °C)
  temp_cpu: number | null;
  temp_mb: number | null;
  temp_nvme: number | null;
  // v4.3: Réseau (bytes cumulés depuis boot)
  net_rx_bytes: number | null;
  net_tx_bytes: number | null;
  // v4.3: Débit réseau instantané (bytes/s)
  net_rx_speed: number | null;
  net_tx_speed: number | null;
  timestamp?: string;
  message?: string;
  error?: string;
}

/**
 * Récupère les statistiques système (CPU, GPU, espace disque, températures, réseau).
 * Les stats sont collectées par un daemon sur l'hôte Unraid et mises à jour toutes les 5s.
 */
export const fetchSystemStats = (): Promise<SystemStats> =>
  apiFetch('/system/stats');

// =============================================================================
// DEBUG / DEVELOPMENT
// TODO: REMOVE FOR PRODUCTION - Ces fonctions sont uniquement pour les tests
// =============================================================================

export interface ResetResult {
  status: string;
  message: string;
  deleted: {
    tasks_deleted: number;
    files_deleted: number;
    proxies_deleted: number;
    queue_deleted: number;
    workers_reset: number;
  };
}

/**
 * [DEV ONLY] Réinitialise complètement les bases de données B2.
 * Supprime toutes les tâches, fichiers, proxies et queue.
 *
 * TODO: REMOVE FOR PRODUCTION
 */
export const resetDatabase = (): Promise<ResetResult> =>
  apiFetch('/debug/reset', { method: 'POST' });

export interface ResetTasksResult {
  status: string;
  message: string;
  deleted: {
    tasks: number;
    history: number;
    files: number;
    proxies: number;
    symbiotes: number;
    queue: number;
    workers_reset: number;
  };
  preserved: {
    dedup_cache: number;
    proxy_files_on_disk: string;
  };
}

/**
 * [DEV ONLY] Reset "soft" : réinitialise les tâches mais préserve le cache de déduplication.
 * Les proxies existants sur disque seront réutilisés lors de la régénération.
 *
 * TODO: REMOVE FOR PRODUCTION
 */
export const resetTasks = (): Promise<ResetTasksResult> =>
  apiFetch('/debug/reset-tasks', { method: 'POST' });

// =============================================================================
// PRIORITÉS (v4.1)
// =============================================================================

import type { PriorityConfig } from '../types/api';

/**
 * Récupère la configuration des priorités.
 */
export const getPriorityConfig = (): Promise<PriorityConfig> =>
  apiFetch('/priority/config');

/**
 * Met à jour la configuration des priorités et recalcule toutes les tâches.
 */
export const updatePriorityConfig = (config: Partial<PriorityConfig>): Promise<{
  config: PriorityConfig;
  tasks_recalculated: number;
}> =>
  apiFetch('/priority/config', {
    method: 'PUT',
    body: JSON.stringify(config),
  });

/**
 * Récupère la liste des opérateurs disponibles.
 */
export const getAvailableOperators = (): Promise<{ operators: string[] }> =>
  apiFetch('/priority/operators');

/**
 * Récupère la liste des caméras disponibles.
 */
export const getAvailableCameras = (): Promise<{ cameras: string[] }> =>
  apiFetch('/priority/cameras');

/**
 * Modifie l'offset de priorité d'une tâche (+1 ou -1).
 */
export const updateTaskPriorityOffset = (taskId: string, delta: number): Promise<{
  task_id: string;
  new_priority: number;
}> =>
  apiFetch(`/tasks/${taskId}/priority-offset?delta=${delta}`, {
    method: 'PUT',
  });
