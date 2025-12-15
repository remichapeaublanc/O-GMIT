# B2 PREP - Contexte Claude Code

**Version brique:** v0.5.0
**Version globale:** v12.5.0
**Statut:** DÉVELOPPEMENT (~50% complet)
**Date:** 2025-12-10
**Audit:** [AUDIT_B2_COMPLET_2025-12-10.md](docs/AUDIT_B2_COMPLET_2025-12-10.md)

---

## IDENTITÉ

**Brique 2 - Prep** : Génération de proxies et organisation des rushes pour le montage.

### Containers Docker

| Container | Image | Port | Description |
|-----------|-------|------|-------------|
| `ogmit-prep-api` | Alpine (~50MB) | 9002 | Backend FastAPI - Orchestration |
| `ogmit-prep-dash` | nginx:alpine | 8502 | Dashboard React - Interface |
| `ogmit-prep-worker-meta` | Debian+FFmpeg | - | Worker Scan + Classification + Metadata |
| `ogmit-prep-worker-proxy` | Debian+FFmpeg | - | Worker FFmpeg - Encodage proxies |

### Architecture Workers (v0.5.0)

```
┌─────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐
│   prep-api      │     │  prep-worker-meta   │     │  prep-worker-proxy  │
│   (Alpine)      │     │  (Debian+FFmpeg)    │     │  (Debian+FFmpeg)    │
│   ~50MB         │     │  ~600MB             │     │  ~600MB             │
├─────────────────┤     ├─────────────────────┤     ├─────────────────────┤
│ - REST API v2   │     │ - Scan dossiers     │     │ - ffmpeg encode     │
│ - Orchestration │     │ - Classification    │     │ - Génération proxy  │
│ - Base SQLite   │     │ - FFprobe metadata  │     │ - SIGSTOP/SIGCONT   │
│ - Pause/Kill    │     │ - Rapide (~5s/file) │     │ - Déduplication     │
└─────────────────┘     └─────────────────────┘     └─────────────────────┘
        │                        │                           │
        └────────────────────────┴───────────────────────────┘
                         Communication via API polling
```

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
├── api/src/                    # ✅ Backend FastAPI (Alpine)
├── dash/                       # ✅ Dashboard React
├── worker/src/                 # ✅ Worker Proxy FFmpeg
├── worker-meta/src/            # ✅ Worker Scan + Metadata FFprobe
├── docs/                       # ✅ Documentation B2
└── */Dockerfile                # ✅ Build containers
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

### Structure API (`prep/api/src/`) - Fichiers actifs

```
src/
├── main.py                     # Point d'entrée FastAPI (~850 lignes)
├── database.py                 # Base SQLite prep (~750 lignes)
├── pipeline.py                 # Pipeline de traitement (~190 lignes)
├── brique1_sync.py             # Synchronisation avec B1 (~390 lignes)
├── paths.py                    # Gestion chemins (~170 lignes)
├── proxy_generator.py          # Génération FFmpeg (~400 lignes)
├── config.py                   # Configuration centralisée (~250 lignes)
│
├── config/                     # Configuration locale
├── data/                       # Données runtime (prep.db)
└── mnt_data/                   # Point de montage NAS
```

### Structure Workers

```
worker/                         # Worker Proxy (FFmpeg encodage)
├── src/
│   └── worker.py               # ~855 lignes - Génération proxies + pause/kill
├── Dockerfile
└── requirements.txt

worker-meta/                    # Worker Scan + Classification + Metadata
├── src/
│   └── worker_meta.py          # ~845 lignes - Scan + FFprobe
├── Dockerfile
└── requirements.txt
```

### Structure Dashboard React (`prep/dash/src/`)

