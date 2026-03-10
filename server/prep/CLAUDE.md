# B2 PREP - Contexte Claude Code

**Version brique:** v5.0.0
**Version globale:** v14.0.0
**Statut:** PRODUCTION
**Date:** 2026-01-14
**Audit:** [AUDIT_B2_CORRECTIONS_2025-12-31.md](docs/audits/AUDIT_B2_CORRECTIONS_2025-12-31.md)

---

## IDENTITÉ

**Brique 2 - Prep** : Génération de proxies et organisation des rushes pour le montage.

### Containers Docker

| Container | Image | Port | Description |
|-----------|-------|------|-------------|
| `ogmit-prep-api` | Alpine (~50MB) | 9002 | Backend FastAPI - API v4 |
| `ogmit-prep-dash` | nginx:alpine | 8502 | Dashboard React |
| `ogmit-prep-worker-meta-1` | Debian+FFmpeg | - | Worker Scan #1 + Classification |
| `ogmit-prep-worker-meta-2` | Debian+FFmpeg | - | Worker Scan #2 (redondance) |
| `ogmit-prep-worker-1` | Debian+FFmpeg | - | Worker Proxy #1 (Mixte - ANY) |
| `ogmit-prep-worker-2` | Debian+FFmpeg | - | Worker Proxy #2 (GPU only) |
| `ogmit-prep-worker-3` | Debian+FFmpeg | - | Worker Proxy #3 (désactivé) |

### Architecture v4 (Multi-Workers + Priorités)

```
┌─────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐
│   prep-api      │     │  prep-worker-meta   │     │  prep-worker-1/2    │
│   (Alpine)      │     │  (Debian+FFmpeg)    │     │  (Debian+FFmpeg)    │
│   ~50MB         │     │  ~600MB             │     │  ~600MB             │
├─────────────────┤     ├─────────────────────┤     ├─────────────────────┤
│ - API v4 REST   │     │ - Scan dossiers     │     │ - ffmpeg encode     │
│ - 3 bases SQLite│     │ - Classification    │     │ - Génération proxy  │
│ - Orchestrateur │     │ - FFprobe metadata  │     │ - Cascade fallback  │
│ - Auth tokens   │     │ - Priorité v4.1     │     │ - Déduplication     │
└─────────────────┘     └─────────────────────┘     └─────────────────────┘
        │                        │                           │
        └────────────────────────┴───────────────────────────┘
                    Communication via API polling + Priorités
```

### Configuration Workers v4.1 (Orico CF56 Pro - Intel i5-1240P)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                ARCHITECTURE 2-WORKERS OPTIMISÉE                         │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Worker 1 (Mixte)              Worker 2 (GPU)              Worker 3    │
│  ─────────────────             ───────────────             ────────    │
│  Cores: 0-13                   Cores: 14-15                DÉSACTIVÉ   │
│  Pipeline: ANY                 Pipeline: GPU                           │
│  Stratégie: Cascade            Stratégie: Cascade                      │
│    GPU_FULL → HYBRID             GPU_FULL → HYBRID                     │
│    → CPU_ULTRAFAST               → CPU_ULTRAFAST                       │
│                                                                         │
│  PARAMÈTRES FFmpeg (tous workers):                                      │
│  ─────────────────────────────────                                      │
│  • Codec: hevc_vaapi (HEVC 10-bit)                                      │
│  • Résolution: 1920x1080                                                │
│  • Qualité: global_quality 20                                           │
│  • GOP: 60 (optimisé pour proxies)                                      │
│  • Mode: low_power=1                                                    │
│  • Profil: main10 (préserve S-Log3/S-Gamut3)                            │
│                                                                         │
│  VITESSES MESURÉES (benchmark v4.1 - 2026-01-11):                       │
│  ─────────────────────────────────────────────────                      │
│  • GPU seul: ~3.8x temps réel                                           │
│  • HYBRID seul: ~2.25x temps réel                                       │
│  • 2 workers parallèles: ~2.33x (avec priorités v4.1)                   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Système de Priorités v4.1

Le système de priorités garantit que les tâches importantes sont traitées en premier,
à TOUTES les étapes du pipeline (scan ET proxy).

