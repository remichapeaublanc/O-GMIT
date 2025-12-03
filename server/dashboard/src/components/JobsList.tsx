// Liste des jobs groupés (Aujourd'hui + Historique)
import { useMemo, useState } from 'react';
import type { Job } from '../types/api';
import { JobCard } from './JobCard';
import { isRunningStatus, isSuccessStatus, isErrorStatus } from '../types/api';
import { ChevronDown, ChevronUp, Archive } from 'lucide-react';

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

export function JobsList({ jobs, onJobAction, onEditMetadata, onArchiveConfirm, onDeleteConfirm }: JobsListProps) {
  const [historyExpanded, setHistoryExpanded] = useState(false);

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
  const historyStats = useMemo(() => computeStats(historyJobs), [historyJobs]);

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

      {/* Section Historique (collapsible) */}
      {historyJobs.length > 0 && (
        <div className="border-t border-ogmit-border pt-4">
          <button
            onClick={() => setHistoryExpanded(!historyExpanded)}
            className="w-full flex items-center justify-between p-3 bg-ogmit-card hover:bg-ogmit-card-hover rounded-lg border border-ogmit-border transition-colors"
          >
            <div className="flex items-center gap-2">
              <Archive className="w-5 h-5 text-ogmit-text-muted" />
              <h2 className="text-lg font-semibold text-ogmit-text">
                Historique
              </h2>
              <span className="text-sm font-normal text-ogmit-text-muted">
                ({formatStats(historyStats, 'history')})
              </span>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs text-ogmit-text-muted">
                {historyJobs.length} tâche{historyJobs.length > 1 ? 's' : ''}
              </span>
              {historyExpanded ? (
                <ChevronUp className="w-5 h-5 text-ogmit-text-muted" />
              ) : (
                <ChevronDown className="w-5 h-5 text-ogmit-text-muted" />
              )}
            </div>
          </button>

          {historyExpanded && (
            <div className="mt-3 space-y-3">
              {historyJobs.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  onAction={onJobAction}
                  onEditMetadata={onEditMetadata}
                  onArchiveConfirm={onArchiveConfirm}
                  onDeleteConfirm={onDeleteConfirm}
                  inHistory
                />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
