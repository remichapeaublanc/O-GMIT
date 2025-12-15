# Audit Brique 2 Prep - Code vs Specifications
**Date:** 9 decembre 2025
**Version:** v0.3.0

---

## Resume executif

| Categorie | Implemente | Partiel | Non implemente |
|-----------|------------|---------|----------------|
| **Rush Detector** | 1 | 1 | 3 |
| **Metadata Extractor** | 2 | 0 | 4 |
| **Files Organizer** | 0 | 0 | 4 |
| **Proxy Factory** | 3 | 1 | 2 |
| **Database** | 2 | 1 | 2 |
| **Dashboard** | 3 | 1 | 3 |
| **Integration B1** | 1 | 1 | 1 |
| **TOTAL** | **12** | **5** | **19** |

**Taux de completion global: ~33%**

---

## 1. Rush Detector

### Specifications attendues (doc 02_RUSH_DETECTOR.md)

| Fonctionnalite | Spec | Code | Statut | Details |
|----------------|------|------|--------|---------|
| Classification multi-types (RUSH_VIDEO, CAMERA_PROXY, etc.) | Oui | Partiel | ⚠️ PARTIEL | `filter_rules.py` a 2 categories: `rush` et `not_rush` au lieu de 7 |
| Detection patterns proxy camera (Sony S01, Canon _L, DJI _S) | Oui | Non | ❌ ABSENT | Pas de regex `*S\d{2}` ni `*_L` dans le code |
| Seuil taille minimum configurable | 50 Mo | 100 Mo hardcode | ⚠️ PARTIEL | `MIN_RUSH_SIZE_MB = 100` dans filter_rules.py |
| Detection duree minimum (<2s = proxy) | Oui | Non | ❌ ABSENT | Pas de verification duree pour classification |
| Dossiers ignores (.Spotlight-V100, THMBNL) | Oui | Non | ❌ ABSENT | Pas de blacklist de dossiers |
| Fichier config YAML extensible | Oui | Non | ❌ ABSENT | Regles hardcodees dans le code Python |
| Score de confiance classification | 0.0-1.0 | Non | ❌ ABSENT | Pas de champ confidence |

### Code actuel (`filter_rules.py`)

```python
# Simplifie - 2 categories seulement
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mxf", ...}
IGNORED_EXTENSIONS = {".thm", ".xml", ".bim", ...}
MIN_RUSH_SIZE_MB = 100  # Hardcode

def classify_file(path, size):
    if ext in IGNORED_EXTENSIONS:
        return "not_rush"
    if ext in VIDEO_EXTENSIONS and size > MIN_RUSH_SIZE_MB * 1024 * 1024:
        return "rush"
    return "not_rush"
```

### Actions requises

| Priorite | Action | Effort |
|----------|--------|--------|
| P1 | Ajouter detection patterns proxy camera (regex Sony/Canon/DJI) | 2h |
| P1 | Creer enum FileType avec 7 categories | 1h |
| P2 | Ajouter verification duree via FFprobe | 2h |
| P2 | Externaliser config dans rush_detection.yaml | 3h |
| P3 | Ajouter score de confiance | 2h |

---

## 2. Metadata Extractor

### Specifications attendues (doc 03_METADATA_EXTRACTOR.md)

| Fonctionnalite | Spec | Code | Statut | Details |
|----------------|------|------|--------|---------|
| Extraction FFprobe basique | Oui | Oui | ✅ OK | `metadata_extractor.py` utilise ffprobe |
| Parsing sidecars Sony XML | Oui | Non | ❌ ABSENT | Pas de parser XML Sony |
| Parsing sidecars Canon CRM | Oui | Non | ❌ ABSENT | Pas de parser Canon |
| Integration ExifTool | Optionnel | Non | ❌ ABSENT | Pas d'appel exiftool |
| Fusion multi-sources (brique1 + ffprobe + sidecar) | Oui | Partiel | ⚠️ PARTIEL | Seulement ffprobe |
| Gestion conflits avec priorite | Oui | Non | ❌ ABSENT | Pas de MetadataConflictResolver |
| Schema RushMetadata complet (40+ champs) | Oui | Partiel | ⚠️ PARTIEL | ~15 champs extraits |
| Extraction GPS | Oui | Non | ❌ ABSENT | Pas d'extraction GPS |

