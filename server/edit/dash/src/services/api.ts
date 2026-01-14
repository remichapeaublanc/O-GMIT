/**
 * Service API pour B4 Edit
 * v13.0: Utilise le module d'authentification partagé
 */

import type {
  HealthResponse,
  AvailableDay,
  AvailableCamera,
  XMLGenerationOptions,
  XMLGenerationResult,
  ColorProfile,
  JSXGenerationResult,
  MarkersSummary,
  Marker,
  DownloadableFile
} from '../types/api';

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

// Alias pour compatibilité
export const getApiToken = getToken;
export const setApiToken = setToken;
export const clearApiToken = clearToken;

// =============================================================================
// CONFIGURATION B4
// =============================================================================

const API_BASE = '/api';

class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
    this.name = 'ApiError';
  }
}

async function fetchApi<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const token = getApiToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };

  // Ajouter le token si disponible
  if (token) {
    headers['X-API-Token'] = token;
  }

  const response = await fetch(`${API_BASE}${endpoint}`, {
    headers: {
      ...headers,
      ...options?.headers,
    },
    ...options,
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));

    // Si 401/503, le token est invalide ou manquant
    if (response.status === 401 || response.status === 503) {
      clearApiToken();
    }

    // Extraire un message d'erreur lisible
    let errorMessage: string;
    if (typeof error.detail === 'string') {
      errorMessage = error.detail;
    } else if (Array.isArray(error.detail)) {
      // FastAPI validation errors (liste d'erreurs)
      errorMessage = error.detail.map((e: any) => e.msg || e.message || JSON.stringify(e)).join(', ');
    } else if (error.detail?.message) {
      // Erreur avec message + errors (ex: génération XML échouée)
      errorMessage = error.detail.message;
      if (Array.isArray(error.detail.errors) && error.detail.errors.length > 0) {
        errorMessage += ': ' + error.detail.errors.join(', ');
      }
    } else if (error.message) {
      errorMessage = error.message;
    } else {
      errorMessage = `Erreur HTTP ${response.status}`;
    }

    throw new ApiError(errorMessage, response.status);
  }

  return response.json();
}

// Health
export async function getHealth(): Promise<HealthResponse> {
  return fetchApi<HealthResponse>('/health');
}

// XML Generation
export async function getAvailableDays(): Promise<AvailableDay[]> {
  const response = await fetchApi<{ days: AvailableDay[] }>('/xml/available-days');
  return response.days;
}

export async function getAvailableCameras(): Promise<AvailableCamera[]> {
  const response = await fetchApi<{ cameras: AvailableCamera[] }>('/xml/available-cameras');
  return response.cameras;
}

export async function generateXMLFromDays(
  days: string[],
  projectName: string,
  options?: Partial<XMLGenerationOptions>
): Promise<XMLGenerationResult> {
  // Mapper les options frontend vers le format API
  const apiOptions: Record<string, unknown> = {};
  if (options?.include_markers !== undefined) {
    apiOptions.include_notes = options.include_markers;
  }
  if (options?.group_by) {
    apiOptions.bin_structure = options.group_by === 'day' ? 'by_day' : options.group_by === 'camera' ? 'by_camera' : 'flat';
  }
  // v3.1.0: Nouvelles options dashboard
  if (options?.marker_duration_minutes !== undefined) {
    apiOptions.marker_duration_minutes = options.marker_duration_minutes;
  }
  if (options?.color_clips_by_timecode !== undefined) {
    apiOptions.color_clips_by_timecode = options.color_clips_by_timecode;
  }
  if (options?.color_markers_gradient !== undefined) {
    apiOptions.color_markers_gradient = options.color_markers_gradient;
  }
  if (options?.filter_operators !== undefined && options.filter_operators.length > 0) {
    apiOptions.filter_operators = options.filter_operators;
  }
  // v3.2.0: Résolution et FPS séquence
  if (options?.sequence_width !== undefined) {
    apiOptions.sequence_width = options.sequence_width;
  }
  if (options?.sequence_height !== undefined) {
    apiOptions.sequence_height = options.sequence_height;
  }
  if (options?.sequence_timebase !== undefined) {
    apiOptions.sequence_timebase = options.sequence_timebase;
  }
  // v3.2.2: Timeline compacte
  if (options?.compact_timeline !== undefined) {
    apiOptions.compact_timeline = options.compact_timeline;
  }

  return fetchApi<XMLGenerationResult>('/xml/generate-from-days', {
    method: 'POST',
    body: JSON.stringify({
      days,
      project_name: projectName,
      ...apiOptions,
    }),
  });
}

