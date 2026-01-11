/**
 * Hook React pour la gestion de l'authentification O-GMIT
 * Gère l'état auth, la revalidation automatique, et les callbacks
 *
 * v13.0 - Module shared/auth
 */

import { useState, useEffect, useCallback } from 'react';
import {
  isAuthenticated as checkAuth,
  getToken,
  getUserName,
  getUserRole,
  setUserRole,
  clearToken,
  validateToken,
} from './auth';
import type { AuthState, UseAuthCallbacks } from './types';

interface UseAuthOptions extends UseAuthCallbacks {
  /** Revalider automatiquement si nom/rôle manquants */
  autoRevalidate?: boolean;
}

interface UseAuthReturn extends AuthState {
  /** Callback pour le login réussi */
  handleLogin: (name: string, role: string) => void;
  /** Callback pour le logout */
  handleLogout: (message?: string) => void;
  /** Message de déconnexion à afficher */
  logoutMessage: string | null;
  /** Force une revalidation du token */
  revalidate: () => Promise<void>;
}

/**
 * Hook de gestion de l'authentification
 *
 * @example
 * ```tsx
 * function App() {
 *   const { isAuthenticated, userName, userRole, handleLogin, handleLogout, logoutMessage, isLoading } = useAuth({
 *     autoRevalidate: true,
 *   });
 *
 *   if (isLoading) return <LoadingScreen />;
 *   if (!isAuthenticated) return <LoginForm onLoginSuccess={handleLogin} sessionExpiredMessage={logoutMessage} />;
 *   return <Dashboard userName={userName} userRole={userRole} onLogout={handleLogout} />;
 * }
 * ```
 */
export function useAuth(options: UseAuthOptions = {}): UseAuthReturn {
  const { autoRevalidate = true, onLogin, onLogout, onAuthError } = options;

  // État initial basé sur les cookies existants
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [userName, setUserName] = useState<string | null>(null);
  const [userRole, setUserRoleState] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [logoutMessage, setLogoutMessage] = useState<string | null>(null);

  /**
   * Revalide le token pour récupérer nom/rôle depuis l'API
   */
  const revalidate = useCallback(async () => {
    const token = getToken();
    if (!token) return;

    try {
      const result = await validateToken(token);
      if (result.valid && result.name) {
        setUserName(result.name);
        if (result.role) {
          setUserRole(result.role);
          setUserRoleState(result.role);
        }
      } else if (!result.valid) {
        // Token invalide → déconnecter
        clearToken();
        setIsAuthenticated(false);
        setUserName(null);
        setUserRoleState(null);
        setLogoutMessage(result.message || 'Session expirée');
        onAuthError?.(result.message || 'Session expirée');
      }
    } catch (err) {
      console.error('[Auth] Revalidation error:', err);
    }
  }, [onAuthError]);

  /**
   * Initialisation : vérifier auth existante et revalider si nécessaire
   */
  useEffect(() => {
    const initAuth = async () => {
      const hasAuth = checkAuth();

      if (hasAuth) {
        setIsAuthenticated(true);

        // Récupérer nom/rôle depuis cookies
        const savedName = getUserName();
        const savedRole = getUserRole();

        if (savedName) setUserName(savedName);
        if (savedRole) setUserRoleState(savedRole);

        // Revalider si nom ou rôle manquant (accès via IP)
        if (autoRevalidate && (!savedName || !savedRole)) {
          await revalidate();
        }
      }

      setIsLoading(false);
    };

    initAuth();
  }, [autoRevalidate, revalidate]);

  /**
   * Handler de login
   */
  const handleLogin = useCallback((name: string, role: string) => {
    setIsAuthenticated(true);
    setUserName(name);
    setUserRoleState(role);
    setUserRole(role); // Persister en cookie
    setLogoutMessage(null);
    onLogin?.(name, role);
  }, [onLogin]);

  /**
   * Handler de logout
   */
  const handleLogout = useCallback((message?: string) => {
    clearToken();
    setIsAuthenticated(false);
    setUserName(null);
    setUserRoleState(null);
    setLogoutMessage(message || null);
    onLogout?.();
  }, [onLogout]);

  return {
    isAuthenticated,
    userName,
    userRole,
    isLoading,
    handleLogin,
    handleLogout,
    logoutMessage,
    revalidate,
  };
}

export default useAuth;
