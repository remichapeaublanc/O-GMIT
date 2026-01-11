/**
 * Application principale B4 Edit Dashboard
 * Pattern d'authentification identique à B2 Prep et B3 Notes.
 */

import { useState, useEffect } from 'react';
import { Film, FileCode, Settings, Download, RefreshCw, CheckCircle, XCircle, Loader2 } from 'lucide-react';
import { getHealth, isAuthenticated, getUserName, logout, getUserRole, setUserRole, validateToken, getToken, getSystemStats, type HealthResponse, type SystemStats } from './services/api';
import LoginForm from './components/LoginForm';
import Header from './components/Header';
import XMLGenerator from './components/XMLGenerator';
import JSXGenerator from './components/JSXGenerator';
import MarkersSummary from './components/MarkersSummary';
import DownloadPanel from './components/DownloadPanel';

type Tab = 'xml' | 'jsx' | 'markers' | 'downloads';

function App() {
  // Auth state
  const [authenticated, setAuthenticated] = useState(isAuthenticated());
  const [userName, setUserNameState] = useState(getUserName() || '');
  const [userRole, setUserRoleState] = useState(getUserRole() || '');

  // v13.0: Revalidation auto-login si cookies manquants (accès IP)
  useEffect(() => {
    const revalidateAuth = async () => {
      if (!authenticated) return;

      const savedName = getUserName();
      const savedRole = getUserRole();

      if (!savedName || !savedRole) {
        const token = getToken();
        if (token) {
          try {
            const result = await validateToken(token);
            if (result.valid && result.name) {
              setUserNameState(result.name);
              if (result.role) {
                setUserRole(result.role);
                setUserRoleState(result.role);
              }
            }
          } catch (err) {
            console.error('[SSO/B4] Revalidation error:', err);
          }
        }
      }
    };

    revalidateAuth();
  }, [authenticated]);

  // Dashboard state
  const [activeTab, setActiveTab] = useState<Tab>('xml');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [systemStats, setSystemStats] = useState<SystemStats | null>(null);

  const fetchHealth = async () => {
    try {
      setIsLoading(true);
      const [data, stats] = await Promise.all([getHealth(), getSystemStats()]);
      setHealth(data);
      setSystemStats(stats);
      setHealthError(null);
    } catch (err) {
      setHealthError(err instanceof Error ? err.message : 'Connection failed');
      setHealth(null);
    } finally {
      setIsLoading(false);
    }
  };

  // Polling health every 30s when authenticated
  useEffect(() => {
    if (!authenticated) return;

    fetchHealth();
    const interval = setInterval(fetchHealth, 30000);
    return () => clearInterval(interval);
  }, [authenticated]);

  // Handle login success - v13.0: stocker nom ET rôle
  const handleLoginSuccess = (name: string, role?: string) => {
    setAuthenticated(true);
    setUserNameState(name);
    if (role) {
      setUserRole(role);
      setUserRoleState(role);
    }
  };

  // Handle logout
  const handleLogout = () => {
    logout();
    setAuthenticated(false);
    setUserNameState('');
    setUserRoleState('');
    setHealth(null);
  };

  const tabs: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: 'xml', label: 'Projet XML', icon: <Film className="w-4 h-4" /> },
    { id: 'jsx', label: 'Scripts JSX', icon: <FileCode className="w-4 h-4" /> },
    { id: 'markers', label: 'Marqueurs', icon: <Settings className="w-4 h-4" /> },
    { id: 'downloads', label: 'Fichiers', icon: <Download className="w-4 h-4" /> },
  ];

  // If not authenticated, show login form
  if (!authenticated) {
    return <LoginForm onLoginSuccess={handleLoginSuccess} />;
  }

  return (
    <div className="min-h-screen bg-ogmit-bg text-ogmit-text">
      <Header userName={userName} userRole={userRole} onLogout={handleLogout} systemStats={systemStats} />

      {/* Status Bar */}
      <div className="bg-ogmit-darker/50 border-b border-ogmit-border px-6 py-2">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-4">
            {isLoading ? (
              <span className="flex items-center gap-2 text-ogmit-text-muted">
                <Loader2 className="w-4 h-4 animate-spin" />
                Connexion...
              </span>
            ) : health ? (
              <>
                <span className="flex items-center gap-2 text-ogmit-success">
                  <CheckCircle className="w-4 h-4" />
                  API connectée
                </span>
                <span className="text-ogmit-border">|</span>
                <span className="text-ogmit-text-muted text-sm">
                  B1: <span className={health.databases.b1_files ? 'text-ogmit-success' : 'text-ogmit-error'}>
                    {health.databases.b1_files ? '✓' : '✗'}
                  </span>
                  {' / '}
                  B2: <span className={health.databases.b2_proxies ? 'text-ogmit-success' : 'text-ogmit-error'}>
                    {health.databases.b2_proxies ? '✓' : '✗'}
                  </span>
                  {' / '}
                  B3: <span className={health.databases.b3_notes ? 'text-ogmit-success' : 'text-ogmit-error'}>
                    {health.databases.b3_notes ? '✓' : '✗'}
                  </span>
                </span>
              </>
            ) : (
              <span className="flex items-center gap-2 text-ogmit-error">
                <XCircle className="w-4 h-4" />
                {healthError || 'Déconnecté'}
              </span>
            )}
          </div>
          <button
            onClick={fetchHealth}
            className="p-1 text-ogmit-text-muted hover:text-ogmit-text transition-colors"
            title="Rafraîchir"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="border-b border-ogmit-border">
        <div className="max-w-7xl mx-auto px-6">
          <nav className="flex gap-1">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-2 px-4 py-3 text-sm font-medium transition-colors border-b-2 ${
                  activeTab === tab.id
                    ? 'border-ogmit-accent text-ogmit-text'
                    : 'border-transparent text-ogmit-text-muted hover:text-ogmit-text hover:border-ogmit-border'
                }`}
              >
                {tab.icon}
                {tab.label}
              </button>
            ))}
          </nav>
        </div>
      </div>

      {/* Content */}
      <main className="max-w-7xl mx-auto px-6 py-8">
        {activeTab === 'xml' && <XMLGenerator />}
        {activeTab === 'jsx' && <JSXGenerator />}
        {activeTab === 'markers' && <MarkersSummary />}
        {activeTab === 'downloads' && <DownloadPanel />}
      </main>
    </div>
  );
}

export default App;
