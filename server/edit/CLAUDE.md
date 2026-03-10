# B4 EDIT - Contexte Claude Code

**Version brique:** v4.0.0
**Version globale:** v14.0.0
**Statut:** PRODUCTION
**Date:** 2026-01-14

---

## IDENTITÉ

**Brique 4 - Edit** : Assistant monteur - Génération automatique de projets Premiere Pro/DaVinci.

### Containers Docker

| Container | Port | Description |
|-----------|------|-------------|
| `ogmit-edit-api` | 9004 | Backend FastAPI + XML Generator |
| `ogmit-edit-dash` | 8504 | Dashboard (placeholder) |

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 B4 EDIT - OÙ ÉDITER LES FICHIERS                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ✅ ÉDITER ICI : /Volumes/appdata/o-gmit/edit/                           │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/edit/            │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur NAS : /Volumes/appdata/o-gmit/edit/                       │
│  2. Tester : docker restart ogmit-edit-api                              │
│  3. Sync vers Mac : rsync NAS → Mac local                               │
│  4. Git push depuis Mac local                                           │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## PÉRIMÈTRE STRICT

### Ce que cette brique PEUT modifier

```
/Volumes/appdata/o-gmit/edit/
├── api/src/                    # ✅ Backend FastAPI + XML
├── dash/                       # ✅ Dashboard
└── Dockerfile                  # ✅ Build container
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/appdata/o-gmit/backup/         # Brique 1
❌ /Volumes/appdata/o-gmit/prep/           # Brique 2
❌ /Volumes/appdata/o-gmit/notes/          # Brique 3
❌ /Volumes/appdata/o-gmit/hub/            # Brique 0
❌ /Volumes/appdata/o-gmit/shared/         # Config partagée
```

---

## ARCHITECTURE INTERNE

### Structure API (`edit/api/src/`)

```
src/
├── main.py                     # Point d'entrée FastAPI - routes API
├── config.py                   # Configuration centralisée (chemins, BDD)
├── xml_generator.py            # Génération XML FCP7 bas niveau
├── xml_project_generator.py    # Génération projets XML (orchestration)
├── db/                         # Couche d'accès aux données
│   ├── __init__.py             # MultiDBManager (B1, B2, B3)
│   └── readers.py              # Lecteurs de données + ClipInfo
├── templates/jsx/              # Templates ExtendScript (futur)
├── data/                       # Données runtime
└── mnt_data/                   # Point de montage NAS
```

### Structure Dashboard (`edit/dash/`)

```
dash/
├── index.html                  # Interface simple (1724 lignes)
├── Dockerfile                  # Container Nginx
└── nginx.conf                  # Config serveur
```

---

## FONCTIONNALITÉS PRÉVUES

### 1. Génération XML FCP7 (xml_generator.py)

Génère un fichier XML Final Cut Pro 7 importable dans Premiere Pro.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4">
  <sequence>
    <name>PROJECT_2026_Timeline</name>
    <media>
      <video>
        <track>
          <clipitem>...</clipitem>
        </track>
      </video>
    </media>
  </sequence>
