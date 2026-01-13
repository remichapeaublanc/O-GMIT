# Debug Session B4 Edit - 12 Janvier 2026

## Objectif
Isoler la cause de l'erreur d'import silencieuse dans Premiere Pro.

---

## Etat de reference : v3.0.3 (FONCTIONNEL)

**Ce qui marchait en v3.0.3 :**
- Import XML sans erreur
- Timelines 25fps (meme avec clips 50fps)
- Durees correctes sur timeline
- Markers visibles
- Structure bins par jour

**Ce qui ne marchait PAS (mais n'empechait pas l'import) :**
- Fichiers audio (.wav) importes comme video (mais import OK)
- Couleurs labels non appliquees
- Couleurs markers non appliquees

---

## Changements tentes apres v3.0.3

### v3.0.4 - Structure conditionnelle audio/image (ECHEC)

**Fichiers modifies :**
1. `xml_generator.py` - add_clip()
2. `xml_project_generator.py` - ajout is_image_only
3. `db/readers.py` - ajout is_image_only dans ClipInfo
4. `db/__init__.py` - detection is_image_only depuis classification

**Modifications exactes :**
```python
# Dans add_clip() - AVANT (v3.0.3)
media = etree.SubElement(clip, "media")
self._add_video_track(...)
self._add_audio_tracks(...)

# Dans add_clip() - APRES (v3.0.4)
media = etree.SubElement(clip, "media")
if is_audio_only:
    self._add_audio_only_tracks(...)
elif is_image_only:
    self._add_image_only_track(...)
else:
    self._add_video_track(...)
    self._add_audio_tracks(...)
```

**Resultat :** Erreur silencieuse d'import Premiere
**Action :** REVERT complet

---

### v3.0.5 - Structure audio-only simplifiee (ECHEC)

**Basee sur XML de reference Premiere** (fichier SEQ_2026-01-08.xml)

**Modifications dans _add_audio_only_tracks() :**
- Suppression de `<layout>mono</layout>`
- Suppression de `<channellabel>discrete</channellabel>`
- Ordre corrige: `<depth>` avant `<samplerate>`

**Modifications dans add_clip() :**
```python
if is_audio_only:
    self._add_audio_only_tracks(...)  # Seulement <audio>, pas de <video>
else:
    self._add_video_track(...)
    self._add_audio_tracks(...)
```

**Bug supplementaire corrige :**
- `readers.py` passait encore `is_image_only` a ClipInfo (supprime du dataclass)

**Resultat :** Toujours erreur silencieuse d'import Premiere

---

## Hypotheses

1. **Code v3.0.5 casse quelque chose** meme pour les fichiers video normaux
2. **Premiere a un cache corrompu** qui persiste entre les tests
3. **Autre element du XML** a change sans qu'on s'en rende compte

---

## Plan de debug

1. [x] Documenter tous les changements (ce fichier)
2. [x] Revenir exactement a v3.0.3 (fait - 12/01 21h)
3. [x] Tester import avec v3.0.3 → **SUCCES** (import OK)
4. [ ] ~~Si echec v3.0.3 → probleme Premiere~~ N/A
5. [x] **CONFIRME: Le probleme vient des modifications v3.0.4/v3.0.5**

---

## Phase 2: Identification precise du code problematique

**Strategie:** Ajouter les modifications une par une, tester apres chaque changement.

### Test 1: Ajouter SEULEMENT le branchement conditionnel (sans changer _add_audio_only_tracks)
- [ ] Modifier add_clip() pour appeler _add_audio_only_tracks si is_audio_only
- [ ] Generer XML et tester import
- Si echec → le probleme est dans _add_audio_only_tracks (structure XML)
- Si OK → continuer

### Test 2: (si Test 1 OK) Verifier les modifications de _add_audio_only_tracks
- [ ] Appliquer les changements v3.0.5 a _add_audio_only_tracks
- [ ] Tester

### Resultats des tests
| Test | Modification | Resultat |
|------|--------------|----------|
| v3.0.3 baseline | Aucune | OK |
| Test 1 | Branchement if is_audio_only → _add_audio_only_tracks() | **ECHEC** |
| Test 2 | N/A | N/A |

---

## CONCLUSION CRITIQUE

**Le probleme est dans `_add_audio_only_tracks()`**

La structure XML generee par cette methode cause une erreur silencieuse d'import Premiere.

---

## CAUSE RACINE IDENTIFIEE (Comparaison 3 fichiers XML)

**Fichiers compares:**
1. `SEQ_2026-01-08.xml` → **Export Premiere** (reference)
2. `Export_2026-01-08_20260112_204201.xml` → **B4 v3.0.3** (import OK, .wav affiches comme video)
3. `Export_2026-01-08_20260112_204734.xml` → **B4 audio-only** (CRASH silencieux)

---

### Analyse fichier Premiere (reference) - FONCTIONNE

**Masterclip .wav dans bin:**
```xml
<media>
  <audio>
    <samplecharacteristics>...</samplecharacteristics>
    <channelcount>1</channelcount>
    <audiochannel><sourcechannel>1</sourcechannel></audiochannel>
  </audio>
</media>
```
→ Structure audio-only, PAS de `<video>`

**Dans la sequence:** Le clip .wav est sur une piste **AUDIO** (outputchannelindex=1)
→ Pas sur piste video !

---

### Analyse B4 v3.0.3 (204201) - Import OK mais .wav comme video

**Masterclip .wav dans bin:**
```xml
<media>
  <video>
    <track><clipitem>...<width>1920</width><height>1080</height>...</clipitem></track>
  </video>
  <audio>
    <track>...</track>
    <track>...</track>
  </audio>
</media>
```
→ Structure video+audio avec fausses dimensions 1920x1080 pour .wav

