"""
O-GMIT Prep Worker - Proxy Generator avec Déduplication
=========================================================
Worker dédié à la génération des proxies vidéo avec support:
- Copie de proxy pour les doublons (au lieu de régénération)
- Vérification de l'existence du proxy original avant copie
- File d'attente avec priorité
- Mode pause/resume

Architecture:
- prep-api    : Gère la BDD et expose les endpoints
- prep-worker : Consomme les jobs de proxy (ce fichier)
- prep-dash   : Interface utilisateur

# =============================================================================
# MIGRATION VERS SERVEUR DE PRODUCTION (Orico CF56 Pro)
# =============================================================================
# Ce code est actuellement configuré pour le NAS de DÉVELOPPEMENT (Synology DS1621+)
# qui n'a PAS de GPU Intel avec Quick Sync Video (QSV).
#
# SERVEUR DE PRODUCTION: Orico CF56 Pro
# - CPU: Intel Core i5-1240P (12 Cores: 4P + 8E)
# - iGPU: Intel Iris Xe 96EU Gen12 avec QSV (Quick Sync Video)
# - Capacité QSV: HEVC 10-bit hardware encoding/decoding
#
# LORS DE LA MIGRATION, MODIFIER LA FONCTION generate_proxy() AVEC:
#
# 1. Activer l'accélération matérielle QSV:
#    cmd = [
#        "ffmpeg", "-y", "-hide_banner",
#        "-init_hw_device", "qsv=hw:/dev/dri/renderD128",
#        "-filter_hw_device", "hw",
#        "-hwaccel", "qsv",
#        "-hwaccel_output_format", "qsv",
#        "-i", source_path,
#        ...
#    ]
#
# 2. Utiliser le codec HEVC QSV au lieu de libx264:
#    "-vf", "vpp_qsv=w=1280:h=720:format=p010le",  # Scaling GPU
#    "-c:v", "hevc_qsv",        # Codec HEVC hardware
#    "-profile:v", "main10",    # 10-bit pour S-Log3
#    "-low_power", "1",         # Mode basse consommation
#    "-preset", "veryfast",
#    "-global_quality", "25",   # CQP 25 (visuellement lossless)
#    "-look_ahead", "0",
#    "-g", "24",
#
# 3. Préserver les métadonnées couleur S-Log3:
#    "-color_primaries", "bt2020",
#    "-colorspace", "bt2020nc",
#    "-color_trc", "unspecified",  # Passthrough profil Log
#    "-tag:v", "hvc1",             # Compatibilité Apple/QuickTime
#
# 4. AUDIO CRITIQUE - Copier tous les canaux (compatibilité Premiere Pro):
#    "-map", "0:a", "-c:a", "copy",
#    # NE JAMAIS utiliser "-c:a aac" qui mixe en stéréo !
#    # La correspondance des canaux audio est la CAUSE #1 d'échec
#    # de liaison des proxies dans Premiere Pro.
#
# PERFORMANCE ATTENDUE SUR ORICO CF56 PRO:
# - ~15x temps réel (1h de rush = ~4 min de transcodage)
# - 2-3 jobs parallèles grâce au dual MFX engine
# - CPU libéré pour autres tâches (le GPU fait le travail)
#
# DOCUMENTATION DE RÉFÉRENCE:
# - docs/specs/SPECS_PROXY_PREMIERE_PRO.md
# - docs/architecture/ARCHITECTURE_MATERIELLE_ORICO_DIT_STATION.md
# - docs/architecture/ARCHITECTURE_BRIQUE_2_RUSHES_PREPARATION.md (section 8)
# =============================================================================

v2.0 - 2025-12-08
- Ajout copie proxy pour doublons (déduplication)
- Support API v2 avec deep_hash
- Gestion mode pause/resume
"""

import os
import sys
import time
import logging
import subprocess
import shutil
import signal
import threading
import re
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Tuple, List, Dict, Any
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import yaml

# Import local pour déduplication (v3.3.0)
from deep_hash import compute_deep_hash


# =============================================================================
# Utilitaires fichiers - Permissions ouvertes pour accès SMB
# =============================================================================

def makedirs_open(path: str, mode: int = 0o777) -> None:
    """
    Crée un dossier avec permissions ouvertes (0o777).
    Permet la suppression via SMB par l'utilisateur 'remi'.

    Contrairement à os.makedirs(), cette fonction:
    - Ignore le umask du processus
    - Applique les permissions sur TOUS les dossiers créés dans la chaîne

    Args:
        path: Chemin du dossier à créer
        mode: Permissions (défaut 0o777 = rwxrwxrwx)
    """
    if os.path.exists(path):
        return

    # Trouver le premier parent existant
    parts_to_create = []
    current = path
    while current and not os.path.exists(current):
        parts_to_create.append(current)
        parent = os.path.dirname(current)
        if parent == current:  # Racine atteinte
            break
        current = parent

    # Créer les dossiers du plus haut au plus bas
    for dir_path in reversed(parts_to_create):
        try:
            os.mkdir(dir_path)
            os.chmod(dir_path, mode)
        except FileExistsError:
            # Race condition - un autre processus l'a créé
            pass


# =============================================================================
# Variables globales pour contrôle FFmpeg
# =============================================================================
_current_ffmpeg_process: Optional[subprocess.Popen] = None
_current_output_path: Optional[str] = None
_current_task_id: Optional[str] = None
_task_killed: bool = False  # Flag pour arrêter la boucle de fichiers


# =============================================================================
# Progression FFmpeg - Data Classes et Parsing
# =============================================================================

@dataclass
class FFmpegProgress:
    """Données de progression FFmpeg en temps réel."""
    out_time_us: int = 0          # Temps encodé en microsecondes
    speed: float = 0.0            # Vitesse d'encodage (1.0 = temps réel)
    fps: float = 0.0              # Images par seconde
    frame: int = 0                # Numéro de frame actuel
    bitrate: str = ""             # Bitrate actuel
    total_size: int = 0           # Taille fichier de sortie
    progress: str = "continue"    # "continue" ou "end"

    # Calculés
    percent: float = 0.0          # Pourcentage (0-100)
    eta_seconds: float = 0.0      # ETA en secondes

    # Dernières lignes d'erreur pour diagnostic
    last_error_lines: list = None

    def __post_init__(self):
        if self.last_error_lines is None:
            self.last_error_lines = []


# =============================================================================
# Multi-Progress Tracking (Mode parallèle)
# =============================================================================
#
# ARCHITECTURE ACTUELLE (Simplifiée - v0.6.0):
# ─────────────────────────────────────────────
# Problème: En mode parallèle (MAX_CONCURRENT > 1), plusieurs threads FFmpeg
# s'exécutent simultanément. Une seule variable globale cause des race conditions.
#
# Solution: Dictionnaire keyed par rush_id + agrégation avant envoi API.
#
# AGRÉGATION DES PROGRESSIONS:
# ────────────────────────────
# - VITESSE: SOMME des vitesses individuelles (cumulatif)
#   Ex: x0.2 + x0.3 + x0.5 = x1.0 de throughput total
#   Car les encodages parallèles traitent des données en même temps.
#
# - POURCENTAGE: Moyenne simple des fichiers en cours
#   Donne une indication de l'avancement du batch actuel.
#
# - ETA: MAX des ETA individuels
#   Le fichier le plus lent détermine quand le batch sera terminé.
#
# MIGRATION FUTURE (Version complète):
# ────────────────────────────────────
# Pour afficher chaque fichier séparément dans le dashboard:
# 1. API: Modifier /api/v2/worker/heartbeat pour accepter une liste de progressions
# 2. API: Stocker _encoding_progresses: Dict[str, Dict] au lieu de _encoding_progress
# 3. API: Modifier /api/v2/worker/status pour retourner toutes les progressions
# 4. Dashboard: Modifier EncodingProgress.tsx pour afficher N barres individuelles
# 5. Dashboard: Ajouter une section "Fichiers en cours" avec détails par fichier
#
# =============================================================================

# Dictionnaire des progressions par rush_id (thread-safe)
_progresses: Dict[str, FFmpegProgress] = {}
_progress_lock = threading.Lock()


def get_aggregated_progress() -> Optional[Dict[str, Any]]:
    """
    Agrège toutes les progressions actives en une seule pour l'API.

    Logique d'agrégation:
    - speed: SOMME (throughput cumulatif des encodages parallèles)
    - percent: MOYENNE (indication du batch en cours)
    - eta_seconds: MAX (temps jusqu'à la fin du plus lent)
    - active_files: COUNT (nombre de fichiers en cours)

    Returns:
        Dict avec les données agrégées ou None si aucune progression
    """
    with _progress_lock:
        if not _progresses:
            return None

        active_count = len(_progresses)
        total_speed = 0.0
        total_percent = 0.0
        max_eta = 0.0
        filenames = []

        for rush_id, prog in _progresses.items():
            total_speed += prog.speed
            total_percent += prog.percent
            max_eta = max(max_eta, prog.eta_seconds)
            # rush_id contient parfois le filename, sinon on le note
            filenames.append(rush_id)

        avg_percent = total_percent / active_count if active_count > 0 else 0

        return {
            "speed": round(total_speed, 2),
            "percent": round(avg_percent, 1),
            "eta_seconds": round(max_eta, 0),
            "active_files": active_count,
            "active_rush_ids": filenames,
        }


def register_progress(rush_id: str) -> FFmpegProgress:
    """Crée et enregistre une nouvelle progression pour un rush."""
    progress = FFmpegProgress()
    with _progress_lock:
        _progresses[rush_id] = progress
    return progress


def unregister_progress(rush_id: str) -> None:
    """Supprime la progression d'un rush terminé."""
    with _progress_lock:
        _progresses.pop(rush_id, None)


def parse_ffmpeg_progress_line(line: str, progress: FFmpegProgress) -> None:
    """
    Parse une ligne de sortie FFmpeg -progress.

    Format FFmpeg progress (key=value):
    - out_time_us=28770000 (temps encodé en microsecondes)
    - speed=2.43x
    - fps=45.2
    - frame=1234
    - bitrate=1530.3kbits/s
    - total_size=12345678
    - progress=continue (ou "end")
    """
    line = line.strip()
    if "=" not in line:
        return

    try:
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if key == "out_time_us":
            progress.out_time_us = int(value)
        elif key == "speed":
            # "2.43x" -> 2.43
            speed_str = value.rstrip("xX")
            if speed_str and speed_str != "N/A":
                progress.speed = float(speed_str)
        elif key == "fps":
            if value and value != "N/A":
                progress.fps = float(value)
        elif key == "frame":
            progress.frame = int(value)
        elif key == "bitrate":
            progress.bitrate = value
        elif key == "total_size":
            progress.total_size = int(value)
        elif key == "progress":
            progress.progress = value
    except (ValueError, TypeError):
        pass


def calculate_progress_percent_and_eta(
    progress: FFmpegProgress,
    source_duration_ms: int
) -> None:
    """
    Calcule le pourcentage et l'ETA à partir des données FFmpeg.

    Args:
        progress: Objet FFmpegProgress à mettre à jour
        source_duration_ms: Durée du fichier source en millisecondes
    """
    if source_duration_ms <= 0:
        return

    # Convertir out_time_us en millisecondes
    out_time_ms = progress.out_time_us / 1000

    # Calcul du pourcentage
    progress.percent = min(100.0, (out_time_ms / source_duration_ms) * 100)

    # Calcul de l'ETA
    if progress.speed > 0:
        remaining_ms = source_duration_ms - out_time_ms
        # ETA = temps restant / vitesse (ex: 60s restants à 2x = 30s ETA)
        progress.eta_seconds = (remaining_ms / 1000) / progress.speed
    else:
        progress.eta_seconds = 0


