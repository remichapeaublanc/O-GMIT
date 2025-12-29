"""
O-GMIT Brique 4 - Convertisseur Notes → Markers
================================================
Convertit les notes B3 en marqueurs XML FCP7.

Format des marqueurs O-GMIT:
    <name> = [ÉTOILES][CADREUR][MULTI?] #NUMÉROS - Description
    <comment> = Métadonnées complètes + Description intégrale

Exemple:
    [★★★★★][REMI] #42 #7 - Dépassement épingle
    [★★★][MARIE][MULTI] #12 - Chute virage 3

Version: 1.0.0
Date: 2025-12-29
"""

import logging
import re
import json
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime
from xml.sax.saxutils import escape

from db import get_db

logger = logging.getLogger(__name__)


def _parse_json_field(value: Any) -> List[str]:
    """
    Parse un champ qui peut être None, str JSON, ou list.

    Gère les cas:
    - None -> []
    - list -> list de strings
    - str JSON '["a", "b"]' -> ["a", "b"]
    - str CSV "a, b" -> ["a", "b"]

    Args:
        value: Valeur à parser

    Returns:
        Liste de strings
    """
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str):
        # Essayer de parser comme JSON
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(v) for v in parsed]
        except (json.JSONDecodeError, ValueError):
            pass
        # Sinon, essayer de parser comme CSV
        if "," in value:
            return [v.strip() for v in value.split(",") if v.strip()]
        # Un seul élément
        value = value.strip()
        if value:
            return [value]
    return []


# =============================================================================
# CONSTANTES
# =============================================================================

# Étoiles pour le rating (0-5)
STARS = {
    0: "",
    1: "★",
    2: "★★",
    3: "★★★",
    4: "★★★★",
    5: "★★★★★"
}

# Couleurs de marqueurs (pour référence - ignorées par Premiere)
MARKER_COLORS = {
    "green": "Green",      # Default
    "red": "Red",          # Important/Error
    "purple": "Purple",    # Review
    "orange": "Orange",    # Action
    "yellow": "Yellow",    # Note
    "white": "White",
    "blue": "Blue",
    "cyan": "Cyan",
}

# Longueur max du nom de marqueur
MAX_NAME_LENGTH = 60


# =============================================================================
# DATACLASSES
# =============================================================================

@dataclass
class MarkerInfo:
    """Information sur un marqueur XML."""
    # Position
    in_frame: int = 0
    out_frame: Optional[int] = None

    # Contenu
    name: str = ""
    comment: str = ""

    # Métadonnées source
    note_id: Optional[str] = None
    rating: int = 0
    operator: Optional[str] = None
    camera: Optional[str] = None
    competitors: List[str] = field(default_factory=list)
    other_operators: List[str] = field(default_factory=list)

    # Type de marqueur
    marker_type: str = "clip"  # clip, sequence


@dataclass
class MarkerConversionOptions:
    """Options de conversion notes → markers."""
    # Format du nom
    include_stars: bool = True
    include_operator: bool = True
    include_multi_tag: bool = True
    include_competitors: bool = True

    # Limites
    max_name_length: int = MAX_NAME_LENGTH
    truncate_description: int = 30

    # Timebase pour calcul des frames
    timebase: int = 25


# =============================================================================
# FONCTIONS DE CONVERSION
# =============================================================================

