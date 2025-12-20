// Formulaire de connexion - v11.1.3: ajout message session expirée et navigation privée
// SEC D-02/CRIT-01: ajout option "Se souvenir de moi"
import { useState } from 'react';
import { verifyToken, setApiToken, isRememberMeEnabled } from '../services/api';
import { Lock, Loader2, AlertTriangle } from 'lucide-react';

interface LoginFormProps {
  onLogin: (name: string, role: string) => void;
  // v11.1.3: Message optionnel affiché quand la session a expiré
  sessionExpiredMessage?: string | null;
}

export function LoginForm({ onLogin, sessionExpiredMessage }: LoginFormProps) {
  const [token, setToken] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // SEC D-02/CRIT-01: État pour "Se souvenir de moi" (initialisé selon préférence existante)
  const [rememberMe, setRememberMe] = useState(isRememberMeEnabled());

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token.trim()) {
      setError('Veuillez entrer un token');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const result = await verifyToken(token.trim());
      if (result.valid) {
        // SEC D-02/CRIT-01: Passer la préférence "Se souvenir"
        setApiToken(token.trim(), rememberMe);
        onLogin(result.name, result.role);
      } else {
        setError('Token invalide');
      }
    } catch (err) {
      setError('Erreur de connexion au serveur');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-ogmit-bg flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-20 h-20 bg-ogmit-card rounded-2xl mb-4">
            <span className="text-4xl">📦</span>
          </div>
          <h1 className="text-2xl font-bold text-ogmit-text">O-GMIT Dashboard</h1>
          <p className="text-ogmit-text-muted mt-1">Version React (Prototype)</p>
        </div>

        {/* v11.1.3: Message de session expirée */}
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
                placeholder="beta_xxx_xxxxxxxx"
                className="w-full pl-10 pr-4 py-3 bg-ogmit-bg border border-ogmit-border rounded-lg
                         text-ogmit-text placeholder-ogmit-text-muted
                         focus:outline-none focus:ring-2 focus:ring-ogmit-accent focus:border-transparent
                         transition-all"
                disabled={loading}
              />
            </div>
          </div>

          {error && (
            <div className="mb-4 p-3 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm">
              {error}
            </div>
          )}

          {/* SEC D-02/CRIT-01: Option "Se souvenir de moi" */}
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

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3 bg-ogmit-accent hover:bg-ogmit-accent-hover disabled:opacity-50
                     text-white font-medium rounded-lg transition-colors
                     flex items-center justify-center gap-2"
          >
            {loading ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" />
                Connexion...
              </>
            ) : (
              'Se connecter'
            )}
          </button>
        </form>

        {/* Aide */}
        <p className="text-center text-xs text-ogmit-text-muted mt-6">
          Contactez l'administrateur pour obtenir un token d'accès
        </p>

        {/* v11.1.3: Note sur la navigation privée */}
        <p className="text-center text-xs text-ogmit-text-muted mt-2 opacity-60">
          ⚠️ Navigation privée : votre session ne sera pas conservée à la fermeture du navigateur
        </p>
      </div>
    </div>
  );
}
