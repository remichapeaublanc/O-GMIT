"""
O-GMIT B4 Edit - Note Matching System v3.0.20
==============================================
Algorithme de matching notes B3 vers clips avec hierarchie stricte:
1. CADREUR (obligatoire) - note.operator doit matcher un operator des taches
2. CAMERA - note.camera doit matcher une camera du cadreur
3. TIMING - note.time doit etre dans l'intervalle du clip (+/- 15 min tolerance)

Regles:
- Note sans cadreur match -> IGNORED (pas de marker)
- Note avec cadreur OK mais camera KO -> ORPHAN_CAMERA (marker sequence)
- Note avec cadreur+camera OK mais timing KO -> ORPHAN_TIME (marker sequence)
- Note avec match complet -> MATCHED (marker clip + sequence)

Duree markers: configurable (defaut 5 minutes) CENTREES autour de l'heure de la note
Ex: note a 10:20, duree 5min -> marker de 10:17:30 a 10:22:30

Anti-chevauchement (v3.0.19):
- Si deux markers se chevauchent, on calcule le point milieu entre leurs centres
- Le marker gauche finit au milieu, le marker droit commence au milieu
- Applique separement aux markers sequence et aux markers clip (par clip)

Version: 3.0.20
Date: 2026-01-13

Changelog v3.0.20:
- AJOUT: load_sequence_config() pour resolution/fps sequence depuis config
- AJOUT: Logique de priorite: choix UI > config > premier fichier

Changelog v3.0.19:
- AJOUT: Chargement duree markers depuis shared/config/constants.yaml
- AJOUT: Systeme anti-chevauchement (resolve_marker_overlaps)
- AJOUT: Applique separement aux markers sequence et clip

Changelog v3.0.14:
- AJOUT: Logging detaille du matching pour debug
- AJOUT: Log clips indexes avec leur timecode
- AJOUT: Log de chaque match avec file_id et distance

Changelog v3.0.13:
- Ajout champs enrichis: other_operators, competitors (depuis B3)
- Format titre: etoiles / cadreur / camera / tags / heure
- Format description: structure multiligne enrichie
- Orphelins: prefixe ⚠️ seulement, garde les etoiles

Changelog v3.0.12:
- FIX CRITIQUE: Markers clips utilisent position RELATIVE (note_time - clip_start)
  au lieu de position absolue. Premiere attend des positions relatives au debut du clip.
- Les markers sequence restent en position absolue (correct)

Changelog v3.0.11:
- Duree markers: 10min -> 5min
- Position: centree autour de l'heure (±2.5min au lieu de 10min avant)
- Clip markers: position absolue basee sur timecode (pas relative) [BUG]

Changelog v3.0.10:
- FIX: Lecture colonne 'time' au lieu de 'time_of_day' dans B3
"""

import logging
import os
import re
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field
from collections import defaultdict

import yaml

logger = logging.getLogger(__name__)

# Tolerance pour le matching temporel (en secondes)
MATCHING_TOLERANCE_SECONDS = 15 * 60  # 15 minutes

# Duree des markers (valeurs par defaut, ecrasees par la config si disponible)
# La config est chargee dynamiquement via load_marker_config()
DEFAULT_MARKER_DURATION_MINUTES = 5
MARKER_DURATION_SECONDS = DEFAULT_MARKER_DURATION_MINUTES * 60
MARKER_HALF_DURATION_SECONDS = MARKER_DURATION_SECONDS / 2


def load_marker_config() -> Dict[str, Any]:
    """
    Charge la configuration des markers depuis shared/config/constants.yaml.

    Returns:
        Dict avec marker_duration_minutes (defaut: 5)
    """
    # Chemin vers constants.yaml (depuis api/src/ vers shared/config/)
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
        "shared", "config", "constants.yaml"
    )

    defaults = {"marker_duration_minutes": DEFAULT_MARKER_DURATION_MINUTES}

    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
            b4_config = config.get("b4_edit", {})
            duration = b4_config.get("marker_duration_minutes", defaults["marker_duration_minutes"])
            logger.info(f"Loaded marker config: duration={duration} minutes from {config_path}")
            return {"marker_duration_minutes": duration}
    except Exception as e:
        logger.warning(f"Could not load marker config from {config_path}: {e}, using defaults")
        return defaults


