// Barre de progression stylisée
interface ProgressBarProps {
  progress: number; // 0-100
  speed?: string;
  eta?: string;
  showDetails?: boolean;
  size?: 'sm' | 'md' | 'lg';
  color?: 'green' | 'blue' | 'yellow' | 'red' | 'orange';
}

const sizeClasses = {
  sm: 'h-1.5',
  md: 'h-2.5',
  lg: 'h-4',
};

const colorClasses = {
  green: 'bg-emerald-500',
  blue: 'bg-blue-500',
  yellow: 'bg-yellow-500',
  red: 'bg-red-500',
  orange: 'bg-orange-500',
};

export function ProgressBar({
  progress,
  speed,
  eta,
  showDetails = true,
  size = 'md',
  color = 'green',
}: ProgressBarProps) {
  const clampedProgress = Math.min(100, Math.max(0, progress));

  return (
    <div className="w-full">
      {/* Barre de progression */}
      <div className={`w-full bg-ogmit-border rounded-full overflow-hidden ${sizeClasses[size]}`}>
        <div
          className={`${sizeClasses[size]} ${colorClasses[color]} rounded-full transition-all duration-300 ease-out`}
          style={{ width: `${clampedProgress}%` }}
        />
      </div>

      {/* Détails (pourcentage, vitesse, ETA) */}
      {showDetails && (
        <div className="flex justify-between items-center mt-1 text-xs text-ogmit-text-muted">
          <span className="font-medium">{clampedProgress.toFixed(0)}%</span>
          <div className="flex gap-3">
            {speed && (
              <span className="flex items-center gap-1">
                <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
                {speed}
              </span>
            )}
            {eta && eta !== 'N/A' && (
              <span className="flex items-center gap-1">
                <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
                {eta}
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
