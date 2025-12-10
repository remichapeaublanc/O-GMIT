# Migration vers unRAID/Orico CF56 Pro - Checklist

**Version:** 1.0
**Date:** 2025-12-10
**Statut:** MÉMOIRE FUTURE (ne pas implémenter maintenant)

---

## Matériel Cible

| Composant | Spécification |
|-----------|---------------|
| **Boîtier** | Orico CF56 Pro |
| **OS** | unRAID |
| **CPU** | Intel i5-1240P (Alder Lake) |
| **GPU** | Intel Iris Xe Graphics (Gen12) |
| **RAM** | 64 GB |
| **Stockage** | 20 TB SSD Cache |

---

## 1. Configuration Hôte unRAID

### 1.1 Installation Plugin Intel-GPU-TOP

```bash
# Via Community Applications
# Rechercher "Intel-GPU-TOP"
# Installer
```

**Fonction :**
- Outil `intel_gpu_top` pour monitoring GPU
- Force chargement correct module i915 au démarrage

### 1.2 Activation Firmwares GuC/HuC (CRITIQUE)

Créer `/boot/config/modprobe.d/i915.conf` :

```bash
blacklist i915
options i915 enable_guc=3
options i915 enable_fbc=1
```

**Explication :**
- `blacklist i915` : Empêche chargement prématuré avant options
- `enable_guc=3` : Active GuC (planification GPU) + HuC (encodage HEVC)
- `enable_fbc=1` : Compression framebuffer (libère bande passante)

**Validation après redémarrage :**

```bash
dmesg | grep -iE "guc|huc"
# Attendu:
# [drm] GuC firmware... status: RUNNING
# [drm] HuC firmware... status: authenticated
```

⚠️ **Si HuC n'est pas "authenticated", l'encodage HEVC sera en mode dégradé**

### 1.3 Identification des GID (Permissions GPU)

```bash
getent group video | cut -d: -f3   # Typiquement 44
getent group render | cut -d: -f3  # Typiquement 109
```

**Noter ces valeurs pour docker-compose**

---

## 2. Configuration Docker

### 2.1 docker-compose.yml - Section Worker Proxy

```yaml
prep-worker-proxy:
  build:
    context: ./prep/worker
  container_name: ogmit-prep-worker-proxy
  restart: unless-stopped

  # NOUVEAU: Passthrough GPU
  devices:
    - /dev/dri/renderD128:/dev/dri/renderD128
    - /dev/dri/card0:/dev/dri/card0  # Optionnel mais recommandé

  # NOUVEAU: Groupes hôte pour permissions GPU
  group_add:
    - "44"   # GID video (vérifier avec getent)
    - "109"  # GID render (vérifier avec getent)

  volumes:
    - type: bind
      source: ./shared/config
      target: /app/config
    - ${NAS_DATA_VOLUME:-/volume1/O-GMIT_Data}:/app/mnt_data:rw

  environment:
    - LOG_LEVEL=${LOG_LEVEL:-INFO}
    - PREP_API_URL=http://ogmit-prep-api:9002
    - NAS_ROOT_MOUNT_POINT=/app/mnt_data
    - CONFIG_DIR=/app/config
    - POLL_INTERVAL=5
    - MAX_CONCURRENT=2  # Max 2-3 avec QSV
    - TZ=Europe/Paris
    - PYTHONUNBUFFERED=1

    # NOUVEAU: Variables Intel QSV
    - LIBVA_DRIVER_NAME=iHD     # Force pilote moderne
    - MFX_IMPL=hw               # Interdit fallback CPU
    - LIBVA_MESSAGING_LEVEL=1   # Logs erreurs seulement

  # SÉCURITÉ: Ne pas utiliser privileged
  privileged: false

  depends_on:
    - prep-api
  networks:
    - ogmit-network
```

### 2.2 Dockerfile Worker Proxy (mise à jour)

```dockerfile
FROM python:3.11-slim-bookworm

# Installation FFmpeg avec support Intel QSV
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    intel-media-va-driver-non-free \
    libmfx1 \
    libva2 \
    libva-drm2 \
    vainfo \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ .

ENV PYTHONUNBUFFERED=1
ENV LOG_LEVEL=INFO

CMD ["python", "worker.py"]
```

**Nouveaux paquets :**
- `intel-media-va-driver-non-free` : Pilote iHD (Gen12)
- `libmfx1` : Intel Media SDK
- `libva2`, `libva-drm2` : VA-API
- `vainfo` : Outil de diagnostic

---

## 3. Commande FFmpeg QSV Complète

### 3.1 Commande de référence (Full Hardware)

```bash
ffmpeg \
  -hide_banner -loglevel error \
  # 1. Initialisation matérielle dérivée VAAPI→QSV
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -init_hw_device qsv=hw@va \
  -filter_hw_device hw \
  # 2. Décodage matériel
  -hwaccel qsv \
  -hwaccel_output_format qsv \
  -extra_hw_frames 64 \
  -c:v hevc_qsv \
  -load_plugin hevc_hw \
  -i "INPUT.MXF" \
  # 3. Filtrage matériel (Scaling GPU)
  -vf "vpp_qsv=w=1280:h=720:format=p010le,hwmap=derive_device=qsv,format=qsv" \
  # 4. Encodage matériel avec ICQ
  -c:v hevc_qsv \
  -profile:v main10 \
  -global_quality 25 \
  -look_ahead 0 \
  -tag:v hvc1 \
  # 5. Préservation colorimétrie (injecter depuis ffprobe)
  -color_primaries bt2020 \
  -color_trc arib-std-b67 \
  -colorspace bt2020nc \
  -map_metadata 0 \
  # 6. Audio
  -c:a aac -b:a 128k \
  -y "OUTPUT_proxy.mp4"
```

