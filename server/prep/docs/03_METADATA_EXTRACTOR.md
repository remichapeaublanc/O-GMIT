# Module 2 : Metadata Extractor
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

