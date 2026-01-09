# B2 Prep - Stratégie Workers v4.0

**Date:** 2026-01-09
**Basé sur:** Benchmarks GPU BENCHMARK_GPU_2026-01-08.md
**Version O-GMIT:** v13.0.0

---

## Résumé Exécutif

Ce document définit la stratégie d'encodage des proxies pour B2 Prep, basée sur les benchmarks extensifs réalisés sur le serveur Orico CF56 Pro (Intel Iris Xe GPU).

**Objectifs :**
1. Maximiser le débit d'encodage (cible : 3.84x temps réel)
2. Garantir la robustesse (aucun fichier bloquant)
3. Produire un format uniforme (HEVC Main10)
4. Optimiser l'utilisation des ressources (CPU pinning)

---

## Architecture Workers

### Configuration Matérielle

| Composant | Spécification |
|-----------|---------------|
| CPU | Intel Core i5-1240P (4 P-cores + 8 E-cores = 16 threads) |
| GPU | Intel Iris Xe Graphics (VAAPI) |
| RAM | 32 Go DDR4 |

### Répartition des Workers

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        3 WORKERS EN PARALLÈLE                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Worker 1 (HYBRIDE)       Worker 2 (GPU)          Worker 3 (GPU)            │
│  ─────────────────        ──────────────          ──────────────            │
│  Préférence: HYBRID       Préférence: GPU         Préférence: GPU           │
│  Pinning par défaut:      Pinning par défaut:     Pinning par défaut:       │
│  0-11 (12 threads)        12-15 (4 E-cores)       12-15 (4 E-cores)         │
│                                                                             │
│  Assignation prioritaire: Assignation prioritaire: Assignation prioritaire: │
│  - H264 4:2:2 10-bit      - HEVC (tous)           - HEVC (tous)             │
│  - Codecs non GPU         - H264 8-bit            - H264 8-bit              │
│                                                                             │
│  Fallback: GPU → CPU      Fallback: HYBRID → CPU  Fallback: HYBRID → CPU    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Note importante :** Chaque worker peut traiter TOUS les types de fichiers grâce au fallback dynamique. L'assignation prioritaire optimise les performances mais n'est pas bloquante.

---

## Trois Profils d'Encodage

### 1. GPU_FULL (Préféré)

**Usage :** HEVC, H264 8-bit, VP9, AV1 (tout codec avec décodage GPU supporté)

| Paramètre | Valeur |
|-----------|--------|
| Pinning | `12-15` (4 E-cores) |
| Décodage | VAAPI hardware |
| Encodage | `hevc_vaapi` |
| Résolution | 1920×1080 |
| Profil | Main10 (10-bit) |
| Qualité | `global_quality 20` |
| GOP | 30 (1 keyframe/seconde) |
| Vitesse | **3.76x** (seul), **1.7x** (parallèle) |

```bash
taskset -c 12-15 ffmpeg -y \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -hwaccel vaapi -hwaccel_device va -hwaccel_output_format vaapi \
  -i "<input>" \
  -vf "scale_vaapi=w=1920:h=1080:format=p010" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```

### 2. HYBRID (Pour codecs non supportés GPU)

**Usage :** H264 4:2:2 10-bit (XAVC), codecs exotiques

| Paramètre | Valeur |
|-----------|--------|
| Pinning | `0-11` (12 threads) |
| Décodage | CPU software |
| Encodage | `hevc_vaapi` via hwupload |
| Résolution | 1280×720 |
| Profil | Main10 (10-bit) |
| Qualité | `global_quality 20` |
| GOP | 30 |
| Vitesse | **1.01x** (seul), **0.92x** (parallèle) |

```bash
taskset -c 0-11 ffmpeg -y \
  -init_hw_device vaapi=va:/dev/dri/renderD128 \
  -i "<input>" \
  -vf "scale=1280:720,format=p010le,hwupload" \
  -c:v hevc_vaapi -profile:v main10 -global_quality 20 -g 30 \
  -c:a copy "<output>"
```

### 3. CPU_ULTRAFAST (Dernier recours)

**Usage :** Fallback si GPU indisponible ou en erreur

| Paramètre | Valeur |
|-----------|--------|
| Pinning | `0-11` (12 threads) |
| Décodage | CPU software |
| Encodage | `libx264 ultrafast` |
| Résolution | 1280×720 |
| Qualité | CRF 28 |
| Vitesse | **~1.3x** |

