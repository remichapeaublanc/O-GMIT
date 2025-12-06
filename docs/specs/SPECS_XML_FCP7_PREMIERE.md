# Spécifications XML FCP7 pour Adobe Premiere Pro

**Date** : 6 décembre 2025
**Version** : 1.0
**Objectif** : Génération programmatique de projets Premiere Pro via XML FCP7 (xmeml)

---

## Résumé Exécutif

Ce document synthétise les contraintes techniques pour générer des fichiers XML FCP7 (xmeml) compatibles avec Adobe Premiere Pro.

**Points critiques identifiés :**
1. **Format xmeml version 5** (PAS fcpxml qui est incompatible)
2. **Chemins réseau** : URI `file://` avec encodage URL strict
3. **Temps en frames** (pas en secondes) avec respect strict de `(Out - In) == (End - Start)`
4. **Métadonnées** : Mapping rigide vers colonnes Premiere via `<logginginfo>`
5. **Labels couleur** : Noms anglais par défaut (localisation problématique)
6. **Audio stéréo** : 2 pistes mono liées via `<link>`
7. **Librairie Python** : `lxml` recommandée (pas string concatenation)

---

## 1. Format xmeml vs fcpxml

> **CRITIQUE** : Premiere Pro n'accepte que le format **xmeml (FCP7 XML)**, PAS le format fcpxml (FCPX).

| Format | Application | Accepté par Premiere |
|--------|-------------|---------------------|
| **xmeml** (version 4/5) | Final Cut Pro 7 | ✅ Oui |
| fcpxml | Final Cut Pro X | ❌ Non |

Le fcpxml utilise une "Magnetic Timeline" incompatible avec l'architecture de pistes de Premiere.

---

## 2. Structure Minimale Valide

### En-tête obligatoire

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="5">
    <project>
        <name>Nom_Projet</name>
        <children>
            <!-- bins, clips, sequences -->
        </children>
    </project>
</xmeml>
```

### Hiérarchie des éléments

```
<xmeml>
└── <project>
    └── <children>
        ├── <bin>           # Dossier/Chutier
        │   ├── <name>
        │   └── <children>  # Récursif
        │       ├── <bin>
        │       └── <clip>
        ├── <clip>          # Clip maître
        └── <sequence>      # Timeline
```

---

## 3. Gestion des Bins (Chutiers)

### Structure récursive

```xml
<bin>
    <name>01_VIDEO</name>
    <children>
        <bin>
            <name>JOUR_01</name>
            <children>
                <bin>
                    <name>CAM_A</name>
                    <children>
                        <clip id="master-clip-001">
                            <!-- ... -->
                        </clip>
                    </children>
                </bin>
            </children>
        </bin>
    </children>
</bin>
```

### Gestion des IDs uniques

> **IMPORTANT** : Chaque `<clip>` doit avoir un `id` unique. Si le même média apparaît dans plusieurs bins, utiliser `<masterclipid>` pour référencer l'original.

```xml
<!-- Définition originale dans un bin -->
<clip id="master-clip-001">
    <name>A001_C001.mov</name>
    <!-- ... définition complète ... -->
</clip>

<!-- Référence ailleurs (dans une séquence) -->
<clipitem id="item-001">
    <masterclipid>master-clip-001</masterclipid>
    <!-- ... -->
</clipitem>
```

---

## 4. CONTRAINTE CRITIQUE : Chemins Réseau (pathurl)

### Format URI RFC 2396

Le `<pathurl>` doit être une URI valide avec encodage URL des caractères spéciaux.

| Caractère | Encodage |
|-----------|----------|
| Espace | `%20` |
| é | `%C3%A9` |
| & | `%26` |

### Syntaxe par système d'exploitation

#### macOS (volumes montés)

```
Chemin POSIX : /Volumes/Production/Projet/Rushes/clip.mov
URI XML      : file://localhost/Volumes/Production/Projet/Rushes/clip.mov
```

#### Windows (lettre de lecteur)

```
Chemin Windows : Z:\Projet\Rushes\clip.mov
URI XML        : file://localhost/Z:/Projet/Rushes/clip.mov
```

#### Windows (chemin UNC - RECOMMANDÉ pour NAS)

```
Chemin UNC : \\NasServer\Share\Projet\clip.mov
URI XML    : file:////NasServer/Share/Projet/clip.mov
```

> **ATTENTION** : 4 slashes pour UNC (`file:////Server/Share/...`)

