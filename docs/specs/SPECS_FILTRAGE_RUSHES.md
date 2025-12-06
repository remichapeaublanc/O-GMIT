# Spécifications Filtrage Rushes vs Fichiers Parasites

**Date** : 6 décembre 2025
**Version** : 1.0
**Objectif** : Identification et catégorisation automatique des fichiers sur cartes caméra

---

## Résumé Exécutif

Ce document définit les règles de filtrage pour distinguer les vrais rushes des fichiers parasites sur les cartes mémoire des principales marques de caméras professionnelles.

**Points critiques identifiés :**
1. **Sony XML sidecars** : CONSERVER pour le spanning (clips segmentés)
2. **Sony S03** : Ce sont des proxies, pas des rushes (renommer en `_Proxy`)
3. **DJI LRF** : Proxies déguisés (renommer `.LRF` → `.mp4`)
4. **GoPro chapitrage** : Tri par Groupe 3 (ID) puis Groupe 2 (chapitre)
5. **Fichiers système macOS** : Ignorer tout fichier commençant par `.`
6. **Analyse FFprobe** : Résolution < 1920 = probable proxy

---

## 1. Principes Fondamentaux

### 1.1 Distinction Archive vs Montage

| Contexte | Stratégie | Fichiers conservés |
|----------|-----------|-------------------|
| **Archive Master (LTO/NAS froid)** | Clone bit-à-bit | TOUT (structure complète) |
| **Ingest Montage (SSD/Cloud)** | Filtrage intelligent | Rushes + XML critiques |

### 1.2 Classification des fichiers

| Catégorie | Description | Action |
|-----------|-------------|--------|
| **MASTER** | Vidéo haute résolution (OCN) | CONSERVER |
| **PROXY** | Vidéo basse résolution | SÉPARER / RENOMMER |
| **METADATA_CRITIQUE** | XML sidecar (spanning) | CONSERVER (archivage) |
| **TELEMETRIE** | GPS, gyroscope (SRT) | SÉPARER |
| **PARASITE** | Vignettes, index, DB | SUPPRIMER (montage) |
| **SYSTEME** | Fichiers cachés OS | IGNORER |

---

## 2. Sony : XDROOT et M4ROOT

### 2.1 Architecture XDROOT (FX6, FX9)

```
Private/XDROOT/
├── Clip/
│   ├── C0001.MXF          ← MASTER (SACRÉ)
│   ├── C0001M01.XML       ← METADATA_CRITIQUE (spanning)
│   └── C0002.MXF          ← MASTER
├── Sub/
│   └── C0001S03.mp4       ← PROXY (suffixe S03)
├── Thmbnl/                ← PARASITE (vignettes)
├── General/
│   └── *.BIM, *.IND       ← PARASITE (index DB)
└── MEDIAPRO.XML           ← PARASITE (système)
```

### 2.2 Architecture M4ROOT (A7S III, FX3)

```
Private/M4ROOT/
├── CLIP/
│   ├── C0001.MP4          ← MASTER
│   └── C0001M01.XML       ← METADATA_CRITIQUE
├── SUB/
│   └── C0001S03.mp4       ← PROXY
├── THMBNL/                ← PARASITE
└── MEDIAPRO.XML           ← PARASITE
```

### 2.3 Règles de filtrage Sony

| Pattern | Catégorie | Action Montage |
|---------|-----------|----------------|
| `/Clip/*.MXF` | MASTER | CONSERVER |
| `/CLIP/*.MP4` | MASTER | CONSERVER |
| `/CLIP/*.MXF` | MASTER | CONSERVER |
| `/Clip/*.XML` | METADATA_CRITIQUE | CONSERVER |
| `/Sub/*S03.*` | PROXY | RENOMMER → `_Proxy` |
| `/SUB/*S03.*` | PROXY | RENOMMER → `_Proxy` |
| `*.BIM`, `*.IND` | PARASITE | SUPPRIMER |
| `/Thmbnl/*` | PARASITE | SUPPRIMER |
| `MEDIAPRO.XML` | PARASITE | SUPPRIMER |

### 2.4 Le problème du spanning

> **CRITIQUE** : Les fichiers XML contiennent les informations de spanning (segmentation).

Quand un enregistrement dépasse 4 Go (FAT32), la caméra crée :
- `C0001.MXF` (partie 1)
- `C0002.MXF` (partie 2)
- `C0001M01.XML` (instructions de continuité)

