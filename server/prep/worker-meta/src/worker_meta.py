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

# =============================================================================
# Configuration
# =============================================================================

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
API_URL = os.environ.get("PREP_API_URL", "http://ogmit-prep-api:9002")
POLL_INTERVAL = int(os.environ.get("POLL_INTERVAL", "5"))
MAX_CONCURRENT = int(os.environ.get("MAX_CONCURRENT", "4"))
FFPROBE_TIMEOUT = int(os.environ.get("FFPROBE_TIMEOUT", "30"))

# =============================================================================
# Architecture Multi-Workers Meta v1.0 (2025-12-28)
# =============================================================================
# WORKER_META_ID : Identifiant unique du worker-meta (1 ou 2)
# Chaque worker Docker a son propre WORKER_META_ID défini dans docker-compose.yml
# Le worker n'est actif que si enabled=True dans workers_meta_state
# Si un worker tombe, l'autre peut continuer le traitement
WORKER_META_ID = int(os.environ.get("WORKER_META_ID", "1"))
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
    VIDEO_PROXY = "video_proxy"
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
    video_proxies: List[FileResult]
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
            'max_height_proxy': 720,
            'min_size_master_bytes': 10485760,
            'ffprobe_timeout': 30,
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

    try:
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            file_path
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

        if result.returncode != 0:
            logger.warning(f"FFprobe échec (code {result.returncode}): {file_path}")
            return None

        data = json.loads(result.stdout)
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
        metadata["creation_time"] = fmt_tags.get("creation_time")

        # Streams
        for stream in data.get("streams", []):
            codec_type = stream.get("codec_type")

            # Stream VIDÉO
            if codec_type == "video" and "codec_video" not in metadata:
                metadata["codec_video"] = stream.get("codec_name")

                width = stream.get("width")
                height = stream.get("height")
                if width and height:
                    metadata["width"] = int(width)
                    metadata["height"] = int(height)
                    metadata["resolution"] = f"{width}x{height}"

                # Framerate
                r_frame_rate = stream.get("r_frame_rate", "0/1")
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

                # Timecode
                stream_tags = stream.get("tags", {})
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

        return metadata

    except subprocess.TimeoutExpired:
        logger.warning(f"FFprobe timeout ({timeout}s): {file_path}")
        return None
    except json.JSONDecodeError:
        logger.warning(f"FFprobe JSON invalide: {file_path}")
        return None
    except Exception as e:
        logger.error(f"FFprobe erreur: {file_path}: {e}")
        return None


def classify_video_by_resolution(
    height: Optional[int],
    file_size: int,
    config: Dict
) -> Tuple[FileCategory, str, str]:
    """Classifie une vidéo en MASTER/PROXY/UNKNOWN basé sur sa résolution."""
    video_config = config.get('video_classification', {})
    min_height_master = video_config.get('min_height_master', 1080)
    max_height_proxy = video_config.get('max_height_proxy', 720)
    min_size_master = video_config.get('min_size_master_bytes', 10485760)

    if height is None:
        if file_size >= min_size_master:
            return (FileCategory.VIDEO_UNKNOWN, "low",
                    f"FFprobe échoué, taille ({file_size/1e6:.1f} Mo) suggère master")
        return (FileCategory.VIDEO_UNKNOWN, "low",
                f"FFprobe échoué, taille insuffisante")

    if height >= min_height_master:
        return (FileCategory.VIDEO_MASTER, "high",
                f"Résolution {height}p >= {min_height_master}p")

    if height <= max_height_proxy:
        return (FileCategory.VIDEO_PROXY, "high",
                f"Résolution {height}p <= {max_height_proxy}p")

    return (FileCategory.VIDEO_UNKNOWN, "medium",
            f"Résolution {height}p entre {max_height_proxy}p et {min_height_master}p")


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
            file_size=file_size, category=FileCategory.VIDEO_PROXY.value,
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

    # AUDIO
    if pre_cat == PreCategory.AUDIO:
        return FileResult(
            file_path=file_path, filename=filename, extension=ext,
            file_size=file_size, category=FileCategory.AUDIO.value,
            pre_category=pre_cat.value, reason="Extension audio"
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
                file_size=file_size, category=FileCategory.VIDEO_PROXY.value,
                pre_category=pre_cat.value, is_in_proxy_folder=True,
                confidence="high", reason="Dans dossier proxy (SUB/)"
            )

        # FFprobe UNIQUE: classification + métadonnées
        timeout = config.get('video_classification', {}).get('ffprobe_timeout', 30)
        metadata = extract_video_metadata(file_path, timeout)

        height = metadata.get('height') if metadata else None
        category, confidence, reason = classify_video_by_resolution(height, file_size, config)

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
            color_profile=metadata.get('color_profile') if metadata else None,
            color_primaries=metadata.get('color_primaries') if metadata else None,
            color_transfer=metadata.get('color_transfer') if metadata else None,
            color_space=metadata.get('color_space') if metadata else None,
            audio_channels=metadata.get('audio_channels') if metadata else None,
            audio_sample_rate=metadata.get('audio_sample_rate') if metadata else None,
            container_format=metadata.get('container_format') if metadata else None,
            avg_bitrate=metadata.get('avg_bitrate') if metadata else None,
            creation_time=metadata.get('creation_time') if metadata else None,
            timecode_start=metadata.get('timecode_start') if metadata else None,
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
        video_masters=[], video_proxies=[], video_unknown=[],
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
            elif cat == FileCategory.VIDEO_PROXY.value:
                result.video_proxies.append(file_result)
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
        f"{len(result.video_proxies)} proxies, "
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
                "video_proxies": [asdict(f) for f in scan_result.video_proxies],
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
                f"  Proxies: {len(scan_result.video_proxies)}\n"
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
