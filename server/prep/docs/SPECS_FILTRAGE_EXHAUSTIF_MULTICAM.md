# Spécifications : Filtrage Exhaustif Multi-Fabricants

**Version** : 1.0
**Date** : 2025-12-06
**Source** : Rapport de recherche "Structures Fichiers Vidéo Appareils Divers"
**Brique concernée** : Brique 2 (Rushes Preparation) + Brique 1 (Agent PWA invités)

---

> ⚠️ **ATTENTION - Cas non couverts (à implémenter)** :
>
> 1. **Sony FX3/FX30/FX6** : Ces caméras placent `M4ROOT/` à la **racine** de la carte,
>    pas dans `PRIVATE/M4ROOT/` comme les Alpha A7S III, A1, etc. La détection actuelle
>    ne vérifie que `PRIVATE/M4ROOT` (section 7.1, ligne ~556).
>
> 2. **Dossier SUB/ pour SONY_ALPHA** : Les caméras Sony FX génèrent des **proxies internes**
>    dans `M4ROOT/SUB/*.MP4` (fichiers `A0xxxS03.MP4`). Ces fichiers ne sont PAS des rushes
>    et doivent être classifiés comme PROXY, pas MASTER. Actuellement la règle SONY_ALPHA
>    (section 6, ligne ~631) n'a pas de `proxy_folders` défini.
>
> **Impact** : Sans ces corrections, les FX3/FX30/FX6 sont identifiés comme `UNKNOWN` et
> les proxies caméra sont traités comme des rushes à encoder (doublon inutile).
>
> *Note ajoutée le 2025-12-07 suite à tests réels sur cartes FX3.*

---

## 1. Contexte et Objectifs

### 1.1 Problématique

O-GMIT doit ingérer des médias de sources très diverses :
- **Équipe de production** : Caméras cinéma (RED, ARRI, Sony Venice)
- **Invités/Freelances** : Tout type d'appareil (smartphones, action cams, drones, hybrides)

Le système doit automatiquement :
1. **Identifier** le fabricant/modèle source
2. **Filtrer** les fichiers Masters vs Parasites
3. **Préserver** les métadonnées critiques (symbiotes)
4. **Gérer** les cas spéciaux (spanning, chaptering, séquences)

### 1.2 Taxonomie des Fichiers

| Catégorie | Description | Action |
|-----------|-------------|--------|
| **Masters** | Essence vidéo/audio principale | ✅ COPIER obligatoire |
| **Symbiotes** | Métadonnées critiques indissociables | ✅ COPIER obligatoire |
| **Proxies** | Versions basse résolution | ⚙️ CONDITIONNEL |
| **Parasites** | Fichiers système inutiles | ❌ IGNORER |

---

## 2. Écosystème Cinéma Numérique

### 2.1 RED Digital Cinema (DSMC2, DSMC3, KOMODO, V-RAPTOR)

#### Structure

```
A001_1234AB.RDM/                    # Magazine (racine)
└── A001_C001_0101AB.RDC/           # Clip container
    ├── A001_C001_0101AB_001.R3D    # Master (segment 1)
    ├── A001_C001_0101AB_002.R3D    # Master (segment 2, si spanning)
    ├── A001_C001_0101AB.RMD        # Métadonnées développement
    ├── A001_C001_0101AB.mov        # Proxy ProRes (optionnel)
    └── A001_C001_0101AB.rtn        # Thumbnail (ignorer)
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.R3D` | Master | **COPIER** | Essence RAW. Vérifier séquence `_001`, `_002` |
| `.RMD` | Symbiote | **COPIER** | Réglages développement (WB, ISO, Look) |
| `.mov` | Proxy | Optionnel | Utile pour dailies rapides |
| `.rtn` | Parasite | **IGNORER** | Thumbnail caméra |
| Dossier `.RDC` | Container | **PRÉSERVER** | Ne jamais extraire les fichiers |

#### Points Critiques

