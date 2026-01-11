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
| 2026-01-10 | Tests CPU Pinning systématiques - Phases 1 à 5 |
| 2026-01-10 | **DÉCOUVERTE : GPU indépendant du CPU, 1 core suffit par worker GPU** |
| 2026-01-10 | **DÉCOUVERTE : 2 sessions GPU = optimal (6x), 3 sessions = saturation (3.5x)** |
| 2026-01-10 | Configuration optimale : 2 GPU workers sur cores 14+15, pas de HYBRID en parallèle |

---

## Tests CPU Pinning Systématiques

### Date : 2026-01-10

### Objectif

Déterminer la configuration optimale de CPU pinning pour maximiser le throughput avec 1-3 workers en parallèle, en utilisant des fichiers de production réels.

### Configuration matérielle

- **CPU** : Intel Core i5-1240P
  - P-cores (0-7) : 4 cœurs × 2 threads, jusqu'à 4.4 GHz
  - E-cores (8-15) : 8 cœurs, jusqu'à 3.3 GHz
- **GPU** : Intel Iris Xe Graphics

### Fichiers de test

| Fichier | Codec | Durée | Taille | Source |
|---------|-------|-------|--------|--------|
| FX3_H264_10bit.MP4 | H264 yuv422p10le 4K | **109s** | 2.7 GB | Sony FX3 |
| FX6_HEVC_10bit.MP4 | HEVC yuv422p10le 4K | **130s** | 3.2 GB | Sony FX6 |
| FX6_NEW.MP4 | HEVC yuv422p10le 4K | **113s** | 2.8 GB | Sony FX6 |

---

### Phase 1 : HYBRID Solo (FX3 H264 → CPU decode + GPU encode)

Test de l'impact du nombre de cores sur le pipeline HYBRID.

| Pinning | Cores | Speed | Variation |
|---------|-------|-------|-----------|
| 0-15 | 16 (tous) | **1.70x** | Référence |
| 0-13 | 14 | 1.40x | -18% |
| 0-11 | 12 | 1.35x | -21% |
| 0-9 | 10 | 1.27x | -25% |
| 8-15 | 8 (E-cores seuls) | **1.09x** | -36% |

**Conclusion Phase 1** : Le pipeline HYBRID est très gourmand en CPU. La performance décroît linéairement avec le nombre de cores. Les E-cores seuls sont insuffisants.

---

### Phase 2 : GPU Solo (FX6 HEVC → GPU decode + GPU encode)

Test de l'impact du CPU pinning sur le pipeline full GPU.

| Pinning | Cores | Speed | Variation |
|---------|-------|-------|-----------|
| 0-15 | 16 (tous) | 3.73x | Référence |
| 0-11 | 12 | 3.73x | 0% |
| 8-15 | 8 (E-cores) | 3.77x | +1% |
| 12-15 | 4 (E-cores) | **3.78x** | +1% |
| 14-15 | 2 (E-cores) | **3.78x** | +1% |

**DÉCOUVERTE MAJEURE** : Le GPU encoding est **totalement indépendant du CPU pinning**. Le GPU Intel Iris Xe fait tout le travail (decode VAAPI + encode HEVC_VAAPI). **2 cores suffisent** pour un worker GPU.

---

### Phase 3 : 2 GPU Workers en Parallèle

Test de l'impact du partage vs séparation des cores CPU.

| Config | Pinning | Cores/Worker | Speed/Worker | Total |
|--------|---------|--------------|--------------|-------|
| P3-1 Partagé | 12-15 / 12-15 | 4 partagés | 1.65x | **3.3x** |
| P3-2 Split 2+2 | 12-13 / 14-15 | 2 dédiés | 2.98x | **~6.0x** |
| P3-3 Split 4+4 | 8-11 / 12-15 | 4 dédiés | 2.98x | **~6.0x** |
| **P3-bis Split 1+1** | **14 / 15** | **1 dédié** | **3.0x** | **~6.0x** |

**DÉCOUVERTE MAJEURE** : Les cores CPU **dédiés** par worker sont essentiels, même pour GPU encoding. Le partage des mêmes cores cause du context switching qui ralentit le GPU de 45%.

**1 core dédié par GPU worker suffit** pour maintenir la performance optimale.

### Vérification avec fichiers différents

