// Badge de statut pour les jobs
import type { JobStatus } from '../types/api';

interface StatusBadgeProps {
  status: JobStatus;
  className?: string;
}

const statusConfig: Record<string, { label: string; color: string; pulse?: boolean }> = {
  // États actifs
  PENDING: { label: 'En attente', color: 'bg-blue-500' },
  RUNNING: { label: 'En cours', color: 'bg-green-500', pulse: true },
  PAUSED: { label: 'En pause', color: 'bg-yellow-500' },

  // États transitoires
  PAUSING: { label: 'Mise en pause...', color: 'bg-yellow-400', pulse: true },
  RESUMING: { label: 'Reprise...', color: 'bg-green-400', pulse: true },
  CANCELLING: { label: 'Annulation...', color: 'bg-red-400', pulse: true },
  VERIFYING_SERVER: { label: 'Vérification', color: 'bg-blue-400', pulse: true },

  // États de succès
  VERIFIED_OK: { label: 'Vérifié OK', color: 'bg-emerald-600' },
  EJECTED: { label: 'Éjecté', color: 'bg-emerald-700' },

  // États d'erreur
  FAILED: { label: 'Échec', color: 'bg-red-600' },
  CORRUPTED: { label: 'Corrompu', color: 'bg-red-700' },
  TRANSFER_ERROR: { label: 'Erreur transfert', color: 'bg-red-500' },
  CANCELLED: { label: 'Annulé', color: 'bg-gray-500' },
  DISCONNECTED: { label: 'Déconnecté', color: 'bg-orange-500' },

  // États de réparation
  REVERIFY: { label: 'Re-vérification', color: 'bg-blue-500', pulse: true },
  REPAIR_NEEDED: { label: 'Réparation requise', color: 'bg-orange-700' },

  // v10.19.6: Statuts legacy pour rétrocompatibilité temporaire
  // Ces statuts ne devraient plus être créés par l'API/Agent après v10.19.6
  // Affichés comme "Legacy" pour signaler qu'ils sont obsolètes
  RESUME_AVAILABLE: { label: '⚠️ Legacy', color: 'bg-gray-600' },
  REPAIR_AVAILABLE: { label: '⚠️ Legacy', color: 'bg-gray-600' },
  DELTA: { label: '⚠️ Legacy', color: 'bg-gray-600' },
  DELTA_DETECTED: { label: '⚠️ Legacy', color: 'bg-gray-600' },
  DUPLICATE_DETECTED: { label: '⚠️ Legacy', color: 'bg-gray-600' },
  PRESCAN_NEW: { label: '⚠️ Legacy', color: 'bg-gray-600' },
  RETRYING: { label: '⚠️ Legacy', color: 'bg-gray-600' },
  TRANSFER_COMPLETE: { label: '⚠️ Legacy', color: 'bg-gray-600' },
  BLOCKED: { label: '⚠️ Legacy', color: 'bg-gray-600' },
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

