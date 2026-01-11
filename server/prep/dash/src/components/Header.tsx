// Header du dashboard
// v13.3: Film retiré (remplacé par emoji)
// v4.3: Ajout températures et réseau
import { RefreshCw, LogOut, Menu, Circle, Cpu, Monitor, Thermometer, ArrowDownToLine, ArrowUpFromLine } from 'lucide-react';
import type { SystemStats } from '../services/api';

// Formater les bytes/s en format lisible (Ko/s, Mo/s, Go/s)
function formatSpeed(bytesPerSecond: number): string {
  if (bytesPerSecond < 1024) return `${bytesPerSecond}o/s`;
  if (bytesPerSecond < 1024 * 1024) return `${(bytesPerSecond / 1024).toFixed(0)}K/s`;
  if (bytesPerSecond < 1024 * 1024 * 1024) return `${(bytesPerSecond / (1024 * 1024)).toFixed(1)}M/s`;
  return `${(bytesPerSecond / (1024 * 1024 * 1024)).toFixed(2)}G/s`;
}

// Couleur réseau selon le débit: vert < 100 Mo/s, orange < 800 Mo/s, rouge >= 800 Mo/s
function getNetworkColor(bytesPerSecond: number): string {
  const MB = 1024 * 1024;
  if (bytesPerSecond < 100 * MB) return 'text-emerald-400';
  if (bytesPerSecond < 800 * MB) return 'text-orange-400';
  return 'text-red-400';
}

// Barre de charge horizontale avec pourcentage affiché dedans
// v4.3: Barres plus larges avec texte pourcentage à l'intérieur
function LoadBar({
  value,
  label,
  icon: Icon,
}: {
  value: number | null;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}) {
  if (value === null) return null;

  // Couleur selon la charge: vert < 50%, orange < 80%, rouge >= 80%
  const getColor = (v: number) => {
    if (v < 50) return 'bg-emerald-500';
    if (v < 80) return 'bg-orange-500';
    return 'bg-red-500';
  };

  const getTextColor = (v: number) => {
    if (v < 50) return 'text-emerald-400';
    if (v < 80) return 'text-orange-400';
    return 'text-red-400';
  };

  return (
    <div
      className="flex items-center gap-1"
      title={`${label}: ${value.toFixed(0)}%`}
    >
      <Icon className={`w-3 h-3 ${getTextColor(value)}`} />
      <div className="relative w-12 h-4 bg-gray-700 rounded-sm overflow-hidden">
        <div
          className={`h-full transition-all duration-300 ${getColor(value)}`}
          style={{ width: `${Math.min(100, value)}%` }}
        />
        {/* Pourcentage superposé au centre */}
        <span className="absolute inset-0 flex items-center justify-center text-[9px] font-bold text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.8)]">
          {value.toFixed(0)}%
        </span>
      </div>
    </div>
  );
}

interface HeaderProps {
  userName: string;
  userRole?: string; // v13.0: Affichage du rôle
  lastUpdate: Date | null;
  isLoading: boolean;
  healthStatus?: { api: boolean; b1: boolean };
  systemStats?: SystemStats | null; // v4.2: Stats système
  onRefresh: () => void;
  onLogout: () => void;
  onToggleSidebar?: () => void;
  showMenuButton?: boolean;
}