- **RMD obligatoire** : Sans lui, perte du "look" défini par le chef opérateur
- **Spanning** : Identifier les séquences `_001`, `_002`... comme un seul clip
- **Ne jamais renommer** : Noms référencés dans les métadonnées internes

---

### 2.2 ARRI (ALEXA, AMIRA, Mini LF, ALEXA 35)

#### Structure

```
ARRI/                               # Racine (optionnelle)
├── A001C001_231027_RN12.mxf       # Master (ProRes ou ARRIRAW)
├── A001C001_231027_RN12.ale       # Log Avid (métadonnées clips)
├── A001C001_231027_RN12.xml       # Données LDS (objectif, gyro)
└── A001C001_231027_RN12.ari       # Legacy: séquence d'images
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.mxf` | Master | **COPIER** | Format standard actuel |
| `.mov` | Master | **COPIER** | Legacy ProRes |
| `.ari` | Master | **COPIER** | Séquence d'images (milliers de fichiers) |
| `.arx` | Master | **COPIER** | ARRIRAW HDE (haute densité) |
| `.ale` | Symbiote | **COPIER** | **CRITIQUE** pour Avid workflows |
| `.xml` | Symbiote | **COPIER** | Données LDS pour VFX |
| `.frameline` | Parasite | **IGNORER** | Configuration cadre |

#### Points Critiques

- **ALE indispensable** : Pour Avid Media Composer, peuple les Bins avec métadonnées
- **XML pour VFX** : Tracking 3D, correction distorsion optique
- **Séquences .ari** : Traiter le dossier comme un clip unique

---

### 2.3 Sony Cinema Line (Venice, BURANO, FX9)

#### Structure XDROOT

```
XDROOT/                             # Racine obligatoire
├── Clip/
│   ├── A001C001_231027_ABC.MXF    # Master (X-OCN ou XAVC)
│   ├── A001C001_231027_ABC.XML    # Métadonnées NRT
│   └── A001C001_231027_ABC.BIM    # Données gyroscope temps réel
├── Sub/
│   └── A001C001_231027_ABC.sub    # Proxy (si activé)
├── Edit/
├── General/
└── index.xml                       # Index global du volume
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.MXF` | Master | **COPIER** | X-OCN RAW ou XAVC |
| `.XML` | Symbiote | **COPIER** | **CRITIQUE** : Format pixel, colorimétrie |
| `.BIM` | Symbiote | **COPIER** | **CRITIQUE** : Gyroscope pour stabilisation |
| `index.xml` | Index | **COPIER** | Aide indexation volume |
| `.S01` / `.K01` | Parasite | **IGNORER** | Vignettes propriétaires |
| `.sub` | Proxy | Optionnel | Proxy basse résolution |

#### Points Critiques

- **Triade MXF+XML+BIM** : Les trois fichiers sont indissociables
- **Structure XDROOT intacte** : Ne jamais modifier l'arborescence
- **Stabilisation Catalyst** : Impossible sans fichier .BIM

---

### 2.4 Canon Cinema EOS (C70, C300 III, C500 II)

#### Structure CONTENTS

```
CONTENTS/
├── CLIPS001/
│   ├── A001C001_231027.CRM        # Master Cinema RAW Light
│   ├── A001C001_231027.MXF        # Master XF-AVC
│   ├── A001C001_231027.XML        # Métadonnées
│   ├── A001C001_231027.CIF        # Canon Information File
│   └── A001C001_231027.CPF        # Canon Profile File
├── INDEX.MIP                       # Index des segments (spanning)
└── SYSINFO.MIP                    # Info système
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.CRM` | Master | **COPIER** | Cinema RAW Light |
| `.MXF` | Master | **COPIER** | XF-AVC |
| `.XML` | Symbiote | **COPIER** | Métadonnées clip |
| `.CIF` / `.CPF` | Symbiote | **COPIER** | Profils Canon |
| `.MIP` | Index | **COPIER** | **CRITIQUE** : Gestion spanning |
| `.SIF` | Index | **COPIER** | System Information |

