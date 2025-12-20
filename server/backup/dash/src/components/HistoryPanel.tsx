// v11.0.3: Panneau d'historique dynamique avec groupement et filtres sur une ligne
// v13.1.0: Ajout filtre Type (Équipe/Invités) basé sur opérateurs officiels
import { useState, useMemo, useEffect } from 'react';
import type { Job, ConfigLists } from '../types/api';
import { JobCard } from './JobCard';
import { formatBytes, isSuccessStatus, isErrorStatus } from '../types/api';
import { fetchConfigWithProjects } from '../services/api';
import { cleanAgentName, isWebAgent } from '../utils/agent';
import {
  ChevronDown,
  ChevronUp,
  Calendar,
  User,
  Camera,
  Monitor,
  CheckCircle2,
  RotateCcw,
  ChevronsUpDown,
  CalendarPlus,
  Globe,
  Users,
} from 'lucide-react';

interface HistoryPanelProps {
  jobs: Job[];                    // Jobs historique
  todayJobs?: Job[];              // Jobs d'aujourd'hui (optionnel)
  blockedDeviceIds: Set<string>;  // v11.5.3
  onJobAction?: () => void;
  onEditMetadata?: (job: Job) => void;
  onArchiveConfirm?: (job: Job, action: 'archive' | 'delete') => void;
  onDeleteConfirm?: (job: Job) => void;
}

// Types de groupement disponibles
type GroupBy = 'date' | 'cadreur' | 'camera' | 'agent' | 'status';

interface GroupStats {
  count: number;
  totalSize: number;
  successCount: number;
  errorCount: number;
}

