# O-GMIT Brique 2 : Rushes Preparation - Rapport d'Architecture

**Version** : 1.0 - Draft
**Date** : 6 décembre 2025
**Auteur** : Rémi Chapeaublanc & Claude Code

---

## Table des matières

1. [Résumé exécutif](#1-résumé-exécutif)
2. [Analyse des besoins](#2-analyse-des-besoins)
3. [Principes d'architecture](#3-principes-darchitecture)
4. [Architecture globale](#4-architecture-globale)
5. [Module 1 : Rush Detector](#5-module-1--rush-detector)
6. [Module 2 : Metadata Extractor](#6-module-2--metadata-extractor)
7. [Module 3 : Files Organizer](#7-module-3--files-organizer)
8. [Module 4 : Proxy Factory](#8-module-4--proxy-factory)
9. [Base de données Media Index](#9-base-de-données-media-index)
10. [Interface utilisateur](#10-interface-utilisateur)
11. [Intégration avec la Brique 1](#11-intégration-avec-la-brique-1)
12. [Déploiement Docker](#12-déploiement-docker)
13. [Roadmap d'implémentation](#13-roadmap-dimplémentation)
14. [Annexes techniques](#14-annexes-techniques)

---

## ⚠️ DOCUMENTS DE RÉFÉRENCE OBLIGATOIRES

**Avant toute implémentation, consulter** :

| Document | Contenu |
|----------|---------|
| `docs/specs/SPECS_PROXY_PREMIERE_PRO.md` | Contraintes proxies Premiere Pro (audio, nommage, MOV) |
| `docs/specs/SPECS_FFPROBE_METADATA.md` | Extraction métadonnées par fabricant (Sony, DJI, GoPro, Canon) |
| `docs/specs/SPECS_FILTRAGE_RUSHES.md` | Filtrage rushes vs fichiers parasites par fabricant |

**Points critiques** :
- **FFprobe seul est INSUFFISANT** pour les profils Log → Parser XML sidecars (Sony) et XMP (Canon)
- **Audio proxy** : `-map 0:a -c:a copy` (OBLIGATOIRE pour Premiere Pro)
- **Conteneur** : MOV (pas MP4) avec suffixe `_Proxy`
- **Sony XML sidecars** : CONSERVER pour le spanning (clips segmentés)
- **Sony S03, DJI LRF, GoPro LRV** : Proxies à renommer en `_Proxy`
- **GoPro chapitrage** : Regex obligatoire pour regrouper les chapitres

---

## 1. Résumé exécutif

### 1.1 Objectif

La Brique 2 "Rushes Preparation" transforme le chaos des rushes bruts sauvegardés par la Brique 1 en un ensemble organisé, indexé et prêt pour le montage. Elle répond à trois questions fondamentales :

1. **Qu'est-ce qui est un rush ?** → Filtrage intelligent des vrais fichiers vidéo
2. **Que contient ce rush ?** → Extraction exhaustive des métadonnées
3. **Comment le rendre utilisable ?** → Organisation logique + génération de proxies

### 1.2 Périmètre fonctionnel

| Fonction | Description | Priorité |
|----------|-------------|----------|
| **Rush Detection** | Identifier les vrais rushes vs fichiers système/miniatures | Haute |
| **Metadata Extraction** | Extraire caméra, codec, fps, timecode, couleur, etc. | Haute |
| **Duplicate Detection** | Identifier les vrais doublons (hash identique) | Moyenne |
| **Files Organization** | Créer une structure monteur via symlinks configurables | Haute |
| **Proxy Factory** | Génération batch de proxies HEVC 10-bit 720p | **Critique** |
| **Reporting** | Dashboard de suivi et rapports visuels | Moyenne |

### 1.3 Contrainte d'indépendance

**Principe fondamental** : La Brique 2 doit pouvoir fonctionner de manière **totalement autonome**. Si la Brique 1 crashe, la Brique 2 continue son travail sur les fichiers déjà présents. Si la Brique 2 crashe, la Brique 1 continue les sauvegardes.

Communication inter-briques : **événementielle et asynchrone** (pas de dépendance directe).

---

## 2. Analyse des besoins

### 2.1 Le problème du tri des rushes

Sur une carte mémoire professionnelle, les vrais rushes représentent souvent moins de 10% des fichiers :

```
Carte SD 128 Go (exemple Sony A7S III)
├── DCIM/
│   ├── 100MSDCF/
│   │   ├── C0001.MP4         ← RUSH RÉEL (2.5 Go)
│   │   ├── C0001M01.XML      ← Métadonnées Sony
│   │   ├── C0001M01.THM      ← Miniature (inutile)
│   │   ├── C0001S01.MP4      ← PROXY CAMÉRA (50 Mo) ← PIÈGE !
│   │   ├── C0002.MP4         ← RUSH RÉEL
│   │   └── ...
│   └── PRIVATE/
│       └── M4ROOT/           ← Base de données caméra
│           ├── CLIP/
│           │   └── *.BIM     ← Index caméra
│           └── MEDIAPRO.XML
├── MISC/
│   └── .DS_Store             ← Fichier système
└── .Spotlight-V100/          ← Index Spotlight
```

**Le piège majeur** : Les fichiers `*S01.MP4` (suffix "S" pour Sony) sont des **proxies générés par la caméra** pour la prévisualisation sur l'écran LCD. Ils ont la même extension `.MP4` que les rushes mais ne sont que des versions ultra-compressées (720p, H.264 8-bit bas débit). Les importer comme rushes polluerait le projet de montage.

### 2.2 La complexité des métadonnées

Les métadonnées d'un rush peuvent provenir de **5 sources différentes** :

| Source | Fiabilité | Exemples |
|--------|-----------|----------|
| **Conteneur MP4/MOV** | Haute | Durée, création, codec |
| **Flux vidéo (headers)** | Haute | Résolution, fps, profil couleur |
| **Fichiers sidecar** | Variable | .XML Sony, .BIM, .CRM Canon |
| **Structure Brique 1** | Certaine | Cadreur, caméra, date (du path) |
| **Nom du fichier** | Faible | Parfois numéro de clip |

**Problème des conflits** : Que faire si le fichier XML dit "24 fps" mais le conteneur dit "23.976 fps" ?

→ Solution : Système de **confiance graduée** avec priorité aux sources les plus fiables.

### 2.3 L'unicité des fichiers

Un même fichier vidéo peut apparaître plusieurs fois :
- **Backup redondant** : Même carte sauvegardée 2 fois par erreur
- **Reprise de numérotation** : Deux cartes différentes avec `C0001.MP4`
- **Même contenu, paths différents** : Après réorganisation manuelle

L'identification unique doit reposer sur le **contenu** (hash), pas sur le nom.

### 2.4 Les besoins du monteur

Le monteur ne veut pas naviguer dans :
```
/O-GMIT_Data/PROJECT/RUSHES/2025-12-03/REMI/DJI_01_Ronin4D_REMI_2025-12-03/DCIM/100MSDCF/
```

Il veut :
```
/EDIT/PROJECT/
├── DAY_01/
│   ├── REMI_FX3/
│   │   ├── 001_C0001.MP4 → (symlink vers original)
│   │   └── 001_C0001_Proxy.mov
│   └── SANDRO_R4D/
├── DAY_02/
└── PROXIES/
    └── (structure miroir avec tous les proxies)
```

**Flexibilité requise** : Le monteur doit pouvoir choisir sa structure (par jour, par cadreur, par caméra, plate, etc.).

---

## 3. Principes d'architecture

### 3.1 Indépendance et résilience

```
                    ┌─────────────────────────────────────────────────┐
                    │                   MESSAGE QUEUE                  │
                    │               (Redis ou fichier JSON)            │
                    └────────────────────────┬────────────────────────┘
                                             │
         ┌───────────────────────────────────┼───────────────────────────────────┐
         │                                   │                                   │
         ▼                                   ▼                                   ▼
┌─────────────────┐               ┌─────────────────┐               ┌─────────────────┐
│                 │               │                 │               │                 │
│    BRIQUE 1     │               │    BRIQUE 2     │               │    BRIQUE 3     │
│  Rushes Backup  │ ─ ─ événement │   Preparation   │ ─ ─ événement │ Operators Notes │
│                 │    "backup    │                 │   "indexed"   │                 │
│   (autonome)    │   completed"  │   (autonome)    │               │   (autonome)    │
│                 │               │                 │               │                 │
└─────────────────┘               └─────────────────┘               └─────────────────┘
```

**Règle** : Chaque brique :
- A sa propre base de données
- A son propre processus/container
- Peut démarrer/s'arrêter indépendamment
- Communique uniquement via événements asynchrones

### 3.2 Architecture modulaire interne

La Brique 2 est elle-même composée de **4 modules indépendants** :

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              BRIQUE 2 : RUSHES PREPARATION                       │
│                                                                                  │
│   ┌─────────────────┐   ┌─────────────────┐   ┌─────────────────┐              │
│   │  RUSH DETECTOR  │──▶│METADATA EXTRACTOR│──▶│FILES ORGANIZER │              │
│   │                 │   │                 │   │                 │              │
│   │ • Filtrage      │   │ • FFprobe       │   │ • Symlinks      │              │
│   │ • Classification│   │ • ExifTool      │   │ • Templates     │              │
│   │ • Scoring       │   │ • Sidecar XML   │   │ • Validation    │              │
│   └────────┬────────┘   └────────┬────────┘   └────────┬────────┘              │
│            │                     │                     │                        │
│            └─────────────────────┼─────────────────────┘                        │
│                                  ▼                                              │
│                     ┌───────────────────────┐                                   │
│                     │     MEDIA INDEX DB    │                                   │
│                     │       (SQLite)        │                                   │
│                     └───────────┬───────────┘                                   │
│                                 │                                               │
│                                 ▼                                               │
│                     ┌───────────────────────┐                                   │
│                     │    PROXY FACTORY      │                                   │
│                     │                       │                                   │
│                     │ • Docker FFmpeg QSV   │                                   │
│                     │ • GNU Parallel        │                                   │
│                     │ • Queue Redis         │                                   │
│                     └───────────────────────┘                                   │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 3.3 Données immuables

**Les fichiers originaux ne sont JAMAIS modifiés.**

- Rush Detection : lecture seule
- Metadata Extraction : lecture seule
- Files Organizer : création de symlinks (pas de copie)
- Proxy Factory : création de nouveaux fichiers dans un dossier séparé

### 3.4 Idempotence

Chaque opération peut être relancée plusieurs fois avec le même résultat :
- Re-scanner un fichier déjà scanné → mise à jour des métadonnées
- Re-créer un symlink existant → écrasement silencieux
- Re-générer un proxy existant → skip automatique (sauf force)

---

## 4. Architecture globale

### 4.1 Vue d'ensemble

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                                 NAS SYNOLOGY                                         │
│                               192.168.1.200                                          │
│                                                                                      │
│  ┌─────────────────────────────────────────────────────────────────────────────┐    │
│  │                           DOCKER NETWORK                                     │    │
│  │                                                                              │    │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │    │
│  │  │ ogmit-api    │  │ ogmit-prep   │  │ ogmit-proxy  │  │ ogmit-dash   │     │    │
│  │  │   :9000      │  │   :9010      │  │  (worker)    │  │   :8501      │     │    │
│  │  │              │  │              │  │              │  │              │     │    │
│  │  │ Brique 1 API │  │ Brique 2 API │  │Proxy Factory │  │  Dashboard   │     │    │
│  │  │  (FastAPI)   │  │  (FastAPI)   │  │   (FFmpeg)   │  │   (React)    │     │    │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └──────────────┘     │    │
│  │         │                 │                 │                                │    │
│  │         │    ┌────────────┴────────────┐    │                                │    │
│  │         │    │                         │    │                                │    │
│  │         ▼    ▼                         ▼    ▼                                │    │
│  │  ┌──────────────────────────────────────────────────┐                        │    │
│  │  │                    REDIS                          │                        │    │
│  │  │            (Message Queue + Cache)                │                        │    │
│  │  │                                                   │                        │    │
│  │  │  • Events: backup_completed, file_indexed         │                        │    │
│  │  │  • Queue: proxy_jobs                              │                        │    │
│  │  │  • Cache: metadata, thumbnails                    │                        │    │
│  │  └───────────────────────────────────────────────────┘                        │    │
│  │                                                                              │    │
│  └─────────────────────────────────────────────────────────────────────────────┘    │
│                                                                                      │
│  ┌─────────────────────────────────────────────────────────────────────────────┐    │
│  │                              STORAGE                                         │    │
│  │                                                                              │    │
│  │  /volume1/O-GMIT_Data/              /volume1/O-GMIT_Server/data/             │    │
│  │  └── PROJECT_2026/                  ├── tasks.json (Brique 1)                │    │
│  │      ├── RUSHES/                    ├── files_index.db (Brique 1)            │    │
│  │      │   └── (originaux Brique 1)   ├── media_index.db (Brique 2) ← NEW      │    │
│  │      ├── EDIT/           ← NEW      ├── proxy_queue.json (Brique 2) ← NEW    │    │
│  │      │   └── (symlinks monteur)     └── preparation_state.json ← NEW         │    │
│  │      └── PROXIES/        ← NEW                                               │    │
│  │          └── (fichiers proxy)                                                │    │
│  │                                                                              │    │
│  └─────────────────────────────────────────────────────────────────────────────┘    │
│                                                                                      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Flux de données

```
1. ÉVÉNEMENT "backup_completed"
   │  (émis par Brique 1 après VERIFIED_OK)
   │
   ▼
2. RUSH DETECTOR
   │  • Scan du dossier final_path
   │  • Classification de chaque fichier
   │  • Filtrage des non-rushes
   │
   ▼
3. METADATA EXTRACTOR
   │  • FFprobe sur chaque rush
   │  • Lecture fichiers sidecar
   │  • Enrichissement depuis path Brique 1
   │  • Détection doublons (hash)
   │
   ▼
4. MEDIA INDEX DB (SQLite)
   │  • Stockage métadonnées
   │  • Historique complet
   │  • Requêtes rapides
   │
   ▼
5. FILES ORGANIZER
   │  • Application template monteur
   │  • Création symlinks
   │  • Validation structure
   │
   ▼
6. PROXY FACTORY
   │  • Ajout à la queue
   │  • Génération HEVC 10-bit
   │  • Reporting
   │
   ▼
7. ÉVÉNEMENT "preparation_completed"
   (disponible pour Brique 3)
```

---

## 5. Module 1 : Rush Detector

### 5.1 Objectif

Classifier chaque fichier en une des catégories suivantes :

| Type | Action | Exemple |
|------|--------|---------|
| `RUSH_VIDEO` | Indexer + proxy | C0001.MP4 (>100Mo, >5s) |
| `RUSH_AUDIO` | Indexer seulement | Enregistrement WAV externe |
| `RUSH_IMAGE` | Indexer seulement | Photos RAW (.ARW, .DNG) |
| `CAMERA_PROXY` | **Ignorer** | C0001S01.MP4 (proxy Sony) |
| `CAMERA_METADATA` | Lire et ignorer | .XML, .BIM, .CRM |
| `CAMERA_THUMBNAIL` | Ignorer | .THM, .JPG miniature |
| `SYSTEM_FILE` | Ignorer | .DS_Store, Thumbs.db |
| `UNKNOWN` | Signaler pour review | Fichiers non reconnus |

### 5.2 Algorithme de classification

```python
def classify_file(file_path: str, file_size: int) -> FileType:
    """
    Algorithme de classification multi-critères.

    Ordre des filtres (du plus rapide au plus coûteux) :
    1. Extension blacklist (instantané)
    2. Taille minimum (instantané)
    3. Pattern de nom (regex, rapide)
    4. Analyse conteneur (ffprobe, coûteux)
    """

    ext = get_extension(file_path).lower()
    name = get_filename(file_path)

    # ════════════════════════════════════════════════════════
    # ÉTAPE 1 : Filtres instantanés par extension
    # ════════════════════════════════════════════════════════

    # Fichiers système (toujours ignorer)
    SYSTEM_EXTENSIONS = {'.ds_store', 'thumbs.db', '.spotlight-v100', '._*'}
    if ext in SYSTEM_EXTENSIONS or name.startswith('._'):
        return FileType.SYSTEM_FILE

    # Métadonnées caméra (lire puis ignorer)
    METADATA_EXTENSIONS = {'.xml', '.bim', '.crm', '.cue', '.smi', '.idx'}
    if ext in METADATA_EXTENSIONS:
        return FileType.CAMERA_METADATA

    # Miniatures (ignorer)
    THUMBNAIL_EXTENSIONS = {'.thm', '.ctg'}
    if ext in THUMBNAIL_EXTENSIONS:
        return FileType.CAMERA_THUMBNAIL

    # ════════════════════════════════════════════════════════
    # ÉTAPE 2 : Candidats rushes vidéo
    # ════════════════════════════════════════════════════════

    VIDEO_EXTENSIONS = {'.mp4', '.mov', '.mxf', '.avi', '.r3d', '.braw', '.ari'}

    if ext in VIDEO_EXTENSIONS:
        # Filtre par taille (proxy caméra souvent < 100 Mo)
        if file_size < 50 * 1024 * 1024:  # < 50 Mo
            # Possible proxy, analyser plus finement
            return _analyze_potential_proxy(file_path, name, file_size)

        # Filtre par pattern de nom (proxy Sony, Canon, etc.)
        if _is_camera_proxy_pattern(name):
            return FileType.CAMERA_PROXY

        # Vérification finale par FFprobe si doute
        if file_size < 200 * 1024 * 1024:  # < 200 Mo, potentiel clip court
            duration = _get_duration_ffprobe(file_path)
            if duration and duration < 2.0:  # < 2 secondes
                return FileType.CAMERA_PROXY  # Très probablement un test ou proxy

        return FileType.RUSH_VIDEO

    # ════════════════════════════════════════════════════════
    # ÉTAPE 3 : Autres types de rushes
    # ════════════════════════════════════════════════════════

    AUDIO_EXTENSIONS = {'.wav', '.aif', '.aiff', '.mp3', '.aac', '.flac'}
    if ext in AUDIO_EXTENSIONS:
        return FileType.RUSH_AUDIO

    IMAGE_EXTENSIONS = {'.arw', '.cr2', '.cr3', '.dng', '.nef', '.raw', '.raf'}
    if ext in IMAGE_EXTENSIONS:
        return FileType.RUSH_IMAGE

    # JPEG/PNG peuvent être des photos ou des miniatures
    if ext in {'.jpg', '.jpeg', '.png'}:
        if file_size > 1 * 1024 * 1024:  # > 1 Mo = probablement vraie photo
            return FileType.RUSH_IMAGE
        return FileType.CAMERA_THUMBNAIL

    return FileType.UNKNOWN


def _is_camera_proxy_pattern(filename: str) -> bool:
    """
    Détecte les patterns de nommage des proxies caméra.

    Fabricants connus :
    - Sony : C0001S01.MP4 (suffix S = proxy/streaming)
    - Canon : CLIP_xxx_L.MP4 (suffix _L = low res)
    - DJI : DJI_xxx_S.MP4 (suffix _S = small)
    - Panasonic : *_SUB*.MP4
    """
    patterns = [
        r'.*S\d{2}\.(mp4|mov)$',     # Sony: C0001S01.MP4
        r'.*_L\.(mp4|mov)$',          # Canon: CLIP_001_L.MP4
        r'.*_S\.(mp4|mov)$',          # DJI: DJI_001_S.MP4
        r'.*_SUB.*\.(mp4|mov)$',      # Panasonic
        r'.*_proxy.*\.(mp4|mov)$',    # Générique
        r'.*_lowres.*\.(mp4|mov)$',   # Générique
    ]

    for pattern in patterns:
        if re.match(pattern, filename, re.IGNORECASE):
            return True
    return False
```

### 5.3 Configuration utilisateur

Le système de filtrage doit être **extensible** via un fichier de configuration :

```yaml
# config/rush_detection.yaml

# Extensions considérées comme rushes vidéo
video_extensions:
  - .mp4
  - .mov
  - .mxf
  - .r3d
  - .braw
  - .ari

# Seuils de classification
thresholds:
  min_video_size_mb: 50        # En dessous = suspect
  min_video_duration_sec: 2    # En dessous = probable proxy
  min_image_size_mb: 1         # En dessous = miniature

# Patterns de proxies caméra (regex)
proxy_patterns:
  - '.*S\d{2}\.(mp4|mov)$'     # Sony
  - '.*_L\.(mp4|mov)$'         # Canon
  - '.*_S\.(mp4|mov)$'         # DJI
  - '.*_SUB.*'                 # Panasonic

# Dossiers à ignorer complètement
ignored_folders:
  - '.Spotlight-V100'
  - '.Trashes'
  - '.fseventsd'
  - 'THMBNL'                   # Dossier miniatures Sony
  - 'PRIVATE/M4ROOT/CLIP'      # Base de données Sony

# Extensions toujours ignorées
ignored_extensions:
  - .ds_store
  - thumbs.db
  - .thm
  - .ctg
  - .bim
```

### 5.4 Sortie du module

```python
@dataclass
class FileClassification:
    path: str
    file_type: FileType
    confidence: float           # 0.0 à 1.0
    size_bytes: int
    quick_hash: str             # xxHash64 pour identification
    classification_reason: str  # "extension_match", "size_filter", "pattern_match", etc.
    related_files: List[str]    # Fichiers sidecar associés (.xml, .thm, etc.)
```

---

## 6. Module 2 : Metadata Extractor

> **RÉFÉRENCE OBLIGATOIRE** : `docs/specs/SPECS_FFPROBE_METADATA.md`
>
> Ce document détaille l'extraction par fabricant (Sony, DJI, GoPro, Canon) et la stratégie de mapping en cascade.

### 6.1 Architecture hybride d'extraction

**FFprobe seul est INSUFFISANT** pour extraire les métadonnées créatives (profils Log, GPS dynamique).

| Fabricant | Source profil Log | Source GPS | Outils |
|-----------|-------------------|------------|--------|
| **Sony** | XML Sidecar (`CaptureGammaEquation`) | XML Sidecar | FFprobe + XML parser |
| **DJI** | Tags conteneur / `color_transfer` | Piste sous-titres SRT | FFprobe + FFmpeg + regex |
| **GoPro** | Tags conteneur | Flux binaire GPMF | FFprobe + gopro2gpx |
| **Canon** | XMP interne | XMP interne | FFprobe + exiftool |

### 6.2 Sources de métadonnées

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              METADATA SOURCES                                    │
│                                                                                  │
│   ┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐          │
│   │   PATH BRIQUE 1  │    │     FFPROBE      │    │   SIDECAR FILES  │          │
│   │                  │    │                  │    │                  │          │
│   │ • project_name   │    │ • duration       │    │ • Sony .XML      │          │
│   │ • cadreur        │    │ • resolution     │    │ • Canon .CRM     │          │
│   │ • camera         │    │ • fps            │    │ • RED .RMD       │          │
│   │ • shoot_date     │    │ • codec          │    │                  │          │
│   │ • card_folder    │    │ • bitrate        │    │ • timecode       │          │
│   │                  │    │ • color_space    │    │ • lens           │          │
│   │ Confiance: 100%  │    │ • creation_time  │    │ • iso            │          │
│   │                  │    │                  │    │ • gps            │          │
│   │                  │    │ Confiance: 95%   │    │                  │          │
│   │                  │    │                  │    │ Confiance: 80%   │          │
│   └────────┬─────────┘    └────────┬─────────┘    └────────┬─────────┘          │
│            │                       │                       │                    │
│            └───────────────────────┼───────────────────────┘                    │
│                                    ▼                                            │
│                        ┌───────────────────────┐                                │
│                        │   METADATA MERGER     │                                │
│                        │                       │                                │
│                        │ Résolution conflits:  │                                │
│                        │ 1. Plus haute confiance│                               │
│                        │ 2. Source plus récente│                                │
│                        │ 3. Marquer "uncertain"│                                │
│                        └───────────────────────┘                                │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 6.2 Schéma des métadonnées

```python
@dataclass
class RushMetadata:
    """Métadonnées complètes d'un rush."""

    # ═══════════════════════════════════════════════════════
    # IDENTIFICATION
    # ═══════════════════════════════════════════════════════
    id: str                      # UUID unique
    content_hash: str            # xxHash64 du contenu complet
    quick_hash: str              # xxHash64 partiel (premiers Mo)
    original_path: str           # Chemin absolu sur le NAS
    original_filename: str       # Nom original

    # ═══════════════════════════════════════════════════════
    # CONTEXTE BRIQUE 1 (confiance 100%)
    # ═══════════════════════════════════════════════════════
    project_name: str
    cadreur: str
    camera_label: str            # Label utilisateur (ex: "FX3_A")
    shoot_date: date
    card_folder: str             # Dossier final de la carte
    backup_job_id: str           # Référence au job Brique 1

    # ═══════════════════════════════════════════════════════
    # TECHNIQUE VIDÉO (confiance 95%, source: ffprobe)
    # ═══════════════════════════════════════════════════════
    duration_seconds: float
    width: int
    height: int
    fps: float                   # 23.976, 24, 25, 29.97, 50, 59.94, etc.
    fps_exact: str               # "24000/1001" pour précision
    codec: str                   # "hevc", "h264", "prores", "braw"
    codec_profile: str           # "Main10", "4:2:2 HQ", etc.
    bitrate_mbps: float
    bit_depth: int               # 8, 10, 12
    chroma_subsampling: str      # "4:2:0", "4:2:2", "4:4:4"

    # ═══════════════════════════════════════════════════════
    # COULEUR (critique pour le proxy passthrough)
    # ═══════════════════════════════════════════════════════
    color_primaries: str         # "bt2020", "bt709", "dci-p3"
    color_transfer: str          # "slog3", "hlg", "pq", "bt709"
    color_matrix: str            # "bt2020nc", "bt709"
    color_range: str             # "full", "limited"

    # ═══════════════════════════════════════════════════════
    # ORIENTATION
    # ═══════════════════════════════════════════════════════
    rotation: int                # 0, 90, 180, 270
    is_vertical: bool            # True si 9:16
    aspect_ratio: str            # "16:9", "2.39:1", "9:16"

    # ═══════════════════════════════════════════════════════
    # TIMECODE (confiance variable)
    # ═══════════════════════════════════════════════════════
    timecode_start: str          # "01:02:03:04" format SMPTE
    timecode_source: str         # "container", "sidecar", "filename"
    timecode_confidence: float   # 0.0 à 1.0

    # ═══════════════════════════════════════════════════════
    # AUDIO
    # ═══════════════════════════════════════════════════════
    audio_tracks: int
    audio_codec: str             # "pcm", "aac"
    audio_channels: str          # "stereo", "mono", "5.1"
    audio_sample_rate: int       # 48000, 96000

    # ═══════════════════════════════════════════════════════
    # CAMÉRA (depuis sidecar, confiance 80%)
    # ═══════════════════════════════════════════════════════
    camera_manufacturer: str     # "Sony", "Canon", "DJI", "RED"
    camera_model: str            # "FX3", "R5C", "Ronin 4D"
    lens: str                    # "FE 24-70mm F2.8 GM"
    iso: int
    shutter_angle: float         # 180.0 degrés
    white_balance: int           # 5600K

    # ═══════════════════════════════════════════════════════
    # GÉOLOCALISATION (si disponible)
    # ═══════════════════════════════════════════════════════
    gps_latitude: Optional[float]
    gps_longitude: Optional[float]
    gps_altitude: Optional[float]

    # ═══════════════════════════════════════════════════════
    # DATES
    # ═══════════════════════════════════════════════════════
    creation_time: datetime      # Date de tournage (caméra)
    modification_time: datetime  # Date fichier
    indexed_at: datetime         # Date d'indexation Brique 2

    # ═══════════════════════════════════════════════════════
    # DOUBLONS
    # ═══════════════════════════════════════════════════════
    is_duplicate: bool           # True si doublon exact détecté
    duplicate_of: Optional[str]  # ID du rush original si doublon
    duplicate_reason: str        # "exact_hash", "same_content", etc.

    # ═══════════════════════════════════════════════════════
    # PROXY
    # ═══════════════════════════════════════════════════════
    proxy_path: Optional[str]    # Chemin du proxy généré
    proxy_status: str            # "pending", "processing", "done", "failed"
    proxy_generated_at: Optional[datetime]

    # ═══════════════════════════════════════════════════════
    # ORGANISATION
    # ═══════════════════════════════════════════════════════
    symlink_path: Optional[str]  # Chemin du symlink monteur
    edit_name: str               # Nom pour le monteur (ex: "DAY_01/REMI/001")

    # ═══════════════════════════════════════════════════════
    # QUALITÉ DES DONNÉES
    # ═══════════════════════════════════════════════════════
    metadata_quality: float      # Score global 0.0-1.0
    missing_fields: List[str]    # Champs non renseignés
    uncertain_fields: Dict[str, str]  # Champs avec conflit de sources
```

### 6.3 Extraction FFprobe

```bash
ffprobe -v quiet -print_format json -show_format -show_streams \
  -show_entries stream=codec_name,codec_type,width,height,r_frame_rate,\
  duration,bit_rate,bits_per_raw_sample,pix_fmt,color_space,color_transfer,\
  color_primaries,color_range,sample_rate,channels,channel_layout \
  -show_entries format=duration,size,bit_rate,format_name,tags \
  "INPUT_FILE.MP4"
```

### 6.4 Gestion des conflits

```python
class MetadataConflictResolver:
    """Résout les conflits entre sources de métadonnées."""

    # Priorité des sources (de la plus fiable à la moins fiable)
    SOURCE_PRIORITY = [
        "brique1_path",     # 100% fiable (choisi par l'utilisateur)
        "ffprobe_stream",   # Très fiable (données techniques brutes)
        "ffprobe_format",   # Fiable
        "sidecar_xml",      # Dépend du fabricant
        "filename_parse",   # Moins fiable
        "exiftool",         # Variable
    ]

    def resolve(self, field: str, values: Dict[str, Any]) -> Tuple[Any, float]:
        """
        Résout un conflit de valeurs pour un champ.

        Returns:
            (valeur_choisie, niveau_de_confiance)
        """
        # Filtrer les valeurs None
        valid_values = {k: v for k, v in values.items() if v is not None}

        if not valid_values:
            return None, 0.0

        if len(valid_values) == 1:
            source, value = list(valid_values.items())[0]
            return value, self._source_confidence(source)

        # Plusieurs valeurs : choisir par priorité
        for source in self.SOURCE_PRIORITY:
            if source in valid_values:
                # Vérifier si les autres sources sont en accord
                chosen_value = valid_values[source]
                agreement = self._check_agreement(chosen_value, valid_values)

                confidence = self._source_confidence(source) * agreement
                return chosen_value, confidence

        # Fallback : première valeur non-None
        return list(valid_values.values())[0], 0.5

    def _check_agreement(self, value: Any, all_values: Dict) -> float:
        """Calcule le taux d'accord entre les sources."""
        total = len(all_values)
        agreeing = sum(1 for v in all_values.values() if self._values_match(v, value))
        return agreeing / total

    def _values_match(self, v1: Any, v2: Any) -> bool:
        """Compare deux valeurs avec tolérance."""
        if isinstance(v1, float) and isinstance(v2, float):
            return abs(v1 - v2) < 0.01  # Tolérance pour fps, durée, etc.
        return v1 == v2
```

---

## 7. Module 3 : Files Organizer

### 7.1 Concept des templates

Le monteur doit pouvoir choisir comment organiser ses rushes. On propose un système de **templates** configurables :

```yaml
# config/organization_templates.yaml

templates:
  # ═══════════════════════════════════════════════════════
  # Template par défaut : par jour puis cadreur
  # ═══════════════════════════════════════════════════════
  default:
    name: "Par jour / Cadreur"
    description: "Organisation classique pour multicam"
    structure: "{project}/EDIT/{day}/{cadreur}/{clip_number}_{original_name}"
    proxy_structure: "{project}/PROXIES/{day}/{cadreur}/{clip_number}_{original_name}_Proxy.mov"

    # Variables disponibles :
    # {project}       - Nom du projet
    # {day}           - Format DAY_01, DAY_02 (calculé depuis shoot_date)
    # {date}          - Format YYYY-MM-DD
    # {cadreur}       - Nom du cadreur
    # {camera}        - Label caméra
    # {camera_model}  - Modèle (FX3, R4D, etc.)
    # {clip_number}   - Numéro séquentiel (001, 002, ...)
    # {original_name} - Nom original sans extension
    # {timecode}      - Timecode de début (01_02_03_04)
    # {extension}     - Extension originale

  # ═══════════════════════════════════════════════════════
  # Par cadreur puis jour (pour suivre un cadreur spécifique)
  # ═══════════════════════════════════════════════════════
  by_operator:
    name: "Par Cadreur / Jour"
    description: "Pour suivre le travail d'un cadreur"
    structure: "{project}/EDIT/{cadreur}/{day}/{clip_number}_{original_name}"
    proxy_structure: "{project}/PROXIES/{cadreur}/{day}/{clip_number}_Proxy.mov"

  # ═══════════════════════════════════════════════════════
  # Structure plate (tous les fichiers au même niveau)
  # ═══════════════════════════════════════════════════════
  flat:
    name: "Structure plate"
    description: "Tous les rushes au même niveau (avec préfixe)"
    structure: "{project}/EDIT/{day}_{cadreur}_{clip_number}_{original_name}"
    proxy_structure: "{project}/PROXIES/{day}_{cadreur}_{clip_number}_Proxy.mov"

  # ═══════════════════════════════════════════════════════
  # Par caméra (utile pour gros projets multi-format)
  # ═══════════════════════════════════════════════════════
  by_camera:
    name: "Par Caméra / Jour"
    description: "Regroupe par modèle de caméra"
    structure: "{project}/EDIT/{camera_model}/{day}/{cadreur}/{clip_number}_{original_name}"
    proxy_structure: "{project}/PROXIES/{camera_model}/{clip_number}_Proxy.mov"

  # ═══════════════════════════════════════════════════════
  # Template personnalisé (l'utilisateur peut en créer)
  # ═══════════════════════════════════════════════════════
  custom:
    name: "Personnalisé"
    description: "Défini par l'utilisateur"
    structure: null  # Sera renseigné via l'interface
    proxy_structure: null
```

### 7.2 Création des symlinks

```python
def create_organized_structure(
    rushes: List[RushMetadata],
    template: OrganizationTemplate,
    base_path: Path
) -> OrganizationResult:
    """
    Crée la structure organisée avec symlinks.

    IMPORTANT: Ne crée JAMAIS de copies, uniquement des liens symboliques.
    """
    created_links = []
    errors = []

    # Calculer les numéros de clips par contexte
    clip_counters = defaultdict(lambda: 0)

    for rush in sorted(rushes, key=lambda r: (r.shoot_date, r.creation_time)):
        # Calculer le contexte pour la numérotation
        context_key = f"{rush.shoot_date}_{rush.cadreur}"
        clip_counters[context_key] += 1
        clip_number = clip_counters[context_key]

        # Appliquer le template
        variables = {
            "project": rush.project_name,
            "day": calculate_day_label(rush.shoot_date, rushes),
            "date": rush.shoot_date.strftime("%Y-%m-%d"),
            "cadreur": sanitize_filename(rush.cadreur),
            "camera": sanitize_filename(rush.camera_label),
            "camera_model": sanitize_filename(rush.camera_model),
            "clip_number": f"{clip_number:03d}",
            "original_name": Path(rush.original_filename).stem,
            "extension": Path(rush.original_filename).suffix,
            "timecode": rush.timecode_start.replace(":", "_") if rush.timecode_start else "00_00_00_00",
        }

        # Construire le chemin du symlink
        relative_path = template.structure.format(**variables)
        symlink_path = base_path / relative_path

        # Créer les dossiers parents
        symlink_path.parent.mkdir(parents=True, exist_ok=True)

        # Créer le symlink (écraser si existe)
        try:
            if symlink_path.exists() or symlink_path.is_symlink():
                symlink_path.unlink()

            symlink_path.symlink_to(rush.original_path)

            created_links.append({
                "symlink": str(symlink_path),
                "target": rush.original_path,
                "rush_id": rush.id
            })

            # Mettre à jour la métadonnée
            rush.symlink_path = str(symlink_path)
            rush.edit_name = relative_path

        except OSError as e:
            errors.append({
                "rush_id": rush.id,
                "error": str(e)
            })

    return OrganizationResult(
        total_rushes=len(rushes),
        created_links=len(created_links),
        errors=errors,
        structure_path=str(base_path)
    )


def calculate_day_label(shoot_date: date, all_rushes: List[RushMetadata]) -> str:
    """
    Calcule le label du jour (DAY_01, DAY_02, etc.)
    basé sur l'ordre chronologique des jours de tournage.
    """
    unique_dates = sorted(set(r.shoot_date for r in all_rushes))
    day_index = unique_dates.index(shoot_date) + 1
    return f"DAY_{day_index:02d}"
```

### 7.3 Validation de la structure

```python
def validate_organization(base_path: Path) -> ValidationResult:
    """
    Vérifie l'intégrité de la structure organisée.

    Contrôles :
    1. Tous les symlinks pointent vers des fichiers existants
    2. Pas de doublons de symlinks
    3. Cohérence avec la base de données
    """
    broken_links = []
    duplicate_targets = defaultdict(list)

    for symlink in base_path.rglob("*"):
        if symlink.is_symlink():
            target = symlink.resolve()

            # Vérifier que la cible existe
            if not target.exists():
                broken_links.append({
                    "symlink": str(symlink),
                    "expected_target": str(symlink.readlink())
                })

            # Tracker les doublons
            duplicate_targets[str(target)].append(str(symlink))

    # Identifier les cibles avec plusieurs symlinks
    duplicates = {
        target: links
        for target, links in duplicate_targets.items()
        if len(links) > 1
    }

    return ValidationResult(
        total_links=sum(1 for _ in base_path.rglob("*") if _.is_symlink()),
        broken_links=broken_links,
        duplicate_targets=duplicates,
        is_valid=len(broken_links) == 0
    )
```

---

## 8. Module 4 : Proxy Factory

### ⚠️ CONTRAINTES CRITIQUES PREMIERE PRO ⚠️

> **Document de référence** : `docs/specs/SPECS_PROXY_PREMIERE_PRO.md`

Avant d'implémenter le Proxy Factory, ces règles sont **OBLIGATOIRES** pour la compatibilité Adobe Premiere Pro :

| Règle | Spécification | Raison |
|-------|---------------|--------|
| **Audio** | `-map 0:a -c:a copy` | Copier TOUS les canaux audio (cause #1 d'échec) |
| **Conteneur** | MOV (pas MP4) | Support multi-canal audio natif |
| **Suffixe** | `_Proxy` (majuscule P) | Convention Adobe pour batch relinking |
| **Structure** | Miroir des originaux | Relinking automatique par Premiere |
| **Tag vidéo** | `-tag:v hvc1` | Compatibilité Apple/QuickTime |

**⛔ NE JAMAIS UTILISER** :
- `-c:a aac` → Mixe en stéréo, Premiere refuse l'attachement
- `.mp4` → Support audio limité
- Noms identiques aux originaux → Collision au relinking

### 8.1 Architecture du Proxy Factory

Le Proxy Factory est le composant le plus critique pour les performances. Il est conçu pour :

1. **Saturer le hardware Intel QSV** sans le throttler
2. **Gérer des queues de milliers de fichiers** de manière robuste
3. **Produire des proxies identiques** au niveau colorimétrique
4. **Permettre la reprise** après interruption

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                              PROXY FACTORY ARCHITECTURE                              │
│                                                                                      │
│   ┌─────────────────────────────────────────────────────────────────────────────┐   │
│   │                            PROXY QUEUE (Redis)                               │   │
│   │                                                                              │   │
│   │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐       │   │
│   │  │ Job 001  │  │ Job 002  │  │ Job 003  │  │ Job 004  │  │  . . .   │       │   │
│   │  │ pending  │  │ pending  │  │ running  │  │ pending  │  │          │       │   │
│   │  └──────────┘  └──────────┘  └──────────┘  └──────────┘  └──────────┘       │   │
│   │                                                                              │   │
│   └──────────────────────────────────────┬───────────────────────────────────────┘   │
│                                          │                                           │
│                                          │ Pop jobs                                  │
│                                          ▼                                           │
│   ┌──────────────────────────────────────────────────────────────────────────────┐  │
│   │                         ORCHESTRATOR (Python)                                 │  │
│   │                                                                               │  │
│   │   ┌─────────────────────────────────────────────────────────────────────┐    │  │
│   │   │                      GNU PARALLEL                                    │    │  │
│   │   │                     (-j 2 or -j 3)                                   │    │  │
│   │   │                                                                      │    │  │
│   │   │   ┌───────────────────┐         ┌───────────────────┐               │    │  │
│   │   │   │    WORKER 1       │         │    WORKER 2       │               │    │  │
│   │   │   │                   │         │                   │               │    │  │
│   │   │   │  ┌─────────────┐  │         │  ┌─────────────┐  │               │    │  │
│   │   │   │  │   FFmpeg    │  │         │  │   FFmpeg    │  │               │    │  │
│   │   │   │  │   hevc_qsv  │  │         │  │   hevc_qsv  │  │               │    │  │
│   │   │   │  │             │  │         │  │             │  │               │    │  │
│   │   │   │  │ MFX Engine 1│  │         │  │ MFX Engine 2│  │               │    │  │
│   │   │   │  └─────────────┘  │         │  └─────────────┘  │               │    │  │
│   │   │   │                   │         │                   │               │    │  │
│   │   │   └───────────────────┘         └───────────────────┘               │    │  │
│   │   │                                                                      │    │  │
│   │   └─────────────────────────────────────────────────────────────────────┘    │  │
│   │                                                                               │  │
│   │   Callbacks: on_start(), on_progress(), on_complete(), on_error()            │  │
│   │                                                                               │  │
│   └───────────────────────────────────────────────────────────────────────────────┘  │
│                                          │                                           │
│                                          │ Writes                                    │
│                                          ▼                                           │
│   ┌──────────────────────────────────────────────────────────────────────────────┐  │
│   │                            OUTPUT STORAGE                                     │  │
│   │                        /volume1/O-GMIT_Data/PROJECT/PROXIES/                  │  │
│   │                                                                               │  │
│   │  • Mirrors rush structure                                                     │  │
│   │  • Files: {clip_number}_{original_name}_Proxy.mov                            │  │
│   │  • Metadata: {clip_number}_{original_name}_proxy.json (stats)                │  │
│   │                                                                               │  │
│   └──────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### 8.2 Dockerfile Proxy Factory

```dockerfile
# Dockerfile pour le Proxy Factory
# Base: Ubuntu avec support Intel QSV complet

FROM ubuntu:22.04

# Éviter les prompts interactifs
ENV DEBIAN_FRONTEND=noninteractive

# ═══════════════════════════════════════════════════════
# INSTALLATION DES DÉPENDANCES INTEL
# ═══════════════════════════════════════════════════════

# Ajouter le repo Intel
RUN apt-get update && apt-get install -y \
    wget \
    gnupg \
    ca-certificates \
    && wget -qO - https://repositories.intel.com/gpu/intel-graphics.key | \
       gpg --dearmor -o /usr/share/keyrings/intel-graphics.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/intel-graphics.gpg] https://repositories.intel.com/gpu/ubuntu jammy unified" \
       > /etc/apt/sources.list.d/intel-gpu.list

# Installer les drivers Intel et outils média
RUN apt-get update && apt-get install -y \
    # Drivers Intel
    intel-media-va-driver-non-free \
    libmfx1 \
    libmfxgen1 \
    libvpl2 \
    libva-drm2 \
    libva2 \
    vainfo \
    intel-gpu-tools \
    # FFmpeg avec support QSV
    ffmpeg \
    # Outils système
    parallel \
    jq \
    python3 \
    python3-pip \
    && rm -rf /var/lib/apt/lists/*

# ═══════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════

# Variables d'environnement pour Intel QSV
ENV LIBVA_DRIVER_NAME=iHD
ENV LIBVA_DRIVERS_PATH=/usr/lib/x86_64-linux-gnu/dri

# Répertoire de travail
WORKDIR /app

# Copier les scripts
COPY scripts/ /app/scripts/
COPY config/ /app/config/

# Permissions
RUN chmod +x /app/scripts/*.sh

# ═══════════════════════════════════════════════════════
# ENTRYPOINT
# ═══════════════════════════════════════════════════════

ENTRYPOINT ["/app/scripts/proxy_worker.sh"]
```

### 8.3 Script de transcodage

```bash
#!/bin/bash
# scripts/transcode_single.sh
#
# Transcode un fichier source en proxy HEVC 10-bit 720p
# Préserve strictement les couleurs S-Log3 (passthrough)
#
# Usage: ./transcode_single.sh <input> <output> [quality] [height]

set -euo pipefail

INPUT="$1"
OUTPUT="$2"
QUALITY="${3:-25}"          # CQP quality (25 = visuellement lossless)
HEIGHT="${4:-720}"          # 720p par défaut
DEVICE="${5:-/dev/dri/renderD128}"

# ═══════════════════════════════════════════════════════
# VALIDATION
# ═══════════════════════════════════════════════════════

if [[ ! -f "$INPUT" ]]; then
    echo "ERROR: Input file not found: $INPUT" >&2
    exit 1
fi

# Créer le dossier de sortie si nécessaire
mkdir -p "$(dirname "$OUTPUT")"

# ═══════════════════════════════════════════════════════
# CALCUL DIMENSIONS
# ═══════════════════════════════════════════════════════

# Lire les dimensions source
SOURCE_WIDTH=$(ffprobe -v error -select_streams v:0 \
    -show_entries stream=width -of csv=p=0 "$INPUT")
SOURCE_HEIGHT=$(ffprobe -v error -select_streams v:0 \
    -show_entries stream=height -of csv=p=0 "$INPUT")

# Calculer la largeur pour conserver le ratio
if [[ $SOURCE_WIDTH -gt $SOURCE_HEIGHT ]]; then
    # Paysage: hauteur = 720, largeur calculée
    OUT_HEIGHT=$HEIGHT
    OUT_WIDTH=$(( (SOURCE_WIDTH * HEIGHT) / SOURCE_HEIGHT ))
    # Arrondir à un multiple de 2
    OUT_WIDTH=$(( (OUT_WIDTH + 1) / 2 * 2 ))
else
    # Portrait (vertical): largeur = 720, hauteur calculée
    OUT_WIDTH=$HEIGHT
    OUT_HEIGHT=$(( (SOURCE_HEIGHT * HEIGHT) / SOURCE_WIDTH ))
    OUT_HEIGHT=$(( (OUT_HEIGHT + 1) / 2 * 2 ))
fi

echo "📐 Scaling: ${SOURCE_WIDTH}x${SOURCE_HEIGHT} → ${OUT_WIDTH}x${OUT_HEIGHT}"

# ═══════════════════════════════════════════════════════
# TRANSCODAGE FFMPEG QSV
# ═══════════════════════════════════════════════════════

# Fichier temporaire pour le monitoring de progression
PROGRESS_FILE=$(mktemp)
trap "rm -f $PROGRESS_FILE" EXIT

# Lancer FFmpeg
ffmpeg -y -hide_banner \
    -init_hw_device qsv=hw:"$DEVICE" \
    -filter_hw_device hw \
    -hwaccel qsv \
    -hwaccel_output_format qsv \
    -i "$INPUT" \
    -vf "vpp_qsv=w=${OUT_WIDTH}:h=${OUT_HEIGHT}:format=p010le" \
    -c:v hevc_qsv \
    -profile:v main10 \
    -low_power 1 \
    -preset veryfast \
    -global_quality "$QUALITY" \
    -look_ahead 0 \
    -g 24 \
    -color_primaries bt2020 \
    -colorspace bt2020nc \
    -color_trc unspecified \
    -tag:v hvc1 \
    \
    # ⚠️ AUDIO CRITIQUE - Copier tous les canaux (compatibilité Premiere Pro)
    # Ne JAMAIS utiliser "-c:a aac" qui mixe en stéréo !
    -map 0:a -c:a copy \
    \
    -progress "$PROGRESS_FILE" \
    "$OUTPUT"

# ═══════════════════════════════════════════════════════
# VALIDATION SORTIE
# ═══════════════════════════════════════════════════════

if [[ ! -f "$OUTPUT" ]]; then
    echo "ERROR: Output file not created" >&2
    exit 1
fi

# Vérifier que le fichier est lisible
if ! ffprobe -v error "$OUTPUT" > /dev/null 2>&1; then
    echo "ERROR: Output file is corrupted" >&2
    exit 1
fi

# Afficher les stats
OUTPUT_SIZE=$(stat -c%s "$OUTPUT" 2>/dev/null || stat -f%z "$OUTPUT")
DURATION=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUTPUT")

echo "✅ Proxy created: $(basename "$OUTPUT")"
echo "   Size: $((OUTPUT_SIZE / 1024 / 1024)) MB"
echo "   Duration: ${DURATION}s"

exit 0
```

### 8.4 Orchestrateur Python

```python
# src/proxy_factory/orchestrator.py

import os
import json
import subprocess
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from concurrent.futures import ProcessPoolExecutor, as_completed
import redis

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════

@dataclass
class ProxyConfig:
    """Configuration du Proxy Factory."""

    output_height: int = 720            # 720p par défaut
    quality: int = 25                   # CQP 25 (visuellement lossless)
    parallel_jobs: int = 2              # 2-3 optimal pour QSV dual MFX
    dri_device: str = "/dev/dri/renderD128"

    # Répertoires
    proxy_output_dir: str = "/data/PROXIES"
    temp_dir: str = "/tmp/proxy_factory"

    # Timeouts
    transcode_timeout: int = 3600       # 1h max par fichier

    # Retry
    max_retries: int = 2


@dataclass
class ProxyJob:
    """Un job de proxy dans la queue."""

    id: str
    rush_id: str
    input_path: str
    output_path: str
    status: str = "pending"  # pending, running, done, failed

    # Stats
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    input_size_bytes: Optional[int] = None
    output_size_bytes: Optional[int] = None
    fps_achieved: Optional[float] = None
    error_message: Optional[str] = None
    retries: int = 0


# ═══════════════════════════════════════════════════════
# PROXY FACTORY CLASS
# ═══════════════════════════════════════════════════════

class ProxyFactory:
    """
    Orchestre la génération de proxies HEVC 10-bit.

    Utilise Intel QSV pour un encodage hardware rapide.
    Gère une queue persistante dans Redis.
    """

    def __init__(self, config: ProxyConfig):
        self.config = config
        self.redis = redis.Redis(host='localhost', port=6379, db=0)
        self._setup_directories()

    def _setup_directories(self):
        """Crée les répertoires nécessaires."""
        Path(self.config.proxy_output_dir).mkdir(parents=True, exist_ok=True)
        Path(self.config.temp_dir).mkdir(parents=True, exist_ok=True)

    # ═══════════════════════════════════════════════════════
    # QUEUE MANAGEMENT
    # ═══════════════════════════════════════════════════════

    def add_to_queue(self, rushes: List[Dict]) -> int:
        """
        Ajoute des rushes à la queue de proxy.

        Args:
            rushes: Liste de rushes avec {id, original_path, project_name, ...}

        Returns:
            Nombre de jobs ajoutés
        """
        added = 0

        for rush in rushes:
            # Vérifier si déjà dans la queue ou déjà généré
            job_id = f"proxy_{rush['id']}"

            if self._proxy_exists(rush):
                logger.debug(f"Proxy already exists for {rush['id']}, skipping")
                continue

            if self.redis.hexists("proxy_jobs", job_id):
                logger.debug(f"Job {job_id} already in queue")
                continue

            # Calculer le chemin de sortie
            output_path = self._compute_output_path(rush)

            # Créer le job
            job = ProxyJob(
                id=job_id,
                rush_id=rush['id'],
                input_path=rush['original_path'],
                output_path=output_path,
                input_size_bytes=rush.get('size_bytes', 0)
            )

            # Ajouter à Redis
            self.redis.hset("proxy_jobs", job_id, json.dumps(job.__dict__, default=str))
            self.redis.rpush("proxy_queue", job_id)
            added += 1

        logger.info(f"Added {added} jobs to proxy queue")
        return added

    def _proxy_exists(self, rush: Dict) -> bool:
        """Vérifie si le proxy existe déjà."""
        output_path = self._compute_output_path(rush)
        return Path(output_path).exists()

    def _compute_output_path(self, rush: Dict) -> str:
        """Calcule le chemin de sortie du proxy."""
        # Structure: /PROXIES/{project}/{day}/{cadreur}/{filename}_Proxy.mov
        project = rush.get('project_name', 'default')
        day = rush.get('day_label', 'DAY_00')
        cadreur = rush.get('cadreur', 'unknown')
        original_name = Path(rush['original_path']).stem

        return str(Path(self.config.proxy_output_dir) / project / day / cadreur / f"{original_name}_Proxy.mov")

    def get_queue_status(self) -> Dict:
        """Retourne l'état de la queue."""
        pending = self.redis.llen("proxy_queue")

        all_jobs = self.redis.hgetall("proxy_jobs")
        stats = {"pending": 0, "running": 0, "done": 0, "failed": 0}

        for job_data in all_jobs.values():
            job = json.loads(job_data)
            status = job.get("status", "pending")
            stats[status] = stats.get(status, 0) + 1

        return {
            "queue_length": pending,
            "jobs_by_status": stats,
            "total_jobs": len(all_jobs)
        }

    # ═══════════════════════════════════════════════════════
    # PROCESSING
    # ═══════════════════════════════════════════════════════

    def process_queue(self, limit: Optional[int] = None) -> Dict:
        """
        Traite la queue de proxies.

        Utilise GNU Parallel pour paralléliser les transcodages
        sur les moteurs MFX multiples.

        Args:
            limit: Nombre max de jobs à traiter (None = tous)

        Returns:
            Stats du batch
        """
        batch_start = datetime.now()
        processed = 0
        succeeded = 0
        failed = 0

        while True:
            # Vérifier la limite
            if limit and processed >= limit:
                break

            # Pop un job de la queue
            job_id = self.redis.lpop("proxy_queue")
            if not job_id:
                break

            job_id = job_id.decode() if isinstance(job_id, bytes) else job_id

            # Charger le job
            job_data = self.redis.hget("proxy_jobs", job_id)
            if not job_data:
                continue

            job = json.loads(job_data)

            # Marquer comme running
            job["status"] = "running"
            job["started_at"] = datetime.now().isoformat()
            self.redis.hset("proxy_jobs", job_id, json.dumps(job))

            # Transcoder
            try:
                result = self._transcode_single(job)

                if result["success"]:
                    job["status"] = "done"
                    job["output_size_bytes"] = result.get("output_size")
                    job["fps_achieved"] = result.get("fps")
                    succeeded += 1
                else:
                    job["status"] = "failed"
                    job["error_message"] = result.get("error")
                    job["retries"] = job.get("retries", 0) + 1

                    # Retry si possible
                    if job["retries"] < self.config.max_retries:
                        self.redis.rpush("proxy_queue", job_id)

                    failed += 1

            except Exception as e:
                job["status"] = "failed"
                job["error_message"] = str(e)
                failed += 1
                logger.exception(f"Error processing job {job_id}")

            job["completed_at"] = datetime.now().isoformat()
            self.redis.hset("proxy_jobs", job_id, json.dumps(job))
            processed += 1

        batch_duration = (datetime.now() - batch_start).total_seconds()

        return {
            "processed": processed,
            "succeeded": succeeded,
            "failed": failed,
            "duration_seconds": batch_duration,
            "rate_per_hour": (processed / batch_duration * 3600) if batch_duration > 0 else 0
        }

    def _transcode_single(self, job: Dict) -> Dict:
        """Transcode un fichier unique."""

        input_path = job["input_path"]
        output_path = job["output_path"]

        # Créer le dossier de sortie
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        # Commande FFmpeg
        cmd = [
            "ffmpeg", "-y", "-hide_banner",
            "-init_hw_device", f"qsv=hw:{self.config.dri_device}",
            "-filter_hw_device", "hw",
            "-hwaccel", "qsv",
            "-hwaccel_output_format", "qsv",
            "-i", input_path,
            "-vf", f"vpp_qsv=w=-2:h={self.config.output_height}:format=p010le",
            "-c:v", "hevc_qsv",
            "-profile:v", "main10",
            "-low_power", "1",
            "-preset", "veryfast",
            "-global_quality", str(self.config.quality),
            "-look_ahead", "0",
            "-g", "24",
            "-color_primaries", "bt2020",
            "-colorspace", "bt2020nc",
            "-color_trc", "unspecified",
            "-tag:v", "hvc1",
            "-c:a", "aac", "-b:a", "128k",
            output_path
        ]

        start_time = datetime.now()

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.config.transcode_timeout
            )

            if result.returncode != 0:
                return {
                    "success": False,
                    "error": result.stderr[-1000:]  # Derniers 1000 chars
                }

            # Stats
            output_size = Path(output_path).stat().st_size if Path(output_path).exists() else 0
            duration = (datetime.now() - start_time).total_seconds()

            # Calculer le fps atteint (nécessite parsing du log FFmpeg)
            input_duration = self._get_duration(input_path)
            fps = (input_duration / duration * 24) if input_duration and duration > 0 else 0

            return {
                "success": True,
                "output_size": output_size,
                "duration_seconds": duration,
                "fps": fps
            }

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "error": f"Timeout after {self.config.transcode_timeout}s"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def _get_duration(self, path: str) -> Optional[float]:
        """Récupère la durée d'un fichier vidéo."""
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", path],
                capture_output=True, text=True, timeout=30
            )
            return float(result.stdout.strip())
        except:
            return None

    # ═══════════════════════════════════════════════════════
    # BATCH PROCESSING (utilisant GNU Parallel)
    # ═══════════════════════════════════════════════════════

    def run_batch_parallel(self, jobs: List[str]) -> Dict:
        """
        Lance un batch de transcodages en parallèle via GNU Parallel.

        Optimisé pour les moteurs MFX doubles du i5-1240P.
        """
        if not jobs:
            return {"processed": 0}

        # Créer le fichier de jobs pour parallel
        jobs_file = Path(self.config.temp_dir) / "current_batch.txt"

        with open(jobs_file, 'w') as f:
            for job_id in jobs:
                job_data = self.redis.hget("proxy_jobs", job_id)
                if job_data:
                    job = json.loads(job_data)
                    f.write(f"{job['input_path']}\t{job['output_path']}\n")

        # Lancer GNU Parallel
        cmd = [
            "parallel",
            "-j", str(self.config.parallel_jobs),
            "--colsep", "\t",
            "--joblog", str(Path(self.config.temp_dir) / "parallel.log"),
            "--resume",
            "/app/scripts/transcode_single.sh", "{1}", "{2}",
            str(self.config.quality), str(self.config.output_height)
        ]

        with open(jobs_file) as f:
            result = subprocess.run(cmd, stdin=f, capture_output=True, text=True)

        # Analyser les résultats
        # ... (parser parallel.log pour stats)

        return {"processed": len(jobs)}
```

### 8.5 Configuration utilisateur des proxies

```yaml
# config/proxy_settings.yaml

# ═══════════════════════════════════════════════════════
# QUALITÉ DU PROXY
# ═══════════════════════════════════════════════════════

# Presets prédéfinis
presets:
  fast:
    name: "Rapide (montage offline)"
    height: 540
    quality: 28
    description: "Pour montage sur laptop, très léger"

  standard:
    name: "Standard (720p)"
    height: 720
    quality: 25
    description: "Bon compromis qualité/poids, recommandé"

  high:
    name: "Haute qualité (1080p)"
    height: 1080
    quality: 22
    description: "Pour montage sur écran large"

# Preset actif
active_preset: standard

# Ou configuration manuelle
custom:
  enabled: false
  height: 720
  quality: 25
  bitrate_mbps: null  # Si défini, utilise CBR au lieu de CQP

# ═══════════════════════════════════════════════════════
# PERFORMANCE
# ═══════════════════════════════════════════════════════

performance:
  parallel_jobs: 2        # 2-3 optimal pour Intel QSV dual MFX
  max_queue_size: 1000    # Limite la queue pour éviter surcharge mémoire

  # Heures de fonctionnement (pour les batchs automatiques)
  schedule:
    enabled: true
    start_hour: 22        # Début à 22h
    end_hour: 6           # Fin à 6h

  # Ou lancement manuel uniquement
  # schedule:
  #   enabled: false

# ═══════════════════════════════════════════════════════
# GESTION DES COULEURS
# ═══════════════════════════════════════════════════════

color:
  # Mode passthrough strict (recommandé pour S-Log3)
  passthrough: true

  # Tags de couleur appliqués au fichier de sortie
  color_primaries: bt2020
  colorspace: bt2020nc
  color_trc: unspecified  # S-Log3 passthrough

  # Alternative: Conversion vers Rec.709 (pour proxy "visibles")
  # passthrough: false
  # color_primaries: bt709
  # colorspace: bt709
  # color_trc: bt709
  # tone_mapping: reinhard  # ou "hable", "mobius", "none"

# ═══════════════════════════════════════════════════════
# FICHIERS DE SORTIE
# ═══════════════════════════════════════════════════════

output:
  # Suffixe ajouté au nom du fichier
  suffix: "_proxy"

  # Container
  format: mp4

  # Audio
  audio_codec: aac
  audio_bitrate: 128k

  # Métadonnées (JSON sidecar avec stats)
  generate_sidecar: true

  # Miniature (premiere frame)
  generate_thumbnail: true
  thumbnail_width: 320
```

### 8.6 Reporting et Dashboard

Le Proxy Factory génère des rapports visuels pour le monteur :

```python
@dataclass
class ProxyBatchReport:
    """Rapport d'un batch de génération de proxies."""

    batch_id: str
    started_at: datetime
    completed_at: datetime

    # Stats globales
    total_rushes: int
    proxies_generated: int
    proxies_failed: int
    proxies_skipped: int  # Déjà existants

    # Performance
    total_input_size_gb: float
    total_output_size_gb: float
    compression_ratio: float
    total_duration_hours: float
    average_speed_x: float  # Vitesse moyenne (ex: 12x = 12 fois temps réel)

    # Temps
    processing_time_hours: float
    estimated_remaining: Optional[float]  # Si batch en cours

    # Erreurs
    errors: List[Dict]  # [{rush_id, error, path}]

    # Par jour/cadreur (pour le visuel)
    breakdown_by_day: Dict[str, int]
    breakdown_by_cadreur: Dict[str, int]


def generate_html_report(report: ProxyBatchReport) -> str:
    """Génère un rapport HTML visuel."""

    template = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>O-GMIT Proxy Report - {batch_id}</title>
        <style>
            body { font-family: -apple-system, sans-serif; max-width: 900px; margin: 0 auto; padding: 20px; }
            .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin: 20px 0; }
            .stat-box { background: #f5f5f5; padding: 16px; border-radius: 8px; text-align: center; }
            .stat-value { font-size: 32px; font-weight: bold; color: #2196F3; }
            .stat-label { color: #666; margin-top: 4px; }
            .success { color: #4CAF50; }
            .error { color: #f44336; }
            .progress { background: #e0e0e0; border-radius: 4px; height: 24px; margin: 20px 0; }
            .progress-bar { background: #4CAF50; height: 100%; border-radius: 4px; transition: width 0.3s; }
            table { width: 100%; border-collapse: collapse; margin: 20px 0; }
            th, td { padding: 8px 12px; text-align: left; border-bottom: 1px solid #e0e0e0; }
            th { background: #f5f5f5; }
        </style>
    </head>
    <body>
        <h1>📹 Rapport de Génération de Proxies</h1>
        <p><strong>Batch:</strong> {batch_id} | <strong>Date:</strong> {date}</p>

        <div class="stats">
            <div class="stat-box">
                <div class="stat-value success">{proxies_generated}</div>
                <div class="stat-label">Proxies générés</div>
            </div>
            <div class="stat-box">
                <div class="stat-value error">{proxies_failed}</div>
                <div class="stat-label">Échecs</div>
            </div>
            <div class="stat-box">
                <div class="stat-value">{average_speed_x:.1f}x</div>
                <div class="stat-label">Vitesse moyenne</div>
            </div>
            <div class="stat-box">
                <div class="stat-value">{compression_ratio:.1f}:1</div>
                <div class="stat-label">Compression</div>
            </div>
        </div>

        <div class="progress">
            <div class="progress-bar" style="width: {progress_pct}%"></div>
        </div>
        <p style="text-align: center">{proxies_generated}/{total_rushes} ({progress_pct}%)</p>

        <h2>📊 Répartition par jour</h2>
        <table>
            <tr><th>Jour</th><th>Proxies</th><th>Taille</th></tr>
            {breakdown_by_day_rows}
        </table>

        <h2>👤 Répartition par cadreur</h2>
        <table>
            <tr><th>Cadreur</th><th>Proxies</th></tr>
            {breakdown_by_cadreur_rows}
        </table>

        {errors_section}

        <footer style="margin-top: 40px; color: #999; text-align: center;">
            O-GMIT Proxy Factory v2.0 | Généré le {timestamp}
        </footer>
    </body>
    </html>
    """

    # ... remplir le template avec les données
    return template.format(...)
```

---

## 9. Base de données Media Index

### 9.1 Schéma SQLite

```sql
-- media_index.db
-- Base de données des rushes indexés par la Brique 2

-- ═══════════════════════════════════════════════════════
-- TABLE PRINCIPALE : RUSHES
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS rushes (
    -- Identification
    id TEXT PRIMARY KEY,                    -- UUID unique
    content_hash TEXT NOT NULL,             -- xxHash64 complet
    quick_hash TEXT NOT NULL,               -- xxHash64 partiel
    original_path TEXT NOT NULL,            -- Chemin absolu
    original_filename TEXT NOT NULL,

    -- Contexte Brique 1
    project_name TEXT NOT NULL,
    cadreur TEXT NOT NULL,
    camera_label TEXT,
    shoot_date TEXT NOT NULL,               -- YYYY-MM-DD
    card_folder TEXT,
    backup_job_id TEXT,

    -- Technique vidéo
    duration_seconds REAL,
    width INTEGER,
    height INTEGER,
    fps REAL,
    fps_exact TEXT,
    codec TEXT,
    codec_profile TEXT,
    bitrate_mbps REAL,
    bit_depth INTEGER,
    chroma_subsampling TEXT,

    -- Couleur
    color_primaries TEXT,
    color_transfer TEXT,
    color_matrix TEXT,
    color_range TEXT,

    -- Orientation
    rotation INTEGER DEFAULT 0,
    is_vertical INTEGER DEFAULT 0,
    aspect_ratio TEXT,

    -- Timecode
    timecode_start TEXT,
    timecode_source TEXT,
    timecode_confidence REAL,

    -- Audio
    audio_tracks INTEGER DEFAULT 0,
    audio_codec TEXT,
    audio_channels TEXT,
    audio_sample_rate INTEGER,

    -- Caméra (sidecar)
    camera_manufacturer TEXT,
    camera_model TEXT,
    lens TEXT,
    iso INTEGER,
    shutter_angle REAL,
    white_balance INTEGER,

    -- GPS
    gps_latitude REAL,
    gps_longitude REAL,
    gps_altitude REAL,

    -- Dates
    creation_time TEXT,
    modification_time TEXT,
    indexed_at TEXT NOT NULL,

    -- Doublons
    is_duplicate INTEGER DEFAULT 0,
    duplicate_of TEXT,
    duplicate_reason TEXT,

    -- Proxy
    proxy_path TEXT,
    proxy_status TEXT DEFAULT 'pending',    -- pending, processing, done, failed
    proxy_generated_at TEXT,

    -- Organisation
    symlink_path TEXT,
    edit_name TEXT,

    -- Qualité données
    metadata_quality REAL,

    -- Classification
    file_type TEXT NOT NULL,                -- RUSH_VIDEO, RUSH_AUDIO, etc.
    classification_confidence REAL
);

-- Index pour recherches rapides
CREATE INDEX IF NOT EXISTS idx_rushes_hash ON rushes(content_hash);
CREATE INDEX IF NOT EXISTS idx_rushes_project ON rushes(project_name);
CREATE INDEX IF NOT EXISTS idx_rushes_date ON rushes(shoot_date);
CREATE INDEX IF NOT EXISTS idx_rushes_cadreur ON rushes(cadreur);
CREATE INDEX IF NOT EXISTS idx_rushes_proxy ON rushes(proxy_status);
CREATE INDEX IF NOT EXISTS idx_rushes_duplicate ON rushes(is_duplicate);

-- ═══════════════════════════════════════════════════════
-- TABLE : FICHIERS IGNORÉS (pour audit)
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS ignored_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    filename TEXT NOT NULL,
    size_bytes INTEGER,
    file_type TEXT NOT NULL,                -- CAMERA_PROXY, SYSTEM_FILE, etc.
    reason TEXT,                            -- Raison de l'exclusion
    indexed_at TEXT NOT NULL
);

-- ═══════════════════════════════════════════════════════
-- TABLE : MÉTADONNÉES INCERTAINES
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS metadata_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rush_id TEXT NOT NULL,
    field_name TEXT NOT NULL,
    source1 TEXT NOT NULL,
    value1 TEXT,
    source2 TEXT NOT NULL,
    value2 TEXT,
    resolved_value TEXT,
    resolution_method TEXT,                 -- "priority", "average", "manual"
    FOREIGN KEY (rush_id) REFERENCES rushes(id)
);

-- ═══════════════════════════════════════════════════════
-- TABLE : JOBS DE PROXY
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS proxy_jobs (
    id TEXT PRIMARY KEY,
    rush_id TEXT NOT NULL,
    input_path TEXT NOT NULL,
    output_path TEXT NOT NULL,
    status TEXT DEFAULT 'pending',

    -- Stats
    started_at TEXT,
    completed_at TEXT,
    duration_seconds REAL,
    input_size_bytes INTEGER,
    output_size_bytes INTEGER,
    fps_achieved REAL,

    -- Erreurs
    error_message TEXT,
    retries INTEGER DEFAULT 0,

    FOREIGN KEY (rush_id) REFERENCES rushes(id)
);

CREATE INDEX IF NOT EXISTS idx_proxy_jobs_status ON proxy_jobs(status);
CREATE INDEX IF NOT EXISTS idx_proxy_jobs_rush ON proxy_jobs(rush_id);

-- ═══════════════════════════════════════════════════════
-- TABLE : BATCHES (pour reporting)
-- ═══════════════════════════════════════════════════════

CREATE TABLE IF NOT EXISTS proxy_batches (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    completed_at TEXT,

    total_rushes INTEGER,
    proxies_generated INTEGER,
    proxies_failed INTEGER,
    proxies_skipped INTEGER,

    total_input_size_bytes INTEGER,
    total_output_size_bytes INTEGER,
    processing_time_seconds REAL,

    trigger_type TEXT,                      -- "manual", "scheduled", "event"
    report_path TEXT
);

-- ═══════════════════════════════════════════════════════
-- VUE : RUSHES AVEC STATS
-- ═══════════════════════════════════════════════════════

CREATE VIEW IF NOT EXISTS rushes_summary AS
SELECT
    project_name,
    shoot_date,
    cadreur,
    COUNT(*) as total_rushes,
    SUM(duration_seconds) / 3600 as total_hours,
    SUM(CASE WHEN proxy_status = 'done' THEN 1 ELSE 0 END) as proxies_done,
    SUM(CASE WHEN is_duplicate = 1 THEN 1 ELSE 0 END) as duplicates
FROM rushes
WHERE file_type = 'RUSH_VIDEO'
GROUP BY project_name, shoot_date, cadreur
ORDER BY shoot_date, cadreur;
```

### 9.2 Séparation des bases de données

Pour garantir l'indépendance des briques :

```
/volume1/O-GMIT_Server/data/
├── files_index.db       ← Brique 1 (backup, signatures cartes)
├── media_index.db       ← Brique 2 (rushes, métadonnées, proxies)
├── notes.db             ← Brique 3 (future, annotations cadreurs)
└── tasks.json           ← Brique 1 (jobs de transfert)
```

**Règle** : Chaque brique ne lit/écrit QUE sa propre base de données.
La communication se fait par événements (Redis ou fichier JSON).

---

## 10. Interface utilisateur

### 10.1 Intégration au Dashboard React

La Brique 2 ajoute de nouveaux composants au dashboard existant :

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                              DASHBOARD O-GMIT                                        │
│                                                                                      │
│  ┌─────────────────────────────────────────────────────────────────────────────┐    │
│  │  SIDEBAR (existante)                                                         │    │
│  │                                                                              │    │
│  │  📥 Backup                  ← Brique 1                                       │    │
│  │  📊 Preparation             ← Brique 2 (NEW)                                 │    │
│  │  📁 Organization            ← Brique 2 (NEW)                                 │    │
│  │  🎬 Proxies                 ← Brique 2 (NEW)                                 │    │
│  │  📝 Notes                   ← Brique 3 (futur)                               │    │
│  │                                                                              │    │
│  └─────────────────────────────────────────────────────────────────────────────┘    │
│                                                                                      │
│  ┌─────────────────────────────────────────────────────────────────────────────┐    │
│  │                          PAGE : PREPARATION                                  │    │
│  │                                                                              │    │
│  │  ┌───────────────────────────────────────────────────────────────────────┐  │    │
│  │  │                     STATS GLOBALES                                     │  │    │
│  │  │                                                                        │  │    │
│  │  │   [1,234 rushes]  [45.2h vidéo]  [890 indexés]  [12 doublons]         │  │    │
│  │  │                                                                        │  │    │
│  │  └───────────────────────────────────────────────────────────────────────┘  │    │
│  │                                                                              │    │
│  │  ┌───────────────────────────────────────────────────────────────────────┐  │    │
│  │  │                   FICHIERS EN ATTENTE D'INDEXATION                     │  │    │
│  │  │                                                                        │  │    │
│  │  │   📂 DJI_01_Ronin4D_REMI_2025-12-03 (156 fichiers)                    │  │    │
│  │  │   📂 SONY_FX3_SANDRO_2025-12-03 (89 fichiers)                         │  │    │
│  │  │                                                                        │  │    │
│  │  │   [▶ Indexer maintenant]  [⏰ Planifier ce soir]                       │  │    │
│  │  │                                                                        │  │    │
│  │  └───────────────────────────────────────────────────────────────────────┘  │    │
│  │                                                                              │    │
│  │  ┌───────────────────────────────────────────────────────────────────────┐  │    │
│  │  │                   RUSHES RÉCEMMENT INDEXÉS                             │  │    │
│  │  │                                                                        │  │    │
│  │  │   ┌─────┐  C0001.MP4    REMI    FX3    12:34:56    4K    S-Log3       │  │    │
│  │  │   │ 📹  │  5:23         DAY_01  24fps  HEVC 10-bit                    │  │    │
│  │  │   └─────┘  [✅ Proxy done] [📎 Voir symlink]                           │  │    │
│  │  │                                                                        │  │    │
│  │  └───────────────────────────────────────────────────────────────────────┘  │    │
│  │                                                                              │    │
│  └─────────────────────────────────────────────────────────────────────────────┘    │
│                                                                                      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### 10.2 Page Proxies

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                               PAGE : PROXIES                                         │
│                                                                                      │
│  ┌───────────────────────────────────────────────────────────────────────────────┐  │
│  │                        PROXY FACTORY STATUS                                    │  │
│  │                                                                                │  │
│  │   ⚙️ En cours:  12/156  ████████░░░░░░░░░░░░  7.7%                            │  │
│  │   ⏱️ Temps restant: ~2h 34min                                                  │  │
│  │   ⚡ Vitesse: 14.2x temps réel                                                 │  │
│  │                                                                                │  │
│  │   [⏸️ Pause]  [⏹️ Arrêter]                                                     │  │
│  │                                                                                │  │
│  └───────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                      │
│  ┌───────────────────────────────────────────────────────────────────────────────┐  │
│  │                          CONFIGURATION                                         │  │
│  │                                                                                │  │
│  │   Preset:  ⚪ Rapide (540p)  ⚫ Standard (720p)  ⚪ Haute qualité (1080p)      │  │
│  │                                                                                │  │
│  │   ┌─────────────────────────────────────────────────────────────────────┐     │  │
│  │   │  Planification automatique                                          │     │  │
│  │   │                                                                      │     │  │
│  │   │  [✓] Activer le batch nocturne                                      │     │  │
│  │   │  Début: [22:00]  Fin: [06:00]                                        │     │  │
│  │   └─────────────────────────────────────────────────────────────────────┘     │  │
│  │                                                                                │  │
│  └───────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                      │
│  ┌───────────────────────────────────────────────────────────────────────────────┐  │
│  │                      HISTORIQUE DES BATCHES                                    │  │
│  │                                                                                │  │
│  │   📊 2025-12-06 02:00  |  234 proxies  |  12.3x  |  1h 45min  | [Voir rapport]│  │
│  │   📊 2025-12-05 02:00  |  189 proxies  |  14.1x  |  1h 12min  | [Voir rapport]│  │
│  │   ❌ 2025-12-04 02:00  |  45/156       |  FAILED |  Timeout   | [Détails]     │  │
│  │                                                                                │  │
│  └───────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### 10.3 Page Organisation

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                              PAGE : ORGANISATION                                     │
│                                                                                      │
│  ┌───────────────────────────────────────────────────────────────────────────────┐  │
│  │                       TEMPLATE D'ORGANISATION                                  │  │
│  │                                                                                │  │
│  │   Actif: ⚫ Par jour/Cadreur  ⚪ Par Cadreur/Jour  ⚪ Par Caméra  ⚪ Custom    │  │
│  │                                                                                │  │
│  │   Prévisualisation:                                                            │  │
│  │   /EDIT/PROJECT_2026/                                                          │  │
│  │   ├── DAY_01/                                                                  │  │
│  │   │   ├── REMI_FX3/                                                            │  │
│  │   │   │   ├── 001_C0001.MP4 → (symlink)                                       │  │
│  │   │   │   └── 002_C0002.MP4 → (symlink)                                       │  │
│  │   │   └── SANDRO_R4D/                                                          │  │
│  │   └── DAY_02/                                                                  │  │
│  │                                                                                │  │
│  │   [♻️ Régénérer la structure]                                                  │  │
│  │                                                                                │  │
│  └───────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                      │
│  ┌───────────────────────────────────────────────────────────────────────────────┐  │
│  │                        TEMPLATE PERSONNALISÉ                                   │  │
│  │                                                                                │  │
│  │   Pattern: {project}/EDIT/{day}/{cadreur}/{clip_number}_{original_name}       │  │
│  │                                                                                │  │
│  │   Variables disponibles:                                                       │  │
│  │   {project} {day} {date} {cadreur} {camera} {camera_model}                    │  │
│  │   {clip_number} {original_name} {timecode} {extension}                        │  │
│  │                                                                                │  │
│  │   [Tester le pattern]  [Appliquer]                                             │  │
│  │                                                                                │  │
│  └───────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 11. Intégration avec la Brique 1

### 11.1 Communication par événements

```python
# Événements émis par la Brique 1

class Brique1Events:
    """Événements que la Brique 2 écoute."""

    BACKUP_COMPLETED = "backup_completed"
    # Payload: {
    #     "job_id": "uuid",
    #     "final_path": "/volume1/O-GMIT_Data/PROJECT/RUSHES/2025-12-03/REMI/...",
    #     "project_name": "PROJECT_2026",
    #     "cadreur": "REMI",
    #     "camera": "FX3",
    #     "shoot_date": "2025-12-03",
    #     "total_files": 156,
    #     "total_size_bytes": 45000000000,
    #     "manifest": [...],  # Liste des fichiers avec hash
    # }

    BACKUP_FAILED = "backup_failed"
    # Payload: {job_id, error_message}

    JOB_CANCELLED = "job_cancelled"
    # Payload: {job_id}


# Événements émis par la Brique 2

class Brique2Events:
    """Événements que la Brique 2 émet."""

    PREPARATION_STARTED = "preparation_started"
    # Payload: {job_id, card_folder}

    INDEXING_COMPLETED = "indexing_completed"
    # Payload: {
    #     "job_id": "uuid",
    #     "rushes_found": 89,
    #     "duplicates_found": 2,
    #     "ignored_files": 45,
    #     "duration_seconds": 12.5
    # }

    ORGANIZATION_COMPLETED = "organization_completed"
    # Payload: {
    #     "job_id": "uuid",
    #     "symlinks_created": 89,
    #     "structure_path": "/volume1/O-GMIT_Data/PROJECT/EDIT/..."
    # }

    PROXY_BATCH_STARTED = "proxy_batch_started"
    PROXY_BATCH_COMPLETED = "proxy_batch_completed"
    PROXY_BATCH_FAILED = "proxy_batch_failed"
```

### 11.2 Listener d'événements

```python
# src/preparation/event_listener.py

import redis
import json
import logging
from typing import Callable, Dict

logger = logging.getLogger(__name__)

class EventListener:
    """Écoute les événements de la Brique 1."""

    def __init__(self, redis_host: str = "localhost", redis_port: int = 6379):
        self.redis = redis.Redis(host=redis_host, port=redis_port)
        self.pubsub = self.redis.pubsub()
        self.handlers: Dict[str, Callable] = {}

    def register_handler(self, event_type: str, handler: Callable):
        """Enregistre un handler pour un type d'événement."""
        self.handlers[event_type] = handler
        self.pubsub.subscribe(event_type)
        logger.info(f"Registered handler for {event_type}")

    def start_listening(self):
        """Démarre l'écoute des événements (bloquant)."""
        logger.info("Starting event listener...")

        for message in self.pubsub.listen():
            if message["type"] == "message":
                event_type = message["channel"].decode()
                payload = json.loads(message["data"])

                if event_type in self.handlers:
                    try:
                        self.handlers[event_type](payload)
                    except Exception as e:
                        logger.exception(f"Error handling {event_type}: {e}")


# Usage
def on_backup_completed(payload: Dict):
    """Déclenché quand la Brique 1 termine un backup."""

    logger.info(f"Backup completed: {payload['job_id']}")

    # Lancer le pipeline de préparation
    from preparation.pipeline import PreparationPipeline

    pipeline = PreparationPipeline()
    pipeline.process_backup(
        final_path=payload["final_path"],
        project_name=payload["project_name"],
        cadreur=payload["cadreur"],
        camera=payload["camera"],
        shoot_date=payload["shoot_date"],
        backup_job_id=payload["job_id"]
    )


if __name__ == "__main__":
    listener = EventListener()
    listener.register_handler("backup_completed", on_backup_completed)
    listener.start_listening()
```

### 11.3 Fallback sans Redis

Pour plus de robustesse, un mode "polling" permet de fonctionner sans Redis :

```python
# Alternative: surveillance de fichier JSON

import json
import time
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class TasksJsonWatcher(FileSystemEventHandler):
    """Surveille tasks.json de la Brique 1 pour détecter les backups terminés."""

    def __init__(self, tasks_file: Path, callback: Callable):
        self.tasks_file = tasks_file
        self.callback = callback
        self._last_processed = set()

    def on_modified(self, event):
        if event.src_path == str(self.tasks_file):
            self._check_completed_jobs()

    def _check_completed_jobs(self):
        with open(self.tasks_file) as f:
            data = json.load(f)

        for job in data.get("jobs", []):
            if job["status"] == "VERIFIED_OK" and job["id"] not in self._last_processed:
                self._last_processed.add(job["id"])
                self.callback(job)
```

---

## 12. Déploiement Docker

### 12.1 docker-compose.yml étendu

```yaml
# docker-compose.yml (mise à jour avec Brique 2)

version: '3.8'

services:
  # ════════════════════════════════════════════════════════
  # BRIQUE 1 : Backup (existant)
  # ════════════════════════════════════════════════════════

  api:
    build:
      context: ./api
    container_name: ogmit-api-server
    restart: unless-stopped
    ports:
      - "9000:9000"
    volumes:
      - ./config:/app/config
      - ./data:/app/data
      - ./api/src:/app
      - /volume1/O-GMIT_Data:/app/mnt_data:rw
    environment:
      - REDIS_HOST=redis
      - REDIS_PORT=6379
    depends_on:
      - redis

  # ════════════════════════════════════════════════════════
  # BRIQUE 2 : Preparation (NEW)
  # ════════════════════════════════════════════════════════

  preparation:
    build:
      context: ./preparation
    container_name: ogmit-preparation
    restart: unless-stopped
    ports:
      - "9010:9010"
    volumes:
      - ./config:/app/config:ro
      - ./data:/app/data                          # Partage media_index.db
      - /volume1/O-GMIT_Data:/app/mnt_data:rw     # Accès aux rushes
    environment:
      - REDIS_HOST=redis
      - REDIS_PORT=6379
      - DATA_DIR=/app/data
      - RUSHES_ROOT=/app/mnt_data
    depends_on:
      - redis

  # ════════════════════════════════════════════════════════
  # BRIQUE 2 : Proxy Factory (NEW)
  # ════════════════════════════════════════════════════════

  proxy-factory:
    build:
      context: ./proxy-factory
    container_name: ogmit-proxy-factory
    restart: unless-stopped

    # IMPORTANT: Accès au GPU Intel
    devices:
      - /dev/dri:/dev/dri

    volumes:
      - ./config:/app/config:ro
      - ./data:/app/data
      - /volume1/O-GMIT_Data:/data:rw            # Lecture rushes, écriture proxies

    environment:
      - REDIS_HOST=redis
      - REDIS_PORT=6379
      - PARALLEL_JOBS=2
      - QUALITY=25
      - OUTPUT_HEIGHT=720
      - LIBVA_DRIVER_NAME=iHD

    depends_on:
      - redis
      - preparation

  # ════════════════════════════════════════════════════════
  # SERVICES PARTAGÉS
  # ════════════════════════════════════════════════════════

  redis:
    image: redis:7-alpine
    container_name: ogmit-redis
    restart: unless-stopped
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    command: redis-server --appendonly yes

  dashboard:
    build:
      context: ./dashboard
    container_name: ogmit-dashboard
    restart: unless-stopped
    ports:
      - "8501:80"
    depends_on:
      - api
      - preparation

  pwa:
    image: nginx:alpine
    container_name: ogmit-pwa-server
    restart: unless-stopped
    ports:
      - "8080:80"
    volumes:
      - ./pwa:/usr/share/nginx/html:ro
      - ./pwa/nginx.conf:/etc/nginx/conf.d/default.conf:ro

volumes:
  redis_data:

networks:
  default:
    driver: bridge
```

### 12.2 Structure des dossiers

```
/volume1/O-GMIT_Server/
├── api/                      # Brique 1 (existant)
├── dashboard/                # Dashboard React (existant)
├── pwa/                      # PWA Agent (existant)
│
├── preparation/              # Brique 2 - Service préparation (NEW)
│   ├── Dockerfile
│   ├── requirements.txt
│   └── src/
│       ├── main.py           # FastAPI app
│       ├── rush_detector.py
│       ├── metadata_extractor.py
│       ├── files_organizer.py
│       ├── event_listener.py
│       └── models/
│
├── proxy-factory/            # Brique 2 - Proxy Factory (NEW)
│   ├── Dockerfile
│   └── scripts/
│       ├── proxy_worker.sh
│       ├── transcode_single.sh
│       └── orchestrator.py
│
├── config/
│   ├── settings.yaml         # Config Brique 1
│   ├── rush_detection.yaml   # Config détection rushes (NEW)
│   ├── organization_templates.yaml  # Templates organisation (NEW)
│   └── proxy_settings.yaml   # Config proxies (NEW)
│
├── data/
│   ├── tasks.json            # État Brique 1
│   ├── files_index.db        # Index Brique 1
│   ├── media_index.db        # Index Brique 2 (NEW)
│   └── proxy_queue.json      # Queue proxies (fallback sans Redis)
│
└── docker-compose.yml
```

---

## 13. Roadmap d'implémentation

### Phase 1 : Fondations (2 semaines)

| Tâche | Description | Priorité |
|-------|-------------|----------|
| 1.1 | Créer la structure des dossiers pour la Brique 2 | Haute |
| 1.2 | Configurer Redis dans docker-compose | Haute |
| 1.3 | Implémenter `rush_detector.py` avec les filtres basiques | Haute |
| 1.4 | Créer le schéma SQLite `media_index.db` | Haute |
| 1.5 | Implémenter l'event listener pour `backup_completed` | Haute |

### Phase 2 : Indexation (2 semaines)

| Tâche | Description | Priorité |
|-------|-------------|----------|
| 2.1 | Implémenter `metadata_extractor.py` avec FFprobe | Haute |
| 2.2 | Parser les fichiers sidecar Sony (.XML) | Moyenne |
| 2.3 | Implémenter la détection de doublons par hash | Haute |
| 2.4 | Créer les endpoints API de la Brique 2 | Haute |
| 2.5 | Ajouter les pages Dashboard (Preparation, Stats) | Moyenne |

### Phase 3 : Organisation (1 semaine)

| Tâche | Description | Priorité |
|-------|-------------|----------|
| 3.1 | Implémenter `files_organizer.py` avec templates | Haute |
| 3.2 | Créer l'interface de configuration des templates | Moyenne |
| 3.3 | Validation et régénération de la structure | Moyenne |

### Phase 4 : Proxy Factory (3 semaines)

| Tâche | Description | Priorité |
|-------|-------------|----------|
| 4.1 | Créer le Dockerfile avec Intel QSV | **Critique** |
| 4.2 | Tester l'accès `/dev/dri` depuis le container | **Critique** |
| 4.3 | Implémenter `transcode_single.sh` | Haute |
| 4.4 | Implémenter l'orchestrateur Python avec GNU Parallel | Haute |
| 4.5 | Créer la page Dashboard Proxies | Moyenne |
| 4.6 | Implémenter le scheduler nocturne | Moyenne |
| 4.7 | Générer les rapports HTML | Basse |

### Phase 5 : Stabilisation (1 semaine)

| Tâche | Description | Priorité |
|-------|-------------|----------|
| 5.1 | Tests d'intégration complets | Haute |
| 5.2 | Gestion des erreurs et recovery | Haute |
| 5.3 | Documentation utilisateur | Moyenne |
| 5.4 | Optimisation des performances | Moyenne |

---

## 14. Annexes techniques

### 14.1 Commande FFmpeg de référence

```bash
# Commande FFmpeg optimisée pour proxy HEVC 10-bit S-Log3 passthrough
# Intel QSV Gen12 (Alder Lake / i5-1240P)

ffmpeg -y -hide_banner \
  -init_hw_device qsv=hw:/dev/dri/renderD128 \
  -filter_hw_device hw \
  -hwaccel qsv \
  -hwaccel_output_format qsv \
  -i "INPUT_SOURCE.MXF" \
  -vf "vpp_qsv=w=1280:h=720:format=p010le" \
  -c:v hevc_qsv \
  -profile:v main10 \
  -low_power 1 \
  -preset veryfast \
  -global_quality 25 \
  -look_ahead 0 \
  -g 24 \
  -color_primaries bt2020 \
  -colorspace bt2020nc \
  -color_trc unspecified \
  -tag:v hvc1 \
  -c:a aac -b:a 128k \
  "OUTPUT_PROXY.MP4"
```

### 14.2 Vérification QSV disponible

```bash
# Sur le NAS (dans le container)
vainfo --display drm --device /dev/dri/renderD128

# Attendu :
# VAProfileHEVCMain10 : VAEntrypointVLD (décodage)
# VAProfileHEVCMain10 : VAEntrypointEncSlice (encodage)
```

### 14.3 Monitoring thermique

```bash
# Surveiller la température du CPU pendant l'encodage
watch -n 1 'cat /sys/class/thermal/thermal_zone*/temp'

# Ou via sensors
sensors | grep -i core
```

### 14.4 Performance attendue

| Source | Résolution | Codec | Vitesse attendue |
|--------|------------|-------|------------------|
| Sony XAVC-HS | 4K 4:2:0 10-bit | HEVC | 12-15x |
| Sony XAVC-I | 4K 4:2:2 10-bit | HEVC | 8-10x |
| Canon XF-AVC | 4K 4:2:2 10-bit | H.264 | 10-12x |
| RED R3D | 4K | RAW | 5-8x (CPU decode) |
| BRAW | 4K | RAW | 6-10x (CPU decode) |

---

## Conclusion

Ce document définit l'architecture complète de la Brique 2 "Rushes Preparation" pour O-GMIT. Les points clés sont :

1. **Indépendance totale** via communication événementielle (Redis/JSON)
2. **Classification intelligente** des fichiers pour éviter les faux positifs
3. **Extraction exhaustive** des métadonnées avec gestion des conflits
4. **Organisation flexible** via templates configurables
5. **Proxy Factory optimisé** pour Intel QSV avec performance >10x

L'implémentation est découpée en 5 phases sur environ 9 semaines, avec la Proxy Factory comme composant critique.

---

*Document de référence - Version 1.0 - 6 décembre 2025*
*Généré avec Claude Code*
