/**
 * LoginForm B2 Prep
 * v13.0: Utilise le composant partagé avec configuration B2
 */

import { LoginForm as SharedLoginForm } from '../shared/auth';

interface LoginFormProps {
  onLoginSuccess: (name: string, role?: string) => void;
}

// Configuration spécifique B2 Prep
const B2_CONFIG = {
  title: 'B2 Prep Dashboard',
  subtitle: 'Préparation des fichiers',
  icon: '🎬',
  version: 'O-GMIT v13.0 - B2 Prep',
  placeholder: 'Entrez votre token...',
  showRememberMe: false,
};

export function LoginForm({ onLoginSuccess }: LoginFormProps) {
  return (
    <SharedLoginForm
      config={B2_CONFIG}
      onLoginSuccess={(name, role) => onLoginSuccess(name, role)}
    />
  );
}

export default LoginForm;
