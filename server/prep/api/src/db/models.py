"""
O-GMIT B2 Prep - Data Models
============================
Dataclasses pour le typage strict des données.

Version: 1.0.0
Date: 2025-12-13
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, List


# =============================================================================
# ENUMS - Valeurs de statuts et classifications
# =============================================================================

class TaskStatus(str, Enum):
    """Statuts des tâches (dimension unique, 8 valeurs)."""
    READY = "READY"                     # Importée, prête pour scan
    SCANNING = "SCANNING"               # Scan en cours
    SCANNED = "SCANNED"                 # Scan terminé, prête pour queue
    QUEUED = "QUEUED"                   # En queue proxy
    PROXYING = "PROXYING"               # Génération proxy en cours
    DONE = "DONE"                       # Terminée avec succès
    DONE_WITH_ERRORS = "DONE_WITH_ERRORS"  # Terminée avec erreurs partielles
    PAUSED = "PAUSED"                   # En pause (queue)
    PAUSED_MID_TRANSCODE = "PAUSED_MID_TRANSCODE"  # FFmpeg gelé (SIGSTOP), reprise possible
    ERROR = "ERROR"                     # Erreur bloquante


class FileClassification(str, Enum):
    """Classification des fichiers."""
    VIDEO_MASTER = "VIDEO_MASTER"       # Vidéo haute qualité à transcoder
    CAMERA_PROXY = "CAMERA_PROXY"       # Proxy créé par la caméra (ex: SUB/ Sony)
    VIDEO_UNKNOWN = "VIDEO_UNKNOWN"     # Vidéo à clarifier
    AUDIO = "AUDIO"                     # Fichier audio
    PHOTO = "PHOTO"                     # Image
    SYMBIOTE = "SYMBIOTE"               # Métadonnées (XML, SRT, etc.)
    SYSTEM = "SYSTEM"                   # Fichiers système
    UNKNOWN = "UNKNOWN"                 # Non classifié


class WorkerStatus(str, Enum):
    """Statuts des workers."""
    DISABLED = "DISABLED"               # Worker désactivé
    STANDBY = "STANDBY"                 # En attente de travail
    WORKING = "WORKING"                 # En train de traiter
    PAUSED = "PAUSED"                   # Mis en pause


class WorkerMetaStatus(str, Enum):
    """Statuts des workers metadata/scan."""
    DISABLED = "DISABLED"               # Worker désactivé
    STANDBY = "STANDBY"                 # En attente de travail
    SCANNING = "SCANNING"               # En train de scanner
    PAUSED = "PAUSED"                   # Mis en pause


class ProxyStatus(str, Enum):
    """Statuts de génération proxy."""
    PENDING = "PENDING"                 # En attente
    GENERATING = "GENERATING"           # En cours de génération
    DONE = "DONE"                       # Terminé avec succès
    FAILED = "FAILED"                   # Échec
    SKIPPED = "SKIPPED"                 # Ignoré (dédupliqué, etc.)


class PipelineMode(str, Enum):
    """Modes du pipeline."""
    MANUAL = "MANUAL"                   # Contrôle manuel complet
    SEMI_AUTO = "SEMI_AUTO"             # Un clic par tâche
    FULL_AUTO = "FULL_AUTO"             # Tout automatique


class PipelineType(str, Enum):
    """Type de pipeline d'encodage (v4.0)."""
    GPU = "GPU"                         # Full GPU (VAAPI decode + encode)
    HYBRID = "HYBRID"                   # CPU decode + GPU encode


class EncodingStrategy(str, Enum):
    """Stratégie d'encodage utilisée (v4.0)."""
    GPU_FULL = "GPU_FULL"               # Full GPU 1080p HEVC
    HYBRID = "HYBRID"                   # Hybrid 720p HEVC
    CPU_ULTRAFAST = "CPU_ULTRAFAST"     # Full CPU 720p H264


class QualityLevel(str, Enum):
    """Niveau de qualité du proxy généré (v4.0)."""
    OPTIMAL = "OPTIMAL"                 # 1080p HEVC (GPU_FULL)
    REDUCED = "REDUCED"                 # 720p HEVC (HYBRID)
    DEGRADED = "DEGRADED"               # 720p H264 (CPU_ULTRAFAST)