### Fonction Python de conversion

```python
from urllib.parse import quote
import os

def path_to_uri(path: str, target_os: str = "macos") -> str:
    """Convertit un chemin en URI XML FCP7."""

    # Normaliser les séparateurs
    path = path.replace("\\", "/")

    # Encodage URL (préserve les /)
    encoded = quote(path, safe="/:")

    if target_os == "windows_unc" and path.startswith("//"):
        # Chemin UNC : file:////Server/Share/...
        return f"file://{encoded}"
    elif target_os == "windows_drive" and len(path) > 1 and path[1] == ":":
        # Lettre de lecteur : file://localhost/Z:/...
        return f"file://localhost/{encoded}"
    else:
        # macOS/Linux : file://localhost/Volumes/...
        return f"file://localhost{encoded}"
```

---

## 5. Structure d'un Clip

### Clip maître complet

```xml
<clip id="master-clip-001">
    <uuid>550e8400-e29b-41d4-a716-446655440000</uuid>
    <name>A001_C001_010101.mov</name>
    <duration>1440</duration>
    <rate>
        <timebase>24</timebase>
        <ntsc>FALSE</ntsc>
    </rate>
    <media>
        <video>
            <track>
                <clipitem id="clipitem-v-001">
                    <name>A001_C001_010101.mov</name>
                    <file id="file-001"/>
                </clipitem>
            </track>
        </video>
        <audio>
            <track>
                <clipitem id="clipitem-a-001">
                    <file id="file-001"/>
                </clipitem>
            </track>
        </audio>
    </media>
    <file id="file-001">
        <name>A001_C001_010101.mov</name>
        <pathurl>file://localhost/Volumes/NAS/Rushes/A001_C001_010101.mov</pathurl>
        <rate>
            <timebase>24</timebase>
            <ntsc>FALSE</ntsc>
        </rate>
        <duration>1440</duration>
        <timecode>
            <string>01:00:00:00</string>
            <frame>86400</frame>
            <rate>
                <timebase>24</timebase>
                <ntsc>FALSE</ntsc>
            </rate>
        </timecode>
    </file>
    <logginginfo>
        <scene>24B</scene>
        <shottake>3</shottake>
        <lognote>Meilleure prise</lognote>
        <good>TRUE</good>
    </logginginfo>
</clip>
```

---

## 6. Gestion du Temps (Timebase)

### Tout est en FRAMES (pas en secondes)

| Élément | Unité | Description |
|---------|-------|-------------|
| `<duration>` | frames | Durée totale |
| `<in>` | frames | Point d'entrée source |
| `<out>` | frames | Point de sortie source |
| `<start>` | frames | Position sur timeline |
| `<end>` | frames | Fin sur timeline |

### Configuration du framerate

```xml
<rate>
    <timebase>24</timebase>
    <ntsc>FALSE</ntsc>
</rate>
```

| Timebase | NTSC | FPS réel |
|----------|------|----------|
| 24 | FALSE | 24.000 |
| 24 | TRUE | **23.976** |
| 25 | FALSE | 25.000 |
| 30 | FALSE | 30.000 |
| 30 | TRUE | **29.97** |
| 60 | TRUE | **59.94** |

> **CRITIQUE** : Une erreur timebase/ntsc cause une dérive audio/vidéo progressive.

### Règle de validation

**Pour tout `<clipitem>` :**

```
(out - in) == (end - start)
```

Si cette égalité n'est pas respectée, Premiere modifiera la vitesse du clip ou le tronquera.

**Exemple** :

```xml
<clipitem>
    <in>250</in>      <!-- Frame 250 du source -->
    <out>300</out>    <!-- Frame 300 du source (50 frames) -->
    <start>1500</start>  <!-- Position timeline frame 1500 -->
    <end>1550</end>      <!-- Fin timeline frame 1550 (50 frames) -->
    <!-- 300-250 = 50, 1550-1500 = 50 ✅ -->
</clipitem>
```

