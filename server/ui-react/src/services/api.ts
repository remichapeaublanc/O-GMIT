// Service API pour O-GMIT
import type { ApiState, SystemStats, ConfigLists, AvailableCard, BlockedDevice, MetadataPreview } from '../types/api';

// Configuration API
const API_BASE = '/api';

// Token stocké (sera géré par auth plus tard)
let apiToken: string | null = null;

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

// Fetch wrapper avec gestion d'erreurs
async function apiFetch<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers: {
      ...getHeaders(),
      ...options?.headers,
    },
  });

  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      clearApiToken();
      throw new Error('Non autorisé');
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
export const fetchState = (): Promise<ApiState> =>
  apiFetch<ApiState>('/state');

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

export const retryJob = (jobId: string): Promise<{ status: string }> =>
  apiFetch(`/jobs/update/${jobId}`, {
    method: 'POST',
    body: JSON.stringify({ status: 'PENDING', command: 'retry' }),
  });

export const archiveJob = (jobId: string): Promise<{ status: string }> =>
  apiFetch(`/admin/archive/${jobId}`, { method: 'POST' });

// Envoyer une action sur un job
export const updateJobStatus = (jobId: string, status: string, errorMessage?: string): Promise<{ status: string }> =>
  apiFetch(`/jobs/update/${jobId}`, {
    method: 'POST',
    body: JSON.stringify({ status, error_message: errorMessage || '' }),
  });

// Cartes disponibles
export const fetchAvailableCards = (): Promise<{ cards: AvailableCard[] }> =>
  apiFetch('/cards/available');

// Devices bloqués
export const fetchBlockedDevices = (): Promise<{ blocked: BlockedDevice[] }> =>
  apiFetch('/admin/blocked-devices');

export const blockDevice = (deviceId: string, localIp: string, tokenName: string, jobId?: string): Promise<{ status: string }> =>
  apiFetch('/admin/block-device', {
    method: 'POST',
    body: JSON.stringify({ device_id: deviceId, local_ip: localIp, token_name: tokenName, job_id: jobId }),
  });

export const unblockDevice = (deviceId?: string, localIp?: string): Promise<{ status: string }> =>
  apiFetch('/admin/unblock-device', {
    method: 'POST',
    body: JSON.stringify({ device_id: deviceId, local_ip: localIp }),
  });

export const clearAllBlocks = (): Promise<{ status: string }> =>
  apiFetch('/admin/clear-all-blocks', { method: 'POST' });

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