</xmeml>
```

### 2. Multicam auto-synchronisé

- Synchronisation par timecode
- Regroupement des angles par scène
- Génération séquences multicam

### 3. LUTs par profil caméra

| Caméra | Profil | LUT |
|--------|--------|-----|
| Sony FX3/FX6 | S-Log3 | S-Log3 → Rec.709 |
| DJI Ronin 4D | D-Log | D-Log → Rec.709 |
| Blackmagic | BRAW | Film → Rec.709 |

### 4. Métadonnées dans markers

Intégrer les notes de B3 comme markers dans la timeline.

---

## COMMUNICATION AVEC AUTRES BRIQUES

### Ce que B4 consomme

| Ressource | Source | Description |
|-----------|--------|-------------|
| `files_index.db` | B1 Backup | Index fichiers transférés |
| `notes.db` | B3 Notes | Notes des cadreurs |
| Proxies | B2 Prep | Fichiers proxy pour preview |
| Rushes originaux | B1 Backup | Pour lien dans XML |

### Lecture seule

B4 ne modifie **aucune** donnée des autres briques. Il les lit seulement pour générer les projets.

### Sources de timecode pour synchronisation (v4.2.1 B2)

B2 Prep extrait et stocke **trois niveaux d'information temporelle** pour chaque fichier vidéo,
permettant une synchronisation optimale des rushes dans le XML généré.

```
┌─────────────────────────────────────────────────────────────────────────┐
│              TIMECODES DISPONIBLES DEPUIS B2 prep_files.db              │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  PRIORITÉ 1 : timecode_ltc (Timecode LTC Audio)                         │
│  ─────────────────────────────────────────────                          │
│  • Signal LTC (Linear Time Code) extrait des pistes audio               │
│  • Standard broadcast professionnel - le plus fiable                    │
│  • Format: "HH:MM:SS:FF" (ex: "14:32:17:09")                             │
│  • Présent si caméra équipée d'un générateur Tentacle/Timecode Systems  │
│                                                                         │
│  PRIORITÉ 2 : timecode_metadata (Timecode Métadonnées)                  │
│  ─────────────────────────────────────────────────────                  │
│  • Extrait des métadonnées FFprobe (rtmd Sony, format_tags)             │
│  • Format: "HH:MM:SS:FF" (ex: "00:03:14:20")                             │
│  • Peut être le timecode interne caméra (souvent reset à 00:00:00:00)   │
│                                                                         │
│  PRIORITÉ 3 : datetime_recorded / file_created_at (Fallback)            │
│  ────────────────────────────────────────────────────────────           │
│  • Date/heure d'enregistrement ou création fichier                      │
│  • Format ISO: "2026-01-12T14:32:17Z"                                    │
│  • Utilisé uniquement si aucun timecode disponible                      │
│  • Moins précis (pas de synchronisation frame-accurate)                 │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

**Champs utilisables depuis `prep_files.db`** :

| Champ | Usage XML | Description |
|-------|-----------|-------------|
| `timecode_start` | **Timecode principal** | Meilleur timecode disponible (LTC > metadata) |
| `timecode_end` | Calcul durée | timecode_start + duration |
| `timecode_source` | Debug/affichage | `ltc_audio`, `metadata`, ou `bwf` |
| `timecode_metadata` | Fallback/comparaison | Timecode métadonnées seul |
| `timecode_ltc` | Prioritaire | Timecode LTC seul |
| `datetime_recorded` | Dernier recours | Date d'enregistrement ISO |

**Recommandation pour XML** : Utiliser `timecode_start` qui contient déjà le meilleur
timecode selon la hiérarchie de priorité configurée dans B2.

---

## CONFIGURATION DES CHEMINS

### Source de vérité des chemins

```
B2 prep_files.db (absolute_path) ─► Chemin Docker /app/mnt_data/...
                                           │
                                           ▼ convert_docker_to_macos_path()
                                   Chemin macOS /Volumes/O-GMIT_Data/...
                                           │
                                           ▼ xml_generator
                                   file://localhost/Volumes/O-GMIT_Data/...
```

**IMPORTANT** : B2 est la source primaire pour les chemins de fichiers car :
- `prep_files.db.absolute_path` contient le chemin COMPLET
- B1 `files_index.db.file_path` ne contient que le chemin RELATIF

### Configuration settings.yaml

```yaml
paths:
  # Chemin de montage dans Docker (lecture B2)
  data_mount: "/app/mnt_data"

  # Chemin SMB sur macOS (sortie XML)
  # L'utilisateur final peut modifier selon son montage SMB
  macos_smb_mount: "/Volumes/O-GMIT_Data"
```

### Variables d'environnement

| Variable | Description | Default |
|----------|-------------|---------|
| `DATA_MOUNT` | Point de montage Docker | `/app/mnt_data` |
| `MACOS_SMB_MOUNT` | Point de montage SMB macOS | `/Volumes/O-GMIT_Data` |

---

## CONTRAINTES TECHNIQUES

### API ExtendScript (Premiere Pro)

