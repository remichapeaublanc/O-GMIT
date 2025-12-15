# AUDIT B2 PREP - Variables Hardcodées et Chemins

**Date:** 2025-12-11
**Version B2:** v0.5.0 (Développement ~50%)
**Objectif:** Identifier TOUTES les variables hardcodées pour migration future

---

## RÉSUMÉ EXÉCUTIF

| Catégorie | Nombre | Criticité |
|-----------|--------|-----------|
| Chemins NAS directs | 4 | **Haute** |
| Valeurs par défaut config | ~15 | Basse |
| Ports hardcodés | 3 | Moyenne |
| URLs API hardcodées | 3 | Moyenne |
| Intervalles polling | 4 | Basse |
| Config FFmpeg | 7 | Basse |
| CORS wildcard | 1 | **Sécurité** |

**Total: ~37 variables hardcodées identifiées**

---

## PROBLÈMES CRITIQUES IDENTIFIÉS

### 1. CHEMINS NAS DIRECTS DANS LE CODE

**Localisation:** `config.py:26-41`

```python
CONFIG_PATHS = [
    "/app/config/settings.yaml",                           # Docker mount ✅
    "/volume1/O-GMIT_Server/shared/config/settings.yaml",  # ❌ CHEMIN NAS DIRECT
    os.environ.get("CONFIG_DIR", "") + "/settings.yaml",
]
```

**Impact:** Ces chemins `/volume1/O-GMIT_Server/...` sont spécifiques au Synology actuel et empêcheront la migration vers un autre serveur.

**Recommandation:** Supprimer les chemins `/volume1/...` hardcodés. Utiliser uniquement:
1. `/app/config/` (chemin Docker standard)
2. Variable d'environnement CONFIG_DIR

---

### 2. CHEMIN NAS AUSSI DANS WORKER_META

**Localisation:** `worker-meta/src/worker_meta.py:41-42`

```python
CONFIG_PATH = os.environ.get("CONFIG_DIR", "/app/config") + "/file_categories.yaml"
CONFIG_PATH_LOCAL = "/Volumes/O-GMIT_Server/shared/config/file_categories.yaml"  # ❌
```

**Impact:** Le chemin macOS `/Volumes/O-GMIT_Server/...` est encore plus problématique - c'est un chemin de développement qui n'a rien à faire dans le code de production.

**Recommandation:** Supprimer complètement CONFIG_PATH_LOCAL.

---

### 3. CORS WILDCARD

**Localisation:** `main.py:83-89`

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ❌ PROBLÈME DE SÉCURITÉ
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**Impact:** Permet à n'importe quel site d'appeler l'API. En production, devrait être limité aux origines connues.

**Recommandation:** Charger les origines autorisées depuis settings.yaml (comme fait dans B1).

---

## FICHIERS AUDITÉS

```
/Volumes/O-GMIT_Server/prep/
├── api/src/
│   ├── main.py              # Point d'entrée FastAPI (~1050 lignes)
│   ├── config.py            # Configuration centralisée (~247 lignes)
│   ├── paths.py             # Gestion chemins (~168 lignes)
│   ├── database.py          # Base SQLite (~1800+ lignes)
│   └── [autres modules]
├── worker/src/
│   └── worker.py            # Worker Proxy FFmpeg (~855 lignes)
├── worker-meta/src/
│   └── worker_meta.py       # Worker Scan + Metadata (~845 lignes)
└── dash/src/
    └── services/api.ts      # Client API Dashboard (~242 lignes)
```

---

## DÉTAIL DES VARIABLES HARDCODÉES

### 1. CHEMINS (config.py, paths.py)