```
src/
├── App.tsx                     # Composant principal (~360 lignes)
├── types/api.ts                # Types TypeScript + helpers (~430 lignes)
├── services/api.ts             # Client API REST (~245 lignes)
├── components/
│   ├── TaskCard.tsx            # Carte tâche + boutons (~330 lignes)
│   ├── TasksList.tsx           # Liste groupée (~265 lignes)
│   ├── Sidebar.tsx             # Stats + contrôles (~245 lignes)
│   ├── StatsCards.tsx          # Cartes statistiques
│   ├── StatusBadge.tsx         # Badge statut
│   ├── StepProgress.tsx        # Progression workflow
│   ├── ProgressBar.tsx         # Barre de progression
│   ├── ActionBar.tsx           # Filtres + sync
│   ├── Header.tsx              # En-tête
│   └── LoginForm.tsx           # Login
└── contexts/
    └── ToastContext.tsx        # Notifications
```

### Flux de travail (Workflow 3 étapes)

```
User clique "Sync"    → API récupère jobs B1 VERIFIED_OK
                        → Crée tâches avec expected_files/expected_size
                        → Statut: SYNCED

User clique "Scan"    → Worker-meta scanne le dossier source
                        → Classification (VIDEO_MASTER, AUDIO, PHOTO, etc.)
                        → FFprobe pour métadonnées vidéo
                        → Envoie résultats à l'API
                        → Statut: SCANNED

User clique "Proxy"   → API met les rushes en queue (QUEUED)
                        → Worker-proxy récupère via /api/v2/proxy/queue
                        → FFmpeg encode avec support SIGSTOP/SIGCONT
                        → Statut: COMPLETED
```

---

## ENDPOINTS API v2

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/health` | GET | Health check |
| `/api/v2/tasks` | GET | Liste toutes les tâches |
| `/api/v2/tasks/{id}` | GET | Détails d'une tâche |
| `/api/v2/tasks/{id}/scan` | POST | Lance le scan + metadata |
| `/api/v2/tasks/{id}/proxy` | POST | Lance la génération proxy |
| `/api/v2/tasks/{id}/pause` | POST | Pause tâche (queue) |
| `/api/v2/tasks/{id}/resume` | POST | Reprend tâche |
| `/api/v2/tasks/{id}/archive` | POST | Archive tâche |
| `/api/v2/tasks/{id}/pause-ffmpeg` | POST | SIGSTOP FFmpeg (freeze) |
| `/api/v2/tasks/{id}/resume-ffmpeg` | POST | SIGCONT FFmpeg (reprend) |
| `/api/v2/tasks/{id}/kill` | POST | Kill tâche → ERROR |
| `/api/v2/stats` | GET | Statistiques globales |
| `/api/v2/queue/pause` | POST | Pause queue globale |
| `/api/v2/queue/resume` | POST | Resume queue globale |
| `/api/v2/worker/status` | GET | État du worker proxy |
| `/api/v2/worker/stop` | POST | Arrête le worker |
| `/api/v2/worker/allow` | POST | Autorise redémarrage |
| `/sync` | POST | Sync depuis B1 |

---

## STATUTS DES TÂCHES

```python
class TaskStatus(Enum):
    PENDING = "PENDING"              # Créée, aucune étape
    SYNCED = "SYNCED"                # Sync B1 OK, prête pour Scan
    SCANNING = "SCANNING"            # Scan + Metadata en cours
    SCANNED = "SCANNED"              # Scan terminé, prête pour Proxy
    PROXYING = "PROXYING"            # Génération proxy en cours
    PAUSED_MID_TRANSCODE = "PAUSED_MID_TRANSCODE"  # FFmpeg gelé (SIGSTOP)
    COMPLETED = "COMPLETED"          # Toutes étapes OK
    COMPLETED_WITH_ERRORS = "COMPLETED_WITH_ERRORS"
    PAUSED = "PAUSED"                # Pause queue
    ERROR = "ERROR"                  # Erreur bloquante
