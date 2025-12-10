// Badge de statut
import { Loader2 } from 'lucide-react';
import { TaskStatus, getStatusColor, getStatusBgColor, getStatusLabel, isRunningStatus } from '../types/api';

interface StatusBadgeProps {
  status: TaskStatus | string;
  size?: 'sm' | 'md';
}

export function StatusBadge({ status, size = 'sm' }: StatusBadgeProps) {
  const isRunning = isRunningStatus(status);
  const sizeClasses = size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-3 py-1 text-sm';

  return (
    <span
      className={`inline-flex items-center gap-1 rounded border font-medium ${sizeClasses} ${getStatusBgColor(status)} ${getStatusColor(status)}`}
    >
      {isRunning && <Loader2 className="w-3 h-3 animate-spin" />}
      {getStatusLabel(status)}
    </span>
  );
}
