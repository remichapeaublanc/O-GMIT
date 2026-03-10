"""
O-GMIT Brique 2 - Proxy Generator
==================================
Génération de proxies vidéo avec FFmpeg.

Configuration: Voir /shared/config/settings.yaml section "prep.ffmpeg"
- Resolution: 1280x720
- Codec: HEVC (avec fallback CPU si QSV indisponible)
- Container: MOV
- Suffixe: _Proxy

Structure miroir OBLIGATOIRE pour Premiere Pro:
- Original: /PROJECT/RUSHES/2025-01-01/CAM_A/task/clip001.MP4
- Proxy:    /PROJECT/PROXIES/2025-01-01/CAM_A/task/clip001_Proxy.mov

La structure après RUSHES est reproduite identiquement dans PROXIES.
"""

import os
import subprocess
import logging
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass
from datetime import datetime

from config import get_prep_config

logger = logging.getLogger(__name__)


def makedirs_open(path: str, mode: int = 0o777) -> None:
    """Crée un dossier avec permissions ouvertes (777)."""
    if os.path.exists(path):
        try:
            os.chmod(path, mode)
        except Exception:
            pass
        return
    parts_to_create = []
    current = path
    while current and not os.path.exists(current):
        parts_to_create.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    for dir_path in reversed(parts_to_create):
        try:
            os.mkdir(dir_path)
            os.chmod(dir_path, mode)
        except FileExistsError:
            try:
                os.chmod(dir_path, mode)
            except Exception:
                pass


@dataclass
class ProxyConfig:
    """Configuration de génération proxy"""
    hwaccel: str = "cpu"  # qsv, cuda, ou cpu
    resolution: str = "1280x720"
    codec: str = "libx265"  # hevc_qsv, h264_nvenc, libx265, libx264
    quality: int = 25  # CRF pour libx265/libx264
    container: str = "mov"
    suffix: str = "_Proxy"
    audio_codec: str = "copy"  # copy pour préserver l'audio original
    timeout: int = 600  # 10 minutes par défaut


def load_proxy_config() -> ProxyConfig:
    """
    Charge la configuration proxy depuis le module config centralisé.

    Returns:
        ProxyConfig avec les valeurs de settings.yaml ou défauts
    """
    prep_config = get_prep_config()

    return ProxyConfig(
        hwaccel=prep_config.ffmpeg_hwaccel,
        resolution=prep_config.ffmpeg_resolution,
        codec=prep_config.ffmpeg_codec,
        quality=prep_config.ffmpeg_quality,
        container=prep_config.ffmpeg_container,
        suffix=prep_config.ffmpeg_suffix,
        timeout=prep_config.ffmpeg_timeout,
    )


def check_hwaccel_available(hwaccel: str) -> bool:
    """
    Vérifie si l'accélération matérielle est disponible.

    Fait un vrai test d'encodage pour s'assurer que le hardware est présent.

    Args:
        hwaccel: Type d'accélération (qsv, cuda, etc.)

    Returns:
        True si disponible
    """
    if hwaccel == "cpu":
        return True

    try:
        if hwaccel == "qsv":
            # Vérifier avec un vrai test d'encodage
            # Génère 1 frame noir et essaie de l'encoder
            result = subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-y",
                    "-f", "lavfi", "-i", "color=black:s=64x64:d=0.1",
                    "-c:v", "hevc_qsv", "-f", "null", "-"
                ],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                logger.info("QSV disponible et fonctionnel")
                return True
            else:
                logger.warning(f"QSV non fonctionnel: {result.stderr[-200:]}")
                return False

        elif hwaccel == "cuda":
            result = subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-y",
                    "-f", "lavfi", "-i", "color=black:s=64x64:d=0.1",
                    "-c:v", "hevc_nvenc", "-f", "null", "-"
                ],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                logger.info("CUDA/NVENC disponible et fonctionnel")
                return True
            else:
                logger.warning(f"CUDA/NVENC non fonctionnel")
                return False

    except subprocess.TimeoutExpired:
        logger.warning(f"Timeout test hwaccel {hwaccel}")
    except Exception as e:
        logger.warning(f"Erreur vérification hwaccel {hwaccel}: {e}")

    return False