- **Obsolète en septembre 2026**
- Migration vers UXP requise
- Pas d'API multicam native → XML FCP7

### Architecture hybride

```
Python (Cerveau)          ExtendScript/UXP (Mains)
├── Analyse fichiers      ├── Import dans Premiere
├── Génération XML        ├── Application LUTs
├── Sync multicam         └── Création markers
└── API REST
```

---

## COMMANDES DE DEBUG

```bash
# Logs API Edit
ssh unraid "docker logs ogmit-edit-api --tail 100"

# Redémarrer
ssh unraid "docker restart ogmit-edit-api"

# Health check (public, sans auth)
# Local: 192.168.1.100 | Terrain: 192.168.1.100
curl -s http://192.168.1.100:9004/health | python3 -m json.tool

# ⚠️ IMPORTANT: Tous les endpoints /api/* nécessitent un token !
# Lire le token depuis: /Volumes/appdata/o-gmit/shared/config/tokens.yaml
curl -s http://192.168.1.100:9004/api/databases/status \
  -H "X-API-Token: demo_admin_xxx" | python3 -m json.tool

# Test génération XML (POST avec auth)
curl -s -X POST http://192.168.1.100:9004/api/xml/generate-from-days \
  -H "Content-Type: application/json" \
  -H "X-API-Token: demo_admin_xxx" \
  -d '{"project_name":"Test","days":["2026-01-13"],"include_notes":true}'

# Accès Dashboard
open http://192.168.1.100:8504
```

---

## FIX CRITIQUE v3.0.18 : BUG EXTENSION CLIPS

### Symptôme

Les clips importés dans Premiere depuis le XML B4 pouvaient être **étendus au-delà de leur durée réelle**. Par exemple, un clip de 109 secondes pouvait être étiré à 5 minutes, créant des frames noires et corrompant le montage.

### Cause racine

Les `<clipitem>` de séquence utilisaient le **timebase SOURCE** (50fps) au lieu du **timebase SÉQUENCE** (25fps). Premiere interprétait mal les limites du clip.

**Avant (incorrect) :**
```xml
<clipitem>
  <duration>5448</duration>     <!-- frames à 50fps -->
  <rate><timebase>50</timebase></rate>
  <in>0</in>
  <out>5448</out>               <!-- frames à 50fps -->
</clipitem>
```

**Après (correct) :**
```xml
<clipitem>
  <duration>2724</duration>     <!-- frames à 25fps (séquence) -->
  <rate><timebase>25</timebase></rate>
  <enabled>TRUE</enabled>       <!-- ajouté -->
  <in>0</in>
  <out>2724</out>               <!-- frames à 25fps (séquence) -->
</clipitem>
```

### Solution implémentée

1. **`<rate>`** : Utilise le timebase de la SÉQUENCE (25fps), pas le timebase source
2. **`<duration>`** : Converti en frames séquence : `duration_source * seq_fps / source_fps`
3. **`<in>/<out>`** : Convertis en frames séquence (même formule)
4. **`<enabled>TRUE</enabled>`** : Ajouté (manquait)

### Fichiers modifiés

- `edit/api/src/xml_generator.py` (lignes 1007-1035 vidéo, 1118-1140 audio)

### Leçon apprise

Pour les `<clipitem>` dans une séquence XMEML, **toutes les valeurs temporelles** (duration, in, out) doivent être exprimées dans le timebase de la séquence, pas dans le timebase du média source. Le `<file>` référencé garde son timebase source, mais le clipitem utilise le timebase séquence.

---

## v3.0.19 : MARKERS ANTI-CHEVAUCHEMENT

### Problème résolu

Les markers de 5 minutes se chevauchent visuellement dans Premiere quand plusieurs notes sont prises à des heures proches. Cela rend les markers illisibles.

### Solution implémentée

1. **Durée configurable** : La durée des markers est maintenant dans `shared/config/constants.yaml` :
   ```yaml
   b4_edit:
     marker_duration_minutes: 5
   ```

2. **Anti-chevauchement intelligent** : Quand deux markers se chevauchent, on calcule le point milieu entre leurs centres et on ajuste les bornes :
   - Le marker de gauche finit au milieu
   - Le marker de droite commence au milieu
   - Pas de durée minimum : mieux vaut des markers minuscules que des markers cachés

