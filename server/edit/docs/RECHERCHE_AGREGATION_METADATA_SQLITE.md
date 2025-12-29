# Rapport de Recherche Technique : Architecture d'Agrégation de Métadonnées et Sérialisation de Timelines pour le Projet O-GMIT

## 1. Introduction et Contexte Architectural

La convergence des flux de post-production modernes vers des volumes de données massifs impose une refonte fondamentale des méthodologies d'ingestion et d'organisation des médias. Le projet O-GMIT se positionne comme une réponse architecturale critique aux défis posés par l'agrégation de métadonnées hétérogènes provenant de systèmes d'acquisition numérique avancés, spécifiquement les écosystèmes Sony Cinema Line (FX6, FX3) et DJI Pro (Ronin 4D).

L'objectif central est de transformer des listes de fichiers bruts en structures narratives cohérentes (appelées "Scènes") directement au niveau de la couche de données, avant même leur import dans un logiciel de montage non linéaire (NLE) tel qu'Adobe Premiere Pro.

Ce rapport détaille une stratégie technique exhaustive pour l'implémentation d'un pipeline d'ingestion basé sur SQLite, incluant :
- L'optimisation des requêtes SQLite pour le traitement de séries temporelles massives
- L'analyse des structures de fichiers propriétaires Sony et DJI
- La résolution des conflits d'adressage de fichiers entre Linux (backend) et Windows (frontend)
- La sérialisation conforme aux spécifications XML FCP7

---

## 2. Architecture de Base de Données : SQLite pour la Haute Volumétrie

### 2.1. Conception du Schéma et Typage des Données

Pour garantir des performances optimales, le schéma de la base de données doit être rigoureusement optimisé pour la localité des données. SQLite utilise un stockage basé sur des arbres B (B-Trees). La clé primaire détermine l'ordre physique des données sur le disque.

**Table 1 : Spécification du Schéma source_media**

| Champ | Type | Justification Technique |
|-------|------|------------------------|
| media_id | INTEGER PRIMARY KEY | Clé primaire alias du ROWID pour un accès O(1) |
| file_uuid | TEXT (UUID) | Identifiant unique universel (ex: UMID Sony) |
| camera_id | TEXT | Identifiant de la caméra. Crucial pour le partitionnement |
| absolute_start_ts | INTEGER | Timestamp Unix (epoch). Plus performant que ISO8601 pour le tri |
| duration_sec | REAL | Durée précise en secondes (avec microsecondes) |
| frame_rate | REAL | Cadence d'images, nécessaire pour conversion TC ↔ Timestamp |
| unc_path_linux | TEXT | Chemin d'accès absolu sur le serveur (Backend) |
| sidecar_manifest | JSON | Blob JSON listant les fichiers compagnons (.XML,.LRF,.BIM) |

**Important :** Éviter les types de données complexes pour les colonnes de tri. L'utilisation d'entiers (INTEGER) pour les timestamps permet des comparaisons numériques directes, beaucoup plus rapides que les comparaisons de chaînes lexicographiques pour dates ISO8601.

### 2.2. Stratégie d'Indexation Composite

La performance des algorithmes de regroupement dépend de l'efficacité de l'indexation. L'index optimal suit la logique de la clause OVER des fonctions de fenêtrage :

```sql
CREATE INDEX idx_camera_time ON source_media (camera_id, absolute_start_ts);
```

Cet index est un "Covering Index" pour la phase de tri, permettant un parcours séquentiel sans opération de tri en mémoire.

### 2.3. Optimisations Système : WAL et Synchronisation

Pour un système qui peut ingérer des données (écritures) tout en générant des timelines (lectures), l'activation du **Write-Ahead Logging (WAL)** est une exigence non négociable.

**Configuration pragmatique pour O-GMIT :**

```sql
PRAGMA journal_mode = WAL;           -- Active la concurrence optimisée
PRAGMA synchronous = NORMAL;         -- Réduit les appels fsync()
PRAGMA mmap_size = 30000000000;      -- Mappe la base en mémoire si RAM suffisante
```

---

## 3. Algorithmique Temporelle : Regroupement par Scènes via SQL

Le cœur fonctionnel du projet O-GMIT est la transformation de données discrètes (clips vidéo) en données sémantiques (scènes). Une "scène" est définie par une unité temporelle de tournage.

### 3.1. Théorie du "Sessionization" et Fonctions de Fenêtrage

L'approche algorithmique repose sur la technique de "Sessionization" utilisant les fonctions de fenêtrage SQL (LAG, LEAD, SUM OVER) disponibles dans SQLite 3.25+.

L'algorithme se déroule en trois passes logiques (CTEs) :

1. **Calcul du Delta (Lagging) :** Différence entre start_time et prev_end_time de la même caméra
2. **Détection de Rupture (Flagging) :** Si delta > seuil θ (ex: 300 secondes), marquer comme nouvelle scène
3. **Agrégation Cumulative (Summing) :** Somme cumulative des marqueurs pour attribuer scene_id