def ffmpeg_stderr_reader(
    pipe,
    progress: FFmpegProgress,
    source_duration_ms: int,
    stop_event: threading.Event
) -> None:
    """
    Thread qui lit stderr de FFmpeg et met à jour la progression.

    FFmpeg avec -progress pipe:2 envoie les infos sur stderr.
    Les lignes d'erreur (non key=value) sont stockées pour diagnostic.

    Note: L'objet 'progress' est une référence à l'entrée dans _progresses[rush_id].
    Les modifications sont directement reflétées dans le dictionnaire global.
    Pas besoin de mettre à jour une variable globale séparément.
    """
    # Mots-clés indiquant une ligne d'erreur FFmpeg
    ERROR_KEYWORDS = ['error', 'Error', 'ERROR', 'Invalid', 'Could not', 'No such', 'failed', 'Failed']
    MAX_ERROR_LINES = 5  # Nombre max de lignes d'erreur à conserver

    try:
        for line in iter(pipe.readline, b''):
            if stop_event.is_set():
                break

            try:
                line_str = line.decode('utf-8', errors='ignore').strip()

                # Si c'est une ligne de progression (key=value), la parser
                if '=' in line_str and not line_str.startswith('['):
                    parse_ffmpeg_progress_line(line_str, progress)
                    calculate_progress_percent_and_eta(progress, source_duration_ms)
                else:
                    # Sinon, vérifier si c'est une ligne d'erreur
                    if any(keyword in line_str for keyword in ERROR_KEYWORDS):
                        # Stocker les dernières lignes d'erreur (limité)
                        if len(progress.last_error_lines) >= MAX_ERROR_LINES:
                            progress.last_error_lines.pop(0)
                        progress.last_error_lines.append(line_str)

                # Note: Pas besoin de mettre à jour une variable globale.
                # L'objet progress est déjà dans _progresses[rush_id] par référence.

            except Exception:
                pass
    except Exception:
        pass
    finally:
        pipe.close()

# Configuration logging
# v3.3.2: Validation du LOG_LEVEL avec whitelist
_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
if _log_level not in _VALID_LOG_LEVELS:
    _log_level = "INFO"  # Fallback sécurisé

