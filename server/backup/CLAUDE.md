# B1 BACKUP - Contexte Claude Code

**Version brique:** v1.9.3
**Version globale:** v13.1.0
**Statut:** PRODUCTION (Audit 2026-01-11 - Score 9.0/10)
**Date:** 2026-01-11

---

## IDENTITÉ

**Brique 1 - Backup** : Ingest sécurisé des cartes mémoire avec vérification d'intégrité.

### Containers Docker

| Container | Port | Description |
|-----------|------|-------------|
| `ogmit-backup-api` | 9001 | Backend FastAPI - Cerveau |
| `ogmit-backup-dash` | 8501 | Dashboard React - Interface admin |
| `ogmit-backup-pwa` | 8010 | PWA - Agent web mobile |

### Agent externe (non Docker)

| Composant | Emplacement | Description |
|-----------|-------------|-------------|
| Agent macOS | Mac local | Transfert rsync natif (~200 Mo/s) |

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 B1 BACKUP - OÙ ÉDITER LES FICHIERS                      │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  API + DASH + PWA                                                       │
│  ════════════════                                                       │
│  ✅ ÉDITER ICI : /Volumes/appdata/o-gmit/backup/                         │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/backup/          │
│                                                                         │
│  AGENT MACOS (EXCEPTION)                                                │
│  ═══════════════════════                                                │
│  ✅ ÉDITER ICI : /Users/.../O-GMIT_Master/agent/                        │
│  ❌ NE JAMAIS ÉDITER : /Volumes/appdata/o-gmit/backup/agent/             │
│     (c'est une COPIE de sauvegarde)                                     │
│                                                                         │
│  WORKFLOW :                                                             │
│  • Code serveur : Éditer NAS → Tester → Sync vers Mac → Git push        │
│  • Agent macOS : Éditer Mac → Tester → Sync vers NAS → Git push         │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## PÉRIMÈTRE STRICT

### Ce que cette brique PEUT modifier

```
/Volumes/appdata/o-gmit/backup/
├── api/                        # ✅ Backend FastAPI
│   ├── src/                    # Code Python
│   ├── tests/                  # Tests unitaires
│   ├── tokens.yaml             # Tokens API
│   ├── requirements.txt        # Dépendances Python
│   └── Dockerfile              # Build container
├── dash/                       # ✅ Dashboard React
│   ├── src/                    # Code TypeScript/React
│   ├── public/                 # Assets statiques
│   ├── package.json            # Dépendances npm
│   └── Dockerfile              # Build container
└── pwa/                        # ✅ PWA Agent Web
    ├── js/                     # JavaScript vanilla
    ├── css/                    # Styles
    ├── index.html              # Point d'entrée
    └── nginx.conf              # Config serveur

/Volumes/appdata/o-gmit/shared/
├── data/tasks.json             # ✅ État des jobs (écriture)
├── data/files_index.db         # ✅ Index SQLite (écriture)
├── data/activity_log.json      # ✅ Journal activité (écriture)
└── data/blocked_devices.json   # ✅ Devices bloqués (écriture)
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/appdata/o-gmit/prep/          # Brique 2
❌ /Volumes/appdata/o-gmit/notes/         # Brique 3
❌ /Volumes/appdata/o-gmit/edit/          # Brique 4
❌ /Volumes/appdata/o-gmit/hub/           # Brique 0
❌ /Volumes/appdata/o-gmit/shared/config/ # Config partagée (demander avis)
❌ /Volumes/appdata/o-gmit/backup/agent/  # Copie agent (éditer sur Mac)
```

---

## ARCHITECTURE INTERNE

### Structure API (`backup/api/src/`)

```
src/
├── main.py                     # Point d'entrée FastAPI (216 lignes)
├── state.py                    # Gestion état tasks.json (1427 lignes)
├── auth.py                     # Authentification tokens
├── activity_log.py             # Journal d'activité (498 lignes)
├── progress_cache.py           # Cache progression (454 lignes)
├── sse_manager.py              # Server-Sent Events
├── transfer_scanner.py         # Scan transferts en cours
├── blocked_devices.py          # Gestion devices bloqués
│
├── routes/                     # Endpoints API
│   ├── cards.py                # /api/cards/* - Identification cartes
│   ├── jobs.py                 # /api/jobs/* - Gestion jobs
│   ├── jobs_verify.py          # /api/jobs/verify - Vérification
│   ├── uploads.py              # /api/uploads/* - Upload PWA
│   ├── admin.py                # /api/admin/* - Administration
│   ├── config.py               # /api/config/* - Configuration
│   ├── health.py               # /api/health - Health check
│   ├── sse.py                  # /api/events - SSE streaming
│   └── ...
│
├── models/                     # Modèles Pydantic
│   └── requests.py             # Schémas requêtes/réponses
│
├── card_identity.py            # Logique identification cartes (579 lignes)
├── card_registry.py            # Registre cartes (471 lignes) [LEGACY]
└── files_index.py              # Index SQLite fichiers (827 lignes)
```

### Structure Dashboard (`backup/dash/src/`)

```
src/
├── App.tsx                     # Composant principal (11247 lignes)
├── main.tsx                    # Point d'entrée React
├── index.css                   # Styles globaux
│
├── components/                 # Composants React
│   ├── JobCard.tsx             # Carte d'un job
│   ├── CreateJobForm.tsx       # Formulaire création job
│   ├── Sidebar.tsx             # Barre latérale agents/stats
│   ├── AdminPanel.tsx          # Panel administration
│   ├── HistoryPanel.tsx        # Historique jobs
│   └── ...
│
├── hooks/                      # React hooks
│   ├── useJobs.ts              # Hook gestion jobs
│   ├── useAgents.ts            # Hook gestion agents
│   └── ...
│
├── services/                   # Services API
│   └── api.ts                  # Client API
│
├── types/                      # Types TypeScript
│   └── index.ts                # Définitions types
│
└── utils/                      # Utilitaires
    └── ...
```

### Structure PWA (`backup/pwa/js/`)

```
js/
├── app.js                      # Point d'entrée (17883 lignes)
├── config.js                   # Configuration API (26359 lignes)
├── commands.js                 # Commandes agent (27302 lignes)
├── upload.js                   # Upload chunked (40022 lignes)
├── hash.js                     # Calcul hash xxHash64 (12660 lignes)
├── device.js                   # Gestion device (19889 lignes)
├── http.js                     # Client HTTP (6927 lignes)
└── ui.js                       # Interface utilisateur (18575 lignes)
```

---

## LOGIQUE MÉTIER

### Cycle de vie d'un transfert

```
1. INSERTION CARTE (Agent)
   └─ Agent détecte nouveau disque
   └─ Scan automatique (signature + manifeste)
   └─ POST /api/cards/identify
      ├─ NEW → Prêt pour transfert
      ├─ DUPLICATE → Déjà transférée (signature connue)
      ├─ DELTA → Nouveaux fichiers sur carte existante
      └─ RESUMABLE → Transfert échoué à reprendre

2. CRÉATION JOB (Dashboard)
   └─ Utilisateur saisit métadonnées (projet, cadreur, caméra, date)
   └─ POST /api/jobs/create
   └─ Job créé en status PENDING

3. TRANSFERT (Agent)
   └─ Agent macOS : rsync avec checksums
   └─ Agent PWA : upload chunked (60 Mo chunks)
   └─ Progression via SSE ou polling
   └─ Status: RUNNING

4. VÉRIFICATION (Serveur)
   └─ POST /api/jobs/verify
   └─ Comparaison hash source vs destination
   └─ Status: VERIFYING_SERVER → VERIFIED_OK ou CORRUPTED

5. INDEXATION (Finalisation)
   └─ Fichiers ajoutés à files_index.db
   └─ Job archivé dans tasks.json
   └─ Carte éjectable en sécurité
```

### Statuts des jobs

| Statut | Description | Transitions possibles |
|--------|-------------|----------------------|
| `PENDING` | Job créé, en attente | → RUNNING, CANCELLED |
| `RUNNING` | Transfert en cours | → PAUSED, VERIFYING_SERVER, FAILED, DISCONNECTED |
| `PAUSED` | En pause | → RUNNING, CANCELLED |
| `VERIFYING_SERVER` | Vérification hash | → VERIFIED_OK, CORRUPTED |
| `VERIFIED_OK` | Succès complet | (terminal) |
| `FAILED` | Échec transfert | → RUNNING (retry si carte présente) |
| `CORRUPTED` | Hash mismatch | → RUNNING (repair si carte présente) |
| `DISCONNECTED` | Agent perdu | → RUNNING (reconnexion), CANCELLED |
| `CANCELLED` | Annulé | (terminal) |

### Identification des cartes (card_identity.py)

```python
# Signature d'une carte = hash des 5 premiers fichiers + taille totale
signature = f"{total_size}_{quick_hash_first_files}"

# Résultats possibles de /api/cards/identify
{
    "result": "NEW",           # Carte jamais vue
    "result": "DUPLICATE",     # Signature déjà dans files_index
    "result": "DELTA",         # Carte connue + nouveaux fichiers
    "result": "RESUMABLE",     # Job existant non terminé
}
```

---

## ENDPOINTS API PRINCIPAUX

### Cards (Identification)

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/cards/identify` | POST | Identifier une carte (NEW/DUPLICATE/DELTA/RESUMABLE) |
| `/api/cards/scan` | POST | Lancer scan manuel d'une carte |

### Jobs (Transferts)

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/jobs` | GET | Liste tous les jobs |
| `/api/jobs/create` | POST | Créer un nouveau job |
| `/api/jobs/{id}/start` | POST | Démarrer un job PENDING |
| `/api/jobs/{id}/pause` | POST | Mettre en pause |
| `/api/jobs/{id}/resume` | POST | Reprendre |
| `/api/jobs/{id}/cancel` | POST | Annuler |
| `/api/jobs/{id}/update` | POST | Mise à jour progression |
| `/api/jobs/{id}/verify` | POST | Lancer vérification |

### Uploads (PWA)

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/uploads/init` | POST | Initialiser upload |
| `/api/uploads/chunk` | POST | Envoyer un chunk |
| `/api/uploads/complete` | POST | Finaliser upload |

### Admin

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/admin/logs` | GET | Logs récents |
| `/api/admin/state` | GET | État complet |
| `/api/health` | GET | Health check |

---

## FICHIERS DE DONNÉES

### tasks.json (État des jobs)

```json
{
  "jobs": [
    {
      "id": "job_1765283575_b7a74019",
      "status": "VERIFIED_OK",
      "progress": 100,
      "total_files": 11,
      "total_size": 34779252333,
      "transferred_size": 34779252333,
      "signature": "34779252333_d8ddf32f5fef66cc",
      "source_path": "/Volumes/CARD_NAME",
      "destination_path": "/app/mnt_data/PROJECT/RUSHES/...",
      "device_id": "device_abc123",
      "agent_type": "macos",
      "metadata": {
        "project_name": "DEMO-PROJECT",
        "operator": "REMI",
        "camera": "FX3",
        "shoot_date": "2025-12-09"
      },
      "history": [
        {"timestamp": "...", "status": "PENDING", "message": "Job created"},
        {"timestamp": "...", "status": "RUNNING", "message": "Transfer started"},
        {"timestamp": "...", "status": "VERIFIED_OK", "message": "All files verified"}
      ]
    }
  ],
  "agents": {
    "device_abc123": {
      "type": "macos",
      "last_seen": "2025-12-09T10:30:00Z",
      "status": "connected"
    }
  }
}
```

### files_index.db (SQLite)

```sql
-- Table principale
CREATE TABLE files (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    filename TEXT NOT NULL,
    size INTEGER NOT NULL,
    hash TEXT NOT NULL,
    quick_hash TEXT,
    job_id TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index pour recherche rapide
CREATE INDEX idx_hash ON files(hash);
CREATE INDEX idx_quick_hash ON files(quick_hash);
CREATE INDEX idx_path ON files(path);
```

---

## COMMANDES DE DEBUG

### Logs et état

```bash
# Logs API
ssh unraid "docker logs ogmit-backup-api --tail 100"
ssh unraid "docker logs ogmit-backup-api --tail 100 | grep -E 'ERROR|WARNING'"

# Logs Dashboard
ssh unraid "docker logs ogmit-backup-dash --tail 50"

# État tasks.json
cat /Volumes/appdata/o-gmit/shared/data/tasks.json | python3 -m json.tool | head -100

# Index SQLite
ssh nas-ogmit "sqlite3 /mnt/system/appdata/o-gmit/shared/data/files_index.db 'SELECT COUNT(*) FROM files;'"
ssh nas-ogmit "sqlite3 /mnt/system/appdata/o-gmit/shared/data/files_index.db 'SELECT * FROM files ORDER BY id DESC LIMIT 5;'"
```

### Test API

```bash
# ⚠️ IMPORTANT: Tous les endpoints /api/* nécessitent un token !
# Seul / (root) est public pour health check basique
# Lire le token depuis: /Volumes/appdata/o-gmit/shared/config/tokens.yaml

# Token admin (exemple - utiliser le vrai token de tokens.yaml)
API_TOKEN="demo_admin_xxx"

# Health check basique (public)
curl -s http://192.168.0.1:9001/ | python3 -m json.tool

# Health check complet (avec auth)
curl -s -H "X-API-Token: $API_TOKEN" http://192.168.0.1:9001/api/health | python3 -m json.tool

# Liste jobs
curl -s -H "X-API-Token: $API_TOKEN" http://192.168.0.1:9001/api/jobs | python3 -m json.tool

# État complet
curl -s -H "X-API-Token: $API_TOKEN" http://192.168.0.1:9001/api/admin/state | python3 -m json.tool
```

### Redémarrage services

```bash
# Redémarrer API seule
ssh unraid "docker restart ogmit-backup-api"

# Redémarrer toute la brique
ssh unraid "docker restart ogmit-backup-api ogmit-backup-dash ogmit-backup-pwa"

# Rebuild complet
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build backup-api backup-dash backup-pwa"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d backup-api backup-dash backup-pwa"

# Rebuild dashboard seul (après modif React)
cd /Volumes/appdata/o-gmit/backup/dash && npm run build
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build backup-dash"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d backup-dash"
```

---

## DÉPENDANCES

### Ce que B1 fournit aux autres briques

| Ressource | Consommateur | Description |
|-----------|--------------|-------------|
| `files_index.db` | B2 Prep, B4 Edit | Index des fichiers transférés |
| `tasks.json` | B0 Hub | État des jobs pour monitoring |
| Chemins rushes | B2 Prep | Dossiers destination des transferts |

### Ce que B1 consomme

| Ressource | Source | Description |
|-----------|--------|-------------|
| `settings.yaml` | shared/config | URLs, chemins, paramètres |
| `constants.yaml` | shared/config | Timeouts, limites |
| `cameras.json` | shared/config | Liste caméras |
| `operators.json` | shared/config | Liste opérateurs |

---

## CONFIGURATION (v1.8.0)

### Principes anti-hardcoding

**Aucune valeur hardcodée qui peut changer entre environnements.**

| Type | Source | Fallback autorisé |
|------|--------|-------------------|
| IP du NAS | `network.yaml` / `.env` | `192.168.1.1` (universel) |
| Ports | `network.yaml` | Oui (convention O-GMIT) |
| Noms containers | `network.yaml` | Oui (ogmit-*) |
| Chemins NAS | `.env` (obligatoire) | **NON** - Doit être explicite |
| Domaines publics | `nginx.conf` (variables) | N/A |

### Variables nginx.conf (CSP)

```nginx
# Configuration CSP centralisée
set $csp_local_ip "192.168.0.1";
set $csp_public_domain "example.com";
```

### Variables .env obligatoires (serveur)

```env
NAS_DATA_VOLUME=/volume1/O-GMIT_Data
NAS_LOCAL_IP=192.168.0.1
```

### Variables .env obligatoires (agent)

```env
API_BASE_URL=http://VOTRE_IP_NAS:9001
NAS_LOCAL_MOUNT=/Volumes/VOTRE_VOLUME_NAS
```

---

## FICHIERS CRITIQUES

| Fichier | Importance | Description |
|---------|------------|-------------|
| `api/src/state.py` | CRITIQUE | Gestion état, NE PAS CASSER |
| `api/src/card_identity.py` | CRITIQUE | Logique identification cartes |
| `api/src/files_index.py` | CRITIQUE | Index SQLite |
| `dash/src/App.tsx` | Important | Composant principal React |
| `pwa/js/upload.js` | Important | Upload chunked PWA |

---

## TESTS

### Avant toute modification

1. Vérifier que l'API répond : `curl http://192.168.0.1:9001/api/health`
2. Vérifier les jobs existants : `/api/jobs`
3. Vérifier les logs : pas d'erreurs récentes

### Après modification

1. Redémarrer le service modifié
2. Vérifier les logs : pas de nouvelles erreurs
3. Tester la fonctionnalité modifiée
4. Vérifier que les autres fonctionnalités marchent encore

---

## AUDIT REVISE v1.9.1 (2025-12-21)

### Resume (apres verification manuelle)

| Composant | Score | Lignes | Critiques Reels | Majeurs |
|-----------|-------|--------|-----------------|---------|
| API FastAPI | 8.5/10 | 15,653 | 1 | 6 |
| Dashboard React | 9.0/10 | 4,500+ | 0 | 4 |
| PWA JavaScript | 8.5/10 | 5,926 | 2 | 5 |
| **GLOBAL** | **8.7/10** | **26,000+** | **3** | **15** |

### Verification des 10 Problemes Initiaux

| # | Probleme | Verdict |
|---|----------|---------|
| 1 | Cache tokens non thread-safe | **EXISTE** (mineur) |
| 2 | Race condition state.py | **CORRIGE** (STATE_LOCK) |
| 3 | Path traversal upload.py | **CORRIGE** (5 etapes) |
| 4 | Non-null assertions Dashboard | **FAUX POSITIF** |
| 5 | Dependances circulaires | **FAUX POSITIF** |
| 6 | DOM refs obsoletes PWA | **EXISTE** (mineur) |
| 7 | enableWakeLock sans await | **EXISTE** (mineur) |
| 8 | Hash petits fichiers | **FAUX POSITIF** |
| 9 | btoa UTF-8 | **FAUX POSITIF** |
| 10 | saveUploadState await | **FAUX POSITIF** |

**Bilan:** 3 problemes reels (mineurs), 2 corriges, 5 faux positifs

### Rapport Complet

Voir: `docs/audits/2025-12-20_Audit-Complet-B1-v1.9.0.md`

---

## SÉCURITÉ SSE - SEC D-01 (v1.9.3)

### Problème résolu

Les connexions SSE (Server-Sent Events) nécessitent un token d'authentification, mais EventSource ne supporte pas les headers custom. Le token était donc passé en query string, ce qui l'exposait dans les logs serveur.

### Solution : Tokens SSE éphémères

Le système génère des tokens temporaires (5 minutes) dédiés aux connexions SSE :

```
┌─────────────────────────────────────────────────────────────────────────┐
│                      FLUX SSE SÉCURISÉ (SEC D-01)                       │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  1. PWA → POST /api/sse/token                                           │
│          Header: X-API-Token: <token_principal>                         │
│                                                                         │
│  2. API → { "sse_token": "sse_xxx", "expires_in": 300 }                │
│                                                                         │
│  3. PWA → GET /api/stream?sse_token=sse_xxx                             │
│          (token principal JAMAIS dans l'URL)                            │
│                                                                         │
│  4. Si sse_token expire → reconnexion avec nouveau token                │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Fichiers impactés

| Fichier | Modification |
|---------|--------------|
| `api/src/routes/sse.py` | Endpoint `POST /api/sse/token` (déjà existant) |
| `pwa/js/http.js` | Fonction `fetchSSEToken()` + modification `startSSE()` |

### Test de validation

```bash
# Génération token SSE
curl -s -X POST -H "X-API-Token: <token>" http://192.168.0.1:9001/api/sse/token
# → {"sse_token": "sse_xxx", "expires_in": 300}

# Connexion SSE avec token éphémère
curl "http://192.168.0.1:9001/api/stream?sse_token=sse_xxx"
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2026-01-11 | **v1.9.3** | **SEC D-01** - PWA utilise tokens SSE éphémères (plus de token principal en URL) |
| 2025-12-28 | v1.9.2 | DEEP ANALYSIS - Fix memory leak PWA (stopPwaHeartbeat dans completeUpload). Score 8.9/10 |
| 2025-12-21 | v1.9.1 | **AUDIT REVISE** - Score 8.7/10 apres verification. 7/10 problemes = faux positifs ou corriges. Securite confirmee (STATE_LOCK, path traversal 5 etapes) |
| 2025-12-20 | v1.9.0 | **AUDIT COMPLET v13.2.1** - Score initial 7.8/10. PWA: fix manifest.json start_url, auto-hide status messages. Dashboard: affichage "Agent web" |
| 2025-12-20 | v1.8.0 | **AUDIT HARDCODED** - Suppression valeurs hardcodées: CSP migré nginx.conf, IP fallback universel, chemins NAS obligatoires via .env |
| 2025-12-20 | v1.7.0 | **CORRECTIONS AUDIT** - 3 critiques + 2 majeures fixes (fuite mem, deadlock, path traversal, permissions admin) |
| 2025-12-20 | v1.6.1 | **AUDIT COMPLET** - Score 7.25/10, 4 corrections critiques identifiees |
| 2025-12-20 | v1.6.0 | P4 Securite complet (8/8), P5/P6 analyse EPCT, BLOC-01 SSE admin |
| 2025-12-09 | v1.5.0 | Migration card_registry→files_index, fix DELTA cross-agent |
| 2025-12-08 | v1.4.0 | Corrections audit P1-P3 |
| 2025-12-06 | v1.3.0 | Architecture v12, nouveaux ports |
| 2025-12-03 | v1.0.0 | Dashboard React remplace Streamlit |

---

## TODO DÉVELOPPEMENT

### À faire
- [ ] Support NVMe direct (bypass USB) - Actuellement uniquement volumes montés /Volumes/
- [ ] Interface de configuration graphique - API config existe, zéro UI Settings/Préférences

### Partiellement fait
- [~] Reprise réseau auto (40%) - Agent: retry rsync 3x + backoff + RESUME. PWA: fetchWithRetry(). Manque: reprise cross-session
- [~] Métriques historiques (40%) - Cache + WAL pour progression. Manque: graphiques, moyennes, time-series

### Quick wins prioritaires
| Item | Effort | Fichier |
|------|--------|---------|
| Settings Panel UI | ~8h | dash/src/components/SettingsPanel.tsx (nouveau) |
| Graphiques performance | ~6h | Ajouter Chart.js + endpoint /api/stats/history |

---

## CONTACT

Pour les questions spécifiques à B1 Backup, voir d'abord :
- Ce fichier pour le contexte
- `docs/architecture/ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md` pour la logique Agent/Serveur
- `/Volumes/appdata/o-gmit/CLAUDE.md` pour les règles globales
