"""
O-GMIT Brique 4 - Générateur XML FCP7
======================================
Génère des fichiers XML compatibles Adobe Premiere Pro.

Format: xmeml version 5 (FCP7 XML)
Référence: SPECS_XML_FCP7_PREMIERE.md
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
    timebase: int = 24
    ntsc: bool = False
    timecode: str = "00:00:00:00"
    metadata: Optional[Dict] = None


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
        fps_str = video_stream.get("r_frame_rate", "24/1")
        num, denom = map(int, fps_str.split("/"))
        fps = num / denom if denom else 24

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

        # Audio channels
        audio_channels = int(audio_stream.get("channels", 2)) if audio_stream else 0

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
        )

    except Exception as e:
        print(f"FFprobe error for {file_path}: {e}")
        return None


class FCP7XMLGenerator:
    """
    Générateur de fichiers XML FCP7 (xmeml) pour Adobe Premiere Pro.

    Usage:
        gen = FCP7XMLGenerator("Mon_Projet")
        rushes = gen.add_bin(gen.children, "RUSHES")
        gen.add_clip(rushes, clip_info)
        gen.write("output.xml")
    """

    def __init__(self, project_name: str):
        """
        Initialise le générateur.

        Args:
            project_name: Nom du projet Premiere
        """
        # Racine xmeml version 5
        self.root = etree.Element("xmeml", version="5")

        # Project
        self.project = etree.SubElement(self.root, "project")
        etree.SubElement(self.project, "name").text = project_name

        # Children (conteneur principal)
        self.children = etree.SubElement(self.project, "children")

        # Registres internes
        self._files: Dict[str, str] = {}  # path -> file_id
        self._file_counter = 0
        self._clip_counter = 0
        self._clips: List[Dict] = []

    def add_bin(self, parent, name: str):
        """
        Ajoute un bin (chutier/dossier).

        Args:
            parent: Élément parent (ou self.children pour racine)
            name: Nom du bin

        Returns:
            Élément children du bin (pour ajouter des sous-éléments)
        """
        bin_elem = etree.SubElement(parent, "bin")
        etree.SubElement(bin_elem, "name").text = name
        children = etree.SubElement(bin_elem, "children")
        return children

    def add_clip(
        self,
        parent,
        name: str,
        path: str,
        duration_frames: int,
        timebase: int = 24,
        ntsc: bool = False,
        timecode: str = "00:00:00:00",
        metadata: Optional[Dict] = None,
        label_color: Optional[str] = None,
    ) -> str:
        """
        Ajoute un clip maître.

        Args:
            parent: Élément parent (bin children)
            name: Nom du clip
            path: Chemin complet du fichier média
            duration_frames: Durée en frames
            timebase: Base temps (24, 25, 30, 60)
            ntsc: True pour 23.976, 29.97, 59.94
            timecode: Timecode de début (ex: "01:00:00:00")
            metadata: Dict avec scene, shot, note, good, etc.
            label_color: Couleur du label (Violet, Iris, etc.)

        Returns:
            ID du clip créé
        """
        self._clip_counter += 1
        clip_id = f"master-clip-{self._clip_counter}"

        # Élément clip
        clip = etree.SubElement(parent, "clip", id=clip_id)
        etree.SubElement(clip, "uuid").text = str(uuid.uuid4())
        etree.SubElement(clip, "name").text = name
        etree.SubElement(clip, "duration").text = str(duration_frames)

        # Rate
        rate = etree.SubElement(clip, "rate")
        etree.SubElement(rate, "timebase").text = str(timebase)
        etree.SubElement(rate, "ntsc").text = "TRUE" if ntsc else "FALSE"

        # File (référence ou création)
        file_id = self._get_or_create_file_id(path)
        file_elem = etree.SubElement(clip, "file", id=file_id)
        etree.SubElement(file_elem, "name").text = name
        etree.SubElement(file_elem, "pathurl").text = self._path_to_uri(path)

        file_rate = etree.SubElement(file_elem, "rate")
        etree.SubElement(file_rate, "timebase").text = str(timebase)
        etree.SubElement(file_rate, "ntsc").text = "TRUE" if ntsc else "FALSE"

        etree.SubElement(file_elem, "duration").text = str(duration_frames)

        # Timecode
        tc = etree.SubElement(file_elem, "timecode")
        etree.SubElement(tc, "string").text = timecode
        tc_frame = self._timecode_to_frames(timecode, timebase, ntsc)
        etree.SubElement(tc, "frame").text = str(tc_frame)
        tc_rate = etree.SubElement(tc, "rate")
        etree.SubElement(tc_rate, "timebase").text = str(timebase)
        etree.SubElement(tc_rate, "ntsc").text = "TRUE" if ntsc else "FALSE"

        # Métadonnées (logginginfo)
        if metadata:
            self._add_logging_info(clip, metadata)

        # Label couleur
        if label_color:
            labels = etree.SubElement(clip, "labels")
            etree.SubElement(labels, "label2").text = label_color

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

    def add_clip_from_file(
        self,
        parent,
        file_path: str,
        metadata: Optional[Dict] = None,
        label_color: Optional[str] = None,
    ) -> Optional[str]:
        """
        Ajoute un clip en extrayant automatiquement les métadonnées via FFprobe.

        Args:
            parent: Élément parent
            file_path: Chemin du fichier média
            metadata: Métadonnées additionnelles
            label_color: Couleur du label

        Returns:
            ID du clip ou None si erreur
        """
        media_info = get_media_info(file_path)
        if not media_info:
            return None

        name = Path(file_path).name

        return self.add_clip(
            parent=parent,
            name=name,
            path=file_path,
            duration_frames=media_info.duration_frames,
            timebase=media_info.timebase,
            ntsc=media_info.ntsc,
            timecode=media_info.timecode or "00:00:00:00",
            metadata=metadata,
            label_color=label_color,
        )

    def _get_or_create_file_id(self, path: str) -> str:
        """Retourne l'ID du fichier, le crée si nécessaire."""
        if path not in self._files:
            self._file_counter += 1
            self._files[path] = f"file-{self._file_counter}"
        return self._files[path]

    def add_markers(
        self,
        clip_element,
        markers: List[Dict],
        timebase: int = 25,
        ntsc: bool = False
    ):
        """
        Ajoute des marqueurs à un élément clip.

        Args:
            clip_element: Élément clip XML (ou sequence)
            markers: Liste de dicts avec keys: name, comment, in_frame, out_frame
            timebase: Base temps
            ntsc: Mode NTSC

        Chaque marker dict doit contenir:
            - name: str - Nom du marqueur (affiché dans Premiere)
            - comment: str - Commentaire détaillé
            - in_frame: int - Frame de début
            - out_frame: int (optionnel) - Frame de fin
        """
        for marker_data in markers:
            marker = etree.SubElement(clip_element, "marker")

            name = marker_data.get("name", "")
            comment = marker_data.get("comment", "")
            in_frame = marker_data.get("in_frame", 0)
            out_frame = marker_data.get("out_frame", in_frame)

            etree.SubElement(marker, "name").text = name
            etree.SubElement(marker, "comment").text = comment
            etree.SubElement(marker, "in").text = str(in_frame)
            etree.SubElement(marker, "out").text = str(out_frame)

    def _add_logging_info(self, clip, metadata: Dict):
        """Ajoute les métadonnées logginginfo au clip."""
        logging = etree.SubElement(clip, "logginginfo")

        # Mapping des clés vers balises XML FCP7
        key_mapping = {
            "scene": "scene",
            "shot": "shottake",
            "take": "shottake",
            "description": "description",
            "note": "lognote",
            "comment": "lognote",
            "good": "good",
        }

        for key, value in metadata.items():
            xml_tag = key_mapping.get(key.lower(), key)

            if xml_tag == "good":
                value = "TRUE" if value else "FALSE"

            etree.SubElement(logging, xml_tag).text = str(value)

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

    def write(self, output_path: str):
        """
        Écrit le fichier XML FCP7.

        Args:
            output_path: Chemin de sortie (.xml)
        """
        # Doctype
        doctype = '<!DOCTYPE xmeml>'

        tree = etree.ElementTree(self.root)
        with open(output_path, "wb") as f:
            f.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
            f.write(doctype.encode() + b'\n')
            tree.write(f, pretty_print=True, encoding="UTF-8", xml_declaration=False)

    def to_string(self) -> str:
        """Retourne le XML sous forme de string."""
        doctype = '<!DOCTYPE xmeml>'
        xml_declaration = '<?xml version="1.0" encoding="UTF-8"?>'
        body = etree.tostring(self.root, pretty_print=True, encoding="unicode")
        return f"{xml_declaration}\n{doctype}\n{body}"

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
    rushes_bin = gen.add_bin(gen.children, "RUSHES")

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