---

## 7. Métadonnées (logginginfo)

### Mapping XML → Colonnes Premiere Pro

| Balise XML | Colonne Premiere | Description |
|------------|------------------|-------------|
| `<name>` (clip) | Nom | Nom du clip |
| `<description>` | Description | Texte libre |
| `<scene>` | Scène | Numéro de scène |
| `<shottake>` | Plan/Prise | Numéro de prise |
| `<lognote>` | Commentaire | Notes |
| `<good>` | Bon | TRUE/FALSE |
| `<mastercomment1>` | Commentaire 1 | Additionnel |

### Exemple complet

```xml
<logginginfo>
    <description>Plan large extérieur jour</description>
    <scene>24B</scene>
    <shottake>3</shottake>
    <lognote>Meilleure prise pour l'action. Micro perche OK.</lognote>
    <good>TRUE</good>
</logginginfo>
<comments>
    <mastercomment1>VFX: Retoucher câble visible</mastercomment1>
</comments>
```

---

## 8. Labels de Couleur

### Problème de localisation

Premiere utilise des **noms** d'étiquettes, pas des codes couleur. Ces noms dépendent de la langue de l'application et des préférences utilisateur.

### Noms par défaut (anglais)

```xml
<labels>
    <label2>Violet</label2>
</labels>
```

| Nom anglais | Couleur |
|-------------|---------|
| Violet | Violet |
| Iris | Bleu clair |
| Caribbean | Turquoise |
| Lavender | Lavande |
| Cerulean | Bleu |
| Forest | Vert |
| Rose | Rose |
| Mango | Orange |

> **LIMITATION** : Impossible de forcer une couleur RGB arbitraire. Si le nom ne correspond pas aux préférences utilisateur, la couleur par défaut (Iris) sera appliquée.

### Recommandation

Utiliser les noms anglais par défaut pour maximiser la compatibilité. Documenter ce comportement pour les utilisateurs.

---

## 9. Séquences (Timeline)

### Structure d'une séquence

```xml
<sequence id="sequence-001">
    <uuid>...</uuid>
    <name>Montage_v01</name>
    <duration>7200</duration>
    <rate>
        <timebase>24</timebase>
        <ntsc>FALSE</ntsc>
    </rate>
    <media>
        <video>
            <format>
                <samplecharacteristics>
                    <width>1920</width>
                    <height>1080</height>
                </samplecharacteristics>
            </format>
            <track>
                <clipitem id="edit-001">
                    <name>A001_C001</name>
                    <start>0</start>
                    <end>1440</end>
                    <in>0</in>
                    <out>1440</out>
                    <file id="file-001"/>
                    <masterclipid>master-clip-001</masterclipid>
                </clipitem>
                <clipitem id="edit-002">
                    <name>A001_C002</name>
                    <start>1440</start>
                    <end>2880</end>
                    <in>0</in>
                    <out>1440</out>
                    <file id="file-002"/>
                </clipitem>
            </track>
        </video>
        <audio>
            <!-- Pistes audio -->
        </audio>
    </media>
</sequence>
```

### Gestion des trous (gaps)

Les vides sont implicites. Si clip A finit à frame 100 et clip B commence à frame 200, l'espace 100-200 sera noir automatiquement. Pas besoin d'élément "gap" explicite.

---

## 10. Audio Stéréo

### Problème

Premiere importe par défaut les pistes audio en **Mono** (Dual Mono).

### Solution : Deux pistes liées

```xml
<audio>
    <!-- Canal gauche -->
    <track>
        <clipitem id="audio-L-001">
            <name>Audio L</name>
            <start>0</start>
            <end>1440</end>
            <in>0</in>
            <out>1440</out>
            <file id="file-001"/>
            <sourcetrack>
                <mediatype>audio</mediatype>
                <trackindex>1</trackindex>
            </sourcetrack>
        </clipitem>
    </track>
    <!-- Canal droit -->
    <track>
        <clipitem id="audio-R-001">
            <name>Audio R</name>
            <start>0</start>
            <end>1440</end>
            <in>0</in>
            <out>1440</out>
            <file id="file-001"/>
            <sourcetrack>
                <mediatype>audio</mediatype>
                <trackindex>2</trackindex>
            </sourcetrack>
        </clipitem>
    </track>
</audio>

<!-- Lier vidéo + audio gauche + audio droit -->
<link>
    <linkclipref>edit-video-001</linkclipref>
    <linkclipref>audio-L-001</linkclipref>
    <linkclipref>audio-R-001</linkclipref>
</link>
```

