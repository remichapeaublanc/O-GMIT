# Tests Parallélisation Multi-Workers - O-GMIT B2 Prep

**Date:** 13 décembre 2025
**Objectif:** Valider l'impact de la parallélisation (1, 2, 3 workers) et des profils FFmpeg

---

## 1. Configuration de Test

### Hardware NAS (Synology DS1621+)
- **CPU:** AMD Ryzen V1500B (4 cores / 8 threads)
- **RAM:** 32 Go DDR4 ECC
- **Stockage:** RAID SHR (6x 8TB)
- **GPU:** Aucun (encodage CPU uniquement)

### Profils FFmpeg Disponibles

| ID | Nom | Résolution | Codec | Preset | CRF | Description |
|----|-----|------------|-------|--------|-----|-------------|
| `ultrafast_test` | Ultra-Rapide (Test) | 640x360 | libx264 | ultrafast | 35 | Workflow test |
| `dev_current` | Dev Synology (Actuel) | 960x540 | libx264 | ultrafast | 26 | Référence dev |
| `standard_720p` | Standard 720p | 1280x720 | libx264 | fast | 23 | Review/montage |
| `high_quality` | Haute Qualité | 1280x720 | libx264 | medium | 20 | Qualité max |

### Données de Test (Importées depuis B1)

#### Tâche 1: FX3 - REMI
- **Job ID:** `job_1765628853_cbb9c1e1`
- **Signature:** `13925123907_0d2500ba6f025e23`
- **Chemin:** `DEMO-PROJECT/RUSHES/2025-12-13/REMI/Untitled_01_FX3_REMI_2025-12-13`
- **Fichiers totaux:** 10 (dont 2 vidéos)
- **Taille totale:** 13.0 Go

| Fichier vidéo | Taille |
|---------------|--------|
| B005C004_250306HQ.MP4 | 9 473 Mo |
| A0001S03.MP4 | 3 794 Mo |

#### Tâche 2: Ronin4D - REMI
- **Job ID:** `job_1765628859_383473a8`
- **Signature:** `438408914_0052dad8d8047831`
- **Chemin:** `DEMO-PROJECT/RUSHES/2025-12-13/REMI/DJI_01_Ronin4D_REMI_2025-12-13`
- **Fichiers totaux:** 3 (dont 2 vidéos)
- **Taille totale:** 418 Mo

| Fichier vidéo | Taille |
|---------------|--------|
| A001C0001_251130_R04B03.MOV | 40 Mo |
| A001C0002_251130_R04B03.MOV | 379 Mo |

#### Tâche 3: Ronin4D - SANDRO (DUPLICATA)
- **Job ID:** `job_1765628904_1cb471f2`
- **Signature:** `438408914_0052dad8d8047831` (identique à REMI)
- **Chemin:** `DEMO-PROJECT/RUSHES/2025-12-13/SANDRO/DJI_01_Ronin4D_SANDRO_2025-12-13`
- **Fichiers totaux:** 3 (dont 2 vidéos)
- **Taille totale:** 418 Mo
- **Note:** Carte dupliquée volontairement pour tester la déduplication

#### Récapitulatif

| Métrique | Valeur |
|----------|--------|
| **Tâches B1** | 3 |
| **Fichiers vidéo uniques** | 4 (2 FX3 + 2 Ronin4D) |
| **Fichiers vidéo avec duplicata** | 6 |
| **Taille vidéo totale** | ~13.7 Go |

---

## 2. Tests de Parallélisation

### Méthodologie
1. Importer la même source depuis B1
2. Lancer le scan
3. Activer N workers et mesurer le temps total
4. Noter les métriques pour chaque fichier

### Test A: 1 Worker

| Paramètre | Valeur |
|-----------|--------|
| **Profil FFmpeg** | |
| **Workers actifs** | 1 |
| **Heure début** | |
| **Heure fin** | |
| **Durée totale** | |

#### Résultats par fichier

| Fichier | Source (Mo) | Durée src | Proxy (Mo) | Temps enc. | Compression | Vitesse |
|---------|-------------|-----------|------------|------------|-------------|---------|
| | | | | | | |
| | | | | | | |

#### Métriques agrégées
- **Compression moyenne:**
- **Vitesse moyenne:**
- **Observations:**

---

### Test B: 2 Workers

| Paramètre | Valeur |
|-----------|--------|
| **Profil FFmpeg** | |
| **Workers actifs** | 2 |
| **Heure début** | |
| **Heure fin** | |
| **Durée totale** | |

#### Résultats par fichier

