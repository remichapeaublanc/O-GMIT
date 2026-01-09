# Benchmark GPU Encoding - O-GMIT B2 Prep

**Date:** 2026-01-08
**Serveur:** Orico CF56 Pro (Unraid)
**GPU:** Intel Iris Xe Graphics (Alder Lake-P GT2)
**Version O-GMIT:** v13.0.0

---

## Objectif

Mesurer et comparer les performances d'encodage de proxies sur le nouveau serveur Orico CF56 Pro équipé d'un GPU Intel Iris Xe, afin d'optimiser le workflow de génération de proxies pour la brique B2 Prep.

**Enjeu:** Avec 15 To de rushes à traiter par projet, chaque gain de vitesse se traduit en heures économisées.

---

## Configuration Matérielle

### Serveur Orico CF56 Pro

| Composant | Spécification |
|-----------|---------------|
| CPU | Intel Core (Alder Lake) |
| GPU | Intel Iris Xe Graphics (intégré) |
| RAM | À documenter |
| Stockage | NVMe + HDD RAID |
| OS | Unraid |

### Capacités GPU Intel Iris Xe

Profils VAAPI supportés (via `vainfo`) :
- `VAProfileHEVCMain` : HEVC 8-bit (décode + encode)
- `VAProfileHEVCMain10` : HEVC 10-bit (décode + encode)
- `VAProfileHEVCMain422_10` : HEVC 4:2:2 10-bit (décode + encode)
- `VAProfileH264Main/High` : H264 8-bit (décode + encode)
- `VAProfileVP9Profile0/2` : VP9 (décode + encode)
- `VAProfileAV1Profile0` : AV1 (décode uniquement)

**Limitation importante:** Le décodage H264 4:2:2 10-bit n'est PAS supporté en hardware (seulement 8-bit).

---

## Problèmes Rencontrés et Solutions

### Problème 1 : QSV ne fonctionne pas (erreur -17)

**Symptôme:**
```
[QSV @ ...] Error setting child device handle: -17
Device creation failed: -1313558101.
No device available for decoder: device type qsv needed for codec hevc_qsv.Intel Core i5-1240P
```

**Cause:** FFmpeg compilé avec `--enable-libvpl` (oneVPL) mais le runtime oneVPL n'était pas installé dans le container.

**Solution:**
```bash
docker exec <container> apt-get install -y libmfx-gen1.2 libvpl2 onevpl-tools
```

### Problème 2 : VAAPI ne s'initialise pas

**Symptôme:**
```
[AVHWDeviceContext @ ...] Failed to initialise VAAPI connection: -1 (unknown libva error).
```

**Cause:** Les drivers Intel VA-API (`iHD_drv_video.so`) n'étaient pas installés.

**Solution:**
```bash
docker exec <container> apt-get install -y intel-media-va-driver vainfo
```

### Problème 3 : GPU jamais actif selon monitoring

**Symptôme:** `intel_gpu_top` et GPU Statistics montraient 0% d'utilisation GPU pendant les encodages "accélérés".

**Cause:** FFmpeg faisait un fallback silencieux vers CPU quand l'accélération hardware échouait.

**Diagnostic:** Utiliser `-v verbose` pour voir les messages d'initialisation hardware :
```bash
ffmpeg -v verbose -hwaccel vaapi ...
```

**Solution:** Installer les drivers et vérifier avec `vainfo` avant de lancer FFmpeg.

### Problème 4 : Filtre VAAPI incompatible

**Symptôme:**
```
Task finished with error code: -38 (Function not implemented)
```

**Cause:** Mauvaise chaîne de filtres. Avec `-hwaccel_output_format vaapi`, les frames sont déjà sur GPU, donc `format=nv12,hwupload` est incompatible.

**Solution:**
```bash
# INCORRECT (CPU -> GPU mix)
-vf "format=nv12,hwupload,scale_vaapi=w=1280:h=720"

# CORRECT (GPU natif)
-vf "scale_vaapi=w=1280:h=720:format=nv12"
```

---

## Fichier de Test

| Paramètre | Valeur |
|-----------|--------|
| Fichier | A0137.MP4 |
| Codec | HEVC (hvc1) |
| Profil | Main 4:2:2 10 (Rext) |
| Résolution | 3840x2160 (4K UHD) |
| Pixel Format | yuv422p10le |
| Bitrate | ~200 Mbps |
| Durée | 112 secondes |
| Taille | 2.8 GB |
| Source | Sony FX6 |

Ce fichier est représentatif des rushes professionnels : 4K HEVC 4:2:2 10-bit à haut bitrate.

---

## Méthodologie de Test

### Commandes FFmpeg utilisées

#### Test CPU libx264 ultrafast 360p
```bash
ffmpeg -hide_banner -y \
  -i "<input>" \
  -vf "scale=640:360,format=yuv420p" \
  -c:v libx264 -preset ultrafast -tune fastdecode -profile:v baseline -crf 35 \
  -c:a copy \
  -f null -
```

#### Test CPU libx264 medium 720p
```bash
ffmpeg -hide_banner -y \
  -i "<input>" \
  -vf "scale=1280:720,format=yuv420p" \
  -c:v libx264 -preset medium -tune film -profile:v high -crf 20 \
  -c:a copy \
  -f null -
```

#### Test VAAPI hevc_vaapi 720p
```bash
ffmpeg -hide_banner -y \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -hwaccel vaapi -hwaccel_device va -hwaccel_output_format vaapi \
  -i "<input>" \
  -vf "scale_vaapi=w=1280:h=720:format=nv12" \
  -c:v hevc_vaapi -profile:v main -global_quality 25 \
  -c:a copy \
  -f null -
```

#### Test QSV hevc_qsv 720p
```bash
ffmpeg -hide_banner -y \
  -hwaccel qsv -hwaccel_device /dev/dri/renderD128 -hwaccel_output_format qsv \
  -c:v hevc_qsv \
  -i "<input>" \
  -vf "scale_qsv=w=1280:h=720" \
  -c:v hevc_qsv -preset fast -global_quality 25 \
  -c:a copy \
  -f null -
```

### Environnements testés

1. **FFmpeg_Malin** : Container Docker communautaire avec FFmpeg pré-compilé et drivers Intel
2. **Worker B2** : Container O-GMIT `ogmit-prep-worker-1` avec drivers installés manuellement

---

## Résultats du Benchmark

### Tableau comparatif complet

| # | Source | Configuration | Résolution | Codec | Vitesse | Temps | Notes |
|---|--------|---------------|------------|-------|---------|-------|-------|
| 1 | FFmpeg_Malin | CPU ultrafast | 360p | libx264 | **1.28x** | 89s | Référent (ancien profil Synology) |
| 2 | FFmpeg_Malin | CPU medium | 720p | libx264 | **0.97x** | 117s | Plus lent que temps réel |
| 3 | FFmpeg_Malin | VAAPI | 720p | hevc_vaapi | **3.72x** | 31s | GPU encoding |
| 4 | FFmpeg_Malin | QSV | 720p | hevc_qsv | **3.56x** | 32s | GPU full pipeline |
| 5 | Worker B2 | CPU ultrafast | 360p | libx264 | **1.30x** | 87s | Similaire à FFmpeg_Malin |
| 6 | Worker B2 | CPU medium | 720p | libx264 | **0.93x** | 122s | Plus lent que temps réel |
| 7 | Worker B2 | VAAPI | 720p | hevc_vaapi | **3.76x** | 30s | **Meilleur résultat** |
| 8 | Worker B2 | QSV | 720p | hevc_qsv | ❌ | - | Incompatibilité libvpl |

### Analyse des gains

| Comparaison | Gain |
|-------------|------|
| VAAPI vs CPU ultrafast 360p | **+194%** (3x plus rapide) |
| VAAPI vs CPU medium 720p | **+304%** (4x plus rapide) |
| Worker B2 vs FFmpeg_Malin (VAAPI) | **+1%** |
| QSV vs VAAPI (FFmpeg_Malin) | **-4%** (VAAPI plus rapide) |

### Projection sur 15 To de rushes

En supposant un ratio similaire de fichiers 4K HEVC :

| Configuration | Temps estimé pour 15 To |
|---------------|-------------------------|
| CPU ultrafast 360p | ~78 heures |
| CPU medium 720p | ~103 heures |
| **VAAPI 720p** | **~27 heures** |

**Économie avec VAAPI : ~51 heures** par rapport au profil CPU ultrafast, avec une **meilleure qualité** (720p HEVC vs 360p H264).