export async function generateXMLFromCameras(
  cameras: string[],
  projectName: string,
  options?: Partial<XMLGenerationOptions>
): Promise<XMLGenerationResult> {
  return fetchApi<XMLGenerationResult>('/xml/generate-from-cameras', {
    method: 'POST',
    body: JSON.stringify({
      cameras,
      project_name: projectName,
      ...options,
    }),
  });
}

export async function quickExportXML(
  folderPath: string,
  projectName?: string
): Promise<XMLGenerationResult> {
  return fetchApi<XMLGenerationResult>('/xml/quick-export', {
    method: 'POST',
    body: JSON.stringify({
      folder_path: folderPath,
      project_name: projectName,
    }),
  });
}

// JSX Generation
export async function getColorProfiles(): Promise<ColorProfile[]> {
  const response = await fetchApi<{ profiles: ColorProfile[] }>('/jsx/color-profiles');
  return response.profiles;
}

export async function generateMasterJSX(
  projectName: string,
  day?: string
): Promise<JSXGenerationResult> {
  return fetchApi<JSXGenerationResult>('/jsx/generate-master', {
    method: 'POST',
    body: JSON.stringify({
      project_name: projectName,
      day,
    }),
  });
}

// Markers
export async function getMarkersSummary(
  day?: string,
  camera?: string
): Promise<MarkersSummary> {
  const params = new URLSearchParams();
  if (day) params.set('day', day);
  if (camera) params.set('camera', camera);
  const query = params.toString();
  return fetchApi<MarkersSummary>(`/markers/summary${query ? `?${query}` : ''}`);
}

export async function getMarkersPreview(
  day?: string,
  camera?: string,
  limit?: number
): Promise<{ markers: Marker[]; total: number }> {
  const params = new URLSearchParams();
  if (day) params.set('day', day);
  if (camera) params.set('camera', camera);
  if (limit) params.set('limit', String(limit));
  const query = params.toString();
  return fetchApi<{ markers: Marker[]; total: number }>(`/markers/preview${query ? `?${query}` : ''}`);
}

// Downloads
export async function getDownloadableFiles(): Promise<DownloadableFile[]> {
  const response = await fetchApi<{ files: DownloadableFile[] }>('/files/list');
  return response.files;
}

/**
 * Retourne l'URL de téléchargement avec le token en paramètre.
 * Note: Pour les téléchargements directs via liens, on doit passer
 * le token en query param car les headers ne sont pas supportés.
 */
export function getDownloadUrl(filename: string, type: 'xml' | 'jsx'): string {
  const token = getApiToken();
  const baseUrl = `${API_BASE}/${type}/download/${encodeURIComponent(filename)}`;
  return token ? `${baseUrl}?token=${encodeURIComponent(token)}` : baseUrl;
}

// v1.1.0: Stats système Unraid
export interface SystemStats {
  status: string;
  cpu_percent: number;
  gpu_percent: number;
  temp_cpu: number | null;
  temp_mb: number | null;
  temp_nvme: number | null;
  net_rx_speed: number;
  net_tx_speed: number;
  disk_used_bytes: number;
  disk_total_bytes: number;
  timestamp?: string;
  error?: string;
}

export async function getSystemStats(): Promise<SystemStats | null> {
  try {
    return await fetchApi<SystemStats>('/system/stats');
  } catch {
    return null;
  }
}

export { ApiError };
export type { HealthResponse } from '../types/api';