| Fichier | Source (Mo) | Durée src | Proxy (Mo) | Temps enc. | Compression | Vitesse | Worker |
|---------|-------------|-----------|------------|------------|-------------|---------|--------|
| | | | | | | | |
| | | | | | | | |

#### Métriques agrégées
- **Compression moyenne:**
- **Vitesse moyenne:**
- **Gain vs 1 worker:**
- **Observations:**

---

### Test C: 3 Workers

| Paramètre | Valeur |
|-----------|--------|
| **Profil FFmpeg** | |
| **Workers actifs** | 3 |
| **Heure début** | |
| **Heure fin** | |
| **Durée totale** | |

#### Résultats par fichier

| Fichier | Source (Mo) | Durée src | Proxy (Mo) | Temps enc. | Compression | Vitesse | Worker |
|---------|-------------|-----------|------------|------------|-------------|---------|--------|
| | | | | | | | |
| | | | | | | | |

#### Métriques agrégées
- **Compression moyenne:**
- **Vitesse moyenne:**
- **Gain vs 1 worker:**
- **Observations:**

---

## 3. Tests de Profils FFmpeg

### Méthodologie
1. Utiliser le même fichier source pour chaque test
2. Changer uniquement le profil FFmpeg
3. Mesurer compression et vitesse

### Fichier de référence
- **Nom:**
- **Taille source:**
- **Durée:**
- **Codec source:**
- **Résolution source:**

### Comparaison des profils

| Profil | Proxy (Mo) | Temps enc. | Compression | Vitesse | Qualité subjective |
|--------|------------|------------|-------------|---------|-------------------|
| `ultrafast_test` | | | | | |
| `dev_current` | | | | | |
| `standard_720p` | | | | | |
| `high_quality` | | | | | |

---

## 4. Requêtes SQL Utiles

### Métriques complètes par proxy
```sql
SELECT
    r.filename,
    printf('%.2f', r.file_size / 1024.0 / 1024.0) AS source_mo,
    printf('%.1f', r.duration_ms / 1000.0) AS duree_sec,
    printf('%.2f', p.proxy_size / 1024.0 / 1024.0) AS proxy_mo,
    printf('%.1f', p.generation_duration_ms / 1000.0) AS encodage_sec,
    printf('%.2f', (p.proxy_size * 100.0 / r.file_size)) AS compression_pct,
    printf('%.2f', (r.duration_ms * 1.0 / p.generation_duration_ms)) AS vitesse_x
FROM rushes r
JOIN proxies p ON p.rush_id = r.id
ORDER BY r.filename;
```

### Statistiques agrégées
```sql
SELECT
    COUNT(*) AS nb_fichiers,
    printf('%.2f', SUM(r.file_size) / 1024.0 / 1024.0 / 1024.0) AS source_total_go,
    printf('%.2f', SUM(p.proxy_size) / 1024.0 / 1024.0 / 1024.0) AS proxy_total_go,
    printf('%.2f', AVG(p.proxy_size * 100.0 / r.file_size)) AS compression_moy_pct,
    printf('%.2f', AVG(r.duration_ms * 1.0 / p.generation_duration_ms)) AS vitesse_moy_x,
    printf('%.1f', SUM(p.generation_duration_ms) / 1000.0 / 60.0) AS temps_total_min
FROM rushes r
JOIN proxies p ON p.rush_id = r.id;
```

---

## 5. Commandes de Nettoyage

```bash
# Nettoyer la base avant un nouveau test
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/shared/data/prep_index.db '
DELETE FROM proxies;
DELETE FROM rushes;
DELETE FROM symbiotes;
DELETE FROM tasks;
DELETE FROM queue_state;
UPDATE workers_state SET current_task_id = NULL, current_file = NULL;
VACUUM;
'"

# Vérifier l'état
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/shared/data/prep_index.db '
SELECT \"Tasks: \" || COUNT(*) FROM tasks;
SELECT \"Rushes: \" || COUNT(*) FROM rushes;
SELECT \"Proxies: \" || COUNT(*) FROM proxies;
'"
```

---

## 6. Conclusions

### Impact de la Parallélisation
| Workers | Temps total | Gain | Observation |
|---------|-------------|------|-------------|
| 1 | | référence | |
| 2 | | | |
| 3 | | | |

### Recommandation Profil
| Usage | Profil recommandé | Raison |
|-------|------------------|--------|
| Tests workflow | | |
| Développement | | |
| Production NAS | | |

### Notes Finales


---

*Document généré le 13 décembre 2025 - O-GMIT B2 Prep*