```bash
taskset -c 0-11 ffmpeg -y \
  -i "<input>" \
  -vf "scale=1280:720,format=yuv420p" \
  -c:v libx264 -preset ultrafast -crf 28 -tune fastdecode \
  -c:a copy "<output>"
```

**Note :** Ce profil produit du H264 (pas HEVC), marqué comme "dégradé" dans la base.

---

## Cascade de Fallback

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        FALLBACK EN CASCADE                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Fichier arrive                                                             │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ Classification codec (FFprobe au scan)                              │    │
│  │                                                                     │    │
│  │  HEVC / H264 8-bit / VP9 → GPU_FULL (départ)                        │    │
│  │  H264 10-bit / ProRes / DNxHD → HYBRID (départ)                     │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ 1. GPU_FULL                                                         │    │
│  │    ├── SUCCESS → Terminé ✓                                          │    │
│  │    └── FAIL (decode error, GPU error) → Fallback ↓                  │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ 2. HYBRID                                                           │    │
│  │    ├── SUCCESS → Terminé (fallback) ✓                               │    │
│  │    └── FAIL (GPU encode error) → Fallback ↓                         │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│       │                                                                     │
│       ▼                                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ 3. CPU_ULTRAFAST                                                    │    │
│  │    ├── SUCCESS → Terminé (dégradé) ⚠️                                │    │
│  │    └── FAIL → SKIP (log erreur, continuer) ❌                        │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
│  GARANTIE: Aucun fichier ne bloque le pipeline                              │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Pinning Dynamique

Le pinning CPU se fait **par process FFmpeg**, pas au niveau Docker.

```python
# Le worker peut changer de pinning entre chaque fichier
cmd = ['taskset', '-c', pinning, 'ffmpeg', ...]
subprocess.run(cmd)
```

**Exemple de séquence :**
1. Fichier 1 (HEVC) → `taskset -c 12-15` (GPU_FULL)
2. Fichier 2 (H264 10-bit) → `taskset -c 0-11` (HYBRID)
3. Fichier 3 (HEVC) → `taskset -c 12-15` (GPU_FULL)

Le container Docker n'a aucune restriction CPU. C'est `taskset` qui contrôle dynamiquement.

---

## Timeout Adaptatif

Le timeout est calculé en fonction de la **durée du fichier source** :

```python
timeout = durée_fichier × facteur

Facteurs:
- GPU_FULL: 3x (ex: 20min de rush → 1h max)
- HYBRID: 5x (ex: 20min de rush → 1h40 max)
- CPU_ULTRAFAST: 4x (ex: 20min de rush → 1h20 max)

Minimum: 5 minutes
Maximum: Aucun (fichiers de plusieurs heures OK)
```

**Exemple pour un fichier de 2h (7200s) :**
- GPU_FULL timeout: 6h
- HYBRID timeout: 10h
- CPU_ULTRAFAST timeout: 8h

---

## Tri par Durée (Shortest Job First)

Les fichiers d'une tâche sont triés par **durée croissante** avant traitement.

**Avantages :**
- Maximise le nombre de fichiers terminés rapidement
- Meilleure réactivité (premiers proxies disponibles vite)
- Si interruption, on a traité le maximum de fichiers
- Les gros fichiers ne bloquent pas les petits

**Implémentation :**
```sql
-- Création des entrées file_queue avec tri
INSERT INTO file_queue (task_id, file_id, priority, ...)
SELECT task_id, id,
       ROW_NUMBER() OVER (ORDER BY duration_seconds ASC) as priority
FROM prep_files
WHERE task_id = ? AND category = 'VIDEO_MASTER';
```

**Exemple :**
```
Avant tri (ordre arrivée):
1. clip_001.mov (45min)
2. clip_002.mov (2min)
3. clip_003.mov (30s)
4. clip_004.mov (10min)

Après tri (durée croissante):
1. clip_003.mov (30s)    → Traité en premier
2. clip_002.mov (2min)
3. clip_004.mov (10min)
4. clip_001.mov (45min)  → Traité en dernier
```

---

## Assignation Intelligente des Tâches

### Niveau Tâche (task_queue)

L'API assigne les tâches aux workers selon leur préférence :

