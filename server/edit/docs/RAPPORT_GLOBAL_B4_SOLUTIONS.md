# Rapport Global B4 Edit - Solutions Retenues

**Version:** 3.0
**Date:** 2025-12-29
**Statut:** COMPLET - Workflow, Interface, Plan d'implémentation

---

## Introduction

Ce document synthétise les solutions retenues pour la brique B4 Edit après analyse critique des 8 rapports de recherche externes. Chaque décision est confrontée aux besoins réels du projet O-GMIT et au parc matériel LRT 2026.

**Rapports de recherche sources :**
- `edit/docs/RECHERCHE_SYNC_MULTICAM_AUTOMATISEE.md`
- `edit/docs/RECHERCHE_AGREGATION_METADATA_SQLITE.md`
- `edit/docs/RECHERCHE_CONVERSION_NOTES_MARKERS.md`
- `edit/docs/RECHERCHE_LIAISON_PROXY_ORIGINAL_XML.md`
- `edit/docs/RECHERCHE_SYNCMAP_FRAMERATES_MIXTES.md`
- `edit/docs/RECHERCHE_LUTS_METADATA_PREMIERE.md`
- `edit/docs/RECHERCHE_OPTIMISATION_XML_NAS_SYNOLOGY.md`
- `edit/docs/RECHERCHE_VALIDATION_XML_PREMIERE.md`

---

## Workflow Global B4 Edit

### Vue d'ensemble

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        WORKFLOW COMPLET B4 EDIT                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                   │
│  │      B1      │    │      B2      │    │      B3      │                   │
│  │    Backup    │    │     Prep     │    │    Notes     │                   │
│  │              │    │              │    │              │                   │
│  │  • Cadreurs  │    │ • Métadonnées│    │ • Notes      │                   │
│  │  • Caméras   │    │ • Timecodes  │    │ • Ratings    │                   │
│  │  • Dates     │    │ • Proxies    │    │ • Pilotes    │                   │
│  └──────┬───────┘    └──────┬───────┘    └──────┬───────┘                   │
│         │                   │                   │                            │
│         └───────────────────┼───────────────────┘                            │
│                             │                                                │
│                             ▼                                                │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                           B4 EDIT                                     │   │
│  │                                                                       │   │
│  │   1. Agrégation des données (B1 + B2 + B3)                           │   │
│  │   2. Synchronisation multicam (TC / LTC / Timestamp)                 │   │
│  │   3. Génération fichiers :                                           │   │
│  │      • LRT2026_J01_SyncMap.xml    → Structure projet                 │   │
│  │      • LRT2026_J01_PostImport.jsx → Script post-import               │   │
│  │                                                                       │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                             │                                                │
│                             │ Téléchargement                                 │
│                             ▼                                                │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                      POSTE MONTEUR                                    │   │
│  │                                                                       │   │
│  │   Adobe Premiere Pro                                                  │   │
│  │   ─────────────────────                                               │   │
│  │                                                                       │   │
│  │   ÉTAPE 1 : File → Import → LRT2026_J01_SyncMap.xml                  │   │
│  │             Premiere crée automatiquement :                           │   │
│  │             ✅ Bins (RUSHES/DAY_01/REMI_FX3/...)                      │   │
│  │             ✅ Clips avec métadonnées                                 │   │
│  │             ✅ Séquence SyncMap multi-pistes                          │   │
│  │             ✅ Marqueurs [★★★][CADREUR] #XX                          │   │
│  │                                                                       │   │
│  │   ÉTAPE 2 : File → Scripts → LRT2026_J01_PostImport.jsx              │   │
│  │             Le script exécute :                                       │   │
│  │             ✅ Attachement proxies                                    │   │
│  │             ✅ Mute pistes LTC                                        │   │
│  │             ✅ Application LUT presets                                │   │
│  │                                                                       │   │
│  │   ÉTAPE 3 : MONTAGE !                                                 │   │
│  │                                                                       │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Résumé en 3 étapes

| Étape | Acteur | Action | Résultat |
|-------|--------|--------|----------|
| 1 | **B4 (NAS)** | Génère `.xml` + `.jsx` | Fichiers prêts |
| 2 | **Monteur** | Import XML + Run Script | Projet configuré |
| 3 | **Monteur** | Monte ! | Production |

### Fichiers générés par B4

| Fichier | Contenu | Taille estimée |
|---------|---------|----------------|
| `LRT2026_J01_SyncMap.xml` | Bins, clips, séquence, marqueurs | ~5-50 MB |
| `LRT2026_J01_PostImport.jsx` | Script proxy + audio + LUT | ~50 KB |

---

## 1. Parc Caméras O-GMIT (LRT 2026)

### Caméras principales (avec TC natif)

| Caméra | Profil Colorimétrique | Méthode Sync |
|--------|----------------------|--------------|
| Sony FX3 | S-Log3 | TC Metadata |
| Sony FX6 | S-Log3 | TC Metadata |
| DJI Ronin 4D | D-Log | TC Metadata |

### Caméras avec TC externe (boîtier Tentacle ou similaire)

| Caméra | Méthode Sync |
|--------|--------------|
| Caméras hybrides avec entrée audio TC | LTC Audio |

### Caméras orphelines (sans TC)

| Caméra | Profil | Méthode Sync |
|--------|--------|--------------|
| GoPro | Standard/Flat | Timestamp Fallback |
| Drones DJI (grand public) | D-Cinelike | Timestamp Fallback |
| Smartphones | Variable | Timestamp Fallback |

---

## 2. Synchronisation Multicaméra

**Source :** `RECHERCHE_SYNC_MULTICAM_AUTOMATISEE.md` (sections 2.1, 2.2, 3.2)

### Hiérarchie des méthodes de synchronisation