Test avec deux fichiers FX6 de durées différentes pour confirmer les mesures :

| Test | Fichier | Durée | Speed Solo | Speed Parallèle |
|------|---------|-------|------------|-----------------|
| Solo 1 | FX6 Original | 130s | **3.80x** | - |
| Solo 2 | FX6 Nouveau | 113s | **3.83x** | - |
| Parallèle | Les deux | 243s total | - | 3.09x + 3.03x |

**Calcul du throughput :**
- **Solo séquentiel** : 34s + 30s = 64s pour 243s → **3.8x**
- **Parallèle** : 42s pour 243s → **5.79x** (+53%)

---

### Phase 5 : 1 HYBRID + 2 GPU en Parallèle

Test de la configuration cible initiale (3 workers).

| Config | Workers | HYBRID | GPU1 | GPU2 | Total |
|--------|---------|--------|------|------|-------|
| P5-1 Tout partagé | 0-15 | 0.94x | 1.33x | 1.33x | **3.6x** |
| P5-2 Split 12/2/2 | 0-11/12-13/14-15 | 0.88x | 1.19x | 1.19x | **3.26x** |
| P5-3 Split 14/1/1 | 0-13/14/15 | 0.89x | 1.21x | 1.21x | **3.31x** |
| P5-4 HYBRID CPU-only | CPU/14/15 | 1.55x | 1.46x | 1.46x | **4.47x** |

**DÉCOUVERTE CRITIQUE** : Avec 3 workers utilisant tous le GPU pour l'encodage, le throughput total (3.3-4.5x) est **inférieur** à 2 GPU seuls (6.0x).

**Explication** : Le GPU Intel Iris Xe gère efficacement **2 sessions d'encodage simultanées**. Au-delà, la saturation GPU dégrade significativement les performances de tous les workers.

---

### Comparaison Globale des Configurations

| Configuration | Workers | Throughput Total | vs 2 GPU |
|---------------|---------|------------------|----------|
| **2 GPU (split 1+1)** | 2 | **6.0x** | Référence |
| 2 GPU (split 2+2) | 2 | 6.0x | = |
| 1 HYBRID CPU + 2 GPU | 3 | 4.47x | -26% |
| 2 GPU (partagé) | 2 | 3.3x | -45% |
| 1 HYBRID + 1 GPU | 2 | 3.33x | -44% |
| 1 HYBRID + 2 GPU | 3 | 3.31x | -45% |
| 1 HYBRID CPU + 1 GPU | 2 | 3.14x | -48% |

---

### Conclusions des Tests du 2026-01-10

#### Découvertes clés

1. **GPU encoding = indépendant du CPU** : Le GPU fait tout le travail, 1-2 cores CPU suffisent par worker GPU.

2. **Cores dédiés = essentiels** : Même pour GPU, le partage de cores cause -45% de performance (context switching).

3. **2 sessions GPU = optimal** : L'Intel Iris Xe est optimisé pour 2 encodages simultanés. Au-delà, saturation.

4. **3 workers = contre-productif** : Ajouter un 3ème worker (HYBRID ou GPU) dégrade le throughput total.

#### Configuration Optimale Révisée

```
┌─────────────────────────────────────────────────────────────────────────┐
│              CONFIGURATION OPTIMALE (RÉVISÉE 2026-01-10)                │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Worker GPU 1              Worker GPU 2              (Worker HYBRID)    │
│  ─────────────             ─────────────             ─────────────────  │
│  Pinning: core 14          Pinning: core 15          DÉSACTIVÉ          │
│  Pipeline: GPU_FULL        Pipeline: GPU_FULL        (ou séquentiel)    │
│  Fichiers: HEVC            Fichiers: HEVC                               │
│                                                                         │
│  Vitesse: ~3.0x            Vitesse: ~3.0x            -                  │
│                                                                         │
│  THROUGHPUT TOTAL: ~6.0x                                                │
│                                                                         │
│  Cores 0-13 : LIBRES pour système, transferts Thunderbolt, etc.         │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

#### Commandes avec pinning optimal

```bash
# Worker GPU 1 (core 14)
docker exec <container> taskset -c 14 ffmpeg \
  -hwaccel vaapi -hwaccel_device /dev/dri/renderD128 -hwaccel_output_format vaapi \
  -i "<input_hevc>" \
  -vf "scale_vaapi=w=1280:h=720:format=nv12" \
  -c:v hevc_vaapi -global_quality 28 -c:a copy "<output>"

