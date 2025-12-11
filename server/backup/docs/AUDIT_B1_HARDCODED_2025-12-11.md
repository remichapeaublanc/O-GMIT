# AUDIT B1 BACKUP - Variables Hardcodées et Chemins

**Date:** 2025-12-11
**Version B1:** v1.5.0 (Production)
**Objectif:** Identifier TOUTES les variables hardcodées pour migration future

---

## RÉSUMÉ EXÉCUTIF

| Catégorie | Nombre | Criticité |
|-----------|--------|-----------|
| Chemins hardcodés (backend) | 5 | **Haute** |
| Constantes hardcodées (backend) | ~25 | Moyenne |
| Ports hardcodés (backend) | 3 | Moyenne |
| Timeouts hardcodés (backend) | 8 | Basse |
| Constantes PWA (frontend) | ~15 | **Haute** |
| Versions incohérentes | 2 | Moyenne |
| Chemin "/nas/" legacy | 1 | Info |
| Chemin critique différent | 1 | **CRITIQUE** |

**Total: ~60 variables hardcodées identifiées**

---

## PROBLÈME CRITIQUE IDENTIFIÉ

### INCOHÉRENCE DE CHEMIN DATA_DIR

**Localisation:** `state.py:259`

```python
# state.py ligne 259
DATA_DIR = os.environ.get("DATA_DIR", "/volume1/O-GMIT_Data")

# MAIS dans main.py ligne 42
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
```

**Impact:** Ces deux valeurs par défaut sont DIFFÉRENTES !
- `main.py` utilise `/app/data` (chemin Docker)
- `state.py` utilise `/volume1/O-GMIT_Data` (chemin NAS direct)

**Recommandation URGENTE:** Harmoniser vers `/app/data` dans les deux fichiers et s'assurer que la variable d'environnement DATA_DIR est toujours définie dans docker-compose.yml.

---

## FICHIERS AUDITÉS

```
/Volumes/O-GMIT_Server/backup/
├── api/src/
│   ├── main.py             # Point d'entrée FastAPI (~217 lignes)
│   ├── constants.py        # Constantes centralisées (~144 lignes)
│   ├── paths.py            # Gestion chemins (~182 lignes)
│   ├── state.py            # État jobs (~1429 lignes)
│   ├── auth.py             # Authentification (~280 lignes)
│   └── [autres modules]
├── pwa/js/
│   ├── config.js           # Configuration PWA (~768 lignes)
│   └── http.js             # Communication HTTP (~213 lignes)
└── dash/src/
    └── services/api.ts     # Client API Dashboard (~319 lignes)
```

---

## DÉTAIL DES VARIABLES HARDCODÉES

### 1. BACKEND PYTHON - CHEMINS

| Fichier | Ligne | Variable | Valeur par défaut | Action |
|---------|-------|----------|-------------------|--------|
| main.py | 42 | `DATA_DIR` | `/app/data` | ✅ OK (env) |
| main.py | 75 | `NAS_ROOT_MOUNT_POINT` | `/app/mnt_data` | ✅ OK (env NAS_MOUNT) |
| main.py | 78 | `CONFIG_FILE` | `/app/config/settings.yaml` | ✅ OK (env CONFIG_FILE_PATH) |
| constants.py | 19 | `CONFIG_DIR` | `/app/config` | ⚠️ Fallback hardcodé |
| paths.py | 22 | `DATA_MOUNT` | `/app/mnt_data` | ✅ OK (env NAS_ROOT_MOUNT_POINT) |
| state.py | 259 | `DATA_DIR` | `/volume1/O-GMIT_Data` | **❌ CRITIQUE - Différent!** |

**Chemin legacy /nas/:**
- `paths.py:23` - `LEGACY_PREFIX = "/nas"` - C'est intentionnel pour la migration d'anciens chemins

---

### 2. BACKEND PYTHON - CONSTANTES (constants.py)

Ces constantes ont des valeurs par défaut mais peuvent être surchargées via `/config/constants.yaml`:

