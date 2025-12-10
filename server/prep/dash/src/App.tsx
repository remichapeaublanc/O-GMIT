// O-GMIT Prep Dashboard - Brique 2 - Workflow Manuel v2
import { useState, useEffect, useCallback } from 'react';
import { LoginForm } from './components/LoginForm';
import { Header } from './components/Header';
import { Sidebar } from './components/Sidebar';
import { StatsCards } from './components/StatsCards';
import { ActionBar, FilterType } from './components/ActionBar';
import { TasksList } from './components/TasksList';
import { ToastProvider, useToast } from './contexts/ToastContext';
import { AlertCircle, X } from 'lucide-react';

import {
  isAuthenticated,
  logout,
  fetchTasks,
  fetchStats,
  fetchWorkerStatus,
  syncFromBackup,
  startScan,
  startProxy,
  pauseTask,
  resumeTask,
  archiveTask,
  pauseProxyQueue,
  resumeProxyQueue,
  stopWorker,
  allowWorker,
  pauseFFmpeg,
  resumeFFmpeg,
  killTask,
} from './services/api';

import type { PrepTask, PrepStats } from './types/api';

// Intervalle de polling
const POLL_INTERVAL = 5000;

function Dashboard() {
  const toast = useToast();

  // Auth state
  const [authenticated, setAuthenticated] = useState(isAuthenticated());
  const [userName, setUserName] = useState(isAuthenticated() ? 'Utilisateur' : '');

  // Data state
  const [tasks, setTasks] = useState<PrepTask[]>([]);
  const [stats, setStats] = useState<PrepStats | null>(null);
  const [workerStatus, setWorkerStatus] = useState<{
    running: boolean;
    last_heartbeat: string | null;
    seconds_since_heartbeat?: number;
    current_file: string | null;
    stop_requested?: boolean;
    message: string;
  } | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdate, setLastUpdate] = useState<Date | null>(null);

  // UI state
  const [filter, setFilter] = useState<FilterType>('all');
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncResult, setSyncResult] = useState<{ created: number; skipped: number } | null>(null);
  const [showSidebar, setShowSidebar] = useState(true);

  // Charger les données
  const loadData = useCallback(async () => {
    try {
      const [tasksData, statsData, workerData] = await Promise.all([
        fetchTasks(),
        fetchStats(),
        fetchWorkerStatus().catch(() => null),
      ]);
      setTasks(tasksData.tasks || []);
      setStats(statsData);
      setWorkerStatus(workerData);
      setError(null);
      setLastUpdate(new Date());
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Erreur de connexion';
      setError(message);
      if (message === 'Session expirée') {
        setAuthenticated(false);
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Polling
  useEffect(() => {
    if (!authenticated) return;

    loadData();
    const interval = setInterval(loadData, POLL_INTERVAL);
    return () => clearInterval(interval);
  }, [authenticated, loadData]);

  // Handlers
  const handleLoginSuccess = (name: string) => {
    setUserName(name);
    setAuthenticated(true);
  };

  const handleLogout = () => {
    logout();
    setAuthenticated(false);
    setUserName('');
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

  // Login screen
  if (!authenticated) {
    return <LoginForm onLoginSuccess={handleLoginSuccess} />;
  }

  // Dashboard
  return (
    <div className="min-h-screen bg-ogmit-bg flex">
      {/* Sidebar - Desktop */}
      <div className={`hidden lg:block ${showSidebar ? '' : 'lg:hidden'}`}>
        <Sidebar
          stats={stats}
          workerStatus={workerStatus}
          onPauseQueue={handlePauseQueue}
          onResumeQueue={handleResumeQueue}
          onStopWorker={handleStopWorker}
          onAllowWorker={handleAllowWorker}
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
              onPauseQueue={handlePauseQueue}
              onResumeQueue={handleResumeQueue}
              onStopWorker={handleStopWorker}
              onAllowWorker={handleAllowWorker}
            />
          </div>
        </div>
      )}

      {/* Main content */}
      <div className="flex-1 flex flex-col min-h-screen">
        <Header
          userName={userName}
          lastUpdate={lastUpdate}
          isLoading={isLoading}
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

          {/* Stats Cards */}
          <StatsCards stats={stats} />

          {/* Action Bar */}
          <ActionBar
            onSync={handleSync}
            isSyncing={isSyncing}
            filter={filter}
            onFilterChange={setFilter}
            syncResult={syncResult}
          />

          {/* Tasks List */}
          <TasksList
            tasks={tasks}
            filter={filter}
            onStartScan={handleStartScan}
            onStartProxy={handleStartProxy}
            onPause={handlePause}
            onResume={handleResume}
            onArchive={handleArchive}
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