### 3.2. Implémentation SQL Détaillée

```sql
WITH CalculatedGaps AS (
    SELECT
        media_id,
        camera_id,
        absolute_start_ts,
        (absolute_start_ts + duration_sec) AS absolute_end_ts,
        file_uuid,
        -- Récupération de la fin du clip précédent dans le même groupe de caméra
        LAG(absolute_start_ts + duration_sec, 1, 0) OVER (
            PARTITION BY camera_id
            ORDER BY absolute_start_ts ASC
        ) AS prev_end_ts
    FROM source_media
),
SceneBoundaries AS (
    SELECT
        *,
        -- Logique de seuil : Si l'écart > 300s (5 min), c'est une nouvelle scène.
        CASE
            WHEN (absolute_start_ts - prev_end_ts) > 300 OR prev_end_ts = 0
            THEN 1
            ELSE 0
        END AS is_new_scene
    FROM CalculatedGaps
),
SceneGrouping AS (
    SELECT
        *,
        -- Somme cumulative pour générer l'ID de scène
        SUM(is_new_scene) OVER (
            PARTITION BY camera_id
            ORDER BY absolute_start_ts ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS local_scene_id
    FROM SceneBoundaries
)
-- Projection finale pour l'application
SELECT
    media_id,
    camera_id,
    local_scene_id,
    absolute_start_ts,
    file_uuid
FROM SceneGrouping;
```

**Contraintes algorithmiques :**

- **Partitionnement par Caméra :** La clause `PARTITION BY camera_id` est critique. Chaque caméra est un flux temporel indépendant.
- **Gestion des Chevauchements :** Pour créer des "Scènes Globales" (toutes caméras), une étape de fusion d'intervalles (Interval Merging) est nécessaire.

### 3.3. Seuillage Dynamique

L'algorithme dépend du paramètre θ (seuil). Une valeur fixe est souvent insuffisante :
- Documentaire animalier : 30 minutes peut être normal
- Clip musical : 30 secondes est un gouffre

**Recommandation :** Seuil paramétrable par l'utilisateur ou déduit statistiquement (moyenne des écarts + 2 écarts-types).

---

## 4. Gestion de l'Écosystème de Fichiers Sony (XAVC/FX Series)

### 4.1. Topologie du Répertoire XDROOT

Structure standard d'une carte Sony Cinema Line :

```
XDROOT/
├── Clip/
│   ├── C0001.MXF       (Essence Audio/Vidéo)
│   ├── C0001M01.XML    (Métadonnées Non-Destructives)
│   ├── C0001R01.BIM    (Métadonnées Temps Réel / Real-Time)
│   └── C0001.RSV       (Réserve pour la récupération)
├── General/
└── Thmbnl/
```

### 4.2. Le Rôle Critique des Fichiers Compagnons (Sidecars)

**Le Fichier XML (*M01.XML) :**
- **UMID (Unique Material Identifier) :** Identifiant unique SMPTE du clip
- **Informations de l'objectif :** Ouverture, focale, modèle
- **Métadonnées de couleur :** LUT appliquée, espace colorimétrique (S-Log3, S-Gamut3)
- **Spanning :** Relation entre segments si clip > 4Go

**Le Fichier BIM (*R01.BIM) :**
- Données gyroscopiques pour stabilisation post-production
- Coordonnées GPS dynamiques

**Conséquence pour O-GMIT :** Si le système déplace le fichier .MXF sans le .BIM, la stabilisation gyroscopique est définitivement perdue.

### 4.3. Règle de Gestion Critique

**Ne jamais renommer les fichiers sources Sony au niveau du système de fichiers.** Le nom `C0001.MXF` est référencé à l'intérieur du fichier `C0001M01.XML`. Si renommé, le lien est brisé ("Media Offline").

Le renommage doit être **virtuel** : appliqué uniquement dans la base de données SQLite (champ `display_name`) et injecté dans le XML de la timeline (balise `<name>`).

---

## 5. Gestion de l'Écosystème de Fichiers DJI (Ronin 4D/Mavic)

### 5.1. Fichiers LRF (Low Resolution File)

Les appareils DJI génèrent un fichier `.LRF` à côté du fichier principal (.MOV/.MP4).

- **Nature :** Fichier vidéo H.264 en 720p (renommable en .MP4)
- **Utilité pour O-GMIT :** **Proxies natifs** pour montage fluide avant bascule sur 4K/6K/8K
- **Stratégie :** Indexer les .LRF comme attributs enfants du média principal (`proxy_path`), pas comme médias indépendants

### 5.2. Métadonnées Télémétriques (.SRT)

DJI utilise des fichiers `.SRT` pour stocker la télémétrie (altitude, vitesse, ISO, Shutter, GPS) synchronisée avec la vidéo.

**Extraction pour O-GMIT :**
- Timestamp de création exact (plus fiable que date de modification fichier)
- Coordonnées GPS pour regroupement géographique potentiel

