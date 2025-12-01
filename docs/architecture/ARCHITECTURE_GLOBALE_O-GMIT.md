# O-GMIT : Architecture Globale et Vision Long Terme

**Version**: 1.0
**Date**: 28 novembre 2025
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
┌─────────────────────────────────────────────────────────────────────────────┐
│                                                                             │
│                         O-GMIT ECOSYSTEM                                    │
│                    "Du Rush au Film, Automatisé"                            │
│                                                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   TERRAIN                    SERVEUR                      POST-PRODUCTION   │
│   (Cadreurs)                 (NAS)                        (Monteur)         │
│                                                                             │
│   ┌─────────┐           ┌─────────────┐                                     │
│   │  Carte  │           │             │                                     │
│   │   SD    │──────────▶│  BRIQUE 1   │                                     │
│   └─────────┘           │   Rushes    │                                     │
│                         │   Backup    │                                     │
│   ┌─────────┐           │  ✅ v10.16  │                                     │
│   │  Agent  │──────────▶│             │                                     │
│   │  macOS  │           └──────┬──────┘                                     │
│   └─────────┘                  │                                            │
│                                │ files_index.db                             │
│   ┌─────────┐                  │ (hash, metadata)                           │
│   │  Agent  │                  ▼                                            │
│   │   PWA   │──────────▶┌─────────────┐                                     │
│   └─────────┘           │             │                                     │
│                         │  BRIQUE 2   │                                     │
│                         │   Rushes    │──────▶ /Volumes/EDIT/               │
│                         │ Preparation │       (liens symboliques)           │
│                         │             │                                     │
│                         └──────┬──────┘                                     │
│                                │                                            │
│   ┌─────────┐                  │ annotations_index.db                       │
│   │ Cadreur │                  │                                            │
│   │  Notes  │                  ▼                                            │
│   │  (App)  │──────────▶┌─────────────┐                                     │
│   └─────────┘           │             │                                     │
│                         │  BRIQUE 3   │                                     │
│                         │  Operators  │                                     │
│                         │    Notes    │                                     │
│                         │             │                                     │
│                         └──────┬──────┘                                     │
│                                │                                            │
│                                │ project_manifest.json                      │
│                                │                                            │
│                                ▼                                            │
│                         ┌─────────────┐           ┌─────────────┐           │
│                         │             │           │             │           │
│                         │  BRIQUE 4   │──────────▶│  PREMIERE   │           │
│                         │   Editor    │  FCP7.xml │    PRO      │           │
│                         │  Assistant  │  + LUTs   │             │           │
│                         │             │           │             │           │
│                         └─────────────┘           └─────────────┘           │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Les 4 Briques Logicielles

### 2.1 BRIQUE 1 : Rushes Backup (O-GMIT Core)

**Statut** : ✅ En production (v10.16.0-beta)

**Responsabilité** : Sauvegarder les rushs vidéo depuis les cartes mémoire vers le NAS avec vérification d'intégrité.

**Composants** :
| Composant | Technologie | Rôle |
|-----------|-------------|------|
| API Server | FastAPI (Python) | Cerveau central, gestion d'état |
| Dashboard | Streamlit | Interface admin |
| Agent macOS | Python + rsync | Transfert natif depuis Mac |
| Agent PWA | JavaScript | Upload depuis navigateur |
| files_index.db | SQLite | Index des fichiers transférés |

**Données produites** :
```
/Volumes/O-GMIT_Data/
├── PROJECT_2026/
│   ├── CARD_01_FX3_REMI_2026-01-15/
│   │   ├── PRIVATE/
│   │   │   └── M4ROOT/
│   │   │       └── CLIP/
│   │   │           ├── C0001.MP4
│   │   │           └── C0002.MP4
│   │   └── .manifest.json  ← Métadonnées de la carte
│   └── CARD_02_RONIN4D_SANDRO_2026-01-15/
│       └── ...

files_index.db:
├── path: "PROJECT_2026/CARD_01.../C0001.MP4"
├── xxhash64: "a1b2c3d4e5f6..."
├── size: 4294967296
├── card_id: "card_abc123"
├── project_name: "PROJECT_2026"
├── cadreur: "REMI"
├── camera: "FX3"
├── shoot_date: "2026-01-15"
└── metadata: {...}
```

