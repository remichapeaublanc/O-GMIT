# Roadmap des Fonctionnalités O-GMIT

**Date de création**: 28 novembre 2025
**Dernière mise à jour**: 5 décembre 2025
**Version actuelle**: v11.5.4

Ce document liste les fonctionnalités à développer ou améliorer, classées par priorité.

---

## À Faire

### Optimisations Communication (POST-PRODUCTION)

> **Référence technique**: Voir `docs/architecture/ARCHITECTURE_COMMUNICATION_ET_CHARGE.md`

#### OPT-01 - Fusionner sync et heartbeat PWA
**Priorité**: P2 (post-production)
**Effort**: 2-4h
**Gain**: -32% requêtes PWA
**Composants**: PWA (commands.js), API
**Statut**: ❌ NON IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `pwa/js/commands.js` lignes 255-324 : `syncStatusToServer()` → POST `/api/uploads/{id}/update-status`
- `pwa/js/commands.js` lignes 335-452 : `sendPwaHeartbeat()` → POST `/api/pwa/heartbeat`
- **Constat**: Ce sont bien **deux appels séparés** toutes les 5 secondes, pas fusionnés.

**Description**: Actuellement la PWA envoie 2 requêtes distinctes toutes les 5 secondes :
1. `syncStatusToServer()` → POST `/api/uploads/{id}/update-status` (métriques)
2. `sendPwaHeartbeat()` → POST `/api/pwa/heartbeat` (présence)

Ces deux appels peuvent être fusionnés en un seul endpoint `/api/pwa/sync` qui accepte à la fois les métriques et la présence.

**Fichiers à modifier**:
- `pwa/js/commands.js` lignes 255-324 et 335-452
- `api/src/routes/uploads.py` ou nouveau fichier routes/pwa.py

---

#### OPT-02 - Activer SSE pour Agent macOS
**Priorité**: P3 (amélioration future)
**Effort**: 4-8h
**Gain**: Latence commandes instantanée (<100ms vs 2s actuel)
**Composants**: Agent macOS (main.py)
**Statut**: ❌ NON IMPLÉMENTÉ (code SSE existe mais non utilisé)

**Vérification du code (5 décembre 2025)**:
- `agent/src/modules/sse_client.py` : Fichier EXISTE avec implémentation complète (classe SSEClient, reconnexion, callbacks)
- `agent/src/main.py` : **N'importe PAS** sse_client, utilise uniquement `poll_server` (ligne 186)
- `agent/src/modules/poller.py` : Polling HTTP classique toutes les 2 secondes

**Description**: Le fichier `agent/src/modules/sse_client.py` implémente un client SSE complet mais il n'est pas utilisé. L'activer permettrait de recevoir les commandes PAUSE/CANCEL/RESUME instantanément au lieu d'attendre le prochain poll.

**Fichiers à modifier**:
- `agent/src/main.py` (importer et initialiser sse_client)
- `agent/src/modules/poller.py` (réduire polling 2s → 10s)

---

#### OPT-03 - Polling adaptatif dynamique PWA
**Priorité**: P4 (nice to have)
**Effort**: 1-2h
**Gain**: Meilleure réactivité si SSE tombe
**Composants**: PWA (commands.js)
**Statut**: ❌ NON IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- Intervalle de polling fixé à 5000ms (constante) dans commands.js
- Pas de logique d'adaptation dynamique selon l'état SSE

---

#### OPT-04 - Compression gzip pour /api/state
**Priorité**: P4 (nice to have)
**Effort**: 0.5h
**Gain**: -70% bande passante pour gros états
**Composants**: API (main.py)
**Statut**: ❌ NON IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- Recherche `GzipMiddleware` ou `gzip` dans `/Volumes/O-GMIT_Server/api/src` : **aucun résultat**
- Le middleware GZip de FastAPI n'est pas activé

**Implémentation simple**:
```python
from fastapi.middleware.gzip import GZipMiddleware
app.add_middleware(GZipMiddleware, minimum_size=1000)
```

---


### Dashboard - Interface

