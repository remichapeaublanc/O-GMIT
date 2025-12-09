// Panneau d'administration (mode debug)
// v11.5.3: Ajout section "Devices Bloqués"
import { useState, useEffect } from 'react';
import {
  cleanSuccess,
  backupJson,
  cleanAgents,
  unarchiveAll,
  getBlockedDevices,
  unblockDevice,
} from '../services/api';
import { useToast } from '../contexts/ToastContext';
import type { BlockedDevice } from '../types/api';
import { cleanAgentName } from '../utils/agent';
import {
  Shield,
  Trash2,
  Save,
  Users,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  Ban,
  Unlock,
} from 'lucide-react';

interface AdminPanelProps {
  heartbeats: Record<string, number>;
  onBlockedDevicesChange?: () => void;  // v12.4: Callback pour synchroniser App.tsx
}

const AGENT_TIMEOUT_SECONDS = 30;

export function AdminPanel({ heartbeats, onBlockedDevicesChange }: AdminPanelProps) {
  const { showToast } = useToast();
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState<string | null>(null);
  // v12.4: Typage correct avec BlockedDevice[]
  const [blockedDevices, setBlockedDevices] = useState<BlockedDevice[]>([]);

  // Charger les devices bloqués au montage et quand le panel s'ouvre
  useEffect(() => {
    if (expanded) {
      loadBlockedDevices();
    }
  }, [expanded]);

  const loadBlockedDevices = async () => {
    try {
      const response = await getBlockedDevices();
      setBlockedDevices(response.blocked_devices || []);
    } catch (error) {
      console.error('Erreur chargement devices bloqués:', error);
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

  const handleUnblock = async (deviceId: string) => {
    setLoading(`unblock_${deviceId}`);
    try {
      await unblockDevice(deviceId);
      showToast('Device débloqué avec succès', 'success', '🔓');
      await loadBlockedDevices(); // Recharger la liste locale
      // v12.4: Notifier App.tsx pour synchroniser blockedDeviceIds (boutons JobCard)
      onBlockedDevicesChange?.();
    } catch (error: any) {
      console.error(error);
      showToast(error.message || 'Erreur lors du déblocage', 'error');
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
          Mode Admin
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

          {/* Devices Bloqués */}
          <div>
            <h3 className="text-xs font-semibold text-ogmit-text-muted uppercase tracking-wide mb-2 flex items-center gap-1">
              <Ban className="w-3.5 h-3.5" />
              Devices Bloqués ({blockedDevices.length})
            </h3>

            {blockedDevices.length === 0 ? (
              <div className="text-xs text-ogmit-text-muted italic">Aucun device bloqué</div>
            ) : (
              <div className="space-y-2">
                {blockedDevices.map((device) => (
                  <div
                    key={device.device_id}
                    className="bg-ogmit-border/30 rounded p-2 space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex-1 min-w-0">
                        <div className="text-xs font-medium text-ogmit-text truncate">
                          {device.device_id}
                        </div>
                        {device.local_ip && (
                          <div className="text-xs text-ogmit-text-muted">
                            IP: {device.local_ip}
                          </div>
                        )}
                        {device.token_name && (
                          <div className="text-xs text-ogmit-text-muted">
                            Token: {device.token_name}
                          </div>
                        )}
                        {device.reason && (
                          <div className="text-xs text-amber-400 mt-1">
                            {device.reason}
                          </div>
                        )}
                        <div className="text-xs text-ogmit-text-muted">
                          Bloqué par {device.blocked_by} le{' '}
                          {new Date(device.blocked_at * 1000).toLocaleString('fr-FR')}
                        </div>
                      </div>
                      <button
                        onClick={() => handleUnblock(device.device_id)}
                        disabled={loading === `unblock_${device.device_id}`}
                        className="ml-2 p-1.5 rounded-lg hover:bg-emerald-500/20 text-emerald-400 transition-colors disabled:opacity-50 flex-shrink-0"
                        title="Débloquer ce device"
                      >
                        <Unlock className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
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