**Dans la sequence:** Le clip .wav est sur piste **VIDEO** (track 4)
→ Pas de conflit car le masterclip a bien une section `<video>`

---

### Analyse B4 audio-only (204734) - CRASH

**Masterclip .wav dans bin:**
```xml
<media>
  <audio>
    <samplecharacteristics>...</samplecharacteristics>
    <channelcount>1</channelcount>
  </audio>
</media>
```
→ Structure audio-only (comme Premiere)

**Dans la sequence:** Le clip .wav est sur piste **VIDEO** (track 4) !
```xml
<clipitem id="Remi_T_viole_0004A_V4_1">
  <sourcetrack>
    <mediatype>video</mediatype>
  </sourcetrack>
</clipitem>
```
→ **CONFLIT: masterclip audio-only mais place sur piste video**

---

### REGLE XMEML CRITIQUE DECOUVERTE

```
┌─────────────────────────────────────────────────────────────────────────┐
│         REGLE CRITIQUE - COHERENCE MASTERCLIP / SEQUENCE                │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Le type de media du masterclip DOIT correspondre au placement          │
│  dans la sequence :                                                     │
│                                                                         │
│  • Masterclip audio-only → Placer sur pistes AUDIO dans sequence        │
│  • Masterclip video+audio → Peut etre place sur pistes VIDEO            │
│                                                                         │
│  CRASH SI :                                                             │
│  - Masterclip = <media><audio> seulement                                │
│  - Sequence = <sourcetrack><mediatype>video</mediatype>                 │
│  → Premiere ne peut pas placer un clip audio sur piste video            │
│                                                                         │
│  NOTRE SOLUTION (v3.0.3) :                                              │
│  Forcer structure video+audio pour TOUS les fichiers (meme .wav)        │
│  → Import OK, mais .wav affiches comme "video"                          │
│  → Limitation acceptee                                                  │
│                                                                         │
│  SOLUTION IDEALE (a implementer plus tard) :                            │
│  - Detecter is_audio_only                                               │
│  - Pour audio-only: masterclip audio + pistes AUDIO dans sequence       │
│  - Necessite modifier add_sequence() pour traiter differemment          │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Pourquoi v3.0.3 fonctionne (workaround)

En forcant structure video+audio pour tous les fichiers, on evite le conflit :
- Le masterclip a une section `<video>` (meme si fake pour .wav)
- La sequence peut placer le clip sur piste video
- Pas de conflit de type de media
- Effet secondaire : .wav apparaissent comme "video" dans Premiere

---

### Decision finale et SOLUTION IMPLEMENTEE (12/01/2026):

**v3.0.6 - SOLUTION COMPLETE IMPLEMENTEE**

La cle etait de modifier DEUX endroits de maniere coherente :

1. **Masterclip (bin)** : structure `<media><audio>` seulement pour audio-only
2. **Sequence** : placer sur pistes **AUDIO** uniquement (pas VIDEO)

#### Modifications effectuees :

| Fichier | Ligne | Modification |
|---------|-------|--------------|
| `xml_generator.py` | 64 | `SequenceClip` : ajout `is_audio_only: bool = False` |
| `xml_generator.py` | 368-376 | `add_clip()` : branchement vers `_add_audio_only_tracks()` |
| `xml_generator.py` | 971-974 | `add_sequence()` VIDEO : skip piste si tous clips audio-only |
| `xml_generator.py` | 981-985 | `add_sequence()` VIDEO : skip clips audio-only |
| `xml_generator.py` | 1116-1121 | `add_sequence()` AUDIO : pas de link video si audio-only |
| `xml_generator.py` | 1226 | `create_sequence_from_clips_by_camera()` : passe `is_audio_only` |
| `xml_project_generator.py` | 621 | Dict retour inclut `is_audio_only` |

#### Resultat :
- Fichiers `.wav` importes correctement comme **fichiers audio**
- Pas de piste video vide pour les groupes 100% audio
- Import Premiere OK sans erreur silencieuse

---

## ERREUR CRITIQUE A NE JAMAIS REFAIRE

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    ⚠️  ERREUR FATALE XMEML  ⚠️                           │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  NE JAMAIS creer un masterclip audio-only et le placer sur piste VIDEO  │
│                                                                         │
│  CRASH SI :                                                             │
│  - Masterclip dans bin = <media><audio>...</audio></media>              │
│  - Sequence = <clipitem> sur piste <video> avec                         │
│               <sourcetrack><mediatype>video</mediatype>                 │
│                                                                         │
│  Premiere ne peut pas resoudre ce conflit et echoue silencieusement.    │
│                                                                         │
│  REGLE : Le type de media du masterclip DOIT correspondre au placement  │
│          dans la sequence. Toujours verifier la coherence !             │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Code a restaurer (v3.0.3)

### xml_generator.py - add_clip()
```python
# Media structure - v3.0.3: Meme structure pour tous
media = etree.SubElement(clip, "media")
self._add_video_track(
    media, clip_id, file_id, name, path,
    duration_frames, timebase, ntsc, timecode,
    width, height, audio_channels, audio_samplerate, audio_depth,
    clean_channel=clean_channel
)
self._add_audio_tracks(
    media, clip_id, file_id, name,
    duration_frames, timebase, ntsc,
    audio_channels,
    clean_channel=clean_channel
)
```

### Pas de is_image_only nulle part
- ClipInfo ne doit PAS avoir is_image_only
- readers.py ne doit PAS passer is_image_only
- db/__init__.py ne doit PAS detecter is_image_only

---

## Fichiers a verifier apres revert

```bash
# Verifier absence de is_image_only
grep -r "is_image_only" /Volumes/appdata/o-gmit/edit/api/src/
```

Attendu: aucun resultat (sauf _add_image_only_track qui reste mais n'est pas appele)
