// Carte d'affichage d'un job - v12.9.0: Affichage statut B2 (proxies)
import { useState, useEffect, useRef } from 'react';
import type { Job } from '../types/api';
import { formatBytes, formatDate, isRunningStatus, isErrorStatus, isSuccessStatus, displayPath } from '../types/api';
import { cleanAgentName } from '../utils/agent';
import { StatusBadge } from './StatusBadge';
import { ProgressBar } from './ProgressBar';
import { pauseJob, resumeJob, cancelJob, archiveJob, unarchiveJob, updateJobStatus, blockDevice, unblockDevice } from '../services/api';
import { useToast } from '../contexts/ToastContext';
import {
  Pause,
  Play,
  X,
  ChevronDown,
  ChevronUp,
  HardDrive,
  User,
  Camera,
  Calendar,
  Folder,
  Archive,
  ArchiveRestore,
  Trash2,
  Edit3,
  RefreshCw,
  Globe,
  Monitor,
  Ban,
  Unlock,
  Film,
} from 'lucide-react';

interface JobCardProps {
  job: Job;
  isDeviceBlocked?: boolean;  // v11.5.3
  onAction?: () => void;
  inHistory?: boolean;
  onEditMetadata?: (job: Job) => void;
  onArchiveConfirm?: (job: Job, action: 'archive' | 'delete') => void;
  onDeleteConfirm?: (job: Job) => void;
}

// Statuts d'erreur (pour confirmation archivage)
const ERROR_STATUSES = new Set(['FAILED', 'CORRUPTED', 'TRANSFER_ERROR', 'CANCELLED', 'DISCONNECTED']);

// v10.19.6: Ces statuts n'existent plus, mais on garde pour rétrocompat jobs legacy
// Normalement aucun job ne devrait avoir ces statuts après migration
const BLOCKED_STATUSES = new Set(['DELTA_DETECTED', 'DUPLICATE_DETECTED']);

// Statuts transitoires qui peuvent se retrouver bloqués
// v10.19.6: RETRYING et TRANSFER_COMPLETE n'existent plus
const TRANSIENT_STATUSES = new Set(['PAUSING', 'RESUMING', 'CANCELLING', 'VERIFYING_SERVER']);
const TRANSIENT_DELETE_DELAY_MS = 30000; // 30 secondes par défaut pour PAUSING/RESUMING/CANCELLING
const VERIFYING_DELETE_DELAY_MS = 300000; // 5 minutes pour VERIFYING_SERVER

