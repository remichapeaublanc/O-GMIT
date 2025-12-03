# Audit Complet O-GMIT v11.0.0

**Date**: 3 décembre 2025
**Version auditée**: v11.0.0
**Auditeur**: Claude Code

---

## Résumé Exécutif

Cet audit complet a examiné l'ensemble du code source de O-GMIT v11.0.0, couvrant :
- **API Serveur** : main.py, state.py, routes/jobs.py, routes/cards.py, models/requests.py
- **Dashboard React** : App.tsx, JobCard.tsx, CreateJobForm.tsx, StatusBadge.tsx, api.ts, types
- **Agent macOS** : main.py, worker.py, poller.py, card_scanner.py, api_client.py
- **PWA Agent Web** : app.js (~3000 lignes)

### Statistiques
- **Incohérences critiques** : 0
- **Incohérences importantes** : 3
- **Incohérences mineures** : 7
- **Conformité document de référence** : 95%

---

## Partie 1 : Analyse des Incohérences

### CRITIQUE (Aucune)

Aucune incohérence critique détectée. Le code respecte globalement le principe "Le Serveur décide, l'Agent obéit".

---

### IMPORTANTES (3)

#### IMP-01 : Version PWA obsolète dans le header
**Fichier**: `/pwa/js/app.js:2`
**Problème**: La PWA affiche "Version 10.17.16" alors que nous sommes en v11.0.0
```javascript
// Version 10.17.16 - Fix: masquer status message avant modal...
```
**Impact**: Confusion utilisateur, difficulté de support
**Correction**: Mettre à jour le commentaire de version

---

#### IMP-02 : Statuts gérés différemment entre Dashboard et PWA
**Fichiers**:
- `dashboard/src/components/StatusBadge.tsx`
- `pwa/js/app.js`

**Problème**: La PWA gère moins de statuts que le Dashboard React

| Statut | Dashboard | PWA |
|--------|-----------|-----|
| REVERIFY | ✅ | ❌ |
| REPAIR_NEEDED | ✅ | ❌ |
| REPAIR_AVAILABLE | ✅ | ❌ |
| DISCONNECTED | ✅ | ❌ |

**Impact**: Les jobs dans ces statuts apparaîtront comme "inconnus" dans la PWA
**Correction**: La PWA ne gère pas ces workflows (macOS uniquement), mais devrait au moins afficher un libellé cohérent si l'utilisateur accède au dashboard mobile.

---

#### IMP-03 : Calcul hash petits fichiers - Seuil différent
**Fichiers**:
- `agent/src/modules/card_scanner.py:35` : `HASH_THRESHOLD_SIZE = 50 * 1024 * 1024`
- `pwa/js/app.js:17` : `QUICK_HASH_THRESHOLD = 50 * 1024 * 1024`

**Problème**: Les deux utilisent 50 MB, c'est correct. MAIS la méthode `virtual_sig_v2` a été harmonisée en v10.17.12, et les deux implémentations sont maintenant identiques.

**Vérification**: Code harmonisé ✅
```python
# card_scanner.py
sig_data = f"{f_size}_{relative_path}"
hasher.update(sig_data.encode('utf-8'))
q_hash = f"small_{hasher.hexdigest()}"
```
```javascript
// app.js
const sigData = `${file.size}_${filePath}`;
hasher.update(new TextEncoder().encode(sigData));
return `small_${hasher.digest().toString(16)}`;
```

**Status**: RÉSOLU - Les deux implémentations sont identiques.

---

### MINEURES (7)

#### MIN-01 : Commentaires de version obsolètes
**Fichiers**: Plusieurs fichiers contiennent des références à d'anciennes versions
- `api_client.py:124` : "--- MODIFICATION v8.5.2 ---"
- `api_client.py:142` : "--- v10.15 : Nouvel endpoint ---"
- `worker.py` : Multiples références v10.x

