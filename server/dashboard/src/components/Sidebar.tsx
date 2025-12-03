// Barre latérale avec statut système - v11.0.4 responsive mobile
import { useState } from 'react';
import type { SystemStats } from '../types/api';
import { formatBytesRound, formatSpeedRound } from '../types/api';
import { Activity, HardDrive, Users, Wifi, WifiOff, Monitor, Globe, Menu, X } from 'lucide-react';
import { AdminPanel } from './AdminPanel';

interface Agent {
  id: string;
  lastHeartbeat: number;
}

interface PwaClient {
  name: string;
  last_seen: number;
}

interface SidebarProps {
  agents: Agent[];
  systemStats: SystemStats | null;
  runningJobsCount: number;
  totalSpeed: number;
  isConnected: boolean;
  lastUpdate: Date | null;
  heartbeats: Record<string, number>;
  pwaClients: Record<string, PwaClient>;
}

const AGENT_TIMEOUT = 30; // secondes

export function Sidebar({
  agents,
  systemStats,
  runningJobsCount,
  totalSpeed,
  isConnected,
  lastUpdate,
  heartbeats,
  pwaClients,
}: SidebarProps) {
  const [isOpen, setIsOpen] = useState(false);
  const now = Date.now() / 1000;

  // Filtrer les agents macOS actifs
  const activeAgents = agents.filter(
    (a) => now - a.lastHeartbeat < AGENT_TIMEOUT
  );

  // Filtrer les clients PWA actifs
  const activePwaClients = Object.entries(pwaClients).filter(
    ([, client]) => now - client.last_seen < AGENT_TIMEOUT
  );

  // Formater le nom de l'agent
  const formatAgentName = (id: string) => {
    return id.replace(/-[a-f0-9]{4}$/, '');
  };

  // Calculer le pourcentage de stockage
  const storagePercent = systemStats?.storage?.percent_used ?? 0;
  const storageColor =
    storagePercent >= 90 ? 'text-red-400' : storagePercent >= 75 ? 'text-yellow-400' : 'text-emerald-400';

  // Contenu de la sidebar
  const sidebarContent = (
    <>
      {/* Logo / Titre */}
      <div className="p-4 border-b border-ogmit-border flex items-center justify-between">
        <h1 className="text-xl font-bold text-ogmit-text flex items-center gap-2">
          <span className="text-2xl">📦</span>
          O-GMIT
        </h1>
        {/* Bouton fermer (mobile uniquement) */}
        <button
          onClick={() => setIsOpen(false)}
          className="md:hidden p-1 rounded hover:bg-ogmit-border transition-colors"
        >
          <X className="w-5 h-5 text-ogmit-text-muted" />
        </button>
      </div>

      {/* Statut connexion */}
      <div className="p-4 border-b border-ogmit-border">
        <div className="flex items-center gap-2">
          {isConnected ? (
            <>
              <Wifi className="w-4 h-4 text-emerald-400" />
              <span className="text-sm text-emerald-400">Connecté</span>
            </>
          ) : (
            <>
              <WifiOff className="w-4 h-4 text-red-400" />
              <span className="text-sm text-red-400">Déconnecté</span>
            </>
          )}
        </div>
        {lastUpdate && (
          <p className="text-xs text-ogmit-text-muted mt-1">
            Màj: {lastUpdate.toLocaleTimeString('fr-FR')}
          </p>
        )}
      </div>

      {/* Agents connectés */}
      <div className="p-4 border-b border-ogmit-border">
        <h2 className="text-sm font-semibold text-ogmit-text-muted uppercase tracking-wide mb-3 flex items-center gap-2">
          <Users className="w-4 h-4" />
          Agents ({activeAgents.length + activePwaClients.length})
        </h2>

        {activeAgents.length === 0 && activePwaClients.length === 0 ? (
          <div className="flex items-center gap-2 text-red-400">
            <span className="w-2 h-2 bg-red-500 rounded-full" />
            <span className="text-sm">Aucun agent connecté</span>
          </div>
        ) : (
          <div className="space-y-2">
            {activeAgents.map((agent) => (
              <div key={agent.id} className="flex items-center gap-2">
                <span className="w-2 h-2 bg-emerald-500 rounded-full animate-pulse" />
                <Monitor className="w-3 h-3 text-ogmit-text-muted" />
                <span className="text-sm text-ogmit-text truncate">
                  {formatAgentName(agent.id)}
                </span>
              </div>
            ))}
            {activePwaClients.map(([id, client]) => (
              <div key={id} className="flex items-center gap-2">
                <span className="w-2 h-2 bg-blue-500 rounded-full animate-pulse" />
                <Globe className="w-3 h-3 text-blue-400" />
                <span className="text-sm text-ogmit-text truncate">
                  {client.name || 'Agent Web'}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Activité */}
      <div className="p-4 border-b border-ogmit-border">
        <h2 className="text-sm font-semibold text-ogmit-text-muted uppercase tracking-wide mb-3 flex items-center gap-2">
          <Activity className="w-4 h-4" />
          Activité
        </h2>

        {runningJobsCount > 0 ? (
          <div className="space-y-2">
            <div className="flex justify-between">
              <span className="text-sm text-ogmit-text-muted">Transferts</span>
              <span className="text-sm text-ogmit-text font-medium">{runningJobsCount}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-sm text-ogmit-text-muted">Débit total</span>
              <span className="text-sm text-emerald-400 font-medium">
                {formatSpeedRound(totalSpeed * 1e6)}
              </span>
            </div>
          </div>
        ) : (
          <p className="text-sm text-ogmit-text-muted">Aucun transfert actif</p>
        )}
      </div>

      {/* Stockage NAS */}
      <div className="p-4 flex-1">
        <h2 className="text-sm font-semibold text-ogmit-text-muted uppercase tracking-wide mb-3 flex items-center gap-2">
          <HardDrive className="w-4 h-4" />
          Stockage NAS
        </h2>

        {systemStats?.storage ? (
          <div className="space-y-2">
            <div className="flex justify-between items-center">
              <span className={`text-lg font-bold ${storageColor}`}>
                {Math.round(storagePercent)}%
              </span>
              <span className="text-xs text-ogmit-text-muted">
                {formatBytesRound(systemStats.storage.free_bytes)} libres
              </span>
            </div>

            <div className="w-full bg-ogmit-border rounded-full h-2">
              <div
                className={`h-2 rounded-full transition-all duration-500 ${
                  storagePercent >= 90
                    ? 'bg-red-500'
                    : storagePercent >= 75
                    ? 'bg-yellow-500'
                    : 'bg-emerald-500'
                }`}
                style={{ width: `${storagePercent}%` }}
              />
            </div>

            <div className="text-xs text-ogmit-text-muted">
              {formatBytesRound(systemStats.storage.used_bytes)} / {formatBytesRound(systemStats.storage.total_bytes)}
            </div>
          </div>
        ) : (
          <p className="text-sm text-ogmit-text-muted">Chargement...</p>
        )}

        {systemStats?.files && (
          <div className="mt-4 pt-4 border-t border-ogmit-border space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="text-ogmit-text-muted">Fichiers aujourd'hui</span>
              <span className="text-emerald-400">
                {systemStats.files.today_files?.toLocaleString() ?? '0'}
              </span>
            </div>
            <div className="flex justify-between text-xs">
              <span className="text-ogmit-text-muted">Données aujourd'hui</span>
              <span className="text-emerald-400">
                {formatBytesRound(systemStats.files.today_size)}
              </span>
            </div>
            <div className="flex justify-between text-xs pt-1 border-t border-ogmit-border/50">
              <span className="text-ogmit-text-muted">Données réelles</span>
              <span className="text-ogmit-text">
                {formatBytesRound(systemStats.files.real_size)}
              </span>
            </div>
            <div className="flex justify-between text-xs">
              <span className="text-ogmit-text-muted">Fichiers indexés</span>
              <span className="text-ogmit-text">
                {systemStats.files.total_files?.toLocaleString() ?? '-'}
              </span>
            </div>
            <div className="flex justify-between text-xs">
              <span className="text-ogmit-text-muted">Données indexées</span>
              <span className="text-ogmit-text">
                {formatBytesRound(systemStats.files.total_size)}
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Admin Panel (Mode debug) */}
      <AdminPanel heartbeats={heartbeats} />

      {/* Footer */}
      <div className="p-4 border-t border-ogmit-border">
        <p className="text-xs text-ogmit-text-muted text-center">
          Dashboard React v11.0.4
        </p>
      </div>
    </>
  );

  return (
    <>
      {/* Bouton hamburger (mobile uniquement) */}
      <button
        onClick={() => setIsOpen(true)}
        className="md:hidden fixed top-4 left-4 z-50 p-2 bg-ogmit-card border border-ogmit-border rounded-lg shadow-lg"
      >
        <Menu className="w-6 h-6 text-ogmit-text" />
      </button>

      {/* Overlay (mobile) */}
      {isOpen && (
        <div
          className="md:hidden fixed inset-0 bg-black/50 z-40"
          onClick={() => setIsOpen(false)}
        />
      )}

      {/* Sidebar Desktop - toujours visible */}
      <aside className="hidden md:flex w-64 bg-ogmit-card border-r border-ogmit-border h-screen flex-col">
        {sidebarContent}
      </aside>

      {/* Sidebar Mobile - slide depuis la gauche */}
      <aside
        className={`md:hidden fixed inset-y-0 left-0 z-50 w-72 bg-ogmit-card border-r border-ogmit-border flex flex-col transform transition-transform duration-300 ease-in-out ${
          isOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {sidebarContent}
      </aside>
    </>
  );
}
