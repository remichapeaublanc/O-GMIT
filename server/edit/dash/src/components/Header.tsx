/**
 * Header B4 Edit
 * Affiche le logo, nom utilisateur et bouton de déconnexion.
 * Pattern identique à B2 Prep et B3 Notes.
 */

import { Film, LogOut, User } from 'lucide-react';

interface HeaderProps {
  userName: string;
  onLogout: () => void;
}

export default function Header({ userName, onLogout }: HeaderProps) {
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

          {/* Right side: User & Logout */}
          <div className="flex items-center gap-4">
            {/* User info */}
            <div className="flex items-center gap-2 px-3 py-1.5 bg-ogmit-bg/50 rounded-lg">
              <User className="w-4 h-4 text-ogmit-accent" />
              <span className="text-sm text-ogmit-text">{userName}</span>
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
