// Sidebar avec contrôles et stats fichiers
import { Clock, Loader2, CheckCircle, BarChart3, FolderSync, Trash2 } from 'lucide-react';
import type { PrepStats } from '../types/api';
import { formatBytes } from '../types/api';
import { ModeSelector } from './ModeSelector';
import { ProfileSelector } from './ProfileSelector';
import { WorkersPanel } from './WorkersPanel';
import type { PipelineMode, FFmpegProfile, WorkersSummary } from '../services/api';

interface WorkerStatus {
  running: boolean;
  last_heartbeat: string | null;
  seconds_since_heartbeat?: number;
  current_file: string | null;
  stop_requested?: boolean;
  message: string;
}

interface SidebarProps {
  stats: PrepStats | null;
  pipelineMode: PipelineMode;
  onModeChange: (mode: PipelineMode, stopCurrentTask?: boolean) => void;
  // Sync/Reset actions
  onSync: () => void;
  isSyncing: boolean;
  syncResult?: { created: number; skipped: number } | null;
  // TODO: REMOVE FOR PRODUCTION - Boutons de reset pour les tests
  onResetDb?: () => void;
  isResetting?: boolean;
  onResetTasks?: () => void;
  isResettingTasks?: boolean;
  // FFmpeg Profiles
  ffmpegProfiles: FFmpegProfile[];
  activeProfileId: string;
  profilesLoading: boolean;
  onSelectProfile: (profileId: string) => void;
  // Multi-Workers v1.0
  workersData: WorkersSummary | null;
  workersLoading: boolean;
  onSetWorkersCount: (count: number) => void;
  onPauseWorker: (workerId: number) => void;
  onResumeWorker: (workerId: number) => void;
  onPauseAllWorkers: () => void;
  onResumeAllWorkers: () => void;
  // Legacy props (conservées pour compatibilité, non utilisées)
  workerStatus?: WorkerStatus | null;
  onPauseQueue?: () => void;
  onResumeQueue?: () => void;
  onStopWorker?: () => void;
  onAllowWorker?: () => void;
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
    <div className="space-y-1">
      <div className={`flex items-center gap-2 ${color}`}>
        {icon}
        <span className="text-xs font-semibold uppercase tracking-wide">{title}</span>
      </div>
      <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-xs pl-5">
        <span className="text-ogmit-text-muted">Fichiers</span>
        <span className="text-right font-medium">{data.files}</span>
        <span className="text-ogmit-text-muted">Rushes</span>
        <span className="text-right font-medium">{data.rushes}</span>
        <span className="text-ogmit-text-muted">Proxies</span>
        <span className="text-right font-medium">{data.proxies}</span>
        {data.size_bytes > 0 && (
          <>
            <span className="text-ogmit-text-muted">Volume</span>
            <span className="text-right font-medium">{formatBytes(data.size_bytes)}</span>
          </>
        )}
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
  onResetDb,
  isResetting,
  onResetTasks,
  isResettingTasks,
  // FFmpeg Profiles
  ffmpegProfiles,
  activeProfileId,
  profilesLoading,
  onSelectProfile,
  // Multi-Workers v1.0
  workersData,
  workersLoading,
  onSetWorkersCount,
  onPauseWorker,
  onResumeWorker,
  onPauseAllWorkers,
  onResumeAllWorkers,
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

          {/* TODO: REMOVE FOR PRODUCTION - Boutons de reset pour les tests */}
          {onResetTasks && (
            <button
              onClick={() => {
                if (confirm('Reset Tâches (soft)\n\nCeci va réinitialiser les tâches mais préserver le cache de déduplication.\nLes proxies existants seront réutilisés.\n\nContinuer ?')) {
                  onResetTasks();
                }
              }}
              disabled={isResettingTasks}
              className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-orange-500/20 hover:bg-orange-500/30 border border-orange-500/50 disabled:opacity-50 disabled:cursor-not-allowed text-orange-400 rounded-lg transition-colors text-xs"
              title="[DEV] Reset soft - préserve le cache de déduplication"
            >
              {isResettingTasks ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <FolderSync className="w-4 h-4" />
              )}
              Reset Tâches
            </button>
          )}
          {onResetDb && (
            <button
              onClick={() => {
                if (confirm('⚠️ ATTENTION ⚠️\n\nCeci va SUPPRIMER TOUTES les tâches, fichiers et proxies de B2.\n\nContinuer ?')) {
                  onResetDb();
                }
              }}
              disabled={isResetting}
              className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-red-500/20 hover:bg-red-500/30 border border-red-500/50 disabled:opacity-50 disabled:cursor-not-allowed text-red-400 rounded-lg transition-colors text-xs"
              title="[DEV] Supprimer toutes les données B2"
            >
              {isResetting ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Trash2 className="w-4 h-4" />
              )}
              Reset DB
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
          onSetActiveCount={onSetWorkersCount}
          onPauseWorker={onPauseWorker}
          onResumeWorker={onResumeWorker}
          onPauseAll={onPauseAllWorkers}
          onResumeAll={onResumeAllWorkers}
        />
      </div>

      {/* Profil FFmpeg */}
      <div className="p-4 border-b border-ogmit-border">
        <h3 className="text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide mb-3">
          Profil Encodage
        </h3>
        <ProfileSelector
          profiles={ffmpegProfiles}
          activeProfileId={activeProfileId}
          isLoading={profilesLoading}
          onSelectProfile={onSelectProfile}
        />
      </div>

      {/* Statistiques fichiers par catégorie */}
      <div className="p-4 border-b border-ogmit-border space-y-4 overflow-y-auto flex-1">
        <StatCategory
          title="En attente"
          icon={<Clock className="w-3.5 h-3.5" />}
          color="text-cyan-400"
          data={stats?.pending as CategoryStats}
        />

        <StatCategory
          title="En cours"
          icon={<Loader2 className="w-3.5 h-3.5" />}
          color="text-blue-400"
          data={stats?.running as CategoryStats}
        />

        <StatCategory
          title="Terminées"
          icon={<CheckCircle className="w-3.5 h-3.5" />}
          color="text-emerald-400"
          data={stats?.completed as CategoryStats}
        />

        <StatCategory
          title="Total"
          icon={<BarChart3 className="w-3.5 h-3.5" />}
          color="text-ogmit-text"
          data={stats?.totals as CategoryStats}
        />
      </div>

      {/* Version */}
      <div className="p-4 text-center text-xs text-ogmit-text-muted border-t border-ogmit-border">
        Prep Dashboard v3.0
      </div>
    </aside>
  );
}
