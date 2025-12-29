# AUDIT GLOBAL O-GMIT - Variables Hardcodées et Chemins

**Date:** 2025-12-11
**Version globale:** v12.5.0
**Objectif:** Permettre la migration facile vers un nouveau serveur

---

## RÉSUMÉ EXÉCUTIF GLOBAL

| Brique | Variables hardcodées | Criticité max | Effort refactoring |
|--------|---------------------|---------------|-------------------|
| **B0 Hub** | ~25 | Haute | 2-3 heures |
| **B1 Backup** | ~60 | **CRITIQUE** | 4 heures |
| **B2 Prep** | ~37 | Haute | 2 heures |
| **TOTAL** | **~122** | **CRITIQUE** | **~8-9 heures** |

---

## PROBLÈMES CRITIQUES À CORRIGER EN PRIORITÉ

### 1. INCOHÉRENCE DATA_DIR (B1 Backup) - P0 URGENT

**Fichiers:** `state.py:259` vs `main.py:42`

```python
# state.py - FAUX
DATA_DIR = os.environ.get("DATA_DIR", "/volume1/O-GMIT_Data")

# main.py - CORRECT
DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
```

**Impact:** Peut causer des erreurs si DATA_DIR n'est pas défini dans docker-compose.yml.

**Action:** Harmoniser vers `/app/data` dans state.py.

---

### 2. CHEMINS NAS/MAC DIRECTS (B2 Prep) - P0 URGENT

**Fichiers:** `config.py:26-41`, `worker_meta.py:42`

```python
# Chemins NAS directs dans config.py
"/volume1/O-GMIT_Server/shared/config/settings.yaml"  # ❌

# Chemin Mac dans worker_meta.py
CONFIG_PATH_LOCAL = "/Volumes/O-GMIT_Server/..."  # ❌
```

**Impact:** Empêche la migration vers un autre serveur.

**Action:** Supprimer ces chemins, utiliser uniquement `/app/config/` et env CONFIG_DIR.

---

### 3. DUPLICATION PWA vs BACKEND (B1 Backup) - P0

**Problème:** La PWA (`config.js`) a ~15 constantes hardcodées qui DUPLIQUENT celles du backend.

```javascript
// PWA config.js - DUPLIQUÉ
const CHUNK_SIZE = 60 * 1024 * 1024;
const IGNORED_FILES = ['.DS_Store', ...];
// etc.
```

**Impact:** Risque de désynchronisation, modification nécessite redéploiement PWA.

**Action:** Créer endpoint `/api/config/constants` et charger depuis l'API.

---

### 4. CORS WILDCARD (B2 Prep) - P1 SÉCURITÉ

**Fichier:** `main.py:83-89`

```python
allow_origins=["*"]  # ❌ PROBLÈME DE SÉCURITÉ
```

**Action:** Charger les origines depuis settings.yaml.

---

## ANALYSE PAR BRIQUE

### B0 Hub (v0.2.0 - Prototype)

| Type | Quantité | Détail |
|------|----------|--------|
| Ports hardcodés | 10 | MODULES list dans main.py |
| Liste containers | 1 | OGMIT_CONTAINERS (11 noms) |
| Timeouts | 4 | Health check, Docker ops |
| Seuils alertes | 3 | CPU/Memory/Disk |
| Versions incohérentes | 3 | 0.1.0 vs 0.2.0 |
| Intervals polling | 2 | Frontend |

**Problème principal:** `main.py` n'utilise pas `network_config.py` qui existe pourtant.

**Rapport détaillé:** [hub/docs/AUDIT_B0_HARDCODED_2025-12-11.md](hub/docs/AUDIT_B0_HARDCODED_2025-12-11.md)

---

### B1 Backup (v1.5.0 - Production)

| Type | Quantité | Détail |
|------|----------|--------|
| Chemins hardcodés | 5 | Dont 1 CRITIQUE (state.py) |
| Constantes backend | ~25 | Bien structurées via constants.py |
| Constantes PWA | ~15 | DUPLIQUÉES du backend |
| Ports CORS | 3 | Hardcodés dans main.py |
| Timeouts | 8 | Dont 4 hardcodés |
| Versions | 2 | 12.0.0 vs v10.18 |

**Problème principal:** Duplication backend/PWA et incohérence DATA_DIR.

**Rapport détaillé:** [backup/docs/AUDIT_B1_HARDCODED_2025-12-11.md](backup/docs/AUDIT_B1_HARDCODED_2025-12-11.md)

---

### B2 Prep (v0.5.0 - Développement 50%)

| Type | Quantité | Détail |
|------|----------|--------|
| Chemins NAS/Mac | 4 | CRITIQUES - À supprimer |
| Config FFmpeg | 7 | Bien structurées |
| URLs API | 3 | Workers |
| Intervalles | 4 | Via env vars |
| CORS | 1 | Wildcard (*) |

**Problème principal:** Chemins `/volume1/` et `/Volumes/` hardcodés.

**Rapport détaillé:** [prep/docs/AUDIT_B2_HARDCODED_2025-12-11.md](prep/docs/AUDIT_B2_HARDCODED_2025-12-11.md)

---

## POINTS POSITIFS IDENTIFIÉS

### Architecture de configuration bien conçue

1. **B1 constants.py** - Pattern `get_constant(section, key, default)` excellent
2. **B2 config.py** - Dataclass `PrepConfig` avec surcharge env > YAML > défaut
3. **B0 network_config.py** - Module de lecture YAML (mais pas utilisé partout)

