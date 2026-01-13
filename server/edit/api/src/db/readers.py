"""
O-GMIT B4 Edit - Database Readers
=================================
Fonctions de lecture haut niveau pour la génération XML/JSX.

Ces fonctions combinent les données des bases B1/B2/B3 pour
préparer les informations nécessaires à la génération des
fichiers de projet pour Adobe Premiere.

Version: 1.1.0
Date: 2025-12-29

Changements v1.1.0:
- Utilise B2 comme source primaire pour les chemins absolus
- Ajoute conversion chemin Docker vers macOS SMB
- Fallback B1 avec reconstruction de chemin
"""

import logging
import re
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime

from . import get_db

logger = logging.getLogger(__name__)


# =============================================================================
# CONVERSION DE CHEMINS
# =============================================================================


def _get_path_config():
    """
    Récupère les chemins depuis la configuration.

    Returns:
        Tuple (docker_data_mount, macos_smb_mount)
    """
    # Import différé pour éviter import circulaire
    from config import get_edit_config
    config = get_edit_config()
    return config.data_mount, config.macos_smb_mount


def convert_docker_to_macos_path(docker_path: str) -> str:
    """
    Convertit un chemin Docker vers un chemin macOS SMB.

    Les chemins sont lus depuis settings.yaml:
    - paths.data_mount: chemin Docker (ex: /app/mnt_data)
    - paths.macos_smb_mount: chemin SMB macOS (ex: /Volumes/O-GMIT_Data)

    Args:
        docker_path: Chemin au format Docker

    Returns:
        Chemin au format macOS SMB
    """
    if not docker_path:
        return docker_path

    docker_data_mount, macos_smb_mount = _get_path_config()

    # Conversion du préfixe Docker vers macOS
    if docker_path.startswith(docker_data_mount):
        return docker_path.replace(docker_data_mount, macos_smb_mount, 1)

    # Déjà au format macOS ou autre
    return docker_path


def _extract_time_from_iso(iso_datetime: str, utc_offset_hours: int = 1) -> Optional[str]:
    """
    Extrait un timecode HH:MM:SS:00 depuis une date ISO avec correction timezone.

    Args:
        iso_datetime: Format ISO "2026-01-13T12:18:33.000000Z" ou "2026-01-13T12:18:33Z"
        utc_offset_hours: Décalage UTC à appliquer (défaut: +1 pour France/Maroc)

    Returns:
        Timecode "HH:MM:SS:00" en heure locale ou None si parsing échoue

    Note:
        Les métadonnées FFprobe (datetime_recorded) sont généralement en UTC.
        On applique UTC+1 par défaut car le projet O-GMIT est utilisé en France/Maroc.
    """
    if not iso_datetime:
        return None

    try:
        from datetime import timedelta

        # Patterns ISO supportés
        # "2026-01-13T12:18:33.000000Z" ou "2026-01-13T12:18:33Z" ou "2026-01-13T12:18:33"
        iso_datetime = iso_datetime.strip()

        # Essayer différents formats
        for fmt in ["%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S"]:
            try:
                dt = datetime.strptime(iso_datetime, fmt)
                # Appliquer le décalage UTC (ex: UTC+1 pour France/Maroc)
                dt_local = dt + timedelta(hours=utc_offset_hours)
                return f"{dt_local.hour:02d}:{dt_local.minute:02d}:{dt_local.second:02d}:00"
            except ValueError:
                continue

        return None
    except Exception as e:
        logger.debug(f"Failed to parse ISO datetime '{iso_datetime}': {e}")
        return None


