# B4 EDIT - Contexte Claude Code

**Version brique:** v0.5.0
**Version globale:** v12.7.0
**Statut:** DÉVELOPPEMENT
**Date:** 2026-01-03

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
│  ✅ ÉDITER ICI : /Volumes/O-GMIT_Server/edit/                           │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/edit/            │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur NAS : /Volumes/O-GMIT_Server/edit/                       │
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
/Volumes/O-GMIT_Server/edit/
├── api/src/                    # ✅ Backend FastAPI + XML
├── dash/                       # ✅ Dashboard
└── Dockerfile                  # ✅ Build container
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/O-GMIT_Server/backup/         # Brique 1
❌ /Volumes/O-GMIT_Server/prep/           # Brique 2
❌ /Volumes/O-GMIT_Server/notes/          # Brique 3
❌ /Volumes/O-GMIT_Server/hub/            # Brique 0
❌ /Volumes/O-GMIT_Server/shared/         # Config partagée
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
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-edit-api --tail 100"

# Redémarrer
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-edit-api"

# Test API
curl -s http://192.168.1.200:9004/api/health | python3 -m json.tool

# Accès Dashboard
open http://192.168.1.200:8504
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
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

### Fonctionnalités avancées (TEMPORAIREMENT DÉSACTIVÉES)
- [~] Labels/couleurs clips Premiere Pro (désactivé - cause potentielle erreur)
- [~] Markers visibles Premiere Pro (désactivé - cause potentielle erreur)
- [~] Timecode source réel (désactivé - cause potentielle erreur)
- [x] Noms de pistes "OPERATOR - CAMERA" (implémenté)
- [x] Audio stéréo Premiere (implémenté)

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
| `docs/XML_IMPLEMENTATION_STATUS.md` | **État implémentation XML** - À lire pour reprendre |
| `docs/xml_samples/PREMIERE_Sequence_Reference.xml` | Export Premiere Pro de référence |
| `docs/xml_samples/TENTACLE_SyncMap.xml` | Export Tentacle Sync |

---

## CONTACT

Pour les questions spécifiques à B4 Edit :
- Ce fichier pour le contexte
- `/Volumes/O-GMIT_Server/CLAUDE.md` pour les règles globales