```
PRIORITÉS (calculated_priority):
  5 = Critique (traitement immédiat)
  4 = Haute
  3 = Normale (défaut opérateur)
  2 = Basse (défaut guest)
  1 = Très basse
  0 = En pause (exclue du traitement)

POINTS DE TRI PAR PRIORITÉ:
  1. Orchestrateur FULL_AUTO (READY → SCANNING)     ✅ v4.1
  2. API /scan/queue (liste pour worker-meta)       ✅ v4.1
  3. API /scan/workers/{id}/claim (claim atomique)  ✅ v4.1
  4. API /workers/{id}/claim (claim proxy)          ✅ v4.0
```

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 B2 PREP - OÙ ÉDITER LES FICHIERS                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ✅ ÉDITER ICI : /Volumes/appdata/o-gmit/prep/                           │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/prep/            │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur NAS : /Volumes/appdata/o-gmit/prep/                       │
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
/Volumes/appdata/o-gmit/prep/
├── api/src/                    # ✅ Backend FastAPI (Alpine)
├── dash/src/                   # ✅ Dashboard React
├── worker/src/                 # ✅ Workers Proxy FFmpeg (1-3)
├── worker-meta/src/            # ✅ Worker Scan + Metadata FFprobe
├── docs/                       # ✅ Documentation B2
└── */Dockerfile                # ✅ Build containers
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/appdata/o-gmit/backup/         # Brique 1
❌ /Volumes/appdata/o-gmit/notes/          # Brique 3
❌ /Volumes/appdata/o-gmit/edit/           # Brique 4
❌ /Volumes/appdata/o-gmit/hub/            # Brique 0
❌ /Volumes/appdata/o-gmit/shared/config/  # Sauf prep: dans settings.yaml
```

### RÈGLE CRITIQUE : USER SHARES UNIQUEMENT (Unraid)

```
┌─────────────────────────────────────────────────────────────────────────┐
│            ⚠️  CHEMINS DE DONNÉES - TOUJOURS USER SHARES  ⚠️             │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  B2 Prep manipule des chemins de données (rushes, proxies).             │
│  TOUJOURS utiliser les user shares, JAMAIS les pools directement.       │
│                                                                         │
│  ✅ UTILISER :                                                          │
│  • /mnt/user/DATA/         → Montage Docker: /app/mnt_data              │
│  • /mnt/user/SSD_DATA/     → Si besoin spécifique SSD                   │
│  • /mnt/user/HDD_DATA/     → Si besoin spécifique HDD                   │
│                                                                         │
│  ❌ JAMAIS :                                                            │
│  • /mnt/cache/DATA/        → Crée des split folders !                   │
│  • /mnt/archive/DATA/      → Crée des split folders !                   │
│                                                                         │
│  POURQUOI : Écrire directement sur les pools (cache/archive) crée       │
│  des "split folders" qui peuvent causer des erreurs ENOSPC même         │
│  avec 17TB d'espace libre. Laisser Unraid/shfs gérer la répartition.    │
│                                                                         │
│  NE JAMAIS MODIFIER la configuration des shares Unraid.                 │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## ARCHITECTURE INTERNE v3

### Bases de données (3 fichiers SQLite séparés)

```
/shared/data/
├── prep_tasks.db      # Tâches importées depuis B1 + historique
├── prep_queues.db     # Files d'attente + état workers + config + profils FFmpeg
└── prep_files.db      # Index fichiers + métadonnées + proxies + cache déduplication
```

### Structure API (`prep/api/src/`)

```
src/
├── main.py                     # Point d'entrée FastAPI + auth endpoints
├── api_v3.py                   # Router API v3 (~1900 lignes)
├── orchestrator_v3.py          # Pipeline automatique (~330 lignes)
├── organizer_service.py        # Organisation photos/sons (duplication)
├── brique1_sync_v3.py          # Synchronisation avec B1
├── config.py                   # Configuration centralisée
├── auth.py                     # Authentification par token (partagé B1)
│
├── db/                         # Modules base de données v3
│   ├── __init__.py             # DatabaseManager unifié
│   ├── models.py               # Dataclasses + Enums
│   ├── prep_tasks.py           # PrepTasksDB class
│   ├── prep_queues.py          # PrepQueuesDB class
│   └── prep_files.py           # PrepFilesDB class
│
└── mnt_data/                   # Point de montage NAS
```

