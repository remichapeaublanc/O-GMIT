/**
 * Formulaire de connexion partagé O-GMIT
 * Composant React configurable utilisé par toutes les briques
 *
 * v13.0 - Module shared/auth
 */

import { useState } from 'react';
import { Lock, Loader2, AlertTriangle } from 'lucide-react';
import { login, isRememberMeEnabled } from './auth';
import type { LoginFormConfig, AuthResponse } from './types';

// Configuration par défaut
const DEFAULT_CONFIG: LoginFormConfig = {
  title: 'O-GMIT Dashboard',
  subtitle: 'Authentification',
  icon: '🔐',
  version: 'v13.0',
  placeholder: 'Entrez votre token...',
  showRememberMe: true,
};

interface LoginFormProps {
  /** Configuration du formulaire (titre, icône, etc.) */
  config?: Partial<LoginFormConfig>;
  /** Callback appelé après login réussi */
  onLoginSuccess: (userName: string, role: string) => void;
  /** Message affiché si session expirée */
  sessionExpiredMessage?: string | null;
}

export function LoginForm({
  config = {},
  onLoginSuccess,
  sessionExpiredMessage,
}: LoginFormProps) {
  const mergedConfig = { ...DEFAULT_CONFIG, ...config };

  const [token, setToken] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rememberMe, setRememberMe] = useState(isRememberMeEnabled());

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!token.trim()) {
      setError('Veuillez entrer un token');
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const result: AuthResponse = await login(
        token.trim(),
        mergedConfig.showRememberMe ? rememberMe : undefined
      );

      if (result.valid) {
        onLoginSuccess(result.name || 'Utilisateur', result.role || 'team');
      } else {
        setError(result.message || 'Token invalide');
      }
    } catch (err) {
      setError('Erreur de connexion au serveur');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-ogmit-bg flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        {/* Logo & Titre */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-20 h-20 bg-ogmit-card rounded-2xl mb-4">
            <span className="text-4xl">{mergedConfig.icon}</span>
          </div>
          <h1 className="text-2xl font-bold text-ogmit-text">{mergedConfig.title}</h1>
          <p className="text-ogmit-text-muted mt-1">{mergedConfig.subtitle}</p>
        </div>

        {/* Message session expirée */}
        {sessionExpiredMessage && (
          <div className="mb-4 p-4 bg-amber-500/10 border border-amber-500/30 rounded-xl text-amber-400 text-sm flex items-start gap-3">
            <AlertTriangle className="w-5 h-5 flex-shrink-0 mt-0.5" />
            <span>{sessionExpiredMessage}</span>
          </div>
        )}

        {/* Formulaire */}
        <form onSubmit={handleSubmit} className="bg-ogmit-card rounded-xl p-6 border border-ogmit-border">
          <div className="mb-4">
            <label htmlFor="token" className="block text-sm font-medium text-ogmit-text mb-2">
              Token d'accès
            </label>
            <div className="relative">
              <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-ogmit-text-muted" />
              <input
                id="token"
                type="password"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder={mergedConfig.placeholder}
                className="w-full pl-10 pr-4 py-3 bg-ogmit-bg border border-ogmit-border rounded-lg
                         text-ogmit-text placeholder-ogmit-text-muted
                         focus:outline-none focus:ring-2 focus:ring-ogmit-accent focus:border-transparent
                         transition-all"
                disabled={isLoading}
                autoFocus
              />
            </div>
          </div>

          {/* Erreur */}
          {error && (
            <div className="mb-4 p-3 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm">
              {error}
            </div>
          )}

          {/* Option "Se souvenir de moi" */}
          {mergedConfig.showRememberMe && (
            <label className="flex items-center gap-2 mb-4 cursor-pointer text-sm text-ogmit-text-muted hover:text-ogmit-text transition-colors">
              <input
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="w-4 h-4 rounded border-ogmit-border bg-ogmit-bg text-ogmit-accent
                         focus:ring-ogmit-accent focus:ring-offset-0"
              />
              Se souvenir de moi sur cet appareil
            </label>
          )}

          {/* Bouton submit */}
          <button
            type="submit"
            disabled={isLoading || !token.trim()}
            className="w-full py-3 bg-ogmit-accent hover:bg-ogmit-accent-hover disabled:opacity-50
                     text-white font-medium rounded-lg transition-colors
                     flex items-center justify-center gap-2"
          >
            {isLoading ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" />
                Connexion...
              </>
            ) : (
              'Se connecter'
            )}
          </button>
        </form>

        {/* Footer */}
        <p className="text-center text-xs text-ogmit-text-muted mt-6">
          {mergedConfig.version}
        </p>
        <p className="text-center text-xs text-ogmit-text-muted mt-2 opacity-60">
          Navigation privée : session non conservée à la fermeture
        </p>
      </div>
    </div>
  );
}

export default LoginForm;
