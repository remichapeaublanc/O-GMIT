// Formulaire de connexion
import { useState } from 'react';
import { Film, Loader2, AlertCircle } from 'lucide-react';
import { login, AuthResponse } from '../services/api';

interface LoginFormProps {
  onLoginSuccess: (tokenName: string) => void;
}

export function LoginForm({ onLoginSuccess }: LoginFormProps) {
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
        onLoginSuccess(result.token_name || 'Utilisateur');
      } else {
        setError(result.message || 'Token invalide');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur de connexion');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-ogmit-bg flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="flex items-center justify-center gap-3 mb-4">
            <Film className="w-12 h-12 text-ogmit-accent" />
          </div>
          <h1 className="text-2xl font-bold text-ogmit-text">O-GMIT Prep</h1>
          <p className="text-ogmit-text-muted mt-1">Préparation des Rushes</p>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="bg-ogmit-card border border-ogmit-border rounded-lg p-6">
          <div className="mb-4">
            <label htmlFor="token" className="block text-sm font-medium text-ogmit-text mb-2">
              Token d'accès
            </label>
            <input
              id="token"
              type="password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Entrez votre token..."
              className="w-full px-4 py-3 bg-ogmit-bg border border-ogmit-border rounded-lg text-ogmit-text placeholder-ogmit-text-muted focus:outline-none focus:border-ogmit-accent transition-colors"
              autoFocus
            />
          </div>

          {error && (
            <div className="mb-4 p-3 bg-red-500/10 border border-red-500/30 rounded-lg flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
              <span className="text-sm text-red-400">{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={isLoading}
            className="w-full py-3 bg-ogmit-accent hover:bg-ogmit-accent-hover disabled:opacity-50 disabled:cursor-not-allowed text-white font-medium rounded-lg transition-colors flex items-center justify-center gap-2"
          >
            {isLoading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Connexion...
              </>
            ) : (
              'Se connecter'
            )}
          </button>
        </form>

        <p className="text-center text-xs text-ogmit-text-muted mt-6">
          O-GMIT Prep Dashboard v2.0 - Brique 2
        </p>
      </div>
    </div>
  );
}