#### Points Critiques

- **Préserver CONTENTS entier** : Extraire uniquement les MXF brise le spanning
- **INDEX.MIP obligatoire** : Gère la continuité des clips segmentés

---

### 2.5 Blackmagic Design (URSA, Pocket Cinema Camera)

#### Structure

```
(Pas de dossier racine fixe)
├── A001_C001.braw                  # Master BRAW
├── A001_C001.sidecar               # Métadonnées JSON (look)
└── (Legacy CinemaDNG)
    └── A001/
        ├── A001_000000.dng         # Séquence d'images
        ├── A001_000001.dng
        ├── ...
        └── A001.wav                # Audio synchrone
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.braw` | Master | **COPIER** | Format standard actuel |
| `.sidecar` | Symbiote | **COPIER** | **CRITIQUE** : Look non destructif |
| `.dng` | Master | **COPIER (dossier)** | Séquence CinemaDNG |
| `.wav` | Audio | **COPIER** | Audio pour séquences DNG |

#### Points Critiques

- **Sidecar JSON** : Modifie l'apparence sans toucher au BRAW
- **CinemaDNG** : Traiter le dossier entier comme un clip unique
- **Sigma fp/fp L** : Même format CinemaDNG

---

## 3. Écosystème Hybride (Mirrorless Prosumer)

### 3.1 Sony Alpha (A7S III, A1, FX3, FX30)

#### Structure Double

```
DCIM/
└── 100MSDCF/
    └── DSC00001.JPG               # Photos
    └── C0001.MP4                  # Vidéos légères

PRIVATE/
└── M4ROOT/
    └── CLIP/
        ├── C0001.MP4              # Master XAVC S/HS/S-I
        └── C0001.XML              # Métadonnées + Gyroscope
```

#### Règles de Filtrage

| Chemin | Extension | Action | Justification |
|--------|-----------|--------|---------------|
| `M4ROOT/CLIP/` | `.MP4` | **COPIER** | Masters vidéo pro |
| `M4ROOT/CLIP/` | `.XML` | **COPIER** | **CRITIQUE** : Timecode, Gyro |
| `DCIM/` | `.MP4` | **COPIER** | Vidéos secondaires |
| `DCIM/` | `.JPG` | Optionnel | Photos (selon workflow) |

#### Points Critiques

- **Scanner les DEUX chemins** : DCIM ET PRIVATE/M4ROOT
- **XML obligatoire pour stabilisation** : Sony Catalyst Browse en a besoin

---

### 3.2 Panasonic Lumix (GH5, GH6, S5II)

#### Structure Variable

```
# Mode Standard
DCIM/
└── 100_PANA/
    └── P1000001.MOV               # Vidéo H.264/H.265

# Mode Cine Style
PRIVATE/
└── PANA_GRP/
    └── PAVC/
        └── LUMIX/
            └── ACTV/
                └── A001C001_231027.MOV  # Vidéo ProRes/Cine
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.MOV` / `.MP4` | Master | **COPIER** | Vidéos |
| `.TMB` | Parasite | **IGNORER** | Thumbnails |
| `.PBF` | Parasite | **IGNORER** | Database Panasonic |

#### Points Critiques

- **Scanner DCIM ET PRIVATE** : Selon mode d'enregistrement
- **Nommage Cine Style** : Format `A001C001_date.MOV`

---

### 3.3 Nikon (Z9, Z8)

#### Structure

```
DCIM/
└── 100NZ_Z9/
    ├── DSC_0001.NEV               # Master N-RAW 8K
    └── DSC_0001.MP4               # Proxy MP4
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.NEV` | Master | **COPIER** | N-RAW (priorité) |
| `.MP4` | Proxy | Optionnel | Proxy caméra |

---

### 3.4 Fujifilm (X-H2S, GFX100 II)