| Variable | Valeur défaut | Section YAML |
|----------|---------------|--------------|
| `CHUNK_SIZE_DEFAULT` | 60 MB | upload.chunk_size_bytes |
| `UPLOAD_TIMEOUT_HOURS` | 24 | upload.timeout_hours |
| `MAX_UPLOAD_SIZE_GB` | 500 | upload.max_size_gb |
| `MAX_CONCURRENT_UPLOADS` | 10 | upload.max_concurrent |
| `QUICK_HASH_SAMPLE_SIZE` | 1 MB | hash.sample_size_bytes |
| `QUICK_HASH_THRESHOLD` | 50 MB | hash.threshold_bytes |
| `WAL_COMPACTION_INTERVAL` | 300 | state.wal_compaction_interval |
| `PROGRESS_UPDATE_THRESHOLD` | 5 | state.progress_update_threshold |
| `PWA_POLLING_INTERVAL` | 1.5 | polling.pwa_interval |
| `DASHBOARD_POLLING_INTERVAL` | 2.5 | polling.dashboard_interval |
| `AGENT_POLLING_INTERVAL` | 2.0 | polling.agent_interval |
| `AGENT_MACOS_DISCONNECTION_TIMEOUT` | 20 | timeouts.agent_macos.disconnection |
| `AGENT_PWA_DISCONNECTION_TIMEOUT` | 10 | timeouts.agent_pwa.disconnection |
| `CANCELLING_AUTO_TIMEOUT` | 30 | timeouts.cancelling.auto_cancel |
| `CLEANUP_INACTIVE_AGENTS_TIMEOUT` | 3600 | timeouts.cleanup.inactive_agents |
| `ETA_SMOOTHING_ALPHA` | 0.05 | eta.smoothing_alpha |
| `TRANSFER_SCAN_INTERVAL` | 10 | transfer_scan.interval_seconds |
| `CONFIG_LISTS_CACHE_TTL` | 120 | cache.config_lists_ttl |
| `STATE_CACHE_TTL` | 5 | cache.state_ttl |
| `IGNORED_DIRS` | (liste) | ignored.directories |
| `IGNORED_FILES` | (liste) | ignored.files |
| `IGNORED_PREFIXES` | (liste) | ignored.prefixes |
| `IGNORE_VOLUMES` | (liste) | ignored.volumes |

**Status:** ✅ Ces constantes utilisent le pattern `get_constant(section, key, default)` ce qui est correct. Le problème est qu'elles sont dupliquées dans la PWA.

---

### 3. BACKEND PYTHON - TIMEOUTS DANS STATE.PY

| Ligne | Variable | Valeur | Source |
|-------|----------|--------|--------|
| 50 | `PWA_JOB_TIMEOUT` | 30s | env PWA_JOB_TIMEOUT |
| 53 | `TEMP_FOLDER_CLEANUP_TIMEOUT` | 86400s (24h) | env |
| 54 | `TEMP_FOLDER_CLEANUP_INTERVAL` | 3600s | env |
| 127 | `DASHBOARD_SESSION_TIMEOUT` | 15s | **Hardcodé** |
| 132 | `PWA_SESSION_TIMEOUT` | 30s | **Hardcodé** |
| 143 | Backup interval | 86400s | **Hardcodé** (sleep) |
| 171 | Cleanup interval | 60s | **Hardcodé** (sleep) |

---

### 4. BACKEND PYTHON - PORTS CORS (main.py)

```python
# main.py ligne 108
local_ports = [8010, 8501, 8080]  # HARDCODÉ

# main.py lignes 124-128 (fallback)
origins = [
    "http://localhost:8080",
    "http://localhost:8501",
    "http://localhost:5173",  # Vite dev server
]
```

**Recommandation:** Déplacer vers `network.yaml` ou `settings.yaml`

---

### 5. BACKEND PYTHON - LOG ROTATION (main.py)

```python
# main.py lignes 61-66
file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=5 * 1024 * 1024,  # 5 Mo - HARDCODÉ
    backupCount=3,              # HARDCODÉ
    encoding='utf-8'
)
```

**Recommandation:** Ajouter dans `constants.yaml`:
```yaml
logging:
  max_bytes: 5242880
  backup_count: 3
```

---

### 6. PWA - CONSTANTES DUPLIQUÉES (config.js)

**PROBLÈME MAJEUR:** La PWA a ses propres constantes qui DUPLIQUENT celles du backend !

| Variable PWA | Valeur | Équivalent Backend | Match? |
|--------------|--------|-------------------|--------|
| `CHUNK_SIZE` | 60 MB | `CHUNK_SIZE_DEFAULT` | ✅ |
| `RETRY_ATTEMPTS` | 5 | - | ❌ Pas dans backend |
| `RETRY_DELAY_BASE` | 5000 ms | - | ❌ Pas dans backend |
| `RETRY_DELAY_MAX` | 5000 ms | - | ❌ Pas dans backend |
| `DUPLICATE_HISTORY_DAYS` | 90 | - | ❌ Pas dans backend |
| `QUICK_HASH_SAMPLE_SIZE` | 1 MB | `QUICK_HASH_SAMPLE_SIZE` | ✅ |
| `QUICK_HASH_THRESHOLD` | 50 MB | `QUICK_HASH_THRESHOLD` | ✅ |
| `IGNORED_FILES` | (liste) | `IGNORED_FILES` | ✅ |
| `IGNORED_PREFIXES` | (liste) | `IGNORED_PREFIXES` | ✅ |
| `IGNORED_DIRS` | (liste) | `IGNORED_DIRS` | ✅ |
| `PWA_HEARTBEAT_INTERVAL` | 10000 ms | - | ❌ Pas dans backend |
| `dateConfig.max_days_past` | 20 | - | ❌ Pas dans backend |

