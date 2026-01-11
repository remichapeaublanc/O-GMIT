// WorkersPanel - Panneau de contrôle des workers multi-instances
// Architecture Multi-Workers v1.0 - O-GMIT Prep
import { useState } from 'react';
import {
  Play,
  Pause,
  Square,
  Circle,
  Loader2,
  ChevronDown,
  ChevronUp,
  PauseCircle,
  Clock,
  Zap,
} from 'lucide-react';
import type { WorkerInfo, WorkersSummary } from '../services/api';

interface WorkersPanelProps {
  workersData: WorkersSummary | null;
  isLoading: boolean;
  onPauseWorker: (workerId: number) => void;
  onResumeWorker: (workerId: number) => void;
  onStopWorker?: (workerId: number) => void;
  onEnableWorker?: (workerId: number) => void;
  onPauseAll: () => void;
  onResumeAll: () => void;
}

// Couleur et icône selon le statut du worker
function getWorkerStatusDisplay(status: WorkerInfo['status']) {
  switch (status) {
    case 'WORKING':
      return {
        color: 'text-emerald-400',
        bgColor: 'bg-emerald-500/20',
        icon: <Loader2 className="w-3 h-3 animate-spin" />,
        label: 'En travail',
      };
    case 'STANDBY':
      return {
        color: 'text-cyan-400',
        bgColor: 'bg-cyan-500/20',
        icon: <Circle className="w-3 h-3" />,
        label: 'En attente',
      };
    case 'PAUSED':
      return {
        color: 'text-yellow-400',
        bgColor: 'bg-yellow-500/20',
        icon: <Pause className="w-3 h-3" />,
        label: 'En pause',
      };
    case 'DISABLED':
    default:
      return {
        color: 'text-gray-500',
        bgColor: 'bg-gray-500/20',
        icon: <Circle className="w-3 h-3" />,
        label: 'Désactivé',
      };
  }
}