def _extract_time_from_filename(filename: str) -> Optional[str]:
    """
    Extrait un timecode HH:MM:SS:00 depuis un nom de fichier contenant une date/heure.

    Patterns supportés (v3.2.2 - simplifiés):
    - YYYYMMDD_HHMMSS (avec underscore) - couvre VID_*, IMG_*, etc.
    - YYYYMMDDHHMMSS (14 chiffres consécutifs)

    Args:
        filename: Nom du fichier (avec ou sans chemin)

    Returns:
        Timecode "HH:MM:SS:00" ou None si aucun pattern reconnu
    """
    if not filename:
        return None

    # Extraire juste le nom de fichier si chemin complet
    filename = filename.split("/")[-1].split("\\")[-1]

    # Pattern 1: YYYYMMDD_HHMMSS (avec underscore)
    # Couvre: VID_20260113_143217.mp4, IMG_20260113_143217.jpg, 20260113_143217.mp4, etc.
    match = re.search(r'(\d{8})_(\d{6})', filename)
    if match:
        time_str = match.group(2)  # HHMMSS
        return f"{time_str[0:2]}:{time_str[2:4]}:{time_str[4:6]}:00"

    # Pattern 2: YYYYMMDDHHMMSS (14 chiffres consécutifs)
    # Couvre: 20260113143217.mp4, clip_20260113143217.mov, etc.
    match = re.search(r'(\d{14})', filename)
    if match:
        datetime_str = match.group(1)  # YYYYMMDDHHMMSS
        time_str = datetime_str[8:14]  # HHMMSS
        return f"{time_str[0:2]}:{time_str[2:4]}:{time_str[4:6]}:00"

    return None


