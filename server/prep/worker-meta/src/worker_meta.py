"""
O-GMIT Brique 2 - Worker Scan + Metadata
=========================================
Worker unifié pour le scan, la classification et l'extraction de métadonnées.

Pipeline:
1. Récupère les tâches de scan en attente depuis l'API
2. Scanne le dossier source (classification par extension)
3. FFprobe UNIQUE par fichier vidéo (classif + métadonnées complètes)
4. Envoie les résultats à l'API (fichiers classifiés + métadonnées)

Ce worker combine les anciennes étapes "scan" et "metadata" en une seule.
Résultat: workflow simplifié à 3 étapes (Sync → Scan+Meta → Proxies)

v2.0 - 2025-12-10 - Fusion scan + classification + métadonnées
"""

import os
import sys
import time
import json
import logging
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass, asdict
from enum import Enum

import requests
import yaml

# v4.2.0: Import LTC decoder pour extraction timecode audio
try:
    from ltc_decoder import extract_ltc_timecode, is_ltc_available
    LTC_AVAILABLE = is_ltc_available()
except ImportError:
    LTC_AVAILABLE = False
    extract_ltc_timecode = None
    logging.getLogger("worker-meta").warning("[LTC] Module ltc_decoder non disponible")

# =============================================================================
# Configuration
# =============================================================================


def _safe_int(env_var: str, default: int) -> int:
    """Parse int depuis env var avec fallback sécurisé (v2.0.1)."""
    try:
        return int(os.environ.get(env_var, str(default)))
    except (ValueError, TypeError):
        logging.warning(f"Invalid {env_var} value, using default: {default}")
        return default


# v2.0.1: Validation du LOG_LEVEL avec whitelist
_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_log_level_raw = os.environ.get("LOG_LEVEL", "INFO").upper()
LOG_LEVEL = _log_level_raw if _log_level_raw in _VALID_LOG_LEVELS else "INFO"

API_URL = os.environ.get("PREP_API_URL", "http://ogmit-prep-api:9002")
# v2.0.1: Utilise _safe_int pour validation robuste
POLL_INTERVAL = _safe_int("POLL_INTERVAL", 5)
MAX_CONCURRENT = _safe_int("MAX_CONCURRENT", 4)
# v12.8.0: Timeout augmenté de 30s à 120s pour gros fichiers (25+ GB) sous charge NAS
# v2.0.1: Utilise _safe_int pour validation robuste
FFPROBE_TIMEOUT = _safe_int("FFPROBE_TIMEOUT", 120)

# =============================================================================
# Architecture Multi-Workers Meta v1.0 (2025-12-28)
# =============================================================================
# WORKER_META_ID : Identifiant unique du worker-meta (1 ou 2)
# Chaque worker Docker a son propre WORKER_META_ID défini dans docker-compose.yml
# Le worker n'est actif que si enabled=True dans workers_meta_state
# Si un worker tombe, l'autre peut continuer le traitement
# v2.0.1: Utilise _safe_int pour validation robuste
WORKER_META_ID = _safe_int("WORKER_META_ID", 1)
# Chemin du fichier de configuration des catégories de fichiers
# En Docker: /app/config/file_categories.yaml (monté depuis shared/config/)
# Si le fichier n'existe pas, _get_default_config() sera utilisé (voir load_config())
# NOTE: Le chemin Mac (/Volumes/...) a été supprimé - Ref: AUDIT_B2_HARDCODED_2025-12-11.md
CONFIG_PATH = os.environ.get("CONFIG_DIR", "/app/config") + "/file_categories.yaml"

# Logging
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("worker-meta")


# =============================================================================
# Énumérations et Dataclasses
# =============================================================================

class FileCategory(Enum):
    """Catégories de fichiers après classification."""
    VIDEO_MASTER = "video_master"
    CAMERA_PROXY = "camera_proxy"       # Proxy créé par la caméra (ex: SUB/ Sony)
    VIDEO_UNKNOWN = "video_unknown"
    AUDIO = "audio"
    PHOTO = "photo"
    SYMBIOTE = "symbiote"
    SYSTEM = "system"
    UNKNOWN = "unknown"


class PreCategory(Enum):
    """Pré-catégories basées sur l'extension."""
    VIDEO = "video"
    AUDIO = "audio"
    PHOTO = "photo"
    SYMBIOTE = "symbiote"
    PROXY_KNOWN = "proxy_known"
    SYSTEM = "system"
    UNKNOWN = "unknown"


@dataclass
class FileResult:
    """Résultat de la classification et métadonnées d'un fichier."""
    file_path: str
    filename: str
    extension: str
    file_size: int
    category: str  # Valeur de FileCategory
    pre_category: str  # Valeur de PreCategory

    # Métadonnées FFprobe (si VIDEO)
    width: Optional[int] = None
    height: Optional[int] = None
    duration_ms: Optional[int] = None
    codec_video: Optional[str] = None
    codec_audio: Optional[str] = None
    framerate: Optional[str] = None
    resolution: Optional[str] = None
    # v3.3.0: Métadonnées codec avancées
    codec_profile: Optional[str] = None
    pix_fmt: Optional[str] = None
    bit_depth: Optional[int] = None

    # Métadonnées couleur
    color_profile: Optional[str] = None
    color_primaries: Optional[str] = None
    color_transfer: Optional[str] = None
    color_space: Optional[str] = None

    # Métadonnées audio
    audio_channels: Optional[int] = None
    audio_sample_rate: Optional[int] = None

    # Métadonnées format
    container_format: Optional[str] = None
    avg_bitrate: Optional[int] = None
    creation_time: Optional[str] = None
    timecode_start: Optional[str] = None
    # v12.9.0: Métadonnées temporelles pour B4 Edit
    timecode_end: Optional[str] = None
    datetime_recorded: Optional[str] = None
    # v4.2.0: Source du timecode (traçabilité)
    timecode_source: Optional[str] = None  # 'metadata', 'ltc_audio', 'bwf', 'xml_sidecar'
    # v4.2.1: Stockage des deux sources de timecode
    timecode_metadata: Optional[str] = None  # TC depuis métadonnées (rtmd/format_tags)
    timecode_ltc: Optional[str] = None  # TC depuis audio LTC
    # v4.2.2: Canal contenant le signal LTC (pour séparation audio B4)
    ltc_channel: Optional[int] = None  # 0=left, 1=right, None=pas de LTC

    # v3.3.0: Dates fichier système
    file_created_at: Optional[str] = None
    file_modified_at: Optional[str] = None

    # v4.0: Worker Strategy - Pipeline et codec source
    pipeline_type: Optional[str] = None           # 'GPU' ou 'HYBRID'
    codec_source: Optional[str] = None            # 'hevc', 'h264_8bit', 'h264_10bit', 'prores', etc.

    # Informations classification
    is_in_proxy_folder: bool = False
    confidence: str = "high"
    reason: str = ""


@dataclass
class ScanResult:
    """Résultat complet du scan d'un dossier."""
    source_path: str
    task_id: str

    # Fichiers par catégorie
    video_masters: List[FileResult]
    camera_proxies: List[FileResult]
    video_unknown: List[FileResult]
    audio_files: List[FileResult]
    photo_files: List[FileResult]
    symbiotes: List[FileResult]
    system_files: List[FileResult]
    unknown_files: List[FileResult]  # Fichiers non classifiés

    # Statistiques
    total_scanned: int = 0
    total_size_bytes: int = 0
    scan_errors: List[str] = None

    def __post_init__(self):
        if self.scan_errors is None:
            self.scan_errors = []


# =============================================================================
# Configuration YAML
# =============================================================================

_config_cache: Optional[Dict] = None