| Fichier | Ligne | Variable | Valeur par défaut | Problème |
|---------|-------|----------|-------------------|----------|
| config.py | 27 | CONFIG_PATHS[1] | `/volume1/O-GMIT_Server/...` | ❌ NAS direct |
| config.py | 33 | NETWORK_PATHS[1] | `/volume1/O-GMIT_Server/...` | ❌ NAS direct |
| config.py | 39 | CONSTANTS_PATHS[1] | `/volume1/O-GMIT_Server/...` | ❌ NAS direct |
| worker_meta.py | 42 | CONFIG_PATH_LOCAL | `/Volumes/O-GMIT_Server/...` | ❌ Mac direct |
| paths.py | 28 | data_mount | `/app/mnt_data` | ✅ OK via env |
| paths.py | 34 | legacy_prefix | `/nas` | ✅ OK via YAML |

---

### 2. URLS API HARDCODÉES

| Fichier | Ligne | Variable | Valeur par défaut |
|---------|-------|----------|-------------------|
| config.py | 114 | backup_api_url | `http://ogmit-backup-api:9001` |
| worker.py | 111 | PREP_API_URL | `http://ogmit-prep-api:9002` |
| worker_meta.py | 37 | API_URL | `http://ogmit-prep-api:9002` |

**Note:** Ces URLs utilisent les noms de containers Docker, ce qui est correct pour la communication inter-containers. Mais elles devraient être dans network.yaml pour cohérence.

---

### 3. CONFIGURATION FFmpeg (config.py, worker.py)

| Variable | Valeur défaut | Source |
|----------|---------------|--------|
| `ffmpeg_hwaccel` | `cpu` | config.py:121 |
| `ffmpeg_resolution` | `1280x720` | config.py:122 |
| `ffmpeg_codec` | `libx265` | config.py:123 |
| `ffmpeg_quality` | `25` | config.py:124 |
| `ffmpeg_container` | `mov` | config.py:125 |
| `ffmpeg_suffix` | `_Proxy` | config.py:126 |
| `ffmpeg_timeout` | `600` (10 min) | config.py:127 |

**Status:** ✅ Ces valeurs peuvent être surchargées via `settings.yaml` section `prep.ffmpeg`. Le système est bien conçu.

---

### 4. INTERVALLES ET TIMEOUTS

| Fichier | Ligne | Variable | Valeur | Source |
|---------|-------|----------|--------|--------|
| config.py | 130 | dashboard_poll_interval_ms | 5000 | Via constants.yaml ✅ |
| worker.py | 114 | POLL_INTERVAL | 5s | env POLL_INTERVAL |
| worker.py | 115 | MAX_CONCURRENT | 1 | env MAX_CONCURRENT |
| worker_meta.py | 38 | POLL_INTERVAL | 5s | env POLL_INTERVAL |
| worker_meta.py | 39 | MAX_CONCURRENT | 4 | env MAX_CONCURRENT |
| worker_meta.py | 40 | FFPROBE_TIMEOUT | 30s | env FFPROBE_TIMEOUT |

**Note:** Les workers utilisent correctement les variables d'environnement avec des valeurs par défaut raisonnables.

---

### 5. PORTS

| Fichier | Ligne | Variable | Valeur |
|---------|-------|----------|--------|
| config.py | 219 | API port default | 9002 |
| main.py | 11 | Port commentaire | 9002 |
| config.py | 225 | nas_ip default | 192.168.1.200 |

---

### 6. VERSIONS

| Fichier | Ligne | Version |
|---------|-------|---------|
| main.py | 49 | `VERSION = "2.0.0"` |

**Status:** ✅ Une seule version, pas d'incohérence.

---

## FICHIERS DE CONFIGURATION BIEN UTILISÉS

### /shared/config/settings.yaml

B2 utilise correctement ce fichier via `config.py`:
- `paths.data_mount`
- `paths.legacy_prefix`
- `prep.proxy_root`
- `prep.default_priority`
- `prep.backup_api.url`
- `prep.backup_api.timeout_seconds`
- `prep.ffmpeg.*`

### /shared/config/network.yaml

