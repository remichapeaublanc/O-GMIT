// Application principale O-GMIT Dashboard React
import { useState, useEffect, useMemo } from 'react';
import { useApi } from './hooks/useApi';
import { getApiToken, clearApiToken, getBlockedDevices, getUserName, getUserRole, setUserRole as saveUserRole, verifyToken } from './services/api';
import { isRunningStatus } from './types/api';
import type { Job, AvailableCard, BlockedDevice } from './types/api';
import { ToastProvider } from './contexts/ToastContext';
import { LoginForm } from './components/LoginForm';
import { Sidebar } from './components/Sidebar';
import { JobsList } from './components/JobsList';
import { CreateJobForm } from './components/CreateJobForm';
import { ResumeDialog } from './components/dialogs/ResumeDialog';
import { DuplicateDialog } from './components/dialogs/DuplicateDialog';
import { DeltaDialog } from './components/dialogs/DeltaDialog';
import { ArchiveDialog } from './components/dialogs/ArchiveDialog';
import { DeleteJobDialog } from './components/dialogs/DeleteJobDialog';
import { EditMetadataDialog } from './components/dialogs/EditMetadataDialog';
import { RefreshCw, LogOut, AlertCircle, Download, Circle, LayoutDashboard, Cpu, Monitor, Thermometer, ArrowDownToLine, ArrowUpFromLine } from 'lucide-react';

// Formater les bytes/s en format lisible (Ko/s, Mo/s, Go/s)
function formatSpeed(bytesPerSecond: number): string {
  if (bytesPerSecond < 1024) return `${bytesPerSecond}o/s`;
  if (bytesPerSecond < 1024 * 1024) return `${(bytesPerSecond / 1024).toFixed(0)}K/s`;
  if (bytesPerSecond < 1024 * 1024 * 1024) return `${(bytesPerSecond / (1024 * 1024)).toFixed(1)}M/s`;
  return `${(bytesPerSecond / (1024 * 1024 * 1024)).toFixed(2)}G/s`;
}

// Couleur réseau selon le débit: vert < 100 Mo/s, orange < 800 Mo/s, rouge >= 800 Mo/s
function getNetworkColor(bytesPerSecond: number): string {
  const MB = 1024 * 1024;
  if (bytesPerSecond < 100 * MB) return 'text-emerald-400';
  if (bytesPerSecond < 800 * MB) return 'text-orange-400';
  return 'text-red-400';
}

// Barre de charge horizontale avec pourcentage affiché dedans
function LoadBar({
  value,
  label,
  icon: Icon,
}: {
  value: number | null;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}) {
  if (value === null) return null;

  const getColor = (v: number) => {
    if (v < 50) return 'bg-emerald-500';
    if (v < 80) return 'bg-orange-500';
    return 'bg-red-500';
  };

  const getTextColor = (v: number) => {
    if (v < 50) return 'text-emerald-400';
    if (v < 80) return 'text-orange-400';
    return 'text-red-400';
  };

  return (
    <div
      className="flex items-center gap-1"
      title={`${label}: ${value.toFixed(0)}%`}
    >
      <Icon className={`w-3 h-3 ${getTextColor(value)}`} />
      <div className="relative w-12 h-4 bg-gray-700 rounded-sm overflow-hidden">
        <div
          className={`h-full transition-all duration-300 ${getColor(value)}`}
          style={{ width: `${Math.min(100, value)}%` }}
        />
        <span className="absolute inset-0 flex items-center justify-center text-[9px] font-bold text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.8)]">
          {value.toFixed(0)}%
        </span>
      </div>
    </div>
  );
}

// Type pour les params de création de job
interface CreateJobParams {
  agent_id: string;
  drive_mountpoint: string;
  project_name: string;
  cadreur: string;
  camera: string;
  shoot_date: string;
}