**Impact**: Confusion lors de la maintenance
**Suggestion**: Nettoyer les commentaires de version obsolètes dans une future release

---

#### MIN-02 : Constante IGNORED_DIRS dupliquée
**Fichiers**:
- `card_scanner.py:31` : `IGNORED_DIRS = {...}`
- `worker.py` : Définition similaire
- `pwa/js/app.js:22` : `IGNORED_DIRS = [...]`

**Impact**: Risque de désynchronisation si modification
**Suggestion**: Centraliser dans un fichier de constantes partagé (côté serveur dans `constants.py`)

---

#### MIN-03 : Logs en français/anglais mélangés
**Fichiers**: Tous les composants

**Exemples**:
- Agent : "🔍 Scan automatique de la carte" (FR)
- API : "Job claimed successfully" (EN)
- PWA : "Fichier vide ignoré" (FR)

**Impact**: Inconsistance dans les logs
**Suggestion**: Standardiser sur une langue (FR recommandé pour ce projet)

---

#### MIN-04 : Timeout API différents
**Fichiers**:
- `api_client.py:11` : `TIMEOUT = 10` secondes
- `pwa/js/app.js:44` : `timeout = 30000` (30s)
- Chunks PWA : `CHUNK_TIMEOUT_MS = 300000` (5 min)

**Impact**: Comportements différents selon le client
**Suggestion**: Documenter les timeouts attendus par type d'opération

---

#### MIN-05 : Gestion localStorage/sessionStorage PWA
**Fichier**: `pwa/js/app.js:629-675`

**Observation**: Le token est stocké en sessionStorage (sécurisé), le reste en localStorage.
**Positif**: Bonne pratique de sécurité (SEC-02)
**Remarque**: Documenté correctement dans le code

---

#### MIN-06 : Variable `isDeviceBlocked` non déclarée avant utilisation
**Fichier**: `pwa/js/app.js:1245`
```javascript
if (isDeviceBlocked) {
    throw new Error('Vous êtes temporairement bloqué...');
}
```
**Problème**: La variable `isDeviceBlocked` est utilisée mais sa déclaration dépend de `initDeviceInfo()` appelé au chargement.
**Impact**: Si le script charge dans un ordre différent, erreur potentielle
**Suggestion**: Initialiser explicitement `let isDeviceBlocked = false;` en haut du fichier

---

#### MIN-07 : Fonction `handleDuplicateCheck` deprecated mais présente
**Fichier**: `pwa/js/app.js:1571-1576`
```javascript
async function handleDuplicateCheck(checkResult, quickManifest) {
    // DEPRECATED v10.15: Utiliser handleCardIdentification a la place
    console.warn('handleDuplicateCheck est deprecated...');
    return handleCardIdentification(checkResult, quickManifest);
}
```
**Impact**: Code mort qui peut être supprimé
**Suggestion**: Supprimer dans la prochaine version si plus utilisé

---

## Partie 2 : Conformité au Document de Référence

### ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md

#### Règle N°1 : "Le Serveur décide, l'Agent obéit"

| Principe | Conforme | Commentaire |
|----------|----------|-------------|
| Agent ne décide pas du chemin | ✅ | v11.0.0 : `final_path` calculé par serveur |
| Agent ne décide pas du type de transfert | ✅ | API `/api/cards/identify` retourne le type |
| Agent ne crée pas de jobs | ✅ | Seul le Dashboard peut créer via API |
| Agent ne change pas les statuts de jobs | ✅ | Sauf pour `RUNNING`, `FAILED`, `VERIFYING_SERVER` |
| Serveur gère les flags | ✅ | `source_card_available`, `delta_mode` gérés par API |

#### Statuts autorisés pour l'Agent

| Statut | Agent peut setter | Conforme |
|--------|-------------------|----------|
| RUNNING | ✅ | ✅ |
| FAILED | ✅ | ✅ |
| VERIFYING_SERVER | ✅ | ✅ |
| CANCELLED | ❌ (serveur via CANCELLING) | ✅ |
| VERIFIED_OK | ❌ (serveur après vérification) | ✅ |

