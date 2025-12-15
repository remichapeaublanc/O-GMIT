# Audit Complet B2 Prep - Code vs Specifications
**Date:** 10 decembre 2025
**Version:** v0.4.0
**Auditeur:** Claude Code
**Mise à jour:** Intégration remarques utilisateur

---

## Résumé exécutif

| Catégorie | Implémenté | Partiel | Non implémenté |
|-----------|------------|---------|----------------|
| **Schéma BDD** | 4 | 1 | 1 |
| **API Backend** | 8 | 2 | 3 |
| **Workers** | 3 | 1 | 1 |
| **Dashboard** | 6 | 1 | 3 |
| **Rush Detector** | 1 | 2 | 2 |
| **Metadata Extractor** | 2 | 1 | 3 |
| **Files Organizer** | 0 | 0 | 4 |
| **Proxy Factory** | 4 | 1 | 2 |
| **Integration B1** | 2 | 1 | 1 |
| **TOTAL** | **30** | **10** | **20** |

**Taux de complétion global: ~50%** (amélioration de +17% depuis audit du 09/12)

---

## 1. Ce qui FONCTIONNE (Production Ready)

### 1.1 API Backend (main.py) - 95% fonctionnel

| Endpoint | Méthode | État | Notes |
|----------|---------|------|-------|
| `/health` | GET | ✅ OK | Health check |
| `/api/v2/tasks` | GET | ✅ OK | Liste toutes les tâches |
| `/api/v2/tasks/{id}` | GET | ✅ OK | Détails d'une tâche |
| `/api/v2/tasks/{id}/scan` | POST | ✅ OK | Lance le scan |
| `/api/v2/tasks/{id}/proxy` | POST | ✅ OK | Lance la génération proxy |
| `/api/v2/tasks/{id}/pause` | POST | ✅ OK | Pause tâche (queue) |
| `/api/v2/tasks/{id}/resume` | POST | ✅ OK | Reprend tâche |
| `/api/v2/tasks/{id}/archive` | POST | ✅ OK | Archive tâche |
| `/api/v2/tasks/{id}/pause-ffmpeg` | POST | ✅ OK | SIGSTOP FFmpeg |
| `/api/v2/tasks/{id}/resume-ffmpeg` | POST | ✅ OK | SIGCONT FFmpeg |
| `/api/v2/tasks/{id}/kill` | POST | ✅ OK | Kill tâche entière |
| `/api/v2/stats` | GET | ✅ OK | Statistiques globales |
| `/api/v2/queue/pause` | POST | ✅ OK | Pause queue |
| `/api/v2/queue/resume` | POST | ✅ OK | Resume queue |
| `/api/v2/worker/status` | GET | ✅ OK | État du worker |
| `/api/v2/worker/stop` | POST | ✅ OK | Arrête le worker |
| `/api/v2/worker/allow` | POST | ✅ OK | Autorise redémarrage |
| `/sync` | POST | ✅ OK | Sync depuis B1 |

### 1.2 Base de données (database.py) - 90% fonctionnel

**Tables implémentées:**
- `tasks` - Tâches de préparation (25+ colonnes)
- `rushes` - Fichiers vidéo indexés
- `proxies` - Statut génération

**Colonnes récemment ajoutées (10/12/2025):**
- `audio_count` - Compteur fichiers audio
- `photo_count` - Compteur fichiers photo
- `other_count` - Compteur fichiers divers
- `worker_command` - Commande pour le worker (PAUSE/RESUME/KILL)

**Migrations automatiques:** ✅ Support ALTER TABLE si colonnes manquantes

**Statuts supportés:**
```python
class TaskStatus(Enum):
    PENDING = "PENDING"
    SYNCED = "SYNCED"
    SCANNING = "SCANNING"
    SCANNED = "SCANNED"
    PROXYING = "PROXYING"
    PAUSED_MID_TRANSCODE = "PAUSED_MID_TRANSCODE"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_ERRORS = "COMPLETED_WITH_ERRORS"
    PAUSED = "PAUSED"
    ERROR = "ERROR"
```

**TODO:** Vérifier et consolider pour atteindre 100% fonctionnel.

### 1.3 Workers - Fonctionnels