### Code actuel (`metadata_extractor.py`)

```python
def extract_metadata(path):
    # FFprobe seulement - ~15 champs
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", ...]
    # Retourne: duration, width, height, fps, codec
    # MANQUE: color_primaries, timecode, lens, iso, gps, etc.
```

### Actions requises

| Priorite | Action | Effort |
|----------|--------|--------|
| P1 | Ajouter extraction color_primaries, color_transfer | 2h |
| P1 | Creer parser Sony XML sidecar | 4h |
| P2 | Creer parser Canon XMP | 4h |
| P2 | Implementer MetadataConflictResolver | 3h |
| P3 | Ajouter extraction GPS (GoPro GPMF, DJI SRT) | 6h |

---

## 3. Files Organizer

### Specifications attendues (doc 04_FILES_ORGANIZER.md)

| Fonctionnalite | Spec | Code | Statut | Details |
|----------------|------|------|--------|---------|
| Systeme de templates YAML | Oui | Non | ❌ ABSENT | Aucun code organizer |
| Creation symlinks | Oui | Non | ❌ ABSENT | `organizer.py` est vide (placeholder) |
| Calcul DAY_01, DAY_02 | Oui | Non | ❌ ABSENT | Pas de fonction calculate_day_label |
| Validation structure (broken links) | Oui | Non | ❌ ABSENT | Pas de validation |
| Numerotation sequentielle clips | Oui | Non | ❌ ABSENT | Pas de clip_counters |

### Code actuel (`organizer.py`)

```python
# FICHIER QUASI-VIDE
"""Files Organizer - A implementer"""

def organize_files(task_id: str):
    # TODO: Implementation
    pass
```

### Actions requises

| Priorite | Action | Effort |
|----------|--------|--------|
| P2 | Implementer templates YAML | 4h |
| P2 | Implementer creation symlinks | 4h |
| P2 | Implementer calcul DAY_XX | 2h |
| P3 | Ajouter validation structure | 2h |

---

## 4. Proxy Factory

### Specifications attendues (doc 05_PROXY_FACTORY.md)

| Fonctionnalite | Spec | Code | Statut | Details |
|----------------|------|------|--------|---------|
| Encodage HEVC via FFmpeg | Oui | Oui | ✅ OK | worker.py utilise FFmpeg |
| Support Intel QSV (hardware) | Oui | Prepare | ⚠️ PARTIEL | Commente, utilise libx264 en dev |
| Audio: `-map 0:a -c:a copy` | OBLIGATOIRE | Oui | ✅ OK | Bien implemente |
| Conteneur MOV avec suffixe _Proxy | Oui | Oui | ✅ OK | Config correcte |
| Deduplication (copie proxy existant) | Oui | Oui | ✅ OK | `copy_proxy()` implemente |
| Queue Redis | Oui | Non | ❌ ABSENT | Utilise API polling, pas Redis |
| GNU Parallel | Oui | Non | ❌ ABSENT | Traitement sequentiel |
| Reporting HTML | Oui | Non | ❌ ABSENT | Pas de generation rapport |
| Presets qualite (fast/standard/high) | Oui | Non | ❌ ABSENT | Un seul preset hardcode |

### Code actuel (`worker.py`)

```python
# POINTS POSITIFS:
# - Deduplication implementee (copy_proxy)
# - Audio copy preservant tous les canaux
# - Suffixe _Proxy correct
# - Conteneur MOV

# POINTS NEGATIFS:
# - libx264 au lieu de hevc_qsv
# - Pas de Redis (polling API)
# - Traitement sequentiel (pas parallel)
# - Pas de presets configurables
```

### Actions requises

| Priorite | Action | Effort |
|----------|--------|--------|
| P1 | Activer HEVC QSV pour prod | 2h |
| P2 | Implementer presets qualite | 2h |
| P3 | Migrer vers queue Redis | 4h |
| P3 | Ajouter traitement parallele | 4h |
| P3 | Generer rapports HTML | 4h |