Utilisé pour:
- `network.nas_ip`
- `ports.prep.api`
- `ports.backup.api`
- `containers.backup.api`

### /shared/config/constants.yaml

Utilisé pour:
- `polling.dashboard_interval`

---

## POINTS POSITIFS

1. ✅ **config.py** - Architecture de configuration centralisée excellente
2. ✅ **PrepConfig dataclass** - Valeurs par défaut claires et surchargables
3. ✅ **paths.py** - Gestion propre du legacy `/nas/` → `/app/mnt_data/`
4. ✅ Variables d'environnement utilisées partout dans les workers
5. ✅ **dash/api.ts** - API_BASE = '/api' relatif, pas d'URL hardcodée
6. ✅ Les constantes FFmpeg sont surchargables via YAML
7. ✅ Priorité claire: env > YAML > défaut

---

## RECOMMANDATIONS PRIORITAIRES

### P0 - CRITIQUE (Pour migration serveur)

1. **Supprimer les chemins NAS directs** dans config.py:
   ```python
   # AVANT
   CONFIG_PATHS = [
       "/app/config/settings.yaml",
       "/volume1/O-GMIT_Server/...",  # À SUPPRIMER
       ...
   ]

   # APRÈS
   CONFIG_PATHS = [
       "/app/config/settings.yaml",
       os.environ.get("CONFIG_DIR", "/app/config") + "/settings.yaml",
   ]
   ```

2. **Supprimer CONFIG_PATH_LOCAL** dans worker_meta.py:42

### P1 - HAUTE (Sécurité)

3. **Remplacer CORS wildcard** par des origines configurables:
   ```python
   settings = get_settings()
   cors_origins = settings.get("cors", {}).get("allowed_origins", [])
   app.add_middleware(
       CORSMiddleware,
       allow_origins=cors_origins or ["http://localhost:*"],
       ...
   )
   ```

### P2 - MOYENNE

4. **Centraliser les URLs API des workers** dans network.yaml:
   ```yaml
   # network.yaml
   internal_urls:
     prep_api: "http://ogmit-prep-api:9002"
     backup_api: "http://ogmit-backup-api:9001"
   ```

5. **Ajouter config pour intervalles workers** dans constants.yaml:
   ```yaml
   workers:
     poll_interval_seconds: 5
     max_concurrent_proxy: 1
     max_concurrent_scan: 4
     ffprobe_timeout_seconds: 30
   ```

### P3 - BASSE

6. **Documenter les valeurs par défaut** dans le README ou CLAUDE.md

---

## CHECKLIST MIGRATION SERVEUR

Pour permettre une migration facile vers un nouveau serveur:

| Élément | Fichier actuel | Statut |
|---------|----------------|--------|
| Chemins config | config.py | **❌ Chemins NAS à supprimer** |
| Chemins data | paths.py | ✅ OK via env/YAML |
| URL Backup API | config.py | ✅ OK via env/YAML |
| URL Prep API | workers | ⚠️ À centraliser |
| Ports | network.yaml | ✅ OK |
| FFmpeg config | settings.yaml | ✅ OK |
| CORS origins | main.py | **❌ Wildcard à configurer** |
| Chemins Mac dev | worker_meta.py | **❌ À supprimer** |

---

## CONCLUSION

B2 Prep a une **excellente architecture de configuration** avec le pattern `config.py` et `PrepConfig`. Le problème principal est la **présence de chemins NAS/Mac directs** dans le code, résidus probables du développement.

**Actions immédiates requises:**
1. Supprimer les 4 chemins `/volume1/` et `/Volumes/` hardcodés
2. Configurer CORS correctement pour la sécurité

**Effort estimé:**
- Suppression chemins hardcodés: 15 minutes
- Configuration CORS: 30 minutes
- Centralisation URLs workers: 1 heure
- Total: ~2 heures de refactoring

---

*Rapport généré par Claude Code - 2025-12-11*