```python
def claim_task_for_worker(worker_id: int) -> Task:
    worker = get_worker(worker_id)

    if worker.preferred_pipeline == 'HYBRID':
        # Préférer tâches avec fichiers HYBRID
        order = """
            CASE WHEN (
                SELECT COUNT(*) FROM file_queue
                WHERE task_id = tasks.id AND pipeline_type = 'HYBRID'
            ) > 0 THEN 0 ELSE 1 END
        """
    else:
        # Préférer tâches avec fichiers GPU
        order = """
            CASE WHEN (
                SELECT COUNT(*) FROM file_queue
                WHERE task_id = tasks.id AND pipeline_type = 'GPU'
            ) > 0 THEN 0 ELSE 1 END
        """

    return db.fetch_one(f"""
        SELECT * FROM tasks
        WHERE status = 'QUEUED'
        ORDER BY {order}, created_at
        LIMIT 1
    """)
```

### Niveau Fichier (file_queue)

Le worker réclame les fichiers dans l'ordre de priorité (durée croissante) :

```python
def claim_file_for_worker(worker_id: int, task_id: int) -> File:
    return db.fetch_one("""
        UPDATE file_queue
        SET status = 'ASSIGNED', assigned_worker_id = ?
        WHERE id = (
            SELECT id FROM file_queue
            WHERE task_id = ? AND status = 'PENDING'
            ORDER BY priority ASC, created_at ASC
            LIMIT 1
        )
        RETURNING *
    """, (worker_id, task_id))
```

---

## Schéma Base de Données

### Modifications file_queue

```sql
ALTER TABLE file_queue ADD COLUMN pipeline_type TEXT DEFAULT 'GPU';
-- 'GPU', 'HYBRID'

ALTER TABLE file_queue ADD COLUMN codec_source TEXT;
-- 'hevc', 'h264_8bit', 'h264_10bit', 'prores', etc.

ALTER TABLE file_queue ADD COLUMN duration_seconds REAL;
-- Durée du fichier source (pour timeout et tri)

ALTER TABLE file_queue ADD COLUMN strategy_used TEXT;
-- 'GPU_FULL', 'HYBRID', 'CPU_ULTRAFAST' (rempli après encodage)

ALTER TABLE file_queue ADD COLUMN fallback_count INTEGER DEFAULT 0;
-- Nombre de fallbacks avant succès

ALTER TABLE file_queue ADD COLUMN quality_level TEXT DEFAULT 'OPTIMAL';
-- 'OPTIMAL' (1080p HEVC), 'REDUCED' (720p HEVC), 'DEGRADED' (720p H264)
```

### Modifications workers_state

```sql
ALTER TABLE workers_state ADD COLUMN preferred_pipeline TEXT DEFAULT 'GPU';
-- 'GPU', 'HYBRID', 'ANY'

ALTER TABLE workers_state ADD COLUMN default_pinning TEXT DEFAULT '12-15';
-- Pinning par défaut pour ce worker
```

---

## Performances Attendues

### Débit Global

| Configuration | Débit | Temps pour 15h rushes |
|---------------|-------|----------------------|
| 2 GPU + 1 Hybride (parallèle) | **3.84x** | **~4h** |
| 2 GPU seuls | 2.8x | ~5h20 |
| 1 GPU seul | 3.76x | ~4h |

### Par Profil

| Profil | Vitesse (seul) | Vitesse (parallèle) |
|--------|----------------|---------------------|
| GPU_FULL | 3.76x | 1.7x |
| HYBRID | 1.01x | 0.92x |
| CPU_ULTRAFAST | 1.3x | Variable |

---

## Métriques Dashboard

Le dashboard affiche :

1. **Par tâche :**
   - Fichiers: X total, Y traités, Z en cours
   - Durée estimée restante
   - Profils utilisés: X GPU, Y Hybrid, Z Degraded

2. **Par worker :**
   - Statut: STANDBY / WORKING / PAUSED
   - Fichier en cours + progression %
   - Profil actuel (GPU_FULL / HYBRID / CPU_ULTRAFAST)
   - Pinning actuel

3. **Global :**
   - Débit moyen
   - Taux de fallback (% fichiers ayant nécessité fallback)
   - Fichiers skippés (erreurs)

---

## Historique

| Date | Version | Changements |
|------|---------|-------------|
| 2026-01-09 | v4.0 | Architecture 3 profils, fallback cascade, pinning dynamique |
| 2026-01-09 | v4.0 | Tri par durée (Shortest Job First) |
| 2026-01-09 | v4.0 | Timeout adaptatif basé sur durée fichier |

---

*Document généré dans le cadre du projet O-GMIT - Brique B2 Prep*
