// Types pour l'API O-GMIT

// =============================================================================
// STATUTS DES JOBS (v12.0.1 - Mise à jour)
// =============================================================================
// Statuts legacy (rétrocompatibilité uniquement):
// - RESUME_AVAILABLE, REPAIR_AVAILABLE → remplacés par flags (source_card_available)
// - DELTA_DETECTED, DUPLICATE_DETECTED, PRESCAN_NEW → l'agent ne crée pas de statuts
// - RETRYING → couvert par DISCONNECTED + auto-reprise
// - BLOCKED → fonctionnalité reportée
// - DELTA → remplacé par PENDING + delta_mode flag
//
// v12.0.1: TRANSFER_COMPLETE réhabilité comme statut transitoire officiel
// (entre fin transfert et début vérification)

export type JobStatus =
  // États actifs
  | 'PENDING'           // Job créé, en attente de démarrage
  | 'RUNNING'           // Transfert en cours
  | 'PAUSED'            // Transfert en pause

  // États transitoires (attente confirmation agent ou serveur)
  | 'PAUSING'           // Pause demandée, attente confirmation
  | 'RESUMING'          // Reprise demandée, attente confirmation
  | 'CANCELLING'        // Annulation demandée, attente confirmation
  | 'TRANSFER_COMPLETE' // Transfert terminé, en attente vérification serveur
  | 'VERIFYING_SERVER'  // Vérification en cours sur serveur

  // États de succès
  | 'VERIFIED_OK'       // Transfert réussi et vérifié
  | 'EJECTED'           // Carte éjectée après succès

  // États d'erreur
  | 'FAILED'            // Échec du transfert
  | 'CORRUPTED'         // Vérification échouée (fichiers corrompus)
  | 'TRANSFER_ERROR'    // Erreur réseau pendant transfert
  | 'CANCELLED'         // Annulé par l'utilisateur
  | 'DISCONNECTED'      // Agent déconnecté (perte heartbeat)

  // États de réparation (workflow REVERIFY)
  | 'REVERIFY'          // Re-vérification en cours avec manifest frais
  | 'REPAIR_NEEDED'     // Fichiers spécifiques à recopier identifiés

  // Statuts legacy (rétrocompatibilité API uniquement)
  | 'RESUME_AVAILABLE'  // @deprecated - utiliser FAILED + source_card_available
  | 'REPAIR_AVAILABLE'  // @deprecated - utiliser CORRUPTED + source_card_available
  | 'DELTA'             // @deprecated - utiliser PENDING + delta_mode
  | 'DELTA_DETECTED'    // @deprecated - ne devrait plus exister
  | 'DUPLICATE_DETECTED'// @deprecated - ne devrait plus exister
  | 'PRESCAN_NEW'       // @deprecated - ne devrait plus exister
  | 'RETRYING'          // @deprecated - utiliser DISCONNECTED
  | 'BLOCKED';          // @deprecated - fonctionnalité supprimée

export interface Job {
  id: string;
  status: JobStatus;
  source: string;
  destination_path: string;
  final_path?: string;
  project_name: string;
  cadreur: string;
  camera: string;
  shoot_date: string;
  agent_id: string;
  drive_mountpoint: string;
  total_files: number;
  total_size: number;
  transferred_files?: number;
  transferred_size?: number;
  progress: number;
  speed?: string;
  eta?: string;
  created_at: number;
  started_at?: number;
  completed_at?: number;
  error_message?: string;
  archived?: boolean;
  // v11.1.0: Job supprimé (invisible dans l'interface, ignoré pour reprise)
  visible?: boolean;
  // v10.19.2: Indicateur carte source disponible (sans changer le statut d'erreur)
  source_card_available?: boolean;
  source_card_agent_id?: string;
  source_card_mountpoint?: string;
  // v11.5.2: Identifiants device pour blocage PWA
  device_id?: string;
  local_ip?: string;
  // v12.9.0: Statut préparation B2 (proxies)
  prep_status?: 'pending' | 'ready' | 'warning' | 'error';
  prep_error?: string;
}

