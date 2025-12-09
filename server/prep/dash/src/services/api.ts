// Service API pour O-GMIT Prep (Brique 2)
import type { PrepTask, PrepFile, TaskReport, PrepStats, BackupJob } from '../types/api';

// Configuration API
const API_BASE = '/api';

// =============================================================================
// FETCH WRAPPER
// =============================================================================

async function apiFetch<T>(endpoint: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...options?.headers,
      },
    });
  } catch (err) {
    throw new Error('Connexion au serveur perdue');
  }

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Erreur serveur' }));
    throw new Error(error.detail || `Erreur ${response.status}`);
  }

  return response.json();
}

// =============================================================================
// TÂCHES PREP
// =============================================================================

// Liste des tâches
export const fetchTasks = (): Promise<{ tasks: PrepTask[] }> =>
  apiFetch('/tasks');

// Détails d'une tâche
export const fetchTask = (taskId: string): Promise<PrepTask> =>
  apiFetch(`/tasks/${taskId}`);

// Fichiers d'une tâche
export const fetchTaskFiles = (taskId: string): Promise<{ files: PrepFile[] }> =>
  apiFetch(`/tasks/${taskId}/files`);

// Rapport d'une tâche
export const fetchTaskReport = (taskId: string): Promise<TaskReport> =>
  apiFetch(`/tasks/${taskId}/report`);

// Statistiques globales
export const fetchStats = (): Promise<PrepStats> =>
  apiFetch('/dashboard/stats');

// =============================================================================
// ACTIONS SUR LES TÂCHES
// =============================================================================

// Créer une tâche depuis un job Brique 1
export interface CreateTaskRequest {
  job_id: string;
  priority?: number;
}

export const createTask = (data: CreateTaskRequest): Promise<{ task_id: string }> =>
  apiFetch('/tasks/create', {
    method: 'POST',
    body: JSON.stringify(data),
  });

// Lancer la classification
export const startClassification = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/tasks/${taskId}/classify`, {
    method: 'POST',
  });

// Lancer l'extraction des métadonnées
export const startExtraction = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/tasks/${taskId}/extract`, {
    method: 'POST',
  });

// Lancer la génération des proxies
export const startProxyGeneration = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/tasks/${taskId}/proxy/start`, {
    method: 'POST',
  });

// Générer le proxy d'un fichier spécifique
export const generateFileProxy = (fileId: string): Promise<{ status: string; proxy_path?: string }> =>
  apiFetch(`/files/${fileId}/proxy`, {
    method: 'POST',
  });

// Supprimer une tâche
export const deleteTask = (taskId: string): Promise<{ status: string }> =>
  apiFetch(`/tasks/${taskId}`, {
    method: 'DELETE',
  });

// =============================================================================
// JOBS BRIQUE 1 (pour import)
// =============================================================================

// Récupérer les jobs terminés de Brique 1 disponibles pour import
export const fetchAvailableJobs = (): Promise<{ jobs: BackupJob[] }> =>
  apiFetch('/backup/jobs');

// =============================================================================
// SYNC AVEC BRIQUE 1
// =============================================================================

// Synchroniser les jobs depuis Brique 1
export const syncFromBackup = (): Promise<{ message: string; status: string }> =>
  apiFetch('/sync', {
    method: 'POST',
  });

// =============================================================================
// FICHIERS
// =============================================================================

// Détails d'un fichier
export const fetchFile = (fileId: string): Promise<PrepFile> =>
  apiFetch(`/files/${fileId}`);

// Métadonnées d'un fichier
export const fetchFileMetadata = (fileId: string): Promise<Record<string, unknown>> =>
  apiFetch(`/files/${fileId}/metadata`);

// Extraire les métadonnées d'un fichier spécifique
export const extractFileMetadata = (fileId: string): Promise<{ status: string }> =>
  apiFetch(`/files/${fileId}/extract`, {
    method: 'POST',
  });