export function Header({
  userName,
  userRole,
  lastUpdate,
  isLoading,
  healthStatus,
  systemStats,
  onRefresh,
  onLogout,
  onToggleSidebar,
  showMenuButton = false,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-10 bg-ogmit-card/95 backdrop-blur border-b border-ogmit-border px-4 py-3">
      <div className="flex items-center justify-between">
        {/* Left: Menu button (mobile) + Logo */}
        <div className="flex items-center gap-3">
          {showMenuButton && onToggleSidebar && (
            <button
              onClick={onToggleSidebar}
              className="p-2 rounded-lg hover:bg-ogmit-card-hover transition-colors lg:hidden"
            >
              <Menu className="w-5 h-5 text-ogmit-text" />
            </button>
          )}

          {/* v13.3: Charte graphique unifiee */}
          <div className="flex items-center gap-3">
            <span className="text-2xl">🎬</span>
            <h1 className="text-lg font-bold text-ogmit-text">Preparation des fichiers</h1>
          </div>
        </div>

        {/* Right: User + Actions */}
        <div className="flex items-center gap-4">
          {/* v4.3: CPU/GPU load bars + Température max */}
          {systemStats && systemStats.status !== 'error' && (
            <div className="hidden sm:flex items-center gap-3">
              <LoadBar value={systemStats.cpu_percent} label="CPU" icon={Cpu} />
              <LoadBar value={systemStats.gpu_percent} label="GPU" icon={Monitor} />
              {/* Température max (CPU prioritaire, sinon MB ou NVMe) */}
              {(systemStats.temp_cpu || systemStats.temp_mb || systemStats.temp_nvme) && (
                <div
                  className="flex items-center gap-1"
                  title={[
                    systemStats.temp_cpu && `CPU: ${systemStats.temp_cpu}°C`,
                    systemStats.temp_mb && `MB: ${systemStats.temp_mb}°C`,
                    systemStats.temp_nvme && `NVMe: ${systemStats.temp_nvme}°C`,
                  ].filter(Boolean).join('\n')}
                >
                  <Thermometer className={`w-3 h-3 ${
                    (systemStats.temp_cpu || 0) >= 80 ? 'text-red-400' :
                    (systemStats.temp_cpu || 0) >= 65 ? 'text-orange-400' : 'text-emerald-400'
                  }`} />
                  <span className={`text-[10px] font-medium ${
                    (systemStats.temp_cpu || 0) >= 80 ? 'text-red-400' :
                    (systemStats.temp_cpu || 0) >= 65 ? 'text-orange-400' : 'text-emerald-400'
                  }`}>
                    {systemStats.temp_cpu?.toFixed(0) || systemStats.temp_mb?.toFixed(0) || systemStats.temp_nvme?.toFixed(0)}°
                  </span>
                </div>
              )}
              {/* Débit réseau instantané (RX/TX) - couleur selon débit */}
              {(systemStats.net_rx_speed !== null || systemStats.net_tx_speed !== null) && (
                <div
                  className="flex items-center gap-1.5 text-[10px]"
                  title={`Download: ${formatSpeed(systemStats.net_rx_speed || 0)}\nUpload: ${formatSpeed(systemStats.net_tx_speed || 0)}`}
                >
                  <div className="flex items-center gap-0.5">
                    <ArrowDownToLine className={`w-2.5 h-2.5 ${getNetworkColor(systemStats.net_rx_speed || 0)}`} />
                    <span className={`font-medium ${getNetworkColor(systemStats.net_rx_speed || 0)}`}>{formatSpeed(systemStats.net_rx_speed || 0)}</span>
                  </div>
                  <div className="flex items-center gap-0.5">
                    <ArrowUpFromLine className={`w-2.5 h-2.5 ${getNetworkColor(systemStats.net_tx_speed || 0)}`} />
                    <span className={`font-medium ${getNetworkColor(systemStats.net_tx_speed || 0)}`}>{formatSpeed(systemStats.net_tx_speed || 0)}</span>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Health indicators */}
          {healthStatus && (
            <div className="hidden sm:flex items-center gap-2 text-xs">
              <div className="flex items-center gap-1" title={healthStatus.api ? 'API B2 connectée' : 'API B2 déconnectée'}>
                <Circle className={`w-2 h-2 ${healthStatus.api ? 'fill-emerald-400 text-emerald-400' : 'fill-red-400 text-red-400'}`} />
                <span className="text-ogmit-text-muted">API</span>
              </div>
              <div className="flex items-center gap-1" title={healthStatus.b1 ? 'B1 Backup connecté' : 'B1 Backup déconnecté'}>
                <Circle className={`w-2 h-2 ${healthStatus.b1 ? 'fill-emerald-400 text-emerald-400' : 'fill-orange-400 text-orange-400'}`} />
                <span className="text-ogmit-text-muted">B1</span>
              </div>
            </div>
          )}

          {/* Last update */}
          {lastUpdate && (
            <span className="text-xs text-ogmit-text-muted hidden md:block">
              Mise à jour: {lastUpdate.toLocaleTimeString('fr-FR')}
            </span>
          )}

          {/* User name + role (v13.0) */}
          <span className="text-sm text-ogmit-text hidden sm:block">
            {userName}{userRole && <span className="text-ogmit-text-muted"> ({userRole})</span>}
          </span>

          {/* Refresh button */}
          <button
            onClick={onRefresh}
            disabled={isLoading}
            className="p-2 rounded-lg bg-ogmit-card-hover hover:bg-ogmit-border transition-colors disabled:opacity-50"
            title="Actualiser"
          >
            <RefreshCw className={`w-5 h-5 text-ogmit-text ${isLoading ? 'animate-spin' : ''}`} />
          </button>

          {/* Logout button */}
          <button
            onClick={onLogout}
            className="p-2 rounded-lg bg-red-500/10 hover:bg-red-500/20 transition-colors"
            title="Déconnexion"
          >
            <LogOut className="w-5 h-5 text-red-400" />
          </button>
        </div>
      </div>
    </header>
  );
}
