/**
 * Service API pour B4 Edit
 * Gestion centralisée des appels API avec authentification SSO (cookies partagés).
 * Pattern identique à B2 Prep et B3 Notes pour cohérence inter-briques.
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

const API_BASE = '/api';

// SSO: Clés de cookies partagées (cross-briques O-GMIT)
const COOKIE_TOKEN_KEY = 'ogmit_token';
const COOKIE_USER_KEY = 'ogmit_user';
// Fallback localStorage (migration depuis ancienne version)
const LEGACY_TOKEN_KEY = 'ogmit_b4_api_token';

// Durée des cookies SSO (7 jours)
const COOKIE_EXPIRY_DAYS = 7;

class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
    this.name = 'ApiError';
  }
}

// =============================================================================
// HELPERS COOKIES SSO (identique à B2 Prep)
// =============================================================================

/**
 * Récupère le domaine racine pour partage de cookies entre sous-domaines.
 * Ex: dashboard-edit.example.com → .example.com
 * Pour IP (192.168.1.200), retourne '' → cookies partagés sur même hôte
 */
function getRootDomain(): string {
  const parts = window.location.hostname.split('.');
  // Ignorer les adresses IP (ex: 192.168.1.200)
  if (parts.length >= 2 && !parts.every(p => /^\d+$/.test(p))) {
    return '.' + parts.slice(-2).join('.');
  }
  return ''; // IP ou localhost → cookies host-only (partagés entre ports)
}

// SSO: Domaine calculé une seule fois au chargement (comme B2)
const SSO_DOMAIN = getRootDomain();

function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
  return match ? decodeURIComponent(match[2]) : null;
}

function setCookie(name: string, value: string, days: number = COOKIE_EXPIRY_DAYS): void {
  const expires = new Date(Date.now() + days * 24 * 60 * 60 * 1000).toUTCString();
  const domain = SSO_DOMAIN ? `; domain=${SSO_DOMAIN}` : '';
  document.cookie = `${name}=${encodeURIComponent(value)}; expires=${expires}; path=/${domain}; SameSite=Lax`;
}

function deleteCookie(name: string): void {
  const domain = SSO_DOMAIN ? `; domain=${SSO_DOMAIN}` : '';
  document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/${domain}`;
}

// =============================================================================
// GESTION TOKEN SSO
// =============================================================================

/**
 * Récupère le token depuis cookie SSO (prioritaire) ou localStorage (fallback).
 */
export function getToken(): string | null {
  // 1. Cookie SSO (prioritaire)
  const cookieToken = getCookie(COOKIE_TOKEN_KEY);
  if (cookieToken) return cookieToken;

  // 2. Fallback localStorage (migration)
  const legacyToken = localStorage.getItem(LEGACY_TOKEN_KEY);
  if (legacyToken) {
    // Migrer vers cookie SSO
    setCookie(COOKIE_TOKEN_KEY, legacyToken);
    localStorage.removeItem(LEGACY_TOKEN_KEY);
    return legacyToken;
  }

  return null;
}

/**
 * Stocke le token en cookie SSO.
 */
export function setToken(token: string): void {
  setCookie(COOKIE_TOKEN_KEY, token);
  // Nettoyer l'ancien localStorage si présent
  localStorage.removeItem(LEGACY_TOKEN_KEY);
}

/**
 * Supprime le token et le nom utilisateur.
 */
export function clearToken(): void {
  deleteCookie(COOKIE_TOKEN_KEY);
  deleteCookie(COOKIE_USER_KEY);
  localStorage.removeItem(LEGACY_TOKEN_KEY);
}

/**
 * Vérifie si un token est présent.
 */
export function isAuthenticated(): boolean {
  return !!getToken();
}

/**
 * Stocke le nom utilisateur en cookie SSO.
 */
export function setUserName(name: string): void {
  setCookie(COOKIE_USER_KEY, name);
}

/**
 * Récupère le nom utilisateur depuis cookie SSO.
 */
export function getUserName(): string | null {
  return getCookie(COOKIE_USER_KEY);
}

// Alias pour compatibilité
export const getApiToken = getToken;
export const setApiToken = setToken;
export const clearApiToken = clearToken;

// =============================================================================
// AUTHENTIFICATION
// =============================================================================

export interface AuthResponse {
  valid: boolean;
  name?: string;
  role?: string;
  message?: string;
}

/**
 * Valide un token via l'API.
 */
export async function validateToken(token: string): Promise<AuthResponse> {
  try {
    const response = await fetch(`${API_BASE}/auth/validate`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        'X-API-Token': token,
      },
    });

    if (response.ok) {
      const data = await response.json();
      return {
        valid: true,
        name: data.name || 'Utilisateur',
        role: data.role || 'team',
      };
    }

    if (response.status === 401) {
      return { valid: false, message: 'Token invalide ou expiré' };
    }
    if (response.status === 503) {
      return { valid: false, message: 'Service non configuré' };
    }

    return { valid: false, message: `Erreur ${response.status}` };
  } catch (error) {
    return { valid: false, message: 'Impossible de contacter le serveur' };
  }
}

/**
 * Connecte l'utilisateur avec un token.
 */
export async function login(token: string): Promise<AuthResponse> {
  const result = await validateToken(token);
  if (result.valid) {
    setToken(token);
    if (result.name) {
      setUserName(result.name);
    }
  }
  return result;
}

/**
 * Déconnecte l'utilisateur.
 */
export function logout(): void {
  clearToken();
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

export { ApiError };
export type { HealthResponse } from '../types/api';
