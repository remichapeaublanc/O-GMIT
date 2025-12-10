// Barre d'actions : Sync + Filtres
import { FolderSync, Loader2, Filter } from 'lucide-react';

type FilterType = 'all' | 'running' | 'pending' | 'paused' | 'completed' | 'error';

interface ActionBarProps {
  onSync: () => void;
  isSyncing: boolean;
  filter: FilterType;
  onFilterChange: (filter: FilterType) => void;
  syncResult?: { created: number; skipped: number } | null;
}

const FILTERS: { key: FilterType; label: string }[] = [
  { key: 'all', label: 'Toutes' },
  { key: 'running', label: 'En cours' },
  { key: 'pending', label: 'En attente' },
  { key: 'paused', label: 'En pause' },
  { key: 'completed', label: 'Terminées' },
  { key: 'error', label: 'Erreurs' },
];

export function ActionBar({ onSync, isSyncing, filter, onFilterChange, syncResult }: ActionBarProps) {
  return (
    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
      {/* Sync Button */}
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

        {syncResult && (
          <span className="text-sm text-ogmit-text-muted">
            {syncResult.created > 0
              ? `${syncResult.created} nouvelle${syncResult.created > 1 ? 's' : ''} tâche${syncResult.created > 1 ? 's' : ''}`
              : 'Aucune nouvelle tâche'}
          </span>
        )}
      </div>

      {/* Filters */}
      <div className="flex items-center gap-2">
        <Filter className="w-4 h-4 text-ogmit-text-muted" />
        <div className="flex gap-1 bg-ogmit-bg rounded-lg p-1">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              onClick={() => onFilterChange(f.key)}
              className={`px-3 py-1 text-sm rounded transition-colors ${
                filter === f.key
                  ? 'bg-ogmit-card text-ogmit-text'
                  : 'text-ogmit-text-muted hover:text-ogmit-text'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

export type { FilterType };
