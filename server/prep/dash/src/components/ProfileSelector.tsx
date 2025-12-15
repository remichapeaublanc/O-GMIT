// ProfileSelector - Sélecteur de profil FFmpeg
import { useState } from 'react';
import { Settings2, ChevronDown, Cpu, Zap, AlertTriangle, Check } from 'lucide-react';
import type { FFmpegProfile } from '../services/api';

interface ProfileSelectorProps {
  profiles: FFmpegProfile[];
  activeProfileId: string;
  isLoading: boolean;
  onSelectProfile: (profileId: string) => void;
}

export function ProfileSelector({
  profiles,
  activeProfileId,
  isLoading,
  onSelectProfile
}: ProfileSelectorProps) {
  const [isOpen, setIsOpen] = useState(false);

  const activeProfile = profiles.find(p => p.id === activeProfileId);

  // Icône selon le type d'accélération
  const getHwIcon = (hwaccel: string) => {
    if (hwaccel === 'qsv') {
      return (
        <span title="Intel Quick Sync Video">
          <Zap className="w-3 h-3 text-yellow-400" />
        </span>
      );
    }
    return (
      <span title="CPU Software Encoding">
        <Cpu className="w-3 h-3 text-blue-400" />
      </span>
    );
  };

  // Couleur selon le type de profil
  const getProfileColor = (profile: FFmpegProfile) => {
    if (profile.hwaccel === 'qsv') {
      return 'border-yellow-500/30 bg-yellow-500/5';
    }
    if (profile.preset === 'ultrafast') {
      return 'border-cyan-500/30 bg-cyan-500/5';
    }
    return 'border-ogmit-border bg-ogmit-bg';
  };

  if (isLoading) {
    return (
      <div className="p-3 text-center text-xs text-ogmit-text-muted">
        Chargement profils...
      </div>
    );
  }

  if (profiles.length === 0) {
    return (
      <div className="p-3 text-center text-xs text-ogmit-text-muted">
        Aucun profil disponible
      </div>
    );
  }

  return (
    <div className="relative">
      {/* Bouton principal */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={`w-full flex items-center justify-between gap-2 px-3 py-2 rounded border transition-colors
          ${getProfileColor(activeProfile || profiles[0])}
          hover:bg-ogmit-card
        `}
      >
        <div className="flex items-center gap-2 min-w-0">
          <Settings2 className="w-4 h-4 text-ogmit-text-muted flex-shrink-0" />
          <div className="text-left min-w-0">
            <div className="text-xs font-medium text-ogmit-text truncate">
              {activeProfile?.name || 'Profil inconnu'}
            </div>
            <div className="text-[10px] text-ogmit-text-muted truncate">
              {activeProfile?.resolution} • {activeProfile?.codec}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1 flex-shrink-0">
          {activeProfile && getHwIcon(activeProfile.hwaccel)}
          <ChevronDown className={`w-4 h-4 text-ogmit-text-muted transition-transform ${isOpen ? 'rotate-180' : ''}`} />
        </div>
      </button>

      {/* Menu déroulant */}
      {isOpen && (
        <>
          {/* Overlay pour fermer */}
          <div
            className="fixed inset-0 z-10"
            onClick={() => setIsOpen(false)}
          />

          {/* Liste des profils */}
          <div className="absolute left-0 right-0 mt-1 z-20 bg-ogmit-card border border-ogmit-border rounded shadow-lg max-h-80 overflow-y-auto">
            {profiles.map((profile) => {
              const isActive = profile.id === activeProfileId;
              const isQSV = profile.hwaccel === 'qsv';

              return (
                <button
                  key={profile.id}
                  onClick={() => {
                    onSelectProfile(profile.id);
                    setIsOpen(false);
                  }}
                  className={`w-full px-3 py-2 text-left hover:bg-ogmit-bg transition-colors
                    ${isActive ? 'bg-ogmit-bg border-l-2 border-cyan-500' : 'border-l-2 border-transparent'}
                  `}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 min-w-0">
                      {getHwIcon(profile.hwaccel)}
                      <span className="text-xs font-medium text-ogmit-text truncate">
                        {profile.name}
                      </span>
                    </div>
                    {isActive && <Check className="w-3 h-3 text-cyan-400 flex-shrink-0" />}
                  </div>

                  <div className="mt-1 pl-5 text-[10px] text-ogmit-text-muted">
                    {profile.resolution} • {profile.codec} • q{profile.quality}
                  </div>

                  {profile.description && (
                    <div className="mt-0.5 pl-5 text-[10px] text-ogmit-text-muted truncate">
                      {profile.description}
                    </div>
                  )}

                  {/* Avertissement QSV */}
                  {isQSV && !isActive && (
                    <div className="mt-1 pl-5 flex items-center gap-1 text-[10px] text-yellow-400">
                      <AlertTriangle className="w-3 h-3" />
                      Requiert Intel GPU avec QSV
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
