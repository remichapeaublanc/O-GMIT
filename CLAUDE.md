# O-GMIT - Guide Claude Code

**Version actuelle:** v10.19.7
**Date de mise à jour:** 2025-12-03

---

## ⚠️ DOCUMENT DE RÉFÉRENCE OBLIGATOIRE ⚠️

### ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md

**Chemin:** `docs/architecture/ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md`

Ce document est la **source de vérité absolue** pour toute la logique Agent/Serveur. En cas de doute ou de bug, **toujours se référer à ce document**, pas au code existant (qui peut contenir des bugs).

#### Règle N°1 : "Le Serveur décide, l'Agent obéit"

| Composant | Rôle |
|-----------|------|
| **Serveur** | Cerveau - Décide, pilote, détient la vérité |
| **Agent** | Bras - Obéit, informe, exécute |

#### Ce que l'Agent NE FAIT JAMAIS

- ❌ Décider si une carte est un doublon
- ❌ Décider si un transfert doit être en mode delta
- ❌ Décider de reprendre un transfert échoué
- ❌ **Décider du chemin de destination** (v10.19.7: le serveur calcule `final_path`)
- ❌ Changer le statut d'un job de sa propre initiative
- ❌ Créer des jobs
- ❌ Proposer des choix à l'utilisateur

#### Ce que le Serveur décide (v10.19.7)

- ✅ Calcul du `final_path` complet avec incrément automatique
- ✅ Type de transfert (NEW, DELTA, RESUME)
- ✅ Création des jobs avec tous les paramètres
- ✅ Gestion des flags (`source_card_available`, `delta_mode`, etc.)

---

## ⚠️ RÈGLE CRITIQUE - DASHBOARD REACT vs STREAMLIT ⚠️

### DASHBOARD ACTUEL = REACT (prototype en développement)

```
DASHBOARD ACTUEL (à modifier par défaut):
/Volumes/O-GMIT_Server/ui-react/src/    → Code React (TypeScript/JSX)
URL: http://192.168.1.200:8502

ANCIEN DASHBOARD (NE PAS MODIFIER sauf demande explicite):
/Volumes/O-GMIT_Server/ui/src/main.py   → Streamlit (Python) - LEGACY
URL: http://192.168.1.200:8501
```

### Règle absolue

| Quand l'utilisateur dit... | Modifier... |
|---------------------------|-------------|
| "le dashboard" | **React** (`/Volumes/O-GMIT_Server/ui-react/`) |
| "l'interface" | **React** (`/Volumes/O-GMIT_Server/ui-react/`) |
| "ajoute un bouton" | **React** (`/Volumes/O-GMIT_Server/ui-react/`) |
| "l'ancien dashboard" | Streamlit (`/Volumes/O-GMIT_Server/ui/`) |
| "Streamlit" | Streamlit (`/Volumes/O-GMIT_Server/ui/`) |

### Containers Docker

| Container | Port | Description | À MODIFIER ? |
|-----------|------|-------------|--------------|
| `ogmit-react-server` | 8502 | Dashboard React (ACTUEL) | ✅ OUI |
| `ogmit-ui-server` | 8501 | Dashboard Streamlit (ANCIEN) | ❌ NON |
| `ogmit-api-server` | 9000 | API FastAPI | ✅ OUI |
| `ogmit-pwa-server` | 8080 | PWA Agent Web | ✅ OUI |

---

## PERMISSIONS ET AUTORISATIONS

### Autorisations accordées par défaut

L'utilisateur (Rémi) autorise Claude Code à :

1. **Modifier tous les fichiers du projet** sans demander confirmation
2. **Lire les fichiers locaux** dans :
   - `/Users/example/Documents/`
   - `/Users/example/Desktop/`
   - `/Volumes/O-GMIT_Server/` (NAS monté en SMB)
3. **Accéder au serveur NAS en SSH** pour vérifier les logs et l'état
4. **Vérifier automatiquement les résultats des tests** en lisant les logs et fichiers JSON

### Connexion SSH au serveur NAS

```bash
# Connexion SSH au NAS Synology (alias configuré dans ~/.ssh/config)
ssh nas-ogmit

# Équivalent à: ssh -i ~/.ssh/id_ogmit -p 2222 remi@192.168.1.200
```

### Accès Docker (v10.18.3)

Claude Code a un accès **complet** aux commandes Docker via sudo sans mot de passe.