---

## 5. Database

### Specifications attendues (doc 06_DATABASE.md)

| Fonctionnalite | Spec | Code | Statut | Details |
|----------------|------|------|--------|---------|
| Base SQLite prep_index.db | Oui | Oui | ✅ OK | `database.py` cree la base |
| Table rushes (40+ colonnes) | Oui | Partiel | ⚠️ PARTIEL | ~20 colonnes implementees |
| Table ignored_files | Oui | Non | ❌ ABSENT | Pas de tracking fichiers ignores |
| Table metadata_conflicts | Oui | Non | ❌ ABSENT | Pas de gestion conflits |
| Table proxy_jobs | Oui | Oui | ✅ OK | Implemente dans database.py |
| Index de performance | Oui | Partiel | ⚠️ PARTIEL | Quelques index manquants |
| Vue rushes_summary | Oui | Non | ❌ ABSENT | Pas de vues SQL |

### Code actuel (`database.py`)

```python
# Tables implementees:
# - tasks (taches de preparation)
# - rushes (fichiers video indexes)
# - proxies (statut generation)

# Tables MANQUANTES:
# - ignored_files
# - metadata_conflicts
# - proxy_batches

# Colonnes MANQUANTES dans rushes:
# - color_primaries, color_transfer, color_matrix
# - timecode_source, timecode_confidence
# - gps_latitude, gps_longitude
# - metadata_quality, classification_confidence
```

### Actions requises

| Priorite | Action | Effort |
|----------|--------|--------|
| P2 | Ajouter colonnes couleur dans rushes | 1h |
| P2 | Creer table ignored_files | 1h |
| P3 | Creer table metadata_conflicts | 1h |
| P3 | Ajouter vues SQL pour stats | 2h |

---

## 6. Dashboard React

### Specifications attendues

| Fonctionnalite | Spec | Code | Statut | Details |
|----------------|------|------|--------|---------|
| Liste des taches | Oui | Oui | ✅ OK | App.tsx affiche les taches |
| Stats globales | Oui | Oui | ✅ OK | Compteurs pending/running/completed |
| Polling auto (5s) | Oui | Oui | ✅ OK | POLL_INTERVAL = 5000 |
| Bouton "Sync depuis Backup" | Oui | Oui | ✅ OK | handleSync() implemente |
| Actions par tache (Classifier, Extraire, Proxies) | Oui | Oui | ✅ OK | Boutons implementes |
| Vue fichiers par tache | Oui | Non | ❌ ABSENT | Pas de page detail fichiers |
| Configuration proxy | Oui | Non | ❌ ABSENT | Pas de panneau config |
| Rapports telechargables | Oui | Non | ❌ ABSENT | Pas d'export PDF/HTML |
| Theme sombre coherent | Oui | Oui | ✅ OK | Classes ogmit-* appliquees |

### Mismatch Types Frontend/Backend

```typescript
// Dashboard attend:
interface PrepTask {
  operator_name: string;  // API renvoie "cadreur"
  camera_name: string;    // API renvoie "camera"
  rush_count: number;     // API renvoie "total_files"
}

// Necessaire: Adapter soit l'API soit le frontend
```

### Actions requises

| Priorite | Action | Effort |
|----------|--------|--------|
| P1 | Corriger mismatch types API/Frontend | 2h |
| P2 | Ajouter page detail fichiers | 4h |
| P3 | Ajouter panneau configuration | 4h |
| P3 | Ajouter export rapports | 4h |

---

## 7. Integration Brique 1

### Specifications attendues

| Fonctionnalite | Spec | Code | Statut | Details |
|----------------|------|------|--------|---------|
| Endpoint /sync depuis Backup | Oui | Oui | ✅ OK | `main.py` sync_from_backup() |
| Lecture jobs VERIFIED_OK | Oui | Partiel | ⚠️ PARTIEL | Lit tasks.json mais pas filtrage strict |
| Evenement backup_completed | Oui | Non | ❌ ABSENT | Pas de webhook/event, polling manuel |
| Enrichissement depuis path B1 | Oui | Partiel | ⚠️ PARTIEL | Extrait certaines metadonnees du path |

