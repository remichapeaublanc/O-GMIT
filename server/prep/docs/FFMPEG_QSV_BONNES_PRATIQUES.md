# FFmpeg QSV - Bonnes Pratiques O-GMIT

**Version:** 1.0
**Date:** 2025-12-10
**Contexte:** Brique 2 - Prep (Worker Proxy)

---

## Résumé

Ce document extrait les bonnes pratiques applicables **immédiatement** sur notre NAS Synology de développement, issues du rapport de recherche sur l'optimisation QSV pour le futur serveur unRAID.

---

## 1. Architecture Docker Actuelle (Synology)

### 1.1 Choix de l'image de base : Debian Slim

**Recommandation confirmée : Garder `python:3.11-slim` (Debian)**

| Aspect | Alpine | Debian Slim | Notre choix |
|--------|--------|-------------|-------------|
| Taille image | ~50MB | ~150MB | Debian |
| Pilotes Intel | ❌ Problèmes musl/glibc | ✅ Supportés | Debian |
| Wheels Python | ❌ Recompilation | ✅ Pré-compilés | Debian |
| FFmpeg | ⚠️ Instable | ✅ Stable | Debian |

**Pourquoi :** Les pilotes Intel QSV (`intel-media-driver`, `oneVPL`) sont compilés pour glibc. Alpine utilise musl, causant des incompatibilités.

### 1.2 Architecture actuelle B2 Prep

```
┌─────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐
│   prep-api      │     │  prep-worker-meta   │     │  prep-worker-proxy  │
│   (Alpine)      │     │  (Debian+FFmpeg)    │     │  (Debian+FFmpeg)    │
│   ~50MB         │     │  ~600MB             │     │  ~600MB             │
├─────────────────┤     ├─────────────────────┤     ├─────────────────────┤
│ - REST API      │     │ - ffprobe metadata  │     │ - ffmpeg encode     │
│ - Orchestration │     │ - Rapide (~5s/file) │     │ - Génération proxy  │
│ - Base SQLite   │     │ - Parallélisable    │     │ - Lent (minutes)    │
└─────────────────┘     └─────────────────────┘     └─────────────────────┘
```

**Cette architecture est déjà optimale** car :
- API légère (Alpine) - pas de FFmpeg
- Workers séparés (Debian) - FFmpeg isolé
- Séparation metadata/proxy pour parallélisation

---

## 2. Variables d'Environnement FFmpeg

### Variables à ajouter au docker-compose (futur QSV)

```yaml
environment:
  # CRITIQUE pour Intel QSV
  - LIBVA_DRIVER_NAME=iHD      # Force pilote moderne (pas i965)
  - MFX_IMPL=hw                # Interdit fallback logiciel

  # Debug (retirer en prod si stable)
  - LIBVA_MESSAGING_LEVEL=1    # Logs erreurs seulement
```

**Note:** Ces variables n'auront d'effet que lorsque QSV sera activé. Sur Synology sans iGPU accessible, elles sont ignorées.

---

## 3. Commande FFmpeg Actuelle vs Future

### 3.1 Commande actuelle (CPU - libx264)

```bash
ffmpeg -y -hide_banner \
  -i "INPUT.MXF" \
  -vf "scale=1280:720" \
  -c:v libx264 \
  -preset fast \
  -crf 23 \
  -c:a aac -b:a 128k \
  "OUTPUT_proxy.mp4"
```

### 3.2 Commande future QSV (Full Hardware)

```bash
ffmpeg -y -hide_banner \
  # Initialisation matérielle dérivée
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -init_hw_device qsv=hw@va \
  -filter_hw_device hw \
  # Décodage matériel
  -hwaccel qsv \
  -hwaccel_output_format qsv \
  -extra_hw_frames 64 \
  -c:v hevc_qsv \
  -i "INPUT.MXF" \
  # Filtrage matériel (scaling)
  -vf "vpp_qsv=w=1280:h=720:format=p010le" \
  # Encodage matériel
  -c:v hevc_qsv \
  -profile:v main10 \
  -global_quality 25 \
  -look_ahead 0 \
  -tag:v hvc1 \
  -c:a aac -b:a 128k \
  "OUTPUT_proxy.mp4"
```

### 3.3 Différences clés

| Aspect | CPU (actuel) | QSV (futur) |
|--------|--------------|-------------|
| Décodage | CPU | GPU |
| Scaling | CPU (scale) | GPU (vpp_qsv) |
| Encodage | CPU (libx264) | GPU (hevc_qsv) |
| Format sortie | H.264 8-bit | HEVC 10-bit |
| Performance | ~1x temps réel | >15x temps réel |

---

## 4. Préservation Colorimétrie (CRITIQUE)

### 4.1 Problème

Les rushes S-Log3/HLG contiennent des métadonnées couleur essentielles. Si perdues, le proxy apparaît "plat" et délavé dans DaVinci/Premiere.

