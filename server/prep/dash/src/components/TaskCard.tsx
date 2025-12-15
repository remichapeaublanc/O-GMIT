// Carte de tâche avec workflow manuel/semi-auto/full-auto
import { useState } from 'react';
import { ChevronDown, ChevronUp, Play, Pause, RotateCcw, Archive, Trash2, User, Camera, Calendar, FileVideo, AlertCircle, Square, Zap } from 'lucide-react';
import { StatusBadge } from './StatusBadge';
import { StepProgress } from './StepProgress';
import { ProgressBar } from './ProgressBar';
import { GlobalProgress, EncodingProgressSection } from './EncodingProgress';
import type { PrepTask, EncodingProgress } from '../types/api';
import { formatBytes, formatDateShort, getNextStep, isRunningStatus, isCompletedStatus, getStepLabel, isPausedMidTranscode } from '../types/api';
import type { PipelineMode } from '../services/api';

interface TaskCardProps {
  task: PrepTask;
  pipelineMode: PipelineMode;
  encodingProgress?: EncodingProgress | null;  // Progression FFmpeg en temps réel
  onStartScan: (taskId: string) => void;
  onStartProxy: (taskId: string) => void;
  onProcess: (taskId: string) => void;  // Pour mode SEMI_AUTO
  onPause: (taskId: string) => void;
  onResume: (taskId: string) => void;
  onArchive: (taskId: string) => void;
  onDelete: (taskId: string) => void;
  onPauseFFmpeg?: (taskId: string) => void;
  onResumeFFmpeg?: (taskId: string) => void;
  onKillTask?: (taskId: string) => void;
}