3. **Cascade** : Les markers sont traités dans l'ordre chronologique, chaque chevauchement est résolu séquentiellement.

### Fichiers modifiés

- `shared/config/constants.yaml` : Ajout section `b4_edit.marker_duration_minutes`
- `edit/api/src/note_matching.py` :
  - `load_marker_config()` : Charge la config depuis YAML
  - `resolve_marker_overlaps()` : Algorithme anti-chevauchement
  - Appliqué séparément aux markers sequence et aux markers clip (groupés par clip)

### Exemple

```
Notes à 10:00, 10:02, 10:08

Sans anti-chevauchement (durée 5min) :
[==========] 9:57:30 - 10:02:30  (note 10:00)
    [==========] 9:59:30 - 10:04:30  (note 10:02)  ← CHEVAUCHE
        [==========] 10:05:30 - 10:10:30  (note 10:08)

Avec anti-chevauchement :
[====] 9:57:30 - 10:01:00  (marker 1 finit au milieu)
     [===] 10:01:00 - 10:05:00  (marker 2 ajusté des deux côtés)
         [==========] 10:05:00 - 10:10:30  (marker 3 début ajusté)
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2026-01-14 | **v3.2.1** | **DASHBOARD UX** - Affichage nombre de notes par jour, numéros de jour (J -18, J -17...), grille 5 colonnes pour sélection jours, icônes intuitives. Onglet Fichiers avec chemins configurables (XML/JSX dans settings.yaml). |
| 2026-01-13 | **v3.2.0** | **CONFIG SÉQUENCE + UI** - Résolution et FPS séquence configurables. Config depuis `shared/config/constants.yaml` (défaut 4K UHD @ 25fps). **Dashboard**: Sélecteurs résolution (4K DCI, 4K UHD, 1080p, 720p) et FPS (24-60). Priorité: choix UI > config > premier clip. |
| 2026-01-13 | **v3.1.0** | **DASHBOARD AMÉLIORÉ** - Single day selection, sélecteur opérateurs multi-select, préfixe projet persistant, options coloration (clips/markers) désactivables, durée notes configurable depuis le dashboard. Suppression option proxies, mode dossier désactivé. |
| 2026-01-13 | **v3.0.19** | **MARKERS ANTI-CHEVAUCHEMENT** - Durée configurable via `shared/config/constants.yaml`. Algorithme anti-chevauchement : calcul du point milieu entre centres pour éviter les recouvrements. Appliqué aux markers sequence et clip. |
| 2026-01-13 | **v3.0.18** | **FIX BUG EXTENSION CLIPS** - Les clipitems de séquence utilisent maintenant le timebase SÉQUENCE (25fps) au lieu du timebase SOURCE (50fps). Ajout `<enabled>TRUE</enabled>`. Corrige le bug où les clips pouvaient être étendus au-delà de leur durée réelle. |
| 2026-01-13 | v3.0.17 | Structure bins par carte - Bins organisés `RUSHES_{date} > {card_name} > clips`. Ajout rate et attributs dans samplecharacteristics. |
| 2026-01-12 | **v3.0.1** | **Audio stéréo lié** - Ajout `<link>` entre clipitems audio pour stéréo (fichiers sans LTC) = 1 piste stéréo. Fichiers LTC restent dual mono (pas de link). Ref: Guide XMEML section 3.2 |
| 2026-01-12 | v3.0.0 | Format XMEML v5 - xmeml version 5, labels index 0-15, markers index 0-7. Référence: `docs/xml/XMEML_Reference_Premiere_Pro.md` |
| 2026-01-12 | v0.5.6 | Audio Premiere Pro Format Final - Format SIMPLE confirmé : UNE section `<audio>` avec channelcount=2. Le mapping LTC via `sourcetrack/trackindex`. |
| 2026-01-12 | v0.5.5 | (Revert) Tentative format complexe qui ne fonctionnait pas |
| 2026-01-12 | v0.5.4 | Séquence audio avec outputchannelindex pour mapping gauche/droite |
| 2026-01-12 | **v0.5.3** | **Smart Audio Track Handling** - Si LTC détecté sur un canal, génère une piste mono depuis le canal "clean" (sans LTC). Sinon, stéréo normal. Utilise `ltc_channel` depuis B2 v4.2.2. |
| 2026-01-12 | **v0.5.2** | **Intégration timecode B2 v4.2.1** - Implémentation logique priorité timecode (LTC > metadata > freerun fallback), nouveaux champs ClipInfo (timecode_source, timecode_metadata, timecode_ltc), détection freerun (00:00:xx:xx) |
| 2026-01-12 | v0.5.1 | Timecode multi-sources - Documentation des 3 sources de timecode depuis B2 (LTC audio > métadonnées > date création) pour synchronisation XML |
| 2026-01-03 | **v0.5.0** | **XML Corrections complètes** - Timecode source réel (depuis B2 ffprobe), fichiers WAV audio-only (sans section video), audio stéréo correct (channelcount=2), noms pistes "OPERATOR - CAMERA", markers visibles depuis notes B3 |
| 2026-01-03 | v0.4.0 | **XML Premiere Pro** - Labels/couleurs clips, markers visibles, noms de pistes (MZ.TrackName), audio stéréo Premiere (premiereTrackType, premiereChannelType), support mono pour fichiers audio |
| 2025-12-29 | v0.3.0 | XML Generation - B2 comme source primaire des chemins, config centralisée, chemins SMB configurables, endpoint `/api/xml/generate-from-days` |
| 2025-12-28 | v0.2.0 | DEEP ANALYSIS - Port corrige (9003→9004), path traversal protection, CORS securise, error handling XML |
| 2025-12-06 | v0.1.0 | Structure initiale, XML generator |

---

## TODO DÉVELOPPEMENT

### Implémentation en cours (PAUSÉE)

**IMPORTANT** : L'implémentation XML avancée est pausée suite à une erreur d'import
silencieuse dans Premiere Pro. Voir le document de suivi détaillé :
→ `docs/XML_IMPLEMENTATION_STATUS.md`

### Fonctionnalités de base
- [x] Parsing files_index.db (via MultiDBManager)
- [x] Génération XML FCP7 complète
- [x] Chemins configurables (settings.yaml)
- [x] Lecture B2 prep_files.db (chemins absolus)
- [x] Structure WAV identique aux vidéos (correction 2026-01-03)

### Fonctionnalités avancées (v3.0.0)
- [x] Labels clips Premiere Pro (v3.0 - index 0-15)
- [x] Markers Premiere Pro (v3.0 - markercolor index 0-7)
- [~] Timecode source réel (désactivé - à tester)
- [x] Noms de pistes "OPERATOR - CAMERA" (implémenté)
- [x] Audio stéréo Premiere + LTC routing (implémenté)

### À reprendre après migration serveur
- [ ] Résoudre erreur import silencieuse Premiere Pro
- [ ] Réactiver labels, markers, timecode un par un
- [ ] Sync multicam par timecode (SyncMap)
- [ ] Import LUTs par caméra
- [ ] Interface dashboard (actuellement placeholder)
- [ ] Export Premiere Pro (.prproj natif)
- [ ] Export DaVinci Resolve (.drp)

---

## DOCUMENTS DE RÉFÉRENCE

| Document | Description |
|----------|-------------|
| `docs/xml/XMEML_Reference_Premiere_Pro.md` | **Guide XMEML v3.0** - Référence principale pour labels, markers, audio |
| `docs/XML_IMPLEMENTATION_STATUS.md` | État implémentation XML |
| `docs/xml_samples/PREMIERE_Sequence_Reference.xml` | Export Premiere Pro de référence |
| `docs/xml_samples/TENTACLE_SyncMap.xml` | Export Tentacle Sync |

---

## CONTACT

Pour les questions spécifiques à B4 Edit :
- Ce fichier pour le contexte
- `/Volumes/appdata/o-gmit/CLAUDE.md` pour les règles globales
