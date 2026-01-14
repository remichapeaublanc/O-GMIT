"""
O-GMIT Brique 4 - Générateur XML XMEML
=======================================
Génère des fichiers XML compatibles Adobe Premiere Pro.

Format: xmeml version 5 (pour fonctionnalités modernes)
Référence: docs/xml/XMEML_Reference_Premiere_Pro.md

Version: 3.0.0
Date: 2026-01-12

Changements v3.0.0 (basé sur Guide XMEML Premiere Pro Avancé):
- Version xmeml 5 (fonctionnalités modernes)
- Labels avec index entier 0-15 (au lieu de noms textuels)
- Markers avec markercolor index 0-7
- Audio: sourcetrack/trackindex pour canal source
- Audio: link pour liaison stéréo (optionnel)
- Namespace MZ pour noms de pistes
"""

from lxml import etree
from urllib.parse import quote
from pathlib import Path
from typing import Optional, Dict, List
from dataclasses import dataclass
import uuid
import json
import subprocess


@dataclass
class ClipInfo:
    """Information sur un clip média"""
    name: str
    path: str
    duration_frames: int
    timebase: int = 25
    ntsc: bool = False
    timecode: str = "00:00:00:00"
    width: int = 1920
    height: int = 1080
    audio_channels: int = 2
    audio_samplerate: int = 48000
    audio_depth: int = 16
    metadata: Optional[Dict] = None
    is_audio_only: bool = False


@dataclass
class SequenceClip:
    """Clip positionné sur une piste de séquence."""
    clip_id: str
    file_id: str
    name: str
    duration_frames: int
    timebase: int
    ntsc: bool
    start_frame: int  # Position sur la timeline
    end_frame: int    # Position fin sur la timeline
    in_point: int = 0  # Point d'entrée dans le clip source
    out_point: int = 0  # Point de sortie (= duration si clip entier)
    audio_channels: int = 2
    clean_channel: Optional[int] = None  # v0.5.4: Canal audio à utiliser (si LTC détecté)
    is_audio_only: bool = False  # v3.0.6: Fichier audio seul (WAV, etc.)
    label_color: Optional[str] = None  # v3.0.7: Couleur du label (Green, Cerulean, etc.)


@dataclass
class SequenceTrack:
    """Piste de séquence (vidéo ou audio)."""
    name: str  # Ex: "FX3 - REMI"
    track_index: int
    clips: List[SequenceClip]
    is_audio: bool = False
    source_video_track: int = 0  # Pour audio: index de la piste vidéo liée


@dataclass
class MediaInfo:
    """Métadonnées média extraites via FFprobe"""
    duration_seconds: float
    duration_frames: int
    width: int
    height: int
    fps: float
    timebase: int
    ntsc: bool
    timecode: Optional[str] = None
    audio_channels: int = 2
    audio_samplerate: int = 48000
    audio_depth: int = 16


@dataclass
class MarkerInfo:
    """Information sur un marker Premiere Pro."""
    name: str  # Titre affiché du marker
    comment: str  # Description détaillée
    in_frame: int  # Position en frames (dans le clip source)
    out_frame: int  # Position fin (= in_frame + durée, souvent +3000 frames ~120s)
    color: Optional[int] = None  # pproColor (ARGB integer)


# Couleurs Premiere Pro pour markers (pproColor ARGB) - index 0-7
# v3.0.7: Couleurs markers Premiere - valeurs pproColor (ARGB décimal)
# Extraites d'un export XML Premiere Pro réel
PREMIERE_MARKER_COLORS = {
    "green": 4280578025,    # 0xFF4CDE69 - Vert
    "red": 4294741314,      # 0xFFF54D42 - Rouge
    "purple": 4286578816,   # 0xFF800080 - Violet (estimé)
    "orange": 4292277273,   # 0xFFD28919 - Orange
    "yellow": 4294967040,   # 0xFFFFFF00 - Jaune (estimé)
    "white": 4294967295,    # 0xFFFFFFFF - Blanc
    "blue": 4281740498,     # 0xFF5DB2D2 - Bleu clair
    "cyan": 4281049552,     # 0xFF52B4D0 - Cyan
}

# Couleurs Premiere Pro pour labels de clips - index 0-15
# Ref: Guide XMEML Premiere Pro Avancé - Table 4.1
PREMIERE_LABEL_COLORS = {
    "violet": 0,
    "iris": 1,
    "caribbean": 2,
    "lavender": 3,
    "cerulean": 4,
    "forest": 5,
    "rose": 6,
    "mango": 7,
    "purple": 8,
    "blue": 9,
    "teal": 10,
    "magenta": 11,
    "tan": 12,
    "green": 13,
    "brown": 14,
    "yellow": 15,
}


def get_media_info(file_path: str) -> Optional[MediaInfo]:
    """
    Extrait les métadonnées d'un fichier média via FFprobe.

    Returns:
        MediaInfo ou None si erreur
    """
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "quiet",
                "-print_format", "json",
                "-show_format", "-show_streams",
                file_path
            ],
            capture_output=True,
            text=True,
        )
        data = json.loads(result.stdout)

        # Trouver le stream vidéo
        video_stream = None
        audio_stream = None
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video" and not video_stream:
                video_stream = stream
            elif stream.get("codec_type") == "audio" and not audio_stream:
                audio_stream = stream

        if not video_stream:
            return None

        # Calculer le framerate
        fps_str = video_stream.get("r_frame_rate", "25/1")
        num, denom = map(int, fps_str.split("/"))
        fps = num / denom if denom else 25

        # Déterminer timebase et NTSC
        timebase = round(fps)
        ntsc = False
        if abs(fps - 23.976) < 0.01:
            timebase = 24
            ntsc = True
        elif abs(fps - 29.97) < 0.01:
            timebase = 30
            ntsc = True
        elif abs(fps - 59.94) < 0.01:
            timebase = 60
            ntsc = True

        # Durée
        duration_seconds = float(data.get("format", {}).get("duration", 0))
        duration_frames = int(duration_seconds * fps)

        # Timecode (si disponible)
        timecode = None
        tags = video_stream.get("tags", {})
        if "timecode" in tags:
            timecode = tags["timecode"]

        # Audio
        audio_channels = int(audio_stream.get("channels", 2)) if audio_stream else 2
        audio_samplerate = int(audio_stream.get("sample_rate", 48000)) if audio_stream else 48000
        # Depth from bits_per_sample or default
        audio_depth = 16
        if audio_stream:
            bits = audio_stream.get("bits_per_sample") or audio_stream.get("bits_per_raw_sample")
            if bits:
                audio_depth = int(bits)

        return MediaInfo(
            duration_seconds=duration_seconds,
            duration_frames=duration_frames,
            width=int(video_stream.get("width", 1920)),
            height=int(video_stream.get("height", 1080)),
            fps=fps,
            timebase=timebase,
            ntsc=ntsc,
            timecode=timecode,
            audio_channels=audio_channels,
            audio_samplerate=audio_samplerate,
            audio_depth=audio_depth,
        )

    except Exception as e:
        print(f"FFprobe error for {file_path}: {e}")
        return None