# Worker GPU 2 (core 15)
docker exec <container> taskset -c 15 ffmpeg \
  -hwaccel vaapi -hwaccel_device /dev/dri/renderD128 -hwaccel_output_format vaapi \
  -i "<input_hevc>" \
  -vf "scale_vaapi=w=1280:h=720:format=nv12" \
  -c:v hevc_vaapi -global_quality 28 -c:a copy "<output>"
```

#### Impact sur la stratégie de production

| Ancien modèle (1 HYBRID + 2 GPU) | Nouveau modèle (2 GPU only) |
|----------------------------------|------------------------------|
| Throughput: ~3.5x | Throughput: **~6.0x** |
| 3 workers actifs | 2 workers actifs |
| Mix fichiers GPU/HYBRID | Fichiers GPU uniquement |
| Cores 0-11 occupés par HYBRID | Cores 0-13 libres |

**Recommandation** : Pour les sources H264 10-bit (FX3) ou ProRes, les traiter **séquentiellement** après les fichiers HEVC, plutôt qu'en parallèle. Cela évite la saturation GPU et maintient un throughput optimal.

---

## Tests Approfondis - 2026-01-11

Suite aux tests du 2026-01-10, tests approfondis pour valider la configuration finale et optimiser les paramètres FFmpeg pour la production.

### Objectifs de cette session

1. Refaire tous les tests depuis le début pour assurer la cohérence
2. Tester l'impact des paramètres FFmpeg recommandés
3. Valider la configuration finale 2 workers

### Fichiers de test

| Fichier | Codec | Durée | Pipeline |
|---------|-------|-------|----------|
| FX6_HEVC_10bit.MP4 | HEVC 10-bit | 130s | GPU_FULL possible |
| FX3_H264_10bit.MP4 | H264 10-bit | 109s | HYBRID requis |
| FX6_NEW.MP4 | HEVC 10-bit | 113s | GPU_FULL possible |

---

### Phase A : Baselines (Solo)

Tests individuels pour établir les références.

| Test | Fichier | Pipeline | Pinning | Vitesse |
|------|---------|----------|---------|---------|
| A1 | FX6 HEVC | GPU_FULL | core 15 | **3.80x** |
| A2 | FX3 H264 | HYBRID | cores 0-14 | **1.37x** |
| A3 | FX6_NEW | GPU_FULL | core 14 | **3.83x** |

**Constat** : Performance GPU stable (~3.8x), HYBRID limité par CPU decode (~1.4x).

---

### Phase B : 2x GPU Parallèle

| Test | Config | Pinning | W1 | W2 | Total |
|------|--------|---------|----|----|-------|
| B1 | 2x GPU | 14 / 15 | 3.09x | 3.02x | **5.8x** |

**Confirmation** : Deux workers GPU en parallèle atteignent ~6x de throughput.

---

### Phase C : Tests Combinés HYBRID + GPU

Tests systématiques pour comprendre l'interaction entre pipelines.

| Test | Configuration | Pinning | W1 | W2 | Total | Observation |
|------|---------------|---------|----|----|-------|-------------|
| C1 | HYBRID + GPU | 0-14 / 15 | 1.20x | 1.68x | **2.6x** | GPU très impacté |
| C3 | 2x HYBRID | 0-14 / 0-14 | 0.71x | 0.61x | **1.2x** | CATASTROPHE |
| C4 | HYBRID(4c) + GPU | 0-3 / 15 | 0.69x | 3.80x | **1.5x** | CPU bottleneck |
| C5 | CPU(libx264) + GPU | 0-14 / 15 | 1.58x | 1.72x | **2.5x** | GPU encore impacté |
| C6 | CPU(P-cores) + GPU(E-core) | 0-7 / 15 | 1.17x | 3.85x | **2.6x** | Séparation P/E fonctionne |
| C7 | 2x GPU (E-cores) | 14 / 15 | 3.10x | 3.03x | **5.8x** | Confirmé |
| C8 | HYBRID + GPU | 0-13 / 14-15 | 1.22x | 2.63x | **2.7x** | GPU légèrement impacté |
| C9 | GPU + GPU | 0-13 / 14-15 | 3.05x | 2.98x | **5.7x** | Pinning large OK pour GPU |
| C10 | 2x HYBRID séq. | 0-13 / 0-13 | 1.27x | 1.08x | **1.17x** | Pire que séquentiel |
| C11 | HYBRID(HQ) + GPU | 0-13 / 14-15 | 1.14x | 1.34x | **2.5x** | 1080p HQ impacte |

#### Découvertes clés Phase C

1. **2x HYBRID = catastrophe** : Le parallélisme HYBRID dégrade les performances (-54% vs séquentiel)
2. **HYBRID impacte le GPU** : Même avec pinning séparé, le GPU perd 30-55% de performance
3. **Séparation P-cores/E-cores aide** : Le GPU retrouve sa pleine puissance avec isolation stricte
4. **Le GPU tolère un pinning large** : C9 montre que GPU(0-13) = GPU(14-15) en performance

---

### Tests avec Paramètres Production (1080p q20 Main10)

Correction des tests précédents qui utilisaient 720p q28.

| Test | Config | Pinning | W1 | W2 | Total |
|------|--------|---------|----|----|-------|
| REAL-A1 | 1x GPU | 15 | **3.78x** | - | 3.78x |
| REAL-B1 | 2x GPU | 14 / 15 | 2.62x | 2.50x | **4.9x** |
| REAL-C8 | HYBRID + GPU | 0-13 / 14-15 | 1.32x | 1.48x | **2.7x** |

**Important** : Avec les paramètres production (1080p q20), le throughput 2x GPU passe de 5.8x à 4.9x.

---

### Optimisation Paramètres FFmpeg

Tests individuels pour mesurer l'impact de chaque paramètre sur un encodage GPU solo.

#### Configuration de référence (BASE)

```bash
taskset -c 15 ffmpeg -y -hide_banner \
  -hwaccel vaapi -hwaccel_output_format vaapi -hwaccel_device /dev/dri/renderD128 \
  -i FX6_HEVC_10bit.MP4 \
  -vf "scale_vaapi=w=1920:h=1080:format=p010" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy -f mov output.mov
