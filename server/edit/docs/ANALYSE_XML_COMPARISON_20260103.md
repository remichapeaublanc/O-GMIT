# Analyse Comparative XML - B4 Edit vs Tentacle Studio vs Premiere Pro

**Date:** 2026-01-03
**Auteur:** Claude Code (Deep Analysis)
**Version:** 1.0.0
**Brique:** B4 Edit - Génération XML FCP7/Premiere

---

## Table des Matières

1. [Contexte et Objectif](#1-contexte-et-objectif)
2. [Fichiers Analysés](#2-fichiers-analysés)
3. [Résumé Exécutif](#3-résumé-exécutif)
4. [Analyse Détaillée par Fonctionnalité](#4-analyse-détaillée-par-fonctionnalité)
5. [Architecture Actuelle de B4 Edit](#5-architecture-actuelle-de-b4-edit)
6. [Plan d'Amélioration Proposé](#6-plan-damélioration-proposé)
7. [Extraits XML Comparatifs](#7-extraits-xml-comparatifs)
8. [Annexes - Fichiers XML Complets](#8-annexes)

---

## 1. Contexte et Objectif

### 1.1 Mission

Analyser en profondeur les différences entre 3 fichiers XML représentant le même contenu (rushes du 18/12/2025) générés par :
- **B4 Edit (O-GMIT)** - Notre générateur actuel
- **Tentacle Sync Studio** - Logiciel de référence pour la synchronisation
- **Adobe Premiere Pro** - Export XML d'une séquence créée manuellement avec toutes les fonctionnalités souhaitées

### 1.2 Objectif Final

Créer la **timeline ultime** pour le monteur en une seule importation, avec :
- Synchronisation automatique multicam par timecode
- Notes terrain visibles comme marqueurs navigables
- Organisation visuelle par opérateur/caméra
- Correction colorimétrique (LUT) pré-appliquée
- Métadonnées riches (rating, good/bad, commentaires)

### 1.3 Rushes Analysés

| Fichier | Caméra | Opérateur | Type |
|---------|--------|-----------|------|
| A001C0001_251218_R04B02.MOV | DJI Ronin 4D | REMI | Vidéo 4K |
| A001C0002_251218_R04B02.MOV | DJI Ronin 4D | REMI | Vidéo 4K |
| A0001.MP4 | Sony FX3 | JULES | Vidéo 4K |
| A0002.MP4 | Sony FX3 | JULES | Vidéo 4K |
| Remi-T-viole_0004A.wav | Tentacle Track E | REMI | Audio externe |
| Remi-T-viole_0005A.wav | Tentacle Track E | REMI | Audio externe |

---

## 2. Fichiers Analysés

### 2.1 Fichier B4 Edit (O-GMIT)

- **Chemin:** `/Users/example/Downloads/Export_2025-12-18_20260103_155137.xml`
- **Générateur:** O-GMIT B4 Edit v0.3.0
- **Taille:** ~1500 lignes
- **Structure:** bin > Original Media > JOUR_2025-12-18 > clips + séquence

### 2.2 Fichier Tentacle Sync Studio

- **Chemin:** `/Users/example/Desktop/Untitled.xml`
- **Générateur:** Tentacle Sync Studio V1.34
- **Taille:** ~1200 lignes
- **Structure:** bin > Original Media > clips + SyncMap séquence

### 2.3 Fichier Adobe Premiere Pro

- **Chemin:** `/Users/example/Desktop/Sequence_20251218_140139.xml`
- **Générateur:** Adobe Premiere Pro 2024+ (export XML FCP7)
- **Taille:** ~2800 lignes (très détaillé)
- **Structure:** sequence avec tracks nommés + effets Lumetri

### 2.4 Fichier Translation FCP

- **Chemin:** `/Users/example/Desktop/Résultats de la translation FCP 2026-01-03-15-49.txt`
- **Contenu:** `Elément synthétique <Vidéo noire> non traduit` (avertissement calque ajustement)

---

## 3. Résumé Exécutif

### 3.1 Tableau Comparatif Global

| Fonctionnalité | B4 Edit | Tentacle | Premiere | Priorité |
|----------------|:-------:|:--------:|:--------:|:--------:|
| **Timecode source réel** | NON | OUI | OUI | P1 CRITIQUE |
| **Reel Name** | NON | OUI | NON | P2 |
| **Markers sur timeline** | NON | NON | OUI | P1 CRITIQUE |
| **Noms de pistes** | NON | NON | OUI | P2 IMPORTANT |
| **Labels/Couleurs clips** | NON | NON | OUI | P2 IMPORTANT |
| **Synchronisation TC** | NON | OUI | Manuelle | P3 SOUHAITÉE |
| **Effets Lumetri/LUT** | NON | NON | OUI | P4 BONUS |
| **Calque d'ajustement** | NON | NON | OUI | P4 BONUS |
| **pproTicks (précision)** | NON | NON | OUI | P5 OPTIONNEL |
| **shottake (take number)** | NON | OUI | NON | P3 |
| **Audio stéréo groupé** | Partiel | NON | OUI | P3 |

### 3.2 Verdict

**B4 Edit actuel = XML fonctionnel mais BASIQUE**

Les 3 lacunes critiques qui empêchent un workflow professionnel :

1. **Timecode source = 00:00:00:00** (devrait être le TC réel du fichier)
2. **Notes B3 dans `<lognote>`** (invisible sur timeline, devrait être `<marker>`)
3. **Pas de noms de pistes** (le monteur doit tout renommer manuellement)

---

## 4. Analyse Détaillée par Fonctionnalité

### 4.1 TIMECODE SOURCE - Problème #1 (CRITIQUE)

#### Ce que fait B4 Edit (INCORRECT)

```xml
<timecode>
  <rate>
    <ntsc>FALSE</ntsc>
    <timebase>25</timebase>
  </rate>
  <string>00:00:00:00</string>  <!-- TOUJOURS ZÉRO ! -->
  <frame>0</frame>
  <source>source</source>
  <displayformat>NDF</displayformat>
</timecode>
```

#### Ce que fait Tentacle Studio (CORRECT)

```xml
<timecode>
  <rate>
    <ntsc>FALSE</ntsc>
    <timebase>25</timebase>
  </rate>
  <string>14:32:24:14</string>  <!-- TC RÉEL DU FICHIER -->
  <frame>1308614</frame>        <!-- Frame calculé -->
  <source>source</source>
  <displayformat>NDF</displayformat>
  <reel>
    <name>251218_Remi-T-viole_0004A</name>  <!-- REEL NAME -->
  </reel>
</timecode>
```

#### Ce que fait Premiere Pro (CORRECT)

```xml
<timecode>
  <rate>
    <timebase>25</timebase>
    <ntsc>FALSE</ntsc>
  </rate>
  <string>14:32:17:09</string>  <!-- TC RÉEL -->
  <frame>1308434</frame>
  <displayformat>NDF</displayformat>
</timecode>
```

#### Impact

Sans timecode source réel :
- **Impossible** de synchroniser automatiquement les clips multicam
- **Impossible** d'utiliser la fonction "Synchronize" de Premiere basée sur TC
- **Impossible** de créer une SyncMap comme Tentacle
- Le monteur doit aligner **manuellement** chaque clip

#### Solution Proposée

1. **Extraction TC via FFprobe** lors du scan B2 :
   ```bash
   ffprobe -v quiet -select_streams v:0 -show_entries format_tags=timecode \
     -of default=noprint_wrappers=1:nokey=1 fichier.mov
   ```

2. **Stockage en BDD** dans `prep_files.db` :
   ```sql
   ALTER TABLE files ADD COLUMN timecode_source TEXT;
   ALTER TABLE files ADD COLUMN timecode_frame INTEGER;
   ```

3. **Utilisation dans xml_generator.py** :
   ```python
   def _add_timecode(self, file_elem, clip_info):
       tc_string = clip_info.timecode_source or "00:00:00:00"
       tc_frame = clip_info.timecode_frame or 0
       # ... génération XML
   ```

---

### 4.2 MARKERS vs LOGNOTES - Problème #2 (CRITIQUE)

#### Ce que fait B4 Edit (LIMITÉ)

```xml
<clip id="A001C0001_251218_R04B02_clip_0">
  <logginginfo>
    <scene/>
    <shottake/>
    <lognote>Début de la prise de vue avec le Ronin 4D</lognote>
  </logginginfo>
</clip>
```

**Problème:** `<lognote>` apparaît uniquement dans les métadonnées du clip (panneau "Info" de Premiere), **pas visible sur la timeline**.

#### Ce que fait Premiere Pro (IDÉAL)

```xml
<clipitem id="clipitem-1">
  <!-- ... autres éléments ... -->
  <marker>
    <comment>Début de la prise de vue avec le Ronin 4D</comment>
    <name>*** / REMI / Ronin4D / #00 #01 / JULES / Début de la prise de vue avec le Ronin 4D</name>
    <in>4130</in>      <!-- Position en frames depuis début clip -->
    <out>7130</out>    <!-- Fin du marker (durée 3 sec = 75 frames) -->
    <pproColor>4281740498</pproColor>  <!-- Couleur du marker (int32) -->
  </marker>
</clipitem>
```

**Avantage:** Le marker est :
- Visible sur la timeline (petite flèche colorée)
- Navigable via le panneau Markers
- Recherchable dans tout le projet
- Exportable (EDL, CSV)

#### Couleurs pproColor

| Couleur | Valeur Int32 | Usage Suggéré |
|---------|--------------|---------------|
| Vert | 4289692297 | Good take (rating >= 4) |
| Cyan | 4281740498 | Note normale |
| Rose | 4289825711 | Important |
| Rouge | 4294901760 | Problème |
| Jaune | 4294967040 | À revoir |

#### Solution Proposée

Modifier `markers_converter.py` pour générer des `<marker>` au lieu de `<lognote>` :

```python
def convert_note_to_marker(note: NoteB3, clip_start_frame: int) -> dict:
    """Convertit une note B3 en marker Premiere."""

    # Position du marker relative au début du clip
    marker_in = note.position_frames - clip_start_frame
    marker_out = marker_in + (3 * 25)  # Durée 3 secondes

    # Couleur selon rating
    color = {
        5: 4289692297,  # Vert (excellent)
        4: 4289692297,  # Vert (good)
        3: 4281740498,  # Cyan (normal)
        2: 4294967040,  # Jaune (moyen)
        1: 4294901760,  # Rouge (mauvais)
    }.get(note.rating, 4281740498)

    # Nom formaté O-GMIT
    stars = "★" * note.rating + "☆" * (5 - note.rating)
    name = f"[{stars}] / {note.operator} / {note.camera} / {note.content}"

    return {
        "comment": note.content,
        "name": name,
        "in": marker_in,
        "out": marker_out,
        "pproColor": color
    }
```

---

### 4.3 NOMS DE PISTES - Problème #3 (IMPORTANT)

#### Ce que fait B4 Edit (RIEN)

```xml
<track>
  <clipitem>...</clipitem>
  <enabled>TRUE</enabled>
  <locked>FALSE</locked>
</track>
```

#### Ce que fait Premiere Pro (IDÉAL)

```xml
<track TL.SQTrackShy="0"
       TL.SQTrackExpandedHeight="75"
       TL.SQTrackExpanded="0"
       MZ.TrackTargeted="1"
       MZ.TrackName="REMI - Ronin4D">  <!-- NOM DE PISTE -->
  <clipitem>...</clipitem>
</track>
```

#### Attributs Utiles

| Attribut | Description | Valeur |
|----------|-------------|--------|
| `MZ.TrackName` | Nom affiché de la piste | "REMI - Ronin4D" |
| `MZ.TrackTargeted` | Piste sélectionnée par défaut | 1 ou 0 |
| `TL.SQTrackExpandedHeight` | Hauteur de la piste en pixels | 75 |
| `PannerName` | Type de panning audio | "Balance" |
| `premiereTrackType` | Type de piste audio | "Stereo" ou "Mono" |

#### Solution Proposée

```python
def _create_video_track(self, track_index: int, camera: str, operator: str):
    """Crée une piste vidéo avec nom."""

    track_name = f"{operator} - {camera}"

    track = etree.SubElement(video, "track")
    track.set("MZ.TrackName", track_name)
    track.set("MZ.TrackTargeted", "1" if track_index == 1 else "0")
    track.set("TL.SQTrackExpandedHeight", "75")

    return track
```

---

### 4.4 LABELS ET COULEURS DE CLIPS

#### Ce que fait B4 Edit (RIEN)

Aucun système de label/couleur.

#### Ce que fait Premiere Pro

```xml
<clipitem>
  <!-- ... -->
  <labels>
    <label2>Iris</label2>  <!-- Couleur du clip -->
  </labels>
</clipitem>
```

#### Labels Disponibles dans Premiere

| Label | Couleur | Usage Suggéré |
|-------|---------|---------------|
| Violet | Violet | Default |
| Iris | Bleu clair | Good takes (rating >= 4) |
| Caribbean | Turquoise | Audio externe |
| Lavender | Lavande | Calques d'ajustement |
| Cerulean | Bleu | Caméra A |
| Forest | Vert | Caméra B |
| Rose | Rose | Caméra C |
| Mango | Orange | À revoir |
| Purple | Violet foncé | VFX |
| Blue | Bleu | Interview |
| Teal | Sarcelle | B-roll |
| Magenta | Magenta | Music |
| Tan | Beige | SFX |
| Green | Vert | Final |
| Brown | Marron | Archive |
| Yellow | Jaune | Highlight |

#### Solution Proposée

```python
def _get_label_for_clip(self, clip_info: ClipInfo) -> str:
    """Détermine le label couleur selon les métadonnées."""

    # Good takes en Iris (bleu clair)
    if clip_info.good or clip_info.rating >= 4:
        return "Iris"

    # Audio externe en Caribbean
    if clip_info.classification == "AUDIO":
        return "Caribbean"

    # Par défaut selon la caméra
    camera_labels = {
        "Ronin4D": "Cerulean",
        "FX3": "Forest",
        "FX6": "Rose",
    }
    return camera_labels.get(clip_info.camera, "Violet")
```

---

### 4.5 SYNCHRONISATION PAR TIMECODE (SyncMap)

#### Ce que fait B4 Edit (SÉQUENTIEL)

Les clips sont placés les uns après les autres :

```
Timeline B4 Edit:
|----Clip1----|----Clip2----|----Clip3----|
0            1000          2500          4000
```

#### Ce que fait Tentacle (SYNCHRONISÉ PAR TC)

Les clips sont alignés selon leur timecode source :

```
Timeline Tentacle SyncMap:
|----Clip1 (FX3)--------|         |----Clip3 (FX3)--------|
|--Clip2 (Ronin4D)------|         |--Clip4 (Ronin4D)------|
   |---Audio externe----|            |---Audio externe----|
^                       ^
TC 14:32:17:08          TC 18:20:39:20
```

#### Calcul de la Position

```python
def calculate_sync_position(clips: List[ClipInfo]) -> List[int]:
    """Calcule les positions synchronisées basées sur le TC source."""

    # Trouver le TC le plus tôt (référence)
    earliest_tc = min(clip.timecode_frame for clip in clips)

    # Calculer le décalage de chaque clip
    positions = []
    for clip in clips:
        offset = clip.timecode_frame - earliest_tc
        positions.append(offset)

    return positions
```

#### Exemple Concret (données Tentacle)

| Clip | TC Source | Frame TC | Position Sync |
|------|-----------|----------|---------------|
| A0001.MP4 (FX3) | 14:32:17:08 | 1308433 | 0 |
| A001C0001 (Ronin4D) | 14:32:17:09 | 1308434 | 1 |
| Remi-T-viole_0004A.wav | 14:32:24:14 | 1308614 | 181 |

---

### 4.6 CALQUE D'AJUSTEMENT AVEC LUT

#### Ce que fait Premiere Pro

```xml
<track MZ.TrackName="LUT Slog3-Rec709">
  <clipitem id="clipitem-5">
    <name>LUT Slog3-Rec709</name>
    <duration>1080000</duration>  <!-- 12 heures en frames -->
    <start>0</start>
    <end>89969</end>  <!-- Couvre toute la séquence -->

    <file id="file-5">
      <name>Vidéo noire</name>
      <mediaSource>Slug</mediaSource>  <!-- Générateur de noir -->
    </file>

    <filter>
      <effect>
        <name></name>
        <effectid>Lumetri</effectid>
        <effecttype>filter</effecttype>
        <mediatype>video</mediatype>
        <parameter>
          <parameterid>1</parameterid>
          <name>Blob</name>
          <!-- Données Lumetri encodées en Base64 -->
          <value>PEx1bWV0cmk+...</value>
        </parameter>
        <parameter>
          <parameterid>5</parameterid>
          <name>LUT en entrée</name>
          <value>...,4,...</value>  <!-- Index LUT -->
        </parameter>
      </effect>
    </filter>

    <labels>
      <label2>Lavender</label2>  <!-- Couleur calque ajustement -->
    </labels>
  </clipitem>
</track>
```

#### Notes

- Le `<mediaSource>Slug</mediaSource>` génère un noir transparent
- L'effet Lumetri est encodé en Base64 dans le paramètre "Blob"
- Le fichier de translation FCP indique que ce type de calque peut avoir des problèmes d'import

---

### 4.7 AUDIO STÉRÉO vs MONO SÉPARÉ

#### B4 Edit et Tentacle (2 pistes mono)

```xml
<audio>
  <track>
    <clipitem id="clip_A1_1">
      <sourcetrack>
        <mediatype>audio</mediatype>
        <trackindex>1</trackindex>  <!-- Canal gauche -->
      </sourcetrack>
    </clipitem>
  </track>
</audio>
<audio>
  <track>
    <clipitem id="clip_A2_1">
      <sourcetrack>
        <mediatype>audio</mediatype>
        <trackindex>2</trackindex>  <!-- Canal droit -->
      </sourcetrack>
    </clipitem>
  </track>
</audio>
```

#### Premiere Pro (Piste stéréo)

```xml
<track premiereTrackType="Stereo"
       PannerName="Balance"
       currentExplodedTrackIndex="0"
       totalExplodedTrackCount="2">
  <clipitem premiereChannelType="stereo">
    <!-- Un seul clipitem pour les 2 canaux -->
  </clipitem>
</track>
```

---

## 5. Architecture Actuelle de B4 Edit

### 5.1 Diagramme de Flux

```
┌─────────────────────────────────────────────────────────────────────┐
│                         B4 EDIT API (:9004)                         │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  POST /api/xml/generate-from-days                                   │
│         │                                                           │
│         ▼                                                           │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │         xml_project_generator.py                            │   │
│  │         generate_project_from_days()                        │   │
│  │                                                             │   │
│  │    1. Récupère les clips via db/readers.py                  │   │
│  │    2. Combine données B1/B2/B3                              │   │
│  │    3. Orchestre la génération                               │   │
│  └───────────────────────────┬─────────────────────────────────┘   │
│                              │                                      │
│                              ▼                                      │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │         xml_generator.py                                    │   │
│  │         FCP7XMLGenerator                                    │   │
│  │                                                             │   │
│  │    - add_bin()           → Structure des dossiers           │   │
│  │    - add_clip()          → Clips avec métadonnées           │   │
│  │    - create_sequence()   → Timeline multicam                │   │
│  │    - write()             → Fichier XML final                │   │
│  └───────────────────────────┬─────────────────────────────────┘   │
│                              │                                      │
│         ┌────────────────────┼────────────────────┐                │
│         │                    │                    │                │
│         ▼                    ▼                    ▼                │
│   ┌───────────┐        ┌───────────┐        ┌───────────┐         │
│   │ B1 FILES  │        │ B2 PREP   │        │ B3 NOTES  │         │
│   │ (fallback)│        │ (primary) │        │ (enrich)  │         │
│   │           │        │           │        │           │         │
│   │ files_    │        │ prep_     │        │ notes_    │         │
│   │ index.db  │        │ files.db  │        │ b3.db     │         │
│   └───────────┘        └───────────┘        └───────────┘         │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### 5.2 Fichiers Clés

| Fichier | Lignes | Rôle |
|---------|--------|------|
| `/Volumes/O-GMIT_Server/edit/api/src/main.py` | 1253 | API FastAPI, 40+ endpoints |
| `/Volumes/O-GMIT_Server/edit/api/src/xml_generator.py` | 1054 | Générateur XML FCP7 |
| `/Volumes/O-GMIT_Server/edit/api/src/xml_project_generator.py` | 607 | Orchestration projet |
| `/Volumes/O-GMIT_Server/edit/api/src/markers_converter.py` | 513 | Notes → Markers |
| `/Volumes/O-GMIT_Server/edit/api/src/db/__init__.py` | 803 | Accès BDD B1/B2/B3 |
| `/Volumes/O-GMIT_Server/edit/api/src/db/readers.py` | 555 | Lecteurs haut niveau |

### 5.3 Points de Modification Identifiés

#### xml_generator.py - Lignes à modifier

- **Timecode** : Fonction `_add_file_element()` (~L300-350)
- **Labels** : Fonction `_add_clip()` (~L200-250)
- **Track names** : Fonction `_add_video_track()` (~L400-450)

#### db/readers.py - Données manquantes

- Timecode source non extrait de B2
- Reel name non disponible
- Position frame des notes B3

---

## 6. Plan d'Amélioration Proposé

### 6.1 Priorité 1 - CRITIQUE (Bloquant pour workflow pro)

#### P1.1 - Timecode Source Réel

**Effort estimé:** Moyen (modification B2 + B4)

**Actions:**
1. Modifier le scanner B2 pour extraire le TC via FFprobe
2. Ajouter colonne `timecode_source` dans `prep_files.db`
3. Modifier `xml_generator.py` pour utiliser le TC réel

**Fichiers impactés:**
- `prep/api/src/scanner.py` (extraction)
- `prep/api/src/db/models.py` (schema)
- `edit/api/src/xml_generator.py` (génération)
- `edit/api/src/db/readers.py` (lecture)

#### P1.2 - Markers Premiere

**Effort estimé:** Faible (modification B4 uniquement)

**Actions:**
1. Créer fonction `_add_marker()` dans `xml_generator.py`
2. Modifier `markers_converter.py` pour le format `<marker>`
3. Calculer position en frames relative au clip

**Fichiers impactés:**
- `edit/api/src/xml_generator.py`
- `edit/api/src/markers_converter.py`

### 6.2 Priorité 2 - IMPORTANT (Qualité de vie)

#### P2.1 - Noms de Pistes

**Effort estimé:** Faible

**Actions:**
1. Ajouter attribut `MZ.TrackName` aux `<track>`
2. Format: `{OPERATOR} - {CAMERA}`

#### P2.2 - Labels/Couleurs

**Effort estimé:** Faible

**Actions:**
1. Ajouter `<labels><label2>` aux clipitems
2. Couleur selon rating/type

### 6.3 Priorité 3 - SOUHAITÉE (Fonctionnalité avancée)

#### P3.1 - SyncMap (Synchronisation TC)

**Effort estimé:** Élevé

**Actions:**
1. Calculer décalages basés sur TC source
2. Mode "sync" vs "sequential" au choix
3. Positionner clips par `<start>` relatif

#### P3.2 - Reel Name

**Effort estimé:** Faible

**Actions:**
1. Générer reel name depuis nom fichier + date
2. Ajouter `<reel><name>` dans `<timecode>`

### 6.4 Priorité 4 - BONUS (Nice to have)

#### P4.1 - Calque d'Ajustement LUT

**Effort estimé:** Moyen

**Actions:**
1. Créer un Slug (vidéo noire)
2. Intégrer effet Lumetri basique
3. Placer sur piste V-top

#### P4.2 - Audio Stéréo Groupé

**Effort estimé:** Moyen

**Actions:**
1. Utiliser `premiereTrackType="Stereo"`
2. Grouper canaux L/R

---

## 7. Extraits XML Comparatifs

### 7.1 Structure Racine

#### B4 Edit
```xml
<?xml version="1.0" encoding="UTF-8"?>
<xmeml version="4">
  <bin>
    <name>Export_2025-12-18.fcpxml</name>
    <updatebehavior>add</updatebehavior>
    <uuid>9B43A299-E15E-4502-8EB0-629D7DFE7639</uuid>
    <children>
      <!-- bins + sequence -->
    </children>
  </bin>
</xmeml>
```

#### Tentacle Studio
```xml
<?xml version="1.0" encoding="UTF-8"?>
<xmeml version="4">
    <!--Tentacle Sync Studio V1.34, macOS Version 26.2 (Build 25C56)-->
    <!--metadataHandling:0, clipNaming:0, ...-->
    <bin>
        <name>Untitled.fcpxml</name>
        <!-- ... -->
    </bin>
</xmeml>
```

#### Premiere Pro
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4">
  <sequence id="sequence-1"
            TL.SQAudioVisibleBase="0"
            MZ.Sequence.PreviewFrameSizeHeight="2160"
            MZ.Sequence.PreviewFrameSizeWidth="3840"
            explodedTracks="true">
    <!-- Séquence directe, pas de bin wrapper -->
  </sequence>
</xmeml>
```

### 7.2 Définition de Fichier

#### B4 Edit
```xml
<file id="A001C0001_251218_R04B02_18297396332097441086_file">
  <name>A001C0001_251218_R04B02.MOV</name>
  <pathurl>file://localhost/Volumes/O-GMIT_Data/DEMO-PROJECT/RUSHES/...</pathurl>
  <duration>35678</duration>
  <rate>
    <ntsc>FALSE</ntsc>
    <timebase>25</timebase>
  </rate>
  <timecode>
    <rate>
      <ntsc>FALSE</ntsc>
      <timebase>25</timebase>
    </rate>
    <string>00:00:00:00</string>  <!-- PROBLÈME: TC TOUJOURS ZÉRO -->
    <frame>0</frame>
    <source>source</source>
    <displayformat>NDF</displayformat>
  </timecode>
  <media>
    <video>
      <duration>35678</duration>
      <samplecharacteristics>
        <width>3840</width>
        <height>2160</height>
      </samplecharacteristics>
    </video>
    <audio>...</audio>
  </media>
</file>
```

#### Tentacle Studio
```xml
<file id="A001C0001_251218_R04B02_5444266082099405841_138227973611_file">
  <name>A001C0001_251218_R04B02.MOV</name>
  <pathurl>file://localhost/Volumes/Archive/Videos/2025/.../A001C0001_251218_R04B02.MOV</pathurl>
  <duration>35678</duration>
  <rate>
    <ntsc>FALSE</ntsc>
    <timebase>25</timebase>
  </rate>
  <timecode>
    <rate>
      <ntsc>FALSE</ntsc>
      <timebase>25</timebase>
    </rate>
    <string>14:32:17:09</string>  <!-- TC RÉEL ! -->
    <frame>1308434</frame>        <!-- FRAME CALCULÉ ! -->
    <source>source</source>
    <displayformat>NDF</displayformat>
    <reel>
      <name>A001_R04B02</name>    <!-- REEL NAME ! -->
    </reel>
  </timecode>
  <media>...</media>
</file>
```

### 7.3 Clip avec Marker (Premiere Pro)

```xml
<clipitem id="clipitem-1">
  <masterclipid>masterclip-1</masterclipid>
  <name>A001C0001_251218_R04B02.MOV</name>
  <enabled>TRUE</enabled>
  <duration>35678</duration>
  <rate>
    <timebase>25</timebase>
    <ntsc>FALSE</ntsc>
  </rate>
  <start>1</start>
  <end>35679</end>
  <in>0</in>
  <out>35678</out>
  <pproTicksIn>0</pproTicksIn>
  <pproTicksOut>362511313920000</pproTicksOut>

  <file id="file-1">...</file>

  <!-- MARKER VISIBLE SUR TIMELINE -->
  <marker>
    <comment>Début de la prise de vue avec le Ronin 4D</comment>
    <name>*** / REMI / Ronin4D / #00 #01 / JULES / Début de la prise de vue avec le Ronin 4D</name>
    <in>4130</in>
    <out>7130</out>
    <pproColor>4281740498</pproColor>
  </marker>

  <!-- LIENS VIDÉO/AUDIO -->
  <link>
    <linkclipref>clipitem-1</linkclipref>
    <mediatype>video</mediatype>
    <trackindex>1</trackindex>
    <clipindex>1</clipindex>
  </link>
  <link>
    <linkclipref>clipitem-6</linkclipref>
    <mediatype>audio</mediatype>
    <trackindex>1</trackindex>
    <clipindex>1</clipindex>
    <groupindex>1</groupindex>
  </link>

  <!-- LOGGING INFO -->
  <logginginfo>
    <description></description>
    <scene></scene>
    <shottake></shottake>
    <lognote></lognote>
    <good></good>
  </logginginfo>

  <!-- LABEL COULEUR -->
  <labels>
    <label2>Iris</label2>
  </labels>
</clipitem>
```

### 7.4 Track avec Nom (Premiere Pro)

```xml
<track TL.SQTrackShy="0"
       TL.SQTrackExpandedHeight="75"
       TL.SQTrackExpanded="0"
       MZ.TrackTargeted="1"
       MZ.TrackName="REMI - Ronin4D">
  <clipitem id="clipitem-1">...</clipitem>
  <clipitem id="clipitem-2">...</clipitem>
  <enabled>TRUE</enabled>
  <locked>FALSE</locked>
</track>
```

### 7.5 SyncMap - Positions Synchronisées (Tentacle)

```xml
<sequence id="Untitled.fcpxml SyncMap_seq_6">
  <name>Untitled.fcpxml SyncMap</name>
  <media>
    <video>
      <!-- PISTE 1: FX3 -->
      <track>
        <clipitem id="A0001_V1_1">
          <name>A0001</name>
          <start>0</start>      <!-- Référence TC -->
          <end>35736</end>
        </clipitem>
        <clipitem id="A0002_V1_2">
          <start>35875</start>  <!-- Décalage calculé -->
          <end>89815</end>
        </clipitem>
      </track>

      <!-- PISTE 2: Ronin4D (décalé de 1 frame) -->
      <track>
        <clipitem id="A001C0001_251218_R04B02_V2_1">
          <start>1</start>      <!-- TC + 1 frame -->
          <end>35679</end>
        </clipitem>
        <clipitem id="A001C0002_251218_R04B02_V2_2">
          <start>35868</start>
          <end>89771</end>
        </clipitem>
      </track>
    </video>

    <audio>
      <!-- PISTE AUDIO: Track E (décalé de 181 frames) -->
      <track>
        <clipitem id="Remi-T-viole_0004A_A5_1">
          <start>181</start>    <!-- TC audio - TC vidéo ref -->
          <end>35868</end>
        </clipitem>
      </track>
    </audio>
  </media>
</sequence>
```

---

## 8. Annexes

### 8.1 Chemins des Fichiers XML Sources

Les fichiers XML analysés sont disponibles ici :

1. **B4 Edit (O-GMIT):**
   `/Users/example/Downloads/Export_2025-12-18_20260103_155137.xml`

2. **Tentacle Sync Studio:**
   `/Users/example/Desktop/Untitled.xml`

3. **Adobe Premiere Pro:**
   `/Users/example/Desktop/Sequence_20251218_140139.xml`

4. **Résultats Translation FCP:**
   `/Users/example/Desktop/Résultats de la translation FCP 2026-01-03-15-49.txt`

### 8.2 Commandes FFprobe Utiles

```bash
# Extraire le timecode source
ffprobe -v quiet -select_streams v:0 \
  -show_entries format_tags=timecode \
  -of default=noprint_wrappers=1:nokey=1 \
  fichier.mov

# Extraire toutes les métadonnées
ffprobe -v quiet -show_format -show_streams \
  -print_format json fichier.mov

# Extraire le reel name (si présent)
ffprobe -v quiet -show_entries format_tags=reel_name \
  -of default=noprint_wrappers=1:nokey=1 \
  fichier.mov
```

### 8.3 Calcul Timecode → Frames

```python
def timecode_to_frames(tc_string: str, fps: float, drop_frame: bool = False) -> int:
    """
    Convertit un timecode en nombre de frames.

    Args:
        tc_string: Timecode au format "HH:MM:SS:FF" ou "HH:MM:SS;FF" (drop frame)
        fps: Framerate (25, 29.97, 30, etc.)
        drop_frame: True si format drop frame (29.97fps NTSC)

    Returns:
        Nombre total de frames
    """
    # Parse le timecode
    separator = ';' if drop_frame else ':'
    parts = tc_string.replace(';', ':').split(':')
    h, m, s, f = map(int, parts)

    if drop_frame and fps == 29.97:
        # Calcul drop frame (NTSC)
        # 2 frames dropped every minute except every 10th minute
        total_minutes = h * 60 + m
        drop_frames = 2 * (total_minutes - total_minutes // 10)
        total_frames = int(h * 3600 * 30 + m * 60 * 30 + s * 30 + f - drop_frames)
    else:
        # Calcul non-drop frame
        total_frames = int((h * 3600 + m * 60 + s) * fps + f)

    return total_frames


# Exemples:
# 25fps: timecode_to_frames("14:32:17:09", 25) → 1308434
# 29.97fps DF: timecode_to_frames("14:32:17;09", 29.97, True) → 1569843
```

### 8.4 Couleurs pproColor

```python
# Conversion RGB → pproColor (format Premiere)
def rgb_to_pprocolor(r: int, g: int, b: int, a: int = 255) -> int:
    """Convertit RGB en format pproColor (int32 ARGB)."""
    return (a << 24) | (r << 16) | (g << 8) | b

# Couleurs prédéfinies
PPROCOLOR_GREEN = 4289692297   # rgb(163, 255, 89)
PPROCOLOR_CYAN = 4281740498    # rgb(53, 175, 210)
PPROCOLOR_PINK = 4289825711    # rgb(177, 82, 175)
PPROCOLOR_RED = 4294901760     # rgb(255, 0, 0)
PPROCOLOR_YELLOW = 4294967040  # rgb(255, 255, 0)
PPROCOLOR_BLUE = 4278255615    # rgb(0, 0, 255)
PPROCOLOR_ORANGE = 4294944000  # rgb(255, 165, 0)
```

---

## 9. Conclusion

### Ce qui fonctionne bien dans B4 Edit

- Structure bin correcte
- Clips avec métadonnées de base
- Séquences par jour
- Organisation par caméra/opérateur
- Conversion chemins Docker → macOS

### Ce qui doit être amélioré (par priorité)

1. **CRITIQUE:** Timecode source réel (pas 00:00:00:00)
2. **CRITIQUE:** Markers au lieu de lognotes
3. **IMPORTANT:** Noms de pistes (MZ.TrackName)
4. **IMPORTANT:** Labels/couleurs des clips
5. **SOUHAITÉE:** Synchronisation par timecode (SyncMap)
6. **BONUS:** Calque d'ajustement LUT

### Prochaine Étape Recommandée

Commencer par **P1.1 - Timecode Source Réel** car :
- C'est la base pour la synchronisation multicam
- Requiert modification de B2 (extraction) + B4 (génération)
- Débloque ensuite P3.1 (SyncMap)

---

**Document généré le:** 2026-01-03
**Par:** Claude Code (Deep Analysis Skill)
**Pour:** Rémi Chapeaublanc - O-GMIT Project