**Sans le XML** : Premiere Pro peut avoir des "sauts" d'image entre les parties.
**Avec le XML** : Le NLE comprend que ces fichiers forment un seul clip.

### 2.5 Renommage proxy Sony S03

```python
import re

def rename_sony_proxy(filename: str) -> str:
    """Renomme C0001S03.mp4 → C0001_Proxy.mp4"""
    return re.sub(r'S03(\.[^.]+)$', r'_Proxy\1', filename)

# Test
rename_sony_proxy("C0001S03.mp4")  # → "C0001_Proxy.mp4"
```

---

## 3. DJI : Drones et Gimbals

### 3.1 Le triptyque DJI

Pour chaque enregistrement, DJI génère 3 fichiers :

| Extension | Type | Description |
|-----------|------|-------------|
| `.MP4` / `.MOV` | MASTER | Vidéo haute résolution |
| `.LRF` | PROXY | Low Resolution File (720p H.264 déguisé) |
| `.SRT` | TELEMETRIE | GPS, altitude, ISO, shutter (SubRip) |

### 3.2 Le secret des fichiers LRF

> **INSIGHT** : Un fichier `.LRF` est un `.MP4` H.264 720p avec extension renommée.

```bash
# Conversion simple
mv DJI_0001.LRF DJI_0001_Proxy.mp4

# Le fichier est immédiatement utilisable comme proxy dans Premiere
```

**Utilité** : Pour le Mavic 3 Cine (ProRes 5.1K très lourd), les LRF sont des proxys gratuits sans transcodage.

### 3.3 Structure DJI

```
DCIM/
├── 100MEDIA/
│   ├── DJI_0001.MP4       ← MASTER
│   ├── DJI_0001.LRF       ← PROXY (renommer en .mp4)
│   ├── DJI_0001.SRT       ← TELEMETRIE (GPS)
│   └── DJI_0002.MP4       ← MASTER
├── MISC/                  ← PARASITE (logs système)
└── DJI/
    └── dji.go.v5/LOG/     ← PARASITE (logs chiffrés .DAT)
```

### 3.4 Règles de filtrage DJI

| Pattern | Catégorie | Action Montage |
|---------|-----------|----------------|
| `*.MP4`, `*.MOV` | MASTER | CONSERVER |
| `*.LRF` | PROXY | RENOMMER → `_Proxy.mp4` |
| `*.SRT` | TELEMETRIE | SÉPARER (dossier Metadata) |
| `/MISC/*` | PARASITE | SUPPRIMER |
| `*.DAT`, `*.LOG` | PARASITE | SUPPRIMER |

### 3.5 Extraction GPS depuis SRT

```python
import re

GPS_PATTERN = re.compile(r'GPS\s*\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)')

def extract_gps_from_srt(srt_content: str) -> list:
    """Extrait les coordonnées GPS du fichier SRT DJI."""
    return [(float(lat), float(lon)) for lat, lon in GPS_PATTERN.findall(srt_content)]
```

---

## 4. GoPro : Le Défi du Chapitrage

### 4.1 Convention de nommage GoPro

| Préfixe | Codec | Exemple |
|---------|-------|---------|
| `GH` | H.264 (AVC) | GH010001.MP4 |
| `GX` | H.265 (HEVC) | GX010001.MP4 |
| `GL` | Low Res | GL010001.LRV |

### 4.2 Le problème du chapitrage

Quand un enregistrement dépasse la limite de taille, GoPro segmente :

```
GX010001.MP4  ← Plan A, Chapitre 1
GX020001.MP4  ← Plan A, Chapitre 2
GX030001.MP4  ← Plan A, Chapitre 3
GX010002.MP4  ← Plan B, Chapitre 1
```

**Le piège** : En tri alphabétique, les fichiers s'entremêlent :

```
GX010001.MP4  (Plan A, Ch.1)
GX010002.MP4  (Plan B, Ch.1)  ← MÉLANGÉ !
GX020001.MP4  (Plan A, Ch.2)
```

### 4.3 Regex de parsing GoPro