### Structure Dashboard React (`prep/dash/src/`)

```
src/
├── App.tsx                     # Composant principal (~550 lignes)
├── types/api.ts                # Types TypeScript (~470 lignes)
├── services/api.ts             # Client API REST (~750 lignes)
├── components/
│   ├── SmartSorter.tsx         # Liste intelligente groupée (~500 lignes)
│   ├── TaskCard.tsx            # Carte tâche + boutons
│   ├── WorkersPanel.tsx        # Panel multi-workers
│   ├── Sidebar.tsx             # Stats + contrôles
│   ├── LoginForm.tsx           # Authentification
│   └── ...
└── contexts/
    └── ToastContext.tsx        # Notifications
```

---

## AUTHENTIFICATION

### Système de tokens (partagé avec B1)

```yaml
# Le même fichier tokens.yaml est utilisé par B1 et B2
# Monté en lecture seule depuis B1:
# ./backup/api/tokens.yaml:/app/tokens.yaml:ro
```

### Rôles et permissions B2

| Rôle | Accès Dashboard | Créer tâches | Supprimer | Kill FFmpeg | Reset DB |
|------|-----------------|--------------|-----------|-------------|----------|
| admin | ✅ | ✅ | ✅ | ✅ | ✅ |
| team | ✅ | ✅ | ❌ | ❌ | ❌ |
| operator | ✅ | ✅ | ❌ | ❌ | ❌ |
| guest | ❌ | ❌ | ❌ | ❌ | ❌ |

### Routes protégées

| Type | Description | Exemple |
|------|-------------|---------|
| PUBLIC | Monitoring | `/health`, `/api/stats` |
| SEMI-PUBLIC | Workers internes | `/workers/*/claim`, `/scan/queue` |
| PROTÉGÉ | Dashboard (token requis) | `/api/tasks`, `/api/config` |
| ADMIN | Actions destructives | `DELETE /tasks/*`, `/debug/reset` |

---

## PIPELINE (3 Modes)

### Modes disponibles

| Mode | Auto-sync B1 | Auto-scan | Auto-proxy | Usage |
|------|--------------|-----------|------------|-------|
| MANUAL | ❌ | ❌ | ❌ | Contrôle total |
| **SEMI_AUTO** | ✅ | ❌ | ✅ | **Recommandé** |
| FULL_AUTO | ✅ | ✅ | ✅ | Non supervisé |

### Workflow SEMI_AUTO (défaut)

```
1. [AUTO] Sync B1 → Tâches créées (READY)
2. [USER] Clique "Traiter" → Scan démarre (SCANNING)
3. [AUTO] Worker-meta scanne → (SCANNED)
4. [AUTO] Organisation photos → PHOTOS/, sons → SOUNDS/
5. [AUTO] Queue proxy vidéo → (QUEUED)
6. [AUTO] Worker claim → (PROXYING)
7. [AUTO] Proxies générés → (DONE)
```

### Dossiers de sortie (structure miroir)

```
/PROJECT/
├── RUSHES/     # Source de vérité (B1)
├── PROXIES/    # Proxies vidéo générés
├── PHOTOS/     # Photos dupliquées (structure miroir)
└── SOUNDS/     # Sons dupliqués (structure miroir)
```

---

## STATUTS DES TÂCHES (v3)

```python
class TaskStatus(Enum):
    READY = "READY"                    # Prête pour scan
    SCANNING = "SCANNING"              # Scan en cours
    SCANNED = "SCANNED"                # Scan terminé
    QUEUED = "QUEUED"                  # En queue proxy
    PROXYING = "PROXYING"              # Génération en cours
    PAUSED = "PAUSED"                  # Pause utilisateur
    PAUSED_MID_TRANSCODE = "PAUSED_MID_TRANSCODE"  # FFmpeg gelé (SIGSTOP)
    DONE = "DONE"                      # Terminé OK
    DONE_WITH_ERRORS = "DONE_WITH_ERRORS"  # Terminé avec erreurs partielles
    ERROR = "ERROR"                    # Erreur bloquante
```