### Actions requises

| Priorite | Action | Effort |
|----------|--------|--------|
| P2 | Implementer webhook backup_completed | 4h |
| P2 | Filtrer strictement VERIFIED_OK | 1h |

---

## 8. Pipeline Global

### Specifications attendues (doc 01_ARCHITECTURE_GLOBALE.md)

| Etape | Spec | Code | Statut | Automatique? |
|-------|------|------|--------|--------------|
| 1. Event backup_completed | Oui | Non | ❌ ABSENT | Non - polling manuel |
| 2. Rush Detector (scan) | Oui | Oui | ✅ OK | Non - bouton manuel |
| 3. Metadata Extractor | Oui | Partiel | ⚠️ PARTIEL | Non - bouton manuel |
| 4. Files Organizer | Oui | Non | ❌ ABSENT | N/A |
| 5. Proxy Factory | Oui | Oui | ✅ OK | Non - bouton manuel |
| 6. Event preparation_completed | Oui | Non | ❌ ABSENT | N/A |

**Pipeline automatique:** NON - Toutes les etapes sont manuelles via Dashboard

---

## 9. Resume des priorites

### P1 - Critiques (bloquer le fonctionnement)

| # | Action | Module | Effort |
|---|--------|--------|--------|
| 1 | Corriger mismatch types API/Frontend | Dashboard | 2h |
| 2 | Ajouter detection patterns proxy camera | Rush Detector | 2h |
| 3 | Ajouter extraction color_primaries/transfer | Metadata | 2h |
| 4 | Activer HEVC QSV en production | Proxy Factory | 2h |

### P2 - Importants (fonctionnalite degradee)

| # | Action | Module | Effort |
|---|--------|--------|--------|
| 5 | Implementer Files Organizer (symlinks) | Organizer | 8h |
| 6 | Creer parser Sony XML sidecar | Metadata | 4h |
| 7 | Ajouter page detail fichiers | Dashboard | 4h |
| 8 | Implementer webhook backup_completed | Integration | 4h |
| 9 | Externaliser config YAML | Rush Detector | 3h |

### P3 - Ameliorations (qualite)

| # | Action | Module | Effort |
|---|--------|--------|--------|
| 10 | Migrer vers queue Redis | Proxy Factory | 4h |
| 11 | Ajouter traitement parallele | Proxy Factory | 4h |
| 12 | Generer rapports HTML | Proxy Factory | 4h |
| 13 | Ajouter extraction GPS | Metadata | 6h |

---

## 10. Checklist Fonctionnement

| Aspect | Etat | Note |
|--------|------|------|
| API demarre? | ✅ | Port 9002 |
| Dashboard demarre? | ✅ | Port 8502 |
| Worker demarre? | ✅ | Container interne |
| Sync B1 fonctionne? | ✅ | Bouton Dashboard |
| Classification fonctionne? | ⚠️ | Basique, pas patterns camera |
| Extraction metadata? | ⚠️ | FFprobe seulement |
| Generation proxy? | ✅ | OK avec libx264 |
| Organisation fichiers? | ❌ | Non implemente |
| Pipeline automatique? | ❌ | Tout est manuel |

---

## 11. Conclusion

La Brique 2 est a environ **33% de completion** par rapport aux specifications.

**Points forts:**
- Architecture de base fonctionnelle (API, Dashboard, Worker)
- Proxy Factory avec deduplication bien implementee
- Audio copy preservant tous les canaux (conformite Premiere Pro)

**Points faibles:**
- Files Organizer completement absent
- Pipeline 100% manuel (pas d'automatisation)
- Classification rushes trop basique
- Extraction metadonnees limitee a FFprobe

**Recommendation:** Prioriser P1 (8h) puis Files Organizer (8h) pour atteindre 50% de completion.

---

*Document genere le 2025-12-09*