```python
import re
from collections import defaultdict

GOPRO_PATTERN = re.compile(r'(G[HXL])(\d{2})(\d{4})\.MP4', re.IGNORECASE)

def parse_gopro_filename(filename: str) -> dict:
    """Parse un nom de fichier GoPro."""
    match = GOPRO_PATTERN.match(filename)
    if not match:
        return None
    return {
        'prefix': match.group(1),      # GX, GH, GL
        'chapter': int(match.group(2)), # 01, 02, 03
        'clip_id': match.group(3)       # 0001, 0002
    }

def group_gopro_chapters(files: list) -> dict:
    """Groupe les fichiers GoPro par clip, triés par chapitre."""
    groups = defaultdict(list)

    for f in files:
        parsed = parse_gopro_filename(f)
        if parsed:
            groups[parsed['clip_id']].append((parsed['chapter'], f))

    # Trier par chapitre
    for clip_id in groups:
        groups[clip_id].sort(key=lambda x: x[0])
        groups[clip_id] = [f for _, f in groups[clip_id]]

    return dict(groups)

# Exemple
files = ["GX010001.MP4", "GX020001.MP4", "GX010002.MP4"]
groups = group_gopro_chapters(files)
# {'0001': ['GX010001.MP4', 'GX020001.MP4'], '0002': ['GX010002.MP4']}
```

### 4.4 Renommage recommandé

```python
def rename_gopro_for_sorting(filename: str) -> str:
    """GX010001.MP4 → GoPro_0001_01.MP4"""
    parsed = parse_gopro_filename(filename)
    if not parsed:
        return filename
    return f"GoPro_{parsed['clip_id']}_{parsed['chapter']:02d}.MP4"
```

### 4.5 Fichiers parasites GoPro

| Extension | Type | Action |
|-----------|------|--------|
| `.MP4` (GX/GH) | MASTER | CONSERVER + REGROUPER |
| `.LRV` | PROXY | RENOMMER → `_Proxy.mp4` |
| `.THM` | PARASITE | SUPPRIMER (vignettes 160x120) |

---

## 5. Canon : Cinema EOS et R-System

### 5.1 Architecture CONTENTS (Cinema EOS : C70, C300)

```
CONTENTS/
├── CLIPS001/
│   ├── A001C001_240329YW.MXF    ← MASTER
│   ├── A001C001_240329YW.XML    ← METADATA
│   └── A001C001_240329YW.CIF    ← PARASITE (système)
├── INDEX.MIT                    ← PARASITE
└── *.SIF                        ← PARASITE
```

### 5.2 Architecture DCIM (R5, R6, R5 C mode photo)

```
DCIM/
├── 100CANON/
│   ├── MVI_0001.MP4             ← MASTER (H.264/H.265)
│   ├── A001C001.CRM             ← MASTER (Cinema RAW Light)
│   └── *.THM                    ← PARASITE
```

### 5.3 Le piège Canon R5 C : Proxy vs Sub Recording

> **ATTENTION** : En mode "Double Slot", les noms ne correspondent PAS.

| Mode | Fichier RAW | Fichier SD | Matching |
|------|-------------|------------|----------|
| **Proxy Rec** | A001C001.CRM | A001C001_Proxy.MP4 | ✅ Automatique |
| **Sub Rec** | A001C001.CRM | MVI_0001.MP4 | ❌ Impossible par nom |

**Recommandation** : Configurer la caméra en mode "Proxy Rec" explicite.

### 5.4 Règles de filtrage Canon

| Pattern | Catégorie | Action |
|---------|-----------|--------|
| `*.MXF` | MASTER | CONSERVER |
| `*.CRM` | MASTER (RAW) | CONSERVER |
| `*.MP4` (DCIM) | MASTER | CONSERVER |
| `*_Proxy.*` | PROXY | SÉPARER |
| `*.XML` (CLIPS) | METADATA | CONSERVER |
| `*.CIF`, `*.SIF` | PARASITE | SUPPRIMER |
| `INDEX.MIT` | PARASITE | SUPPRIMER |
| `*.THM` | PARASITE | SUPPRIMER |

---

## 6. Fichiers Système (Tous fabricants)

### 6.1 Fichiers cachés macOS

> **CRITIQUE** : macOS crée ces fichiers dès qu'une carte est montée.

| Fichier/Dossier | Description | Action |
|-----------------|-------------|--------|
| `.DS_Store` | Préférences d'affichage Finder | IGNORER |
| `.Spotlight-V100/` | Index de recherche | IGNORER |
| `.Trashes/` | Corbeille locale | IGNORER |
| `.fseventsd/` | Journal événements filesystem | IGNORER |
| `._*` | Resource forks | IGNORER |

