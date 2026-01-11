/**
 * Module d'authentification partagé O-GMIT
 * Barrel exports
 *
 * v13.0 - Utilisé par toutes les briques (B0, B1, B2, B3, B4)
 */

// Types
export type {
  AuthResponse,
  LoginFormConfig,
  AuthState,
  UseAuthCallbacks,
} from './types';

// Fonctions d'authentification
export {
  // Token management
  getToken,
  setToken,
  clearToken,
  isAuthenticated,
  // Aliases pour compatibilité
  getApiToken,
  setApiToken,
  clearApiToken,
  hasToken,
  // User info
  getUserName,
  setUserName,
  getUserRole,
  setUserRole,
  // Remember me
  isRememberMeEnabled,
  setRememberMe,
  // Auth API
  validateToken,
  login,
  logout,
  revalidateAuth,
} from './auth';

// Composants React
export { LoginForm } from './LoginForm';
export { useAuth } from './useAuth';