#### Structure

```
DCIM/
└── 100_FUJI/
    └── DSCF0001.MOV               # Vidéo
```

#### Points Critiques

- **Risque collision noms** : Fuji réinitialise le compteur (`DSCF0001`)
- **Renommage obligatoire** : Ajouter date/ID pour éviter écrasement

---

### 3.5 Canon Hybrides (EOS R5, R6)

#### Structure

```
DCIM/
└── 100CANON/
    └── MVI_0001.MP4               # Vidéo standard

PRIVATE/
└── (Structure Cinema si C-RAW activé)
```

---

## 4. Action Cams et Drones

### 4.1 GoPro (Hero 10-13)

#### Structure

```
DCIM/
└── 100GOPRO/
    ├── GH010001.MP4               # Master Chapitre 1
    ├── GH020001.MP4               # Master Chapitre 2 (même clip)
    ├── GH010001.LRV               # Proxy Low-Res
    └── GH010001.THM               # Thumbnail JPG
```

#### Logique de Chaptering

```
GH[CC][NNNN].MP4
   │   └── Numéro de clip (0001-9999)
   └── Numéro de chapitre (01-99)

Exemple: GH010001, GH020001, GH030001 = 3 chapitres du clip 0001
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.MP4` (`GH*.MP4`, `GX*.MP4`) | Master | **COPIER** | Vidéos |
| `.LRV` | Proxy | **IGNORER** | Low-Res Video (app mobile) |
| `.THM` | Parasite | **IGNORER** | Thumbnail 160x120 |

#### Points Critiques

- **Grouper les chapitres** : `GH01XXXX` + `GH02XXXX` = même clip
- **Regex chaptering** : `G[HXL](\d{2})(\d{4})\.MP4`

---

### 4.2 DJI Drones (Mavic, Air, Mini)

#### Structure

```
DCIM/
└── 100MEDIA/
    ├── DJI_0001.MP4               # Master
    ├── DJI_0001.SRT               # Télémétrie GPS
    └── DJI_0001.LRF               # Proxy H.264 720p
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.MP4` / `.MOV` | Master | **COPIER** | Vidéos |
| `.SRT` | Symbiote | **COPIER** | **CRITIQUE** : GPS, altitude, vitesse |
| `.LRF` | Proxy | Optionnel | Proxy 720p |

#### Contenu SRT (Télémétrie)

```srt
1
00:00:00,000 --> 00:00:00,033
<font size="28">SrtCnt: 1, DiffTime: 33ms
2023-10-27 14:30:00.000
[iso: 100] [shutter: 1/500.0] [fnum: 280] [ev: 0]
[GPS: (48.8566, 2.3522, 120.5m)] [distance: 50.2m]
[altitude: 45.3m] [speed: 12.5m/s]</font>
```

---

### 4.3 Insta360 (Pro 2, X3, ONE RS)

#### Structure Standard

```
DCIM/
└── Camera01/
    ├── VID_20231027_143000_00_001.insv    # Master 360°
    └── VID_20231027_143000_00_001.insp    # Photo 360°
```

#### Structure Pro 2 (6 objectifs)

```
DCIM/
└── Pro2_001/
    ├── origin_1_xxx.mp4           # Objectif 1
    ├── origin_2_xxx.mp4           # Objectif 2
    ├── origin_3_xxx.mp4           # Objectif 3
    ├── origin_4_xxx.mp4           # Objectif 4
    ├── origin_5_xxx.mp4           # Objectif 5
    ├── origin_6_xxx.mp4           # Objectif 6
    └── preview_xxx.mp4            # Preview assemblé
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.insv` | Master | **COPIER** | Vidéo 360° |
| `.insp` | Master | **COPIER** | Photo 360° |
| `origin_*.mp4` | Master | **COPIER (dossier)** | **ATOMIQUE** : tous les 6 |
| `preview_*.mp4` | Proxy | Optionnel | Preview basse résolution |