### 6.2 Règle universelle

```python
def is_system_file(path: str) -> bool:
    """Détecte les fichiers système à ignorer."""
    name = os.path.basename(path)
    return (
        name.startswith('.') or
        name.startswith('._') or
        '.Spotlight' in path or
        '.Trashes' in path or
        '.fseventsd' in path
    )
```

---

## 7. Algorithme de Catégorisation Complet

```python
import os
import re
import subprocess
import json

class RushFilter:
    """Filtre intelligent pour cartes caméra multi-fabricants."""

    # Patterns de détection
    SONY_MASTER_PATHS = ['/Clip/', '/CLIP/']
    SONY_PROXY_PATHS = ['/Sub/', '/SUB/']
    SONY_PROXY_SUFFIX = 'S03'

    GOPRO_PATTERN = re.compile(r'G[HXL]\d{2}\d{4}\.MP4', re.IGNORECASE)

    PARASITES_EXT = {'.thm', '.bim', '.ind', '.cif', '.sif', '.mit', '.dat', '.log'}
    PARASITES_NAMES = {'mediapro.xml', 'index.mit'}
    PARASITES_DIRS = {'thmbnl', 'misc', '.spotlight-v100', '.trashes', '.fseventsd'}

    def classify(self, filepath: str) -> str:
        """Classifie un fichier en catégorie."""
        name = os.path.basename(filepath).lower()
        ext = os.path.splitext(name)[1].lower()
        path_lower = filepath.lower()

        # 1. Fichiers système (ignorer)
        if name.startswith('.') or name.startswith('._'):
            return 'SYSTEM_IGNORE'

        # 2. Dossiers parasites
        for parasite_dir in self.PARASITES_DIRS:
            if f'/{parasite_dir}/' in path_lower or path_lower.endswith(f'/{parasite_dir}'):
                return 'PARASITE_DIR'

        # 3. Extensions parasites
        if ext in self.PARASITES_EXT:
            return 'PARASITE_EXT'

        # 4. Noms parasites
        if name in self.PARASITES_NAMES:
            return 'PARASITE_NAME'

        # 5. Proxies (avant masters car même extension)
        # Sony S03
        if self.SONY_PROXY_SUFFIX in os.path.basename(filepath):
            return 'PROXY_SONY'
        # Chemin proxy Sony
        for proxy_path in self.SONY_PROXY_PATHS:
            if proxy_path.lower() in path_lower:
                return 'PROXY_SONY'
        # DJI LRF
        if ext == '.lrf':
            return 'PROXY_DJI'
        # GoPro LRV
        if ext == '.lrv':
            return 'PROXY_GOPRO'

        # 6. Télémétrie
        if ext == '.srt':
            return 'TELEMETRY_DJI'

        # 7. Métadonnées critiques (XML sidecars)
        if ext == '.xml':
            for master_path in self.SONY_MASTER_PATHS:
                if master_path.lower() in path_lower:
                    return 'METADATA_CRITICAL'
            return 'METADATA_OTHER'

        # 8. Masters vidéo
        if ext in {'.mxf', '.crm'}:
            return 'MASTER_VIDEO'

        if ext in {'.mp4', '.mov'}:
            # Vérifier si c'est dans un dossier Master Sony
            for master_path in self.SONY_MASTER_PATHS:
                if master_path.lower() in path_lower:
                    return 'MASTER_VIDEO'
            # GoPro
            if self.GOPRO_PATTERN.match(os.path.basename(filepath)):
                return 'MASTER_GOPRO'
            # Vérification par résolution si ambiguïté
            resolution = self._get_resolution(filepath)
            if resolution and resolution[0] >= 1920:
                return 'MASTER_VIDEO'
            elif resolution and resolution[0] < 1920:
                return 'PROXY_RESOLUTION'
            return 'MASTER_VIDEO'  # Par défaut

        return 'UNKNOWN'

    def _get_resolution(self, filepath: str) -> tuple:
        """Obtient la résolution via FFprobe."""
        try:
            cmd = [
                'ffprobe', '-v', 'error',
                '-select_streams', 'v:0',
                '-show_entries', 'stream=width,height',
                '-of', 'json',
                filepath
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            data = json.loads(result.stdout)
            if data.get('streams'):
                return (data['streams'][0]['width'], data['streams'][0]['height'])
        except Exception:
            pass
        return None

    def get_action(self, category: str, context: str = 'montage') -> str:
        """Retourne l'action recommandée selon le contexte."""
        actions = {
            'MASTER_VIDEO': 'CONSERVER',
            'MASTER_GOPRO': 'CONSERVER_REGROUPER',
            'PROXY_SONY': 'RENOMMER_PROXY',
            'PROXY_DJI': 'RENOMMER_PROXY',
            'PROXY_GOPRO': 'RENOMMER_PROXY',
            'PROXY_RESOLUTION': 'SEPARER',
            'METADATA_CRITICAL': 'CONSERVER' if context == 'archive' else 'CONSERVER_RECOMMANDE',
            'METADATA_OTHER': 'SUPPRIMER',
            'TELEMETRY_DJI': 'SEPARER',
            'PARASITE_DIR': 'SUPPRIMER',
            'PARASITE_EXT': 'SUPPRIMER',
            'PARASITE_NAME': 'SUPPRIMER',
            'SYSTEM_IGNORE': 'IGNORER',
            'UNKNOWN': 'CONSERVER'  # Prudence
        }
        return actions.get(category, 'CONSERVER')
```

