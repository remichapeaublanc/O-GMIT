// Liste des jobs groupés (Aujourd'hui + Historique) - v11.1 Historique repliée par défaut
import { useMemo, useState } from 'react';
import type { Job } from '../types/api';
import { JobCard } from './JobCard';
import { isRunningStatus, isSuccessStatus, isErrorStatus, formatBytes } from '../types/api';
import { HistoryPanel } from './HistoryPanel';
import { ChevronDown, ChevronRight, Archive } from 'lucide-react';

interface JobsListProps {
  jobs: Job[];
  onJobAction?: () => void;
  onEditMetadata?: (job: Job) => void;
  onArchiveConfirm?: (job: Job, action: 'archive' | 'delete') => void;
  onDeleteConfirm?: (job: Job) => void;
}

interface SectionStats {
  running: number;
  success: number;
  error: number;
  pending: number;
  archived: number;
}

function computeStats(jobs: Job[]): SectionStats {
  return {
    // isRunningStatus inclut maintenant DISCONNECTED via isErrorStatus, mais on veut le compter séparément
    running: jobs.filter((j) => isRunningStatus(j.status)).length,
    success: jobs.filter((j) => isSuccessStatus(j.status)).length,
    error: jobs.filter((j) => isErrorStatus(j.status)).length,
    // v10.19.6: DELTA et PRESCAN_NEW n'existent plus comme statuts
    // PAUSED est compté séparément (en attente de reprise)
    pending: jobs.filter(
      (j) => ['PENDING', 'PAUSED'].includes(j.status)
    ).length,
    archived: jobs.filter((j) => j.archived).length,
  };
}

function formatStats(stats: SectionStats, section: 'today' | 'history'): string {
  const parts: string[] = [];

  if (stats.running > 0) parts.push(`${stats.running} en cours`);
  if (stats.success > 0) parts.push(`${stats.success} réussie${stats.success > 1 ? 's' : ''}`);
  if (stats.error > 0) parts.push(`${stats.error} en erreur`);

  if (section === 'today' && stats.archived > 0) {
    parts.push(`dont ${stats.archived} archivée${stats.archived > 1 ? 's' : ''}`);
  }

  return parts.join(', ') || '0';
}