---

## Tests de Parallélisme Multi-Workers

### Objectif

Déterminer la stratégie optimale pour traiter un batch de fichiers mixtes :
- Fichiers HEVC → GPU (VAAPI)
- Fichiers H264 8-bit → GPU (VAAPI)
- Fichiers H264 4:2:2 10-bit → CPU (pas de décodage hardware)

### Configuration des tests

- 3 workers disponibles : `ogmit-prep-worker-1`, `ogmit-prep-worker-2`, `ogmit-prep-worker-3`
- Fichiers de test : 3 copies de A0137.MP4 (A0137_test1.MP4, A0137_test2.MP4, A0137_test3.MP4)
- Drivers Intel installés sur les 3 workers

### Résultats des tests parallèles

#### Test 1 : 1 worker VAAPI seul (référence)

| Worker | Mode | Vitesse | Temps |
|--------|------|---------|-------|
| Worker 1 | VAAPI | 3.76x | 30s |

**Débit global : 3.76x**

#### Test 2 : 2 workers VAAPI en parallèle

| Worker | Mode | Vitesse | Temps |
|--------|------|---------|-------|
| Worker 1 | VAAPI | 2.95x | 38s |
| Worker 2 | VAAPI | 2.95x | 38s |

**Temps total : 39s pour 224s de vidéo**
**Débit global : 5.74x** (+53% vs 1 worker)

#### Test 3 : 3 workers VAAPI en parallèle

| Worker | Mode | Vitesse | Temps |
|--------|------|---------|-------|
| Worker 1 | VAAPI | 1.97x | 57s |
| Worker 2 | VAAPI | 1.97x | 57s |
| Worker 3 | VAAPI | 1.97x | 57s |

**Temps total : 58s pour 336s de vidéo**
**Débit global : 5.79x** (+1% vs 2 workers)

**Observation : Le GPU sature à 2 workers. Le 3ème worker n'apporte quasi rien.**

#### Test 4 : 2 workers VAAPI + 1 worker CPU en parallèle

| Worker | Mode | Vitesse | Temps individuel |
|--------|------|---------|------------------|
| Worker 1 | VAAPI | 1.42x | 80s |
| Worker 2 | VAAPI | 1.41x | 80s |
| Worker 3 | CPU | 1.09x | 104s |

**Temps total (wall-clock) : 104s pour 336s de vidéo**
**Débit global : 3.23x**

**Observation : Les workers VAAPI sont ralentis par la compétition CPU (1.42x vs 2.95x).**

#### Test 5 : 2 workers CPU en parallèle

| Worker | Mode | Vitesse | Temps individuel |
|--------|------|---------|------------------|
| Worker 1 | CPU | 0.65x | 175s |
| Worker 2 | CPU | 0.65x | 175s |

**Temps total (wall-clock) : 175s pour 224s de vidéo**
**Débit global : 1.28x**

**Observation critique : Le parallélisme CPU est CONTRE-PRODUCTIF !**
- 1 CPU seul : 1.30x
- 2 CPU parallèle : 1.28x (inférieur !)

Chaque worker CPU passe de 1.30x à 0.65x (-50%) en parallèle, pour un débit global légèrement inférieur.

### Tableau récapitulatif parallélisme

| Configuration | Temps total | Débit global | GPU saturé ? | CPU saturé ? |
|---------------|-------------|--------------|--------------|--------------|
| 1 VAAPI | 30s (112s vidéo) | 3.76x | Non | Non |
| **2 VAAPI** | **39s (224s vidéo)** | **5.74x** | **Oui** | Non |
| 3 VAAPI | 58s (336s vidéo) | 5.79x | Oui | Non |
| 2 VAAPI + 1 CPU | 104s (336s vidéo) | 3.23x | Partiel | Oui |
| 1 CPU | 87s (112s vidéo) | 1.30x | - | Non |
| 2 CPU | 175s (224s vidéo) | **1.28x** | - | **Oui (saturé)** |

### Impact de la compétition CPU sur GPU

| Contexte | Vitesse VAAPI |
|----------|---------------|
| VAAPI seul | 3.76x |
| 2 VAAPI parallèle | 2.95x (-22%) |
| 2 VAAPI + 1 CPU parallèle | 1.42x (-62%) |

**Le worker CPU impacte fortement les performances GPU**, probablement car le décodage HEVC utilise aussi le CPU même avec VAAPI.

### Simulation : Stratégie pour 30 fichiers mixtes

Scénario : 20 fichiers GPU + 10 fichiers CPU (H264 10-bit), chaque fichier = 112s

#### Données de base par fichier

| Mode | Contexte | Temps/fichier |
|------|----------|---------------|
| GPU | Seul | 30s |
| GPU | 2 GPU parallèle | 38s |
| GPU | Avec CPU en parallèle | 79s |
| CPU | Seul | 87s |
| CPU | 2 CPU parallèle | 175s (contre-productif) |
| CPU | Avec GPU en parallèle | 103s |

#### Comparaison des stratégies

| Stratégie | Calcul | Temps total | Débit |
|-----------|--------|-------------|-------|
| 1 worker séquentiel | 20×30s + 10×87s | **1470s (24.5 min)** | 1.13x |
| 2 workers GPU uniquement | 20×38s/2 + 10×87s | **1250s (20.8 min)** | 1.34x |
| **2 GPU + 1 CPU spécialisés** | max(20×79s/2, 10×103s) | **1030s (17.2 min)** | **1.63x** |
| 3 workers génériques (risque 2 CPU) | Variable | ~1200s (20 min) | ~1.4x |

#### Stratégie optimale recommandée

**2 workers GPU dédiés + 1 worker CPU dédié** avec les règles :
1. Les fichiers GPU (HEVC, H264 8-bit) → Workers GPU uniquement
2. Les fichiers CPU (H264 10-bit) → Worker CPU uniquement
3. **JAMAIS** 2 workers CPU en parallèle (contre-productif)

Cette stratégie garantit :
- GPU utilisé à ~100% tant qu'il y a des fichiers GPU
- CPU utilisé sans contention
- Pas de risque de double-CPU qui ralentirait tout

---

## Tests CPU Pinning (P-cores vs E-cores)

### Contexte : Architecture Hybride Intel Alder Lake

Le CPU Intel i5-1240P utilise une architecture hybride :
- **P-cores (Performance)** : cores 0-7 (4 cœurs × 2 threads), jusqu'à 4.4 GHz
- **E-cores (Efficiency)** : cores 8-15 (8 cœurs), jusqu'à 3.3 GHz

### Hypothèse

Les workers GPU (VAAPI) sont limités par le GPU, pas le CPU. En les restreignant aux E-cores, on libère les P-cores pour les workers CPU gourmands en calcul.

### Test CPU Pinning avec `taskset`

```bash
# Worker GPU sur E-cores uniquement
taskset -c 8-15 ffmpeg ... -c:v hevc_vaapi ...

# Worker CPU sur tous les cores sauf 14-15 (laissés pour Unraid)
taskset -c 0-13 ffmpeg ... -c:v libx264 ...
```

### Résultats : 2 GPU + 1 CPU sans pinning (rappel)

| Worker | Mode | Vitesse |
|--------|------|---------|
| GPU 1 | VAAPI | 1.42x |
| GPU 2 | VAAPI | 1.41x |
| CPU | libx264 | 1.09x |

### Résultats : 2 GPU + 1 CPU avec pinning E-cores

Test avec 3 fichiers, GPU sur E-cores (8-15), CPU sur tous :

| Worker | Pinning | Vitesse |
|--------|---------|---------|
| GPU 1 | E-cores 8-15 | **2.66x** |
| GPU 2 | E-cores 8-15 | **2.51x** |
| CPU | Tous cores | 0.72x |

**Amélioration GPU : +87%** (1.42x → 2.58x moyenne)

Le pinning permet au GPU de récupérer une grande partie de sa performance, malgré le worker CPU en parallèle.

---

## Test Réaliste : 5 Fichiers (2 GPU séq. + 1 CPU parallèle)

### Configuration du test

Simulation d'une vraie queue de traitement :
- **2 workers GPU** : chacun traite 2 fichiers séquentiellement
- **1 worker CPU** : traite 1 fichier en parallèle des GPU

**Pinning appliqué :**
- Workers GPU : E-cores (8-15)
- Worker CPU : cores 0-13 (laisse 14-15 pour autres apps Unraid)

### Fichiers testés

