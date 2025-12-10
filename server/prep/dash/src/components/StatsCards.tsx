// Cartes de statistiques
import { Clock, Loader2, CheckCircle, AlertCircle } from 'lucide-react';
import type { PrepStats } from '../types/api';

interface StatsCardsProps {
  stats: PrepStats | null;
}

export function StatsCards({ stats }: StatsCardsProps) {
  // Calcul des stats
  const pending = (stats?.task_stats?.PENDING || 0) +
                  (stats?.task_stats?.SYNCED || 0) +
                  (stats?.task_stats?.SCANNED || 0) +
                  (stats?.task_stats?.EXTRACTED || 0);

  const running = (stats?.task_stats?.SCANNING || 0) +
                  (stats?.task_stats?.EXTRACTING || 0) +
                  (stats?.task_stats?.PROXYING || 0);

  const completed = (stats?.task_stats?.COMPLETED || 0) +
                    (stats?.task_stats?.COMPLETED_WITH_ERRORS || 0);

  const errors = stats?.task_stats?.ERROR || 0;

  const cards = [
    {
      label: 'En attente',
      value: pending,
      icon: Clock,
      color: 'text-gray-400',
      bgColor: 'bg-gray-500/10',
    },
    {
      label: 'En cours',
      value: running,
      icon: Loader2,
      color: 'text-blue-400',
      bgColor: 'bg-blue-500/10',
      spin: true,
    },
    {
      label: 'Terminées',
      value: completed,
      icon: CheckCircle,
      color: 'text-emerald-400',
      bgColor: 'bg-emerald-500/10',
    },
    {
      label: 'Erreurs',
      value: errors,
      icon: AlertCircle,
      color: 'text-red-400',
      bgColor: 'bg-red-500/10',
    },
  ];

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      {cards.map((card) => (
        <div
          key={card.label}
          className="bg-ogmit-card border border-ogmit-border rounded-lg p-4"
        >
          <div className="flex items-center gap-2 mb-2">
            <div className={`p-1.5 rounded ${card.bgColor}`}>
              <card.icon
                className={`w-4 h-4 ${card.color} ${card.spin ? 'animate-spin' : ''}`}
              />
            </div>
            <span className="text-sm text-ogmit-text-muted">{card.label}</span>
          </div>
          <span className={`text-2xl font-bold ${card.color}`}>{card.value}</span>
        </div>
      ))}
    </div>
  );
}