---

## ENDPOINTS API v3

### Tâches (`/api/tasks`)
| Endpoint | Méthode | Auth | Description |
|----------|---------|------|-------------|
| `/api/tasks` | GET | Token | Liste les tâches |
| `/api/tasks/{id}` | GET | Token | Détails d'une tâche |
| `/api/tasks` | POST | Token | Crée une tâche |
| `/api/tasks/{id}/scan` | POST | Token | Démarre le scan |
| `/api/tasks/{id}/queue` | POST | Token | Met en queue proxy |
| `/api/tasks/{id}/process` | POST | Token | Traitement complet (SEMI_AUTO) |
| `/api/tasks/{id}/pause` | POST | Token | Pause tâche |
| `/api/tasks/{id}/resume` | POST | Token | Reprend tâche |
| `/api/tasks/{id}/pause-ffmpeg` | POST | Token | SIGSTOP FFmpeg |
| `/api/tasks/{id}/resume-ffmpeg` | POST | Token | SIGCONT FFmpeg |
| `/api/tasks/{id}/kill-ffmpeg` | POST | **Admin** | Kill FFmpeg |
| `/api/tasks/{id}` | DELETE | **Admin** | Supprime tâche |
| `/api/tasks/{id}/organization` | GET | Token | Statut organisation photos/sons |
| `/api/tasks/{id}/organize` | POST | Token | Déclenche organisation manuelle |

### Workers (`/api/workers`)
| Endpoint | Méthode | Auth | Description |
|----------|---------|------|-------------|
| `/api/workers` | GET | Token | Liste workers |
| `/api/workers/{id}/claim` | POST | - | Claim tâche (worker) |
| `/api/workers/{id}/release` | POST | - | Libère tâche (worker) |
| `/api/workers/{id}/heartbeat` | POST | - | Heartbeat (worker) |
| `/api/workers/active-count` | POST | Token | Définit nb workers actifs |

### Configuration (`/api/config`, `/api/pipeline`)
| Endpoint | Méthode | Auth | Description |
|----------|---------|------|-------------|
| `/api/config` | GET | Opt. | Configuration globale |
| `/api/pipeline/mode` | GET/POST | Token | Mode pipeline |
| `/api/profiles` | GET | Opt. | Profils FFmpeg |
| `/api/sync/now` | POST | Token | Sync B1 immédiate |

### Auth (`/api/auth`)
| Endpoint | Méthode | Auth | Description |
|----------|---------|------|-------------|
| `/api/auth/validate` | GET | Token | Valide token |
| `/api/auth/reload` | POST | Admin | Recharge tokens |

---

## CLASSIFICATION DES FICHIERS

Le worker-meta classe les fichiers en 7 catégories (config: `file_categories.yaml`) :

| Catégorie | Critères | Action |
|-----------|----------|--------|
| VIDEO_MASTER | Extension vidéo + résolution >= 1080p | Proxy → PROXIES/ |
| CAMERA_PROXY | Proxy créé par la caméra (ex: SUB/ Sony) | Ignorer |
| VIDEO_UNKNOWN | Extension vidéo + résolution ambiguë | À clarifier |
| AUDIO | .wav, .mp3, .aac, .aiff, .flac | Copie → SOUNDS/ |
| PHOTO | .jpg, .jpeg, .png, .tiff, .raw, .arw, .dng | Copie → PHOTOS/ |
| SYMBIOTE | .xml, .srt, .ale, .bim, .sidecar | Métadonnées |
| SYSTEM | .ds_store, thumbs.db, .tmp | Ignorer |

---

## EXTRACTION TIMECODE (v4.2.1)

Le worker-meta extrait les timecodes depuis **deux sources indépendantes** et les stocke
séparément dans la base de données. Cette double extraction permet une synchronisation
optimale des rushes pour B4 Edit.

