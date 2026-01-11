// SmartSorter - Trieur intelligent multi-critères pour B2 Prep
// Adapté du HistoryPanel de B1 Backup - Affiche les TaskCard directement
import { useState, useMemo, useEffect, useCallback } from 'react';
import type { PrepTask, EncodingProgress } from '../types/api';
import { formatBytes, isCompletedStatus, isErrorStatus, isRunningStatus, isPausedStatus } from '../types/api';
import { TaskCard } from './TaskCard';
import type { PipelineMode } from '../services/api';
import {
  ChevronDown,
  ChevronUp,
  Calendar,
  User,
  Camera,
  FolderOpen,
  CheckCircle2,
  RotateCcw,
  ChevronsUpDown,
  FileVideo,
} from 'lucide-react';

// Types de groupement disponibles
type GroupBy = 'status' | 'date' | 'project' | 'operator' | 'camera';

interface SmartSorterProps {
  tasks: PrepTask[];
  pipelineMode: PipelineMode;
  // v12.8.0: Map par task_id pour supporter plusieurs workers en parallèle
  encodingProgress?: Record<string, EncodingProgress>;
  onStartScan: (taskId: string) => void;
  onStartProxy: (taskId: string) => void;
  onProcess: (taskId: string) => void;
  onPause: (taskId: string) => void;
  onResume: (taskId: string) => void;
  onArchive: (taskId: string) => void;
  onDelete: (taskId: string) => void;
  onPauseFFmpeg: (taskId: string) => void;
  onResumeFFmpeg: (taskId: string) => void;
  onKillTask: (taskId: string) => void;
  // v4.1: Callback pour rafraîchir après changement de priorité
  onPriorityChange?: () => void;
}

interface GroupStats {
  count: number;
  totalSize: number;
  rushCount: number;
  successCount: number;
  errorCount: number;
  runningCount: number;
}