class SymbioteType(str, Enum):
    """Types de fichiers symbiotes."""
    XML_METADATA = "XML_METADATA"       # Métadonnées XML caméra
    SIDECAR = "SIDECAR"                 # Fichiers sidecar
    SUBTITLE = "SUBTITLE"               # Sous-titres
    ALE = "ALE"                         # Avid Log Exchange
    EDL = "EDL"                         # Edit Decision List
    BIM = "BIM"                         # Blackmagic
    UNKNOWN = "UNKNOWN"


# =============================================================================
# DATACLASSES - Modèles de données
# =============================================================================

@dataclass
class Task:
    """Une tâche B2 (job B1 importé)."""
    id: int
    b1_job_id: str
    b1_signature: str
    project_name: str
    shoot_date: str
    source_path: str
    status: TaskStatus

    # Optionnels
    operator_name: Optional[str] = None
    camera_name: Optional[str] = None
    card_label: Optional[str] = None
    b1_expected_files: int = 0
    b1_expected_size: int = 0
    status_before_pause: Optional[str] = None

    # Timestamps scan
    scan_started_at: Optional[str] = None
    scan_completed_at: Optional[str] = None
    scan_error: Optional[str] = None

    # Timestamps proxy
    proxy_started_at: Optional[str] = None
    proxy_completed_at: Optional[str] = None
    proxy_error: Optional[str] = None

    # Compteurs fichiers
    files_total: int = 0
    files_video_master: int = 0
    files_camera_proxy: int = 0
    files_audio: int = 0
    files_photo: int = 0
    files_symbiote: int = 0
    files_system: int = 0
    files_unknown: int = 0

    # Compteurs proxies
    proxies_total: int = 0
    proxies_completed: int = 0
    proxies_failed: int = 0
    proxies_skipped: int = 0

    # Compteurs organisation photos/sons
    photos_organized: int = 0
    sounds_organized: int = 0

    # Worker
    assigned_worker_id: Optional[int] = None
    assigned_at: Optional[str] = None

    # v4.0: Pipeline dominant (HYBRID si au moins un fichier HYBRID)
    dominant_pipeline_type: str = "GPU"

    # v4.1: Système de priorités
    priority_offset: int = 0              # Ajustement manuel (+/-)
    calculated_priority: int = 2          # Priorité finale (0-5)
    is_guest: bool = False                # True si opérateur invité (nom-XX)

    # Timestamps
    created_at: str = ""
    updated_at: str = ""


@dataclass
class File:
    """Un fichier découvert lors du scan."""
    id: int
    task_id: int
    filename: str
    relative_path: str
    absolute_path: str
    file_size: int
    classification: FileClassification

    # Optionnels
    file_hash: Optional[str] = None
    mime_type: Optional[str] = None
    classification_reason: Optional[str] = None

    # Métadonnées vidéo
    duration_ms: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    framerate: Optional[str] = None
    codec_name: Optional[str] = None
    codec_profile: Optional[str] = None
    pix_fmt: Optional[str] = None
    bit_depth: Optional[int] = None
    color_space: Optional[str] = None
    color_transfer: Optional[str] = None
    bitrate: Optional[int] = None

    # v12.9.0: Métadonnées temporelles (pour B4 Edit)
    timecode_start: Optional[str] = None       # ex: "14:32:17:09" (choisi selon priorité)
    timecode_end: Optional[str] = None         # Calculé: start + duration
    datetime_recorded: Optional[str] = None    # ISO datetime fallback
    # v4.2.0: Source du timecode
    timecode_source: Optional[str] = None      # 'metadata', 'ltc_audio', 'bwf', 'xml_sidecar'
    # v4.2.1: Stockage des deux sources de timecode
    timecode_metadata: Optional[str] = None    # TC depuis métadonnées (rtmd/format_tags)
    timecode_ltc: Optional[str] = None         # TC depuis audio LTC
    # v4.2.2: Canal contenant le signal LTC (pour séparation audio B4)
    ltc_channel: Optional[int] = None          # 0=left, 1=right, None=pas de LTC

    # Métadonnées audio
    audio_codec: Optional[str] = None
    audio_channels: Optional[int] = None
    audio_sample_rate: Optional[int] = None

    # Timestamps fichier
    file_created_at: Optional[str] = None
    file_modified_at: Optional[str] = None

    # Timestamps système
    discovered_at: str = ""
    analyzed_at: Optional[str] = None