---

## 6. Interopérabilité des Chemins de Fichiers : Linux vers Windows

### 6.1. Le Format "Quadruple Slash" et l'Encodage URI

Pour garantir la compatibilité avec Premiere Pro, un chemin UNC `\\nas01\share\clip.mxf` doit utiliser la notation à **quatre slashes** :

```
file:////nas01/share/clip.mxf
```

**Tableau 2 : Matrice de Traduction des Chemins**

| Source (Backend Linux) | Cible (XML Windows) | Syntaxe XML (<pathurl>) |
|------------------------|---------------------|-------------------------|
| /mnt/storage/proj/file.mov | \\nas-server\proj\file.mov | `file:////nas-server/proj/file.mov` |
| /home/user/media/file.mov | C:\Users\Edit\file.mov | `file://localhost/C:/Users/Edit/file.mov` |

### 6.2. Encodage et Caractères Spéciaux

Le chemin dans `<pathurl>` doit être encodé URL (Percent-encoding) :
- Espace → `%20`
- Accent é → `%C3%A9` (UTF-8)
- **Attention :** Les slashes `/` ne doivent PAS être encodés

**Implémentation Python :**

```python
# Exemple de transformation
path_linux = "/mnt/nas/Projet O-GMIT/Rushes/C001.MXF"
# 1. Remplacer la racine de montage par le serveur UNC
path_unc_raw = path_linux.replace("/mnt/nas", "//nas-server")
# 2. Encodage URL (en préservant les slashes et le protocole)
# Résultat : file:////nas-server/Projet%20O-GMIT/Rushes/C001.MXF
```

---

## 7. Stratégie de Génération XML (FCP7/xmeml)

### 7.1. Structure Hiérarchique et UUIDs

- **Root (`<xmeml>`)** : Conteneur global
- **Project (`<project>`)** : Le projet Premiere
- **Bin (`<bin>`)** : Correspond à une "Scène" identifiée par SQLite
  - Nom informatif : `Scene_[ID]_[Date]_[Caméras présentes]`
- **Clip (`<clip>`)** : Élément atomique
  - **UUID unique obligatoire** pour chaque `<clip>`. Deux clips avec même UUID = conflits

### 7.2. Gestion des Métadonnées Étendues

| Balise | Contenu |
|--------|---------|
| `<name>` | Nom du fichier ou nom sémantique |
| `<duration>` | En frames (`duration_sec * frame_rate`) |
| `<rate>` | Base de temps (25, 24, 30, ou NTSC 29.97) |
| `<ntsc>` | TRUE/FALSE pour NTSC Drop Frame |
| `<masterclipid>` | ID du Master Clip pour références multiples |
| `<logginginfo>` | Descriptions, notes de scène |

---

## 8. Conclusion et Recommandations Opérationnelles

### Règles Critiques pour O-GMIT :

1. **Vérification Stricte des Paires :** Refuser de valider un média Sony sans son XML compagnon
2. **Universalité des Chemins :** Adoption exclusive de la syntaxe UNC `file:////`
3. **Proxy Hybride :** Exploitation des fichiers .LRF DJI comme proxies déclarés (sans transcodage)
4. **Renommage Virtuel :** Jamais physique, toujours en base de données

---

## Sources

1. SQL Window Functions | Advanced SQL - ThoughtSpot
2. SQLite Optimizations For Ultra High-Performance - PowerSync
3. SQL Optimization to handle > 1 Million records - Medium
4. SQLite slowing down after millions of rows - Stack Overflow
5. SQLite performance on large tables - Stack Overflow
6. Can SQLite handle 90 million records? - Stack Overflow
7. Cluster-based Video Summarization - arXiv
8. Algorithm for detecting clusters in time series - Stack Overflow
9. SQL Window Functions for Time-Based Event Tracking
10. Merge overlapping intervals in pandas - Stack Overflow
11. SQL Time-Series Window Functions - DataLemur
12. Merge Intervals Algorithm - Algocademy
13. pandas.Interval.overlaps documentation
14. Clustering with Confidence - Medium
15. What are the .BIM sidecar files - Creative COW
16. Importance of xml and bin files - Sony Community
17. XML Sidecar files usage - Reddit r/videography
18. XDROOT file structure in Premiere Pro - Sony Community
19. About ".LRF" Files - DJI Support
20. What are DJI LRF Files? - YouTube
21. DJI SRT Flight Data Viewer
22. What are the SRT Files from DJI Drone - YouTube
23. PRORES RAW from DJI Ronin 4D workflow - Reddit
24. Create UNC file paths in WIN - Edit Specialists
25. Final Cut Pro 7 XML Export - VidiEditor
26. URL-encoded UNC paths - Microsoft Learn
27. Convert UNC path to File URI - Super User
28. Convert UNC path in Python - Stack Overflow
29. Migrate projects from Final Cut Pro to Premiere Pro - Adobe Help
30. Final Cut Pro 7 XML Interchange Format - Apple Developer
