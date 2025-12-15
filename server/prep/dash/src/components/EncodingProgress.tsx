// Composant de progression d'encodage FFmpeg
//
// Affiche:
// 1. Barre globale: progression sur l'ensemble des fichiers de la tâche
// 2. Barre fichier: progression du fichier en cours avec ETA et vitesse
//
// Usage dans TaskCard:
// - Barre globale dans le header (toujours visible)
// - Barre fichier dans la section dépliée (détails)

import { Clock, Zap, Film } from 'lucide-react';
import type { EncodingProgress as EncodingProgressType, PrepTask } from '../types/api';
import { formatETA, formatSpeed, calculateGlobalProgress, estimateGlobalETA } from '../types/api';

// =============================================================================
// Barre de progression simple (réutilisable)
// =============================================================================

interface ProgressBarProps {
  percent: number;
  color?: 'blue' | 'green' | 'yellow';
  size?: 'sm' | 'md';
  animated?: boolean;
}

const BAR_COLORS = {
  blue: 'bg-blue-500',
  green: 'bg-emerald-500',
  yellow: 'bg-yellow-500',
};

function ProgressBarSimple({ percent, color = 'blue', size = 'sm', animated = false }: ProgressBarProps) {
  const heightClass = size === 'sm' ? 'h-1.5' : 'h-2.5';
  const safePercent = Math.min(100, Math.max(0, percent));

  return (
    <div className={`w-full ${heightClass} bg-ogmit-border rounded-full overflow-hidden`}>
      <div
        className={`${heightClass} ${BAR_COLORS[color]} transition-all duration-500 rounded-full ${
          animated ? 'animate-pulse' : ''
        }`}
        style={{ width: `${safePercent}%` }}
      />
    </div>
  );
}

// =============================================================================
// Barre de progression globale (header de la tâche)
// =============================================================================

interface GlobalProgressProps {
  task: PrepTask;
  encodingProgress: EncodingProgressType | null;
}

/**
 * Barre de progression globale pour le header de la tâche.
 * Affiche: [====----] 45% (3/7) - ETA 12:34 + compteur erreurs
 *
 * IMPORTANT: La progression est basée sur TOUS les fichiers traités (succès + erreurs)
 * pour montrer l'avancement même quand il n'y a que des erreurs.
 */
export function GlobalProgress({ task, encodingProgress }: GlobalProgressProps) {
  const totalFiles = task.rush_count || 0;
  const successFiles = task.proxy_success || 0;
  const errorFiles = task.proxy_error || 0;

  // Fichiers traités = succès + erreurs (pour montrer la progression même en cas d'erreurs)
  const processedFiles = successFiles + errorFiles;
  const currentFilePercent = encodingProgress?.progress_percent || 0;

  // Calculer la progression globale basée sur TOUS les fichiers traités
  const globalPercent = calculateGlobalProgress(processedFiles, totalFiles, currentFilePercent);

  // Estimer l'ETA global (basé sur les succès uniquement car les erreurs sont rapides)
  const avgDurationMs = encodingProgress?.source_duration_ms || 60000;
  const currentSpeed = encodingProgress?.encoding_speed || 1;
  const currentFileEta = encodingProgress?.progress_eta_seconds || 0;
  const globalEta = estimateGlobalETA(successFiles, totalFiles, avgDurationMs, currentSpeed, currentFileEta);

  // Ne rien afficher si pas de fichiers ou pas en cours d'encodage
  if (totalFiles === 0 || task.status !== 'PROXYING') {
    return null;
  }

  // Déterminer la couleur de la barre selon le ratio d'erreurs
  const errorRatio = processedFiles > 0 ? errorFiles / processedFiles : 0;
  const barColor = errorRatio > 0.5 ? 'yellow' : errorRatio > 0 ? 'blue' : 'green';

  return (
    <div className="w-full space-y-1">
      <div className="flex items-center justify-between text-xs text-ogmit-text-muted">
        <span className="flex items-center gap-2">
          <span className="flex items-center gap-1">
            <Film className="w-3 h-3" />
            <span>{processedFiles}/{totalFiles}</span>
          </span>
          {/* Afficher succès et erreurs séparément */}
          {successFiles > 0 && (
            <span className="text-emerald-400">{successFiles} ✓</span>
          )}
          {errorFiles > 0 && (
            <span className="text-red-400 font-medium">{errorFiles} ✗</span>
          )}
        </span>
        <span className="flex items-center gap-2">
          <span>{Math.round(globalPercent)}%</span>
          {globalEta > 0 && errorRatio < 1 && (
            <span className="flex items-center gap-0.5 text-cyan-400">
              <Clock className="w-3 h-3" />
              {formatETA(globalEta)}
            </span>
          )}
        </span>
      </div>
      <ProgressBarSimple percent={globalPercent} color={barColor} size="sm" />
    </div>
  );
}

