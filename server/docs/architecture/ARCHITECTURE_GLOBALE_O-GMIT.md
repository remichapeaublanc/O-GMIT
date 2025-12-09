# O-GMIT : Architecture Globale et Vision Long Terme

**Version**: 2.1
**Date**: 3 décembre 2025 (mise à jour Brique 2)
**Auteur**: Rémi Chapeaublanc & Claude Code

---

## 1. Vision du Projet

### 1.1 Le Problème

La post-production vidéo professionnelle implique une chaîne de tâches répétitives et chronophages :

1. **Sauvegarde** : Copier manuellement des dizaines de cartes SD/CFexpress par jour
2. **Organisation** : Trier, renommer, classer des milliers de fichiers vidéo
3. **Documentation** : Récupérer les notes des cadreurs sur ce qu'ils ont filmé
4. **Préparation montage** : Importer dans Premiere Pro, créer les multicams, appliquer les LUTs

Pour un événement de 8 jours avec 6 cadreurs, cela représente :
- ~1 000 000 fichiers
- ~100 To de données
- Des dizaines d'heures de travail manuel

### 1.2 La Solution : O-GMIT Ecosystem

O-GMIT (Outil de Gestion des Médias et d'Ingestion Technique) est un écosystème de 4 briques logicielles interconnectées qui automatisent l'intégralité de la chaîne de post-production.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                                                                                 │
│                            O-GMIT ECOSYSTEM v11                                 │
│                       "Du Rush au Film, Automatisé"                             │
│                                                                                 │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                 │
│   TERRAIN                       SERVEUR (NAS)                   POST-PRODUCTION │
│                                                                                 │
│   ┌─────────────┐                                                               │
│   │   Carte     │                                                               │
│   │  SD/CFex    │──┐                                                            │
│   └─────────────┘  │           ┌───────────────────────────────────────┐        │
│                    │           │                                       │        │
│   ┌─────────────┐  │           │            BRIQUE 1                   │        │
│   │   Agent     │──┼──────────▶│         RUSHES BACKUP                 │        │
│   │   macOS     │  │  rsync    │          ✅ v11.1.1                   │        │
│   │  (Python)   │  │  +hash    │                                       │        │
│   └─────────────┘  │           │  ┌─────────┐    ┌─────────────────┐   │        │
│                    │           │  │   API   │◀──▶│   Dashboard     │   │        │
│   ┌─────────────┐  │           │  │ FastAPI │    │     React       │   │        │
│   │   Agent     │──┘           │  │ :9000   │    │    :8501        │   │        │
│   │    PWA      │   chunked    │  └────┬────┘    └─────────────────┘   │        │
│   │(Navigateur) │──────────────│───────┤                               │        │
│   └─────────────┘   upload     │       │                               │        │
│                                │  ┌────▼─────┐   ┌─────────────────┐   │        │
│                                │  │ state.py │   │ files_index.db  │   │        │
│                                │  │tasks.json│   │   (SQLite)      │   │        │
│                                │  └──────────┘   └─────────────────┘   │        │
│                                │                                       │        │
│                                └───────────────────┬───────────────────┘        │
│                                                    │                            │
│                                                    │ Fichiers indexés           │
│                                                    │ + métadonnées              │
│                                                    ▼                            │
│                                ┌───────────────────────────────────────┐        │
│                                │                                       │        │
│                                │            BRIQUE 2                   │        │
│   /O-GMIT_Data/                │       RUSHES PREPARATION              │        │
│   └─PROJECT/                   │           📋 Planifié                 │        │
│     └─RUSHES/                  │                                       │        │
│       └─2025-12-03/            │  • Liens symboliques vers rushes      │        │
│         └─REMI/                │  • Structure propre pour monteur      │        │
│           └─DJI_01_...         │  • Filtrage fichiers système          │        │
│                                │                                       │        │
│                                └───────────────────┬───────────────────┘        │
│                                                    │                            │
│   ┌─────────────┐                                  │ Annotations                │
│   │   Cadreur   │                                  │ liées aux fichiers         │
│   │   Notes     │                                  ▼                            │
│   │  (App PWA)  │─────────────▶┌───────────────────────────────────────┐        │
│   └─────────────┘              │                                       │        │
│                                │            BRIQUE 3                   │        │
│                                │        OPERATORS NOTES                │        │
│                                │           📋 Planifié                 │        │
│                                │                                       │        │
│                                │  • Notes terrain offline-first        │        │
│                                │  • Matching note → fichier (IA)       │        │
│                                │  • Sync multi-cadreurs                │        │
│                                │                                       │        │
│                                └───────────────────┬───────────────────┘        │
│                                                    │                            │
│                                                    │ Projet structuré           │
│                                                    │ + annotations              │
│                                                    ▼                            │
│                                ┌───────────────────────────────────────┐        │
│                                │                                       │        │
│                                │            BRIQUE 4                   │   ┌────┴────┐
│                                │       EDITOR ASSISTANT                │   │PREMIERE │
│                                │           📋 Planifié                 │──▶│  PRO    │
│                                │                                       │   └─────────┘
│                                │  • Génération XML FCP7                │        │
│                                │  • Multicam auto-synchronisé          │        │
│                                │  • LUTs par profil caméra             │        │
│                                │  • Métadonnées dans markers           │        │
│                                │                                       │        │
│                                └───────────────────────────────────────┘        │
│                                                                                 │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Les 4 Briques Logicielles

### 2.1 BRIQUE 1 : Rushes Backup (O-GMIT Core)

**Statut** : ✅ En production (v11.1.1)

**Responsabilité** : Sauvegarder les rushes vidéo depuis les cartes mémoire vers le NAS avec vérification d'intégrité complète.

#### Architecture détaillée

```
                              ┌─────────────────────────────────────────────────────────┐
                              │                    NAS SYNOLOGY                          │
                              │                  192.168.1.200                           │
┌─────────────────┐           │                                                          │
│                 │           │  ┌────────────────────────────────────────────────────┐  │
│  Agent macOS    │           │  │                    API SERVER                       │  │
│  ─────────────  │   rsync   │  │                   (FastAPI)                         │  │
│  • card_scanner │──────────▶│  │                   Port 9000                         │  │
│  • worker.py    │   +hash   │  │                                                     │  │
│  • poller.py    │           │  │  ┌─────────┐  ┌─────────┐  ┌─────────────────────┐  │  │
│                 │◀──────────│  │  │ routes/ │  │ state.py│  │   files_index.py    │  │  │
│  Heartbeat 10s  │   orders  │  │  │ jobs.py │  │ RLock   │  │   SQLite + HashMap  │  │  │
│                 │           │  │  │cards.py │  │ backup  │  │   60+ fichiers      │  │  │
└─────────────────┘           │  │  └─────────┘  └─────────┘  └─────────────────────┘  │  │
                              │  │                                                     │  │
┌─────────────────┐           │  │  ┌─────────────┐  ┌──────────────────────────────┐  │  │
│                 │  chunked  │  │  │ upload.py   │  │     transfer_scanner.py      │  │  │
│  Agent PWA      │  upload   │  │  │ • chunks    │  │  • Scan dossiers destination │  │  │
│  ─────────────  │──────────▶│  │  │ • assembled │  │  • transferred_size réel     │  │  │
│  • JavaScript   │           │  │  │ • verify    │  │  • Thread background 10s     │  │  │
│  • Navigateur   │◀──────────│  │  └─────────────┘  └──────────────────────────────┘  │  │
│  • iOS/Android  │   status  │  │                                                     │  │
│                 │           │  └────────────────────────────────────────────────────┘  │
│  Heartbeat 10s  │           │                                                          │
└─────────────────┘           │  ┌────────────────────────────────────────────────────┐  │
                              │  │                 DASHBOARD REACT                     │  │
┌─────────────────┐           │  │                    Port 8501                        │  │
│                 │           │  │                                                     │  │
│  Dashboard      │◀─────────▶│  │  ┌───────────┐  ┌───────────┐  ┌───────────────┐   │  │
│  ─────────────  │  polling  │  │  │ Sidebar   │  │ JobCard   │  │CreateJobForm  │   │  │
│  • Monitoring   │   2s      │  │  │ • Agents  │  │ • Status  │  │ • Dialogs     │   │  │
│  • Actions      │           │  │  │ • Stats   │  │ • Actions │  │ • Validation  │   │  │
│  • Historique   │           │  │  └───────────┘  └───────────┘  └───────────────┘   │  │
│                 │           │  │                                                     │  │
└─────────────────┘           │  └────────────────────────────────────────────────────┘  │
                              │                                                          │
                              │  ┌────────────────────────────────────────────────────┐  │
                              │  │                   STOCKAGE                          │  │
                              │  │               /volume1/O-GMIT_Data                  │  │
                              │  │                                                     │  │
                              │  │  PROJECT_2026/                                      │  │
                              │  │  └─ RUSHES/                                         │  │
                              │  │     └─ 2025-12-03/                                  │  │
                              │  │       └─ REMI/                                      │  │
                              │  │         └─ DJI_01_Ronin4D_REMI_2025-12-03/          │  │
                              │  │           ├─ DCIM/                                  │  │
                              │  │           │  └─ *.MP4, *.MOV                        │  │
                              │  │           └─ .manifest.mhl                          │  │
                              │  │                                                     │  │
                              │  └────────────────────────────────────────────────────┘  │
                              └─────────────────────────────────────────────────────────┘
```

#### Composants v11.1.1

| Composant | Technologie | Rôle | Fichiers clés |
|-----------|-------------|------|---------------|
| **API Server** | FastAPI (Python) | Cerveau central, gestion d'état, orchestration | `main.py`, `state.py` |
| **Dashboard** | React + TypeScript | Interface admin, monitoring temps réel | `App.tsx`, `JobCard.tsx` |
| **Agent macOS** | Python + rsync | Transfert natif haute performance (~200 Mo/s) | `worker.py`, `card_scanner.py` |
| **Agent PWA** | JavaScript vanilla | Upload depuis navigateur (iOS/Android/Desktop) | `index.html`, `app.js` |
| **Transfer Scanner** | Python Thread | Calcul temps réel de la progression | `transfer_scanner.py` |
| **files_index.db** | SQLite + HashMap | Index des fichiers transférés (O(1) lookup) | `files_index.py` |

#### Flux de données

```
1. DÉTECTION CARTE
   Agent → POST /api/cards/identify
   ├─ Signature: hash des 5 premiers fichiers
   └─ Réponse: NEW | DUPLICATE | DELTA | RESUMABLE

2. CRÉATION JOB (Dashboard)
   User → Dialog confirmation → POST /api/jobs/create
   ├─ Calcul final_path côté serveur
   └─ Job status: PENDING

3. TRANSFERT
   Agent macOS: rsync --checksum → RUNNING
   Agent PWA: chunks → assembled/ → RUNNING
   ├─ Update progression toutes les 2s
   └─ Transfer Scanner: calcul transferred_size réel

4. VÉRIFICATION
   POST /api/jobs/verify
   ├─ Comparaison hash source/destination
   └─ Status: VERIFIED_OK | CORRUPTED

5. INDEXATION
   Fichiers → files_index.db
   └─ Détection doublons future
```

#### Statuts des jobs

| Statut | Description | Actions possibles |
|--------|-------------|-------------------|
| `PENDING` | Job créé, en attente | Start, Cancel |
| `RUNNING` | Transfert en cours | Pause, Cancel |
| `PAUSED` | En pause | Resume, Cancel |
| `TRANSFER_COMPLETE` | Transfert terminé, en attente vérif | - (transitoire) |
| `VERIFYING_SERVER` | Vérification hash | - |
| `VERIFIED_OK` | Succès complet | Archive, Eject |
| `FAILED` | Échec transfert | Retry (si carte) |
| `CORRUPTED` | Hash mismatch | Repair (si carte) |
| `DISCONNECTED` | Agent perdu | Wait, Archive |
| `CANCELLED` | Annulé manuellement | Delete |

> **Note**: `TRANSFER_COMPLETE` est un statut transitoire entre la fin du transfert
> (signalée par l'agent) et le début de la vérification (serveur). Un job bloqué
> à ce statut indique un problème côté serveur.

#### Données produites

```
/volume1/O-GMIT_Data/
├── PROJECT_2026/
│   ├── RUSHES/
│   │   └── 2025-12-03/
│   │       └── REMI/
│   │           └── DJI_01_Ronin4D_REMI_2025-12-03/
│   │               ├── DCIM/
│   │               │   └── *.MP4
│   │               └── .manifest.mhl  ← Hash de chaque fichier
│
/volume1/O-GMIT_Server/data/
├── tasks.json              ← Jobs actifs + historique récent
├── files_index.db          ← Index SQLite (60+ fichiers, 6 cartes)
├── api.log                 ← Logs rotatifs
└── backups/                ← Sauvegardes automatiques 24h
```

---

### 2.2 BRIQUE 2 : Rushes Preparation + Proxy Factory

**Statut** : 📋 Planifié (développement prévu décembre 2025)

**Responsabilité** : Organiser les rushes bruts en une arborescence propre pour le monteur et générer des fichiers proxy légers pour le montage offline.

#### 2.2.1 Objectifs

| Module | Fonction | Priorité |
|--------|----------|----------|
| **Rush Detection** | Distinguer les vrais rushes des fichiers système/metadata | Haute |
| **Organization** | Structure propre par jour/cadreur/caméra (liens symboliques) | Haute |
| **Proxy Factory** | Génération automatique de proxies 720p HEVC 10-bit | **Très Haute** |

#### 2.2.2 Architecture Proxy Factory

Le Proxy Factory est le cœur de la Brique 2. Il génère des fichiers proxy légers permettant un montage fluide sur portable, tout en préservant fidèlement les couleurs S-Log3.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              PROXY FACTORY                                       │
│                        Hardware: Intel QSV Gen12                                 │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│   INPUT                        PROCESSING                         OUTPUT        │
│                                                                                  │
│   ┌───────────────┐       ┌──────────────────────────────┐    ┌──────────────┐  │
│   │ Source S-Log3 │       │       DOCKER CONTAINER       │    │ Proxy 720p   │  │
│   │ 4K/6K/8K      │       │                              │    │ HEVC 10-bit  │  │
│   │ 10-bit        │       │  ┌────────────────────────┐  │    │ S-Log3       │  │
│   │ *.MXF/*.MP4   │──────▶│  │       FFmpeg QSV       │  │───▶│ ~2 Mo/s      │  │
│   │               │       │  │   hevc_qsv encoder     │  │    │              │  │
│   └───────────────┘       │  │   vpp_qsv scaler       │  │    └──────────────┘  │
│                           │  └────────────────────────┘  │                      │
│   Types supportés:        │                              │    Caractéristiques: │
│   • Sony XAVC S-Log3      │  ┌────────────────────────┐  │    • 1280x720        │
│   • DJI D-Log/HLG         │  │    /dev/dri/renderD128 │  │    • Main10 profile  │
│   • Blackmagic BRAW       │  │    Intel Xe-LP GPU     │  │    • Global Quality  │
│   • Canon CLog3           │  │    Hardware Acceleration│  │      25 (visually   │
│   • RED (.R3D)            │  └────────────────────────┘  │      lossless)       │
│                           │                              │    • GOP 24          │
│                           │  ┌────────────────────────┐  │    • AAC 128kbps     │
│                           │  │    GNU Parallel        │  │    • tag hvc1       │
│                           │  │    2-3 jobs concurrents│  │      (Apple compat)  │
│                           │  └────────────────────────┘  │                      │
│                           │                              │                      │
│                           └──────────────────────────────┘                      │
│                                                                                  │
│   PERFORMANCE CIBLE: >15x temps réel (360 fps pour source 24fps)                │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

#### 2.2.3 Pipeline FFmpeg QSV

**Principe : Strict Color Passthrough** - Les couleurs S-Log3 sont préservées exactement sans aucun tone-mapping. Le coloriste appliquera les LUTs manuellement dans Premiere/DaVinci.

```bash
# Commande FFmpeg référence (Intel QSV Gen12)
ffmpeg -y -hide_banner \
  -init_hw_device qsv=hw:/dev/dri/renderD128 \
  -filter_hw_device hw \
  -hwaccel qsv \
  -hwaccel_output_format qsv \
  -i "INPUT_SOURCE_SLOG3.MXF" \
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
  "OUTPUT_PROXY_720P.MP4"
```

**Points techniques critiques** :

| Paramètre | Valeur | Justification |
|-----------|--------|---------------|
| `vpp_qsv` | w=1280:h=720:format=p010le | Scaling 10-bit hardware (pas `scale_qsv` qui échoue en 10-bit) |
| `-low_power 1` | VDENC | Encodeur hardware basse conso, plus rapide |
| `-global_quality 25` | CQP mode | Qualité constante, visuellement lossless pour proxy |
| `-g 24` | GOP 24 | Timeline scrubbing précis dans NLE |
| `-color_trc unspecified` | Pas de tone-mapping | S-Log3 passthrough strict |
| `-tag:v hvc1` | Tag Apple | Compatibilité QuickTime/Premiere |

#### 2.2.4 Architecture Logicielle

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           BRIQUE 2 - SERVICES                                    │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│   ┌────────────────────────────────────────────────────────────────────────┐    │
│   │                        ORCHESTRATOR SERVICE                             │    │
│   │                      (Python + FastAPI routes)                          │    │
│   │                                                                         │    │
│   │  POST /api/preparation/start    → Déclenche préparation                 │    │
│   │  GET  /api/preparation/status   → Progression par étape                 │    │
│   │  POST /api/proxy/queue          → Ajoute fichiers à encoder             │    │
│   │  GET  /api/proxy/status         → État file d'attente                   │    │
│   └──────────────────────────────────────────────┬──────────────────────────┘    │
│                                                  │                               │
│              ┌───────────────────────────────────┼───────────────────────┐       │
│              │                                   │                       │       │
│              ▼                                   ▼                       ▼       │
│   ┌────────────────────┐          ┌────────────────────┐    ┌────────────────┐  │
│   │  RUSH DETECTOR     │          │   PROXY FACTORY    │    │  ORGANIZER     │  │
│   │                    │          │                    │    │                │  │
│   │  • Analyse taille  │          │  • Docker container│    │  • Symlinks    │  │
│   │  • Extension       │          │  • FFmpeg QSV      │    │  • Structure   │  │
│   │  • Durée (ffprobe) │          │  • GNU Parallel    │    │  • Filtrage    │  │
│   │  • Ratio vidéo     │          │  • Queue Redis     │    │  • Validation  │  │
│   │                    │          │                    │    │                │  │
│   │  Outputs:          │          │  Outputs:          │    │  Outputs:      │  │
│   │  • is_rush: bool   │          │  • proxy.mp4       │    │  • /EDIT/...   │  │
│   │  • confidence      │          │  • thumbnail.jpg   │    │  • manifest    │  │
│   └────────────────────┘          └────────────────────┘    └────────────────┘  │
│                                                                                  │
│   ┌────────────────────────────────────────────────────────────────────────┐    │
│   │                            STORAGE                                      │    │
│   │                                                                         │    │
│   │  /volume1/O-GMIT_Data/                     /volume1/EDIT/               │    │
│   │  └── PROJECT/                              └── PROJECT/                 │    │
│   │      ├── RUSHES/ (originaux Brique 1)          ├── DAY_01/              │    │
│   │      │   └── 2025-12-03/                       │   ├── REMI_FX3/        │    │
│   │      │       └── REMI/                         │   │   ├── 001.MP4 → ln │    │
│   │      │           └── DJI_01.../                │   │   └── 001_proxy.mp4│    │
│   │      └── PROXIES/                              │   └── SANDRO_R4D/      │    │
│   │          └── 2025-12-03/                       └── DAY_02/              │    │
│   │              └── *.proxy.mp4                       └── ...              │    │
│   │                                                                         │    │
│   └────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

#### 2.2.5 Déploiement Docker

```yaml
# docker-compose.yml (nouveau service)
services:
  proxy-factory:
    image: ogmit/proxy-factory:latest
    container_name: ogmit-proxy-factory
    devices:
      - /dev/dri:/dev/dri    # Accès GPU Intel
    volumes:
      - /volume1/O-GMIT_Data:/data:ro     # Sources (lecture seule)
      - /volume1/PROXIES:/output          # Proxies générés
      - /volume1/O-GMIT_Server/config:/config:ro
    environment:
      - PARALLEL_JOBS=2      # 2-3 optimal pour QSV
      - QUALITY=25
      - OUTPUT_HEIGHT=720
    depends_on:
      - api
```

#### 2.2.6 Critères Rush Detection

| Type fichier | Critères "rush vidéo" | Action |
|--------------|----------------------|--------|
| `.MP4/.MOV/.MXF` | >100 Mo ET durée >5s | ✅ Rush → proxy + symlink |
| `.MP4/.MOV` | <100 Mo OU durée <5s | ❓ Vérifier (peut être clip court important) |
| `.JPG/.ARW/.DNG` | Photo | ⚠️ Copie sans proxy |
| `.XML/.BIM/.THM` | Metadata | ❌ Ignorer (pas dans structure montage) |
| `.DS_Store/._*` | Système | ❌ Ignorer toujours |

#### 2.2.7 Métriques de Succès Brique 2

| Métrique | Cible | Méthode de mesure |
|----------|-------|-------------------|
| Vitesse proxy | >15x temps réel | FFmpeg logs (fps / source fps) |
| Qualité visuelle | VMAF >95 | Comparaison source vs proxy |
| Color accuracy | ΔE <1 | Mesure colorimétrique S-Log3 |
| Throughput | 2 To/jour de rushes | Tests charge réels |
| Structure OK | 100% rushes accessibles | Validation symlinks |

---

### 2.3 BRIQUE 3 : Operators Notes

**Statut** : 📋 Planifié

**Responsabilité** : Permettre aux cadreurs d'annoter leurs prises pendant ou après le tournage, et lier ces notes aux fichiers vidéo correspondants.

**Cas d'usage** :
> "J'ai filmé une moto qui doublait une autre moto, devant un magnifique coucher de soleil aujourd'hui vers 19h30 et il y avait aussi Sandro qui a filmé cette scène sous un autre angle"

**Défis techniques** :
1. **Identification du rush** : Matching note → fichier (timecode, numéro clip, IA)
2. **Multi-caméra** : Identifier les plans filmés par plusieurs cadreurs
3. **Interface terrain** : App mobile simple utilisable avec des gants, en plein soleil
4. **Offline-first** : Fonctionner sans connexion, sync quand réseau disponible

---

### 2.4 BRIQUE 4 : Editor Assistant (Premiere Pro Integration)

**Statut** : 📋 Planifié (le plus complexe)

**Responsabilité** : Générer automatiquement un projet Premiere Pro avec :
- Tous les rushes importés et organisés en bins
- Les séquences multicam pré-synchronisées
- Les LUTs appliquées selon le profil caméra
- Les métadonnées des clips (cadreur, notes)

**Contraintes techniques** :
- API ExtendScript obsolète en septembre 2026, migration vers UXP
- Pas d'API multicam native → génération XML FCP7
- Architecture hybride : Python (cerveau) + ExtendScript (mains)

---

## 3. Principes d'Architecture

### 3.1 "Le Serveur décide, l'Agent obéit"

| Composant | Rôle |
|-----------|------|
| **Serveur** | Cerveau - Décide, pilote, détient la vérité |
| **Agent** | Bras - Obéit, informe, exécute |

L'agent ne décide **jamais** :
- ❌ Si une carte est un doublon
- ❌ Du chemin de destination (`final_path`)
- ❌ De reprendre un transfert échoué
- ❌ De changer le statut d'un job

### 3.2 Modularité

Chaque brique est **indépendante** et peut fonctionner seule :
- Brique 1 seule = Backup fonctionnel ✅
- Brique 1 + 2 = Backup + Organisation
- Brique 1 + 2 + 3 = Backup + Organisation + Notes
- Toutes = Pipeline complet

### 3.3 Données Immuables

Les fichiers originaux ne sont **jamais modifiés** :
- Brique 1 : Copie avec vérification hash
- Brique 2 : Liens symboliques (pas de copie)
- Brique 3 : Annotations dans DB séparée
- Brique 4 : Génération projet Premiere (fichiers sources intacts)

### 3.4 API First

Toutes les fonctionnalités sont exposées via API REST :
- Permet l'intégration avec d'autres outils
- Facilite les tests automatisés
- Découple frontend/backend

---

## 4. Stack Technique

### Backend (toutes briques)

| Composant | Technologie | Justification |
|-----------|-------------|---------------|
| API | FastAPI (Python) | Async, rapide, OpenAPI auto |
| Base de données | SQLite | Léger, portable, performant |
| File system | Python + rsync | Robuste, checksums |
| Métadonnées | ffprobe + ExifTool | Standard industrie |

### Frontend

| Composant | Technologie | Justification |
|-----------|-------------|---------------|
| Dashboard | React + TypeScript | Performant, typé, écosystème |
| Agent PWA | Vanilla JS | Léger, pas de build, offline |
| Notes App | PWA (à définir) | Offline-first, installable |

---

## 5. Métriques de Succès

### Brique 1 (Backup) - ✅ Atteint
- [x] Transfert 500 Go en < 30 min (atteint : ~200 Mo/s)
- [x] 0 fichier corrompu (vérification hash xxHash64)
- [x] Reprise après interruption fonctionnelle
- [x] Multi-agents (macOS + PWA) simultanés

### Brique 2 (Preparation)
- [ ] Génération structure 100k fichiers en < 5 min
- [ ] 100% des fichiers vidéo accessibles via symlinks
- [ ] 0 fichier système dans la structure de montage

### Brique 3 (Notes)
- [ ] Saisie note en < 30 secondes
- [ ] Matching automatique > 70% de précision
- [ ] Sync offline → online en < 10 secondes

### Brique 4 (Editor Assistant)
- [ ] Génération projet Premiere en < 10 min
- [ ] 100% des clips avec bonne LUT
- [ ] Multicam synchronisé par timecode

---

## 6. Conclusion

O-GMIT n'est pas un simple outil de backup, c'est un **écosystème de post-production automatisée**. La brique 1 (Rushes Backup) en v11.1.1 constitue des fondations solides et éprouvées sur lesquelles s'appuieront les briques suivantes.

L'architecture modulaire et l'approche API-first garantissent que chaque brique peut évoluer indépendamment tout en s'intégrant parfaitement dans l'ensemble.

---

*Document créé le 28/11/2025*
*Dernière mise à jour : 03/12/2025 (Architecture v2.1 - Brique 2 détaillée avec Proxy Factory)*

🤖 Generated with [Claude Code](https://claude.com/claude-code)
