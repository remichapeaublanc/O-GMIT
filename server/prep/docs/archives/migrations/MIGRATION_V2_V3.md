# Migration B2 Prep v2 → v3

**Date:** 13 décembre 2025
**Version:** 3.0.0

---

## 1. Vue d'Ensemble

### Problème Résolu

L'architecture v2 avait un bug critique : les tâches restaient bloquées en statut `PROXYING` sans worker assigné. Cela était dû à une incohérence entre:
- `run_proxy_step()` qui mettait le statut à `PROXYING` sans assigner de worker
- `claim_task_for_worker()` qui cherchait des tâches `QUEUED` mais pas `PROXYING`

### Solution v3

Séparation en **3 bases de données** avec des responsabilités claires:

```
prep_tasks.db    ← Tâches importées depuis B1
prep_queues.db   ← Files d'attente + état workers + config
prep_files.db    ← Index fichiers + métadonnées + proxies
```

---

## 2. Nouveau Système de Statuts

### Avant (v2) - 10+ statuts ambigus

```
PENDING → SYNCED → SCANNING → SCANNED → EXTRACTED → QUEUED → PROXYING → ...
+ PAUSED, PAUSED_MID_TRANSCODE, ERROR, ARCHIVED, etc.
```

### Après (v3) - 8 statuts clairs

```
READY → SCANNING → SCANNED → QUEUED → PROXYING → DONE

Statuts spéciaux:
- PAUSED (avec sauvegarde du statut précédent)
- ERROR (erreur bloquante)
- DONE_WITH_ERRORS (terminé mais avec erreurs partielles)
```

### Workflow

```
┌─────────┐    ┌──────────┐    ┌─────────┐    ┌────────┐    ┌──────────┐    ┌──────┐
│  READY  │───►│ SCANNING │───►│ SCANNED │───►│ QUEUED │───►│ PROXYING │───►│ DONE │
└─────────┘    └──────────┘    └─────────┘    └────────┘    └──────────┘    └──────┘
     │                              │                             │
     │         worker-meta          │           claim             │
     │         scanne les           │         atomique            │
     │         fichiers             │         par worker          │
     ▼                              ▼                             ▼
   (user)                       (user ou                      (worker
   clique                        auto)                        traite
   "Scan")                                                    fichiers)
```

---

## 3. Attribution des Tâches

### Avant (v2) - Bug de race condition

```python
# pipeline.py - Problème
def run_proxy_step(task_id):
    db.update_task_status(task_id, "PROXYING")  # ← Pas de worker assigné !
    # ... le worker ne trouve jamais la tâche
```

### Après (v3) - Claim atomique

```python
# db/prep_tasks.py - Solution
def claim_next_task(worker_id: int) -> Optional[Task]:
    """
    Transaction atomique:
    1. BEGIN IMMEDIATE (lock)
    2. SELECT ... WHERE status = 'QUEUED' ... LIMIT 1
    3. UPDATE ... SET status = 'PROXYING', assigned_worker_id = ?
    4. COMMIT
    """
```

**Garanties:**
- Un seul worker peut claim une tâche donnée
- Pas de tâche orpheline en `PROXYING` sans worker
- Timeout/crash du worker → la tâche reste assignée (à gérer manuellement)

---

## 4. Fichiers Créés

### Schémas SQL
```
prep/api/src/db/schema/
├── prep_tasks.sql     # Table tasks + task_history
├── prep_queues.sql    # Tables file_queue, workers_state, global_config, ffmpeg_profiles
└── prep_files.sql     # Tables files, proxies, symbiotes, deduplication_cache
```

### Modules Python
```
prep/api/src/db/
├── __init__.py        # DatabaseManager unifié
├── models.py          # Dataclasses + Enums
├── prep_tasks.py      # PrepTasksDB class
├── prep_queues.py     # PrepQueuesDB class
├── prep_files.py      # PrepFilesDB class
└── migrate_from_v1.py # Script de migration
```

### API Router
```
prep/api/src/api_v3.py   # Nouveaux endpoints /api/v3/*
```

### Worker Client
```
prep/worker/src/api_client_v3.py  # Client HTTP pour API v3
```

---

## 5. Nouveaux Endpoints API v3

