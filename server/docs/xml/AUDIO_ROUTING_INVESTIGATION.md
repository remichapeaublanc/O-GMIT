# Investigation Routage Audio XML - B4 Edit

**Date:** 2026-01-12
**Statut:** EN PAUSE - À reprendre ultérieurement
**Temps investi:** ~3h

---

## Objectif

Configurer correctement le routage audio dans les fichiers XML XMEML pour Adobe Premiere Pro :

1. **Fichiers stéréo normaux** : Import comme 1 piste stéréo (pas 2 mono)
2. **Fichiers avec LTC** : Les 2 canaux de sortie lisent le canal "clean" (sans signal LTC)

---

## Contexte Technique

### Source de données LTC (B2 Prep v4.2.2)

```sql
-- Table files dans prep_files.db
ltc_channel INTEGER  -- 0=left, 1=right, NULL=pas de LTC
```

- `ltc_channel = 0` → LTC sur canal gauche → clean_channel = 2 (droit)
- `ltc_channel = 1` → LTC sur canal droit → clean_channel = 1 (gauche)
- `ltc_channel = NULL` → Pas de LTC → stéréo normal

### Fichiers de test (2026-01-12)

| Fichier | ltc_channel | Comportement attendu |
|---------|-------------|---------------------|
| A0001.MP4 | NULL | Stéréo normal |
| A0002.MP4 | NULL | Stéréo normal |
| A0003.MP4 | 0 | Dual mono → canal 2 |
| C0137.MP4 | 0 | Dual mono → canal 2 |
| C0138.MP4 | 0 | Dual mono → canal 2 |

---

## Ce qui a été testé

### v0.5.4 - sourcetrack/trackindex basique

```xml
<sourcetrack>
  <mediatype>audio</mediatype>
  <trackindex>2</trackindex>  <!-- Canal source -->
</sourcetrack>
```

**Résultat:** Ne fonctionne pas pour le routage LTC

### v0.5.5 - Format audio complexe (2 sections audio)

Tentative avec 2 sections `<audio>` séparées avec `channelcount=1` chacune.

**Résultat:** Rejeté, format incorrect

### v0.5.6 - Format audio simple

```xml
<audio>
  <samplecharacteristics>
    <depth>16</depth>
    <samplerate>48000</samplerate>
  </samplecharacteristics>
  <channelcount>2</channelcount>
</audio>
```

**Résultat:** Premiere interprète comme 2 pistes mono au lieu de 1 stéréo

### v3.0.0 - XMEML version 5 + labels/markers corrigés

- `<xmeml version="5">` au lieu de version 4
- Labels avec index 0-15 (`<label>1</label>`)
- Markers avec `<markercolor>1</markercolor>` (index 0-7)

**Résultat:** Labels et markers à valider, audio toujours problématique

### v3.0.1 - Ajout de `<link>` pour stéréo

Selon Guide XMEML section 3.2 : sans `<link>`, Premiere interprète comme Dual Mono.

```xml
<!-- Pour stéréo lié -->
<clipitem id="clip_A1_1">
  ...
  <link>
    <linkclipref>clip_A1_1</linkclipref>
    <mediatype>audio</mediatype>
    <trackindex>1</trackindex>
    <clipindex>1</clipindex>
  </link>
  <link>
    <linkclipref>clip_A2_1</linkclipref>
    <mediatype>audio</mediatype>
    <trackindex>2</trackindex>
    <clipindex>1</clipindex>
  </link>
</clipitem>
```

**Résultat:** Toujours importé comme 2 pistes mono

---

## Problèmes constatés dans Premiere Pro

1. **Import bin** : Fichiers stéréo importés comme 2 pistes mono (malgré metadata "stéréo")
2. **Séquence LTC** : Seul le canal gauche activé, pas les deux vers le canal clean

---

## Hypothèses non testées

### 1. Définition audio plus complète dans `<file>`

Peut-être ajouter `<layout>stereo</layout>` ou définir explicitement les canaux :

```xml
<audio>
  <samplecharacteristics>...</samplecharacteristics>
  <channelcount>2</channelcount>
  <layout>stereo</layout>  <!-- À tester -->
</audio>
```

### 2. Attributs `audioChannels` et `audioSources`

Guide XMEML section 3.3 mentionne :
- `audioChannels="2"` : nombre de canaux
- `audioSources="1"` : nombre de flux (1 pour interleaved stereo)

### 3. Script ExtendScript post-import

Le guide recommande parfois de compléter le XML par un script post-import pour le routage audio complexe.

### 4. Obtenir un XML de référence

Créer manuellement dans Premiere un projet avec le routage correct, exporter en XML, et comparer.

---

## Fichiers de référence

| Fichier | Description |
|---------|-------------|
| `docs/xml/XMEML_Reference_Premiere_Pro.md` | Guide XMEML complet |
| `Test_v3.0.1_stereo_20260112_184737.xml` | Dernier XML généré |

---

## Code actuel (xml_generator.py)

### Définition audio fichier (ligne ~461-468)

```python
file_audio = etree.SubElement(file_media, "audio")
audio_sample = etree.SubElement(file_audio, "samplecharacteristics")
etree.SubElement(audio_sample, "depth").text = str(audio_depth)
etree.SubElement(audio_sample, "samplerate").text = str(audio_samplerate)
etree.SubElement(file_audio, "channelcount").text = "2"
```

### Pistes audio bin (méthode `_add_audio_tracks`, ligne ~470-539)

- Stéréo normal : 2 clipitems avec `<link>` entre eux
- LTC détecté : 2 clipitems vers même canal, sans `<link>`

### Pistes audio séquence (méthode `add_sequence`, ligne ~956-1033)

- `source_channel = clip.clean_channel if clip.clean_channel is not None else audio_ch`
- `outputchannelindex = audio_ch` (1=gauche, 2=droite)

---

## Prochaines étapes (quand on reprendra)

1. [ ] Obtenir un XML de référence créé manuellement dans Premiere
2. [ ] Tester l'ajout de `<layout>stereo</layout>`
3. [ ] Explorer l'approche script JSX post-import
4. [ ] Contacter support Adobe ou forums spécialisés

---

## Notes

- Le format XMEML est conçu pour Final Cut Pro 7, pas nativement pour Premiere
- Premiere fait de la "traduction" à l'import, avec des limitations
- Le routage audio multicanal semble être une zone problématique connue
