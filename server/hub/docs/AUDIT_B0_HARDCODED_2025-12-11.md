# AUDIT B0 HUB - Variables Hardcodées et Chemins

**Date:** 2025-12-11
**Version B0:** v0.2.0
**Objectif:** Identifier TOUTES les variables hardcodées pour migration future

---

## RÉSUMÉ EXÉCUTIF

| Catégorie | Nombre | Criticité |
|-----------|--------|-----------|
| Chemins hardcodés | 2 | Moyenne |
| Ports hardcodés | 10 | **Haute** |
| Timeouts hardcodés | 4 | Basse |
| Listes containers hardcodées | 1 | **Haute** |
| Seuils alertes hardcodés | 3 | Basse |
| Versions incohérentes | 3 | Moyenne |
| Intervalles polling | 2 | Basse |

**Total: 25 variables hardcodées identifiées**

---

## FICHIERS AUDITÉS

```
/Volumes/O-GMIT_Server/hub/
├── src/
│   ├── main.py              # ~1312 lignes - Backend + UI HTML intégrée
│   └── network_config.py    # ~204 lignes - Configuration réseau
├── Dockerfile               # Build container
└── requirements.txt         # Dépendances Python
```

---

## DÉTAIL DES VARIABLES HARDCODÉES

### 1. CHEMINS HARDCODÉS

| Fichier | Ligne | Variable | Valeur | Action recommandée |
|---------|-------|----------|--------|-------------------|
| main.py | 43 | `CONFIG_FILE` | `/app/shared/config/settings.yaml` | ✅ OK - Chemin Docker correct |
| network_config.py | 21 | `NETWORK_CONFIG_FILE` | `/app/shared/config/network.yaml` | ✅ OK - Via CONFIG_DIR env |
| main.py | 342 | `DOCKER_SOCKET` | `/var/run/docker.sock` | ⚠️ Ajouter env DOCKER_SOCKET |

**Note:** Aucun chemin `/nas/` fictif trouvé dans B0 Hub.

---

### 2. PORTS HARDCODÉS (CRITIQUE)

| Fichier | Ligne | Module | Port | Action recommandée |
|---------|-------|--------|------|-------------------|
| main.py | 69, 72 | upload-web (ui_url, port) | 8010 | Centraliser dans network.yaml |
| main.py | 80, 83 | backup (ui_url, port) | 8501 | Centraliser dans network.yaml |
| main.py | 93, 94 | prep (ui_url, port) | 8502 | Centraliser dans network.yaml |
| main.py | 104, 105 | notes (ui_url, port) | 8030 | Centraliser dans network.yaml |
| main.py | 114, 115 | edit (ui_url, port) | 8504 | Centraliser dans network.yaml |

**Code actuel (main.py:63-119):**
```python
MODULES = [
    {
        "id": "upload-web",
        "port": 8010,  # HARDCODÉ
        "ui_url": f"http://{NAS_HOST}:8010",  # HARDCODÉ
        ...
    },
    # ... autres modules avec ports hardcodés
]
```

**Solution proposée:**
```python
from network_config import get_port, get_nas_ip

MODULES = [
    {
        "id": "upload-web",
        "port": get_port("backup", "pwa"),
        "ui_url": f"http://{get_nas_ip()}:{get_port('backup', 'pwa')}",
        ...
    },
]
```

---

### 3. LISTE CONTAINERS HARDCODÉE (CRITIQUE)

| Fichier | Ligne | Variable | Valeur |
|---------|-------|----------|--------|
| main.py | 325-337 | `OGMIT_CONTAINERS` | Liste de 11 noms |

**Code actuel:**
```python
OGMIT_CONTAINERS = [
    "ogmit-hub",
    "ogmit-backup-api",
    "ogmit-backup-dash",
    "ogmit-backup-pwa",
    "ogmit-prep-api",
    "ogmit-prep-dash",
    "ogmit-prep-worker",
    "ogmit-notes-api",
    "ogmit-notes-pwa",
    "ogmit-edit-api",
    "ogmit-edit-dash"
]
```

**Solution proposée:** Créer `/shared/config/containers.yaml`:
```yaml
containers:
  hub: "ogmit-hub"
  backup:
    api: "ogmit-backup-api"
    dash: "ogmit-backup-dash"
    pwa: "ogmit-backup-pwa"
  prep:
    api: "ogmit-prep-api"
    dash: "ogmit-prep-dash"
    worker: "ogmit-prep-worker"
  notes:
    api: "ogmit-notes-api"
    pwa: "ogmit-notes-pwa"
  edit:
    api: "ogmit-edit-api"
    dash: "ogmit-edit-dash"
```

---

### 4. TIMEOUTS HARDCODÉS

| Fichier | Ligne | Contexte | Valeur | Action |
|---------|-------|----------|--------|--------|
| main.py | 142 | httpx health check | `5.0` seconds | → constants.yaml |
| main.py | 569 | Docker restart timeout | `30` seconds | → constants.yaml |
| main.py | 615 | Docker stop timeout | `30` seconds | → constants.yaml |
| network_config.py | 59 | prep backup_api timeout | `10` seconds | ✅ Dans settings.yaml |

---

### 5. SEUILS D'ALERTES HARDCODÉS

| Fichier | Ligne | Métrique | Seuil | Action |
|---------|-------|----------|-------|--------|
| main.py | 301 | CPU warning | `80%` | → constants.yaml |
| main.py | 303 | Memory warning | `85%` | → constants.yaml |
| main.py | 306 | Disk critical | `90%` | → constants.yaml |