export function JobCard({ job, isDeviceBlocked = false, onAction, inHistory = false, onEditMetadata, onArchiveConfirm, onDeleteConfirm }: JobCardProps) {
  const { showToast } = useToast();
  const [expanded, setExpanded] = useState(!inHistory && !isSuccessStatus(job.status) && job.status !== 'EJECTED');
  const [loading, setLoading] = useState<string | null>(null);
  const [showTransientDelete, setShowTransientDelete] = useState(false);

  // Ref pour tracker quand le job est entré dans un état transitoire
  const transientStartTimeRef = useRef<number | null>(null);

  // Timer pour afficher le bouton supprimer sur les états transitoires bloqués
  const isTransient = TRANSIENT_STATUSES.has(job.status);
  // Timeout variable selon le statut
  const transientDelay = job.status === 'VERIFYING_SERVER' ? VERIFYING_DELETE_DELAY_MS : TRANSIENT_DELETE_DELAY_MS;

  useEffect(() => {
    if (!isTransient) {
      // Reset quand on sort d'un état transitoire
      setShowTransientDelete(false);
      transientStartTimeRef.current = null;
      return;
    }

    // Enregistrer le moment d'entrée dans l'état transitoire (une seule fois)
    if (transientStartTimeRef.current === null) {
      transientStartTimeRef.current = Date.now();
    }

    // Vérifier si on a dépassé le délai
    const elapsed = Date.now() - transientStartTimeRef.current;
    if (elapsed >= transientDelay) {
      setShowTransientDelete(true);
      return;
    }

    // Sinon, programmer un timer pour le temps restant
    const remaining = transientDelay - elapsed;
    const timer = setTimeout(() => {
      setShowTransientDelete(true);
    }, remaining);

    return () => clearTimeout(timer);
  }, [isTransient, job.status, transientDelay]);

  const isRunning = isRunningStatus(job.status);
  const isError = isErrorStatus(job.status);
  const isSuccess = isSuccessStatus(job.status);
  const isPaused = job.status === 'PAUSED';
  const isDisconnected = job.status === 'DISCONNECTED';

  // v10.19.6: Statuts legacy pour rétrocompatibilité temporaire (jobs existants avant migration)
  // Ces statuts n'existent plus - ces variables seront toujours false après migration complète
  const isRetrying = false; // RETRYING supprimé
  const isResumeAvailable = job.status === 'RESUME_AVAILABLE'; // @deprecated - à supprimer après migration
  const isRepairAvailable = job.status === 'REPAIR_AVAILABLE'; // @deprecated - à supprimer après migration
  // v11.2.1: isDelta supprimé (non utilisé)

  // v10.19.5: Carte source disponible via le flag moderne (source_card_available)
  // Les statuts legacy RESUME_AVAILABLE/REPAIR_AVAILABLE sont aussi traités pour rétrocompat
  const hasSourceCardAvailable = job.source_card_available || isResumeAvailable || isRepairAvailable;

  const isBlocked = BLOCKED_STATUSES.has(job.status);
  // Détection agent web: soit source === 'Agent Web', soit drive_mountpoint === 'Agent Web'
  const isWebAgent = job.source === 'Agent Web' || job.drive_mountpoint === 'Agent Web';

  const isArchived = job.archived || false;

  // Exécuter une action
  const handleAction = async (action: () => Promise<unknown>, actionName: string, successMsg?: string) => {
    setLoading(actionName);
    try {
      await action();
      if (successMsg) showToast(successMsg, 'success');
      onAction?.();
    } catch (error) {
      console.error(`Erreur ${actionName}:`, error);
      showToast(`Erreur lors de l'action`, 'error');
    } finally {
      setLoading(null);
    }
  };

  // v12.8.0: Confirmation avant annulation d'un job
  const handleCancelWithConfirm = (e: React.MouseEvent) => {
    e.stopPropagation();
    const jobInfo = `${job.cadreur} - ${job.camera}`;
    const progress = job.progress ? ` (${job.progress}%)` : '';
    if (confirm(`Annuler ce transfert ?\n\n${jobInfo}${progress}\n\nCette action est irréversible.`)) {
      handleAction(() => cancelJob(job.id), 'cancel', 'Annulation envoyée');
    }
  };

  // Gestion archive/delete avec confirmation si nécessaire
  const handleArchive = () => {
    const isErrorJob = ERROR_STATUSES.has(job.status);

    if (isErrorJob && onArchiveConfirm) {
      // Demander confirmation pour les erreurs
      onArchiveConfirm(job, isArchived ? 'delete' : 'archive');
    } else {
      // Archiver directement
      handleAction(
        () => archiveJob(job.id),
        'archive',
        isArchived ? 'Tâche supprimée de l\'interface' : 'Tâche archivée'
      );
    }
  };

  // v11.0.1: Dé-archiver un job (remonter dans Aujourd'hui)
  const handleUnarchive = () => {
    handleAction(
      () => unarchiveJob(job.id),
      'unarchive',
      'Tâche restaurée dans Aujourd\'hui'
    );
  };

  // Extraire le nom de la source (dernière partie du chemin ou drive_mountpoint)
  const getSourceName = (): string => {
    if (job.source) {
      return job.source.split('/').pop() || job.source;
    }
    if (job.drive_mountpoint) {
      return job.drive_mountpoint.split('/').pop() || job.drive_mountpoint;
    }
    return 'Sans nom';
  };
  const sourceName = getSourceName();

  // Obtenir le nom du projet (fallback si vide)
  const getProjectName = (): string => {
    if (job.project_name && job.project_name.trim()) {
      return job.project_name;
    }
    // Essayer d'extraire du destination_path
    // v12.1: Supporte les deux formats /nas/ et /app/mnt_data/
    if (job.destination_path) {
      const match = job.destination_path.match(/(?:\/nas\/|\/app\/mnt_data\/)([^/]+)\//);
      if (match) return match[1];
    }
    return 'Projet par défaut';
  };

  // Obtenir la taille totale (PWA: total_size, macOS: extraire de signature si disponible)
  const getTotalSize = (): number => {
    if (job.total_size && job.total_size > 0) {
      return job.total_size;
    }
    // Pour macOS, la signature contient "taille_hash", ex: "2426289672_3136be3e085b894a"
    if ((job as Job & { signature?: string }).signature) {
      const sig = (job as Job & { signature?: string }).signature!;
      const sizePart = sig.split('_')[0];
      const size = parseInt(sizePart, 10);
      if (!isNaN(size) && size > 0) return size;
    }
    return 0;
  };

  // Obtenir les fichiers transférés (PWA: completed_files, macOS: non disponible)
  const getTransferredFiles = (): number | null => {
    if ((job as Job & { completed_files?: number }).completed_files !== undefined) {
      return (job as Job & { completed_files?: number }).completed_files!;
    }
    if (job.transferred_files !== undefined && job.transferred_files > 0) {
      return job.transferred_files;
    }
    // Pour jobs terminés, on suppose tous les fichiers transférés
    if (isSuccess && job.total_files) {
      return job.total_files;
    }
    return null;
  };

  // Obtenir la taille transférée
  // v11.1.1: Ne PAS faire d'approximation - afficher uniquement la valeur réelle
  // scannée sur le NAS pour garantir l'intégrité des données affichées
  const getTransferredSize = (): number | null => {
    if (job.transferred_size !== undefined && job.transferred_size > 0) {
      return job.transferred_size;
    }
    return null;
  };

  // Déterminer la couleur de la bordure selon le statut
  const getBorderColor = () => {
    if (isRunning) return 'border-l-emerald-500';
    if (isError) return 'border-l-red-500';
    if (isSuccess) return 'border-l-emerald-600';
    if (isPaused) return 'border-l-yellow-500';
    if (isDisconnected) return 'border-l-orange-500';
    if (isResumeAvailable || isRepairAvailable) return 'border-l-yellow-500';
    return 'border-l-blue-500';
  };

  // Calculer la durée du transfert pour les jobs terminés
  const getDuration = (): string | null => {
    if (!isSuccess) return null;
    const start = job.created_at;
    // Utiliser updated_at comme timestamp de fin (toujours disponible)
    const end = (job as Job & { updated_at?: number }).updated_at || job.completed_at || job.created_at;
    if (!start || !end || end <= start) return null;
    const duration = end - start;
    const totalSeconds = Math.floor(duration);
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;
    if (hours > 0) return `${hours}h ${minutes}min`;
    if (minutes > 0) return `${minutes}min ${seconds}s`;
    return `${seconds}s`;
  };

  const totalSize = getTotalSize();
  const transferredFiles = getTransferredFiles();
  const transferredSize = getTransferredSize();

  return (
    <div
      className={`
        bg-ogmit-card rounded-lg border border-ogmit-border border-l-4 ${getBorderColor()}
        hover:bg-ogmit-card-hover transition-colors duration-200
      `}
    >
      {/* En-tête compact - 2 lignes max */}
      <div
        className="p-3 cursor-pointer select-none"
        onClick={() => setExpanded(!expanded)}
      >
        {/* Ligne 1: Status, date, agent, cadreur, caméra, taille */}
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 flex-wrap min-w-0 flex-1">
            <StatusBadge status={job.status} />
            {/* v12.9.0: Badge statut B2 (proxies) pour jobs terminés */}
            {isSuccess && job.prep_status && (
              <span
                className={`flex items-center gap-1 text-xs px-1.5 py-0.5 rounded ${
                  job.prep_status === 'ready' ? 'bg-emerald-500/20 text-emerald-400' :
                  job.prep_status === 'warning' ? 'bg-yellow-500/20 text-yellow-400' :
                  job.prep_status === 'error' ? 'bg-red-500/20 text-red-400' :
                  'bg-blue-500/20 text-blue-400'
                }`}
                title={job.prep_error || (job.prep_status === 'ready' ? 'Proxies prêts' :
                       job.prep_status === 'warning' ? 'Proxies avec erreurs' :
                       job.prep_status === 'error' ? 'Erreur proxy' : 'En attente')}
              >
                <Film className="w-3 h-3" />
                {job.prep_status === 'ready' ? 'Proxy' :
                 job.prep_status === 'warning' ? 'Proxy ⚠' :
                 job.prep_status === 'error' ? 'Proxy ✗' : 'B2...'}
              </span>
            )}
            <span className="text-xs text-ogmit-text-muted whitespace-nowrap">
              {formatDate(job.created_at)}
            </span>
            <span className="flex items-center gap-1 text-xs text-ogmit-text-muted" title={isWebAgent ? "Agent web" : "Agent macOS"}>
              {isWebAgent ? (
                <Globe className="w-3 h-3 text-blue-400" />
              ) : (
                <Monitor className="w-3 h-3" />
              )}
              {/* v13.2.1: Afficher "Agent web" au lieu du nom du token pour les agents web */}
              <span className="truncate max-w-[100px]">{isWebAgent ? 'Agent web' : cleanAgentName(job.agent_id)}</span>
            </span>
            <span className="text-xs text-ogmit-text-muted">•</span>
            <span className="flex items-center gap-1 text-xs text-ogmit-text">
              <User className="w-3 h-3" />
              {job.cadreur}
            </span>
            <span className="flex items-center gap-1 text-xs text-ogmit-text">
              <Camera className="w-3 h-3" />
              {job.camera}
            </span>
            {totalSize > 0 && (
              <>
                <span className="text-xs text-ogmit-text-muted">•</span>
                <span className="flex items-center gap-1 text-xs text-ogmit-text">
                  <HardDrive className="w-3 h-3" />
                  {formatBytes(totalSize)}
                </span>
              </>
            )}
            {isArchived && (
              <span className="text-xs bg-ogmit-border text-ogmit-text-muted px-1.5 py-0.5 rounded">
                Archivé
              </span>
            )}
          </div>

          {/* Boutons d'action */}
          <div className="flex items-center gap-0.5 flex-shrink-0">
            {/* v11.5.3: Bouton DÉBLOQUER visible en priorité pour TOUS les statuts si device bloqué */}
            {isWebAgent && job.device_id && isDeviceBlocked && (
              <button
                onClick={async (e) => {
                  e.stopPropagation();
                  const deviceId = job.device_id!;
                  if (confirm(`Débloquer ce device ?\n\nDevice ID: ${deviceId}\n\nCe device pourra à nouveau uploader des fichiers.`)) {
                    setLoading('unblock');
                    try {
                      await unblockDevice(deviceId);
                      showToast('🔓 Device débloqué avec succès', 'success');
                      onAction?.();
                    } catch (error: any) {
                      console.error('Erreur déblocage device:', error);
                      showToast(error.message || 'Erreur lors du déblocage', 'error');
                    } finally {
                      setLoading(null);
                    }
                  }
                }}
                disabled={loading === 'unblock'}
                className="p-1.5 rounded-lg hover:bg-emerald-500/20 text-emerald-400 transition-colors disabled:opacity-50"
                title="Débloquer ce device (admin)"
              >
                <Unlock className="w-4 h-4" />
              </button>
            )}

            {isRunning && (
              <>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleAction(() => pauseJob(job.id), 'pause', 'Pause envoyée');
                  }}
                  disabled={loading === 'pause'}
                  className="p-1.5 rounded-lg hover:bg-ogmit-border transition-colors disabled:opacity-50"
                  title="Mettre en pause"
                >
                  <Pause className="w-4 h-4" />
                </button>
                {/* v12.8.0: Bouton annuler avec confirmation */}
                <button
                  onClick={handleCancelWithConfirm}
                  disabled={loading === 'cancel'}
                  className="p-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors disabled:opacity-50"
                  title="Annuler"
                >
                  <X className="w-4 h-4" />
                </button>
              </>
            )}

            {isPaused && (
              <>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleAction(() => resumeJob(job.id), 'resume', 'Reprise envoyée');
                  }}
                  disabled={loading === 'resume'}
                  className="p-1.5 rounded-lg hover:bg-emerald-500/20 text-emerald-400 transition-colors disabled:opacity-50"
                  title="Reprendre"
                >
                  <Play className="w-4 h-4" />
                </button>
                {/* v12.8.0: Bouton annuler avec confirmation */}
                <button
                  onClick={handleCancelWithConfirm}
                  disabled={loading === 'cancel'}
                  className="p-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors disabled:opacity-50"
                  title="Annuler"
                >
                  <X className="w-4 h-4" />
                </button>
              </>
            )}

            {isDisconnected && (
              // v12.8.0: Bouton annuler avec confirmation
              <button
                onClick={handleCancelWithConfirm}
                disabled={loading === 'cancel'}
                className="p-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors disabled:opacity-50"
                title="Annuler"
              >
                <X className="w-4 h-4" />
              </button>
            )}

            {job.status === 'PENDING' && (
              // v12.8.0: Bouton annuler avec confirmation
              <button
                onClick={handleCancelWithConfirm}
                disabled={loading === 'cancel'}
                className="p-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors disabled:opacity-50"
                title="Annuler"
              >
                <X className="w-4 h-4" />
              </button>
            )}

            {/* Bouton Réparer pour CORRUPTED uniquement (seul état d'erreur avec action directe) */}
            {job.status === 'CORRUPTED' && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  handleAction(() => updateJobStatus(job.id, 'REVERIFY'), 'reverify', 'Re-vérification lancée');
                }}
                disabled={loading === 'reverify'}
                className="p-1.5 rounded-lg hover:bg-blue-500/20 text-blue-400 transition-colors disabled:opacity-50"
                title="Re-vérifier"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
            )}

            {isSuccess && onEditMetadata && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onEditMetadata(job);
                }}
                className="p-1.5 rounded-lg hover:bg-blue-500/20 text-blue-400 transition-colors"
                title="Modifier métadonnées"
              >
                <Edit3 className="w-4 h-4" />
              </button>
            )}

            {/* Bouton supprimer pour jobs bloqués (DELTA_DETECTED, DUPLICATE_DETECTED, PRESCAN_NEW) */}
            {isBlocked && onDeleteConfirm && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteConfirm(job);
                }}
                disabled={loading === 'delete'}
                className="p-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors disabled:opacity-50"
                title="Supprimer cette tâche bloquée"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            )}

            {/* Bouton supprimer pour états transitoires bloqués (après 10s) */}
            {isTransient && showTransientDelete && onDeleteConfirm && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteConfirm(job);
                }}
                disabled={loading === 'delete'}
                className="p-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors disabled:opacity-50 animate-pulse"
                title="Supprimer cette tâche bloquée (état transitoire anormal)"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            )}

            {/* v11.2.1: Boutons pour jobs ARCHIVÉS : Restaurer + Supprimer */}
            {isArchived && (
              <>
                {/* Bouton restaurer (ramène dans Aujourd'hui) */}
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleUnarchive();
                  }}
                  disabled={loading === 'unarchive'}
                  className="p-1.5 rounded-lg hover:bg-emerald-500/20 text-emerald-400 transition-colors disabled:opacity-50"
                  title="Restaurer dans Aujourd'hui"
                >
                  <ArchiveRestore className="w-4 h-4" />
                </button>
                {/* Bouton supprimer (masquer définitivement) */}
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleArchive();
                  }}
                  disabled={loading === 'archive'}
                  className="p-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors disabled:opacity-50"
                  title="Supprimer de l'interface"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </>
            )}

            {/* v11.2.1: Bouton archiver pour jobs NON archivés et terminés (succès ou erreur) */}
            {!isArchived && !isRunning && !isPaused && job.status !== 'PENDING' && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  handleArchive();
                }}
                disabled={loading === 'archive'}
                className="p-1.5 rounded-lg hover:bg-ogmit-border text-ogmit-text-muted transition-colors disabled:opacity-50"
                title="Archiver"
              >
                <Archive className="w-4 h-4" />
              </button>
            )}

            <button
              onClick={(e) => {
                e.stopPropagation();
                setExpanded(!expanded);
              }}
              className="p-1.5 rounded-lg hover:bg-ogmit-border transition-colors"
            >
              {expanded ? (
                <ChevronUp className="w-4 h-4" />
              ) : (
                <ChevronDown className="w-4 h-4" />
              )}
            </button>
          </div>
        </div>

        {/* Ligne 2: Barre de progression (toujours visible pour tâches en cours/pause/disconnected/retrying) */}
        {(isRunning || isPaused || isDisconnected || isRetrying) && (
          <div className="mt-2">
            <ProgressBar
              progress={job.progress}
              speed={isRetrying ? undefined : job.speed}
              eta={isRetrying ? undefined : job.eta}
              color={isPaused ? 'yellow' : isDisconnected ? 'orange' : isRetrying ? 'yellow' : 'green'}
            />
            {isDisconnected && (
              <p className="mt-1 text-xs text-orange-400 flex items-center gap-1">
                📴 Relancez {isWebAgent ? "l'agent web" : "l'agent macOS"} pour reprendre
              </p>
            )}
            {isRetrying && (
              <p className="mt-1 text-xs text-yellow-400 flex items-center gap-1">
                🔄 {job.error_message || 'Reconnexion en cours...'}
              </p>
            )}
          </div>
        )}
      </div>

      {/* Détails (expandable) */}
      {expanded && (
        <div className="px-3 pb-3 pt-0 border-t border-ogmit-border">
          {/* Container flex pour grille + bouton bloquer */}
          <div className="pt-3 flex items-start gap-2">
            <div className="flex-1 grid grid-cols-2 gap-x-6 gap-y-1.5 text-sm">
              {/* Ligne 1: Projet | Date */}
              <div className="flex items-baseline gap-1">
                <Folder className="w-3 h-3 text-ogmit-text-muted flex-shrink-0 mt-0.5" />
                <span className="text-ogmit-text-muted">Projet:</span>
                <span className="text-ogmit-text">{getProjectName()}</span>
              </div>
              <div className="flex items-baseline gap-1">
                <Calendar className="w-3 h-3 text-ogmit-text-muted flex-shrink-0 mt-0.5" />
                <span className="text-ogmit-text-muted">Date:</span>
                <span className="text-ogmit-text">{job.shoot_date}</span>
              </div>

              {/* Ligne 2: Source | Taille */}
              <div className="flex items-baseline gap-1">
                <HardDrive className="w-3 h-3 text-ogmit-text-muted flex-shrink-0 mt-0.5" />
                <span className="text-ogmit-text-muted">Source:</span>
                {/* v13.2.1: Afficher "Agent web" sans doublon pour les agents web */}
                <span className="text-ogmit-text truncate" title={isWebAgent ? 'Agent web' : `${cleanAgentName(job.agent_id)}/${sourceName}`}>
                  {isWebAgent ? 'Agent web' : `${cleanAgentName(job.agent_id)}/${sourceName}`}
                </span>
              </div>
              <div className="flex items-baseline gap-1">
                <span className="text-ogmit-text-muted">Taille:</span>
                <span className="text-ogmit-text">
                  {transferredSize !== null ? formatBytes(transferredSize) : '—'} / {totalSize > 0 ? formatBytes(totalSize) : '—'}
                </span>
              </div>

              {/* Ligne 3: Destination | Fichiers */}
              {/* v13.2.1: Raccourcir le chemin en retirant PROJECT/RUSHES/ */}
              <div className="flex items-baseline gap-1 min-w-0">
                <span className="text-ogmit-text-muted flex-shrink-0">Destination:</span>
                {(() => {
                  const fullPath = displayPath(job.final_path || job.destination_path);
                  // Retirer les 2 premiers niveaux (PROJECT/RUSHES/)
                  const parts = fullPath.split('/');
                  const shortPath = parts.length > 2 ? parts.slice(2).join('/') : fullPath;
                  return (
                    <span className="text-ogmit-text text-xs truncate" title={fullPath}>
                      {shortPath}
                    </span>
                  );
                })()}
              </div>
              <div className="flex items-baseline gap-1">
                <span className="text-ogmit-text-muted">Fichiers:</span>
                <span className="text-ogmit-text">
                  {transferredFiles !== null ? transferredFiles : '—'} / {job.total_files || '—'}
                </span>
              </div>
            </div>

            {/* v11.5.3: Bouton BLOQUER en haut à droite de la zone détails */}
            {isWebAgent && job.device_id && !isDeviceBlocked && (
              <button
                onClick={async (e) => {
                  e.stopPropagation();
                  const deviceId = job.device_id!;
                  if (confirm(`Bloquer définitivement ce device ?\n\nDevice ID: ${deviceId}\n\nCette action empêchera tout futur upload depuis cet appareil.`)) {
                    setLoading('block');
                    try {
                      await blockDevice({
                        device_id: deviceId,
                        local_ip: job.local_ip || null,
                        reason: `Bloqué depuis job ${job.id} - ${job.cadreur} (${job.status})`
                      });
                      showToast('🚫 Device bloqué avec succès', 'success');
                      onAction?.();
                    } catch (error: any) {
                      console.error('Erreur blocage device:', error);
                      showToast(error.message || 'Erreur lors du blocage', 'error');
                    } finally {
                      setLoading(null);
                    }
                  }
                }}
                disabled={loading === 'block'}
                className="p-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-colors disabled:opacity-50 flex-shrink-0"
                title="Bloquer ce device (admin)"
              >
                <Ban className="w-4 h-4" />
              </button>
            )}
          </div>

          {/* Erreur */}
          {job.error_message && (
            <div className="mt-2 text-sm">
              <span className="text-red-400">Erreur: </span>
              <span className="text-red-300">{job.error_message}</span>
            </div>
          )}

          {/* Messages spéciaux selon statut */}
          {isSuccess && (
            <div className="mt-2 bg-emerald-500/10 border border-emerald-500/30 rounded-lg p-2">
              <span className="text-emerald-400 text-sm">
                ✅ Copié et vérifié avec succès{getDuration() ? ` en ${getDuration()}` : ''}
              </span>
            </div>
          )}

          {/* v11.1.3: Messages carte disponible adaptés selon le statut */}
          {/* CORRUPTED : Réparation possible */}
          {(job.status === 'CORRUPTED' || isRepairAvailable) && hasSourceCardAvailable && (
            <div className="mt-2 bg-blue-500/10 border border-blue-500/30 rounded-lg p-2">
              <span className="text-blue-400 text-sm">
                🔧 Carte détectée — Réparation possible depuis la zone d'import
              </span>
            </div>
          )}

          {/* CANCELLED : Reprise possible (arrêt volontaire) - afficher le pourcentage */}
          {job.status === 'CANCELLED' && hasSourceCardAvailable && (
            <div className="mt-2 bg-blue-500/10 border border-blue-500/30 rounded-lg p-2">
              <span className="text-blue-400 text-sm">
                💡 Carte détectée — Reprise possible depuis la zone d'import{job.progress > 0 ? ` (${job.progress}%)` : ''}
              </span>
            </div>
          )}

          {/* FAILED : Reprise sur erreur (interruption inattendue) */}
          {job.status === 'FAILED' && hasSourceCardAvailable && (
            <div className="mt-2 bg-blue-500/10 border border-blue-500/30 rounded-lg p-2">
              <span className="text-blue-400 text-sm">
                💡 Carte détectée — Reprise sur erreur possible depuis la zone d'import
              </span>
            </div>
          )}

          {/* Autres erreurs (TRANSFER_ERROR, DISCONNECTED) : message générique */}
          {isError && hasSourceCardAvailable && !['CORRUPTED', 'CANCELLED', 'FAILED'].includes(job.status) && !isRepairAvailable && (
            <div className="mt-2 bg-blue-500/10 border border-blue-500/30 rounded-lg p-2">
              <span className="text-blue-400 text-sm">
                💡 Carte détectée — Reprise possible depuis la zone d'import{job.progress > 0 ? ` (${job.progress}%)` : ''}
              </span>
            </div>
          )}

        </div>
      )}
    </div>
  );
}
