// Compteurs statistiques - Ligne compacte horizontale (affichage seul)
import { LayoutList, Clock, Loader2, Pause, CheckCircle, AlertCircle } from 'lucide-react';
import type { PrepStats } from '../types/api';

interface StatsCardsProps {
  stats: PrepStats | null;
}

export function StatsCards({ stats }: StatsCardsProps) {
  // Calcul des stats avec les bons statuts API
  const taskStats = stats?.task_stats || {};

  const total = Object.values(taskStats).reduce((sum, val) => sum + (val || 0), 0);

  const pending = (taskStats.READY || 0) +
                  (taskStats.SYNCED || 0) +
                  (taskStats.SCANNED || 0) +
                  (taskStats.QUEUED || 0);

  const running = (taskStats.SCANNING || 0) +
                  (taskStats.PROXYING || 0);

  const paused = (taskStats.PAUSED || 0) +
                 (taskStats.PAUSED_MID_TRANSCODE || 0);

  // DONE uniquement pour "Terminées"
  const completed = taskStats.DONE || 0;

  // ERROR + DONE_WITH_ERRORS pour "Erreurs"
  const errors = (taskStats.ERROR || 0) +
                 (taskStats.DONE_WITH_ERRORS || 0);

  const counters: {
    label: string;
    value: number;
    icon: React.ElementType;
    color: string;
    spin?: boolean;
  }[] = [
    {
      label: 'Total',
      value: total,
      icon: LayoutList,
      color: 'text-ogmit-text-muted',
    },
    {
      label: 'En attente',
      value: pending,
      icon: Clock,
      color: 'text-cyan-400',
    },
    {
      label: 'En cours',
      value: running,
      icon: Loader2,
      color: 'text-blue-400',
      spin: true,
    },
    {
      label: 'En pause',
      value: paused,
      icon: Pause,
      color: 'text-yellow-400',
    },
    {
      label: 'Terminées',
      value: completed,
      icon: CheckCircle,
      color: 'text-emerald-400',
    },
    {
      label: 'Erreurs',
      value: errors,
      icon: AlertCircle,
      color: 'text-red-400',
    },
  ];

  return (
    <div className="flex flex-wrap items-center gap-2 p-2 bg-ogmit-card border border-ogmit-border rounded-lg">
      {counters.map((counter) => {
        const Icon = counter.icon;

        return (
          <div
            key={counter.label}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md ${counter.color}`}
          >
            <Icon
              className={`w-4 h-4 ${counter.spin && counter.value > 0 ? 'animate-spin' : ''}`}
            />
            <span className="font-semibold">{counter.value}</span>
            <span className="text-sm opacity-80">{counter.label}</span>
          </div>
        );
      })}
    </div>
  );
}
