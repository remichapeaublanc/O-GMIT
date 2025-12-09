"""
O-GMIT Brique 2 - Metadata Extractor
=====================================
Extraction des métadonnées via FFprobe et sidecars.

Sources de données:
1. FFprobe: métadonnées techniques (codec, durée, framerate, etc.)
2. Sidecars: métadonnées additionnelles (XML Sony, SRT DJI, etc.)

Niveaux de confiance:
- CERTAIN: FFprobe + sidecar concordants
- RELIABLE: FFprobe seul, données complètes
- UNCERTAIN: Sidecar seul OU FFprobe partiel
- INCONSISTENT: FFprobe != sidecar (conflit)
- ABSENT: Aucune source disponible
"""

import os
import json
import subprocess
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass, field, asdict
from datetime import datetime

logger = logging.getLogger(__name__)

# Timeout FFprobe (secondes)
FFPROBE_TIMEOUT = 30


@dataclass
class VideoMetadata:
    """Métadonnées vidéo extraites"""
    # Identité
    filename: str = ""
    file_path: str = ""

    # Durée et timing
    duration_ms: Optional[int] = None
    timecode_start: Optional[str] = None

    # Video
    resolution: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    framerate: Optional[str] = None
    framerate_num: Optional[float] = None
    codec_video: Optional[str] = None
    bit_depth: Optional[int] = None
    color_profile: Optional[str] = None

    # Audio
    codec_audio: Optional[str] = None
    audio_channels: Optional[int] = None
    audio_sample_rate: Optional[int] = None

    # Sources et confiance
    source: str = "none"  # ffprobe, sidecar, both, manual, none
    confidence: str = "ABSENT"
    conflict_details: Optional[str] = None

    # Raw data pour debug
    ffprobe_raw: Optional[Dict] = field(default=None, repr=False)
    sidecar_raw: Optional[Dict] = field(default=None, repr=False)


def run_ffprobe(file_path: str) -> Optional[Dict[str, Any]]:
    """
    Exécute FFprobe sur un fichier et retourne les métadonnées JSON.

    Args:
        file_path: Chemin absolu du fichier

    Returns:
        Dictionnaire FFprobe ou None en cas d'erreur
    """
    if not os.path.exists(file_path):
        logger.warning(f"FFprobe: fichier non trouvé: {file_path}")
        return None

    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        file_path
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=FFPROBE_TIMEOUT
        )

        if result.returncode != 0:
            logger.warning(f"FFprobe erreur pour {file_path}: {result.stderr}")
            return None

        return json.loads(result.stdout)

    except subprocess.TimeoutExpired:
        logger.error(f"FFprobe timeout pour {file_path}")
        return None
    except json.JSONDecodeError as e:
        logger.error(f"FFprobe JSON invalide pour {file_path}: {e}")
        return None
    except Exception as e:
        logger.error(f"FFprobe exception pour {file_path}: {e}")
        return None