def format_marker_name(
    note: Dict[str, Any],
    options: MarkerConversionOptions
) -> str:
    """
    Formate le nom du marqueur selon le format O-GMIT.

    Format: [★★★][CADREUR][MULTI?] #NUMÉROS - Description

    Args:
        note: Dictionnaire de la note B3
        options: Options de formatage

    Returns:
        Nom formaté pour le marqueur
    """
    parts = []

    # Rating en étoiles
    if options.include_stars:
        rating = note.get("rating", 0)
        stars = STARS.get(rating, "")
        if stars:
            parts.append(f"[{stars}]")

    # Opérateur/Cadreur
    if options.include_operator:
        operator = note.get("operator", "")
        if operator:
            parts.append(f"[{operator.upper()}]")

    # Tag MULTI si autres opérateurs
    if options.include_multi_tag:
        other_operators = _parse_json_field(note.get("other_operators"))
        if other_operators:
            parts.append("[MULTI]")

    # Numéros des participants/concurrents
    if options.include_competitors:
        competitors = _parse_json_field(note.get("competitors"))
        if competitors:
            numbers = " ".join([f"#{c}" for c in competitors[:3]])
            parts.append(numbers)

    # Description (tronquée)
    content = note.get("content", "")
    if content:
        # Nettoyer la description
        desc = content.strip()
        desc = re.sub(r'\s+', ' ', desc)  # Normaliser espaces

        # Tronquer si nécessaire
        if len(desc) > options.truncate_description:
            desc = desc[:options.truncate_description - 3] + "..."

        if parts:
            parts.append(f"- {desc}")
        else:
            parts.append(desc)

    # Assembler
    name = " ".join(parts)

    # Limiter la longueur totale
    if len(name) > options.max_name_length:
        name = name[:options.max_name_length - 3] + "..."

    return name


def format_marker_comment(note: Dict[str, Any]) -> str:
    """
    Formate le commentaire du marqueur avec métadonnées complètes.

    Args:
        note: Dictionnaire de la note B3

    Returns:
        Commentaire formaté
    """
    lines = []

    # Ligne 1: Infos principales
    meta_parts = []
    if note.get("operator"):
        meta_parts.append(f"Cadreur: {note['operator']}")
    if note.get("camera"):
        meta_parts.append(f"Caméra: {note['camera']}")
    if note.get("time_of_day"):
        meta_parts.append(f"Heure: {note['time_of_day']}")

    if meta_parts:
        lines.append(" | ".join(meta_parts))

    # Ligne 2: Autres cadreurs
    other_operators = _parse_json_field(note.get("other_operators"))
    if other_operators:
        lines.append(f"Autres cadreurs: {', '.join(other_operators)}")

    # Ligne 3: Participants
    competitors = _parse_json_field(note.get("competitors"))
    if competitors:
        lines.append(f"Participants: {', '.join(['#' + str(c) for c in competitors])}")

    # Séparateur
    if lines:
        lines.append("---")

    # Description complète
    content = note.get("content", "")
    if content:
        lines.append(content.strip())

    return "\n".join(lines)


def note_to_marker(
    note: Dict[str, Any],
    options: Optional[MarkerConversionOptions] = None
) -> MarkerInfo:
    """
    Convertit une note B3 en MarkerInfo.

    Args:
        note: Dictionnaire de la note B3
        options: Options de conversion

    Returns:
        MarkerInfo prêt pour génération XML
    """
    options = options or MarkerConversionOptions()

    # Calculer la position en frames
    # Note: in_frame sera calculé par le positionnement (match avec clip)
    in_frame = 0

    # Extraire les listes si elles sont en string
    competitors = note.get("competitors", [])
    if isinstance(competitors, str):
        # Parser "42, 7, 12" ou "#42 #7"
        competitors = re.findall(r'\d+', competitors)

    other_operators = note.get("other_operators", [])
    if isinstance(other_operators, str):
        other_operators = [o.strip() for o in other_operators.split(",") if o.strip()]

    marker = MarkerInfo(
        in_frame=in_frame,
        name=format_marker_name(note, options),
        comment=format_marker_comment(note),
        note_id=note.get("id"),
        rating=note.get("rating", 0),
        operator=note.get("operator"),
        camera=note.get("camera"),
        competitors=competitors,
        other_operators=other_operators,
    )

    return marker


def notes_to_markers(
    notes: List[Dict[str, Any]],
    options: Optional[MarkerConversionOptions] = None
) -> List[MarkerInfo]:
    """
    Convertit une liste de notes en marqueurs.

    Args:
        notes: Liste des notes B3
        options: Options de conversion

    Returns:
        Liste de MarkerInfo
    """
    markers = []
    for note in notes:
        try:
            marker = note_to_marker(note, options)
            markers.append(marker)
        except Exception as e:
            logger.warning(f"Failed to convert note {note.get('id')}: {e}")

    return markers


# =============================================================================
# GÉNÉRATION XML
# =============================================================================