export interface Drive {
  name: string;
  mountpoint: string;
  size_gb: number;
  used_gb: number;
  free_gb?: number;
}

export interface Agent {
  id: string;
  name: string;
  lastHeartbeat: number;
  drives: Drive[];
  isOnline: boolean;
}

// v11.0.10: Session dashboard active
export interface DashboardSession {
  session_id: string;
  token_name: string;
  role: string;
  last_seen_ago: number;
}

// v11.1: Client PWA actif avec son token_name et role (uploads en cours)
export interface PwaClientInfo {
  name: string;
  role: string;
  last_seen: number;
}

// v11.1: Session PWA active (agent web connecté via heartbeat)
export interface PwaSession {
  session_id: string;
  token_name: string;
  role: string;
  last_seen_ago: number;
}

export interface ApiState {
  jobs: Job[];
  drives: Record<string, Drive[]>;
  heartbeats: Record<string, number>;
  pwa_clients: Record<string, PwaClientInfo>;
  dashboard_sessions?: DashboardSession[];
  pwa_sessions?: PwaSession[];
}

export interface SystemStats {
  storage: {
    total_bytes: number;
    used_bytes: number;
    free_bytes: number;
    percent_used: number;
    human_total: string;
    human_used: string;
    human_free: string;
  };
  files: {
    total_files: number;
    total_size: number;
    total_size_human: string;
    real_size: number;
    real_size_human: string;
    today_files: number;
    today_size: number;
    today_size_human: string;
  };
  // v1.1.0: Stats Unraid (CPU, GPU, températures, réseau)
  unraid?: {
    cpu_percent: number;
    gpu_percent: number;
    temp_cpu: number | null;
    temp_mb: number | null;
    temp_nvme: number | null;
    net_rx_speed: number;
    net_tx_speed: number;
    disk_used_bytes: number;
    disk_total_bytes: number;
    timestamp?: string;
    error?: string;
  };
}

export interface ConfigLists {
  operators: string[];
  cameras: string[];
  all_operators: string[];
  all_cameras: string[];
  custom_operators: string[];
  custom_cameras: string[];
  projects?: string[];
  default_project?: string;
  date_config: {
    max_days_past: number;
  };
}

export interface AvailableCard {
  agent_id: string;
  mountpoint: string;
  name: string;
  status: 'NEW' | 'DUPLICATE' | 'DELTA_AVAILABLE' | 'RESUMABLE';
  original_job?: Job;
  new_files_count?: number;
  existing_files_count?: number;
  total_files?: number;
}

export interface BlockedDevice {
  device_id: string;
  local_ip: string;
  token_name: string;
  blocked_at: number;
  job_id?: string;
  // v12.4: Champs additionnels depuis blocked_devices.py
  blocked_by?: string;
  reason?: string;
}

export interface MetadataPreview {
  valid: boolean;
  new_path?: string;
  changes?: Record<string, { from: string; to: string }>;
  files_count?: number;
  total_size_human?: string;
  error?: string;
  error_code?: string;
}

// =============================================================================
// HELPERS DE CATÉGORISATION DES STATUTS
// =============================================================================

/**
 * États où un transfert/vérification est en cours (animation spinner)
 * Inclut CANCELLING car on attend la confirmation de l'agent
 * v12.0.1: Ajout TRANSFER_COMPLETE (en attente vérification serveur)
 */
export const isRunningStatus = (status: JobStatus): boolean =>
  ['RUNNING', 'PAUSING', 'RESUMING', 'CANCELLING', 'TRANSFER_COMPLETE', 'VERIFYING_SERVER'].includes(status);

/**
 * États d'erreur nécessitant une intervention utilisateur
 * DISCONNECTED inclus car nécessite attention (relancer agent ou archiver)
 */
export const isErrorStatus = (status: JobStatus): boolean =>
  ['FAILED', 'CORRUPTED', 'TRANSFER_ERROR', 'CANCELLED', 'DISCONNECTED'].includes(status);