logging.basicConfig(
    level=_log_level,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("prep-worker")

# =============================================================================
# Configuration
# =============================================================================

def _safe_int(env_var: str, default: int) -> int:
    """Parse int depuis env var avec fallback sécurisé (v3.3.2)."""
    try:
        return int(os.environ.get(env_var, str(default)))
    except (ValueError, TypeError):
        logging.warning(f"Invalid {env_var} value, using default: {default}")
        return default

PREP_API_URL = os.environ.get("PREP_API_URL", "http://ogmit-prep-api:9002")
NAS_ROOT = os.environ.get("NAS_ROOT_MOUNT_POINT", "/app/mnt_data")
CONFIG_DIR = os.environ.get("CONFIG_DIR", "/app/config")
POLL_INTERVAL = _safe_int("POLL_INTERVAL", 5)  # secondes
MAX_CONCURRENT = _safe_int("MAX_CONCURRENT", 1)  # proxies simultanés par fichier

# -----------------------------------------------------------------------------
# Configuration Workers depuis constants.yaml (v3.2.1)
# -----------------------------------------------------------------------------
def _load_workers_config() -> dict:
    """Charge la configuration workers depuis constants.yaml."""
    constants_path = os.path.join(CONFIG_DIR, "constants.yaml")
    defaults = {
        "ffmpeg_timeout_seconds": 7200,
        "qsv_device": "/dev/dri/renderD128"
    }
    try:
        if os.path.exists(constants_path):
            with open(constants_path, "r") as f:
                data = yaml.safe_load(f) or {}
                return data.get("workers", defaults)
    except Exception as e:
        logging.warning(f"Erreur lecture constants.yaml: {e}, utilisation des défauts")
    return defaults

_WORKERS_CONFIG = _load_workers_config()

# Timeout FFmpeg configurable (défaut 2h = 7200s)
# v3.3.2: Utilise _safe_int pour validation robuste
_ffmpeg_timeout_default = _WORKERS_CONFIG.get("ffmpeg_timeout_seconds", 7200)
FFMPEG_TIMEOUT = _safe_int("FFMPEG_TIMEOUT", _ffmpeg_timeout_default)

# Device QSV configurable (défaut /dev/dri/renderD128)
QSV_DEVICE = os.environ.get(
    "QSV_DEVICE",
    _WORKERS_CONFIG.get("qsv_device", "/dev/dri/renderD128")
)

# =============================================================================
# Architecture Multi-Workers v1.0 (2025-12-12)
# =============================================================================
# WORKER_ID : Identifiant unique du worker (1, 2 ou 3)
# Chaque worker Docker a son propre WORKER_ID défini dans docker-compose.yml
# Le worker n'est actif que si enabled=True dans workers_state
# v3.3.2: Utilise _safe_int pour validation robuste
WORKER_ID = _safe_int("WORKER_ID", 1)

# =============================================================================
# Worker Strategy v4.0 (2026-01-09)
# =============================================================================
# Stratégie d'encodage à 3 profils avec fallback cascade et CPU pinning dynamique.
# Basé sur les benchmarks GPU (Intel Iris Xe VAAPI) du 2026-01-08.
#
# PINNING CPU:
# - GPU_FULL: cores 12-15 (4 E-cores) - décodage GPU, encodage GPU
# - HYBRID: cores 0-11 (12 threads) - décodage CPU, encodage GPU
# - CPU_ULTRAFAST: cores 0-11 - décodage CPU, encodage CPU
#
# Le pinning est par process (taskset), pas au niveau Docker.
# =============================================================================

# Pinning par défaut selon la préférence du worker
DEFAULT_PINNING_GPU = os.environ.get("PINNING_GPU", "14-15")
DEFAULT_PINNING_HYBRID = os.environ.get("PINNING_HYBRID", "0-13")

# Device VAAPI (GPU Intel)
VAAPI_DEVICE = os.environ.get("VAAPI_DEVICE", "/dev/dri/renderD128")

# Facteurs de timeout adaptatifs (durée_fichier × facteur)
# Basé sur benchmarks: GPU 3.76x, CPU 1.3x, Hybrid 1.01x
TIMEOUT_FACTOR_GPU = 3       # GPU rapide (3.76x) → timeout court
TIMEOUT_FACTOR_HYBRID = 5    # Hybrid plus lent (1.01x) → timeout long
TIMEOUT_FACTOR_CPU = 3       # CPU intermédiaire (1.3x) → similaire GPU
TIMEOUT_MINIMUM = 300        # Minimum 5 minutes


@dataclass
class EncodingStrategyConfig:
    """Configuration d'une stratégie d'encodage v4.0."""
    name: str                           # 'GPU_FULL', 'HYBRID', 'CPU_ULTRAFAST'
    pinning: str                        # CPU cores (ex: '12-15')
    resolution: str                     # '1920x1080' ou '1280x720'
    codec: str                          # 'hevc_vaapi' ou 'libx264'
    profile: str                        # 'main10' ou 'main'
    quality: int                        # global_quality ou crf
    quality_level: str                  # 'OPTIMAL', 'REDUCED', 'DEGRADED'
    use_hwaccel_decode: bool = True     # Décodage GPU (VAAPI)
    use_hwaccel_encode: bool = True     # Encodage GPU (VAAPI)
    timeout_factor: int = 3             # Facteur pour timeout adaptatif


# Stratégies prédéfinies v4.0
STRATEGY_GPU_FULL = EncodingStrategyConfig(
    name="GPU_FULL",
    pinning=DEFAULT_PINNING_GPU,
    resolution="1920x1080",
    codec="hevc_vaapi",
    profile="main10",
    quality=20,
    quality_level="OPTIMAL",
    use_hwaccel_decode=True,
    use_hwaccel_encode=True,
    timeout_factor=TIMEOUT_FACTOR_GPU,
)

STRATEGY_HYBRID = EncodingStrategyConfig(
    name="HYBRID",
    pinning=DEFAULT_PINNING_HYBRID,
    resolution="1920x1080",
    codec="hevc_vaapi",
    profile="main10",
    quality=20,
    quality_level="OPTIMAL",
    use_hwaccel_decode=False,  # Décodage CPU
    use_hwaccel_encode=True,   # Encodage GPU via hwupload
    timeout_factor=TIMEOUT_FACTOR_HYBRID,
)

STRATEGY_CPU_ULTRAFAST = EncodingStrategyConfig(
    name="CPU_ULTRAFAST",
    pinning=DEFAULT_PINNING_HYBRID,
    resolution="1280x720",
    codec="libx264",
    profile="main",
    quality=28,
    quality_level="DEGRADED",
    use_hwaccel_decode=False,
    use_hwaccel_encode=False,
    timeout_factor=TIMEOUT_FACTOR_CPU,
)

# Ordre de fallback: GPU_FULL → HYBRID → CPU_ULTRAFAST
FALLBACK_ORDER = [STRATEGY_GPU_FULL, STRATEGY_HYBRID, STRATEGY_CPU_ULTRAFAST]


def classify_codec_to_pipeline(codec_name: Optional[str]) -> str:
    """
    Classifie un codec source vers le type de pipeline recommandé.

    v4.0 Worker Strategy - Simplification de la logique worker_meta:
    - GPU: Codecs supportés par VAAPI decode (hevc, h264 standard, vp9, av1)
    - HYBRID: Codecs nécessitant décodage CPU (prores, dnxhd, h264 4:2:2/10-bit, etc.)

    Note: Cette classification est simplifiée car on n'a pas accès au pix_fmt/bit_depth
    depuis l'API. Le fallback cascade garantit la robustesse.

    Args:
        codec_name: Nom du codec vidéo (ex: 'hevc', 'h264', 'prores')

    Returns:
        'GPU' ou 'HYBRID'
    """
    if not codec_name:
        return "GPU"  # Par défaut, essayer GPU (le fallback est là)

    codec = codec_name.lower()

    # Codecs avec décodage GPU VAAPI supporté
    gpu_codecs = ['hevc', 'h265', 'vp9', 'av1', 'h264', 'avc', 'avc1']

    # ProRes, DNxHD et autres codecs pro → HYBRID
    hybrid_codecs = ['prores', 'dnxhd', 'dnxhr', 'r3d', 'braw', 'xavc']

    for hc in hybrid_codecs:
        if hc in codec:
            return "HYBRID"

    # H264 standard → GPU (le fallback gère les cas 4:2:2/10-bit)
    if any(gc in codec for gc in gpu_codecs):
        return "GPU"

    # Codec inconnu → HYBRID (plus sûr, CPU decode fonctionne toujours)
    return "HYBRID"


@dataclass
class ProxyConfig:
    """
    Configuration pour la génération des proxies.

    Les paramètres sont chargés depuis ffmpeg_profiles.yaml selon le profil actif.
    Le profil actif est récupéré via l'API prep-api.

    PROFILS DISPONIBLES (voir shared/config/ffmpeg_profiles.yaml):
    - ultrafast_test: 360p ultra-rapide pour tester workflows
    - dev_current: 540p actuel (référence Synology)
    - standard_720p: 720p qualité correcte
    - high_quality: 720p haute qualité (lent)
    - production_qsv: 720p HEVC QSV (requiert Intel GPU)
    - production_h264_qsv: 720p H264 QSV (alternative)
    """
    # Identité du profil
    profile_id: str = "dev_current"
    profile_name: str = "Dev Synology (Actuel)"
    profile_description: str = ""

    # Paramètres vidéo
    codec: str = "libx264"
    preset: str = "ultrafast"
    tune: str = "fastdecode"
    resolution: str = "960x540"
    quality: int = 26
    profile: str = "main"
    level: str = "4.0"
    gop: int = 30
    bframes: int = 2
    pix_fmt: str = "yuv420p"

    # Accélération matérielle
    hwaccel: str = "none"
    low_power: bool = False
    look_ahead: int = 0

    # Audio
    audio: str = "copy"

    # Conteneur
    container: str = "mov"
    suffix: str = "_Proxy"

    # Préservation colorimétrie (pour profils QSV S-Log3)
    preserve_color: bool = False
    color_primaries: str = ""
    colorspace: str = ""
    tag: str = ""


def load_ffmpeg_profiles() -> Dict[str, Dict]:
    """Charge tous les profils FFmpeg depuis ffmpeg_profiles.yaml."""
    profiles_path = os.path.join(CONFIG_DIR, "ffmpeg_profiles.yaml")

    if os.path.exists(profiles_path):
        try:
            with open(profiles_path, "r") as f:
                data = yaml.safe_load(f) or {}
            return data.get("profiles", {})
        except Exception as e:
            logger.warning(f"Erreur lecture ffmpeg_profiles.yaml: {e}")

    return {}


def get_active_profile_id(api: Optional['PrepAPIClient'] = None) -> str:
    """
    Récupère l'ID du profil actif depuis l'API.
    Fallback sur default_profile de ffmpeg_profiles.yaml si API indisponible.
    """
    # Essayer via l'API d'abord
    if api:
        try:
            resp = api.session.get(f"{api.base_url}/api/ffmpeg/profile", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                return data.get("active_profile", "dev_current")
        except Exception as e:
            logger.debug(f"API profil non disponible: {e}")

    # Fallback: lire default_profile depuis ffmpeg_profiles.yaml
    profiles_path = os.path.join(CONFIG_DIR, "ffmpeg_profiles.yaml")
    if os.path.exists(profiles_path):
        try:
            with open(profiles_path, "r") as f:
                data = yaml.safe_load(f) or {}
            return data.get("default_profile", "dev_current")
        except Exception:
            pass

    return "dev_current"


def load_proxy_config(api: Optional['PrepAPIClient'] = None) -> ProxyConfig:
    """
    Charge la configuration du proxy depuis le profil FFmpeg actif.

    Ordre de priorité:
    1. Profil actif récupéré via API
    2. Profil par défaut de ffmpeg_profiles.yaml
    3. Valeurs par défaut hardcodées (fallback ultime)
    """
    # Charger les profils disponibles
    profiles = load_ffmpeg_profiles()

    # Récupérer l'ID du profil actif
    profile_id = get_active_profile_id(api)

    # Récupérer le profil
    if profile_id in profiles:
        profile_data = profiles[profile_id]
        logger.info(f"Profil FFmpeg actif: {profile_id} ({profile_data.get('name', 'Sans nom')})")

        return ProxyConfig(
            profile_id=profile_id,
            profile_name=profile_data.get("name", profile_id),
            profile_description=profile_data.get("description", ""),
            codec=profile_data.get("codec", "libx264"),
            preset=profile_data.get("preset", "ultrafast"),
            tune=profile_data.get("tune", "fastdecode"),
            resolution=profile_data.get("resolution", "960x540"),
            quality=profile_data.get("quality", 26),
            profile=profile_data.get("profile", "main"),
            level=profile_data.get("level", "4.0"),
            gop=profile_data.get("gop", 30),
            bframes=profile_data.get("bframes", 2),
            pix_fmt=profile_data.get("pix_fmt", "yuv420p"),
            hwaccel=profile_data.get("hwaccel", "none"),
            low_power=profile_data.get("low_power", False),
            look_ahead=profile_data.get("look_ahead", 0),
            audio=profile_data.get("audio", "copy"),
            container=profile_data.get("container", "mov"),
            suffix=profile_data.get("suffix", "_Proxy"),
            preserve_color=profile_data.get("preserve_color", False),
            color_primaries=profile_data.get("color_primaries", ""),
            colorspace=profile_data.get("colorspace", ""),
            tag=profile_data.get("tag", ""),
        )
    else:
        logger.warning(f"Profil '{profile_id}' non trouvé, utilisation des défauts")
        return ProxyConfig()


# =============================================================================
# API Client
# =============================================================================

class PrepAPIClient:
    """Client pour communiquer avec prep-api."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()

    def health_check(self) -> bool:
        """Vérifie que l'API est accessible."""
        try:
            resp = self.session.get(f"{self.base_url}/health", timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def get_proxy_queue(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Récupère les rushes en attente de proxy."""
        try:
            resp = self.session.get(
                f"{self.base_url}/api/v2/proxy/queue",
                params={"limit": limit},
                timeout=10
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("queue", [])
        except Exception as e:
            logger.error(f"Erreur get_proxy_queue: {e}")
        return []

    def get_rush_info(self, rush_id: str) -> Optional[Dict[str, Any]]:
        """Récupère les infos d'un rush."""
        try:
            resp = self.session.get(
                f"{self.base_url}/api/v2/rushes/{rush_id}",
                timeout=10
            )
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            logger.error(f"Erreur get_rush_info: {e}")
        return None

    def get_proxy_for_hash(self, deep_hash: str) -> Optional[Dict[str, Any]]:
        """
        DEPRECATED: Utilisez check_dedup() à la place.

        En v3.3.0, la déduplication utilise l'endpoint /api/dedup/check
        via la méthode check_dedup() de api_client_v3.py.
        """
        # Utiliser check_dedup() via l'API principale
        return None

    def update_rush_proxy_status(
        self,
        rush_id: str,
        status: str,
        proxy_id: Optional[str] = None,
        error: Optional[str] = None
    ) -> bool:
        """
        Met à jour le statut proxy d'un fichier.

        En v3, les erreurs sont soumises via /api/proxy/result.
        Les autres statuts (PROCESSING, etc.) sont ignorés car non critiques.
        """
        logger.debug(f"update_rush_proxy_status: {rush_id} -> {status}, error={error}")

        # Soumettre les erreurs à l'API pour mise à jour en base
        if status == "ERROR" and error:
            try:
                file_id = int(rush_id)
                resp = self.session.post(
                    f"{self.base_url}/api/proxy/result",
                    json={
                        "file_id": file_id,
                        "success": False,
                        "proxy_size": None,
                        "duration_ms": None,
                        "speed": None,
                        "error": error
                    },
                    timeout=10
                )
                if resp.status_code == 200:
                    logger.info(f"Erreur proxy soumise pour file {file_id}: {error[:50]}...")
                    return True
                else:
                    logger.warning(f"Échec soumission erreur proxy: HTTP {resp.status_code}")
                    return False
            except Exception as e:
                logger.error(f"Exception soumission erreur proxy: {e}")
                return False

        return True

    def create_proxy_entry(
        self,
        rush_id: str,
        proxy_path: str,
        proxy_size: int,
        generation_type: str,
        copied_from_proxy_id: Optional[str] = None,
        generation_duration_ms: Optional[int] = None,
        worker_id: Optional[int] = None  # v4.0: ID du worker
    ) -> Optional[str]:
        """
        Soumet le résultat de génération de proxy.

        En v3, on utilise /api/proxy/result.
        """
        try:
            file_id = int(rush_id)  # rush_id est maintenant file_id
            resp = self.session.post(
                f"{self.base_url}/api/proxy/result",
                json={
                    "file_id": file_id,
                    "success": True,
                    "proxy_size": proxy_size,
                    "duration_ms": generation_duration_ms,
                    "speed": None,
                    "error": None,
                    "worker_id": worker_id,  # v4.0
                },
                timeout=10
            )
            if resp.status_code == 200:
                # v4.0: Utiliser le vrai proxy_id retourné par l'API (pour cache dedup)
                data = resp.json()
                proxy_id = data.get("proxy_id")
                if proxy_id:
                    return str(proxy_id)
                # Fallback si l'API ne retourne pas proxy_id (compatibilité)
                return str(file_id)
        except Exception as e:
            logger.error(f"Erreur create_proxy_entry: {e}")
        return None

    def check_task_completion(self, task_id: str) -> bool:
        """
        Vérifie la complétion de la tâche.

        En v3, la complétion est gérée automatiquement par l'API
        quand tous les proxies sont générés.
        """
        # La vérification est faite automatiquement par l'API v3
        logger.debug(f"check_task_completion: {task_id}")
        return True

    def is_queue_paused(self) -> bool:
        """Vérifie si la queue est en pause (via config globale)."""
        try:
            resp = self.session.get(
                f"{self.base_url}/api/config",
                timeout=5
            )
            if resp.status_code == 200:
                return resp.json().get("global_pause", False)
        except Exception:
            pass
        return False

    def send_heartbeat(
        self,
        current_file: Optional[str] = None,
        progress_data: Optional[Dict[str, Any]] = None
    ) -> Tuple[bool, bool]:
        """
        Envoie un heartbeat à l'API pour signaler que le worker est actif.

        Args:
            current_file: Nom du fichier en cours de traitement
            progress_data: Données de progression FFmpeg (optionnel)
                - task_id: ID de la tâche
                - rush_id: ID du rush
                - progress_percent: Pourcentage (0-100)
                - progress_eta_seconds: ETA en secondes
                - encoding_speed: Vitesse d'encodage (1.0 = temps réel)
                - source_duration_ms: Durée du fichier source

        Returns:
            Tuple[bool, bool]: (success, stop_requested)
        """
        try:
            params = {}
            if current_file:
                params["current_file"] = current_file

            # Envoyer les données de progression dans le body JSON si présentes
            json_data = None
            if progress_data:
                json_data = progress_data

            resp = self.session.post(
                f"{self.base_url}/api/v2/worker/heartbeat",
                params=params,
                json=json_data,
                timeout=5
            )
            if resp.status_code == 200:
                data = resp.json()
                stop_requested = data.get("stop_requested", False)
                return True, stop_requested
            return False, False
        except Exception:
            return False, False

    def get_task_worker_command(self, task_id: str) -> Optional[str]:
        """
        Récupère la commande worker en attente pour une tâche.

        En v3, les commandes sont gérées via le heartbeat.
        """
        # Les commandes sont retournées via le heartbeat en v3
        return None

    def clear_task_worker_command(self, task_id: str) -> bool:
        """
        Efface la commande worker après exécution.

        En v3, pas nécessaire (commandes via heartbeat).
        """
        return True

    def update_task_status(self, task_id: str, status: str, error_message: Optional[str] = None) -> bool:
        """
        Met à jour le statut d'une tâche.

        En v3, le statut est géré via les endpoints appropriés.
        """
        logger.debug(f"update_task_status: {task_id} -> {status}")
        # Le statut est géré via release_task dans v3
        return True

    # =========================================================================
    # Multi-Workers API v1.0
    # =========================================================================

    def worker_heartbeat_v2(
        self,
        worker_id: int,
        current_task_id: Optional[str] = None,
        current_file: Optional[str] = None,
        encoding_speed: Optional[float] = None,
        encoding_percent: Optional[float] = None,
        encoding_eta: Optional[int] = None,
        ffmpeg_pid: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Envoie un heartbeat au serveur et récupère l'état du worker.

        Returns:
            Dict avec:
            - worker_enabled: bool
            - worker_paused: bool
            - global_pause: bool
            - task_command: str ou None (PAUSE, RESUME, KILL)
        """
        try:
            payload = {
                "current_task_id": current_task_id,
                "current_file": current_file,
                "encoding_speed": encoding_speed,
                "encoding_percent": encoding_percent,
                "encoding_eta": encoding_eta,
                "ffmpeg_pid": ffmpeg_pid,
            }
            resp = self.session.post(
                f"{self.base_url}/api/workers/{worker_id}/heartbeat",
                json=payload,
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
            "task_command": None,
        }

    def claim_task(self, worker_id: int) -> Optional[Dict[str, Any]]:
        """
        Réclame la prochaine tâche disponible pour ce worker.

        L'attribution est atomique (pas de race condition entre workers).
        Règles de priorité : P0 > P1 > P2 > P3, puis FIFO.

        Returns:
            La tâche assignée ou None si aucune disponible
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/workers/{worker_id}/claim",
                timeout=10
            )
            if resp.status_code == 200:
                data = resp.json()
                # Support v3 format (status: "claimed") et legacy (assigned: true)
                if data.get("status") == "claimed" or data.get("assigned"):
                    return data.get("task")
                else:
                    # Pas de tâche disponible - log la raison
                    reason = data.get("message") or data.get("reason", "Aucune tâche disponible")
                    logger.debug(f"Claim-task: {reason}")
        except Exception as e:
            logger.error(f"Erreur claim_task: {e}")
        return None

    def release_task(
        self,
        worker_id: int,
        task_id: str,
        new_status: str = "QUEUED"
    ) -> bool:
        """
        Libère une tâche (fin normale, erreur, ou worker désactivé).

        Utilise un retry avec backoff exponentiel pour gérer les indisponibilités
        temporaires de l'API (ex: redémarrage).

        Args:
            worker_id: ID du worker
            task_id: ID de la tâche à libérer
            new_status: QUEUED, COMPLETED, COMPLETED_WITH_ERRORS, ERROR
        """
        max_retries = 5
        for attempt in range(max_retries):
            try:
                resp = self.session.post(
                    f"{self.base_url}/api/workers/{worker_id}/release",
                    params={"task_id": task_id, "new_status": new_status},
                    timeout=10
                )
                if resp.status_code == 200:
                    return True
                else:
                    logger.warning(f"Release task failed with status {resp.status_code}")
            except Exception as e:
                wait_time = min(2 ** attempt, 30)  # 1, 2, 4, 8, 16, max 30s
                logger.warning(
                    f"Erreur release_task (attempt {attempt + 1}/{max_retries}): {e}. "
                    f"Retry in {wait_time}s..."
                )
                if attempt < max_retries - 1:
                    time.sleep(wait_time)

        logger.error(f"Release task failed after {max_retries} attempts")
        return False

    def get_rushes_for_task(self, task_id: str) -> List[Dict[str, Any]]:
        """
        Récupère tous les fichiers VIDEO_MASTER d'une tâche pour traitement.

        Returns:
            Liste des fichiers à traiter
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/tasks/{task_id}/files",
                params={"classification": "VIDEO_MASTER"},
                timeout=10
            )
            if resp.status_code == 200:
                data = resp.json()
                # Mapper le format v3 vers format legacy attendu par le worker
                files = data.get("files", [])
                rushes = []
                for f in files:
                    rushes.append({
                        "id": str(f["id"]),
                        "task_id": str(task_id),  # Important pour process_rush
                        "source_path": f.get("absolute_path"),
                        "filename": f.get("filename"),
                        "file_size": f.get("file_size", 0),
                        "duration_ms": f.get("duration_ms"),
                        "width": f.get("width"),
                        "height": f.get("height"),
                        "deep_hash": None,  # Pas de déduplication en v3
                        "is_duplicate": False,  # Pas de déduplication en v3
                        # v4.0: Ajout codec pour classification pipeline
                        "codec_name": f.get("codec_name"),
                    })
                return rushes
        except Exception as e:
            logger.error(f"Erreur get_rushes_for_task: {e}")
        return []

    def claim_file(self, task_id: int) -> Optional[Dict[str, Any]]:
        """
        Réclame le prochain fichier d'une tâche (tri SJF).

        v3.4.0: Utilise l'endpoint claim-file qui trie par durée croissante
        (Shortest Job First) pour maximiser le débit.

        Args:
            task_id: ID de la tâche

        Returns:
            Dict avec queue_id et file info, ou None si plus de fichiers
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/workers/{WORKER_ID}/claim-file",
                params={"task_id": task_id},
                timeout=10
            )

            if resp.status_code != 200:
                return None

            data = resp.json()

            if data.get("status") == "no_file":
                return None

            if data.get("status") == "claimed":
                return {
                    "queue_id": data.get("queue_id"),
                    "file": data.get("file")
                }

        except Exception as e:
            logger.error(f"Erreur claim_file: {e}")

        return None

    # =========================================================================
    # DÉDUPLICATION (v3.3.0)
    # =========================================================================

    def check_dedup(self, source_hash: str) -> Optional[Dict[str, Any]]:
        """
        Vérifie si un proxy existe déjà pour ce hash source.

        Args:
            source_hash: Hash SHA256 du fichier source

        Returns:
            Dict avec proxy_id et proxy_path si trouvé, None sinon
        """
        try:
            resp = self.session.get(
                f"{self.base_url}/api/dedup/check",
                params={"hash": source_hash},
                timeout=5
            )

            if resp.status_code == 200:
                data = resp.json()
                if data.get("found"):
                    return {
                        "proxy_id": data.get("proxy_id"),
                        "proxy_path": data.get("proxy_path")
                    }

        except Exception as e:
            logger.debug(f"Check dedup error: {e}")

        return None

    def add_to_dedup_cache(
        self,
        source_hash: str,
        proxy_id: int,
        proxy_path: str,
        source_size: int,
        source_duration_ms: Optional[int] = None
    ) -> bool:
        """
        Ajoute un proxy au cache de déduplication.

        Args:
            source_hash: Hash SHA256 du fichier source
            proxy_id: ID du proxy généré
            proxy_path: Chemin du proxy
            source_size: Taille du fichier source en bytes
            source_duration_ms: Durée du fichier source en ms

        Returns:
            True si ajout réussi
        """
        try:
            resp = self.session.post(
                f"{self.base_url}/api/dedup/add",
                json={
                    "source_hash": source_hash,
                    "proxy_id": proxy_id,
                    "proxy_path": proxy_path,
                    "source_size": source_size,
                    "source_duration_ms": source_duration_ms
                },
                timeout=5
            )
            if resp.status_code == 200:
                return True
            else:
                logger.debug(f"Dedup cache add failed: HTTP {resp.status_code}")
                return False

        except Exception as e:
            logger.debug(f"Dedup cache add timeout/error: {e}")

        return False


# =============================================================================
# FFmpeg Command Builder
# =============================================================================

def build_ffmpeg_command(
    source_path: str,
    output_path: str,
    config: ProxyConfig
) -> Tuple[List[str], Optional[str]]:
    """
    Construit la commande FFmpeg dynamiquement selon le profil actif.

    Gère trois modes:
    - CPU (libx264, libx265): encodage software, universel
    - VAAPI (hevc_vaapi, h264_vaapi): encodage hardware Intel via VAAPI (Linux)
    - QSV (hevc_qsv, h264_qsv): encodage hardware Intel Quick Sync (Windows/libmfx)

    Args:
        source_path: Chemin du fichier source
        output_path: Chemin du fichier de sortie
        config: Configuration du profil actif

    Returns:
        (cmd, error): Commande FFmpeg ou ([], error_message) si problème
    """
    # Extraire la résolution (format: "1280x720" -> width=1280, height=720)
    try:
        width, height = config.resolution.split("x")
        width = int(width)
        height = int(height)
    except (ValueError, AttributeError):
        # Fallback 540p si résolution invalide
        width, height = 960, 540
        logger.warning(f"Résolution invalide '{config.resolution}', fallback 540p")

    # Détecter le type d'encodage
    is_vaapi = config.hwaccel == "vaapi" or config.codec.endswith("_vaapi")
    is_qsv = config.hwaccel == "qsv" or config.codec.endswith("_qsv")

    # Construction de la commande de base
    cmd = ["ffmpeg", "-y", "-progress", "pipe:2"]

    # -------------------------------------------------------------------------
    # MODE VAAPI (Intel via Video Acceleration API - Linux standard)
    # -------------------------------------------------------------------------
    if is_vaapi:
        # Device VAAPI configurable via env/config
        vaapi_device = QSV_DEVICE  # Réutilise la même variable (défaut: /dev/dri/renderD128)

        # Initialisation hardware VAAPI
        cmd.extend([
            "-init_hw_device", f"vaapi=hw:{vaapi_device}",
            "-hwaccel", "vaapi",
            "-hwaccel_output_format", "vaapi",
        ])

        # Input
        cmd.extend(["-i", source_path])

        # Filtre vidéo VAAPI (scaling GPU)
        # Note: Avec -hwaccel_output_format vaapi, les frames sont déjà sur GPU
        # Le format=nv12 est spécifié dans scale_vaapi pour la conversion de sortie
        scale_filter = f"scale_vaapi=w={width}:h={height}:format=nv12"
        cmd.extend(["-vf", scale_filter])

        # Codec VAAPI
        cmd.extend(["-c:v", config.codec])

        # Profil vidéo (main, main10, etc.)
        if config.profile:
            cmd.extend(["-profile:v", config.profile])

        # GOP
        cmd.extend(["-g", str(config.gop)])

        # Préservation colorimétrie (S-Log3/S-Gamut3)
        if config.preserve_color:
            if config.color_primaries:
                cmd.extend(["-color_primaries", config.color_primaries])
            if config.colorspace:
                cmd.extend(["-colorspace", config.colorspace])
            cmd.extend(["-color_trc", "unspecified"])  # Passthrough profil Log

        # Tag pour compatibilité QuickTime (hvc1 pour HEVC)
        if config.tag:
            cmd.extend(["-tag:v", config.tag])

    # -------------------------------------------------------------------------
    # MODE QSV (Intel Quick Sync Video - nécessite libmfx)
    # -------------------------------------------------------------------------
    elif is_qsv:
        # Device QSV configurable via env/config (v3.2.1)
        qsv_device = QSV_DEVICE

        # Initialisation hardware
        cmd.extend([
            "-init_hw_device", f"qsv=hw:{qsv_device}",
            "-filter_hw_device", "hw",
            "-hwaccel", "qsv",
            "-hwaccel_output_format", "qsv",
        ])

        # Input
        cmd.extend(["-i", source_path])

        # Filtre vidéo QSV (scaling GPU)
        # Note: vpp_qsv gère le scaling sur GPU sans transfer CPU
        scale_filter = f"vpp_qsv=w={width}:h={height}"
        if config.pix_fmt == "p010le" or config.profile == "main10":
            scale_filter += ":format=p010le"
        cmd.extend(["-vf", scale_filter])

        # Codec QSV
        cmd.extend(["-c:v", config.codec])

        # Profil vidéo (main, main10, etc.)
        if config.profile:
            cmd.extend(["-profile:v", config.profile])

        # Qualité QSV (global_quality au lieu de CRF)
        cmd.extend(["-global_quality", str(config.quality)])

        # Preset
        if config.preset:
            cmd.extend(["-preset", config.preset])

        # Options QSV spécifiques
        if config.low_power:
            cmd.extend(["-low_power", "1"])
        cmd.extend(["-look_ahead", str(config.look_ahead)])

        # GOP
        cmd.extend(["-g", str(config.gop)])

        # Préservation colorimétrie (S-Log3/S-Gamut3)
        if config.preserve_color:
            if config.color_primaries:
                cmd.extend(["-color_primaries", config.color_primaries])
            if config.colorspace:
                cmd.extend(["-colorspace", config.colorspace])
            cmd.extend(["-color_trc", "unspecified"])  # Passthrough profil Log

        # Tag pour compatibilité QuickTime (hvc1 pour HEVC)
        if config.tag:
            cmd.extend(["-tag:v", config.tag])

    # -------------------------------------------------------------------------
    # MODE CPU (libx264, libx265)
    # -------------------------------------------------------------------------
    else:
        # Input
        cmd.extend(["-i", source_path])

        # Codec CPU
        cmd.extend(["-c:v", config.codec])

        # Preset
        cmd.extend(["-preset", config.preset])

        # Tune (optionnel)
        if config.tune:
            cmd.extend(["-tune", config.tune])

        # Qualité CRF
        cmd.extend(["-crf", str(config.quality)])

        # Profil vidéo
        if config.profile:
            cmd.extend(["-profile:v", config.profile])

        # Level
        if config.level:
            cmd.extend(["-level", config.level])

        # Filtre vidéo (scale CPU)
        # -2 pour conserver le ratio (arrondi au multiple de 2)
        cmd.extend(["-vf", f"scale=-2:{height}"])

        # GOP et B-frames
        cmd.extend(["-g", str(config.gop)])
        cmd.extend(["-bf", str(config.bframes)])

        # Pixel format (CRITIQUE pour compatibilité QuickTime/Premiere)
        cmd.extend(["-pix_fmt", config.pix_fmt])

    # -------------------------------------------------------------------------
    # OPTIONS COMMUNES
    # -------------------------------------------------------------------------

    # Audio
    if config.audio == "copy":
        cmd.extend(["-c:a", "copy"])
    else:
        # Si autre chose que copy (ex: aac), appliquer
        cmd.extend(["-c:a", config.audio])

    # Mapping
    cmd.extend([
        "-map", "0:v:0",           # Premier flux vidéo uniquement
        "-map", "0:a?",            # TOUS les flux audio (? = optionnel)
        "-map_metadata", "0",      # Préserve métadonnées
    ])

    # Conteneur MOV optimisé
    cmd.extend(["-movflags", "+faststart+write_colr"])

    # Output
    cmd.append(output_path)

    return cmd, None


# =============================================================================
# Worker Strategy v4.0 - FFmpeg Command Builder
# =============================================================================

def build_ffmpeg_command_v4(
    source_path: str,
    output_path: str,
    strategy: EncodingStrategyConfig
) -> Tuple[List[str], Optional[str]]:
    """
    Construit la commande FFmpeg selon la stratégie v4.0.

    Génère des commandes différentes selon la stratégie:
    - GPU_FULL: Full VAAPI decode + encode (1080p HEVC Main10)
    - HYBRID: CPU decode + GPU encode via hwupload (720p HEVC Main10)
    - CPU_ULTRAFAST: Full CPU (720p H264 ultrafast)

    Args:
        source_path: Chemin du fichier source
        output_path: Chemin de sortie
        strategy: Configuration de la stratégie

    Returns:
        (commande_avec_taskset, erreur)
    """
    # Parse la résolution
    try:
        width, height = map(int, strategy.resolution.split("x"))
    except ValueError:
        return [], f"Résolution invalide: {strategy.resolution}"

    # Base command avec taskset pour CPU pinning
    cmd = ["taskset", "-c", strategy.pinning, "ffmpeg", "-y", "-hide_banner"]

    # Mode -progress pour suivi temps réel
    cmd.extend(["-progress", "pipe:2", "-stats_period", "2"])

    # =========================================================================
    # GPU_FULL: Full hardware decode + encode
    # =========================================================================
    if strategy.name == "GPU_FULL":
        cmd.extend([
            "-init_hw_device", f"vaapi=va:{VAAPI_DEVICE}",
            "-hwaccel", "vaapi",
            "-hwaccel_device", "va",
            "-hwaccel_output_format", "vaapi",
            "-i", source_path,
            "-vf", f"scale_vaapi=w={width}:h={height}:format=p010",
            "-c:v", "hevc_vaapi",
            "-profile:v", strategy.profile,
            "-global_quality", str(strategy.quality),
            "-g", "60",  # GOP 2 keyframes/seconde (optimisé 2026-01-11)
            "-low_power", "1",  # Mode économie d'énergie (aucun impact vitesse)
        ])

    # =========================================================================
    # HYBRID: CPU decode + GPU encode via hwupload
    # =========================================================================
    elif strategy.name == "HYBRID":
        cmd.extend([
            "-init_hw_device", f"vaapi=va:{VAAPI_DEVICE}",
            "-i", source_path,
            "-vf", f"scale={width}:{height},format=p010le,hwupload",
            "-c:v", "hevc_vaapi",
            "-profile:v", strategy.profile,
            "-global_quality", str(strategy.quality),
            "-g", "60",  # GOP optimisé (2026-01-11)
        ])

    # =========================================================================
    # CPU_ULTRAFAST: Full software
    # =========================================================================
    elif strategy.name == "CPU_ULTRAFAST":
        cmd.extend([
            "-i", source_path,
            "-vf", f"scale={width}:{height},format=yuv420p",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", str(strategy.quality),
            "-tune", "fastdecode",
            "-profile:v", strategy.profile,
        ])

    else:
        return [], f"Stratégie inconnue: {strategy.name}"

    # Options communes
    cmd.extend([
        "-c:a", "copy",              # Copie audio sans réencodage
        "-map", "0:v:0",             # Premier flux vidéo
        "-map", "0:a?",              # Tous flux audio (optionnel)
        "-map_metadata", "0",        # Préserve métadonnées
        "-movflags", "+faststart+write_colr",
    ])

    # Output
    cmd.append(output_path)

    return cmd, None


def generate_proxy_v4(
    source_path: str,
    output_path: str,
    pipeline_type: str,
    duration_seconds: Optional[float],
    api: Optional['PrepAPIClient'] = None,
    task_id: Optional[str] = None,
    rush_id: Optional[str] = None,
    current_filename: Optional[str] = None,
    source_duration_ms: int = 0
) -> Tuple[bool, Optional[str], Optional[int], str, str, int]:
    """
    Génère un proxy avec fallback cascade v4.0.

    Tente d'abord la stratégie recommandée selon pipeline_type,
    puis fallback automatique vers les stratégies suivantes si échec.

    Args:
        source_path: Chemin source
        output_path: Chemin de sortie
        pipeline_type: 'GPU' ou 'HYBRID' (recommandation initiale)
        duration_seconds: Durée fichier pour timeout adaptatif
        api, task_id, rush_id, current_filename, source_duration_ms: Pour heartbeats

    Returns:
        (success, error, duration_ms, strategy_used, quality_level, fallback_count)
    """
    global _current_ffmpeg_process, _current_output_path, _current_task_id, _task_killed

    if not os.path.exists(source_path):
        return False, f"Source non trouvée: {source_path}", None, "NONE", "NONE", 0

    # Créer le dossier de destination (permissions ouvertes pour SMB)
    output_dir = os.path.dirname(output_path)
    makedirs_open(output_dir)

    # Déterminer l'ordre de fallback selon pipeline_type
    if pipeline_type == "HYBRID":
        # Commencer par HYBRID (codec non supporté GPU decode)
        strategies = [STRATEGY_HYBRID, STRATEGY_CPU_ULTRAFAST]
    else:
        # Commencer par GPU_FULL (cas standard)
        strategies = FALLBACK_ORDER

    fallback_count = 0
    last_error = None

    for strategy in strategies:
        # Calculer timeout adaptatif basé sur la durée du fichier
        if duration_seconds and duration_seconds > 0:
            timeout = max(
                int(duration_seconds * strategy.timeout_factor),
                TIMEOUT_MINIMUM
            )
        else:
            timeout = FFMPEG_TIMEOUT  # Fallback sur timeout global

        logger.info(
            f"v4.0 [{strategy.name}] {os.path.basename(source_path)} "
            f"→ {strategy.resolution} {strategy.codec} q{strategy.quality} "
            f"(pinning: {strategy.pinning}, timeout: {timeout}s)"
        )

        # Construire la commande
        cmd, cmd_error = build_ffmpeg_command_v4(source_path, output_path, strategy)
        if cmd_error:
            logger.error(f"Erreur build commande: {cmd_error}")
            last_error = cmd_error
            fallback_count += 1
            continue

        logger.debug(f"Commande: {' '.join(cmd)}")

        # Enregistrer la progression
        progress = register_progress(rush_id or os.path.basename(source_path))

        start_time = time.time()
        stop_reader = threading.Event()
        reader_thread = None

        try:
            # Lancer FFmpeg avec taskset (déjà inclus dans cmd)
            # v4.1: start_new_session=True pour créer un process group dédié
            # Permet de pause/kill tous les processus enfants (GPU encoder, etc.)
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )

            # Thread de lecture de la progression
            if source_duration_ms > 0:
                reader_thread = threading.Thread(
                    target=ffmpeg_stderr_reader,
                    args=(process.stderr, progress, source_duration_ms, stop_reader),
                    daemon=True
                )
                reader_thread.start()

            # Variables globales pour contrôle externe
            _current_ffmpeg_process = process
            _current_output_path = output_path
            _current_task_id = task_id

            # v4.0.1: Boucle non-bloquante avec heartbeats (fix heartbeat manquants)
            CHECK_INTERVAL = 0.5  # Vérifier toutes les 0.5s
            HEARTBEAT_INTERVAL = 10  # Heartbeat toutes les 10s
            last_heartbeat_time = time.time()
            is_paused = False
            return_code = None

            while True:
                # Vérifier si le process est terminé (non-bloquant)
                return_code = process.poll()
                if return_code is not None:
                    break

                now = time.time()

                # Envoyer heartbeat périodiquement pendant l'encodage
                if api and (now - last_heartbeat_time) >= HEARTBEAT_INTERVAL:
                    aggregated = get_aggregated_progress()
                    heartbeat_response = api.worker_heartbeat_v2(
                        worker_id=WORKER_ID,
                        current_task_id=task_id,
                        current_file=current_filename or os.path.basename(source_path),
                        encoding_speed=aggregated["speed"] if aggregated else 0,
                        encoding_percent=aggregated["percent"] if aggregated else 0,
                        encoding_eta=int(aggregated["eta_seconds"]) if aggregated else 0,
                        ffmpeg_pid=process.pid,
                    ) or {}
                    last_heartbeat_time = now

                    # Gestion PAUSE/RESUME/KILL
                    # v4.1: Utiliser os.killpg() pour affecter tout le process group
                    # (FFmpeg + encodeurs GPU enfants)
                    command = heartbeat_response.get("task_command")
                    if command:
                        pgid = os.getpgid(process.pid)
                        if command == "PAUSE" and not is_paused:
                            logger.info(f"PAUSE reçu - SIGSTOP envoyé au process group (pgid={pgid})")
                            os.killpg(pgid, signal.SIGSTOP)
                            is_paused = True
                        elif command == "RESUME" and is_paused:
                            logger.info(f"RESUME reçu - SIGCONT envoyé au process group (pgid={pgid})")
                            os.killpg(pgid, signal.SIGCONT)
                            is_paused = False
                        elif command == "KILL":
                            logger.warning("KILL reçu - arrêt de FFmpeg")
                            stop_reader.set()
                            os.killpg(pgid, signal.SIGTERM)
                            try:
                                process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                os.killpg(pgid, signal.SIGKILL)
                            if os.path.exists(output_path):
                                os.remove(output_path)
                            _current_ffmpeg_process = None
                            unregister_progress(rush_id or os.path.basename(source_path))
                            return False, "KILLED_BY_USER", None, "NONE", "NONE", fallback_count

                # Timeout adaptatif
                if not is_paused and (now - start_time) > timeout:
                    logger.error(f"FFmpeg timeout ({timeout}s) pour {strategy.name}")
                    stop_reader.set()
                    process.kill()
                    process.wait()
                    last_error = f"Timeout {timeout}s ({strategy.name})"
                    _current_ffmpeg_process = None
                    unregister_progress(rush_id or os.path.basename(source_path))
                    fallback_count += 1
                    break  # Sortir de la boucle pour fallback

                time.sleep(CHECK_INTERVAL)

            # Si timeout, passer à la stratégie suivante
            if return_code is None:
                continue

            # Arrêter le reader
            stop_reader.set()
            if reader_thread and reader_thread.is_alive():
                reader_thread.join(timeout=2)

            # Vérifier le code de retour
            if return_code == 0:
                # Succès !
                duration_ms = int((time.time() - start_time) * 1000)

                # Vérifier que le fichier existe et a une taille > 0
                if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                    logger.info(
                        f"v4.0 [{strategy.name}] SUCCESS: {os.path.basename(output_path)} "
                        f"({duration_ms}ms, fallbacks: {fallback_count})"
                    )
                    return (
                        True,
                        None,
                        duration_ms,
                        strategy.name,
                        strategy.quality_level,
                        fallback_count
                    )
                else:
                    last_error = f"Fichier de sortie invalide ({strategy.name})"
                    logger.error(last_error)
            else:
                # FFmpeg a échoué
                error_lines = progress.last_error_lines[-3:] if progress.last_error_lines else []
                last_error = f"FFmpeg code {return_code}: {' | '.join(error_lines)}"
                logger.warning(f"v4.0 [{strategy.name}] FAIL: {last_error}")

        except Exception as e:
            last_error = f"Exception ({strategy.name}): {str(e)}"
            logger.error(last_error)

        finally:
            stop_reader.set()
            unregister_progress(rush_id or os.path.basename(source_path))
            _current_ffmpeg_process = None

            # NOTE: Ne PAS supprimer le fichier ici !
            # Le return (True, ...) dans le bloc try court-circuite le finally,
            # mais le finally s'exécute AVANT le return effectif.
            # Le cleanup des fichiers partiels se fait uniquement en cas d'échec,
            # via la logique de fallback ci-dessous.

        # Fallback vers la stratégie suivante - nettoyer le fichier partiel
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
                logger.debug(f"Fichier partiel supprimé: {output_path}")
            except Exception:
                pass

        fallback_count += 1
        logger.info(f"v4.0 Fallback → stratégie suivante ({fallback_count})")

    # Toutes les stratégies ont échoué
    logger.error(f"v4.0 ÉCHEC TOTAL après {fallback_count} tentatives: {last_error}")
    return (
        False,
        f"Échec après {fallback_count} tentatives: {last_error}",
        None,
        "NONE",
        "NONE",
        fallback_count
    )


# =============================================================================
# Proxy Generator
# =============================================================================

def get_proxy_output_path(
    source_path: str,
    nas_root: str,
    config: ProxyConfig
) -> str:
    """
    Calcule le chemin de sortie du proxy.

    Transformation: RUSHES -> PROXIES en conservant toute la structure.

    Exemple:
        source: /app/mnt_data/PROJECT/RUSHES/2025-12-06/TOM/task/file.MP4
        proxy:  /app/mnt_data/PROJECT/PROXIES/2025-12-06/TOM/task/file_Proxy.mov
    """
    source = Path(source_path)
    parts = list(source.parts)

    # Chercher "RUSHES" dans le chemin (insensible à la casse)
    rushes_idx = None
    for i, part in enumerate(parts):
        if part.upper() == "RUSHES":
            rushes_idx = i
            break

    if rushes_idx is not None:
        parts[rushes_idx] = "PROXIES"
        proxy_dir = Path(*parts[:-1])
    else:
        proxy_dir = Path(nas_root) / "PROXIES"

    stem = source.stem
    new_name = f"{stem}{config.suffix}.{config.container}"

    return str(proxy_dir / new_name)


# =============================================================================
# DEPRECATED: Fonction legacy v3.x - Remplacée par generate_proxy_v4()
# Conservée pour référence et rollback si nécessaire
# =============================================================================
def generate_proxy(
    source_path: str,
    output_path: str,
    config: ProxyConfig,
    api: Optional['PrepAPIClient'] = None,
    task_id: Optional[str] = None,
    rush_id: Optional[str] = None,
    current_filename: Optional[str] = None,
    source_duration_ms: int = 0
) -> Tuple[bool, Optional[str], Optional[int]]:
    """DEPRECATED: Utilisez generate_proxy_v4() à la place.
    Génère un proxy avec FFmpeg avec suivi de progression en temps réel.

    Supporte les commandes:
    - PAUSE: SIGSTOP pour geler FFmpeg (reprise possible)
    - RESUME: SIGCONT pour reprendre
    - KILL: SIGTERM pour arrêter la tâche

    La progression est capturée via -progress pipe:2 et envoyée
    avec les heartbeats toutes les 10 secondes.

    # =========================================================================
    # PROFILS FFMPEG CONFIGURABLES (v2.1)
    # =========================================================================
    # Les paramètres d'encodage sont maintenant chargés depuis:
    # - shared/config/ffmpeg_profiles.yaml (définition des profils)
    # - API /api/v2/ffmpeg/profile (profil actif sélectionné par l'utilisateur)
    #
    # Profils disponibles:
    # - ultrafast_test: 360p ultra-rapide (tests)
    # - dev_current: 540p (référence Synology, ~3.3x temps réel)
    # - standard_720p: 720p qualité correcte
    # - high_quality: 720p haute qualité (lent)
    # - production_qsv: 720p HEVC QSV (serveur Orico avec Intel GPU)
    # - production_h264_qsv: 720p H264 QSV (alternative)
    #
    # La commande FFmpeg est construite dynamiquement par build_ffmpeg_command()
    # =========================================================================

    Args:
        source_path: Chemin du fichier source
        output_path: Chemin du fichier de sortie
        config: Configuration proxy
        api: Client API pour heartbeats et commandes
        task_id: ID de la tâche
        rush_id: ID du rush (pour progression)
        current_filename: Nom du fichier en cours
        source_duration_ms: Durée du fichier source en ms (pour calcul %)

    Returns:
        (success, error_message, duration_ms)
    """
    global _current_ffmpeg_process, _current_output_path, _current_task_id, _task_killed

    if not os.path.exists(source_path):
        return False, f"Source non trouvée: {source_path}", None

    # Créer le dossier de destination (permissions ouvertes pour SMB)
    output_dir = os.path.dirname(output_path)
    makedirs_open(output_dir)

    start_time = time.time()

    # Construire la commande FFmpeg selon le profil actif
    cmd, cmd_error = build_ffmpeg_command(source_path, output_path, config)
    if cmd_error:
        return False, cmd_error, None

    # Log du profil utilisé et de la commande
    logger.info(
        f"FFmpeg [{config.profile_id}]: {os.path.basename(source_path)} "
        f"-> {os.path.basename(output_path)} "
        f"({config.codec}, {config.resolution}, q{config.quality})"
    )
    logger.debug(f"Commande: {' '.join(cmd)}")

    # Enregistrer la progression dans le dictionnaire global (multi-thread safe)
    # L'objet progress est référencé par rush_id pour permettre le tracking parallèle
    progress = register_progress(rush_id)

    # Event pour arrêter le thread de lecture
    stop_reader = threading.Event()
    reader_thread = None

    try:
        # Utiliser Popen avec capture de stderr pour la progression
        # v4.1: start_new_session=True pour créer un process group dédié
        # Permet de pause/kill tous les processus enfants (GPU encoder, etc.)
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,  # Capturer stderr pour -progress
            start_new_session=True,
        )

        # Démarrer le thread de lecture de la progression
        if source_duration_ms > 0:
            reader_thread = threading.Thread(
                target=ffmpeg_stderr_reader,
                args=(process.stderr, progress, source_duration_ms, stop_reader),
                daemon=True
            )
            reader_thread.start()

        # Stocker dans les variables globales pour contrôle externe
        _current_ffmpeg_process = process
        _current_output_path = output_path
        _current_task_id = task_id

        # Vérifier les commandes toutes les 0.5s
        CHECK_INTERVAL = 0.5
        HEARTBEAT_INTERVAL = 10  # Envoyer heartbeat toutes les 10s pendant FFmpeg
        is_paused = False
        last_heartbeat_time = time.time()

        while True:
            # Vérifier si le process est terminé (non-bloquant)
            return_code = process.poll()

            if return_code is not None:
                # Process terminé
                break

            # Envoyer heartbeat périodiquement pendant l'encodage
            # CRITIQUE: Sans ça, le dashboard affiche "Worker Inactif" après 30s
            # Le heartbeat envoie aussi le PID FFmpeg pour permettre le contrôle
            now = time.time()
            heartbeat_response = None
            if api and (now - last_heartbeat_time) >= HEARTBEAT_INTERVAL:
                # Construire les données de progression AGRÉGÉES
                # En mode parallèle, on agrège les progressions de tous les fichiers actifs:
                # - speed: SOMME des vitesses (throughput cumulatif)
                # - percent: MOYENNE des % (indicateur batch)
                # - eta: MAX des ETA (temps jusqu'à fin du plus lent)
                aggregated = get_aggregated_progress()

                # Utiliser le heartbeat v2 avec le PID FFmpeg
                # Fix #4: Protection contre None si API indisponible
                heartbeat_response = api.worker_heartbeat_v2(
                    worker_id=WORKER_ID,
                    current_task_id=task_id,
                    current_file=current_filename or os.path.basename(source_path),
                    encoding_speed=aggregated["speed"] if aggregated else 0,
                    encoding_percent=aggregated["percent"] if aggregated else 0,
                    encoding_eta=int(aggregated["eta_seconds"]) if aggregated else 0,
                    ffmpeg_pid=process.pid,  # Envoyer le PID FFmpeg
                ) or {}
                last_heartbeat_time = now

                # Log de progression (debug) avec info multi-fichiers
                if aggregated:
                    logger.debug(
                        f"Progress: {aggregated['percent']}% "
                        f"ETA: {aggregated['eta_seconds']}s "
                        f"Speed: {aggregated['speed']}x "
                        f"(files: {aggregated['active_files']})"
                    )

            # Vérifier si une commande est en attente (via la réponse du heartbeat)
            # v4.1: Utiliser os.killpg() pour affecter tout le process group
            # (FFmpeg + encodeurs GPU enfants)
            if heartbeat_response:
                command = heartbeat_response.get("task_command")
                if command:
                    pgid = os.getpgid(process.pid)
                    if command == "PAUSE" and not is_paused:
                        logger.info(f"PAUSE reçu - SIGSTOP envoyé au process group (pgid={pgid})")
                        os.killpg(pgid, signal.SIGSTOP)
                        is_paused = True

                    elif command == "RESUME" and is_paused:
                        logger.info(f"RESUME reçu - SIGCONT envoyé au process group (pgid={pgid})")
                        os.killpg(pgid, signal.SIGCONT)
                        is_paused = False

                    elif command == "KILL":
                        logger.warning("KILL reçu - arrêt de FFmpeg et de la tâche")
                        stop_reader.set()  # Arrêter le thread de lecture
                        os.killpg(pgid, signal.SIGTERM)
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            os.killpg(pgid, signal.SIGKILL)
                        # Nettoyer le fichier partiel
                        if os.path.exists(output_path):
                            os.remove(output_path)
                            logger.info(f"Fichier partiel supprimé: {output_path}")
                        # Marquer la tâche comme killed pour arrêter la boucle
                        _task_killed = True
                        _current_ffmpeg_process = None
                        unregister_progress(rush_id)
                        return False, "KILLED_BY_USER", None

            time.sleep(CHECK_INTERVAL)

            # Timeout global configurable via FFMPEG_TIMEOUT (v3.2.1)
            now = time.time()
            if not is_paused and (now - start_time) > FFMPEG_TIMEOUT:
                stop_reader.set()
                process.kill()
                process.wait()  # Nettoyer le processus zombie (v3.2.1)
                _current_ffmpeg_process = None
                unregister_progress(rush_id)
                return False, f"Timeout FFmpeg ({FFMPEG_TIMEOUT}s)", None

        # Arrêter le thread de lecture
        stop_reader.set()
        if reader_thread and reader_thread.is_alive():
            reader_thread.join(timeout=2)

        # Capturer les lignes d'erreur avant de nettoyer
        error_details = []
        if progress and progress.last_error_lines:
            error_details = progress.last_error_lines.copy()

        # Nettoyer les variables globales
        _current_ffmpeg_process = None
        _current_output_path = None
        unregister_progress(rush_id)  # Retirer ce fichier des progressions actives

        duration_ms = int((time.time() - start_time) * 1000)

        if return_code == 0:
            if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                logger.info(f"Proxy créé: {output_path} ({duration_ms}ms)")
                return True, None, duration_ms
            else:
                return False, "Fichier de sortie vide ou absent", duration_ms
        else:
            # Construire un message d'erreur détaillé
            error_msg = f"FFmpeg erreur (code {return_code})"
            if error_details:
                # Ajouter les détails de l'erreur (max 200 chars pour éviter trop long)
                details_str = " | ".join(error_details)
                if len(details_str) > 200:
                    details_str = details_str[:197] + "..."
                error_msg = f"{error_msg}: {details_str}"
            return False, error_msg, duration_ms

    except subprocess.TimeoutExpired:
        stop_reader.set()
        # v3.3.2: Fermer stderr pour débloquer le reader thread
        if process and process.stderr:
            try:
                process.stderr.close()
            except Exception:
                pass
        # v3.3.1: Cleanup - tuer le processus FFmpeg pour éviter les zombies
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        _current_ffmpeg_process = None
        unregister_progress(rush_id)
        return False, "Timeout FFmpeg", None
    except Exception as e:
        stop_reader.set()
        # v3.3.2: Fermer stderr pour débloquer le reader thread
        if process and process.stderr:
            try:
                process.stderr.close()
            except Exception:
                pass
        # v3.3.1: Cleanup - tuer le processus FFmpeg pour éviter les zombies
        if process and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=5)
            except Exception:
                try:
                    process.kill()
                    process.wait()
                except Exception:
                    pass  # Process déjà terminé
        _current_ffmpeg_process = None
        unregister_progress(rush_id)
        return False, str(e), None