**IMPORTANT :** Utiliser `sudo /usr/local/bin/docker` ou `sudo /usr/local/bin/docker-compose` :

```bash
# Voir les containers
ssh nas-ogmit "sudo /usr/local/bin/docker ps"
ssh nas-ogmit "sudo /usr/local/bin/docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'"

# Logs API (dernières 50 lignes)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50"

# Logs en temps réel (Ctrl+C pour arrêter)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server -f"

# Redémarrer un container
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server"

# Redémarrer tous les services O-GMIT
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-ui-server ogmit-pwa-server ogmit-react-server"

# Build et redémarrer un service (DOCKER-COMPOSE)
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build ui-react"
ssh nas-ogmit "sudo /usr/local/bin/docker-compose -f /volume1/O-GMIT_Server/docker-compose.yml up -d ui-react"
```

### Containers O-GMIT actuels

| Container | Port | Description |
|-----------|------|-------------|
| `ogmit-api-server` | 9000 | API FastAPI |
| `ogmit-ui-server` | 8501 | Dashboard Streamlit (legacy) |
| `ogmit-react-server` | 8502 | Dashboard React (nouveau) |
| `ogmit-pwa-server` | 8080 | PWA Agent Web |

### Token API Admin

```bash
# Token admin pour les requêtes API authentifiées
API_TOKEN="demo_admin_xxxxxxxxxxxxxxxx"

# Exemple d'utilisation
curl -H "X-API-Token: $API_TOKEN" http://192.168.1.200:9000/api/admin/logs?lines=50
```

### Accès complets disponibles pour Claude Code

| Ressource | Méthode | Commande |
|-----------|---------|----------|
| **Code serveur** | SMB | `cat /Volumes/O-GMIT_Server/api/src/main.py` |
| **tasks.json** | SMB | `cat /Volumes/O-GMIT_Server/data/tasks.json` |
| **api.log** | SSH | `ssh nas-ogmit "cat /volume1/O-GMIT_Server/data/api.log"` |
| **SQLite** | SSH | `ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/data/files_index.db 'SELECT...'"` |
| **Docker ps** | SSH+sudo | `ssh nas-ogmit "sudo /usr/local/bin/docker ps"` |
| **Docker logs** | SSH+sudo | `ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50"` |
| **Docker restart** | SSH+sudo | `ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server"` |
| **API logs** | curl | `curl -H "X-API-Token: ..." http://192.168.1.200:9000/api/admin/logs` |
| **API state** | curl | `curl -H "X-API-Token: ..." http://192.168.1.200:9000/api/state` |
| **Fichiers transférés** | SSH | `ssh nas-ogmit "ls /volume1/O-GMIT_Data/..."` |
| **tokens.yaml** | SSH | `ssh nas-ogmit "cat /volume1/O-GMIT_Server/api/tokens.yaml"` |

### Vérification des résultats de tests (RECOMMANDÉ)

Après chaque test, Claude Code **doit** vérifier :

```bash
# 1. État des jobs
cat /Volumes/O-GMIT_Server/data/tasks.json | python3 -m json.tool

# 2. Logs API (via fichier ou endpoint)
ssh nas-ogmit "tail -50 /volume1/O-GMIT_Server/data/api.log"
# ou
curl -s -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" "http://192.168.1.200:9000/api/admin/logs?lines=50"

# 3. Logs Docker (si besoin de plus de détails)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50"

# 4. Base SQLite
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/data/files_index.db 'SELECT COUNT(*) FROM files;'"
```

---

## RÈGLES CRITIQUES - À LIRE EN PREMIER

### 1. SOURCE DE VÉRITÉ

**LE CODE SERVEUR SUR LE NAS EST LA SEULE SOURCE DE VÉRITÉ.**

```
SOURCE DE VÉRITÉ (à éditer) : /Volumes/O-GMIT_Server/
BACKUP LOCAL (NE JAMAIS ÉDITER) : /Users/example/Documents/O-GMIT_Master/server/
```

| Action | Chemin correct |
|--------|----------------|
| Éditer le code | `/Volumes/O-GMIT_Server/` |
| Lire le code pour comprendre | `/Volumes/O-GMIT_Server/` |
| Faire un backup | Copier de NAS → Local |
| Push sur GitHub | Depuis Local (après sync depuis NAS) |