---

## 11. Limitations Connues

| Fonctionnalité | Statut | Solution |
|----------------|--------|----------|
| **Séquences d'images** (EXR, DPX) | ❌ Non supporté | Wrapper QuickTime avant XML |
| **Multicam** | ⚠️ Partiel | Générer séquence synchronisée, créer multicam dans Premiere |
| **Effets complexes** | ⚠️ Partiel | Limiter à Cut, Dissolve, Position, Scale |
| **Speed ramps** | ❌ Non supporté | Appliquer dans Premiere |
| **Couleurs RGB arbitraires** | ❌ Non supporté | Utiliser noms de labels par défaut |

---

## 12. Implémentation Python avec lxml

### Structure recommandée

```python
from lxml import etree
from urllib.parse import quote
import uuid

class FCP7XMLGenerator:
    """Générateur de fichiers XML FCP7 pour Premiere Pro."""

    def __init__(self, project_name: str):
        self.root = etree.Element("xmeml", version="5")
        self.project = etree.SubElement(self.root, "project")
        etree.SubElement(self.project, "name").text = project_name
        self.children = etree.SubElement(self.project, "children")

        # Registre des fichiers (éviter doublons)
        self._files = {}  # path -> file_id
        self._file_counter = 0
        self._clip_counter = 0

    def add_bin(self, parent, name: str):
        """Ajoute un bin (chutier)."""
        bin_elem = etree.SubElement(parent, "bin")
        etree.SubElement(bin_elem, "name").text = name
        children = etree.SubElement(bin_elem, "children")
        return children

    def _get_or_create_file(self, path: str, duration: int,
                            timebase: int, ntsc: bool) -> str:
        """Retourne l'ID d'un fichier, le crée si nécessaire."""
        if path in self._files:
            return self._files[path]

        self._file_counter += 1
        file_id = f"file-{self._file_counter}"
        self._files[path] = file_id
        return file_id

    def add_clip(self, parent, name: str, path: str,
                 duration: int, timebase: int = 24, ntsc: bool = False,
                 timecode: str = "00:00:00:00", metadata: dict = None):
        """Ajoute un clip maître."""
        self._clip_counter += 1
        clip_id = f"master-clip-{self._clip_counter}"

        clip = etree.SubElement(parent, "clip", id=clip_id)
        etree.SubElement(clip, "uuid").text = str(uuid.uuid4())
        etree.SubElement(clip, "name").text = name
        etree.SubElement(clip, "duration").text = str(duration)

        # Rate
        rate = etree.SubElement(clip, "rate")
        etree.SubElement(rate, "timebase").text = str(timebase)
        etree.SubElement(rate, "ntsc").text = "TRUE" if ntsc else "FALSE"

        # File reference
        file_id = self._get_or_create_file(path, duration, timebase, ntsc)
        file_elem = etree.SubElement(clip, "file", id=file_id)
        etree.SubElement(file_elem, "name").text = name
        etree.SubElement(file_elem, "pathurl").text = self._path_to_uri(path)

        file_rate = etree.SubElement(file_elem, "rate")
        etree.SubElement(file_rate, "timebase").text = str(timebase)
        etree.SubElement(file_rate, "ntsc").text = "TRUE" if ntsc else "FALSE"

        etree.SubElement(file_elem, "duration").text = str(duration)

        # Timecode
        tc = etree.SubElement(file_elem, "timecode")
        etree.SubElement(tc, "string").text = timecode
        tc_rate = etree.SubElement(tc, "rate")
        etree.SubElement(tc_rate, "timebase").text = str(timebase)
        etree.SubElement(tc_rate, "ntsc").text = "TRUE" if ntsc else "FALSE"

        # Métadonnées
        if metadata:
            self._add_metadata(clip, metadata)

        return clip_id

    def _add_metadata(self, clip, metadata: dict):
        """Ajoute les métadonnées logginginfo."""
        logging = etree.SubElement(clip, "logginginfo")

        mapping = {
            "scene": "scene",
            "shot": "shottake",
            "take": "shottake",
            "description": "description",
            "note": "lognote",
            "comment": "lognote",
            "good": "good"
        }

        for key, value in metadata.items():
            xml_tag = mapping.get(key.lower(), key)
            if xml_tag == "good":
                value = "TRUE" if value else "FALSE"
            etree.SubElement(logging, xml_tag).text = str(value)

    def _path_to_uri(self, path: str) -> str:
        """Convertit un chemin en URI file://."""
        path = path.replace("\\", "/")
        encoded = quote(path, safe="/:")

        if path.startswith("//"):
            # UNC Windows
            return f"file://{encoded}"
        else:
            # macOS/Linux
            return f"file://localhost{encoded}"

    def write(self, output_path: str):
        """Écrit le fichier XML."""
        tree = etree.ElementTree(self.root)
        tree.write(
            output_path,
            pretty_print=True,
            xml_declaration=True,
            encoding="UTF-8"
        )


# Exemple d'utilisation
if __name__ == "__main__":
    gen = FCP7XMLGenerator("Mon_Projet")

    # Créer structure de bins
    rushes = gen.add_bin(gen.children, "RUSHES")
    jour1 = gen.add_bin(rushes, "JOUR_01")
    cam_a = gen.add_bin(jour1, "CAM_A")

    # Ajouter clips
    gen.add_clip(
        cam_a,
        name="A001_C001.mov",
        path="/Volumes/NAS/Rushes/A001_C001.mov",
        duration=1440,  # 60 secondes à 24fps
        timebase=24,
        ntsc=False,
        timecode="01:00:00:00",
        metadata={
            "scene": "24B",
            "shot": "3",
            "note": "Meilleure prise",
            "good": True
        }
    )

    gen.write("projet_output.xml")
```

