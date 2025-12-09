# Module 1 : Rush Detector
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

