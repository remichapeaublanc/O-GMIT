# B2 PREP - Contexte Claude Code

**Version brique:** v0.3.0
**Version globale:** v12.5.0
**Statut:** DÉVELOPPEMENT (~33% complet)
**Date:** 2025-12-09
**Audit:** [AUDIT_BRIQUE2_CODE_VS_SPECS_2025-12-09.md](docs/AUDIT_BRIQUE2_CODE_VS_SPECS_2025-12-09.md)

---

## IDENTITÉ

**Brique 2 - Prep** : Génération de proxies et organisation des rushes pour le montage.

### Containers Docker

| Container | Port | Description |
|-----------|------|-------------|
| `ogmit-prep-api` | 9002 | Backend FastAPI - Orchestration |
| `ogmit-prep-dash` | 8502 | Dashboard React - Interface |
| `ogmit-prep-worker` | - | Worker FFmpeg - Encodage (interne) |

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 B2 PREP - OÙ ÉDITER LES FICHIERS                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ✅ ÉDITER ICI : /Volumes/O-GMIT_Server/prep/                           │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/prep/            │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur NAS : /Volumes/O-GMIT_Server/prep/                       │
│  2. Tester : docker restart ogmit-prep-api                              │
│  3. Sync vers Mac : rsync NAS → Mac local                               │
│  4. Git push depuis Mac local                                           │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## PÉRIMÈTRE STRICT

### Ce que cette brique PEUT modifier

```
/Volumes/O-GMIT_Server/prep/
├── api/src/                    # ✅ Backend FastAPI
├── dash/                       # ✅ Dashboard Streamlit
├── worker/                     # ✅ Worker FFmpeg
└── Dockerfile                  # ✅ Build container
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/O-GMIT_Server/backup/         # Brique 1
❌ /Volumes/O-GMIT_Server/notes/          # Brique 3
❌ /Volumes/O-GMIT_Server/edit/           # Brique 4
❌ /Volumes/O-GMIT_Server/hub/            # Brique 0
❌ /Volumes/O-GMIT_Server/shared/config/  # Sauf prep: dans settings.yaml
```

---

## ARCHITECTURE INTERNE

### Structure API (`prep/api/src/`)

```
src/
├── main.py                     # Point d'entrée FastAPI (21154 lignes)
├── database.py                 # Base SQLite prep (39741 lignes)
├── pipeline.py                 # Pipeline de traitement (21351 lignes)
├── brique1_sync.py             # Synchronisation avec B1 (8142 lignes)
├── paths.py                    # Gestion chemins (3962 lignes)
│
├── filter_rules.py             # Règles de filtrage rushes (13898 lignes)
├── metadata_extractor.py       # Extraction metadata FFprobe (19917 lignes)
├── organizer.py                # Organisation structure rushes (8962 lignes)
│
├── proxy_factory.py            # Orchestration proxies (11469 lignes)
├── proxy_generator.py          # Génération FFmpeg (13353 lignes)
├── deep_hash.py                # Hash complet fichiers (6629 lignes)
│
├── dashboard.py                # Dashboard Streamlit (10805 lignes)
│
├── config/                     # Configuration locale
├── data/                       # Données runtime
└── mnt_data/                   # Point de montage NAS
```

### Structure Worker (`prep/worker/`)

```
worker/
├── src/
│   └── ...                     # Worker FFmpeg
├── Dockerfile                  # Container avec FFmpeg + QSV
└── requirements.txt
```

---

## FONCTIONNALITÉS

### 1. Rush Detection (filter_rules.py)

Distingue les vrais rushes des fichiers système/metadata.

| Type fichier | Critères "rush vidéo" | Action |
|--------------|----------------------|--------|
| `.MP4/.MOV/.MXF` | >100 Mo ET durée >5s | Rush → proxy + symlink |
| `.MP4/.MOV` | <100 Mo OU durée <5s | Vérifier (clip court?) |
| `.JPG/.ARW/.DNG` | Photo | Copie sans proxy |
| `.XML/.BIM/.THM` | Metadata | Ignorer |
| `.DS_Store/._*` | Système | Ignorer toujours |

### 2. Proxy Factory (proxy_factory.py, proxy_generator.py)

Génération de proxies 720p HEVC 10-bit via Intel QuickSync.

```bash
# Commande FFmpeg référence
ffmpeg -y -hide_banner \
  -init_hw_device qsv=hw:/dev/dri/renderD128 \
  -filter_hw_device hw \
  -hwaccel qsv \
  -hwaccel_output_format qsv \
  -i "INPUT.MXF" \
  -vf "vpp_qsv=w=1280:h=720:format=p010le" \
  -c:v hevc_qsv \
  -profile:v main10 \
  -global_quality 25 \
  -tag:v hvc1 \
  -c:a aac -b:a 128k \
  "OUTPUT_proxy.mp4"
```

