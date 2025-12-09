// Types pour l'API O-GMIT Prep (Brique 2)

// =============================================================================
// STATUTS DES TÂCHES PREP
// =============================================================================

export type TaskStatus =
  | 'PENDING'           // Tâche en attente
  | 'CLASSIFYING'       // Classification en cours
  | 'EXTRACTING'        // Extraction métadonnées en cours
  | 'PROXYING'          // Génération proxies en cours
  | 'SUCCESS'           // Tâche terminée avec succès
  | 'WARNING'           // Succès partiel (erreurs mineures)
  | 'FAILED';           // Échec

export type ProxyStatus =
  | 'PENDING'           // En attente
  | 'PROCESSING'        // En cours
  | 'SUCCESS'           // Généré
  | 'ERROR'             // Erreur
  | 'SKIPPED';          // Non vidéo

export type FileType =
  | 'RUSH'              // Fichier vidéo principal
  | 'METADATA'          // Fichier métadonnées (XML, etc.)
  | 'AUDIO'             // Fichier audio séparé
  | 'PROXY'             // Proxy existant
  | 'THUMBNAIL'         // Miniature
  | 'OTHER';            // Autre

export type MetadataConfidence =
  | 'CERTAIN'           // Toutes sources concordent
  | 'RELIABLE'          // Sources fiables concordent
  | 'UNCERTAIN'         // Sources divergent légèrement
  | 'INCONSISTENT'      // Sources contradictoires
  | 'ABSENT';           // Aucune source

// =============================================================================
// INTERFACES
// =============================================================================

export interface PrepTask {
  id: string;
  job_id?: string;                   // ID du job Brique 1
  source_path: string;               // Chemin des rushes
  status: TaskStatus | string;       // Statut (API peut renvoyer SCANNING, HASHING, etc.)
  priority: number;                  // 0=URGENT, 1=FIFO, 2=BATCH
  source_type: string;               // webhook, poll, manual

  // Métadonnées du job Backup (API utilise operator_name, camera_name)
  project_name?: string;
  operator_name?: string;            // Nom de l'opérateur (API)
  cadreur?: string;                  // Alias pour compatibilité
  camera_name?: string;              // Nom de la caméra (API)
  camera?: string;                   // Alias pour compatibilité
  shoot_date?: string;
  manufacturer?: string;             // RED, SONY, GOPRO, etc.

  // Stats (API utilise rush_count, symbiote_count)
  total_files: number;
  rush_count?: number;               // Nombre de rushes (API)
  rush_files?: number;               // Alias pour compatibilité
  symbiote_count?: number;           // Fichiers métadonnées (API)
  metadata_files?: number;           // Alias pour compatibilité
  other_files?: number;
  total_size?: number;               // Peut être null

  // Progression proxy (API)
  duplicate_count?: number;
  proxy_generated?: number;
  proxy_copied?: number;
  proxy_error?: number;

  // Anciens champs (compatibilité)
  files_extracted?: number;
  files_proxied?: number;
  proxy_success?: number;

  // Timestamps (API renvoie ISO strings)
  created_at: string | number;
  started_at?: string | number;
  completed_at?: string | number;
  updated_at?: string;

  // Erreur
  error_message?: string;
}

export interface PrepFile {
  id: string;
  task_id: string;
  filename: string;
  relative_path: string;
  file_type: FileType;
  size: number;

  // Métadonnées techniques
  duration_ms?: number;
  width?: number;
  height?: number;
  fps?: number;
  codec?: string;

  // Métadonnées extraites
  timecode?: string;
  record_date?: string;
  camera_model?: string;
  lens?: string;
  iso?: number;
  shutter_speed?: string;
  aperture?: string;
  white_balance?: string;

  // Confiance
  metadata_confidence?: MetadataConfidence;
  metadata_sources?: string[];

  // Proxy
  proxy_status: ProxyStatus;
  proxy_path?: string;
  proxy_error?: string;

  created_at: number;
}

export interface TaskReport {
  task_id: string;
  task_name: string;
  status: TaskStatus;
  source_type: string;

  // Stats fichiers
  total_files: number;
  rush_files: number;
  metadata_files: number;
  other_files: number;

  // Métadonnées
  files_with_metadata: number;
  metadata_confidence_breakdown: Record<MetadataConfidence, number>;

  // Proxies
  proxies_generated: number;
  proxies_pending: number;
  proxies_error: number;
  total_proxy_size: number;

  // Timing
  created_at: number;
  completed_at?: number;
  duration_seconds?: number;
}

export interface PrepStats {
  // Structure API v2
  task_stats?: Record<string, number>;
  proxy_stats?: Record<string, number>;
  totals?: {
    rushes: number;
    proxies: number;
    duplicates: number;
  };
  queue_paused?: boolean;
  recent_tasks?: PrepTask[];

  // Anciennes propriétés (compatibilité)
  total_tasks?: number;
  tasks_by_status?: Record<TaskStatus, number>;
  total_files?: number;
  total_size?: number;
  proxies_generated?: number;
  proxies_pending?: number;
}

export interface BackupJob {
  id: string;
  status: string;
  destination_path: string;
  final_path?: string;
  project_name: string;
  cadreur: string;
  camera: string;
  shoot_date: string;
  total_files: number;
  total_size: number;
  created_at: number;
  completed_at?: number;
}

// =============================================================================
// HELPERS
// =============================================================================