def copy_proxy(
    source_proxy_path: str,
    target_proxy_path: str
) -> Tuple[bool, Optional[str], Optional[int]]:
    """
    Copie un proxy existant pour un fichier doublon.

    Cette fonction est utilisée quand un fichier est identifié comme doublon
    (même deep_hash qu'un fichier existant) et qu'un proxy existe déjà.
    Au lieu de régénérer le proxy (coûteux en CPU), on le copie simplement.

    Returns:
        (success, error_message, duration_ms)
    """
    # Transformer le chemin API en chemin worker
    source_path = transform_path_for_worker(source_proxy_path)

    if not os.path.exists(source_path):
        return False, f"Proxy source non trouvé: {source_path}", None

    # Créer le dossier de destination (permissions ouvertes pour SMB)
    target_dir = os.path.dirname(target_proxy_path)
    makedirs_open(target_dir)

    start_time = time.time()

    try:
        shutil.copy2(source_path, target_proxy_path)
        duration_ms = int((time.time() - start_time) * 1000)

        if os.path.exists(target_proxy_path):
            logger.info(f"Proxy copié: {os.path.basename(target_proxy_path)} ({duration_ms}ms)")
            return True, None, duration_ms
        else:
            return False, "Fichier copié introuvable", duration_ms

    except Exception as e:
        return False, f"Erreur copie: {e}", None


