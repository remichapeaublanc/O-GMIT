/**
 * Module d'authentification partagé O-GMIT
 * Code canonique utilisé par toutes les briques (B0, B1, B2, B3, B4)
 *
 * v13.0 - SSO via cookies partagés entre sous-domaines
 */

import type { AuthResponse } from './types';

// =============================================================================
// CONFIGURATION SSO
// =============================================================================

// Clés de cookies partagées entre toutes les briques O-GMIT
const COOKIE_TOKEN_KEY = 'ogmit_token';
const COOKIE_USER_KEY = 'ogmit_user';
const COOKIE_ROLE_KEY = 'ogmit_role';
const COOKIE_REMEMBER_KEY = 'ogmit_remember';

// Durée des cookies SSO
const COOKIE_EXPIRY_DAYS = 7;
const COOKIE_REMEMBER_DAYS = 30;

// =============================================================================
// HELPERS COOKIES SSO
// =============================================================================

/**
 * Calcule le domaine racine pour partage de cookies entre sous-domaines.
 * Ex: dashboard-backup.example.com → .example.com
 * Pour IP (ex: 192.168.1.100), retourne '' → cookies partagés sur même hôte
 */
function getRootDomain(): string {
  const hostname = window.location.hostname;
  const parts = hostname.split('.');

  // Ignorer les adresses IP (tous les segments sont des nombres)
  if (parts.every(p => /^\d+$/.test(p))) {
    return ''; // IP → cookies host-only
  }

  // localhost ou domaine simple
  if (parts.length < 2) {
    return '';
  }

  // Domaine avec sous-domaines → extraire racine
  return '.' + parts.slice(-2).join('.');
}

// Domaine SSO calculé une seule fois au chargement
const SSO_DOMAIN = getRootDomain();

/**
 * Définit un cookie avec options SSO
 */
function setCookie(name: string, value: string, days?: number): void {
  let expires = '';
  if (days !== undefined && days > 0) {
    expires = `; expires=${new Date(Date.now() + days * 864e5).toUTCString()}`;
  }
  const domain = SSO_DOMAIN ? `; domain=${SSO_DOMAIN}` : '';
  document.cookie = `${name}=${encodeURIComponent(value)}${expires}; path=/${domain}; SameSite=Lax`;
}

/**
 * Récupère la valeur d'un cookie
 */
function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
  return match ? decodeURIComponent(match[2]) : null;
}

/**
 * Supprime un cookie
 */