### Hiérarchie des timecodes (priorité décroissante)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    SOURCES DE TIMECODE (v4.2.1)                         │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  1. TIMECODE LTC AUDIO (Priorité HAUTE)                                │
│     ─────────────────────────────────                                   │
│     • Signal LTC (Linear Time Code) encodé sur une piste audio          │
│     • Standard broadcast universel, très fiable                         │
│     • Survit aux transcodages                                           │
│     • Champ DB: timecode_ltc                                            │
│                                                                         │
│  2. TIMECODE MÉTADONNÉES (Priorité MOYENNE)                             │
│     ───────────────────────────────────                                 │
│     • Extrait des métadonnées FFprobe (rtmd Sony, format_tags)          │
│     • Dépend de la caméra et du format                                  │
│     • Peut être corrompu ou absent                                      │
│     • Champ DB: timecode_metadata                                       │
│                                                                         │
│  3. DATE DE CRÉATION (Fallback)                                         │
│     ──────────────────────────────                                      │
│     • Timestamp de création du fichier                                  │
│     • Utilisé uniquement si aucun timecode disponible                   │
│     • Moins précis (pas de frame)                                       │
│     • Champ DB: datetime_recorded, file_created_at                      │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Champs de la base de données (prep_files.db)

| Champ | Type | Description |
|-------|------|-------------|
| `timecode_start` | TEXT | **Timecode actif** (LTC si dispo, sinon metadata) |
| `timecode_end` | TEXT | Calculé depuis start + duration |
| `timecode_source` | TEXT | Source du timecode actif: `ltc_audio`, `metadata`, `bwf` |
| `timecode_metadata` | TEXT | Timecode depuis métadonnées FFprobe |
| `timecode_ltc` | TEXT | Timecode depuis audio LTC |
| `datetime_recorded` | TEXT | Date/heure d'enregistrement ISO |

### Configuration LTC (file_categories.yaml)

```yaml
ltc_extraction:
  enabled: true                      # Activer extraction LTC
  priority_over_metadata: true       # LTC prioritaire sur métadonnées
  duration_seconds: 3.0              # Durée audio à analyser
  channels_to_check: ["left", "right"]  # Canaux à tester
  sample_rate: 48000                 # Sample rate décodage
  min_confidence_frames: 2           # Frames LTC min pour valider
```

### Dépendances worker-meta

- **libltc** : Bibliothèque C pour décodage signal LTC (installée dans Docker)
- **PyAV** : Extraction audio rapide via bindings FFmpeg
- **numpy** : Manipulation des buffers audio

---

## COMMANDES DE DEBUG

