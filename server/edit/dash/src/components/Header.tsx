/**
 * Header B4 Edit
 * Affiche le logo, nom utilisateur et bouton de déconnexion.
 * Pattern identique à B2 Prep et B3 Notes.
 * v1.1.0: Ajout stats système Unraid (CPU, GPU, Temp, Réseau)
 */

import { Film, LogOut, User, Cpu, Monitor, Thermometer, ArrowDownToLine, ArrowUpFromLine } from 'lucide-react';

// Stats système Unraid
interface SystemStats {
  status: string;
  cpu_percent: number;
  gpu_percent: number;
  temp_cpu: number | null;
  temp_mb: number | null;
  temp_nvme: number | null;
  net_rx_speed: number;
  net_tx_speed: number;
  disk_used_bytes: number;
  disk_total_bytes: number;
  timestamp?: string;
  error?: string;
}

// Formater les bytes/s en format lisible
function formatSpeed(bytesPerSecond: number): string {
  if (bytesPerSecond < 1024) return `${bytesPerSecond}o/s`;
  if (bytesPerSecond < 1024 * 1024) return `${(bytesPerSecond / 1024).toFixed(0)}K/s`;
  if (bytesPerSecond < 1024 * 1024 * 1024) return `${(bytesPerSecond / (1024 * 1024)).toFixed(1)}M/s`;
  return `${(bytesPerSecond / (1024 * 1024 * 1024)).toFixed(2)}G/s`;
}

// Couleur réseau selon le débit
function getNetworkColor(bytesPerSecond: number): string {
  const MB = 1024 * 1024;
  if (bytesPerSecond < 100 * MB) return 'text-emerald-400';
  if (bytesPerSecond < 800 * MB) return 'text-orange-400';
  return 'text-red-400';
}

// Barre de charge horizontale
function LoadBar({ value, label, icon: Icon }: {
  value: number | null;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}) {
  if (value === null) return null;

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
    <div className="flex items-center gap-1" title={`${label}: ${value.toFixed(0)}%`}>
      <Icon className={`w-3 h-3 ${getTextColor(value)}`} />
      <div className="relative w-12 h-4 bg-gray-700 rounded-sm overflow-hidden">
        <div
          className={`h-full transition-all duration-300 ${getColor(value)}`}
          style={{ width: `${Math.min(100, value)}%` }}
        />
        <span className="absolute inset-0 flex items-center justify-center text-[9px] font-bold text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.8)]">
          {value.toFixed(0)}%
        </span>
      </div>
    </div>
  );
}

interface HeaderProps {
  userName: string;
  userRole?: string;  // v13.0: Afficher le rôle
  onLogout: () => void;
  systemStats?: SystemStats | null;  // v1.1.0: Stats système Unraid
}

export default function Header({ userName, userRole, onLogout, systemStats }: HeaderProps) {
  return (
    <header className="bg-ogmit-card/95 backdrop-blur-sm border-b border-ogmit-border">
      <div className="max-w-7xl mx-auto px-6 py-4">
        <div className="flex items-center justify-between">
          {/* Logo & Title */}
          <div className="flex items-center gap-3">
            <div className="p-2 bg-ogmit-accent/20 rounded-lg">
              <Film className="w-6 h-6 text-ogmit-accent" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-ogmit-text">B4 Edit Dashboard</h1>
              <p className="text-sm text-ogmit-text-muted">Assistant Monteur</p>
            </div>
          </div>

          {/* Right side: Stats + User & Logout */}
          <div className="flex items-center gap-4">
            {/* Stats système Unraid */}
            {systemStats && systemStats.status === 'ok' && (
              <div className="hidden md:flex items-center gap-3">
                <LoadBar value={systemStats.cpu_percent} label="CPU" icon={Cpu} />
                <LoadBar value={systemStats.gpu_percent} label="GPU" icon={Monitor} />
                {systemStats.temp_cpu !== null && (
                  <div className="flex items-center gap-1" title={`CPU: ${systemStats.temp_cpu}°C`}>
                    <Thermometer className={`w-3 h-3 ${
                      systemStats.temp_cpu < 65 ? 'text-emerald-400' :
                      systemStats.temp_cpu < 80 ? 'text-orange-400' : 'text-red-400'
                    }`} />
                    <span className={`text-xs font-medium ${
                      systemStats.temp_cpu < 65 ? 'text-emerald-400' :
                      systemStats.temp_cpu < 80 ? 'text-orange-400' : 'text-red-400'
                    }`}>{systemStats.temp_cpu}°</span>
                  </div>
                )}
                <div className="flex items-center gap-2 text-xs">
                  <div className={`flex items-center gap-0.5 ${getNetworkColor(systemStats.net_rx_speed)}`}>
                    <ArrowDownToLine className="w-3 h-3" />
                    <span className="font-medium">{formatSpeed(systemStats.net_rx_speed)}</span>
                  </div>
                  <div className={`flex items-center gap-0.5 ${getNetworkColor(systemStats.net_tx_speed)}`}>
                    <ArrowUpFromLine className="w-3 h-3" />
                    <span className="font-medium">{formatSpeed(systemStats.net_tx_speed)}</span>
                  </div>
                </div>
                <span className="text-ogmit-border">|</span>
              </div>
            )}
            {/* User info */}
            <div className="flex items-center gap-2 px-3 py-1.5 bg-ogmit-bg/50 rounded-lg">
              <User className="w-4 h-4 text-ogmit-accent" />
              <span className="text-sm text-ogmit-text">
                {userName}
                {userRole && <span className="text-ogmit-text-muted"> ({userRole})</span>}
              </span>
            </div>

            {/* Logout button */}
            <button
              onClick={onLogout}
              className="p-2 rounded-lg bg-ogmit-error/10 hover:bg-ogmit-error/20 transition-colors"
              title="Déconnexion"
            >
              <LogOut className="w-5 h-5 text-ogmit-error" />
            </button>

            {/* Version badge */}
            <span className="px-3 py-1 bg-ogmit-accent/20 text-ogmit-accent text-xs font-medium rounded-full">
              v0.2.0
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}
