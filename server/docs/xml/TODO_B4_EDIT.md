# B4 Edit - TODO Liste des Corrections XML

**Version actuelle:** v3.0.6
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

### 3. [MOYEN] Couleurs labels clips ne fonctionnent pas
- **Statut:** A faire
- **Probleme:** Tous les clips sont de meme couleur malgre les labels
- **Test actuel:** Label index 7 (mango) pour Ronin4D, 5 (forest) pour FX6, etc.
- **Cause probable:** Mapping d'index incorrect pour Premiere Pro
- **Investigation:** Verifier doc XMEML et valeurs reelles Premiere
- **Fichiers:** `xml_generator.py` - constante `PREMIERE_LABEL_COLORS`

### 4. [MOYEN] Couleurs markers ne fonctionnent pas
- **Statut:** A faire
- **Probleme:** Tous les markers sont de meme couleur
- **Test actuel:** markercolor 0-7 selon camera
- **Cause probable:** Meme probleme que labels - mapping incorrect
- **Fichiers:** `xml_generator.py` - constante `PREMIERE_MARKER_COLORS`

---

## Problemes documentes (a traiter plus tard)

### 5. [DIFFERE] Audio LTC - pistes mono
- **Statut:** Documente, en attente
- **Probleme:** Fichiers avec LTC n'ont que canal gauche active (pas dual mono)
- **Documentation:** Voir `AUDIO_ROUTING_INVESTIGATION.md`
- **Temps passe:** ~3h sans resolution
- **Hypotheses non testees:** Listees dans la doc

---

## Ce qui fonctionne (v3.0.2)

- [x] Markers visibles sur clips (1 seconde)
- [x] Markers visibles sur sequence
- [x] Noms des pistes (MZ.TrackName)
- [x] Profils colorimetriques ignores (Rec709 par defaut)
- [x] Structure bins par jour
- [x] Timecode des clips (semble OK)

---

## Historique des corrections

| Date | Version | Correction |
|------|---------|------------|
| 2026-01-12 | v3.0.6 | **FIX AUDIO-ONLY** - Masterclip audio + placement pistes AUDIO (pas VIDEO) |
| 2026-01-12 | v3.0.5 | Fix audio-only basé sur XML reference Premiere (suppression layout/channellabel) |
| 2026-01-12 | v3.0.4 | REVERTED - Structure audio/image causait erreur import Premiere |
| 2026-01-12 | v3.0.3 | Fix duree clips 50fps sur timeline 25fps + force_sequence_timebase |
| 2026-01-12 | v3.0.2 | Ajout markers clips + sequence, labels par camera |
| 2026-01-12 | v3.0.1 | Tentative fix audio stereo avec `<link>` |
| 2026-01-11 | v3.0.0 | Generation XML initiale |

---

## Notes techniques

### Mapping Labels Premiere (a verifier)
```
Index 0-15 dans <labels><label>INDEX</label></labels>
Mapping actuel (peut-etre incorrect):
- 0: Violet
- 1: Iris
- 2: Caribbean
- 3: Lavender
- 4: Cerulean
- 5: Forest
- 6: Rose
- 7: Mango
- 8-15: autres couleurs
```

### Mapping Markers Premiere (a verifier)
```
Index 0-7 dans <markercolor>INDEX</markercolor>
Mapping actuel:
- 0: Green
- 1: Red
- 2: Purple
- 3: Orange
- 4: Yellow
- 5: White
- 6: Blue
- 7: Cyan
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