5 copies de A0137.MP4 (HEVC 4K 4:2:2 10-bit, 112s chacun)

### Résultats détaillés

| Worker | Fichiers | Pinning | Temps total | Vitesses |
|--------|----------|---------|-------------|----------|
| GPU 1 | test1 → test2 | E-cores 8-15 | **2m24s** | 1.71x → 1.46x |
| GPU 2 | test3 → test4 | E-cores 8-15 | **2m24s** | 1.72x → 1.45x |
| CPU | test5 | cores 0-13 | **1m50s** | 1.01x |

### Analyse

- **Wall-clock total : 2m24s** (144s) pour traiter 5 fichiers (560s de vidéo)
- **Débit global : 3.88x temps réel**
- Le worker CPU termine avant les GPU → pas de temps perdu
- Le 1er fichier GPU est plus rapide (~1.71x) car moins de contention
- Le 2ème fichier GPU est plus lent (~1.45x) car les 2 workers GPU traitent simultanément

### Observation intéressante

Quand un worker GPU termine son 1er fichier et commence le 2ème, l'autre worker est toujours sur son 1er fichier. À ce moment :
- Worker terminant fichier 1 : accélère (GPU moins chargé)
- Puis les deux sur fichier 2 : ralentissent (GPU partagé)

C'est le pattern typique d'une queue de traitement avec ressource partagée.

### Comparaison avec stratégie séquentielle

| Stratégie | Temps pour 5 fichiers | Débit |
|-----------|----------------------|-------|
| 1 GPU séquentiel | 5 × 30s = 150s | 3.76x |
| **2 GPU + 1 CPU pinning** | **144s** | **3.88x** |
| Gain | **6s (4%)** | **+3%** |

Avantage : le fichier CPU est traité "gratuitement" en parallèle.

---

## Stratégie Optimale Finale

### Configuration recommandée pour Worker B2

```yaml
# docker-compose.yml - Workers B2
workers:
  gpu_workers: 2          # Max efficace pour GPU Iris Xe
  cpu_workers: 1          # Max 1 CPU seul (sinon contre-productif)

cpu_pinning:
  gpu_workers: "8-15"     # E-cores uniquement
  cpu_worker: "0-13"      # P-cores + E-cores, laisse 14-15 libre
```

### Règles d'assignation des fichiers

1. **HEVC (toutes variantes)** → Worker GPU (VAAPI)
2. **H264 8-bit** → Worker GPU (VAAPI)
3. **H264 4:2:2 10-bit** → Worker CPU (libx264)
4. **JAMAIS 2 workers CPU en parallèle** → contre-productif

### Commandes avec pinning

```bash
# Worker GPU avec E-cores (config optimale 1080p Main10)
docker exec <container> taskset -c 8-15 ffmpeg \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -hwaccel vaapi -hwaccel_device va -hwaccel_output_format vaapi \
  -i "<input>" \
  -vf "scale_vaapi=w=1920:h=1080:format=p010" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"

# Worker CPU avec cores 0-13
docker exec <container> taskset -c 0-13 ffmpeg \
  -i "<input>" \
  -vf "scale=640:360,format=yuv420p" \
  -c:v libx264 -preset ultrafast -tune fastdecode -crf 35 \
  -c:a copy "<output>"
```

---

## Tests Paramètres Encodage VAAPI

### Objectif

Mesurer l'impact des paramètres `global_quality` (qualité visuelle) et GOP (`-g`, distance entre keyframes) sur la vitesse d'encodage VAAPI, afin de déterminer s'il y a un compromis vitesse/qualité.

### Fichier de test

Même fichier que les benchmarks précédents : A0137.MP4 (HEVC 4K 4:2:2 10-bit, 112s, 2.8 Go)

### Résultats global_quality

Le paramètre `global_quality` contrôle la qualité de l'encodage (plus bas = meilleure qualité).

| global_quality | Vitesse | Temps | Taille vidéo | Qualité |
|----------------|---------|-------|--------------|---------|
| **15** | 3.76x | 30.4s | **86 Mo** | Excellente |
| 25 (défaut) | 3.76x | 30.3s | 9.5 Mo | Bonne |
| 35 | 3.76x | 30.3s | 2 Mo | Dégradée |

**Observation : Aucun impact sur la vitesse !** Seule la taille du fichier change.

### Résultats GOP (keyframe interval)

Le paramètre `-g` définit la distance entre les images-clés (keyframes).

| GOP (-g) | Signification | Vitesse | Temps | Taille | Seek |
|----------|---------------|---------|-------|--------|------|
| **30** | 1 keyframe/s | 3.75x | 30.4s | 12 Mo | **Rapide** |
| 250 | ~8s (défaut) | 3.76x | 30.4s | 9 Mo | Moyen |
| 600 | ~20s | 3.76x | 30.4s | 8.8 Mo | Lent |

**Observation : Aucun impact sur la vitesse !** Un GOP court améliore le seek sans pénalité.

### Conclusion des tests

Les paramètres `global_quality` et GOP **n'impactent pas la vitesse d'encodage VAAPI**. Le GPU encode à vitesse constante (~3.76x) quelle que soit la configuration.

### Configuration optimale recommandée

Pour des proxies de montage, privilégier :

```bash
-global_quality 15    # Meilleure qualité (taille pas un problème pour proxies)
-g 30                 # Keyframe chaque seconde (seek rapide pour scrubbing)
```

**Avantages :**
- Qualité maximale pour confort de montage
- Seek instantané dans la timeline
- Aucune pénalité de vitesse

---

## Tests Résolution de Sortie

### Objectif

Mesurer l'impact de la résolution de sortie sur la vitesse d'encodage VAAPI.

### Résultats

Tous les tests utilisent la config optimale (`global_quality 15`, `g=30`).

| Résolution | Dimensions | Vitesse | Temps | Taille vidéo |
|------------|------------|---------|-------|--------------|
| **1080p** | 1920×1080 | **3.77x** | 30.3s | 259 Mo |
| 720p | 1280×720 | 3.75x | 30.4s | 95 Mo |
| 480p | 854×480 | 3.76x | 30.3s | 50 Mo |

### Analyse

**Aucun impact sur la vitesse !** Le GPU encode à ~3.76x quelle que soit la résolution de sortie.

**Explication :** Le goulot d'étranglement est le **décodage du 4K source** (3840×2160), pas l'encodage de sortie. Le décodeur hardware traite les frames 4K à vitesse constante, et l'encodeur peut suivre quelle que soit la résolution cible.

### Recommandation

Puisque la résolution n'impacte pas la vitesse, autant encoder en **1080p** pour une qualité de proxy maximale. Les monteurs apprécieront le confort visuel supplémentaire, surtout pour le focus pulling et les corrections colorimétriques.

### Configuration optimale mise à jour

```bash
-vf "scale_vaapi=w=1920:h=1080:format=nv12"   # 1080p (au lieu de 720p)
-global_quality 15                             # Meilleure qualité
-g 30                                          # Seek rapide
```

---

## Tests Profil HEVC (Main vs Main10)

### Objectif

Comparer l'encodage 8-bit (Main) vs 10-bit (Main10) pour préserver la profondeur de couleur du source.

### Résultats

| Profil | Bits | Format pixel | Vitesse | Taille |
|--------|------|--------------|---------|--------|
| Main | 8-bit | nv12 | 3.77x | 17 Mo |
| **Main10** | 10-bit | p010 | 3.76x | 16 Mo |

**Aucun impact sur la vitesse !** Main10 produit même un fichier légèrement plus petit.

### Avantages Main10

- Préserve la profondeur de couleur du source (4:2:2 10-bit)
- Évite le banding dans les dégradés
- Meilleure fidélité pour l'étalonnage
- Aucune pénalité de performance

---

## Tests Optimisation global_quality pour ratio 1:20

### Contrainte

Ratio de compression minimum 1:20 (source 2.8 Go → proxy ≤140 Mo)

### Résultats Main10 1080p g30

| global_quality | Taille | Ratio | Qualité |
|----------------|--------|-------|---------|
| 15 | 259 Mo | 11:1 | ❌ Trop gros |
| 17 | 123 Mo | 23:1 | ✓ Excellente |
| 18 | 87 Mo | 32:1 | ✓ Très bonne |
| **20** | **53 Mo** | **53:1** | ✓ **Bonne** |
| 25 | 16 Mo | 175:1 | Acceptable |

### Configuration finale choisie

