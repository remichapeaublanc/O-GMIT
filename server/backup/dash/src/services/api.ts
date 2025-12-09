// Service API pour O-GMIT
import type { ApiState, SystemStats, ConfigLists, AvailableCard, MetadataPreview, BlockedDevice } from '../types/api';

// Configuration API
const API_BASE = '/api';

// Token stocké (sera géré par auth plus tard)
let apiToken: string | null = null;

// v11.0.10: ID de session unique pour tracker les connexions dashboard
// Fallback pour navigateurs sans crypto.randomUUID()
const dashboardSessionId = typeof crypto !== 'undefined' && crypto.randomUUID
  ? crypto.randomUUID()
  : `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;

export const setApiToken = (token: string) => {
  apiToken = token;
  localStorage.setItem('ogmit_token', token);
};

export const getApiToken = (): string | null => {
  if (!apiToken) {
    apiToken = localStorage.getItem('ogmit_token');
  }
  return apiToken;
};

export const clearApiToken = () => {
  apiToken = null;
  localStorage.removeItem('ogmit_token');
};

// Headers avec authentification
const getHeaders = (): HeadersInit => {
  const headers: HeadersInit = {
    'Content-Type': 'application/json',
  };
  const token = getApiToken();
  if (token) {
    headers['X-API-Token'] = token;
  }
  return headers;
};

// v11.1.3: Erreurs typées pour distinguer auth vs réseau
export class AuthError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'AuthError';
  }
}

export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'NetworkError';
  }
}

// v11.1.3: Vérifier si le token existe dans localStorage
export const hasToken = (): boolean => {
  return !!localStorage.getItem('ogmit_token');
};

// Fetch wrapper avec gestion d'erreurs
async function apiFetch<T>(endpoint: string, options?: RequestInit): Promise<T> {
  // v11.1.3: Vérifier si on a un token avant de faire la requête
  const token = getApiToken();
  if (!token) {
    throw new AuthError('Session expirée. Veuillez vous reconnecter.');
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      headers: {
        ...getHeaders(),
        ...options?.headers,
      },
    });
  } catch (err) {
    // Erreur réseau (pas de connexion, timeout, etc.)
    throw new NetworkError('Connexion au serveur perdue. Nouvelle tentative...');
  }

  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      clearApiToken();
      throw new AuthError('Session expirée. Veuillez vous reconnecter.');
    }
    const error = await response.json().catch(() => ({ detail: 'Erreur serveur' }));
    throw new Error(error.detail || `Erreur ${response.status}`);
  }

  return response.json();
}

// ============================================================
// ENDPOINTS
// ============================================================

// État global (jobs, agents, drives)
// v11.0.10: Envoie l'ID de session pour tracker les connexions dashboard
export const fetchState = (): Promise<ApiState> =>
  apiFetch<ApiState>('/state', {
    headers: {
      'X-Dashboard-Session': dashboardSessionId,
    },
  });

// v11.0.10: Exposer l'ID de session pour affichage (masqué partiellement)
export const getSessionId = (): string => dashboardSessionId.slice(0, 8);

// Stats système (stockage NAS)
export const fetchSystemStats = (): Promise<SystemStats> =>
  apiFetch<SystemStats>('/system/stats');

// Listes de configuration (cadreurs, caméras)
export const fetchConfigLists = (): Promise<ConfigLists> =>
  apiFetch<ConfigLists>('/config/lists');

// Config client (contient les projets)
export interface ClientConfig {
  project_name: string;
  projects: string[];
}

export const fetchClientConfig = (): Promise<ClientConfig> =>
  apiFetch<ClientConfig>('/config/client');

// Récupérer les listes avec les projets fusionnés
export const fetchConfigWithProjects = async (): Promise<ConfigLists> => {
  const [lists, clientConfig] = await Promise.all([
    fetchConfigLists(),
    fetchClientConfig(),
  ]);

  return {
    ...lists,
    projects: clientConfig.projects || [clientConfig.project_name],
    default_project: clientConfig.project_name,
  };
};

// Actions sur les jobs - via /jobs/update/{job_id}
export const pauseJob = (jobId: string): Promise<{ status: string }> =>
  apiFetch(`/jobs/update/${jobId}`, {
    method: 'POST',
    body: JSON.stringify({ status: 'PAUSING', command: 'pause' }),
  });

export const resumeJob = (jobId: string): Promise<{ status: string }> =>
  apiFetch(`/jobs/update/${jobId}`, {
    method: 'POST',
    body: JSON.stringify({ status: 'RESUMING', command: 'resume' }),
  });

export const cancelJob = (jobId: string): Promise<{ status: string }> =>
  apiFetch(`/jobs/update/${jobId}`, {
    method: 'POST',
    body: JSON.stringify({ status: 'CANCELLING', command: 'cancel' }),
  });


export const archiveJob = (jobId: string): Promise<{ status: string }> =>
  apiFetch(`/admin/archive/${jobId}`, { method: 'POST' });

// v11.0.1: Dé-archiver un job spécifique
export const unarchiveJob = (jobId: string): Promise<{ status: string; job_id: string }> =>
  apiFetch(`/admin/unarchive/${jobId}`, { method: 'POST' });

/**
 * ⚠️ ATTENTION: Cette fonction modifie directement le statut d'un job.
 * À utiliser avec précaution uniquement pour :
 * - Transitions légitimes (PAUSING → PAUSED, etc.)
 * - Corrections administratives
 * - Workflow REVERIFY (CORRUPTED → REVERIFY)
 * NE PAS utiliser pour retry/resume depuis JobCard - ces actions doivent venir de la zone d'import.
 */
export const updateJobStatus = (jobId: string, status: string, errorMessage?: string): Promise<{ status: string }> =>
  apiFetch(`/jobs/update/${jobId}`, {
    method: 'POST',
    body: JSON.stringify({ status, error_message: errorMessage || '' }),
  });

// Cartes disponibles
export const fetchAvailableCards = (): Promise<{ cards: AvailableCard[] }> =>
  apiFetch('/cards/available');

// Note: Fonctions blocked devices supprimées (fonctionnalité reportée)

// Admin actions
export const cleanSuccess = (): Promise<{ status: string }> =>
  apiFetch('/admin/clean?force_all=true', { method: 'POST' });

export const backupJson = (): Promise<{ status: string }> =>
  apiFetch('/admin/backup', { method: 'POST' });

export const cleanAgents = (): Promise<{ status: string }> =>
  apiFetch('/admin/clean_agents', { method: 'POST' });

export const unarchiveAll = (): Promise<{ status: string }> =>
  apiFetch('/admin/unarchive', { method: 'POST' });

// Supprimer définitivement un job (v10.19)
export const deleteJob = (jobId: string): Promise<{ status: string; job_id: string; deleted_job: Record<string, unknown> }> =>
  apiFetch(`/admin/job/${jobId}`, { method: 'DELETE' });

// Modification métadonnées
export const previewMetadataUpdate = (
  jobId: string,
  data: { cadreur?: string; camera?: string; shoot_date?: string }
): Promise<MetadataPreview> =>
  apiFetch(`/jobs/${jobId}/metadata/preview`, {
    method: 'POST',
    body: JSON.stringify(data),
  });

export const executeMetadataUpdate = (
  jobId: string,
  data: { cadreur?: string; camera?: string; shoot_date?: string }
): Promise<{ status: string; files_moved?: number; error?: string }> =>
  apiFetch(`/jobs/${jobId}/metadata`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });

// Ajouter un opérateur ou caméra à la liste officielle
export const addOfficialEntry = (entryType: 'operators' | 'cameras', name: string): Promise<{ status: string }> =>
  apiFetch(`/config/${entryType}`, {
    method: 'POST',
    body: JSON.stringify({ name, official: true }),
  });

// Créer un nouveau job
export interface CreateJobRequest {
  agent_id: string;
  drive_mountpoint: string;
  project_name: string;
  cadreur: string;
  camera: string;
  shoot_date: string;
  // v10.19.3: Options pour skip l'identification par l'agent
  prescan_validated?: boolean;  // Si true, l'agent ne refait pas l'identification
  delta_mode?: boolean;         // Si true, l'agent copie uniquement les nouveaux fichiers
}

export const createJob = (data: CreateJobRequest): Promise<{ job_id: string }> =>
  apiFetch('/jobs/create', {
    method: 'POST',
    body: JSON.stringify(data),
  });

// Vérifier le token en appelant /api/state avec le header X-API-Token
export const verifyToken = async (token: string): Promise<{ valid: boolean; name: string; role: string }> => {
  try {
    const response = await fetch(`${API_BASE}/state`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'X-API-Token': token,
      },
    });

    if (response.ok) {
      // Le token est valide - extraire le nom depuis le header ou utiliser un défaut
      // L'API ne retourne pas directement le nom, on le récupère via /api/config/client
      const configResponse = await fetch(`${API_BASE}/config/client`, {
        headers: { 'X-API-Token': token },
      });

      if (configResponse.ok) {
        const config = await configResponse.json();
        return {
          valid: true,
          name: config.user_name || 'Utilisateur',
          role: config.user_role || 'team',
        };
      }

      return { valid: true, name: 'Utilisateur', role: 'team' };
    } else if (response.status === 401 || response.status === 403) {
      return { valid: false, name: '', role: '' };
    }

    return { valid: false, name: '', role: '' };
  } catch {
    throw new Error('Erreur de connexion au serveur');
  }
};

// ============================================================
// BLOCAGE DE DEVICES (v11.5.2)
// ============================================================

export interface BlockDeviceRequest {
  device_id: string;
  local_ip?: string | null;
  reason?: string;
}

export const blockDevice = (data: BlockDeviceRequest): Promise<{ status: string; message: string }> =>
  apiFetch('/admin/devices/block', {
    method: 'POST',
    body: JSON.stringify(data),
  });

export const unblockDevice = (device_id: string): Promise<{ status: string; message: string }> =>
  apiFetch(`/admin/devices/unblock/${device_id}`, {
    method: 'POST',
  });

// v12.4: Typage correct avec BlockedDevice[]
export const getBlockedDevices = (): Promise<{ status: string; blocked_devices: BlockedDevice[]; total_blocked: number }> =>
  apiFetch('/admin/devices/blocked', {
    method: 'GET',
  });