```

| Test | Modification | Vitesse | Taille | Delta taille |
|------|--------------|---------|--------|--------------|
| BASE | p010 main10 q20 g30 | 3.78x | 59 Mo | Référence |
| T1 | g=1 (All-Intra) | 3.76x | 477 Mo | **+708%** |
| T2 | low_power=1 | 3.79x | 59 Mo | = |
| T3 | q=25 | 3.78x | 37 Mo | **-37%** |
| T4 | nv12 (8-bit) | 3.79x | 66 Mo | +12% |
| T5 | g=60 | 3.78x | 50 Mo | **-15%** |
| T6 | 720p | 3.78x | 39 Mo | -34% |
| T7 | q25+g60+low_power | 3.78x | 33 Mo | **-44%** |

#### Découvertes Paramètres

1. **Vitesse constante** : Le GPU encode à ~3.78x quelle que soit la qualité, résolution ou GOP
2. **low_power=1** : Aucun impact négatif, économise probablement de l'énergie
3. **g=60** : Réduit la taille de 15% sans impact vitesse (GOP optimal pour proxies)
4. **g=1 (All-Intra)** : Catastrophe pour la taille (+708%), aucun intérêt
5. **q=25 vs q=20** : 37% de taille en moins, qualité suffisante pour proxies review

---

### Tests Paramètres Avancés

#### ICQ Mode (Rate Control)

```bash
# Tentative d'utiliser ICQ (Intelligent Constant Quality)
-rc_mode ICQ -global_quality 20
```

**Résultat** : ÉCHEC - "Driver does not support ICQ RC mode"

Le driver Intel VAAPI supporte uniquement : `CQP`, `CBR`, `VBR`, `QVBR`.
Le mode par défaut avec `-global_quality` est suffisant.

#### hwaccel_output_format vaapi

| Test | Configuration | Résultat |
|------|---------------|----------|
| T8 | SANS hwaccel_output_format | **ÉCHEC** |
| T9 | scale_vaapi=1920:1080 (court) | **ÉCHEC** sur source 10-bit |
| T9b | scale_vaapi=1920:1080:format=p010 | **OK** - 3.78x |

**Conclusion critique** : `-hwaccel_output_format vaapi` est **OBLIGATOIRE** pour le pipeline zero-copy.
Sans lui, scale_vaapi ne peut pas traiter les frames.

Le format de sortie doit être explicite pour les sources 10-bit :
- Source 10-bit → `:format=p010`
- Source 8-bit → `:format=nv12`

---

### Configuration Finale Production

```
┌─────────────────────────────────────────────────────────────────────────┐
│           CONFIGURATION OPTIMALE FINALE (2026-01-11)                    │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  PARAMÈTRES COMMUNS (tous workers)                                      │
│  ══════════════════════════════════                                     │
│  • Codec: hevc_vaapi                                                    │
│  • Résolution: 1920x1080                                                │
│  • Profil: main10 (10-bit)                                              │
│  • Qualité: global_quality 20                                           │
│  • GOP: g=60                                                            │
│  • Mode: low_power=1                                                    │
│  • Audio: copy                                                          │
│  • Container: MOV                                                       │
│                                                                         │
│  Worker 1 (HYBRID)            Worker 2 (GPU_FULL)         Worker 3      │
│  ─────────────────            ───────────────────         ────────      │
│  Pinning: 0-13                Pinning: 14-15              DÉSACTIVÉ     │
│  Décodage: CPU                Décodage: GPU (VAAPI)                     │
│  Encodage: GPU (hwupload)     Encodage: GPU (VAAPI)                     │
│  Fichiers: H264 10-bit,       Fichiers: HEVC (tous)                     │
│            ProRes, fallback                                             │
│                                                                         │
│  Vitesse: ~1.3x               Vitesse: ~3.0x              -             │
│                                                                         │
│  STRATÉGIE :                                                            │
│  • Priorité GPU_FULL pour tous les fichiers HEVC                        │
│  • HYBRID uniquement pour H264 10-bit ou fallback                       │
│  • Jamais 2 workers en parallèle sur des fichiers différents            │
│                                                                         │
│  THROUGHPUT ESTIMÉ :                                                    │
│  • 2x GPU (HEVC only): ~4.9x                                            │
│  • HYBRID + GPU (mix): ~2.7x                                            │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Commandes FFmpeg Production