---

### 2.2 BRIQUE 2 : Rushes Preparation

**Statut** : 📋 Planifié

**Responsabilité** : Organiser les rushs bruts en une arborescence propre et logique pour le monteur, en utilisant des liens symboliques (pas de duplication de données).

**Objectifs** :
1. Créer une structure de dossiers par jour/cadreur/caméra
2. Filtrer les petits fichiers (thumbnails, metadata) → seulement les vrais rushs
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

**Données produites** :
```
preparation_index.db:
├── original_path: lien vers files_index
├── edit_path: chemin du lien symbolique
├── day_number: 1, 2, 3...
├── sequence_number: ordre dans la journée
├── duration_seconds: durée du clip
├── timecode_start: TC de début
├── timecode_end: TC de fin
└── is_selectable: true/false (filtré ou non)
```

**Intégration avec Brique 1** :
- Lit `files_index.db` pour connaître tous les fichiers
- Utilise les métadonnées (cadreur, camera, date) pour le classement
- Ne duplique RIEN, crée seulement des liens symboliques

---

### 2.3 BRIQUE 3 : Operators Notes

**Statut** : 📋 Planifié

**Responsabilité** : Permettre aux cadreurs d'annoter leurs prises pendant ou après le tournage, et lier ces notes aux fichiers vidéo correspondants.

**Cas d'usage** :
> "J'ai filmé une moto qui doublait une autre moto, devant un magnifique coucher de soleil aujourd'hui vers 19h30 et il y avait aussi Sandro qui a filmé cette scène sous un autre angle"