### 2. WORKFLOW OBLIGATOIRE

```
1. AVANT toute modification :
   - Vérifier que le NAS est monté : ls /Volumes/O-GMIT_Server/
   - Comparer NAS vs Local si doute : diff -r /Volumes/O-GMIT_Server/api/src/ /Users/example/Documents/O-GMIT_Master/server/api/src/

2. ÉDITER uniquement sur le NAS :
   - /Volumes/O-GMIT_Server/api/src/     → Code API
   - /Volumes/O-GMIT_Server/ui/src/      → Dashboard Streamlit
   - /Volumes/O-GMIT_Server/ui/pwa/      → PWA Agent Web

3. APRÈS modifications :
   - Tester sur le serveur (docker-compose restart)
   - Vérifier les logs (docker logs ogmit-api)
   - Synchroniser vers Local : rsync -av /Volumes/O-GMIT_Server/ /Users/example/Documents/O-GMIT_Master/server/
   - Commit et Push depuis Local

4. JAMAIS :
   - Ne JAMAIS éditer /Users/example/Documents/O-GMIT_Master/server/
   - Ne JAMAIS copier du Local vers le NAS (risque d'écraser des modifications)
```

### 3. ERREURS FATALES À ÉVITER

| Erreur | Conséquence | Prévention |
|--------|-------------|------------|
| Éditer le code Local au lieu du NAS | Perte de modifications, code désynchronisé | Toujours vérifier le chemin avant d'éditer |
| Copier Local → NAS | Écrasement du code serveur à jour | Toujours copier NAS → Local |
| Push sans sync depuis NAS | Code obsolète sur GitHub | Sync avant chaque commit |
| Éditer pendant que le serveur tourne | Possible corruption | Arrêter le service avant édition majeure |
| Ne pas vérifier les logs après test | Bugs non détectés | Toujours lire les logs |

### 4. DISTINCTION IMPORTANTE : LOCAL vs SERVEUR

```
/Users/example/Documents/O-GMIT_Master/
├── server/          ← BACKUP du code serveur (NE PAS ÉDITER)
│                      C'est un miroir de /Volumes/O-GMIT_Server/
│                      Sert UNIQUEMENT pour git commit/push
│
├── agent/           ← CODE AGENT MACOS (OK à éditer)
│                      Ce code tourne sur le Mac, pas sur le NAS
│
├── docs/            ← Documentation (OK à éditer)
└── CLAUDE.md        ← Ce fichier (OK à éditer)

/Volumes/O-GMIT_Server/    ← CODE SERVEUR (ÉDITER ICI)
├── api/             ← API FastAPI (éditer ici)
├── ui/              ← Dashboard + PWA (éditer ici)
├── config/          ← Configuration (éditer ici)
└── data/            ← Données runtime (ne pas éditer manuellement)
```

---

## VISION DU PROJET

### But

O-GMIT (Orchestrator - Global Media Ingest Tool) est un système de transfert sécurisé de fichiers médias (rushes vidéo) depuis des cartes mémoire vers un NAS, avec :

- **Vérification d'intégrité** : Hash xxHash64 de chaque fichier
- **Détection de doublons** : Éviter les copies redondantes
- **Traçabilité** : Logs de toutes les opérations
- **Multi-agents** : Support macOS natif et navigateur web (PWA)

### Contexte d'utilisation

- Production vidéo/cinéma sur le terrain
- Plusieurs cadreurs avec leurs propres cartes
- Un NAS central pour stocker tous les rushes
- Besoin de fiabilité absolue (pas de perte de données)

---

## ARCHITECTURE GLOBALE

### Composants

```
┌─────────────────────────────────────────────────────────────────┐
│                         NAS SYNOLOGY                             │
│                      IP: 192.168.1.200                           │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  │
│  │   API Server    │  │   Dashboard     │  │   PWA Agent     │  │
│  │   (FastAPI)     │  │   (Streamlit)   │  │   (JavaScript)  │  │
│  │   Port 9000     │  │   Port 8501     │  │   Port 8080     │  │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘  │
│           │                    │                    │           │
│           └────────────────────┼────────────────────┘           │
│                                │                                │
│                    ┌───────────▼───────────┐                    │
│                    │    Stockage NAS       │                    │
│                    │  /volume1/PRODUCTION  │                    │
│                    └───────────────────────┘                    │
└─────────────────────────────────────────────────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    │                       │
           ┌────────▼────────┐    ┌────────▼────────┐
           │  Agent macOS    │    │  Navigateur Web │
           │  (Python)       │    │  (PWA)          │
           │  Sur Mac local  │    │  Sur téléphone  │
           └─────────────────┘    └─────────────────┘
```