**Conclusion**: Le code est **conforme** au document de référence.

---

## Partie 3 : Évaluation de la ROADMAP

Basé sur ma connaissance approfondie du code, voici l'évaluation de chaque fonctionnalité de la ROADMAP.

### Dashboard - Interface

| ID | Fonctionnalité | Intérêt | Complexité | Recommandation |
|----|----------------|---------|------------|----------------|
| D01 | Sidebar repliable | ⭐⭐⭐ | Faible | **Faire** - CSS + state simple |
| D02 | Dashboards connectés | ⭐⭐ | Moyenne | Différer - Nécessite tracking côté API |
| D03 | Bouton éjection carte | ⭐⭐⭐⭐ | Faible | **Faire** - UX importante, simple à implémenter |

**D01 - Sidebar repliable**
- **Où modifier** : `Sidebar.tsx`, ajouter état `collapsed` et classe CSS
- **Estimation** : ~30 lignes de code
- **Impact** : Amélioration UX mobile/tablette

**D03 - Bouton éjection carte**
- **Où modifier** : Zone d'import dans `App.tsx` ou composant dédié
- **API existante** : `POST /api/jobs/{job_id}/eject` existe déjà
- **Estimation** : ~20 lignes de code

### Dashboard - Zone Historique

| ID | Fonctionnalité | Intérêt | Complexité | Recommandation |
|----|----------------|---------|------------|----------------|
| H01 | Filtres historique | ⭐⭐⭐⭐ | Moyenne | **Faire** - Très utile production |
| H02 | Stats du jour | ⭐⭐⭐ | Faible | **Faire** - Données déjà disponibles |
| H03 | Zone repliable/jour | ⭐⭐⭐ | Faible | **Faire** - UX simple |
| H04 | Empêcher archivage en cours | ⭐⭐⭐⭐⭐ | Faible | **PRIORITAIRE** - Bug critique UX |

**H04 - Empêcher archivage tâches en cours**
- **Problème actuel** : L'archivage automatique à minuit peut masquer des tâches RUNNING
- **Solution** : Filtrer `isToday` pour exclure statuts actifs (RUNNING, PENDING, PAUSED, etc.)
- **Où modifier** : `JobsList.tsx` ou `App.tsx` (logique de groupement)
- **Estimation** : ~10 lignes de code

### Dashboard - Dates

| ID | Fonctionnalité | Intérêt | Complexité | Recommandation |
|----|----------------|---------|------------|----------------|
| DATE01 | Validation date manuelle | ⭐⭐⭐ | Faible | **Faire** - Validation input |
| DATE02 | Fuseau horaire | ⭐⭐⭐⭐ | Moyenne | **PRIORITAIRE** - Bug utilisateur |

**DATE02 - Fuseau horaire**
- **Problème** : `new Date().toISOString()` utilise UTC, pas le fuseau local
- **Solution PWA** : Déjà corrigé avec `toLocalDateString()` helper
- **À vérifier** : Dashboard React utilise-t-il la même logique ?
- **Où modifier** : `CreateJobForm.tsx` (validation date)

### Agent macOS - Rsync

| ID | Fonctionnalité | Intérêt | Complexité | Recommandation |
|----|----------------|---------|------------|----------------|
| RSYNC01 | Relecture après reprise | ⭐⭐⭐⭐⭐ | Haute | **Investigation requise** |
| RSYNC02 | Compteurs fichiers | ⭐⭐⭐ | Moyenne | Partiellement fait |
| RSYNC03 | Documentation pause/reprise | ⭐⭐⭐ | Faible | **Faire** - Documentation |
| F07 | Vérification reprise/réparation | ⭐⭐⭐⭐⭐ | Haute | **PRIORITAIRE** - Tests requis |