def parse_ffprobe_data(ffprobe_data: Dict[str, Any], file_path: str) -> VideoMetadata:
    """
    Parse les données FFprobe en métadonnées structurées.

    Args:
        ffprobe_data: Données JSON de FFprobe
        file_path: Chemin du fichier

    Returns:
        VideoMetadata avec les données extraites
    """
    meta = VideoMetadata(
        filename=os.path.basename(file_path),
        file_path=file_path,
        source="ffprobe",
        confidence="RELIABLE",
        ffprobe_raw=ffprobe_data
    )

    # Format global
    fmt = ffprobe_data.get("format", {})

    # Durée
    if "duration" in fmt:
        try:
            duration_sec = float(fmt["duration"])
            meta.duration_ms = int(duration_sec * 1000)
        except (ValueError, TypeError):
            pass

    # Streams
    video_stream = None
    audio_stream = None

    for stream in ffprobe_data.get("streams", []):
        codec_type = stream.get("codec_type", "")

        if codec_type == "video" and video_stream is None:
            video_stream = stream
        elif codec_type == "audio" and audio_stream is None:
            audio_stream = stream

    # Métadonnées vidéo
    if video_stream:
        # Résolution
        width = video_stream.get("width")
        height = video_stream.get("height")
        if width and height:
            meta.width = width
            meta.height = height
            meta.resolution = f"{width}x{height}"

        # Codec
        meta.codec_video = video_stream.get("codec_name")

        # Framerate
        fps_str = video_stream.get("r_frame_rate", "")
        if fps_str and "/" in fps_str:
            try:
                num, den = fps_str.split("/")
                fps = float(num) / float(den)
                meta.framerate_num = round(fps, 3)

                # Format lisible
                if abs(fps - 23.976) < 0.01:
                    meta.framerate = "23.976"
                elif abs(fps - 24) < 0.01:
                    meta.framerate = "24"
                elif abs(fps - 25) < 0.01:
                    meta.framerate = "25"
                elif abs(fps - 29.97) < 0.01:
                    meta.framerate = "29.97"
                elif abs(fps - 30) < 0.01:
                    meta.framerate = "30"
                elif abs(fps - 50) < 0.01:
                    meta.framerate = "50"
                elif abs(fps - 59.94) < 0.01:
                    meta.framerate = "59.94"
                elif abs(fps - 60) < 0.01:
                    meta.framerate = "60"
                else:
                    meta.framerate = str(round(fps, 2))
            except (ValueError, ZeroDivisionError):
                meta.framerate = fps_str

        # Bit depth
        bits = video_stream.get("bits_per_raw_sample")
        if bits:
            try:
                meta.bit_depth = int(bits)
            except ValueError:
                pass

        # Color space / profile
        color_space = video_stream.get("color_space", "")
        color_primaries = video_stream.get("color_primaries", "")
        color_transfer = video_stream.get("color_transfer", "")

        if color_primaries or color_space:
            parts = []
            if color_primaries:
                parts.append(color_primaries)
            if color_transfer and color_transfer not in parts:
                parts.append(color_transfer)
            meta.color_profile = "/".join(parts) if parts else None

        # Timecode
        tags = video_stream.get("tags", {})
        tc = tags.get("timecode") or fmt.get("tags", {}).get("timecode")
        if tc:
            meta.timecode_start = tc

    # Métadonnées audio
    if audio_stream:
        meta.codec_audio = audio_stream.get("codec_name")
        meta.audio_channels = audio_stream.get("channels")

        sample_rate = audio_stream.get("sample_rate")
        if sample_rate:
            try:
                meta.audio_sample_rate = int(sample_rate)
            except ValueError:
                pass

    # Vérifier complétude pour confiance
    essential_fields = [meta.duration_ms, meta.resolution, meta.framerate, meta.codec_video]
    if not all(essential_fields):
        meta.confidence = "UNCERTAIN"

    return meta


def find_sidecar_files(video_path: str, source_type: str) -> List[str]:
    """
    Trouve les fichiers sidecar associés à une vidéo.

    Args:
        video_path: Chemin de la vidéo
        source_type: Type de source (SONY_PRO, DJI, etc.)

    Returns:
        Liste des chemins de sidecars trouvés
    """
    video_path = Path(video_path)
    base_name = video_path.stem
    parent = video_path.parent

    sidecars = []

    # Extensions par fabricant
    sidecar_extensions = {
        "SONY_PRO": [".xml", ".bim"],
        "SONY_ALPHA": [".xml"],
        "DJI": [".srt"],
        "ARRI": [".ale", ".xml"],
        "RED": [".rmd"],
        "CANON_CINEMA": [".xml", ".cif"],
        "BLACKMAGIC": [".sidecar"],
        "ATOMOS": [".xml"],
    }

    extensions = sidecar_extensions.get(source_type, [".xml", ".json"])

    # Chercher les sidecars avec le même nom de base
    for ext in extensions:
        sidecar_path = parent / f"{base_name}{ext}"
        if sidecar_path.exists():
            sidecars.append(str(sidecar_path))

    # Sony Pro: chercher dans dossiers adjacents (structure XDROOT)
    if source_type == "SONY_PRO":
        # Chercher dans MEDIAPRO.XML, etc.
        xdroot = parent.parent.parent  # Remonter de CLIP/
        if xdroot.exists():
            for xml_file in xdroot.rglob("*.XML"):
                if xml_file.name.upper() in ["MEDIAPRO.XML", "INDEX.XML"]:
                    sidecars.append(str(xml_file))

    return sidecars


