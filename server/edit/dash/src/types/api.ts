/**
 * Types pour l'API B4 Edit
 */

// Response du health check
export interface HealthResponse {
  status: string;
  brique: string;
  version: string;
  timestamp: string;
  databases: {
    b1_files: boolean;
    b2_proxies: boolean;
    b3_notes: boolean;
  };
}

// Jour disponible pour export
export interface AvailableDay {
  day: string;
  clips_count: number;
  cameras: string[];
}

// Caméra disponible
export interface AvailableCamera {
  camera: string;
  clips_count: number;
  days: string[];
}

// Options de génération XML
export interface XMLGenerationOptions {
  include_proxies: boolean;
  include_markers: boolean;
  group_by: 'day' | 'camera' | 'none';
  filter_rating_min?: number;
}

// Résultat de génération XML
export interface XMLGenerationResult {
  success: boolean;
  filename: string;
  output_path: string;
  project_name: string;
  stats: {
    clips_total: number;
    clips_added: number;
    days_count: number;
    cameras_count: number;
    notes_attached: number;
    generation_time_ms: number;
  };
  errors?: string[];
}

// Profil colorimétrique
export interface ColorProfile {
  bin_name: string;
  preset_name: string;
  color_space: string;
  lut_file?: string;
}

// Résultat génération JSX
export interface JSXGenerationResult {
  success: boolean;
  filename: string;
  download_url: string;
  script_type: string;
  proxy_count: number;
  ltc_clips_count: number;
  color_profiles_count: number;
  generation_time_ms: number;
  errors?: string[];
}

// Résumé des marqueurs
export interface MarkersSummary {
  total: number;
  by_rating: Record<number, number>;
  by_operator: Record<string, number>;
  by_camera: Record<string, number>;
  good_notes: number;
  filters: {
    day?: string;
    camera?: string;
  };
}

// Marqueur individuel
export interface Marker {
  name: string;
  comment: string;
  in_frame: number;
  out_frame: number;
  rating: number;
  operator?: string;
  camera?: string;
}

// Fichier téléchargeable
export interface DownloadableFile {
  filename: string;
  type: 'xml' | 'jsx';
  size_bytes: number;
  created_at: string;
  download_url: string;
}

// État de génération
export type GenerationStatus = 'idle' | 'generating' | 'success' | 'error';