---

## 13. Checklist de Validation

### Structure XML
- [ ] Racine `<xmeml version="5">`
- [ ] `<project>` avec `<name>` et `<children>`
- [ ] IDs uniques pour tous les clips et fichiers

### Chemins (pathurl)
- [ ] Format URI `file://` valide
- [ ] Caractères spéciaux encodés (%20, etc.)
- [ ] 4 slashes pour UNC Windows (`file:////Server/...`)

### Temps
- [ ] Timebase correct (24/25/30)
- [ ] NTSC TRUE pour 23.976, 29.97, 59.94
- [ ] `(out - in) == (end - start)` pour tous les clipitems

### Audio
- [ ] Canaux séparés sur pistes distinctes
- [ ] `<link>` pour grouper vidéo + audio

### Métadonnées
- [ ] `<logginginfo>` avec balises correctes
- [ ] Labels en anglais (Violet, Iris, etc.)

---

## 14. Débogage

### Erreurs courantes

| Symptôme | Cause probable | Solution |
|----------|----------------|----------|
| "Generic Error" à l'import | XML mal formé | Valider avec linter XML |
| Média "Offline" | pathurl incorrect | Vérifier encodage URI |
| Dérive audio/vidéo | Timebase incorrect | Vérifier NTSC TRUE/FALSE |
| Clips tronqués | Mismatch in/out vs start/end | Vérifier règle (out-in)==(end-start) |
| Couleur non appliquée | Nom de label inconnu | Utiliser noms anglais par défaut |

### Technique de Round-Tripping

1. Créer manuellement la structure désirée dans Premiere
2. Exporter en XML FCP7
3. Analyser le XML généré par Premiere
4. Reproduire la syntaxe exacte dans le générateur

---

## Références

- [Apple FCP7 XML Documentation](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/)
- [Adobe Premiere Pro - Importing XML](https://helpx.adobe.com/premiere-pro/using/importing-xml-project-files-final.html)
- [lxml Tutorial](https://lxml.de/tutorial.html)

---

*Document créé le 6 décembre 2025*
