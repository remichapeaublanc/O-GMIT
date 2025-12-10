// Sidebar avec stats et contrôles
import { Activity, Pause, Play, Clock, Loader2, CheckCircle, BarChart3, AlertCircle, Power, PowerOff, Square } from 'lucide-react';
import type { PrepStats } from '../types/api';
import { formatBytes } from '../types/api';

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
  workerStatus: WorkerStatus | null;
  onPauseQueue: () => void;
  onResumeQueue: () => void;
  onStopWorker: () => void;
  onAllowWorker: () => void;
}

// Type pour les stats par catégorie
interface CategoryStats {
  tasks: number;
  files: number;
  rushes: number;
  proxies: number;
  size_bytes: number;
}

// Composant pour afficher une catégorie de stats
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
        <span className="text-ogmit-text-muted">Tâches</span>
        <span className="text-right font-medium">{data.tasks}</span>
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

export function Sidebar({ stats, workerStatus, onPauseQueue, onResumeQueue, onStopWorker, onAllowWorker }: SidebarProps) {
  const queuePaused = stats?.queue_paused ?? false;
  // Gérer les deux formats de clés (MAJUSCULE et minuscule)
  const proxyStats = stats?.proxy_stats as Record<string, number> | undefined;
  const queuedCount = proxyStats?.QUEUED ?? proxyStats?.queued ?? 0;
  const processingCount = proxyStats?.PROCESSING ?? proxyStats?.processing ?? 0;

  const workerRunning = workerStatus?.running ?? false;
  const stopRequested = workerStatus?.stop_requested ?? false;

  return (
    <aside className="w-64 bg-ogmit-card border-r border-ogmit-border flex flex-col h-full">
      {/* Header - État API et Worker */}
      <div className="p-4 border-b border-ogmit-border space-y-2">
        <div className="flex items-center gap-2">
          <Activity className={`w-4 h-4 ${stats ? 'text-emerald-400' : 'text-red-400'}`} />
          <span className="text-sm text-ogmit-text">
            {stats ? 'API Connectée' : 'API Déconnectée'}
          </span>
        </div>

        {/* État du Worker */}
        <div className="flex items-center gap-2">
          {workerRunning && !stopRequested ? (
            <>
              <Power className="w-4 h-4 text-emerald-400" />
              <span className="text-sm text-emerald-400">Worker Actif</span>
            </>
          ) : workerRunning && stopRequested ? (
            <>
              <Pause className="w-4 h-4 text-orange-400" />
              <span className="text-sm text-orange-400">Worker en Pause</span>
            </>
          ) : (
            <>
              <PowerOff className="w-4 h-4 text-red-400" />
              <span className="text-sm text-red-400">Worker Arrêté</span>
            </>
          )}
        </div>

        {/* Fichier en cours */}
        {workerRunning && workerStatus?.current_file && (
          <div className="text-xs text-ogmit-text-muted truncate pl-6">
            → {workerStatus.current_file}
          </div>
        )}

        {/* Bouton Stop Worker - tue FFmpeg mais pas le container */}
        {workerRunning && !stopRequested && (
          <button
            onClick={onStopWorker}
            className="mt-2 w-full flex items-center justify-center gap-2 px-3 py-1.5 bg-red-500/20 hover:bg-red-500/30 text-red-400 rounded text-xs transition-colors"
            title="Arrête FFmpeg proprement. Le container reste actif. Le fichier partiel est supprimé."
          >
            <Square className="w-3 h-3" />
            Arrêter Worker
          </button>
        )}

        {/* Worker en pause forcée - bouton pour reprendre */}
        {stopRequested && workerRunning && (
          <button
            onClick={onAllowWorker}
            className="mt-2 w-full flex items-center justify-center gap-2 px-3 py-1.5 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 rounded text-xs transition-colors"
            title="Autorise le worker à reprendre son travail"
          >
            <Play className="w-3 h-3" />
            Reprendre Worker
          </button>
        )}

        {/* Message d'info si worker arrêté */}
        {!workerRunning && !stopRequested && (
          <div className="text-xs text-orange-400 pl-6 mt-2">
            Démarrer: docker-compose up -d prep-worker
          </div>
        )}

        {/* Bouton Allow Worker si arrêt demandé et worker arrêté */}
        {!workerRunning && stopRequested && (
          <button
            onClick={onAllowWorker}
            className="mt-2 w-full flex items-center justify-center gap-2 px-3 py-1.5 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 rounded text-xs transition-colors"
          >
            <Play className="w-3 h-3" />
            Autoriser redémarrage
          </button>
        )}
      </div>

      {/* Queue Proxy */}
      <div className="p-4 border-b border-ogmit-border">
        <h3 className="text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide mb-3">
          Queue Proxy
        </h3>

        <div className="space-y-2 mb-3">
          <div className="flex justify-between items-center">
            <span className="text-sm text-ogmit-text-muted">En attente</span>
            <span className="text-sm text-cyan-400 font-medium">{queuedCount}</span>
          </div>
          <div className="flex justify-between items-center">
            <span className="text-sm text-ogmit-text-muted">En cours</span>
            <span className="text-sm text-blue-400 font-medium">{processingCount}</span>
          </div>
        </div>

        {/* Bouton Pause/Resume Queue - pause ENTRE les tâches */}
        {queuePaused ? (
          <button
            onClick={onResumeQueue}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 rounded text-sm transition-colors"
            title="Reprendre le traitement des tâches en queue"
          >
            <Play className="w-4 h-4" />
            Reprendre Queue
          </button>
        ) : (
          <button
            onClick={onPauseQueue}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-yellow-500/20 hover:bg-yellow-500/30 text-yellow-400 rounded text-sm transition-colors"
            title="La tâche en cours finit tous ses fichiers, puis pas de nouvelle tâche"
          >
            <Pause className="w-4 h-4" />
            Pause Queue
          </button>
        )}

        {queuePaused && (
          <div className="mt-2 flex items-center gap-1 text-xs text-yellow-400">
            <AlertCircle className="w-3 h-3" />
            Queue en pause (tâche en cours finit)
          </div>
        )}
      </div>

      {/* Statistiques par catégorie */}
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
        O-GMIT Prep v2.0
      </div>
    </aside>
  );
}