### Tâches
| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/v3/tasks` | GET | Liste les tâches |
| `/api/v3/tasks/{id}` | GET | Détails d'une tâche |
| `/api/v3/tasks` | POST | Crée une tâche (depuis B1) |
| `/api/v3/tasks/{id}/scan` | POST | Démarre le scan |
| `/api/v3/tasks/{id}/queue` | POST | Met en queue proxy |
| `/api/v3/tasks/{id}/pause` | POST | Pause tâche |
| `/api/v3/tasks/{id}/resume` | POST | Reprend tâche |
| `/api/v3/tasks/{id}/history` | GET | Historique des statuts |

### Workers
| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/v3/workers` | GET | Liste workers + état |
| `/api/v3/workers/{id}` | GET | État d'un worker |
| `/api/v3/workers/{id}/claim` | POST | **Claim atomique** tâche |
| `/api/v3/workers/{id}/release` | POST | Libère tâche |
| `/api/v3/workers/{id}/claim-file` | POST | Claim fichier |
| `/api/v3/workers/{id}/progress` | POST | MAJ progression |
| `/api/v3/workers/{id}/heartbeat` | POST | Heartbeat |
| `/api/v3/workers/{id}/pause` | POST | Pause worker |
| `/api/v3/workers/{id}/resume` | POST | Reprend worker |

### Configuration
| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/v3/config` | GET | Configuration globale |
| `/api/v3/config` | POST | MAJ configuration |
| `/api/v3/config/pause` | POST | Pause/Resume global |
| `/api/v3/profiles` | GET | Liste profils FFmpeg |
| `/api/v3/profiles/{id}/activate` | POST | Active un profil |

### Fichiers & Proxies
| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/api/v3/tasks/{id}/files` | GET | Liste fichiers tâche |
| `/api/v3/tasks/{id}/proxies` | GET | Liste proxies tâche |
| `/api/v3/scan/result` | POST | Soumet résultat scan |
| `/api/v3/proxy/result` | POST | Soumet résultat proxy |
| `/api/v3/queue/files` | GET | État de la queue |

---

## 6. Procédure de Migration

### Étape 1: Backup

```bash
# Sauvegarder l'ancienne base
ssh nas-ogmit "cp /volume1/O-GMIT_Server/shared/data/prep_index.db \
  /volume1/O-GMIT_Server/shared/data/prep_index.db.backup_$(date +%Y%m%d)"
```

### Étape 2: Arrêter les services

```bash
ssh nas-ogmit "sudo /usr/local/bin/docker stop \
  ogmit-prep-worker-meta ogmit-prep-worker-proxy"
```

### Étape 3: Exécuter la migration

```bash
# Dry run d'abord
ssh nas-ogmit "cd /volume1/O-GMIT_Server/prep/api && \
  python3 -m src.db.migrate_from_v1 --dry-run"

# Migration effective
ssh nas-ogmit "cd /volume1/O-GMIT_Server/prep/api && \
  python3 -m src.db.migrate_from_v1"
```

### Étape 4: Vérifier

```bash
# Vérifier les nouvelles bases
ssh nas-ogmit "ls -la /volume1/O-GMIT_Server/shared/data/prep_*.db"

# Compter les enregistrements
ssh nas-ogmit "sqlite3 /volume1/O-GMIT_Server/shared/data/prep_tasks.db 'SELECT COUNT(*) FROM tasks'"
```

### Étape 5: Redémarrer

```bash
ssh nas-ogmit "sudo /usr/local/bin/docker restart \
  ogmit-prep-api ogmit-prep-dash ogmit-prep-worker-meta ogmit-prep-worker-proxy"
```

---

## 7. Coexistence v2/v3

Pendant la transition, les deux versions coexistent:

- **v2 endpoints** (`/api/v2/*`) : Utilisent l'ancienne `database.py` + `prep_index.db`
- **v3 endpoints** (`/api/v3/*`) : Utilisent les nouveaux modules `db/*` + 3 bases

Le Dashboard continue d'utiliser v2 jusqu'à la mise à jour.

---

## 8. Rollback

Si problème, retour à v2:

```bash
# Restaurer l'ancienne base
ssh nas-ogmit "cp /volume1/O-GMIT_Server/shared/data/prep_index.db.backup_* \
  /volume1/O-GMIT_Server/shared/data/prep_index.db"

# Supprimer les nouvelles bases
ssh nas-ogmit "rm /volume1/O-GMIT_Server/shared/data/prep_tasks.db \
  /volume1/O-GMIT_Server/shared/data/prep_queues.db \
  /volume1/O-GMIT_Server/shared/data/prep_files.db"

# Redémarrer
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-prep-api"
```

---

## 9. Prochaines Étapes

1. **Tester la migration** avec données de test
2. **Mettre à jour le Dashboard** pour utiliser v3
3. **Mettre à jour les workers** pour utiliser `api_client_v3.py`
4. **Supprimer le code v2** une fois migration validée
5. **Mettre à jour la documentation** (CLAUDE.md)

---

*Document de migration B2 Prep v2 → v3 - 13 décembre 2025*
