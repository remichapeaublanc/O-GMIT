# O-GMIT : Architecture Globale et Vision Long Terme

**Version**: 2.0
**Date**: 3 décembre 2025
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
| `VERIFYING_SERVER` | Vérification hash | - |
| `VERIFIED_OK` | Succès complet | Archive, Eject |
| `FAILED` | Échec transfert | Retry (si carte) |
| `CORRUPTED` | Hash mismatch | Repair (si carte) |
| `DISCONNECTED` | Agent perdu | Wait, Archive |
| `CANCELLED` | Annulé manuellement | Delete |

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

### 2.2 BRIQUE 2 : Rushes Preparation

**Statut** : 📋 Planifié

**Responsabilité** : Organiser les rushes bruts en une arborescence propre et logique pour le monteur, en utilisant des liens symboliques (pas de duplication de données).

**Objectifs** :
1. Créer une structure de dossiers par jour/cadreur/caméra
2. Filtrer les petits fichiers (thumbnails, metadata) → seulement les vrais rushes
3. Générer des liens symboliques vers les fichiers originaux
4. Préparer les dossiers pour import Premiere Pro

**Architecture envisagée** :
```
┌────────────────┐         ┌────────────────┐
│  files_index   │────────▶│   Preparation  │
│     .db        │         │    Service     │
└────────────────┘         └───────┬────────┘
                                   │
                                   ▼
                    ┌──────────────────────────┐
                    │  /Volumes/EDIT/          │
                    │  └── PROJECT_2026/       │
                    │      ├── DAY_01/         │
                    │      │   ├── REMI_FX3/   │
                    │      │   │   ├── 001.MP4 → symlink
                    │      │   │   └── 002.MP4 → symlink
                    │      │   └── SANDRO_R4D/ │
                    │      │       └── ...     │
                    │      └── DAY_02/         │
                    │          └── ...         │
                    └──────────────────────────┘
```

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
*Dernière mise à jour : 03/12/2025 (v11.1.1)*

🤖 Generated with [Claude Code](https://claude.com/claude-code)