// Helper pour formater une date en français
function formatDateFr(dateStr: string): string {
  const date = new Date(dateStr);
  return date.toLocaleDateString('fr-FR', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

// Helper pour obtenir la clé de groupe d'un task
function getGroupKey(task: PrepTask, groupBy: GroupBy): string {
  switch (groupBy) {
    case 'date':
      return task.shoot_date || 'Non définie';
    case 'project':
      return task.project_name || 'Non défini';
    case 'operator':
      return task.operator_name || 'Non défini';
    case 'camera':
      return task.camera_name || 'Non définie';
    case 'status':
      if (isErrorStatus(task.status)) return 'error';
      if (isRunningStatus(task.status)) return 'running';
      if (isPausedStatus(task.status)) return 'paused';
      if (isCompletedStatus(task.status)) return 'success';
      return 'pending';
    default:
      return 'all';
  }
}

// Helper pour obtenir le libellé d'un groupe
function getGroupLabel(key: string, groupBy: GroupBy): string {
  switch (groupBy) {
    case 'date':
      if (key === 'Non définie') return key;
      return formatDateFr(key);
    case 'status':
      if (key === 'error') return '✗ Erreurs';
      if (key === 'running') return '⟳ En cours';
      if (key === 'paused') return '⏸ En pause';
      if (key === 'success') return '✓ Terminées';
      return '⋯ En attente';
    default:
      return key;
  }
}

// Helper pour obtenir l'icône d'un groupe
function getGroupIcon(groupBy: GroupBy) {
  switch (groupBy) {
    case 'date':
      return Calendar;
    case 'project':
      return FolderOpen;
    case 'operator':
      return User;
    case 'camera':
      return Camera;
    case 'status':
      return CheckCircle2;
    default:
      return FolderOpen;
  }
}

// Couleur du header de groupe selon le type de statut
function getGroupColor(key: string, groupBy: GroupBy): string {
  if (groupBy !== 'status') return 'text-ogmit-accent';
  switch (key) {
    case 'error': return 'text-red-400';
    case 'running': return 'text-blue-400';
    case 'paused': return 'text-yellow-400';
    case 'success': return 'text-emerald-400';
    case 'pending': return 'text-gray-400';
    default: return 'text-ogmit-accent';
  }
}

// Calcul des stats d'un groupe
function computeGroupStats(tasks: PrepTask[]): GroupStats {
  return {
    count: tasks.length,
    totalSize: tasks.reduce((sum, t) => sum + (t.total_size || t.expected_size || 0), 0),
    rushCount: tasks.reduce((sum, t) => sum + (t.rush_count || 0), 0),
    successCount: tasks.filter((t) => isCompletedStatus(t.status)).length,
    errorCount: tasks.filter((t) => isErrorStatus(t.status)).length,
    runningCount: tasks.filter((t) => isRunningStatus(t.status)).length,
  };
}

// Extraire les valeurs uniques pour les filtres
function extractFilterOptions(tasks: PrepTask[]): {
  projects: string[];
  operators: string[];
  cameras: string[];
} {
  const projects = new Set<string>();
  const operators = new Set<string>();
  const cameras = new Set<string>();

  tasks.forEach((task) => {
    if (task.project_name) projects.add(task.project_name);
    if (task.operator_name) operators.add(task.operator_name);
    if (task.camera_name) cameras.add(task.camera_name);
  });

  return {
    projects: Array.from(projects).sort(),
    operators: Array.from(operators).sort(),
    cameras: Array.from(cameras).sort(),
  };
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

export function SmartSorter({
  tasks,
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
  onPriorityChange,
}: SmartSorterProps) {
  // État des contrôles - par défaut groupé par statut
  const [groupBy, setGroupBy] = useState<GroupBy>('status');
  // Par défaut : erreurs, en cours, en pause dépliés - en attente et terminées repliés
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(new Set(['error', 'running', 'paused']));

  // Filtres actifs
  const [filterProjects, setFilterProjects] = useState<Set<string>>(new Set());
  const [filterOperators, setFilterOperators] = useState<Set<string>>(new Set());
  const [filterCameras, setFilterCameras] = useState<Set<string>>(new Set());
  const [filterStatuses, setFilterStatuses] = useState<Set<string>>(new Set());

  // Extraire les options de filtres
  const filterOptions = useMemo(() => extractFilterOptions(tasks), [tasks]);

  // Helper pour obtenir le label de statut d'une tâche
  const getTaskStatusLabel = useCallback((task: PrepTask): string => {
    if (isErrorStatus(task.status)) return 'Erreurs';
    if (isRunningStatus(task.status)) return 'En cours';
    if (isPausedStatus(task.status)) return 'En pause';
    if (isCompletedStatus(task.status)) return 'Terminées';
    return 'En attente';
  }, []);

  // Options de statuts disponibles (dynamique basé sur les tâches présentes)
  const statusOptions = useMemo(() => {
    const statuses = new Set<string>();
    tasks.forEach((task) => {
      statuses.add(getTaskStatusLabel(task));
    });
    // Ordre préféré : Erreurs, En cours, En pause, En attente, Terminées
    const order = ['Erreurs', 'En cours', 'En pause', 'En attente', 'Terminées'];
    return order.filter((s) => statuses.has(s));
  }, [tasks, getTaskStatusLabel]);

  // Filtrer les tâches
  const filteredTasks = useMemo(() => {
    return tasks.filter((task) => {
      if (filterProjects.size > 0 && !filterProjects.has(task.project_name || '')) return false;
      if (filterOperators.size > 0 && !filterOperators.has(task.operator_name || '')) return false;
      if (filterCameras.size > 0 && !filterCameras.has(task.camera_name || '')) return false;
      if (filterStatuses.size > 0 && !filterStatuses.has(getTaskStatusLabel(task))) return false;
      return true;
    });
  }, [tasks, filterProjects, filterOperators, filterCameras, filterStatuses, getTaskStatusLabel]);

  // Grouper les tâches filtrées
  const groupedTasks = useMemo(() => {
    const groups = new Map<string, PrepTask[]>();

    filteredTasks.forEach((task) => {
      const key = getGroupKey(task, groupBy);
      if (!groups.has(key)) {
        groups.set(key, []);
      }
      groups.get(key)!.push(task);
    });

    // Trier les groupes
    const sortedKeys = Array.from(groups.keys()).sort((a, b) => {
      if (groupBy === 'date') {
        return b.localeCompare(a); // Plus récent en premier
      }
      if (groupBy === 'status') {
        // Ordre: erreurs, en cours, en pause, en attente, terminées
        const order = { error: 0, running: 1, paused: 2, pending: 3, success: 4 };
        return (order[a as keyof typeof order] ?? 5) - (order[b as keyof typeof order] ?? 5);
      }
      return a.localeCompare(b); // Alphabétique
    });

    return sortedKeys.map((key) => ({
      key,
      label: getGroupLabel(key, groupBy),
      tasks: groups.get(key)!,
      stats: computeGroupStats(groups.get(key)!),
    }));
  }, [filteredTasks, groupBy]);

  // Stats globales des résultats filtrés
  const globalStats = useMemo(() => computeGroupStats(filteredTasks), [filteredTasks]);

  // Auto-expand des groupes avec erreurs, en cours ou en pause
  useEffect(() => {
    if (groupBy === 'status') {
      const newExpanded = new Set<string>();
      groupedTasks.forEach(g => {
        // Déplier erreurs, en cours, en pause - replier en attente et terminées
        if (g.key === 'error' || g.key === 'running' || g.key === 'paused') {
          newExpanded.add(g.key);
        }
      });
      setExpandedGroups(newExpanded);
    }
  }, [groupBy, groupedTasks.length]);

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
    if (expandedGroups.size === groupedTasks.length) {
      setExpandedGroups(new Set());
    } else {
      setExpandedGroups(new Set(groupedTasks.map((g) => g.key)));
    }
  };

  // Nombre de filtres actifs
  const activeFiltersCount =
    filterProjects.size + filterOperators.size + filterCameras.size + filterStatuses.size;

  // Effacer tous les filtres
  const clearAllFilters = () => {
    setFilterProjects(new Set());
    setFilterOperators(new Set());
    setFilterCameras(new Set());
    setFilterStatuses(new Set());
  };

  const Icon = getGroupIcon(groupBy);

  // État vide
  if (tasks.length === 0) {
    return (
      <div className="p-8 text-center text-ogmit-text-muted bg-ogmit-card border border-ogmit-border rounded-lg">
        <FileVideo className="w-12 h-12 mx-auto mb-4 opacity-50" />
        <p>Aucune tâche de préparation</p>
        <p className="text-sm mt-2">Cliquez sur "Sync depuis Backup" pour importer les jobs terminés</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Barre de contrôle */}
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
              <option value="status">✓ Statut</option>
              <option value="date">📅 Date</option>
              <option value="project">📁 Projet</option>
              <option value="operator">👤 Opérateur</option>
              <option value="camera">🎥 Caméra</option>
            </select>
          </div>

          {/* Séparateur */}
          <div className="w-px h-5 bg-ogmit-border hidden sm:block" />

          {/* Filtres inline */}
          {statusOptions.length > 1 && (
            <FilterDropdown
              label="Statut"
              icon={CheckCircle2}
              options={statusOptions}
              selected={filterStatuses}
              onChange={setFilterStatuses}
            />
          )}
          {filterOptions.projects.length > 1 && (
            <FilterDropdown
              label="Projet"
              icon={FolderOpen}
              options={filterOptions.projects}
              selected={filterProjects}
              onChange={setFilterProjects}
            />
          )}
          <FilterDropdown
            label="Opérateur"
            icon={User}
            options={filterOptions.operators}
            selected={filterOperators}
            onChange={setFilterOperators}
          />
          <FilterDropdown
            label="Caméra"
            icon={Camera}
            options={filterOptions.cameras}
            selected={filterCameras}
            onChange={setFilterCameras}
          />

          {/* Séparateur */}
          <div className="w-px h-5 bg-ogmit-border hidden sm:block" />

          {/* Stats globales compactes */}
          <div className="flex items-center gap-1.5 text-xs">
            <span className="text-ogmit-text font-medium">{globalStats.count} tâche{globalStats.count > 1 ? 's' : ''}</span>
            <span className="text-ogmit-text-muted">•</span>
            <span className="text-ogmit-accent font-medium">{formatBytes(globalStats.totalSize)}</span>
            {globalStats.rushCount > 0 && (
              <>
                <span className="text-ogmit-text-muted">•</span>
                <span className="text-blue-400">{globalStats.rushCount} rushes</span>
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
              title={expandedGroups.size === groupedTasks.length ? 'Tout replier' : 'Tout déplier'}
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

      {/* Liste des groupes avec tâches */}
      {filteredTasks.length === 0 ? (
        <div className="p-8 text-center text-ogmit-text-muted bg-ogmit-card border border-ogmit-border rounded-lg">
          <p>Aucune tâche ne correspond aux filtres</p>
        </div>
      ) : (
        <div className="space-y-4">
          {groupedTasks.map((group) => (
            <div key={group.key} className="border border-ogmit-border rounded-lg overflow-hidden">
              {/* Header du groupe */}
              <button
                onClick={() => toggleGroup(group.key)}
                className="w-full flex items-center justify-between p-3 bg-ogmit-card hover:bg-ogmit-card-hover transition-colors"
              >
                <div className="flex items-center gap-2">
                  {expandedGroups.has(group.key) ? (
                    <ChevronUp className="w-4 h-4 text-ogmit-text-muted" />
                  ) : (
                    <ChevronDown className="w-4 h-4 text-ogmit-text-muted" />
                  )}
                  <Icon className={`w-4 h-4 ${getGroupColor(group.key, groupBy)}`} />
                  <span className={`text-sm font-semibold ${getGroupColor(group.key, groupBy)}`}>
                    {group.label}
                  </span>
                  <span className="text-xs text-ogmit-text-muted">
                    ({group.stats.count})
                  </span>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-ogmit-text-muted">{formatBytes(group.stats.totalSize)}</span>
                  {groupBy !== 'status' && (
                    <>
                      {group.stats.runningCount > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-blue-500/20 text-blue-400">
                          {group.stats.runningCount}⟳
                        </span>
                      )}
                      {group.stats.successCount > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-400">
                          {group.stats.successCount}✓
                        </span>
                      )}
                      {group.stats.errorCount > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-red-500/20 text-red-400">
                          {group.stats.errorCount}✗
                        </span>
                      )}
                    </>
                  )}
                </div>
              </button>

              {/* Contenu du groupe - TaskCards */}
              {expandedGroups.has(group.key) && (
                <div className="p-3 space-y-3 bg-ogmit-bg/30">
                  {group.tasks.map((task) => (
                    <TaskCard
                      key={task.id}
                      task={task}
                      pipelineMode={pipelineMode}
                      encodingProgress={encodingProgress?.[task.id] ?? null}
                      onStartScan={onStartScan}
                      onStartProxy={onStartProxy}
                      onProcess={onProcess}
                      onPause={onPause}
                      onResume={onResume}
                      onArchive={onArchive}
                      onDelete={onDelete}
                      onPauseFFmpeg={onPauseFFmpeg}
                      onResumeFFmpeg={onResumeFFmpeg}
                      onKillTask={onKillTask}
                      onPriorityChange={onPriorityChange}
                    />
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// Export des types si besoin
export type { GroupBy };
