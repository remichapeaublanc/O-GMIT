// Sidebar avec contrôles et stats fichiers
// v4.2: Ajout barre espace disque
import { Clock, Loader2, CheckCircle, BarChart3, FolderSync, HardDrive } from 'lucide-react';
import type { PrepStats } from '../types/api';
import { formatBytes } from '../types/api';
import { ModeSelector } from './ModeSelector';
import { WorkersPanel } from './WorkersPanel';
import type { PipelineMode, WorkersSummary, SystemStats } from '../services/api';

interface SidebarProps {
  stats: PrepStats | null;
  pipelineMode: PipelineMode;
  onModeChange: (mode: PipelineMode, stopCurrentTask?: boolean) => void;
  // Sync/Reset actions
  onSync: () => void;
  isSyncing: boolean;
  syncResult?: { created: number; skipped: number } | null;
  onResetTasks?: () => void;
  isResettingTasks?: boolean;
  // Multi-Workers v1.0
  workersData: WorkersSummary | null;
  workersLoading: boolean;
  onPauseWorker: (workerId: number) => void;
  onResumeWorker: (workerId: number) => void;
  onStopWorker?: (workerId: number) => void;
  onEnableWorker?: (workerId: number) => void;
  onPauseAllWorkers: () => void;
  onResumeAllWorkers: () => void;
  // v4.2: Stats système
  systemStats?: SystemStats | null;
}

// Type pour les stats par catégorie (simplifié : sans tasks)
interface CategoryStats {
  tasks?: number;  // Ignoré dans l'affichage
  files: number;
  rushes: number;
  proxies: number;
  size_bytes: number;
}

// Composant pour afficher une catégorie de stats (fichiers/rushes/proxies uniquement)
interface StatCategoryProps {
  title: string;
  icon: React.ReactNode;
  color: string;
  data: CategoryStats | undefined;
}

function StatCategory({ title, icon, color, data }: StatCategoryProps) {
  if (!data) return null;

  return (
    <div className="space-y-0.5">
      <div className={`flex items-center gap-1.5 ${color}`}>
        {icon}
        <span className="text-[10px] font-semibold uppercase tracking-wide">{title}</span>
      </div>
      <div className="grid grid-cols-2 gap-x-2 gap-y-0 text-[10px] pl-4">
        <span className="text-ogmit-text-muted">Fichiers</span>
        <span className="text-right font-medium">{data.files}</span>
        <span className="text-ogmit-text-muted">Rushes</span>
        <span className="text-right font-medium">{data.rushes}</span>
        <span className="text-ogmit-text-muted">Proxies</span>
        <span className="text-right font-medium">{data.proxies}</span>
      </div>
    </div>
  );
}