**global_quality 20** offre le meilleur équilibre :
- Ratio 53:1 (bien au-delà du minimum 20:1)
- Qualité visuelle bonne pour le montage
- Marge confortable pour les rushes plus complexes

---

## Configuration Finale Recommandée

### Paramètres validés

| Paramètre | Valeur | Justification |
|-----------|--------|---------------|
| Résolution | **1080p** | Aucun impact vitesse, meilleur confort |
| Profil | **Main10** | Préserve 10-bit, aucun impact vitesse |
| global_quality | **20** | Ratio 53:1, qualité bonne |
| GOP | **30** | Seek rapide, aucun impact vitesse |

### Commande GPU optimale

```bash
ffmpeg \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -hwaccel vaapi -hwaccel_device va -hwaccel_output_format vaapi \
  -i "<input>" \
  -vf "scale_vaapi=w=1920:h=1080:format=p010" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```

### Architecture Workers

```
┌─────────────────────────────────────────────────────────────────┐
│                    3 WORKERS EN PARALLÈLE                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  Worker GPU 1              Worker GPU 2              Worker CPU │
│  ────────────              ────────────              ────────── │
│  Pinning: 8-15             Pinning: 8-15             Pinning: 0-13│
│  HEVC/H264 8-bit           HEVC/H264 8-bit           H264 10-bit│
│  → hevc_vaapi              → hevc_vaapi              → libx264  │
│                                                                 │
│  Vitesse: ~3.76x           Vitesse: ~3.76x           Vitesse: ~1x│
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Règles d'assignation

| Codec source | Profil | Worker |
|--------------|--------|--------|
| HEVC (tous) | Tous | **GPU** |
| H264 8-bit | Main/High | **GPU** |
| H264 4:2:2 10-bit | High422 | **CPU** |

### Performances attendues

- **GPU seul** : 3.76x temps réel
- **2 GPU parallèle** : 5.74x temps réel
- **2 GPU + 1 CPU** : 3.88x (fichier CPU "gratuit")
- **15 To de rushes** : ~27 heures (vs 78h en CPU)

---

## Conclusions

### VAAPI vs QSV

Sur ce hardware Intel Iris Xe :
- **VAAPI est légèrement plus rapide** que QSV (3.76x vs 3.56x)
- **VAAPI est plus simple à configurer** (pas besoin du runtime oneVPL)
- **QSV a des problèmes de compatibilité** avec certaines versions de FFmpeg/libvpl

**Recommandation : Utiliser VAAPI comme profil par défaut.**

### Worker B2 vs FFmpeg_Malin

- **Performance identique** après installation des drivers
- **Worker B2 préférable** car intégré au workflow O-GMIT
- FFmpeg_Malin utile comme **référence/fallback**

### Drivers à installer dans le Worker B2

Pour activer l'accélération GPU dans le Dockerfile :
```dockerfile
RUN apt-get update && apt-get install -y \
    intel-media-va-driver \
    libmfx-gen1.2 \
    libvpl2 \
    vainfo \
    && rm -rf /var/lib/apt/lists/*
```

---

## Tests Comparatifs VAAPI vs QSV et All-Intra

### Contexte

Suite à l'analyse d'un document théorique sur l'optimisation des proxies, nous avons testé :
1. QSV avec paramètres optimisés (look_ahead, extra_hw_frames)
2. Mode All-Intra (GOP=1) recommandé pour scrubbing "ProRes-like"

### Résultats VAAPI vs QSV (avec décodage hardware)

| API | GOP | Vitesse | FPS | Taille | Observation |
|-----|-----|---------|-----|--------|-------------|
| **VAAPI** | 30 | **3.76x** | 188 | **53 Mo** | **Référence** |
| QSV full HW | 30 | 2.40x | 120 | 72 Mo | Paramètres identiques |
| VAAPI | 1 | 1.48x | 74 | ~1 Go | All-Intra |
| QSV | 1 | 1.45x | 73 | ~1 Go | All-Intra optimisé |

**Conclusion : VAAPI bat QSV sur tous les critères**, même avec pipeline QSV full hardware (hevc_qsv decode + encode) :
- **1.57x plus rapide** (3.76x vs 2.40x)
- **26% plus compact** (53 Mo vs 72 Mo)

### Impact du mode All-Intra (GOP=1)

| Configuration | Vitesse | Taille (112s) | Ratio compression |
|---------------|---------|---------------|-------------------|
| **VAAPI g30 q20** | **3.76x** | **53 Mo** | **53:1** |
| VAAPI g1 q20 | 1.48x | ~1 Go | 2.8:1 |
| QSV g1 q20 | 1.45x | ~1 Go | 2.8:1 |

### Analyse

1. **Le mode All-Intra est 2.5x plus lent** car le GPU doit encoder chaque frame indépendamment (pas de prédiction inter-frame)

2. **Les fichiers sont 20x plus gros** (~1 Go vs 53 Mo), dépassant largement la contrainte de ratio 1:20

3. **La théorie vs la pratique** : Le document théorique recommandait All-Intra pour un scrubbing "ProRes-like". Sur notre hardware Intel Iris Xe, le coût est prohibitif.

4. **GOP=30 est le bon compromis** : 1 keyframe/seconde offre un scrubbing suffisamment réactif sans sacrifier la performance

### Recommandation finale

Conserver la configuration **VAAPI avec GOP=30**, qui offre :
- Vitesse maximale (3.76x)
- Ratio de compression conforme (53:1)
- Scrubbing acceptable (keyframe chaque seconde)

---

## DÉCOUVERTE : Pipeline Hybride CPU Decode + GPU Encode

### Date : 2026-01-09

### Contexte de la découverte

Lors de tests pour évaluer l'impact des paramètres d'encodage sur le CPU, une confusion initiale a révélé une architecture alternative plus performante.

#### Confusion initiale : libx264 vs libx265

Les tests CPU du 08/01 utilisaient **libx264** (H.264) :
- `-c:v libx264 -preset ultrafast` → **1.30x**

Une tentative d'utiliser **libx265** (HEVC logiciel) pour avoir un format uniforme a donné :
- `-c:v libx265 -preset medium` → **0.21x** (très lent !)

**Explication :** libx265 est ~6x plus lent que libx264 car HEVC est beaucoup plus complexe à encoder en logiciel.

### La question clé

> "Est-il possible de faire CPU decode + GPU encode ?"

Oui ! Le GPU Intel peut **encoder** rapidement via `hevc_vaapi`, même si le **décodage** doit être fait en CPU (pour les sources H264 4:2:2 10-bit non supportées en décodage hardware).

### Test du pipeline hybride

```bash
ffmpeg -y \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -i "source.mp4" \
  -vf "scale=1920:1080,format=nv12,hwupload" \
  -c:v hevc_vaapi -profile:v main -global_quality 20 -g 30 \
  -c:a copy output.mp4
```

Le filtre `hwupload` transfère les frames décodées par le CPU vers la mémoire GPU pour l'encodage hardware.

### Résultats comparatifs

| Pipeline | Décodage | Encodage | Vitesse | Format sortie |
|----------|----------|----------|---------|---------------|
| **Full GPU** | VAAPI | hevc_vaapi | **3.76x** | HEVC |
| **Hybride** | CPU | hevc_vaapi | **1.10x** | HEVC ✓ |
| Full CPU (libx264) | CPU | libx264 | 1.30x | H264 |
| Full CPU (libx265) | CPU | libx265 | 0.21x | HEVC |

### Analyse

Le pipeline hybride est :
- **~3.4x plus lent que le full GPU** (le décodage CPU du 4K est le goulot)
- **Légèrement plus lent que libx264** (1.10x vs 1.30x)
- **MAIS** produit du **HEVC uniforme** (même format que les workers GPU)
- **ET** est **5x plus rapide que libx265** logiciel !

### Architecture finale validée

```
┌─────────────────────────────────────────────────────────────────────────┐
│              WORKERS B2 - ARCHITECTURE UNIFIÉE HEVC (VALIDÉE)           │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Worker GPU 1           Worker GPU 2           Worker HYBRIDE           │
│  ─────────────          ─────────────          ──────────────           │
│  HEVC/H264 8-bit        HEVC/H264 8-bit        H264 4:2:2 10-bit        │
│  ↓                      ↓                      ↓                        │
│  GPU decode             GPU decode             CPU decode               │
│  GPU encode             GPU encode             hwupload → GPU encode    │
│  ↓                      ↓                      ↓                        │
│  hevc_vaapi             hevc_vaapi             hevc_vaapi               │
│  1080p Main10           1080p Main10           720p Main10              │
│                                                                         │
│  Vitesse: ~3.76x        Vitesse: ~3.76x        Vitesse: ~1.12x          │
│                                                                         │
│  SORTIE: HEVC UNIFORME POUR TOUS LES WORKERS                            │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

**Décision 2026-01-09 :** Hybride en 720p pour les fichiers CPU (+18% de vitesse, temps réel garanti).

### Avantages de l'architecture unifiée

1. **Format uniforme** : Tous les proxies sont en HEVC, pas de mélange H264/HEVC
2. **Qualité cohérente** : Main10, q20, g30 pour tous (GPU en 1080p, Hybride en 720p)
3. **Temps réel garanti** : GPU 3.76x, Hybride 1.12x (toujours au-dessus de 1x)
4. **GPU toujours utilisé** : Même pour les sources "difficiles" via hwupload

### Commandes finales validées

#### Worker GPU (fichiers HEVC, H264 8-bit)

```bash
ffmpeg \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -hwaccel vaapi -hwaccel_device va -hwaccel_output_format vaapi \
  -i "<input>" \
  -vf "scale_vaapi=w=1920:h=1080:format=p010" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```
**Sortie : HEVC 1080p Main10 | Vitesse : 3.76x**

#### Worker HYBRIDE (fichiers H264 4:2:2 10-bit)

```bash
ffmpeg \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -i "<input_h264_422_10bit>" \
  -vf "scale=1280:720,format=p010le,hwupload" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```
**Sortie : HEVC 720p Main10 | Vitesse : 1.12x**

**Note :** Le format `p010le` préserve la profondeur 10-bit du source.

---

## Tests CPU Pinning Pipeline Hybride

### Date : 2026-01-09

### Objectif

Mesurer l'impact du CPU pinning sur le pipeline hybride 720p, pour déterminer si on peut limiter les cores utilisés et libérer des ressources pour les workers GPU.

### Configuration testée

Pipeline hybride 720p Main10 q20 g30 (configuration validée) avec différents pinning :
- **Tous cores (0-15)** : Référence sans restriction
- **Cores 0-11** : 12 threads (4 E-cores libres)
- **Cores 0-10** : 11 threads
- **P-cores + 2 E-cores (0-9)** : 10 threads
- **P-cores seuls (0-7)** : 8 threads

### Résultats

| Configuration | Cores utilisés | Vitesse | Variation | Temps réel ? | Cores libres |
|---------------|----------------|---------|-----------|--------------|--------------|
| **Tous cores** | 0-15 (16 threads) | **1.12x** | - | ✓ Oui | 0 |
| **Cores 0-11** | 12 threads | **1.01x** | -10% | **✓ Oui** | **4 (12-15)** |
| Cores 0-10 | 11 threads | 0.93x | -17% | ✗ Non | 5 |
| P-cores + 2 E | 0-9 (10 threads) | 0.84x | -25% | ✗ Non | 6 |
| P-cores seuls | 0-7 (8 threads) | 0.69x | -38% | ✗ Non | 8 |

### Analyse

Le pipeline hybride est **très gourmand en CPU** pour le décodage 4K :

1. **Les P-cores seuls ne suffisent pas** : 0.69x (38% sous le temps réel)
2. **Ajouter 2 E-cores améliore** mais reste insuffisant : 0.84x
3. **Le seuil minimal est 12 threads (cores 0-11)** pour atteindre le temps réel (1.01x)
4. **Marge de sécurité avec tous les cores** : 1.12x (+11%)

### Découverte : Configuration optimale avec pinning

**Avec les cores 0-11**, le worker hybride atteint le temps réel tout en libérant **4 E-cores (12-15)** pour les workers GPU.

### Impact sur la stratégie parallèle

| Stratégie | Workers GPU | Worker Hybride | Vitesse GPU | Vitesse Hybride |
|-----------|-------------|----------------|-------------|-----------------|
| Sans pinning | ~1.42x | 1.12x | Ralentis par hybride | OK |
| GPU sur E-cores (8-15) | ~2.66x | Conflits possibles | OK | Variable |
| **Hybride 0-11 + GPU 12-15** | ~2.5x (estimé) | **1.01x** | OK | **✓ OK** |
| Séparation stricte (0-7 / 8-15) | ~2.66x | **0.69x** | OK | **Sous temps réel** |

### Recommandation

**Option C : Pinning optimal (RECOMMANDÉ)**
- Pinner worker hybride sur cores 0-11 (12 threads)
- Pinner workers GPU sur cores 12-15 (4 E-cores)
- Hybride à 1.01x (temps réel garanti)
- GPU légèrement ralentis mais fonctionnels

**Option A : Hybride prioritaire (marge de sécurité)**
- Ne pas pinner le worker hybride (tous cores disponibles)
- Pinner les GPU sur E-cores (8-15) quand même
- Hybride à 1.12x (+11% de marge)

**Option B : GPU prioritaire (hybride hors temps réel)**
- Pinner hybride sur P-cores (0-7)
- Pinner GPU sur E-cores (8-15)
- Hybride à 0.69x (acceptable si peu de fichiers H264 10-bit)

### Test Réaliste : 5 Fichiers avec Pinning Optimisé

**Configuration testée :**
- 2 workers GPU sur cores 12-15 (4 E-cores)
- 1 worker hybride sur cores 0-11 (12 threads)
- 5 fichiers : 4 GPU (2 par worker, séquentiels) + 1 hybride

**Résultats :**

| Worker | Fichiers | Pinning | Vitesse fichier 1 | Vitesse fichier 2 |
|--------|----------|---------|-------------------|-------------------|
| GPU 1 | 1 → 2 | 12-15 | 1.71x | 1.42x |
| GPU 2 | 3 → 4 | 12-15 | 1.71x | 1.42x |
| Hybride | 5 | 0-11 | 0.92x | - |

**Métriques globales :**

| Métrique | Valeur |
|----------|--------|
| Temps total | **146s** |
| Vidéo traitée | 560s (5 × 112s) |
| Débit global | **3.84x** |

**Comparaison avec configuration précédente (GPU 8-15, CPU 0-13) :**

| Métrique | Ancienne config | Nouvelle config | Diff |
|----------|-----------------|-----------------|------|
| Temps total | 144s | 146s | +1% |
| Débit global | 3.88x | 3.84x | -1% |
| Cores libres système | 2 (14-15) | **4 (12-15 partagés)** | +2 |

**Observation :** Le worker hybride passe de 1.01x (isolé) à 0.92x en parallèle, à cause du partage GPU pour l'encodage. Impact négligeable sur le débit global.

### Décision Finale

**Configuration validée : Option C - Pinning Optimisé**

Le trade-off est accepté :
- Légère perte de débit (-1%) : 3.84x vs 3.88x
- **Gain en ressources CPU** : cores libérés pour autres applications Unraid
- Hybride légèrement sous temps réel (0.92x) mais impact minimal

**Commandes avec pinning final :**

```bash
# Worker GPU (cores 12-15)
docker exec <container> taskset -c 12-15 ffmpeg \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -hwaccel vaapi -hwaccel_device va -hwaccel_output_format vaapi \
  -i "<input>" \
  -vf "scale_vaapi=w=1920:h=1080:format=p010" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"

# Worker HYBRIDE (cores 0-11)
docker exec <container> taskset -c 0-11 ffmpeg \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -i "<input_h264_422_10bit>" \
  -vf "scale=1280:720,format=p010le,hwupload" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```

---

## Tests Comparatifs Complets : Impact des Paramètres

### Date : 2026-01-09

### Objectif

Mesurer l'impact des paramètres d'encodage (résolution, profil, qualité, GOP) sur les 3 pipelines :
1. **Full GPU** : VAAPI decode + VAAPI encode
2. **Hybride** : CPU decode + GPU encode (hwupload)
3. **Full CPU** : CPU decode + libx264 encode

### Fichier de test

Même fichier que les benchmarks précédents : A0137.MP4 (HEVC 4K 4:2:2 10-bit, 112s, 2.8 Go)

### Résultats complets (15 tests)

#### Full GPU (VAAPI decode + VAAPI encode)

| # | Configuration | Vitesse | Variation |
|---|---------------|---------|-----------|
| 1 | **Réf: 1080p Main10 q20 g30** | **3.76x** | - |
| 2 | Main (8-bit) au lieu de Main10 | 3.77x | +0.3% |
| 3 | 720p au lieu de 1080p | 3.75x | -0.3% |
| 4 | q30 au lieu de q20 | 3.76x | 0% |
| 5 | g60 au lieu de g30 | 3.76x | 0% |

**Conclusion Full GPU : Aucun paramètre n'impacte la vitesse.** Le GPU encode à ~3.76x constant.

#### Hybride (CPU decode + GPU encode via hwupload)

| # | Configuration | Vitesse | Variation |
|---|---------------|---------|-----------|
| 6 | **Réf: 1080p Main10 q20 g30** | **0.95x** | - |
| 7 | Main (8-bit) au lieu de Main10 | 0.98x | +3% |
| 8 | **720p au lieu de 1080p** | **1.12x** | **+18%** |
| 9 | q30 au lieu de q20 | 0.94x | -1% |
| 10 | g60 au lieu de g30 | 0.97x | +2% |

**Conclusion Hybride : La résolution impacte fortement la vitesse (+18% en 720p).** Le goulot est le décodage CPU + scale.

#### Full CPU (libx264 preset medium)

| # | Configuration | Vitesse | Variation |
|---|---------------|---------|-----------|
| 11 | **Réf: 1080p crf20 g30** | **0.78x** | - |
| 12 | **720p au lieu de 1080p** | **1.04x** | **+33%** |
| 13 | crf30 au lieu de crf20 | 0.93x | +19% |
| 14 | g60 au lieu de g30 | 0.81x | +4% |

**Note :** libx264 (H264) est nativement 8-bit. Pas de test Main10.

**Conclusion Full CPU : Résolution et qualité impactent significativement la vitesse.**

### Tableau récapitulatif

| Pipeline | Réf 1080p | 720p | Gain 720p | Format sortie |
|----------|-----------|------|-----------|---------------|
| **Full GPU** | 3.76x | 3.75x | 0% | HEVC |
| **Hybride** | 0.95x | 1.12x | **+18%** | HEVC |
| **Full CPU** | 0.78x | 1.04x | **+33%** | H264 |

### Analyse

1. **Full GPU** : Les paramètres n'ont aucun impact. On peut choisir la **meilleure qualité** (1080p, Main10, q20, g30) sans pénalité de vitesse.

2. **Hybride** : Le décodage CPU du 4K est le goulot d'étranglement. Réduire la résolution de sortie (720p) accélère le pipeline de 18%.

3. **Full CPU** : Double goulot (décodage + encodage CPU). La résolution et la qualité ont un impact significatif.

### Recommandations par cas d'usage

#### Fichiers GPU (HEVC, H264 8-bit) → Full GPU

```bash
# Qualité maximale, vitesse maximale
ffmpeg -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -hwaccel vaapi -hwaccel_device va -hwaccel_output_format vaapi \
  -i "<input>" \
  -vf "scale_vaapi=w=1920:h=1080:format=p010" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```
**Vitesse : 3.76x | Format : HEVC 10-bit**

#### Fichiers CPU (H264 4:2:2 10-bit) → Hybride 720p

```bash
# Compromis vitesse/qualité optimal
ffmpeg -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -i "<input>" \
  -vf "scale=1280:720,format=p010le,hwupload" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```
**Vitesse : 1.12x | Format : HEVC 10-bit (uniforme)**

#### Alternative : Hybride 1080p (qualité max, sous temps réel)

```bash
# Si qualité prioritaire sur vitesse
ffmpeg -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -i "<input>" \
  -vf "scale=1920:1080,format=p010le,hwupload" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```
**Vitesse : 0.95x | Format : HEVC 10-bit**

---

## Prochaines Étapes

### Tests réalisés ✓

1. ✓ **Paramètres VAAPI** - global_quality (15-35), GOP (30-600)
2. ✓ **Résolutions GPU** - 480p, 720p, 1080p (aucun impact vitesse)
3. ✓ **Profils HEVC** - Main vs Main10 (aucun impact vitesse)
4. ✓ **Parallélisme** - 1/2/3 workers, saturation à 2 GPU
5. ✓ **CPU Pinning** - E-cores pour GPU, amélioration +87%
6. ✓ **Pipeline Hybride** - CPU decode + GPU encode découvert
7. ✓ **Impact paramètres Hybride** - Résolution +18% en 720p
8. ✓ **Impact paramètres Full CPU** - Résolution +33%, qualité +19%

### Prochaines étapes

1. **Tests avec vraies sources H264 10-bit**
   - [ ] Benchmark avec fichiers XAVC (H264 4:2:2 10-bit)
   - [ ] Comparer vitesse décodage H264 10-bit vs HEVC 10-bit

2. **Test parallélisme hybride**
   - [ ] 2 GPU + 1 hybride simultanés
   - [ ] Impact CPU pinning sur worker hybride

3. **Optimisations supplémentaires**
   - [ ] `-movflags +faststart+write_colr` : impact seek
   - [ ] Métadonnées couleur (color_primaries, color_trc) pour S-Log3

4. **Intégration Worker B2**
   - Mettre à jour le Dockerfile avec drivers Intel
   - Implémenter la stratégie 2 GPU + 1 hybride
   - Ajouter la détection automatique codec source

---

## Commandes Utiles

### Vérifier VAAPI
```bash
docker exec <container> vainfo
```

### Surveiller le GPU pendant encodage
```bash
intel_gpu_top -s 500
cat /sys/class/drm/card0/gt/gt0/rps_cur_freq_mhz
```

### Lister les encodeurs disponibles
```bash
ffmpeg -encoders 2>&1 | grep -E "vaapi|qsv"
```

### Test rapide VAAPI
```bash
ffmpeg -v verbose \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -hwaccel vaapi -hwaccel_device va -hwaccel_output_format vaapi \
  -i input.mp4 \
  -vf "scale_vaapi=w=1280:h=720:format=nv12" \
  -c:v hevc_vaapi -t 10 -f null -
```

---

## Historique des modifications

## Tests Comparatifs Multi-Codecs

### Date : 2026-01-09

### Objectif

Comparer les performances d'encodage entre différents codecs sources pour valider la stratégie de classification GPU vs HYBRID du Worker v4.0.

### Fichiers de test

Tous les fichiers sont dérivés du même rush source (A0137.MP4, 112.8s, 4K 50fps) :

| Fichier | Codec | Pixel Format | Taille | Bitrate |
|---------|-------|--------------|--------|---------|
| A0137_original.MP4 | HEVC | yuv422p10le | 2.8 GB | ~200 Mbps |
| A0137_hevc_422_10bit.mp4 | HEVC | yuv422p10le | 2.8 GB | ~200 Mbps |
| A0137_hevc_420_10bit.mp4 | HEVC | yuv420p10le | 99 MB | ~7 Mbps |
| A0137_h264_420_8bit.mp4 | H264 | yuv420p | 138 MB | ~10 Mbps |
| A0137_h264_422_10bit.mp4 | H264 | yuv420p10le | 139 MB | ~10 Mbps |
| A0137_ProRes_422_10bit.mov | ProRes | yuv422p10le | 12 GB | ~850 Mbps |

### Résultats benchmark individuels

| # | Fichier | Pipeline | Vitesse | FPS | Observation |
|---|---------|----------|---------|-----|-------------|
| 1 | HEVC 4:2:2 10bit (original) | GPU_FULL | **3.75x** | 187 | Référence rushes FX6 |
| 2 | HEVC 4:2:0 10bit | GPU_FULL | **7.06x** | 353 | 2x plus rapide (chroma 4:2:0) |
| 3 | H264 4:2:0 8bit | GPU_FULL | **4.28x** | 214 | Décodage H264 HW efficace |
| 4 | H264 10bit | HYBRID | **4.0x** | 200 | Bitrate faible = décode rapide |
| 5 | ProRes 4:2:2 10bit | HYBRID | **1.83x** | 91 | Bitrate très élevé (850 Mbps) |
| 6 | HEVC 4:2:2 10bit (copie) | GPU_FULL | **3.73x** | 187 | Cohérent avec original |

### Analyse des résultats

#### Impact du chroma subsampling

| Chroma | Codec | Vitesse | Différence |
|--------|-------|---------|------------|
| 4:2:2 | HEVC | 3.75x | Référence |
| 4:2:0 | HEVC | 7.06x | **+88%** |

**Conclusion :** Le format 4:2:0 est presque 2x plus rapide à décoder/encoder que 4:2:2. Cela s'explique par 33% de données en moins pour les plans de chrominance.

#### Impact du bitrate sur HYBRID

| Fichier | Bitrate | Vitesse HYBRID |
|---------|---------|----------------|
| H264 10bit (test) | ~10 Mbps | **4.0x** |
| ProRes 4:2:2 | ~850 Mbps | **1.83x** |
| HEVC original (ref) | ~200 Mbps | ~2.5x (estimé) |

**Conclusion :** Le bitrate source impacte fortement la vitesse du pipeline HYBRID car le décodage CPU est le goulot d'étranglement. Les fichiers camera réels (FX3, Ronin4D) à ~100-200 Mbps tournent à ~2.5x en HYBRID.

#### Classification validée pour Worker v4.0

| Codec source | Profil | Pipeline | Justification |
|--------------|--------|----------|---------------|
| HEVC (tous) | Tous | **GPU_FULL** | VAAPI supporte HEVC 8/10bit 4:2:0/4:2:2 |
| H264 8-bit | Main/High | **GPU_FULL** | VAAPI supporte H264 8bit |
| H264 10-bit | High10 | **HYBRID** | VAAPI ne supporte pas H264 10bit |
| ProRes | Tous | **HYBRID** | Pas de décodeur VAAPI ProRes |

---

## Tests de Parallélisation Multi-Codecs

### Date : 2026-01-09

### Objectif

Mesurer l'impact de la parallélisation sur les performances avec différentes combinaisons de pipelines GPU et HYBRID, en utilisant le pinning CPU optimal (GPU: cores 12-15, HYBRID: cores 0-11).

### Test 1 : 2 GPU_FULL en parallèle

| Worker | Fichier | Vitesse | Solo | Perte |
|--------|---------|---------|------|-------|
| GPU 1 | original (HEVC 4:2:2) | **2.47x** | 3.75x | -34% |
| GPU 2 | hevc_422_10bit | **2.47x** | 3.73x | -34% |

**Observation :** Le GPU sature avec 2 workers. La bande passante est partagée équitablement.

### Test 2 : 1 GPU_FULL + 1 HYBRID en parallèle

| Worker | Fichier | Pinning | Vitesse | Solo | Perte |
|--------|---------|---------|---------|------|-------|
| GPU | original | 12-15 | **3.45x** | 3.75x | -8% |
| HYBRID | H264 10bit | 0-11 | **2.8x** | 4.0x | -30% |

**Observation :** Avec pinning correct, le GPU est peu impacté. L'HYBRID perd plus car il partage l'encodeur GPU.

### Test 3 : 2 HYBRID en parallèle

| Worker | Fichier | Pinning | Vitesse | Solo | Perte |
|--------|---------|---------|---------|------|-------|
| HYBRID 1 | H264 10bit | 0-5 | **1.71x** | 4.0x | -57% |
| HYBRID 2 | ProRes | 6-11 | **0.935x** | 1.83x | -49% |

**⚠️ CRITIQUE : 2 HYBRID en parallèle = CONTRE-PRODUCTIF**
- Le ProRes passe sous le temps réel (0.935x)
- Double compétition : CPU decode ET GPU encode
- **Recommandation : JAMAIS 2 HYBRID simultanés**

### Test 4 : 2 GPU_FULL + 1 HYBRID en parallèle

| Worker | Fichier | Vitesse | Solo | Perte |
|--------|---------|---------|------|-------|
| GPU 1 | original | **2.38x** | 3.75x | -37% |
| GPU 2 | hevc_422 | **2.02x** | 3.73x | -46% |
| HYBRID | H264 10bit | **2.02x** | 4.0x | -50% |

**Observation :** Les 3 workers partagent l'encodeur GPU. Ralentissement global mais débit cumulé acceptable.

### Test 5 : Simulation Production (6 fichiers / 3 workers)

**Distribution :**
- Worker 1 (HYBRID, cores 0-11) : H264 10bit → ProRes (séquentiels)
- Worker 2 (GPU, cores 12-15) : original → hevc_420_10bit (séquentiels)
- Worker 3 (GPU, cores 12-15) : hevc_422_10bit → h264_420_8bit (séquentiels)

**Timeline :**
```
00:00  START: 3 workers démarrent en parallèle
00:47  W1 termine H264, commence ProRes
01:09  W2, W3 terminent leur 1er fichier, commencent le 2ème
02:29  W1 termine ProRes
02:39  W2 termine hevc_420
02:44  W3 termine h264_8bit → FIN
```

**Résultats détaillés :**

| Worker | Fichier | Vitesse | Solo | Perte |
|--------|---------|---------|------|-------|
| W1 | H264 10bit (HYBRID) | **2.41x** | 4.0x | -40% |
| W1 | ProRes (HYBRID) | **1.13x** | 1.83x | -38% |
| W2 | original (GPU) | **1.65x** | 3.75x | -56% |
| W2 | hevc_420 (GPU) | **1.25x** | 7.06x | -82% |
| W3 | hevc_422 (GPU) | **1.65x** | 3.73x | -56% |
| W3 | h264_8bit (GPU) | ~1.2x | 4.28x | -72% |

**Métriques globales :**

| Métrique | Valeur |
|----------|--------|
| Temps total | **164s** (2m44s) |
| Vidéo traitée | 676.8s (6 × 112.8s) |
| Débit global | **4.13x** |
| Temps séquentiel (estimé) | 192s |
| Gain parallèle | **+17%** |

### Conclusions des tests de parallélisation

1. **L'encodeur GPU est le goulot d'étranglement principal**
   - Même les fichiers "rapides" (HEVC 4:2:0 à 7x solo) tombent à 1.25x avec 3 workers
   - Le décodeur (GPU ou CPU) n'est pas limitant

2. **Configuration optimale : 2 GPU + 1 HYBRID max**
   - 2 GPU parallèles : efficace, perte de -34% chacun
   - 1 HYBRID en plus : acceptable, perte totale ~50%
   - 2+ HYBRID simultanés : CONTRE-PRODUCTIF

3. **Pinning CPU essentiel**
   - GPU sur E-cores (12-15) : libère P-cores pour HYBRID
   - HYBRID sur cores 0-11 : assure décodage CPU suffisant

4. **Gain de parallélisation modeste (+17%)**
   - La saturation GPU limite les gains
   - Utile surtout pour traiter fichiers HYBRID "gratuitement" en parallèle des GPU

---

## Estimation Performance Production Continue

### Date : 2026-01-09

### Objectif

Estimer la performance moyenne attendue lors d'une nuit de production avec les 3 workers saturés en permanence (centaines de tâches).

### Test réel analysé (3 tâches importées)

| Tâche | Worker | Source | Fichiers | Rushes | Encodage | Pipeline |
|-------|--------|--------|----------|--------|----------|----------|
| 40 | W3 | FX6 (HEVC) | 22 | 6.7 min | 2m09s | GPU_FULL |
| 37 | W1 | Ronin4D (ProRes+H264) | 2 | 59.7 min | 24m01s | HYBRID |
| 38 | W1 | FX3 (H264 10bit) | 2 | 59.8 min | 24m46s | HYBRID |

**Résultat réel :**
- Temps total : **48m53s**
- Rushes traités : **126.2 min** (~2h06)
- Performance : **2.58x**

**Problème identifié :** Le GPU n'a travaillé que sur 1 tâche rapide (5% des rushes), puis les 2 workers GPU sont restés inactifs pendant que le worker HYBRID traitait 95% des rushes seul.

### Contrainte clé : JAMAIS 2 HYBRID simultanés

Le test 3 a démontré que 2 HYBRID en parallèle fait passer le ProRes sous le temps réel (0.935x). La règle est donc :

**Configuration optimale : 2 GPU + 1 HYBRID max en parallèle**

### Débits mesurés par configuration

| Configuration | Débit W1 | Débit W2 | Débit W3 | **Total** |
|---------------|----------|----------|----------|-----------|
| 1 GPU seul | 3.75x | - | - | 3.75x |
| 2 GPU parallèle | 2.47x | 2.47x | - | 4.94x |
| 1 GPU + 1 HYBRID | 3.45x | - | 2.8x | 6.25x |
| **2 GPU + 1 HYBRID** | 2.38x | 2.02x | 2.02x | **6.42x** |
| 1 HYBRID seul | - | - | 2.45x | 2.45x |

### Modèle de calcul

La performance dépend du **mix GPU/HYBRID** des fichiers sources :

```
Phase 1 : Tous les workers actifs (GPU + HYBRID en parallèle)
├─ GPU workers : débit combiné 4.4x (2.38 + 2.02)
├─ HYBRID worker : débit 2.02x
└─ Durée : jusqu'à épuisement des fichiers GPU

Phase 2 : HYBRID seul (GPU workers inactifs)
├─ HYBRID worker : débit 2.45x (solo)
└─ Durée : traitement des fichiers HYBRID restants
```

**Formule :**
```
Soit X = durée totale des rushes
     G = proportion GPU (ex: 0.05 pour 5%)
     H = proportion HYBRID (ex: 0.95 pour 95%)

Phase 1 durée = G × X / 4.4
HYBRID traité en Phase 1 = 2.02 × (G × X / 4.4)
HYBRID restant = H × X - HYBRID traité en Phase 1

Phase 2 durée = HYBRID restant / 2.45

Temps total = Phase 1 + Phase 2
Performance = X / Temps total
```

### Performance estimée selon le mix

| Mix GPU/HYBRID | Exemple parc caméra | Performance |
|----------------|---------------------|-------------|
| 5% / 95% | FX6 minoritaire, FX3+Ronin4D dominant | **~2.6x** |
| 20% / 80% | FX6 occasionnel | **~3.0x** |
| 33% / 67% | Mix équilibré 3 caméras | **~3.5x** |
| 50% / 50% | Moitié HEVC, moitié H264/ProRes | **~4.5x** |
| 80% / 20% | FX6 dominant | **~5.5x** |
| 100% / 0% | Que du HEVC (FX6 uniquement) | **~6.4x** |

### Calcul détaillé : Mix 5%/95% (cas actuel)

```
Rushes totaux : X = 100 min
GPU : 5 min | HYBRID : 95 min

Phase 1 (3 workers actifs) :
├─ Durée = 5 / 4.4 = 1.14 min
├─ GPU traité : 5 min ✓
└─ HYBRID traité : 2.02 × 1.14 = 2.3 min

Phase 2 (HYBRID seul) :
├─ HYBRID restant : 95 - 2.3 = 92.7 min
└─ Durée = 92.7 / 2.45 = 37.8 min

Temps total = 1.14 + 37.8 = 38.9 min
Performance = 100 / 38.9 = 2.57x ≈ 2.6x
```

### Calcul détaillé : Mix 50%/50% (équilibré)

```
Rushes totaux : X = 100 min
GPU : 50 min | HYBRID : 50 min

Phase 1 (3 workers actifs) :
├─ Durée = 50 / 4.4 = 11.4 min
├─ GPU traité : 50 min ✓
└─ HYBRID traité : 2.02 × 11.4 = 23 min

Phase 2 (HYBRID seul) :
├─ HYBRID restant : 50 - 23 = 27 min
└─ Durée = 27 / 2.45 = 11 min

Temps total = 11.4 + 11 = 22.4 min
Performance = 100 / 22.4 = 4.46x ≈ 4.5x
```

### Projection nuit de production

| Rushes à traiter | Mix 5%/95% | Mix 33%/67% | Mix 50%/50% |
|------------------|------------|-------------|-------------|
| | (~2.6x) | (~3.5x) | (~4.5x) |
| 5h de rushes | **1h55** | **1h25** | **1h07** |
| 10h de rushes | **3h50** | **2h50** | **2h15** |
| 15h de rushes | **5h45** | **4h15** | **3h20** |
| 20h de rushes | **7h40** | **5h40** | **4h30** |

### Classification des caméras

| Caméra | Codec typique | Pipeline | Impact |
|--------|---------------|----------|--------|
| **Sony FX6** | HEVC (XAVC HS) | GPU_FULL | ✅ Optimal (3.75x) |
| **Sony FX3** | H264 10bit (XAVC S-I) | HYBRID | ⚠️ Fallback (2.45x) |
| **DJI Ronin 4D** | ProRes / H264 | HYBRID | ⚠️ Fallback (1.83-2.45x) |
| **RED** | HEVC (proxy) | GPU_FULL | ✅ Optimal |
| **Canon C70** | HEVC (XF-HEVC) | GPU_FULL | ✅ Optimal |

### Recommandations pour améliorer les performances

1. **Privilégier les caméras HEVC** (FX6, RED, Canon) → GPU_FULL à 3.75x
2. **Éviter le ProRes** sur Ronin 4D si possible (HEVC disponible ?)
3. **FX3 en XAVC HS (HEVC)** au lieu de XAVC S-I (H264) si la caméra le supporte
4. **Planifier les tâches** : grouper les HEVC ensemble pour maximiser le parallélisme GPU

### Conclusion

Pour le parc caméra actuel (FX6 + FX3 + Ronin4D avec mix 5%/95%) :

**Performance réaliste attendue : 2.5-3x temps réel**

Soit pour une nuit de 15h de rushes : **~5-6 heures de traitement**

---

| Date | Modification |
|------|--------------|
| 2026-01-08 | Création du document - Benchmark initial |
| 2026-01-08 | Ajout tests parallélisme multi-workers |
| 2026-01-08 | Test 2 CPU parallèle - découverte contre-productivité |
| 2026-01-08 | Simulation stratégie optimale pour batch mixte |
| 2026-01-08 | Tests CPU pinning P-cores/E-cores - amélioration +87% GPU |
| 2026-01-08 | Test réaliste 5 fichiers (2 GPU séq. + 1 CPU) - débit 3.88x |
| 2026-01-08 | Tests global_quality et GOP - aucun impact vitesse |
| 2026-01-08 | Tests résolution (480p/720p/1080p) - aucun impact vitesse |
| 2026-01-08 | Tests profil HEVC Main vs Main10 - aucun impact vitesse |
| 2026-01-08 | Optimisation global_quality pour ratio 1:20 - q20 retenu |
| 2026-01-08 | **Configuration finale validée : 1080p, Main10, q20, g30** |
| 2026-01-08 | Tests All-Intra (g1) - 2.5x plus lent, 20x plus gros, non retenu |
| 2026-01-08 | Test final QSV full HW vs VAAPI (g30 q20) - **VAAPI 1.57x plus rapide, 26% plus compact** |
| 2026-01-09 | Clarification libx264 vs libx265 - libx265 ~6x plus lent (0.21x vs 1.30x) |
| 2026-01-09 | **DÉCOUVERTE : Pipeline hybride CPU decode + GPU encode = 1.10x avec HEVC uniforme** |
| 2026-01-09 | Nouvelle architecture proposée : 2 GPU + 1 hybride, sortie HEVC pour tous |
| 2026-01-09 | **Tests comparatifs complets (15 tests) : Full GPU, Hybride, Full CPU** |
| 2026-01-09 | Full GPU : Aucun impact des paramètres, vitesse constante 3.76x |
| 2026-01-09 | Hybride : Résolution impacte +18% (720p vs 1080p), autres paramètres ~0% |
| 2026-01-09 | Full CPU : Résolution +33%, qualité +19%, GOP ~0% |
| 2026-01-09 | Recommandation Hybride : 720p pour vitesse >1x, 1080p si qualité prioritaire |
| 2026-01-09 | **DÉCISION FINALE : Hybride 720p validé** (+18% vitesse, format HEVC uniforme) |
| 2026-01-09 | Tests CPU pinning pipeline hybride - recherche seuil minimal |
| 2026-01-09 | **DÉCOUVERTE : Cores 0-11 (12 threads) = 1.01x temps réel, libère 4 E-cores** |
| 2026-01-09 | Cores 0-10 = 0.93x (sous temps réel), seuil confirmé à 12 threads |
| 2026-01-09 | Nouvelle stratégie Option C : Hybride 0-11 + GPU 12-15 (recommandée) |
| 2026-01-09 | Test réaliste 5 fichiers avec pinning optimisé : 146s, 3.84x |
| 2026-01-09 | **DÉCISION FINALE : Pinning validé** (GPU 12-15, Hybride 0-11) - trade-off accepté |
| 2026-01-09 | Tests multi-codecs : HEVC 4:2:0 2x plus rapide, impact bitrate sur HYBRID |
| 2026-01-09 | Tests parallélisation multi-codecs avec 6 fichiers de test |
| 2026-01-09 | **DÉCOUVERTE : 2 HYBRID simultanés = CONTRE-PRODUCTIF (ProRes <1x)** |
| 2026-01-09 | Simulation production 6 fichiers / 3 workers : débit global 4.13x |
| 2026-01-09 | **CONCLUSION : Encodeur GPU est le goulot, pas le décodeur** |

---

*Document généré dans le cadre du projet O-GMIT - Brique B2 Prep*