@dataclass
class Proxy:
    """Un proxy généré."""
    id: int
    file_id: int
    task_id: int
    proxy_filename: str
    proxy_path: str
    ffmpeg_profile_id: str
    status: ProxyStatus

    # Optionnels
    proxy_size: Optional[int] = None
    generation_started_at: Optional[str] = None
    generation_completed_at: Optional[str] = None
    generation_duration_ms: Optional[int] = None
    generation_speed: Optional[float] = None
    worker_id: Optional[int] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    source_hash: Optional[str] = None
    proxy_hash: Optional[str] = None
    deduplicated_from_id: Optional[int] = None
    created_at: str = ""


@dataclass
class Worker:
    """État d'un worker proxy."""
    id: int
    enabled: bool
    status: WorkerStatus
    paused: bool

    # Tâche en cours
    current_task_id: Optional[int] = None
    current_file_id: Optional[int] = None
    current_file_name: Optional[str] = None

    # Progression encodage
    encoding_percent: float = 0.0
    encoding_speed: float = 0.0
    encoding_eta_seconds: int = 0

    # FFmpeg
    ffmpeg_pid: Optional[int] = None

    # Commande en attente (PAUSE, RESUME, KILL)
    pending_command: Optional[str] = None

    # Stats
    files_processed: int = 0
    files_failed: int = 0
    total_processing_time_ms: int = 0

    # Heartbeat
    last_heartbeat: Optional[str] = None
    last_error: Optional[str] = None
    started_at: Optional[str] = None
    updated_at: str = ""

    # v4.0: Worker Strategy - Préférences
    preferred_pipeline: str = "GPU"               # 'GPU', 'HYBRID', 'ANY'
    default_pinning: str = "12-15"                # CPU cores par défaut (taskset)


@dataclass
class WorkerMeta:
    """État d'un worker metadata/scan."""
    id: int
    enabled: bool
    status: WorkerMetaStatus
    paused: bool

    # Tâche en cours
    current_task_id: Optional[int] = None
    current_folder: Optional[str] = None

    # Stats
    tasks_scanned: int = 0
    files_found: int = 0
    scan_errors: int = 0

    # Heartbeat
    last_heartbeat: Optional[str] = None
    last_error: Optional[str] = None
    started_at: Optional[str] = None
    updated_at: str = ""


@dataclass
class GlobalConfig:
    """Configuration globale."""
    pipeline_mode: PipelineMode = PipelineMode.MANUAL
    global_pause: bool = False
    active_workers_count: int = 1
    active_ffmpeg_profile: str = "dev_current"
    auto_sync_enabled: bool = False
    auto_sync_interval_seconds: int = 300
    last_auto_sync: Optional[str] = None
    total_tasks_processed: int = 0
    total_files_processed: int = 0
    total_processing_time_ms: int = 0
    updated_at: str = ""


@dataclass
class FFmpegProfile:
    """Profil d'encodage FFmpeg."""
    id: str
    name: str
    resolution: str
    codec: str
    preset: str
    crf: int

    # Optionnels
    description: Optional[str] = None
    tune: Optional[str] = None
    pix_fmt: str = "yuv420p"
    audio_codec: str = "copy"
    audio_bitrate: Optional[str] = None
    container: str = "mov"
    is_default: bool = False
    created_at: str = ""


@dataclass
class TaskHistory:
    """Entrée d'historique de changement de statut."""
    id: int
    task_id: int
    old_status: Optional[str]
    new_status: str
    changed_by: Optional[str]
    message: Optional[str]
    created_at: str


# =============================================================================
# HELPERS - Conversion depuis/vers dict SQLite
# =============================================================================