```
┌─────────────────────────────────────────────────────────────────┐
│                   PRIORITÉ DE SYNCHRONISATION                   │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  1. TC METADATA (Priorité maximale)                             │
│     → Précision : Frame-accurate                                │
│     → Sources : Sony FX3/FX6, DJI Ronin 4D                      │
│     → Extraction : ffprobe -show_entries format_tags=timecode   │
│     → Réf. rapport : Section 2.1.2                              │
│                                                                 │
│  2. LTC AUDIO (Priorité haute)                                  │
│     → Précision : Frame-accurate                                │
│     → Sources : Caméras avec boîtier TC externe                 │
│     → Extraction : FFmpeg + libltc (pipeline)                   │
│     → Réf. rapport : Section 2.1.1                              │
│                                                                 │
│  3. TIMESTAMP FALLBACK (Priorité basse)                         │
│     → Précision : ±1-5 secondes (approximatif)                  │
│     → Sources : GoPro, drones, smartphones                      │
│     → Extraction : ffprobe creation_time (déjà dans B2)         │
│     → DÉCISION O-GMIT : Alternative pragmatique au waveform     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Décisions techniques

| Proposition recherche | Décision O-GMIT | Justification |
|----------------------|-----------------|---------------|
| Sync TC Metadata | **RETENU** | Méthode principale pour caméras pro |
| Sync LTC Audio (libltc) | **RETENU** | Nécessaire pour caméras + boîtier TC |
| Sync Waveform (librosa/scipy) | **REPORTÉ v2** | Coûteux, peu utile pour orphelins (audio inutilisable) |
| Timestamp Fallback | **AJOUTÉ** | Solution pragmatique pour orphelins |
| Module Watchdog | **EXCLU** | Déjà couvert par B1 Backup |
| Re-wrap MP4→MOV | **À ÉVALUER** | Si sources MP4 sans TC persistant |

### Dépendances retenues (sync)

| Dépendance | Version | Usage |
|------------|---------|-------|
| `ffmpeg` / `ffprobe` | ≥4.4 | Extraction métadonnées, conversion audio |
| `libltc` | ≥1.3 | Décodage LTC audio |
| `lxml` | ≥4.9 | Génération XML |

### Dépendances reportées (v2)

| Dépendance | Raison du report |
|------------|------------------|
| `librosa` | Waveform sync non prioritaire |
| `scipy` | Idem |
| `audio-offset-finder` | Idem |

### Code de référence - Extraction LTC

Voir `RECHERCHE_SYNC_MULTICAM_AUTOMATISEE.md` section 5.1 :
```python
# Pipeline FFmpeg → libltc (sans fichier intermédiaire)
ffmpeg_cmd = [
    'ffmpeg', '-i', video_path,
    '-map', f'0:a:{audio_channel_index}',
    '-ar', '48000', '-ac', '1',
    '-f', 's16le', '-'
]
ltcdump_cmd = ['ltcdump', '-', '-f', '25']
```

---

## 3. Format de sortie : Sync Map XML FCP7

**Source :** `RECHERCHE_SYNC_MULTICAM_AUTOMATISEE.md` (section 3.2)

### Concept retenu

La "Sync Map" est une timeline XML FCP7 où :
- Chaque source caméra est sur une piste dédiée (V1/A1, V2/A2, etc.)
- Les clips sont positionnés à leur temps absolu (TC ou timestamp)
- Les vides représentent les absences de tournage

### Workflow utilisateur

1. Importer le XML généré par B4 dans Premiere Pro
2. Obtenir une séquence avec tous les rushes alignés verticalement
3. Créer manuellement la séquence multicam source (action triviale)

### Structure XML cible

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4">
  <sequence>
    <name>LRT2026_SyncMap_J01</name>
    <rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate>
    <media>
      <video>
        <track><!-- V1 : Sony FX3 CAM_A --></track>
        <track><!-- V2 : Sony FX6 CAM_B --></track>
        <track><!-- V3 : Ronin 4D CAM_C --></track>
        <track><!-- V4 : GoPro (timestamp) --></track>
      </video>
    </media>
  </sequence>
</xmeml>
```

---

## 4. Source de Données et Organisation

**Source :** `RECHERCHE_AGREGATION_METADATA_SQLITE.md` (sections 2, 3, 4, 5)

### Source de données principale : B2 `prep_files.db`

B4 utilise les données de B2 Prep (pas B1 Backup) car B2 extrait déjà toutes les métadonnées nécessaires.

**Champs disponibles dans B2 :**

| Champ | Table | Usage B4 |
|-------|-------|----------|
| `duration_ms` | files | Durée clips XML |
| `framerate` | files | Timebase séquence |
| `color_space`, `color_transfer` | files | Profil colorimétrique |
| `width`, `height` | files | Résolution |
| `file_created_at` | files | Timestamp Fallback (orphelins) |
| `absolute_path` | files | Chemin source |
| `proxy_path` | proxies | Chemin proxy |

**Champ MANQUANT à ajouter dans B2 :**

| Champ | Action | Fichier B2 à modifier |
|-------|--------|----------------------|
| `timecode_start` | **AJOUTER** colonne TEXT | `prep/api/src/db/schema/prep_files.sql` |

Le code d'extraction existe déjà (`metadata_extractor.py` ligne 227) mais la colonne n'existe pas.

### Organisation des timelines (SIMPLIFIÉE)

**Décision O-GMIT** : Pas de clustering automatique en "scènes". Organisation simple :

```
┌─────────────────────────────────────────────────────────────────┐
│                  ORGANISATION DES TIMELINES                     │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  NIVEAU 1 : Par JOUR de tournage                                │
│  ─────────────────────────────────                              │
│  → 1 fichier XML par jour : LRT2026_J01_SyncMap.xml             │
│                                                                 │
│  NIVEAU 2 : Par CADREUR + CAMÉRA (pistes)                       │
│  ────────────────────────────────────────                       │
│  → 1 piste vidéo par combinaison cadreur/caméra                 │
│  → Nom de piste : "REMI_FX3" ou "MARIE_RONIN4D"                 │
│                                                                 │
│  FALLBACK : Si trop complexe                                    │
│  ────────────────────────────                                   │
│  → 1 fichier XML par cadreur/jour                               │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

**Structure XML exemple (1 jour, 3 cadreurs) :**

```xml
<sequence>
  <name>LRT2026_J01_SyncMap</name>
  <media>
    <video>
      <track><name>REMI_FX3</name><!-- clips Rémi Sony FX3 --></track>
      <track><name>REMI_GOPRO</name><!-- clips Rémi GoPro --></track>
      <track><name>MARIE_FX6</name><!-- clips Marie Sony FX6 --></track>
      <track><name>JULIEN_RONIN4D</name><!-- clips Julien Ronin 4D --></track>
    </video>
  </media>
</sequence>
```

### Décisions techniques

| Proposition recherche | Décision O-GMIT | Justification |
|----------------------|-----------------|---------------|
| Sessionization SQL (Window Functions) | **EXCLU** | Trop complexe, pas de besoin "scènes" |
| Regroupement par jour | **RETENU** | 1 XML par jour |
| Index composite `(camera_id, timestamp)` | **SIMPLIFIÉ** | Index par task_id suffit (B2) |
| WAL mode SQLite | **RETENU** | Déjà actif dans B2 |
| Timestamps INTEGER (epoch) | **NON NÉCESSAIRE** | ISO8601 OK pour tri par jour |
| Renommage virtuel | **RETENU** | Ne jamais renommer fichiers Sony |
| Chemins UNC `file:////` | **RETENU** | Traduction Linux→Windows dans B4 |