class FCP7XMLGenerator:
    """
    Générateur de fichiers XML FCP7 (xmeml v4) pour Adobe Premiere Pro.

    Basé sur le format Tentacle Sync Studio qui est compatible Premiere.

    Usage:
        gen = FCP7XMLGenerator("Mon_Projet")
        rushes = gen.add_bin(gen.root_children, "RUSHES")
        gen.add_clip(rushes, "clip.mp4", "/path/to/clip.mp4", 1000, ...)
        gen.write("output.xml")
    """

    def __init__(self, project_name: str):
        """
        Initialise le générateur.

        Args:
            project_name: Nom du projet (pour référence interne)
        """
        # Racine xmeml version 5 (fonctionnalités modernes Premiere Pro)
        self.root = etree.Element("xmeml", version="5")

        # v3.0.20: Plus de bin racine - éléments directement sous <xmeml>
        # Permet d'avoir RUSHES_date directement à la racine du projet Premiere
        # au lieu de Export_xxx.fcpxml > RUSHES_date
        self.root_children = self.root  # Les enfants sont ajoutés directement à <xmeml>

        # Registres internes
        self._files: Dict[str, str] = {}  # path -> file_id
        self._file_counter = 0
        self._clip_counter = 0
        self._clips: List[Dict] = []

        # Stocker le nom pour référence
        self.project_name = project_name

    def add_bin(self, parent, name: str):
        """
        Ajoute un bin (chutier/dossier).

        Args:
            parent: Élément parent (children element)
            name: Nom du bin

        Returns:
            Élément children du bin (pour ajouter des sous-éléments)
        """
        bin_elem = etree.SubElement(parent, "bin")
        etree.SubElement(bin_elem, "name").text = name
        etree.SubElement(bin_elem, "updatebehavior").text = "add"
        etree.SubElement(bin_elem, "uuid").text = str(uuid.uuid4()).upper()
        children = etree.SubElement(bin_elem, "children")
        return children

    def add_clip(
        self,
        parent,
        name: str,
        path: str,
        duration_frames: int,
        timebase: int = 25,
        ntsc: bool = False,
        timecode: str = "00:00:00:00",
        width: int = 1920,
        height: int = 1080,
        audio_channels: int = 2,
        audio_samplerate: int = 48000,
        audio_depth: int = 16,
        clean_channel: Optional[int] = None,
        metadata: Optional[Dict] = None,
        label_color: Optional[str] = None,
        is_audio_only: bool = False,
        markers: Optional[List['MarkerInfo']] = None,
    ) -> str:
        """
        Ajoute un clip maître avec structure complète Tentacle.

        Args:
            parent: Élément parent (bin children)
            name: Nom du clip (sans extension pour l'affichage)
            path: Chemin complet du fichier média
            duration_frames: Durée en frames
            timebase: Base temps (24, 25, 30, 60)
            ntsc: True pour 23.976, 29.97, 59.94
            timecode: Timecode de début (ex: "01:00:00:00")
            width: Largeur vidéo
            height: Hauteur vidéo
            audio_channels: Nombre de canaux audio (1=mono, 2=stereo)
            audio_samplerate: Fréquence audio (48000)
            audio_depth: Profondeur bits audio (16, 24, 32)
            clean_channel: v4.2.2 - Canal source pour mono (1=left, 2=right si LTC détecté)
            metadata: Dict avec scene, shot, note, good, etc.
            label_color: Couleur du label (Violet, Iris, etc.)
            is_audio_only: True pour fichier audio seul (WAV, etc.)
            markers: Liste de MarkerInfo pour ajouter des markers visibles

        Returns:
            ID du clip créé
        """
        self._clip_counter += 1
        clip_id = f"{self._sanitize_id(name)}_clip_{self._clip_counter - 1}"

        # Générer un file_id unique
        file_id = self._get_or_create_file_id(path, name)

        # Élément clip
        clip = etree.SubElement(parent, "clip", id=clip_id)
        etree.SubElement(clip, "name").text = name

        # Rate
        self._add_rate(clip, timebase, ntsc)

        # Duration, in, out
        etree.SubElement(clip, "duration").text = str(duration_frames)
        etree.SubElement(clip, "in").text = "0"
        etree.SubElement(clip, "out").text = str(duration_frames)

        # Master clip identifiers
        etree.SubElement(clip, "masterclipid").text = clip_id
        etree.SubElement(clip, "ismasterclip").text = "TRUE"

        # Logging info (métadonnées)
        if metadata:
            self._add_logging_info(clip, metadata)
        else:
            # Ajouter logginginfo vide comme Tentacle
            logging = etree.SubElement(clip, "logginginfo")
            etree.SubElement(logging, "scene")
            etree.SubElement(logging, "shottake")
            etree.SubElement(logging, "lognote")

        # Media structure
        # v3.0.6: Structure différente selon le type de fichier
        # - Audio-only: <media><audio> seulement (cohérent avec placement sur pistes AUDIO dans séquence)
        # - Vidéo: <media><video><audio>
        media = etree.SubElement(clip, "media")

        if is_audio_only:
            # v3.0.6: Fichier audio seul - structure sans <video>
            # IMPORTANT: Les clips audio-only doivent être placés sur pistes AUDIO dans la séquence
            # (voir add_sequence() - skip sur pistes vidéo, traitement spécial sur pistes audio)
            self._add_audio_only_tracks(
                media, clip_id, file_id, name, path,
                duration_frames, timebase, ntsc, timecode,
                audio_channels, audio_samplerate, audio_depth
            )
        else:
            self._add_video_track(
                media, clip_id, file_id, name, path,
                duration_frames, timebase, ntsc, timecode,
                width, height, audio_channels, audio_samplerate, audio_depth,
                clean_channel=clean_channel
            )
            self._add_audio_tracks(
                media, clip_id, file_id, name,
                duration_frames, timebase, ntsc,
                audio_channels,
                clean_channel=clean_channel
            )

        # Markers (visibles dans Premiere, contrairement à lognote)
        if markers:
            for marker in markers:
                self._add_marker(clip, marker)

        # Labels (couleur du clip dans Premiere)
        # v3.0.7: Format correct: <labels><label2>ColorName</label2></labels>
        # IMPORTANT: Premiere utilise <label2> avec le NOM de la couleur (pas l'index)
        # Découvert par comparaison avec XML exporté par Premiere
        if label_color:
            # Valider que la couleur existe dans le mapping
            if isinstance(label_color, str):
                color_lower = label_color.lower()
                if color_lower in PREMIERE_LABEL_COLORS:
                    # Capitaliser correctement: "forest" → "Forest"
                    color_name = color_lower.capitalize()
                else:
                    color_name = "Iris"  # Défaut si couleur invalide
            else:
                # Si c'est un index, convertir en nom de couleur
                index_to_color = {v: k.capitalize() for k, v in PREMIERE_LABEL_COLORS.items()}
                color_name = index_to_color.get(int(label_color), "Iris")
            labels = etree.SubElement(clip, "labels")
            etree.SubElement(labels, "label2").text = color_name

        # Enregistrer pour référence
        self._clips.append({
            "id": clip_id,
            "name": name,
            "path": path,
            "file_id": file_id,
            "duration": duration_frames,
            "timebase": timebase,
            "ntsc": ntsc,
        })

        return clip_id

    def _add_video_track(
        self,
        media_elem,
        clip_id: str,
        file_id: str,
        name: str,
        path: str,
        duration_frames: int,
        timebase: int,
        ntsc: bool,
        timecode: str,
        width: int,
        height: int,
        audio_channels: int,
        audio_samplerate: int,
        audio_depth: int,
        clean_channel: Optional[int] = None
    ):
        """Ajoute la piste vidéo avec clipitem et file complet."""
        video = etree.SubElement(media_elem, "video")
        track = etree.SubElement(video, "track")

        clipitem_id = f"{self._sanitize_id(name)}_V1_1"
        clipitem = etree.SubElement(track, "clipitem", id=clipitem_id)

        etree.SubElement(clipitem, "masterclipid").text = clip_id
        etree.SubElement(clipitem, "name").text = name
        self._add_rate(clipitem, timebase, ntsc)
        etree.SubElement(clipitem, "duration").text = str(duration_frames)

        # File complet (première occurrence)
        file_elem = etree.SubElement(clipitem, "file", id=file_id)
        filename = Path(path).name
        etree.SubElement(file_elem, "name").text = filename
        etree.SubElement(file_elem, "pathurl").text = self._path_to_uri(path)
        etree.SubElement(file_elem, "duration").text = str(duration_frames)
        self._add_rate(file_elem, timebase, ntsc)

        # Timecode complet
        self._add_timecode(file_elem, timecode, timebase, ntsc)

        # Media dans file (samplecharacteristics)
        file_media = etree.SubElement(file_elem, "media")

        # Video samplecharacteristics
        # v3.0.17: FIX BUG EXTENSION - Ajouter rate et autres attributs manquants
        # Sans ces éléments, Premiere ne peut pas calculer les limites du clip
        file_video = etree.SubElement(file_media, "video")
        video_sample = etree.SubElement(file_video, "samplecharacteristics")
        # Rate DOIT être présent pour que Premiere connaisse le framerate source
        self._add_rate(video_sample, timebase, ntsc)
        etree.SubElement(video_sample, "width").text = str(width)
        etree.SubElement(video_sample, "height").text = str(height)
        etree.SubElement(video_sample, "anamorphic").text = "FALSE"
        etree.SubElement(video_sample, "pixelaspectratio").text = "square"
        etree.SubElement(video_sample, "fielddominance").text = "none"

        # v0.5.6: Audio format Premiere Pro - format SIMPLE
        # Une seule section <audio> avec channelcount=2 (pas de layout ni audiochannel)
        # Le mapping des canaux se fait dans les pistes de séquence via sourcetrack/trackindex
        file_audio = etree.SubElement(file_media, "audio")
        audio_sample = etree.SubElement(file_audio, "samplecharacteristics")
        etree.SubElement(audio_sample, "depth").text = str(audio_depth)
        etree.SubElement(audio_sample, "samplerate").text = str(audio_samplerate)
        etree.SubElement(file_audio, "channelcount").text = "2"

    def _add_audio_tracks(
        self,
        media_elem,
        clip_id: str,
        file_id: str,
        name: str,
        duration_frames: int,
        timebase: int,
        ntsc: bool,
        audio_channels: int,
        clean_channel: Optional[int] = None
    ):
        """Ajoute les pistes audio avec références au fichier.

        v3.0.1: Format stéréo correct pour Premiere Pro.
        - Stéréo normal: 2 clipitems LIÉS (via <link>) = piste stéréo
        - LTC détecté: 2 clipitems vers même canal, NON liés = dual mono

        Ref: Guide XMEML section 3.2 - Sans <link>, Premiere interprète comme Dual Mono.
        """
        audio = etree.SubElement(media_elem, "audio")

        # Générer les IDs des clipitems
        sanitized = self._sanitize_id(name)
        clipitem_id_1 = f"{sanitized}_A1_1"
        clipitem_id_2 = f"{sanitized}_A2_1"

        if clean_channel is not None:
            # LTC détecté: les 2 pistes pointent vers le canal clean (sans LTC)
            # PAS de link = Dual Mono (même signal à gauche et droite)
            channels_to_add = [(1, clean_channel, clipitem_id_1), (2, clean_channel, clipitem_id_2)]
            use_stereo_link = False
        else:
            # Stéréo normal: piste 1 → canal 1, piste 2 → canal 2
            # AVEC link = piste stéréo liée
            channels_to_add = [(1, 1, clipitem_id_1), (2, 2, clipitem_id_2)]
            use_stereo_link = True

        for track_idx, source_ch, clipitem_id in channels_to_add:
            track = etree.SubElement(audio, "track")
            clipitem = etree.SubElement(track, "clipitem", id=clipitem_id)

            etree.SubElement(clipitem, "masterclipid").text = clip_id
            etree.SubElement(clipitem, "name").text = name
            self._add_rate(clipitem, timebase, ntsc)
            etree.SubElement(clipitem, "duration").text = str(duration_frames)

            # File reference (vide, réutilise l'ID)
            etree.SubElement(clipitem, "file", id=file_id)

            # Sourcetrack - pointe vers le CANAL SOURCE dans le fichier (1=L, 2=R)
            sourcetrack = etree.SubElement(clipitem, "sourcetrack")
            etree.SubElement(sourcetrack, "mediatype").text = "audio"
            etree.SubElement(sourcetrack, "trackindex").text = str(source_ch)

            # v3.0.1: Ajouter <link> pour stéréo lié (fichiers sans LTC)
            # Ref: Guide XMEML section 3.2 - "les deux canaux doivent être liés explicitement"
            if use_stereo_link:
                # Link vers le clip audio 1
                link1 = etree.SubElement(clipitem, "link")
                etree.SubElement(link1, "linkclipref").text = clipitem_id_1
                etree.SubElement(link1, "mediatype").text = "audio"
                etree.SubElement(link1, "trackindex").text = "1"
                etree.SubElement(link1, "clipindex").text = "1"
                # Link vers le clip audio 2
                link2 = etree.SubElement(clipitem, "link")
                etree.SubElement(link2, "linkclipref").text = clipitem_id_2
                etree.SubElement(link2, "mediatype").text = "audio"
                etree.SubElement(link2, "trackindex").text = "2"
                etree.SubElement(link2, "clipindex").text = "1"

    def _add_audio_only_tracks(
        self,
        media_elem,
        clip_id: str,
        file_id: str,
        name: str,
        path: str,
        duration_frames: int,
        timebase: int,
        ntsc: bool,
        timecode: str,
        audio_channels: int,
        audio_samplerate: int,
        audio_depth: int
    ):
        """Ajoute les pistes pour un fichier audio seul (WAV, etc.)."""
        audio = etree.SubElement(media_elem, "audio")
        track = etree.SubElement(audio, "track")

        clipitem_id = f"{self._sanitize_id(name)}_A1_1"
        clipitem = etree.SubElement(track, "clipitem", id=clipitem_id)

        etree.SubElement(clipitem, "masterclipid").text = clip_id
        etree.SubElement(clipitem, "name").text = name
        self._add_rate(clipitem, timebase, ntsc)
        etree.SubElement(clipitem, "duration").text = str(duration_frames)

        # File complet pour audio
        file_elem = etree.SubElement(clipitem, "file", id=file_id)
        filename = Path(path).name
        etree.SubElement(file_elem, "name").text = filename
        etree.SubElement(file_elem, "pathurl").text = self._path_to_uri(path)
        etree.SubElement(file_elem, "duration").text = str(duration_frames)
        self._add_rate(file_elem, timebase, ntsc)

        # Timecode
        self._add_timecode(file_elem, timecode, timebase, ntsc)

        # Media dans file - v3.0.5: Structure exacte Premiere Pro
        # Ref: XML exporté depuis Premiere avec fichier .wav importé manuellement
        file_media = etree.SubElement(file_elem, "media")
        file_audio = etree.SubElement(file_media, "audio")
        audio_sample = etree.SubElement(file_audio, "samplecharacteristics")
        etree.SubElement(audio_sample, "depth").text = str(audio_depth)  # depth avant samplerate
        etree.SubElement(audio_sample, "samplerate").text = str(audio_samplerate)
        etree.SubElement(file_audio, "channelcount").text = str(audio_channels)
        # v3.0.5: Pas de <layout> ni <channellabel> - Premiere ne les utilise pas
        audiochannel = etree.SubElement(file_audio, "audiochannel")
        etree.SubElement(audiochannel, "sourcechannel").text = "1"

        # Sourcetrack
        sourcetrack = etree.SubElement(clipitem, "sourcetrack")
        etree.SubElement(sourcetrack, "mediatype").text = "audio"
        etree.SubElement(sourcetrack, "trackindex").text = "1"

    def _add_image_only_track(
        self,
        media_elem,
        clip_id: str,
        file_id: str,
        name: str,
        path: str,
        duration_frames: int,
        timebase: int,
        ntsc: bool,
        timecode: str,
        width: int,
        height: int
    ):
        """
        v3.0.4: Ajoute les pistes pour un fichier image seul (JPG, DNG, TIFF, etc.).

        Structure: seulement <video> dans <media>, pas de <audio>.
        """
        video = etree.SubElement(media_elem, "video")
        track = etree.SubElement(video, "track")

        clipitem_id = f"{self._sanitize_id(name)}_V1_1"
        clipitem = etree.SubElement(track, "clipitem", id=clipitem_id)

        etree.SubElement(clipitem, "masterclipid").text = clip_id
        etree.SubElement(clipitem, "name").text = name
        self._add_rate(clipitem, timebase, ntsc)
        etree.SubElement(clipitem, "duration").text = str(duration_frames)

        # File complet pour image
        file_elem = etree.SubElement(clipitem, "file", id=file_id)
        filename = Path(path).name
        etree.SubElement(file_elem, "name").text = filename
        etree.SubElement(file_elem, "pathurl").text = self._path_to_uri(path)
        etree.SubElement(file_elem, "duration").text = str(duration_frames)
        self._add_rate(file_elem, timebase, ntsc)

        # Timecode
        self._add_timecode(file_elem, timecode, timebase, ntsc)

        # Media dans file - seulement video, pas audio
        # v3.0.17: FIX BUG EXTENSION - Ajouter rate et attributs manquants
        file_media = etree.SubElement(file_elem, "media")
        file_video = etree.SubElement(file_media, "video")
        video_sample = etree.SubElement(file_video, "samplecharacteristics")
        self._add_rate(video_sample, timebase, ntsc)
        etree.SubElement(video_sample, "width").text = str(width)
        etree.SubElement(video_sample, "height").text = str(height)
        etree.SubElement(video_sample, "anamorphic").text = "FALSE"
        etree.SubElement(video_sample, "pixelaspectratio").text = "square"
        etree.SubElement(video_sample, "fielddominance").text = "none"

        # Sourcetrack
        sourcetrack = etree.SubElement(clipitem, "sourcetrack")
        etree.SubElement(sourcetrack, "mediatype").text = "video"

    def _add_rate(self, parent, timebase: int, ntsc: bool):
        """Ajoute un élément rate."""
        rate = etree.SubElement(parent, "rate")
        etree.SubElement(rate, "ntsc").text = "TRUE" if ntsc else "FALSE"
        etree.SubElement(rate, "timebase").text = str(timebase)

    def _add_timecode(self, parent, timecode: str, timebase: int, ntsc: bool):
        """Ajoute un élément timecode complet (format Tentacle)."""
        tc = etree.SubElement(parent, "timecode")
        tc_rate = etree.SubElement(tc, "rate")
        etree.SubElement(tc_rate, "ntsc").text = "TRUE" if ntsc else "FALSE"
        etree.SubElement(tc_rate, "timebase").text = str(timebase)
        etree.SubElement(tc, "string").text = timecode
        tc_frame = self._timecode_to_frames(timecode, timebase, ntsc)
        etree.SubElement(tc, "frame").text = str(tc_frame)
        etree.SubElement(tc, "source").text = "source"
        etree.SubElement(tc, "displayformat").text = "NDF"

    def _add_logging_info(self, clip, metadata: Dict):
        """Ajoute les métadonnées logginginfo au clip."""
        logging = etree.SubElement(clip, "logginginfo")

        # Scene
        scene = metadata.get("scene", "")
        etree.SubElement(logging, "scene").text = str(scene) if scene else None

        # Shot/Take
        shot = metadata.get("shot", "") or metadata.get("take", "")
        etree.SubElement(logging, "shottake").text = str(shot) if shot else None

        # Log note
        note = metadata.get("note", "") or metadata.get("comment", "") or metadata.get("description", "")
        etree.SubElement(logging, "lognote").text = str(note) if note else None

        # Good marker
        if metadata.get("good"):
            etree.SubElement(logging, "good").text = "TRUE"

    def _add_marker(self, parent, marker: 'MarkerInfo'):
        """
        Ajoute un marker Premiere Pro au clip.

        Format Premiere (v3.0.7 - découvert par analyse XML export Premiere):
        <marker>
            <comment>Description</comment>
            <name>Titre du marker</name>
            <in>150</in>
            <out>150</out>
            <pproColor>4280578025</pproColor>
        </marker>

        pproColor: Valeur ARGB 32-bit en décimal (ex: 4280578025 = 0xFF4CDE69 = vert)

        Args:
            parent: Élément parent (clipitem)
            marker: MarkerInfo avec les données du marker
        """
        marker_elem = etree.SubElement(parent, "marker")
        etree.SubElement(marker_elem, "comment").text = marker.comment or ""
        etree.SubElement(marker_elem, "name").text = marker.name
        etree.SubElement(marker_elem, "in").text = str(marker.in_frame)
        etree.SubElement(marker_elem, "out").text = str(marker.out_frame)
        if marker.color is not None:
            # Convertir le nom de couleur en pproColor ARGB si nécessaire
            if isinstance(marker.color, str):
                ppro_color = PREMIERE_MARKER_COLORS.get(marker.color.lower(), PREMIERE_MARKER_COLORS["green"])
            else:
                ppro_color = int(marker.color)
            etree.SubElement(marker_elem, "pproColor").text = str(ppro_color)

    def _get_or_create_file_id(self, path: str, name: str) -> str:
        """Retourne l'ID du fichier, le crée si nécessaire."""
        if path not in self._files:
            self._file_counter += 1
            # Créer un ID unique basé sur le nom et un hash
            sanitized = self._sanitize_id(name)
            # Ajouter un identifiant unique
            unique_part = str(hash(path) & 0xFFFFFFFFFFFFFFFF)
            self._files[path] = f"{sanitized}_{unique_part}_file"
        return self._files[path]

    def _sanitize_id(self, name: str) -> str:
        """Nettoie un nom pour l'utiliser comme ID XML."""
        # Enlever l'extension
        name = Path(name).stem
        # Remplacer les caractères non-alphanumériques
        result = ""
        for c in name:
            if c.isalnum() or c == "_":
                result += c
            elif c in " -":
                result += "_"
        return result or "clip"

    def _path_to_uri(self, path: str) -> str:
        """
        Convertit un chemin en URI file:// valide.

        Gère:
        - macOS: /Volumes/... -> file://localhost/Volumes/...
        - Windows UNC: //Server/... -> file:////Server/...
        - Windows Drive: Z:/... -> file://localhost/Z:/...
        """
        # Normaliser les séparateurs
        path = path.replace("\\", "/")

        # Encodage URL (préserver / et :)
        encoded = quote(path, safe="/:")

        if path.startswith("//"):
            # Chemin UNC Windows: file:////Server/Share/...
            return f"file://{encoded}"
        elif len(path) > 1 and path[1] == ":":
            # Lettre de lecteur Windows: file://localhost/Z:/...
            return f"file://localhost/{encoded}"
        else:
            # macOS/Linux: file://localhost/Volumes/...
            return f"file://localhost{encoded}"

    def _timecode_to_frames(self, timecode: str, timebase: int, ntsc: bool) -> int:
        """Convertit un timecode HH:MM:SS:FF en frames."""
        try:
            parts = timecode.split(":")
            if len(parts) != 4:
                return 0

            h, m, s, f = map(int, parts)

            # FPS effectif
            if ntsc:
                fps = timebase * 1000 / 1001
            else:
                fps = float(timebase)

            total_seconds = h * 3600 + m * 60 + s
            total_frames = int(total_seconds * fps) + f

            return total_frames

        except:
            return 0

    def _timecode_to_seconds(self, timecode: str, timebase: int, ntsc: bool) -> float:
        """
        v3.0.3: Convertit un timecode HH:MM:SS:FF en secondes absolues.

        Le champ frames (FF) est interprété selon le timebase fourni.
        Ex: 00:00:10:25 à 50fps = 10 + 25/50 = 10.5 secondes
        """
        try:
            parts = timecode.split(":")
            if len(parts) != 4:
                return 0.0

            h, m, s, f = map(int, parts)

            # FPS effectif
            if ntsc:
                fps = timebase * 1000 / 1001
            else:
                fps = float(timebase)

            total_seconds = h * 3600 + m * 60 + s + (f / fps)
            return total_seconds

        except:
            return 0.0

    def _seconds_to_timecode(self, seconds: float, timebase: int, ntsc: bool) -> str:
        """
        v3.2.2: Convertit des secondes en timecode HH:MM:SS:FF.

        Args:
            seconds: Temps en secondes
            timebase: Base temps (25, 30, etc.)
            ntsc: Mode NTSC (29.97, 23.976, etc.)

        Returns:
            Timecode au format "HH:MM:SS:FF"
        """
        if seconds <= 0:
            return "00:00:00:00"

        # FPS effectif
        if ntsc:
            fps = timebase * 1000 / 1001
        else:
            fps = float(timebase)

        total_frames = int(seconds * fps)
        frames_per_second = int(fps)

        f = total_frames % frames_per_second
        total_seconds_int = total_frames // frames_per_second
        s = total_seconds_int % 60
        total_minutes = total_seconds_int // 60
        m = total_minutes % 60
        h = total_minutes // 60

        return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"

    def add_clip_from_file(
        self,
        parent,
        file_path: str,
        metadata: Optional[Dict] = None,
        label_color: Optional[str] = None,
        markers: Optional[List['MarkerInfo']] = None,
    ) -> Optional[str]:
        """
        Ajoute un clip en extrayant automatiquement les métadonnées via FFprobe.

        Args:
            parent: Élément parent
            file_path: Chemin du fichier média
            metadata: Métadonnées additionnelles
            label_color: Couleur du label
            markers: Liste de MarkerInfo pour markers visibles

        Returns:
            ID du clip ou None si erreur
        """
        media_info = get_media_info(file_path)
        if not media_info:
            return None

        name = Path(file_path).stem

        return self.add_clip(
            parent=parent,
            name=name,
            path=file_path,
            duration_frames=media_info.duration_frames,
            timebase=media_info.timebase,
            ntsc=media_info.ntsc,
            timecode=media_info.timecode or "00:00:00:00",
            width=media_info.width,
            height=media_info.height,
            audio_channels=media_info.audio_channels,
            audio_samplerate=media_info.audio_samplerate,
            audio_depth=media_info.audio_depth,
            metadata=metadata,
            label_color=label_color,
            markers=markers,
        )

    def add_sequence(
        self,
        parent,
        name: str,
        video_tracks: List[SequenceTrack],
        timebase: int = 25,
        ntsc: bool = False,
        width: int = 1920,
        height: int = 1080,
        audio_samplerate: int = 48000,
        audio_depth: int = 16,
        markers: Optional[List['MarkerInfo']] = None,
        sequence_start_timecode: str = "00:00:00:00",
    ) -> str:
        """
        Ajoute une séquence (timeline) avec pistes vidéo et audio.

        Args:
            parent: Élément parent (children element)
            name: Nom de la séquence
            video_tracks: Liste des pistes vidéo (SequenceTrack)
            timebase: Base temps de la séquence
            ntsc: Mode NTSC
            width: Largeur de la séquence
            height: Hauteur de la séquence
            audio_samplerate: Fréquence audio
            audio_depth: Profondeur audio
            markers: Liste de MarkerInfo pour markers de séquence
            sequence_start_timecode: Timecode de début de la séquence (v3.2.2)

        Returns:
            ID de la séquence
        """
        seq_id = f"{self._sanitize_id(name)}_seq_{self._clip_counter}"
        self._clip_counter += 1

        # Calculer la durée totale (max de toutes les pistes)
        total_duration = 0
        for track in video_tracks:
            for clip in track.clips:
                if clip.end_frame > total_duration:
                    total_duration = clip.end_frame

        # Élément sequence
        sequence = etree.SubElement(parent, "sequence", id=seq_id)
        etree.SubElement(sequence, "updatebehavior").text = "add"
        etree.SubElement(sequence, "name").text = name
        etree.SubElement(sequence, "duration").text = str(total_duration)
        self._add_rate(sequence, timebase, ntsc)

        # Timecode de la séquence (v3.2.2: configurable pour timeline compacte)
        self._add_timecode(sequence, sequence_start_timecode, timebase, ntsc)

        # In/out non définis
        etree.SubElement(sequence, "in").text = "-1"
        etree.SubElement(sequence, "out").text = "-1"

        # v3.0.2: Markers de séquence
        if markers:
            for marker in markers:
                self._add_marker(sequence, marker)

        # Media
        media = etree.SubElement(sequence, "media")

        # === VIDEO ===
        video = etree.SubElement(media, "video")

        # Format vidéo
        fmt = etree.SubElement(video, "format")
        sample = etree.SubElement(fmt, "samplecharacteristics")
        etree.SubElement(sample, "width").text = str(width)
        etree.SubElement(sample, "height").text = str(height)
        etree.SubElement(sample, "anamorphic").text = "FALSE"
        etree.SubElement(sample, "pixelaspectratio").text = "Square"
        etree.SubElement(sample, "fielddominance").text = "none"
        self._add_rate(sample, timebase, ntsc)
        etree.SubElement(sample, "colordepth").text = "24"

        # Codec
        codec = etree.SubElement(sample, "codec")
        etree.SubElement(codec, "name").text = "Apple ProRes 422"
        appdata = etree.SubElement(codec, "appspecificdata")
        etree.SubElement(appdata, "appname").text = "Final Cut Pro"
        etree.SubElement(appdata, "appmanufacturer").text = "Apple Inc."
        etree.SubElement(appdata, "appversion").text = "7.0"
        data = etree.SubElement(appdata, "data")
        qtcodec = etree.SubElement(data, "qtcodec")
        etree.SubElement(qtcodec, "codecname").text = "Apple ProRes 422"
        etree.SubElement(qtcodec, "codectypename").text = "Apple ProRes 422"
        etree.SubElement(qtcodec, "codectypecode").text = "apcn"
        etree.SubElement(qtcodec, "codecvendorcode").text = "appl"
        etree.SubElement(qtcodec, "spatialquality").text = "1024"
        etree.SubElement(qtcodec, "temporalquality").text = "0"
        etree.SubElement(qtcodec, "keyframerate").text = "0"
        etree.SubElement(qtcodec, "datarate").text = "0"

        # Pistes vidéo
        clip_index_counter = {}  # Pour numéroter les clips par piste
        for vtrack in video_tracks:
            # v3.0.6: Ne pas créer de piste vidéo si TOUS les clips sont audio-only
            has_video_clips = any(not clip.is_audio_only for clip in vtrack.clips)
            if not has_video_clips:
                continue  # Passer à la piste suivante (pas de track vidéo vide)

            track_elem = etree.SubElement(video, "track")
            # Nom de piste Premiere Pro (visible dans le panel Timeline)
            if vtrack.name:
                track_elem.set("MZ.TrackName", vtrack.name)

            for clip in vtrack.clips:
                # v3.0.6: Sauter les clips audio-only sur les pistes vidéo
                # (ils seront traités uniquement sur les pistes audio)
                if clip.is_audio_only:
                    continue

                # Générer un ID unique pour ce clipitem dans la séquence
                track_prefix = f"V{vtrack.track_index}"
                clip_idx = clip_index_counter.get(vtrack.track_index, 0) + 1
                clip_index_counter[vtrack.track_index] = clip_idx
                clipitem_id = f"{self._sanitize_id(clip.name)}_{track_prefix}_{clip_idx}"

                clipitem = etree.SubElement(track_elem, "clipitem", id=clipitem_id)
                etree.SubElement(clipitem, "name").text = clip.name

                # v3.0.18: FIX BUG EXTENSION - Utiliser le timebase SÉQUENCE, pas SOURCE
                # Premiere attend que les clipitems de séquence soient exprimés dans le
                # timebase de la timeline. Sans cela, les clips peuvent être étendus
                # au-delà de leur durée réelle.
                # Calculer le facteur de conversion source → séquence
                if clip.ntsc:
                    source_fps = clip.timebase * 1000 / 1001
                else:
                    source_fps = float(clip.timebase)
                if ntsc:
                    seq_fps = timebase * 1000 / 1001
                else:
                    seq_fps = float(timebase)

                # Convertir les valeurs de frames source vers frames séquence
                duration_seq = int(clip.duration_frames * seq_fps / source_fps)
                in_point_seq = int(clip.in_point * seq_fps / source_fps)
                out_point_source = clip.out_point or clip.duration_frames
                out_point_seq = int(out_point_source * seq_fps / source_fps)

                etree.SubElement(clipitem, "duration").text = str(duration_seq)
                self._add_rate(clipitem, timebase, ntsc)  # Timebase SÉQUENCE
                etree.SubElement(clipitem, "enabled").text = "TRUE"  # Manquant avant!
                etree.SubElement(clipitem, "in").text = str(in_point_seq)
                etree.SubElement(clipitem, "out").text = str(out_point_seq)
                etree.SubElement(clipitem, "start").text = str(clip.start_frame)
                etree.SubElement(clipitem, "end").text = str(clip.end_frame)
                etree.SubElement(clipitem, "pixelaspectratio").text = "Square"
                etree.SubElement(clipitem, "anamorphic").text = "FALSE"
                etree.SubElement(clipitem, "alphatype").text = "none"

                # Référence au fichier
                etree.SubElement(clipitem, "file", id=clip.file_id)

                etree.SubElement(clipitem, "fielddominance").text = "none"

                # Sourcetrack
                sourcetrack = etree.SubElement(clipitem, "sourcetrack")
                etree.SubElement(sourcetrack, "mediatype").text = "video"

                # Links (vidéo + audio)
                # Link vers soi-même
                link = etree.SubElement(clipitem, "link")
                etree.SubElement(link, "linkclipref").text = clipitem_id
                etree.SubElement(link, "mediatype").text = "video"
                etree.SubElement(link, "trackindex").text = str(vtrack.track_index)
                etree.SubElement(link, "clipindex").text = str(clip_idx)

                # Links vers pistes audio
                for ch in range(1, clip.audio_channels + 1):
                    audio_track_idx = (vtrack.track_index - 1) * 2 + ch
                    audio_clipitem_id = f"{self._sanitize_id(clip.name)}_A{audio_track_idx}_{clip_idx}"
                    link = etree.SubElement(clipitem, "link")
                    etree.SubElement(link, "linkclipref").text = audio_clipitem_id
                    etree.SubElement(link, "mediatype").text = "audio"
                    etree.SubElement(link, "trackindex").text = str(audio_track_idx)
                    etree.SubElement(link, "clipindex").text = str(clip_idx)

                # v3.0.7: Labels sur clipitem (couleur visible dans Premiere)
                if clip.label_color:
                    labels = etree.SubElement(clipitem, "labels")
                    etree.SubElement(labels, "label2").text = clip.label_color.capitalize()

            # Enabled/locked
            etree.SubElement(track_elem, "enabled").text = "TRUE"
            etree.SubElement(track_elem, "locked").text = "FALSE"

        # === AUDIO ===
        audio = etree.SubElement(media, "audio")

        # Format audio
        fmt = etree.SubElement(audio, "format")
        sample = etree.SubElement(fmt, "samplecharacteristics")
        etree.SubElement(sample, "depth").text = str(audio_depth)
        etree.SubElement(sample, "samplerate").text = str(audio_samplerate)

        # Outputs (groupes de sortie)
        outputs = etree.SubElement(audio, "outputs")
        group1 = etree.SubElement(outputs, "group")
        etree.SubElement(group1, "index").text = "1"
        etree.SubElement(group1, "numchannels").text = "1"
        etree.SubElement(group1, "downmix").text = "0"
        ch1 = etree.SubElement(group1, "channel")
        etree.SubElement(ch1, "index").text = "1"
        group2 = etree.SubElement(outputs, "group")
        etree.SubElement(group2, "index").text = "2"
        etree.SubElement(group2, "numchannels").text = "1"
        etree.SubElement(group2, "downmix").text = "0"
        ch2 = etree.SubElement(group2, "channel")
        etree.SubElement(ch2, "index").text = "2"

        etree.SubElement(audio, "in").text = "-1"
        etree.SubElement(audio, "out").text = "-1"

        # Pistes audio (2 par piste vidéo: A1, A2 pour V1, A3, A4 pour V2, etc.)
        # Format Premiere: pistes stéréo "explodées" avec attributs spécifiques
        audio_clip_index_counter = {}
        for vtrack in video_tracks:
            # Nombre de canaux pour cette piste (2 pour stéréo, 1 pour mono)
            num_audio_channels = 2  # Par défaut stéréo pour vidéo
            if vtrack.clips:
                # Utiliser le nombre de canaux du premier clip
                num_audio_channels = min(vtrack.clips[0].audio_channels, 2)

            for audio_ch in range(1, num_audio_channels + 1):
                audio_track_idx = (vtrack.track_index - 1) * 2 + audio_ch
                track_elem = etree.SubElement(audio, "track")

                # Attributs Premiere Pro pour pistes stéréo
                track_elem.set("premiereTrackType", "Stereo")
                track_elem.set("PannerName", "Balance")
                track_elem.set("PannerCurrentValue", "0.5")
                track_elem.set("currentExplodedTrackIndex", str(audio_ch - 1))
                track_elem.set("totalExplodedTrackCount", str(num_audio_channels))

                # Nom de piste audio Premiere (même nom pour les deux canaux stéréo)
                if vtrack.name:
                    track_elem.set("MZ.TrackName", vtrack.name)

                for clip in vtrack.clips:
                    clip_idx = audio_clip_index_counter.get((vtrack.track_index, audio_ch), 0) + 1
                    audio_clip_index_counter[(vtrack.track_index, audio_ch)] = clip_idx

                    clipitem_id = f"{self._sanitize_id(clip.name)}_A{audio_track_idx}_{clip_idx}"
                    video_clipitem_id = f"{self._sanitize_id(clip.name)}_V{vtrack.track_index}_{clip_idx}"

                    clipitem = etree.SubElement(track_elem, "clipitem", id=clipitem_id)
                    # Attribut Premiere pour type de canal (stereo ou mono)
                    channel_type = "stereo" if clip.audio_channels >= 2 else "mono"
                    clipitem.set("premiereChannelType", channel_type)

                    etree.SubElement(clipitem, "name").text = clip.name

                    # v3.0.18: FIX BUG EXTENSION - Même fix que pour vidéo
                    # Utiliser timebase SÉQUENCE et convertir les frames
                    if clip.ntsc:
                        source_fps = clip.timebase * 1000 / 1001
                    else:
                        source_fps = float(clip.timebase)
                    if ntsc:
                        seq_fps = timebase * 1000 / 1001
                    else:
                        seq_fps = float(timebase)

                    duration_seq = int(clip.duration_frames * seq_fps / source_fps)
                    in_point_seq = int(clip.in_point * seq_fps / source_fps)
                    out_point_source = clip.out_point or clip.duration_frames
                    out_point_seq = int(out_point_source * seq_fps / source_fps)

                    etree.SubElement(clipitem, "duration").text = str(duration_seq)
                    self._add_rate(clipitem, timebase, ntsc)  # Timebase SÉQUENCE
                    etree.SubElement(clipitem, "enabled").text = "TRUE"  # Ajouté v3.0.18
                    etree.SubElement(clipitem, "in").text = str(in_point_seq)
                    etree.SubElement(clipitem, "out").text = str(out_point_seq)
                    etree.SubElement(clipitem, "start").text = str(clip.start_frame)
                    etree.SubElement(clipitem, "end").text = str(clip.end_frame)

                    # Référence au fichier
                    etree.SubElement(clipitem, "file", id=clip.file_id)

                    # Sourcetrack - pointe vers le canal source dans le fichier
                    # v0.5.4: Si clean_channel défini (LTC), les 2 pistes pointent vers ce canal
                    source_channel = clip.clean_channel if clip.clean_channel is not None else audio_ch
                    sourcetrack = etree.SubElement(clipitem, "sourcetrack")
                    etree.SubElement(sourcetrack, "mediatype").text = "audio"
                    etree.SubElement(sourcetrack, "trackindex").text = str(source_channel)

                    # Links
                    # v3.0.6: Link vers la vidéo SEULEMENT si ce n'est pas un clip audio-only
                    # (sinon conflit: masterclip audio-only ne peut pas être placé sur piste vidéo)
                    if not clip.is_audio_only:
                        link = etree.SubElement(clipitem, "link")
                        etree.SubElement(link, "linkclipref").text = video_clipitem_id
                        etree.SubElement(link, "mediatype").text = "video"
                        etree.SubElement(link, "trackindex").text = str(vtrack.track_index)
                        etree.SubElement(link, "clipindex").text = str(clip_idx)

                    # Link vers les audio
                    for ch in range(1, clip.audio_channels + 1):
                        a_track_idx = (vtrack.track_index - 1) * 2 + ch
                        a_clipitem_id = f"{self._sanitize_id(clip.name)}_A{a_track_idx}_{clip_idx}"
                        link = etree.SubElement(clipitem, "link")
                        etree.SubElement(link, "linkclipref").text = a_clipitem_id
                        etree.SubElement(link, "mediatype").text = "audio"
                        etree.SubElement(link, "trackindex").text = str(a_track_idx)
                        etree.SubElement(link, "clipindex").text = str(clip_idx)

                    # v3.0.7: Labels sur clipitem audio (même couleur que vidéo)
                    if clip.label_color:
                        labels = etree.SubElement(clipitem, "labels")
                        etree.SubElement(labels, "label2").text = clip.label_color.capitalize()

                # Éléments de fin de track (après tous les clipitems)
                etree.SubElement(track_elem, "enabled").text = "TRUE"
                etree.SubElement(track_elem, "locked").text = "FALSE"
                # v0.5.4: outputchannelindex détermine la sortie (1=gauche, 2=droite)
                etree.SubElement(track_elem, "outputchannelindex").text = str(audio_ch)

        return seq_id

    def create_sequence_from_clips_by_camera(
        self,
        parent,
        sequence_name: str,
        clips_by_camera: Dict[str, List[Dict]],
        timebase: int = 25,
        ntsc: bool = False,
        width: int = 1920,
        height: int = 1080,
        markers: Optional[List['MarkerInfo']] = None,
        compact_timeline: bool = True,
    ) -> str:
        """
        Crée une séquence avec une piste par caméra+cadreur.

        Les clips sont placés selon leur timecode si disponible,
        sinon bout à bout.

        Args:
            parent: Élément parent
            sequence_name: Nom de la séquence
            clips_by_camera: Dict {camera_operator: [clip_info, ...]}
                clip_info = {
                    "clip_id": str,
                    "file_id": str,
                    "name": str,
                    "duration_frames": int,
                    "timebase": int,
                    "ntsc": bool,
                    "timecode": str (ou None),
                    "audio_channels": int,
                }
            timebase: Base temps de la séquence
            ntsc: Mode NTSC
            width: Largeur
            height: Hauteur
            markers: Liste de MarkerInfo pour markers de séquence
            compact_timeline: Si True, le timecode de séquence = premier élément (v3.2.2)

        Returns:
            ID de la séquence
        """
        video_tracks = []
        track_index = 0

        for camera_operator, clips in clips_by_camera.items():
            track_index += 1
            sequence_clips = []
            current_position = 0  # Position courante si pas de timecode (en frames séquence)

            for clip_data in clips:
                timecode = clip_data.get("timecode")
                clip_timebase = clip_data.get("timebase", timebase)
                clip_ntsc = clip_data.get("ntsc", ntsc)
                duration_source = clip_data.get("duration_frames", 0)  # Durée en frames du CLIP

                # v3.0.3: Calculer la durée sur la timeline (timebase séquence)
                # Ex: clip 50fps de 1000 frames (20s) → sur timeline 25fps = 500 frames
                if clip_timebase != timebase and clip_timebase > 0:
                    duration_on_timeline = int(duration_source * timebase / clip_timebase)
                else:
                    duration_on_timeline = duration_source

                # Calculer la position de départ SUR LA TIMELINE (en frames séquence)
                if timecode and timecode != "00:00:00:00":
                    # v3.0.3: Convertir timecode en temps absolu, puis en frames séquence
                    # Le timecode est interprété avec le timebase du CLIP
                    seconds = self._timecode_to_seconds(timecode, clip_timebase, clip_ntsc)
                    # Position sur timeline en frames de la SÉQUENCE
                    if ntsc:
                        seq_fps = timebase * 1000 / 1001
                    else:
                        seq_fps = float(timebase)
                    start_frame = int(seconds * seq_fps)
                else:
                    # Placer bout à bout (déjà en timebase séquence)
                    start_frame = current_position

                end_frame = start_frame + duration_on_timeline
                current_position = end_frame  # Pour le prochain clip sans TC

                seq_clip = SequenceClip(
                    clip_id=clip_data.get("clip_id", ""),
                    file_id=clip_data.get("file_id", ""),
                    name=clip_data.get("name", ""),
                    duration_frames=duration_source,  # Durée source pour <duration>
                    timebase=clip_timebase,
                    ntsc=clip_ntsc,
                    start_frame=start_frame,   # Position timeline (timebase séquence)
                    end_frame=end_frame,       # Position timeline (timebase séquence)
                    in_point=0,
                    out_point=duration_source,  # Point sortie source pour <out>
                    audio_channels=clip_data.get("audio_channels", 2),
                    clean_channel=clip_data.get("clean_channel"),  # v0.5.4: LTC audio handling
                    is_audio_only=clip_data.get("is_audio_only", False),  # v3.0.6: audio seul
                    label_color=clip_data.get("label_color"),  # v3.0.7: couleur selon timecode
                )
                sequence_clips.append(seq_clip)

            # Trier par position
            sequence_clips.sort(key=lambda c: c.start_frame)

            track = SequenceTrack(
                name=camera_operator,
                track_index=track_index,
                clips=sequence_clips,
                is_audio=False,
            )
            video_tracks.append(track)

        # v3.2.2: Timeline compacte - décaler pour que le premier élément soit à frame 0
        sequence_start_timecode = "00:00:00:00"
        adjusted_markers = markers  # Par défaut, pas de modification

        if compact_timeline:
            # FPS de la séquence pour convertir les frames en secondes
            if ntsc:
                seq_fps = timebase * 1000 / 1001
            else:
                seq_fps = float(timebase)

            # Trouver la position minimum parmi tous les éléments (en frames séquence)
            min_frame = float('inf')

            # 1. Vérifier tous les clips dans les tracks (positions déjà calculées)
            for track in video_tracks:
                for clip in track.clips:
                    if clip.start_frame < min_frame:
                        min_frame = clip.start_frame

            # 2. Vérifier tous les markers de séquence
            if markers:
                for marker in markers:
                    if marker.in_frame < min_frame:
                        min_frame = marker.in_frame

            # Si un minimum valide est trouvé, décaler tous les éléments
            if min_frame != float('inf') and min_frame > 0:
                offset_frames = int(min_frame)

                # Décaler tous les clips dans les tracks
                for track in video_tracks:
                    for clip in track.clips:
                        clip.start_frame -= offset_frames
                        clip.end_frame -= offset_frames

                # Créer des copies des markers avec positions décalées
                if markers:
                    adjusted_markers = []
                    for marker in markers:
                        adjusted_marker = MarkerInfo(
                            name=marker.name,
                            comment=marker.comment,
                            in_frame=marker.in_frame - offset_frames,
                            out_frame=marker.out_frame - offset_frames,
                            color=marker.color,
                        )
                        adjusted_markers.append(adjusted_marker)

                # Convertir l'offset en timecode pour l'affichage de la séquence
                min_seconds = offset_frames / seq_fps
                sequence_start_timecode = self._seconds_to_timecode(min_seconds, timebase, ntsc)

        return self.add_sequence(
            parent=parent,
            name=sequence_name,
            video_tracks=video_tracks,
            timebase=timebase,
            ntsc=ntsc,
            width=width,
            height=height,
            markers=adjusted_markers,
            sequence_start_timecode=sequence_start_timecode,
        )

    def write(self, output_path: str):
        """
        Écrit le fichier XML FCP7.

        Args:
            output_path: Chemin de sortie (.xml)
        """
        tree = etree.ElementTree(self.root)
        with open(output_path, "wb") as f:
            f.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
            tree.write(f, pretty_print=True, encoding="UTF-8", xml_declaration=False)

    def to_string(self) -> str:
        """Retourne le XML sous forme de string."""
        xml_declaration = '<?xml version="1.0" encoding="UTF-8"?>'
        body = etree.tostring(self.root, pretty_print=True, encoding="unicode")
        return f"{xml_declaration}\n{body}"

    def get_clips_summary(self) -> List[Dict]:
        """Retourne un résumé des clips ajoutés."""
        return self._clips.copy()