### 4.2 Solution : Color Passthrough

**Étape 1 : Extraction avec ffprobe (worker-meta)**

```python
# Déjà implémenté dans worker_meta.py
color_space = stream.get("color_space", "")
color_transfer = stream.get("color_transfer", "")
color_primaries = stream.get("color_primaries", "")
```

**Étape 2 : Injection dans FFmpeg (worker-proxy)**

```bash
ffmpeg ... \
  -c:v hevc_qsv \
  -color_primaries bt2020 \      # Depuis ffprobe
  -color_trc smpte2084 \         # Depuis ffprobe (PQ pour HDR)
  -colorspace bt2020nc \         # Depuis ffprobe
  -map_metadata 0 \              # Copie toutes les métadonnées
  ...
```

### 4.3 Mapping des profils courants

| Source | color_primaries | color_trc | colorspace |
|--------|-----------------|-----------|------------|
| S-Log3 Sony | bt2020 | arib-std-b67 ou bt2020-10 | bt2020nc |
| HLG | bt2020 | arib-std-b67 | bt2020nc |
| PQ/HDR10 | bt2020 | smpte2084 | bt2020nc |
| Rec709 (SDR) | bt709 | bt709 | bt709 |

---

## 5. Détection d'erreurs FFmpeg

### 5.1 Fail-Fast Pattern

Le worker doit détecter si FFmpeg bascule sur CPU et arrêter immédiatement :

```python
# Patterns d'erreur à détecter
ERROR_PATTERNS = [
    "Error creating a MFX session",
    "Device creation failed",
    "falling back to software",
    "Failed to create QSV",
    "hwaccel initialisation returned error"
]

def check_ffmpeg_output(stderr_line: str) -> bool:
    """Retourne True si erreur hardware détectée."""
    for pattern in ERROR_PATTERNS:
        if pattern.lower() in stderr_line.lower():
            return True
    return False
```

### 5.2 Surveillance CPU

Si encodage QSV fonctionne, charge CPU doit être < 30%.
Si charge CPU > 80% pendant encodage → fallback software probable → tuer le process.

---

## 6. Paramètres de Qualité Proxy

### 6.1 Tableau de référence

| Paramètre | Valeur | Justification |
|-----------|--------|---------------|
| Résolution | 1280x720 | Standard proxy montage |
| Codec | HEVC (h265) | Meilleure compression que H264 |
| Profil | main10 | 10-bit évite banding sur Log |
| Qualité (ICQ) | 25 | Sweet-spot taille/qualité proxy |
| Look-ahead | 0 | Réduit latence, inutile pour proxy |
| Tag | hvc1 | Compatibilité Apple/QuickTime |
| Audio | AAC 128kbps | Standard broadcast |

### 6.2 Note sur le 10-bit

**Garder le 10-bit même pour un proxy** car compresser du Log en 8-bit introduit du banding (artefacts de gradient). Le coût en taille est minimal (~10-15% de plus) mais la qualité visuelle est bien meilleure.

---

## 7. Concurrence et Performance

### 7.1 Recommandations

| Type Worker | Max Concurrent | Raison |
|-------------|----------------|--------|
| worker-meta (ffprobe) | 4 | Léger, I/O bound |
| worker-proxy (ffmpeg) | 1-2 | CPU/GPU bound |

### 7.2 Note future (serveur unRAID i5-1240P)

Sur le futur serveur avec QSV :
- **Max 2-3 transcodages simultanés** même avec GPU
- La bande passante mémoire est le goulot d'étranglement
- Plus de parallélisme = thrashing = performance dégradée

---

## 8. Actions Immédiates (Synology)

### ✅ Déjà implémenté
- [x] Architecture workers séparés (meta + proxy)
- [x] API légère sur Alpine
- [x] Extraction metadata via ffprobe
- [x] Base de données SQLite pour état des fichiers

### 🔄 À implémenter maintenant
- [ ] Ajouter extraction color_primaries/color_trc/colorspace dans worker-meta
- [ ] Stocker ces métadonnées en base
- [ ] Injecter les flags couleur dans la commande FFmpeg du worker-proxy
- [ ] Ajouter détection erreurs hardware (pour préparation QSV)

### 📋 À préparer pour migration
- [ ] Documenter les GID video/render du serveur unRAID
- [ ] Préparer commande FFmpeg QSV avec initialisation VAAPI dérivée
- [ ] Tester détection fallback software

---

## Références

- Rapport source : "Optimisation Transcodage Vidéo QSV Docker" (2025-12-10)
- FFmpeg Wiki QSV : https://trac.ffmpeg.org/wiki/Hardware/QuickSync
- FFmpeg Wiki VAAPI : https://trac.ffmpeg.org/wiki/Hardware/VAAPI