#### Points Critiques

- **Pro 2 : Volume atomique** : Si un fichier `origin_X` manque, prise inutilisable
- **Ne jamais séparer les 6 flux**

---

## 5. Smartphones

### 5.1 iOS (iPhone)

#### Structure

```
DCIM/
└── 100APPLE/
    ├── IMG_0001.MOV               # Master ProRes Log
    ├── IMG_0001.AAE               # Éditions non destructives
    └── IMG_0001.HEIC              # Photo
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.MOV` | Master | **COPIER** | Vidéo (vérifier taille > 10 Mo) |
| `.AAE` | Symbiote | **COPIER** | Éditions (crop, trim, filtres) |
| `.HEIC` / `.JPG` | Photo | Optionnel | Selon workflow |

#### Points Critiques

- **Optimize Storage** : Si activé, fichiers peuvent être miniatures (cloud)
- **Vérifier taille** : Master > 10 Mo, miniature < 1 Mo
- **AAE pour référence** : Trace des choix éditoriaux terrain

---

### 5.2 Android (Samsung Galaxy)

#### Structure

```
DCIM/
├── Camera/
│   └── VID_20231027_143000.mp4   # Vidéos
└── Expert RAW/
    └── IMG_20231027_143000.dng   # Photos RAW
```

#### Règles de Filtrage

| Dossier | Action | Justification |
|---------|--------|---------------|
| `DCIM/Camera/` | **COPIER** | Médias utilisateur |
| `DCIM/Facebook/` | **IGNORER** | Compressés réseaux sociaux |
| `DCIM/WhatsApp/` | **IGNORER** | Compressés réseaux sociaux |
| `DCIM/Screenshots/` | **IGNORER** | Captures écran |

---

## 6. Enregistreurs Externes et Audio

### 6.1 Atomos (Ninja V, Shogun)

#### Structure

```
ATOMOS/
├── S001_S001_T001.MOV             # Master ProRes/DNxHR
└── S001_S001_T001.xml             # Métadonnées FCPX
```

#### Règles de Filtrage

| Extension | Type | Action |
|-----------|------|--------|
| `.MOV` | Master | **COPIER** |
| `.xml` | Symbiote | **COPIER** |

---

### 6.2 Enregistreurs Audio (Sound Devices, Zoom)

#### Structure

```
SOUND/
├── T001.WAV                       # Master BWF avec iXML
├── T001.PDF                       # Sound Report
└── T001.CSV                       # Metadata export
```

#### Règles de Filtrage

| Extension | Type | Action | Justification |
|-----------|------|--------|---------------|
| `.WAV` | Master | **COPIER** | BWF avec métadonnées iXML |
| `.PDF` | Rapport | **COPIER** | Sound Report (synchronisation) |
| `.CSV` | Rapport | **COPIER** | Export métadonnées |

---

## 7. Algorithme d'Identification

### 7.1 Phase 1 : Fingerprint (Empreinte)