**Caractéristiques proxy :**
- Résolution : 1280x720
- Codec : HEVC Main10 (10-bit)
- Qualité : CQP 25 (visuellement lossless pour proxy)
- Audio : AAC 128kbps
- Tag : hvc1 (compatibilité Apple)
- Performance cible : >15x temps réel

### 3. Organization (organizer.py)

Structure propre pour le montage via symlinks.

```
/volume1/EDIT/PROJECT/
├── DAY_01/
│   ├── REMI_FX3/
│   │   ├── 001.MP4 → symlink vers original
│   │   └── 001_proxy.mp4
│   └── SANDRO_R4D/
│       └── ...
└── DAY_02/
    └── ...
```

---

## COMMUNICATION AVEC B1 BACKUP

### Dépendance explicite

B2 Prep **consomme** les données de B1 Backup :

```yaml
# settings.yaml
prep:
  backup_api:
    url: "http://ogmit-backup-api:9001"
    timeout_seconds: 10
```

### Données consommées de B1

| Ressource | Chemin | Usage |
|-----------|--------|-------|
| `files_index.db` | shared/data/ | Index fichiers transférés |
| `tasks.json` | shared/data/ | État jobs pour sync |
| Rushes originaux | mnt_data/PROJECT/RUSHES/ | Source pour proxies |

### Synchronisation (brique1_sync.py)

```python
# Récupère les jobs VERIFIED_OK de B1 pour traitement
response = httpx.get(
    "http://ogmit-backup-api:9001/api/jobs",
    params={"status": "VERIFIED_OK"}
)
```

---

## ENDPOINTS API

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/health` | GET | Health check |
| `/api/jobs` | GET | Liste jobs prep |
| `/api/jobs/sync` | POST | Sync avec B1 |
| `/api/proxy/queue` | POST | Ajouter fichiers à encoder |
| `/api/proxy/status` | GET | État file d'attente |
| `/api/organize` | POST | Organiser structure rushes |

---

## CONFIGURATION

### settings.yaml (section prep)

```yaml
prep:
  proxy_root: "/app/mnt_data/Proxies"

  ffmpeg:
    hwaccel: "qsv"           # qsv, cuda, ou cpu
    resolution: "1280x720"
    codec: "hevc_qsv"
    quality: 25
    container: "mov"
    suffix: "_Proxy"

  default_priority: 1        # 0=URGENT, 1=FIFO, 2=BATCH

  backup_api:
    url: "http://ogmit-backup-api:9001"
    timeout_seconds: 10
```

---

## COMMANDES DE DEBUG

```bash
# Logs API Prep
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-prep-api --tail 100"

# Logs Worker
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-prep-worker --tail 100"

# Redémarrer
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-prep-api ogmit-prep-worker"

# Test API
curl -s http://192.168.1.200:9002/api/health | python3 -m json.tool
```

---

## ÉTAT ACTUEL (Audit 2025-12-09)

| Module | État | Notes |
|--------|------|-------|
| Rush Detector | ⚠️ Partiel | 2 catégories au lieu de 7, patterns caméra absents |
| Metadata Extractor | ⚠️ Partiel | FFprobe seul, sidecars Sony/Canon absents |
| Files Organizer | ❌ Absent | Non implémenté (symlinks, templates) |
| Proxy Factory | ✅ OK | Fonctionne avec libx264 (QSV préparé) |
| Database | ⚠️ Partiel | ~20 colonnes sur 40+ spécifiées |
| Dashboard React | ✅ OK | Liste tâches, stats, actions manuelles |
| Pipeline auto | ❌ Absent | Tout est manuel (boutons) |

### TODO Prioritaires

1. **P1** : Corriger mismatch types API/Frontend
2. **P1** : Ajouter patterns proxy caméra (Sony S01, Canon _L, DJI _S)
3. **P1** : Extraction color_primaries/transfer
4. **P1** : Activer HEVC QSV en production
5. **P2** : Implémenter Files Organizer complet (symlinks)
6. **P2** : Parser Sony XML sidecar

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2025-12-09 | v0.3.0 | Audit complet code vs specs (~33% complet) |
| 2025-12-06 | v0.2.0 | Proxy Factory QSV |
| 2025-12-03 | v0.1.0 | Structure initiale |

---

## CONTACT

Pour les questions spécifiques à B2 Prep :
- Ce fichier pour le contexte
- `/Volumes/O-GMIT_Server/CLAUDE.md` pour les règles globales
- `docs/architecture/ARCHITECTURE_GLOBALE_O-GMIT.md` pour l'architecture
