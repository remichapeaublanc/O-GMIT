/**
 * Types partagés pour l'authentification O-GMIT
 * Module shared/auth - v13.0
 */

// Réponse de validation de token
export interface AuthResponse {
  valid: boolean;
  name?: string;
  role?: string;
  message?: string;
}

// Configuration du LoginForm
export interface LoginFormConfig {
  title: string;
  subtitle: string;
  icon: string;  // Emoji ou nom d'icône
  version: string;
  placeholder?: string;
  showRememberMe?: boolean;
}

// État d'authentification
export interface AuthState {
  isAuthenticated: boolean;
  userName: string | null;
  userRole: string | null;
  isLoading: boolean;
}

// Callbacks pour le hook useAuth
export interface UseAuthCallbacks {
  onLogin?: (name: string, role: string) => void;
  onLogout?: () => void;
  onAuthError?: (error: string) => void;
}