def parse_sony_xml(xml_path: str) -> Dict[str, Any]:
    """
    Parse un fichier XML Sony (NonRealTimeMeta, etc.)

    Args:
        xml_path: Chemin du fichier XML

    Returns:
        Dictionnaire des métadonnées extraites
    """
    result = {}

    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()

        # Namespace Sony
        ns = {"sony": "urn:schemas-professionalDisc:nonRealTimeMeta:ver.1.20"}

        # Essayer différentes structures XML Sony
        # Structure NonRealTimeMeta
        for elem in root.iter():
            tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag

            if tag == "Duration":
                result["duration"] = elem.get("value")
            elif tag == "VideoFormat":
                result["video_format"] = elem.text
            elif tag == "AudioFormat":
                result["audio_format"] = elem.text
            elif tag == "TimecodeStart":
                result["timecode"] = elem.text
            elif tag == "RecordDate":
                result["record_date"] = elem.text
            elif tag == "CreationDate":
                result["creation_date"] = elem.text or elem.get("value")

        # Format tags communs
        video_frame = root.find(".//VideoFrame")
        if video_frame is not None:
            result["video_codec"] = video_frame.get("videoCodec")
            result["captureFps"] = video_frame.get("captureFps")

    except ET.ParseError as e:
        logger.warning(f"Erreur parsing XML Sony {xml_path}: {e}")
    except Exception as e:
        logger.error(f"Erreur lecture XML Sony {xml_path}: {e}")

    return result