def get_ffmpeg_codec(config: ProxyConfig) -> Tuple[str, list]:
    """
    Détermine le codec FFmpeg à utiliser avec fallback.

    Args:
        config: Configuration proxy

    Returns:
        Tuple (codec_name, extra_params)
    """
    # Essayer l'accélération matérielle si configurée
    if config.hwaccel == "qsv" and check_hwaccel_available("qsv"):
        return "hevc_qsv", ["-global_quality", str(config.quality)]

    if config.hwaccel == "cuda" and check_hwaccel_available("cuda"):
        return "hevc_nvenc", ["-cq", str(config.quality)]

    # Fallback CPU
    logger.info(f"Hwaccel {config.hwaccel} non disponible, fallback CPU")
    return "libx265", ["-crf", str(config.quality), "-preset", "fast"]


def get_proxy_output_path(
    source_path: str,
    nas_root: str,
    config: ProxyConfig
) -> str:
    """
    Génère le chemin du fichier proxy en structure miroir.

    Transformation: RUSHES → PROXIES en conservant toute la structure.

    Exemple:
        source: /app/mnt_data/PROJECT/RUSHES/2025-12-06/TOM/task/file.MP4
        proxy:  /app/mnt_data/PROJECT/PROXIES/2025-12-06/TOM/task/file_Proxy.mov

    Args:
        source_path: Chemin absolu du fichier source
        nas_root: Racine NAS (/app/mnt_data)
        config: Configuration proxy

    Returns:
        Chemin absolu du proxy
    """
    source_path = Path(source_path)
    nas_root = Path(nas_root)

    # Trouver "RUSHES" dans le chemin et remplacer par "PROXIES"
    parts = source_path.parts

    # Chercher l'index de "RUSHES" (insensible à la casse mais on garde la casse)
    rushes_idx = None
    for i, part in enumerate(parts):
        if part.upper() == "RUSHES":
            rushes_idx = i
            break

    if rushes_idx is None:
        # Fallback: pas de RUSHES trouvé, utiliser un chemin simple
        logger.warning(f"'RUSHES' non trouvé dans {source_path}, fallback")
        proxy_path = nas_root / "PROXIES" / source_path.name
    else:
        # Reconstruire avec PROXIES au lieu de RUSHES
        # Garder tout avant RUSHES + PROXIES + tout après RUSHES
        before_rushes = parts[:rushes_idx]
        after_rushes = parts[rushes_idx + 1:]

        # Construire le nouveau chemin
        proxy_path = Path(*before_rushes) / "PROXIES" / Path(*after_rushes)

    # Modifier le nom avec le suffixe et l'extension
    stem = proxy_path.stem
    new_name = f"{stem}{config.suffix}.{config.container}"
    proxy_path = proxy_path.parent / new_name

    return str(proxy_path)