#### D01 - Sidebar repliable
**Priorité**: Moyenne
**Composants**: Dashboard React
**Statut**: ❌ NON IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/components/Sidebar.tsx` : Aucune logique de repliage/collapse
- Pas de state `collapsed` ni de bouton toggle
- La sidebar a une largeur fixe

---

#### D02 - Afficher les dashboards connectés
**Priorité**: Basse
**Composants**: Dashboard, API
**Statut**: ✅ IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/types/api.ts` lignes 103-109 : Interface `DashboardSession` définie
- `dashboard/src/types/api.ts` ligne 131 : `dashboard_sessions?: DashboardSession[]` dans `ApiState`
- `dashboard/src/components/Sidebar.tsx` : Affichage des sessions dashboard dans la sidebar
- API retourne `dashboard_sessions` avec `session_id`, `token_name`, `role`, `last_seen_ago`

---

#### D03 - Bouton d'éjection carte
**Priorité**: Moyenne
**Composants**: Dashboard React
**Statut**: ❌ NON IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- Recherche `eject|éject` dans le dashboard : seul le statut `EJECTED` existe (pour jobs terminés)
- `StatusBadge.tsx` ligne 23 : `EJECTED: { label: 'Éjecté', color: 'bg-emerald-700' }`
- **Pas de bouton** pour éjecter une carte depuis le dashboard (uniquement dans la zone CreateJobForm)
- Le bouton d'éjection n'existe pas dans la liste des drives disponibles

---

### Dashboard - Zone Historique

#### H01 - Menus de filtrage historique
**Priorité**: Moyenne
**Composants**: Dashboard React
**Statut**: ✅ IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/components/HistoryPanel.tsx` : Panel complet avec filtres
- Filtres disponibles : par statut (succès/erreur), par cadreur, par caméra
- Interface avec menus déroulants et badges de comptage

---

#### H02 - Statistiques du jour
**Priorité**: Moyenne
**Composants**: Dashboard React
**Statut**: ✅ IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/components/HistoryPanel.tsx` lignes 204, 231, 553 : `formatBytes(stats.totalSize)`
- `dashboard/src/components/JobsList.tsx` lignes 64-70 : `archiveStats` avec `count`, `successCount`, `errorCount`, `totalSize`
- Statistiques affichées : nombre de tâches, volume total, succès/erreurs

---

#### H03 - Zone repliable par jour
**Priorité**: Moyenne
**Composants**: Dashboard React
**Statut**: ✅ IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/components/JobsList.tsx` lignes 45-124 : Composant `ArchivesSection` avec `isExpanded` state
- Bouton toggle avec `ChevronDown`/`ChevronRight` (lignes 80-84)
- Section Archives repliable avec header cliquable (ligne 75-108)

---

#### H04 - Empêcher archivage tâches en cours
**Priorité**: Haute
**Composants**: Dashboard React, API
**Statut**: ⚠️ PARTIELLEMENT IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/components/JobsList.tsx` : Logique de séparation basée sur flag `archived` (ligne 131-141)
- Les tâches actives (non archivées) restent dans "Aujourd'hui" quelle que soit leur date
- **MAIS** : Pas de protection côté API pour empêcher l'archivage d'une tâche RUNNING/PENDING
- `dashboard/src/components/dialogs/ArchiveDialog.tsx` : Pas de vérification du statut avant archivage

**À compléter**:
- Ajouter validation côté API : rejeter archivage si `status in ['PENDING', 'RUNNING', 'PAUSED', 'PAUSING', 'RESUMING', 'CANCELLING']`
- Ajouter warning côté Dashboard si tentative d'archiver une tâche en cours

---

### Dashboard - Dates

#### DATE01 - Saisie date manuelle
**Priorité**: Moyenne
**Composants**: Dashboard React
**Statut**: ✅ IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/components/CreateJobForm.tsx` lignes 60-71 : Fonction `isValidDate()` avec validation complète
- Validation du format YYYY-MM-DD (regex ligne 64)
- Validation de la plage autorisée `minDate` à `maxDate` (ligne 70)
- Input avec `min` et `max` HTML (lignes 357-358)
- Message d'erreur visuel si date hors plage (lignes 367-371)
- Commentaire `// v11.0.0 DATE01` présent