def load_sequence_config() -> Dict[str, Any]:
    """
    Charge la configuration de sequence depuis shared/config/constants.yaml (v3.0.20).

    Returns:
        Dict avec sequence_width, sequence_height, sequence_timebase
        Defauts: 3840x2160 @ 25 fps (4K UHD PAL)
    """
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
        "shared", "config", "constants.yaml"
    )

    defaults = {
        "sequence_width": 3840,
        "sequence_height": 2160,
        "sequence_timebase": 25
    }

    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
            b4_config = config.get("b4_edit", {})
            result = {
                "sequence_width": b4_config.get("sequence_width", defaults["sequence_width"]),
                "sequence_height": b4_config.get("sequence_height", defaults["sequence_height"]),
                "sequence_timebase": b4_config.get("sequence_timebase", defaults["sequence_timebase"])
            }
            logger.info(
                f"Loaded sequence config: {result['sequence_width']}x{result['sequence_height']} "
                f"@ {result['sequence_timebase']} fps from {config_path}"
            )
            return result
    except Exception as e:
        logger.warning(f"Could not load sequence config from {config_path}: {e}, using defaults")
        return defaults


@dataclass
class NoteMatchResult:
    """Resultat du matching d'une note avec les clips."""

    # Identifiant note
    note_id: str
    content: str
    rating: int
    operator: str
    camera: Optional[str]
    time: Optional[str]  # Format "HH:MM:SS" ou "HH:MM"

    # v3.0.13: Champs enrichis pour format markers
    other_operators: Optional[str] = None  # JSON array: ["SANDRO", "JULES"]
    competitors: Optional[str] = None  # JSON array: ["20", "69"]

    # Resultat du matching
    status: str = ""  # "MATCHED", "ORPHAN_CAMERA", "ORPHAN_TIME", "IGNORED"
    reason: str = ""  # Explication du statut

    # Si MATCHED - infos du clip
    matched_clip_id: Optional[str] = None
    matched_clip_filename: Optional[str] = None

    # Position du marker (en frames) - CENTREE autour de l'heure de la note
    # Pour clip: position RELATIVE (note_time - clip_start) - Premiere l'attend ainsi
    # Pour sequence: position absolue dans la timeline
    marker_in_frame: Optional[int] = None  # Debut du marker (2.5 min avant note)
    marker_out_frame: Optional[int] = None  # Fin du marker (2.5 min apres note)

    # Position dans la sequence (pour tous sauf IGNORED)
    sequence_position_frames: Optional[int] = None


@dataclass
class MatchingReport:
    """Rapport de matching notes -> clips."""

    total_notes: int = 0
    matched_count: int = 0
    orphan_camera_count: int = 0
    orphan_time_count: int = 0
    ignored_count: int = 0

    # Details des notes ignorees (pour debug)
    ignored_notes: List[Dict[str, str]] = field(default_factory=list)

    def add_ignored(self, operator: str, reason: str):
        self.ignored_notes.append({"operator": operator, "reason": reason})


