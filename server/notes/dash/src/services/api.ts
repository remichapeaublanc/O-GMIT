// Service API pour O-GMIT Notes Dashboard (Brique 3)
// Gestion de l'authentification par token
// v1.1.0: SSO via cookies (partagé entre toutes les briques)

// =============================================================================
// CONFIGURATION
// =============================================================================

const API_BASE = '/api';

// SSO: Clés de cookie partagées entre toutes les briques O-GMIT
const COOKIE_TOKEN_KEY = 'ogmit_token';
const COOKIE_USER_KEY = 'ogmit_user';

// Fallback localStorage (migration)
const LEGACY_TOKEN_KEY = 'ogmit_notes_token';

// =============================================================================
// COOKIE HELPERS (SSO avec domain partagé)
// =============================================================================

// SSO: Extraire le domaine racine pour partager les cookies entre sous-domaines
function getRootDomain(): string {
  const parts = window.location.hostname.split('.');
  // Ex: dashboard-notes.example.com -> .example.com
  if (parts.length >= 2) {
    return '.' + parts.slice(-2).join('.');
  }
  return ''; // IP ou localhost
}
const SSO_DOMAIN = getRootDomain();
console.log('[SSO/B3] Root domain:', SSO_DOMAIN || '(none - IP/localhost)');

function setCookie(name: string, value: string, days = 7): void {
  const expires = new Date(Date.now() + days * 864e5).toUTCString();
  const domain = SSO_DOMAIN ? `; domain=${SSO_DOMAIN}` : '';
  document.cookie = `${name}=${encodeURIComponent(value)}; expires=${expires}; path=/${domain}; SameSite=Lax`;
}

function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
  return match ? decodeURIComponent(match[2]) : null;
}

function deleteCookie(name: string): void {
  const domain = SSO_DOMAIN ? `; domain=${SSO_DOMAIN}` : '';
  document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/${domain}`;
}

// =============================================================================
// TOKEN MANAGEMENT (SSO via cookies)
// =============================================================================

export const getToken = (): string | null => {
  // Priorité: cookie SSO, puis fallback localStorage (migration)
  const cookieToken = getCookie(COOKIE_TOKEN_KEY);
  if (cookieToken) return cookieToken;

  // Migration: si token dans localStorage, le migrer vers cookie
  const legacyToken = localStorage.getItem(LEGACY_TOKEN_KEY);
  if (legacyToken) {
    setCookie(COOKIE_TOKEN_KEY, legacyToken);
    localStorage.removeItem(LEGACY_TOKEN_KEY);
    return legacyToken;
  }

  return null;
};

export const setToken = (token: string): void => {
  setCookie(COOKIE_TOKEN_KEY, token);
  // Nettoyer l'ancien localStorage si présent
  localStorage.removeItem(LEGACY_TOKEN_KEY);
};

export const clearToken = (): void => {
  deleteCookie(COOKIE_TOKEN_KEY);
  deleteCookie(COOKIE_USER_KEY);
  // Nettoyer aussi localStorage (migration)
  localStorage.removeItem(LEGACY_TOKEN_KEY);
};

export const isAuthenticated = (): boolean => !!getToken();

// SSO: Stocker/récupérer le nom utilisateur dans un cookie partagé
export const setUserName = (name: string): void => setCookie(COOKIE_USER_KEY, name);
export const getUserName = (): string | null => getCookie(COOKIE_USER_KEY);

// =============================================================================
// AUTH
// =============================================================================

export interface AuthResponse {
  valid: boolean;
  name?: string;
  role?: string;
  message?: string;
}

export const validateToken = async (token: string): Promise<AuthResponse> => {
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
        role: data.role || 'team'
      };
    } else if (response.status === 401 || response.status === 403) {
      return { valid: false, message: 'Token invalide ou expiré' };
    } else if (response.status === 503) {
      return { valid: false, message: 'Service non configuré (tokens.yaml manquant)' };
    }

    return { valid: false, message: `Erreur serveur (${response.status})` };
  } catch {
    return { valid: false, message: 'Erreur de connexion au serveur' };
  }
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