**Recommandation CRITIQUE:** La PWA devrait charger ces constantes depuis l'API (`/api/config/constants`) au lieu de les avoir hardcodées. Cela permettrait:
1. Une source de vérité unique (backend)
2. Modification sans redéploiement PWA
3. Cohérence garantie

---

### 7. PWA - TIMEOUTS (http.js)

```javascript
// http.js ligne 29
timeout = 30000  // 30 secondes - default

// http.js lignes 88-89
const SSE_MAX_RECONNECT_ATTEMPTS = 5;
const SSE_RECONNECT_DELAY = 2000;  // 2 secondes
```

---

### 8. VERSIONS INCOHÉRENTES

| Fichier | Ligne | Version | Contexte |
|---------|-------|---------|----------|
| main.py | 135 | `12.0.0` | FastAPI version |
| main.py | 208 | `v10.18` | Log message |

**Action:** Créer une constante VERSION unique ou la charger depuis settings.yaml.

---

## FICHIERS DE CONFIGURATION EXISTANTS

### /shared/config/constants.yaml (Source de vérité backend)

Ce fichier existe et est correctement utilisé par `constants.py`. Structure:
```yaml
upload:
  chunk_size_bytes: 62914560
  timeout_hours: 24
  max_size_gb: 500
  max_concurrent: 10
hash:
  sample_size_bytes: 1048576
  threshold_bytes: 52428800
# ... etc
```

### /shared/config/settings.yaml

Contient la configuration réseau et URLs. Utilisé par main.py pour CORS.

---

## POINTS POSITIFS

1. ✅ **constants.py** - Pattern `get_constant(section, key, default)` est excellent
2. ✅ **paths.py** - Gestion propre des chemins legacy /nas/ → /app/mnt_data
3. ✅ Variables d'environnement utilisées pour les chemins critiques
4. ✅ **auth.py** - Pas de hardcoding, charge depuis tokens.yaml
5. ✅ **dash/api.ts** - API_BASE = '/api' relatif (pas d'URL hardcodée)
6. ✅ Les constantes backend peuvent être surchargées via YAML

---

## RECOMMANDATIONS PRIORITAIRES

### P0 - CRITIQUE

1. **Harmoniser DATA_DIR** dans state.py ligne 259
   - Changer `/volume1/O-GMIT_Data` → `/app/data`
   - S'assurer que docker-compose.yml définit DATA_DIR

2. **Centraliser les constantes PWA**
   - Créer endpoint `/api/config/constants`
   - La PWA charge les constantes au démarrage au lieu de les avoir hardcodées

### P1 - HAUTE

3. **Déplacer les ports CORS** vers network.yaml ou settings.yaml

4. **Ajouter config log rotation** dans constants.yaml
   ```yaml
   logging:
     max_bytes: 5242880
     backup_count: 3
   ```

5. **Harmoniser les versions** - Créer constante VERSION unique

### P2 - MOYENNE

6. **Déplacer timeouts state.py** vers constants.yaml:
   ```yaml
   sessions:
     dashboard_timeout_seconds: 15
     pwa_timeout_seconds: 30
   ```

7. **Déplacer intervalles de cleanup** vers constants.yaml:
   ```yaml
   cleanup:
     backup_interval_seconds: 86400
     pwa_jobs_interval_seconds: 60
   ```

### P3 - BASSE

8. **SSE timeouts** - Déplacer vers constants.yaml
9. **Retry config PWA** - Charger depuis API

---

## CHECKLIST MIGRATION SERVEUR

Pour permettre une migration facile vers un nouveau serveur:

| Élément | Fichier actuel | Fichier cible | Statut |
|---------|----------------|---------------|--------|
| IP NAS | settings.yaml | settings.yaml | ✅ OK |
| Ports | main.py (CORS) | network.yaml | ⚠️ À migrer |
| DATA_DIR | env + fallback | Harmoniser | **❌ CRITIQUE** |
| Constantes upload | constants.yaml | constants.yaml | ✅ OK |
| Constantes PWA | config.js | API endpoint | ❌ À créer |
| Timeouts sessions | state.py | constants.yaml | ⚠️ À migrer |
| Log rotation | main.py | constants.yaml | ⚠️ À migrer |

---

## CONCLUSION

B1 Backup est **bien structuré** avec le pattern `constants.py` qui centralise les constantes backend. Le problème majeur est la **duplication** entre le backend Python et la PWA JavaScript.

**Actions immédiates requises:**
1. Corriger l'incohérence DATA_DIR (state.py vs main.py)
2. Planifier la migration des constantes PWA vers un endpoint API

**Effort estimé:**
- Correction DATA_DIR: 15 minutes
- Endpoint /api/config/constants: 2-3 heures
- Migration ports CORS: 30 minutes
- Total: ~4 heures de refactoring

---

*Rapport généré par Claude Code - 2025-12-11*