### Structure des fichiers (NAS - Source de vérité)

```
/Volumes/O-GMIT_Server/
├── api/                          # API Server (FastAPI)
│   ├── src/
│   │   ├── main.py              # Point d'entrée FastAPI
│   │   ├── state.py             # Gestion état global (jobs, heartbeats)
│   │   ├── auth.py              # Authentification par token
│   │   ├── card_identity.py     # Identification cartes (NEW/DUPLICATE/DELTA/RESUME)
│   │   ├── files_index.py       # Index SQLite des fichiers
│   │   ├── card_registry.py     # Registre JSON des cartes (legacy)
│   │   ├── upload.py            # Gestion uploads PWA
│   │   ├── blocked_devices.py   # Blocage devices malveillants
│   │   ├── activity_log.py      # Logs d'activité
│   │   ├── metadata_update.py   # Modification métadonnées post-transfert
│   │   ├── config_lists.py      # Listes cadreurs/caméras
│   │   ├── constants.py         # Constantes partagées
│   │   ├── progress_cache.py    # Cache progression uploads
│   │   ├── models/
│   │   │   └── requests.py      # Modèles Pydantic (requêtes API)
│   │   └── routes/
│   │       ├── jobs.py          # CRUD jobs de transfert
│   │       ├── cards.py         # Identification/enregistrement cartes
│   │       ├── uploads.py       # Endpoints uploads PWA
│   │       ├── admin.py         # Actions admin (archive, clean, etc.)
│   │       ├── config.py        # Configuration dynamique
│   │       ├── state.py         # État global (polling)
│   │       ├── health.py        # Health check
│   │       ├── activity.py      # Historique activité
│   │       ├── system.py        # Stats système
│   │       └── jobs_verify.py   # Vérification intégrité
│   └── tests/                   # Tests unitaires
│
├── ui/                          # Interface utilisateur
│   ├── src/
│   │   └── main.py              # Dashboard Streamlit (monolithique ~2500 lignes)
│   └── pwa/
│       ├── index.html           # PWA Agent Web
│       ├── css/main.css         # Styles
│       └── js/app.js            # Logique JavaScript PWA (~2900 lignes)
│
├── config/
│   ├── settings.yaml            # Configuration générale
│   └── constants.yaml           # Constantes
│
├── data/                        # Données persistantes (Docker volume)
│   ├── tasks.json               # Jobs actifs
│   ├── tasks_archive.json       # Jobs archivés
│   ├── files_index.db           # SQLite index fichiers
│   └── cards_registry.json      # Registre cartes (legacy)
│
├── logs/                        # Logs Docker (si configuré)
│
├── docs/                        # Documentation
│
└── docker-compose.yml           # Orchestration Docker
```

### Structure Local (Backup - NE PAS ÉDITER server/)

```
/Users/example/Documents/O-GMIT_Master/
├── server/                      # MIROIR de /Volumes/O-GMIT_Server/ (NE PAS ÉDITER)
│   ├── api/                     # = /Volumes/O-GMIT_Server/api/
│   ├── ui/                      # = /Volumes/O-GMIT_Server/ui/
│   └── config/                  # = /Volumes/O-GMIT_Server/config/
│
├── agent/                       # Agent macOS (code spécifique - OK à éditer)
│   ├── src/
│   │   ├── main.py              # Point d'entrée agent
│   │   ├── api_client.py        # Communication avec API
│   │   └── modules/
│   │       ├── card_scanner.py  # Scan automatique cartes
│   │       ├── worker.py        # Transfert rsync
│   │       ├── poller.py        # Polling état serveur
│   │       └── scanner.py       # Détection disques
│   └── venv/                    # Environnement virtuel Python
│
├── docs/                        # Documentation (OK à éditer)
├── CLAUDE.md                    # Ce fichier (OK à éditer)
└── .claude/                     # Configuration Claude Code
```

---

## LOGIQUE MÉTIER

### Cycle de vie d'un transfert