export function TaskCard({
  task,
  pipelineMode,
  encodingProgress,
  onStartScan,
  onStartProxy,
  onProcess,
  onPause,
  onResume,
  onArchive,
  onDelete,
  onPauseFFmpeg,
  onResumeFFmpeg,
  onKillTask,
}: TaskCardProps) {
  const [expanded, setExpanded] = useState(false);

  // Déterminer le prochain step (null si proxy mais pas de rushes)
  const rawNextStep = getNextStep(task.status);
  const hasRushes = (task.rush_count ?? 0) > 0;
  const nextStep = rawNextStep === 'proxy' && !hasRushes ? null : rawNextStep;

  const isRunning = isRunningStatus(task.status);
  const isCompleted = isCompletedStatus(task.status);
  const isPaused = task.status === 'PAUSED';
  const isFFmpegPaused = isPausedMidTranscode(task.status);
  const isProxying = task.status === 'PROXYING';
  const hasError = task.status === 'ERROR' || task.status === 'COMPLETED_WITH_ERRORS';

  // Avertissement si pas de rushes après scan
  const noRushesWarning = task.status === 'EXTRACTED' && !hasRushes;

  // Peut-on traiter cette tâche? (pour mode SEMI_AUTO)
  // READY = tâche importée prête pour scan
  // SCANNED = scan terminé, prête pour proxy
  const canProcess = task.status === 'READY' || task.status === 'SYNCED' || task.status === 'SCANNED';

  // Action pour le prochain step (workflow manuel v2: scan → proxy)
  const handleNextStep = () => {
    switch (nextStep) {
      case 'scan': onStartScan(task.id); break;
      case 'proxy': onStartProxy(task.id); break;
    }
  };

  return (
    <div className={`bg-ogmit-card border rounded-lg overflow-hidden transition-colors ${hasError ? 'border-red-500/30' : 'border-ogmit-border'}`}>
      {/* Header compact - 2 lignes */}
      <div
        className="px-4 py-3 cursor-pointer hover:bg-ogmit-card-hover transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        {/* LIGNE 1 : Statut + Métadonnées + Steps + Boutons */}
        <div className="flex items-center justify-between gap-3">
          {/* Partie gauche : Infos */}
          <div className="flex items-center gap-3 flex-wrap min-w-0">
            <StatusBadge status={task.status} />

            {/* Step Progress compact sans Sync ni connecteurs */}
            <StepProgress status={task.status} compact hideSync hideConnectors />

            <span className="text-xs text-ogmit-text-muted">
              {formatDateShort(task.created_at)}
            </span>

            {task.operator_name && (
              <span className="flex items-center gap-1 text-xs text-ogmit-text-muted">
                <User className="w-3 h-3" />
                {task.operator_name}
              </span>
            )}

            {task.camera_name && (
              <span className="flex items-center gap-1 text-xs text-ogmit-text-muted">
                <Camera className="w-3 h-3" />
                {task.camera_name}
              </span>
            )}

            {task.shoot_date && (
              <span className="flex items-center gap-1 text-xs text-ogmit-text-muted">
                <Calendar className="w-3 h-3" />
                {task.shoot_date}
              </span>
            )}
          </div>

          {/* Partie droite : Boutons + Chevron */}
          <div className="flex items-center gap-2">
            {/* Mode FULL_AUTO : pas de boutons d'action (indicateur) */}
            {pipelineMode === 'FULL_AUTO' && !isRunning && !isCompleted && !hasError && (
              <span className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-500/10 text-emerald-400 rounded text-xs">
                <Zap className="w-3 h-3" />
                Auto
              </span>
            )}

            {/* Mode SEMI_AUTO : bouton "Traiter" unique */}
            {pipelineMode === 'SEMI_AUTO' && canProcess && !isRunning && !isPaused && (
              <button
                onClick={(e) => { e.stopPropagation(); onProcess(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-500 hover:bg-blue-600 text-white rounded text-sm transition-colors"
              >
                <Play className="w-3 h-3" />
                Traiter
              </button>
            )}

            {/* Mode MANUAL : boutons Scan/Proxy séparés (comportement existant) */}
            {pipelineMode === 'MANUAL' && nextStep && !isRunning && !isPaused && (
              <button
                onClick={(e) => { e.stopPropagation(); handleNextStep(); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-ogmit-accent hover:bg-ogmit-accent-hover text-white rounded text-sm transition-colors"
              >
                <Play className="w-3 h-3" />
                {getStepLabel(nextStep)}
              </button>
            )}

            {/* Bouton Pause FFmpeg (SIGSTOP) - pendant PROXYING */}
            {isProxying && onPauseFFmpeg && (
              <button
                onClick={(e) => { e.stopPropagation(); onPauseFFmpeg(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-yellow-500/20 hover:bg-yellow-500/30 text-yellow-400 rounded text-sm transition-colors"
                title="Geler FFmpeg (SIGSTOP) - reprise possible"
              >
                <Pause className="w-3 h-3" />
                Pause
              </button>
            )}

            {/* Bouton Resume FFmpeg (SIGCONT) - pendant PAUSED_MID_TRANSCODE */}
            {isFFmpegPaused && onResumeFFmpeg && (
              <button
                onClick={(e) => { e.stopPropagation(); onResumeFFmpeg(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 rounded text-sm transition-colors"
                title="Reprendre FFmpeg (SIGCONT)"
              >
                <Play className="w-3 h-3" />
                Reprendre
              </button>
            )}

            {/* Bouton Kill Task - pendant PROXYING ou PAUSED_MID_TRANSCODE */}
            {(isProxying || isFFmpegPaused) && onKillTask && (
              <button
                onClick={(e) => { e.stopPropagation(); onKillTask(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-red-500/20 hover:bg-red-500/30 text-red-400 rounded text-sm transition-colors"
                title="Arrêter la tâche - passera en ERROR"
              >
                <Square className="w-3 h-3" />
                Arrêter
              </button>
            )}

            {/* Bouton pause queue (ancien comportement) - pour scan/extract */}
            {isRunning && !isProxying && (
              <button
                onClick={(e) => { e.stopPropagation(); onPause(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-yellow-500/20 hover:bg-yellow-500/30 text-yellow-400 rounded text-sm transition-colors"
              >
                <Pause className="w-3 h-3" />
                Pause
              </button>
            )}

            {/* Bouton reprendre (pause queue) */}
            {isPaused && (
              <button
                onClick={(e) => { e.stopPropagation(); onResume(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 rounded text-sm transition-colors"
              >
                <RotateCcw className="w-3 h-3" />
                Reprendre
              </button>
            )}

            {/* Bouton archiver */}
            {isCompleted && (
              <button
                onClick={(e) => { e.stopPropagation(); onArchive(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-gray-500/20 hover:bg-gray-500/30 text-gray-400 rounded text-sm transition-colors"
              >
                <Archive className="w-3 h-3" />
                Archiver
              </button>
            )}

            {/* Boutons pour tâches en erreur : Relancer + Supprimer */}
            {hasError && (
              <>
                <button
                  onClick={(e) => { e.stopPropagation(); onProcess(task.id); }}
                  className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-500/20 hover:bg-blue-500/30 text-blue-400 rounded text-sm transition-colors"
                  title="Relancer la tâche (scan ou proxy selon l'état)"
                >
                  <RotateCcw className="w-3 h-3" />
                  Relancer
                </button>
                <button
                  onClick={(e) => { e.stopPropagation(); if (confirm('Supprimer définitivement cette tâche ?')) onDelete(task.id); }}
                  className="flex items-center gap-1.5 px-3 py-1.5 bg-red-500/20 hover:bg-red-500/30 text-red-400 rounded text-sm transition-colors"
                  title="Supprimer définitivement cette tâche"
                >
                  <Trash2 className="w-3 h-3" />
                  Supprimer
                </button>
              </>
            )}

            {/* Chevron */}
            <button className="p-1 text-ogmit-text-muted hover:text-ogmit-text transition-colors">
              {expanded ? <ChevronUp className="w-5 h-5" /> : <ChevronDown className="w-5 h-5" />}
            </button>
          </div>
        </div>

        {/* LIGNE 2 : Stats + Progression + Erreurs */}
        <div className="flex items-center gap-3 mt-2 text-xs text-ogmit-text-muted flex-wrap">
          {/* Fichiers attendus + Taille (toujours visible) */}
          {(task.expected_files ?? 0) > 0 && (
            <span className="flex items-center gap-1">
              <FileVideo className="w-3 h-3" />
              {task.expected_files} attendus
              {(task.expected_size ?? 0) > 0 && ` (${formatBytes(task.expected_size)})`}
            </span>
          )}

          {/* Détail par catégorie (après scan) */}
          {(task.total_files ?? 0) > 0 && (
            <span className="text-ogmit-text-muted/80">
              • {[
                task.rush_count ? `${task.rush_count} rushes` : null,
                task.audio_count ? `${task.audio_count} audios` : null,
                task.photo_count ? `${task.photo_count} photos` : null,
                ((task.video_proxy_count ?? 0) + (task.symbiote_count ?? 0) + (task.parasite_count ?? 0) + (task.unknown_count ?? 0)) > 0
                  ? `${(task.video_proxy_count ?? 0) + (task.symbiote_count ?? 0) + (task.parasite_count ?? 0) + (task.unknown_count ?? 0)} divers`
                  : null,
              ].filter(Boolean).join(', ')}
            </span>
          )}

          {/* Compteur proxies (après scan, quand on a des rushes) */}
          {(task.rush_count ?? 0) > 0 && (
            <span className={`${(task.proxy_success ?? 0) === task.rush_count ? 'text-emerald-400' : ''}`}>
              • {task.proxy_success ?? 0}/{task.rush_count} proxies
              {(task.proxy_error ?? 0) > 0 && <span className="text-red-400 ml-1">({task.proxy_error} err)</span>}
            </span>
          )}

          {/* Barre de progression + Vitesse (pendant PROXYING) */}
          {(task.status === 'PROXYING' || task.status === 'PAUSED_MID_TRANSCODE') && (task.rush_count ?? 0) > 0 && (
            <>
              <div className="flex-1 min-w-[100px] max-w-[200px]">
                <GlobalProgress task={task} encodingProgress={encodingProgress ?? null} />
              </div>
              {encodingProgress && encodingProgress.encoding_speed > 0 && (
                <span className="text-blue-400">
                  {encodingProgress.encoding_speed.toFixed(1)}x
                </span>
              )}
            </>
          )}

          {/* Message d'erreur */}
          {task.error_message && (
            <span className="flex items-center gap-1 text-red-400">
              <AlertCircle className="w-3 h-3 flex-shrink-0" />
              <span className="truncate max-w-[300px]">{task.error_message}</span>
            </span>
          )}

          {/* Avertissement si pas de rushes après scan */}
          {noRushesWarning && (
            <span className="flex items-center gap-1 text-orange-400">
              <AlertCircle className="w-3 h-3 flex-shrink-0" />
              Aucun rush vidéo
            </span>
          )}
        </div>
      </div>

      {/* Détails expandables */}
      {expanded && (
        <div className="border-t border-ogmit-border p-4 bg-ogmit-bg/50">
          {/* Progression d'encodage détaillée (PROXYING ou PAUSED_MID_TRANSCODE) */}
          {(isProxying || isFFmpegPaused) && (
            <div className="mb-4">
              <h4 className="text-sm font-medium text-ogmit-text mb-2">Encodage en cours</h4>
              <EncodingProgressSection
                task={task}
                encodingProgress={encodingProgress ?? null}
                showGlobal={false}
                showFile={true}
              />
            </div>
          )}

          {/* Progression scan/autre (hors PROXYING) */}
          {isRunning && !isProxying && task.current_file && (
            <div className="mb-4">
              <div className="text-xs text-ogmit-text-muted mb-2">
                En cours : {task.current_file}
              </div>
              {task.rush_count && task.proxy_success !== undefined && (
                <ProgressBar
                  current={task.proxy_success}
                  total={task.rush_count}
                  color="blue"
                />
              )}
            </div>
          )}

          {/* Step Progress détaillé */}
          <div className="mb-4">
            <h4 className="text-sm font-medium text-ogmit-text mb-2">Progression workflow</h4>
            <StepProgress status={task.status} />
          </div>

          {/* Infos source */}
          <div className="text-xs text-ogmit-text-muted space-y-1">
            <div>
              <span className="font-medium">Source :</span>{' '}
              <span className="font-mono">{task.source_path}</span>
            </div>
            {task.job_id && (
              <div>
                <span className="font-medium">Job B1 :</span>{' '}
                <span className="font-mono">{task.job_id}</span>
              </div>
            )}
            <div>
              <span className="font-medium">Type :</span> {task.source_type}
            </div>
          </div>

        </div>
      )}
    </div>
  );
}
