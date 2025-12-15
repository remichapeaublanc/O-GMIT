// Barre de progression des étapes du workflow (Sync → Scan → Proxy)
import { Check, Loader2, Circle } from 'lucide-react';
import { TaskStatus, STEPS, getStepLabel, isStepCompleted, isStepRunning, Step } from '../types/api';

interface StepProgressProps {
  status: TaskStatus;
  compact?: boolean;
  hideSync?: boolean;  // Cache l'étape sync (implicite si tâche affichée)
  hideConnectors?: boolean;  // Cache les barres de connexion entre les pastilles
}

export function StepProgress({ status, compact = false, hideSync = false, hideConnectors = false }: StepProgressProps) {
  // Filtrer les étapes si hideSync est activé
  const displaySteps = hideSync ? STEPS.filter(s => s !== 'sync') : STEPS;

  return (
    <div className={`flex items-center ${compact ? 'gap-1' : 'gap-2'}`}>
      {displaySteps.map((step, index) => (
        <StepItem
          key={step}
          step={step}
          status={status}
          isLast={index === displaySteps.length - 1}
          compact={compact}
          hideConnector={hideConnectors}
        />
      ))}
    </div>
  );
}

interface StepItemProps {
  step: Step;
  status: TaskStatus;
  isLast: boolean;
  compact: boolean;
  hideConnector?: boolean;
}

function StepItem({ step, status, isLast, compact, hideConnector = false }: StepItemProps) {
  const completed = isStepCompleted(status, step);
  const running = isStepRunning(status, step);

  // Couleurs et styles
  let circleClass = 'bg-ogmit-border text-ogmit-text-muted';
  let lineClass = 'bg-ogmit-border';

  if (completed) {
    circleClass = 'bg-emerald-500 text-white';
    lineClass = 'bg-emerald-500';
  } else if (running) {
    circleClass = 'bg-blue-500 text-white';
  }

  const sizeClass = compact ? 'w-5 h-5' : 'w-6 h-6';
  const iconSize = compact ? 'w-3 h-3' : 'w-4 h-4';

  return (
    <>
      <div className="flex flex-col items-center">
        {/* Circle */}
        <div className={`${sizeClass} rounded-full flex items-center justify-center ${circleClass}`}>
          {completed ? (
            <Check className={iconSize} />
          ) : running ? (
            <Loader2 className={`${iconSize} animate-spin`} />
          ) : (
            <Circle className={iconSize} />
          )}
        </div>

        {/* Label (not in compact mode) */}
        {!compact && (
          <span className={`text-xs mt-1 ${completed ? 'text-emerald-400' : running ? 'text-blue-400' : 'text-ogmit-text-muted'}`}>
            {getStepLabel(step)}
          </span>
        )}
      </div>

      {/* Connector line */}
      {!isLast && !hideConnector && (
        <div className={`${compact ? 'w-4' : 'w-8'} h-0.5 ${lineClass} -mt-3`} />
      )}
    </>
  );
}
