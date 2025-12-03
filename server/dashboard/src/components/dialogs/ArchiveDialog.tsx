// Dialog de confirmation pour archiver/supprimer un job
import { useState } from 'react';
import type { Job } from '../../types/api';
import { archiveJob } from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import { X, Archive, Trash2 } from 'lucide-react';

interface ArchiveDialogProps {
  job: Job;
  action: 'archive' | 'delete';
  onClose: () => void;
  onAction?: () => void;
}

export function ArchiveDialog({ job, action, onClose, onAction }: ArchiveDialogProps) {
  const { showToast } = useToast();
  const [loading, setLoading] = useState(false);

  const isDelete = action === 'delete';

  const handleConfirm = async () => {
    setLoading(true);
    try {
      await archiveJob(job.id);
      showToast(
        isDelete ? 'Tâche supprimée de l\'interface' : 'Tâche archivée',
        'success',
        isDelete ? '🗑️' : '📦'
      );
      onAction?.();
      onClose();
    } catch (error) {
      console.error(error);
      showToast('Erreur lors de l\'opération', 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-ogmit-card border border-ogmit-border rounded-lg shadow-xl max-w-md w-full mx-4">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-ogmit-border">
          <h2 className="text-lg font-semibold text-ogmit-text">
            Confirmation requise
          </h2>
          <button onClick={onClose} className="p-1 hover:bg-ogmit-border rounded transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-4">
          {isDelete ? (
            <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4 mb-4">
              <p className="text-red-400 font-medium mb-2 flex items-center gap-2">
                <Trash2 className="w-5 h-5" />
                Supprimer définitivement cette tâche en erreur ?
              </p>
              <p className="text-sm text-ogmit-text-muted">
                La tâche disparaîtra de l'interface mais restera dans les logs.
              </p>
            </div>
          ) : (
            <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4 mb-4">
              <p className="text-yellow-400 font-medium mb-2 flex items-center gap-2">
                <Archive className="w-5 h-5" />
                Archiver cette tâche en erreur ?
              </p>
              <p className="text-sm text-ogmit-text-muted">
                Avez-vous corrigé ou réparé le problème ?
                <br />
                La tâche sera déplacée vers l'Historique.
              </p>
            </div>
          )}

          <div className="bg-ogmit-bg rounded-lg p-3">
            <p className="text-sm text-ogmit-text">
              <strong>{job.project_name}</strong> — {job.cadreur} — Statut: <code className="text-xs bg-ogmit-border px-1 rounded">{job.status}</code>
            </p>
          </div>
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
            className={`flex-1 flex items-center justify-center gap-2 px-4 py-2 rounded-lg transition-colors disabled:opacity-50 ${
              isDelete
                ? 'bg-red-500 text-white hover:bg-red-600'
                : 'bg-emerald-500 text-white hover:bg-emerald-600'
            }`}
          >
            {isDelete ? <Trash2 className="w-4 h-4" /> : <Archive className="w-4 h-4" />}
            {loading ? '...' : isDelete ? 'Supprimer' : 'Archiver'}
          </button>
        </div>
      </div>
    </div>
  );
}
