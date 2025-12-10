// Header du dashboard
import { Film, RefreshCw, LogOut, Menu } from 'lucide-react';

interface HeaderProps {
  userName: string;
  lastUpdate: Date | null;
  isLoading: boolean;
  onRefresh: () => void;
  onLogout: () => void;
  onToggleSidebar?: () => void;
  showMenuButton?: boolean;
}

export function Header({
  userName,
  lastUpdate,
  isLoading,
  onRefresh,
  onLogout,
  onToggleSidebar,
  showMenuButton = false,
}: HeaderProps) {
  return (
    <header className="bg-ogmit-card border-b border-ogmit-border px-4 py-3">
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

          <div className="flex items-center gap-3">
            <Film className="w-7 h-7 text-ogmit-accent" />
            <div>
              <h1 className="text-lg font-bold text-ogmit-text">O-GMIT Prep</h1>
              <p className="text-xs text-ogmit-text-muted hidden sm:block">Préparation Rushes</p>
            </div>
          </div>
        </div>

        {/* Right: User + Actions */}
        <div className="flex items-center gap-4">
          {/* Last update */}
          {lastUpdate && (
            <span className="text-xs text-ogmit-text-muted hidden md:block">
              Mise à jour: {lastUpdate.toLocaleTimeString('fr-FR')}
            </span>
          )}

          {/* User name */}
          <span className="text-sm text-ogmit-text hidden sm:block">
            {userName}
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