// v11.1: Composant wrapper pour la section Historique (repliée par défaut)
function HistorySection({
  historyJobs,
  todayJobs,
  onJobAction,
  onEditMetadata,
  onArchiveConfirm,
  onDeleteConfirm,
}: {
  historyJobs: Job[];
  todayJobs: Job[];
  onJobAction?: () => void;
  onEditMetadata?: (job: Job) => void;
  onArchiveConfirm?: (job: Job, action: 'archive' | 'delete') => void;
  onDeleteConfirm?: (job: Job) => void;
}) {
  const [isExpanded, setIsExpanded] = useState(false);

  // Calculer les stats globales de l'historique
  const historyStats = useMemo(() => {
    const successCount = historyJobs.filter((j) => isSuccessStatus(j.status)).length;
    const errorCount = historyJobs.filter((j) => isErrorStatus(j.status)).length;
    const totalSize = historyJobs.reduce((sum, j) => sum + (j.total_size || 0), 0);
    return { count: historyJobs.length, successCount, errorCount, totalSize };
  }, [historyJobs]);

  return (
    <div className="border border-ogmit-border rounded-lg overflow-hidden">
      {/* Header cliquable */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="w-full flex items-center justify-between p-4 bg-ogmit-card hover:bg-ogmit-card-hover transition-colors"
      >
        <div className="flex items-center gap-3">
          {isExpanded ? (
            <ChevronDown className="w-5 h-5 text-ogmit-text-muted" />
          ) : (
            <ChevronRight className="w-5 h-5 text-ogmit-text-muted" />
          )}
          <Archive className="w-5 h-5 text-ogmit-accent" />
          <span className="text-lg font-semibold text-ogmit-text">Historique</span>
          <span className="text-sm font-normal text-ogmit-text-muted">
            ({historyStats.count} tâche{historyStats.count > 1 ? 's' : ''})
          </span>
        </div>

        {/* Stats rapides */}
        <div className="flex items-center gap-3 text-xs">
          <span className="px-2 py-0.5 rounded bg-ogmit-bg text-ogmit-text-muted">
            {formatBytes(historyStats.totalSize)}
          </span>
          {historyStats.successCount > 0 && (
            <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400">
              {historyStats.successCount} ✓
            </span>
          )}
          {historyStats.errorCount > 0 && (
            <span className="px-2 py-0.5 rounded bg-red-500/20 text-red-400">
              {historyStats.errorCount} ✗
            </span>
          )}
        </div>
      </button>

      {/* Contenu (HistoryPanel) - v11.1: Garder monté mais caché pour préserver l'état des filtres */}
      <div className={`p-4 pt-0 bg-ogmit-bg/30 ${isExpanded ? '' : 'hidden'}`}>
        <HistoryPanel
          jobs={historyJobs}
          todayJobs={todayJobs}
          onJobAction={onJobAction}
          onEditMetadata={onEditMetadata}
          onArchiveConfirm={onArchiveConfirm}
          onDeleteConfirm={onDeleteConfirm}
        />
      </div>
    </div>
  );
}

export function JobsList({ jobs, onJobAction, onEditMetadata, onArchiveConfirm, onDeleteConfirm }: JobsListProps) {

  // v11.0.0 H04: Statuts actifs qui ne doivent JAMAIS aller en historique
  // Même après minuit, ces jobs restent dans "Aujourd'hui"
  const ACTIVE_STATUSES = [
    'PENDING', 'RUNNING', 'PAUSED', 'PAUSING', 'RESUMING',
    'CANCELLING', 'VERIFYING_SERVER', 'REVERIFY', 'REPAIR_NEEDED'
  ];

  // Séparer les jobs: Aujourd'hui (non-archivés + actifs) et Historique (archivés + terminés anciens)
  const { todayJobs, historyJobs } = useMemo(() => {
    const today = new Date().toISOString().split('T')[0];
    const sortedJobs = [...jobs].sort((a, b) => b.created_at - a.created_at);

    // H04: Un job est "actif" s'il est dans un statut actif (peu importe sa date)
    const isActiveJob = (j: Job) => ACTIVE_STATUSES.includes(j.status);

    const todayAll = sortedJobs.filter((j) => {
      const jobDate = new Date(j.created_at * 1000).toISOString().split('T')[0];
      return jobDate === today;
    });

    // Aujourd'hui: jobs d'aujourd'hui ET non archivés
    // + jobs ACTIFS d'hier qui n'ont pas encore terminé (H04)
    const todayActive = todayAll.filter((j) => !j.archived);
    const oldButActive = sortedJobs.filter((j) => {
      const jobDate = new Date(j.created_at * 1000).toISOString().split('T')[0];
      return jobDate !== today && isActiveJob(j) && !j.archived;
    });

    // Historique: jobs anciens terminés OU archivés (y compris archivés d'aujourd'hui)
    const oldJobs = sortedJobs.filter((j) => {
      const jobDate = new Date(j.created_at * 1000).toISOString().split('T')[0];
      // Exclure les jobs actifs (ils vont dans Aujourd'hui)
      return jobDate !== today && !isActiveJob(j);
    });
    const archivedToday = todayAll.filter((j) => j.archived);

    // Fusionner et re-trier
    const history = [...oldJobs, ...archivedToday].sort((a, b) => b.created_at - a.created_at);

    return {
      todayJobs: [...todayActive, ...oldButActive].sort((a, b) => b.created_at - a.created_at),
      historyJobs: history,
    };
  }, [jobs]);

  const todayStats = useMemo(() => computeStats(todayJobs), [todayJobs]);

  if (jobs.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-ogmit-text-muted">
        <svg
          className="w-16 h-16 mb-4 opacity-50"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={1.5}
            d="M5 8h14M5 8a2 2 0 110-4h14a2 2 0 110 4M5 8v10a2 2 0 002 2h10a2 2 0 002-2V8m-9 4h4"
          />
        </svg>
        <p className="text-lg font-medium">Aucune tâche</p>
        <p className="text-sm mt-1">Les transferts apparaîtront ici</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Section Aujourd'hui */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold text-ogmit-text flex items-center gap-2">
            <span className="text-xl">📅</span>
            Aujourd'hui
            <span className="text-sm font-normal text-ogmit-text-muted">
              ({formatStats(todayStats, 'today')})
            </span>
          </h2>

          <div className="flex items-center gap-2 text-xs">
            {todayStats.running > 0 && (
              <span className="px-2 py-0.5 rounded-full bg-green-500/20 text-green-400">
                {todayStats.running} en cours
              </span>
            )}
            {todayStats.success > 0 && (
              <span className="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-400">
                {todayStats.success} ✓
              </span>
            )}
            {todayStats.error > 0 && (
              <span className="px-2 py-0.5 rounded-full bg-red-500/20 text-red-400">
                {todayStats.error} ✗
              </span>
            )}
          </div>
        </div>

        {todayJobs.length === 0 ? (
          <div className="text-sm text-ogmit-text-muted py-4 text-center bg-ogmit-card rounded-lg border border-ogmit-border">
            Aucune activité aujourd'hui
          </div>
        ) : (
          <div className="space-y-3">
            {todayJobs.map((job) => (
              <JobCard
                key={job.id}
                job={job}
                onAction={onJobAction}
                onEditMetadata={onEditMetadata}
                onArchiveConfirm={onArchiveConfirm}
                onDeleteConfirm={onDeleteConfirm}
              />
            ))}
          </div>
        )}
      </div>

      {/* Section Historique - v11.1 repliée par défaut */}
      {historyJobs.length > 0 && (
        <HistorySection
          historyJobs={historyJobs}
          todayJobs={todayJobs}
          onJobAction={onJobAction}
          onEditMetadata={onEditMetadata}
          onArchiveConfirm={onArchiveConfirm}
          onDeleteConfirm={onDeleteConfirm}
        />
      )}
    </div>
  );
}