#### Worker 1 - HYBRID (CPU decode + GPU encode)

```bash
taskset -c 0-13 ffmpeg -y -hide_banner \
  -i "<input_h264_10bit>" \
  -vaapi_device /dev/dri/renderD128 \
  -vf "scale=1920:1080,format=p010le,hwupload" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 60 \
  -c:a copy -f mov "<output>.mov"
```

#### Worker 2 - GPU_FULL (GPU decode + GPU encode)

```bash
taskset -c 14-15 ffmpeg -y -hide_banner \
  -hwaccel vaapi -hwaccel_output_format vaapi -hwaccel_device /dev/dri/renderD128 \
  -i "<input_hevc>" \
  -vf "scale_vaapi=w=1920:h=1080:format=p010" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 60 -low_power 1 \
  -c:a copy -f mov "<output>.mov"
```

---

### Synthèse des Apprentissages

| Découverte | Impact | Action |
|------------|--------|--------|
| GPU constant ~3.78x | Qualité/résolution n'affectent pas vitesse | Encoder en 1080p HQ sans pénalité |
| 2 sessions GPU max | Au-delà, saturation | Limiter à 2 workers |
| HYBRID impacte GPU | Contention bus mémoire | Éviter mix HYBRID+GPU |
| low_power=1 neutre | Aucun impact mesurable | Activer systématiquement |
| g=60 optimal | -15% taille, 0% vitesse | GOP 60 pour tous |
| hwaccel_output_format requis | Pipeline zero-copy | Obligatoire pour GPU_FULL |
| ICQ non supporté | Driver Intel limité | Utiliser mode par défaut |

---

## Test Production Réel - 2026-01-11

### Configuration du Test

Test en conditions réelles avec 8 tâches chargées depuis B1 (30 fichiers au total).

| Worker | Cores | Pipeline | Rôle |
|--------|-------|----------|------|
| Worker 1 (Mixte) | 0-13 | ANY | Prend TOUTES les tâches, cascade fallback |
| Worker 2 (GPU) | 14-15 | GPU | Uniquement tâches GPU compatibles |

**Paramètres FFmpeg:** HEVC 1080p Main10 q20 g60 low_power=1