**Worker-Meta (worker_meta.py):**
- Scan dossier source
- Classification par extension (VIDEO, AUDIO, PHOTO, SYMBIOTE, SYSTEM)
- FFprobe pour métadonnées vidéo (résolution, codec, durée, couleur)
- Envoie résultats à l'API

**Worker-Proxy (worker.py):**
- Polling API pour jobs en queue
- Génération proxy FFmpeg
- Support SIGSTOP/SIGCONT/SIGTERM
- Déduplication (copie proxy existant si même hash)
- Heartbeat toutes les 5s

### 1.4 Dashboard React - 95% fonctionnel

**Composants implémentés:**
- `App.tsx` - Orchestration principale
- `TaskCard.tsx` - Carte de tâche avec actions
- `TasksList.tsx` - Liste groupée par état
- `Sidebar.tsx` - Stats et contrôles worker/queue
- `StatsCards.tsx` - Cartes statistiques
- `StatusBadge.tsx` - Badge de statut
- `StepProgress.tsx` - Progression workflow
- `ProgressBar.tsx` - Barre de progression
- `ActionBar.tsx` - Barre de filtres
- `Header.tsx` - En-tête avec logout
- `LoginForm.tsx` - Formulaire de connexion

**Fonctionnalités UI:**
- Polling automatique (5s)
- Filtres par statut
- Actions par tâche (Scan, Proxy, Pause, Resume, Archive)
- Boutons Pause FFmpeg / Resume FFmpeg / Kill Tâche
- Affichage granulaire: "X attendus, Y trouvés, N rushes, N photos, N sons, N divers"
- Toast notifications
- Theme sombre cohérent

**TODO Dashboard:**
- Tri intelligent des tâches (comme dashboard B1)
- Barres de progression améliorées:
  - Progression globale liste des tâches
  - Progression par tâche en cours
  - Progression par fichier (si possible)

---

## 2. Ce qui est PARTIELLEMENT implémenté

### 2.1 Classification des fichiers (worker_meta.py)

| Catégorie | Implémentée | Notes |
|-----------|-------------|-------|
| VIDEO_MASTER | ✅ | Via résolution >= 1080p |
| VIDEO_PROXY | ✅ | Via résolution <= 720p ou dossier SUB/ |
| VIDEO_UNKNOWN | ⚠️ | Catégorie trop vague, à clarifier |
| AUDIO | ✅ | Via extension (.wav, .mp3, etc.) |
| PHOTO | ✅ | Via extension (.jpg, .dng, etc.) |
| SYMBIOTE | ✅ | Via extension (.xml, .srt, etc.) |
| SYSTEM | ✅ | Via préfixe (._, .) ou dossier système |

**TODO Classification:**
- Vérifier et consolider pour éviter faux positifs/négatifs sur rushes master
- Clarifier catégorie VIDEO_UNKNOWN (proposer sous-catégories ou renommer)
- Ajouter patterns proxy caméra (Sony S01, Canon _L, DJI _S)
- **Externaliser TOUTE la config en YAML** (aucun hardcodage)
- Ajouter score de confiance

### 2.2 Extraction Metadata (worker_meta.py)

| Métadonnée | Extraite | Source |
|------------|----------|--------|
| duration_ms | ✅ | FFprobe |
| width/height | ✅ | FFprobe |
| codec_video | ✅ | FFprobe |
| codec_audio | ✅ | FFprobe |
| framerate | ✅ | FFprobe |
| color_profile | ✅ | Dérivé de primaries/transfer |
| color_primaries | ✅ | FFprobe |
| color_transfer | ✅ | FFprobe |
| color_space | ✅ | FFprobe |
| audio_channels | ✅ | FFprobe |
| audio_sample_rate | ✅ | FFprobe |
| container_format | ✅ | FFprobe |
| avg_bitrate | ✅ | FFprobe |
| creation_time | ✅ | FFprobe |
| timecode_start | ✅ | FFprobe |
| gps_* | ❌ | Non implémenté |
| lens_* | ❌ | Non implémenté |
| iso | ❌ | Non implémenté |

**TODO Metadata:**
- Finaliser extraction complète avec tests de vérification
- Parser sidecars Sony XML
- Parser sidecars Canon XMP
- Extraction GPS (GoPro GPMF, DJI SRT)

### 2.3 Proxy Factory (worker.py)