```python
def identify_source(root_path: str) -> str:
    """Identifie le fabricant par empreinte de structure."""

    # RED: présence de dossiers .RDM
    if glob.glob(f"{root_path}/**/*.RDM", recursive=True):
        return "RED"

    # ARRI: présence de .ale ou .ari
    if glob.glob(f"{root_path}/**/*.ale", recursive=True):
        return "ARRI"

    # Sony Pro: structure XDROOT
    if os.path.exists(f"{root_path}/XDROOT"):
        return "SONY_PRO"

    # Sony Alpha: M4ROOT dans PRIVATE
    if os.path.exists(f"{root_path}/PRIVATE/M4ROOT"):
        return "SONY_ALPHA"

    # Canon Cinema: CONTENTS avec CLIPS
    if os.path.exists(f"{root_path}/CONTENTS/CLIPS001"):
        return "CANON_CINEMA"

    # Blackmagic: fichiers .braw
    if glob.glob(f"{root_path}/**/*.braw", recursive=True):
        return "BLACKMAGIC"

    # GoPro: DCIM/100GOPRO
    if os.path.exists(f"{root_path}/DCIM/100GOPRO"):
        return "GOPRO"

    # DJI: DCIM/100MEDIA avec .SRT
    if glob.glob(f"{root_path}/DCIM/100MEDIA/*.SRT"):
        return "DJI"

    # Insta360: fichiers .insv
    if glob.glob(f"{root_path}/**/*.insv", recursive=True):
        return "INSTA360"

    # Panasonic: PANA_GRP
    if os.path.exists(f"{root_path}/PRIVATE/PANA_GRP"):
        return "PANASONIC"

    # Fujifilm: dossiers *_FUJI
    if glob.glob(f"{root_path}/DCIM/*_FUJI"):
        return "FUJIFILM"

    # Nikon: fichiers .NEV
    if glob.glob(f"{root_path}/**/*.NEV", recursive=True):
        return "NIKON"

    # iOS: 100APPLE
    if os.path.exists(f"{root_path}/DCIM/100APPLE"):
        return "APPLE_IOS"

    # Android générique
    if os.path.exists(f"{root_path}/DCIM/Camera"):
        return "ANDROID"

    return "UNKNOWN"
```

### 7.2 Phase 2 : Matrice de Filtrage

```python
# Configuration par fabricant
FILTER_RULES = {
    "RED": {
        "master_ext": [".R3D"],
        "symbiote_ext": [".RMD"],
        "proxy_ext": [".mov"],
        "ignore_ext": [".rtn"],
        "preserve_structure": True,
        "rename_allowed": False,
    },
    "ARRI": {
        "master_ext": [".mxf", ".mov", ".ari", ".arx"],
        "symbiote_ext": [".ale", ".xml"],
        "proxy_ext": [],
        "ignore_ext": [".frameline"],
        "preserve_structure": False,
        "rename_allowed": False,
    },
    "SONY_PRO": {
        "master_ext": [".MXF"],
        "symbiote_ext": [".XML", ".BIM"],
        "proxy_ext": [".sub"],
        "ignore_ext": [".S01", ".K01"],
        "preserve_structure": True,
        "rename_allowed": False,
    },
    "SONY_ALPHA": {
        "master_ext": [".MP4"],
        "symbiote_ext": [".XML"],
        "proxy_ext": [],
        "ignore_ext": [],
        "preserve_structure": True,
        "rename_allowed": True,  # Compteur simple
    },
    "GOPRO": {
        "master_ext": [".MP4"],
        "symbiote_ext": [],
        "proxy_ext": [".LRV"],
        "ignore_ext": [".THM"],
        "preserve_structure": False,
        "rename_allowed": True,
        "chaptering_regex": r"G[HXL](\d{2})(\d{4})\.MP4",
    },
    "DJI": {
        "master_ext": [".MP4", ".MOV"],
        "symbiote_ext": [".SRT"],
        "proxy_ext": [".LRF"],
        "ignore_ext": [],
        "preserve_structure": False,
        "rename_allowed": True,
    },
    # ... autres fabricants
}
```

### 7.3 Phase 3 : Gestion Conflits de Noms

```python
def safe_rename(original_name: str, source_type: str, card_date: str, camera_id: str) -> str:
    """Renomme les fichiers sources consommateur pour éviter collisions."""

    rules = FILTER_RULES.get(source_type, {})

    if not rules.get("rename_allowed", False):
        # RED, ARRI, Sony Pro: ne jamais renommer
        return original_name

    # Format: YYYYMMDD_CamID_OriginalName
    base, ext = os.path.splitext(original_name)
    return f"{card_date}_{camera_id}_{base}{ext}"
```

---

## 8. Fichiers Parasites Universels

### 8.1 Système macOS