def timecode_to_seconds(tc: str) -> Optional[float]:
    """
    Convertit un timecode ou une heure en secondes.

    Formats supportes:
    - "HH:MM:SS:FF" (timecode avec frames)
    - "HH:MM:SS" (heure)
    - "HH:MM" (heure sans secondes)
    - "HHhMM" (format affichage B3)

    Args:
        tc: Timecode ou heure

    Returns:
        Nombre de secondes depuis minuit, ou None si format invalide
    """
    if not tc or not tc.strip():
        return None

    tc = tc.strip()

    # Format "HHhMM" (ex: "15h27")
    match = re.match(r'^(\d{1,2})h(\d{2})$', tc)
    if match:
        hours, minutes = int(match.group(1)), int(match.group(2))
        return hours * 3600 + minutes * 60

    # Formats avec ":" separateur
    parts = tc.split(':')

    if len(parts) == 4:
        # HH:MM:SS:FF - timecode avec frames (ignorer les frames)
        try:
            hours, minutes, seconds = int(parts[0]), int(parts[1]), int(parts[2])
            return hours * 3600 + minutes * 60 + seconds
        except ValueError:
            return None

    elif len(parts) == 3:
        # HH:MM:SS
        try:
            hours, minutes, seconds = int(parts[0]), int(parts[1]), int(parts[2])
            return hours * 3600 + minutes * 60 + seconds
        except ValueError:
            return None

    elif len(parts) == 2:
        # HH:MM
        try:
            hours, minutes = int(parts[0]), int(parts[1])
            return hours * 3600 + minutes * 60
        except ValueError:
            return None

    return None


def seconds_to_frames(seconds: float, timebase: int = 25) -> int:
    """Convertit des secondes en frames."""
    return int(seconds * timebase)


def frames_to_seconds(frames: int, timebase: int = 25) -> float:
    """Convertit des frames en secondes."""
    return frames / timebase


def calculate_clip_end_seconds(clip_tc_seconds: float, duration_frames: int, timebase: int) -> float:
    """Calcule la fin d'un clip en secondes."""
    duration_seconds = frames_to_seconds(duration_frames, timebase)
    return clip_tc_seconds + duration_seconds


def is_note_in_clip_interval(
    note_seconds: float,
    clip_start_seconds: float,
    clip_end_seconds: float,
    tolerance_seconds: float = MATCHING_TOLERANCE_SECONDS
) -> bool:
    """
    Verifie si l'heure de la note est dans l'intervalle du clip (+/- tolerance).

    Args:
        note_seconds: Heure de la note en secondes
        clip_start_seconds: Debut du clip en secondes
        clip_end_seconds: Fin du clip en secondes
        tolerance_seconds: Tolerance en secondes (defaut 15 min)

    Returns:
        True si la note est dans l'intervalle etendu
    """
    return (clip_start_seconds - tolerance_seconds) <= note_seconds <= (clip_end_seconds + tolerance_seconds)


def calculate_time_distance(note_seconds: float, clip_start_seconds: float, clip_end_seconds: float) -> float:
    """
    Calcule la distance temporelle entre une note et un clip.

    Returns:
        0 si la note est dans le clip, sinon la distance minimale aux bornes
    """
    if clip_start_seconds <= note_seconds <= clip_end_seconds:
        return 0.0

    return min(abs(note_seconds - clip_start_seconds), abs(note_seconds - clip_end_seconds))