### Sidecars gérés par B2

| Type | Extension | Source | Géré B2 |
|------|-----------|--------|---------|
| Sony NonRealTimeMeta | `.xml` | FX3/FX6 | ✅ `metadata_extractor.py` |
| Sony Real-Time | `.bim` | FX3/FX6 | ✅ Classification SYMBIOTE |
| DJI Télémétrie | `.srt` | Ronin 4D, drones | ✅ `parse_dji_srt()` |

### Données de B1 nécessaires

B4 récupère de B1 (`files_index.db`) uniquement :
- `project_name` (via `cards` table)
- `cadreur` (via `cards` table)
- `camera` (via `cards` table)
- `shoot_date` (via `cards` table)

Ces infos permettent de construire les noms de pistes et fichiers XML.

---

## 5. Conversion Notes B3 → Markers XML

**Source :** `RECHERCHE_CONVERSION_NOTES_MARKERS.md` (sections 4, 5, 7)

### Limitation critique Premiere Pro

```
⚠️  Les balises <color> XML sont IGNORÉES par Premiere Pro.
    Tous les marqueurs importés via XML sont VERTS par défaut.

    SOLUTION : Catégorisation par convention de nommage dans <name>
```

### Format des marqueurs O-GMIT/LRT

```
┌─────────────────────────────────────────────────────────────────┐
│                FORMAT MARQUEUR O-GMIT/LRT                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  <name> = [ÉTOILES][CADREUR][MULTI?] #NUMÉROS - Description     │
│                                                                 │
│  Composants :                                                   │
│  ─────────────                                                  │
│  ÉTOILES  : ★ à ★★★★★ (rating 1-5)                              │
│  CADREUR  : Nom du cadreur (ex: REMI, MARIE)                    │
│  MULTI    : Présent si other_operators non vide                 │
│  NUMÉROS  : Numéros des participants (ex: #42 #7)               │
│  DESC     : 30 premiers caractères de content                   │
│                                                                 │
│  <comment> = Métadonnées complètes + Description intégrale      │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

**Exemples concrets :**

| Situation | `<name>` |
|-----------|----------|
| Note 5★, Rémi, pilotes 42+7, seul | `[★★★★★][REMI] #42 #7 - Dépassement épingle` |
| Note 3★, Marie, pilote 12, multi-angle | `[★★★][MARIE][MULTI] #12 - Chute virage 3` |
| Note 1★, Julien, pas de pilote | `[★][JULIEN] Beau paysage coucher soleil` |

### Contenu du `<comment>`

```
Cadreur: REMI | Caméra: FX3 | Heure: 15h42
Autres cadreurs: MARIE, JULIEN
Participants: #42 (Leader), #7
---
Description complète de la note terrain...
```

### Mapping B3 → XML

| Champ B3 Notes | Usage XML |
|----------------|-----------|
| `operator` | `[CADREUR]` dans `<name>` |
| `rating` (0-5) | `[★★★]` dans `<name>` |
| `competitors` | `#42 #7` dans `<name>` |
| `other_operators` | `[MULTI]` dans `<name>` |
| `content` | 30 chars dans `<name>`, intégral dans `<comment>` |
| `camera` | Ligne métadonnées dans `<comment>` |
| `time_of_day` | Ligne métadonnées dans `<comment>` |
| `notes_file_links` | Attachement au `<clipitem>` correspondant |

### Positionnement des marqueurs

| Cas | Méthode de positionnement |
|-----|---------------------------|
| Note liée à un fichier (`notes_file_links`) | `<in>` = frame calculée depuis `created_at` relatif au clip |
| Note sans lien fichier, même cadreur/caméra | Match par `created_at` → clip le plus proche temporellement |
| Note sans correspondance | Marqueur de séquence au temps approximatif |

### Décisions techniques

| Proposition recherche | Décision O-GMIT | Justification |
|----------------------|-----------------|---------------|
| Marqueurs colorés | **IMPOSSIBLE** | Premiere ignore → `[TAG]` dans name |
| Marqueurs de clip | **PRÉFÉRÉ** | Restent attachés aux clips |
| Marqueurs de séquence | **FALLBACK** | Si pas de match fichier |
| Correction dérive horloge | **SIMPLIFIÉ** | Matching approximatif suffit |
| Ratios exacts (30000/1001) | **RETENU** | Calcul précis des frames |
| Échappement XML | **RETENU** | `&amp;`, `&lt;`, CDATA |

### Avantages pour le monteur

| Besoin monteur | Action dans Premiere |
|----------------|---------------------|
| Trouver notes importantes | Rechercher `★★★★★` |
| Trouver un pilote | Rechercher `#42` |
| Trouver multi-angles | Rechercher `[MULTI]` |
| Trouver notes d'un cadreur | Rechercher `[REMI]` |

---

## 6. Liaison Proxy/Original

**Source :** `RECHERCHE_LIAISON_PROXY_ORIGINAL_XML.md` (sections 2, 3, 4, 5)

### Limitation DTD XMEML

```
⚠️  Aucune balise <proxy> n'existe dans la DTD XMEML.
    Le format XML FCP7 ne prévoit pas de lien proxy/original natif.

    SOLUTION : Liaison LOGIQUE via <reel> (Tape Name)
```

### Workflow OBLIGATOIRE : Original-First

| Approche | Problème | Verdict |
|----------|----------|---------|
| Proxy-First | Séquence 720p, audio stéréo, perte canaux 3-8 | ❌ INTERDIT |
| **Original-First** | Séquence 4K, 8 canaux, conform correct | ✅ OBLIGATOIRE |

### Mécanisme de liaison

Le XML pointe vers l'original et inclut le Tape Name :

```xml
<file id="file-1">
  <pathurl>file://localhost/Z%3a/PROJECT/RUSHES/DAY01/CLIP01.MXF</pathurl>
</file>
<reel>
  <name>CLIP01</name>  <!-- Clé de liaison proxy -->
</reel>
```

Le monteur effectue une opération unique "Attach Proxies" avec "Relink others automatically".

### Encodage des chemins

| Plateforme | Chemin système | `<pathurl>` XML |
|------------|----------------|-----------------|
| Windows (mappé) | `Z:\PROJECT\RUSHES\C001.MXF` | `file://localhost/Z%3a/PROJECT/RUSHES/C001.MXF` |
| macOS | `/Volumes/PROJECT/RUSHES/C001.MXF` | `file://localhost/Volumes/PROJECT/RUSHES/C001.MXF` |