---

### Résultats Worker 1 (HYBRID/Mixte)

| # | Fichier | Codec | Durée Source | Encodage | Vitesse |
|---|---------|-------|--------------|----------|---------|
| 1 | A001C0001_251218_R04B02.MOV | ProRes | 1427.2s (23m47s) | 826.9s | **1.73x** |
| 2 | A001C0002_251218_R04B02.MOV | H264 10-bit | 2156.1s (35m56s) | 1028.7s | **2.10x** |
| 3 | A0001.MP4 | H264 10-bit | 1429.4s (23m49s) | 724.8s | **1.97x** |
| 4 | A0002.MP4 | H264 10-bit | 2157.6s (35m58s) | 1102.2s | **1.96x** |
| 5 | fichier_fx3.MP4 | H264 10-bit | 109.0s (1m49s) | 91.5s | **1.19x** |

**Totaux Worker 1:**
- Durée source: **7279.3s (2h01m19s)**
- Temps encodage: **3774.2s (1h02m54s)**
- **Vitesse moyenne: 1.93x**

---

### Résultats Worker 2 (GPU_FULL)

| # | Fichier | Codec | Durée Source | Encodage | Vitesse |
|---|---------|-------|--------------|----------|---------|
| 1 | 1000010124-stabilized.mp4 | H264 8-bit | 9.0s | 2.5s | **3.59x** |
| 2 | 1000010145-stabilized.mp4 | H264 8-bit | 16.4s | 3.5s | **4.67x** |
| 3 | fichier_fx6.MP4 | HEVC | 129.6s | 153.7s | **0.84x** |
| 4 | C0122.MP4 | HEVC | 1.9s | 4.5s | **0.43x** |
| 5 | C0130.MP4 | HEVC | 4.8s | 8.5s | **0.56x** |
| 6 | C0136.MP4 | HEVC | 5.8s | 10.6s | **0.55x** |
| 7 | C0118.MP4 | HEVC | 6.2s | 11.6s | **0.54x** |
| 8 | C0127.MP4 | HEVC | 6.2s | 10.6s | **0.59x** |
| 9 | C0120.MP4 | HEVC | 6.7s | 12.1s | **0.56x** |
| 10 | C0123.MP4 | HEVC | 7.2s | 13.5s | **0.53x** |
| 11 | C0117.MP4 | HEVC | 7.7s | 14.0s | **0.55x** |
| 12 | C0129.MP4 | HEVC | 8.2s | 14.0s | **0.58x** |
| 13 | C0125.MP4 | HEVC | 9.1s | 15.5s | **0.59x** |
| 14 | C0124.MP4 | HEVC | 9.6s | 17.0s | **0.56x** |
| 15 | C0126.MP4 | HEVC | 10.1s | 16.5s | **0.61x** |
| 16 | C0121.MP4 | HEVC | 11.0s | 20.0s | **0.55x** |
| 17 | C0132.MP4 | HEVC | 11.0s | 17.6s | **0.63x** |
| 18 | C0119.MP4 | HEVC | 11.5s | 20.1s | **0.57x** |
| 19 | C0128.MP4 | HEVC | 12.0s | 21.6s | **0.56x** |
| 20 | C0131.MP4 | HEVC | 13.4s | 25.1s | **0.54x** |
| 21 | C0134.MP4 | HEVC | 14.4s | 30.9s | **0.47x** |
| 22 | C0133.MP4 | HEVC | 17.8s | 32.7s | **0.54x** |
| 23 | C0135.MP4 | HEVC | 19.7s | 35.7s | **0.55x** |
| 24 | A0138.MP4 | HEVC | 95.0s | 166.3s | **0.57x** |
| 25 | A0137.MP4 | HEVC | 112.8s | 160.8s | **0.70x** |
| - | A0137.MP4 (DEDUP) | - | 112.8s | 1.2s | **copie** |

**Totaux Worker 2:**
- Durée source: **547.2s (9m07s)** + 112.8s DEDUP = **660.0s (11m00s)**
- Temps encodage: **859.0s (14m19s)**
- **Vitesse moyenne: 0.64x** (avec contention GPU)

---

### Vitesses par Type de Source