def resolve_marker_overlaps(
    results: List["NoteMatchResult"],
    seq_timebase: int,
    marker_duration_minutes: float
) -> List["NoteMatchResult"]:
    """
    Resout les chevauchements de markers en ajustant leurs bornes.

    Algorithme (cascade):
    1. Trier les markers par position centre
    2. Pour chaque paire consecutive qui se chevauche:
       - Calculer le point milieu entre les deux centres
       - Le marker de gauche finit au milieu
       - Le marker de droite commence au milieu

    Applique separement aux:
    - Markers SEQUENCE: tous les markers (ORPHAN_CAMERA, ORPHAN_TIME, MATCHED)
    - Markers CLIP: groupes par matched_clip_id (seulement MATCHED)

    Args:
        results: Liste des NoteMatchResult
        seq_timebase: Timebase de la sequence
        marker_duration_minutes: Duree des markers en minutes

    Returns:
        Liste modifiee avec markers sans chevauchement
    """
    if len(results) <= 1:
        return results

    half_duration_seconds = (marker_duration_minutes * 60) / 2
    half_duration_frames = seconds_to_frames(half_duration_seconds, seq_timebase)

    # ==========================================================================
    # 1. MARKERS SEQUENCE (tous les markers ont une position sequence)
    # ==========================================================================
    # Filtrer les markers avec position sequence valide (exclure IGNORED)
    seq_markers = [r for r in results if r.sequence_position_frames is not None and r.status != "IGNORED"]

    if len(seq_markers) > 1:
        # Trier par position centre (sequence_position_frames)
        seq_markers.sort(key=lambda r: r.sequence_position_frames or 0)

        overlaps_resolved = 0
        for i in range(len(seq_markers) - 1):
            current = seq_markers[i]
            next_marker = seq_markers[i + 1]

            # Positions centres
            center_current = current.sequence_position_frames or 0
            center_next = next_marker.sequence_position_frames or 0

            # Bornes theoriques (sans chevauchement)
            current_out_theoretical = center_current + half_duration_frames
            next_in_theoretical = center_next - half_duration_frames

            # Si chevauchement: current_out > next_in
            if current_out_theoretical > next_in_theoretical:
                # Calculer le point milieu entre les centres
                midpoint = (center_current + center_next) // 2

                # Ajuster les bornes pour les markers ORPHAN_* (pas MATCHED car leurs
                # marker_in/out sont relatifs au clip, pas a la sequence)
                if current.status in ("ORPHAN_CAMERA", "ORPHAN_TIME"):
                    current.marker_out_frame = midpoint
                if next_marker.status in ("ORPHAN_CAMERA", "ORPHAN_TIME"):
                    next_marker.marker_in_frame = midpoint

                overlaps_resolved += 1

        if overlaps_resolved > 0:
            logger.info(f"Resolved {overlaps_resolved} sequence marker overlaps")

    # ==========================================================================
    # 2. MARKERS CLIP (groupes par matched_clip_id, seulement MATCHED)
    # ==========================================================================
    matched_results = [r for r in results if r.status == "MATCHED" and r.matched_clip_id]

    if matched_results:
        # Grouper par clip
        clips_markers: Dict[str, List[NoteMatchResult]] = defaultdict(list)
        for r in matched_results:
            if r.matched_clip_id:
                clips_markers[r.matched_clip_id].append(r)

        total_clip_overlaps = 0

        # Pour chaque clip, resoudre les chevauchements
        for clip_id, clip_markers in clips_markers.items():
            if len(clip_markers) <= 1:
                continue

            # Trier par position centre du marker clip
            # Le centre approximatif est: (marker_in_frame + marker_out_frame) / 2
            clip_markers.sort(key=lambda r: ((r.marker_in_frame or 0) + (r.marker_out_frame or 0)) / 2)

            for i in range(len(clip_markers) - 1):
                current = clip_markers[i]
                next_marker = clip_markers[i + 1]

                current_out = current.marker_out_frame or 0
                next_in = next_marker.marker_in_frame or 0

                # Si chevauchement: current_out > next_in
                if current_out > next_in:
                    # Calculer le point milieu entre les centres des markers
                    center_current = ((current.marker_in_frame or 0) + (current.marker_out_frame or 0)) / 2
                    center_next = ((next_marker.marker_in_frame or 0) + (next_marker.marker_out_frame or 0)) / 2
                    midpoint = int((center_current + center_next) / 2)

                    # Ajuster les bornes
                    current.marker_out_frame = midpoint
                    next_marker.marker_in_frame = midpoint

                    total_clip_overlaps += 1

        if total_clip_overlaps > 0:
            logger.info(f"Resolved {total_clip_overlaps} clip marker overlaps")

    return results


