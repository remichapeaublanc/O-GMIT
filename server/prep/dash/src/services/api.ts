// Service API pour O-GMIT Prep (Brique 2) - Workflow Manuel v2
import type { PrepTask, PrepRush, PrepStats, SyncReport } from '../types/api';

// =============================================================================
// CONFIGURATION
// =============================================================================

const API_BASE = '/api';
const TOKEN_KEY = 'ogmit_prep_token';

// Mode sans authentification (prototype)
// TODO: Activer l'authentification quand l'API B2 aura l'endpoint /auth/validate
const AUTH_ENABLED = false;

// =============================================================================
// TOKEN MANAGEMENT
// =============================================================================

export const getToken = (): string | null => localStorage.getItem(TOKEN_KEY);

export const setToken = (token: string): void => localStorage.setItem(TOKEN_KEY, token);

export const clearToken = (): void => localStorage.removeItem(TOKEN_KEY);

export const isAuthenticated = (): boolean => {
  if (!AUTH_ENABLED) return true; // Mode sans auth
  return !!getToken();
};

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

async function apiFetch<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options?.headers as Record<string, string>),
  };

  if (token && AUTH_ENABLED) {
    headers['X-API-Token'] = token;
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError('Connexion au serveur perdue', 0);
  }

  if (response.status === 401 && AUTH_ENABLED) {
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
// AUTH
// =============================================================================

export interface AuthResponse {
  valid: boolean;
  token_name?: string;
  role?: string;
  message?: string;
}

export const validateToken = async (token: string): Promise<AuthResponse> => {
  if (!AUTH_ENABLED) {
    // Mode sans auth : accepter tout token non-vide
    setToken(token);
    return { valid: true, token_name: 'Utilisateur' };
  }

  const response = await fetch(`${API_BASE}/auth/validate`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-API-Token': token,
    },
  });

  if (!response.ok) {
    return { valid: false, message: 'Token invalide' };
  }

  return response.json();
};

export const login = async (token: string): Promise<AuthResponse> => {
  const result = await validateToken(token);
  if (result.valid) {
    setToken(token);
  }
  return result;
};

export const logout = (): void => {
  clearToken();
};

// =============================================================================
// TASKS - LIST & DETAILS
// =============================================================================

export const fetchTasks = (): Promise<{ tasks: PrepTask[] }> =>
  apiFetch('/v2/tasks');

export const fetchTask = (taskId: string): Promise<PrepTask> =>
  apiFetch(`/v2/tasks/${taskId}`);

export const fetchTaskRushes = (taskId: string): Promise<{ rushes: PrepRush[] }> =>
  apiFetch(`/v2/tasks/${taskId}/rushes`);

// =============================================================================
// STATS
// =============================================================================

export const fetchStats = (): Promise<PrepStats> =>
  apiFetch('/v2/stats');

// =============================================================================
// SYNC FROM BACKUP (B1)
// =============================================================================

export const syncFromBackup = (): Promise<SyncReport> =>
  apiFetch('/sync', { method: 'POST' });

// =============================================================================
// WORKFLOW ACTIONS - WORKFLOW MANUEL V2 (2 étapes après sync)
// =============================================================================

// Lancer le scan + metadata (étape 1 après sync)
// Le worker-meta fait scan + classification + extraction metadata en une passe
export const startScan = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/v2/tasks/${taskId}/scan`, { method: 'POST' });

// Lancer la génération proxy (étape 2 après scan)
export const startProxy = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/v2/tasks/${taskId}/proxy`, { method: 'POST' });

// =============================================================================
// TASK CONTROL
// =============================================================================

// Mettre en pause
export const pauseTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/v2/tasks/${taskId}/pause`, { method: 'POST' });

// Reprendre
export const resumeTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/v2/tasks/${taskId}/resume`, { method: 'POST' });

// Archiver
export const archiveTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/v2/tasks/${taskId}/archive`, { method: 'POST' });

// Supprimer
export const deleteTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/v2/tasks/${taskId}`, { method: 'DELETE' });

// =============================================================================
// FFMPEG CONTROL (Pause/Resume/Kill pendant génération proxy)
// =============================================================================

// Pause FFmpeg (SIGSTOP) - gèle immédiatement, reprise possible
export const pauseFFmpeg = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/v2/tasks/${taskId}/pause-ffmpeg`, { method: 'POST' });

// Resume FFmpeg (SIGCONT) - reprend là où on en était
export const resumeFFmpeg = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/v2/tasks/${taskId}/resume-ffmpeg`, { method: 'POST' });

// Kill Task - arrête FFmpeg et met TOUTE la tâche en ERROR
export const killTask = (taskId: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/v2/tasks/${taskId}/kill`, { method: 'POST' });

// =============================================================================
// PROXY QUEUE CONTROL
// =============================================================================

export const pauseProxyQueue = (): Promise<{ status: string }> =>
  apiFetch('/v2/queue/pause', { method: 'POST' });

export const resumeProxyQueue = (): Promise<{ status: string }> =>
  apiFetch('/v2/queue/resume', { method: 'POST' });

export const fetchProxyQueue = (): Promise<{ queue: PrepRush[]; paused: boolean }> =>
  apiFetch('/v2/proxy/queue');

// =============================================================================
// WORKER STATUS
// =============================================================================

export interface WorkerStatus {
  running: boolean;
  last_heartbeat: string | null;
  seconds_since_heartbeat?: number;
  current_file: string | null;
  stop_requested?: boolean;
  message: string;
}

export const fetchWorkerStatus = (): Promise<WorkerStatus> =>
  apiFetch('/v2/worker/status');

export const stopWorker = (): Promise<{ status: string; message: string }> =>
  apiFetch('/v2/worker/stop', { method: 'POST' });

export const allowWorker = (): Promise<{ status: string; message: string }> =>
  apiFetch('/v2/worker/allow', { method: 'POST' });

// =============================================================================
// HEALTH CHECK
// =============================================================================

export const checkHealth = (): Promise<{ status: string; version: string }> =>
  apiFetch('/health');

export const checkBackupHealth = (): Promise<{ available: boolean; url: string; status?: string; error?: string }> =>
  apiFetch('/v2/backup/health');