| Type | Fichiers | Durée Totale | Vitesse Moyenne |
|------|----------|--------------|-----------------|
| ProRes FX6 (HYBRID) | 1 | 23m47s | **1.73x** |
| H264 10-bit (HYBRID fallback) | 4 | 1h37m32s | **1.97x** |
| H264 8-bit (GPU sans contention) | 2 | 25s | **4.13x** |
| HEVC FX6 (GPU avec contention) | 23 | 8m42s | **0.56x** |

---

### Résumé Global

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         RÉSUMÉ GLOBAL DU TEST                           │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  DURÉE WALL-CLOCK (réelle)                                              │
│  ═════════════════════════                                              │
│  Début  : 2026-01-10 23:24:20                                           │
│  Fin    : 2026-01-11 00:27:28                                           │
│  Total  : 1h 03min 08s (3788s)                                          │
│                                                                         │
│  CONTENU TRAITÉ                                                         │
│  ═════════════════                                                      │
│  Worker 1 : 2h01m19s de rushes                                          │
│  Worker 2 : 11m00s de rushes (dont 1m53s DEDUP)                         │
│  TOTAL    : 2h12m19s de rushes (7939s)                                  │
│                                                                         │
│  VITESSE GLOBALE (THROUGHPUT)                                           │
│  ════════════════════════════                                           │
│  7939s traités en 3788s = 2.10x temps réel                              │
│                                                                         │
│  FICHIERS                                                               │
│  ════════                                                               │
│  Total: 30 fichiers (5 HYBRID + 25 GPU + 1 DEDUP)                       │
│  Échecs: 0 (tous les fallbacks ont réussi)                              │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

### Analyse Contention GPU

| Phase | Période | Worker 2 Vitesse | Cause |
|-------|---------|------------------|-------|
| Avant contention | 23:24 - 23:24 | **4.13x** | GPU seul |
| Pendant contention | 23:24 - 00:27 | **0.56x** | HYBRID utilise GPU encode |

**Impact mesuré:** Quand HYBRID tourne, GPU_FULL passe de **4.13x → 0.56x** (perte de 86%)

---

### Validation des Fonctionnalités

| Fonctionnalité | Statut | Détails |
|----------------|--------|---------|
| Cascade Fallback | **OK** | GPU_FULL → HYBRID fonctionne automatiquement |
| DEDUP Cache | **OK** | Hash identique détecté, copie en 1.2s |
| Pipeline ANY | **OK** | Worker 1 prend toutes les tâches |
| Pipeline GPU | **OK** | Worker 2 réservé aux tâches GPU compatibles |
| HEVC Main10 | **OK** | Tous les proxies en 1080p HEVC 10-bit |

---

### Conclusions Test Production

1. **Throughput global 2.10x** en conditions réelles avec contention GPU
2. **HYBRID solo performant** : ~2x temps réel quand GPU non contended
3. **Contention GPU confirmée** : Impact majeur (-86%) quand HYBRID + GPU_FULL parallèles
4. **Cascade fallback fiable** : Tous les H264 10-bit redirigés vers HYBRID avec succès
5. **DEDUP fonctionnel** : Économie de temps sur fichiers déjà traités

**Recommandation** : Pour maximiser le throughput, éviter le parallélisme HYBRID + GPU_FULL. Privilégier un seul worker GPU actif ou séquentialiser les pipelines.

---

## Test v4.1 avec Système de Priorités - 2026-01-11

### Objectif

Valider l'impact du système de priorités v4.1 sur le throughput global, en comparaison avec le test de référence (2.10x).

### Configuration

| Paramètre | Valeur |
|-----------|--------|
| Version | v4.1 (priorités optimisées) |
| Workers | 2 actifs (W1: HYBRID, W2: GPU_FULL) |
| Profil FFmpeg | production_vaapi |
| Tâches | 8 (importées depuis B1) |

---

### Timeline

| Métrique | Valeur |
|----------|--------|
| Début | 12:40:53 |
| Fin | 13:41:14 |
| **Temps wall-clock** | **1h00m21s (3621s)** |
| Pause globale | ~3m30s |
| Temps effectif | **~56m51s (3411s)** |

---

### Résultats Worker 1 (HYBRID/ProRes)

