// Panneau d'administration (mode debug)
import { useState, useEffect } from 'react';
import type { BlockedDevice } from '../types/api';
import {
  fetchBlockedDevices,
  unblockDevice,
  clearAllBlocks,
  cleanSuccess,
  backupJson,
  cleanAgents,
  unarchiveAll,
} from '../services/api';
import { useToast } from '../contexts/ToastContext';
import {
  Shield,
  Ban,
  Check,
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
  const [blockedDevices, setBlockedDevices] = useState<BlockedDevice[]>([]);
  const [loading, setLoading] = useState<string | null>(null);

  // Charger les devices bloqués
  useEffect(() => {
    if (expanded) {
      fetchBlockedDevices()
        .then((data) => setBlockedDevices(data.blocked || []))
        .catch(console.error);
    }
  }, [expanded]);

  const handleUnblock = async (deviceId: string) => {
    setLoading(`unblock_${deviceId}`);
    try {
      await unblockDevice(deviceId);
      setBlockedDevices((prev) => prev.filter((d) => d.device_id !== deviceId));
      showToast(`Device ${deviceId} débloqué`, 'success', '✅');
    } catch (error) {
      console.error(error);
      showToast('Erreur lors du déblocage', 'error');
    } finally {
      setLoading(null);
    }
  };

  const handleClearAllBlocks = async () => {
    setLoading('clear_all');
    try {
      await clearAllBlocks();
      setBlockedDevices([]);
      showToast('Tous les devices ont été débloqués', 'success', '🔓');
    } catch (error) {
      console.error(error);
      showToast('Erreur lors du déblocage', 'error');
    } finally {
      setLoading(null);
    }
  };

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
          {/* Devices bloqués */}
          <div>
            <h3 className="text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide mb-2 flex items-center gap-1">
              <Ban className="w-3.5 h-3.5" />
              Devices Bloqués
            </h3>

            {blockedDevices.length === 0 ? (
              <p className="text-xs text-ogmit-text-muted">Aucun device bloqué.</p>
            ) : (
              <div className="space-y-2">
                {blockedDevices.map((device) => (
                  <div
                    key={device.device_id}
                    className="bg-ogmit-bg rounded-lg p-2 flex items-center justify-between gap-2"
                  >
                    <div className="flex-1 min-w-0">
                      <div className="text-xs text-ogmit-text font-medium truncate">
                        {device.token_name}
                      </div>
                      <div className="text-xs text-ogmit-text-muted truncate">
                        {device.device_id}
                      </div>
                    </div>
                    <button
                      onClick={() => handleUnblock(device.device_id)}
                      disabled={loading === `unblock_${device.device_id}`}
                      className="p-1.5 bg-emerald-500/20 text-emerald-400 rounded hover:bg-emerald-500/30 transition-colors disabled:opacity-50"
                      title="Débloquer"
                    >
                      <Check className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}

                <button
                  onClick={handleClearAllBlocks}
                  disabled={loading === 'clear_all'}
                  className="w-full text-xs py-1.5 bg-ogmit-border text-ogmit-text rounded hover:bg-ogmit-border/80 transition-colors disabled:opacity-50"
                >
                  🔓 Débloquer tous
                </button>
              </div>
            )}
          </div>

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
                Dé-archiver
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
