// Dialog de confirmation pour reprendre un transfert échoué
// v10.19.6: Refactorisé selon ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md
// - Les jobs restent FAILED/CORRUPTED jusqu'à correction effective (Règle N°2)
// - Le flag source_card_available indique si la carte est disponible
// - Envoie RESUME ou REVERIFY comme action, pas comme statut permanent
import { useState } from 'react';
import type { Job } from '../../types/api';
import { displayPath } from '../../types/api';
import { updateJobStatus, createJob } from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import { X, RefreshCw, Copy, Wrench } from 'lucide-react';

interface ResumeDialogProps {
  job: Job;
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

export function ResumeDialog({ job, params, onClose, onAction }: ResumeDialogProps) {
  const { showToast } = useToast();
  const [loading, setLoading] = useState<string | null>(null);

  // v10.19.5: Détection basée sur le statut réel (plus de REPAIR_AVAILABLE)
  const isCorrupted = job.status === 'CORRUPTED';

  // Labels pour l'affichage (statuts réels uniquement)
  const statusLabels: Record<string, string> = {
    FAILED: 'échoué',
    TRANSFER_ERROR: 'interrompu (erreur réseau)',
    CANCELLED: 'annulé',
    CORRUPTED: 'corruption détectée',
  };

  const handleCancel = () => {
    onClose();
  };

  const handleNewCopy = async () => {
    setLoading('new');
    try {
      // v10.19.5: Ajouter prescan_validated pour éviter que l'agent ne re-identifie
      // et ne change le statut en RESUME_AVAILABLE (BUG-007)
      await createJob({
        ...params,
        prescan_validated: true,
      });
      showToast('Nouvelle copie lancée !', 'success', '🚀');
      onAction?.();
      onClose();
    } catch (error) {
      console.error(error);
      showToast('Erreur lors de la création', 'error');
    } finally {
      setLoading(null);
    }
  };

  const handleResume = async () => {
    setLoading('resume');
    try {
      if (isCorrupted) {
        // Pour CORRUPTED: lancer REVERIFY
        await updateJobStatus(job.id, 'REVERIFY');
        showToast('Re-vérification lancée !', 'success', '🔍');
      } else {
        // Pour FAILED/CANCELLED: lancer RESUME
        await updateJobStatus(job.id, 'RESUME');
        showToast('Reprise du transfert lancée !', 'success', '🚀');
      }
      onAction?.();
      onClose();
    } catch (error) {
      console.error(error);
      showToast('Erreur lors de la reprise', 'error');
    } finally {
      setLoading(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-ogmit-card border border-ogmit-border rounded-lg shadow-xl max-w-lg w-full mx-4">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-ogmit-border">
          <h2 className="text-lg font-semibold text-ogmit-text">
            {isCorrupted ? '⚠️ Corruption possible détectée' : '⚠️ Transfert précédent existant'}
          </h2>
          <button onClick={handleCancel} className="p-1 hover:bg-ogmit-border rounded transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-4">
          {isCorrupted ? (
            <div className="bg-orange-500/10 border border-orange-500/30 rounded-lg p-4 mb-4">
              <p className="text-orange-400 font-medium mb-2">
                Une erreur de corruption possible pour cette carte !
              </p>
              <ul className="text-sm text-ogmit-text-muted space-y-1">
                <li><span className="text-ogmit-text-muted">Statut :</span> en attente de réparation</li>
                <li><span className="text-ogmit-text-muted">Chemin :</span> <code className="text-xs bg-ogmit-bg px-1 rounded">{displayPath(job.final_path || job.destination_path)}</code></li>
              </ul>
            </div>
          ) : (
            <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4 mb-4">
              <p className="text-yellow-400 font-medium mb-2">
                Un transfert précédent existe pour cette carte !
              </p>
              <ul className="text-sm text-ogmit-text-muted space-y-1">
                <li><span className="text-ogmit-text-muted">Statut :</span> {statusLabels[job.status] || job.status}</li>
                <li><span className="text-ogmit-text-muted">Progression :</span> {job.progress}%</li>
                <li><span className="text-ogmit-text-muted">Chemin :</span> <code className="text-xs bg-ogmit-bg px-1 rounded">{displayPath(job.final_path || job.destination_path)}</code></li>
              </ul>
            </div>
          )}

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
            disabled={loading !== null}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-orange-500/20 text-orange-400 rounded-lg hover:bg-orange-500/30 transition-colors disabled:opacity-50"
          >
            <Copy className="w-4 h-4" />
            {loading === 'new' ? '...' : 'Nouvelle copie'}
          </button>
          <button
            onClick={handleResume}
            disabled={loading !== null}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-emerald-500 text-white rounded-lg hover:bg-emerald-600 transition-colors disabled:opacity-50"
          >
            {isCorrupted ? (
              <>
                <Wrench className="w-4 h-4" />
                {loading === 'resume' ? '...' : 'Réparer'}
              </>
            ) : (
              <>
                <RefreshCw className="w-4 h-4" />
                {loading === 'resume' ? '...' : 'Reprendre'}
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
