"""
O-GMIT Brique 4 - Générateur de Projet XML
===========================================
Génère des projets XML FCP7 structurés à partir des données B1/B2/B3.

Fonctionnalités:
- Structure par jour de tournage (depuis B3 notes)
- Structure par caméra
- Attachement automatique des proxies (depuis B2)
- Inclusion des métadonnées de prise de notes

Version: 1.0.0
Date: 2025-12-29
"""

import logging
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from xml_generator import FCP7XMLGenerator, get_media_info, MarkerInfo, PREMIERE_MARKER_COLORS
from db import get_db
from db.readers import ClipInfo, get_clips_for_task, get_project_info

logger = logging.getLogger(__name__)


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

    # Dimensions de la séquence
    sequence_width: int = 1920
    sequence_height: int = 1080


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

    report.clips_total = len(all_clips)
    report.days_count = len(project_info.days)
    report.cameras_count = len(project_info.cameras)

    if not all_clips:
        report.errors.append(f"No clips found for days {days}")
        return report

    # Créer le générateur XML
    gen = FCP7XMLGenerator(project_name)

    # === 1. BIN "Original Media" avec les clips par jour ===
    media_bin = gen.add_bin(gen.root_children, "Original Media")

    # Stocker les infos de clips par jour pour les séquences
    clips_by_day: Dict[str, Dict[str, List[Dict]]] = {}

    for day_info in project_info.days:
        day = day_info.day
        day_bin = gen.add_bin(media_bin, f"{options.day_bin_prefix}{day}")

        # Dict pour regrouper par caméra+opérateur
        if day not in clips_by_day:
            clips_by_day[day] = {}

        for clip in day_info.clips:
            clip_info = _add_clip_to_xml(gen, day_bin, clip, options, report)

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

            # v3.0.3: Forcer le timebase de la séquence à 25fps (ou default_timebase)
            if options.force_sequence_timebase:
                seq_timebase = options.default_timebase
                seq_ntsc = options.default_ntsc
            else:
                seq_timebase = first_clip.get("timebase", options.default_timebase) if first_clip else options.default_timebase
                seq_ntsc = first_clip.get("ntsc", options.default_ntsc) if first_clip else options.default_ntsc

            seq_width = first_clip.get("width", options.sequence_width) if first_clip else options.sequence_width
            seq_height = first_clip.get("height", options.sequence_height) if first_clip else options.sequence_height

            # === MARKERS DE SÉQUENCE ===
            # v3.0.2: Test markers sur la séquence
            sequence_markers = []
            one_sec = seq_timebase  # 1 seconde en frames

            # Marker de début de séquence
            sequence_markers.append(MarkerInfo(
                name=f"DEBUT - {day}",
                comment=f"Marker séquence test v3.0.2 - Début {sequence_name}",
                in_frame=0,
                out_frame=one_sec,
                color="purple"  # 2
            ))

            # Marker à 10 secondes
            sequence_markers.append(MarkerInfo(
                name="TEST 10s",
                comment="Marker séquence à 10 secondes",
                in_frame=10 * seq_timebase,
                out_frame=10 * seq_timebase + one_sec,
                color="cyan"  # 7
            ))

            # Marker pour chaque caméra (au début de leurs clips respectifs)
            camera_colors = ["green", "red", "blue", "orange", "yellow"]
            current_position = 0
            for idx, (camera_name, camera_clips) in enumerate(clips_by_camera.items()):
                if camera_clips:
                    # Calculer la durée totale des clips précédents pour cette caméra
                    # (simplifié: on met juste des markers aux positions fixes pour test)
                    marker_pos = (idx + 1) * 5 * seq_timebase  # Toutes les 5 secondes
                    sequence_markers.append(MarkerInfo(
                        name=f"CAM: {camera_name}",
                        comment=f"Piste caméra {camera_name} - {len(camera_clips)} clips",
                        in_frame=marker_pos,
                        out_frame=marker_pos + one_sec,
                        color=camera_colors[idx % len(camera_colors)]
                    ))

            gen.create_sequence_from_clips_by_camera(
                parent=gen.root_children,
                sequence_name=sequence_name,
                clips_by_camera=clips_by_camera,
                timebase=seq_timebase,
                ntsc=seq_ntsc,
                width=seq_width,
                height=seq_height,
                markers=sequence_markers,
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
        # v3.0.7: Couleur selon le statut du timecode (qualité de sync)
        # Hiérarchie: LTC > Metadata > Date création > Aucun
        timecode_ltc = getattr(clip, 'timecode_ltc', None) or ""
        timecode_metadata = getattr(clip, 'timecode_metadata', None) or ""
        creation_date = getattr(clip, 'creation_date', None) or ""

        if timecode_ltc.strip():
            # LTC = meilleure qualité de sync
            label_color = "green"  # Vert = parfait
        elif timecode_metadata.strip() and not timecode_metadata.startswith("00:00"):
            # Metadata valide (pas freerun)
            label_color = "cerulean"  # Bleu clair = bon
        elif creation_date.strip():
            # Fallback date de création
            label_color = "mango"  # Orange = acceptable
        else:
            # Pas de timecode ni date
            label_color = "rose"  # Rose = problématique

        # Déterminer le chemin à utiliser (proxy si disponible et demandé)
        file_path = clip.master_path

        # Vérifier si le proxy existe
        if clip.proxy_path:
            report.proxies_found += 1

        # === MARKERS VISIBLES (sur les clips) ===
        # v3.0.2: Réactivé - markers de 1 seconde au début de chaque clip
        markers = []
        timebase = clip.timebase or options.default_timebase or 25
        one_second_frames = timebase  # 1 seconde = timebase frames

        # Toujours ajouter un marker de test sur chaque clip
        marker_name = f"TEST - {clip.camera or 'Unknown'}"
        marker_comment = f"Marker test v3.0.2 - {clip.master_filename}"

        # Couleur selon la caméra (pour tester les différentes couleurs)
        camera_marker_colors = {
            "FX3": "blue",      # 6
            "FX6": "green",     # 0
            "A7M4": "red",      # 1
            "Ronin4D": "orange", # 3
        }
        marker_color = camera_marker_colors.get(clip.camera, "green")

        marker = MarkerInfo(
            name=marker_name,
            comment=marker_comment,
            in_frame=0,
            out_frame=one_second_frames,  # 1 seconde
            color=marker_color
        )
        markers.append(marker)

        # Si notes B3 disponibles, ajouter des markers supplémentaires
        if options.include_notes and clip.notes:
            operator = clip.operator or ""
            camera = clip.camera or ""
            rating_stars = "★" * clip.rating if clip.rating > 0 else ""

            for i, note_content in enumerate(clip.notes):
                marker_parts = []
                if rating_stars:
                    marker_parts.append(rating_stars)
                if operator:
                    marker_parts.append(operator)
                if camera:
                    marker_parts.append(camera)

                note_preview = note_content[:50] + "..." if len(note_content) > 50 else note_content
                marker_parts.append(note_preview)

                note_marker_name = " / ".join(marker_parts)
                note_marker_color = "cyan" if clip.good else "yellow"  # 7 ou 4

                note_marker = MarkerInfo(
                    name=note_marker_name,
                    comment=note_content,
                    in_frame=one_second_frames * (i + 1),  # Décalé de 1s par note
                    out_frame=one_second_frames * (i + 2),
                    color=note_marker_color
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
            # TEMP DEBUG: Forcer timecode à 00:00:00:00 pour tester si c'est la cause de l'erreur d'import
            timecode="00:00:00:00",  # clip.timecode or "00:00:00:00",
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

    Returns:
        Liste de dictionnaires: [{"day": "2025-12-13", "clips_count": 42, "cameras": ["FX3"], "source": "B2"}]
    """
    db = get_db()
    result = []
    b2_days_set = set()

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

            result.append({
                "day": day,
                "clips_count": clips_count,
                "video_count": video_count,
                "audio_count": audio_count,
                "cameras": cameras,
                "source": "B2"  # Données classifiées par FFprobe
            })
            b2_days_set.add(day)

    # 2. Compléter avec B1 (fallback pour jours non scannés par B2)
    b1_days = db.get_b1_available_days()
    for day_data in b1_days:
        day = day_data.get("day")
        if day and day not in b2_days_set:
            # B1 utilise filtre d'extension (moins fiable que FFprobe)
            cameras_str = day_data.get("cameras", "")
            cameras = [c.strip() for c in cameras_str.split(",") if c.strip()] if cameras_str else []

            result.append({
                "day": day,
                "clips_count": day_data.get("clips_count", 0),
                "cameras": cameras,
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