```

---

## CLASSIFICATION DES FICHIERS

Le worker-meta classe les fichiers en 7 catégories :

| Catégorie | Critères | Action |
|-----------|----------|--------|
| VIDEO_MASTER | Extension vidéo + résolution >= 1080p | Proxy à générer |
| VIDEO_PROXY | Extension vidéo + résolution <= 720p OU dossier SUB/ | Ignorer |
| VIDEO_UNKNOWN | Extension vidéo + résolution entre 720p et 1080p | À clarifier |
| AUDIO | .wav, .mp3, .aac, .aiff, .flac | Comptage |
| PHOTO | .jpg, .jpeg, .png, .tiff, .raw, .arw, .dng | Comptage |
| SYMBIOTE | .xml, .srt, .ale, .bim, .sidecar | Métadonnées |
| SYSTEM | .ds_store, thumbs.db, .tmp, préfixes ._ | Ignorer |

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

---

## COMMANDES DE DEBUG

```bash
# Logs API Prep
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-prep-api --tail 100"

# Logs Worker Metadata
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-prep-worker-meta --tail 100"

# Logs Worker Proxy
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-prep-worker-proxy --tail 100"

# Redémarrer tous les containers B2
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-prep-api ogmit-prep-dash ogmit-prep-worker-meta ogmit-prep-worker-proxy"

# Rebuild B2 complet
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build prep-api prep-dash prep-worker-meta prep-worker-proxy"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d prep-api prep-dash prep-worker-meta prep-worker-proxy"

# Test API
curl -s http://192.168.1.200:9002/health | python3 -m json.tool

# Liste tâches
curl -s http://192.168.1.200:9002/api/v2/tasks | python3 -m json.tool
```

---

## ÉTAT ACTUEL (Audit 2025-12-10)

| Module | État | Notes |
|--------|------|-------|
| API Backend | ✅ OK | 17 endpoints fonctionnels |
| Database | ✅ OK | Schéma complet avec migrations |
| Worker-Meta | ✅ OK | Scan + Classification + FFprobe |
| Worker-Proxy | ✅ OK | FFmpeg + SIGSTOP/SIGCONT/SIGTERM |
| Dashboard React | ✅ OK | Liste, stats, actions, pause/kill |
| Classification | ⚠️ Partiel | Config hardcodée, VIDEO_UNKNOWN vague |
| Metadata Extraction | ⚠️ Partiel | FFprobe OK, sidecars absents |
| Files Organizer | ❌ Absent | Non implémenté (différé) |
| Pipeline auto | ❌ Absent | Tout est manuel (urgent) |

### TODO Prioritaires

**P0 - URGENT:**
1. Pipeline 3 modes (Full Auto / Semi-Auto / Manuel)
2. Profils encodage FFmpeg configurables
3. Nettoyer code Legacy

**P1 - HAUTE:**
4. **Refonte Architecture DB** : Séparer prep.db en 3 bases modulaires :
   - `config.db` : Configuration utilisateur, profils FFmpeg actifs
   - `files_index.db` : Index des fichiers et proxies (historique)
   - `queue.db` : Files d'attente des tâches
5. Classification YAML (zéro hardcodage)
6. Clarifier VIDEO_UNKNOWN
7. Panneau config priorités auto
8. Patterns proxy caméra (Sony S01, Canon _L)

**P2 - MOYENNE:**
9. Tri intelligent tâches Dashboard
10. Barres progression améliorées
11. Finaliser extraction metadata + tests
12. Export rapports CSV
13. Mettre à jour documentation

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2025-12-10 | **v0.5.0** | Système pause 4 boutons, comptage granulaire, audit complet |
| 2025-12-10 | v0.4.0 | Architecture workers séparés (meta + proxy) |
| 2025-12-09 | v0.3.0 | Audit complet code vs specs (~33% complet) |
| 2025-12-06 | v0.2.0 | Proxy Factory QSV |
| 2025-12-03 | v0.1.0 | Structure initiale |

---

## CONTACT

Pour les questions spécifiques à B2 Prep :
- Ce fichier pour le contexte
- `/Volumes/O-GMIT_Server/CLAUDE.md` pour les règles globales
- `docs/AUDIT_B2_COMPLET_2025-12-10.md` pour l'audit détaillé
