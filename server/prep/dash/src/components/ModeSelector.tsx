// Sélecteur de mode Pipeline (Manuel / Semi-Auto / Full-Auto)
import { useState } from 'react';
import { Settings, Zap, Hand, AlertTriangle, X } from 'lucide-react';
import type { PipelineMode } from '../services/api';

interface ModeSelectorProps {
  currentMode: PipelineMode;
  onModeChange: (mode: PipelineMode, stopCurrentTask?: boolean) => void;
  hasRunningTasks: boolean;
  disabled?: boolean;
}

// Labels et descriptions des modes (MANUAL retiré, SEMI_AUTO renommé en Manuel)
const MODE_INFO: Record<PipelineMode, { label: string; icon: React.ReactNode; description: string; color: string } | null> = {
  MANUAL: null,  // Mode retiré de l'interface
  SEMI_AUTO: {
    label: 'Manuel',
    icon: <Hand className="w-4 h-4" />,
    description: 'Un bouton "Traiter" par tâche',
    color: 'text-gray-400',
  },
  FULL_AUTO: {
    label: 'Automatique',
    icon: <Zap className="w-4 h-4" />,
    description: 'Tout automatique (sync, scan, proxy)',
    color: 'text-emerald-400',
  },
};

export function ModeSelector({ currentMode, onModeChange, hasRunningTasks, disabled }: ModeSelectorProps) {
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [pendingMode, setPendingMode] = useState<PipelineMode | null>(null);

  const handleModeClick = (mode: PipelineMode) => {
    if (mode === currentMode || disabled) return;

    // Si on passe vers SEMI_AUTO (Manuel) et qu'il y a des tâches en cours, demander confirmation
    if (mode === 'SEMI_AUTO' && hasRunningTasks) {
      setPendingMode(mode);
      setShowConfirmModal(true);
    } else {
      onModeChange(mode);
    }
  };

  const handleConfirm = (stopCurrentTask: boolean) => {
    if (pendingMode) {
      onModeChange(pendingMode, stopCurrentTask);
    }
    setShowConfirmModal(false);
    setPendingMode(null);
  };

  const handleCancel = () => {
    setShowConfirmModal(false);
    setPendingMode(null);
  };

  return (
    <>
      <div className="space-y-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide">
          <Settings className="w-3.5 h-3.5" />
          Mode Pipeline
        </div>

        <div className="space-y-1">
          {(Object.keys(MODE_INFO) as PipelineMode[]).map((mode) => {
            const info = MODE_INFO[mode];
            // Ne pas afficher les modes retirés (null)
            if (!info) return null;
            const isSelected = mode === currentMode;

            return (
              <button
                key={mode}
                onClick={() => handleModeClick(mode)}
                disabled={disabled}
                className={`
                  w-full flex items-center gap-3 px-3 py-2 rounded text-left transition-all
                  ${isSelected
                    ? `bg-ogmit-primary/20 border border-ogmit-primary ${info.color}`
                    : 'bg-ogmit-card-hover border border-transparent text-ogmit-text-muted hover:border-ogmit-border'
                  }
                  ${disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}
                `}
              >
                <div className={`flex-shrink-0 ${isSelected ? info.color : ''}`}>
                  {info.icon}
                </div>
                <div className="flex-1 min-w-0">
                  <div className={`text-sm font-medium ${isSelected ? info.color : ''}`}>
                    {info.label}
                  </div>
                  <div className="text-xs text-ogmit-text-muted truncate">
                    {info.description}
                  </div>
                </div>
                {isSelected && (
                  <div className={`w-2 h-2 rounded-full ${info.color.replace('text-', 'bg-')}`} />
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Modal de confirmation */}
      {showConfirmModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-ogmit-card border border-ogmit-border rounded-lg shadow-xl max-w-md w-full mx-4">
            <div className="p-4 border-b border-ogmit-border flex items-center justify-between">
              <div className="flex items-center gap-2 text-yellow-400">
                <AlertTriangle className="w-5 h-5" />
                <span className="font-semibold">Changement de mode</span>
              </div>
              <button
                onClick={handleCancel}
                className="text-ogmit-text-muted hover:text-ogmit-text"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 space-y-4">
              <p className="text-sm text-ogmit-text">
                Des tâches sont actuellement en cours de traitement.
                Que souhaitez-vous faire ?
              </p>

              <div className="space-y-2">
                <button
                  onClick={() => handleConfirm(false)}
                  className="w-full px-4 py-2 bg-blue-500/20 hover:bg-blue-500/30 text-blue-400 rounded text-sm transition-colors"
                >
                  Laisser finir les tâches en cours
                </button>

                <button
                  onClick={() => handleConfirm(true)}
                  className="w-full px-4 py-2 bg-red-500/20 hover:bg-red-500/30 text-red-400 rounded text-sm transition-colors"
                >
                  Arrêter tout immédiatement
                </button>

                <button
                  onClick={handleCancel}
                  className="w-full px-4 py-2 bg-ogmit-card-hover hover:bg-ogmit-border text-ogmit-text-muted rounded text-sm transition-colors"
                >
                  Annuler
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
