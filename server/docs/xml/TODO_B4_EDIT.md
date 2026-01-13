# B4 Edit - TODO Liste des Corrections XML

**Version actuelle:** v3.0.8
**Date:** 2026-01-12
**Statut:** En cours

---

## Corrections prioritaires (session du 12/01/2026)

### 1. [CRITIQUE] Fichiers 50fps sur timeline 25fps
- **Statut:** CORRIGE v3.0.3 (2026-01-12)
- **Probleme:** Les fichiers 50fps etaient affiches 2x trop longs sur timeline 25fps
- **Cause:** La duree en frames source etait utilisee directement sans conversion
- **Solution implementee:**
  - Ajout methode `_timecode_to_seconds()` pour convertir TC en temps absolu
  - Conversion duree: `duration_on_timeline = duration_source * (seq_timebase / clip_timebase)`
  - `<start>` et `<end>` en frames de la SEQUENCE
  - `<duration>`, `<in>`, `<out>` en frames du CLIP source
- **Fichiers modifies:** `xml_generator.py` lignes 738-762, 1113-1163
- **Verification:** Clip 50fps 5640 frames -> timeline 25fps = 2820 frames OK

### 2. [CORRIGE] Fichiers audio (.wav) importes correctement
- **Statut:** CORRIGE v3.0.6 (2026-01-12)
- **Probleme initial:** Fichiers `.wav` affiches comme video dans Premiere
- **Cause racine identifiee (comparaison 3 XML):**
  - Masterclip audio-only (`<media><audio>`) etait place sur piste VIDEO
  - = CONFLIT de type de media = CRASH silencieux Premiere
- **Solution implementee v3.0.6:**
  1. `SequenceClip` : ajout attribut `is_audio_only`
  2. `add_clip()` : utilise `_add_audio_only_tracks()` si audio-only
  3. `add_sequence()` section VIDEO : skip clips audio-only + skip piste si vide
  4. `add_sequence()` section AUDIO : pas de lien vers video pour audio-only
  5. `xml_project_generator.py` : passe `is_audio_only` dans le dict retour
- **Fichiers modifies:** `xml_generator.py`, `xml_project_generator.py`
- **Documentation:** Voir `docs/xml/DEBUG_SESSION_20260112.md`

### 3. [CORRIGE] Couleurs labels clips
- **Statut:** CORRIGE v3.0.7 (2026-01-12)
- **Probleme:** Tous les clips etaient de meme couleur malgre les labels
- **Causes identifiees:**
  1. Format incorrect: `<label>INDEX</label>` au lieu de `<label2>NomCouleur</label2>`
  2. Emplacement incorrect: labels sur `<clip>` du bin au lieu de `<clipitem>` de sequence
- **Solution implementee v3.0.7:**
  - Format: `<labels><label2>Green</label2></labels>`
  - Emplacement: sur chaque `<clipitem>` (video ET audio) dans la sequence
  - Ajout `label_color` au dataclass `SequenceClip`
- **Fichiers modifies:** `xml_generator.py`, `xml_project_generator.py`

### 4. [CORRIGE] Couleurs markers
- **Statut:** CORRIGE v3.0.7 (2026-01-12)
- **Probleme:** Tous les markers etaient de meme couleur
- **Cause identifiee:** Format incorrect `<markercolor>INDEX</markercolor>`
- **Solution implementee v3.0.7:**
  - Format: `<pproColor>ARGB_DECIMAL</pproColor>`
  - Exemple: `<pproColor>4280578025</pproColor>` = vert (0xFF4CDE69)
- **Fichiers modifies:** `xml_generator.py`

### 5. [CORRIGE] Logique couleurs semantique v3.0.8
- **Statut:** CORRIGE v3.0.8 (2026-01-12)
- **Labels clips (selon qualite timecode):**
  - **LTC audio** detecte → **Purple** (meilleure sync)
  - **Metadata TC valide** (pas freerun 00:00:) → **Lavender**
  - **Date creation** seule → **Rose** (fallback)
  - **Aucune info** → Pas de couleur (defaut Premiere)
- **Markers (selon rating notes B3):**
  - 0 etoiles → **Blanc** (0xFFFFFFFF = 4294967295)
  - 5 etoiles → **Rouge vif** (0xFFFF0000 = 4294901760)
  - Entre les deux → Degrade lineaire