```
1. INSERTION CARTE
   └─ Agent détecte nouveau disque
   └─ Scan automatique (signature + manifeste)
   └─ API /api/cards/identify
      ├─ NEW → Prêt pour transfert
      ├─ DUPLICATE → Déjà transférée (EXACT_MATCH)
      ├─ DELTA → Nouveaux fichiers à transférer (PARTIAL_MATCH)
      └─ RESUMABLE → Transfert précédent échoué

2. CRÉATION JOB (Dashboard)
   └─ Utilisateur saisit métadonnées (projet, cadreur, caméra, date)
   └─ Dialog de confirmation si DUPLICATE/DELTA/RESUME
   └─ API /api/jobs/create

3. TRANSFERT (Agent)
   └─ rsync avec progress
   └─ Création fichier MHL (manifeste)
   └─ API /api/jobs/update (progression)

4. VÉRIFICATION (Serveur)
   └─ Comparaison hash source vs destination
   └─ Status VERIFIED_OK ou CORRUPTED

5. ENREGISTREMENT
   └─ Fichiers ajoutés à l'index SQLite
   └─ Job archivé
```

### Statuts des jobs (14 statuts valides)

```
# États actifs
PENDING          → Job créé, en attente de démarrage
RUNNING          → Transfert en cours
PAUSED           → Transfert en pause

# États transitoires
PAUSING          → Pause demandée, attente confirmation agent
RESUMING         → Reprise demandée, attente confirmation agent
CANCELLING       → Annulation demandée, attente confirmation agent
VERIFYING_SERVER → Vérification en cours sur le serveur

# États de succès
VERIFIED_OK      → Transfert réussi et vérifié
EJECTED          → Carte éjectée après succès

# États d'erreur
FAILED           → Échec du transfert
TRANSFER_ERROR   → Erreur réseau pendant transfert
CORRUPTED        → Vérification échouée (fichiers corrompus)
CANCELLED        → Annulé par l'utilisateur
DISCONNECTED     → Agent déconnecté (perte heartbeat)

# États de réparation
REVERIFY         → Re-vérification en cours avec manifest frais
REPAIR_NEEDED    → Fichiers spécifiques à recopier identifiés
```

### Flags sur les jobs (remplacent les anciens statuts)

| Flag | Type | Description |
|------|------|-------------|
| `delta_mode` | boolean | Copier uniquement les nouveaux fichiers |
| `prescan_validated` | boolean | L'agent ne doit pas re-identifier la carte |
| `source_card_available` | boolean | La carte source est actuellement insérée |

**Note:** Les statuts `DELTA`, `RESUME_AVAILABLE`, `REPAIR_AVAILABLE`, `PRESCAN_NEW` n'existent plus.
Voir `docs/ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md` pour la logique complète.

### Identification des cartes

| Signature connue (tasks.json) | Job FAILED ? | Fichiers en SQLite | Résultat |
|-------------------------------|--------------|-------------------|----------|
| NON | - | NON (0%) | **NEW** |
| NON | - | OUI (>1%) | **DELTA** (PARTIAL_MATCH) |
| NON | - | OUI (<1%) | **NEW** (faux positif ignoré) |
| OUI | OUI | - | **RESUME** (RESUMABLE) |
| OUI | NON | - | **DUPLICATE** (EXACT_MATCH) |

---

## DIFFÉRENCES AGENT MACOS vs PWA

| Aspect | Agent macOS | PWA Agent Web |
|--------|-------------|---------------|
| Transfert | rsync (natif, rapide) | fetch + chunks (lent) |
| Détection cartes | Automatique (polling disques) | Manuelle (sélection fichiers) |
| Reprise transfert | Oui (rsync --partial) | Oui (chunks manquants) |
| Vérification | Hash local avant envoi | Hash calculé côté serveur |
| Performance | Excellente (100+ MB/s) | Limitée (~10-20 MB/s) |
| Usage | Station de travail | Téléphone/tablette terrain |

---

## ENVIRONNEMENT

### Accès au serveur NAS

```bash
# SMB (montage automatique macOS)
/Volumes/O-GMIT_Server/          # Code et config
/Volumes/O-GMIT_Server/data/     # Données runtime

# SSH (pour les logs et commandes Docker)
ssh -p 2222 remi@192.168.1.200
# Note: Utilise les clés ~/.ssh/id_rsa
# Note: Pas d'accès SUDO
```