**Règles d'encodage :** `:` → `%3a`, `\` → `/`, espaces → `%20`

### Compatibilité B2 Prep

B2 génère déjà les proxies correctement :
- Dossier `/PROXIES/` miroir de `/RUSHES/`
- Suffixe `_proxy.mp4`
- Structure hiérarchique préservée

→ Aucune modification B2 nécessaire

### Décisions techniques

| Proposition | Décision | Justification |
|-------------|----------|---------------|
| Balise `<proxy>` | **IMPOSSIBLE** | N'existe pas dans DTD |
| Original-First | **OBLIGATOIRE** | Intégrité conform |
| `<reel>` Tape Name | **RETENU** | Clé de liaison |
| UUID pour liaison | **INUTILE** | FFmpeg ne les injecte pas |
| Chemin UNC `\\NAS\` | **ÉVITER** | Préférer lecteur mappé |

---

## 7. Gestion des Framerates Mixtes

**Source :** `RECHERCHE_SYNCMAP_FRAMERATES_MIXTES.md` (sections 2, 3, 4)

### Timeline Master : 25fps obligatoire

La timeline XML doit être en 25fps (standard européen) :
- Division entière de la seconde (40ms/frame)
- Alignement audio simplifié (48kHz)
- Pas de surcharge de rendu

```xml
<sequence>
  <rate>
    <timebase>25</timebase>
    <ntsc>FALSE</ntsc>
  </rate>
</sequence>
```

### Comportement des clips HFR

| Framerate source | Comportement sur timeline 25fps |
|------------------|--------------------------------|
| 25fps (FX3/FX6) | 1:1 parfait |
| 50fps (FX3/FX6) | Frame sampling (1 sur 2) |
| 100fps (FX6) | Frame sampling (1 sur 4) |
| 48fps (Ronin 4D) | Frame sampling irrégulier |
| 59.94fps (GoPro) | Frame sampling NTSC |

→ Tous les clips jouent en **temps réel** (pas de ralenti).

### Précision NTSC

Pour les sources NTSC, utiliser les ratios exacts :
- 29.97fps → `30000/1001`
- 59.94fps → `60000/1001`
- 23.976fps → `24000/1001`

### Détection Drop-Frame

| Séparateur TC | Type | Exemple |
|---------------|------|---------|
| `:` | Non-Drop Frame | `10:00:00:00` |
| `;` | Drop-Frame | `10:00:00;00` |

### Allocation des pistes (Greedy Packing)

```python
# Pour chaque opérateur, zone de pistes dédiée
# Algorithme : première piste libre pour chaque clip
for clip in sorted_clips:
    for track in operator_tracks:
        if track.end_time <= clip.start_time:
            assign(clip, track)
            break
    else:
        create_new_track(clip)
```

### Décisions techniques

| Proposition | Décision | Justification |
|-------------|----------|---------------|
| Timeline 25fps | **RETENU** | Standard européen |
| Timeline HFR (100fps) | **EXCLU** | Surcharge inutile |
| Slow-motion XML | **EXCLU** | Time Remap corruptible |
| Ratio exact NTSC | **RETENU** | Précision frame |
| Greedy Packing | **RETENU** | Compacité optimale |

---

## 8. Gestion des Couleurs (LUTs)

**Source :** `RECHERCHE_LUTS_METADATA_PREMIERE.md` (sections 3, 5)

### Limitation critique Lumetri

```
⚠️  Injection de LUTs via XML est IMPOSSIBLE.
    Lumetri utilise Base64 + checksum propriétaire.
    Toute modification = corruption du projet.

    SOLUTION : Stratégie "Bin par profil colorimétrique"
```

### Organisation des bins par profil couleur

Le XML génère une structure de bins basée sur le profil colorimétrique :

```xml
<bin><name>01_SONY_SLOG3</name><!-- FX3/FX6 --></bin>
<bin><name>02_DJI_DLOG</name><!-- Ronin 4D --></bin>
<bin><name>03_REC709</name><!-- GoPro, drones --></bin>
```

### Mapping B2 → Bin couleur

| `color_transfer` (B2) | Profil | Bin cible |
|-----------------------|--------|-----------|
| `bt2020-10` / `smpte2084` | S-Log3 | `01_SONY_SLOG3` |
| `arib-std-b67` | D-Log | `02_DJI_DLOG` |
| `bt709` | Rec.709 | `03_REC709` |

### Workflow coloriste

1. Ouvrir bin `01_SONY_SLOG3`
2. Ctrl+A → Clic droit → Modifier → Interpréter le métrage
3. Surcharge espace colorimétrique → Rec.709
4. Répéter pour chaque bin Log

### Métadonnées suggérées

Utiliser `<lognote>` pour communiquer au coloriste :

```xml
<logginginfo>
  <lognote>LUT: Sony_SLog3_to_Rec709.cube</lognote>
</logginginfo>
```

### Décisions techniques

| Proposition | Décision | Justification |
|-------------|----------|---------------|
| LUT via `<filter>` | **IMPOSSIBLE** | Base64/checksum |
| Bin par profil | **RETENU** | Interpret Footage masse |
| `<lognote>` hints | **RETENU** | Communication coloriste |
| Hack .prproj | **EXCLU** | Trop fragile |

---

## 9. Optimisation NAS (Génération Streaming)

**Source :** `RECHERCHE_OPTIMISATION_XML_NAS_SYNOLOGY.md` (sections 2, 3, 4)

### Contraintes environnement

| Composant | Limite |
|-----------|--------|
| Container Docker ARM64 | **512 MB RAM** |
| Séquence Premiere | **24 heures** |
| Clips par XML | **~10 000** |
| Taille fichier XML | **~100 MB** |
| Chemin fichier | **256 caractères** |

### Solution : Générateur Python O(1)

```python
class XMLStreamWriter:
    def __init__(self, path, fps=25):
        # Buffer 128KB pour I/O RAID
        self.file = open(path, 'w', buffering=131072)

    def write_clip(self, data):
        # Écriture directe, pas de DOM
        self.file.write(f"<clipitem>...</clipitem>")