def transform_path_for_worker(path: str) -> str:
    """
    Transforme un chemin de l'API vers le montage du worker.

    L'API utilise /nas/ comme préfixe (hérité de Brique 1)
    Le worker utilise /app/mnt_data/ comme point de montage
    """
    NAS_MOUNT_API = "/nas/"
    NAS_MOUNT_WORKER = NAS_ROOT + "/"

    if path.startswith(NAS_MOUNT_API):
        return path.replace(NAS_MOUNT_API, NAS_MOUNT_WORKER, 1)
    return path


# =============================================================================
# v4.3.0: Remux Master au lieu de Transcoder
# =============================================================================

def should_remux_instead_of_transcode(
    width: Optional[int],
    height: Optional[int],
    bitrate: Optional[int]
) -> bool:
    """
    Décide si on doit remuxer le master au lieu de transcoder.

    v4.3.0: Règle "Proxy si nécessaire"
    - Si résolution master <= 1080p (height <= 1080)
    - ET bitrate <= 25 Mbps (25_000_000 bps)
    → Remuxer au lieu de transcoder (beaucoup plus rapide, fichier plus petit)

    Cas d'usage: Vidéos téléphone 720p déjà très compressées.
    Transcoder génèrerait un proxy PLUS GROS que le master.

    Args:
        width: Largeur en pixels (peut être None)
        height: Hauteur en pixels (peut être None)
        bitrate: Bitrate en bits/seconde (peut être None ou 0)

    Returns:
        True si remux recommandé, False si transcodage nécessaire
    """
    # Si pas de métadonnées de résolution, on ne peut pas décider → transcoder
    if height is None or height <= 0:
        return False

    # Vérifier résolution (seuil: 1080p)
    if height > 1080:
        return False  # Master trop haute résolution, transcodage nécessaire

    # Vérifier bitrate si disponible (seuil: 25 Mbps)
    # Si bitrate non disponible (None ou 0), on se base uniquement sur la résolution
    if bitrate and bitrate > 25_000_000:
        return False  # Master trop haut bitrate, transcodage nécessaire

    # ✅ Conditions satisfaites: remux au lieu de transcoder
    return True