### Docker (NAS)

```yaml
# docker-compose.yml
services:
  api:
    container_name: ogmit-api
    image: python:3.12-slim
    ports: ["9000:8000"]
    volumes:
      - ./api:/app
      - ./data:/app/data
      - /volume1/PRODUCTION:/app/mnt_data

  dashboard:
    container_name: ogmit-dashboard
    image: python:3.12-slim
    ports: ["8501:8501"]
    volumes:
      - ./ui:/app

  pwa:
    container_name: ogmit-pwa
    image: nginx:alpine
    ports: ["8080:80"]
    volumes:
      - ./ui/pwa:/usr/share/nginx/html
```

### Variables d'environnement

```bash
# API Server
DATA_DIR=/app/data              # Dossier données persistantes
NAS_MOUNT=/app/mnt_data         # Point de montage NAS
API_TOKEN=xxx                   # Token admin (optionnel)

# Dashboard
API_URL=http://api:8000         # URL API interne Docker
API_TOKEN=xxx                   # Token authentification

# Agent macOS
API_URL=http://192.168.1.200:9000
API_TOKEN=beta_xxx_yyy
PROJECT_NAME=PROJET_2025
```

### Dépendances Python (API)

```
fastapi>=0.100.0
uvicorn>=0.22.0
pydantic>=2.0.0
python-multipart>=0.0.6
xxhash>=3.0.0
aiofiles>=23.0.0
pyyaml>=6.0
```

---

## COMMANDES UTILES

### Vérification et debug

```bash
# Vérifier que le NAS est monté
ls /Volumes/O-GMIT_Server/

# Voir les logs API (fichier rotatif)
ssh nas-ogmit "tail -100 /volume1/O-GMIT_Server/data/api.log"

# Voir les logs Docker (plus complet)
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 100"

# Voir les logs en temps réel
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server -f"

# Vérifier l'état des jobs
cat /Volumes/O-GMIT_Server/data/tasks.json | python3 -m json.tool

# Compter les fichiers indexés (via SSH car SQLite incompatible SMB)
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/data/files_index.db 'SELECT COUNT(*) FROM files;'"

# Vérifier les containers Docker
ssh nas-ogmit "sudo /usr/local/bin/docker ps"

# Logs API via endpoint (avec filtres)
curl -s -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" "http://192.168.1.200:9000/api/admin/logs?lines=50"
curl -s -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" "http://192.168.1.200:9000/api/admin/logs?level=ERROR"
curl -s -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" "http://192.168.1.200:9000/api/admin/logs?search=DELTA"
```

### Développement

```bash
# Comparer NAS vs Local
diff -rq /Volumes/O-GMIT_Server/api/src/ /Users/example/Documents/O-GMIT_Master/server/api/src/

# Synchroniser NAS → Local (APRÈS modifications sur NAS)
rsync -av --delete /Volumes/O-GMIT_Server/api/ /Users/example/Documents/O-GMIT_Master/server/api/
rsync -av --delete /Volumes/O-GMIT_Server/ui/ /Users/example/Documents/O-GMIT_Master/server/ui/
```

### Docker (via SSH)

```bash
# Redémarrer l'API seulement
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server"

# Redémarrer tous les services O-GMIT
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-ui-server ogmit-pwa-server"

# Voir l'état de santé des containers
ssh nas-ogmit "sudo /usr/local/bin/docker ps --format 'table {{.Names}}\t{{.Status}}'"
```

### Git

```bash
# Toujours depuis le dossier Local
cd /Users/example/Documents/O-GMIT_Master

# Après sync depuis NAS
git add -A
git commit -m "Description des changements"
git push
```

---

## CHECKLIST AVANT MODIFICATION

- [ ] NAS monté ? (`ls /Volumes/O-GMIT_Server/`)
- [ ] Je modifie bien le code SUR LE NAS ?
- [ ] Le fichier existe sur le NAS ? (sinon, le créer là-bas)
- [ ] Pas de modification en cours sur le serveur Docker ?

## CHECKLIST APRÈS MODIFICATION

- [ ] Tester les changements (docker-compose restart)
- [ ] Vérifier les logs (`docker logs ogmit-api`)
- [ ] Lire tasks.json si test de job
- [ ] Synchroniser vers Local (`rsync -av ...`)
- [ ] Commit et Push (`git add -A && git commit && git push`)

---

