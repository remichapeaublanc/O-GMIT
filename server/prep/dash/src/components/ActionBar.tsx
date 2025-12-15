// Barre d'actions : Sync + Reset
import { FolderSync, Loader2, Trash2 } from 'lucide-react';

interface ActionBarProps {
  onSync: () => void;
  isSyncing: boolean;
  syncResult?: { created: number; skipped: number } | null;
  // TODO: REMOVE FOR PRODUCTION - Bouton de reset pour les tests
  onResetDb?: () => void;
  isResetting?: boolean;
}

export function ActionBar({ onSync, isSyncing, syncResult, onResetDb, isResetting }: ActionBarProps) {
  return (
    <div className="flex items-center gap-3">
      <button
        onClick={onSync}
        disabled={isSyncing}
        className="flex items-center gap-2 px-4 py-2 bg-ogmit-accent hover:bg-ogmit-accent-hover disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg transition-colors"
      >
        {isSyncing ? (
          <Loader2 className="w-4 h-4 animate-spin" />
        ) : (
          <FolderSync className="w-4 h-4" />
        )}
        Sync depuis Backup
      </button>

      {/* TODO: REMOVE FOR PRODUCTION - Bouton de reset pour les tests */}
      {onResetDb && (
        <button
          onClick={() => {
            if (confirm('⚠️ ATTENTION ⚠️\n\nCeci va SUPPRIMER TOUTES les tâches, fichiers et proxies de B2.\n\nContinuer ?')) {
              onResetDb();
            }
          }}
          disabled={isResetting}
          className="flex items-center gap-2 px-3 py-2 bg-red-500/20 hover:bg-red-500/30 border border-red-500/50 disabled:opacity-50 disabled:cursor-not-allowed text-red-400 rounded-lg transition-colors text-sm"
          title="[DEV] Supprimer toutes les données B2"
        >
          {isResetting ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Trash2 className="w-4 h-4" />
          )}
          Reset DB
        </button>
      )}

      {syncResult && (
        <span className="text-sm text-ogmit-text-muted">
          {syncResult.created > 0
            ? `${syncResult.created} nouvelle${syncResult.created > 1 ? 's' : ''} tâche${syncResult.created > 1 ? 's' : ''}`
            : 'Aucune nouvelle tâche'}
        </span>
      )}
    </div>
  );
}