def match_notes_to_clips(
    notes: List[Dict[str, Any]],
    clips: List[Any],  # List[ClipInfo]
    seq_timebase: int = 25
) -> Tuple[List[NoteMatchResult], MatchingReport]:
    """
    Effectue le matching des notes B3 vers les clips avec hierarchie stricte.

    Hierarchie de matching:
    1. CADREUR - note.operator doit exister dans les clips importes
    2. CAMERA - note.camera doit correspondre a une camera du cadreur
    3. TIMING - note.time doit etre dans [clip_start - 15min, clip_end + 15min]

    Args:
        notes: Liste des notes B3 du jour
        clips: Liste des ClipInfo du jour
        seq_timebase: Timebase de la sequence (pour calcul des frames)

    Returns:
        Tuple (liste des NoteMatchResult, rapport de matching)
    """
    # v3.0.19: Charger la config markers depuis constants.yaml
    marker_config = load_marker_config()
    marker_duration_minutes = marker_config["marker_duration_minutes"]
    marker_half_duration_seconds = (marker_duration_minutes * 60) / 2

    results = []
    report = MatchingReport(total_notes=len(notes))

    if not clips:
        logger.warning("No clips provided for matching")
        for note in notes:
            results.append(NoteMatchResult(
                note_id=note.get("id", ""),
                content=note.get("content", ""),
                rating=note.get("rating", 0),
                operator=note.get("operator", ""),
                camera=note.get("camera"),
                time=note.get("time"),
                other_operators=note.get("other_operators"),
                competitors=note.get("competitors"),
                status="IGNORED",
                reason="Aucun clip disponible"
            ))
            report.ignored_count += 1
            report.add_ignored(note.get("operator", ""), "Aucun clip disponible")
        return results, report

    # 1. Construire le set des cadreurs importes
    imported_operators = set()
    for clip in clips:
        op = getattr(clip, 'operator', None)
        if op:
            imported_operators.add(op.upper())

    logger.info(f"Imported operators: {imported_operators}")

    # 2. Construire le mapping cadreur -> cameras
    operator_cameras = defaultdict(set)
    for clip in clips:
        op = getattr(clip, 'operator', None)
        cam = getattr(clip, 'camera', None)
        if op and cam:
            operator_cameras[op.upper()].add(cam.upper())

    # 3. Construire le mapping (cadreur, camera) -> clips avec leurs timecodes
    clips_by_operator_camera = defaultdict(list)
    for clip in clips:
        op = getattr(clip, 'operator', None)
        cam = getattr(clip, 'camera', None)
        if op and cam:
            # Obtenir le timecode du clip
            clip_tc = getattr(clip, 'timecode_ltc', None) or getattr(clip, 'timecode_metadata', None) or getattr(clip, 'timecode', None)
            clip_tc_seconds = timecode_to_seconds(clip_tc) if clip_tc else None

            duration_frames = getattr(clip, 'duration_frames', 0) or 0
            timebase = getattr(clip, 'timebase', 25) or 25

            # v3.0.14: Log chaque clip avec son timecode pour debug
            filename = getattr(clip, 'master_filename', 'unknown')
            file_id = getattr(clip, 'file_id', 'unknown')
            logger.info(
                f"Clip indexed: {filename} (file_id={file_id}) "
                f"operator={op.upper()}, camera={cam.upper()}, "
                f"tc={clip_tc} ({clip_tc_seconds}s), duration={duration_frames}f"
            )

            clips_by_operator_camera[(op.upper(), cam.upper())].append({
                'clip': clip,
                'tc_seconds': clip_tc_seconds,
                'duration_frames': duration_frames,
                'timebase': timebase
            })

    # 4. Matcher chaque note
    for note in notes:
        note_id = note.get("id", "")
        content = note.get("content", "")
        rating = note.get("rating", 0)
        note_operator = (note.get("operator") or "").upper()
        note_camera = (note.get("camera") or "").upper() if note.get("camera") else None
        note_time = note.get("time") or note.get("time_of_day") or ""

        # v3.0.13: Champs enrichis pour format markers
        other_operators = note.get("other_operators")  # JSON string ou None
        competitors = note.get("competitors")  # JSON string ou None

        # Convertir l'heure de la note en secondes
        note_seconds = timecode_to_seconds(note_time)

        # FILTRE 1: Cadreur
        if not note_operator or note_operator not in imported_operators:
            results.append(NoteMatchResult(
                note_id=note_id,
                content=content,
                rating=rating,
                operator=note_operator,
                camera=note_camera,
                time=note_time,
                other_operators=other_operators,
                competitors=competitors,
                status="IGNORED",
                reason=f"Cadreur '{note_operator}' pas dans les taches importees ({imported_operators})"
            ))
            report.ignored_count += 1
            report.add_ignored(note_operator, f"Pas dans les taches importees")
            continue

        # FILTRE 2: Camera
        if note_camera and note_camera not in operator_cameras.get(note_operator, set()):
            # Camera specifiee mais pas trouvee pour ce cadreur -> ORPHAN_CAMERA
            # Calculer position CENTREE sur sequence si heure disponible
            seq_position = seconds_to_frames(note_seconds, seq_timebase) if note_seconds else 0
            half_duration_frames = seconds_to_frames(marker_half_duration_seconds, seq_timebase)
            marker_in = max(0, seq_position - half_duration_frames)
            marker_out = seq_position + half_duration_frames

            results.append(NoteMatchResult(
                note_id=note_id,
                content=content,
                rating=rating,
                operator=note_operator,
                camera=note_camera,
                time=note_time,
                other_operators=other_operators,
                competitors=competitors,
                status="ORPHAN_CAMERA",
                reason=f"Camera '{note_camera}' pas trouvee pour {note_operator} (cameras: {operator_cameras.get(note_operator, set())})",
                marker_in_frame=marker_in,
                marker_out_frame=marker_out,
                sequence_position_frames=seq_position
            ))
            report.orphan_camera_count += 1
            continue

        # FILTRE 3: Timing - chercher un clip qui matche
        # Si pas de camera specifiee, chercher dans toutes les cameras du cadreur
        search_cameras = [note_camera] if note_camera else list(operator_cameras.get(note_operator, []))

        best_match = None
        best_distance = float('inf')

        for search_cam in search_cameras:
            if not search_cam:
                continue

            candidate_clips = clips_by_operator_camera.get((note_operator, search_cam), [])

            for clip_data in candidate_clips:
                clip_tc_seconds = clip_data['tc_seconds']

                if clip_tc_seconds is None:
                    # Clip sans timecode - ne peut pas matcher par timing
                    continue

                if note_seconds is None:
                    # Note sans heure - ne peut pas matcher par timing
                    continue

                clip_end_seconds = calculate_clip_end_seconds(
                    clip_tc_seconds,
                    clip_data['duration_frames'],
                    clip_data['timebase']
                )

                if is_note_in_clip_interval(note_seconds, clip_tc_seconds, clip_end_seconds):
                    distance = calculate_time_distance(note_seconds, clip_tc_seconds, clip_end_seconds)
                    if distance < best_distance:
                        best_distance = distance
                        best_match = clip_data

        if best_match:
            # MATCH COMPLET
            clip = best_match['clip']
            clip_tc_seconds = best_match['tc_seconds']
            clip_timebase = best_match['timebase']
            matched_filename = getattr(clip, 'master_filename', '')
            matched_file_id = str(getattr(clip, 'file_id', ''))

            # v3.0.14: Log detaille du matching pour debug
            logger.info(
                f"MATCH: Note '{content[:30]}' ({note_time}) -> Clip '{matched_filename}' "
                f"(file_id={matched_file_id}, tc={clip_tc_seconds:.0f}s, distance={best_distance:.0f}s)"
            )

            # v3.0.12: Position RELATIVE pour les markers clip (note_time - clip_start)
            # Premiere attend des positions relatives au debut du clip
            # Ex: clip demarre a 14:00, note a 14:10 -> marker a position 600 secondes
            relative_seconds = (note_seconds - clip_tc_seconds) if (note_seconds and clip_tc_seconds) else 0
            relative_frames = seconds_to_frames(max(0, relative_seconds), clip_timebase)
            half_duration_frames = seconds_to_frames(marker_half_duration_seconds, clip_timebase)

            # Marker CENTRE autour de la position relative (±2.5 min)
            marker_in_clip = max(0, relative_frames - half_duration_frames)
            marker_out_clip = relative_frames + half_duration_frames

            # Position sur sequence (absolue)
            seq_position = seconds_to_frames(note_seconds, seq_timebase) if note_seconds else 0

            # v3.0.14: Log position marker clip
            logger.info(
                f"  -> Clip marker: relative_pos={relative_frames} frames ({relative_seconds:.1f}s), "
                f"in={marker_in_clip}, out={marker_out_clip}"
            )

            results.append(NoteMatchResult(
                note_id=note_id,
                content=content,
                rating=rating,
                operator=note_operator,
                camera=note_camera or getattr(clip, 'camera', ''),
                time=note_time,
                other_operators=other_operators,
                competitors=competitors,
                status="MATCHED",
                reason=f"Match avec {matched_filename}",
                matched_clip_id=matched_file_id,
                matched_clip_filename=matched_filename,
                marker_in_frame=marker_in_clip,
                marker_out_frame=marker_out_clip,
                sequence_position_frames=seq_position
            ))
            report.matched_count += 1
        else:
            # Pas de match timing -> ORPHAN_TIME
            # Marker CENTRE sur sequence
            seq_position = seconds_to_frames(note_seconds, seq_timebase) if note_seconds else 0
            half_duration_frames = seconds_to_frames(marker_half_duration_seconds, seq_timebase)
            marker_in = max(0, seq_position - half_duration_frames)
            marker_out = seq_position + half_duration_frames

            reason = "Heure hors des rushes disponibles"
            if note_seconds is None:
                reason = "Note sans heure specifiee"

            results.append(NoteMatchResult(
                note_id=note_id,
                content=content,
                rating=rating,
                operator=note_operator,
                camera=note_camera,
                time=note_time,
                other_operators=other_operators,
                competitors=competitors,
                status="ORPHAN_TIME",
                reason=reason,
                marker_in_frame=marker_in,
                marker_out_frame=marker_out,
                sequence_position_frames=seq_position
            ))
            report.orphan_time_count += 1

    # Log du rapport
    logger.info(
        f"Note matching complete: {report.matched_count} matched, "
        f"{report.orphan_camera_count} orphan_camera, "
        f"{report.orphan_time_count} orphan_time, "
        f"{report.ignored_count} ignored"
    )

    if report.ignored_notes:
        logger.warning(f"Ignored notes (cadreurs non importes): {report.ignored_notes}")

    # v3.0.19: Resoudre les chevauchements de markers
    results = resolve_marker_overlaps(results, seq_timebase, marker_duration_minutes)

    return results, report