// Helper pour formater une date en français
function formatDateFr(timestamp: number): string {
  return new Date(timestamp * 1000).toLocaleDateString('fr-FR', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

// Helper pour obtenir la clé de groupe d'un job
function getGroupKey(job: Job, groupBy: GroupBy): string {
  switch (groupBy) {
    case 'date':
      return new Date(job.created_at * 1000).toISOString().split('T')[0];
    case 'cadreur':
      return job.cadreur || 'Non défini';
    case 'camera':
      return job.camera || 'Non définie';
    case 'agent':
      // v13.2.1: Afficher "Agent web" au lieu du nom du token pour les agents web
      return isWebAgent(job) ? 'Agent web' : cleanAgentName(job.agent_id);
    case 'status':
      if (isSuccessStatus(job.status)) return 'success';
      if (isErrorStatus(job.status)) return 'error';
      return 'other';
    default:
      return 'unknown';
  }
}

// Helper pour obtenir le libellé d'un groupe
function getGroupLabel(key: string, groupBy: GroupBy): string {
  switch (groupBy) {
    case 'date':
      const date = new Date(key);
      return formatDateFr(date.getTime() / 1000);
    case 'status':
      if (key === 'success') return '✓ Réussies';
      if (key === 'error') return '✗ Échouées';
      return '⋯ Autres';
    default:
      return key;
  }
}

// Helper pour obtenir l'icône d'un groupe
function getGroupIcon(groupBy: GroupBy) {
  switch (groupBy) {
    case 'date':
      return Calendar;
    case 'cadreur':
      return User;
    case 'camera':
      return Camera;
    case 'agent':
      return Monitor;
    case 'status':
      return CheckCircle2;
    default:
      return Calendar;
  }
}

// Calcul des stats d'un groupe
function computeGroupStats(jobs: Job[]): GroupStats {
  return {
    count: jobs.length,
    totalSize: jobs.reduce((sum, j) => sum + (j.total_size || 0), 0),
    successCount: jobs.filter((j) => isSuccessStatus(j.status)).length,
    errorCount: jobs.filter((j) => isErrorStatus(j.status)).length,
  };
}

// v13.1.0: Détermine si un cadreur est officiel (CREW) ou invité (GUESTS)
// v13.1.1: Correction logique - seul le numéro 00 + nom officiel = Équipe
// Tout autre numéro (01, 42, 69...) = Invités, même si le nom existe dans la liste
function getCrewType(cadreur: string, operators: string[]): 'Équipe' | 'Invités' {
  if (!cadreur || !operators?.length) return 'Invités';

  const cadreurUpper = cadreur.toUpperCase().trim();

  // Format "NOM-NN" (ex: "REMI-00", "HERVE-42")
  if (cadreur.includes('-')) {
    const parts = cadreur.split('-');
    const lastPart = parts[parts.length - 1];
    // Si la dernière partie est un nombre, c'est le format PWA invité
    if (/^\d+$/.test(lastPart)) {
      // SEUL le numéro 00 peut être Équipe (si nom officiel)
      // Tout autre numéro (01, 42, 69...) = Invités même si le nom existe
      if (lastPart === '0' || lastPart === '00') {
        const namePart = parts.slice(0, -1).join('-').toUpperCase();
        return operators.some(op => op.toUpperCase() === namePart) ? 'Équipe' : 'Invités';
      }
      // Numéro différent de 00 = toujours Invités
      return 'Invités';
    }
  }

  // Nom simple sans numéro (ex: "REMI" depuis Agent macOS)
  return operators.some(op => op.toUpperCase() === cadreurUpper) ? 'Équipe' : 'Invités';
}

// Extraire les valeurs uniques pour les filtres
function extractFilterOptions(jobs: Job[], operators: string[]): {
  cadreurs: string[];
  cameras: string[];
  agents: string[];
  statuses: string[];
  crewTypes: string[];
} {
  const cadreurs = new Set<string>();
  const cameras = new Set<string>();
  const agents = new Set<string>();
  const statuses = new Set<string>();
  const crewTypes = new Set<string>();

  jobs.forEach((job) => {
    if (job.cadreur) {
      cadreurs.add(job.cadreur);
      crewTypes.add(getCrewType(job.cadreur, operators));
    }
    if (job.camera) cameras.add(job.camera);
    if (job.agent_id) {
      // v13.2.1: Afficher "Agent web" au lieu du nom du token pour les agents web
      agents.add(isWebAgent(job) ? 'Agent web' : cleanAgentName(job.agent_id));
    }
    statuses.add(job.status);
  });

  return {
    cadreurs: Array.from(cadreurs).sort(),
    cameras: Array.from(cameras).sort(),
    agents: Array.from(agents).sort(),
    statuses: Array.from(statuses).sort(),
    crewTypes: Array.from(crewTypes).sort(),
  };
}

// Composant pour une section de groupe
function GroupSection({
  groupKey,
  groupBy,
  jobs,
  stats,
  isExpanded,
  onToggle,
  blockedDeviceIds,
  onJobAction,
  onEditMetadata,
  onArchiveConfirm,
  onDeleteConfirm,
}: {
  groupKey: string;
  groupBy: GroupBy;
  jobs: Job[];
  stats: GroupStats;
  isExpanded: boolean;
  onToggle: () => void;
  blockedDeviceIds: Set<string>;  // v11.5.3
  onJobAction?: () => void;
  onEditMetadata?: (job: Job) => void;
  onArchiveConfirm?: (job: Job, action: 'archive' | 'delete') => void;
  onDeleteConfirm?: (job: Job) => void;
}) {
  // Pour groupBy=agent, déterminer si c'est un groupe d'agents web
  const isWebAgentGroup = groupBy === 'agent' && jobs.length > 0 && jobs.every(isWebAgent);
  const Icon = (groupBy === 'agent' && isWebAgentGroup) ? Globe : getGroupIcon(groupBy);
  const label = getGroupLabel(groupKey, groupBy);

  return (
    <div className="border border-ogmit-border rounded-lg overflow-hidden">
      <button
        onClick={onToggle}
        className="w-full flex items-center justify-between p-3 bg-ogmit-card hover:bg-ogmit-card-hover transition-colors"
      >
        <div className="flex items-center gap-3">
          <Icon className="w-5 h-5 text-ogmit-accent" />
          <span className="font-medium text-ogmit-text">{label}</span>
          <span className="text-sm text-ogmit-text-muted">
            ({stats.count} tâche{stats.count > 1 ? 's' : ''})
          </span>
        </div>

        <div className="flex items-center gap-4">
          {/* Stats rapides */}
          <div className="hidden sm:flex items-center gap-3 text-xs">
            <span className="px-2 py-0.5 rounded bg-ogmit-bg text-ogmit-text-muted">
              {formatBytes(stats.totalSize)}
            </span>
            {stats.successCount > 0 && (
              <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400">
                {stats.successCount} ✓
              </span>
            )}
            {stats.errorCount > 0 && (
              <span className="px-2 py-0.5 rounded bg-red-500/20 text-red-400">
                {stats.errorCount} ✗
              </span>
            )}
          </div>

          {isExpanded ? (
            <ChevronUp className="w-5 h-5 text-ogmit-text-muted" />
          ) : (
            <ChevronDown className="w-5 h-5 text-ogmit-text-muted" />
          )}
        </div>
      </button>

      {isExpanded && (
        <div className="p-3 pt-0 space-y-2 bg-ogmit-bg/50">
          {/* Stats détaillées sur mobile */}
          <div className="sm:hidden flex items-center gap-2 text-xs py-2 border-b border-ogmit-border">
            <span className="px-2 py-0.5 rounded bg-ogmit-card text-ogmit-text-muted">
              {formatBytes(stats.totalSize)}
            </span>
            {stats.successCount > 0 && (
              <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400">
                {stats.successCount} ✓
              </span>
            )}
            {stats.errorCount > 0 && (
              <span className="px-2 py-0.5 rounded bg-red-500/20 text-red-400">
                {stats.errorCount} ✗
              </span>
            )}
          </div>

          {jobs.map((job) => (
            <JobCard
              key={job.id}
              job={job}
              isDeviceBlocked={job.device_id ? blockedDeviceIds.has(job.device_id) : false}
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
  );
}

// Composant dropdown pour filtre multi-sélection
function FilterDropdown({
  label,
  icon: Icon,
  options,
  selected,
  onChange,
}: {
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  options: string[];
  selected: Set<string>;
  onChange: (selected: Set<string>) => void;
}) {
  const [isOpen, setIsOpen] = useState(false);

  const toggleOption = (option: string) => {
    const newSelected = new Set(selected);
    if (newSelected.has(option)) {
      newSelected.delete(option);
    } else {
      newSelected.add(option);
    }
    onChange(newSelected);
  };

  const clearAll = () => {
    onChange(new Set());
    setIsOpen(false);
  };

  if (options.length === 0) return null;

  return (
    <div className="relative">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg border transition-colors text-sm ${
          selected.size > 0
            ? 'bg-ogmit-accent/20 border-ogmit-accent text-ogmit-accent'
            : 'bg-ogmit-card border-ogmit-border text-ogmit-text-muted hover:border-ogmit-text-muted'
        }`}
      >
        <Icon className="w-4 h-4" />
        <span>{label}</span>
        {selected.size > 0 && (
          <span className="ml-1 px-1.5 py-0.5 text-xs rounded-full bg-ogmit-accent text-white">
            {selected.size}
          </span>
        )}
        <ChevronDown className="w-3 h-3 ml-1" />
      </button>

      {isOpen && (
        <>
          <div
            className="fixed inset-0 z-10"
            onClick={() => setIsOpen(false)}
          />
          <div className="absolute top-full left-0 mt-1 z-20 min-w-[180px] max-h-[300px] overflow-y-auto bg-ogmit-card border border-ogmit-border rounded-lg shadow-xl">
            {selected.size > 0 && (
              <button
                onClick={clearAll}
                className="w-full px-3 py-2 text-left text-xs text-red-400 hover:bg-red-500/10 border-b border-ogmit-border"
              >
                ✕ Effacer la sélection
              </button>
            )}
            {options.map((option) => (
              <button
                key={option}
                onClick={() => toggleOption(option)}
                className={`w-full px-3 py-2 text-left text-sm hover:bg-ogmit-card-hover transition-colors flex items-center justify-between ${
                  selected.has(option) ? 'text-ogmit-accent' : 'text-ogmit-text'
                }`}
              >
                <span>{option}</span>
                {selected.has(option) && <span>✓</span>}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

export function HistoryPanel({
  jobs,
  todayJobs = [],
  blockedDeviceIds,
  onJobAction,
  onEditMetadata,
  onArchiveConfirm,
  onDeleteConfirm,
}: HistoryPanelProps) {
  // v13.1.0: Liste des opérateurs officiels pour filtre Type
  const [operators, setOperators] = useState<string[]>([]);

  // Charger les opérateurs au montage
  useEffect(() => {
    fetchConfigWithProjects()
      .then((config: ConfigLists) => {
        setOperators(config.operators || []);
      })
      .catch(console.error);
  }, []);

  // État des contrôles
  const [groupBy, setGroupBy] = useState<GroupBy>('date');
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(new Set());
  const [includeToday, setIncludeToday] = useState(false);

  // Filtres actifs
  const [filterCadreurs, setFilterCadreurs] = useState<Set<string>>(new Set());
  const [filterCameras, setFilterCameras] = useState<Set<string>>(new Set());
  const [filterAgents, setFilterAgents] = useState<Set<string>>(new Set());
  const [filterStatuses, setFilterStatuses] = useState<Set<string>>(new Set());
  const [filterCrewTypes, setFilterCrewTypes] = useState<Set<string>>(new Set()); // v13.1.0

  // Combiner les jobs selon le toggle
  const allJobs = useMemo(() => {
    if (includeToday && todayJobs.length > 0) {
      return [...jobs, ...todayJobs];
    }
    return jobs;
  }, [jobs, todayJobs, includeToday]);

  // Extraire les options de filtres (v13.1.0: inclut operators pour crewTypes)
  const filterOptions = useMemo(() => extractFilterOptions(allJobs, operators), [allJobs, operators]);

  // Filtrer les jobs
  const filteredJobs = useMemo(() => {
    return allJobs.filter((job) => {
      // Filtres par critères
      if (filterCadreurs.size > 0 && !filterCadreurs.has(job.cadreur)) return false;
      if (filterCameras.size > 0 && !filterCameras.has(job.camera)) return false;
      if (filterAgents.size > 0) {
        // v13.2.1: Afficher "Agent web" au lieu du nom du token pour les agents web
        const agentLabel = isWebAgent(job) ? 'Agent web' : cleanAgentName(job.agent_id);
        if (!filterAgents.has(agentLabel)) return false;
      }
      if (filterStatuses.size > 0 && !filterStatuses.has(job.status)) return false;
      // v13.1.0: Filtre par type (Équipe/Invités)
      if (filterCrewTypes.size > 0 && !filterCrewTypes.has(getCrewType(job.cadreur, operators))) return false;

      return true;
    });
  }, [allJobs, filterCadreurs, filterCameras, filterAgents, filterStatuses, filterCrewTypes, operators]);

  // Grouper les jobs filtrés
  const groupedJobs = useMemo(() => {
    const groups = new Map<string, Job[]>();

    filteredJobs.forEach((job) => {
      const key = getGroupKey(job, groupBy);
      if (!groups.has(key)) {
        groups.set(key, []);
      }
      groups.get(key)!.push(job);
    });

    // Trier les groupes
    const sortedKeys = Array.from(groups.keys()).sort((a, b) => {
      if (groupBy === 'date') {
        return b.localeCompare(a); // Plus récent en premier
      }
      if (groupBy === 'status') {
        const order = { success: 0, error: 1, other: 2 };
        return (order[a as keyof typeof order] ?? 3) - (order[b as keyof typeof order] ?? 3);
      }
      return a.localeCompare(b); // Alphabétique
    });

    return sortedKeys.map((key) => ({
      key,
      jobs: groups.get(key)!.sort((a, b) => b.created_at - a.created_at),
      stats: computeGroupStats(groups.get(key)!),
    }));
  }, [filteredJobs, groupBy]);

  // Stats globales des résultats filtrés
  const globalStats = useMemo(() => computeGroupStats(filteredJobs), [filteredJobs]);

  // Toggle un groupe
  const toggleGroup = (key: string) => {
    const newExpanded = new Set(expandedGroups);
    if (newExpanded.has(key)) {
      newExpanded.delete(key);
    } else {
      newExpanded.add(key);
    }
    setExpandedGroups(newExpanded);
  };

  // Tout déplier / replier
  const toggleAllGroups = () => {
    if (expandedGroups.size === groupedJobs.length) {
      setExpandedGroups(new Set());
    } else {
      setExpandedGroups(new Set(groupedJobs.map((g) => g.key)));
    }
  };

  // Nombre de filtres actifs (v13.1.0: inclut filterCrewTypes)
  const activeFiltersCount =
    filterCadreurs.size + filterCameras.size + filterAgents.size + filterStatuses.size + filterCrewTypes.size;

  // Effacer tous les filtres
  const clearAllFilters = () => {
    setFilterCadreurs(new Set());
    setFilterCameras(new Set());
    setFilterAgents(new Set());
    setFilterStatuses(new Set());
    setFilterCrewTypes(new Set()); // v13.1.0
  };

  if (jobs.length === 0) {
    return (
      <div className="text-center py-8 text-ogmit-text-muted">
        Aucune tâche dans l'historique
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Barre de contrôle unique */}
      <div className="bg-ogmit-card rounded-lg border border-ogmit-border p-2">
        <div className="flex flex-wrap items-center gap-2">
          {/* Sélecteur "Grouper par" */}
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-ogmit-text-muted whitespace-nowrap">Grouper :</span>
            <select
              value={groupBy}
              onChange={(e) => {
                setGroupBy(e.target.value as GroupBy);
                setExpandedGroups(new Set());
              }}
              className="bg-ogmit-bg border border-ogmit-border rounded px-2 py-1 text-xs text-ogmit-text focus:outline-none focus:ring-1 focus:ring-ogmit-accent"
            >
              <option value="date">📅 Date</option>
              <option value="cadreur">👤 Cadreur</option>
              <option value="camera">🎥 Caméra</option>
              <option value="agent">💻 Agent</option>
              <option value="status">✓ Statut</option>
            </select>
          </div>

          {/* Toggle "Inclure aujourd'hui" */}
          {todayJobs.length > 0 && (
            <button
              onClick={() => setIncludeToday(!includeToday)}
              className={`flex items-center gap-1.5 px-2 py-1 rounded border text-xs transition-colors ${
                includeToday
                  ? 'bg-ogmit-accent/20 border-ogmit-accent text-ogmit-accent'
                  : 'bg-ogmit-bg border-ogmit-border text-ogmit-text-muted hover:border-ogmit-text-muted'
              }`}
              title={includeToday ? "Exclure les tâches d'aujourd'hui" : "Inclure les tâches d'aujourd'hui"}
            >
              <CalendarPlus className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">+Aujourd'hui</span>
              {includeToday && <span className="text-[10px]">({todayJobs.length})</span>}
            </button>
          )}

          {/* Séparateur */}
          <div className="w-px h-5 bg-ogmit-border hidden sm:block" />

          {/* Filtres inline */}
          <FilterDropdown
            label="Cadreur"
            icon={User}
            options={filterOptions.cadreurs}
            selected={filterCadreurs}
            onChange={setFilterCadreurs}
          />
          <FilterDropdown
            label="Caméra"
            icon={Camera}
            options={filterOptions.cameras}
            selected={filterCameras}
            onChange={setFilterCameras}
          />
          <FilterDropdown
            label="Agent"
            icon={Monitor}
            options={filterOptions.agents}
            selected={filterAgents}
            onChange={setFilterAgents}
          />
          <FilterDropdown
            label="Statut"
            icon={CheckCircle2}
            options={filterOptions.statuses}
            selected={filterStatuses}
            onChange={setFilterStatuses}
          />
          {/* v13.1.0: Filtre Type (Équipe/Invités) */}
          <FilterDropdown
            label="Type"
            icon={Users}
            options={filterOptions.crewTypes}
            selected={filterCrewTypes}
            onChange={setFilterCrewTypes}
          />

          {/* Séparateur */}
          <div className="w-px h-5 bg-ogmit-border hidden sm:block" />

          {/* Stats globales compactes */}
          <div className="flex items-center gap-1.5 text-xs">
            <span className="text-ogmit-text font-medium">{globalStats.count}</span>
            <span className="text-ogmit-text-muted">•</span>
            <span className="text-ogmit-accent font-medium">{formatBytes(globalStats.totalSize)}</span>
            {globalStats.successCount > 0 && (
              <>
                <span className="text-ogmit-text-muted">•</span>
                <span className="text-emerald-400">{globalStats.successCount}✓</span>
              </>
            )}
            {globalStats.errorCount > 0 && (
              <>
                <span className="text-ogmit-text-muted">•</span>
                <span className="text-red-400">{globalStats.errorCount}✗</span>
              </>
            )}
          </div>

          {/* Spacer flexible */}
          <div className="flex-1" />

          {/* Boutons d'action */}
          <div className="flex items-center gap-1">
            <button
              onClick={toggleAllGroups}
              className="p-1.5 rounded hover:bg-ogmit-bg text-ogmit-text-muted hover:text-ogmit-text transition-colors"
              title={expandedGroups.size === groupedJobs.length ? 'Tout replier' : 'Tout déplier'}
            >
              <ChevronsUpDown className="w-4 h-4" />
            </button>
            {activeFiltersCount > 0 && (
              <button
                onClick={clearAllFilters}
                className="p-1.5 rounded hover:bg-red-500/10 text-red-400 hover:text-red-300 transition-colors"
                title="Réinitialiser les filtres"
              >
                <RotateCcw className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Liste des groupes */}
      {filteredJobs.length === 0 ? (
        <div className="text-center py-8 text-ogmit-text-muted">
          Aucune tâche ne correspond aux filtres
        </div>
      ) : (
        <div className="space-y-2">
          {groupedJobs.map((group) => (
            <GroupSection
              key={group.key}
              groupKey={group.key}
              groupBy={groupBy}
              jobs={group.jobs}
              stats={group.stats}
              isExpanded={expandedGroups.has(group.key)}
              onToggle={() => toggleGroup(group.key)}
              blockedDeviceIds={blockedDeviceIds}
              onJobAction={onJobAction}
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
