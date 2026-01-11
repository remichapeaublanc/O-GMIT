/**
 * LoginForm B3 Notes
 * v13.0: Utilise le composant partagé avec configuration B3
 */

import { LoginForm as SharedLoginForm } from '../shared/auth';

interface LoginFormProps {
  onLoginSuccess: (name: string, role?: string) => void;
}

// Configuration spécifique B3 Notes
const B3_CONFIG = {
  title: 'B3 Notes Dashboard',
  subtitle: 'Gestion des notes terrain',
  icon: '📝',
  version: 'O-GMIT v13.0 - B3 Notes',
  placeholder: 'Entrez votre token...',
  showRememberMe: false,
};

export function LoginForm({ onLoginSuccess }: LoginFormProps) {
  return (
    <SharedLoginForm
      config={B3_CONFIG}
      onLoginSuccess={(name, role) => onLoginSuccess(name, role)}
    />
  );
}

export default LoginForm;