```

### Stratégie de segmentation

```
/OUTPUT/
├── JOUR_01/
│   ├── REMI_FX3/
│   │   ├── J01_REMI_FX3_Part01.xml (1-5000)
│   │   └── J01_REMI_FX3_Part02.xml (5001-...)
│   └── MARIE_FX6/
└── JOUR_02/
```

### Décisions techniques

| Proposition | Décision | Justification |
|-------------|----------|---------------|
| Streaming O(1) | **RETENU** | Contrainte RAM |
| Blocs 5000 clips | **RETENU** | Limite Premiere |
| Buffer 128KB | **RETENU** | Performance I/O |

---

## 10. Validation XML

**Source :** `RECHERCHE_VALIDATION_XML_PREMIERE.md` (sections 3, 4, 5)

### Pipeline de validation

```
┌─────────────────────────────────────────────────────────────────┐
│                    PIPELINE VALIDATION XML                      │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  1. SANITIZATION      → Regex 0x00-0x1F + échappement XML       │
│  2. VALIDATION DTD    → lxml contre xmeml-v5.dtd                │
│  3. LOGIQUE PREMIERE  → UUID, audio layout, chemins            │
│  4. ACCESSIBILITÉ     → os.access(path, os.R_OK)               │
│                                                                 │
│  Exit codes : 0 = OK, 1 = Erreur fatale, 2 = Warning           │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Checklist de conformité

| # | Point de contrôle | Risque |
|---|-------------------|--------|
| 1 | DTD xmeml-v5 valide | Critique |
| 2 | Aucun caractère 0x00-0x1F | Critique |
| 3 | Échappement `&amp;` `&lt;` `&gt;` | Critique |
| 4 | UTF-8 NFC (pas NFD macOS) | Critique |
| 5 | UUID v4 sur sequence/bin/clip | Élevé |
| 6 | Chemins < 256 caractères | Élevé |
| 7 | Format `file://localhost/...` | Élevé |

### Sanitization regex

```python
import re
illegal_chars = re.compile(
    u'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f]')

def sanitize(data):
    clean = illegal_chars.sub('', str(data))
    return (clean.replace('&', '&amp;')
                 .replace('<', '&lt;')
                 .replace('>', '&gt;'))
```

### Décisions techniques

| Proposition | Décision | Justification |
|-------------|----------|---------------|
| Validation DTD lxml | **RETENU** | Standard industriel |
| Regex sanitization | **RETENU** | Erreur générique sinon |
| UUID v4 obligatoires | **RETENU** | Exigence Premiere |
| NFC normalization | **RETENU** | Compatibilité macOS |

---

## 11. Phase 2 : pymiere/ExtendScript (Post-Import)

**Source :** `ARCHITECTURE_BRIQUE_4_EDITOR_ASSISTANT.md` (sections 3.1, 5.2, 12.2)

### Vision Hybride

```
┌─────────────────────────────────────────────────────────────────┐
│                   WORKFLOW HYBRIDE B4 EDIT                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  PHASE 1 : XML FCP7 (Génération serveur)                        │
│  ═════════════════════════════════════════                       │
│  → Structure bins (RUSHES/DAY_XX/CADREUR_CAM)                   │
│  → Import clips avec métadonnées                                 │
│  → Séquences SyncMap (pistes multicam alignées)                 │
│  → Marqueurs notes (format [★★★][CADREUR] #XX)                  │
│  → Organisation bins par profil colorimétrique                   │
│                                                                  │
│  ─────────────── Monteur : Import XML dans Premiere ────────────│
│                                                                  │
│  PHASE 2 : pymiere/ExtendScript (Post-import)                   │
│  ════════════════════════════════════════════════                │
│  → Attachement automatique proxies (API native)                 │
│  → Application presets LUT Lumetri (par bin)                    │
│  → Mute piste audio LTC (canal dédié)                           │
│  → Remapping audio (ex: 8→2 canaux)                             │
│  → Recoloration marqueurs (bonus si API le permet)              │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Pourquoi l'hybride est nécessaire

| Fonctionnalité | XML seul | Avec pymiere | Raison |
|----------------|----------|--------------|--------|
| Bins/Clips | ✅ | ✅ | XML suffit |
| Marqueurs | ✅ (verts) | ✅ (colorés?) | XML ignore `<color>` |
| Proxies | ❌ | ✅ | `attachProxy()` API native |
| LUTs Lumetri | ❌ | ✅ | Presets `.cube` via script |
| Mute audio LTC | ❌ | ✅ | Track muting via API |
| Audio remapping | ❌ | ✅ | Channel mapping via API |

### Architecture technique Phase 2

```
B4 génère :
├── LRT2026_J01_SyncMap.xml          # Phase 1 - XML structure
├── LRT2026_J01_AttachProxies.jsx    # Phase 2 - Script proxies
├── LRT2026_J01_ApplyLUTs.jsx        # Phase 2 - Script LUTs
└── LRT2026_J01_AudioSetup.jsx       # Phase 2 - Script audio

Monteur exécute :
1. File → Import → XML
2. File → Scripts → Exécuter les 3 scripts
   (ou script maître qui appelle les 3)
```

### Script 1 : Attachement proxies

```javascript
// LRT2026_J01_AttachProxies.jsx
// Généré par O-GMIT B4 Edit

(function() {
    var proxyMapping = {
        "/Volumes/RUSHES/J01/CLIP01.MXF": "/Volumes/PROXIES/J01/CLIP01_proxy.mp4",
        // ... mapping généré automatiquement
    };

    function attachAllProxies(item) {
        if (item.type === ProjectItemType.CLIP) {
            var originalPath = item.getMediaPath();
            if (proxyMapping[originalPath]) {
                item.attachProxy(proxyMapping[originalPath], 0);
            }
        }
        for (var i = 0; i < item.children.numItems; i++) {
            attachAllProxies(item.children[i]);
        }
    }

    attachAllProxies(app.project.rootItem);
    alert("Proxies attachés avec succès.");
})();
```

### Script 2 : Application LUTs par bin

```javascript
// LRT2026_J01_ApplyLUTs.jsx
// Applique preset Lumetri sur tous les clips d'un bin

(function() {
    var lutMapping = {
        "01_SONY_SLOG3": "SLog3_to_Rec709",   // Nom du preset Lumetri sauvé
        "02_DJI_DLOG": "DLog_to_Rec709",
        "03_REC709": null  // Pas de LUT
    };

    function findBin(name) {
        // Cherche un bin par nom dans le projet
        for (var i = 0; i < app.project.rootItem.children.numItems; i++) {
            var item = app.project.rootItem.children[i];
            if (item.type === ProjectItemType.BIN && item.name === name) {
                return item;
            }
        }
        return null;
    }

    function applyPresetToBin(binName, presetName) {
        if (!presetName) return;
        var bin = findBin(binName);
        if (!bin) return;

        // Sélectionner tous les clips du bin
        for (var i = 0; i < bin.children.numItems; i++) {
            var clip = bin.children[i];
            if (clip.type === ProjectItemType.CLIP) {
                // Note: API Lumetri nécessite UXP ou manipulation séquence
                // Cette partie dépend de la version Premiere
            }
        }
    }

    for (var binName in lutMapping) {
        applyPresetToBin(binName, lutMapping[binName]);
    }
})();
```

### Script 3 : Configuration audio

```javascript
// LRT2026_J01_AudioSetup.jsx
// Mute piste LTC et configure mapping audio