// =============================================================================
// Barre de progression du fichier en cours (section détails)
// =============================================================================

interface FileProgressProps {
  encodingProgress: EncodingProgressType;
}

/**
 * Barre de progression du fichier en cours.
 * Affiche: filename.MP4 [====----] 67% - ETA 2:34 - 1.8x
 */
export function FileProgress({ encodingProgress }: FileProgressProps) {
  const { current_file, progress_percent, progress_eta_seconds, encoding_speed } = encodingProgress;

  const filename = current_file || 'Encodage en cours...';
  // Tronquer le nom de fichier si trop long
  const displayName = filename.length > 40 ? `...${filename.slice(-37)}` : filename;

  return (
    <div className="w-full space-y-1.5 bg-ogmit-card-hover/30 rounded-lg p-2">
      {/* Nom du fichier */}
      <div className="flex items-center justify-between">
        <span className="text-xs text-ogmit-text-muted truncate" title={filename}>
          {displayName}
        </span>
        <span className="text-xs font-medium text-blue-400">{Math.round(progress_percent)}%</span>
      </div>

      {/* Barre de progression */}
      <ProgressBarSimple percent={progress_percent} color="blue" size="md" animated />

      {/* Stats: ETA et vitesse */}
      <div className="flex items-center justify-between text-xs text-ogmit-text-muted">
        <span className="flex items-center gap-1">
          <Clock className="w-3 h-3" />
          <span>ETA: {formatETA(progress_eta_seconds)}</span>
        </span>
        <span className="flex items-center gap-1 text-yellow-400">
          <Zap className="w-3 h-3" />
          <span>{formatSpeed(encoding_speed)}</span>
        </span>
      </div>
    </div>
  );
}

// =============================================================================
// Composant combiné (pour section détails dépliée)
// =============================================================================

interface EncodingProgressProps {
  task: PrepTask;
  encodingProgress: EncodingProgressType | null;
  showGlobal?: boolean;
  showFile?: boolean;
}

/**
 * Composant combiné affichant progression globale et fichier.
 * Utilisé dans la section détails dépliée de TaskCard.
 */
export function EncodingProgressSection({
  task,
  encodingProgress,
  showGlobal = true,
  showFile = true,
}: EncodingProgressProps) {
  // Ne rien afficher si pas en cours d'encodage
  if (task.status !== 'PROXYING' && task.status !== 'PAUSED_MID_TRANSCODE') {
    return null;
  }

  const totalFiles = task.rush_count || 0;
  if (totalFiles === 0) {
    return null;
  }

  return (
    <div className="space-y-3">
      {/* Progression globale */}
      {showGlobal && <GlobalProgress task={task} encodingProgress={encodingProgress} />}

      {/* Progression fichier en cours */}
      {showFile && encodingProgress && (
        <div className="mt-2">
          <div className="text-xs text-ogmit-text-muted mb-1">Fichier en cours :</div>
          <FileProgress encodingProgress={encodingProgress} />
        </div>
      )}

      {/* Message si pas de données de progression */}
      {showFile && !encodingProgress && task.status === 'PROXYING' && (
        <div className="text-xs text-ogmit-text-muted italic">
          En attente des données de progression...
        </div>
      )}

      {/* Message si en pause */}
      {task.status === 'PAUSED_MID_TRANSCODE' && (
        <div className="text-xs text-yellow-400 flex items-center gap-1">
          <span className="w-2 h-2 bg-yellow-400 rounded-full animate-pulse" />
          FFmpeg en pause - Cliquez sur "Reprendre" pour continuer
        </div>
      )}
    </div>
  );
}

export default EncodingProgressSection;
