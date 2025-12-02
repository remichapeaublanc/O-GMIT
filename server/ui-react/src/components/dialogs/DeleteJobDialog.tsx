// Dialog de confirmation pour supprimer définitivement un job bloqué (v10.19)
import { useState } from 'react';
import type { Job } from '../../types/api';
import { deleteJob } from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import { X, Trash2, AlertTriangle } from 'lucide-react';

interface DeleteJobDialogProps {
  job: Job;
  onClose: () => void;
  onAction?: () => void;
}

// Descriptions des statuts bloqués
const STATUS_DESCRIPTIONS: Record<string, string> = {
  DELTA_DETECTED: 'Fichiers partiellement existants - En attente de décision',
  DUPLICATE_DETECTED: 'Carte déjà transférée - En attente de décision',
  PRESCAN_NEW: 'Agent déconnecté pendant la création - Tâche orpheline',
};

export function DeleteJobDialog({ job, onClose, onAction }: DeleteJobDialogProps) {
  const { showToast } = useToast();
  const [loading, setLoading] = useState(false);

  const handleConfirm = async () => {
    setLoading(true);
    try {
      await deleteJob(job.id);
      showToast('Tâche supprimée définitivement', 'success', '🗑️');
      onAction?.();
      onClose();
    } catch (error) {
      console.error(error);
      showToast('Erreur lors de la suppression', 'error');
    } finally {
      setLoading(false);
    }
  };

  const statusDescription = STATUS_DESCRIPTIONS[job.status] || job.status;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-ogmit-card border border-ogmit-border rounded-lg shadow-xl max-w-md w-full mx-4">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-ogmit-border">
          <h2 className="text-lg font-semibold text-ogmit-text flex items-center gap-2">
            <Trash2 className="w-5 h-5 text-red-400" />
            Supprimer cette tâche ?
          </h2>
          <button onClick={onClose} className="p-1 hover:bg-ogmit-border rounded transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-4 space-y-4">
          {/* Warning */}
          <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4">
            <p className="text-red-400 font-medium mb-2 flex items-center gap-2">
              <AlertTriangle className="w-5 h-5" />
              Action irréversible
            </p>
            <p className="text-sm text-ogmit-text-muted">
              Cette tâche sera supprimée définitivement du fichier JSON.
              Un backup automatique sera créé avant suppression.
            </p>
          </div>

          {/* Job info */}
          <div className="bg-ogmit-bg rounded-lg p-3 space-y-2">
            <p className="text-sm text-ogmit-text">
              <strong>Projet:</strong> {job.project_name || 'N/A'}
            </p>
            <p className="text-sm text-ogmit-text">
              <strong>Cadreur:</strong> {job.cadreur} — <strong>Caméra:</strong> {job.camera}
            </p>
            <p className="text-sm text-ogmit-text">
              <strong>Source:</strong> {job.drive_mountpoint || job.source || 'N/A'}
            </p>
            <p className="text-sm text-ogmit-text">
              <strong>Statut:</strong>{' '}
              <code className="text-xs bg-red-500/20 text-red-400 px-1.5 py-0.5 rounded">
                {job.status}
              </code>
            </p>
            <p className="text-xs text-ogmit-text-muted italic">
              {statusDescription}
            </p>
          </div>

          {/* Note */}
          <p className="text-xs text-ogmit-text-muted">
            Note: Les fichiers déjà transférés sur le NAS ne seront pas supprimés.
          </p>
        </div>

        {/* Actions */}
        <div className="flex gap-2 p-4 border-t border-ogmit-border">
          <button
            onClick={onClose}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-ogmit-border text-ogmit-text rounded-lg hover:bg-ogmit-border/80 transition-colors"
          >
            <X className="w-4 h-4" />
            Annuler
          </button>
          <button
            onClick={handleConfirm}
            disabled={loading}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-red-500 text-white rounded-lg hover:bg-red-600 transition-colors disabled:opacity-50"
          >
            <Trash2 className="w-4 h-4" />
            {loading ? 'Suppression...' : 'Supprimer'}
          </button>
        </div>
      </div>
    </div>
  );
}