(function() {
    // Clips avec LTC sur canal audio spécifique
    var ltcClips = {
        "CLIP_A001": { ltcChannel: 2 },  // LTC sur canal 3 (index 2)
        // ...
    };

    // Note: Le mute de pistes audio se fait sur la séquence, pas le clip
    // Nécessite d'identifier la séquence et la piste correspondante

    // Pour l'audio remapping, utiliser:
    // clip.setProjectMetadata("AudioChannelMapping", "...");
})();
```

### Dépendance pymiere (optionnel)

Pour piloter les scripts depuis Python au lieu de l'interface Premiere :

```python
# pip install pymiere
import pymiere
from pymiere import objects as pymiere_objects

def attach_proxies(mapping: dict):
    """Attache les proxies via l'API pymiere."""
    project = pymiere.objects.app.project

    for item in project.rootItem.children:
        if item.type == pymiere_objects.ProjectItemType.CLIP:
            original = item.getMediaPath()
            if original in mapping:
                item.attachProxy(mapping[original], 0)
```

### Avantages pymiere vs ExtendScript direct

| Aspect | ExtendScript (.jsx) | pymiere (Python) |
|--------|---------------------|------------------|
| Execution | Dans Premiere GUI | Depuis Python externe |
| Debugging | Console Premiere | IDE Python standard |
| Intégration B4 | Fichiers générés | Appel API direct |
| Deprecated 2026 | ✅ | Utilise ExtendScript en interne |

### Plan d'implémentation

| Phase | Priorité | Fonctionnalité |
|-------|----------|----------------|
| 2.1 | **P0** | Script attachement proxies |
| 2.2 | **P1** | Script mute pistes LTC |
| 2.3 | **P2** | Script application LUT presets |
| 2.4 | **P3** | Script audio remapping |
| 2.5 | **Futur** | Migration vers UXP (post-2026) |

### Décisions techniques

| Proposition | Décision | Justification |
|-------------|----------|---------------|
| XML seul | **INSUFFISANT** | Pas de proxy/LUT/audio |
| Hybride XML+ExtendScript | **RETENU** | Meilleur des deux mondes |
| pymiere vs .jsx | **LES DEUX** | .jsx portable, pymiere pour automation |
| UXP migration | **PLANIFIÉ** | ExtendScript deprecated 2026 |

---

## 12. Prototype Interface Dashboard B4

### Page principale : Générateur de projet

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  O-GMIT │ Hub │ Backup │ Prep │ Notes │ ▶ EDIT │              admin ▼      │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │                      🎬 EDITOR ASSISTANT                                │ │
│  │                      Générateur de projets Premiere Pro                 │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
│                                                                              │
│  ┌─ SÉLECTION PROJET ──────────────────────────────────────────────────────┐│
│  │                                                                          ││
│  │  Projet actif : [ LRT_2026                              ▼ ]             ││
│  │                                                                          ││
│  │  ┌─────────────────────────────────────────────────────────────────────┐││
│  │  │  📊 STATISTIQUES                                                    │││
│  │  │                                                                     │││
│  │  │  Jours de tournage    │████████████████████│  12 jours              │││
│  │  │  Rushes totaux        │████████████████████│  2,847 clips           │││
│  │  │  Proxies générés      │██████████████████░░│  2,712 / 2,847 (95%)   │││
│  │  │  Notes terrain        │████████████████████│  156 notes             │││
│  │  │  Cadreurs             │████████████████████│  4 opérateurs          │││
│  │  │                                                                     │││
│  │  └─────────────────────────────────────────────────────────────────────┘││
│  │                                                                          ││
│  └──────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  ┌─ GÉNÉRATION PAR JOUR ───────────────────────────────────────────────────┐│
│  │                                                                          ││
│  │  ☑ JOUR 01 (2026-03-15)  │  234 clips │  42 notes │  [Générer]         ││
│  │  ☑ JOUR 02 (2026-03-16)  │  312 clips │  28 notes │  [Générer]         ││
│  │  ☑ JOUR 03 (2026-03-17)  │  198 clips │  31 notes │  [Générer]         ││
│  │  ☐ JOUR 04 (2026-03-18)  │  145 clips │  12 notes │  ✅ Déjà généré    ││
│  │  ...                                                                     ││
│  │                                                                          ││
│  │  [ ☑ Tout sélectionner ]                                                ││
│  │                                                                          ││
│  └──────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  ┌─ OPTIONS DE GÉNÉRATION ─────────────────────────────────────────────────┐│
│  │                                                                          ││
│  │  Format timeline :  ⚫ 25fps (PAL)   ○ 24fps (Cinéma)                   ││
│  │                                                                          ││
│  │  Contenu XML :                                                           ││
│  │    ☑ Structure bins (RUSHES/DAY_XX/CADREUR_CAM)                         ││
│  │    ☑ Séquence SyncMap multi-pistes                                      ││
│  │    ☑ Marqueurs depuis notes B3                                          ││
│  │    ☑ Bins par profil colorimétrique                                     ││
│  │                                                                          ││
│  │  Script post-import (.jsx) :                                             ││
│  │    ☑ Attachement automatique des proxies                                ││
│  │    ☑ Mute des pistes audio LTC                                          ││
│  │    ☐ Application des presets LUT (expérimental)                         ││
│  │                                                                          ││
│  └──────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────────────┐│
│  │                                                                          ││
│  │     ┌────────────────────────────────────────────────────────────┐      ││
│  │     │                                                            │      ││
│  │     │          🎬  GÉNÉRER LES PROJETS SÉLECTIONNÉS             │      ││
│  │     │                                                            │      ││
│  │     └────────────────────────────────────────────────────────────┘      ││
│  │                                                                          ││
│  └──────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  ┌─ PROJETS GÉNÉRÉS ───────────────────────────────────────────────────────┐│
│  │                                                                          ││
│  │  📁 LRT2026_J04_SyncMap.xml + .jsx                                      ││
│  │     Généré le 29/12/2025 14:32 │ 145 clips │ [⬇ Télécharger] [🗑]       ││
│  │                                                                          ││
│  │  📁 LRT2026_J03_SyncMap.xml + .jsx                                      ││
│  │     Généré le 28/12/2025 18:15 │ 198 clips │ [⬇ Télécharger] [🗑]       ││
│  │                                                                          ││
│  └──────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Page détail : Prévisualisation avant génération

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  O-GMIT │ Hub │ Backup │ Prep │ Notes │ ▶ EDIT │              admin ▼      │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ← Retour │ Prévisualisation JOUR 01 (2026-03-15)                           │
│                                                                              │
│  ┌─ STRUCTURE BINS ────────────────────────────────────────────────────────┐│
│  │                                                                          ││
│  │  📁 RUSHES                                                               ││
│  │  └── 📁 DAY_01                                                           ││
│  │      ├── 📁 REMI_FX3          (87 clips)                                ││
│  │      ├── 📁 REMI_GOPRO        (12 clips)                                ││
│  │      ├── 📁 MARIE_FX6         (92 clips)                                ││
│  │      └── 📁 JULIEN_RONIN4D    (43 clips)                                ││
│  │                                                                          ││
│  │  📁 COLOR_PROFILES                                                       ││
│  │  ├── 📁 01_SONY_SLOG3         (179 clips)                               ││
│  │  ├── 📁 02_DJI_DLOG           (43 clips)                                ││
│  │  └── 📁 03_REC709             (12 clips)                                ││
│  │                                                                          ││
│  └──────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  ┌─ SÉQUENCE SYNCMAP ──────────────────────────────────────────────────────┐│
│  │                                                                          ││
│  │  Timeline : 25fps │ Durée estimée : 8h 42min                            ││
│  │                                                                          ││
│  │  V1 │ REMI_FX3      ████░░░░████████░░░░░████░░░████████░░░             ││
│  │  V2 │ REMI_GOPRO    ░░░░████░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░             ││
│  │  V3 │ MARIE_FX6     ██████████████░░░░░░████████████░░░░░░░             ││
│  │  V4 │ JULIEN_R4D    ░░░░░░░░████████████░░░░░░░░░░░░████░░░             ││
│  │     │               ────────────────────────────────────────             ││
│  │     │               08:00    10:00    12:00    14:00    16:00           ││
│  │                                                                          ││
│  └──────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  ┌─ MARQUEURS (42 notes) ──────────────────────────────────────────────────┐│
│  │                                                                          ││
│  │  ★★★★★  [REMI] #42 #7 - Dépassement épingle nord           │ 09:42:15  ││
│  │  ★★★★   [MARIE][MULTI] #12 - Chute spectaculaire            │ 10:15:33  ││
│  │  ★★★    [JULIEN] #3 - Passage technique virage 7            │ 11:02:08  ││
│  │  ★★★★★  [REMI] #42 - Victoire finale podium                 │ 16:45:22  ││
│  │  ...                                                                     ││
│  │                                                                          ││
│  └──────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│        ┌────────────────────────────────────────────────────────────┐       │
│        │          🎬  CONFIRMER ET GÉNÉRER                          │       │
│        └────────────────────────────────────────────────────────────┘       │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Composants techniques

| Composant | Technologie | Justification |
|-----------|-------------|---------------|
| Dashboard | React (Vite) | Cohérent avec B1 Backup |
| API Backend | FastAPI | Cohérent avec autres briques |
| Base de données | SQLite (lecture B2/B3) | Pas de BDD propre à B4 |
| Génération XML | Python + lxml | Streaming O(1) |
| Génération JSX | Python + Jinja2 | Templates flexibles |

---

## 13. Plan d'Implémentation Détaillé

### Vue d'ensemble des phases

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    PLAN D'IMPLÉMENTATION B4 EDIT                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  PHASE 0 : Infrastructure                                                    │
│  ════════════════════════════════════════════════════════════════════════   │
│    • Structure projet (API + Dashboard)                                      │
│    • Docker configuration                                                    │
│    • Connexion bases B1/B2/B3                                               │
│                                                                              │
│  PHASE 1 : Core XML Generator                                               │
│  ════════════════════════════════════════════════════════════════════════   │
│    • Agrégation données multi-briques                                        │
│    • Générateur XML FCP7 streaming                                          │
│    • Structure bins + clips + métadonnées                                   │
│    • Validation DTD                                                          │
│                                                                              │
│  PHASE 2 : Synchronisation                                                   │
│  ════════════════════════════════════════════════════════════════════════   │
│    • Sync TC Metadata                                                        │
│    • Sync LTC Audio (extraction libltc)                                     │
│    • Sync Timestamp Fallback                                                 │
│    • Génération séquence SyncMap                                            │
│                                                                              │
│  PHASE 3 : Marqueurs & Notes                                                │
│  ════════════════════════════════════════════════════════════════════════   │
│    • Lecture notes B3                                                        │
│    • Conversion format [★★★][CADREUR] #XX                                   │
│    • Positionnement sur clips/séquence                                      │
│                                                                              │
│  PHASE 4 : Script JSX Post-Import                                           │
│  ════════════════════════════════════════════════════════════════════════   │
│    • Générateur template JSX                                                 │
│    • Script attachement proxies                                              │
│    • Script mute LTC                                                         │
│    • Script LUT presets (optionnel)                                         │
│                                                                              │
│  PHASE 5 : Dashboard                                                         │
│  ════════════════════════════════════════════════════════════════════════   │
│    • Interface React                                                         │
│    • Sélection projet/jours                                                  │
│    • Options génération                                                      │
│    • Téléchargement fichiers                                                │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Phase 0 : Infrastructure (Fondations)

| Tâche | Fichier(s) | Description |
|-------|-----------|-------------|
| 0.1 | `edit/api/` | Créer structure FastAPI |
| 0.2 | `edit/api/src/main.py` | Point d'entrée API |
| 0.3 | `edit/api/src/config.py` | Configuration (chemins BDD, ports) |
| 0.4 | `edit/api/src/db/connections.py` | Connexions SQLite B1/B2/B3 (lecture seule) |
| 0.5 | `edit/api/Dockerfile` | Container Docker |
| 0.6 | `docker-compose.yml` | Ajout service `ogmit-edit-api` |
| 0.7 | `edit/dash/` | Créer structure React (Vite) |
| 0.8 | `edit/dash/Dockerfile` | Container Dashboard |

**Dépendances :**
```
fastapi>=0.104
uvicorn>=0.24
lxml>=4.9
jinja2>=3.1
aiosqlite>=0.19
```

### Phase 1 : Core XML Generator

| Tâche | Fichier(s) | Description |
|-------|-----------|-------------|
| 1.1 | `src/services/data_aggregator.py` | Agrégation B1+B2+B3 |
| 1.2 | `src/models/clip.py` | Dataclass ClipInfo |
| 1.3 | `src/models/project.py` | Dataclass ProjectData |
| 1.4 | `src/generators/xml_stream.py` | XMLStreamWriter (O(1) mémoire) |
| 1.5 | `src/generators/bins.py` | Génération structure bins |
| 1.6 | `src/generators/clips.py` | Génération éléments clip |
| 1.7 | `src/templates/xmeml_base.xml.j2` | Template XML FCP7 |
| 1.8 | `src/validators/dtd_validator.py` | Validation contre DTD xmeml-v5 |
| 1.9 | `src/utils/path_encoder.py` | Encodage `file://` + UNC |