- **Fonction:** `rating_to_marker_color()` dans `xml_project_generator.py`
- **Fichiers modifies:** `xml_project_generator.py:525-536`

---

## Problemes documentes (a traiter plus tard)

### 6. [DIFFERE] Audio LTC - pistes mono
- **Statut:** Documente, en attente
- **Probleme:** Fichiers avec LTC n'ont que canal gauche active (pas dual mono)
- **Documentation:** Voir `AUDIO_ROUTING_INVESTIGATION.md`
- **Temps passe:** ~3h sans resolution
- **Hypotheses non testees:** Listees dans la doc

---

## Ce qui fonctionne (v3.0.8)

- [x] Markers visibles sur clips (1 seconde)
- [x] Markers visibles sur sequence
- [x] **Couleurs markers** (pproColor ARGB, degrade blanc→rouge selon rating)
- [x] **Couleurs clips** (label2 selon source TC: LTC=Purple, Metadata=Lavender, Date=Rose)
- [x] Noms des pistes (MZ.TrackName)
- [x] Profils colorimetriques ignores (Rec709 par defaut)
- [x] Structure bins par jour
- [x] Timecode des clips
- [x] Fichiers audio-only (.wav) sur pistes audio

---

## Historique des corrections

| Date | Version | Correction |
|------|---------|------------|
| 2026-01-12 | v3.0.8 | **LOGIQUE COULEURS** - Labels: LTC→Purple, Metadata→Lavender, Date→Rose. Markers: rating→dégradé blanc→rouge |
| 2026-01-12 | v3.0.7 | **FIX COULEURS** - Labels `<label2>` sur clipitems + Markers `<pproColor>` ARGB |
| 2026-01-12 | v3.0.6 | **FIX AUDIO-ONLY** - Masterclip audio + placement pistes AUDIO (pas VIDEO) |
| 2026-01-12 | v3.0.5 | Fix audio-only basé sur XML reference Premiere (suppression layout/channellabel) |
| 2026-01-12 | v3.0.4 | REVERTED - Structure audio/image causait erreur import Premiere |
| 2026-01-12 | v3.0.3 | Fix duree clips 50fps sur timeline 25fps + force_sequence_timebase |
| 2026-01-12 | v3.0.2 | Ajout markers clips + sequence, labels par camera |
| 2026-01-12 | v3.0.1 | Tentative fix audio stereo avec `<link>` |
| 2026-01-11 | v3.0.0 | Generation XML initiale |

---

## Notes techniques

### Labels Premiere (v3.0.7 - VERIFIE)
```
FORMAT CORRECT: <labels><label2>NomCouleur</label2></labels>
EMPLACEMENT: Sur chaque <clipitem> dans la sequence (pas sur <clip> du bin)

Couleurs disponibles (noms exacts):
- Violet, Iris, Caribbean, Lavender, Cerulean
- Forest, Rose, Mango, Purple, Blue
- Teal, Magenta, Tan, Green, Brown, Yellow
```

### Markers Premiere (v3.0.7 - VERIFIE)
```
FORMAT CORRECT: <pproColor>ARGB_DECIMAL</pproColor>
(pas <markercolor>INDEX</markercolor> qui est ignore)

Valeurs pproColor extraites d'export Premiere:
- Green:  4280578025 (0xFF4CDE69)
- Red:    4294741314 (0xFFF54D42)
- Orange: 4292277273 (0xFFD28919)
- Cyan:   4281049552 (0xFF52B4D0)
- Blue:   4281740498 (0xFF5DB2D2)
- White:  4294967295 (0xFFFFFFFF)
- Purple: 4286578816 (0xFF800080) - estime
- Yellow: 4294967040 (0xFFFFFF00) - estime
```

### Conversion framerate
```python
# Fichier source 50fps, timeline 25fps
duree_source_frames = 1000  # = 20 secondes reelles
timebase_source = 50
timebase_timeline = 25

# Conversion
duree_timeline_frames = duree_source_frames * (timebase_timeline / timebase_source)
# = 1000 * (25/50) = 500 frames sur timeline 25fps (= 20 secondes)
```
