# Spécifications FFprobe - Extraction Métadonnées par Fabricant

**Date** : 6 décembre 2025
**Version** : 1.0
**Objectif** : Stratégie d'extraction des métadonnées vidéo pour Sony, DJI, GoPro, Canon

---

## Résumé Exécutif

Ce document synthétise les contraintes techniques pour extraire automatiquement les métadonnées des rushes vidéo provenant des principales marques de caméras professionnelles.

**Points critiques identifiés :**
1. **FFprobe seul est INSUFFISANT** pour les métadonnées créatives (profils Log, GPS dynamique)
2. **Architecture hybride requise** : FFprobe + parsers spécifiques par fabricant
3. **Sidecars XML prioritaires** : Sony/Canon stockent le gamma dans des fichiers externes
4. **GPS dynamique** : DJI (piste sous-titres), GoPro (flux binaire GPMF)
5. **Mapping en cascade** : Vérifier plusieurs sources, de la plus fiable à la moins fiable

---

## 1. Commande FFprobe de Référence

### Commande "Master" pour extraction JSON

```bash
ffprobe \
  -v quiet \
  -print_format json \
  -show_format \
  -show_streams \
  -show_chapters \
  -show_private_data \
  -i "FICHIER_VIDEO"
```

| Option | Rôle |
|--------|------|
| `-v quiet` | **OBLIGATOIRE** - Évite pollution stdout par bannière FFmpeg |
| `-print_format json` | Sortie JSON structurée (pas flat/ini) |
| `-show_format` | Métadonnées conteneur (durée, date, tags globaux) |
| `-show_streams` | Infos techniques par flux (résolution, codec, couleur) |
| `-show_chapters` | Marqueurs temporels internes |
| `-show_private_data` | Expose flux propriétaires (gpmd, djmd) |

### Extraction timecode uniquement

```bash
ffprobe -v error -select_streams v:0 \
  -show_entries stream_tags=timecode \
  -of default=noprint_wrappers=1:nokey=1 \
  "FICHIER_VIDEO"
```

Renvoie : `14:23:01:12` (ou vide si absent)

---

## 2. CONTRAINTE CRITIQUE : FFprobe Insuffisant

> **FFprobe ne peut PAS extraire de manière fiable** : les profils Log (S-Log3, C-Log, D-Log), le GPS dynamique (trajectoire drone), les métadonnées gyroscope/accéléromètre.

### Architecture hybride obligatoire

```
┌─────────────────────────────────────────────────────────────────────┐
│                  PIPELINE D'EXTRACTION MÉTADONNÉES                   │
│                                                                      │
│   Fichier vidéo                                                      │
│       │                                                              │
│       ▼                                                              │
│   FFprobe JSON ──────────────────────────────────────┐              │
│       │                                              │              │
│       ▼                                              │              │
│   Détection Fabricant (heuristiques)                 │              │
│       │                                              │              │
│       ├── Sony ──▶ Parser XML Sidecar                │              │
│       │                                              │              │
│       ├── DJI ───▶ Parser Piste Sous-titres (SRT)    ├──▶ DB       │
│       │                                              │   Normalisée │
│       ├── GoPro ─▶ Parser GPMF Binaire               │              │
│       │                                              │              │
│       └── Canon ─▶ Parser XMP Interne + exiftool     │              │
│                                                      │              │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 3. Extraction par Fabricant

### 3.1 Sony (XAVC, MXF, MP4)

#### Le problème S-Log3

> Sur les fichiers MP4 (XAVC-S), FFprobe rapporte souvent `color_transfer=unspecified` ou `bt709` même pour du S-Log3, car le profil Log est une métadonnée **sémantique**, pas structurelle.

#### Solution : Parser XML Sidecar

Sony génère un fichier XML compagnon pour chaque clip :
- `C0001.MP4` → `C0001M01.XML` (dans CLIP ou SUB)

**Structure XML critique** :

```xml
<NonRealTimeMeta xmlns="urn:schemas-professionalDisc:nonRealTimeMeta:ver.2.20">
    <CreationDate value="2025-10-21T10:30:22-06:00"/>
    <Device manufacturer="Sony" modelName="ILCE-6700" serialNo="3849201"/>
    <AcquisitionRecord>
        <Group name="CameraUnitMetadataSet">
            <Item name="CaptureGammaEquation" value="s-log3"/>
            <Item name="CaptureColorPrimaries" value="s-gamut3.cine"/>
        </Group>
    </AcquisitionRecord>
    <LtcChangeTable tcFps="30" halfStep="false">
        <LtcChange frameCount="0" value="67212901" status="increment"/>
    </LtcChangeTable>