def generate_proxy(
    source_path: str,
    output_path: str,
    config: Optional[ProxyConfig] = None,
    duration_ms: Optional[int] = None,
) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
    """
    Génère un proxy pour un fichier vidéo.

    Args:
        source_path: Chemin du fichier source
        output_path: Chemin de sortie du proxy
        config: Configuration (utilise défauts si None)
        duration_ms: Durée en ms (pour calcul timeout)

    Returns:
        Tuple (success, error_message, stats)
    """
    if config is None:
        config = load_proxy_config()

    if not os.path.exists(source_path):
        return False, f"Fichier source non trouvé: {source_path}", None

    # Créer le dossier de sortie
    output_dir = os.path.dirname(output_path)
    makedirs_open(output_dir)

    # Déterminer le codec
    codec, codec_params = get_ffmpeg_codec(config)

    # Parser la résolution
    try:
        width, height = config.resolution.split("x")
        scale_filter = f"scale={width}:{height}:force_original_aspect_ratio=decrease"
    except ValueError:
        scale_filter = f"scale=-2:720"

    # Construire la commande FFmpeg
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-y",  # Overwrite
        "-i", source_path,
        "-vf", scale_filter,
        "-c:v", codec,
    ]

    # Ajouter les paramètres du codec
    cmd.extend(codec_params)

    # Audio
    cmd.extend(["-c:a", config.audio_codec])

    # Mapping
    cmd.extend(["-map", "0:v:0", "-map", "0:a?"])

    # Sortie
    cmd.append(output_path)

    # Calculer le timeout (utilise config.timeout comme base)
    base_timeout = config.timeout
    if duration_ms:
        # Timeout = 2x la durée + 60 secondes (pour l'overhead d'encodage)
        timeout = int(duration_ms / 1000 * 2) + 60
        timeout = max(timeout, base_timeout)
    else:
        timeout = base_timeout * 3  # 30 min si durée inconnue

    logger.info(f"FFmpeg proxy: {os.path.basename(source_path)} → {os.path.basename(output_path)}")
    logger.debug(f"Commande: {' '.join(cmd)}")

    start_time = datetime.now()

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout
        )

        elapsed = (datetime.now() - start_time).total_seconds()

        if result.returncode != 0:
            error = result.stderr.strip().split('\n')[-5:]
            error_msg = '\n'.join(error)
            logger.error(f"FFmpeg erreur pour {source_path}: {error_msg}")
            return False, error_msg, {"elapsed_seconds": elapsed}

        # Vérifier que le fichier existe
        if not os.path.exists(output_path):
            return False, "Fichier proxy non créé", {"elapsed_seconds": elapsed}

        # Stats
        output_size = os.path.getsize(output_path)
        source_size = os.path.getsize(source_path)

        stats = {
            "elapsed_seconds": round(elapsed, 2),
            "source_size_bytes": source_size,
            "output_size_bytes": output_size,
            "compression_ratio": round(source_size / output_size, 2) if output_size > 0 else 0,
            "codec_used": codec,
        }

        logger.info(
            f"Proxy créé: {os.path.basename(output_path)} "
            f"({output_size / 1024 / 1024:.1f} MB, ratio {stats['compression_ratio']}:1, "
            f"{elapsed:.1f}s)"
        )

        return True, None, stats

    except subprocess.TimeoutExpired:
        logger.error(f"FFmpeg timeout ({timeout}s) pour {source_path}")
        # Nettoyer le fichier partiel
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
            except Exception:
                pass
        return False, f"Timeout après {timeout} secondes", None

    except Exception as e:
        logger.error(f"FFmpeg exception pour {source_path}: {e}")
        return False, str(e), None


def get_proxy_root() -> str:
    """
    Récupère le dossier racine des proxies depuis la config centralisée.

    Returns:
        Chemin du dossier proxy
    """
    prep_config = get_prep_config()
    return prep_config.proxy_root


class ProxyQueue:
    """Gestionnaire de file d'attente de proxies."""

    def __init__(self, nas_root: Optional[str] = None):
        self.config = load_proxy_config()
        # Utiliser la config centralisée si nas_root non fourni
        if nas_root is None:
            prep_config = get_prep_config()
            nas_root = prep_config.data_mount
        self.nas_root = nas_root
        self.current_file_id: Optional[str] = None
        self.is_running = False

    def process_file(
        self,
        file_info: Dict[str, Any],
        source_base: str,
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Traite un fichier pour génération proxy.

        Args:
            file_info: Info du fichier depuis BDD
            source_base: Chemin de base de la tâche

        Returns:
            Tuple (success, error, proxy_path)
        """
        relative_path = file_info["relative_path"]
        source_path = os.path.join(source_base, relative_path)
        duration_ms = file_info.get("duration_ms")

        # Calculer le chemin proxy avec structure miroir RUSHES → PROXIES
        output_path = get_proxy_output_path(
            source_path, self.nas_root, self.config
        )

        logger.info(f"Proxy path calculé: {source_path} → {output_path}")

        # Vérifier si le proxy existe déjà
        if os.path.exists(output_path):
            logger.info(f"Proxy existe déjà: {output_path}")
            return True, None, output_path

        # Générer le proxy
        success, error, stats = generate_proxy(
            source_path, output_path, self.config, duration_ms
        )

        if success:
            return True, None, output_path
        else:
            return False, error, None