```bash
# Logs API Prep
ssh unraid "docker logs ogmit-prep-api --tail 100"

# Logs Workers Proxy
ssh unraid "docker logs ogmit-prep-worker-1 --tail 100"

# Logs Worker Metadata
ssh unraid "docker logs ogmit-prep-worker-meta --tail 100"

# Redémarrer tous les containers B2
ssh unraid "docker restart ogmit-prep-api ogmit-prep-dash ogmit-prep-worker-meta ogmit-prep-worker-1"

# ⚠️ IMPORTANT: Tous les endpoints /api/* nécessitent un token !
# Lire le token depuis: /Volumes/appdata/o-gmit/shared/config/tokens.yaml

# Health check (public, sans auth)
# Local: 192.168.1.100 | Terrain: 192.168.1.100
curl -s http://192.168.1.100:9002/health | python3 -m json.tool

# Test API avec token (OBLIGATOIRE pour /api/*)
curl -s -H "X-API-Token: demo_admin_xxx" http://192.168.1.100:9002/api/tasks | python3 -m json.tool
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2026-01-13 | **v4.2.3** | **VFR Framerate Fix** - Utilisation de `avg_frame_rate` au lieu de `r_frame_rate` pour des framerates précis sur vidéos VFR (téléphones). |
| 2026-01-12 | **v4.2.2** | **LTC Channel Tracking** - Stockage du canal contenant le LTC (`ltc_channel`). Permet à B4 Edit de générer des pistes audio mono en excluant le canal LTC. |
| 2026-01-12 | **v4.2.1** | **Dual Timecode Storage** - Stockage séparé timecode métadonnées ET LTC audio. Extraction PyAV/libltc. Priorité LTC configurable. |
| 2026-01-11 | **v4.1.0** | **Priorités worker-meta** - Tri par `calculated_priority` dans orchestrator + API scan/queue |
| 2026-01-11 | **v4.0.0** | **Worker Strategy v4.0** - Architecture 2-workers (HYBRID + GPU_FULL), cascade fallback, heartbeat fix, benchmark GPU |
| 2025-12-31 | **v3.3.0** | **AUDIT COMPLET** - 11 corrections (P0/P1/P2): robustesse workers, memory leaks React, accessibilité |
| 2025-12-28 | v3.2.2 | DEEP ANALYSIS - Debug endpoint gate (env var), archivage code legacy vers docs/ |
| 2025-12-28 | v3.2.1 | P1+P2 améliorations: QSV/timeout configurables, version centralisée, .env.example |
| 2025-12-28 | v3.2.0 | Organisation photos/sons (duplication vers PHOTOS/ et SOUNDS/) |
| 2025-12-15 | v3.1.0 | Authentification token (identique B1), routes admin protégées |
| 2025-12-15 | v3.0.0 | Architecture v3 (3 bases SQLite), multi-workers, pipeline 3 modes |
| 2025-12-13 | v2.5.0 | Tests parallélisation workers |
| 2025-12-12 | v2.0.0 | Dashboard React, API v2 |
| 2025-12-10 | v0.5.0 | Système pause 4 boutons |
| 2025-12-06 | v0.2.0 | Proxy Factory QSV |
| 2025-12-03 | v0.1.0 | Structure initiale |

---

## DOCUMENTS DE RÉFÉRENCE

| Document | Description |
|----------|-------------|
| `docs/BENCHMARK_GPU_2026-01-08.md` | **Benchmark GPU encoding v4.0/v4.1** - Tests multi-codecs, parallélisation, priorités (2.33x validé) |
| `docs/audits/AUDIT_B2_CORRECTIONS_2025-12-31.md` | **Audit v3.3.0 - 11 corrections** |
| `docs/AUDIT_B2_FINAL_2025-12-15.md` | Audit de référence v3.0 |
| `docs/SPEC_WORKERS_ARCHITECTURE_v1.md` | Architecture multi-workers |
| `docs/SPECS_PROXY_PREMIERE_PRO.md` | Règles proxies Premiere Pro |
| `docs/SPECS_FFPROBE_METADATA.md` | Extraction métadonnées |
| `docs/SPECS_FILTRAGE_RUSHES.md` | Règles de filtrage |
| `docs/TODO_FUTURES_AMELIORATIONS.md` | Améliorations futures |

---

## TODO DÉVELOPPEMENT

### Implémenté ✅
- [x] Support BRAW (Blackmagic) - `.braw` accepté comme VIDEO_MASTER

### À faire
- [ ] Preview proxies dans dashboard - Métadonnées existent, zéro lecteur vidéo/thumbnails
- [ ] Export rapport de production - Zéro code (prévu dans TODO_FUTURES_AMELIORATIONS.md)
- [ ] Parser XML sidecars Sony (color_space) - FFprobe ne retourne pas color_space/color_transfer pour Sony FX3, mais les infos sont dans les fichiers XML sidecar (A0001M01.XML) : `CaptureGammaEquation`, `CaptureColorPrimaries`

### Partiellement fait
- [~] Profils FFmpeg via UI (50%) - Lecture/sélection OK (ProfileSelector.tsx). Manque: création/édition (pas d'endpoint POST/PUT)
- [~] Stats temps traitement (40%) - `generation_duration_ms` stocké. Manque: agrégation (moyenne, min/max)

### Quick wins prioritaires
| Item | Effort | Fichier |
|------|--------|---------|
| Export CSV rapport | ~2h | api/src/api_v3.py → GET /api/tasks/export |
| Création profils API | ~4h | api/src/api_v3.py → POST /api/profiles |
| Formulaire profils UI | ~4h | dash/src/components/ProfileEditor.tsx (nouveau) |

---

## CONTACT

Pour les questions spécifiques à B2 Prep :
- Ce fichier pour le contexte
- `/Volumes/appdata/o-gmit/CLAUDE.md` pour les règles globales
