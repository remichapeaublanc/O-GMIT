// Dialog de confirmation pour carte DUPLICATE
// v10.19.3: Crée un nouveau job avec prescan_validated=true pour éviter re-vérification par l'agent
import { useState } from 'react';
import type { AvailableCard } from '../../types/api';
import { displayPath } from '../../types/api';
import { createJob } from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import { X, Copy } from 'lucide-react';

interface DuplicateDialogProps {
  card: AvailableCard;
  params: {
    agent_id: string;
    drive_mountpoint: string;
    project_name: string;
    cadreur: string;
    camera: string;
    shoot_date: string;
  };
  onClose: () => void;
  onAction?: () => void;
}

export function DuplicateDialog({ card, params, onClose, onAction }: DuplicateDialogProps) {
  const { showToast } = useToast();
  const [loading, setLoading] = useState(false);

  const originalJob = card.original_job;

  const handleCancel = () => {
    onClose();
  };

  const handleNewCopy = async () => {
    // v10.19.3: Créer un nouveau job avec prescan_validated=true
    // Cela indique à l'agent de NE PAS refaire l'identification (skip DUPLICATE_DETECTED)
    setLoading(true);
    try {
      await createJob({
        ...params,
        prescan_validated: true,  // Skip re-identification par l'agent
      } as Parameters<typeof createJob>[0]);
      showToast('Nouvelle copie lancée !', 'success', '🚀');
      onAction?.();
      onClose();
    } catch (error) {
      console.error(error);
      showToast('Erreur lors de la création', 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-ogmit-card border border-ogmit-border rounded-lg shadow-xl max-w-lg w-full mx-4">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-ogmit-border">
          <h2 className="text-lg font-semibold text-ogmit-text">
            ⚠️ Carte déjà transférée
          </h2>
          <button onClick={handleCancel} className="p-1 hover:bg-ogmit-border rounded transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-4">
          <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4 mb-4">
            <p className="text-yellow-400 font-medium mb-2">
              Cette carte a déjà été transférée !
            </p>
            {originalJob && (
              <ul className="text-sm text-ogmit-text-muted space-y-1">
                <li><span className="text-ogmit-text-muted">Projet :</span> {originalJob.project_name}</li>
                <li><span className="text-ogmit-text-muted">Cadreur :</span> {originalJob.cadreur}</li>
                <li><span className="text-ogmit-text-muted">Date :</span> {originalJob.shoot_date}</li>
                <li><span className="text-ogmit-text-muted">Statut :</span> {originalJob.status}</li>
                <li>
                  <span className="text-ogmit-text-muted">Chemin :</span>{' '}
                  <code className="text-xs bg-ogmit-bg px-1 rounded break-all">
                    {displayPath(originalJob.final_path || originalJob.destination_path)}
                  </code>
                </li>
              </ul>
            )}
          </div>

          <p className="text-ogmit-text-muted text-sm">Que voulez-vous faire ?</p>
        </div>

        {/* Actions */}
        <div className="flex gap-2 p-4 border-t border-ogmit-border">
          <button
            onClick={handleCancel}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-red-500/20 text-red-400 rounded-lg hover:bg-red-500/30 transition-colors"
          >
            <X className="w-4 h-4" />
            Annuler
          </button>
          <button
            onClick={handleNewCopy}
            disabled={loading}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-orange-500/20 text-orange-400 rounded-lg hover:bg-orange-500/30 transition-colors disabled:opacity-50"
          >
            <Copy className="w-4 h-4" />
            {loading ? '...' : 'Nouvelle copie quand même'}
          </button>
        </div>
      </div>
    </div>
  );
}
