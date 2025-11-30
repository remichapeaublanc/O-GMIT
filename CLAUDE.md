# O-GMIT - Guide Claude Code

**Version actuelle:** v10.17.5
**Date de mise à jour:** 2025-11-30

---

## RÈGLES CRITIQUES - À LIRE EN PREMIER

### 1. SOURCE DE VÉRITÉ

**LE CODE SERVEUR SUR LE NAS EST LA SEULE SOURCE DE VÉRITÉ.**

```
SOURCE DE VÉRITÉ (à éditer) : /Volumes/O-GMIT_Server/
BACKUP LOCAL (NE JAMAIS ÉDITER) : /Users/example/Documents/O-GMIT_Master/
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
   - Synchroniser vers Local : rsync -av /Volumes/O-GMIT_Server/ /Users/example/Documents/O-GMIT_Master/server/
   - Commit et Push depuis Local

4. JAMAIS :
   - Ne JAMAIS éditer /Users/example/Documents/O-GMIT_Master/
   - Ne JAMAIS copier du Local vers le NAS (risque d'écraser des modifications)
```

### 3. ERREURS FATALES À ÉVITER

| Erreur | Conséquence | Prévention |
|--------|-------------|------------|
| Éditer le code Local au lieu du NAS | Perte de modifications, code désynchronisé | Toujours vérifier le chemin avant d'éditer |
| Copier Local → NAS | Écrasement du code serveur à jour | Toujours copier NAS → Local |
| Push sans sync depuis NAS | Code obsolète sur GitHub | Sync avant chaque commit |
| Éditer pendant que le serveur tourne | Possible corruption | Arrêter le service avant édition majeure |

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
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  │
│  │   API Server    │  │   Dashboard     │  │   PWA Agent     │  │
│  │   (FastAPI)     │  │   (Streamlit)   │  │   (JavaScript)  │  │
│  │   Port 8000     │  │   Port 8501     │  │   Port 8080     │  │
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
│   │   └── main.py              # Dashboard Streamlit (monolithique)
│   └── pwa/
│       ├── index.html           # PWA Agent Web
│       └── js/
│           └── app.js           # Logique JavaScript PWA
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
├── docs/                        # Documentation
│
└── docker-compose.yml           # Orchestration Docker
```

### Structure Local (Backup - NE PAS ÉDITER)

```
/Users/example/Documents/O-GMIT_Master/
├── server/                      # Miroir de /Volumes/O-GMIT_Server/
│   ├── api/                     # = /Volumes/O-GMIT_Server/api/
│   ├── ui/                      # = /Volumes/O-GMIT_Server/ui/
│   └── config/                  # = /Volumes/O-GMIT_Server/config/
│
├── agent/                       # Agent macOS (code spécifique)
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
├── ui/                          # ATTENTION: Duplication à éviter
├── docs/                        # Documentation
├── CLAUDE.md                    # Ce fichier
└── WORKFLOW.md                  # Workflow de développement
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
      ├─ DUPLICATE → Déjà transférée
      ├─ DELTA → Nouveaux fichiers à transférer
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

### Statuts des jobs

```
PENDING         → Job créé, en attente de démarrage
DELTA           → Job DELTA créé, en attente (nouveaux fichiers seulement)
RUNNING         → Transfert en cours
PAUSED          → Transfert en pause
VERIFYING_SERVER→ Vérification en cours sur le serveur
VERIFIED_OK     → Transfert réussi et vérifié
EJECTED         → Carte éjectée après succès
FAILED          → Échec du transfert
TRANSFER_ERROR  → Erreur réseau pendant transfert
CORRUPTED       → Vérification échouée (fichiers corrompus)
CANCELLED       → Annulé par l'utilisateur
RESUME_AVAILABLE→ Carte réinsérée, reprise possible
```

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

### Docker (NAS)

```yaml
# docker-compose.yml
services:
  api:
    image: python:3.12-slim
    ports: ["8000:8000"]
    volumes:
      - ./api:/app
      - ./data:/app/data
      - /volume1/PRODUCTION:/app/mnt_data

  dashboard:
    image: python:3.12-slim
    ports: ["8501:8501"]
    volumes:
      - ./ui:/app

  pwa:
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
API_URL=http://192.168.1.xxx:8000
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

### Développement

```bash
# Vérifier que le NAS est monté
ls /Volumes/O-GMIT_Server/

# Comparer NAS vs Local
diff -rq /Volumes/O-GMIT_Server/api/src/ /Users/example/Documents/O-GMIT_Master/server/api/src/

# Synchroniser NAS → Local (APRÈS modifications sur NAS)
rsync -av --delete /Volumes/O-GMIT_Server/api/ /Users/example/Documents/O-GMIT_Master/server/api/
rsync -av --delete /Volumes/O-GMIT_Server/ui/ /Users/example/Documents/O-GMIT_Master/server/ui/
rsync -av --delete /Volumes/O-GMIT_Server/config/ /Users/example/Documents/O-GMIT_Master/server/config/
```

### Docker

```bash
# Sur le NAS (via SSH ou terminal)
cd /volume1/docker/O-GMIT_Server
docker-compose restart api        # Redémarrer API
docker-compose logs -f api        # Voir logs
docker-compose down && docker-compose up -d  # Restart complet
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
- [ ] Vérifier les logs (`docker-compose logs -f api`)
- [ ] Synchroniser vers Local (`rsync -av ...`)
- [ ] Commit et Push (`git add -A && git commit && git push`)

---

## BUGS CONNUS (v10.17.5)

### BUG-001 : Dialog DELTA affiché après création de job
- **Description:** Le dialog de confirmation DELTA s'affiche DANS le job créé au lieu de la zone d'importation AVANT création
- **Fichier:** `/Volumes/O-GMIT_Server/ui/src/main.py`
- **Status:** À corriger

---

## HISTORIQUE DES SESSIONS

| Date | Version | Travail effectué |
|------|---------|------------------|
| 2025-11-30 | v10.17.5 | Corrections SQL, filtre projet DELTA, plan de tests |

---

## CONTACTS

- **Développeur:** Rémi Chapeaublanc
- **Repository:** https://github.com/remichapeaublanc/O-GMIT
