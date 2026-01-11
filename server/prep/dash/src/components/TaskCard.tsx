// Carte de tâche avec workflow manuel/semi-auto/full-auto
import { useState, useEffect } from 'react';
import { ChevronDown, ChevronUp, Play, Pause, RotateCcw, Archive, User, Camera, Calendar, FileVideo, AlertCircle, Square, Zap, Check, Clock, XCircle, Loader2, FolderOpen, ArrowUp, ArrowDown } from 'lucide-react';
import { StatusBadge } from './StatusBadge';
import { StepProgress } from './StepProgress';
import { ProgressBar } from './ProgressBar';
import { GlobalProgress, EncodingProgressSection } from './EncodingProgress';
import type { PrepTask, EncodingProgress, RushStatus, Priority } from '../types/api';
import { formatBytes, formatDateShort, getNextStep, isRunningStatus, isCompletedStatus, getStepLabel, isPausedMidTranscode, PRIORITY_COLORS, PRIORITY_LABELS } from '../types/api';
import type { PipelineMode } from '../services/api';
import { fetchTaskFiles, fetchTaskProxies, updateTaskPriorityOffset } from '../services/api';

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
  onPriorityChange?: () => void;  // v4.1: Callback quand priorité change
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
  // onDelete - removed (button was for testing only)
  onPauseFFmpeg,
  onResumeFFmpeg,
  onKillTask,
  onPriorityChange,
}: TaskCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [priorityLoading, setPriorityLoading] = useState(false);

  // Type local pour fichier avec statut proxy
  interface FileWithProxy {
    id: number;
    filename: string;
    proxy_status: RushStatus;
    proxy_error?: string;
  }
  const [files, setFiles] = useState<FileWithProxy[]>([]);
  const [filesLoading, setFilesLoading] = useState(false);

  // Charger les fichiers quand on ouvre les détails
  // v1.1.0: Ajout cleanup flag isMounted pour éviter memory leak
  useEffect(() => {
    let isMounted = true;

    if (expanded && files.length === 0 && !filesLoading) {
      setFilesLoading(true);

      // Charger fichiers et proxies en parallèle
      Promise.all([
        fetchTaskFiles(task.id),
        fetchTaskProxies(task.id).catch(() => ({ proxies: [], total: 0 }))
      ])
        .then(([filesResult, proxiesResult]) => {
          if (!isMounted) return;

          // Créer un map des proxies par file_id
          const proxyMap = new Map<number, { status: string }>();
          proxiesResult.proxies.forEach(p => {
            proxyMap.set(p.file_id, { status: p.status });
          });

          // Filtrer les VIDEO_MASTER et ajouter le statut proxy
          const rushFiles = filesResult.files
            .filter(f => f.classification === 'VIDEO_MASTER')
            .map(f => {
              const proxy = proxyMap.get(f.id);
              let proxyStatus: RushStatus = 'PENDING';
              if (proxy) {
                // Mapper les statuts: DONE -> SUCCESS, FAILED -> ERROR, etc.
                if (proxy.status === 'DONE') proxyStatus = 'SUCCESS';
                else if (proxy.status === 'FAILED') proxyStatus = 'ERROR';
                else if (proxy.status === 'GENERATING') proxyStatus = 'PROCESSING';
                else if (proxy.status === 'PENDING') proxyStatus = 'PENDING';
                else if (proxy.status === 'SKIPPED') proxyStatus = 'SKIPPED';
              }
              return {
                id: f.id,
                filename: f.filename,
                proxy_status: proxyStatus,
              };
            });

          setFiles(rushFiles);
        })
        .catch(err => {
          if (!isMounted) return;
          console.error('Erreur chargement fichiers:', err);
        })
        .finally(() => {
          if (isMounted) setFilesLoading(false);
        });
    }

    return () => {
      isMounted = false;
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [expanded, task.id]);  // Retirer files.length et filesLoading pour éviter les re-renders inutiles

  // Déterminer le prochain step (null si proxy mais pas de rushes)
  const rawNextStep = getNextStep(task.status);
  const hasRushes = (task.rush_count ?? 0) > 0;
  const nextStep = rawNextStep === 'proxy' && !hasRushes ? null : rawNextStep;

  const isRunning = isRunningStatus(task.status);
  const isCompleted = isCompletedStatus(task.status);
  const isPaused = task.status === 'PAUSED';
  const isFFmpegPaused = isPausedMidTranscode(task.status);
  const isProxying = task.status === 'PROXYING';
  // v4.1: Inclure DONE_WITH_ERRORS (nom backend) en plus de COMPLETED_WITH_ERRORS (ancien nom)
  const hasError = task.status === 'ERROR' || task.status === 'COMPLETED_WITH_ERRORS' || task.status === 'DONE_WITH_ERRORS';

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

  // v4.1: Ajuster priorité (+1 ou -1)
  const handlePriorityChange = async (delta: number, e: React.MouseEvent) => {
    e.stopPropagation(); // Empêcher l'expansion de la carte
    if (priorityLoading) return;

    setPriorityLoading(true);
    try {
      await updateTaskPriorityOffset(task.id, delta);
      onPriorityChange?.();
    } catch (error) {
      console.error('Erreur changement priorité:', error);
    } finally {
      setPriorityLoading(false);
    }
  };

  // v4.1: Priorité actuelle (avec fallback)
  const currentPriority = (task.calculated_priority ?? 2) as Priority;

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

            {/* v4.1: Pastille priorité avec boutons up/down */}
            <div className="flex items-center gap-1">
              <button
                onClick={(e) => handlePriorityChange(-1, e)}
                disabled={currentPriority <= 0 || priorityLoading}
                className="p-0.5 rounded hover:bg-gray-200 disabled:opacity-30 disabled:cursor-not-allowed"
                title="Diminuer priorité"
              >
                <ArrowDown className="w-3 h-3 text-gray-500" />
              </button>
              <span
                className={`px-2 py-0.5 text-xs font-medium rounded ${PRIORITY_COLORS[currentPriority]}`}
                title={`Priorité: ${PRIORITY_LABELS[currentPriority]}${task.is_guest ? ' (invité)' : ''}`}
              >
                {currentPriority}
              </span>
              <button
                onClick={(e) => handlePriorityChange(1, e)}
                disabled={currentPriority >= 5 || priorityLoading}
                className="p-0.5 rounded hover:bg-gray-200 disabled:opacity-30 disabled:cursor-not-allowed"
                title="Augmenter priorité"
              >
                <ArrowUp className="w-3 h-3 text-gray-500" />
              </button>
            </div>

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
            {/* v1.1.0: Ajout aria-label pour accessibilité */}
            {pipelineMode === 'SEMI_AUTO' && canProcess && !isRunning && !isPaused && (
              <button
                onClick={(e) => { e.stopPropagation(); onProcess(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-500 hover:bg-blue-600 text-white rounded text-sm transition-colors"
                aria-label={`Traiter la tâche ${task.id}`}
              >
                <Play className="w-3 h-3" aria-hidden="true" />
                Traiter
              </button>
            )}

            {/* Mode MANUAL : boutons Scan/Proxy séparés (comportement existant) */}
            {pipelineMode === 'MANUAL' && nextStep && !isRunning && !isPaused && (
              <button
                onClick={(e) => { e.stopPropagation(); handleNextStep(); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-ogmit-accent hover:bg-ogmit-accent-hover text-white rounded text-sm transition-colors"
                aria-label={`${getStepLabel(nextStep)} pour ${task.id}`}
              >
                <Play className="w-3 h-3" aria-hidden="true" />
                {getStepLabel(nextStep)}
              </button>
            )}

            {/* Bouton Pause FFmpeg (SIGSTOP) - pendant PROXYING */}
            {isProxying && onPauseFFmpeg && (
              <button
                onClick={(e) => { e.stopPropagation(); onPauseFFmpeg(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-yellow-500/20 hover:bg-yellow-500/30 text-yellow-400 rounded text-sm transition-colors"
                title="Geler FFmpeg (SIGSTOP) - reprise possible"
                aria-label="Mettre en pause le transcodage"
              >
                <Pause className="w-3 h-3" aria-hidden="true" />
                Pause
              </button>
            )}

            {/* Bouton Resume FFmpeg (SIGCONT) - pendant PAUSED_MID_TRANSCODE */}
            {isFFmpegPaused && onResumeFFmpeg && (
              <button
                onClick={(e) => { e.stopPropagation(); onResumeFFmpeg(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-400 rounded text-sm transition-colors"
                title="Reprendre FFmpeg (SIGCONT)"
                aria-label="Reprendre le transcodage"
              >
                <Play className="w-3 h-3" aria-hidden="true" />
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

            {/* Bouton relancer pour tâches en erreur */}
            {hasError && (
              <button
                onClick={(e) => { e.stopPropagation(); onProcess(task.id); }}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-500/20 hover:bg-blue-500/30 text-blue-400 rounded text-sm transition-colors"
                title="Relancer la tâche (scan ou proxy selon l'état)"
              >
                <RotateCcw className="w-3 h-3" />
                Relancer
              </button>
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
                <span className="flex items-center gap-1 text-yellow-400">
                  <Zap className="w-3 h-3" />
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
        <div className="border-t border-ogmit-border p-4 bg-ogmit-bg/50 space-y-4">
          {/* Section Erreurs (si présentes) */}
          {(task.scan_error_message || task.proxy_error_message) && (
            <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-3 space-y-2">
              {task.scan_error_message && (
                <div className="flex items-start gap-2 text-red-400">
                  <XCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
                  <div>
                    <span className="font-medium text-sm">Erreur Scan :</span>
                    <p className="text-xs mt-0.5">{task.scan_error_message}</p>
                  </div>
                </div>
              )}
              {task.proxy_error_message && (
                <div className="flex items-start gap-2 text-red-400">
                  <XCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
                  <div>
                    <span className="font-medium text-sm">Erreur Proxy :</span>
                    <p className="text-xs mt-0.5">{task.proxy_error_message}</p>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Progression d'encodage détaillée (PROXYING ou PAUSED_MID_TRANSCODE) */}
          {(isProxying || isFFmpegPaused) && (
            <div>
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
            <div>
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
          <div>
            <h4 className="text-sm font-medium text-ogmit-text mb-2">Progression workflow</h4>
            <StepProgress status={task.status} />
          </div>

          {/* Liste des fichiers rushes (après scan) */}
          {(task.rush_count ?? 0) > 0 && (
            <div>
              <h4 className="text-sm font-medium text-ogmit-text mb-2 flex items-center gap-2">
                <FileVideo className="w-4 h-4" />
                Fichiers rushes ({task.rush_count})
              </h4>
              {filesLoading ? (
                <div className="flex items-center gap-2 text-xs text-ogmit-text-muted py-2">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Chargement...
                </div>
              ) : files.length > 0 ? (
                <div className="max-h-48 overflow-y-auto space-y-1 text-xs">
                  {files.map((file) => (
                    <div
                      key={file.id}
                      className="flex items-center gap-2 py-1 px-2 rounded hover:bg-ogmit-card-hover"
                    >
                      {/* Icône selon statut proxy */}
                      {file.proxy_status === 'SUCCESS' && (
                        <Check className="w-3.5 h-3.5 text-emerald-400 flex-shrink-0" />
                      )}
                      {file.proxy_status === 'PROCESSING' && (
                        <Loader2 className="w-3.5 h-3.5 text-blue-400 animate-spin flex-shrink-0" />
                      )}
                      {file.proxy_status === 'QUEUED' && (
                        <Clock className="w-3.5 h-3.5 text-cyan-400 flex-shrink-0" />
                      )}
                      {file.proxy_status === 'PENDING' && (
                        <Clock className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
                      )}
                      {file.proxy_status === 'ERROR' && (
                        <XCircle className="w-3.5 h-3.5 text-red-400 flex-shrink-0" />
                      )}
                      {file.proxy_status === 'SKIPPED' && (
                        <Check className="w-3.5 h-3.5 text-gray-500 flex-shrink-0" />
                      )}

                      {/* Nom du fichier */}
                      <span className={`font-mono truncate ${
                        file.proxy_status === 'ERROR' ? 'text-red-400' :
                        file.proxy_status === 'SUCCESS' ? 'text-ogmit-text' :
                        'text-ogmit-text-muted'
                      }`}>
                        {file.filename}
                      </span>

                      {/* Message d'erreur si présent */}
                      {file.proxy_status === 'ERROR' && file.proxy_error && (
                        <span className="text-red-400/70 truncate ml-1">
                          ({file.proxy_error})
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-ogmit-text-muted py-2">
                  Aucun fichier disponible
                </div>
              )}
            </div>
          )}

          {/* Infos source - affiche à partir de RUSHES/ */}
          <div className="text-xs text-ogmit-text-muted flex items-center gap-2">
            <FolderOpen className="w-3.5 h-3.5 flex-shrink-0" />
            <span className="font-mono truncate">
              {task.source_path.includes('/RUSHES/')
                ? task.source_path.split('/RUSHES/')[1]
                  ? 'RUSHES/' + task.source_path.split('/RUSHES/')[1]
                  : task.source_path
                : task.source_path}
            </span>
          </div>

        </div>
      )}
    </div>
  );
}
