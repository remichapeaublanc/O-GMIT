// O-GMIT Prep Dashboard - Brique 2
import { useState, useEffect, useCallback } from 'react';
import { RefreshCw, FolderInput, Film, AlertCircle, CheckCircle, Clock, Loader2, Play, FileVideo } from 'lucide-react';
import { fetchTasks, fetchStats, startClassification, startExtraction, startProxyGeneration, syncFromBackup } from './services/api';
import type { PrepTask, PrepStats } from './types/api';
import { formatBytes, formatDate, getStatusColor, getStatusLabel, getStatusBgColor, isRunningStatus } from './types/api';

// Intervalle de polling
const POLL_INTERVAL = 5000;

function App() {
  const [tasks, setTasks] = useState<PrepTask[]>([]);
  const [stats, setStats] = useState<PrepStats | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdate, setLastUpdate] = useState<Date | null>(null);

  // Charger les données
  const loadData = useCallback(async () => {
    try {
      const [tasksData, statsData] = await Promise.all([
        fetchTasks(),
        fetchStats(),
      ]);
      setTasks(tasksData.tasks || []);
      setStats(statsData);
      setError(null);
      setLastUpdate(new Date());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur de connexion');
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Polling
  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, POLL_INTERVAL);
    return () => clearInterval(interval);
  }, [loadData]);

  // Actions sur les tâches
  const handleClassify = async (taskId: string) => {
    try {
      await startClassification(taskId);
      await loadData();
    } catch (err) {
      console.error('Erreur classification:', err);
    }
  };

  const handleExtract = async (taskId: string) => {
    try {
      await startExtraction(taskId);
      await loadData();
    } catch (err) {
      console.error('Erreur extraction:', err);
    }
  };

  const handleProxy = async (taskId: string) => {
    try {
      await startProxyGeneration(taskId);
      await loadData();
    } catch (err) {
      console.error('Erreur génération proxy:', err);
    }
  };

  const handleSync = async () => {
    try {
      const result = await syncFromBackup();
      console.log('Sync result:', result);
      await loadData();
    } catch (err) {
      console.error('Erreur sync:', err);
    }
  };

  // Stats des tâches
  const runningTasks = tasks.filter(t => isRunningStatus(t.status));
  const pendingTasks = tasks.filter(t => t.status === 'PENDING');
  const completedTasks = tasks.filter(t => t.status === 'SUCCESS' || t.status === 'WARNING');
  const failedTasks = tasks.filter(t => t.status === 'FAILED');

  return (
    <div className="min-h-screen bg-ogmit-bg">
      {/* Header */}
      <header className="bg-ogmit-card border-b border-ogmit-border">
        <div className="max-w-7xl mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Film className="w-8 h-8 text-ogmit-accent" />
            <div>
              <h1 className="text-xl font-bold text-ogmit-text">O-GMIT Prep</h1>
              <p className="text-sm text-ogmit-text-muted">Préparation des Rushes</p>
            </div>
          </div>

          <div className="flex items-center gap-4">
            {lastUpdate && (
              <span className="text-xs text-ogmit-text-muted">
                Mise à jour: {lastUpdate.toLocaleTimeString('fr-FR')}
              </span>
            )}
            <button
              onClick={loadData}
              disabled={isLoading}
              className="p-2 rounded-lg bg-ogmit-card-hover hover:bg-ogmit-border transition-colors"
            >
              <RefreshCw className={`w-5 h-5 ${isLoading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>
      </header>

      {/* Main content */}
      <main className="max-w-7xl mx-auto px-4 py-6 space-y-6">
        {/* Erreur */}
        {error && (
          <div className="p-4 bg-red-500/10 border border-red-500/30 rounded-lg flex items-center gap-3">
            <AlertCircle className="w-5 h-5 text-red-400" />
            <span className="text-red-400">{error}</span>
          </div>
        )}

        {/* Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="bg-ogmit-card border border-ogmit-border rounded-lg p-4">
            <div className="flex items-center gap-2 mb-2">
              <Clock className="w-4 h-4 text-gray-400" />
              <span className="text-sm text-ogmit-text-muted">En attente</span>
            </div>
            <span className="text-2xl font-bold text-gray-400">{pendingTasks.length}</span>
          </div>

          <div className="bg-ogmit-card border border-ogmit-border rounded-lg p-4">
            <div className="flex items-center gap-2 mb-2">
              <Loader2 className="w-4 h-4 text-blue-400 animate-spin" />
              <span className="text-sm text-ogmit-text-muted">En cours</span>
            </div>
            <span className="text-2xl font-bold text-blue-400">{runningTasks.length}</span>
          </div>

          <div className="bg-ogmit-card border border-ogmit-border rounded-lg p-4">
            <div className="flex items-center gap-2 mb-2">
              <CheckCircle className="w-4 h-4 text-emerald-400" />
              <span className="text-sm text-ogmit-text-muted">Terminées</span>
            </div>
            <span className="text-2xl font-bold text-emerald-400">{completedTasks.length}</span>
          </div>

          <div className="bg-ogmit-card border border-ogmit-border rounded-lg p-4">
            <div className="flex items-center gap-2 mb-2">
              <AlertCircle className="w-4 h-4 text-red-400" />
              <span className="text-sm text-ogmit-text-muted">Erreurs</span>
            </div>
            <span className="text-2xl font-bold text-red-400">{failedTasks.length}</span>
          </div>
        </div>

        {/* Actions */}
        <div className="flex gap-4">
          <button
            onClick={handleSync}
            className="flex items-center gap-2 px-4 py-2 bg-ogmit-accent hover:bg-ogmit-accent-hover text-white rounded-lg transition-colors"
          >
            <FolderInput className="w-4 h-4" />
            Sync depuis Backup
          </button>
        </div>

        {/* Stats globales */}
        {stats && (
          <div className="bg-ogmit-card border border-ogmit-border rounded-lg p-4">
            <h2 className="text-lg font-semibold text-ogmit-text mb-4">Statistiques globales</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
              <div>
                <span className="text-ogmit-text-muted">Total tâches:</span>
                <span className="ml-2 text-ogmit-text">
                  {stats.total_tasks || Object.values(stats.task_stats || {}).reduce((a, b) => a + b, 0)}
                </span>
              </div>
              <div>
                <span className="text-ogmit-text-muted">Rushes:</span>
                <span className="ml-2 text-ogmit-text">
                  {stats.total_files?.toLocaleString() || stats.totals?.rushes?.toLocaleString() || 0}
                </span>
              </div>
              <div>
                <span className="text-ogmit-text-muted">Doublons:</span>
                <span className="ml-2 text-yellow-400">{stats.totals?.duplicates || 0}</span>
              </div>
              <div>
                <span className="text-ogmit-text-muted">Proxies:</span>
                <span className="ml-2 text-emerald-400">
                  {stats.proxies_generated || stats.totals?.proxies || 0}
                </span>
                {stats.queue_paused && (
                  <span className="ml-2 text-yellow-400 text-xs">(pause)</span>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Liste des tâches */}
        <div className="bg-ogmit-card border border-ogmit-border rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-ogmit-border">
            <h2 className="text-lg font-semibold text-ogmit-text">Tâches de préparation</h2>
          </div>

          {tasks.length === 0 ? (
            <div className="p-8 text-center text-ogmit-text-muted">
              <FileVideo className="w-12 h-12 mx-auto mb-4 opacity-50" />
              <p>Aucune tâche de préparation</p>
              <p className="text-sm mt-2">Cliquez sur "Sync depuis Backup" pour importer les jobs terminés</p>
            </div>
          ) : (
            <div className="divide-y divide-ogmit-border">
              {tasks.map((task) => (
                <div key={task.id} className="p-4 hover:bg-ogmit-card-hover transition-colors">
                  <div className="flex items-start justify-between">
                    <div className="flex-1">
                      {/* Header */}
                      <div className="flex items-center gap-3 mb-2">
                        <span className={`px-2 py-0.5 rounded text-xs border ${getStatusBgColor(task.status)} ${getStatusColor(task.status)}`}>
                          {getStatusLabel(task.status)}
                        </span>
                        <span className="text-sm text-ogmit-text-muted">{task.source_type}</span>
                        <span className="text-xs text-ogmit-text-muted">
                          {formatDate(task.created_at)}
                        </span>
                      </div>

                      {/* Nom et infos */}
                      <h3 className="text-ogmit-text font-medium mb-1">
                        {task.operator_name || task.cadreur || 'Sans nom'} - {task.shoot_date || 'Date inconnue'}
                      </h3>
                      <p className="text-sm text-ogmit-text-muted truncate">
                        {task.source_path}
                      </p>

                      {/* Stats */}
                      <div className="flex gap-4 mt-2 text-xs text-ogmit-text-muted">
                        <span>{task.total_files || 0} fichiers</span>
                        <span>{task.rush_count || task.rush_files || 0} rushes</span>
                        <span>{formatBytes(task.total_size)}</span>
                        {(task.proxy_generated || task.proxy_success || 0) > 0 && (
                          <span className="text-emerald-400">
                            {task.proxy_generated || task.proxy_success} proxies
                          </span>
                        )}
                        {(task.proxy_error || 0) > 0 && (
                          <span className="text-red-400">
                            {task.proxy_error} erreurs
                          </span>
                        )}
                      </div>

                      {/* Erreur */}
                      {task.error_message && (
                        <p className="text-sm text-red-400 mt-2">
                          {task.error_message}
                        </p>
                      )}
                    </div>

                    {/* Actions */}
                    <div className="flex gap-2 ml-4">
                      {task.status === 'PENDING' && (
                        <button
                          onClick={() => handleClassify(task.id)}
                          className="flex items-center gap-1 px-3 py-1.5 bg-blue-500/20 hover:bg-blue-500/30 text-blue-400 rounded text-sm transition-colors"
                        >
                          <Play className="w-3 h-3" />
                          Classifier
                        </button>
                      )}
                      {task.status === 'CLASSIFYING' && (
                        <button
                          onClick={() => handleExtract(task.id)}
                          className="flex items-center gap-1 px-3 py-1.5 bg-blue-500/20 hover:bg-blue-500/30 text-blue-400 rounded text-sm transition-colors"
                        >
                          <Play className="w-3 h-3" />
                          Extraire
                        </button>
                      )}
                      {(task.status === 'EXTRACTING' || task.status === 'WARNING') && (
                        <button
                          onClick={() => handleProxy(task.id)}
                          className="flex items-center gap-1 px-3 py-1.5 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 rounded text-sm transition-colors"
                        >
                          <Film className="w-3 h-3" />
                          Proxies
                        </button>
                      )}
                      {isRunningStatus(task.status) && (
                        <span className="flex items-center gap-1 px-3 py-1.5 text-blue-400 text-sm">
                          <Loader2 className="w-3 h-3 animate-spin" />
                          En cours...
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-ogmit-border mt-auto">
        <div className="max-w-7xl mx-auto px-4 py-3 text-center text-xs text-ogmit-text-muted">
          O-GMIT Prep Dashboard v2.0.0 - Brique 2
        </div>
      </footer>
    </div>
  );
}

export default App;