## TESTS DEPUIS MACOS

### Lancer l'agent macOS

```bash
# Activer l'environnement virtuel et lancer l'agent
cd /Users/example/Documents/O-GMIT_Master/agent
source venv/bin/activate
python3 src/main.py
```

### Suivre les transferts en temps réel

```bash
# Méthode 1 : Polling de l'état API (toutes les 2 secondes)
watch -n 2 'curl -s "http://192.168.1.200:9000/api/state" -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for j in d.get(\"jobs\", []):
    if j.get(\"status\") == \"RUNNING\":
        print(f\"{j.get(\"source\",\"?\")}: {j.get(\"progress\",0)}% | ETA: {j.get(\"eta\",\"N/A\")} | Speed: {j.get(\"speed\",\"N/A\")}\")"'

# Méthode 2 : Commande curl simple (exécuter plusieurs fois)
curl -s "http://192.168.1.200:9000/api/state" -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" | python3 -m json.tool | grep -E '"status"|"progress"|"eta"|"speed"'

# Méthode 3 : Script de monitoring avec timestamps
while true; do
  echo "=== $(date +%H:%M:%S) ==="
  curl -s "http://192.168.1.200:9000/api/state" -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for j in d.get('jobs', []):
    s = j.get('status')
    if s in ['RUNNING', 'VERIFYING_SERVER', 'PENDING']:
        print(f\"{j.get('source','?')[:20]:20} | {s:18} | {j.get('progress',0):3}% | ETA: {j.get('eta','N/A'):10} | {j.get('speed','N/A')}\")"
  sleep 5
done
```

### Analyser les résultats après transfert

```bash
# 1. Vérifier le statut final des jobs
curl -s "http://192.168.1.200:9000/api/state" -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for j in d.get('jobs', []):
    print(f\"{j.get('status'):18} | {j.get('source','?')[:25]:25} | {j.get('total_size',0)/1e9:.1f} GB | Files: {j.get('total_files',0)}\")"

# 2. Voir les jobs d'aujourd'hui
curl -s "http://192.168.1.200:9000/api/state" -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" | python3 -c "
import json,sys
from datetime import datetime
d=json.load(sys.stdin)
today = datetime.now().strftime('%Y-%m-%d')
for j in d.get('jobs', []):
    created = datetime.fromtimestamp(j.get('created_at',0)).strftime('%Y-%m-%d %H:%M')
    if today in created:
        print(f\"{created} | {j.get('status'):15} | {j.get('source','?')[:20]}\")"

# 3. Compter les fichiers dans la base SQLite
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/data/files_index.db 'SELECT COUNT(*) as total, project_name FROM files GROUP BY project_name;'"

# 4. Vérifier les logs pour les erreurs
curl -s -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" "http://192.168.1.200:9000/api/admin/logs?level=ERROR&lines=20"
```

### Tests de transferts en parallèle

Pour tester plusieurs transferts simultanés (comme dans Session 3/4 des tests ETA) :