/**
 * États de succès (job terminé correctement)
 */
export const isSuccessStatus = (status: JobStatus): boolean =>
  ['VERIFIED_OK', 'EJECTED'].includes(status);

/**
 * État en attente de démarrage
 */
export const isPendingStatus = (status: JobStatus): boolean =>
  status === 'PENDING';

/**
 * État de pause (job suspendu manuellement)
 */
export const isPausedStatus = (status: JobStatus): boolean =>
  status === 'PAUSED';

/**
 * Formate une taille en octets avec 1 décimale (pour les détails/tâches)
 */
export const formatBytes = (bytes: number): string => {
  if (bytes >= 1e12) return `${(bytes / 1e12).toFixed(1)} To`;
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} Go`;
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} Mo`;
  if (bytes >= 1e3) return `${(bytes / 1e3).toFixed(1)} Ko`;
  return `${bytes} o`;
};

/**
 * Formate une taille en octets arrondie (pour la sidebar)
 */
export const formatBytesRound = (bytes: number): string => {
  if (bytes >= 1e12) return `${Math.round(bytes / 1e12)} To`;
  if (bytes >= 1e9) return `${Math.round(bytes / 1e9)} Go`;
  if (bytes >= 1e6) return `${Math.round(bytes / 1e6)} Mo`;
  if (bytes >= 1e3) return `${Math.round(bytes / 1e3)} Ko`;
  return `${bytes} o`;
};

/**
 * Formate une vitesse en octets/s avec 1 décimale
 */
export const formatSpeed = (bytesPerSec: number): string => {
  if (bytesPerSec >= 1e9) return `${(bytesPerSec / 1e9).toFixed(1)} Go/s`;
  if (bytesPerSec >= 1e6) return `${(bytesPerSec / 1e6).toFixed(1)} Mo/s`;
  if (bytesPerSec >= 1e3) return `${(bytesPerSec / 1e3).toFixed(1)} Ko/s`;
  return `${bytesPerSec} o/s`;
};

/**
 * Formate une vitesse en octets/s arrondie (pour la sidebar)
 */
export const formatSpeedRound = (bytesPerSec: number): string => {
  if (bytesPerSec >= 1e9) return `${Math.round(bytesPerSec / 1e9)} Go/s`;
  if (bytesPerSec >= 1e6) return `${Math.round(bytesPerSec / 1e6)} Mo/s`;
  if (bytesPerSec >= 1e3) return `${Math.round(bytesPerSec / 1e3)} Ko/s`;
  return `${bytesPerSec} o/s`;
};

export const formatDate = (timestamp: number): string => {
  return new Date(timestamp * 1000).toLocaleString('fr-FR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  });
};

/**
 * v12.1: Convertit un chemin de stockage en chemin d'affichage pour l'UI.
 * Masque les préfixes techniques (/app/mnt_data, /nas) pour n'afficher
 * que le chemin relatif au projet.
 *
 * Exemples:
 *   /app/mnt_data/PROJECT/RUSHES/... -> PROJECT/RUSHES/...
 *   /nas/PROJECT/RUSHES/...          -> PROJECT/RUSHES/...
 *   PROJECT/RUSHES/...               -> PROJECT/RUSHES/...
 */
export const displayPath = (path: string | undefined | null): string => {
  if (!path) return '-';

  // Supprimer le préfixe Docker
  if (path.startsWith('/app/mnt_data/')) {
    return path.substring('/app/mnt_data/'.length);
  }
  if (path.startsWith('/app/mnt_data')) {
    return path.substring('/app/mnt_data'.length).replace(/^\//, '');
  }

  // Supprimer l'ancien préfixe /nas (rétrocompatibilité)
  if (path.startsWith('/nas/')) {
    return path.substring('/nas/'.length);
  }
  if (path.startsWith('/nas')) {
    return path.substring('/nas'.length).replace(/^\//, '');
  }

  // Déjà un chemin relatif
  return path;
};
