# Module 4 : Proxy Factory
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

