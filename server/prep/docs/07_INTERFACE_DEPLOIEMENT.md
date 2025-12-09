# Interface, Integration et Deploiement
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