// Formater l'ETA en minutes:secondes
function formatETA(seconds: number | null): string {
  if (!seconds || seconds <= 0) return '--:--';
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

// Labels des workers selon leur spécialisation (HYBRID=CPU, GPU)
function getWorkerTypeLabel(workerId: number): { label: string; type: 'CPU' | 'GPU' } {
  // Worker 1 est HYBRID (afficher "CPU" pour simplifier)
  // Workers 2 et 3 sont GPU
  if (workerId === 1) {
    return { label: `CPU ${workerId}`, type: 'CPU' };
  }
  return { label: `GPU ${workerId}`, type: 'GPU' };
}

// Composant pour un worker individuel
function WorkerCard({
  worker,
  onPause,
  onResume,
  onStop,
  onEnable,
}: {
  worker: WorkerInfo;
  onPause: () => void;
  onResume: () => void;
  onStop?: () => void;
  onEnable?: () => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const statusDisplay = getWorkerStatusDisplay(worker.status);
  const workerType = getWorkerTypeLabel(worker.id);

  return (
    <div
      className={`border rounded-lg p-2 transition-colors ${
        worker.status === 'DISABLED'
          ? 'border-gray-700/50 bg-gray-800/30 opacity-60'
          : 'border-ogmit-border bg-ogmit-bg'
      }`}
    >
      {/* Header du worker */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span
            className={`flex items-center justify-center px-1.5 h-5 rounded-full text-[10px] font-bold ${statusDisplay.bgColor} ${statusDisplay.color}`}
          >
            {workerType.label}
          </span>
          <span className={`text-xs ${statusDisplay.color} flex items-center gap-1`}>
            {statusDisplay.icon}
            {statusDisplay.label}
          </span>
        </div>

        <div className="flex items-center gap-1">
          {/* Bouton pause/resume si worker actif */}
          {worker.enabled && worker.status !== 'DISABLED' && (
            <>
              {worker.paused ? (
                <button
                  onClick={onResume}
                  className="p-1 hover:bg-emerald-500/20 rounded text-emerald-400"
                  title="Reprendre ce worker"
                >
                  <Play className="w-3 h-3" />
                </button>
              ) : (
                <button
                  onClick={onPause}
                  className="p-1 hover:bg-yellow-500/20 rounded text-yellow-400"
                  title="Mettre en pause (finit le fichier en cours)"
                >
                  <Pause className="w-3 h-3" />
                </button>
              )}
              {/* Bouton stop pour désactiver le worker */}
              {onStop && (
                <button
                  onClick={onStop}
                  className="p-1 hover:bg-red-500/20 rounded text-red-400"
                  title="Arrêter ce worker (désactiver)"
                >
                  <Square className="w-3 h-3" />
                </button>
              )}
            </>
          )}
          {/* Bouton enable si worker désactivé */}
          {(!worker.enabled || worker.status === 'DISABLED') && onEnable && (
            <button
              onClick={onEnable}
              className="p-1 hover:bg-emerald-500/20 rounded text-emerald-400"
              title="Réactiver ce worker"
            >
              <Play className="w-3 h-3" />
            </button>
          )}

          {/* Toggle expand si tâche en cours */}
          {worker.current_task && (
            <button
              onClick={() => setExpanded(!expanded)}
              className="p-1 hover:bg-ogmit-card rounded text-ogmit-text-muted"
            >
              {expanded ? (
                <ChevronUp className="w-3 h-3" />
              ) : (
                <ChevronDown className="w-3 h-3" />
              )}
            </button>
          )}
        </div>
      </div>

      {/* Progression si en travail */}
      {worker.status === 'WORKING' && worker.encoding_percent !== null && (
        <div className="mt-2">
          <div className="flex justify-between text-[10px] text-ogmit-text-muted mb-1">
            <span className="flex items-center gap-1">
              <Zap className="w-3 h-3" />
              {worker.encoding_speed?.toFixed(1) || '0.0'}x
            </span>
            <span className="flex items-center gap-1">
              <Clock className="w-3 h-3" />
              {formatETA(worker.encoding_eta_seconds)}
            </span>
          </div>
          <div className="h-1.5 bg-gray-700 rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-cyan-500 to-emerald-500 transition-all duration-300"
              style={{ width: `${worker.encoding_percent}%` }}
            />
          </div>
          <div className="text-right text-[10px] text-ogmit-text-muted mt-0.5">
            {worker.encoding_percent.toFixed(0)}%
          </div>
        </div>
      )}

      {/* Fichier en cours */}
      {worker.current_file_name && (
        <div className="mt-1 text-[10px] text-ogmit-text-muted truncate">
          {worker.current_file_name}
        </div>
      )}

      {/* Détails tâche (expanded) */}
      {expanded && worker.current_task && (
        <div className="mt-2 pt-2 border-t border-ogmit-border text-[10px] text-ogmit-text-muted space-y-1">
          <div className="truncate" title={worker.current_task.source_path}>
            {worker.current_task.source_path.split('/').slice(-2).join('/')}
          </div>
          <div className="flex justify-between">
            <span>{worker.current_task.operator_name || 'N/A'}</span>
            <span>
              {worker.current_task.files_completed}/{worker.current_task.files_total} fichiers
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

export function WorkersPanel({
  workersData,
  isLoading,
  onPauseWorker,
  onResumeWorker,
  onStopWorker,
  onEnableWorker,
  onPauseAll,
  onResumeAll,
}: WorkersPanelProps) {
  if (isLoading || !workersData) {
    return (
      <div className="p-3 text-center text-xs text-ogmit-text-muted">
        Chargement workers...
      </div>
    );
  }

  const { workers, global_pause, queue_length, global_speed, global_eta_seconds } = workersData;

  // v4.1: Utiliser les valeurs calculées par l'API (ETA global pour tous les fichiers)
  const globalSpeed = global_speed || 0;
  const globalEtaSeconds = global_eta_seconds || 0;

  // Formater l'ETA en format lisible (heures:minutes:secondes ou minutes:secondes)
  const formatGlobalETA = (seconds: number): string => {
    if (seconds <= 0) return '--:--';
    const hours = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    const secs = Math.floor(seconds % 60);
    if (hours > 0) {
      return `${hours}h${mins.toString().padStart(2, '0')}`;
    }
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };

  return (
    <div className="space-y-3">
      {/* Header: Vitesse globale d'encodage */}
      <div className="flex items-center gap-2 text-xs">
        <Zap className="w-4 h-4 text-yellow-400" />
        <span className="text-ogmit-text-muted">Vitesse encodage</span>
        <span className={`font-bold ${globalSpeed > 0 ? 'text-yellow-400' : 'text-ogmit-text-muted'}`}>
          {globalSpeed > 0 ? `${globalSpeed.toFixed(1)}x` : '--'}
        </span>
      </div>

      {/* ETA global estimé (v4.1: calcul backend pour tous les fichiers) */}
      {globalEtaSeconds > 0 && (
        <div className="flex items-center gap-2 text-[10px] text-ogmit-text-muted">
          <Clock className="w-3 h-3" />
          <span>ETA: {formatGlobalETA(globalEtaSeconds)}</span>
        </div>
      )}

      {/* Queue info */}
      {queue_length > 0 && (
        <div className="flex items-center justify-between px-2 py-1.5 bg-cyan-500/10 border border-cyan-500/30 rounded text-xs">
          <span className="text-cyan-400">{queue_length} fichier(s) à traiter</span>
        </div>
      )}

      {/* Pause liste d'attente */}
      {global_pause ? (
        <button
          onClick={onResumeAll}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 rounded text-xs transition-colors"
        >
          <Play className="w-3 h-3" />
          Reprendre la liste d'attente
        </button>
      ) : (
        <button
          onClick={onPauseAll}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-yellow-500/20 hover:bg-yellow-500/30 text-yellow-400 rounded text-xs transition-colors"
        >
          <PauseCircle className="w-3 h-3" />
          Pause liste d'attente
        </button>
      )}

      {global_pause && (
        <div className="flex items-center gap-1 text-[10px] text-yellow-400">
          <Pause className="w-3 h-3" />
          Liste d'attente en pause
        </div>
      )}

      {/* Liste des workers */}
      <div className="space-y-2">
        {workers.map((worker) => (
          <WorkerCard
            key={worker.id}
            worker={worker}
            onPause={() => onPauseWorker(worker.id)}
            onResume={() => onResumeWorker(worker.id)}
            onStop={onStopWorker ? () => onStopWorker(worker.id) : undefined}
            onEnable={onEnableWorker ? () => onEnableWorker(worker.id) : undefined}
          />
        ))}
      </div>
    </div>
  );
}
