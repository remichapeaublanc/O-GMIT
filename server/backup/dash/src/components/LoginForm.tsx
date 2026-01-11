/**
 * LoginForm B1 Backup
 * v13.0: Utilise le composant partagé avec configuration B1
 */

import { LoginForm as SharedLoginForm } from '../shared/auth';

interface LoginFormProps {
  onLogin: (name: string, role: string) => void;
  sessionExpiredMessage?: string | null;
}

// Configuration spécifique B1 Backup
const B1_CONFIG = {
  title: 'B1 Backup Dashboard',
  subtitle: 'Ingest sécurisé des cartes mémoire',
  icon: '💾',
  version: 'O-GMIT v13.0 - B1 Backup',
  placeholder: 'Entrez votre token...',
  showRememberMe: true,
};

export function LoginForm({ onLogin, sessionExpiredMessage }: LoginFormProps) {
  return (
    <SharedLoginForm
      config={B1_CONFIG}
      onLoginSuccess={onLogin}
      sessionExpiredMessage={sessionExpiredMessage}
    />
  );
}

export default LoginForm;