| Fonctionnalité | État | Notes |
|----------------|------|-------|
| Encodage FFmpeg | ✅ | libx264 en dev |
| Déduplication | ✅ | Copie proxy si même hash |
| Audio copy | ✅ | `-c:a copy -map 0` |
| Conteneur MOV | ✅ | Avec suffixe _Proxy |
| HEVC QSV | ⚠️ | Préparé, commenté (pour migration Orico) |
| Presets qualité | ❌ | Un seul preset |
| Queue Redis | ❌ | Utilise API polling |
| Parallélisation | ❌ | MAX_CONCURRENT=1 |

**TODO Proxy Factory:**
- Implémenter système de **profils d'encodage FFmpeg**
  - Configurable via Dashboard B2 OU fichier config YAML
  - Profils: Fast (preview), Standard (montage), High (finalisation)
  - Permettre changement à la volée
- Clarifier architecture et documentation

---

## 3. Ce qui NE FONCTIONNE PAS / N'EXISTE PAS

### 3.1 Files Organizer - 0% implémenté (DIFFÉRÉ)

Le module `organizer.py` n'existe plus ou est vide.

**Fonctionnalités DIFFÉRÉES (pas prioritaire):**
- Templates YAML pour structure rushes
- Création symlinks (À PROSCRIRE pour le moment sur proxies et rushes master)
- Calcul DAY_01, DAY_02
- Numérotation séquentielle clips
- Validation structure (broken links)

**TODO (priorité basse):**
- Implémenter uniquement le classement des **photos et sons** pour le moment
- Les symlinks sur proxies/rushes master sont proscrits

### 3.2 Pipeline automatique - 0% (URGENT)

Tout le workflow est **100% manuel**:
- Pas de webhook `backup_completed` depuis B1
- Pas d'événement `preparation_completed` vers B4
- Chaque étape nécessite un clic utilisateur

**TODO URGENT - Implémenter 3 modes de fonctionnement:**

| Mode | Description | Déclenchement |
|------|-------------|---------------|
| **Full Auto** | Toutes étapes automatiques | Dès réception job B1 |
| **Semi-Auto** | Scan auto, Proxy manuel | Scan après sync, proxy au clic |
| **100% Manuel** | Tout au clic (actuel) | Boutons Dashboard |

Permettre de choisir le mode dans les settings ou via Dashboard.

### 3.3 Modules Legacy/Placeholders non utilisés (À NETTOYER)

Les fichiers suivants sont des **placeholders** ou **legacy** à supprimer:
- `filter_rules.py` - Code basique, remplacé par worker_meta
- `metadata_extractor.py` - Remplacé par worker_meta
- `organizer.py` - Vide ou inexistant
- `proxy_factory.py` - Logique déplacée dans worker.py
- `dashboard.py` - Ancien Streamlit, remplacé par React

**TODO:** Nettoyer le code pour supprimer tout module/code Legacy.

### 3.4 Fonctionnalités Dashboard manquantes

| Fonctionnalité | Priorité | Notes |
|----------------|----------|-------|
| Vue détail fichiers par tâche | Basse | Pas urgent |
| Panneau configuration proxy | **Haute** | Profils FFmpeg configurables |
| Export rapports | Moyenne | Format **CSV** (pas PDF/HTML) |
| Panneau attribution priorités auto | Haute | Basé sur cadreurs, agents, caméras |

**TODO Dashboard:**
- Panneau config proxy (ou fichier config avec profils prédéfinis)
- Export CSV des rapports
- Panneau configuration attribution automatique des priorités
  - Voir documentation existante sur ce sujet
  - Basé sur: cadreurs, agents, caméras, etc.

---

## 4. Logiques INCOHÉRENTES ou PROBLÉMATIQUES

### 4.1 Chemins API vs Worker (AUDIT GLOBAL REQUIS)

L'API utilise `/nas/` comme préfixe, le worker utilise `/app/mnt_data/`.
La fonction `transform_path_for_worker()` gère cette conversion mais c'est fragile.

**TODO:** Audit spécifique sur la gestion des chemins sur l'ENSEMBLE du projet (B1 + B2 + autres briques). Ce problème n'est probablement pas isolé à B2.

### 4.2 Documentation vs Code (À METTRE À JOUR)

