# B0 HUB - Contexte Claude Code

**Version brique:** v0.5.0
**Version globale:** v13.1.0
**Statut:** PROTOTYPE
**Date:** 2026-01-11

---

## IDENTITÉ

**Brique 0 - Hub** : Control Center - Vue unifiée de monitoring de tous les services O-GMIT.

### Containers Docker

| Container | Port | Description |
|-----------|------|-------------|
| `ogmit-hub` | 8090 | Dashboard de monitoring unifié |

### URLs publiques (v0.5.0)

| Module | URL Domaine | URL IP | Description |
|--------|-------------|--------|-------------|
| Hub | hub.example.com | 192.168.0.1:8090 | Control Center |
| Upload | upload.example.com | 192.168.0.1:8010 | PWA Upload Web |
| Backup | backup.example.com | 192.168.0.1:8501 | Dashboard Backup |
| Prep | prep.example.com | 192.168.0.1:8502 | Dashboard Prep |
| Notes (Dashboard) | notes.example.com | 192.168.0.1:8503 | Dashboard Notes |
| Notes (PWA) | note.example.com | 192.168.0.1:8030 | PWA Notes terrain |
| Edit | edit.example.com | 192.168.0.1:8504 | Dashboard Edit |

**Note** : Le Hub génère automatiquement les URLs selon le mode d'accès :
- Via domaine → sous-domaine correspondant (https)
- Via IP → IP:port (http)

---

## RÈGLE CRITIQUE : SOURCE DE VÉRITÉ

```
┌─────────────────────────────────────────────────────────────────────────┐
│                 B0 HUB - OÙ ÉDITER LES FICHIERS                         │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ✅ ÉDITER ICI : /Volumes/appdata/o-gmit/hub/                            │
│  ❌ NE JAMAIS ÉDITER : /Users/.../O-GMIT_Master/server/hub/             │
│                                                                         │
│  WORKFLOW :                                                             │
│  1. Éditer sur NAS : /Volumes/appdata/o-gmit/hub/                        │
│  2. Tester : docker restart ogmit-hub                                   │
│  3. Sync vers Mac : rsync NAS → Mac local                               │
│  4. Git push depuis Mac local                                           │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## PÉRIMÈTRE STRICT

### Ce que cette brique PEUT modifier

```
/Volumes/appdata/o-gmit/hub/
├── src/                        # ✅ Code Python
├── requirements.txt            # ✅ Dépendances
└── Dockerfile                  # ✅ Build container
```

### Ce que cette brique NE PEUT PAS modifier

```
❌ /Volumes/appdata/o-gmit/backup/         # Brique 1
❌ /Volumes/appdata/o-gmit/prep/           # Brique 2
❌ /Volumes/appdata/o-gmit/notes/          # Brique 3
❌ /Volumes/appdata/o-gmit/edit/           # Brique 4
❌ /Volumes/appdata/o-gmit/shared/         # Config partagée
```

---

## ARCHITECTURE INTERNE

### Structure (`hub/src/`)

```
src/
├── main.py                     # Point d'entrée FastAPI (48807 lignes)
└── network_config.py           # Configuration réseau (6474 lignes)
```

### Fichiers racine

```
hub/
├── Dockerfile                  # Build container
└── requirements.txt            # Dépendances Python
```

---

## FONCTIONNALITÉS

### 1. Monitoring unifié

Vue d'ensemble de tous les services O-GMIT :

```
┌────────────────────────────────────────────────────────────┐
│                    O-GMIT HUB                              │
├────────────────────────────────────────────────────────────┤
│                                                            │
│  B1 BACKUP        B2 PREP         B3 NOTES      B4 EDIT   │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐  ┌────────┐ │
│  │ ● Online │    │ ● Online │    │ ○ Offline│  │○ Offline│ │
│  │ 3 jobs   │    │ 5 queued │    │          │  │         │ │
│  │ 2 agents │    │ 2 running│    │          │  │         │ │
│  └──────────┘    └──────────┘    └──────────┘  └─────────┘ │
│                                                            │
│  System: CPU 45% | RAM 62% | Disk 78%                     │
│                                                            │
└────────────────────────────────────────────────────────────┘
```

### 2. Health checks

Vérifie régulièrement l'état de chaque brique :

```python
# URLs des briques (configurées via environment)
BACKUP_API_URL = "http://ogmit-backup-api:9001"
PREP_API_URL = "http://ogmit-prep:9002"
NOTES_API_URL = "http://ogmit-notes:9003"
EDIT_API_URL = "http://ogmit-edit:9004"

# Health check toutes les 30s
async def check_all_services():
    for url in [BACKUP_API_URL, PREP_API_URL, ...]:
        try:
            response = await httpx.get(f"{url}/api/health")
            status = "online" if response.status_code == 200 else "error"
        except:
            status = "offline"
