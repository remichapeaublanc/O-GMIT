# B2 PREP - TODO Améliorations Futures

**Date de création:** 15 décembre 2025
**Dernière MAJ:** 28 décembre 2025
**Version actuelle:** v3.2.1
**Statut:** Fonctionnel (~97%)

Ce document liste les améliorations à implémenter après la mise en production.

---

## P1 - HAUTE PRIORITÉ (Robustesse)

### 1.1 Portabilité SIGSTOP/SIGCONT (Windows) - IGNORÉ

**Statut:** ⏭️ IGNORÉ (O-GMIT n'est pas prévu pour Windows)

**Problème:** `signal.SIGSTOP` n'existe pas sur Windows.

**Décision:** Cette amélioration n'est pas nécessaire car O-GMIT est conçu pour Linux/macOS uniquement.

---

### 1.2 Externaliser device QSV ✅ FAIT (v3.2.1)

**Statut:** ✅ FAIT

**Solution implémentée:**
- Variable `QSV_DEVICE` dans `constants.yaml` section `workers`
- Fallback sur variable d'environnement `QSV_DEVICE`
- Défaut: `/dev/dri/renderD128`

**Fichiers modifiés:**
- `shared/config/constants.yaml` - Ajout section `workers`
- `worker/src/worker.py` - Lecture config + variable globale

---

### 1.3 Timeout FFmpeg configurable ✅ FAIT (v3.2.1)

**Statut:** ✅ FAIT

**Solution implémentée:**
- Variable `ffmpeg_timeout_seconds` dans `constants.yaml` section `workers`
- Fallback sur variable d'environnement `FFMPEG_TIMEOUT`
- Défaut: 7200 secondes (2h)

**Fichiers modifiés:**
- `shared/config/constants.yaml` - Ajout `ffmpeg_timeout_seconds`
- `worker/src/worker.py` - Lecture config + variable globale `FFMPEG_TIMEOUT`

---

### 1.4 process.wait() après kill timeout ✅ FAIT (v3.2.1)

**Statut:** ✅ FAIT

**Solution implémentée:**
```python
process.kill()
process.wait()  # Nettoyer le processus zombie
```

**Fichier modifié:** `worker/src/worker.py`

---

## P2 - MOYENNE PRIORITÉ (Qualité Code)

### 2.1 Supprimer TasksList.tsx (code mort) ✅ DÉJÀ FAIT

**Statut:** ✅ DÉJÀ FAIT (fichier supprimé précédemment)

Le composant `TasksList.tsx` a été remplacé par `SmartSorter.tsx` et supprimé.

---

### 2.2 Centraliser les versions ✅ FAIT (v3.2.1)

**Statut:** ✅ FAIT

**Solution implémentée:**
- Créé `api/src/version.py` avec `__version__ = "3.2.1"`
- Imports dans `main.py` et `api_v3.py`
- Utilisé dans FastAPI, health checks

**Fichiers modifiés:**
- `api/src/version.py` - NOUVEAU
- `api/src/main.py` - Import + utilisation
- `api/src/api_v3.py` - Import + utilisation

---

### 2.3 Remplacer print() par logger ✅ FAIT (v3.2.1)

**Statut:** ✅ FAIT

**Solution implémentée:**
- Messages de migration dans `prep_tasks.py` convertis en `logger.info/warning`
- Les `print()` dans `__main__` blocks (CLI) sont conservés (usage approprié)

**Fichier modifié:** `api/src/db/prep_tasks.py`

---

### 2.4 Créer .env.example ✅ FAIT (v3.2.1)

**Statut:** ✅ FAIT

**Fichier créé:** `prep/.env.example`

Contient documentation de toutes les variables d'environnement:
- `LOG_LEVEL`, `DATA_DIR`, `CONFIG_DIR`, `NAS_ROOT_MOUNT_POINT`
- `BACKUP_API_URL`, `BACKUP_API_TOKEN`
- `FFMPEG_TIMEOUT`, `QSV_DEVICE`
- `CORS_ALLOW_ALL` (dev)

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

### 4.1 Files Organizer ✅ PARTIELLEMENT FAIT (v3.2.0)

**Description:** Organiser les fichiers pour le monteur.

**Implémenté (v3.2.0):**
- ✅ Photos dupliquées vers `/PROJECT/PHOTOS/` (structure miroir)
- ✅ Sons dupliqués vers `/PROJECT/SOUNDS/` (structure miroir)
- ✅ Endpoints `/api/tasks/{id}/organization` et `/organize`
- ✅ Intégration automatique dans l'orchestrateur après scan

**Restant (optionnel):**
- [ ] Symlinks alternatifs (si demandé par l'utilisateur)
- [ ] Option "move" vs "copy" configurable

**Référence:** `docs/04_FILES_ORGANIZER.md`

**Effort restant:** ~2h (si symlinks souhaités)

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

| Priorité | Items | Effort total estimé | Fait |
|----------|-------|---------------------|------|
| P1 (Robustesse) | 4 items | ~40 min | **3/4** (1 ignoré) |
| P2 (Qualité) | 4 items | ~40 min | **4/4** |
| P3 (UX) | 5 items | ~10-14h | 0/5 |
| P4 (Futures) | 8 items | ~7-12 jours | **1/8** (Files Organizer) |

---

## CHECKLIST RAPIDE (P1+P2)

- [x] ~~Vérifier plateforme pour SIGSTOP~~ (ignoré - pas de Windows)
- [x] Externaliser device QSV ✅ v3.2.1
- [x] Paramétrer timeout FFmpeg ✅ v3.2.1
- [x] Ajouter process.wait() après kill ✅ v3.2.1
- [x] Supprimer TasksList.tsx ✅ déjà fait
- [x] Centraliser versions ✅ v3.2.1
- [x] Remplacer print() par logger ✅ v3.2.1
- [x] Créer .env.example ✅ v3.2.1

**P1+P2 : TERMINÉ** (v3.2.1 - 28 décembre 2025)

---

*Document créé le 15 décembre 2025*
*Dernière mise à jour: 28 décembre 2025 (v3.2.1)*
