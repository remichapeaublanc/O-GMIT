// Badge de statut pour les jobs
import type { JobStatus } from '../types/api';
import { isRunningStatus, isErrorStatus, isSuccessStatus, isPendingStatus } from '../types/api';

interface StatusBadgeProps {
  status: JobStatus;
  className?: string;
}

const statusConfig: Record<string, { label: string; color: string; pulse?: boolean }> = {
  PENDING: { label: 'En attente', color: 'bg-blue-500' },
  DELTA: { label: 'Delta', color: 'bg-purple-500' },
  RUNNING: { label: 'En cours', color: 'bg-green-500', pulse: true },
  PAUSED: { label: 'En pause', color: 'bg-yellow-500' },
  PAUSING: { label: 'Mise en pause...', color: 'bg-yellow-400', pulse: true },
  RESUMING: { label: 'Reprise...', color: 'bg-green-400', pulse: true },
  CANCELLING: { label: 'Annulation...', color: 'bg-red-400', pulse: true },
  CANCELLED: { label: 'Annulé', color: 'bg-gray-500' },
  VERIFYING_SERVER: { label: 'Vérification', color: 'bg-blue-400', pulse: true },
  VERIFIED_OK: { label: 'Vérifié OK', color: 'bg-emerald-600' },
  EJECTED: { label: 'Éjecté', color: 'bg-emerald-700' },
  FAILED: { label: 'Échec', color: 'bg-red-600' },
  CORRUPTED: { label: 'Corrompu', color: 'bg-red-700' },
  TRANSFER_ERROR: { label: 'Erreur transfert', color: 'bg-red-500' },
  DISCONNECTED: { label: 'Déconnecté', color: 'bg-orange-500' },
  RESUME_AVAILABLE: { label: 'Reprise dispo', color: 'bg-amber-500' },
  REPAIR_AVAILABLE: { label: 'Réparation dispo', color: 'bg-orange-600' },
  REVERIFY: { label: 'Re-vérification', color: 'bg-blue-500', pulse: true },
  REPAIR_NEEDED: { label: 'Réparation requise', color: 'bg-orange-700' },
};

export function StatusBadge({ status, className = '' }: StatusBadgeProps) {
  const config = statusConfig[status] || { label: status, color: 'bg-gray-500' };

  return (
    <span
      className={`
        inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium text-white
        ${config.color}
        ${config.pulse ? 'animate-pulse' : ''}
        ${className}
      `}
    >
      {config.pulse && (
        <span className="w-1.5 h-1.5 bg-white rounded-full animate-ping" />
      )}
      {config.label}
    </span>
  );
}

// Icône de statut (pour la sidebar)
export function StatusIcon({ status }: { status: JobStatus }) {
  if (isRunningStatus(status)) {
    return <span className="w-2 h-2 bg-green-500 rounded-full animate-pulse" />;
  }
  if (isErrorStatus(status)) {
    return <span className="w-2 h-2 bg-red-500 rounded-full" />;
  }
  if (isSuccessStatus(status)) {
    return <span className="w-2 h-2 bg-emerald-500 rounded-full" />;
  }
  if (isPendingStatus(status)) {
    return <span className="w-2 h-2 bg-blue-500 rounded-full" />;
  }
  return <span className="w-2 h-2 bg-gray-500 rounded-full" />;
}