def load_config(force_reload: bool = False) -> Dict:
    """Charge la configuration depuis file_categories.yaml."""
    global _config_cache

    if _config_cache is not None and not force_reload:
        return _config_cache

    # Utilise CONFIG_PATH (env CONFIG_DIR ou /app/config/)
    # Si le fichier n'existe pas, FileNotFoundError est catchée et _get_default_config() est retournée
    config_path = CONFIG_PATH

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # Normaliser extensions en minuscules
        if 'extensions' in config:
            for category, extensions in config['extensions'].items():
                config['extensions'][category] = [ext.lower() for ext in extensions]

        _config_cache = config
        logger.info(f"Configuration chargée depuis {config_path}")
        return config

    except FileNotFoundError:
        logger.warning(f"Config non trouvée: {config_path}, utilisation config par défaut")
        return _get_default_config()
    except Exception as e:
        logger.error(f"Erreur chargement config: {e}")
        return _get_default_config()


def _get_default_config() -> Dict:
    """Configuration par défaut."""
    return {
        'extensions': {
            'video': ['.mp4', '.mov', '.mxf', '.avi', '.mkv', '.r3d', '.braw'],
            'audio': ['.wav', '.mp3', '.aac', '.aiff', '.flac'],
            'photo': ['.jpg', '.jpeg', '.png', '.tiff', '.raw', '.arw', '.dng'],
            'symbiote': ['.xml', '.srt', '.ale', '.bim', '.sidecar'],
            'proxy_known': ['.lrv', '.thm', '.lrf', '.sub', '.rtn'],
            'system': ['.ds_store', 'thumbs.db', '.tmp'],
        },
        'system_prefixes': ['.', '._', '~'],
        'system_directories': ['.Spotlight-V100', '.Trashes', '.fseventsd'],
        'proxy_directories': ['SUB', 'Sub'],
        'video_classification': {
            'min_height_master': 1080,
            # v12.8.0: Timeout augmenté de 30s à 120s (2 min) pour éviter les faux négatifs
            # sur gros fichiers (25+ GB) quand le NAS est sous charge
            'ffprobe_timeout': 120,
        }
    }


# =============================================================================
# Classification par extension
# =============================================================================

def get_pre_category(file_path: str, config: Dict) -> PreCategory:
    """Pré-classifie un fichier basé sur son extension."""
    path = Path(file_path)
    filename = path.name
    ext = path.suffix.lower()

    # Préfixes système
    for prefix in config.get('system_prefixes', []):
        if filename.startswith(prefix):
            return PreCategory.SYSTEM

    extensions = config.get('extensions', {})

    # Ordre important: proxy_known avant video
    if ext in extensions.get('proxy_known', []):
        return PreCategory.PROXY_KNOWN
    if ext in extensions.get('system', []):
        return PreCategory.SYSTEM
    if ext in extensions.get('video', []):
        return PreCategory.VIDEO
    if ext in extensions.get('audio', []):
        return PreCategory.AUDIO
    if ext in extensions.get('photo', []):
        return PreCategory.PHOTO
    if ext in extensions.get('symbiote', []):
        return PreCategory.SYMBIOTE

    return PreCategory.UNKNOWN


def is_in_proxy_folder(file_path: str, config: Dict) -> bool:
    """Vérifie si le fichier est dans un dossier proxy."""
    proxy_dirs = config.get('proxy_directories', [])
    for part in Path(file_path).parts:
        if part in proxy_dirs:
            return True
    return False


def is_in_system_folder(file_path: str, config: Dict) -> bool:
    """Vérifie si le fichier est dans un dossier système."""
    system_dirs = config.get('system_directories', [])
    for part in Path(file_path).parts:
        if part in system_dirs:
            return True
    return False


# =============================================================================
# FFprobe - Extraction complète (classification + métadonnées)
# =============================================================================

def _derive_color_profile(color_primaries: str, color_transfer: str, color_space: str) -> Optional[str]:
    """Dérive un profil couleur simplifié."""
    cp = (color_primaries or "").lower()
    ct = (color_transfer or "").lower()
    cs = (color_space or "").lower()

    if "slog" in ct or "slog3" in ct:
        return "S-Log3"
    if "arib-std-b67" in ct or "hlg" in ct:
        return "HLG"
    if "smpte2084" in ct or "pq" in ct:
        return "PQ/HDR10"
    if "clog" in ct:
        return "C-Log"
    if "log3g10" in ct:
        return "REDLogFilm"
    if "logc" in ct:
        return "ARRI LogC"
    if "bt2020" in cp or "bt2020" in cs:
        return "Rec2020"
    if "bt709" in cp or "bt709" in cs:
        return "Rec709"
    if "srgb" in ct:
        return "sRGB"

    return None


def _calculate_timecode_end(timecode_start: str, duration_ms: int, framerate: Optional[str]) -> Optional[str]:
    """
    v12.9.0: Calcule le timecode de fin à partir du start + durée.

    Args:
        timecode_start: Timecode au format "HH:MM:SS:FF" ou "HH:MM:SS;FF" (drop-frame)
        duration_ms: Durée en millisecondes
        framerate: Framerate (ex: "23.976", "25", "29.97")

    Returns:
        Timecode de fin au même format, ou None si calcul impossible
    """
    if not timecode_start or not duration_ms:
        return None

    try:
        # Parser le timecode start (supporte : et ; pour drop-frame)
        separator = ";" if ";" in timecode_start else ":"
        parts = timecode_start.replace(";", ":").split(":")
        if len(parts) != 4:
            return None

        hours, minutes, seconds, frames = map(int, parts)

        # Déterminer le framerate
        fps = 25.0  # Défaut
        if framerate:
            try:
                fps = float(framerate)
            except ValueError:
                pass

        # Convertir start en frames totales
        total_frames_start = (hours * 3600 + minutes * 60 + seconds) * fps + frames

        # Ajouter la durée en frames
        duration_frames = (duration_ms / 1000.0) * fps
        total_frames_end = int(total_frames_start + duration_frames)

        # Reconvertir en timecode
        fps_int = int(round(fps))
        frames_end = total_frames_end % fps_int
        total_seconds = total_frames_end // fps_int
        seconds_end = total_seconds % 60
        total_minutes = total_seconds // 60
        minutes_end = total_minutes % 60
        hours_end = total_minutes // 60

        return f"{hours_end:02d}:{minutes_end:02d}:{seconds_end:02d}{separator}{frames_end:02d}"

    except (ValueError, ZeroDivisionError):
        return None


def _run_ffprobe_with_retry(
    file_path: str,
    timeout: int = 30,
    max_attempts: int = 2
) -> Optional[Dict[str, Any]]:
    """
    Exécute FFprobe avec retry et timeout doublé en cas d'échec (v2.0.1).

    Pour les gros fichiers (25+ GB) sur NAS sous charge, le premier appel
    peut timeout. On retry avec un timeout doublé.

    Args:
        file_path: Chemin du fichier à analyser
        timeout: Timeout initial en secondes
        max_attempts: Nombre max de tentatives (défaut: 2)

    Returns:
        Dict JSON FFprobe ou None si échec après tous les essais
    """
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        file_path
    ]

    current_timeout = timeout
    last_error = None

    for attempt in range(1, max_attempts + 1):
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=current_timeout
            )

            if result.returncode == 0:
                return json.loads(result.stdout)

            # FFprobe a retourné une erreur (fichier corrompu, etc.)
            logger.warning(
                f"FFprobe échec (code {result.returncode}, attempt {attempt}): {file_path}"
            )
            last_error = f"returncode {result.returncode}"

        except subprocess.TimeoutExpired:
            logger.warning(
                f"FFprobe timeout ({current_timeout}s, attempt {attempt}/{max_attempts}): {file_path}"
            )
            last_error = f"timeout {current_timeout}s"
            # Double le timeout pour le retry
            current_timeout *= 2

        except json.JSONDecodeError as e:
            logger.warning(f"FFprobe JSON invalide (attempt {attempt}): {file_path}: {e}")
            last_error = f"JSON decode error"

        except Exception as e:
            logger.error(f"FFprobe erreur inattendue (attempt {attempt}): {file_path}: {e}")
            last_error = str(e)

    # Tous les essais ont échoué
    logger.error(f"FFprobe échec définitif après {max_attempts} essais ({last_error}): {file_path}")
    return None