def remux_to_proxy(
    source_path: str,
    output_path: str,
    rush_id: str
) -> Tuple[bool, Optional[str], Optional[int]]:
    """
    Remux le fichier source vers le container .mov sans ré-encoder.

    v4.3.0: Pour les masters <= 1080p à faible bitrate, copier les streams
    audio/vidéo sans transcodage. Beaucoup plus rapide (~200ms vs plusieurs secondes)
    et le fichier résultant sera de taille similaire au master.

    Commande: ffmpeg -i source.mp4 -c:v copy -c:a copy -y output_Proxy.mov

    Args:
        source_path: Chemin absolu du fichier source (master)
        output_path: Chemin absolu de destination (_Proxy.mov)
        rush_id: ID du rush pour le logging

    Returns:
        (success, error_message, duration_ms)
    """
    # Créer le dossier de destination (permissions ouvertes pour SMB)
    target_dir = os.path.dirname(output_path)
    makedirs_open(target_dir)

    start_time = time.time()

    # Construire la commande FFmpeg (remux sans ré-encodage)
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "warning",
        "-i", source_path,
        "-c:v", "copy",      # Copier le stream vidéo sans ré-encoder
        "-c:a", "copy",      # Copier le stream audio sans ré-encoder
        "-map", "0:v?",      # Mapper tous les streams vidéo (? = optionnel)
        "-map", "0:a?",      # Mapper tous les streams audio (? = optionnel)
        "-y",                # Écraser si existe
        output_path
    ]

    try:
        logger.info(f"[{rush_id}] 📋 REMUX: {os.path.basename(source_path)} → {os.path.basename(output_path)}")

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60  # 60 secondes max pour un remux (devrait prendre < 1s)
        )

        duration_ms = int((time.time() - start_time) * 1000)

        if result.returncode != 0:
            error_msg = result.stderr.strip() if result.stderr else "FFmpeg remux failed"
            logger.error(f"[{rush_id}] Remux échoué: {error_msg}")
            return False, error_msg, duration_ms

        # Vérifier que le fichier a été créé
        if os.path.exists(output_path):
            output_size = os.path.getsize(output_path)
            logger.info(
                f"[{rush_id}] ✓ REMUX OK: {os.path.basename(output_path)} "
                f"({output_size:,} bytes, {duration_ms}ms)"
            )
            return True, None, duration_ms
        else:
            return False, "Fichier remux introuvable après FFmpeg", duration_ms

    except subprocess.TimeoutExpired:
        logger.error(f"[{rush_id}] Remux timeout (60s)")
        return False, "Remux timeout (60s)", None

    except Exception as e:
        logger.error(f"[{rush_id}] Erreur remux: {e}")
        return False, f"Erreur remux: {e}", None


