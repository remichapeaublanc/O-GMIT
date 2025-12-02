// Types pour l'API O-GMIT

export type JobStatus =
  | 'PENDING'
  | 'RUNNING'
  | 'PAUSED'
  | 'PAUSING'
  | 'RESUMING'
  | 'CANCELLING'
  | 'CANCELLED'
  | 'VERIFYING_SERVER'
  | 'VERIFIED_OK'
  | 'EJECTED'
  | 'FAILED'
  | 'CORRUPTED'
  | 'TRANSFER_ERROR'
  | 'DISCONNECTED'
  | 'RESUME_AVAILABLE'
  | 'REPAIR_AVAILABLE'
  | 'REVERIFY'
  | 'REPAIR_NEEDED'
  | 'DELTA'
  | 'DELTA_DETECTED'
  | 'DUPLICATE_DETECTED'
  | 'PRESCAN_NEW'
  | 'RETRYING'
  | 'TRANSFER_COMPLETE'
  | 'BLOCKED';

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
  // v10.19.2: Indicateur carte source disponible (sans changer le statut d'erreur)
  source_card_available?: boolean;
  source_card_agent_id?: string;
  source_card_mountpoint?: string;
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

export interface ApiState {
  jobs: Job[];
  drives: Record<string, Drive[]>;
  heartbeats: Record<string, number>;
  pwa_clients: Record<string, { name: string; last_seen: number }>;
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
  files_indexed: number;
  active_jobs: number;
  completed_today: number;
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

// Helpers
export const isRunningStatus = (status: JobStatus): boolean =>
  ['RUNNING', 'PAUSING', 'RESUMING', 'VERIFYING_SERVER'].includes(status);

export const isErrorStatus = (status: JobStatus): boolean =>
  ['FAILED', 'CORRUPTED', 'TRANSFER_ERROR', 'CANCELLED'].includes(status);

export const isSuccessStatus = (status: JobStatus): boolean =>
  ['VERIFIED_OK', 'EJECTED'].includes(status);

export const isPendingStatus = (status: JobStatus): boolean =>
  ['PENDING', 'DELTA', 'RESUME_AVAILABLE', 'REPAIR_AVAILABLE'].includes(status);

export const formatBytes = (bytes: number): string => {
  if (bytes >= 1e12) return `${(bytes / 1e12).toFixed(1)} To`;
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} Go`;
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} Mo`;
  if (bytes >= 1e3) return `${(bytes / 1e3).toFixed(1)} Ko`;
  return `${bytes} o`;
};

export const formatDate = (timestamp: number): string => {
  return new Date(timestamp * 1000).toLocaleString('fr-FR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  });
};