def extract_video_metadata(file_path: str, timeout: int = 30) -> Optional[Dict[str, Any]]:
    """
    Extrait TOUTES les métadonnées d'un fichier vidéo avec FFprobe.

    Une seule commande FFprobe pour:
    - Classification (résolution pour déterminer MASTER/PROXY)
    - Métadonnées complètes (codec, framerate, couleur, audio, etc.)
    """
    if not os.path.exists(file_path):
        logger.warning(f"Fichier non trouvé: {file_path}")
        return None

    # v2.0.1: Utilise _run_ffprobe_with_retry pour gestion robuste des timeouts
    data = _run_ffprobe_with_retry(file_path, timeout)
    if data is None:
        return None

    try:
        metadata = {}

        # Format général
        fmt = data.get("format", {})
        duration_sec = float(fmt.get("duration", 0))
        metadata["duration_ms"] = int(duration_sec * 1000) if duration_sec else None
        metadata["container_format"] = fmt.get("format_name")

        bitrate = fmt.get("bit_rate")
        if bitrate:
            try:
                metadata["avg_bitrate"] = int(bitrate)
            except ValueError:
                pass

        fmt_tags = fmt.get("tags", {})
        creation_time = fmt_tags.get("creation_time")
        metadata["creation_time"] = creation_time
        # v12.9.0: datetime_recorded pour B4 (fallback si pas de timecode)
        metadata["datetime_recorded"] = creation_time

        # v12.9.0: Chercher timecode dans format tags d'abord (présent sur certaines caméras)
        timecode_from_format = fmt_tags.get("timecode")

        # Streams
        for stream in data.get("streams", []):
            codec_type = stream.get("codec_type")

            # Stream VIDÉO
            if codec_type == "video" and "codec_video" not in metadata:
                metadata["codec_video"] = stream.get("codec_name")

                # v3.3.0: Métadonnées codec avancées
                metadata["codec_profile"] = stream.get("profile")
                metadata["pix_fmt"] = stream.get("pix_fmt")
                # bit_depth: bits_per_raw_sample ou déduit de pix_fmt
                bits_raw = stream.get("bits_per_raw_sample")
                if bits_raw:
                    try:
                        metadata["bit_depth"] = int(bits_raw)
                    except ValueError:
                        pass
                elif stream.get("pix_fmt"):
                    # Déduire bit_depth depuis pix_fmt si possible
                    pix = stream.get("pix_fmt", "").lower()
                    if "10le" in pix or "10be" in pix or "p010" in pix:
                        metadata["bit_depth"] = 10
                    elif "12le" in pix or "12be" in pix:
                        metadata["bit_depth"] = 12
                    elif "yuv420p" in pix or "yuv422p" in pix or "yuv444p" in pix:
                        metadata["bit_depth"] = 8

                width = stream.get("width")
                height = stream.get("height")
                if width and height:
                    metadata["width"] = int(width)
                    metadata["height"] = int(height)
                    metadata["resolution"] = f"{width}x{height}"

                # Framerate (v4.2.3: avg_frame_rate pour VFR plus précis)
                r_frame_rate = stream.get("avg_frame_rate", "0/1")
                if "/" in r_frame_rate:
                    num, den = r_frame_rate.split("/")
                    try:
                        if int(den) > 0:
                            fps = round(int(num) / int(den), 3)
                            metadata["framerate"] = str(fps)
                    except ValueError:
                        pass

                # Couleur
                metadata["color_primaries"] = stream.get("color_primaries")
                metadata["color_transfer"] = stream.get("color_transfer")
                metadata["color_space"] = stream.get("color_space")
                metadata["color_profile"] = _derive_color_profile(
                    metadata.get("color_primaries"),
                    metadata.get("color_transfer"),
                    metadata.get("color_space")
                )

                # Timecode depuis stream vidéo tags
                stream_tags = stream.get("tags", {})
                if not metadata.get("timecode_start"):
                    metadata["timecode_start"] = stream_tags.get("timecode")

            # Stream AUDIO
            elif codec_type == "audio" and "codec_audio" not in metadata:
                metadata["codec_audio"] = stream.get("codec_name")
                metadata["audio_channels"] = stream.get("channels")

                sample_rate = stream.get("sample_rate")
                if sample_rate:
                    try:
                        metadata["audio_sample_rate"] = int(sample_rate)
                    except ValueError:
                        pass

            # v12.9.0: Stream DATA (Sony FX3, certaines caméras stockent le TC ici)
            elif codec_type == "data":
                stream_tags = stream.get("tags", {})
                tc_from_data = stream_tags.get("timecode")
                if tc_from_data and not metadata.get("timecode_start"):
                    metadata["timecode_start"] = tc_from_data

        # v12.9.0: Fallback timecode depuis format tags si pas trouvé dans streams
        if not metadata.get("timecode_start") and timecode_from_format:
            metadata["timecode_start"] = timecode_from_format

        # v12.9.0: Calculer timecode_end si on a un timecode_start
        if metadata.get("timecode_start") and metadata.get("duration_ms"):
            metadata["timecode_end"] = _calculate_timecode_end(
                metadata["timecode_start"],
                metadata["duration_ms"],
                metadata.get("framerate")
            )

        return metadata

    except Exception as e:
        # v2.0.1: TimeoutExpired et JSONDecodeError sont gérés par _run_ffprobe_with_retry
        logger.error(f"Erreur extraction métadonnées vidéo: {file_path}: {e}")
        return None


def extract_ltc_from_audio(file_path: str, config: Dict) -> Tuple[Optional[str], Optional[int]]:
    """
    v4.2.0: Extrait le timecode LTC depuis les pistes audio d'un fichier vidéo.
    v4.2.2: Retourne aussi le canal contenant le LTC.

    Args:
        file_path: Chemin du fichier vidéo
        config: Configuration YAML avec section ltc_extraction

    Returns:
        Tuple (timecode, ltc_channel):
        - timecode: "HH:MM:SS:FF" ou None si pas de LTC détecté
        - ltc_channel: 0=left, 1=right, None si pas de LTC
    """
    if not LTC_AVAILABLE or extract_ltc_timecode is None:
        return (None, None)

    ltc_config = config.get('ltc_extraction', {})

    # Vérifier si LTC est activé
    if not ltc_config.get('enabled', True):
        return (None, None)

    # Vérifier si l'extension est dans la liste cible (si définie)
    target_extensions = ltc_config.get('target_extensions', [])
    if target_extensions:
        ext = Path(file_path).suffix.lower()
        if ext not in target_extensions:
            return (None, None)

    try:
        timecode, ltc_channel = extract_ltc_timecode(
            file_path,
            duration_seconds=ltc_config.get('duration_seconds', 3.0),
            channels_to_check=ltc_config.get('channels_to_check', ['left', 'right']),
            sample_rate=ltc_config.get('sample_rate', 48000),
            min_confidence_frames=ltc_config.get('min_confidence_frames', 2)
        )

        if timecode:
            channel_name = {0: 'left', 1: 'right'}.get(ltc_channel, str(ltc_channel))
            logger.debug(f"[LTC] Timecode extrait: {timecode} sur canal {channel_name} depuis {Path(file_path).name}")

        return (timecode, ltc_channel)

    except Exception as e:
        logger.warning(f"[LTC] Erreur extraction {file_path}: {e}")
        return (None, None)


