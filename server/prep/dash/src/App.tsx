// O-GMIT Prep Dashboard - Brique 2 - Workflow Manuel v2
import { useState, useEffect, useCallback } from 'react';
import { LoginForm } from './components/LoginForm';
import { Header } from './components/Header';
import { Sidebar } from './components/Sidebar';
import { StatsCards } from './components/StatsCards';
import { SmartSorter } from './components/SmartSorter';
import { ToastProvider, useToast } from './contexts/ToastContext';
import { AlertCircle, X } from 'lucide-react';

import {
  isAuthenticated,
  logout,
  getUserName,
  setUserName as setUserNameCookie,
  fetchTasks,
  fetchStats,
  fetchWorkerStatus,
  syncFromBackup,
  startScan,
  startProxy,
  pauseTask,
  resumeTask,
  archiveTask,
  deleteTask,
  pauseProxyQueue,
  resumeProxyQueue,
  stopWorker,
  allowWorker,
  pauseFFmpeg,
  resumeFFmpeg,
  killTask,
  fetchPipelineMode,
  setPipelineMode,
  processTask,
  fetchFFmpegProfiles,
  setActiveFFmpegProfile,
  checkHealth,
  checkBackupHealth,
  // Multi-Workers v1.0
  fetchWorkersStatus,
  setWorkersActiveCount,
  pauseWorker,
  resumeWorker,
  pauseAllWorkers,
  resumeAllWorkers,
  // TODO: REMOVE FOR PRODUCTION - Debug/test only
  resetDatabase,
  resetTasks,
} from './services/api';
import type { PipelineMode, FFmpegProfile, WorkersSummary } from './services/api';

import type { PrepTask, PrepStats, WorkerStatus } from './types/api';

// Intervalle de polling
const POLL_INTERVAL = 5000;

