# B2 PREP - TODO Améliorations Futures

**Date de création:** 15 décembre 2025
**Version actuelle:** v3.1.0
**Statut:** Fonctionnel (~90%)

Ce document liste les améliorations à implémenter après la mise en production.

---

## P1 - HAUTE PRIORITÉ (Robustesse)

### 1.1 Portabilité SIGSTOP/SIGCONT (Windows)

**Problème:** `signal.SIGSTOP` n'existe pas sur Windows.

**Fichier:** `worker/src/worker.py` lignes 1228-1234

**Solution:**
```python
import sys

if sys.platform != 'win32':
    process.send_signal(signal.SIGSTOP)
else:
    logger.warning("Pause FFmpeg non supportée sur Windows")
    # Alternative: utiliser psutil.Process.suspend()
```

**Effort:** 15 min

---

### 1.2 Externaliser device QSV

**Problème:** Device QSV hardcodé `/dev/dri/renderD128`.

**Fichier:** `worker/src/worker.py` ligne 909

**Solution:**
```python
# Depuis profil FFmpeg ou variable d'environnement
qsv_device = profile.get("qsv_device") or os.environ.get("QSV_DEVICE", "/dev/dri/renderD128")
```

**Effort:** 10 min

---

### 1.3 Timeout FFmpeg configurable

**Problème:** Timeout 2h (7200s) hardcodé.

**Fichier:** `worker/src/worker.py` ligne 1259

**Solution:**
```python
FFMPEG_TIMEOUT = int(os.environ.get("FFMPEG_TIMEOUT", "7200"))
```

**Configuration:** Ajouter dans `constants.yaml`:
```yaml
workers:
  ffmpeg_timeout_seconds: 7200
```

**Effort:** 10 min

---

### 1.4 process.wait() après kill timeout

**Problème:** Processus FFmpeg zombie possible après timeout.

**Fichier:** `worker/src/worker.py` lignes 1259-1264

**Solution:**
```python
if not is_paused and (now - start_time) > timeout:
    stop_reader.set()
    process.kill()
    process.wait()  # AJOUTER
    _current_ffmpeg_process = None
```

**Effort:** 5 min

---

## P2 - MOYENNE PRIORITÉ (Qualité Code)

### 2.1 Supprimer TasksList.tsx (code mort)

**Problème:** Composant remplacé par SmartSorter, non utilisé.

**Fichier:** `dash/src/components/TasksList.tsx`

**Action:** Supprimer le fichier.

**Effort:** 2 min

---

### 2.2 Centraliser les versions

**Problème:** Versions hardcodées à plusieurs endroits.

**Fichiers concernés:**
- `dash/src/components/LoginForm.tsx` ligne 92
- `api/src/main.py` ligne 88, 131
- `api/src/api_v3.py` ligne 146

**Solution:** Créer `dash/src/constants.ts`:
```typescript
export const APP_VERSION = '3.1.0';
```

**Effort:** 15 min

---

### 2.3 Remplacer print() par logger

**Problème:** Quelques `print()` restants dans l'API.

**Fichiers:** `api/src/*.py`

**Action:** Rechercher `print(` et remplacer par `logger.info/debug/warning`.

**Effort:** 10 min

---

### 2.4 Créer .env.example

**Problème:** Variables d'environnement non documentées.

**Action:** Créer `/prep/.env.example`:
```bash
# B2 Prep - Variables d'environnement
LOG_LEVEL=INFO
DATA_DIR=/app/data
CONFIG_DIR=/app/config
NAS_ROOT_MOUNT_POINT=/app/mnt_data
BACKUP_API_URL=http://ogmit-backup-api:9001
BACKUP_API_TOKEN=your_token_here

# Worker
FFMPEG_TIMEOUT=7200
QSV_DEVICE=/dev/dri/renderD128
```

**Effort:** 10 min

---

## P3 - BASSE PRIORITÉ (Améliorations UX)

### 3.1 Mode sombre Dashboard

**Description:** Ajouter un toggle dark/light mode.

**Effort:** 2-3h

---

### 3.2 Export rapports CSV

**Description:** Exporter les statistiques et l'historique des tâches en CSV.

**Endpoints à créer:**
- `GET /api/tasks/export?format=csv`
- `GET /api/stats/export?format=csv`

**Effort:** 2h

---

### 3.3 Notifications push

**Description:** Notifications navigateur quand une tâche est terminée.

**Effort:** 1-2h

---

### 3.4 Graphiques de progression

**Description:** Graphiques temps réel de la progression des workers.

**Libraries:** Chart.js ou Recharts

**Effort:** 3-4h

---

### 3.5 Historique détaillé par fichier

**Description:** Voir le détail de chaque fichier traité (durée, taille, erreurs).

**Effort:** 2-3h

---

## P4 - FONCTIONNALITÉS FUTURES

### 4.1 Files Organizer (symlinks)

**Description:** Créer des symlinks organisés pour le monteur.

**Référence:** `docs/04_FILES_ORGANIZER.md`

**Effort:** 1-2 jours

---

### 4.2 Profils FFmpeg personnalisés

**Description:** Permettre à l'utilisateur de créer ses propres profils FFmpeg via le dashboard.

**Effort:** 1 jour

---

### 4.3 Prévisualisation proxies

**Description:** Visionneuse intégrée pour prévisualiser les proxies générés.

**Effort:** 2-3 jours

---

### 4.4 Rate limiting API

**Description:** Limiter le nombre de requêtes par IP/token.

**Libraries:** `slowapi` ou custom middleware

**Effort:** 2-3h

---

### 4.5 WebSocket pour temps réel

**Description:** Remplacer le polling par WebSocket pour les mises à jour temps réel.

**Bénéfices:**
- Moins de charge serveur
- Mises à jour instantanées
- Meilleure UX

**Effort:** 1-2 jours

---

### 4.6 Support GPU NVENC (NVIDIA)

**Description:** Ajouter le support de l'encodage matériel NVIDIA en plus de QSV.

**Effort:** 1 jour

---

### 4.7 Détection automatique des duplicatas

**Description:** Détecter les fichiers identiques avant le transfert (basé sur hash partiel).

**Effort:** 2-3h

---

### 4.8 Intégration DaVinci Resolve

**Description:** Générer des projets DaVinci Resolve avec les proxies liés.

**Effort:** 2-3 jours

---

## RÉSUMÉ PAR EFFORT

| Priorité | Items | Effort total estimé |
|----------|-------|---------------------|
| P1 (Robustesse) | 4 items | ~40 min |
| P2 (Qualité) | 4 items | ~40 min |
| P3 (UX) | 5 items | ~10-14h |
| P4 (Futures) | 8 items | ~7-12 jours |

---

## CHECKLIST RAPIDE (P1+P2)

- [ ] Vérifier plateforme pour SIGSTOP
- [ ] Externaliser device QSV
- [ ] Paramétrer timeout FFmpeg
- [ ] Ajouter process.wait() après kill
- [ ] Supprimer TasksList.tsx
- [ ] Centraliser versions
- [ ] Remplacer print() par logger
- [ ] Créer .env.example

**Effort total P1+P2:** ~1h20

---

*Document créé le 15 décembre 2025*