def task_from_row(row: dict) -> Task:
    """Convertit une ligne SQLite en Task."""
    return Task(
        id=row["id"],
        b1_job_id=row["b1_job_id"],
        b1_signature=row["b1_signature"],
        project_name=row["project_name"],
        shoot_date=row["shoot_date"],
        source_path=row["source_path"],
        status=TaskStatus(row["status"]),
        operator_name=row.get("operator_name"),
        camera_name=row.get("camera_name"),
        card_label=row.get("card_label"),
        b1_expected_files=row.get("b1_expected_files", 0),
        b1_expected_size=row.get("b1_expected_size", 0),
        status_before_pause=row.get("status_before_pause"),
        scan_started_at=row.get("scan_started_at"),
        scan_completed_at=row.get("scan_completed_at"),
        scan_error=row.get("scan_error"),
        proxy_started_at=row.get("proxy_started_at"),
        proxy_completed_at=row.get("proxy_completed_at"),
        proxy_error=row.get("proxy_error"),
        files_total=row.get("files_total", 0),
        files_video_master=row.get("files_video_master", 0),
        files_camera_proxy=row.get("files_camera_proxy", 0),
        files_audio=row.get("files_audio", 0),
        files_photo=row.get("files_photo", 0),
        files_symbiote=row.get("files_symbiote", 0),
        files_system=row.get("files_system", 0),
        files_unknown=row.get("files_unknown", 0),
        proxies_total=row.get("proxies_total", 0),
        proxies_completed=row.get("proxies_completed", 0),
        proxies_failed=row.get("proxies_failed", 0),
        proxies_skipped=row.get("proxies_skipped", 0),
        photos_organized=row.get("photos_organized", 0),
        sounds_organized=row.get("sounds_organized", 0),
        assigned_worker_id=row.get("assigned_worker_id"),
        assigned_at=row.get("assigned_at"),
        dominant_pipeline_type=row.get("dominant_pipeline_type", "GPU"),
        # v4.1: Priorités
        priority_offset=row.get("priority_offset", 0),
        calculated_priority=row.get("calculated_priority", 2),
        is_guest=bool(row.get("is_guest", 0)),
        created_at=row.get("created_at", ""),
        updated_at=row.get("updated_at", ""),
    )


def worker_from_row(row: dict) -> Worker:
    """Convertit une ligne SQLite en Worker."""
    return Worker(
        id=row["id"],
        enabled=bool(row.get("enabled", 0)),
        status=WorkerStatus(row["status"]),
        paused=bool(row.get("paused", 0)),
        current_task_id=row.get("current_task_id"),
        current_file_id=row.get("current_file_id"),
        current_file_name=row.get("current_file_name"),
        encoding_percent=row.get("encoding_percent", 0.0) or 0.0,
        encoding_speed=row.get("encoding_speed", 0.0) or 0.0,
        encoding_eta_seconds=row.get("encoding_eta_seconds", 0) or 0,
        ffmpeg_pid=row.get("ffmpeg_pid"),
        files_processed=row.get("files_processed", 0),
        files_failed=row.get("files_failed", 0),
        total_processing_time_ms=row.get("total_processing_time_ms", 0),
        last_heartbeat=row.get("last_heartbeat"),
        last_error=row.get("last_error"),
        started_at=row.get("started_at"),
        updated_at=row.get("updated_at", ""),
        # v4.0: Worker Strategy
        preferred_pipeline=row.get("preferred_pipeline", "GPU"),
        default_pinning=row.get("default_pinning", "12-15"),
    )


def file_from_row(row: dict) -> File:
    """Convertit une ligne SQLite en File."""
    return File(
        id=row["id"],
        task_id=row["task_id"],
        filename=row["filename"],
        relative_path=row["relative_path"],
        absolute_path=row["absolute_path"],
        file_size=row.get("file_size", 0),
        classification=FileClassification(row.get("classification", "UNKNOWN")),
        file_hash=row.get("file_hash"),
        mime_type=row.get("mime_type"),
        classification_reason=row.get("classification_reason"),
        duration_ms=row.get("duration_ms"),
        width=row.get("width"),
        height=row.get("height"),
        framerate=row.get("framerate"),
        codec_name=row.get("codec_name"),
        codec_profile=row.get("codec_profile"),
        pix_fmt=row.get("pix_fmt"),
        bit_depth=row.get("bit_depth"),
        color_space=row.get("color_space"),
        color_transfer=row.get("color_transfer"),
        bitrate=row.get("bitrate"),
        # v12.9.0: Métadonnées temporelles
        timecode_start=row.get("timecode_start"),
        timecode_end=row.get("timecode_end"),
        datetime_recorded=row.get("datetime_recorded"),
        # v4.2.0/v4.2.1: Timecode source et stockage dual
        timecode_source=row.get("timecode_source"),
        timecode_metadata=row.get("timecode_metadata"),
        timecode_ltc=row.get("timecode_ltc"),
        ltc_channel=row.get("ltc_channel"),
        audio_codec=row.get("audio_codec"),
        audio_channels=row.get("audio_channels"),
        audio_sample_rate=row.get("audio_sample_rate"),
        file_created_at=row.get("file_created_at"),
        file_modified_at=row.get("file_modified_at"),
        discovered_at=row.get("discovered_at", ""),
        analyzed_at=row.get("analyzed_at"),
    )


