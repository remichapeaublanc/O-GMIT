/**
 * Formulaire d'authentification B4 Edit
 * Pattern identique à B2 Prep et B3 Notes pour cohérence.
 */

import { useState } from 'react';
import { Film, Key, Loader2 } from 'lucide-react';
import { login, type AuthResponse } from '../services/api';

interface LoginFormProps {
  onLoginSuccess: (userName: string) => void;
}

export default function LoginForm({ onLoginSuccess }: LoginFormProps) {
  const [token, setToken] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!token.trim()) {
      setError('Veuillez entrer un token');
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const result: AuthResponse = await login(token.trim());

      if (result.valid) {
        onLoginSuccess(result.name || 'Utilisateur');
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
        {/* Header */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center p-4 bg-ogmit-accent/20 rounded-2xl mb-4">
            <Film className="w-12 h-12 text-ogmit-accent" />
          </div>
          <h1 className="text-3xl font-bold text-ogmit-text mb-2">B4 Edit Dashboard</h1>
          <p className="text-ogmit-text-muted">Assistant Monteur</p>
        </div>

        {/* Form */}
        <form
          onSubmit={handleSubmit}
          className="bg-ogmit-card border border-ogmit-border rounded-xl p-6 shadow-xl"
        >
          <div className="mb-6">
            <label
              htmlFor="token"
              className="block text-sm font-medium text-ogmit-text mb-2"
            >
              Token d'authentification
            </label>
            <div className="relative">
              <Key className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-ogmit-text-muted" />
              <input
                id="token"
                type="password"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Entrez votre token..."
                disabled={isLoading}
                className="w-full pl-10 pr-4 py-3 bg-ogmit-bg border border-ogmit-border rounded-lg
                         text-ogmit-text placeholder-ogmit-text-muted
                         focus:outline-none focus:border-ogmit-accent focus:ring-1 focus:ring-ogmit-accent
                         disabled:opacity-50 disabled:cursor-not-allowed
                         transition-colors"
                autoFocus
              />
            </div>
          </div>

          {/* Error message */}
          {error && (
            <div className="mb-4 p-3 bg-ogmit-error/10 border border-ogmit-error/30 rounded-lg">
              <p className="text-sm text-ogmit-error">{error}</p>
            </div>
          )}

          {/* Submit button */}
          <button
            type="submit"
            disabled={isLoading || !token.trim()}
            className="w-full py-3 bg-ogmit-accent hover:bg-ogmit-accent-hover
                     text-white font-medium rounded-lg
                     disabled:opacity-50 disabled:cursor-not-allowed
                     transition-colors flex items-center justify-center gap-2"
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

          {/* Info */}
          <p className="mt-4 text-xs text-ogmit-text-muted text-center">
            Utilisez le token fourni par l'administrateur O-GMIT
          </p>
        </form>

        {/* Footer */}
        <p className="mt-6 text-center text-xs text-ogmit-text-muted">
          O-GMIT v12.5.0 - B4 Edit Dashboard v0.2.0
        </p>
      </div>
    </div>
  );
}
