# B4 Edit - XML Premiere Pro Implementation Status

**Date de pause:** 2026-01-03
**Statut:** EN COURS - Erreur d'import silencieuse non résolue
**Priorité:** Reprendre après migration serveur

---

## Contexte

Implémentation de la génération XML FCP7 pour import dans Adobe Premiere Pro.
L'objectif est de générer des projets avec:
- Clips organisés par jour/caméra
- Timecode source réel (depuis B2 ffprobe)
- Markers visibles depuis les notes B3
- Noms de pistes "OPERATOR - CAMERA"
- Structure audio stéréo correcte

---

## État Actuel

### Ce qui fonctionne
- Génération XML basique (structure bins/clips)
- Lecture des données B1/B2/B3 via MultiDBManager
- Conversion des chemins Docker vers macOS SMB
- Le fichier `Export_2025-12-18_20260103_155137.xml` (15:51) S'IMPORTE CORRECTEMENT

### Ce qui ne fonctionne PAS
- **Erreur d'import silencieuse dans Premiere Pro** après les modifications
- Message: "Échec de l'importation des fichiers" sans détail
- Screenshot: `/Users/example/Desktop/Erreur_importation.png`

---

## Modifications Effectuées (Session 2026-01-03)

### 1. db/__init__.py
- Ajout de champs à la requête SQL `get_b2_files_for_day()`:
  - `timecode_start`, `datetime_recorded`, `audio_channels`, `audio_sample_rate`, `file_created_at`
- Ajout de `is_audio_only` basé sur classification B2

### 2. db/readers.py
- Extension de `ClipInfo` dataclass:
  - `audio_channels`, `audio_sample_rate`, `is_audio_only`
  - `datetime_recorded`, `file_created_at`
  - `operator`, `notes_times`

### 3. xml_generator.py
- **CORRECTION STRUCTURE WAV**: Les fichiers audio-only utilisent maintenant la même structure `<video><track>` que les vidéos
- Labels désactivés temporairement
- Timecode forcé à "00:00:00:00" pour debug

### 4. xml_project_generator.py
- Track names: "OPERATOR - CAMERA"
- Markers désactivés temporairement (`if False and ...`)
- Timecode forcé à "00:00:00:00" pour debug

---

## Hypothèses Testées et Résultats

| Test | Hypothèse | Résultat |
|------|-----------|----------|
| Test_NoMarkers | Markers causent l'erreur | ÉCHEC - Erreur persiste |
| Test_OldAudio_NoMarkers | Structure audio (channelcount) cause l'erreur | ÉCHEC - Erreur persiste |
| Test_TC_Zero | Timecode réel cause l'erreur | ÉCHEC - Erreur persiste |
| Test_FixStructure | Structure WAV différente cause l'erreur | **À TESTER** |

---

## Analyse Comparative

### Fichier qui fonctionne (15:51)
```
/Volumes/O-GMIT_Data/XML_Exports/Export_2025-12-18_20260103_155137.xml
```

### Différences identifiées avec les fichiers cassés

1. **Structure WAV** (CORRIGÉ):
   - Ancien: `<video><track>` même pour WAV
   - Nouveau cassé: `<audio>` directement
   - **Fix appliqué**: Retour à `<video><track>` pour tous

2. **Section `<labels>`** (CORRIGÉ):
   - Ancien: Pas de section labels
   - Nouveau cassé: `<labels><label2>Iris</label2></labels>`
   - **Fix appliqué**: Labels désactivés

3. **Timecode** (À VÉRIFIER):
   - Ancien: "00:00:00:00" / frame=0
   - Nouveau: Timecode réel (ex: "14:32:17:09" / frame=1308434)
   - **Actuellement forcé à 00:00:00:00**

---

## Fichiers de Référence

| Fichier | Description |
|---------|-------------|
| `docs/xml_samples/PREMIERE_Sequence_Reference.xml` | Export Premiere Pro de référence |
| `docs/xml_samples/TENTACLE_SyncMap.xml` | Export Tentacle Sync pour comparaison |
| `docs/xml_samples/B4_EDIT_Export_2025-12-18.xml` | Notre génération avant modifications |

---

## Prochaines Étapes (À Reprendre)

### Priorité 1: Résoudre l'erreur d'import
1. [ ] Tester `Test_FixStructure_20260103_200230.xml` dans Premiere Pro
2. [ ] Si OK: Réactiver progressivement les fonctionnalités
3. [ ] Si KO: Comparer byte par byte avec le fichier qui fonctionne

### Priorité 2: Réactiver les fonctionnalités
1. [ ] Réactiver les labels (couleurs clips)
2. [ ] Réactiver le timecode réel
3. [ ] Réactiver les markers
4. [ ] Tester chaque fonctionnalité individuellement

### Priorité 3: Fonctionnalités avancées
1. [ ] Sync multicam par timecode (SyncMap)
2. [ ] Import LUTs par caméra
3. [ ] Export DaVinci Resolve

---

## Code Temporairement Désactivé

### xml_project_generator.py:499-500
```python
# TEMP DEBUG: Forcer timecode à 00:00:00:00 pour tester si c'est la cause de l'erreur d'import
timecode="00:00:00:00",  # clip.timecode or "00:00:00:00",
```

### xml_project_generator.py:450
```python
if False and options.include_notes and clip.notes:  # Désactivé temporairement
```

### xml_generator.py:362-366
```python
# TEMP DISABLED: Pas présent dans le fichier qui fonctionnait, peut causer des erreurs d'import
# if label_color:
#     labels = etree.SubElement(clip, "labels")
#     etree.SubElement(labels, "label2").text = label_color
```

---

## Commandes Utiles

```bash
# Générer un nouveau XML de test
curl -s -X POST "http://192.168.1.200:9004/api/xml/generate-from-days" \
  -H "Content-Type: application/json" \
  -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" \
  -d '{"days": ["2025-12-18"], "project_name": "Test_Name", "use_proxies": false, "include_notes": false}'

# Comparer structure XML
diff <(cat fichier1.xml | sed 's/>[^<]*</></g') <(cat fichier2.xml | sed 's/>[^<]*</></g')

# Vérifier structure WAV
grep -n -B 5 -A 80 '.wav</name>' fichier.xml

# Logs B4
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-edit-api --tail 100"
```

---

## Fichiers Modifiés

| Fichier | Lignes modifiées |
|---------|------------------|
| `edit/api/src/db/__init__.py` | ~580-617 |
| `edit/api/src/db/readers.py` | ~91-120, ~303-374 |
| `edit/api/src/xml_generator.py` | ~340-366, ~429-449 |
| `edit/api/src/xml_project_generator.py` | ~217-236, ~447-510 |

---

## Dernier Test à Faire

Le fichier `Test_FixStructure_20260103_200230.xml` contient les corrections de structure WAV.
**Ce fichier n'a pas encore été testé dans Premiere Pro.**

Si ce test fonctionne, l'erreur était bien la structure WAV et on peut reprendre l'implémentation.

---

## Contact

Pour reprendre ce travail, lire ce document + le CLAUDE.md de B4.
Le fichier qui fonctionne (`Export_2025-12-18_20260103_155137.xml`) est la référence absolue pour la structure XML attendue.