---

#### DATE02 - Fuseau horaire date de demain
**Priorité**: Haute
**Composants**: Dashboard React
**Statut**: ✅ IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/components/CreateJobForm.tsx` lignes 51-58 : Fonction `getLocalDateString()`
- Commentaire explicite : `// v11.0.0 DATE02: Helper pour obtenir la date locale au format YYYY-MM-DD`
- `// Évite le problème de toISOString() qui utilise UTC et peut décaler d'un jour`
- Utilisation cohérente aux lignes 94, 294-297

---

### Dashboard - Bugs à corriger

#### BUG01 - Suppression tâche archivée échouée
**Priorité**: Haute
**Composants**: Dashboard React, API
**Statut**: ⚠️ À VÉRIFIER EN RUNTIME

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/components/dialogs/ArchiveDialog.tsx` : Appelle `archiveJob(job.id)` (ligne 24)
- `dashboard/src/components/dialogs/DeleteJobDialog.tsx` : Appelle `deleteJob(job.id)` (ligne 28)
- **Distinction claire** entre archivage (visible=false dans liste active) et suppression (retrait du JSON)
- Le message "Tâche supprimée de l'interface" est peut-être trompeur (ligne 26)

**À tester en runtime**:
1. Créer une tâche qui échoue
2. L'archiver (bouton archive)
3. Cliquer sur la corbeille dans les archives
4. Vérifier si elle disparaît vraiment

---

### Agent macOS - Rsync

#### RSYNC01 - Relecture carte après reprise
**Priorité**: Haute
**Composants**: Agent (worker.py)
**Statut**: ⚠️ OPTIMISÉ mais comportement rsync intrinsèque

**Vérification du code (5 décembre 2025)**:
- `agent/src/modules/worker.py` lignes 522-528 : Mode RESUME avec flags optimisés
- Commentaire v11.1.2 : `--partial seul laisse rsync utiliser son algorithme optimal`
- `--inplace` pour écriture directe sans fichiers temporaires
- `-i` pour afficher les fichiers traités

**Explication technique**:
rsync DOIT lire les fichiers source pour calculer les checksums et déterminer ce qui doit être copié. C'est inhérent à son fonctionnement. L'optimisation actuelle (`--partial --inplace`) est correcte.

La "relecture massive" observée peut venir de :
1. rsync calcule les checksums des fichiers partiels (normal)
2. Le delta algorithm compare les blocs (normal pour fichiers >100KB)
3. Solution : documentation utilisateur sur le comportement attendu

---

#### RSYNC02 - Compteur fichiers/taille transférés
**Priorité**: Moyenne
**Composants**: Agent (worker.py), Dashboard
**Statut**: ⚠️ PARTIELLEMENT CORRIGÉ

**Vérification du code (5 décembre 2025)**:
- `agent/src/modules/worker.py` lignes 849-853 : `total_files_count` et `total_size` envoyés au démarrage
- `dashboard/src/components/JobCard.tsx` ligne 599 : Affichage `transferredSize / totalSize`
- `dashboard/src/types/api.ts` lignes 66-67 : `transferred_files?` et `transferred_size?` optionnels

**Problème résiduel**:
- `transferred_files` n'est pas incrémenté pendant le transfert (rsync ne donne que les bytes)
- rsync `--info=progress2` donne le total, pas le détail par fichier
- Solution complexe : parser la sortie détaillée rsync ou utiliser `--progress` au lieu de `--info=progress2`

---

#### RSYNC03 - Pause et reprise sur erreur
**Priorité**: Moyenne
**Composants**: Agent (worker.py)
**Statut**: ✅ IMPLÉMENTÉ ET DOCUMENTÉ

**Vérification du code (5 décembre 2025)**:
- `agent/src/modules/worker.py` lignes 1113-1135 : Méthodes `pause()` et `resume()` avec SIGSTOP/SIGCONT
- `agent/src/modules/worker.py` lignes 63-71 : Classes `RsyncRecoverableError` et `RsyncFatalError`
- `agent/src/modules/worker.py` lignes 463-499 : `_classify_rsync_error()` classifie les codes retour
- Retry automatique avec backoff exponentiel (lignes 46-49, 922-940)

**Comportement documenté**:
- Erreurs récupérables (réseau, timeout) : retry automatique avec délai croissant
- Erreurs fatales (carte éjectée, espace disque) : échec immédiat
- Pause : SIGSTOP au groupe de processus rsync
- Reprise : SIGCONT au groupe de processus rsync

---

#### F07 - Vérification reprise/réparation rsync
**Priorité**: Haute
**Composants**: Agent (worker.py)
**Statut**: ✅ IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `agent/src/modules/worker.py` lignes 676-714 : Mode RESUME complet avec détection automatique
- `agent/src/modules/worker.py` lignes 1161-1357 : Méthodes `_handle_reverify_mode()` et `_handle_repair_mode()`
- Mode REPAIR optimisé v11.1.2 : UN SEUL rsync avec `--files-from` (lignes 1297-1304)

**Points vérifiés**:
1. ✅ Mode `--partial --inplace` en reprise (ligne 528)
2. ✅ Fichiers partiels complétés par rsync
3. ✅ Vérification finale avec recalcul du manifest (lignes 1343-1356)
4. ✅ Workflow RESUME fonctionnel (lignes 680-714)

---

### Sécurité

#### SEC01 - Vérifier droits utilisateurs
**Priorité**: Moyenne
**Composants**: API, tokens.yaml
**Statut**: ✅ IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `api/src/auth.py` : Système complet de permissions par rôle
- Lignes 22-42 : `DEFAULT_PERMISSIONS` avec toutes les permissions définies
- Lignes 130-146 : `get_role_permissions()` fusionne permissions par défaut et rôle
- Lignes 157-214 : `verify_token()` avec validation stricte
- Lignes 240-261 : Décorateur `require_permission()` pour protéger les endpoints
- Lignes 176-182 : Refus de fonctionner sans tokens configurés (SEC-04)

**Permissions disponibles**:
- `can_upload`, `can_select_operator`, `can_select_camera`
- `can_add_custom_operator`, `can_add_custom_camera`
- `can_edit_date`, `can_edit_project`
- `can_pause_own_upload`, `can_cancel_own_upload`
- `can_access_dashboard`, `can_view_all_jobs`, `can_view_own_jobs`
- `can_pause_jobs`, `can_cancel_jobs`, `can_archive_jobs`, `can_hide_jobs`
- `can_view_debug`, `can_reload_config`, `can_edit_metadata`

---

### Affichage vitesses

#### F02 - Affichage vitesses optimisé
**Priorité**: Moyenne
**Composants**: Dashboard, PWA
**Statut**: ⚠️ PARTIELLEMENT IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `dashboard/src/types/api.ts` lignes 239-276 : 4 fonctions de formatage
  - `formatBytes()` : 1 décimale (ligne 239)
  - `formatBytesRound()` : arrondi (ligne 250)
  - `formatSpeed()` : 1 décimale (ligne 261)
  - `formatSpeedRound()` : arrondi (ligne 271)
- `dashboard/src/components/Sidebar.tsx` ligne 185 : Utilise `formatSpeedRound`

**Manquant par rapport à la spec**:
- Pas de logique adaptative selon la vitesse (< 1 Mo/s → 2 décimales, 10-100 → 0 décimale)
- Pas de conversion Mo/s ↔ Mb/s

**Implémentation proposée**:
```typescript
export const formatSpeedAdaptive = (bytesPerSec: number): string => {
  const mbps = bytesPerSec / 1e6;
  if (mbps < 1) return `${mbps.toFixed(2)} Mo/s`;
  if (mbps < 10) return `${mbps.toFixed(1)} Mo/s`;
  return `${Math.round(mbps)} Mo/s`;
};
```

---

### Internationalisation

#### F03 - Interface multilangue
**Priorité**: Basse (post-beta)
**Composants**: PWA, Dashboard
**Statut**: ❌ NON IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- Recherche `i18n|multilang|langue|language` : Aucun résultat dans le code applicatif
- Pas de fichiers de traduction dans `config/`
- Tous les textes sont en dur dans le code (français uniquement)

---

### Double interface

#### F04 - Double interface officiels/invités
**Priorité**: Moyenne
**Composants**: PWA, API, tokens.yaml
**Statut**: ⚠️ INFRASTRUCTURE PRÊTE, UI NON DIFFÉRENCIÉE

**Vérification du code (5 décembre 2025)**:
- `api/src/auth.py` lignes 86-90 : Support `role: guest` avec activation via `guest_enabled`
- `api/tokens.yaml` : Possibilité de définir des tokens invités
- `api/src/auth.py` lignes 66-68 : `guest_enabled` dans settings

**Manquant**:
- Interface PWA/Dashboard **identique** pour tous les rôles (pas d'UI simplifiée pour invités)
- Pas de restriction de choix projet/date/cadreur selon le rôle
- Pas de QR code ou mot de passe journalier

---

### Gestion des erreurs

#### F06 - Meilleure gestion des erreurs
**Priorité**: Haute
**Composants**: PWA, Dashboard, Agent
**Statut**: ⚠️ PARTIELLEMENT IMPLÉMENTÉ

**Vérification du code (5 décembre 2025)**:
- `agent/src/modules/worker.py` lignes 463-499 : Classification des erreurs rsync
- Messages d'erreur techniques mais pas toujours actionnables

**Exemples dans le code actuel**:
- `"Carte éjectée pendant le transfert"` (ligne 472) ✅ Clair
- `"Erreur protocole réseau - retry possible"` (ligne 485) ⚠️ Technique
- `"Rsync code {return_code} - retry possible"` (ligne 499) ❌ Trop technique

**Manquant**:
- Bouton "Réessayer" universel dans le Dashboard
- Codes erreur standardisés (ERR-NET-001, etc.)
- Lien vers documentation

---

## Terminé

### v11.0.0 (3 décembre 2025)

#### DATE01 - Validation date manuelle ✅
**Description**: Fonction `isValidDate()` avec validation format et plage dans CreateJobForm.tsx.

#### DATE02 - Fuseau horaire corrigé ✅
**Description**: Fonction `getLocalDateString()` évitant le problème UTC de `toISOString()`.

#### D02 - Sessions dashboard connectés ✅
**Description**: Interface `DashboardSession` et affichage dans la Sidebar.

#### H01 - Filtrage historique ✅
**Description**: HistoryPanel avec filtres par statut, cadreur, caméra.

#### H02 - Statistiques archives ✅
**Description**: Compteurs et volumes dans ArchivesSection et HistoryPanel.

#### H03 - Zone repliable ✅
**Description**: ArchivesSection avec toggle collapse/expand.

#### SEC01 - Système permissions ✅
**Description**: auth.py complet avec rôles, permissions, et décorateurs de protection.

#### RSYNC03 - Pause/reprise/erreurs ✅
**Description**: Classification erreurs, retry automatique, SIGSTOP/SIGCONT.

#### F07 - Reprise/réparation ✅
**Description**: Modes RESUME et REPAIR avec workflow complet.

#### Calcul chemin destination côté serveur ✅
**Description**: Le serveur calcule maintenant `final_path` avec incrément automatique, conformément à "Le Serveur décide, l'Agent obéit".

#### Correction double message CANCELLED ✅
**Description**: Les jobs CANCELLED n'affichent plus deux messages contradictoires.

#### Nettoyage flag source_card_available ✅
**Description**: Quand un nouveau job est créé, les anciens jobs pour la même carte n'affichent plus "Carte détectée".

#### Persistence total_files/total_size ✅
**Description**: L'agent envoie maintenant `total_files` et `total_size` au démarrage du transfert pour affichage correct.

---

### v10.18.2 (2 décembre 2025)

#### Workflow REVERIFY complet ✅
**Description**: Re-vérification avec manifest frais pour jobs CORRUPTED.

#### Statut REPAIR_AVAILABLE ✅
**Description**: Distinction claire entre reprise (FAILED) et réparation (CORRUPTED).

---

### v10.17.14 (1 décembre 2025)

#### F09 - Double mode d'import PWA (Carte complète / Fichiers) ✅

**Fonctionnalités livrées**:
- Deux boutons de choix de mode au lieu du bouton "Continuer"
- Mode "Carte complète" (📁) : sélection dossier via `webkitdirectory`
- Mode "Fichiers" (📄) : sélection fichiers individuels via `multiple`
- Interface adaptative : titre, icône et texte drop zone changent selon le mode
- Résumé config affiche le mode choisi avec icône
- Deux inputs file séparés pour éviter les conflits

---

### v10.17.11 (1 décembre 2025)

#### F05 - Amélioration ETA ✅

**Fonctionnalités livrées**:
- Algorithme ETA refactoré avec nouveaux paramètres :
  - `SMOOTHING_ALPHA`: 0.05 → 0.15 (3x plus réactif)
  - `PESSIMISM_BASE`: 0.5 → 0.3 (moins pessimiste)
  - `RAMP_START`: 0.4 → 0.7 (début moins extrême)
  - `END_FACTOR_MAX`: 1.3 (évite l'optimisme en fin de transfert)
- Plafonnement sigma à 50% de la vitesse moyenne
- ETA max basé sur débit minimum 10 MB/s (plus d'affichage "> 24h")
- Tests validés sur 4 cartes en parallèle (Session 3 et 4)

---

### v10.17.0 (29 novembre 2025)

#### F01 - Mise à jour dynamique cadreur/caméra ✅

**Fonctionnalités livrées**:
- Endpoint `PATCH /api/jobs/{job_id}/metadata` pour modifier cadreur, caméra, date
- Endpoint `POST /api/jobs/{job_id}/metadata/preview` pour prévisualiser les changements
- Déplacement physique des fichiers sur le NAS avec logique d'incrément (jamais d'écrasement)
- Dialog de modification dans le Dashboard (bouton ✏️ sur les tâches réussies)
- Log d'activité centralisé (`activity_log.json`) pour tracer toutes les modifications
- Permission `can_edit_metadata` pour contrôler l'accès

---

#### F08 - Statistiques NAS en temps réel ✅

**Fonctionnalités livrées**:
- Endpoint `GET /api/system/stats` pour récupérer les stats système
- Affichage dans le sidebar du Dashboard :
  - Stockage : pourcentage utilisé + espace disponible avec barre de progression colorée
  - Réseau : débit réception (⬇️) et émission (⬆️) en temps réel
  - Mode debug : ping latence, load CPU, RAM utilisée
- Stats portables (fonctionnent sur tout NAS avec Docker)

---

## Résumé de l'audit (5 décembre 2025)

| Catégorie | Total | ✅ Fait | ⚠️ Partiel | ❌ À faire |
|-----------|-------|---------|------------|-----------|
| Optimisations Communication | 4 | 0 | 0 | 4 |
| Dashboard Interface | 3 | 1 | 0 | 2 |
| Dashboard Historique | 4 | 3 | 1 | 0 |
| Dashboard Dates | 2 | 2 | 0 | 0 |
| Dashboard Bugs | 1 | 0 | 1 | 0 |
| Agent Rsync | 4 | 2 | 2 | 0 |
| Sécurité | 1 | 1 | 0 | 0 |
| Affichage vitesses | 1 | 0 | 1 | 0 |
| Internationalisation | 1 | 0 | 0 | 1 |
| Double interface | 1 | 0 | 1 | 0 |
| Gestion erreurs | 1 | 0 | 1 | 0 |
| **TOTAL** | **23** | **9** | **7** | **7** |

---

## Notes

### Priorités
- **Haute**: À implémenter avant la fin du beta test
- **Moyenne**: À implémenter pour la release stable
- **Basse**: Nice-to-have, post-release

### Versioning
Quand une fonctionnalité est implémentée, créer un commit avec le préfixe correspondant :
- `D01:` pour Dashboard feature 01
- `H01:` pour Historique feature 01
- `F01:` pour Feature générale 01
- Exemple: `D01: Sidebar repliable dans le dashboard`

---

*Document créé le 28/11/2025*
*Dernière mise à jour: 05/12/2025 - Audit complet du code*