1. **Insérer plusieurs cartes** dans le Mac
2. **Créer les jobs depuis le Dashboard** (http://192.168.1.200:8501)
3. **Monitorer avec le script de suivi** ci-dessus
4. **Analyser les résultats** dans `docs/TESTS_ETA_2025-12-01.md`

---

## BUGS CONNUS (v10.18.2)

*Aucun bug critique connu.*

### Bugs corrigés récemment

| Bug | Description | Corrigé en |
|-----|-------------|------------|
| Message CORRUPTED identique à RESUME | Dashboard affichait le même message pour les deux cas | v10.18.2 (REPAIR_AVAILABLE) |
| BUG-001 | Dialog DELTA s'affichait après création de job | v10.17.10 (PRESCAN_NEW) |
| ETA "> 24h" | ETA absurdes affichées pour longs transferts | v10.17.11 |
| ETA trop pessimiste | ETA +100% au début des transferts | v10.17.11 (RAMP_START 0.7) |
| ETA trop optimiste | ETA -50% en fin de transfert | v10.17.11 (END_FACTOR_MAX 1.3) |
| Hash petits fichiers | Inconsistance hash <50MB entre agents | v10.17.12 (virtual_sig_v2) |
| project_name='Unknown' | Agent envoyait 'Unknown' au lieu du vrai projet | v10.17.7 |

---

## LIMITATIONS CONNUES

### SQLite inaccessible via SMB

La base de données SQLite (`files_index.db`) ne peut pas être ouverte directement via le montage SMB depuis le Mac :
```
sqlite3 /Volumes/O-GMIT_Server/data/files_index.db
Error: unable to open database file (14)
```

**Impact :** Aucun bug - limitation technique du protocole SMB avec SQLite.

**Solutions pour consulter les données :**
1. Via l'API : `curl http://192.168.1.200:9000/api/system/stats`
2. Via SSH : `ssh nas-ogmit "sqlite3 /volume1/docker/O-GMIT_Server/data/files_index.db 'SELECT COUNT(*) FROM files;'"`

---

## HISTORIQUE DES SESSIONS

| Date | Version | Travail effectué |
|------|---------|------------------|
| 2025-12-02 | v10.18.2 | Workflow REVERIFY complet, statut REPAIR_AVAILABLE, audit intégrité données, package installer beta testeur |
| 2025-12-01 | v10.17.12 | Harmonisation agents (IGNORED_PREFIXES, virtual_sig_v2), nettoyage documentation, CLAUDE.md avec tests macOS |
| 2025-12-01 | v10.17.11 | Refonte algorithme ETA (RAMP_START, END_FACTOR_MAX, SMOOTHING_ALPHA) |
| 2025-12-01 | v10.17.10 | Correction BUG-001 (dialog DELTA avant job via PRESCAN_NEW) |
| 2025-12-01 | v10.17.8 | Logging fichier (api.log), endpoint /api/admin/logs, documentation SQLite/SMB |
| 2025-12-01 | v10.17.7 | Correction bug project_name='Unknown', tests DELTA réussis |
| 2025-11-30 | v10.17.5 | Audit complet, corrections SQL, filtre projet DELTA, documentation |
| 2025-11-29 | v10.17.4 | Corrections bugs détection cartes |

---

## DOCUMENTS DE RÉFÉRENCE

### Structure docs/
```
docs/
├── architecture/     # Documentation technique
│   ├── ARCHITECTURE_FICHIERS.md
│   ├── ARCHITECTURE_GLOBALE_O-GMIT.md
│   └── ARCHITECTURE_GLOBALE_O-GMIT.html
├── audits/           # Rapports d'audit
│   ├── SUIVI_PROBLEMES_AUDIT.md      # Consolidé v10.10 → v10.17.12
│   ├── AUDIT_COMPLET_v10.17.5.md
│   ├── AUDIT_AGENTS_v10.17.1.md
│   ├── AUDIT_AGENTS_v10.16.md
│   └── AUDIT_STRUCTURE_v10.17.md
├── guides/           # Guides utilisateur
│   ├── GUIDE_BETA_TESTEURS.md
│   ├── GUIDE_REFACTORING.md
│   └── GUIDE_TAILSCALE.md
├── planning/         # Roadmap et estimations
│   ├── ROADMAP_FONCTIONNALITES.md
│   └── ESTIMATION_CHARGE_PRODUCTION.md
└── tests/            # Plans et résultats de tests
    ├── TESTS_v10.17.12.md
    ├── TESTS_ETA_2025-12-01.md
    └── MATRICE_SCENARIOS_AGENTS.md
```

### Documents clés
- `docs/AUDIT_INTEGRITE_v10.18.2_2025-12-02.md` - Audit complet intégrité données (nouveau)
- `docs/audits/SUIVI_PROBLEMES_AUDIT.md` - Suivi consolidé tous audits
- `docs/tests/TESTS_v10.17.12.md` - Plan de tests complet avec statut
- `docs/planning/ROADMAP_FONCTIONNALITES.md` - Fonctionnalités à développer
- `docs/guides/GUIDE_REFACTORING.md` - État du refactoring
- `docs/architecture/ARCHITECTURE_FICHIERS.md` - Structure des fichiers

### Package Installer Beta Testeurs
- **Emplacement:** `/Users/example/Desktop/O-GMIT_Installer_v10.18.2/`
- **ZIP:** `/Users/example/Desktop/O-GMIT_Installer_v10.18.2.zip` (948 KB)
- **Contenu:** Agent macOS v10.18.2 complet avec card_scanner.py

---

## CONTACTS

- **Développeur:** Rémi Chapeaublanc
- **Repository:** https://github.com/remichapeaublanc/O-GMIT