```

### 3. Agrégation de métriques

- Nombre de jobs actifs par brique
- Agents connectés
- Utilisation système (CPU, RAM, disque)
- Alertes et erreurs

---

## AUTHENTIFICATION (v0.4.0)

### Endpoints protégés

Tous les endpoints API (sauf `/health`) nécessitent un token dans le header `X-API-Token` :

```bash
# Sans token → 401
curl http://192.168.0.1:8090/api/briques
# {"detail":"Token API manquant. Header 'X-API-Token' requis."}

# Avec token → 200
curl -H "X-API-Token: demo_admin_xxx" http://192.168.0.1:8090/api/briques
```

### Endpoints par niveau d'accès

| Endpoint | Auth | Description |
|----------|------|-------------|
| `/health` | Public | Healthcheck (monitoring) |
| `/api/briques` | Token requis | Liste des briques |
| `/api/briques/{id}` | Token requis | Détails d'une brique |
| `/api/system` | Token requis | Métriques système |
| `/api/overview` | Token requis | Vue complète |
| `/api/containers` | Token requis | État containers Docker |
| `/api/auth/validate` | Token requis | Validation token |

### Configuration tokens

Le fichier `tokens.yaml` est monté depuis `/mnt/user/appdata/o-gmit/shared/config/tokens.yaml`.

```bash
# Démarrage container avec tokens
docker run ... -v /mnt/user/appdata/o-gmit/shared/config/tokens.yaml:/app/tokens.yaml:ro ...
```

---

## COMMUNICATION AVEC AUTRES BRIQUES

### Ce que B0 consomme (lecture seule)

| Ressource | Source | Description |
|-----------|--------|-------------|
| `/api/health` | B1, B2, B3, B4 | État de santé |
| `/api/jobs` | B1, B2 | Jobs actifs |
| `/api/agents` | B1 | Agents connectés |
| `tasks.json` | shared/data | État jobs B1 |

### Aucune écriture

Le Hub ne modifie **rien**. Il agrège et affiche uniquement.

---

## CONFIGURATION

### Variables d'environnement (docker-compose.yml)

```yaml
hub:
  environment:
    - BACKUP_API_URL=http://ogmit-backup-api:9001
    - PREP_API_URL=http://ogmit-prep:9002
    - NOTES_API_URL=http://ogmit-notes:9003
    - EDIT_API_URL=http://ogmit-edit:9004
```

---

## COMMANDES DE DEBUG

```bash
# Logs Hub
ssh unraid "docker logs ogmit-hub --tail 100"

# Redémarrer
ssh unraid "docker restart ogmit-hub"

# Test
curl -s http://192.168.0.1:8000/api/health | python3 -m json.tool

# Accès interface
open http://192.168.0.1:8000
```

---

## HISTORIQUE BRIQUE

| Date | Version | Changements |
|------|---------|-------------|
| 2026-01-11 | **v0.5.0** | **FONCTIONNEL** - URLs dynamiques (subdomain/IP), Notes→Dashboard, containers dynamiques (ogmit-*), stats depuis system_stats.json (CPU/GPU/Disk/Temp), badge masqué si tout OK |
| 2026-01-11 | v0.4.0 | **SÉCURITÉ** - Authentification obligatoire sur tous les endpoints API (sauf /health) |
| 2025-12-28 | v0.3.0 | DEEP ANALYSIS - CORS securise (restriction origines), health checks deja OK |
| 2025-12-06 | v0.2.0 | Health checks multi-briques |
| 2025-12-03 | v0.1.0 | Structure initiale |

---

## TODO DÉVELOPPEMENT

### À faire
- [ ] Interface dashboard moderne (React/Vue) - Actuellement HTML/CSS/JS vanilla dans main.py
- [ ] Graphiques temps réel - Aucune lib (Chart.js, D3.js) présente
- [ ] Alertes email/Slack - Alertes en mémoire uniquement
- [ ] Métriques historiques - Pas de stockage time-series

### Partiellement fait
- [~] Logs centralisés (30%) - Lecture Docker via socket, pas de persistence/agrégation
- [~] Variables hardcodées (64%) - 7/11 externalisées dans network.yaml. Reste: CORS (main.py:49-55), timeout, version

### Quick wins prioritaires
| Item | Effort | Fichier |
|------|--------|---------|
| Externaliser CORS | ~1h | main.py → network.yaml |
| Externaliser timeout | ~30min | main.py:40 |

---

## CONTACT

Pour les questions spécifiques à B0 Hub :
- Ce fichier pour le contexte
- `/Volumes/appdata/o-gmit/CLAUDE.md` pour les règles globales