Le fichier `CLAUDE.md` mentionne des fichiers qui n'existent plus ou sont des placeholders:
- `filter_rules.py` (13898 lignes) - En réalité simplifié ou absent
- `metadata_extractor.py` (19917 lignes) - Remplacé par worker_meta
- `organizer.py` (8962 lignes) - Vide/absent

**TODO:** Mettre à jour toute la documentation (CLAUDE.md et docs/) pour refléter la vraie structure du code.

### 4.3 Double système de pause (RÉSOLU)

~~Avant confusion entre Pause Queue, Pause Worker, Pause Tâche.~~

**CORRIGÉ le 10/12/2025:** Maintenant 4 boutons distincts avec comportements clairs.

### 4.4 Comptage fichiers écrasé (RÉSOLU)

~~`update_task_stats()` écrasait `total_files` après chaque proxy.~~

**CORRIGÉ le 10/12/2025:** Colonnes `audio_count`, `photo_count`, `other_count` préservées.

---

## 5. État par fichier source

### 5.1 API (`prep/api/src/`)

| Fichier | Lignes | État | Rôle |
|---------|--------|------|------|
| `main.py` | ~850 | ✅ OK | Point d'entrée FastAPI, tous endpoints |
| `database.py` | ~750 | ✅ OK | Schéma SQLite, CRUD, migrations |
| `pipeline.py` | ~190 | ✅ OK | Orchestration workflow (simplifié) |
| `brique1_sync.py` | ~390 | ✅ OK | Sync avec B1, extraction info path |
| `paths.py` | ~170 | ✅ OK | Conversion chemins NAS/Docker |
| `proxy_generator.py` | ~400 | ✅ OK | Génération FFmpeg (utilisé par worker) |
| `config.py` | ~250 | ✅ OK | Configuration centralisée YAML |
| `filter_rules.py` | ? | ⚠️ LEGACY | À supprimer |
| `metadata_extractor.py` | ? | ⚠️ LEGACY | À supprimer |
| `organizer.py` | ? | ⚠️ LEGACY | À supprimer |
| `proxy_factory.py` | ? | ⚠️ LEGACY | À supprimer |
| `dashboard.py` | ? | ⚠️ LEGACY | À supprimer |

### 5.2 Workers

| Fichier | Lignes | État | Rôle |
|---------|--------|------|------|
| `worker/src/worker.py` | ~855 | ✅ OK | Worker proxy avec pause/kill |
| `worker-meta/src/worker_meta.py` | ~845 | ✅ OK | Worker scan + classification + metadata |

### 5.3 Dashboard (`prep/dash/src/`)

| Fichier | Lignes | État | Rôle |
|---------|--------|------|------|
| `App.tsx` | ~360 | ✅ OK | Composant principal |
| `types/api.ts` | ~430 | ✅ OK | Types TypeScript + helpers |
| `services/api.ts` | ~245 | ✅ OK | Client API REST |
| `components/TaskCard.tsx` | ~330 | ✅ OK | Carte tâche + boutons |
| `components/TasksList.tsx` | ~265 | ✅ OK | Liste groupée |
| `components/Sidebar.tsx` | ~245 | ✅ OK | Stats + contrôles worker |
| `components/StatsCards.tsx` | ~100 | ✅ OK | Cartes statistiques |
| `components/StatusBadge.tsx` | ~50 | ✅ OK | Badge statut |
| `components/StepProgress.tsx` | ~80 | ✅ OK | Progression workflow |
| `components/ProgressBar.tsx` | ~30 | ✅ OK | Barre de progression |
| `components/ActionBar.tsx` | ~80 | ✅ OK | Filtres + sync |
| `components/Header.tsx` | ~50 | ✅ OK | En-tête |
| `components/LoginForm.tsx` | ~80 | ✅ OK | Login |
| `contexts/ToastContext.tsx` | ~100 | ✅ OK | Notifications |

---

## 6. Recommandations prioritaires (révisées)

### P0 - URGENT (bloquant workflow)

| # | Action | Effort | Notes |
|---|--------|--------|-------|
| 1 | **Pipeline 3 modes** (Full Auto / Semi-Auto / Manuel) | 8h | Actuellement tout est manuel |
| 2 | **Profils encodage FFmpeg** configurables | 4h | Via Dashboard ou fichier config |
| 3 | **Nettoyer code Legacy** (filter_rules, metadata_extractor, etc.) | 2h | Supprimer fichiers inutilisés |

