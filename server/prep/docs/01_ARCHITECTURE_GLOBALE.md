# O-GMIT Brique 2 : Rushes Preparation - Rapport d'Architecture

**Version** : 1.0 - Draft
**Date** : 6 décembre 2025
**Auteur** : Rémi Chapeaublanc & Claude Code

---

## Table des matières

1. [Résumé exécutif](#1-résumé-exécutif)
2. [Analyse des besoins](#2-analyse-des-besoins)
3. [Principes d'architecture](#3-principes-darchitecture)
4. [Architecture globale](#4-architecture-globale)
5. [Module 1 : Rush Detector](#5-module-1--rush-detector)
6. [Module 2 : Metadata Extractor](#6-module-2--metadata-extractor)
7. [Module 3 : Files Organizer](#7-module-3--files-organizer)
8. [Module 4 : Proxy Factory](#8-module-4--proxy-factory)
9. [Base de données Media Index](#9-base-de-données-media-index)
10. [Interface utilisateur](#10-interface-utilisateur)
11. [Intégration avec la Brique 1](#11-intégration-avec-la-brique-1)
12. [Déploiement Docker](#12-déploiement-docker)
13. [Roadmap d'implémentation](#13-roadmap-dimplémentation)
14. [Annexes techniques](#14-annexes-techniques)

---

## ⚠️ DOCUMENTS DE RÉFÉRENCE OBLIGATOIRES

**Avant toute implémentation, consulter** :

| Document | Contenu |
|----------|---------|
| `docs/specs/SPECS_PROXY_PREMIERE_PRO.md` | Contraintes proxies Premiere Pro (audio, nommage, MOV) |
| `docs/specs/SPECS_FFPROBE_METADATA.md` | Extraction métadonnées par fabricant (Sony, DJI, GoPro, Canon) |
| `docs/specs/SPECS_FILTRAGE_RUSHES.md` | Filtrage rushes vs fichiers parasites par fabricant |

**Points critiques** :
- **FFprobe seul est INSUFFISANT** pour les profils Log → Parser XML sidecars (Sony) et XMP (Canon)
- **Audio proxy** : `-map 0:a -c:a copy` (OBLIGATOIRE pour Premiere Pro)
- **Conteneur** : MOV (pas MP4) avec suffixe `_Proxy`
- **Sony XML sidecars** : CONSERVER pour le spanning (clips segmentés)
- **Sony S03, DJI LRF, GoPro LRV** : Proxies à renommer en `_Proxy`
- **GoPro chapitrage** : Regex obligatoire pour regrouper les chapitres

---

## 1. Résumé exécutif

### 1.1 Objectif

La Brique 2 "Rushes Preparation" transforme le chaos des rushes bruts sauvegardés par la Brique 1 en un ensemble organisé, indexé et prêt pour le montage. Elle répond à trois questions fondamentales :

1. **Qu'est-ce qui est un rush ?** → Filtrage intelligent des vrais fichiers vidéo
2. **Que contient ce rush ?** → Extraction exhaustive des métadonnées
3. **Comment le rendre utilisable ?** → Organisation logique + génération de proxies

### 1.2 Périmètre fonctionnel

| Fonction | Description | Priorité |
|----------|-------------|----------|
| **Rush Detection** | Identifier les vrais rushes vs fichiers système/miniatures | Haute |
| **Metadata Extraction** | Extraire caméra, codec, fps, timecode, couleur, etc. | Haute |
| **Duplicate Detection** | Identifier les vrais doublons (hash identique) | Moyenne |
| **Files Organization** | Créer une structure monteur via symlinks configurables | Haute |
| **Proxy Factory** | Génération batch de proxies HEVC 10-bit 720p | **Critique** |
| **Reporting** | Dashboard de suivi et rapports visuels | Moyenne |

### 1.3 Contrainte d'indépendance

**Principe fondamental** : La Brique 2 doit pouvoir fonctionner de manière **totalement autonome**. Si la Brique 1 crashe, la Brique 2 continue son travail sur les fichiers déjà présents. Si la Brique 2 crashe, la Brique 1 continue les sauvegardes.

Communication inter-briques : **événementielle et asynchrone** (pas de dépendance directe).

---

## 2. Analyse des besoins

### 2.1 Le problème du tri des rushes

Sur une carte mémoire professionnelle, les vrais rushes représentent souvent moins de 10% des fichiers :

```
Carte SD 128 Go (exemple Sony A7S III)
├── DCIM/
│   ├── 100MSDCF/
│   │   ├── C0001.MP4         ← RUSH RÉEL (2.5 Go)
│   │   ├── C0001M01.XML      ← Métadonnées Sony
│   │   ├── C0001M01.THM      ← Miniature (inutile)
│   │   ├── C0001S01.MP4      ← PROXY CAMÉRA (50 Mo) ← PIÈGE !
│   │   ├── C0002.MP4         ← RUSH RÉEL
│   │   └── ...
│   └── PRIVATE/
│       └── M4ROOT/           ← Base de données caméra
│           ├── CLIP/
│           │   └── *.BIM     ← Index caméra
│           └── MEDIAPRO.XML
├── MISC/
│   └── .DS_Store             ← Fichier système
└── .Spotlight-V100/          ← Index Spotlight
```

**Le piège majeur** : Les fichiers `*S01.MP4` (suffix "S" pour Sony) sont des **proxies générés par la caméra** pour la prévisualisation sur l'écran LCD. Ils ont la même extension `.MP4` que les rushes mais ne sont que des versions ultra-compressées (720p, H.264 8-bit bas débit). Les importer comme rushes polluerait le projet de montage.

### 2.2 La complexité des métadonnées

Les métadonnées d'un rush peuvent provenir de **5 sources différentes** :

| Source | Fiabilité | Exemples |
|--------|-----------|----------|
| **Conteneur MP4/MOV** | Haute | Durée, création, codec |
| **Flux vidéo (headers)** | Haute | Résolution, fps, profil couleur |
| **Fichiers sidecar** | Variable | .XML Sony, .BIM, .CRM Canon |
| **Structure Brique 1** | Certaine | Cadreur, caméra, date (du path) |
| **Nom du fichier** | Faible | Parfois numéro de clip |

**Problème des conflits** : Que faire si le fichier XML dit "24 fps" mais le conteneur dit "23.976 fps" ?

→ Solution : Système de **confiance graduée** avec priorité aux sources les plus fiables.

### 2.3 L'unicité des fichiers

Un même fichier vidéo peut apparaître plusieurs fois :
- **Backup redondant** : Même carte sauvegardée 2 fois par erreur
- **Reprise de numérotation** : Deux cartes différentes avec `C0001.MP4`
- **Même contenu, paths différents** : Après réorganisation manuelle

L'identification unique doit reposer sur le **contenu** (hash), pas sur le nom.

### 2.4 Les besoins du monteur

Le monteur ne veut pas naviguer dans :
```
/O-GMIT_Data/PROJECT/RUSHES/2025-12-03/REMI/DJI_01_Ronin4D_REMI_2025-12-03/DCIM/100MSDCF/
```

Il veut :
```
/EDIT/PROJECT/
├── DAY_01/
│   ├── REMI_FX3/
│   │   ├── 001_C0001.MP4 → (symlink vers original)
│   │   └── 001_C0001_Proxy.mov
│   └── SANDRO_R4D/
├── DAY_02/
└── PROXIES/
    └── (structure miroir avec tous les proxies)
```

**Flexibilité requise** : Le monteur doit pouvoir choisir sa structure (par jour, par cadreur, par caméra, plate, etc.).

---

## 3. Principes d'architecture

### 3.1 Indépendance et résilience

```
                    ┌─────────────────────────────────────────────────┐
                    │                   MESSAGE QUEUE                  │
                    │               (Redis ou fichier JSON)            │
                    └────────────────────────┬────────────────────────┘
                                             │
         ┌───────────────────────────────────┼───────────────────────────────────┐
         │                                   │                                   │
         ▼                                   ▼                                   ▼
┌─────────────────┐               ┌─────────────────┐               ┌─────────────────┐
│                 │               │                 │               │                 │
│    BRIQUE 1     │               │    BRIQUE 2     │               │    BRIQUE 3     │
│  Rushes Backup  │ ─ ─ événement │   Preparation   │ ─ ─ événement │ Operators Notes │
│                 │    "backup    │                 │   "indexed"   │                 │
│   (autonome)    │   completed"  │   (autonome)    │               │   (autonome)    │
│                 │               │                 │               │                 │
└─────────────────┘               └─────────────────┘               └─────────────────┘
```

**Règle** : Chaque brique :
- A sa propre base de données
- A son propre processus/container
- Peut démarrer/s'arrêter indépendamment
- Communique uniquement via événements asynchrones

### 3.2 Architecture modulaire interne

La Brique 2 est elle-même composée de **4 modules indépendants** :

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              BRIQUE 2 : RUSHES PREPARATION                       │
│                                                                                  │
│   ┌─────────────────┐   ┌─────────────────┐   ┌─────────────────┐              │
│   │  RUSH DETECTOR  │──▶│METADATA EXTRACTOR│──▶│FILES ORGANIZER │              │
│   │                 │   │                 │   │                 │              │
│   │ • Filtrage      │   │ • FFprobe       │   │ • Symlinks      │              │
│   │ • Classification│   │ • ExifTool      │   │ • Templates     │              │
│   │ • Scoring       │   │ • Sidecar XML   │   │ • Validation    │              │
│   └────────┬────────┘   └────────┬────────┘   └────────┬────────┘              │
│            │                     │                     │                        │
│            └─────────────────────┼─────────────────────┘                        │
│                                  ▼                                              │
│                     ┌───────────────────────┐                                   │
│                     │     MEDIA INDEX DB    │                                   │
│                     │       (SQLite)        │                                   │
│                     └───────────┬───────────┘                                   │
│                                 │                                               │
│                                 ▼                                               │
│                     ┌───────────────────────┐                                   │
│                     │    PROXY FACTORY      │                                   │
│                     │                       │                                   │
│                     │ • Docker FFmpeg QSV   │                                   │
│                     │ • GNU Parallel        │                                   │
│                     │ • Queue Redis         │                                   │
│                     └───────────────────────┘                                   │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 3.3 Données immuables

**Les fichiers originaux ne sont JAMAIS modifiés.**

- Rush Detection : lecture seule
- Metadata Extraction : lecture seule
- Files Organizer : création de symlinks (pas de copie)
- Proxy Factory : création de nouveaux fichiers dans un dossier séparé

### 3.4 Idempotence

Chaque opération peut être relancée plusieurs fois avec le même résultat :
- Re-scanner un fichier déjà scanné → mise à jour des métadonnées
- Re-créer un symlink existant → écrasement silencieux
- Re-générer un proxy existant → skip automatique (sauf force)

---

## 4. Architecture globale

### 4.1 Vue d'ensemble

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                                 NAS SYNOLOGY                                         │
│                               192.168.1.200                                          │
│                                                                                      │
│  ┌─────────────────────────────────────────────────────────────────────────────┐    │
│  │                           DOCKER NETWORK                                     │    │
│  │                                                                              │    │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │    │
│  │  │ ogmit-api    │  │ ogmit-prep   │  │ ogmit-proxy  │  │ ogmit-dash   │     │    │
│  │  │   :9000      │  │   :9010      │  │  (worker)    │  │   :8501      │     │    │
│  │  │              │  │              │  │              │  │              │     │    │
│  │  │ Brique 1 API │  │ Brique 2 API │  │Proxy Factory │  │  Dashboard   │     │    │
│  │  │  (FastAPI)   │  │  (FastAPI)   │  │   (FFmpeg)   │  │   (React)    │     │    │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └──────────────┘     │    │
│  │         │                 │                 │                                │    │
│  │         │    ┌────────────┴────────────┐    │                                │    │
│  │         │    │                         │    │                                │    │
│  │         ▼    ▼                         ▼    ▼                                │    │
│  │  ┌──────────────────────────────────────────────────┐                        │    │
│  │  │                    REDIS                          │                        │    │
│  │  │            (Message Queue + Cache)                │                        │    │
│  │  │                                                   │                        │    │
│  │  │  • Events: backup_completed, file_indexed         │                        │    │
│  │  │  • Queue: proxy_jobs                              │                        │    │
│  │  │  • Cache: metadata, thumbnails                    │                        │    │
│  │  └───────────────────────────────────────────────────┘                        │    │
│  │                                                                              │    │
│  └─────────────────────────────────────────────────────────────────────────────┘    │
│                                                                                      │
│  ┌─────────────────────────────────────────────────────────────────────────────┐    │
│  │                              STORAGE                                         │    │
│  │                                                                              │    │
│  │  /volume1/O-GMIT_Data/              /volume1/O-GMIT_Server/data/             │    │
│  │  └── PROJECT_2026/                  ├── tasks.json (Brique 1)                │    │
│  │      ├── RUSHES/                    ├── files_index.db (Brique 1)            │    │
│  │      │   └── (originaux Brique 1)   ├── media_index.db (Brique 2) ← NEW      │    │
│  │      ├── EDIT/           ← NEW      ├── proxy_queue.json (Brique 2) ← NEW    │    │
│  │      │   └── (symlinks monteur)     └── preparation_state.json ← NEW         │    │
│  │      └── PROXIES/        ← NEW                                               │    │
│  │          └── (fichiers proxy)                                                │    │
│  │                                                                              │    │
│  └─────────────────────────────────────────────────────────────────────────────┘    │
│                                                                                      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Flux de données

```
1. ÉVÉNEMENT "backup_completed"
   │  (émis par Brique 1 après VERIFIED_OK)
   │
   ▼
2. RUSH DETECTOR
   │  • Scan du dossier final_path
   │  • Classification de chaque fichier
   │  • Filtrage des non-rushes
   │
   ▼
3. METADATA EXTRACTOR
   │  • FFprobe sur chaque rush
   │  • Lecture fichiers sidecar
   │  • Enrichissement depuis path Brique 1
   │  • Détection doublons (hash)
   │
   ▼
4. MEDIA INDEX DB (SQLite)
   │  • Stockage métadonnées
   │  • Historique complet
   │  • Requêtes rapides
   │
   ▼
5. FILES ORGANIZER
   │  • Application template monteur
   │  • Création symlinks
   │  • Validation structure
   │
   ▼
6. PROXY FACTORY
   │  • Ajout à la queue
   │  • Génération HEVC 10-bit
   │  • Reporting
   │
   ▼
7. ÉVÉNEMENT "preparation_completed"
   (disponible pour Brique 3)
```

---