function Dashboard() {
  const toast = useToast();

  // Auth state - SSO: récupérer le nom depuis le cookie partagé
  const [authenticated, setAuthenticated] = useState(isAuthenticated());
  const [userName, setUserNameState] = useState(getUserName() || (isAuthenticated() ? 'Utilisateur' : ''));

  // Data state
  const [tasks, setTasks] = useState<PrepTask[]>([]);
  const [stats, setStats] = useState<PrepStats | null>(null);
  const [workerStatus, setWorkerStatus] = useState<WorkerStatus | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdate, setLastUpdate] = useState<Date | null>(null);

  // UI state
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncResult, setSyncResult] = useState<{ created: number; skipped: number } | null>(null);
  // TODO: REMOVE FOR PRODUCTION - Debug/test only
  const [isResetting, setIsResetting] = useState(false);
  const [isResettingTasks, setIsResettingTasks] = useState(false);
  const [showSidebar, setShowSidebar] = useState(true);

  // Pipeline mode state
  const [pipelineMode, setPipelineModeState] = useState<PipelineMode>('MANUAL');

  // FFmpeg profiles state
  const [ffmpegProfiles, setFfmpegProfiles] = useState<FFmpegProfile[]>([]);
  const [activeProfileId, setActiveProfileId] = useState<string>('dev_current');
  const [profilesLoading, setProfilesLoading] = useState(true);

  // Multi-Workers v1.0 state
  const [workersData, setWorkersData] = useState<WorkersSummary | null>(null);
  const [workersLoading, setWorkersLoading] = useState(true);

  // Health status state
  const [healthStatus, setHealthStatus] = useState<{
    api: boolean;
    b1: boolean;
  }>({ api: false, b1: false });

  // Charger les données
  const loadData = useCallback(async () => {
    try {
      // v1.1.0: Ajout .catch() pour éviter que Promise.all échoue entièrement
      const defaultStats: PrepStats = {
        task_stats: {},
        proxy_stats: {},
        queue_paused: false,
      };
      const [tasksData, statsData, workerData, modeData, workersResult, healthResult, b1HealthResult] = await Promise.all([
        fetchTasks().catch(() => ({ tasks: [] })),
        fetchStats().catch(() => defaultStats),
        fetchWorkerStatus().catch(() => null),
        fetchPipelineMode().catch(() => ({ mode: 'MANUAL' as PipelineMode })),
        fetchWorkersStatus().catch(() => null),
        checkHealth().catch(() => null),
        checkBackupHealth().catch(() => ({ available: false })),
      ]);
      setTasks(tasksData.tasks || []);
      setStats(statsData);
      setWorkerStatus(workerData);
      setPipelineModeState(modeData.mode);
      setWorkersData(workersResult);
      setWorkersLoading(false);
      // Health status
      setHealthStatus({
        api: healthResult !== null,
        b1: b1HealthResult?.available ?? false,
      });
      setError(null);
      setLastUpdate(new Date());
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Erreur de connexion';
      setError(message);
      setHealthStatus({ api: false, b1: false });
      if (message === 'Session expirée') {
        setAuthenticated(false);
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Charger les profils FFmpeg (une seule fois au démarrage)
  const loadProfiles = useCallback(async () => {
    try {
      setProfilesLoading(true);
      const profilesData = await fetchFFmpegProfiles();
      setFfmpegProfiles(profilesData.profiles || []);
      setActiveProfileId(profilesData.active_profile || 'dev_current');
    } catch (err) {
      console.error('Erreur chargement profils FFmpeg:', err);
    } finally {
      setProfilesLoading(false);
    }
  }, []);

  // Polling
  useEffect(() => {
    if (!authenticated) return;

    loadData();
    loadProfiles(); // Charger les profils au démarrage
    const interval = setInterval(loadData, POLL_INTERVAL);
    return () => clearInterval(interval);
  }, [authenticated, loadData, loadProfiles]);

  // Handlers
  // Login handler - SSO: stocker le nom dans le cookie partagé
  const handleLoginSuccess = (name: string) => {
    setUserNameCookie(name);  // Cookie SSO
    setUserNameState(name);   // State local
    setAuthenticated(true);
  };

  // Logout handler - SSO: supprime les cookies partagés
  const handleLogout = () => {
    logout();  // Supprime cookies SSO
    setAuthenticated(false);
    setUserNameState('');
    setTasks([]);
    setStats(null);
  };

  const handleSync = async () => {
    setIsSyncing(true);
    setSyncResult(null);
    try {
      const result = await syncFromBackup();
      setSyncResult({ created: result.tasks_created, skipped: result.tasks_skipped });
      if (result.tasks_created > 0) {
        toast.success(`${result.tasks_created} nouvelle${result.tasks_created > 1 ? 's' : ''} tâche${result.tasks_created > 1 ? 's' : ''} importée${result.tasks_created > 1 ? 's' : ''}`);
      } else {
        toast.info('Aucune nouvelle tâche à importer');
      }
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur sync');
    } finally {
      setIsSyncing(false);
    }
  };

  // TODO: REMOVE FOR PRODUCTION - Debug/test only
  const handleResetDb = async () => {
    setIsResetting(true);
    try {
      const result = await resetDatabase();
      toast.success(`Base nettoyée: ${result.deleted.tasks_deleted} tâches, ${result.deleted.files_deleted} fichiers supprimés`);
      setSyncResult(null);
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur reset');
    } finally {
      setIsResetting(false);
    }
  };

  // TODO: REMOVE FOR PRODUCTION - Debug/test only
  const handleResetTasks = async () => {
    setIsResettingTasks(true);
    try {
      const result = await resetTasks();
      toast.success(`Tâches réinitialisées. Cache dedup préservé (${result.preserved.dedup_cache} entrées)`);
      setSyncResult(null);
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur reset tasks');
    } finally {
      setIsResettingTasks(false);
    }
  };

  const handleStartScan = async (taskId: string) => {
    try {
      await startScan(taskId);
      toast.info('Scan lancé');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur scan');
    }
  };

  const handleStartProxy = async (taskId: string) => {
    try {
      await startProxy(taskId);
      toast.info('Génération proxy lancée');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur proxy');
    }
  };

  // Handler pour le mode SEMI_AUTO - traite une tâche complètement
  const handleProcessTask = async (taskId: string) => {
    try {
      const result = await processTask(taskId);
      toast.info(result.message || 'Traitement lancé');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur traitement');
    }
  };

  // Handler pour changer le mode pipeline
  const handleModeChange = async (mode: PipelineMode, stopCurrentTask?: boolean) => {
    try {
      const result = await setPipelineMode({ mode, stop_current_task: stopCurrentTask });
      setPipelineModeState(mode);
      toast.success(result.message || `Mode changé: ${mode}`);
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur changement mode');
    }
  };

  // Handler pour sélectionner un profil FFmpeg
  const handleSelectProfile = async (profileId: string) => {
    try {
      const result = await setActiveFFmpegProfile(profileId);
      setActiveProfileId(profileId);

      if (result.warning) {
        toast.warning(`Profil "${result.profile_name}" activé - ${result.warning}`);
      } else {
        toast.success(`Profil "${result.profile_name}" activé`);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur changement profil');
    }
  };

  const handlePause = async (taskId: string) => {
    try {
      await pauseTask(taskId);
      toast.info('Tâche mise en pause');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur pause');
    }
  };

  const handleResume = async (taskId: string) => {
    try {
      await resumeTask(taskId);
      toast.info('Tâche reprise');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur reprise');
    }
  };

  const handleArchive = async (taskId: string) => {
    try {
      await archiveTask(taskId);
      toast.success('Tâche archivée');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur archivage');
    }
  };

  const handleDelete = async (taskId: string) => {
    try {
      await deleteTask(taskId);
      toast.success('Tâche supprimée');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur suppression');
    }
  };

  const handlePauseQueue = async () => {
    try {
      await pauseProxyQueue();
      toast.info('Queue proxy mise en pause');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur pause queue');
    }
  };

  const handleResumeQueue = async () => {
    try {
      await resumeProxyQueue();
      toast.info('Queue proxy reprise');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur reprise queue');
    }
  };

  const handleStopWorker = async () => {
    try {
      await stopWorker();
      toast.warning('Arrêt du worker demandé');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur arrêt worker');
    }
  };

  const handleAllowWorker = async () => {
    try {
      await allowWorker();
      toast.success('Worker autorisé à redémarrer');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur autorisation worker');
    }
  };

  // FFmpeg control handlers
  const handlePauseFFmpeg = async (taskId: string) => {
    try {
      await pauseFFmpeg(taskId);
      toast.info('FFmpeg mis en pause (SIGSTOP)');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur pause FFmpeg');
    }
  };

  const handleResumeFFmpeg = async (taskId: string) => {
    try {
      await resumeFFmpeg(taskId);
      toast.info('FFmpeg repris (SIGCONT)');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur reprise FFmpeg');
    }
  };

  const handleKillTask = async (taskId: string) => {
    try {
      await killTask(taskId);
      toast.warning('Tâche arrêtée - passera en ERROR');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur kill tâche');
    }
  };

  // ==========================================================================
  // Multi-Workers v1.0 Handlers
  // ==========================================================================

  const handleSetWorkersCount = async (count: number) => {
    try {
      const result = await setWorkersActiveCount(count);
      toast.success(result.message || `${result.active_count} worker(s) actif(s)`);
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur changement workers');
    }
  };

  const handlePauseWorker = async (workerId: number) => {
    try {
      await pauseWorker(workerId);
      toast.info(`Worker ${workerId} en pause`);
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur pause worker');
    }
  };

  const handleResumeWorker = async (workerId: number) => {
    try {
      await resumeWorker(workerId);
      toast.info(`Worker ${workerId} repris`);
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur reprise worker');
    }
  };

  const handlePauseAllWorkers = async () => {
    try {
      await pauseAllWorkers();
      toast.warning('Pause globale activée');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur pause globale');
    }
  };

  const handleResumeAllWorkers = async () => {
    try {
      await resumeAllWorkers();
      toast.success('Pause globale désactivée');
      await loadData();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Erreur reprise globale');
    }
  };

  // Login screen
  if (!authenticated) {
    return <LoginForm onLoginSuccess={handleLoginSuccess} />;
  }

  // Dashboard
  return (
    <div className="h-screen bg-ogmit-bg flex overflow-hidden">
      {/* Sidebar - Desktop (fixe) */}
      <div className={`hidden lg:block ${showSidebar ? '' : 'lg:hidden'}`}>
        <Sidebar
          stats={stats}
          workerStatus={workerStatus}
          pipelineMode={pipelineMode}
          onModeChange={handleModeChange}
          onSync={handleSync}
          isSyncing={isSyncing}
          syncResult={syncResult}
          onResetDb={handleResetDb}
          isResetting={isResetting}
          onResetTasks={handleResetTasks}
          isResettingTasks={isResettingTasks}
          onPauseQueue={handlePauseQueue}
          onResumeQueue={handleResumeQueue}
          onStopWorker={handleStopWorker}
          onAllowWorker={handleAllowWorker}
          ffmpegProfiles={ffmpegProfiles}
          activeProfileId={activeProfileId}
          profilesLoading={profilesLoading}
          onSelectProfile={handleSelectProfile}
          workersData={workersData}
          workersLoading={workersLoading}
          onSetWorkersCount={handleSetWorkersCount}
          onPauseWorker={handlePauseWorker}
          onResumeWorker={handleResumeWorker}
          onPauseAllWorkers={handlePauseAllWorkers}
          onResumeAllWorkers={handleResumeAllWorkers}
        />
      </div>

      {/* Mobile Sidebar Overlay */}
      {showSidebar && (
        <div className="lg:hidden fixed inset-0 z-40">
          <div className="absolute inset-0 bg-black/50" onClick={() => setShowSidebar(false)} />
          <div className="absolute left-0 top-0 h-full">
            <Sidebar
              stats={stats}
              workerStatus={workerStatus}
              pipelineMode={pipelineMode}
              onModeChange={handleModeChange}
              onSync={handleSync}
              isSyncing={isSyncing}
              syncResult={syncResult}
              onResetDb={handleResetDb}
              isResetting={isResetting}
              onResetTasks={handleResetTasks}
              isResettingTasks={isResettingTasks}
              onPauseQueue={handlePauseQueue}
              onResumeQueue={handleResumeQueue}
              onStopWorker={handleStopWorker}
              onAllowWorker={handleAllowWorker}
              ffmpegProfiles={ffmpegProfiles}
              activeProfileId={activeProfileId}
              profilesLoading={profilesLoading}
              onSelectProfile={handleSelectProfile}
              workersData={workersData}
              workersLoading={workersLoading}
              onSetWorkersCount={handleSetWorkersCount}
              onPauseWorker={handlePauseWorker}
              onResumeWorker={handleResumeWorker}
              onPauseAllWorkers={handlePauseAllWorkers}
              onResumeAllWorkers={handleResumeAllWorkers}
            />
          </div>
        </div>
      )}

      {/* Main content */}
      <div className="flex-1 flex flex-col overflow-hidden">
        <Header
          userName={userName}
          lastUpdate={lastUpdate}
          isLoading={isLoading}
          healthStatus={healthStatus}
          onRefresh={loadData}
          onLogout={handleLogout}
          onToggleSidebar={() => setShowSidebar(!showSidebar)}
          showMenuButton
        />

        <main className="flex-1 p-4 md:p-6 space-y-6 overflow-auto">
          {/* Error banner */}
          {error && (
            <div className="p-4 bg-red-500/10 border border-red-500/30 rounded-lg flex items-center justify-between">
              <div className="flex items-center gap-3">
                <AlertCircle className="w-5 h-5 text-red-400" />
                <span className="text-red-400">{error}</span>
              </div>
              <button onClick={() => setError(null)} className="text-red-400 hover:text-red-300">
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          {/* Stats Cards - Compteurs informatifs */}
          <StatsCards stats={stats} />

          {/* Smart Sorter - Affichage des tâches avec groupement et filtres */}
          <SmartSorter
            tasks={tasks}
            pipelineMode={pipelineMode}
            encodingProgress={workerStatus?.encoding_progress}
            onStartScan={handleStartScan}
            onStartProxy={handleStartProxy}
            onProcess={handleProcessTask}
            onPause={handlePause}
            onResume={handleResume}
            onArchive={handleArchive}
            onDelete={handleDelete}
            onPauseFFmpeg={handlePauseFFmpeg}
            onResumeFFmpeg={handleResumeFFmpeg}
            onKillTask={handleKillTask}
          />
        </main>
      </div>
    </div>
  );
}

// App avec providers
function App() {
  return (
    <ToastProvider>
      <Dashboard />
    </ToastProvider>
  );
}

export default App;