**Tests unitaires :**
```
tests/
├── test_data_aggregator.py
├── test_xml_generator.py
├── test_path_encoder.py
└── fixtures/
    └── sample_clips.json
```

### Phase 2 : Synchronisation

| Tâche | Fichier(s) | Description |
|-------|-----------|-------------|
| 2.1 | `src/sync/timecode_parser.py` | Parser TC (HH:MM:SS:FF) |
| 2.2 | `src/sync/tc_metadata.py` | Extraction TC depuis B2 |
| 2.3 | `src/sync/ltc_extractor.py` | Pipeline FFmpeg + libltc |
| 2.4 | `src/sync/timestamp_fallback.py` | Fallback sur `file_created_at` |
| 2.5 | `src/sync/sync_engine.py` | Orchestrateur hiérarchie sync |
| 2.6 | `src/generators/syncmap.py` | Génération séquence multi-pistes |
| 2.7 | `src/sync/track_allocator.py` | Algorithme Greedy Packing |

**Note :** Phase 2.3 (LTC) peut être reportée si aucune caméra n'utilise LTC audio.

### Phase 3 : Marqueurs & Notes

| Tâche | Fichier(s) | Description |
|-------|-----------|-------------|
| 3.1 | `src/services/notes_reader.py` | Lecture `notes.db` (B3) |
| 3.2 | `src/converters/note_to_marker.py` | Conversion format `[★★★][CADREUR]` |
| 3.3 | `src/converters/marker_positioner.py` | Matching note → clip |
| 3.4 | `src/generators/markers.py` | Génération `<marker>` XML |
| 3.5 | `src/utils/text_sanitizer.py` | Échappement XML + emoji safe |