// Composant Dashboard (avec polling API)
function Dashboard({ userName, userRole, onLogout }: {
  userName: string | null;
  userRole: string | null;
  onLogout: (message?: string) => void;
}) {
  // Hook API - ne s'exécute que quand le Dashboard est monté (donc authentifié)
  const { jobs, agents, drives, heartbeats, pwaSessions, dashboardSessions, isLoading, error, systemStats, authError, sseConnected, refresh } = useApi();

  // v11.5.3: Liste des device IDs bloqués
  const [blockedDeviceIds, setBlockedDeviceIds] = useState<Set<string>>(new Set());

  // v11.5.3: Charger les devices bloqués
  const loadBlockedDevices = async () => {
    try {
      const response = await getBlockedDevices();
      // v12.8.0: Typage strict BlockedDevice au lieu de any
      const ids = new Set(response.blocked_devices.map((d: BlockedDevice) => d.device_id));
      setBlockedDeviceIds(ids);
    } catch (error) {
      console.error('Erreur chargement devices bloqués:', error);
    }
  };

  // v11.1.3: Si erreur d'authentification, rediriger vers login avec message
  useEffect(() => {
    if (authError) {
      onLogout('Session expirée. Veuillez vous reconnecter.');
    }
  }, [authError, onLogout]);

  // v11.5.3: Charger les devices bloqués au montage
  useEffect(() => {
    loadBlockedDevices();
  }, []);

  // v11.5.3: Callback pour recharger à la fois les jobs ET les devices bloqués
  const handleJobAction = async () => {
    await Promise.all([refresh(), loadBlockedDevices()]);
  };

  // État des dialogs
  const [resumeDialog, setResumeDialog] = useState<{ job: Job; params: CreateJobParams } | null>(null);
  const [duplicateDialog, setDuplicateDialog] = useState<{ card: AvailableCard; params: CreateJobParams } | null>(null);
  const [deltaDialog, setDeltaDialog] = useState<{ card: AvailableCard; params: CreateJobParams } | null>(null);
  const [archiveDialog, setArchiveDialog] = useState<{ job: Job; action: 'archive' | 'delete' } | null>(null);
  const [deleteJobDialog, setDeleteJobDialog] = useState<Job | null>(null);
  const [editMetadataJob, setEditMetadataJob] = useState<Job | null>(null);

  // Calculer les stats pour la sidebar
  const runningJobs = useMemo(
    () => jobs.filter((j) => isRunningStatus(j.status)),
    [jobs]
  );

  const totalSpeed = useMemo(() => {
    return runningJobs.reduce((acc, job) => {
      const speedStr = job.speed || '';
      // v12.4: CORRECTION D-09 - Regex avec unité obligatoire
      // Évite de parser des nombres parasites (ex: "Déconnecté (il y a 45s)" → 45)
      // v13.3.5: Accepte FR (Ko/Mo/Go) ET EN (KB/MB/GB) pour compatibilité PWA
      const match = speedStr.match(/(\d+(?:[.,]\d+)?)\s*(Ko|Mo|Go|KB|MB|GB)/i);
      if (match) {
        // Supporter virgule ou point comme séparateur décimal
        let speed = parseFloat(match[1].replace(',', '.'));
        const unit = match[2].toLowerCase();
        // Conversion vers Mo (base): go/gb=*1000, ko/kb=/1000, mo/mb=inchangé
        if (unit === 'go' || unit === 'gb') speed *= 1000;
        if (unit === 'ko' || unit === 'kb') speed /= 1000;
        return acc + speed;
      }
      return acc;
    }, 0);
  }, [runningJobs]);

  return (
    <div className="flex h-screen bg-ogmit-bg">
      {/* Sidebar - v13.2: isConnected et dashboardSessions déplacés dans le header */}
      <Sidebar
        agents={agents}
        systemStats={systemStats}
        runningJobsCount={runningJobs.length}
        totalSpeed={totalSpeed}
        heartbeats={heartbeats}
        pwaSessions={pwaSessions}
        onBlockedDevicesChange={loadBlockedDevices}
      />

      {/* Contenu principal */}
      <main className="flex-1 overflow-auto">
        {/* Header - v13.2: Indicateurs de connexion dans la top-bar */}
        <header className="sticky top-0 z-10 bg-ogmit-bg/95 backdrop-blur border-b border-ogmit-border">
          <div className="px-6 py-4 flex items-center justify-between">
            {/* Titre - v13.3: Charte graphique unifiee */}
            <h1 className="text-xl font-semibold text-ogmit-text flex items-center gap-2">
              <span>💾</span>
              Backup Dashboard
            </h1>

            {/* Stats Unraid + Indicateurs + Actions */}
            <div className="flex items-center gap-4">
              {/* Stats système Unraid */}
              {systemStats?.unraid && !systemStats.unraid.error && (
                <div className="hidden md:flex items-center gap-3">
                  {/* CPU */}
                  <LoadBar
                    value={systemStats.unraid.cpu_percent}
                    label="CPU"
                    icon={Cpu}
                  />
                  {/* GPU */}
                  <LoadBar
                    value={systemStats.unraid.gpu_percent}
                    label="GPU"
                    icon={Monitor}
                  />
                  {/* Température CPU */}
                  {systemStats.unraid.temp_cpu !== null && (
                    <div
                      className="flex items-center gap-1"
                      title={`CPU: ${systemStats.unraid.temp_cpu}°C`}
                    >
                      <Thermometer
                        className={`w-3 h-3 ${
                          systemStats.unraid.temp_cpu < 65
                            ? 'text-emerald-400'
                            : systemStats.unraid.temp_cpu < 80
                              ? 'text-orange-400'
                              : 'text-red-400'
                        }`}
                      />
                      <span
                        className={`text-xs font-medium ${
                          systemStats.unraid.temp_cpu < 65
                            ? 'text-emerald-400'
                            : systemStats.unraid.temp_cpu < 80
                              ? 'text-orange-400'
                              : 'text-red-400'
                        }`}
                      >
                        {systemStats.unraid.temp_cpu}°
                      </span>
                    </div>
                  )}
                  {/* Réseau */}
                  <div className="flex items-center gap-2 text-xs">
                    <div className={`flex items-center gap-0.5 ${getNetworkColor(systemStats.unraid.net_rx_speed)}`}>
                      <ArrowDownToLine className="w-3 h-3" />
                      <span className="font-medium">{formatSpeed(systemStats.unraid.net_rx_speed)}</span>
                    </div>
                    <div className={`flex items-center gap-0.5 ${getNetworkColor(systemStats.unraid.net_tx_speed)}`}>
                      <ArrowUpFromLine className="w-3 h-3" />
                      <span className="font-medium">{formatSpeed(systemStats.unraid.net_tx_speed)}</span>
                    </div>
                  </div>
                  {/* Séparateur */}
                  <span className="text-ogmit-border">|</span>
                </div>
              )}

              {/* Indicateurs de connexion (style B2) */}
              <div className="hidden sm:flex items-center gap-3 text-xs">
                {/* API B1 */}
                <div
                  className="flex items-center gap-1"
                  title={!error ? 'API B1 connectée' : 'API B1 déconnectée'}
                >
                  <Circle className={`w-2 h-2 ${!error ? 'fill-emerald-400 text-emerald-400' : 'fill-red-400 text-red-400'}`} />
                  <span className="text-ogmit-text-muted">API</span>
                </div>

                {/* SSE (temps réel) */}
                <div
                  className="flex items-center gap-1"
                  title={sseConnected ? 'Temps réel actif' : 'Temps réel inactif'}
                >
                  <Circle className={`w-2 h-2 ${sseConnected ? 'fill-emerald-400 text-emerald-400' : 'fill-orange-400 text-orange-400'}`} />
                  <span className="text-ogmit-text-muted">SSE</span>
                </div>

                {/* Séparateur */}
                <span className="text-ogmit-border">|</span>

                {/* Sessions dashboard */}
                <div className="flex items-center gap-1" title={`${dashboardSessions.length} session(s) dashboard active(s)`}>
                  <LayoutDashboard className="w-3 h-3 text-ogmit-text-muted" />
                  <span className={dashboardSessions.length > 1 ? 'text-yellow-400' : 'text-ogmit-text-muted'}>
                    {dashboardSessions.length}
                  </span>
                </div>

                {/* Séparateur */}
                <span className="text-ogmit-border">|</span>

                {/* Utilisateur */}
                {userName && (
                  <div className="flex items-center gap-1">
                    <span className="text-ogmit-accent font-medium">{userName}</span>
                    {userRole && <span className="text-ogmit-text-muted">({userRole})</span>}
                  </div>
                )}
              </div>

              {/* Bouton refresh */}
              <button
                onClick={refresh}
                disabled={isLoading}
                className="p-2 rounded-lg hover:bg-ogmit-card transition-colors disabled:opacity-50"
                title="Rafraîchir"
              >
                <RefreshCw className={`w-5 h-5 ${isLoading ? 'animate-spin' : ''}`} />
              </button>

              {/* Bouton logout */}
              <button
                onClick={() => onLogout()}
                className="p-2 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors"
                title="Déconnexion"
              >
                <LogOut className="w-5 h-5" />
              </button>
            </div>
          </div>
        </header>

        {/* Erreur de connexion */}
        {error && (
          <div className="mx-6 mt-4 p-4 bg-red-500/10 border border-red-500/30 rounded-lg flex items-center gap-3">
            <AlertCircle className="w-5 h-5 text-red-400 flex-shrink-0" />
            <div>
              <p className="text-red-400 font-medium">Erreur de connexion</p>
              <p className="text-red-300 text-sm">{error}</p>
            </div>
          </div>
        )}

        {/* Contenu */}
        <div className="p-6 space-y-6">
          {/* Section Nouvelle Importation */}
          <div>
            <h2 className="text-lg font-semibold text-ogmit-text flex items-center gap-2 mb-4">
              <Download className="w-5 h-5" />
              Nouvelle Importation
            </h2>

            {/* Formulaire Agent macOS */}
            <CreateJobForm
              drives={drives}
              heartbeats={heartbeats}
              jobs={jobs}
              onJobCreated={refresh}
              onResumeDialog={(job, params) => setResumeDialog({ job, params })}
              onDuplicateDialog={(card, params) => setDuplicateDialog({ card, params })}
              onDeltaDialog={(card, params) => setDeltaDialog({ card, params })}
            />
          </div>

          {/* Liste des jobs */}
          <JobsList
            jobs={jobs}
            blockedDeviceIds={blockedDeviceIds}
            onJobAction={handleJobAction}
            onEditMetadata={(job) => setEditMetadataJob(job)}
            onArchiveConfirm={(job, action) => setArchiveDialog({ job, action })}
            onDeleteConfirm={(job) => setDeleteJobDialog(job)}
          />
        </div>
      </main>

      {/* Dialogs */}
      {resumeDialog && (
        <ResumeDialog
          job={resumeDialog.job}
          params={resumeDialog.params}
          onClose={() => setResumeDialog(null)}
          onAction={refresh}
        />
      )}

      {duplicateDialog && (
        <DuplicateDialog
          card={duplicateDialog.card}
          params={duplicateDialog.params}
          onClose={() => setDuplicateDialog(null)}
          onAction={refresh}
        />
      )}

      {deltaDialog && (
        <DeltaDialog
          card={deltaDialog.card}
          params={deltaDialog.params}
          onClose={() => setDeltaDialog(null)}
          onAction={refresh}
        />
      )}

      {archiveDialog && (
        <ArchiveDialog
          job={archiveDialog.job}
          action={archiveDialog.action}
          onClose={() => setArchiveDialog(null)}
          onAction={refresh}
        />
      )}

      {deleteJobDialog && (
        <DeleteJobDialog
          job={deleteJobDialog}
          onClose={() => setDeleteJobDialog(null)}
          onAction={refresh}
        />
      )}

      {editMetadataJob && (
        <EditMetadataDialog
          job={editMetadataJob}
          onClose={() => setEditMetadataJob(null)}
          onAction={refresh}
        />
      )}
    </div>
  );
}

