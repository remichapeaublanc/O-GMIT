// Application principale O-GMIT Dashboard React
import { useState, useEffect, useMemo } from 'react';
import { useApi } from './hooks/useApi';
import { getApiToken, clearApiToken, getBlockedDevices } from './services/api';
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
import { RefreshCw, LogOut, AlertCircle, Download } from 'lucide-react';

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
  const { jobs, agents, drives, heartbeats, pwaSessions, dashboardSessions, isLoading, error, systemStats, authError, refresh } = useApi();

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
      // Seuls les formats "XXX Mo/s", "XXX Ko/s", "XXX Go/s" sont acceptés
      const match = speedStr.match(/(\d+(?:[.,]\d+)?)\s*(Ko|Mo|Go)/i);
      if (match) {
        // Supporter virgule ou point comme séparateur décimal
        let speed = parseFloat(match[1].replace(',', '.'));
        const unit = match[2].toLowerCase();
        if (unit === 'go') speed *= 1000;
        if (unit === 'ko') speed /= 1000;
        return acc + speed;
      }
      return acc;
    }, 0);
  }, [runningJobs]);

  return (
    <div className="flex h-screen bg-ogmit-bg">
      {/* Sidebar */}
      <Sidebar
        agents={agents}
        systemStats={systemStats}
        runningJobsCount={runningJobs.length}
        totalSpeed={totalSpeed}
        isConnected={!error}
        heartbeats={heartbeats}
        pwaSessions={pwaSessions}
        dashboardSessions={dashboardSessions}
        onBlockedDevicesChange={loadBlockedDevices}
      />

      {/* Contenu principal */}
      <main className="flex-1 overflow-auto">
        {/* Header */}
        <header className="sticky top-0 z-10 bg-ogmit-bg/95 backdrop-blur border-b border-ogmit-border">
          <div className="px-6 py-4 flex items-center justify-between">
            <div>
              <h1 className="text-xl font-semibold text-ogmit-text flex items-center gap-2">
                <span>🚀</span>
                O-GMIT Backup Orchestrator
              </h1>
              {userName && (
                <p className="text-sm text-ogmit-text-muted">
                  Connecté en tant que <span className="text-ogmit-accent">{userName}</span>
                  {userRole && <span className="ml-1 opacity-60">({userRole})</span>}
                </p>
              )}
            </div>

            <div className="flex items-center gap-2">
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
  useEffect(() => {
    const token = getApiToken();
    if (token) {
      setIsAuthenticated(true);
    }
    setIsCheckingAuth(false);
  }, []);

  // Handlers
  const handleLogin = (name: string, role: string) => {
    setIsAuthenticated(true);
    setUserName(name);
    setUserRole(role);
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
