"""
O-GMIT Brique 4 - Générateur de Projet XML
===========================================
Génère des projets XML FCP7 structurés à partir des données B1/B2/B3.

Fonctionnalités:
- Structure par jour de tournage (depuis B3 notes)
- Structure par caméra
- Attachement automatique des proxies (depuis B2)
- Inclusion des métadonnées de prise de notes

Version: 3.0.20
Date: 2026-01-13

Changelog v3.0.20:
- AJOUT: Résolution et FPS séquence depuis config (constants.yaml)
- AJOUT: Priorité: choix UI > config file > premier clip
- AJOUT: Logs explicites de la source (UI/config/clip) pour debug
"""

import logging
import json
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from xml_generator import FCP7XMLGenerator, get_media_info, MarkerInfo, PREMIERE_MARKER_COLORS
from db import get_db
from db.readers import ClipInfo, get_clips_for_task, get_project_info
from note_matching import (
    match_notes_to_clips, NoteMatchResult, MatchingReport,
    format_matching_report, load_marker_config, load_sequence_config, seconds_to_frames
)

logger = logging.getLogger(__name__)


# =============================================================================
# v3.0.13: HELPERS FORMAT MARKERS
# =============================================================================

def _parse_json_array(json_str: Optional[str]) -> List[str]:
    """Parse une chaîne JSON array en liste Python."""
    if not json_str:
        return []
    try:
        result = json.loads(json_str)
        return result if isinstance(result, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def _format_competitors_tags(competitors: List[str]) -> str:
    """Formate les tags participants: ["20", "69"] -> "#20, #69"."""
    if not competitors:
        return ""
    return ", ".join(f"#{c}" for c in competitors)


def format_marker_title(
    rating: int,
    operator: str,
    camera: Optional[str],
    competitors: Optional[str],
    time: Optional[str],
    is_orphan: bool = False
) -> str:
    """
    v3.0.13: Format titre marker enrichi.

    Format: [⚠️] ★★★ / REMI / FX6 / #20 / 20:20

    Args:
        rating: Nombre d'étoiles (0-5)
        operator: Nom du cadreur
        camera: Nom de la caméra
        competitors: JSON array des tags participants
        time: Heure de la note (HH:MM)
        is_orphan: True si note orpheline (ajoute ⚠️)

    Returns:
        Titre formaté
    """
    parts = []

    # Préfixe orphelin
    if is_orphan:
        parts.append("⚠️")

    # Étoiles
    if rating > 0:
        parts.append("★" * rating)

    # Cadreur
    if operator:
        parts.append(operator)

    # Caméra
    if camera:
        parts.append(camera)

    # Tags participants
    comp_list = _parse_json_array(competitors)
    if comp_list:
        parts.append(_format_competitors_tags(comp_list))

    # Heure
    if time:
        parts.append(time)

    return " / ".join(parts) if parts else "Note"


def format_marker_description(
    content: str,
    rating: int,
    operator: str,
    camera: Optional[str],
    time: Optional[str],
    other_operators: Optional[str],
    competitors: Optional[str],
    is_orphan: bool = False
) -> str:
    """
    v3.0.14: Format description marker enrichie multiligne.

    Format:
    ⚠️ Note orpheline (si orphan)
    ★★★
    Par REMI / FX6 à 20:20
    Avec SANDRO (si autres cadreurs)
    A filmé #20, #69 (si tags)

    Description : "contenu de la note"

    v3.0.14: Utilise CRLF (\\r\\n) pour compatibilite Premiere Pro.

    Args:
        content: Contenu de la note
        rating: Nombre d'étoiles
        operator: Cadreur principal
        camera: Caméra
        time: Heure
        other_operators: JSON array des autres cadreurs
        competitors: JSON array des tags participants
        is_orphan: True si orpheline

    Returns:
        Description formatée multiligne
    """
    lines = []

    # Préfixe orphelin
    if is_orphan:
        lines.append("⚠️ Note orpheline")
        lines.append("")

    # Étoiles
    if rating > 0:
        lines.append("★" * rating)

    # Par CADREUR / CAMERA à HEURE
    par_line_parts = []
    if operator:
        par_line_parts.append(operator)
    if camera:
        par_line_parts.append(camera)
    par_line = "Par " + " / ".join(par_line_parts) if par_line_parts else ""
    if time and par_line:
        par_line += f" à {time}"
    if par_line:
        lines.append(par_line)

    # Avec AUTRES_CADREURS
    other_ops = _parse_json_array(other_operators)
    if other_ops:
        lines.append(f"Avec {', '.join(other_ops)}")

    # A filmé #TAGS
    comp_list = _parse_json_array(competitors)
    if comp_list:
        lines.append(f"A filmé {_format_competitors_tags(comp_list)}")

    # Ligne vide avant description
    if lines:
        lines.append("")

    # Description
    lines.append(f'Description : "{content}"')

    # v3.0.14: Utiliser CRLF pour Premiere Pro (Windows-style line endings)
    return "\r\n".join(lines)


def resolve_sequence_marker_overlaps(
    markers: List[MarkerInfo],
    marker_duration_minutes: float,
    timebase: int
) -> List[MarkerInfo]:
    """
    Résout les chevauchements de markers de séquence.

    v3.0.19: Algorithme anti-chevauchement pour les markers de séquence.
    Quand deux markers se chevauchent, on calcule le point milieu entre
    leurs centres et on ajuste les bornes.

    Args:
        markers: Liste des MarkerInfo
        marker_duration_minutes: Durée configurée des markers
        timebase: Timebase de la séquence

    Returns:
        Liste de MarkerInfo avec les overlaps résolus
    """
    if len(markers) <= 1:
        return markers

    # Trier par position centrale (in + out) / 2
    sorted_markers = sorted(markers, key=lambda m: (m.in_frame + m.out_frame) / 2)

    overlaps_resolved = 0
    for i in range(len(sorted_markers) - 1):
        current = sorted_markers[i]
        next_marker = sorted_markers[i + 1]

        # Si chevauchement: current.out > next.in
        if current.out_frame > next_marker.in_frame:
            # Calculer le point milieu entre les centres
            center_current = (current.in_frame + current.out_frame) / 2
            center_next = (next_marker.in_frame + next_marker.out_frame) / 2
            midpoint = int((center_current + center_next) / 2)

            # Ajuster les bornes
            current.out_frame = midpoint
            next_marker.in_frame = midpoint

            overlaps_resolved += 1

    if overlaps_resolved > 0:
        logger.info(f"Resolved {overlaps_resolved} sequence marker overlaps")

    return sorted_markers


def rating_to_marker_color(rating: int) -> int:
    """
    Convertit un rating (0-5 étoiles) en couleur pproColor pour Premiere Pro.

    Dégradé de blanc (0 étoiles) à rouge vif (5 étoiles).

    v3.0.11: Premiere utilise le format ABGR (pas ARGB!)
    - A = Alpha (toujours 0xFF)
    - B = Blue
    - G = Green
    - R = Red

    Args:
        rating: Nombre d'étoiles (0-5)

    Returns:
        Valeur pproColor ABGR décimale
    """
    # Clamp rating entre 0 et 5
    rating = max(0, min(5, rating))

    # Interpolation linéaire entre blanc et rouge
    # Blanc: RGB(255, 255, 255) → Rouge: RGB(255, 0, 0)
    # On diminue le vert et le bleu progressivement
    t = rating / 5.0  # 0.0 à 1.0

    r = 255
    g = int(255 * (1 - t))  # 255 → 0
    b = int(255 * (1 - t))  # 255 → 0
    a = 255

    # v3.0.11: Convertir en ABGR 32-bit décimal (format Premiere Pro)
    # Ordre: Alpha | Blue | Green | Red
    abgr = (a << 24) | (b << 16) | (g << 8) | r
    return abgr


@dataclass
class ProjectGenerationOptions:
    """Options pour la génération de projet XML."""

    # Structure des bins
    bin_structure: str = "by_day"  # flat, by_day, by_camera, by_day_camera

    # Inclure les proxies comme clips séparés
    include_proxies: bool = False

    # Préfixe pour les bins de jour
    day_bin_prefix: str = "JOUR_"

    # Préfixe pour les bins de caméra
    camera_bin_prefix: str = "CAM_"

    # Inclure les notes comme métadonnées
    include_notes: bool = True

    # Marquer les bons clips (rating >= 4)
    mark_good_clips: bool = True

    # Couleur pour les bons clips
    good_clip_color: str = "Iris"

    # Timebase par défaut si non détecté
    default_timebase: int = 25
    default_ntsc: bool = False

    # v3.0.3: Forcer le timebase de la séquence (ignore le timebase des clips)
    # Si True: séquence toujours en default_timebase (25fps)
    # Si False: séquence prend le timebase du premier clip trouvé
    force_sequence_timebase: bool = True

    # === SÉQUENCES ===
    # Générer une séquence (timeline) par jour
    generate_sequences: bool = True

    # Préfixe pour les noms de séquence
    sequence_prefix: str = "SEQ_"

    # Dimensions de la séquence (v3.2.0: 4K UHD par défaut)
    sequence_width: int = 3840
    sequence_height: int = 2160

    # === v3.1.0: OPTIONS DASHBOARD ===
    # Durée des notes/markers (minutes) - None = utilise config constants.yaml
    marker_duration_minutes: Optional[float] = None

    # Colorer les clips selon le type de timecode (purple/lavender/rose)
    color_clips_by_timecode: bool = True

    # Colorer les markers notes avec gradient (blanc→rouge selon rating)
    color_markers_gradient: bool = True

    # Filtrer par opérateurs (cadreurs) - None = tous les opérateurs
    filter_operators: Optional[List[str]] = None

    # v3.2.2: Timeline compacte - séquence commence au premier élément (clip ou marker)
    # Si True: le timecode de séquence = MIN(tous les timecodes clips + markers)
    # Si False: le timecode de séquence = 00:00:00:00 (comportement original)
    compact_timeline: bool = True


@dataclass
class GenerationReport:
    """Rapport de génération de projet."""
    project_name: str
    output_path: str
    clips_total: int = 0
    clips_added: int = 0
    clips_failed: int = 0
    days_count: int = 0
    cameras_count: int = 0
    proxies_found: int = 0
    notes_attached: int = 0
    sequences_created: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    generation_time_ms: int = 0

    # v3.0.9: Rapport de matching des notes
    notes_total: int = 0
    notes_matched: int = 0
    notes_orphan_camera: int = 0
    notes_orphan_time: int = 0
    notes_ignored: int = 0
    notes_ignored_details: List[Dict[str, str]] = field(default_factory=list)


def generate_project_from_task(
    task_id: int,
    project_name: str,
    output_path: str,
    options: Optional[ProjectGenerationOptions] = None
) -> GenerationReport:
    """
    Génère un projet XML FCP7 à partir d'une tâche B1.

    Récupère les fichiers de B1, les proxies de B2, et les notes de B3
    pour créer un projet structuré.

    Args:
        task_id: ID de la tâche B1
        project_name: Nom du projet Premiere
        output_path: Chemin du fichier XML de sortie
        options: Options de génération

    Returns:
        Rapport de génération
    """
    start_time = datetime.now()
    options = options or ProjectGenerationOptions()

    report = GenerationReport(
        project_name=project_name,
        output_path=output_path
    )

    # Récupérer les clips avec données combinées B1/B2/B3
    clips = get_clips_for_task(task_id)
    report.clips_total = len(clips)

    if not clips:
        report.errors.append(f"No clips found for task {task_id}")
        return report

    # Créer le générateur XML
    gen = FCP7XMLGenerator(project_name)

    # Générer selon la structure demandée
    if options.bin_structure == "flat":
        _generate_flat_structure(gen, clips, options, report)
    elif options.bin_structure == "by_day":
        _generate_by_day_structure(gen, clips, options, report)
    elif options.bin_structure == "by_camera":
        _generate_by_camera_structure(gen, clips, options, report)
    elif options.bin_structure == "by_day_camera":
        _generate_by_day_camera_structure(gen, clips, options, report)
    else:
        report.warnings.append(f"Unknown bin_structure '{options.bin_structure}', using flat")
        _generate_flat_structure(gen, clips, options, report)

    # Écrire le fichier XML
    try:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        gen.write(output_path)
    except Exception as e:
        report.errors.append(f"Failed to write XML: {e}")

    # Calculer le temps de génération
    report.generation_time_ms = int((datetime.now() - start_time).total_seconds() * 1000)

    logger.info(
        f"Generated project '{project_name}': {report.clips_added}/{report.clips_total} clips, "
        f"{report.days_count} days, {report.cameras_count} cameras, {report.generation_time_ms}ms"
    )

    return report


def generate_project_from_days(
    days: List[str],
    project_name: str,
    output_path: str,
    options: Optional[ProjectGenerationOptions] = None
) -> GenerationReport:
    """
    Génère un projet XML FCP7 pour plusieurs jours de tournage.

    Structure générée:
    - Un bin "Original Media" avec les clips par jour
    - Une séquence par jour avec une piste vidéo par caméra+opérateur

    Args:
        days: Liste des jours (ex: ["2025-12-21", "2025-12-22"])
        project_name: Nom du projet Premiere
        output_path: Chemin du fichier XML de sortie
        options: Options de génération

    Returns:
        Rapport de génération
    """
    start_time = datetime.now()
    options = options or ProjectGenerationOptions()

    report = GenerationReport(
        project_name=project_name,
        output_path=output_path
    )

    # Récupérer les infos de projet pour les jours demandés
    project_info = get_project_info(days=days, project_name=project_name)

    all_clips = []
    for day_info in project_info.days:
        all_clips.extend(day_info.clips)

    # === v3.1.0: FILTRAGE PAR OPÉRATEURS ===
    # Si filter_operators est défini, ne garder que les clips de ces opérateurs
    if options.filter_operators:
        original_count = len(all_clips)
        all_clips = [
            clip for clip in all_clips
            if getattr(clip, 'operator', None) in options.filter_operators
        ]
        # Aussi filtrer les clips dans chaque day_info pour la génération des bins
        for day_info in project_info.days:
            day_info.clips = [
                clip for clip in day_info.clips
                if getattr(clip, 'operator', None) in options.filter_operators
            ]
        logger.info(f"Filter operators {options.filter_operators}: {original_count} → {len(all_clips)} clips")

    report.clips_total = len(all_clips)
    report.days_count = len(project_info.days)
    report.cameras_count = len(project_info.cameras)

    if not all_clips:
        report.errors.append(f"No clips found for days {days}")
        return report

    # === v3.0.9: MATCHING DES NOTES B3 ===
    # Récupérer les notes pour les jours demandés
    db = get_db()
    all_notes = []
    for day in days:
        day_notes = db.get_notes_for_day(day)
        all_notes.extend(day_notes)

    # Effectuer le matching hiérarchique: cadreur → caméra → timing
    seq_timebase = options.default_timebase
    note_results, matching_report = match_notes_to_clips(all_notes, all_clips, seq_timebase)

    # Remplir le rapport de matching
    report.notes_total = matching_report.total_notes
    report.notes_matched = matching_report.matched_count
    report.notes_orphan_camera = matching_report.orphan_camera_count
    report.notes_orphan_time = matching_report.orphan_time_count
    report.notes_ignored = matching_report.ignored_count
    report.notes_ignored_details = matching_report.ignored_notes

    # Log du matching
    logger.info(format_matching_report(matching_report))

    # Créer un mapping clip_id -> matched notes pour attachement
    clip_matched_notes: Dict[str, List[NoteMatchResult]] = {}
    for note_result in note_results:
        if note_result.status == "MATCHED" and note_result.matched_clip_id:
            clip_id = note_result.matched_clip_id
            if clip_id not in clip_matched_notes:
                clip_matched_notes[clip_id] = []
            clip_matched_notes[clip_id].append(note_result)

    # v3.0.14: Log mapping notes -> clips
    logger.info(f"Clip matched notes mapping: {len(clip_matched_notes)} clips with notes")
    for cid, notes_list in clip_matched_notes.items():
        for n in notes_list:
            logger.info(f"  clip_id={cid} <- note '{n.content[:30]}' ({n.time})")

    # Attacher les notes matchées aux clips
    # v3.0.13: Ajout champs enrichis + clip_duration pour clipping
    for clip in all_clips:
        clip_id = str(clip.file_id)
        clip_filename = getattr(clip, 'master_filename', 'unknown')
        clip_duration = getattr(clip, 'duration_frames', 0) or 0
        if clip_id in clip_matched_notes:
            # v3.0.14: Log attachement
            logger.info(f"Attaching {len(clip_matched_notes[clip_id])} notes to clip {clip_filename} (file_id={clip_id})")
            clip.matched_notes = [
                {
                    "content": n.content,
                    "rating": n.rating,
                    "marker_in_frame": n.marker_in_frame,
                    "marker_out_frame": n.marker_out_frame,
                    "operator": n.operator,
                    "camera": n.camera,
                    "time": n.time,
                    "other_operators": n.other_operators,
                    "competitors": n.competitors,
                    "clip_duration": clip_duration,  # Pour clipper le marker
                }
                for n in clip_matched_notes[clip_id]
            ]
        else:
            # v3.0.14: Log les clips sans notes pour voir s'il y a mismatch d'IDs
            logger.debug(f"No notes matched for clip {clip_filename} (file_id={clip_id})")

    # Séparer les notes orphelines pour markers séquence
    orphan_notes = [n for n in note_results if n.status in ("ORPHAN_CAMERA", "ORPHAN_TIME")]

    # Créer le générateur XML
    gen = FCP7XMLGenerator(project_name)

    # === 1. BIN "RUSHES_{date}" avec sous-bins par carte ===
    # v3.0.17: Structure bins par carte (compatible Premiere)
    # RUSHES_2026-01-12
    #   └── Untitled_01_A7M4_REMI_2026-01-12
    #       └── clips

    # Stocker les infos de clips par jour pour les séquences
    clips_by_day: Dict[str, Dict[str, List[Dict]]] = {}

    for day_info in project_info.days:
        day = day_info.day
        # v3.0.17: Bin racine "RUSHES_{date}" au lieu de "Original Media > JOUR_{date}"
        rushes_bin = gen.add_bin(gen.root_children, f"RUSHES_{day}")

        # Dict pour regrouper par caméra+opérateur
        if day not in clips_by_day:
            clips_by_day[day] = {}

        # v3.0.17: Grouper clips par card_name
        clips_by_card: Dict[str, List] = {}
        for clip in day_info.clips:
            card_name = getattr(clip, 'card_name', '') or "Unknown_Card"
            if card_name not in clips_by_card:
                clips_by_card[card_name] = []
            clips_by_card[card_name].append(clip)

        # Créer un bin par carte
        card_bins: Dict[str, Any] = {}
        for card_name in clips_by_card:
            card_bins[card_name] = gen.add_bin(rushes_bin, card_name)

        # Ajouter les clips dans leurs bins de carte
        for clip in day_info.clips:
            card_name = getattr(clip, 'card_name', '') or "Unknown_Card"
            card_bin = card_bins.get(card_name, rushes_bin)
            clip_info = _add_clip_to_xml(gen, card_bin, clip, options, report)

            if clip_info and options.generate_sequences:
                # Créer la clé opérateur + caméra (format "REMI - Ronin4D")
                camera = clip_info.get("camera", "Unknown")
                operator = clip_info.get("operator", "")
                if operator:
                    track_name = f"{operator} - {camera}"
                else:
                    track_name = camera

                if track_name not in clips_by_day[day]:
                    clips_by_day[day][track_name] = []

                clips_by_day[day][track_name].append(clip_info)

    # === 2. SÉQUENCES par jour ===
    if options.generate_sequences:
        for day, clips_by_camera in clips_by_day.items():
            if not clips_by_camera:
                continue

            sequence_name = f"{options.sequence_prefix}{day}"

            # Déterminer timebase et dimensions depuis le premier clip
            first_clip = None
            for camera_clips in clips_by_camera.values():
                if camera_clips:
                    first_clip = camera_clips[0]
                    break

            # v3.0.20: Charger config sequence (résolution + fps depuis constants.yaml)
            # Priorité: UI (options) > config file > premier clip
            seq_config = load_sequence_config()

            # Defaults de la classe ProjectGenerationOptions (pour détecter si UI a modifié)
            # v3.2.0: 4K UHD @ 25fps par défaut
            CLASS_DEFAULT_WIDTH = 3840
            CLASS_DEFAULT_HEIGHT = 2160
            CLASS_DEFAULT_TIMEBASE = 25

            # v3.0.20: Résolution - Priorité: UI > config > clip
            if options.sequence_width != CLASS_DEFAULT_WIDTH or options.sequence_height != CLASS_DEFAULT_HEIGHT:
                # UI a explicitement choisi une résolution
                seq_width = options.sequence_width
                seq_height = options.sequence_height
                logger.info(f"Sequence resolution from UI: {seq_width}x{seq_height}")
            else:
                # Utiliser config file (4K UHD par défaut)
                seq_width = seq_config["sequence_width"]
                seq_height = seq_config["sequence_height"]
                logger.info(f"Sequence resolution from config: {seq_width}x{seq_height}")

            # v3.0.20: Timebase/FPS - Priorité: UI (si force_sequence_timebase=True) > config > clip
            if options.force_sequence_timebase:
                # UI force le timebase - vérifier si c'est la valeur par défaut ou une vraie sélection
                if options.default_timebase != CLASS_DEFAULT_TIMEBASE:
                    # UI a choisi un fps spécifique
                    seq_timebase = options.default_timebase
                    logger.info(f"Sequence timebase from UI: {seq_timebase} fps")
                else:
                    # Utiliser config file
                    seq_timebase = seq_config["sequence_timebase"]
                    logger.info(f"Sequence timebase from config: {seq_timebase} fps")
                seq_ntsc = options.default_ntsc
            else:
                # Fallback: utiliser le premier clip si disponible
                seq_timebase = first_clip.get("timebase", seq_config["sequence_timebase"]) if first_clip else seq_config["sequence_timebase"]
                seq_ntsc = first_clip.get("ntsc", options.default_ntsc) if first_clip else options.default_ntsc
                logger.info(f"Sequence timebase from clip/fallback: {seq_timebase} fps")

            # === v3.0.19: MARKERS DE SÉQUENCE (notes matchées + orphelines) ===
            # Format enrichi: étoiles / cadreur / caméra / tags / heure
            # Durée configurable depuis shared/config/constants.yaml
            # v3.1.0: Peut être override par options.marker_duration_minutes depuis le dashboard
            # Anti-chevauchement: si overlap, on calcule le point milieu
            # v3.2.2: Conditionné par include_notes
            sequence_markers = []

            # v3.2.2: Ne générer les markers que si include_notes est True
            if options.include_notes:
                # v3.0.19: Charger la config markers (fallback)
                marker_config = load_marker_config()
                # v3.1.0: Options dashboard override la config
                marker_duration_minutes = options.marker_duration_minutes or marker_config["marker_duration_minutes"]
                marker_half_duration_seconds = (marker_duration_minutes * 60) / 2

                # Ajouter les notes MATCHÉES comme markers sur la séquence
                for note_result in note_results:
                    if note_result.status == "MATCHED" and note_result.sequence_position_frames is not None:
                        # v3.0.13: Format enrichi titre et description
                        marker_name = format_marker_title(
                            rating=note_result.rating,
                            operator=note_result.operator,
                            camera=note_result.camera,
                            competitors=note_result.competitors,
                            time=note_result.time,
                            is_orphan=False
                        )
                        marker_comment = format_marker_description(
                            content=note_result.content,
                            rating=note_result.rating,
                            operator=note_result.operator,
                            camera=note_result.camera,
                            time=note_result.time,
                            other_operators=note_result.other_operators,
                            competitors=note_result.competitors,
                            is_orphan=False
                        )

                        # v3.0.19: Position ABSOLUE sur la séquence avec durée configurable
                        half_duration_frames = seconds_to_frames(marker_half_duration_seconds, seq_timebase)
                        seq_pos = note_result.sequence_position_frames
                        marker_in_seq = max(0, seq_pos - half_duration_frames)
                        marker_out_seq = seq_pos + half_duration_frames

                        # v3.1.0: Option pour désactiver le gradient de couleur
                        if options.color_markers_gradient:
                            seq_marker_color = rating_to_marker_color(note_result.rating)
                        else:
                            seq_marker_color = None

                        sequence_markers.append(MarkerInfo(
                            name=marker_name,
                            comment=marker_comment,
                            in_frame=marker_in_seq,
                            out_frame=marker_out_seq,
                            color=seq_marker_color
                        ))

                # Ajouter les notes ORPHELINES (camera ou timing) comme markers sur la séquence
                # v3.0.13: Juste ⚠️ en préfixe, garde les étoiles et format standard
                for note_result in orphan_notes:
                    if note_result.sequence_position_frames is not None:
                        # v3.0.13: Format enrichi avec préfixe ⚠️
                        marker_name = format_marker_title(
                            rating=note_result.rating,
                            operator=note_result.operator,
                            camera=note_result.camera,
                            competitors=note_result.competitors,
                            time=note_result.time,
                            is_orphan=True
                        )
                        marker_comment = format_marker_description(
                            content=note_result.content,
                            rating=note_result.rating,
                            operator=note_result.operator,
                            camera=note_result.camera,
                            time=note_result.time,
                            other_operators=note_result.other_operators,
                            competitors=note_result.competitors,
                            is_orphan=True
                        )

                        # Position: centrée autour de l'heure de la note (±2.5 min)
                        marker_in = note_result.marker_in_frame or 0
                        marker_out = note_result.marker_out_frame or note_result.sequence_position_frames

                        # v3.1.0: Couleur orange pour les orphelins (seulement si gradient activé)
                        if options.color_markers_gradient:
                            orphan_color = 4279274962  # Orange en ABGR
                        else:
                            orphan_color = None

                        sequence_markers.append(MarkerInfo(
                            name=marker_name,
                            comment=marker_comment,
                            in_frame=marker_in,
                            out_frame=marker_out,
                            color=orphan_color
                        ))

                # v3.0.19: Appliquer l'anti-chevauchement aux markers de séquence
                sequence_markers = resolve_sequence_marker_overlaps(
                    sequence_markers, marker_duration_minutes, seq_timebase
                )

            logger.info(f"Sequence {day}: {len(sequence_markers)} markers (matched + orphan)")

            gen.create_sequence_from_clips_by_camera(
                parent=gen.root_children,
                sequence_name=sequence_name,
                clips_by_camera=clips_by_camera,
                timebase=seq_timebase,
                ntsc=seq_ntsc,
                width=seq_width,
                height=seq_height,
                markers=sequence_markers,
                compact_timeline=options.compact_timeline,  # v3.2.2
            )

            report.sequences_created += 1
            logger.info(f"Created sequence '{sequence_name}' with {len(clips_by_camera)} tracks")

    # Écrire le fichier XML
    try:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        gen.write(output_path)
    except Exception as e:
        report.errors.append(f"Failed to write XML: {e}")

    report.generation_time_ms = int((datetime.now() - start_time).total_seconds() * 1000)

    logger.info(
        f"Generated project '{project_name}': {report.clips_added}/{report.clips_total} clips, "
        f"{report.sequences_created} sequences, {report.generation_time_ms}ms"
    )

    return report


def _generate_flat_structure(
    gen: FCP7XMLGenerator,
    clips: List[ClipInfo],
    options: ProjectGenerationOptions,
    report: GenerationReport
):
    """Génère une structure plate (tous les clips dans un seul bin)."""
    rushes_bin = gen.add_bin(gen.root_children, "RUSHES")

    cameras = set()
    for clip in clips:
        _add_clip_to_xml(gen, rushes_bin, clip, options, report)
        if clip.camera:
            cameras.add(clip.camera)

    report.cameras_count = len(cameras)
    report.days_count = 1


def _generate_by_day_structure(
    gen: FCP7XMLGenerator,
    clips: List[ClipInfo],
    options: ProjectGenerationOptions,
    report: GenerationReport
):
    """Génère une structure par jour de tournage."""
    # Grouper les clips par jour
    days_dict: Dict[str, List[ClipInfo]] = {}
    cameras = set()

    for clip in clips:
        day = clip.day or "Sans_Jour"
        if day not in days_dict:
            days_dict[day] = []
        days_dict[day].append(clip)
        if clip.camera:
            cameras.add(clip.camera)

    # Créer les bins par jour
    for day in sorted(days_dict.keys()):
        day_bin = gen.add_bin(gen.root_children, f"{options.day_bin_prefix}{day}")

        for clip in days_dict[day]:
            _add_clip_to_xml(gen, day_bin, clip, options, report)

    report.days_count = len(days_dict)
    report.cameras_count = len(cameras)


def _generate_by_camera_structure(
    gen: FCP7XMLGenerator,
    clips: List[ClipInfo],
    options: ProjectGenerationOptions,
    report: GenerationReport
):
    """Génère une structure par caméra."""
    # Grouper les clips par caméra
    cameras_dict: Dict[str, List[ClipInfo]] = {}
    days = set()

    for clip in clips:
        camera = clip.camera or "Sans_Camera"
        if camera not in cameras_dict:
            cameras_dict[camera] = []
        cameras_dict[camera].append(clip)
        if clip.day:
            days.add(clip.day)

    # Créer les bins par caméra
    for camera in sorted(cameras_dict.keys()):
        camera_bin = gen.add_bin(gen.root_children, f"{options.camera_bin_prefix}{camera}")

        for clip in cameras_dict[camera]:
            _add_clip_to_xml(gen, camera_bin, clip, options, report)

    report.days_count = len(days)
    report.cameras_count = len(cameras_dict)


def _generate_by_day_camera_structure(
    gen: FCP7XMLGenerator,
    clips: List[ClipInfo],
    options: ProjectGenerationOptions,
    report: GenerationReport
):
    """Génère une structure hiérarchique jour > caméra."""
    # Grouper les clips par jour puis par caméra
    structure: Dict[str, Dict[str, List[ClipInfo]]] = {}

    for clip in clips:
        day = clip.day or "Sans_Jour"
        camera = clip.camera or "Sans_Camera"

        if day not in structure:
            structure[day] = {}
        if camera not in structure[day]:
            structure[day][camera] = []

        structure[day][camera].append(clip)

    # Créer les bins jour > caméra
    all_cameras = set()
    for day in sorted(structure.keys()):
        day_bin = gen.add_bin(gen.root_children, f"{options.day_bin_prefix}{day}")

        for camera in sorted(structure[day].keys()):
            camera_bin = gen.add_bin(day_bin, f"{options.camera_bin_prefix}{camera}")
            all_cameras.add(camera)

            for clip in structure[day][camera]:
                _add_clip_to_xml(gen, camera_bin, clip, options, report)

    report.days_count = len(structure)
    report.cameras_count = len(all_cameras)


def _add_clip_to_xml(
    gen: FCP7XMLGenerator,
    parent,
    clip: ClipInfo,
    options: ProjectGenerationOptions,
    report: GenerationReport
) -> Optional[Dict[str, Any]]:
    """
    Ajoute un clip au XML avec ses métadonnées.

    Returns:
        Dict avec les infos du clip pour la séquence, ou None si erreur.
    """
    try:
        # Préparer les métadonnées
        metadata = {}

        if clip.scene:
            metadata["scene"] = clip.scene
        if clip.shot:
            metadata["shot"] = clip.shot
        if clip.take:
            metadata["take"] = clip.take

        # Ajouter les notes au logginginfo (pour compatibilité)
        if options.include_notes and clip.notes:
            metadata["note"] = " | ".join(clip.notes)
            report.notes_attached += 1

        # Marquer comme bon si rating élevé
        if options.mark_good_clips and clip.good:
            metadata["good"] = True

        # === LABELS (couleurs de clips) ===
        # v3.0.8: Couleur selon le statut du timecode (qualité de sync)
        # v3.1.0: Option pour désactiver la coloration
        # Hiérarchie: LTC > Metadata valide > Date création > Aucun (défaut Premiere)
        label_color = None  # Par défaut: couleur par défaut Premiere

        if options.color_clips_by_timecode:
            timecode_ltc = getattr(clip, 'timecode_ltc', None) or ""
            timecode_metadata = getattr(clip, 'timecode_metadata', None) or ""
            # v3.2.2: Fix bug - attribut correct est datetime_recorded, pas creation_date
            datetime_recorded = getattr(clip, 'datetime_recorded', None) or ""
            file_created_at = getattr(clip, 'file_created_at', None) or ""

            if timecode_ltc.strip():
                # LTC audio = meilleure qualité de sync → Purple
                label_color = "purple"
            elif timecode_metadata.strip() and not timecode_metadata.startswith("00:00"):
                # Metadata valide (pas freerun qui commence par 00:00:) → Lavender
                label_color = "lavender"
            elif datetime_recorded.strip() or file_created_at.strip():
                # Fallback date de création → Rose
                label_color = "rose"

        # Déterminer le chemin à utiliser (proxy si disponible et demandé)
        file_path = clip.master_path

        # Vérifier si le proxy existe
        if clip.proxy_path:
            report.proxies_found += 1

        # === v3.0.13: MARKERS SUR CLIPS (notes matchées uniquement) ===
        # Format enrichi + clipping pour ne pas dépasser la durée du clip
        # Durée markers: 5 min CENTREES autour de l'heure de la note (±2.5 min)
        markers = []
        timebase = clip.timebase or options.default_timebase or 25
        clip_duration_frames = getattr(clip, 'duration_frames', 0) or 0

        # Si notes matchées disponibles pour ce clip
        matched_notes = getattr(clip, 'matched_notes', []) or []
        # v3.0.14: Log pour debug
        if matched_notes:
            logger.info(f"Clip {clip.master_filename}: {len(matched_notes)} matched notes to add as markers")
        if options.include_notes and matched_notes:
            for note_data in matched_notes:
                note_content = note_data.get("content", "")
                rating = note_data.get("rating", 0)
                operator = note_data.get("operator", "")
                camera = note_data.get("camera", "")
                note_time = note_data.get("time", "")
                other_operators = note_data.get("other_operators")
                competitors = note_data.get("competitors")
                marker_in = note_data.get("marker_in_frame", 0)
                marker_out = note_data.get("marker_out_frame", 0)

                # v3.0.15: Clipper le marker avec marge de 5 frames pour éviter
                # que Premiere permette d'étendre le clip au-delà de sa vraie durée
                MARKER_CLIP_MARGIN = 5  # frames de marge au début et à la fin
                if clip_duration_frames > MARKER_CLIP_MARGIN * 2:
                    # Clip assez long pour appliquer les marges
                    min_marker_in = MARKER_CLIP_MARGIN
                    max_marker_out = clip_duration_frames - MARKER_CLIP_MARGIN
                    marker_in = max(min_marker_in, min(marker_in, max_marker_out - 1))
                    marker_out = max(marker_in + 1, min(marker_out, max_marker_out))
                elif clip_duration_frames > 0:
                    # Clip trop court pour les marges - clipping simple
                    marker_in = max(0, min(marker_in, clip_duration_frames - 1))
                    marker_out = max(marker_in + 1, min(marker_out, clip_duration_frames))

                # v3.0.13: Format enrichi titre et description
                note_marker_name = format_marker_title(
                    rating=rating,
                    operator=operator,
                    camera=camera,
                    competitors=competitors,
                    time=note_time,
                    is_orphan=False
                )
                note_marker_comment = format_marker_description(
                    content=note_content,
                    rating=rating,
                    operator=operator,
                    camera=camera,
                    time=note_time,
                    other_operators=other_operators,
                    competitors=competitors,
                    is_orphan=False
                )

                # Couleur selon le rating (dégradé blanc→rouge)
                # v3.1.0: Option pour désactiver le gradient
                if options.color_markers_gradient:
                    marker_pprocolor = rating_to_marker_color(rating)
                else:
                    marker_pprocolor = None  # Couleur par défaut Premiere

                note_marker = MarkerInfo(
                    name=note_marker_name,
                    comment=note_marker_comment,
                    in_frame=marker_in,
                    out_frame=marker_out,
                    color=marker_pprocolor  # Valeur ABGR ou None
                )
                markers.append(note_marker)

        # === Audio metadata ===
        # v0.5.4: Toujours garder audio_channels=2 (les 2 canaux du fichier source)
        # Le choix du canal à utiliser se fait via clean_channel
        audio_channels = getattr(clip, 'audio_channels', 2) or 2
        audio_samplerate = getattr(clip, 'audio_sample_rate', 48000) or 48000
        is_audio_only = getattr(clip, 'is_audio_only', False)
        # v0.5.4: Si LTC détecté, calculer le canal "clean" (celui sans LTC)
        ltc_channel = getattr(clip, 'ltc_channel', None)
        if ltc_channel is not None:
            # LTC présent → les 2 pistes audio pointeront vers le canal clean
            # clean_channel = 2 si LTC sur gauche (0), sinon 1
            clean_channel = 2 if ltc_channel == 0 else 1
        else:
            clean_channel = None  # Stéréo normal: piste 1 → canal 1, piste 2 → canal 2

        # Ajouter le clip et récupérer l'ID
        clip_id = gen.add_clip(
            parent=parent,
            name=clip.master_filename,
            path=file_path,
            duration_frames=clip.duration_frames or 1,
            timebase=clip.timebase or options.default_timebase,
            ntsc=clip.ntsc if clip.ntsc is not None else options.default_ntsc,
            # Timecode pour sync (priorité LTC > metadata)
            timecode=clip.timecode or "00:00:00:00",
            width=clip.width or options.sequence_width,
            height=clip.height or options.sequence_height,
            audio_channels=audio_channels,
            audio_samplerate=audio_samplerate,
            clean_channel=clean_channel,  # v4.2.2: canal source pour mono (si LTC détecté)
            metadata=metadata if metadata else None,
            label_color=label_color,
            is_audio_only=is_audio_only,
            markers=markers if markers else None,
        )

        report.clips_added += 1

        # Retourner les infos pour la séquence
        return {
            "clip_id": clip_id,
            "file_id": gen._files.get(file_path, ""),
            "name": clip.master_filename,
            "duration_frames": clip.duration_frames or 1,
            "timebase": clip.timebase or options.default_timebase,
            "ntsc": clip.ntsc if clip.ntsc is not None else options.default_ntsc,
            "timecode": clip.timecode or "00:00:00:00",
            "audio_channels": audio_channels,
            "clean_channel": clean_channel,  # v4.2.2: canal source pour mono (si LTC)
            "camera": clip.camera or "Unknown",
            "operator": clip.operator or "",
            "width": clip.width or options.sequence_width,
            "height": clip.height or options.sequence_height,
            "is_audio_only": is_audio_only,  # v3.0.6: pour placement sur pistes audio dans séquence
            "label_color": label_color,  # v3.0.7: couleur clip selon statut timecode
        }

    except Exception as e:
        report.clips_failed += 1
        report.errors.append(f"{clip.master_filename}: {str(e)}")
        logger.error(f"Failed to add clip {clip.master_filename}: {e}")
        return None


def get_available_days() -> List[Dict[str, Any]]:
    """
    Retourne la liste des jours de tournage disponibles avec statistiques.

    Source prioritaire: B2 prep_tasks (classification FFprobe = plus fiable)
    Fallback: B1 cards avec filtre d'extension (si B2 n'a pas scanné le jour)

    v3.1.0: Ajout des operators (cadreurs) depuis B1 pour chaque jour.
    v3.2.1: Ajout notes_count et notes_by_operator depuis B3.

    Returns:
        Liste de dictionnaires avec clips, operators, notes counts
    """
    db = get_db()
    result = []
    b2_days_set = set()

    # v3.1.2: Récupérer les operators depuis tasks.json (source de vérité)
    # files_index.db peut être désynchronisé si l'opérateur est modifié après le transfert
    b1_operators_by_day = db.get_b1_operators_from_tasks()
    logger.debug(f"Operators from tasks.json: {b1_operators_by_day}")

    # v3.1.0: Récupérer les données B1 (pour fallback uniquement)
    b1_days = db.get_b1_available_days()

    # v3.1.1: Récupérer les clips par opérateur par jour (pour affichage dynamique)
    b1_clips_by_operator = db.get_b1_clips_by_operator_day()

    # v3.2.1: Récupérer les notes par jour depuis B3
    b3_notes_counts = db.get_b3_notes_counts_by_day()
    logger.debug(f"Notes counts by day: {list(b3_notes_counts.keys())}")

    # 1. Lire depuis B2 tasks (source prioritaire - classification FFprobe)
    b2_days = db.get_b2_available_days()
    for day_data in b2_days:
        day = day_data.get("day")
        if day:
            # clips_count = vidéos + sons (pas les photos ni symbiotes)
            video_count = day_data.get("video_count", 0) or 0
            audio_count = day_data.get("audio_count", 0) or 0
            clips_count = video_count + audio_count

            # Ignorer les jours sans vidéo ni audio
            if clips_count == 0:
                continue

            cameras_str = day_data.get("cameras", "")
            cameras = [c.strip() for c in cameras_str.split(",") if c.strip()] if cameras_str else []

            # v3.1.0: Operators depuis B1 (cross-référence par jour)
            operators = b1_operators_by_day.get(day, [])

            # v3.1.1: Clips par opérateur pour ce jour
            clips_by_operator = b1_clips_by_operator.get(day, {})

            # v3.2.1: Notes pour ce jour
            notes_data = b3_notes_counts.get(day, {"total": 0, "by_operator": {}})

            result.append({
                "day": day,
                "clips_count": clips_count,
                "video_count": video_count,
                "audio_count": audio_count,
                "cameras": cameras,
                "operators": operators,
                "clips_by_operator": clips_by_operator,  # v3.1.1: {operator: count}
                "notes_count": notes_data["total"],  # v3.2.1: total notes
                "notes_by_operator": notes_data["by_operator"],  # v3.2.1: {operator: count}
                "source": "B2"  # Données classifiées par FFprobe
            })
            b2_days_set.add(day)

    # 2. Compléter avec B1 (fallback pour jours non scannés par B2)
    for day_data in b1_days:
        day = day_data.get("day")
        if day and day not in b2_days_set:
            # B1 utilise filtre d'extension (moins fiable que FFprobe)
            cameras_str = day_data.get("cameras", "")
            cameras = [c.strip() for c in cameras_str.split(",") if c.strip()] if cameras_str else []

            # v3.1.2: Operators depuis tasks.json (source de vérité)
            operators = b1_operators_by_day.get(day, [])

            # v3.1.1: Clips par opérateur pour ce jour
            clips_by_operator = b1_clips_by_operator.get(day, {})

            # v3.2.1: Notes pour ce jour
            notes_data = b3_notes_counts.get(day, {"total": 0, "by_operator": {}})

            result.append({
                "day": day,
                "clips_count": day_data.get("clips_count", 0),
                "cameras": cameras,
                "operators": operators,
                "clips_by_operator": clips_by_operator,  # v3.1.1: {operator: count}
                "notes_count": notes_data["total"],  # v3.2.1: total notes
                "notes_by_operator": notes_data["by_operator"],  # v3.2.1: {operator: count}
                "source": "B1"  # Filtre d'extension (fallback)
            })

    # Trier par date décroissante
    result.sort(key=lambda x: x["day"], reverse=True)

    logger.info(f"Found {len(result)} days ({len(b2_days_set)} from B2, {len(result) - len(b2_days_set)} from B1)")
    return result


def get_available_cameras() -> List[Dict[str, Any]]:
    """
    Retourne la liste des caméras disponibles avec statistiques.

    Source prioritaire: B2 prep_tasks (classification FFprobe)
    Fallback: B1 cards avec filtre d'extension

    Returns:
        Liste de dictionnaires: [{"camera": "FX3", "clips_count": 25, "days": ["2025-12-13"], "source": "B2"}]
    """
    db = get_db()
    result = []
    b2_cameras_set = set()

    # 1. Lire depuis B2 tasks (source prioritaire)
    b2_cameras = db.get_b2_available_cameras()
    for cam_data in b2_cameras:
        camera = cam_data.get("camera")
        if camera:
            video_count = cam_data.get("video_count", 0) or 0
            audio_count = cam_data.get("audio_count", 0) or 0
            clips_count = video_count + audio_count

            if clips_count == 0:
                continue

            days_str = cam_data.get("days", "")
            days = sorted([d.strip() for d in days_str.split(",") if d.strip()]) if days_str else []

            result.append({
                "camera": camera,
                "clips_count": clips_count,
                "days": days,
                "source": "B2"
            })
            b2_cameras_set.add(camera)

    # 2. Compléter avec B1 (fallback)
    b1_cameras = db.get_b1_available_cameras()
    for cam_data in b1_cameras:
        camera = cam_data.get("camera")
        if camera and camera not in b2_cameras_set:
            days_str = cam_data.get("days", "")
            days = sorted([d.strip() for d in days_str.split(",") if d.strip()]) if days_str else []

            result.append({
                "camera": camera,
                "clips_count": cam_data.get("clips_count", 0),
                "days": days,
                "source": "B1"
            })

    # Trier par nom de caméra
    result.sort(key=lambda x: x["camera"])

    logger.info(f"Found {len(result)} cameras ({len(b2_cameras_set)} from B2)")
    return result