export function Sidebar({
  stats,
  pipelineMode,
  onModeChange,
  // Sync/Reset
  onSync,
  isSyncing,
  syncResult,
  onResetTasks,
  isResettingTasks,
  // Multi-Workers v1.0
  workersData,
  workersLoading,
  onPauseWorker,
  onResumeWorker,
  onStopWorker,
  onEnableWorker,
  onPauseAllWorkers,
  onResumeAllWorkers,
  systemStats,
}: SidebarProps) {
  // Déterminer si des tâches sont en cours (pour le modal de confirmation)
  const taskStats = stats?.task_stats as Record<string, number> | undefined;
  const hasRunningTasks = (taskStats?.SCANNING ?? 0) > 0 || (taskStats?.PROXYING ?? 0) > 0;

  return (
    <aside className="w-64 bg-ogmit-card border-r border-ogmit-border flex flex-col h-full">
      {/* Actions : Sync + Reset */}
      <div className="p-4 border-b border-ogmit-border">
        <h3 className="text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide mb-3">
          Actions
        </h3>
        <div className="space-y-2">
          <button
            onClick={onSync}
            disabled={isSyncing}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-ogmit-accent hover:bg-ogmit-accent-hover disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg transition-colors text-sm"
          >
            {isSyncing ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <FolderSync className="w-4 h-4" />
            )}
            Sync depuis Backup
          </button>

          {syncResult && (
            <p className="text-xs text-center text-ogmit-text-muted">
              {syncResult.created > 0
                ? `${syncResult.created} nouvelle${syncResult.created > 1 ? 's' : ''} tâche${syncResult.created > 1 ? 's' : ''}`
                : 'Aucune nouvelle tâche'}
            </p>
          )}

          {/* Reset soft - préserve le cache de déduplication */}
          {onResetTasks && (
            <button
              onClick={() => {
                if (confirm('Reset Tâches\n\nCeci va réinitialiser les tâches mais préserver le cache de déduplication.\nLes proxies existants seront réutilisés.\n\nContinuer ?')) {
                  onResetTasks();
                }
              }}
              disabled={isResettingTasks}
              className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-orange-500/20 hover:bg-orange-500/30 border border-orange-500/50 disabled:opacity-50 disabled:cursor-not-allowed text-orange-400 rounded-lg transition-colors text-xs"
              title="Reset soft - préserve le cache de déduplication"
            >
              {isResettingTasks ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <FolderSync className="w-4 h-4" />
              )}
              Reset Tâches
            </button>
          )}
        </div>
      </div>

      {/* Mode Pipeline */}
      <div className="p-4 border-b border-ogmit-border">
        <ModeSelector
          currentMode={pipelineMode}
          onModeChange={onModeChange}
          hasRunningTasks={hasRunningTasks}
        />
      </div>

      {/* Panneau Workers Multi-Instances v1.0 */}
      <div className="p-4 border-b border-ogmit-border">
        <h3 className="text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide mb-3">
          Workers & Queue
        </h3>
        <WorkersPanel
          workersData={workersData}
          isLoading={workersLoading}
          onPauseWorker={onPauseWorker}
          onResumeWorker={onResumeWorker}
          onStopWorker={onStopWorker}
          onEnableWorker={onEnableWorker}
          onPauseAll={onPauseAllWorkers}
          onResumeAll={onResumeAllWorkers}
        />
      </div>

      {/* Statistiques fichiers par catégorie */}
      <div className="p-3 border-b border-ogmit-border space-y-3 overflow-y-auto flex-1">
        <StatCategory
          title="En attente"
          icon={<Clock className="w-3 h-3" />}
          color="text-cyan-400"
          data={stats?.pending as CategoryStats}
        />

        <StatCategory
          title="En cours"
          icon={<Loader2 className="w-3 h-3" />}
          color="text-blue-400"
          data={stats?.running as CategoryStats}
        />

        <StatCategory
          title="Terminées"
          icon={<CheckCircle className="w-3 h-3" />}
          color="text-emerald-400"
          data={stats?.completed as CategoryStats}
        />

        <StatCategory
          title="Total"
          icon={<BarChart3 className="w-3 h-3" />}
          color="text-ogmit-text"
          data={stats?.totals as CategoryStats}
        />
      </div>

      {/* v4.2: Espace disque réel du share DATA */}
      {systemStats && systemStats.disk_used_bytes !== null && systemStats.disk_total_bytes !== null && (
        <div className="p-3 border-t border-ogmit-border">
          <div className="flex items-center gap-2 mb-2">
            <HardDrive className="w-3 h-3 text-ogmit-text-muted" />
            <span className="text-[10px] font-semibold text-ogmit-text-muted uppercase tracking-wide">
              Stockage DATA
            </span>
          </div>
          <div className="space-y-1">
            <div className="h-2 bg-gray-700 rounded-full overflow-hidden">
              <div
                className={`h-full transition-all duration-300 ${
                  (systemStats.disk_used_bytes / systemStats.disk_total_bytes) * 100 < 40
                    ? 'bg-emerald-500'
                    : (systemStats.disk_used_bytes / systemStats.disk_total_bytes) * 100 < 60
                      ? 'bg-orange-500'
                      : 'bg-red-500'
                }`}
                style={{
                  width: `${Math.min(100, (systemStats.disk_used_bytes / systemStats.disk_total_bytes) * 100)}%`,
                }}
              />
            </div>
            <div className="flex justify-between text-[10px] text-ogmit-text-muted">
              <span>{formatBytes(systemStats.disk_used_bytes)} utilisés</span>
              <span>{formatBytes(systemStats.disk_total_bytes)} total</span>
            </div>
          </div>
        </div>
      )}

      {/* Version */}
      <div className="p-3 text-center text-[10px] text-ogmit-text-muted border-t border-ogmit-border">
        Prep Dashboard v4.2
      </div>
    </aside>
  );
}