</NonRealTimeMeta>
```

| Champ XML | Valeurs possibles | Usage |
|-----------|-------------------|-------|
| `CaptureGammaEquation` | `s-log3`, `s-log2`, `hlg`, `rec709` | **Profil colorimétrique** |
| `CaptureColorPrimaries` | `s-gamut3.cine`, `s-gamut3`, `bt709` | Gamut (pour LUTs) |
| `LtcChangeTable.value` | Nombre de frames | Timecode de départ |
| `CreationDate` | ISO 8601 avec timezone | Date de tournage fiable |

#### Recherche du XML

```python
def find_sony_xml(video_path: str) -> Optional[str]:
    """Cherche le fichier XML sidecar Sony."""
    candidates = [
        video_path.replace(".MP4", "M01.XML"),
        video_path.replace(".MXF", "M01.XML"),
        os.path.splitext(video_path)[0] + ".XML",
        # Chercher dans le dossier CLIP/SUB
        os.path.join(os.path.dirname(video_path), "CLIP",
                     os.path.basename(video_path).replace(".MP4", "M01.XML")),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None
```

---

### 3.2 DJI (Drones et Gimbals)

#### Détection D-Log

DJI ne tague pas toujours le D-Log dans les champs standards. Vérifier :
1. `format.tags.comment` ou `description`
2. `stream.color_transfer` pour HLG (`arib-std-b67`)

#### GPS Dynamique : Piste Sous-titres

La majorité des drones DJI stockent les données de vol dans une **piste de sous-titres** :

**Identification via FFprobe** :

```json
{
    "codec_type": "subtitle",
    "codec_name": "mov_text",
    "tags": {
        "handler_name": "DJI.Meta"
    }
}
```

**Extraction en 2 étapes** :

```bash
# 1. Extraire la piste vers SRT
ffmpeg -i input.mp4 -map 0:s:0 -f srt -y telemetry.srt

# 2. Parser le SRT (Python)
```

**Format SRT DJI** :

```
00:00:01,000 --> 00:00:02,000
F/2.8, SS 60, ISO 100, EV 0, D 12.4m, H -1.2m, H.S 0.0m/s, V.S 0.0m/s, GPS (48.8584, 2.2945)
```

**Regex d'extraction GPS** :

```python
import re

GPS_PATTERN = re.compile(r'GPS\s*\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)')

def extract_dji_gps(srt_content: str) -> list:
    """Extrait toutes les coordonnées GPS du fichier SRT DJI."""
    return [(float(lat), float(lon)) for lat, lon in GPS_PATTERN.findall(srt_content)]
```

#### Drones FPV (Avata) : Atomes djmd

Les drones FPV récents utilisent un format **Protobuf binaire** dans l'atome `djmd`. FFprobe ne peut pas le décoder.

**Solution** : Utiliser `exiftool` version 12.60+ :

```bash
exiftool -GPS* -json input.mp4
```

---

### 3.3 GoPro (Action Cams)

#### Format GPMF (General Purpose Metadata Format)

GoPro utilise un flux binaire **GPMF** dans une piste data, structuré en KLV (Key-Length-Value).

**Identification via FFprobe** :

```json
{
    "codec_type": "data",
    "codec_tag_string": "gpmd",
    "handler_name": "GoPro MET"
}
```

**FFprobe NE PEUT PAS décoder le GPMF sémantiquement.**

#### Pipeline d'extraction GPMF

```bash
# 1. Identifier l'index de la piste gpmd (via FFprobe)
# Supposons index = 3

# 2. Extraire le flux binaire
ffmpeg -y -i input.MP4 -codec copy -map 0:3 -f rawvideo telemetry.bin

# 3. Parser avec librairie Python
# Utiliser : gopro2gpx, gpmf-parser, gopro-telemetry
```

**Données GPMF disponibles** :

| Clé | Description | Fréquence |
|-----|-------------|-----------|
| `GPS5` | Lat, Lon, Alt, Vitesse 2D/3D | ~18 Hz |
| `ACCL` | Accéléromètre | ~200 Hz |
| `GYRO` | Gyroscope | ~200 Hz |
| `ISO` | Sensibilité | Par frame |
| `SHUT` | Temps d'exposition | Par frame |

#### Gestion des chapitres (File Spanning)

GoPro segmente les enregistrements longs en fichiers de 4 Go :
- `GH010001.MP4`, `GH020001.MP4`, `GH030001.MP4`...

**Algorithme de regroupement** :

```python
import re

def group_gopro_chapters(files: list) -> dict:
    """Groupe les fichiers GoPro par session d'enregistrement."""
    pattern = re.compile(r'G[HX](\d{2})(\d{4})\.MP4', re.IGNORECASE)
    sessions = {}

    for f in files:
        match = pattern.search(f)
        if match:
            chapter, session_id = match.groups()
            if session_id not in sessions:
                sessions[session_id] = []
            sessions[session_id].append((int(chapter), f))

    # Trier par numéro de chapitre
    for sid in sessions:
        sessions[sid].sort(key=lambda x: x[0])
        sessions[sid] = [f for _, f in sessions[sid]]

    return sessions
```

---

### 3.4 Canon (Cinema EOS & Hybrides R)

#### Détection C-Log

- **MXF (Cinema EOS)** : `color_transfer` souvent correct
- **MP4 (EOS R5/R6)** : Profil dans paquet **XMP interne**

#### Extraction XMP avec exiftool

FFprobe ne parse pas le XML du paquet XMP. Utiliser :

```bash
exiftool -CameraProfile -Gamma -json input.mp4
```

**Valeurs typiques** : `Canon Log 3`, `Canon Log 2`, `BT.709`

#### Structure dossiers XF-AVC (Cinema EOS)

```
CONTENTS/
├── CLIP/
│   ├── A001C001_XXXXXX.MXF   # Vidéo
│   └── A001C001_XXXXXX.CIF   # Clip Information File
├── INDEX.MIF
└── ...
```

Les fichiers `.CIF` contiennent des métadonnées supplémentaires si le MXF est insuffisant.

---

## 4. Tableau Récapitulatif : Où Trouver la Donnée

| Métadonnée | Sony | DJI | GoPro | Canon |
|------------|------|-----|-------|-------|
| **Résolution** | FFprobe stream | FFprobe stream | FFprobe stream | FFprobe stream |
| **Codec** | FFprobe codec_name | FFprobe codec_name | FFprobe codec_name | FFprobe codec_name |
| **Profil Gamma** | **XML Sidecar** | format.tags ou color_transfer | format.tags (Protune) | **XMP/exiftool** |
| **GPS statique** | XML Sidecar | format.tags | format.tags | XMP interne |
| **GPS dynamique** | N/A | **Piste sous-titres** | **Flux GPMF binaire** | N/A |
| **Timecode Start** | XML ou piste tmcd | Souvent absent | Piste tmcd | Piste tmcd (fiable) |
| **Date tournage** | XML CreationDate | creation_time | creation_time | creation_time |

---

## 5. Mapping en Cascade

Pour chaque métadonnée critique, vérifier séquentiellement plusieurs sources :

### Date de tournage

1. **Niveau 1 (Haute fiabilité)** : XML Sidecar (Sony `CreationDate`)
2. **Niveau 2 (Standard)** : `format.tags.creation_time` (attention UTC)
3. **Niveau 3 (Inférence)** : Nom de fichier (`20251206_...`)
4. **Niveau 4 (Fallback)** : Date modification fichier (souvent fausse après copie)

### Profil colorimétrique

1. **Niveau 1** : XML Sidecar (`CaptureGammaEquation` Sony)
2. **Niveau 2** : XMP interne (`CameraProfile` Canon via exiftool)
3. **Niveau 3** : `stream.color_transfer` (fiable pour HLG `arib-std-b67`)
4. **Niveau 4** : Tags conteneur (`format.tags.comment` pour D-Log)
5. **Niveau 5 (Défaut)** : Rec709

---

## 6. Fiabilité des Données

### Cas problématiques

| Problème | Cause | Détection | Solution |
|----------|-------|-----------|----------|
| Date = 1970-01-01 ou 2000-01-01 | Batterie interne vide | `creation_time < 2015` | Marquer "Révision manuelle" |
| Timecode redémarre à 00:00:00 | Mode non-TC de la caméra | Valeur = 00:00:00:00 | Utiliser heure fichier |
| Rotation 90°/270° | Vidéo verticale (smartphone) | Tag `rotate` | Inverser W/H dans DB |
| GPS absent | Module désactivé | Champ vide | Ignorer ou fallback |

### Vérification Rotation

```python
def get_display_resolution(ffprobe_stream: dict) -> tuple:
    """Retourne la résolution d'affichage (après rotation)."""
    width = ffprobe_stream.get('width', 0)
    height = ffprobe_stream.get('height', 0)

    rotation = ffprobe_stream.get('tags', {}).get('rotate', '0')
    if int(rotation) in [90, 270]:
        return (height, width)
    return (width, height)
```

---

## 7. Script Python de Référence

```python
import subprocess
import json
import os
import xml.etree.ElementTree as ET
import re
from typing import Optional, Dict, Any

class VideoIndexer:
    """Extracteur de métadonnées multi-fabricant."""

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.filename = os.path.basename(filepath)
        self.dirpath = os.path.dirname(filepath)
        self.metadata = {
            "path": filepath,
            "make": "Unknown",
            "gamma_profile": "Rec709",  # Défaut
            "start_tc": "00:00:00:00",
            "gps": None,
            "resolution": None,
            "fps": None,
            "codec": None,
            "duration": None,
            "creation_date": None
        }

    def run_ffprobe(self) -> Optional[Dict]:
        """Exécute FFprobe en mode JSON."""
        cmd = [
            "ffprobe", "-v", "quiet", "-print_format", "json",
            "-show_format", "-show_streams", "-show_chapters",
            self.filepath
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return json.loads(result.stdout)
        except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
            print(f"Erreur FFprobe: {e}")
            return None

    def detect_manufacturer(self, data: Dict) -> str:
        """Détecte le fabricant via heuristiques."""
        fmt_tags = data.get('format', {}).get('tags', {})
        streams = data.get('streams', [])

        # Sony
        manufacturer = fmt_tags.get('manufacturer', '').lower()
        if 'sony' in manufacturer:
            return "Sony"

        # DJI
        if 'dji' in manufacturer or any(
            s.get('tags', {}).get('handler_name', '') == 'DJI.Meta'
            for s in streams
        ):
            return "DJI"

        # GoPro
        if any(s.get('codec_tag_string') == 'gpmd' for s in streams):
            return "GoPro"
        if 'gopro' in fmt_tags.get('major_brand', '').lower():
            return "GoPro"

        # Canon
        if 'canon' in manufacturer:
            return "Canon"

        return "Generic"

    def parse_sony_xml(self) -> bool:
        """Parse le sidecar XML Sony."""
        xml_path = self._find_sony_xml()
        if not xml_path:
            return False

        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()

            for elem in root.iter():
                name = elem.attrib.get('name', '')
                value = elem.attrib.get('value', '')

                if name == 'CaptureGammaEquation':
                    self.metadata['gamma_profile'] = value
                elif 'CreationDate' in elem.tag:
                    self.metadata['creation_date'] = elem.attrib.get('value')

            return True
        except Exception as e:
            print(f"Erreur parsing XML Sony: {e}")
            return False

    def _find_sony_xml(self) -> Optional[str]:
        """Cherche le fichier XML sidecar Sony."""
        base = os.path.splitext(self.filepath)[0]
        candidates = [
            base.replace(".MP4", "M01.XML"),
            base + "M01.XML",
            base + ".XML"
        ]
        for path in candidates:
            if os.path.exists(path):
                return path
        return None

    def extract_base_metadata(self, data: Dict):
        """Extrait les métadonnées de base via FFprobe."""
        fmt = data.get('format', {})
        self.metadata['duration'] = float(fmt.get('duration', 0))
        self.metadata['creation_date'] = fmt.get('tags', {}).get('creation_time')

        # Flux vidéo
        vid_stream = next(
            (s for s in data.get('streams', []) if s.get('codec_type') == 'video'),
            None
        )
        if vid_stream:
            width = vid_stream.get('width', 0)
            height = vid_stream.get('height', 0)

            # Gestion rotation
            rotation = int(vid_stream.get('tags', {}).get('rotate', 0))
            if rotation in [90, 270]:
                width, height = height, width

            self.metadata['resolution'] = f"{width}x{height}"
            self.metadata['codec'] = vid_stream.get('codec_name')

            # FPS
            fps_str = vid_stream.get('r_frame_rate', '0/1')
            if '/' in fps_str:
                num, den = map(int, fps_str.split('/'))
                self.metadata['fps'] = round(num / den, 2) if den else 0

            # Gamma via color_transfer
            color_transfer = vid_stream.get('color_transfer', '')
            if color_transfer == 'arib-std-b67':
                self.metadata['gamma_profile'] = 'HLG'
            elif color_transfer == 'smpte2084':
                self.metadata['gamma_profile'] = 'PQ (HDR10)'

    def extract_timecode(self, data: Dict) -> str:
        """Extrait le timecode de départ."""
        for stream in data.get('streams', []):
            tc = stream.get('tags', {}).get('timecode')
            if tc:
                return tc
        return "00:00:00:00"

    def process(self) -> Dict:
        """Traitement complet du fichier."""
        data = self.run_ffprobe()
        if not data:
            return self.metadata

        # Détection fabricant
        self.metadata['make'] = self.detect_manufacturer(data)

        # Métadonnées de base
        self.extract_base_metadata(data)
        self.metadata['start_tc'] = self.extract_timecode(data)

        # Logique spécifique par fabricant
        if self.metadata['make'] == "Sony":
            self.parse_sony_xml()

        elif self.metadata['make'] == "DJI":
            # Vérifier D-Log dans les tags
            fmt_tags = data.get('format', {}).get('tags', {})
            if 'D-Log' in str(fmt_tags):
                self.metadata['gamma_profile'] = 'D-Log'

        elif self.metadata['make'] == "GoPro":
            self.metadata['gamma_profile'] = 'Protune'
            # Note: Extraction GPMF requiert librairie externe

        return self.metadata


# Exemple d'utilisation
if __name__ == "__main__":
    indexer = VideoIndexer("/path/to/video.MP4")
    result = indexer.process()
    print(json.dumps(result, indent=2))
```

---

## 8. Dépendances Externes Recommandées

| Outil | Usage | Installation |
|-------|-------|--------------|
| **FFprobe** | Extraction base | `apt install ffmpeg` |
| **exiftool** | XMP Canon, Protobuf DJI | `apt install libimage-exiftool-perl` |
| **gopro2gpx** | Parser GPMF GoPro | `pip install gopro2gpx` |

---

## 9. Checklist d'implémentation

**FFprobe**
- [ ] Commande JSON avec `-v quiet` (OBLIGATOIRE)
- [ ] Options `-show_format -show_streams -show_chapters`
- [ ] Gestion de la rotation (tags `rotate`)

**Sony**
- [ ] Recherche XML sidecar (M01.XML)
- [ ] Parsing `CaptureGammaEquation`
- [ ] Fallback sur FFprobe si XML absent

**DJI**
- [ ] Détection piste sous-titres (`DJI.Meta`)
- [ ] Extraction SRT via FFmpeg
- [ ] Parsing GPS avec regex

**GoPro**
- [ ] Détection flux `gpmd`
- [ ] Extraction binaire + parser externe
- [ ] Regroupement chapitres par session

**Canon**
- [ ] exiftool pour XMP interne
- [ ] Parser fichiers .CIF si présents

**Validation**
- [ ] Dates invalides (<2015) → marquer révision
- [ ] Timecode absent → fallback sur 00:00:00:00
- [ ] Rotation → inverser W/H

---

## Références

- [FFprobe Documentation](https://ffmpeg.org/ffprobe.html)
- [GoPro GPMF Parser](https://gopro.github.io/gpmf-parser/)
- [ExifTool TagNames](https://exiftool.org/TagNames.pdf)
- Sony NonRealTimeMeta XML Schema
- Canon XF-AVC Technical Specification

---

*Document créé le 6 décembre 2025*