def _timecode_subtract_seconds(timecode: str, seconds: float) -> str:
    """
    Soustrait des secondes d'un timecode HH:MM:SS:FF.

    Args:
        timecode: Timecode au format "HH:MM:SS:FF"
        seconds: Nombre de secondes à soustraire

    Returns:
        Nouveau timecode au format "HH:MM:SS:FF"
    """
    try:
        parts = timecode.split(":")
        if len(parts) != 4:
            return timecode

        h, m, s, f = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3])
        total_seconds = h * 3600 + m * 60 + s + f / 25.0  # Assume 25fps for frames
        new_total = max(0, total_seconds - seconds)

        new_h = int(new_total // 3600)
        new_m = int((new_total % 3600) // 60)
        new_s = int(new_total % 60)
        new_f = int((new_total % 1) * 25)

        return f"{new_h:02d}:{new_m:02d}:{new_s:02d}:{new_f:02d}"
    except Exception as e:
        logger.debug(f"Failed to subtract {seconds}s from timecode {timecode}: {e}")
        return timecode


def _select_best_timecode(
    timecode_ltc: Optional[str],
    timecode_metadata: Optional[str],
    timecode_start: Optional[str] = None,
    datetime_recorded: Optional[str] = None,
    filename: Optional[str] = None,
    duration_seconds: float = 0.0
) -> str:
    """
    Sélectionne le meilleur timecode selon la hiérarchie de priorité.

    IMPORTANT (v3.2.3): Les sources de type "file creation" (datetime_recorded,
    filename pattern) représentent l'heure de FIN de l'enregistrement, pas le début.
    La durée est soustraite pour calculer le vrai temps de DÉBUT.

    Sources = DÉBUT (utilisées directement):
    - LTC audio: timecode en temps réel pendant l'enregistrement
    - Métadonnées timecode: timecode de début du stream

    Sources = FIN (durée soustraite):
    - Pattern nom de fichier: timestamp de finalisation du fichier
    - datetime_recorded: date de création du fichier (finalisation)

    Priorité (v3.2.3):
    1. Timecode LTC (extrait de l'audio - le plus fiable) → DÉBUT
    2. Timecode métadonnées (si présent et pas en freerun) → DÉBUT
    3. Legacy timecode_start (compatibilité) → DÉBUT
    4. Pattern nom de fichier - durée → DÉBUT calculé
    5. datetime_recorded - durée → DÉBUT calculé
    6. Fallback à 00:00:00:00

    Args:
        timecode_ltc: Timecode LTC audio (ex: "14:32:17:09")
        timecode_metadata: Timecode depuis FFprobe metadata (ex: "00:03:14:20")
        timecode_start: Ancien champ (pour compatibilité)
        datetime_recorded: Date ISO d'enregistrement (ex: "2026-01-13T12:18:33Z")
        filename: Nom du fichier (pour extraction pattern)
        duration_seconds: Durée du clip en secondes (pour calcul START depuis END)

    Returns:
        Le meilleur timecode de DÉBUT disponible au format "HH:MM:SS:FF"
    """
    # Priorité 1: LTC (signal audio professionnel) → DÉBUT direct
    if timecode_ltc and timecode_ltc.strip():
        logger.debug(f"Using LTC timecode (START): {timecode_ltc}")
        return timecode_ltc

    # Priorité 2: Métadonnées (si pas en freerun) → DÉBUT direct
    if timecode_metadata and timecode_metadata.strip():
        # Freerun = timecode commençant par 00:00 (caméra sans sync externe)
        if not timecode_metadata.startswith("00:00"):
            logger.debug(f"Using metadata timecode (START): {timecode_metadata}")
            return timecode_metadata
        else:
            logger.debug(f"Ignoring freerun metadata timecode: {timecode_metadata}")

    # Priorité 3: timecode_start legacy (si pas freerun) → DÉBUT direct
    if timecode_start and timecode_start.strip() and not timecode_start.startswith("00:00"):
        logger.debug(f"Using legacy timecode_start (START): {timecode_start}")
        return timecode_start

    # Priorité 4: Pattern nom de fichier → FIN, soustraire durée pour obtenir DÉBUT
    if filename:
        tc_end = _extract_time_from_filename(filename)
        if tc_end:
            if duration_seconds > 0:
                tc_start = _timecode_subtract_seconds(tc_end, duration_seconds)
                logger.debug(f"Using filename pattern: END={tc_end} - {duration_seconds:.1f}s = START={tc_start}")
                return tc_start
            else:
                logger.debug(f"Using filename pattern (no duration): {tc_end}")
                return tc_end

    # Priorité 5: datetime_recorded → FIN, soustraire durée pour obtenir DÉBUT
    if datetime_recorded:
        tc_end = _extract_time_from_iso(datetime_recorded)
        if tc_end:
            if duration_seconds > 0:
                tc_start = _timecode_subtract_seconds(tc_end, duration_seconds)
                logger.debug(f"Using datetime_recorded: END={tc_end} - {duration_seconds:.1f}s = START={tc_start}")
                return tc_start
            else:
                logger.debug(f"Using datetime_recorded (no duration): {tc_end}")
                return tc_end

    # Dernier recours: 00:00:00:00
    logger.debug("No valid timecode found, using 00:00:00:00")
    return "00:00:00:00"


# =============================================================================
# DATACLASSES POUR LES DONNÉES COMBINÉES
# =============================================================================

@dataclass
class ClipInfo:
    """Informations complètes sur un clip (combinées B1/B2/B3)."""

    # Identifiants
    file_id: int
    task_id: int

    # Fichiers
    master_path: str
    master_filename: str
    proxy_path: Optional[str] = None

    # Métadonnées techniques (B1/B2)
    duration_frames: int = 0
    timebase: int = 25
    ntsc: bool = False
    timecode: str = "00:00:00:00"
    width: int = 1920
    height: int = 1080

    # Métadonnées audio (B2 ffprobe)
    audio_channels: int = 2
    audio_sample_rate: int = 48000
    is_audio_only: bool = False

    # Métadonnées temporelles (B2 v4.2.1 - pour sync timeline)
    # Hiérarchie de priorité : LTC > metadata > datetime_recorded/file_created_at
    timecode_source: Optional[str] = None    # 'ltc_audio', 'metadata', ou 'bwf'
    timecode_metadata: Optional[str] = None  # Timecode depuis métadonnées FFprobe
    timecode_ltc: Optional[str] = None       # Timecode LTC extrait de l'audio
    ltc_channel: Optional[int] = None        # v4.2.2: Canal LTC (0=left, 1=right, None=pas de LTC)
    datetime_recorded: Optional[str] = None  # ISO format: "2024-12-25T14:32:17Z"
    file_created_at: Optional[str] = None    # Fallback si pas de datetime_recorded

    # Métadonnées descriptives (B3)
    scene: Optional[str] = None
    shot: Optional[str] = None
    take: Optional[str] = None
    camera: Optional[str] = None
    operator: Optional[str] = None  # NOUVEAU: nom du cadreur
    day: Optional[str] = None
    card_name: Optional[str] = None  # v3.0.17: Nom de la carte (ex: "Untitled_01_A7M4_REMI_2026-01-12")
    notes: List[str] = field(default_factory=list)
    notes_times: List[str] = field(default_factory=list)  # Heures des notes pour markers
    rating: int = 0
    good: bool = False
    label_color: Optional[str] = None

    # v3.0.9: Notes matchees avec positions pour markers
    # Liste de dicts: {content, rating, marker_in_frame, marker_out_frame, operator, camera}
    matched_notes: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DayInfo:
    """Informations sur un jour de tournage."""
    day: str  # ex: "J01"
    clips: List[ClipInfo] = field(default_factory=list)
    total_clips: int = 0
    total_duration_frames: int = 0


@dataclass
class ProjectInfo:
    """Informations pour générer un projet complet."""
    project_name: str
    created_at: datetime = field(default_factory=datetime.now)
    days: List[DayInfo] = field(default_factory=list)
    total_clips: int = 0
    cameras: List[str] = field(default_factory=list)
    operators: List[str] = field(default_factory=list)


# =============================================================================
# FONCTIONS DE LECTURE
# =============================================================================

def get_clips_for_card(card_id: str) -> List[ClipInfo]:
    """
    Récupère tous les clips d'une carte B1 avec leurs proxies et notes.

    Ne retourne que les fichiers vidéo et audio (rushes).
    Exclut les images et métadonnées.

    Combine les données de:
    - B1: fichiers master transférés (via card_id)
    - B2: proxies générés
    - B3: notes terrain (enrichissement optionnel)

    Args:
        card_id: ID de la carte B1

    Returns:
        Liste de ClipInfo
    """
    db = get_db()
    clips = []

    # Extensions vidéo et audio acceptées
    VIDEO_AUDIO_EXTENSIONS = {
        '.mp4', '.mov', '.mxf', '.avi', '.r3d', '.braw', '.mkv', '.m4v',
        '.wav', '.mp3', '.aac', '.aiff', '.flac'
    }

    # Récupérer la carte pour ses métadonnées
    card = db.get_b1_card(card_id)
    if not card:
        logger.warning(f"Card {card_id} not found in B1")
        return clips

    camera = card.get("camera", "")
    shoot_date = card.get("shoot_date", "")
    cadreur = card.get("cadreur", "")

    # Récupérer les fichiers de cette carte
    b1_files = db.get_b1_files(card_id)
    if not b1_files:
        logger.warning(f"No files found for card {card_id} in B1")
        return clips

    # Récupérer les notes B3 pour ce jour/caméra (enrichissement)
    b3_notes = db.get_b3_notes(day=shoot_date, camera=camera) if shoot_date else []

    for file_data in b1_files:
        file_path = file_data.get("file_path", "")

        # Filtrer: ne garder que les fichiers vidéo/audio
        ext = file_path.lower().split('.')[-1] if '.' in file_path else ''
        if f'.{ext}' not in VIDEO_AUDIO_EXTENSIONS:
            continue

        file_id = file_data.get("id", 0)
        filename = file_path.split("/")[-1] if "/" in file_path else file_path
        file_hash = file_data.get("quick_hash", "")

        # Chercher le proxy correspondant dans B2
        proxy_data = db.get_b2_proxy_by_source(file_hash) if file_hash else None

        # Notes B3 (contenu combiné)
        notes_content = [n.get("content", "") for n in b3_notes if n.get("content")]
        rating = max([n.get("rating", 0) for n in b3_notes], default=0) if b3_notes else 0

        # Créer le ClipInfo
        clip = ClipInfo(
            file_id=file_id,
            task_id=0,
            master_path=file_path,
            master_filename=filename,
            proxy_path=proxy_data.get("proxy_path") if proxy_data else None,
            duration_frames=0,
            timebase=25,
            ntsc=False,
            timecode="00:00:00:00",
            width=1920,
            height=1080,
            camera=camera,
            day=shoot_date,
            notes=notes_content,
            rating=rating,
            good=rating >= 4,
        )

        clips.append(clip)

    logger.info(f"Retrieved {len(clips)} clips for card {card_id}")
    return clips


def get_clips_for_task(task_id: int) -> List[ClipInfo]:
    """
    DEPRECATED: B1 utilise des cards, pas des tasks.
    Cette fonction est conservée pour compatibilité mais retourne une liste vide.

    Utilisez get_clips_for_card() ou get_clips_for_day() à la place.
    """
    logger.warning(f"get_clips_for_task() is deprecated. B1 uses cards, not tasks. Use get_clips_for_card() instead.")
    return []


def get_clips_for_day(day: str) -> List[ClipInfo]:
    """
    Récupère tous les clips d'un jour de tournage.

    Source primaire: B2 prep_files (chemins absolus + classification FFprobe)
    Fallback: B1 files + cards (si B2 n'a pas scanné ce jour)
    Enrichissement optionnel: B3 notes

    Args:
        day: Jour de tournage (format YYYY-MM-DD, ex: "2025-12-13")

    Returns:
        Liste de ClipInfo
    """
    db = get_db()
    clips = []

    # Récupérer les notes B3 pour ce jour (enrichissement optionnel)
    b3_notes = db.get_b3_notes(day=day)
    notes_by_camera = {}
    for note in b3_notes:
        camera = note.get("camera", "")
        if camera not in notes_by_camera:
            notes_by_camera[camera] = []
        notes_by_camera[camera].append(note)

    # =================================================================
    # TENTATIVE 1: B2 comme source primaire (a les chemins absolus)
    # =================================================================
    # Récupérer uniquement VIDEO_MASTER et AUDIO (pas les PHOTO/SYSTEM)
    b2_video_files = db.get_b2_files_for_day(day, classification="VIDEO_MASTER")
    b2_audio_files = db.get_b2_files_for_day(day, classification="AUDIO")
    b2_files = b2_video_files + b2_audio_files

    if b2_files:
        logger.info(f"Using B2 as source: {len(b2_files)} files for day {day}")

        for file_data in b2_files:
            file_id = file_data.get("id", 0)
            task_id = file_data.get("task_id", 0)

            # Chemin absolu converti pour macOS SMB
            absolute_path = file_data.get("absolute_path", "")
            master_path = convert_docker_to_macos_path(absolute_path)

            filename = file_data.get("filename", "")
            camera = file_data.get("camera", "")
            shoot_date = file_data.get("shoot_date", day)

            # Métadonnées FFprobe depuis B2
            duration_ms = file_data.get("duration_ms", 0) or 0
            framerate_str = file_data.get("framerate", "25") or "25"
            try:
                framerate = float(framerate_str)
            except:
                framerate = 25.0

            # Calculer duration_frames
            duration_frames = int((duration_ms / 1000) * framerate) if duration_ms else 0

            # Timebase depuis framerate
            timebase = int(round(framerate)) if framerate else 25

            # Dimensions
            width = file_data.get("width", 1920) or 1920
            height = file_data.get("height", 1080) or 1080

            # Chercher le proxy dans B2 (via file_hash)
            file_hash = file_data.get("file_hash", "")
            proxy_data = db.get_b2_proxy_by_source(file_hash) if file_hash else None
            proxy_path = None
            if proxy_data:
                proxy_path = convert_docker_to_macos_path(proxy_data.get("proxy_path", ""))

            # Métadonnées audio depuis B2 ffprobe
            audio_channels = file_data.get("audio_channels", 2) or 2
            audio_sample_rate = file_data.get("audio_sample_rate", 48000) or 48000
            is_audio_only = file_data.get("is_audio_only", False)

            # Timecodes depuis B2 v4.2.1 - Priorité: LTC > metadata > fallback
            timecode_ltc = file_data.get("timecode_ltc", "") or ""
            timecode_metadata = file_data.get("timecode_metadata", "") or ""
            timecode_start = file_data.get("timecode_start", "") or ""
            timecode_source = file_data.get("timecode_source", "") or ""
            # v4.2.2: Canal contenant le signal LTC (pour séparation audio)
            ltc_channel = file_data.get("ltc_channel")  # None si pas de LTC

            # Métadonnées temporelles pour sync (fallback si pas de timecode)
            datetime_recorded = file_data.get("datetime_recorded", "")
            file_created_at = file_data.get("file_created_at", "")

            # v3.2.3: Sélectionner le meilleur timecode de DÉBUT
            # Sources LTC/metadata = début direct
            # Sources filename/datetime = fin, on soustrait la durée pour obtenir le début
            duration_seconds = duration_ms / 1000.0 if duration_ms else 0.0
            best_timecode = _select_best_timecode(
                timecode_ltc=timecode_ltc,
                timecode_metadata=timecode_metadata,
                timecode_start=timecode_start,
                datetime_recorded=datetime_recorded,
                filename=filename,
                duration_seconds=duration_seconds
            )

            # Opérateur depuis B2 task
            operator = file_data.get("operator", "")

            # v3.0.17: Extraire le nom de carte depuis source_path
            # Ex: "/app/mnt_data/.../Untitled_02_FX6_REMI_2026-01-12" -> "Untitled_02_FX6_REMI_2026-01-12"
            source_path = file_data.get("source_path", "")
            card_name = source_path.rstrip("/").split("/")[-1] if source_path else ""

            # Enrichir avec notes B3
            notes_content = []
            notes_times = []
            rating = 0
            if camera in notes_by_camera:
                for note in notes_by_camera[camera]:
                    if note.get("content"):
                        notes_content.append(note.get("content"))
                        # Garder l'heure de la note pour calculer position marker
                        note_time = note.get("time", "") or note.get("created_at", "")
                        notes_times.append(note_time)
                    note_rating = note.get("rating", 0)
                    if note_rating > rating:
                        rating = note_rating

            # Créer le ClipInfo
            clip = ClipInfo(
                file_id=file_id,
                task_id=task_id,
                master_path=master_path,
                master_filename=filename,
                proxy_path=proxy_path,
                duration_frames=duration_frames,
                timebase=timebase,
                ntsc=False,
                timecode=best_timecode,  # Meilleur timecode selon priorité v4.2.1
                width=width,
                height=height,
                audio_channels=audio_channels,
                audio_sample_rate=audio_sample_rate,
                is_audio_only=is_audio_only,
                # Champs timecode détaillés pour debug/sync avancé
                timecode_source=timecode_source,
                timecode_metadata=timecode_metadata,
                timecode_ltc=timecode_ltc,
                ltc_channel=ltc_channel,
                datetime_recorded=datetime_recorded,
                file_created_at=file_created_at,
                camera=camera,
                operator=operator,
                day=shoot_date,
                card_name=card_name,  # v3.0.17: nom de carte pour structure bins
                notes=notes_content,
                notes_times=notes_times,
                rating=rating,
                good=rating >= 4,
            )

            clips.append(clip)

        logger.info(f"Retrieved {len(clips)} clips from B2 for day {day}")
        return clips

    # =================================================================
    # FALLBACK: B1 (si B2 n'a pas de données pour ce jour)
    # Note: B1 a des chemins relatifs, on log un warning
    # =================================================================
    logger.warning(f"No B2 data for day {day}, falling back to B1 (paths may be relative)")

    b1_files = db.get_b1_files_with_card_info(shoot_date=day)

    if not b1_files:
        logger.warning(f"No files found for day {day} in B1 or B2")
        return clips

    logger.info(f"Found {len(b1_files)} files in B1 for day {day}")

    for file_data in b1_files:
        file_id = file_data.get("id", 0)
        file_path = file_data.get("file_path", "")
        card_id = file_data.get("card_id", "")

        # B1 stocke des chemins relatifs - on ne peut pas reconstruire facilement
        # Le fichier XML aura des chemins incomplets
        filename = file_path.split("/")[-1] if "/" in file_path else file_path

        # Métadonnées depuis la carte B1
        camera = file_data.get("camera", "")
        shoot_date = file_data.get("shoot_date", day)
        cadreur = file_data.get("cadreur", "")

        # Chercher le proxy dans B2 (via quick_hash)
        file_hash = file_data.get("quick_hash", "")
        proxy_data = db.get_b2_proxy_by_source(file_hash) if file_hash else None

        # Enrichir avec notes B3
        notes_content = []
        rating = 0
        if camera in notes_by_camera:
            for note in notes_by_camera[camera]:
                if note.get("content"):
                    notes_content.append(note.get("content"))
                note_rating = note.get("rating", 0)
                if note_rating > rating:
                    rating = note_rating

        # Créer le ClipInfo (avec chemin relatif - problématique)
        clip = ClipInfo(
            file_id=file_id,
            task_id=0,
            master_path=file_path,  # Chemin relatif de B1
            master_filename=filename,
            proxy_path=proxy_data.get("proxy_path") if proxy_data else None,
            duration_frames=0,
            timebase=25,
            ntsc=False,
            timecode="00:00:00:00",
            width=1920,
            height=1080,
            camera=camera,
            day=shoot_date,
            notes=notes_content,
            rating=rating,
            good=rating >= 4,
        )

        clips.append(clip)

    logger.info(f"Retrieved {len(clips)} clips from B1 (fallback) for day {day}")
    return clips


def get_project_info(
    card_id: Optional[str] = None,
    days: Optional[List[str]] = None,
    project_name: str = "Untitled"
) -> ProjectInfo:
    """
    Construit les informations complètes pour un projet.

    Args:
        card_id: ID de carte B1 pour filtrer (optionnel)
        days: Liste de jours pour filtrer (format YYYY-MM-DD)
        project_name: Nom du projet

    Returns:
        ProjectInfo avec tous les clips organisés par jour
    """
    project = ProjectInfo(project_name=project_name)
    all_clips: List[ClipInfo] = []

    if card_id:
        all_clips = get_clips_for_card(card_id)
    elif days:
        for day in days:
            day_clips = get_clips_for_day(day)
            all_clips.extend(day_clips)
    else:
        # Récupérer les jours disponibles depuis B1
        db = get_db()
        available_days = db.get_b1_available_days()
        for day_data in available_days[:10]:  # Limiter à 10 jours
            day = day_data.get("day")
            if day:
                day_clips = get_clips_for_day(day)
                all_clips.extend(day_clips)

    # Organiser par jour
    days_dict: Dict[str, DayInfo] = {}
    cameras = set()
    operators = set()

    for clip in all_clips:
        day_key = clip.day or "Sans_Jour"

        if day_key not in days_dict:
            days_dict[day_key] = DayInfo(day=day_key)

        days_dict[day_key].clips.append(clip)
        days_dict[day_key].total_clips += 1
        days_dict[day_key].total_duration_frames += clip.duration_frames

        if clip.camera:
            cameras.add(clip.camera)

    # Construire le projet
    project.days = sorted(days_dict.values(), key=lambda d: d.day)
    project.total_clips = len(all_clips)
    project.cameras = sorted(cameras)

    logger.info(
        f"Project '{project_name}': {project.total_clips} clips, "
        f"{len(project.days)} days, {len(project.cameras)} cameras"
    )

    return project


def get_files_with_proxies(task_id: int) -> List[Dict[str, Any]]:
    """
    Récupère les fichiers avec leurs proxies pour une tâche.

    Retourne une liste simplifiée pour le mapping master/proxy.

    Args:
        task_id: ID de la tâche

    Returns:
        Liste de dictionnaires {master_path, proxy_path, has_proxy}
    """
    db = get_db()
    result = []

    b1_files = db.get_b1_files(task_id)

    for file_data in b1_files:
        file_hash = file_data.get("sha256_hash", "")
        master_path = file_data.get("path", file_data.get("absolute_path", ""))

        proxy_data = db.get_b2_proxy_by_source(file_hash) if file_hash else None
        proxy_path = proxy_data.get("proxy_path") if proxy_data else None

        result.append({
            "master_path": master_path,
            "master_filename": file_data.get("filename", ""),
            "proxy_path": proxy_path,
            "has_proxy": proxy_path is not None
        })

    return result


def get_notes_summary(task_id: Optional[int] = None, day: Optional[str] = None) -> Dict[str, Any]:
    """
    Récupère un résumé des notes pour une tâche ou un jour.

    Args:
        task_id: ID de la tâche (optionnel)
        day: Jour de tournage (optionnel)

    Returns:
        Dictionnaire avec statistiques des notes
    """
    db = get_db()

    if task_id:
        notes = db.get_b3_notes_for_task(task_id)
    elif day:
        notes = db.get_b3_notes(day=day)
    else:
        notes = db.get_b3_notes()

    # Calculer les statistiques
    total = len(notes)
    by_camera = {}
    by_rating = {i: 0 for i in range(6)}  # 0-5 étoiles

    for note in notes:
        camera = note.get("camera", "Unknown")
        by_camera[camera] = by_camera.get(camera, 0) + 1

        rating = note.get("rating", 0)
        if 0 <= rating <= 5:
            by_rating[rating] += 1

    return {
        "total_notes": total,
        "by_camera": by_camera,
        "by_rating": by_rating,
        "good_notes": by_rating[4] + by_rating[5],  # 4+ étoiles
    }
