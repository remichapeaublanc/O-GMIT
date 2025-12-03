// Panneau d'administration (mode debug)
// Note v10.19.4: Section "Devices Bloqués" supprimée (fonctionnalité reportée)
import { useState } from 'react';
import {
  cleanSuccess,
  backupJson,
  cleanAgents,
  unarchiveAll,
} from '../services/api';
import { useToast } from '../contexts/ToastContext';
import {
  Shield,
  Trash2,
  Save,
  Users,
  RefreshCw,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

interface AdminPanelProps {
  heartbeats: Record<string, number>;
}

const AGENT_TIMEOUT_SECONDS = 30;

function cleanAgentName(raw: string): string {
  if (!raw) return 'Inconnu';
  return raw.replace(/-[a-fA-F0-9]{4,6}$/, '').trim() || 'Inconnu';
}

export function AdminPanel({ heartbeats }: AdminPanelProps) {
  const { showToast } = useToast();
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState<string | null>(null);

  const handleCleanSuccess = async () => {
    setLoading('clean');
    try {
      await cleanSuccess();
      showToast('Succès masqués', 'success', '✨');
    } catch (error) {
      console.error(error);
      showToast('Erreur', 'error');
    } finally {
      setLoading(null);
    }
  };

  const handleBackup = async () => {
    setLoading('backup');
    try {
      await backupJson();
      showToast('Snapshot JSON effectué !', 'success', '💾');
    } catch (error) {
      console.error(error);
      showToast('Erreur', 'error');
    } finally {
      setLoading(null);
    }
  };

  const handleCleanAgents = async () => {
    setLoading('clean_agents');
    try {
      await cleanAgents();
      showToast('Agents inactifs nettoyés !', 'success', '🧹');
    } catch (error) {
      console.error(error);
      showToast('Erreur', 'error');
    } finally {
      setLoading(null);
    }
  };

  const handleUnarchive = async () => {
    setLoading('unarchive');
    try {
      await unarchiveAll();
      showToast('Tâches masquées rendues visibles !', 'success', '🔄');
    } catch (error) {
      console.error(error);
      showToast('Erreur', 'error');
    } finally {
      setLoading(null);
    }
  };

  const now = Date.now() / 1000;

  return (
    <div className="border-t border-ogmit-border">
      {/* Toggle */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full p-4 flex items-center justify-between hover:bg-ogmit-card-hover transition-colors"
      >
        <div className="flex items-center gap-2 text-sm text-ogmit-text-muted">
          <Shield className="w-4 h-4" />
          Mode Débogage
        </div>
        {expanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
      </button>

      {expanded && (
        <div className="px-4 pb-4 space-y-4">
          {/* Heartbeats */}
          <div>
            <h3 className="text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide mb-2 flex items-center gap-1">
              <Users className="w-3.5 h-3.5" />
              Heartbeats
            </h3>

            <div className="space-y-1">
              {Object.entries(heartbeats)
                .filter(([, ts]) => now - ts < 3600) // Masquer les agents > 1h
                .sort(([, a], [, b]) => b - a)
                .map(([agentId, ts]) => {
                  const delta = now - ts;
                  const isActive = delta < AGENT_TIMEOUT_SECONDS;
                  return (
                    <div key={agentId} className="flex items-center gap-2 text-xs">
                      <span className={isActive ? 'text-emerald-400' : 'text-red-400'}>
                        {isActive ? '✅' : '❌'}
                      </span>
                      <span className="text-ogmit-text">{cleanAgentName(agentId)}</span>
                      <span className="text-ogmit-text-muted">: {delta.toFixed(1)}s</span>
                    </div>
                  );
                })}
            </div>
          </div>

          {/* Actions de maintenance */}
          <div>
            <h3 className="text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide mb-2">
              Maintenance
            </h3>

            <div className="grid grid-cols-2 gap-2">
              <button
                onClick={handleBackup}
                disabled={loading === 'backup'}
                className="flex items-center justify-center gap-1.5 text-xs py-2 bg-ogmit-border text-ogmit-text rounded hover:bg-ogmit-border/80 transition-colors disabled:opacity-50"
              >
                <Save className="w-3.5 h-3.5" />
                Snapshot
              </button>

              <button
                onClick={handleCleanAgents}
                disabled={loading === 'clean_agents'}
                className="flex items-center justify-center gap-1.5 text-xs py-2 bg-ogmit-border text-ogmit-text rounded hover:bg-ogmit-border/80 transition-colors disabled:opacity-50"
              >
                <Users className="w-3.5 h-3.5" />
                Nettoyer agents
              </button>

              <button
                onClick={handleCleanSuccess}
                disabled={loading === 'clean'}
                className="flex items-center justify-center gap-1.5 text-xs py-2 bg-ogmit-border text-ogmit-text rounded hover:bg-ogmit-border/80 transition-colors disabled:opacity-50"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Masquer succès
              </button>

              <button
                onClick={handleUnarchive}
                disabled={loading === 'unarchive'}
                className="flex items-center justify-center gap-1.5 text-xs py-2 bg-ogmit-border text-ogmit-text rounded hover:bg-ogmit-border/80 transition-colors disabled:opacity-50"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Restaurer masquées
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