def extract_video_metadata_with_ltc(
    file_path: str,
    config: Dict,
    timeout: int = 30
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    v4.2.0: Extrait les métadonnées vidéo avec tentative d'extraction LTC.
    v4.2.1: Stockage des deux sources de timecode (metadata ET LTC).

    Combine FFprobe (métadonnées standard) avec extraction LTC audio.
    Le LTC peut remplacer le timecode metadata selon la config priority_over_metadata.

    Args:
        file_path: Chemin du fichier vidéo
        config: Configuration YAML complète
        timeout: Timeout FFprobe

    Returns:
        Tuple[metadata_dict, timecode_source]
        - metadata_dict: Dict avec toutes les métadonnées (incluant timecode_metadata et timecode_ltc)
        - timecode_source: 'metadata', 'ltc_audio', ou None
    """
    # 1. Extraction FFprobe standard
    metadata = extract_video_metadata(file_path, timeout)

    if metadata is None:
        return None, None

    # 2. v4.2.1: Sauvegarder le timecode metadata original
    timecode_metadata = metadata.get('timecode_start')
    metadata['timecode_metadata'] = timecode_metadata

    # 3. Déterminer la source initiale du timecode
    timecode_source = None
    if timecode_metadata:
        timecode_source = 'metadata'

    # 4. Tenter extraction LTC audio
    ltc_config = config.get('ltc_extraction', {})
    ltc_enabled = ltc_config.get('enabled', True)
    priority_over_metadata = ltc_config.get('priority_over_metadata', True)

    # v4.2.1: Toujours essayer LTC si activé (pour stocker les deux)
    # v4.2.2: Récupérer aussi le canal contenant le LTC
    ltc_timecode = None
    ltc_channel = None
    if ltc_enabled and LTC_AVAILABLE:
        ltc_timecode, ltc_channel = extract_ltc_from_audio(file_path, config)

    # Stocker le timecode LTC et le canal (même si None)
    metadata['timecode_ltc'] = ltc_timecode
    metadata['ltc_channel'] = ltc_channel

    # 5. Choisir quel timecode utiliser pour timecode_start
    if ltc_timecode:
        # LTC trouvé - décider si on l'utilise
        use_ltc = (
            # Pas de timecode metadata → utiliser LTC
            not timecode_metadata or
            # LTC prioritaire → remplacer metadata
            priority_over_metadata
        )

        if use_ltc:
            metadata['timecode_start'] = ltc_timecode
            timecode_source = 'ltc_audio'

            # Recalculer timecode_end avec le nouveau timecode_start
            if metadata.get('duration_ms'):
                metadata['timecode_end'] = _calculate_timecode_end(
                    ltc_timecode,
                    metadata['duration_ms'],
                    metadata.get('framerate')
                )

            logger.info(
                f"[LTC] Timecode LTC utilisé: {ltc_timecode} "
                f"(metadata: {timecode_metadata or 'N/A'}, priorité LTC: {priority_over_metadata})"
            )
    elif timecode_metadata:
        logger.debug(f"[TC] Timecode metadata utilisé: {timecode_metadata}")

    return metadata, timecode_source


def extract_audio_metadata(file_path: str, timeout: int = 30) -> Optional[Dict[str, Any]]:
    """
    Extrait les métadonnées d'un fichier audio avec FFprobe.

    v3.4.0: Nouvelle fonction pour extraire les métadonnées audio.
    Supporte les fichiers BWF (Broadcast Wave Format) avec timecode.

    Args:
        file_path: Chemin du fichier audio
        timeout: Timeout FFprobe en secondes

    Returns:
        Dict avec les métadonnées ou None si échec
    """
    if not os.path.exists(file_path):
        logger.warning(f"Fichier audio non trouvé: {file_path}")
        return None

    # v2.0.1: Utilise _run_ffprobe_with_retry pour gestion robuste des timeouts
    data = _run_ffprobe_with_retry(file_path, timeout)
    if data is None:
        return None

    try:
        metadata = {}

        # Format général
        fmt = data.get("format", {})
        duration_sec = float(fmt.get("duration", 0))
        metadata["duration_ms"] = int(duration_sec * 1000) if duration_sec else None
        metadata["container_format"] = fmt.get("format_name")

        bitrate = fmt.get("bit_rate")
        if bitrate:
            try:
                metadata["avg_bitrate"] = int(bitrate)
            except ValueError:
                pass

        # Tags du format (BWF, iXML, etc.)
        fmt_tags = fmt.get("tags", {})

        # Timecode - BWF/iXML stockent souvent le timecode dans les tags
        # Clés possibles: time_reference (samples), timecode, tc
        timecode = fmt_tags.get("timecode") or fmt_tags.get("tc")
        if timecode:
            metadata["timecode_start"] = timecode

        # time_reference = position en samples depuis minuit (BWF)
        time_ref = fmt_tags.get("time_reference")
        if time_ref and not metadata.get("timecode_start"):
            # Convertir time_reference en timecode si on a le sample rate
            # On le fera après avoir récupéré le sample rate
            metadata["_time_reference"] = time_ref

        # Dates
        creation_time = fmt_tags.get("creation_time") or fmt_tags.get("date")
        metadata["creation_time"] = creation_time
        metadata["datetime_recorded"] = creation_time

        # Streams audio
        for stream in data.get("streams", []):
            codec_type = stream.get("codec_type")

            if codec_type == "audio":
                metadata["codec_audio"] = stream.get("codec_name")
                metadata["audio_channels"] = stream.get("channels")

                sample_rate = stream.get("sample_rate")
                if sample_rate:
                    try:
                        metadata["audio_sample_rate"] = int(sample_rate)
                    except ValueError:
                        pass

                # Bit depth audio
                bits = stream.get("bits_per_sample") or stream.get("bits_per_raw_sample")
                if bits:
                    try:
                        metadata["bit_depth"] = int(bits)
                    except ValueError:
                        pass

                # Timecode depuis stream tags (certains formats)
                stream_tags = stream.get("tags", {})
                if not metadata.get("timecode_start"):
                    tc = stream_tags.get("timecode") or stream_tags.get("tc")
                    if tc:
                        metadata["timecode_start"] = tc

                break  # Premier stream audio suffit

        # Convertir time_reference en timecode si présent et pas de timecode direct
        if metadata.get("_time_reference") and not metadata.get("timecode_start"):
            sample_rate = metadata.get("audio_sample_rate", 48000)
            try:
                time_ref_samples = int(metadata["_time_reference"])
                total_seconds = time_ref_samples / sample_rate
                hours = int(total_seconds // 3600)
                minutes = int((total_seconds % 3600) // 60)
                seconds = int(total_seconds % 60)
                # Frames à 25fps par défaut pour audio
                frames = int((total_seconds % 1) * 25)
                metadata["timecode_start"] = f"{hours:02d}:{minutes:02d}:{seconds:02d}:{frames:02d}"
            except (ValueError, ZeroDivisionError):
                pass
            del metadata["_time_reference"]

        # Calculer timecode_end si on a start et duration
        if metadata.get("timecode_start") and metadata.get("duration_ms"):
            metadata["timecode_end"] = _calculate_timecode_end(
                metadata["timecode_start"],
                metadata["duration_ms"],
                "25"  # 25fps par défaut pour audio
            )

        return metadata

    except Exception as e:
        # v2.0.1: TimeoutExpired et JSONDecodeError sont gérés par _run_ffprobe_with_retry
        logger.error(f"Erreur extraction métadonnées audio: {file_path}: {e}")
        return None


def classify_video(
    file_path: Path,
    height: Optional[int],
    in_proxy_folder: bool,
    config: Dict
) -> Tuple[FileCategory, str, str]:
    """
    Classifie une vidéo en MASTER ou CAMERA_PROXY.

    v4.3.0: Logique "Proxy si prouvé" - Évite les faux négatifs.

    Philosophie : Dans le doute, c'est un MASTER. Un fichier n'est classé PROXY
    que s'il présente des indicateurs explicites (extension, nommage, dossier).
    Cela évite de perdre des rushes masters tournés en basse résolution (720p
    téléphone par exemple).

    Ordre de classification :
    1. Résolution > 1080p → MASTER (garanti, les proxies ne dépassent jamais 1080p)
    2. Résolution <= 1080p → Tests proxy en cascade :
       - Extension explicite (.lrv, .lrf)
       - Pattern de nommage (suffixe S03 Sony, préfixe GL GoPro)
       - Dossier proxy (SUB, Sub, PXTMP)
    3. Aucun indicateur proxy → MASTER (défaut conservateur)

    Args:
        file_path: Chemin complet du fichier (Path)
        height: Hauteur en pixels (None si FFprobe échoue)
        in_proxy_folder: True si le fichier est dans un dossier proxy connu
        config: Configuration depuis file_categories.yaml

    Returns:
        Tuple (FileCategory, confidence, reason)
    """
    video_config = config.get('video_classification', {})
    min_height_master = video_config.get('min_height_master', 1080)

    # Extraire nom (sans extension) et extension du fichier
    stem = file_path.stem  # nom sans extension (ex: "C0001S03" de "C0001S03.MP4")
    extension = file_path.suffix.lower()

    # =========================================================================
    # ÉTAPE 1 : Résolution > 1080p = MASTER garanti
    # =========================================================================
    # Les proxies caméra ne dépassent JAMAIS 1080p (standard industrie)
    if height is not None and height > min_height_master:
        return (FileCategory.VIDEO_MASTER, "high",
                f"Résolution {height}p > {min_height_master}p → Master garanti")

    # =========================================================================
    # ÉTAPE 2 : Résolution <= 1080p - Tests proxy en cascade
    # =========================================================================
    # Chaque test positif = CAMERA_PROXY et on sort immédiatement

    # 2.1 Extension explicite proxy (.lrv, .lrf même si renommés)
    proxy_extensions = video_config.get('proxy_extensions_video', ['.lrv', '.lrf'])
    if extension in proxy_extensions:
        return (FileCategory.CAMERA_PROXY, "high",
                f"Extension {extension} → Proxy explicite")

    # 2.2 Pattern de nommage proxy
    naming_patterns = video_config.get('proxy_naming_patterns', {})

    # Sony S03 : suffixe "S03" avant l'extension (ex: C0001S03.MP4)
    if naming_patterns.get('suffix_s03', True) and stem.upper().endswith("S03"):
        return (FileCategory.CAMERA_PROXY, "high",
                f"Suffixe S03 (Sony) détecté → Proxy caméra")

    # GoPro GL : préfixe "GL" (ex: GL010001.MP4) - proxy .lrv renommé
    if naming_patterns.get('prefix_gl', True) and stem.upper().startswith("GL"):
        return (FileCategory.CAMERA_PROXY, "high",
                f"Préfixe GL (GoPro) détecté → Proxy caméra")

    # 2.3 Structure de dossiers (déjà vérifié en amont, mais cohérence)
    if in_proxy_folder:
        return (FileCategory.CAMERA_PROXY, "high",
                "Dans dossier proxy (SUB/Sub/PXTMP) → Proxy caméra")

    # =========================================================================
    # ÉTAPE 3 : Aucun indicateur proxy = MASTER par défaut
    # =========================================================================
    # "Dans le doute, générer le proxy" - Évite les faux négatifs

    if height is None:
        # FFprobe a échoué mais aucun indicateur proxy → on traite comme master
        # L'utilisateur sera informé que les métadonnées sont manquantes
        return (FileCategory.VIDEO_MASTER, "medium",
                "⚠️ FFprobe échoué mais aucun indicateur proxy → Master par défaut")

    # Résolution <= 1080p mais aucun marqueur proxy → c'est un master
    return (FileCategory.VIDEO_MASTER, "high",
            f"Résolution {height}p, aucun indicateur proxy → Master par défaut")


# =============================================================================
# v4.0: Classification Codec → Pipeline Type
# =============================================================================

def determine_pipeline_type(
    codec_video: Optional[str],
    pix_fmt: Optional[str],
    bit_depth: Optional[int]
) -> Tuple[str, str]:
    """
    Détermine le type de pipeline d'encodage optimal pour un fichier vidéo.

    v4.0 Worker Strategy:
    - GPU: Codecs supportés par VAAPI decode (hevc, h264 8-bit, vp9, av1)
    - HYBRID: Codecs nécessitant décodage CPU (h264 10-bit/4:2:2, prores, dnxhd, etc.)

    Args:
        codec_video: Codec vidéo (ex: 'hevc', 'h264', 'prores')
        pix_fmt: Format pixel (ex: 'yuv420p', 'yuv422p10le')
        bit_depth: Profondeur de bits (8, 10, 12)

    Returns:
        Tuple[pipeline_type, codec_source]
        - pipeline_type: 'GPU' ou 'HYBRID'
        - codec_source: Classification du codec source (ex: 'hevc', 'h264_8bit', 'h264_10bit', 'prores')
    """
    if not codec_video:
        return "GPU", "unknown"

    codec = codec_video.lower()
    pix = (pix_fmt or "").lower()

    # Codecs avec décodage GPU VAAPI supporté
    gpu_decode_codecs = ['hevc', 'h265', 'vp9', 'av1']

    # H264: dépend du format pixel et bit depth
    if codec in ['h264', 'avc', 'avc1']:
        # H264 4:2:2 ou 10-bit → HYBRID (VAAPI ne décode pas bien)
        is_422 = '422' in pix
        is_10bit = bit_depth == 10 or '10' in pix

        if is_422 or is_10bit:
            codec_source = "h264_10bit" if is_10bit else "h264_422"
            return "HYBRID", codec_source
        else:
            return "GPU", "h264_8bit"

    # HEVC/H265: généralement supporté par VAAPI
    if codec in gpu_decode_codecs:
        return "GPU", codec

    # ProRes: décodage CPU uniquement
    if 'prores' in codec:
        return "HYBRID", "prores"

    # DNxHD/DNxHR: décodage CPU uniquement
    if 'dnx' in codec:
        return "HYBRID", "dnxhd"

    # RED/BRAW: décodage CPU (codecs RAW)
    if codec in ['r3d', 'redcode', 'braw']:
        return "HYBRID", codec

    # XAVC: généralement H264 4:2:2 10-bit
    if 'xavc' in codec:
        return "HYBRID", "xavc"

    # Codecs exotiques ou inconnus → HYBRID par défaut (plus sûr)
    if codec not in gpu_decode_codecs:
        return "HYBRID", codec

    return "GPU", codec


# =============================================================================
# Extraction dates fichier système
# =============================================================================

def get_file_dates(file_path: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Extrait les dates de création et modification d'un fichier.

    Returns:
        Tuple[file_created_at, file_modified_at] en format ISO 8601
    """
    from datetime import datetime, timezone

    try:
        stat = os.stat(file_path)

        # Modification time (disponible sur tous les systèmes)
        mtime = stat.st_mtime
        file_modified_at = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()

        # Creation time (st_birthtime sur macOS, st_ctime sur Linux)
        # Note: st_ctime = changement d'inode sur Linux, création sur Windows/macOS
        file_created_at = None
        if hasattr(stat, 'st_birthtime'):
            # macOS/BSD - vrai temps de création
            ctime = stat.st_birthtime
            file_created_at = datetime.fromtimestamp(ctime, tz=timezone.utc).isoformat()
        else:
            # Linux - st_ctime est le dernier changement d'inode, pas la création
            # On utilise quand même comme fallback mais c'est moins fiable
            ctime = stat.st_ctime
            file_created_at = datetime.fromtimestamp(ctime, tz=timezone.utc).isoformat()

        return file_created_at, file_modified_at

    except OSError as e:
        logger.warning(f"Impossible de lire les dates fichier: {file_path}: {e}")
        return None, None


# =============================================================================
# Classification complète d'un fichier
# =============================================================================

def classify_file(file_path: str, file_size: int, config: Dict) -> FileResult:
    """
    Classifie un fichier et extrait ses métadonnées en une seule passe.

    Pour les fichiers VIDEO: FFprobe unique pour classification + métadonnées.
    """
    path = Path(file_path)
    filename = path.name
    ext = path.suffix.lower()

    # Vérifier dossier système
    if is_in_system_folder(file_path, config):
        return FileResult(
            file_path=file_path, filename=filename, extension=ext,
            file_size=file_size, category=FileCategory.SYSTEM.value,
            pre_category=PreCategory.SYSTEM.value, reason="Dans dossier système"
        )

    in_proxy_folder = is_in_proxy_folder(file_path, config)
    pre_cat = get_pre_category(file_path, config)

    # SYSTEM
    if pre_cat == PreCategory.SYSTEM:
        return FileResult(
            file_path=file_path, filename=filename, extension=ext,
            file_size=file_size, category=FileCategory.SYSTEM.value,
            pre_category=pre_cat.value, reason="Extension système"
        )

    # PROXY CONNU
    if pre_cat == PreCategory.PROXY_KNOWN:
        return FileResult(
            file_path=file_path, filename=filename, extension=ext,
            file_size=file_size, category=FileCategory.CAMERA_PROXY.value,
            pre_category=pre_cat.value, is_in_proxy_folder=in_proxy_folder,
            confidence="high", reason=f"Extension proxy ({ext})"
        )

    # SYMBIOTE
    if pre_cat == PreCategory.SYMBIOTE:
        return FileResult(
            file_path=file_path, filename=filename, extension=ext,
            file_size=file_size, category=FileCategory.SYMBIOTE.value,
            pre_category=pre_cat.value, reason="Extension métadonnées"
        )

    # AUDIO - v3.4.0: Extraction métadonnées FFprobe + dates système
    if pre_cat == PreCategory.AUDIO:
        # FFprobe pour extraire les métadonnées audio (durée, codec, timecode BWF, etc.)
        timeout = config.get('video_classification', {}).get('ffprobe_timeout', 30)
        metadata = extract_audio_metadata(file_path, timeout)

        # v4.2.0: Déterminer la source du timecode audio (BWF/iXML)
        audio_tc_source = None
        if metadata and metadata.get('timecode_start'):
            # Les fichiers audio avec timecode sont généralement BWF ou iXML
            audio_tc_source = 'bwf'

        # Dates fichier système
        file_created_at, file_modified_at = get_file_dates(file_path)

        return FileResult(
            file_path=file_path, filename=filename, extension=ext,
            file_size=file_size, category=FileCategory.AUDIO.value,
            pre_category=pre_cat.value,
            # Métadonnées audio FFprobe
            duration_ms=metadata.get('duration_ms') if metadata else None,
            codec_audio=metadata.get('codec_audio') if metadata else None,
            audio_channels=metadata.get('audio_channels') if metadata else None,
            audio_sample_rate=metadata.get('audio_sample_rate') if metadata else None,
            bit_depth=metadata.get('bit_depth') if metadata else None,
            # Format
            container_format=metadata.get('container_format') if metadata else None,
            avg_bitrate=metadata.get('avg_bitrate') if metadata else None,
            creation_time=metadata.get('creation_time') if metadata else None,
            # Timecode (BWF/iXML)
            timecode_start=metadata.get('timecode_start') if metadata else None,
            timecode_end=metadata.get('timecode_end') if metadata else None,
            datetime_recorded=metadata.get('datetime_recorded') if metadata else None,
            # v4.2.0: Source du timecode
            timecode_source=audio_tc_source,
            # Dates fichier système
            file_created_at=file_created_at,
            file_modified_at=file_modified_at,
            confidence="high",
            reason="Extension audio + métadonnées FFprobe"
        )

    # PHOTO
    if pre_cat == PreCategory.PHOTO:
        return FileResult(
            file_path=file_path, filename=filename, extension=ext,
            file_size=file_size, category=FileCategory.PHOTO.value,
            pre_category=pre_cat.value, reason="Extension photo"
        )

    # VIDEO
    if pre_cat == PreCategory.VIDEO:
        # Si dans dossier proxy → PROXY sans FFprobe
        if in_proxy_folder:
            return FileResult(
                file_path=file_path, filename=filename, extension=ext,
                file_size=file_size, category=FileCategory.CAMERA_PROXY.value,
                pre_category=pre_cat.value, is_in_proxy_folder=True,
                confidence="high", reason="Dans dossier proxy (SUB/)"
            )

        # v4.2.0: FFprobe + extraction LTC audio (classification + métadonnées)
        timeout = config.get('video_classification', {}).get('ffprobe_timeout', 30)
        metadata, timecode_source = extract_video_metadata_with_ltc(file_path, config, timeout)

        height = metadata.get('height') if metadata else None
        # v4.3.0: Nouvelle logique "Proxy si prouvé" - path (Path) pour détecter nommage S03/GL
        category, confidence, reason = classify_video(path, height, in_proxy_folder, config)

        # v4.0: Déterminer pipeline_type et codec_source pour VIDEO_MASTER
        # Default à "GPU" pour éviter NULL en DB (cohérent avec prep_queues.sql DEFAULT)
        pipeline_type = "GPU"
        codec_source = None
        if category == FileCategory.VIDEO_MASTER and metadata:
            pipeline_type, codec_source = determine_pipeline_type(
                metadata.get('codec_video'),
                metadata.get('pix_fmt'),
                metadata.get('bit_depth')
            )

        # v3.3.0: Extraire dates fichier système
        file_created_at, file_modified_at = get_file_dates(file_path)

        return FileResult(
            file_path=file_path, filename=filename, extension=ext,
            file_size=file_size, category=category.value,
            pre_category=pre_cat.value,
            # Métadonnées FFprobe
            width=metadata.get('width') if metadata else None,
            height=height,
            duration_ms=metadata.get('duration_ms') if metadata else None,
            codec_video=metadata.get('codec_video') if metadata else None,
            codec_audio=metadata.get('codec_audio') if metadata else None,
            framerate=metadata.get('framerate') if metadata else None,
            resolution=metadata.get('resolution') if metadata else None,
            # v3.3.0: Métadonnées codec avancées
            codec_profile=metadata.get('codec_profile') if metadata else None,
            pix_fmt=metadata.get('pix_fmt') if metadata else None,
            bit_depth=metadata.get('bit_depth') if metadata else None,
            # Couleur
            color_profile=metadata.get('color_profile') if metadata else None,
            color_primaries=metadata.get('color_primaries') if metadata else None,
            color_transfer=metadata.get('color_transfer') if metadata else None,
            color_space=metadata.get('color_space') if metadata else None,
            # Audio
            audio_channels=metadata.get('audio_channels') if metadata else None,
            audio_sample_rate=metadata.get('audio_sample_rate') if metadata else None,
            # Format
            container_format=metadata.get('container_format') if metadata else None,
            avg_bitrate=metadata.get('avg_bitrate') if metadata else None,
            creation_time=metadata.get('creation_time') if metadata else None,
            timecode_start=metadata.get('timecode_start') if metadata else None,
            # v12.9.0: Métadonnées temporelles pour B4 Edit
            timecode_end=metadata.get('timecode_end') if metadata else None,
            datetime_recorded=metadata.get('datetime_recorded') if metadata else None,
            # v4.2.0: Source du timecode
            timecode_source=timecode_source,
            # v4.2.1: Stockage des deux sources de timecode
            timecode_metadata=metadata.get('timecode_metadata') if metadata else None,
            timecode_ltc=metadata.get('timecode_ltc') if metadata else None,
            # v4.2.2: Canal contenant le signal LTC
            ltc_channel=metadata.get('ltc_channel') if metadata else None,
            # v3.3.0: Dates fichier système
            file_created_at=file_created_at,
            file_modified_at=file_modified_at,
            # v4.0: Worker Strategy
            pipeline_type=pipeline_type,
            codec_source=codec_source,
            is_in_proxy_folder=False,
            confidence=confidence,
            reason=reason
        )

    # UNKNOWN
    return FileResult(
        file_path=file_path, filename=filename, extension=ext,
        file_size=file_size, category=FileCategory.UNKNOWN.value,
        pre_category=PreCategory.UNKNOWN.value,
        confidence="low", reason=f"Extension inconnue ({ext})"
    )


# =============================================================================
# Scan de dossier
# =============================================================================

def scan_folder(source_path: str, task_id: str, progress_callback=None) -> ScanResult:
    """
    Scanne un dossier, classifie tous les fichiers et extrait les métadonnées.

    Une seule passe FFprobe par fichier vidéo.
    """
    config = load_config()
    root = Path(source_path)

    if not root.exists():
        raise FileNotFoundError(f"Dossier non trouvé: {source_path}")

    result = ScanResult(
        source_path=source_path,
        task_id=task_id,
        video_masters=[], camera_proxies=[], video_unknown=[],
        audio_files=[], photo_files=[], symbiotes=[], system_files=[],
        unknown_files=[]
    )

    # Lister tous les fichiers
    all_files = []
    for file_path in root.rglob("*"):
        if file_path.is_file():
            try:
                file_size = file_path.stat().st_size
                if file_size == 0:  # Ignorer fichiers vides
                    continue
                all_files.append((str(file_path), file_size))
            except OSError:
                continue

    total = len(all_files)
    logger.info(f"Scan {source_path}: {total} fichiers à classifier")

    # Classifier chaque fichier
    for idx, (file_path, file_size) in enumerate(all_files):
        try:
            file_result = classify_file(file_path, file_size, config)

            # Dispatch par catégorie
            cat = file_result.category
            if cat == FileCategory.VIDEO_MASTER.value:
                result.video_masters.append(file_result)
            elif cat == FileCategory.CAMERA_PROXY.value:
                result.camera_proxies.append(file_result)
            elif cat == FileCategory.VIDEO_UNKNOWN.value:
                result.video_unknown.append(file_result)
            elif cat == FileCategory.AUDIO.value:
                result.audio_files.append(file_result)
            elif cat == FileCategory.PHOTO.value:
                result.photo_files.append(file_result)
            elif cat == FileCategory.SYMBIOTE.value:
                result.symbiotes.append(file_result)
            elif cat == FileCategory.SYSTEM.value:
                result.system_files.append(file_result)
            elif cat == FileCategory.UNKNOWN.value:
                result.unknown_files.append(file_result)

            result.total_scanned += 1
            result.total_size_bytes += file_size

            if progress_callback:
                progress_callback(idx + 1, total)

        except Exception as e:
            logger.error(f"Erreur classification {file_path}: {e}")
            result.scan_errors.append(f"{file_path}: {e}")

    logger.info(
        f"Scan terminé: {len(result.video_masters)} masters, "
        f"{len(result.camera_proxies)} proxies, "
        f"{len(result.video_unknown)} video_unknown, "
        f"{len(result.audio_files)} audio, "
        f"{len(result.photo_files)} photos, "
        f"{len(result.symbiotes)} symbiotes, "
        f"{len(result.system_files)} system, "
        f"{len(result.unknown_files)} unknown"
    )

    return result


# =============================================================================
# API Client
# =============================================================================

class PrepAPIClient:
    """Client pour communiquer avec l'API Prep."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})

    def health_check(self) -> bool:
        """Vérifie que l'API est accessible."""
        try:
            resp = self.session.get(f"{self.base_url}/health", timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def get_scan_queue(self, limit: int = 1) -> List[Dict[str, Any]]:
        """
        Récupère les tâches en attente de scan.

        Returns:
            Liste de tâches avec task_id, source_path
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/scan/queue",
                params={"limit": limit},
                timeout=10
            )
            if resp.status_code == 200:
                return resp.json().get("tasks", [])
            return []
        except Exception as e:
            logger.error(f"Erreur récupération queue scan: {e}")
            return []

    def submit_scan_result(self, task_id: str, scan_result: ScanResult) -> bool:
        """
        Envoie les résultats du scan à l'API.

        Args:
            task_id: ID de la tâche
            scan_result: Résultat complet du scan

        Returns:
            True si envoi réussi
        """
        try:
            # Convertir les FileResult en dicts
            payload = {
                "task_id": task_id,
                "source_path": scan_result.source_path,
                "video_masters": [asdict(f) for f in scan_result.video_masters],
                "camera_proxies": [asdict(f) for f in scan_result.camera_proxies],
                "video_unknown": [asdict(f) for f in scan_result.video_unknown],
                "audio_files": [asdict(f) for f in scan_result.audio_files],
                "photo_files": [asdict(f) for f in scan_result.photo_files],
                "symbiotes": [asdict(f) for f in scan_result.symbiotes],
                "system_files": [asdict(f) for f in scan_result.system_files],
                "unknown_files": [asdict(f) for f in scan_result.unknown_files],
                "total_scanned": scan_result.total_scanned,
                "total_size_bytes": scan_result.total_size_bytes,
                "scan_errors": scan_result.scan_errors,
            }

            resp = self.session.post(
                f"{self.base_url}/api/scan/result",
                json=payload,
                timeout=60  # Plus long car potentiellement beaucoup de données
            )
            return resp.status_code == 200
        except Exception as e:
            logger.error(f"Erreur envoi résultat scan {task_id}: {e}")
            return False

    def update_scan_progress(self, task_id: str, current: int, total: int) -> bool:
        """Met à jour la progression du scan."""
        try:
            resp = self.session.post(
                f"{self.base_url}/api/scan/progress",
                json={"task_id": task_id, "current": current, "total": total},
                timeout=5
            )
            return resp.status_code == 200
        except Exception:
            return False

    def send_heartbeat(self, current_task: Optional[str] = None) -> Tuple[bool, bool]:
        """Envoie un heartbeat à l'API (endpoint legacy)."""
        try:
            params = {"worker_type": "meta"}
            if current_task:
                params["current_task"] = current_task
            resp = self.session.post(
                f"{self.base_url}/api/worker-meta/heartbeat",
                params=params,
                timeout=5
            )
            if resp.status_code == 200:
                data = resp.json()
                return True, data.get("stop_requested", False)
            return False, False
        except Exception:
            return False, False

    # =========================================================================
    # Multi-Workers Meta API v1.0
    # =========================================================================

    def worker_heartbeat_v2(self, worker_id: int) -> Dict[str, Any]:
        """
        Envoie un heartbeat au serveur et récupère l'état du worker.

        Returns:
            Dict avec:
            - worker_enabled: bool
            - worker_paused: bool
            - global_pause: bool
            - current_task_id: int ou None
            - status: str
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/scan/workers/{worker_id}/heartbeat",
                timeout=5
            )
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            logger.debug(f"Erreur heartbeat v2: {e}")

        # Fallback: retourner état par défaut (disabled pour éviter travail sans sync)
        return {
            "worker_enabled": False,
            "worker_paused": False,
            "global_pause": False,
            "current_task_id": None,
            "status": "DISABLED",
        }

    def claim_scan_task(self, worker_id: int) -> Optional[Dict[str, Any]]:
        """
        Réclame la prochaine tâche SCANNING disponible pour ce worker.

        L'attribution est atomique (pas de race condition entre workers).

        Returns:
            La tâche assignée ou None si aucune disponible
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/scan/workers/{worker_id}/claim",
                timeout=10
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "claimed":
                    return data.get("task")
                else:
                    # Pas de tâche disponible - log la raison
                    reason = data.get("message", "Aucune tâche disponible")
                    logger.debug(f"Claim-task: {reason}")
        except Exception as e:
            logger.error(f"Erreur claim_scan_task: {e}")
        return None

    def release_scan_task(
        self,
        worker_id: int,
        success: bool = True,
        files_found: int = 0,
        error: Optional[str] = None
    ) -> bool:
        """
        Libère la tâche actuelle (fin normale ou erreur).

        Args:
            worker_id: ID du worker
            success: True si scan réussi, False si erreur
            files_found: Nombre de fichiers trouvés
            error: Message d'erreur si success=False

        Returns:
            True si libération réussie
        """
        try:
            params = {
                "success": success,
                "files_found": files_found,
            }
            if error:
                params["error"] = error

            resp = self.session.post(
                f"{self.base_url}/api/scan/workers/{worker_id}/release",
                params=params,
                timeout=10
            )
            return resp.status_code == 200
        except Exception as e:
            logger.error(f"Erreur release_scan_task: {e}")
        return False


# =============================================================================
# Worker Loop
# =============================================================================

def process_scan_task(api: PrepAPIClient, task: Dict[str, Any]) -> Tuple[bool, int, Optional[str]]:
    """
    Traite une tâche de scan.

    Returns:
        Tuple[success, files_found, error_message]
    """
    task_id = task.get("id") or task.get("task_id")
    source_path = task.get("source_path")

    logger.info(f"=== Début scan: {task_id} ===")
    logger.info(f"Source: {source_path}")

    def progress_callback(current: int, total: int):
        if current % 10 == 0:  # Mise à jour tous les 10 fichiers
            api.update_scan_progress(str(task_id), current, total)
            logger.debug(f"Progression: {current}/{total}")

    try:
        scan_result = scan_folder(source_path, str(task_id), progress_callback)

        # Envoyer les résultats
        success = api.submit_scan_result(str(task_id), scan_result)

        files_found = scan_result.total_scanned

        if success:
            logger.info(
                f"=== Scan terminé: {task_id} ===\n"
                f"  Masters: {len(scan_result.video_masters)}\n"
                f"  Proxies: {len(scan_result.camera_proxies)}\n"
                f"  Video Unknown: {len(scan_result.video_unknown)}\n"
                f"  Audio: {len(scan_result.audio_files)}\n"
                f"  Photos: {len(scan_result.photo_files)}\n"
                f"  Symbiotes: {len(scan_result.symbiotes)}\n"
                f"  System: {len(scan_result.system_files)}\n"
                f"  Unknown: {len(scan_result.unknown_files)}"
            )
            return True, files_found, None
        else:
            error = f"Échec envoi résultats pour {task_id}"
            logger.error(error)
            return False, files_found, error

    except FileNotFoundError as e:
        error = f"Dossier non trouvé: {source_path}"
        logger.error(error)
        return False, 0, error

    except Exception as e:
        error = f"Erreur scan: {str(e)}"
        logger.error(f"Erreur scan {task_id}: {e}")
        return False, 0, error


def worker_loop():
    """
    Boucle principale du worker - Architecture Multi-Workers Meta v1.0.

    Chaque worker:
    1. Envoie un heartbeat pour signaler sa présence
    2. Vérifie s'il est enabled et pas en pause
    3. Réclame atomiquement une tâche SCANNING disponible
    4. Scanne le dossier et extrait les métadonnées
    5. Libère la tâche (SUCCESS ou ERROR)
    6. Recommence avec la tâche suivante
    """
    logger.info("=" * 60)
    logger.info("O-GMIT Prep Worker Meta v3.0 - Multi-Workers Architecture")
    logger.info(f"WORKER_META_ID: {WORKER_META_ID}")
    logger.info(f"API URL: {API_URL}")
    logger.info(f"Poll interval: {POLL_INTERVAL}s")
    logger.info(f"FFprobe timeout: {FFPROBE_TIMEOUT}s")
    logger.info("=" * 60)

    api = PrepAPIClient(API_URL)

    # Attendre l'API
    retry_count = 0
    while not api.health_check():
        retry_count += 1
        logger.warning(f"[W{WORKER_META_ID}] API non disponible, tentative {retry_count}...")
        time.sleep(5)
        if retry_count > 60:
            logger.error(f"[W{WORKER_META_ID}] API non disponible après 5 minutes, arrêt")
            sys.exit(1)

    logger.info(f"[W{WORKER_META_ID}] API connectée")

    # Charger config au démarrage
    load_config()

    # État local
    last_state_log = 0  # Pour limiter les logs de standby

    # Boucle principale
    while True:
        try:
            # 1. Heartbeat - signaler présence et récupérer état
            state = api.worker_heartbeat_v2(WORKER_META_ID)

            # 2. Vérifier si le worker est activé
            if not state.get("worker_enabled", False):
                # Worker désactivé - attendre silencieusement
                now = time.time()
                if now - last_state_log > 60:  # Log toutes les 60s max
                    logger.info(f"[W{WORKER_META_ID}] Désactivé - en attente d'activation")
                    last_state_log = now
                time.sleep(POLL_INTERVAL)
                continue

            # 3. Vérifier pause (individuelle ou globale)
            if state.get("worker_paused") or state.get("global_pause"):
                now = time.time()
                if now - last_state_log > 30:
                    pause_type = "globale" if state.get("global_pause") else "individuelle"
                    logger.info(f"[W{WORKER_META_ID}] Pause {pause_type} active - en attente")
                    last_state_log = now
                time.sleep(POLL_INTERVAL)
                continue

            # 4. Réclamer une tâche
            task = api.claim_scan_task(WORKER_META_ID)

            if not task:
                # Pas de tâche disponible - standby
                now = time.time()
                if now - last_state_log > 60:
                    logger.debug(f"[W{WORKER_META_ID}] Standby - aucune tâche SCANNING disponible")
                    last_state_log = now
                time.sleep(POLL_INTERVAL)
                continue

            # Reset du compteur de log (on a du travail)
            last_state_log = 0

            # 5. Traiter la tâche
            task_id = task.get("id")
            source_path = task.get("source_path")

            logger.info(f"[W{WORKER_META_ID}] === TÂCHE RÉCLAMÉE: {task_id} ===")
            logger.info(f"[W{WORKER_META_ID}] Source: {source_path}")

            # Scanner le dossier
            success, files_found, error = process_scan_task(api, task)

            # 6. Libérer la tâche avec le bon statut
            api.release_scan_task(
                WORKER_META_ID,
                success=success,
                files_found=files_found,
                error=error
            )

            if success:
                logger.info(f"[W{WORKER_META_ID}] === TÂCHE TERMINÉE: {task_id} ({files_found} fichiers) ===")
            else:
                logger.error(f"[W{WORKER_META_ID}] === TÂCHE EN ERREUR: {task_id} - {error} ===")

            # Petit délai avant de réclamer la prochaine tâche
            time.sleep(1)

        except KeyboardInterrupt:
            logger.info(f"[W{WORKER_META_ID}] Arrêt demandé (Ctrl+C)")
            break
        except Exception as e:
            logger.error(f"[W{WORKER_META_ID}] Erreur worker: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(10)


# =============================================================================
# Legacy Worker Loop (conservé pour rétrocompatibilité si besoin)
# =============================================================================

def worker_loop_legacy():
    """Ancienne boucle principale du worker (sans multi-workers)."""
    logger.info("=" * 60)
    logger.info("O-GMIT Prep Worker Meta v2.0 (LEGACY)")
    logger.info(f"API URL: {API_URL}")
    logger.info(f"Poll interval: {POLL_INTERVAL}s")
    logger.info("=" * 60)

    api = PrepAPIClient(API_URL)

    retry_count = 0
    while not api.health_check():
        retry_count += 1
        logger.warning(f"API non disponible, tentative {retry_count}...")
        time.sleep(5)
        if retry_count > 60:
            logger.error("API non disponible après 5 minutes, arrêt")
            sys.exit(1)

    logger.info("API connectée")
    load_config()

    current_task = None
    while True:
        try:
            hb_success, stop_requested = api.send_heartbeat(current_task)

            if stop_requested:
                logger.warning("Arrêt demandé par l'API")
                break

            queue = api.get_scan_queue(limit=1)

            if queue:
                task = queue[0]
                current_task = task.get("task_id")
                process_scan_task(api, task)
                current_task = None
            else:
                logger.debug("Aucune tâche de scan en attente")
                current_task = None

            time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Arrêt demandé (Ctrl+C)")
            break
        except Exception as e:
            logger.error(f"Erreur worker: {e}")
            time.sleep(10)


if __name__ == "__main__":
    # Utiliser la nouvelle architecture multi-workers par défaut
    # Pour revenir à l'ancien comportement: worker_loop_legacy()
    worker_loop()