# =============================================================================
# Process Rush
# =============================================================================

def process_rush(
    api: PrepAPIClient,
    rush: Dict[str, Any],
    config: ProxyConfig
) -> Tuple[bool, bool]:
    """
    Traite un rush: génère ou copie son proxy.

    Logique de déduplication (v3.3.0):
    1. Calculer le deep_hash du fichier source (~100ms sur SSD)
    2. Vérifier le cache de déduplication via API
    3. Si proxy existe pour ce hash -> COPIER le proxy (~50ms)
    4. Sinon -> GÉNÉRER le proxy puis l'ajouter au cache

    Returns:
        Tuple[bool, bool]: (success, task_killed)
        - success: True si proxy généré/copié avec succès
        - task_killed: True si la tâche a été killed (arrêter le traitement)
    """
    global _task_killed
    # NOTE: Ne PAS reset _task_killed ici - le reset se fait dans process_task_rushes()
    # après lecture de la valeur pour éviter la race condition

    rush_id = rush["id"]
    task_id = rush["task_id"]
    filename = rush["filename"]
    # Durée source pour calcul de progression (peut être None/0)
    source_duration_ms = rush.get("duration_ms", 0) or 0
    source_size = rush.get("file_size", 0) or 0

    # Calculer le chemin source
    source_path = transform_path_for_worker(rush["source_path"])

    # ==========================================================================
    # ÉTAPE 1: Calculer le deep_hash du fichier source
    # ==========================================================================
    logger.info(f"Traitement: {filename} - calcul du hash...")

    source_hash = compute_deep_hash(source_path)
    if not source_hash:
        logger.warning(f"Impossible de calculer le hash pour {filename}")
        # Continuer sans déduplication
    else:
        logger.debug(f"Hash calculé: {source_hash[:16]}... pour {filename}")

    # Marquer comme en cours
    api.update_rush_proxy_status(rush_id, "PROCESSING")

    # Calculer le chemin de sortie
    output_path = get_proxy_output_path(source_path, NAS_ROOT, config)

    # ==========================================================================
    # ÉTAPE 1.5: Vérifier si le proxy existe déjà physiquement (SKIP)
    # ==========================================================================
    if os.path.exists(output_path):
        proxy_size = os.path.getsize(output_path)
        # Proxy valide si > 500 KB (évite fichiers vides/corrompus)
        if proxy_size > 500_000:
            logger.info(f"✓ SKIP: Proxy existe déjà ({proxy_size:,} bytes): {filename}")
            proxy_path_for_api = output_path.replace(NAS_ROOT, "/nas")

            # Créer l'entrée proxy avec type "skipped"
            proxy_id = api.create_proxy_entry(
                rush_id=rush_id,
                proxy_path=proxy_path_for_api,
                proxy_size=proxy_size,
                generation_type="skipped",
                generation_duration_ms=0,
                worker_id=WORKER_ID,  # v4.0
            )

            api.update_rush_proxy_status(rush_id, "SKIPPED", proxy_id=proxy_id)
            api.check_task_completion(task_id)
            return True, False  # Succès, pas killed
        else:
            logger.warning(f"Proxy existant trop petit ({proxy_size} bytes), régénération: {filename}")

    # ==========================================================================
    # ÉTAPE 2: Vérifier le cache de déduplication
    # ==========================================================================
    if source_hash:
        existing_proxy = api.check_dedup(source_hash)
        if existing_proxy and existing_proxy.get("proxy_path"):
            logger.info(f"DEDUP HIT: {filename} -> copie depuis cache")

            # Copier le proxy existant
            success, error, copy_duration_ms = copy_proxy(
                existing_proxy["proxy_path"],
                output_path
            )

            if success:
                proxy_size = os.path.getsize(output_path)
                proxy_path_for_api = output_path.replace(NAS_ROOT, "/nas")

                proxy_id = api.create_proxy_entry(
                    rush_id=rush_id,
                    proxy_path=proxy_path_for_api,
                    proxy_size=proxy_size,
                    generation_type="copied",
                    copied_from_proxy_id=existing_proxy.get("proxy_id"),
                    generation_duration_ms=copy_duration_ms,
                    worker_id=WORKER_ID,  # v4.0
                )

                api.update_rush_proxy_status(rush_id, "COPIED", proxy_id=proxy_id)
                logger.info(f"OK COPIÉ (dedup): {filename} ({copy_duration_ms}ms)")
                api.check_task_completion(task_id)
                return True, False
            else:
                logger.warning(f"Copie échouée pour {filename}: {error} - fallback génération")
                # Fallback: générer le proxy

    # ==========================================================================
    # ÉTAPE 2.5: v4.3.0 - Remux master si <= 1080p et faible bitrate
    # ==========================================================================
    # Si le master est déjà assez petit (720p téléphone par exemple),
    # pas besoin de transcoder - on remux juste vers .mov (beaucoup plus rapide)
    width = rush.get("width")
    height = rush.get("height")
    bitrate = rush.get("bitrate")

    if should_remux_instead_of_transcode(width, height, bitrate):
        bitrate_mbps = (bitrate / 1_000_000) if bitrate else 0
        logger.info(
            f"📋 REMUX RULE: {filename} ({width}x{height}, "
            f"bitrate={bitrate_mbps:.1f} Mbps) <= 1080p - remux au lieu de transcoder"
        )

        success, error, remux_duration_ms = remux_to_proxy(
            source_path=source_path,
            output_path=output_path,
            rush_id=rush_id
        )

        if success:
            proxy_size = os.path.getsize(output_path)
            proxy_path_for_api = output_path.replace(NAS_ROOT, "/nas")

            proxy_id = api.create_proxy_entry(
                rush_id=rush_id,
                proxy_path=proxy_path_for_api,
                proxy_size=proxy_size,
                generation_type="remuxed",  # Nouveau type pour traçabilité
                generation_duration_ms=remux_duration_ms,
                worker_id=WORKER_ID,
            )

            api.update_rush_proxy_status(rush_id, "REMUXED", proxy_id=proxy_id)
            logger.info(f"✓ OK REMUXÉ: {filename} ({remux_duration_ms}ms)")
            api.check_task_completion(task_id)
            return True, False
        else:
            logger.warning(f"Remux échoué pour {filename}: {error} - fallback génération")
            # Fallback: générer le proxy normalement

    # ==========================================================================
    # ÉTAPE 3: Générer le proxy v4.0 (avec fallback cascade et CPU pinning)
    # ==========================================================================
    # v4.0: Classification codec → pipeline_type pour choisir la stratégie
    codec_name = rush.get("codec_name")
    pipeline_type = classify_codec_to_pipeline(codec_name)
    duration_seconds = (source_duration_ms / 1000.0) if source_duration_ms else None

    logger.info(
        f"Génération proxy v4.0: {filename} "
        f"(codec={codec_name}, pipeline={pipeline_type}, duration={source_duration_ms}ms)"
    )

    # v4.0: Utiliser generate_proxy_v4 avec fallback cascade
    success, error, gen_duration_ms, strategy_used, quality_level, fallback_count = generate_proxy_v4(
        source_path=source_path,
        output_path=output_path,
        pipeline_type=pipeline_type,
        duration_seconds=duration_seconds,
        api=api,
        task_id=task_id,
        rush_id=rush_id,
        current_filename=filename,
        source_duration_ms=source_duration_ms
    )

    if success:
        proxy_size = os.path.getsize(output_path)
        proxy_path_for_api = output_path.replace(NAS_ROOT, "/nas")

        # v4.0: Inclure les infos de stratégie dans l'entrée proxy
        proxy_id = api.create_proxy_entry(
            rush_id=rush_id,
            proxy_path=proxy_path_for_api,
            proxy_size=proxy_size,
            generation_type="generated",
            generation_duration_ms=gen_duration_ms,
            worker_id=WORKER_ID,  # v4.0
        )

        api.update_rush_proxy_status(rush_id, "SUCCESS", proxy_id=proxy_id)
        logger.info(
            f"OK GÉNÉRÉ [{strategy_used}]: {filename} "
            f"(quality={quality_level}, fallbacks={fallback_count})"
        )

        # ==========================================================================
        # ÉTAPE 4: Ajouter au cache de déduplication
        # ==========================================================================
        if source_hash and proxy_id:
            if api.add_to_dedup_cache(
                source_hash=source_hash,
                proxy_id=proxy_id,
                proxy_path=proxy_path_for_api,
                source_size=source_size,
                source_duration_ms=source_duration_ms
            ):
                logger.debug(f"Ajouté au cache dedup: {source_hash[:16]}...")
            else:
                logger.debug(f"Échec ajout cache dedup pour {filename} (non-bloquant)")

        # Vérifier si la tâche est complète
        api.check_task_completion(task_id)
        return True, False

    elif error == "KILLED_BY_USER":
        # Tâche tuée - mettre la tâche en erreur et arrêter
        api.update_rush_proxy_status(rush_id, "ERROR", error="Arrêté par l'utilisateur")
        api.update_task_status(task_id, "ERROR", "Arrêté par l'utilisateur")
        logger.info(f"TÂCHE TUÉE: {filename} - arrêt du traitement")
        return False, True  # task_killed = True

    else:
        api.update_rush_proxy_status(rush_id, "ERROR", error=error)
        logger.error(f"ERREUR {filename}: {error}")
        # Vérifier si la tâche est complète (même avec erreur)
        api.check_task_completion(task_id)
        return False, False


# =============================================================================
# Worker Loop - Architecture Multi-Workers v1.0
# =============================================================================
#
# NOUVEAU PATTERN (2025-12-12):
# - Chaque worker a un WORKER_ID unique (1, 2 ou 3)
# - Le worker réclame UNE TÂCHE COMPLÈTE (pas des fichiers)
# - Traite TOUS les fichiers de cette tâche avant de passer à la suivante
# - Plusieurs workers peuvent fonctionner en parallèle sur des tâches différentes
#
# AVANTAGES:
# - CPU constamment utilisé (pas de "staircase" pattern)
# - Pause par tâche possible (= pause d'un worker)
# - Priorités respectées (P0 avant P1, etc.)
# - Isolation: une erreur sur une tâche n'affecte pas les autres
# =============================================================================


