// Liste des jobs groupés (Aujourd'hui + Archives) - v11.2.1 Refonte logique archivage
// v11.2.1: Renommage "Historique" → "Archives", logique simplifiée basée sur flag archived
// v13.1.0: Séparation Équipe (CREW) / Invités (GUESTS) avec zones repliables
import { useMemo, useState, useEffect } from 'react';
import type { Job, ConfigLists } from '../types/api';
import { JobCard } from './JobCard';
import { isRunningStatus, isSuccessStatus, isErrorStatus, formatBytes } from '../types/api';
import { fetchConfigWithProjects } from '../services/api';
import { HistoryPanel } from './HistoryPanel';
import { ChevronDown, ChevronRight, Archive, Users, UserPlus } from 'lucide-react';

interface JobsListProps {
  jobs: Job[];
  blockedDeviceIds: Set<string>; // v11.5.3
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

// v11.1.1: formatStats supprimée - affichage simplifié avec badges uniquement

// v13.1.0: Vérifie si un cadreur est dans la liste des opérateurs officiels
// v13.1.1: Correction logique - seul le numéro 00 + nom officiel = CREW
// Tout autre numéro (01, 42, 69...) = GUESTS, même si le nom existe dans la liste
function isOfficialOperator(cadreur: string, operators: string[]): boolean {
  if (!cadreur || !operators?.length) return false;

  const cadreurUpper = cadreur.toUpperCase().trim();

  // Format "NOM-NN" (ex: "REMI-00", "HERVE-42")
  if (cadreur.includes('-')) {
    const parts = cadreur.split('-');
    const lastPart = parts[parts.length - 1];
    // Si la dernière partie est un nombre, c'est le format PWA invité
    if (/^\d+$/.test(lastPart)) {
      // SEUL le numéro 00 peut être CREW (si nom officiel)
      // Tout autre numéro (01, 42, 69...) = GUESTS même si le nom existe
      if (lastPart === '0' || lastPart === '00') {
        const namePart = parts.slice(0, -1).join('-').toUpperCase();
        return operators.some(op => op.toUpperCase() === namePart);
      }
      // Numéro différent de 00 = toujours GUESTS
      return false;
    }
  }

  // Nom simple sans numéro (ex: "REMI" depuis Agent macOS)
  return operators.some(op => op.toUpperCase() === cadreurUpper);
}

// v13.1.0: Section repliable pour CREW ou GUESTS
interface CrewSectionProps {
  title: string;
  icon: React.ReactNode;
  jobs: Job[];
  blockedDeviceIds: Set<string>;
  defaultExpanded?: boolean;
  colorClass: string;
  onJobAction?: () => void;
  onEditMetadata?: (job: Job) => void;
  onArchiveConfirm?: (job: Job, action: 'archive' | 'delete') => void;
  onDeleteConfirm?: (job: Job) => void;
}

function CrewSection({
  title,
  icon,
  jobs,
  blockedDeviceIds,
  defaultExpanded = true,
  colorClass,
  onJobAction,
  onEditMetadata,
  onArchiveConfirm,
  onDeleteConfirm,
}: CrewSectionProps) {
  const [isExpanded, setIsExpanded] = useState(defaultExpanded);
  const stats = useMemo(() => computeStats(jobs), [jobs]);
  const totalSize = useMemo(() => jobs.reduce((sum, j) => sum + (j.total_size || 0), 0), [jobs]);

  if (jobs.length === 0) return null;

  return (
    <div className="border border-ogmit-border rounded-lg overflow-hidden">
      {/* Header cliquable */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="w-full flex items-center justify-between p-3 bg-ogmit-card hover:bg-ogmit-card-hover transition-colors"
      >
        <div className="flex items-center gap-2">
          {isExpanded ? (
            <ChevronDown className="w-4 h-4 text-ogmit-text-muted" />
          ) : (
            <ChevronRight className="w-4 h-4 text-ogmit-text-muted" />
          )}
          <span className={colorClass}>{icon}</span>
          <span className="text-base font-medium text-ogmit-text">{title}</span>
          <span className="text-sm font-normal text-ogmit-text-muted">
            ({jobs.length} tâche{jobs.length > 1 ? 's' : ''})
          </span>
        </div>

        {/* Stats rapides */}
        <div className="flex items-center gap-2 text-xs">
          <span className="px-2 py-0.5 rounded bg-ogmit-bg text-ogmit-text-muted">
            {formatBytes(totalSize)}
          </span>
          {stats.running > 0 && (
            <span className="px-2 py-0.5 rounded bg-blue-500/20 text-blue-400">
              {stats.running} ⟳
            </span>
          )}
          {stats.success > 0 && (
            <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400">
              {stats.success} ✓
            </span>
          )}
          {stats.error > 0 && (
            <span className="px-2 py-0.5 rounded bg-red-500/20 text-red-400">
              {stats.error} ✗
            </span>
          )}
        </div>
      </button>

      {/* Contenu */}
      {isExpanded && (
        <div className="p-3 pt-0 bg-ogmit-bg/30 space-y-2">
          {jobs.map((job) => (
            <JobCard
              key={job.id}
              job={job}
              isDeviceBlocked={job.device_id ? blockedDeviceIds.has(job.device_id) : false}
              onAction={onJobAction}
              onEditMetadata={onEditMetadata}
              onArchiveConfirm={onArchiveConfirm}
              onDeleteConfirm={onDeleteConfirm}
            />
          ))}
        </div>
      )}
    </div>
  );
}

// v11.2.1: Composant wrapper pour la section Archives (anciennement "Historique")
function ArchivesSection({
  archivedJobs,
  activeJobs,
  blockedDeviceIds,
  onJobAction,
  onEditMetadata,
  onArchiveConfirm,
  onDeleteConfirm,
}: {
  archivedJobs: Job[];
  activeJobs: Job[];
  blockedDeviceIds: Set<string>; // v11.5.3
  onJobAction?: () => void;
  onEditMetadata?: (job: Job) => void;
  onArchiveConfirm?: (job: Job, action: 'archive' | 'delete') => void;
  onDeleteConfirm?: (job: Job) => void;
}) {
  const [isExpanded, setIsExpanded] = useState(false);

  // Calculer les stats globales des archives
  const archiveStats = useMemo(() => {
    const successCount = archivedJobs.filter((j) => isSuccessStatus(j.status)).length;
    const errorCount = archivedJobs.filter((j) => isErrorStatus(j.status)).length;
    const totalSize = archivedJobs.reduce((sum, j) => sum + (j.total_size || 0), 0);
    return { count: archivedJobs.length, successCount, errorCount, totalSize };
  }, [archivedJobs]);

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
          <span className="text-lg font-semibold text-ogmit-text">Archives</span>
          <span className="text-sm font-normal text-ogmit-text-muted">
            ({archiveStats.count} tâche{archiveStats.count > 1 ? 's' : ''})
          </span>
        </div>

        {/* Stats rapides */}
        <div className="flex items-center gap-3 text-xs">
          <span className="px-2 py-0.5 rounded bg-ogmit-bg text-ogmit-text-muted">
            {formatBytes(archiveStats.totalSize)}
          </span>
          {archiveStats.successCount > 0 && (
            <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400">
              {archiveStats.successCount} ✓
            </span>
          )}
          {archiveStats.errorCount > 0 && (
            <span className="px-2 py-0.5 rounded bg-red-500/20 text-red-400">
              {archiveStats.errorCount} ✗
            </span>
          )}
        </div>
      </button>

      {/* Contenu (HistoryPanel) - v11.1: Garder monté mais caché pour préserver l'état des filtres */}
      {/* v12.2: Espacement identique en haut et en bas (supprimé pt-0) */}
      <div className={`p-4 bg-ogmit-bg/30 ${isExpanded ? '' : 'hidden'}`}>
        <HistoryPanel
          jobs={archivedJobs}
          todayJobs={activeJobs}
          blockedDeviceIds={blockedDeviceIds}
          onJobAction={onJobAction}
          onEditMetadata={onEditMetadata}
          onArchiveConfirm={onArchiveConfirm}
          onDeleteConfirm={onDeleteConfirm}
        />
      </div>
    </div>
  );
}

export function JobsList({ jobs, blockedDeviceIds, onJobAction, onEditMetadata, onArchiveConfirm, onDeleteConfirm }: JobsListProps) {

  // v13.1.0: Liste des opérateurs officiels pour séparation CREW/GUESTS
  const [operators, setOperators] = useState<string[]>([]);

  // Charger les opérateurs au montage
  useEffect(() => {
    fetchConfigWithProjects()
      .then((config: ConfigLists) => {
        setOperators(config.operators || []);
      })
      .catch(console.error);
  }, []);

  // v11.2.1: Logique simplifiée basée uniquement sur le flag "archived"
  // - Aujourd'hui = tous les jobs non archivés (quelle que soit leur date)
  // - Archives = tous les jobs archivés (manuellement ou automatiquement)
  const { activeJobs, archivedJobs } = useMemo(() => {
    const sortedJobs = [...jobs].sort((a, b) => b.created_at - a.created_at);

    // Séparation simple : archivé ou non
    const active = sortedJobs.filter((j) => !j.archived);
    const archived = sortedJobs.filter((j) => j.archived);

    return {
      activeJobs: active,
      archivedJobs: archived,
    };
  }, [jobs]);

  // v13.1.0: Séparer les jobs actifs en CREW (officiels) et GUESTS (invités)
  const { crewJobs, guestJobs } = useMemo(() => {
    const crew = activeJobs.filter((j) => isOfficialOperator(j.cadreur, operators));
    const guests = activeJobs.filter((j) => !isOfficialOperator(j.cadreur, operators));
    return { crewJobs: crew, guestJobs: guests };
  }, [activeJobs, operators]);

  const activeStats = useMemo(() => computeStats(activeJobs), [activeJobs]);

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
      {/* Section Aujourd'hui - v11.2.1: Tous les jobs non archivés */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold text-ogmit-text flex items-center gap-2">
            <span className="text-xl">📅</span>
            Aujourd'hui
            <span className="text-sm font-normal text-ogmit-text-muted">
              ({activeJobs.length} tâche{activeJobs.length > 1 ? 's' : ''})
            </span>
          </h2>

          {/* Stats rapides */}
          <div className="flex items-center gap-3 text-xs">
            {activeStats.running > 0 && (
              <span className="px-2 py-0.5 rounded bg-blue-500/20 text-blue-400">
                {activeStats.running} ⟳
              </span>
            )}
            {activeStats.success > 0 && (
              <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400">
                {activeStats.success} ✓
              </span>
            )}
            {activeStats.error > 0 && (
              <span className="px-2 py-0.5 rounded bg-red-500/20 text-red-400">
                {activeStats.error} ✗
              </span>
            )}
          </div>
        </div>

        {activeJobs.length === 0 ? (
          <div className="text-sm text-ogmit-text-muted py-4 text-center bg-ogmit-card rounded-lg border border-ogmit-border">
            Aucune tâche active
          </div>
        ) : (
          <div className="space-y-3">
            {/* v13.1.0: Section Équipe (cadreurs officiels) */}
            <CrewSection
              title="Équipe"
              icon={<Users className="w-4 h-4" />}
              jobs={crewJobs}
              blockedDeviceIds={blockedDeviceIds}
              defaultExpanded={true}
              colorClass="text-blue-400"
              onJobAction={onJobAction}
              onEditMetadata={onEditMetadata}
              onArchiveConfirm={onArchiveConfirm}
              onDeleteConfirm={onDeleteConfirm}
            />

            {/* v13.1.0: Section Invités (cadreurs non-officiels) */}
            <CrewSection
              title="Invités"
              icon={<UserPlus className="w-4 h-4" />}
              jobs={guestJobs}
              blockedDeviceIds={blockedDeviceIds}
              defaultExpanded={true}
              colorClass="text-amber-400"
              onJobAction={onJobAction}
              onEditMetadata={onEditMetadata}
              onArchiveConfirm={onArchiveConfirm}
              onDeleteConfirm={onDeleteConfirm}
            />
          </div>
        )}
      </div>

      {/* Section Archives - v11.2.1: Tous les jobs archivés */}
      {archivedJobs.length > 0 && (
        <ArchivesSection
          archivedJobs={archivedJobs}
          activeJobs={activeJobs}
          blockedDeviceIds={blockedDeviceIds}
          onJobAction={onJobAction}
          onEditMetadata={onEditMetadata}
          onArchiveConfirm={onArchiveConfirm}
          onDeleteConfirm={onDeleteConfirm}
        />
      )}
    </div>
  );
}