function deleteCookie(name: string): void {
  const domain = SSO_DOMAIN ? `; domain=${SSO_DOMAIN}` : '';
  document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/${domain}`;
}

// =============================================================================
// GESTION "SE SOUVENIR DE MOI"
// =============================================================================

/**
 * Vérifie si "Se souvenir de moi" est activé
 */
export function isRememberMeEnabled(): boolean {
  return getCookie(COOKIE_REMEMBER_KEY) === 'true';
}

/**
 * Active/désactive "Se souvenir de moi"
 */
export function setRememberMe(enabled: boolean): void {
  if (enabled) {
    setCookie(COOKIE_REMEMBER_KEY, 'true', COOKIE_REMEMBER_DAYS);
    // Mettre à jour le token pour être persistant
    const token = getCookie(COOKIE_TOKEN_KEY);
    if (token) {
      setCookie(COOKIE_TOKEN_KEY, token, COOKIE_EXPIRY_DAYS);
    }
  } else {
    setCookie(COOKIE_REMEMBER_KEY, 'false');
    // Token devient cookie de session
    const token = getCookie(COOKIE_TOKEN_KEY);
    if (token) {
      setCookie(COOKIE_TOKEN_KEY, token); // Sans expiration = session
    }
  }
}

// =============================================================================
// GESTION TOKEN
// =============================================================================

/**
 * Récupère le token depuis le cookie SSO
 */
export function getToken(): string | null {
  return getCookie(COOKIE_TOKEN_KEY);
}

/**
 * Stocke le token en cookie SSO
 */
export function setToken(token: string, rememberMe?: boolean): void {
  if (rememberMe !== undefined) {
    setRememberMe(rememberMe);
  }
  const days = isRememberMeEnabled() ? COOKIE_EXPIRY_DAYS : undefined;
  setCookie(COOKIE_TOKEN_KEY, token, days);
}

/**
 * Supprime le token et toutes les infos utilisateur
 */
export function clearToken(): void {
  deleteCookie(COOKIE_TOKEN_KEY);
  deleteCookie(COOKIE_USER_KEY);
  deleteCookie(COOKIE_ROLE_KEY);
  deleteCookie(COOKIE_REMEMBER_KEY);
}

/**
 * Vérifie si un token est présent
 */
export function isAuthenticated(): boolean {
  return !!getToken();
}

// Alias pour compatibilité avec ancien code
export const getApiToken = getToken;
export const setApiToken = setToken;
export const clearApiToken = clearToken;
export const hasToken = isAuthenticated;

// =============================================================================
// GESTION NOM UTILISATEUR
// =============================================================================

/**
 * Stocke le nom utilisateur en cookie SSO
 */
export function setUserName(name: string): void {
  const days = isRememberMeEnabled() ? COOKIE_REMEMBER_DAYS : COOKIE_EXPIRY_DAYS;
  setCookie(COOKIE_USER_KEY, name, days);
}

/**
 * Récupère le nom utilisateur depuis cookie SSO
 */
export function getUserName(): string | null {
  return getCookie(COOKIE_USER_KEY);
}

// =============================================================================
// GESTION RÔLE UTILISATEUR
// =============================================================================

/**
 * Stocke le rôle utilisateur en cookie SSO
 */
export function setUserRole(role: string): void {
  const days = isRememberMeEnabled() ? COOKIE_REMEMBER_DAYS : COOKIE_EXPIRY_DAYS;
  setCookie(COOKIE_ROLE_KEY, role, days);
}

/**
 * Récupère le rôle utilisateur depuis cookie SSO
 */
export function getUserRole(): string | null {
  return getCookie(COOKIE_ROLE_KEY);
}

// =============================================================================
// AUTHENTIFICATION API
// =============================================================================

/**
 * Valide un token via l'API /api/auth/validate
 * Retourne les infos utilisateur (name, role) si valide
 */
export async function validateToken(token: string): Promise<AuthResponse> {
  try {
    const response = await fetch('/api/auth/validate', {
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

    if (response.status === 401 || response.status === 403) {
      return { valid: false, message: 'Token invalide ou expiré' };
    }

    if (response.status === 503) {
      return { valid: false, message: 'Service non configuré (tokens.yaml manquant)' };
    }

    return { valid: false, message: `Erreur serveur (${response.status})` };
  } catch (error) {
    return { valid: false, message: 'Impossible de contacter le serveur' };
  }
}

/**
 * Connecte l'utilisateur avec un token
 * Stocke token + nom + rôle si valide
 */
export async function login(token: string, rememberMe?: boolean): Promise<AuthResponse> {
  const result = await validateToken(token);

  if (result.valid) {
    setToken(token, rememberMe);
    if (result.name) {
      setUserName(result.name);
    }
    if (result.role) {
      setUserRole(result.role);
    }
  }

  return result;
}

/**
 * Déconnecte l'utilisateur
 */
export function logout(): void {
  clearToken();
}

/**
 * Revalide le token existant pour récupérer nom/rôle
 * Utilisé pour l'accès via IP quand les cookies ne sont pas partagés
 */
export async function revalidateAuth(): Promise<AuthResponse | null> {
  const token = getToken();
  if (!token) {
    return null;
  }

  const result = await validateToken(token);

  if (result.valid) {
    if (result.name) {
      setUserName(result.name);
    }
    if (result.role) {
      setUserRole(result.role);
    }
  }

  return result;
}