export const isRunningStatus = (status: TaskStatus | string): boolean =>
  ['CLASSIFYING', 'EXTRACTING', 'PROXYING', 'SCANNING', 'HASHING', 'VERIFYING'].includes(status);

export const isErrorStatus = (status: TaskStatus | string): boolean =>
  status === 'FAILED' || status === 'ERROR';

export const isSuccessStatus = (status: TaskStatus | string): boolean =>
  ['SUCCESS', 'WARNING'].includes(status);

export const isPendingStatus = (status: TaskStatus | string): boolean =>
  status === 'PENDING';

export const formatBytes = (bytes?: number | null): string => {
  if (bytes === undefined || bytes === null || isNaN(bytes)) return '0 o';
  if (bytes >= 1e12) return `${(bytes / 1e12).toFixed(1)} To`;
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} Go`;
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} Mo`;
  if (bytes >= 1e3) return `${(bytes / 1e3).toFixed(1)} Ko`;
  return `${bytes} o`;
};

export const formatBytesRound = (bytes: number): string => {
  if (bytes >= 1e12) return `${Math.round(bytes / 1e12)} To`;
  if (bytes >= 1e9) return `${Math.round(bytes / 1e9)} Go`;
  if (bytes >= 1e6) return `${Math.round(bytes / 1e6)} Mo`;
  if (bytes >= 1e3) return `${Math.round(bytes / 1e3)} Ko`;
  return `${bytes} o`;
};

export const formatDuration = (ms: number): string => {
  const seconds = Math.floor(ms / 1000);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);

  if (hours > 0) {
    return `${hours}h ${minutes % 60}m ${seconds % 60}s`;
  }
  if (minutes > 0) {
    return `${minutes}m ${seconds % 60}s`;
  }
  return `${seconds}s`;
};

export const formatDate = (value?: string | number | null): string => {
  if (!value) return '-';

  let date: Date;
  if (typeof value === 'number') {
    // Unix timestamp
    date = new Date(value * 1000);
  } else {
    // ISO string ou autre format string
    date = new Date(value);
  }

  if (isNaN(date.getTime())) return '-';

  return date.toLocaleString('fr-FR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  });
};

export const getStatusColor = (status: TaskStatus | string): string => {
  switch (status) {
    case 'SUCCESS': return 'text-emerald-400';
    case 'WARNING': return 'text-yellow-400';
    case 'FAILED': return 'text-red-400';
    case 'CLASSIFYING':
    case 'EXTRACTING':
    case 'PROXYING':
    case 'SCANNING':
    case 'HASHING':
    case 'VERIFYING': return 'text-blue-400';
    case 'PENDING': return 'text-gray-400';
    default: return 'text-gray-400';
  }
};

export const getStatusBgColor = (status: TaskStatus | string): string => {
  switch (status) {
    case 'SUCCESS': return 'bg-emerald-500/20 border-emerald-500/30';
    case 'WARNING': return 'bg-yellow-500/20 border-yellow-500/30';
    case 'FAILED': return 'bg-red-500/20 border-red-500/30';
    case 'CLASSIFYING':
    case 'EXTRACTING':
    case 'PROXYING':
    case 'SCANNING':
    case 'HASHING':
    case 'VERIFYING': return 'bg-blue-500/20 border-blue-500/30';
    case 'PENDING': return 'bg-gray-500/20 border-gray-500/30';
    default: return 'bg-gray-500/20 border-gray-500/30';
  }
};

export const getStatusLabel = (status: TaskStatus | string): string => {
  switch (status) {
    case 'PENDING': return 'En attente';
    case 'CLASSIFYING': return 'Classification...';
    case 'EXTRACTING': return 'Extraction...';
    case 'PROXYING': return 'Proxies...';
    case 'SCANNING': return 'Scan...';
    case 'HASHING': return 'Hachage...';
    case 'VERIFYING': return 'Vérification...';
    case 'SUCCESS': return 'Terminé';
    case 'WARNING': return 'Terminé (avertissements)';
    case 'FAILED': return 'Échec';
    default: return status;
  }
};

export const getConfidenceColor = (confidence: MetadataConfidence): string => {
  switch (confidence) {
    case 'CERTAIN': return 'text-emerald-400';
    case 'RELIABLE': return 'text-green-400';
    case 'UNCERTAIN': return 'text-yellow-400';
    case 'INCONSISTENT': return 'text-orange-400';
    case 'ABSENT': return 'text-gray-400';
    default: return 'text-gray-400';
  }
};

export const getPriorityLabel = (priority: number): string => {
  switch (priority) {
    case 0: return 'URGENT';
    case 1: return 'FIFO';
    case 2: return 'BATCH';
    case 3: return 'ON_DEMAND';
    default: return `P${priority}`;
  }
};

export const getProxyStatusLabel = (status: ProxyStatus): string => {
  switch (status) {
    case 'PENDING': return 'En attente';
    case 'PROCESSING': return 'En cours...';
    case 'SUCCESS': return 'Généré';
    case 'ERROR': return 'Erreur';
    case 'SKIPPED': return 'Ignoré';
    default: return status;
  }
};

export const getProxyStatusColor = (status: ProxyStatus): string => {
  switch (status) {
    case 'SUCCESS': return 'text-emerald-400';
    case 'PROCESSING': return 'text-blue-400';
    case 'ERROR': return 'text-red-400';
    case 'PENDING': return 'text-gray-400';
    case 'SKIPPED': return 'text-gray-500';
    default: return 'text-gray-400';
  }
};