### Fichiers de configuration centralisés existants

```
/shared/config/
├── settings.yaml      # Configuration métier (URLs, chemins, etc.)
├── network.yaml       # Réseau (IP, ports, containers)
├── constants.yaml     # Constantes techniques (timeouts, tailles, etc.)
├── cameras.json       # Liste caméras
└── operators.json     # Liste opérateurs
```

### Bonne utilisation des variables d'environnement

- `NAS_ROOT_MOUNT_POINT` pour les chemins data
- `CONFIG_DIR` pour la configuration
- `DATA_DIR` pour les données runtime (sauf incohérence B1)

---

## CHECKLIST MIGRATION SERVEUR

Pour migrer O-GMIT vers un nouveau serveur (ex: Orico CF56 Pro), voici ce qui doit être corrigé:

| Élément | B0 Hub | B1 Backup | B2 Prep | Action globale |
|---------|--------|-----------|---------|----------------|
| IP NAS | ✅ | ✅ | ✅ | settings.yaml |
| Ports | ❌ | ⚠️ | ✅ | network.yaml |
| Containers | ❌ | ✅ | ✅ | containers.yaml (à créer) |
| Chemins data | ✅ | **❌** | ✅ | Harmoniser DATA_DIR |
| Chemins config | ✅ | ✅ | **❌** | Supprimer /volume1/ |
| CORS | ⚠️ | ⚠️ | **❌** | settings.yaml |
| Constantes PWA | N/A | **❌** | N/A | Endpoint API |

---

## TODO DEMAIN (PRIORISATION)

### PHASE 1 - CRITIQUES (2 heures)

1. [ ] **B1 state.py:259** - Changer `/volume1/O-GMIT_Data` → `/app/data`
2. [ ] **B2 config.py** - Supprimer les 3 chemins `/volume1/O-GMIT_Server/...`
3. [ ] **B2 worker_meta.py** - Supprimer CONFIG_PATH_LOCAL

### PHASE 2 - HAUTE PRIORITÉ (3 heures)

4. [ ] **B2 main.py** - Configurer CORS proprement (charger depuis settings.yaml)
5. [ ] **B0 main.py** - Utiliser `network_config.py` pour MODULES
6. [ ] **B1** - Créer endpoint `/api/config/constants` pour la PWA

### PHASE 3 - MOYENNE PRIORITÉ (2 heures)

7. [ ] **B0** - Créer `/shared/config/containers.yaml`
8. [ ] **B1 main.py** - Déplacer ports CORS vers network.yaml
9. [ ] **B0/B1/B2** - Harmoniser les versions (constante unique)

### PHASE 4 - BASSE PRIORITÉ (1 heure)

10. [ ] **B0/B1** - Déplacer timeouts/seuils vers constants.yaml
11. [ ] **B1** - Modifier PWA pour charger constantes depuis API
12. [ ] Documentation des valeurs par défaut

---

## FICHIERS DE CONFIGURATION À MODIFIER

### /shared/config/settings.yaml (à compléter)

```yaml
# Ajouter section CORS
cors:
  allowed_origins:
    - "http://192.168.1.200:8501"
    - "http://192.168.1.200:8502"
    - "http://192.168.1.200:8010"
    - "http://localhost:5173"  # Dev Vite
```

### /shared/config/containers.yaml (à créer)

```yaml
# Noms des containers Docker
containers:
  hub: "ogmit-hub"
  backup:
    api: "ogmit-backup-api"
    dash: "ogmit-backup-dash"
    pwa: "ogmit-backup-pwa"
  prep:
    api: "ogmit-prep-api"
    dash: "ogmit-prep-dash"
    worker_meta: "ogmit-prep-worker-meta"
    worker_proxy: "ogmit-prep-worker-proxy"
  notes:
    api: "ogmit-notes-api"
    pwa: "ogmit-notes-pwa"
  edit:
    api: "ogmit-edit-api"
    dash: "ogmit-edit-dash"
```

### /shared/config/constants.yaml (à compléter)

```yaml
# Ajouter section Hub
hub:
  version: "0.2.0"
  timeouts:
    health_check_seconds: 5
    docker_restart_seconds: 30
    docker_stop_seconds: 30
  alerts:
    cpu_warning_percent: 80
    memory_warning_percent: 85
    disk_critical_percent: 90
  polling:
    overview_interval_ms: 5000
    containers_interval_ms: 15000

# Ajouter section Workers
workers:
  poll_interval_seconds: 5
  max_concurrent_proxy: 1
  max_concurrent_scan: 4
  ffprobe_timeout_seconds: 30
```

---

## CONCLUSION

L'audit révèle **~122 variables hardcodées** réparties sur les 3 briques. Les problèmes les plus critiques sont:

1. **L'incohérence DATA_DIR** dans B1 (risque de bug)
2. **Les chemins NAS/Mac directs** dans B2 (bloque migration)
3. **La duplication PWA/Backend** dans B1 (dette technique)
4. **Le CORS wildcard** dans B2 (sécurité)

L'architecture de configuration existe et est bien pensée (`constants.py`, `config.py`, fichiers YAML partagés). Le travail consiste principalement à **utiliser cette architecture de manière cohérente** dans tout le code.

**Effort total estimé:** 8-9 heures de refactoring réparties en 4 phases.

**Bénéfice:** Migration vers nouveau serveur simplifiée, configuration centralisée, maintenance facilitée.

---

*Synthèse générée par Claude Code - 2025-12-11*