def process_task_files(
    api: PrepAPIClient,
    task: Dict[str, Any],
    config: ProxyConfig,
    worker_id: int
) -> Tuple[int, int, bool]:
    """
    Traite tous les fichiers d'une tâche.

    v3.4.0: Utilise claim_file() en boucle pour respecter le tri SJF
    (Shortest Job First) - les fichiers les plus courts sont traités en premier.

    Args:
        api: Client API
        task: La tâche à traiter
        config: Configuration proxy
        worker_id: ID du worker

    Returns:
        Tuple[success_count, error_count, was_killed]
    """
    global _task_killed
    task_id = task["id"]
    success_count = 0
    error_count = 0
    was_killed = False

    # v3.4.0: Utiliser le count de la tâche pour la progression
    total_files = task.get("files_video_master", 0)

    if total_files == 0:
        logger.info(f"[W{worker_id}] Tâche {task_id}: aucun fichier à traiter")
        return 0, 0, False

    logger.info(f"[W{worker_id}] Tâche {task_id}: {total_files} fichier(s) à traiter")

    # v3.4.0: Boucle claim_file() pour tri SJF (fichiers courts en premier)
    idx = 0
    while True:
        # Réclamer le prochain fichier (trié par durée croissante côté API)
        claim_result = api.claim_file(task_id)

        if not claim_result:
            # Plus de fichiers à traiter
            break

        idx += 1
        file_data = claim_result.get("file", {})

        # Mapper le format API vers le format attendu par process_rush
        rush = {
            "id": str(file_data.get("id")),
            "task_id": str(task_id),
            "source_path": file_data.get("absolute_path"),
            "filename": file_data.get("filename"),
            "file_size": file_data.get("file_size", 0),
            "duration_ms": file_data.get("duration_ms"),
            "width": file_data.get("width"),
            "height": file_data.get("height"),
            "deep_hash": None,
            "is_duplicate": False,
            "codec_name": file_data.get("codec_name"),
        }

        filename = rush.get("filename", "unknown")

        # Heartbeat + vérification pause/disabled
        # Fix #4: Protection contre None si API indisponible
        state = api.worker_heartbeat_v2(
            worker_id=worker_id,
            current_task_id=task_id,
            current_file=filename,
        ) or {}

        # Si worker désactivé, arrêter et remettre la tâche en queue
        if not state.get("worker_enabled", False):
            logger.info(f"[W{worker_id}] Désactivé - libération de la tâche")
            return success_count, error_count, True

        # Si pause (individuelle ou globale), attendre
        while state.get("worker_paused") or state.get("global_pause"):
            logger.debug(f"[W{worker_id}] En pause, attente...")
            time.sleep(5)
            state = api.worker_heartbeat_v2(worker_id=worker_id, current_task_id=task_id) or {}
            # Revérifier si désactivé pendant la pause
            if not state.get("worker_enabled", False):
                return success_count, error_count, True

        # Vérifier commande KILL sur la tâche
        task_command = state.get("task_command")
        if task_command == "KILL":
            logger.warning(f"[W{worker_id}] KILL reçu - arrêt de la tâche")
            was_killed = True
            break

        logger.info(f"[W{worker_id}] [{idx}/{total_files}] {filename}")

        # Traiter le rush
        success, task_killed = process_rush(api, rush, config)

        if success:
            success_count += 1
        else:
            error_count += 1

        if task_killed:
            was_killed = True
            _task_killed = False  # Reset APRÈS lecture pour éviter race condition
            break

    # Reset final au cas où la boucle se termine normalement
    _task_killed = False

    return success_count, error_count, was_killed


def worker_loop():
    """
    Boucle principale du worker - Architecture Multi-Workers v1.0.

    Chaque worker:
    1. Envoie un heartbeat pour signaler sa présence
    2. Vérifie s'il est enabled et pas en pause
    3. Réclame atomiquement une tâche disponible (par priorité)
    4. Traite TOUS les fichiers de cette tâche
    5. Libère la tâche (COMPLETED, COMPLETED_WITH_ERRORS, ou ERROR)
    6. Recommence avec la tâche suivante
    """
    logger.info("=" * 60)
    logger.info(f"O-GMIT Prep Worker v3.0 - Multi-Workers Architecture")
    logger.info(f"WORKER_ID: {WORKER_ID}")
    logger.info(f"API: {PREP_API_URL}")
    logger.info(f"NAS: {NAS_ROOT}")
    logger.info(f"Poll interval: {POLL_INTERVAL}s")
    logger.info("=" * 60)

    api = PrepAPIClient(PREP_API_URL)

    # Attendre que l'API soit prête
    retry_count = 0
    while not api.health_check():
        retry_count += 1
        logger.warning(f"[W{WORKER_ID}] API non disponible, retry {retry_count}...")
        time.sleep(5)
        if retry_count > 60:
            logger.error(f"[W{WORKER_ID}] API non disponible après 5 minutes, arrêt")
            sys.exit(1)

    logger.info(f"[W{WORKER_ID}] API connectée")

    # v4.0.2: Récupérer le pinning CPU depuis la DB via l'API
    initial_state = api.worker_heartbeat_v2(worker_id=WORKER_ID) or {}
    db_pinning = initial_state.get("default_pinning")
    if db_pinning:
        # Mettre à jour les stratégies HYBRID et CPU avec le pinning de la DB
        STRATEGY_HYBRID.pinning = db_pinning
        STRATEGY_CPU_ULTRAFAST.pinning = db_pinning
        logger.info(f"[W{WORKER_ID}] CPU pinning configuré depuis DB: {db_pinning}")
    else:
        logger.info(f"[W{WORKER_ID}] CPU pinning par défaut: {DEFAULT_PINNING_HYBRID}")

    # Charger le profil FFmpeg
    config = load_proxy_config(api)
    logger.info(f"[W{WORKER_ID}] Config: {config.resolution}, codec={config.codec}, q{config.quality}")

    # État local
    last_state_log = 0  # Pour limiter les logs de standby

    # Boucle principale
    while True:
        try:
            # 1. Heartbeat - signaler présence et récupérer état
            # Fix #4: Protection contre None si API indisponible
            state = api.worker_heartbeat_v2(worker_id=WORKER_ID) or {}

            # 2. Vérifier si le worker est activé
            if not state.get("worker_enabled", False):
                # Worker désactivé - attendre silencieusement
                now = time.time()
                if now - last_state_log > 60:  # Log toutes les 60s max
                    logger.info(f"[W{WORKER_ID}] Désactivé - en attente d'activation")
                    last_state_log = now
                time.sleep(POLL_INTERVAL)
                continue

            # 3. Vérifier pause (individuelle ou globale)
            if state.get("worker_paused") or state.get("global_pause"):
                now = time.time()
                if now - last_state_log > 30:
                    pause_type = "globale" if state.get("global_pause") else "individuelle"
                    logger.info(f"[W{WORKER_ID}] Pause {pause_type} active - en attente")
                    last_state_log = now
                time.sleep(POLL_INTERVAL)
                continue

            # 4. Réclamer une tâche
            task = api.claim_task(WORKER_ID)

            if not task:
                # Pas de tâche disponible - standby
                now = time.time()
                if now - last_state_log > 60:
                    logger.debug(f"[W{WORKER_ID}] Standby - aucune tâche disponible")
                    last_state_log = now
                time.sleep(POLL_INTERVAL)
                continue

            # Reset du compteur de log (on a du travail)
            last_state_log = 0

            # 5. Traiter la tâche
            task_id = task["id"]
            priority = task.get("priority", 2)
            source = task.get("source_path", "unknown")

            logger.info(f"[W{WORKER_ID}] === TÂCHE RÉCLAMÉE: {task_id} (P{priority}) ===")
            logger.info(f"[W{WORKER_ID}] Source: {source}")

            # Recharger le profil FFmpeg (au cas où il a changé)
            config = load_proxy_config(api)

            # Traiter tous les fichiers de la tâche
            success_count, error_count, was_killed = process_task_files(
                api, task, config, WORKER_ID
            )

            # 6. Libérer la tâche avec le bon statut
            total = success_count + error_count

            if was_killed:
                # Tâche tuée par l'utilisateur ou worker désactivé
                new_status = "QUEUED" if not error_count else "ERROR"
                api.release_task(WORKER_ID, task_id, new_status)
                logger.info(f"[W{WORKER_ID}] Tâche libérée (killed) -> {new_status}")

            elif error_count == 0 and success_count > 0:
                # Tout OK
                api.release_task(WORKER_ID, task_id, "COMPLETED")
                logger.info(f"[W{WORKER_ID}] === TÂCHE TERMINÉE: {task_id} ({success_count}/{total} OK) ===")

            elif error_count > 0 and success_count > 0:
                # Partiellement OK
                api.release_task(WORKER_ID, task_id, "COMPLETED_WITH_ERRORS")
                logger.warning(f"[W{WORKER_ID}] === TÂCHE TERMINÉE AVEC ERREURS: {task_id} ({success_count}/{total} OK, {error_count} erreurs) ===")

            elif error_count > 0 and success_count == 0:
                # Tout en erreur
                api.release_task(WORKER_ID, task_id, "ERROR")
                logger.error(f"[W{WORKER_ID}] === TÂCHE EN ERREUR: {task_id} ({error_count} erreurs) ===")

            else:
                # Aucun fichier traité (tâche vide?)
                api.release_task(WORKER_ID, task_id, "COMPLETED")
                logger.info(f"[W{WORKER_ID}] === TÂCHE VIDE: {task_id} (aucun fichier) ===")

            # Petit délai avant de réclamer la prochaine tâche
            time.sleep(1)

        except KeyboardInterrupt:
            logger.info(f"[W{WORKER_ID}] Arrêt demandé (CTRL+C)")
            break
        except Exception as e:
            logger.error(f"[W{WORKER_ID}] Erreur worker: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(10)


# =============================================================================
# Ancienne boucle (legacy) - conservée pour compatibilité
# =============================================================================

def worker_loop_legacy():
    """Ancienne boucle principale du worker (batch pattern)."""
    logger.info("=" * 60)
    logger.info("O-GMIT Prep Worker v2 (LEGACY) démarré")
    logger.info(f"API: {PREP_API_URL}")
    logger.info(f"NAS: {NAS_ROOT}")
    logger.info(f"Poll interval: {POLL_INTERVAL}s")
    logger.info("=" * 60)

    api = PrepAPIClient(PREP_API_URL)

    retry_count = 0
    while not api.health_check():
        retry_count += 1
        logger.warning(f"API non disponible, retry {retry_count}...")
        time.sleep(5)
        if retry_count > 60:
            logger.error("API non disponible après 5 minutes, arrêt")
            sys.exit(1)

    logger.info("API connectée")
    config = load_proxy_config(api)
    logger.info(f"Config proxy: {config.resolution}, codec={config.codec}, quality={config.quality}")

    current_file = None
    paused_logged = False
    while True:
        try:
            hb_success, stop_requested = api.send_heartbeat(current_file)
            current_file = None

            if stop_requested:
                if not paused_logged:
                    logger.info("Worker en pause forcée - en attente de reprise...")
                    paused_logged = True
                time.sleep(POLL_INTERVAL)
                continue
            else:
                if paused_logged:
                    logger.info("Reprise du worker - sortie du mode pause")
                    paused_logged = False

            if api.is_queue_paused():
                logger.debug("Queue en pause, attente...")
                time.sleep(POLL_INTERVAL)
                continue

            queue = api.get_proxy_queue(limit=MAX_CONCURRENT)

            if queue:
                logger.info(f"{len(queue)} rush(es) en attente")
                for rush in queue:
                    _, stop_requested = api.send_heartbeat(current_file)
                    if stop_requested:
                        logger.info("Pause demandée - arrêt entre les rushes")
                        break
                    current_file = rush.get("filename", "unknown")
                    success, task_killed = process_rush(api, rush, config)
                    if task_killed:
                        logger.info("Tâche killed - arrêt du traitement")
                        break
                current_file = None
            else:
                logger.debug("Aucun proxy en attente")

            time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Arrêt demandé (CTRL+C)")
            break
        except Exception as e:
            logger.error(f"Erreur worker: {e}")
            time.sleep(10)


if __name__ == "__main__":
    # Utiliser la nouvelle architecture multi-workers par défaut
    # Pour revenir à l'ancien comportement: worker_loop_legacy()
    worker_loop()