| Pattern | Action |
|---------|--------|
| `.DS_Store` | **SUPPRIMER** |
| `._*` | **SUPPRIMER** |
| `.Spotlight-V100/` | **SUPPRIMER** |
| `.Trashes/` | **SUPPRIMER** |
| `.fseventsd/` | **SUPPRIMER** |
| `.TemporaryItems/` | **SUPPRIMER** |

### 8.2 Système Windows

| Pattern | Action |
|---------|--------|
| `Thumbs.db` | **SUPPRIMER** |
| `Desktop.ini` | **SUPPRIMER** |
| `$RECYCLE.BIN/` | **SUPPRIMER** |
| `System Volume Information/` | **SUPPRIMER** |

### 8.3 Fichiers Temporaires

| Pattern | Action |
|---------|--------|
| `*.tmp` | **IGNORER** |
| `*.bak` | **IGNORER** |
| `~*` | **IGNORER** |

---

## 9. Implémentation O-GMIT

### 9.1 Fichier de Configuration cameras.json

```json
{
  "version": "2.0",
  "manufacturers": {
    "RED": {
      "fingerprint": {"folders": ["*.RDM"]},
      "masters": [".R3D"],
      "symbiotes": [".RMD"],
      "proxies": [".mov"],
      "ignore": [".rtn"],
      "preserve_structure": true,
      "rename_allowed": false
    },
    "ARRI": {
      "fingerprint": {"files": ["*.ale", "*.ari"]},
      "masters": [".mxf", ".mov", ".ari", ".arx"],
      "symbiotes": [".ale", ".xml"],
      "ignore": [".frameline"],
      "preserve_structure": false,
      "rename_allowed": false
    },
    "SONY_PRO": {
      "fingerprint": {"folders": ["XDROOT"]},
      "masters": [".MXF"],
      "symbiotes": [".XML", ".BIM"],
      "proxies": [".sub"],
      "ignore": [".S01", ".K01"],
      "preserve_structure": true,
      "rename_allowed": false
    }
    // ... autres fabricants
  }
}
```

### 9.2 Intégration avec Brique 1 (Agent PWA)

L'agent PWA reçoit des médias d'invités → doit identifier la source et appliquer les règles.

```python
# Dans l'API de réception des uploads
def process_guest_upload(file_path: str, metadata: dict):
    # 1. Identifier le type de source
    source_type = identify_source_from_metadata(metadata)

    # 2. Appliquer les règles de filtrage
    rules = FILTER_RULES.get(source_type, FILTER_RULES["UNKNOWN"])

    # 3. Classifier le fichier
    ext = Path(file_path).suffix.lower()

    if ext in rules["master_ext"]:
        action = "INGEST_MASTER"
    elif ext in rules["symbiote_ext"]:
        action = "INGEST_SYMBIOTE"
    elif ext in rules["proxy_ext"]:
        action = "INGEST_PROXY" if settings.ingest_proxies else "SKIP"
    elif ext in rules["ignore_ext"]:
        action = "SKIP"
    else:
        action = "INGEST_UNKNOWN"

    return action
```

---

## 10. Checklist Implémentation

- [ ] Mettre à jour `cameras.json` avec tous les fabricants
- [ ] Implémenter `identify_source()` dans l'API
- [ ] Ajouter règles de filtrage par fabricant
- [ ] Gérer le chaptering GoPro (regex)
- [ ] Gérer les volumes atomiques Insta360 Pro 2
- [ ] Implémenter le renommage sécurisé pour sources consommateur
- [ ] Ajouter nettoyage parasites macOS/Windows
- [ ] Tests unitaires par fabricant

---

## 11. Références

- Rapport source : `Structures Fichiers Vidéo Appareils Divers.md`
- Specs filtrage initial : `docs/specs/SPECS_FILTRAGE_RUSHES.md`
- Documentation RED : [docs.red.com](https://docs.red.com)
- Documentation ARRI : [arri.com/learn-help](https://www.arri.com/en/learn-help)
- Documentation Sony : [pro.sony](https://pro.sony)