### Phase 4 : Script JSX Post-Import

| Tâche | Fichier(s) | Description |
|-------|-----------|-------------|
| 4.1 | `src/templates/post_import.jsx.j2` | Template script maître |
| 4.2 | `src/generators/jsx_proxy.py` | Génération mapping proxies |
| 4.3 | `src/generators/jsx_audio.py` | Génération mute LTC |
| 4.4 | `src/generators/jsx_lut.py` | Génération presets LUT (optionnel) |
| 4.5 | `src/templates/attach_proxies.jsx.j2` | Template attachement |
| 4.6 | `src/templates/mute_ltc.jsx.j2` | Template mute audio |

### Phase 5 : Dashboard

| Tâche | Fichier(s) | Description |
|-------|-----------|-------------|
| 5.1 | `dash/src/pages/Generator.tsx` | Page principale |
| 5.2 | `dash/src/components/ProjectSelector.tsx` | Sélection projet |
| 5.3 | `dash/src/components/DayList.tsx` | Liste jours + stats |
| 5.4 | `dash/src/components/GenerationOptions.tsx` | Options checkboxes |
| 5.5 | `dash/src/components/Preview.tsx` | Prévisualisation |
| 5.6 | `dash/src/components/DownloadList.tsx` | Fichiers générés |
| 5.7 | `dash/src/api/editApi.ts` | Client API |
| 5.8 | `dash/src/hooks/useGeneration.ts` | Hook génération |

### Endpoints API

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| GET | `/api/projects` | Liste projets disponibles |
| GET | `/api/projects/{id}/days` | Jours de tournage + stats |
| GET | `/api/projects/{id}/days/{day}/preview` | Prévisualisation |
| POST | `/api/generate` | Lancer génération |
| GET | `/api/generate/{job_id}/status` | Statut génération |
| GET | `/api/downloads` | Liste fichiers générés |
| GET | `/api/downloads/{id}` | Télécharger fichier |

### Ordre d'implémentation recommandé

```
Phase 0 ───► Phase 1 ───► Phase 2 ───► Phase 3 ───► Phase 4 ───► Phase 5
   │            │            │            │            │            │
   │            │            │            │            │            │
   ▼            ▼            ▼            ▼            ▼            ▼
Infra       XML Base    Séquence     Marqueurs      JSX        Dashboard
                        SyncMap
```

### Livrables par phase

| Phase | Livrable testable |
|-------|-------------------|
| 0 | Container Docker démarré, API `/health` OK |
| 1 | XML généré importable dans Premiere (bins + clips) |
| 2 | Séquence SyncMap avec clips positionnés par TC |
| 3 | Marqueurs visibles sur les clips |
| 4 | Script JSX exécutable dans Premiere |
| 5 | Dashboard fonctionnel end-to-end |

### Estimation effort

| Phase | Complexité | Fichiers | Estimation |
|-------|------------|----------|------------|
| 0 | Faible | ~10 | Fondations |
| 1 | Moyenne | ~12 | Core |
| 2 | Élevée | ~8 | Complexe (LTC) |
| 3 | Faible | ~6 | Simple |
| 4 | Moyenne | ~6 | Templates |
| 5 | Moyenne | ~10 | UI |
| **Total** | | **~52 fichiers** | |

---

## Annexe : Éléments exclus

| Élément | Source | Raison exclusion |
|---------|--------|------------------|
| Blackmagic cameras | Rapport #1 | Pas dans parc LRT 2026 |
| DaVinci Resolve API | Rapport #1 sect. 2.3 | Trop lourd pour NAS (GPU requis) |
| Tentacle Sync Studio | Rapport #1 sect. 2.4 | Pas d'API, macOS only |
| ExtendScript seul (sans XML) | Rapport #1 sect. 3.1 | Pas d'API multicam native |

---

## Historique des modifications

| Date | Version | Changements |
|------|---------|-------------|
| 2025-12-29 | 3.0 | **MAJEUR** - Workflow global, prototype interface, plan implémentation 6 phases |
| 2025-12-29 | 2.1 | Section 11 ajoutée - Workflow hybride XML + pymiere/ExtendScript |
| 2025-12-29 | 2.0 | **COMPLET** - Review 8 rapports, toutes décisions finalisées |
| 2025-12-28 | 1.2 | Review Rapport #3 - Notes→Markers format [★][CADREUR][MULTI] |
| 2025-12-28 | 1.1 | Review Rapport #2 - Source données B2, organisation timelines |
| 2025-12-28 | 1.0 | Création, review Rapport #1 Sync Multicam |