def parse_dji_srt(srt_path: str) -> Dict[str, Any]:
    """
    Parse un fichier SRT DJI (télémétrie GPS, etc.)

    Args:
        srt_path: Chemin du fichier SRT

    Returns:
        Dictionnaire des métadonnées extraites
    """
    result = {
        "gps_available": False,
        "gps_points": [],
        "altitude_range": None,
        "flight_duration_ms": None,
    }

    try:
        with open(srt_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        # Pattern pour extraire les données GPS DJI
        # Format: [latitude: XX.XXXXX] [longitude: XX.XXXXX] [altitude: XXX.X]
        gps_pattern = re.compile(
            r'\[latitude:\s*([-\d.]+)\]\s*\[longitude:\s*([-\d.]+)\]'
            r'(?:\s*\[altitude:\s*([-\d.]+)\])?'
        )

        matches = gps_pattern.findall(content)

        if matches:
            result["gps_available"] = True
            altitudes = []

            for lat, lon, alt in matches:
                point = {"lat": float(lat), "lon": float(lon)}
                if alt:
                    point["alt"] = float(alt)
                    altitudes.append(float(alt))
                result["gps_points"].append(point)

            if altitudes:
                result["altitude_range"] = {
                    "min": min(altitudes),
                    "max": max(altitudes),
                }

        # Nombre de sous-titres (= durée approximative)
        subtitle_count = len(re.findall(r'^\d+\s*$', content, re.MULTILINE))
        if subtitle_count > 0:
            # Approximation: 1 sous-titre par seconde
            result["flight_duration_ms"] = subtitle_count * 1000

    except Exception as e:
        logger.warning(f"Erreur parsing SRT DJI {srt_path}: {e}")

    return result


def parse_red_rmd(rmd_path: str) -> Dict[str, Any]:
    """
    Parse un fichier RMD RED (métadonnées R3D).

    Args:
        rmd_path: Chemin du fichier RMD

    Returns:
        Dictionnaire des métadonnées extraites
    """
    result = {}

    try:
        # RMD est un format binaire/propriétaire,
        # mais certaines infos sont lisibles en texte
        with open(rmd_path, 'rb') as f:
            content = f.read()

        # Chercher des patterns texte dans le RMD
        text_content = content.decode('utf-8', errors='ignore')

        # Frame rate
        fps_match = re.search(r'(\d+\.?\d*)\s*fps', text_content, re.IGNORECASE)
        if fps_match:
            result["framerate"] = fps_match.group(1)

        # Résolution
        res_match = re.search(r'(\d{3,4})x(\d{3,4})', text_content)
        if res_match:
            result["resolution"] = f"{res_match.group(1)}x{res_match.group(2)}"

    except Exception as e:
        logger.warning(f"Erreur parsing RMD RED {rmd_path}: {e}")

    return result


def parse_sidecar(sidecar_path: str, source_type: str) -> Dict[str, Any]:
    """
    Parse un sidecar selon son type.

    Args:
        sidecar_path: Chemin du sidecar
        source_type: Type de source

    Returns:
        Dictionnaire des métadonnées
    """
    ext = os.path.splitext(sidecar_path)[1].lower()

    if ext == ".xml":
        return parse_sony_xml(sidecar_path)
    elif ext == ".srt":
        return parse_dji_srt(sidecar_path)
    elif ext == ".rmd":
        return parse_red_rmd(sidecar_path)
    elif ext == ".json":
        try:
            with open(sidecar_path, 'r') as f:
                return json.load(f)
        except Exception:
            return {}

    return {}


def merge_metadata(
    ffprobe_meta: Optional[VideoMetadata],
    sidecar_data: Dict[str, Any],
    file_path: str
) -> VideoMetadata:
    """
    Fusionne les métadonnées FFprobe et sidecar.

    FFprobe a priorité, sidecar complète les données manquantes.
    Détecte les conflits.

    Args:
        ffprobe_meta: Métadonnées FFprobe
        sidecar_data: Données du sidecar
        file_path: Chemin du fichier

    Returns:
        VideoMetadata fusionnées avec niveau de confiance
    """
    # Cas: aucune source
    if ffprobe_meta is None and not sidecar_data:
        return VideoMetadata(
            filename=os.path.basename(file_path),
            file_path=file_path,
            source="none",
            confidence="ABSENT"
        )

    # Cas: FFprobe uniquement
    if ffprobe_meta and not sidecar_data:
        return ffprobe_meta

    # Cas: Sidecar uniquement (rare)
    if ffprobe_meta is None and sidecar_data:
        meta = VideoMetadata(
            filename=os.path.basename(file_path),
            file_path=file_path,
            source="sidecar",
            confidence="UNCERTAIN",
            sidecar_raw=sidecar_data
        )
        # Extraire ce qu'on peut du sidecar
        if "resolution" in sidecar_data:
            meta.resolution = sidecar_data["resolution"]
        if "framerate" in sidecar_data:
            meta.framerate = sidecar_data["framerate"]
        if "timecode" in sidecar_data:
            meta.timecode_start = sidecar_data["timecode"]
        return meta

    # Cas: Les deux sources disponibles
    meta = ffprobe_meta
    meta.sidecar_raw = sidecar_data
    meta.source = "both"

    conflicts = []

    # Comparer et fusionner
    # Framerate
    sidecar_fps = sidecar_data.get("captureFps") or sidecar_data.get("framerate")
    if sidecar_fps and meta.framerate:
        try:
            sidecar_fps_num = float(sidecar_fps)
            if meta.framerate_num and abs(meta.framerate_num - sidecar_fps_num) > 0.1:
                conflicts.append(f"framerate: ffprobe={meta.framerate_num}, sidecar={sidecar_fps}")
        except ValueError:
            pass

    # Timecode (compléter si absent)
    if not meta.timecode_start and sidecar_data.get("timecode"):
        meta.timecode_start = sidecar_data["timecode"]

    # Résolution
    sidecar_res = sidecar_data.get("resolution")
    if sidecar_res and meta.resolution and sidecar_res != meta.resolution:
        conflicts.append(f"resolution: ffprobe={meta.resolution}, sidecar={sidecar_res}")

    # Déterminer confiance
    if conflicts:
        meta.confidence = "INCONSISTENT"
        meta.conflict_details = "; ".join(conflicts)
    else:
        meta.confidence = "CERTAIN"

    return meta


def extract_metadata(
    file_path: str,
    source_type: str = "UNKNOWN"
) -> VideoMetadata:
    """
    Extrait les métadonnées complètes d'un fichier vidéo.

    Point d'entrée principal.

    Args:
        file_path: Chemin du fichier vidéo
        source_type: Type de source (pour sidecars)

    Returns:
        VideoMetadata avec toutes les informations disponibles
    """
    logger.debug(f"Extraction métadonnées: {file_path}")

    # 1. FFprobe
    ffprobe_data = run_ffprobe(file_path)
    ffprobe_meta = None
    if ffprobe_data:
        ffprobe_meta = parse_ffprobe_data(ffprobe_data, file_path)

    # 2. Sidecars
    sidecar_files = find_sidecar_files(file_path, source_type)
    sidecar_data = {}

    for sidecar_path in sidecar_files:
        parsed = parse_sidecar(sidecar_path, source_type)
        sidecar_data.update(parsed)

    # 3. Fusion
    result = merge_metadata(ffprobe_meta, sidecar_data, file_path)

    logger.info(
        f"Métadonnées {os.path.basename(file_path)}: "
        f"source={result.source}, confidence={result.confidence}"
    )

    return result


def extract_metadata_batch(
    files: List[Dict[str, Any]],
    source_type: str = "UNKNOWN",
    base_path: str = ""
) -> List[Tuple[str, VideoMetadata]]:
    """
    Extrait les métadonnées pour une liste de fichiers.

    Args:
        files: Liste de dicts avec 'id' et 'relative_path'
        source_type: Type de source
        base_path: Chemin de base pour les fichiers

    Returns:
        Liste de tuples (file_id, VideoMetadata)
    """
    results = []

    for file_info in files:
        file_id = file_info["id"]
        rel_path = file_info["relative_path"]
        full_path = os.path.join(base_path, rel_path)

        try:
            meta = extract_metadata(full_path, source_type)
            results.append((file_id, meta))
        except Exception as e:
            logger.error(f"Erreur extraction {rel_path}: {e}")
            error_meta = VideoMetadata(
                filename=os.path.basename(rel_path),
                file_path=full_path,
                source="none",
                confidence="ABSENT",
                conflict_details=f"Erreur extraction: {str(e)}"
            )
            results.append((file_id, error_meta))

    return results


def metadata_to_db_dict(meta: VideoMetadata) -> Dict[str, Any]:
    """
    Convertit VideoMetadata en dictionnaire pour update BDD.

    Args:
        meta: VideoMetadata

    Returns:
        Dictionnaire compatible avec update_file_metadata()
    """
    return {
        "duration_ms": meta.duration_ms,
        "framerate": meta.framerate,
        "timecode_start": meta.timecode_start,
        "resolution": meta.resolution,
        "codec_video": meta.codec_video,
        "codec_audio": meta.codec_audio,
        "color_profile": meta.color_profile,
        "audio_channels": meta.audio_channels,
        "audio_sample_rate": meta.audio_sample_rate,
        "bit_depth": meta.bit_depth,
        "metadata_confidence": meta.confidence,
        "metadata_source": meta.source,
        "metadata_conflict": meta.conflict_details,
    }
