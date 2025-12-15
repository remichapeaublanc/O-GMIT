// Liste des tâches groupées par section (composant legacy, remplacé par SmartSorter)
import { FileVideo, ChevronDown, ChevronUp } from 'lucide-react';
import { useState } from 'react';
import { TaskCard } from './TaskCard';
import type { PrepTask, EncodingProgress } from '../types/api';
import { isRunningStatus, isPendingStatus, isCompletedStatus, isErrorStatus, isPausedStatus, isPausedMidTranscode } from '../types/api';
import type { PipelineMode } from '../services/api';

// Type local (anciennement dans ActionBar)
type FilterType = 'all' | 'running' | 'pending' | 'paused' | 'completed' | 'error';

interface TasksListProps {
  tasks: PrepTask[];
  filter: FilterType;
  pipelineMode: PipelineMode;
  encodingProgress?: EncodingProgress | null;  // Progression FFmpeg en temps réel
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
}

export function TasksList({
  tasks,
  filter,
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
}: TasksListProps) {
  const [showCompleted, setShowCompleted] = useState(false);

  // Filtrer les tâches
  // Note: PAUSED_MID_TRANSCODE est considéré comme "running" car FFmpeg est juste gelé
  const filteredTasks = tasks.filter((task) => {
    if (filter === 'all') return true;
    if (filter === 'running') return isRunningStatus(task.status) || isPausedMidTranscode(task.status);
    if (filter === 'pending') return isPendingStatus(task.status);
    if (filter === 'paused') return isPausedStatus(task.status);
    if (filter === 'completed') return isCompletedStatus(task.status);
    if (filter === 'error') return isErrorStatus(task.status);
    return true;
  });

  // Séparer par catégories
  // PAUSED_MID_TRANSCODE va avec "running" car c'est juste FFmpeg en pause
  const runningTasks = filteredTasks.filter((t) => isRunningStatus(t.status) || isPausedMidTranscode(t.status));
  const pendingTasks = filteredTasks.filter((t) => isPendingStatus(t.status) && !isRunningStatus(t.status));
  const pausedTasks = filteredTasks.filter((t) => isPausedStatus(t.status));
  const completedTasks = filteredTasks.filter((t) => isCompletedStatus(t.status));
  const errorTasks = filteredTasks.filter((t) => isErrorStatus(t.status));

  // Si filtre spécifique, ne pas grouper
  if (filter !== 'all') {
    return (
      <div className="space-y-3">
        {filteredTasks.length === 0 ? (
          <EmptyState filter={filter} />
        ) : (
          filteredTasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              pipelineMode={pipelineMode}
              encodingProgress={encodingProgress?.task_id === task.id ? encodingProgress : null}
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
            />
          ))
        )}
      </div>
    );
  }

  // Affichage groupé
  return (
    <div className="space-y-6">
      {/* Erreurs (toujours en haut) */}
      {errorTasks.length > 0 && (
        <Section title="Erreurs" count={errorTasks.length} color="red" defaultOpen>
          {errorTasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              pipelineMode={pipelineMode}
              encodingProgress={encodingProgress?.task_id === task.id ? encodingProgress : null}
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
            />
          ))}
        </Section>
      )}

      {/* En cours */}
      {runningTasks.length > 0 && (
        <Section title="En cours" count={runningTasks.length} color="blue" defaultOpen>
          {runningTasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              pipelineMode={pipelineMode}
              encodingProgress={encodingProgress?.task_id === task.id ? encodingProgress : null}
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
            />
          ))}
        </Section>
      )}

      {/* En attente */}
      {pendingTasks.length > 0 && (
        <Section title="En attente" count={pendingTasks.length} color="gray" defaultOpen>
          {pendingTasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              pipelineMode={pipelineMode}
              encodingProgress={encodingProgress?.task_id === task.id ? encodingProgress : null}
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
            />
          ))}
        </Section>
      )}

      {/* En pause */}
      {pausedTasks.length > 0 && (
        <Section title="En pause" count={pausedTasks.length} color="yellow" defaultOpen>
          {pausedTasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              pipelineMode={pipelineMode}
              encodingProgress={encodingProgress?.task_id === task.id ? encodingProgress : null}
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
            />
          ))}
        </Section>
      )}

      {/* Terminées (collapsible) */}
      {completedTasks.length > 0 && (
        <Section
          title="Terminées"
          count={completedTasks.length}
          color="green"
          defaultOpen={showCompleted}
          onToggle={() => setShowCompleted(!showCompleted)}
        >
          {completedTasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              pipelineMode={pipelineMode}
              encodingProgress={encodingProgress?.task_id === task.id ? encodingProgress : null}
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
            />
          ))}
        </Section>
      )}

      {/* État vide */}
      {filteredTasks.length === 0 && <EmptyState filter="all" />}
    </div>
  );
}

// Section collapsible
interface SectionProps {
  title: string;
  count: number;
  color: 'red' | 'blue' | 'gray' | 'green' | 'yellow';
  defaultOpen?: boolean;
  onToggle?: () => void;
  children: React.ReactNode;
}

const COLOR_MAP = {
  red: 'text-red-400',
  blue: 'text-blue-400',
  gray: 'text-gray-400',
  green: 'text-emerald-400',
  yellow: 'text-yellow-400',
};

function Section({ title, count, color, defaultOpen = false, onToggle, children }: SectionProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const open = onToggle ? defaultOpen : isOpen;
  const toggle = onToggle ?? (() => setIsOpen(!isOpen));

  return (
    <div>
      <button
        onClick={toggle}
        className="w-full flex items-center justify-between py-2 px-1 text-left hover:bg-ogmit-card-hover/50 rounded transition-colors"
      >
        <div className="flex items-center gap-2">
          <span className={`text-sm font-semibold ${COLOR_MAP[color]}`}>{title}</span>
          <span className="text-xs text-ogmit-text-muted">({count})</span>
        </div>
        {open ? (
          <ChevronUp className="w-4 h-4 text-ogmit-text-muted" />
        ) : (
          <ChevronDown className="w-4 h-4 text-ogmit-text-muted" />
        )}
      </button>

      {open && <div className="space-y-3 mt-2">{children}</div>}
    </div>
  );
}

// État vide
function EmptyState({ filter }: { filter: FilterType }) {
  const messages: Record<FilterType, string> = {
    all: 'Aucune tâche de préparation',
    running: 'Aucune tâche en cours',
    pending: 'Aucune tâche en attente',
    paused: 'Aucune tâche en pause',
    completed: 'Aucune tâche terminée',
    error: 'Aucune erreur',
  };

  return (
    <div className="p-8 text-center text-ogmit-text-muted bg-ogmit-card border border-ogmit-border rounded-lg">
      <FileVideo className="w-12 h-12 mx-auto mb-4 opacity-50" />
      <p>{messages[filter]}</p>
      {filter === 'all' && (
        <p className="text-sm mt-2">Cliquez sur "Sync depuis Backup" pour importer les jobs terminés</p>
      )}
    </div>
  );
}
