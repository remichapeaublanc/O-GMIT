// Barre de progression
interface ProgressBarProps {
  current: number;
  total: number;
  label?: string;
  color?: 'blue' | 'green' | 'yellow' | 'red';
  showPercent?: boolean;
  size?: 'sm' | 'md';
}

const COLORS = {
  blue: 'bg-blue-500',
  green: 'bg-emerald-500',
  yellow: 'bg-yellow-500',
  red: 'bg-red-500',
};

export function ProgressBar({
  current,
  total,
  label,
  color = 'blue',
  showPercent = true,
  size = 'md',
}: ProgressBarProps) {
  const percent = total > 0 ? Math.round((current / total) * 100) : 0;
  const heightClass = size === 'sm' ? 'h-1.5' : 'h-2.5';

  return (
    <div className="w-full">
      {(label || showPercent) && (
        <div className="flex justify-between items-center mb-1 text-xs text-ogmit-text-muted">
          {label && <span>{label}</span>}
          {showPercent && (
            <span>
              {percent}% ({current}/{total})
            </span>
          )}
        </div>
      )}
      <div className={`w-full ${heightClass} bg-ogmit-border rounded-full overflow-hidden`}>
        <div
          className={`${heightClass} ${COLORS[color]} transition-all duration-300 rounded-full`}
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  );
}