def format_matching_report(report: MatchingReport) -> str:
    """Formate le rapport de matching pour affichage."""
    lines = [
        "RAPPORT MATCHING NOTES:",
        f"  Total notes: {report.total_notes}",
        f"  - Matchees (clip + sequence): {report.matched_count}",
        f"  - Orphelines camera (sequence): {report.orphan_camera_count}",
        f"  - Orphelines timing (sequence): {report.orphan_time_count}",
        f"  - Ignorees (cadreur non importe): {report.ignored_count}",
    ]

    if report.ignored_notes:
        lines.append("  Notes ignorees:")
        for ignored in report.ignored_notes[:5]:  # Max 5 pour ne pas surcharger
            lines.append(f"    - {ignored['operator']}: {ignored['reason']}")
        if len(report.ignored_notes) > 5:
            lines.append(f"    ... et {len(report.ignored_notes) - 5} autres")

    return "\n".join(lines)


# Export public
__all__ = [
    "NoteMatchResult",
    "MatchingReport",
    "match_notes_to_clips",
    "format_matching_report",
    "load_marker_config",
    "load_sequence_config",
    "resolve_marker_overlaps",
    "timecode_to_seconds",
    "seconds_to_frames",
    "MATCHING_TOLERANCE_SECONDS",
    "DEFAULT_MARKER_DURATION_MINUTES",
]