### 3.2 Cas ProRes/XAVC (Décodage CPU)

ProRes n'a pas de décodage matériel QSV. Pipeline hybride :

```bash
ffmpeg \
  -hide_banner -loglevel error \
  -init_hw_device qsv=hw:/dev/dri/renderD128 \
  -filter_hw_device hw \
  -i "SOURCE_PRORES.mov" \
  # Upload CPU→GPU puis scaling GPU
  -vf "format=p010le,hwupload=extra_hw_frames=64,vpp_qsv=w=1280:h=720:format=p010le" \
  -c:v hevc_qsv \
  ...
```

---

## 4. Validation QSV

### 4.1 Test capacités matérielles

```bash
# Dans le container
vainfo

# Attendu pour Alder Lake/Gen12:
# VAProfileHEVCMain10        : VAEntrypointEncSlice
# VAProfileH264Main          : VAEntrypointEncSlice
```

### 4.2 Monitoring pendant encodage

```bash
# Sur l'hôte unRAID
intel_gpu_top

# Vérifier:
# - Barre "Video" active (encodage)
# - Barre "Render" modérée (scaling)
# - Charge CPU < 30% (preuve que QSV fonctionne)
```

### 4.3 Détection fallback software

Si ces patterns apparaissent dans les logs → QSV a échoué :

```
Error creating a MFX session
Device creation failed
falling back to software
Failed to create QSV
hwaccel initialisation returned error
```

---

## 5. Performance Attendue

### 5.1 Benchmarks estimés (i5-1240P)

| Source | Résolution | Sortie | Vitesse estimée |
|--------|------------|--------|-----------------|
| H.264 4K | 3840x2160 | 720p HEVC | ~20x temps réel |
| HEVC 4K | 3840x2160 | 720p HEVC | ~25x temps réel |
| ProRes 4K | 3840x2160 | 720p HEVC | ~8x temps réel* |
| XAVC 4K | 3840x2160 | 720p HEVC | ~15x temps réel |

*ProRes : décodage CPU, le reste hardware

### 5.2 Concurrence recommandée

| Scénario | MAX_CONCURRENT | Raison |
|----------|----------------|--------|
| Transcodage seul | 3 | Limite bande passante mémoire |
| Avec autres services | 2 | Laisser ressources pour API/dashboard |
| Fichiers 8K | 1 | Très gourmand en mémoire GPU |

---

## 6. Checklist Migration

### Phase 1 : Préparation (avant migration)

- [ ] Documenter configuration actuelle Synology
- [ ] Exporter données SQLite prep
- [ ] Vérifier compatibilité volumes NAS

### Phase 2 : Installation unRAID

- [ ] Installer unRAID sur Orico CF56 Pro
- [ ] Installer plugin Intel-GPU-TOP
- [ ] Configurer `/boot/config/modprobe.d/i915.conf`
- [ ] Redémarrer et vérifier GuC/HuC
- [ ] Noter GID video/render

### Phase 3 : Docker

- [ ] Mettre à jour docker-compose.yml (devices, group_add)
- [ ] Mettre à jour Dockerfile worker (paquets Intel)
- [ ] Ajouter variables environnement QSV
- [ ] Build et test container

### Phase 4 : Validation

- [ ] Vérifier `vainfo` dans container
- [ ] Test encodage simple avec intel_gpu_top
- [ ] Vérifier charge CPU < 30%
- [ ] Test complet avec rushes réels
- [ ] Benchmark performance vs Synology

### Phase 5 : Production

- [ ] Migrer données
- [ ] Activer workers
- [ ] Monitorer premiers jours
- [ ] Ajuster MAX_CONCURRENT si nécessaire

---

## 7. Troubleshooting

### Problème : "Device creation failed"

**Cause :** Permissions /dev/dri
**Solution :** Vérifier group_add avec bons GID

### Problème : "HuC not authenticated"

**Cause :** Firmware non chargé
**Solution :** Vérifier `/boot/config/modprobe.d/i915.conf`

### Problème : Charge CPU élevée pendant encodage

**Cause :** Fallback software
**Solution :** Vérifier LIBVA_DRIVER_NAME=iHD et MFX_IMPL=hw

### Problème : Artefacts visuels

**Cause :** Manque de extra_hw_frames
**Solution :** Augmenter -extra_hw_frames à 128

### Problème : Performance dégradée avec plusieurs encodages

**Cause :** Thrashing mémoire
**Solution :** Réduire MAX_CONCURRENT à 2

---

## Références

- Rapport source : "Optimisation Transcodage Vidéo QSV Docker" (2025-12-10)
- Intel Media Driver : https://github.com/intel/media-driver
- oneVPL : https://github.com/oneapi-src/oneVPL
- FFmpeg QSV Wiki : https://trac.ffmpeg.org/wiki/Hardware/QuickSync
- unRAID Forums : https://forums.unraid.net