**Code actuel (main.py:299-309):**
```python
alerts = []
if system_result["cpu"]["percent"] > 80:  # HARDCODÉ
    alerts.append({"level": "warning", "message": f"CPU élevé..."})
if system_result["memory"]["percent"] > 85:  # HARDCODÉ
    alerts.append({"level": "warning", "message": f"Mémoire élevée..."})
for disk in system_result["disks"]:
    if disk["percent"] > 90:  # HARDCODÉ
        alerts.append({"level": "critical", "message": f"Disque plein..."})
```

**Solution proposée dans `/shared/config/constants.yaml`:**
```yaml
hub:
  alerts:
    cpu_warning_percent: 80
    memory_warning_percent: 85
    disk_critical_percent: 90
```

---

### 6. VERSIONS INCOHÉRENTES

| Fichier | Ligne | Contexte | Version | Problème |
|---------|-------|----------|---------|----------|
| main.py | 30 | FastAPI version | `0.2.0` | - |
| main.py | 260 | /health endpoint | `0.1.0` | ⚠️ Incohérent |
| main.py | 1012 | Footer HTML | `v0.2.0` | - |

**Action:** Créer une constante VERSION unique ou utiliser settings.yaml

---

### 7. INTERVALLES DE POLLING (Frontend)

| Fichier | Ligne | Contexte | Valeur | Action |
|---------|-------|----------|--------|--------|
| main.py | 1295 | Overview refresh | `5000` ms | → constants.yaml |
| main.py | 1302 | Containers refresh | `15000` ms | → constants.yaml |

---

### 8. VALEURS PAR DÉFAUT DANS network_config.py

| Ligne | Variable | Valeur par défaut |
|-------|----------|-------------------|
| 53 | nas_ip | `192.168.1.200` |
| 54 | nas_hostname | `nas-wwp` |
| 57 | hub port | `8000` |
| 58 | backup.api | `9001` |
| 58 | backup.dash | `8501` |
| 58 | backup.pwa | `8010` |
| 59 | prep.api | `9002` |
| 59 | prep.dash | `8502` |
| 60 | notes.api | `9003` |
| 60 | notes.pwa | `8030` |
| 61 | edit.api | `9004` |
| 61 | edit.dash | `8504` |

**Note:** Ces valeurs sont des fallbacks si network.yaml n'existe pas. C'est acceptable comme comportement de secours, mais elles dupliquent la configuration.

---

## FICHIERS DE CONFIGURATION EXISTANTS

### /shared/config/settings.yaml (consulté)
- Contient `network.nas_local_ip` ✅
- Utilisé pour NAS_HOST

### /shared/config/network.yaml (devrait contenir)
- Tous les ports
- Tous les noms de containers
- Adresses IP et hostnames

### /shared/config/constants.yaml (À CRÉER)
```yaml
# B0 Hub - Constantes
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
```

---

## PROBLÈME DE DUPLICATION

Le Hub a **deux sources** de configuration réseau:
1. `main.py` : MODULES list avec ports hardcodés
2. `network_config.py` : Fonction `get_all_briques_config()` avec ports dynamiques

**Problème:** Ces deux sources ne sont pas synchronisées. `main.py` n'utilise PAS `network_config.py` pour les MODULES.

**Solution:** Refactorer main.py pour utiliser network_config.py:
```python
from network_config import get_all_briques_config, get_nas_ip, get_port

# Au lieu de MODULES hardcodé, générer dynamiquement
def build_modules():
    briques = get_all_briques_config()
    # ... construire MODULES depuis briques
```

---

## CHECKLIST MIGRATION SERVEUR

Pour permettre une migration facile vers un nouveau serveur:

| Élément | Fichier actuel | Fichier cible | Statut |
|---------|----------------|---------------|--------|
| IP NAS | settings.yaml | ✅ | OK |
| Ports | main.py (hardcodé) | network.yaml | ❌ À migrer |
| Containers | main.py (hardcodé) | containers.yaml | ❌ À créer |
| Timeouts | main.py (hardcodé) | constants.yaml | ❌ À créer |
| Seuils alertes | main.py (hardcodé) | constants.yaml | ❌ À créer |
| Socket Docker | main.py (hardcodé) | env variable | ❌ À ajouter |

---

## POINTS POSITIFS

1. ✅ Pas de chemin `/nas/` fictif
2. ✅ Utilisation de settings.yaml pour NAS_HOST
3. ✅ Variables d'environnement pour API URLs (BACKUP_API_URL, etc.)
4. ✅ network_config.py existe avec fonctions de lecture YAML
5. ✅ Chemins Docker corrects (/app/shared/config/)

---

## RECOMMANDATIONS PRIORITAIRES

### P0 - CRITIQUE (Pour migration serveur)
1. **Utiliser network_config.py dans main.py** pour les ports des MODULES
2. **Créer containers.yaml** pour la liste OGMIT_CONTAINERS
3. **Synchroniser les versions** (0.1.0 vs 0.2.0)

### P1 - HAUTE
4. **Créer constants.yaml** pour timeouts et seuils
5. **Ajouter variable d'environnement** DOCKER_SOCKET

### P2 - MOYENNE
6. **Supprimer les valeurs par défaut dupliquées** dans network_config.py
7. **Externaliser les intervalles de polling** du frontend

---

## CONCLUSION

B0 Hub est relativement bien structuré mais souffre de **duplication** entre:
- La configuration hardcodée dans `main.py`
- Le module `network_config.py` qui lit les fichiers YAML

La solution principale est de **refactorer main.py** pour utiliser systématiquement `network_config.py`, puis de déplacer les constantes restantes (timeouts, seuils, intervalles) vers un fichier `constants.yaml`.

**Effort estimé:** ~2-3 heures de refactoring

---

*Rapport généré par Claude Code - 2025-12-11*