---

## 8. Tableau Récapitulatif Global

| Fabricant | Extension | Type | Archive | Montage |
|-----------|-----------|------|---------|---------|
| **Sony** | .MXF | Master | CONSERVER | CONSERVER |
| **Sony** | .MP4 (CLIP) | Master | CONSERVER | CONSERVER |
| **Sony** | .XML (CLIP) | Metadata | CONSERVER | CONSERVER |
| **Sony** | S03.* | Proxy | CONSERVER | RENOMMER |
| **Sony** | .BIM, .IND | Parasite | CONSERVER | SUPPRIMER |
| **DJI** | .MP4, .MOV | Master | CONSERVER | CONSERVER |
| **DJI** | .LRF | Proxy | CONSERVER | RENOMMER |
| **DJI** | .SRT | Telemetry | CONSERVER | SÉPARER |
| **GoPro** | .MP4 (GX/GH) | Master | CONSERVER | REGROUPER |
| **GoPro** | .LRV | Proxy | CONSERVER | RENOMMER |
| **GoPro** | .THM | Parasite | CONSERVER | SUPPRIMER |
| **Canon** | .MXF, .CRM | Master | CONSERVER | CONSERVER |
| **Canon** | .CIF, .SIF | Parasite | CONSERVER | SUPPRIMER |
| **Tous** | .* (cachés) | Système | IGNORER | IGNORER |

---

## 9. Checklist d'implémentation

### Détection
- [ ] Ignorer fichiers commençant par `.`
- [ ] Détecter fabricant par structure (XDROOT, M4ROOT, DCIM, CONTENTS)
- [ ] Parser extensions ET chemins

### Sony
- [ ] Conserver XML sidecars (spanning)
- [ ] Identifier proxies par `S03` ou chemin `/Sub/`
- [ ] Renommer `S03` → `_Proxy`

### DJI
- [ ] Renommer `.LRF` → `_Proxy.mp4`
- [ ] Séparer `.SRT` dans dossier Metadata
- [ ] Supprimer dossiers MISC et logs

### GoPro
- [ ] Parser noms avec regex `G[HXL](\d{2})(\d{4})`
- [ ] Grouper chapitres par clip_id
- [ ] Renommer pour tri chronologique
- [ ] Supprimer `.THM`

### Canon
- [ ] Vérifier mode Proxy Rec vs Sub Rec
- [ ] Conserver XML (CLIPS)
- [ ] Supprimer .CIF, .SIF

### Validation
- [ ] FFprobe pour résolution ambiguë
- [ ] Test avec vraies cartes de chaque fabricant

---

## Références

- [Sony XDCAM Structure](https://us.community.sony.com/s/question/0D50B00004YTYeiSAH/)
- [DJI LRF Files](https://filtergrade.com/what-are-lrf-files-on-dji-drones/)
- [GoPro File Naming](https://community.gopro.com/s/article/GoPro-Camera-File-Naming-Convention)
- [Canon XF-AVC Structure](https://support.usa.canon.com/kb/s/article/ART165712)
- [FFprobe Documentation](https://ffmpeg.org/ffprobe.html)

---

*Document créé le 6 décembre 2025*