def generate_project_from_folder(
    folder_path: str,
    project_name: str,
    output_xml: str,
    bin_structure: str = "flat",  # flat, by_date, by_camera
    include_extensions: List[str] = None,
) -> Dict:
    """
    Génère un projet XML à partir d'un dossier de rushes.

    Args:
        folder_path: Dossier contenant les médias
        project_name: Nom du projet
        output_xml: Chemin du fichier XML de sortie
        bin_structure: Structure des bins (flat, by_date, by_camera)
        include_extensions: Extensions à inclure (default: vidéo courantes)

    Returns:
        Rapport de génération
    """
    if include_extensions is None:
        include_extensions = [".mov", ".mp4", ".mxf", ".r3d", ".braw", ".avi"]

    gen = FCP7XMLGenerator(project_name)

    folder = Path(folder_path)
    report = {
        "project_name": project_name,
        "source_folder": str(folder),
        "output_xml": output_xml,
        "clips_added": 0,
        "clips_failed": 0,
        "errors": [],
    }

    # Trouver tous les fichiers médias
    media_files = []
    for ext in include_extensions:
        media_files.extend(folder.rglob(f"*{ext}"))
        media_files.extend(folder.rglob(f"*{ext.upper()}"))

    # Créer le bin principal
    rushes_bin = gen.add_bin(gen.root_children, "RUSHES")

    for media_path in sorted(media_files):
        try:
            clip_id = gen.add_clip_from_file(rushes_bin, str(media_path))
            if clip_id:
                report["clips_added"] += 1
            else:
                report["clips_failed"] += 1
                report["errors"].append(f"FFprobe failed: {media_path.name}")
        except Exception as e:
            report["clips_failed"] += 1
            report["errors"].append(f"{media_path.name}: {str(e)}")

    # Écrire le fichier
    gen.write(output_xml)

    return report