**Défis techniques** :
1. **Identification du rush** : Comment lier une note à un fichier précis ?
   - Par timecode (si le cadreur note l'heure)
   - Par numéro de clip (C0042)
   - Par description floue (IA pour matcher)

2. **Multi-caméra** : Identifier les plans filmés par plusieurs cadreurs

3. **Interface terrain** : App mobile simple utilisable avec des gants, en plein soleil

**Architecture envisagée** :
```
┌────────────────┐         ┌────────────────┐
│   App Mobile   │────────▶│   Notes API    │
│   (PWA/Native) │  sync   │   (FastAPI)    │
└────────────────┘         └───────┬────────┘
                                   │
        ┌──────────────────────────┼──────────────────────────┐
        │                          │                          │
        ▼                          ▼                          ▼
┌──────────────┐         ┌──────────────┐         ┌──────────────┐
│ annotations  │         │ files_index  │         │ preparation  │
│    .db       │◀───────▶│    .db       │◀───────▶│   _index.db  │
└──────────────┘  link   └──────────────┘  link   └──────────────┘
```

**Données produites** :
```
annotations_index.db:
├── id: UUID
├── operator_id: "REMI"
├── created_at: timestamp
├── shoot_date: "2026-01-15"
├── time_hint: "19:30" (approximatif)
├── description: "Moto doublant devant coucher de soleil"
├── tags: ["moto", "sunset", "action"]
├── linked_files: [file_id_1, file_id_2, ...]  ← Liens vers files_index
├── linked_operators: ["SANDRO"]  ← Autres cadreurs sur la même scène
├── confidence: 0.95  ← Score de confiance du matching
└── validated: true/false  ← Validé manuellement
```

**Stratégies de matching (note → fichier)** :

| Méthode | Précision | Automatisation |
|---------|-----------|----------------|
| Timecode exact | 100% | Manuelle |
| Plage horaire ±5min | ~80% | Semi-auto |
| Numéro de clip (C0042) | 100% | Manuelle |
| IA sur description | ~60% | Automatique |
| GPS + timestamp | ~90% | Automatique |

---

### 2.4 BRIQUE 4 : Editor Assistant (Premiere Pro Integration)

**Statut** : 📋 Planifié (le plus complexe)

**Responsabilité** : Générer automatiquement un projet Premiere Pro avec :
- Tous les rushs importés et organisés en bins
- Les séquences multicam pré-synchronisées
- Les LUTs appliquées selon le profil caméra
- Les pistes audio correctement configurées
- Les métadonnées des clips (cadreur, notes)

**Contraintes techniques** (cf. rapport Automatisation_Premiere_Pro.pdf) :

1. **API ExtendScript** : Obsolète en septembre 2026, migration vers UXP
2. **Pas d'API multicam** : Nécessite génération XML FCP7
3. **Lumetri instable** : Index des propriétés varient selon version
4. **Architecture hybride** : Python (cerveau) + ExtendScript (mains)

**Architecture envisagée** :
```
┌──────────────────────────────────────────────────────────────────┐
│                     BRIQUE 4 : Editor Assistant                  │
├──────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐          │
│  │   Python    │    │   Python    │    │   Python    │          │
│  │  Metadata   │───▶│    XML      │───▶│  ExtendScript│         │
│  │  Analyzer   │    │  Generator  │    │   Executor   │         │
│  └─────────────┘    └─────────────┘    └──────┬──────┘          │
│         │                                      │                 │
│         │ ffprobe                              │ osascript       │
│         ▼                                      ▼                 │
│  ┌─────────────┐                       ┌─────────────┐          │
│  │ Fichiers    │                       │  Premiere   │          │
│  │ Vidéo       │                       │    Pro      │          │
│  └─────────────┘                       └─────────────┘          │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

**Workflow de génération** :

```
1. LECTURE DES DONNÉES
   ├── files_index.db (fichiers + hash)
   ├── preparation_index.db (structure + timecodes)
   └── annotations_index.db (notes cadreurs)

2. ANALYSE FFPROBE
   ├── Extraction timecode start
   ├── Détection profil couleur (S-Log3, LogC, Rec709)
   ├── Identification codec/framerate
   └── Structure canaux audio

3. GÉNÉRATION XML FCP7
   ├── <project>
   │   ├── <bin name="DAY_01">
   │   │   ├── <bin name="REMI_FX3">
   │   │   │   └── <clip>...</clip>
   │   │   └── <bin name="SANDRO_R4D">
   │   │       └── <clip>...</clip>
   │   └── <bin name="MULTICAM">
   │       └── <multiclip>  ← Séquence multicam
   │           ├── <angle name="REMI">...</angle>
   │           └── <angle name="SANDRO">...</angle>
   └── </project>

4. IMPORT DANS PREMIERE
   └── ExtendScript: app.project.importFiles([xml_path])

5. APPLICATION DES LUTS
   ├── Identifier clips S-Log3 → appliquer LUT_SLOG3_TO_REC709
   ├── Identifier clips LogC → appliquer LUT_LOGC_TO_REC709
   └── Lumetri Color via QE DOM API

6. MÉTADONNÉES CLIPS
   └── Injecter les notes cadreurs dans les marqueurs Premiere
```

**Données produites** :
```
/Volumes/EDIT/PROJECT_2026/
├── PROJECT_2026.prproj        ← Projet Premiere généré
├── PROJECT_2026_backup.prproj ← Backup
├── LUTS/
│   ├── SLOG3_TO_REC709.cube
│   └── LOGC_TO_REC709.cube
└── LOGS/
    └── import_2026-01-15.log
```

---

## 3. Schéma de Données Unifié

### 3.1 Base de Données Centrale

Toutes les briques partagent un schéma de données cohérent via SQLite :

```sql
-- BRIQUE 1 : files_index.db (existant, à enrichir)
CREATE TABLE files (
    id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    xxhash64 TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime REAL,
    card_id TEXT,
    project_name TEXT,
    cadreur TEXT,
    camera TEXT,
    shoot_date TEXT,

    -- Nouveaux champs pour Brique 2, 3, 4
    timecode_start TEXT,      -- "00:00:00:00"
    timecode_end TEXT,
    duration_seconds REAL,
    framerate TEXT,           -- "23.976", "25", "29.97"
    codec TEXT,               -- "H.264", "ProRes", "HEVC"
    color_profile TEXT,       -- "S-Log3", "LogC", "Rec709"
    audio_channels INTEGER,
    audio_config TEXT,        -- "stereo", "5.1", "ambisonic"

    -- Métadonnées JSON extensibles
    metadata JSON,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- BRIQUE 2 : preparation_index.db
CREATE TABLE edit_structure (
    id TEXT PRIMARY KEY,
    file_id TEXT REFERENCES files(id),
    symlink_path TEXT NOT NULL,
    day_number INTEGER,
    sequence_order INTEGER,
    is_selectable BOOLEAN DEFAULT TRUE,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- BRIQUE 3 : annotations_index.db
CREATE TABLE annotations (
    id TEXT PRIMARY KEY,
    operator_id TEXT NOT NULL,
    shoot_date TEXT,
    time_hint TEXT,           -- "19:30" approximatif
    description TEXT,
    tags JSON,                -- ["moto", "sunset"]

    -- Matching
    confidence REAL,          -- 0.0 à 1.0
    validated BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE annotation_files (
    annotation_id TEXT REFERENCES annotations(id),
    file_id TEXT REFERENCES files(id),
    match_method TEXT,        -- "timecode", "manual", "ai"
    PRIMARY KEY (annotation_id, file_id)
);

CREATE TABLE annotation_operators (
    annotation_id TEXT REFERENCES annotations(id),
    operator_id TEXT,
    relation TEXT,            -- "same_scene", "mentioned"
    PRIMARY KEY (annotation_id, operator_id)
);

-- BRIQUE 4 : projects_index.db
CREATE TABLE premiere_projects (
    id TEXT PRIMARY KEY,
    project_name TEXT,
    prproj_path TEXT,
    xml_source_path TEXT,

    -- Stats
    total_clips INTEGER,
    total_duration_seconds REAL,
    multicam_sequences INTEGER,

    -- État
    status TEXT,              -- "generated", "imported", "error"
    error_message TEXT,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE project_clips (
    project_id TEXT REFERENCES premiere_projects(id),
    file_id TEXT REFERENCES files(id),
    bin_path TEXT,            -- "DAY_01/REMI_FX3"
    lut_applied TEXT,
    PRIMARY KEY (project_id, file_id)
);
```

### 3.2 API Unifiée

Toutes les briques exposent leurs données via une API REST cohérente :

```
API ENDPOINTS
=============

# BRIQUE 1 (existant)
GET  /api/state                    # État global
GET  /api/files                    # Liste des fichiers indexés
GET  /api/files/{id}               # Détails d'un fichier
POST /api/cards/identify           # Identifier une carte

# BRIQUE 1 (à ajouter pour compatibilité)
GET  /api/files/by-project/{name}  # Fichiers d'un projet
GET  /api/files/by-date/{date}     # Fichiers d'une date
GET  /api/files/by-operator/{name} # Fichiers d'un cadreur
GET  /api/metadata/{file_id}       # Métadonnées enrichies (ffprobe)

# BRIQUE 2
POST /api/preparation/generate     # Générer structure de montage
GET  /api/preparation/status       # État de la préparation
GET  /api/preparation/structure    # Arborescence générée

# BRIQUE 3
GET  /api/annotations              # Liste des annotations
POST /api/annotations              # Créer une annotation
PUT  /api/annotations/{id}         # Modifier une annotation
POST /api/annotations/{id}/link    # Lier à des fichiers
GET  /api/annotations/unlinked     # Annotations sans match

# BRIQUE 4
POST /api/premiere/generate        # Générer projet Premiere
GET  /api/premiere/status          # État de la génération
GET  /api/premiere/download/{id}   # Télécharger le .prproj
POST /api/premiere/apply-luts      # Appliquer les LUTs
```

---

## 4. Roadmap de Développement

### 4.1 Court Terme (1-2 mois) : Finaliser Brique 1

**Objectif** : Stabiliser O-GMIT Core pour une utilisation production

| ID | Tâche | Priorité | Complexité |
|----|-------|----------|------------|
| F01 | Mise à jour dynamique cadreur/caméra | Haute | Moyenne |
| F05 | Amélioration ETA (plus rapide) | Haute | Faible |
| F06 | Meilleure gestion des erreurs | Haute | Moyenne |
| F07 | Vérifier reprise/réparation rsync | Haute | Moyenne |
| F02 | Affichage vitesses Mo/s et Mb/s | Moyenne | Faible |
| META-01 | **Ajouter extraction ffprobe à l'ingestion** | Haute | Moyenne |
| META-02 | **Enrichir files_index.db avec timecode/codec** | Haute | Faible |

**Livrables** :
- [ ] v10.17 avec F01, F05, F06, F07
- [ ] v10.18 avec extraction métadonnées ffprobe
- [ ] Documentation API mise à jour

---

### 4.2 Moyen Terme (3-6 mois) : Développer Briques 2 et 3

#### Phase 2A : Rushes Preparation

| ID | Tâche | Priorité | Complexité |
|----|-------|----------|------------|
| PREP-01 | Définir règles de filtrage (extensions, taille min) | Haute | Faible |
| PREP-02 | Développer générateur de liens symboliques | Haute | Moyenne |
| PREP-03 | Interface Dashboard pour configuration | Moyenne | Moyenne |
| PREP-04 | Tests sur volumes réels (1M+ fichiers) | Haute | Faible |
| PREP-05 | Documentation utilisateur | Basse | Faible |

**Livrables** :
- [ ] Module `rushes_preparation/` dans le repo
- [ ] Endpoint `/api/preparation/generate`
- [ ] Interface Dashboard "Préparation Montage"

#### Phase 2B : Operators Notes

| ID | Tâche | Priorité | Complexité |
|----|-------|----------|------------|
| NOTES-01 | Concevoir UX de l'app mobile | Haute | Moyenne |
| NOTES-02 | Développer PWA Notes (offline-first) | Haute | Haute |
| NOTES-03 | API annotations (CRUD) | Haute | Moyenne |
| NOTES-04 | Algorithme de matching note → fichier | Moyenne | Haute |
| NOTES-05 | Interface validation manuelle | Moyenne | Moyenne |
| NOTES-06 | Sync offline/online | Haute | Haute |

**Livrables** :
- [ ] PWA `operators_notes/`
- [ ] Base `annotations_index.db`
- [ ] Interface Dashboard "Notes Cadreurs"

---

### 4.3 Long Terme (6-12 mois) : Développer Brique 4

#### Phase 3A : Fondations Premiere

| ID | Tâche | Priorité | Complexité |
|----|-------|----------|------------|
| PREM-01 | Recherche : API ExtendScript vs UXP | Haute | Moyenne |
| PREM-02 | Développer générateur XML FCP7 | Haute | Haute |
| PREM-03 | Tests import XML dans Premiere | Haute | Moyenne |
| PREM-04 | Développer wrapper Python → ExtendScript | Haute | Haute |
| PREM-05 | Bibliothèque de LUTs par caméra | Moyenne | Faible |

#### Phase 3B : Automatisation Avancée

| ID | Tâche | Priorité | Complexité |
|----|-------|----------|------------|
| PREM-06 | Génération multicam automatique | Haute | Très haute |
| PREM-07 | Application Lumetri programmatique | Haute | Haute |
| PREM-08 | Injection métadonnées/markers | Moyenne | Moyenne |
| PREM-09 | Interface Dashboard "Génération Projet" | Moyenne | Moyenne |
| PREM-10 | Documentation workflow monteur | Basse | Faible |

#### Phase 3C : Migration UXP (après sept. 2026)

| ID | Tâche | Priorité | Complexité |
|----|-------|----------|------------|
| UXP-01 | Veille API UXP Premiere | Basse | Faible |
| UXP-02 | Réécriture couche ExtendScript → UXP | Haute | Haute |
| UXP-03 | Tests de non-régression | Haute | Moyenne |

**Livrables** :
- [ ] Module `editor_assistant/`
- [ ] Générateur XML FCP7
- [ ] Scripts ExtendScript/UXP
- [ ] Interface Dashboard "Assistant Monteur"

---

## 5. Principes d'Architecture

### 5.1 Modularité

Chaque brique est **indépendante** et peut fonctionner seule :
- Brique 1 seule = Backup fonctionnel
- Brique 1 + 2 = Backup + Organisation
- Brique 1 + 2 + 3 = Backup + Organisation + Notes
- Toutes = Pipeline complet

### 5.2 Données Immuables

Les fichiers originaux ne sont **jamais modifiés** :
- Brique 1 : Copie avec vérification hash
- Brique 2 : Liens symboliques (pas de copie)
- Brique 3 : Annotations dans DB séparée
- Brique 4 : Génération projet Premiere (fichiers sources intacts)

### 5.3 API First

Toutes les fonctionnalités sont exposées via API REST :
- Permet l'intégration avec d'autres outils
- Facilite les tests automatisés
- Découple frontend/backend

### 5.4 Offline First (Brique 3)

L'app de notes fonctionne **sans connexion** :
- Stockage local (IndexedDB)
- Sync quand réseau disponible
- Résolution de conflits automatique

### 5.5 Thin Wrapper (Brique 4)

La logique métier reste dans **Python** :
- ExtendScript/UXP = exécution seulement
- Facilite migration ExtendScript → UXP
- Tests unitaires possibles côté Python

---

## 6. Stack Technique

### 6.1 Backend (toutes briques)

| Composant | Technologie | Justification |
|-----------|-------------|---------------|
| API | FastAPI (Python) | Async, rapide, OpenAPI auto |
| Base de données | SQLite | Léger, portable, performant |
| File system | Python + rsync | Robuste, checksums |
| Métadonnées | ffprobe + ExifTool | Standard industrie |

### 6.2 Frontend

| Composant | Technologie | Justification |
|-----------|-------------|---------------|
| Dashboard | Streamlit | Rapide à développer, Python natif |
| Agent PWA | Vanilla JS | Léger, pas de build |
| Notes App | PWA (Vanilla JS ou React) | Offline-first, installable |

### 6.3 Intégration Premiere

| Composant | Technologie | Justification |
|-----------|-------------|---------------|
| Orchestration | Python | Logique métier centralisée |
| Exécution PPro | ExtendScript (→ UXP) | API native Adobe |
| Import | XML FCP7 | Seul moyen pour multicam |
| Communication | osascript (macOS) | Injection scripts |

---

## 7. Risques et Mitigations

| Risque | Probabilité | Impact | Mitigation |
|--------|-------------|--------|------------|
| Obsolescence ExtendScript | Certaine (sept 2026) | Haute | Architecture Thin Wrapper |
| API UXP incomplète | Moyenne | Moyenne | Fallback XML FCP7 |
| Volume de données (1M+ fichiers) | Certaine | Moyenne | Pagination, index SQLite |
| Matching notes imprécis | Haute | Moyenne | Validation manuelle + IA |
| Sync offline conflits | Moyenne | Faible | Stratégie "last write wins" |

---

## 8. Métriques de Succès

### Brique 1 (Backup)
- [ ] Transfert 500 Go en < 30 min (déjà atteint : 215 Mo/s)
- [ ] 0 fichier corrompu (vérification hash)
- [ ] Reprise après interruption fonctionnelle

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

## 9. Conclusion

O-GMIT n'est pas un simple outil de backup, c'est un **écosystème de post-production automatisée**. La brique 1 (Rushes Backup) actuellement en v10.16 constitue les fondations solides sur lesquelles s'appuieront les briques suivantes.

L'architecture modulaire et l'approche API-first garantissent que chaque brique peut évoluer indépendamment tout en s'intégrant parfaitement dans l'ensemble.

**Prochaine étape immédiate** : Enrichir la Brique 1 avec l'extraction des métadonnées ffprobe (timecode, codec, profil couleur) pour préparer l'intégration avec les briques suivantes.

---

*Document créé le 28/11/2025*
*Dernière mise à jour : 28/11/2025*

🤖 Generated with [Claude Code](https://claude.com/claude-code)
