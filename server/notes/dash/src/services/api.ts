// Service API pour O-GMIT Notes Dashboard (Brique 3)
// v13.0: Utilise le module d'authentification partagé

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