### P1 - HAUTE PRIORITÉ (qualité fonctionnement)

| # | Action | Effort | Notes |
|---|--------|--------|-------|
| 4 | Vérifier/consolider database.py → 100% | 3h | Audit schéma complet |
| 5 | Classification YAML (zéro hardcodage) | 4h | Externaliser toute config |
| 6 | Clarifier VIDEO_UNKNOWN (sous-catégories) | 2h | Trop vague actuellement |
| 7 | Panneau config priorités auto Dashboard | 4h | Basé sur cadreurs/caméras/agents |
| 8 | Patterns proxy caméra (Sony S01, Canon _L) | 2h | Éviter faux positifs |

### P2 - MOYENNE PRIORITÉ (améliorations)

| # | Action | Effort | Notes |
|---|--------|--------|-------|
| 9 | Tri intelligent tâches Dashboard (comme B1) | 3h | UX améliorée |
| 10 | Barres progression améliorées | 4h | Liste, tâche, fichier |
| 11 | Finaliser extraction metadata + tests | 4h | Vérification complète |
| 12 | Export rapports CSV | 3h | Pas PDF/HTML |
| 13 | Mettre à jour documentation | 3h | CLAUDE.md + docs/ |

### P3 - BASSE PRIORITÉ (différé)

| # | Action | Effort | Notes |
|---|--------|--------|-------|
| 14 | Parser sidecars Sony XML | 4h | Quand extraction metadata stable |
| 15 | Parser sidecars Canon XMP | 4h | Quand extraction metadata stable |
| 16 | Extraction GPS (GoPro/DJI) | 6h | Fonctionnalité avancée |
| 17 | Classement photos/sons | 4h | Seul aspect Files Organizer utile |
| 18 | Vue détail fichiers Dashboard | 4h | Pas urgent |
| 19 | Audit global chemins API/Worker | 6h | Concerne tout le projet |

### DIFFÉRÉ / NON PRIORITAIRE

| Action | Raison |
|--------|--------|
| Activer HEVC QSV sur Orico | Sera géré par profils FFmpeg + migration Orico pas d'actualité |
| Symlinks Files Organizer | Proscrits pour le moment sur proxies/rushes master |
| Queue Redis | Polling API fonctionne, optimisation future |
| Parallélisation encodage | Optimisation future |

---

## 7. TODO Liste consolidée

### À faire maintenant

- [ ] **P0** Pipeline 3 modes (Full Auto / Semi-Auto / Manuel)
- [ ] **P0** Profils encodage FFmpeg configurables
- [ ] **P0** Nettoyer code Legacy
- [ ] **P1** Vérifier database.py → 100%
- [ ] **P1** Classification YAML complète (zéro hardcodage)
- [ ] **P1** Clarifier VIDEO_UNKNOWN
- [ ] **P1** Panneau config priorités auto

### À faire ensuite

- [ ] **P2** Tri intelligent tâches Dashboard
- [ ] **P2** Barres progression améliorées
- [ ] **P2** Finaliser extraction metadata + tests
- [ ] **P2** Export CSV
- [ ] **P2** Mettre à jour documentation

### À différer

- [ ] **P3** Parser sidecars Sony/Canon
- [ ] **P3** Extraction GPS
- [ ] **P3** Classement photos/sons
- [ ] **P3** Vue détail fichiers
- [ ] **P3** Audit global chemins

---

## 8. Conclusion

B2 Prep est à **~50% de complétion** avec des fondations solides (API, Workers, Dashboard).

**Priorité immédiate:** Implémenter le pipeline 3 modes et les profils FFmpeg pour sortir du mode 100% manuel.

**Points forts:**
- Architecture solide API + Workers + Dashboard
- Proxy Factory avec déduplication
- Système pause/kill FFmpeg fonctionnel
- Classification multi-catégories

**Points à améliorer en priorité:**
- Pipeline automatique (actuellement tout manuel)
- Profils encodage configurables
- Nettoyage code Legacy
- Configuration 100% YAML

---

*Audit généré le 2025-12-10 par Claude Code*
*Mis à jour avec remarques utilisateur*