// Composant principal App
function App() {
  // État d'authentification
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [userName, setUserName] = useState<string | null>(null);
  const [userRole, setUserRole] = useState<string | null>(null);
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  // v11.1.3: Message de déconnexion à afficher sur la page de login
  const [logoutMessage, setLogoutMessage] = useState<string | null>(null);

  // Vérifier si un token existe au chargement
  // v13.0: Récupérer userName ET userRole depuis les cookies SSO, revalider si manquants
  useEffect(() => {
    const initAuth = async () => {
      const token = getApiToken();
      if (token) {
        setIsAuthenticated(true);
        // Récupérer nom et rôle depuis les cookies SSO
        const savedName = getUserName();
        const savedRole = getUserRole();

        if (savedName && savedRole) {
          // Cookies disponibles - utiliser directement
          setUserName(savedName);
          setUserRole(savedRole);
        } else {
          // Cookies manquants (accès par IP ou première connexion)
          // Revalider le token via l'API pour obtenir nom et rôle
          try {
            const result = await verifyToken(token);
            if (result.valid && result.name) {
              setUserName(result.name);
              if (result.role) {
                setUserRole(result.role);
                // Stocker dans les cookies pour les prochaines fois
                saveUserRole(result.role);
              }
            }
          } catch {
            // En cas d'erreur, utiliser les valeurs partielles disponibles
            if (savedName) setUserName(savedName);
          }
        }
      }
      setIsCheckingAuth(false);
    };
    initAuth();
  }, []);

  // Handlers
  const handleLogin = (name: string, role: string) => {
    setIsAuthenticated(true);
    setUserName(name);
    setUserRole(role);
    // v13.0: Sauvegarder le rôle dans un cookie pour l'auto-login
    saveUserRole(role);
    setLogoutMessage(null); // Effacer le message après login réussi
  };

  const handleLogout = (message?: string) => {
    clearApiToken();
    setIsAuthenticated(false);
    setUserName(null);
    setUserRole(null);
    // v11.1.3: Stocker le message de déconnexion pour l'afficher sur la page de login
    setLogoutMessage(message || null);
  };

  // Écran de chargement pendant la vérification du token
  if (isCheckingAuth) {
    return (
      <div className="min-h-screen bg-ogmit-bg flex items-center justify-center">
        <div className="text-ogmit-text-muted">Chargement...</div>
      </div>
    );
  }

  // Afficher le formulaire de login si non authentifié
  if (!isAuthenticated) {
    return (
      <ToastProvider>
        <LoginForm onLogin={handleLogin} sessionExpiredMessage={logoutMessage} />
      </ToastProvider>
    );
  }

  // Afficher le dashboard si authentifié
  return (
    <ToastProvider>
      <Dashboard
        userName={userName}
        userRole={userRole}
        onLogout={handleLogout}
      />
    </ToastProvider>
  );
}

export default App;