def marker_to_xml(
    marker: MarkerInfo,
    timebase: int = 25,
    ntsc: bool = False
) -> str:
    """
    Génère le XML FCP7 pour un marqueur.

    Args:
        marker: MarkerInfo à convertir
        timebase: Timebase de la timeline
        ntsc: Mode NTSC

    Returns:
        Chaîne XML du marqueur
    """
    # Échapper les caractères spéciaux XML
    name = escape(marker.name)
    comment = escape(marker.comment)

    # Out frame (si non spécifié, même que in)
    out_frame = marker.out_frame if marker.out_frame else marker.in_frame

    xml = f"""<marker>
  <name>{name}</name>
  <comment>{comment}</comment>
  <in>{marker.in_frame}</in>
  <out>{out_frame}</out>
</marker>"""

    return xml


def generate_markers_xml(
    markers: List[MarkerInfo],
    timebase: int = 25,
    ntsc: bool = False
) -> str:
    """
    Génère le bloc XML des marqueurs.

    Args:
        markers: Liste de MarkerInfo
        timebase: Timebase de la timeline
        ntsc: Mode NTSC

    Returns:
        Bloc XML avec tous les marqueurs
    """
    if not markers:
        return ""

    xml_parts = []
    for marker in markers:
        xml_parts.append(marker_to_xml(marker, timebase, ntsc))

    return "\n".join(xml_parts)


# =============================================================================
# FONCTIONS D'ACCÈS AUX DONNÉES
# =============================================================================

def get_markers_for_day(
    day: str,
    options: Optional[MarkerConversionOptions] = None
) -> List[MarkerInfo]:
    """
    Récupère les marqueurs pour un jour de tournage.

    Args:
        day: Jour de tournage (ex: "J01", "2025-12-21")
        options: Options de conversion

    Returns:
        Liste de MarkerInfo
    """
    db = get_db()
    notes = db.get_b3_notes(day=day)

    logger.info(f"Found {len(notes)} notes for day {day}")

    return notes_to_markers(notes, options)


def get_markers_for_camera(
    camera: str,
    day: Optional[str] = None,
    options: Optional[MarkerConversionOptions] = None
) -> List[MarkerInfo]:
    """
    Récupère les marqueurs pour une caméra.

    Args:
        camera: Nom de la caméra
        day: Jour de tournage (optionnel)
        options: Options de conversion

    Returns:
        Liste de MarkerInfo
    """
    db = get_db()
    notes = db.get_b3_notes(camera=camera, day=day)

    logger.info(f"Found {len(notes)} notes for camera {camera}")

    return notes_to_markers(notes, options)


def get_markers_summary(
    day: Optional[str] = None,
    camera: Optional[str] = None
) -> Dict[str, Any]:
    """
    Récupère un résumé des marqueurs disponibles.

    Args:
        day: Filtrer par jour
        camera: Filtrer par caméra

    Returns:
        Statistiques des marqueurs
    """
    db = get_db()
    notes = db.get_b3_notes(day=day, camera=camera)

    # Calculer les statistiques
    by_rating = {i: 0 for i in range(6)}
    by_operator = {}
    by_camera = {}

    for note in notes:
        # Par rating
        rating = note.get("rating", 0)
        if 0 <= rating <= 5:
            by_rating[rating] += 1

        # Par opérateur
        operator = note.get("operator", "Unknown")
        by_operator[operator] = by_operator.get(operator, 0) + 1

        # Par caméra
        cam = note.get("camera", "Unknown")
        by_camera[cam] = by_camera.get(cam, 0) + 1

    return {
        "total": len(notes),
        "by_rating": by_rating,
        "by_operator": by_operator,
        "by_camera": by_camera,
        "good_notes": by_rating[4] + by_rating[5],  # 4+ étoiles
        "filters": {
            "day": day,
            "camera": camera
        }
    }


# =============================================================================
# EXPORTS
# =============================================================================

__all__ = [
    "MarkerInfo",
    "MarkerConversionOptions",
    "format_marker_name",
    "format_marker_comment",
    "note_to_marker",
    "notes_to_markers",
    "marker_to_xml",
    "generate_markers_xml",
    "get_markers_for_day",
    "get_markers_for_camera",
    "get_markers_summary",
    "STARS",
    "MARKER_COLORS",
]
