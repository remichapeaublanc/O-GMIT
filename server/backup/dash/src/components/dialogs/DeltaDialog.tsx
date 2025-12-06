// Dialog de confirmation pour carte DELTA (nouveaux fichiers)
// v10.19.3: Crée un nouveau job avec prescan_validated=true ou delta_mode=true
import { useState } from 'react';
import type { AvailableCard } from '../../types/api';
import { createJob } from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import { X, Copy, FilePlus } from 'lucide-react';

interface DeltaDialogProps {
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

export function DeltaDialog({ card, params, onClose, onAction }: DeltaDialogProps) {
  const { showToast } = useToast();
  const [loading, setLoading] = useState<string | null>(null);

  const newFilesCount = card.new_files_count || 0;
  const existingFilesCount = card.existing_files_count || 0;
  const totalFiles = card.total_files || 0;

  const handleCancel = () => {
    onClose();
  };

  const handleFullCopy = async () => {
    // v10.19.3: Créer un nouveau job avec prescan_validated=true
    // Cela indique à l'agent de copier TOUS les fichiers sans re-identification
    setLoading('full');
    try {
      await createJob({
        ...params,
        prescan_validated: true,  // Skip re-identification, copier tout
      } as Parameters<typeof createJob>[0]);
      showToast('Copie complète lancée !', 'success', '🚀');
      onAction?.();
      onClose();
    } catch (error) {
      console.error(error);
      showToast('Erreur lors de la création', 'error');
    } finally {
      setLoading(null);
    }
  };

  const handleDeltaOnly = async () => {
    // v10.19.3: Créer un nouveau job avec delta_mode=true
    // Cela indique à l'agent de copier UNIQUEMENT les nouveaux fichiers
    setLoading('delta');
    try {
      await createJob({
        ...params,
        delta_mode: true,  // Copier uniquement les nouveaux fichiers
      } as Parameters<typeof createJob>[0]);
      showToast(`Copie de ${newFilesCount} nouveaux fichiers lancée !`, 'success', '🚀');
      onAction?.();
      onClose();
    } catch (error) {
      console.error(error);
      showToast('Erreur lors de la création', 'error');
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
            🆕 Nouveaux fichiers détectés
          </h2>
          <button onClick={handleCancel} className="p-1 hover:bg-ogmit-border rounded transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-4">
          <div className="bg-blue-500/10 border border-blue-500/30 rounded-lg p-4 mb-4">
            <p className="text-blue-400 font-medium mb-2">
              Nouveaux fichiers détectés sur cette carte !
            </p>
            <ul className="text-sm text-ogmit-text-muted space-y-1">
              <li>
                <span className="text-ogmit-text-muted">Fichiers déjà sauvegardés :</span>{' '}
                <span className="text-emerald-400">{existingFilesCount} ✓</span>
              </li>
              <li>
                <span className="text-ogmit-text-muted">Nouveaux fichiers :</span>{' '}
                <span className="text-blue-400 font-medium">{newFilesCount}</span>
              </li>
              <li>
                <span className="text-ogmit-text-muted">Total sur la carte :</span> {totalFiles}
              </li>
            </ul>
          </div>

          <p className="text-ogmit-text-muted text-sm">
            Les fichiers déjà sauvegardés ne seront pas recopiés.
            <br />
            Que voulez-vous faire ?
          </p>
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
            onClick={handleFullCopy}
            disabled={loading !== null}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-orange-500/20 text-orange-400 rounded-lg hover:bg-orange-500/30 transition-colors disabled:opacity-50"
          >
            <Copy className="w-4 h-4" />
            {loading === 'full' ? '...' : 'Tout copier'}
          </button>
          <button
            onClick={handleDeltaOnly}
            disabled={loading !== null}
            className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-emerald-500 text-white rounded-lg hover:bg-emerald-600 transition-colors disabled:opacity-50"
          >
            <FilePlus className="w-4 h-4" />
            {loading === 'delta' ? '...' : 'Nouveaux uniquement'}
          </button>
        </div>
      </div>
    </div>
  );
}