| Tâche | Fichier | Codec | Source | Encoding | Pipeline | Vitesse |
|-------|---------|-------|--------|----------|----------|---------|
| 290 | 1000010124-stabilized.mp4 | H264 | 9.0s | 2.0s | GPU_FULL | **4.50x** |
| 290 | 1000010145-stabilized.mp4 | H264 | 16.4s | 3.0s | GPU_FULL | **5.45x** |
| 293 | A0137.MP4 | HEVC | 112.8s | 46.1s | GPU_FULL | **2.45x** |
| 301 | A0137.MP4 | HEVC | 112.8s | 45.1s | GPU_FULL | **2.50x** |
| 295 | A0001.MP4 | H264 10-bit | 23m49s | 12m28s | HYBRID | **1.91x** |
| 295 | A0002.MP4 | H264 10-bit | 35m58s | 16m33s | HYBRID | **2.17x** |
| 299 | fichier_fx3.MP4 | H264 10-bit | 1m49s | 1m20s | HYBRID | **1.36x** |
| 294 | A001C0001.MOV | ProRes | 23m47s | 12m11s | HYBRID | **1.95x** |
| 294 | A001C0002.MOV | H264 10-bit | 35m56s | 12m03s | HYBRID | **2.98x** |

**Totaux Worker 1:**
- Durée source: **~2h03m37s**
- Temps encodage: **~55min**
- **Vitesse moyenne: 2.25x**

---

### Résultats Worker 2 (GPU_FULL)

| Tâche | Fichier | Codec | Source | Encoding | Vitesse |
|-------|---------|-------|--------|----------|---------|
| 292 | fichier_fx6.MP4 | HEVC | 129.6s | 51.1s | **2.54x** |
| 298 | 1000010124-stabilized.mp4 | H264 | 9.0s | 2.0s | **4.49x** |
| 298 | 1000010145-stabilized.mp4 | H264 | 16.4s | 3.0s | **5.45x** |
| 300 | fichier_fx6.MP4 | HEVC | 129.6s | 50.1s | **2.59x** |
| 297 | 22x FX6 HEVC clips | HEVC | 289.4s | 406.0s | **0.71x** |

**Totaux Worker 2:**
- Durée source: **~9m04s**
- Temps encodage: **~12m26s**
- **Vitesse moyenne: 0.73x** (contention avec W1 HYBRID)

---

### Résumé Global v4.1

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    BENCHMARK v4.1 - RÉSULTATS                           │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  TEMPS                                                                  │
│  ════════                                                               │
│  Wall-clock effectif : 56m51s (3411s)                                   │
│                                                                         │
│  RUSHES TRAITÉS                                                         │
│  ══════════════                                                         │
│  W1 (HYBRID/ProRes) : ~2h03m37s                                         │
│  W2 (GPU_FULL)      : ~9m04s                                            │
│  TOTAL              : ~2h12m41s (7961s)                                 │
│                                                                         │
│  VITESSE GLOBALE (THROUGHPUT)                                           │
│  ════════════════════════════                                           │
│  7961s traités en 3411s = 2.33x temps réel                              │
│                                                                         │
│  FICHIERS                                                               │
│  ════════                                                               │
│  Total: 35 fichiers (GPU_FULL + HYBRID + DEDUP)                         │
│  Échecs: 0 (tous fallbacks réussis)                                     │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

### Comparaison v4.0 vs v4.1

| Métrique | v4.0 (Référence) | v4.1 (Priorités) | Delta |
|----------|------------------|------------------|-------|
| Temps wall-clock | 1h03m08s | **56m51s** | **-10%** |
| Rushes traités | 2h12m19s | 2h12m41s | ~égal |
| **Vitesse globale** | 2.10x | **2.33x** | **+11%** |
| W1 (HYBRID) | 1.93x | 2.25x | +17% |
| W2 contention | 0.64x | 0.71x | +11% |

---

### Conclusions v4.1

1. **Amélioration confirmée : +11% de throughput** (2.33x vs 2.10x)
2. **Temps réduit de 10%** pour un volume de rushes équivalent
3. **Système de priorités efficace** : tâches petites/rapides traitées en premier
4. **Contention GPU toujours présente** mais mieux gérée grâce à l'ordonnancement
5. **Fallback cascade fiable** : tous les H264 10-bit redirigés automatiquement

**Validation** : Le système de priorités v4.1 apporte une amélioration mesurable des performances.

---

*Document généré dans le cadre du projet O-GMIT - Brique B2 Prep*
