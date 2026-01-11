/**
 * LoginForm B4 Edit
 * v13.0: Utilise le composant partagé avec configuration B4
 */

import { LoginForm as SharedLoginForm } from '../shared/auth';

interface LoginFormProps {
  onLoginSuccess: (userName: string, role?: string) => void;
}

// Configuration spécifique B4 Edit
const B4_CONFIG = {
  title: 'B4 Edit Dashboard',
  subtitle: 'Assistant Monteur',
  icon: '🎬',
  version: 'O-GMIT v13.0 - B4 Edit',
  placeholder: 'Entrez votre token...',
  showRememberMe: false,
};

export default function LoginForm({ onLoginSuccess }: LoginFormProps) {
  return (
    <SharedLoginForm
      config={B4_CONFIG}
      onLoginSuccess={(name, role) => onLoginSuccess(name, role)}
    />
  );
}