def proxy_from_row(row: dict) -> Proxy:
    """Convertit une ligne SQLite en Proxy."""
    return Proxy(
        id=row["id"],
        file_id=row["file_id"],
        task_id=row["task_id"],
        proxy_filename=row["proxy_filename"],
        proxy_path=row["proxy_path"],
        ffmpeg_profile_id=row["ffmpeg_profile_id"],
        status=ProxyStatus(row.get("status", "PENDING")),
        proxy_size=row.get("proxy_size"),
        generation_started_at=row.get("generation_started_at"),
        generation_completed_at=row.get("generation_completed_at"),
        generation_duration_ms=row.get("generation_duration_ms"),
        generation_speed=row.get("generation_speed"),
        worker_id=row.get("worker_id"),
        error_message=row.get("error_message"),
        retry_count=row.get("retry_count", 0),
        source_hash=row.get("source_hash"),
        proxy_hash=row.get("proxy_hash"),
        deduplicated_from_id=row.get("deduplicated_from_id"),
        created_at=row.get("created_at", ""),
    )


def config_from_row(row: dict) -> GlobalConfig:
    """Convertit une ligne SQLite en GlobalConfig."""
    return GlobalConfig(
        pipeline_mode=PipelineMode(row.get("pipeline_mode", "MANUAL")),
        global_pause=bool(row.get("global_pause", 0)),
        active_workers_count=row.get("active_workers_count", 1),
        active_ffmpeg_profile=row.get("active_ffmpeg_profile", "dev_current"),
        auto_sync_enabled=bool(row.get("auto_sync_enabled", 0)),
        auto_sync_interval_seconds=row.get("auto_sync_interval_seconds", 300),
        last_auto_sync=row.get("last_auto_sync"),
        total_tasks_processed=row.get("total_tasks_processed", 0),
        total_files_processed=row.get("total_files_processed", 0),
        total_processing_time_ms=row.get("total_processing_time_ms", 0),
        updated_at=row.get("updated_at", ""),
    )


def profile_from_row(row: dict) -> FFmpegProfile:
    """Convertit une ligne SQLite en FFmpegProfile."""
    return FFmpegProfile(
        id=row["id"],
        name=row["name"],
        resolution=row["resolution"],
        codec=row["codec"],
        preset=row["preset"],
        crf=row["crf"],
        description=row.get("description"),
        tune=row.get("tune"),
        pix_fmt=row.get("pix_fmt", "yuv420p"),
        audio_codec=row.get("audio_codec", "copy"),
        audio_bitrate=row.get("audio_bitrate"),
        container=row.get("container", "mov"),
        is_default=bool(row.get("is_default", 0)),
        created_at=row.get("created_at", ""),
    )


def worker_meta_from_row(row: dict) -> WorkerMeta:
    """Convertit une ligne SQLite en WorkerMeta."""
    return WorkerMeta(
        id=row["id"],
        enabled=bool(row.get("enabled", 0)),
        status=WorkerMetaStatus(row["status"]),
        paused=bool(row.get("paused", 0)),
        current_task_id=row.get("current_task_id"),
        current_folder=row.get("current_folder"),
        tasks_scanned=row.get("tasks_scanned", 0),
        files_found=row.get("files_found", 0),
        scan_errors=row.get("scan_errors", 0),
        last_heartbeat=row.get("last_heartbeat"),
        last_error=row.get("last_error"),
        started_at=row.get("started_at"),
        updated_at=row.get("updated_at", ""),
    )