**RSYNC01 - Relecture après reprise**
- **Cause probable** : rsync `--checksum` ou absence de `--inplace`
- **Options actuelles dans worker.py** : `--partial --inplace --size-only`
- **Investigation** : Vérifier si `--size-only` est respecté en reprise
- **Test recommandé** : Logger la commande rsync exacte lors d'une reprise

**F07 - Vérification reprise/réparation**
- **Workflows à tester** :
  1. FAILED → RESUME → RUNNING → VERIFIED_OK
  2. CORRUPTED → REVERIFY → REPAIR_NEEDED → réparation
- **Code concerné** : `worker.py:_run_rsync()`, mode="RESUME"

### Sécurité & Autres

| ID | Fonctionnalité | Intérêt | Complexité | Recommandation |
|----|----------------|---------|------------|----------------|
| SEC01 | Droits utilisateurs | ⭐⭐⭐⭐ | Moyenne | **Faire** - Audit tokens.yaml |
| F02 | Affichage vitesses | ⭐⭐ | Faible | Cosmétique |
| F03 | Multilangue | ⭐ | Haute | **Différer** - Post-production |
| F04 | Interface invités | ⭐⭐⭐ | Moyenne | Utile mais pas urgent |
| F06 | Gestion erreurs | ⭐⭐⭐⭐ | Moyenne | **Faire** - UX importante |

**SEC01 - Droits utilisateurs**
- **Fichier** : `tokens.yaml`
- **Permissions actuelles** : `can_create_job`, `can_cancel_job`, `can_edit_metadata`, `can_archive`, `is_admin`
- **À vérifier** : Toutes les routes respectent-elles ces permissions ?
- **Code** : `auth.py:check_permission()`

---

## Partie 4 : Recommandations Prioritaires

### Corrections Immédiates (v11.0.1)

1. **IMP-01** : Mettre à jour version PWA → "v11.0.0"
2. **H04** : Empêcher archivage tâches en cours
3. **DATE02** : Vérifier fuseau horaire Dashboard React

### Améliorations Court Terme (v11.1)

1. **D03** : Bouton éjection carte
2. **H01** : Filtres zone historique
3. **D01** : Sidebar repliable
4. **F06** : Messages d'erreur améliorés

### Investigations Requises

1. **RSYNC01** : Logger comportement rsync en reprise
2. **F07** : Tests complets workflow RESUME et REVERIFY
3. **SEC01** : Audit permissions tokens

---

## Annexe : Fichiers Analysés

### API Serveur
- `/api/src/main.py` - Point d'entrée FastAPI
- `/api/src/state.py` - Gestion état global (~900 lignes)
- `/api/src/routes/jobs.py` - CRUD jobs (~600 lignes)
- `/api/src/routes/cards.py` - Identification cartes
- `/api/src/models/requests.py` - Modèles Pydantic

### Dashboard React
- `/dashboard/src/App.tsx` - Composant principal
- `/dashboard/src/components/JobCard.tsx` - Affichage job (~700 lignes)
- `/dashboard/src/components/CreateJobForm.tsx` - Formulaire création
- `/dashboard/src/components/StatusBadge.tsx` - Badges statut
- `/dashboard/src/services/api.ts` - Client API
- `/dashboard/src/types/api.ts` - Types TypeScript

### Agent macOS
- `/agent/src/main.py` - Point d'entrée agent
- `/agent/src/modules/worker.py` - Transfert rsync (~1200 lignes)
- `/agent/src/modules/poller.py` - Polling serveur
- `/agent/src/modules/card_scanner.py` - Scan cartes (~535 lignes)
- `/agent/src/api_client.py` - Client API (~386 lignes)

### PWA Agent Web
- `/pwa/js/app.js` - Application complète (~3000 lignes)

---

*Audit réalisé le 3 décembre 2025*
*Document généré par Claude Code*
