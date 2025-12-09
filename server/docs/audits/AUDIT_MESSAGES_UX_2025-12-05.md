# Audit Messages et Interactions Utilisateur O-GMIT

**Date**: 5 décembre 2025
**Version**: v11.5.4
**Objectif**: Analyser la cohérence des messages entre Agent macOS (via Dashboard) et Agent Web (PWA)

---

## Table des matières

1. [Architecture des interactions](#architecture-des-interactions)
2. [Inventaire des messages par composant](#inventaire-des-messages)
3. [Analyse comparative Agent macOS vs PWA](#analyse-comparative)
4. [Problèmes d'incohérence détectés](#problemes-incoherence)
5. [Recommandations UX](#recommandations-ux)
6. [Plan d'harmonisation](#plan-harmonisation)

---

## 1. Architecture des interactions

### Flux Agent macOS (via Dashboard)

```
┌──────────────────────────────────────────────────────────────┐
│                        DASHBOARD REACT                        │
│                                                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐   │
│  │ ToastContext│  │   Dialogs   │  │     JobCard         │   │
│  │ (messages)  │  │ (décisions) │  │ (status + actions)  │   │
│  └─────────────┘  └─────────────┘  └─────────────────────┘   │
│         │                │                    │                │
│         └────────────────┼────────────────────┘                │
│                          ↓                                     │
│                    ┌──────────┐                                │
│                    │   API    │                                │
│                    └────┬─────┘                                │
└─────────────────────────┼──────────────────────────────────────┘
                          │
                          ↓
┌─────────────────────────┴──────────────────────────────────────┐
│                      AGENT macOS (Python)                       │
│                                                                 │
│  - Pas d'interface propre                                       │
│  - Exécute les commandes du Dashboard                           │
│  - Envoie les statuts via API                                   │
│  - Logs dans la console                                         │
└─────────────────────────────────────────────────────────────────┘
```

### Flux Agent Web (PWA)

```
┌─────────────────────────────────────────────────────────────────┐
│                        PWA (JavaScript)                          │
│                                                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌────────────────────────┐  │
│  │ showStatus()│  │   alert()   │  │  UI directe (HTML)     │  │
│  │ (bandeau)   │  │ (bloquant)  │  │  (boutons, progress)   │  │
│  └─────────────┘  └─────────────┘  └────────────────────────┘  │
│                                                                  │
│  Interface PROPRE à l'utilisateur invité                        │
│  OU visible dans le Dashboard (via API state)                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. Inventaire des messages par composant

### 2.1 Dashboard React - Toasts (ToastContext.tsx)

| Type | Icône | Durée | Couleur |
|------|-------|-------|---------|
| `success` | ✓ | 3000ms | Vert |
| `error` | ✗ | 5000ms | Rouge |
| `warning` | ⚠ | 4000ms | Orange |
| `info` | ℹ | 3000ms | Bleu |

**Messages identifiés dans le code:**

| Fichier | Message | Type |
|---------|---------|------|
| ArchiveDialog.tsx:26 | `Tâche archivée` | success |
| ArchiveDialog.tsx:26 | `Tâche supprimée de l'interface` | success |
| ArchiveDialog.tsx:34 | `Erreur lors de l'opération` | error |
| DeleteJobDialog.tsx:29 | `Tâche supprimée définitivement` | success |
| DeleteJobDialog.tsx:33 | `Erreur lors de la suppression` | error |
| DeltaDialog.tsx:44 | `Copie complète lancée !` | success |
| DeltaDialog.tsx:49 | `Erreur lors de la création` | error |
| DeltaDialog.tsx:64 | `Copie de X nouveaux fichiers lancée !` | success |
| DeltaDialog.tsx:68 | `Erreur lors de la création` | error |
| DuplicateDialog.tsx:43 | `Nouvelle copie lancée !` | success |
| DuplicateDialog.tsx:47 | `Erreur lors de la création` | error |
| ResumeDialog.tsx:54 | `Nouvelle copie lancée !` | success |
| ResumeDialog.tsx:59 | `Erreur lors de la création` | error |
| ResumeDialog.tsx:71 | `Re-vérification lancée !` | success |
| ResumeDialog.tsx:75 | `Reprise du transfert lancée !` | success |
| ResumeDialog.tsx:80 | `Erreur lors de la reprise` | error |

### 2.2 Dashboard React - Labels de statuts (StatusBadge.tsx)

| Statut API | Label affiché | Couleur |
|------------|---------------|---------|
| PENDING | En attente | Gris |
| SCANNING | Scan... | Bleu |
| RUNNING | En cours | Bleu |
| PAUSING | Pause... | Jaune |
| PAUSED | En pause | Jaune |
| RESUMING | Reprise... | Bleu |
| CANCELLING | Annulation... | Orange |
| CANCELLED | Annulé | Orange |
| VERIFYING_SERVER | Vérification | Bleu |
| VERIFIED_OK | Vérifié | Vert |
| FAILED | Échec | Rouge |
| CORRUPTED | Corrompu | Rouge |
| TRANSFER_ERROR | Erreur | Rouge |
| EJECTED | Éjecté | Vert foncé |
| DISCONNECTED | Déconnecté | Gris |

### 2.3 Dashboard React - Dialogs (décisions utilisateur)

#### DeltaDialog (nouveaux fichiers)
- **Titre**: `🆕 Nouveaux fichiers détectés`
- **Message**: `Nouveaux fichiers détectés sur cette carte !`
- **Actions**:
  - `Annuler` (rouge)
  - `Tout copier` (orange)
  - `Nouveaux uniquement` (vert)

#### DuplicateDialog (carte déjà transférée)
- **Titre**: `⚠️ Carte déjà transférée`
- **Message**: `Cette carte a déjà été transférée !`
- **Actions**:
  - `Annuler` (rouge)
  - `Nouvelle copie quand même` (orange)

#### ResumeDialog (reprise transfert)
- **Titre FAILED**: `⚠️ Transfert précédent existant`
- **Titre CORRUPTED**: `⚠️ Corruption possible détectée`
- **Message FAILED**: `Un transfert précédent existe pour cette carte !`
- **Message CORRUPTED**: `Une erreur de corruption possible pour cette carte !`
- **Actions**:
  - `Annuler` (rouge)
  - `Nouvelle copie` (orange)
  - `Reprendre` ou `Réparer` (vert)

#### ArchiveDialog
- **Titre**: `Confirmation requise`
- **Message archive**: `Archiver cette tâche en erreur ?`
- **Message delete**: `Supprimer définitivement cette tâche en erreur ?`

#### DeleteJobDialog
- **Titre**: `Supprimer cette tâche ?`
- **Warning**: `Action irréversible`

### 2.4 PWA - Messages de statut (showStatus)

| Fichier | Message | Type |
|---------|---------|------|
| app.js:28 | `Erreur: {message}. Rechargez la page.` | error |
| app.js:274 | `Veuillez entrer votre token API` | error |
| app.js:287 | `Veuillez sélectionner ou saisir un cadreur` | error |
| app.js:300 | `Veuillez sélectionner ou saisir une caméra` | error |
| app.js:306 | `Veuillez sélectionner une date de tournage` | error |
| app.js:317 | `Validation du token en cours...` | warning |
| app.js:323 | `Token invalide - impossible de récupérer le projet` | error |
| app.js:401 | `Token oublié` | info |
| config.js:163 | `Token oublié` | warning |
| config.js:525 | `Veuillez entrer un token` | error |
| config.js:531 | `Recherche du serveur...` | warning |
| config.js:539 | `Serveur non trouvé. Vérifiez votre connexion.` | error |
| config.js:556 | `Token invalide ou expiré` | error |
| config.js:558 | `Erreur serveur: {status}` | error |
| config.js:598 | `Erreur de connexion au serveur` | error |
| commands.js:101 | `Transfert mis en pause par un administrateur. Veuillez patienter.` | (persistent) |
| commands.js:130 | `✅ Reprise autorisée par l'administrateur` | success |
| commands.js:201 | `⚠️ Transfert annulé par un administrateur` | warning |
| commands.js:225 | `✅ Vous avez été débloqué par l'administrateur` | success |
| commands.js:394 | `✅ Vous avez été débloqué ! Vous pouvez reprendre votre transfert.` | success |
| commands.js:426-428 | `🚫 Upload arrêté - {reason}` | error |
| commands.js:518 | `✅ Vous avez été débloqué ! Vous pouvez reprendre votre transfert.` | success |
| commands.js:594 | `Récupération des fichiers corrompus...` | warning |
| commands.js:609 | `Repair impossible: {message}` | error |
| commands.js:615 | `Aucun fichier corrompu à réparer` | warning |
| commands.js:632-633 | `Les fichiers source ne sont plus disponibles...` | error |
| commands.js:637-638 | `Veuillez re-sélectionner la carte source...` | error |
| commands.js:643 | `Préparation de X fichiers à réparer...` | warning |
| commands.js:659 | `Initialisation du repair...` | warning |
| commands.js:682 | `Réparation de X fichiers...` | warning |
| commands.js:727 | `Erreur repair: {message}` | error |

### 2.5 PWA - Alertes bloquantes (alert())

| Fichier | Message |
|---------|---------|
| commands.js:432-437 | `UPLOAD ARRÊTÉ\n\nVotre appareil a été bloqué par un administrateur.\n\nRaison: {reason}\n\nVous ne pouvez plus uploader de fichiers tant que vous êtes bloqué.` |

### 2.6 PWA - Validation de date (dateHint)

| Condition | Message |
|-----------|---------|
| Date future | `⛔ Date dans le futur (non autorisé)` |
| Date trop ancienne | `⛔ Plus de X jours (non autorisé)` |

### 2.7 Agent macOS - Logs console

| Niveau | Message type | Contexte |
|--------|--------------|----------|
| INFO | `🚀 Agent O-GMIT démarré. ID: {id}` | Démarrage |
| INFO | `📡 Cerveau (API) : {url}` | Connexion |
| INFO | `📋 Projet actif: {name}` | Projet |
| INFO | `📋 Carte scannée: {path} -> {status}` | Scan |
| INFO | `📤 Carte retirée: {path}` | Éjection |
| WARNING | `Impossible de contacter le serveur (Heartbeat échoué).` | Réseau |
| WARNING | `Arrêt manuel de l'agent (Ctrl+C).` | Arrêt |
| INFO | `🔌 Notification de déconnexion au serveur...` | Arrêt |

### 2.8 Agent macOS - Messages d'erreur rsync (worker.py)

| Code | Message | Type |
|------|---------|------|
| 11 | `Fichier disparu (carte éjectée?)` | Fatal |
| 28 | `Espace disque insuffisant sur le NAS` | Fatal |
| 5 | `Erreur I/O - carte corrompue ou éjectée` | Fatal |
| - | `Carte éjectée pendant le transfert` | Fatal |
| - | `Carte source introuvable (éjectée?)` | Fatal |
| 12 | `Erreur protocole réseau - retry possible` | Récupérable |
| 30 | `Timeout réseau - retry possible` | Récupérable |
| 35 | `Connexion refusée (NAS redémarré?) - retry possible` | Récupérable |
| 10 | `Connexion interrompue - retry possible` | Récupérable |
| 23 | `Transfert partiel (réseau) - retry possible` | Récupérable |
| autre | `Rsync code {code} - retry possible` | Récupérable |

---

## 3. Analyse comparative Agent macOS vs PWA

### 3.1 Scénarios identiques - Comparaison des messages

| Scénario | Agent macOS (Dashboard) | PWA |
|----------|-------------------------|-----|
| **Pause par admin** | Toast: aucun (statut badge "En pause") | `Transfert mis en pause par un administrateur. Veuillez patienter.` (persistent) |
| **Reprise par admin** | Toast: aucun (statut badge "En cours") | `✅ Reprise autorisée par l'administrateur` |
| **Annulation par admin** | Toast: aucun (statut badge "Annulé") | `⚠️ Transfert annulé par un administrateur` + retour à config |
| **Blocage device** | N/A (pas de blocage agent macOS) | Alert bloquante + `🚫 Upload arrêté` |
| **Déblocage device** | N/A | `✅ Vous avez été débloqué !` |
| **Carte déjà transférée** | Dialog DuplicateDialog | N/A (pas de détection côté PWA) |
| **Nouveaux fichiers** | Dialog DeltaDialog | N/A (pas de détection côté PWA) |
| **Reprise transfert** | Dialog ResumeDialog | N/A (pas de détection côté PWA) |
| **Erreur réseau** | Badge "Erreur" + logs | Toast error via showStatus |
| **Transfert réussi** | Badge "Vérifié" vert | Section résultat avec détails |

### 3.2 Différences fonctionnelles

| Fonctionnalité | Agent macOS | PWA | Impact |
|----------------|-------------|-----|--------|
| Détection doublon | ✅ Oui (card_scanner) | ❌ Non | PWA peut uploader des doublons |
| Détection DELTA | ✅ Oui | ❌ Non | PWA uploade tout à chaque fois |
| Reprise automatique | ✅ Oui (RESUME mode) | ⚠️ Partiel (via localStorage) | PWA peut perdre l'état |
| Blocage device | ❌ N/A | ✅ Oui | Sécurité PWA uniquement |
| Pause/Resume | ✅ Via Dashboard | ✅ Via bouton local + Dashboard | Cohérent |
| Cancel | ✅ Via Dashboard | ✅ Via bouton local + Dashboard | Cohérent |

---

## 4. Problèmes d'incohérence détectés

### 4.1 Incohérences critiques (à corriger)

#### INC-01: Pas de feedback sur pause/resume côté Dashboard pour agent macOS
**Problème**: Quand l'admin met en pause un transfert agent macOS, le Dashboard ne montre qu'un changement de badge (RUNNING → PAUSED). Pas de toast ou notification.

**Recommandation**: Ajouter un toast "Pause demandée" et "Reprise demandée" dans le Dashboard pour le feedback immédiat.

**Fichiers concernés**:
- `dashboard/src/components/JobCard.tsx` (boutons Pause/Resume)

---

#### INC-02: Messages d'erreur rsync non visibles dans le Dashboard
**Problème**: Les messages d'erreur détaillés de rsync (ex: "Espace disque insuffisant sur le NAS") ne remontent pas au Dashboard. L'utilisateur voit juste "Échec".

**Recommandation**: Envoyer le message d'erreur détaillé via l'API et l'afficher dans le tooltip ou une zone dédiée du JobCard.

**Fichiers concernés**:
- `agent/src/modules/worker.py` (envoi du message)
- `api/src/routes/jobs.py` (stockage du message)
- `dashboard/src/components/JobCard.tsx` (affichage)

---

#### INC-03: PWA n'a pas de détection doublon/delta
**Problème**: La PWA uploade tout le contenu à chaque fois, sans détecter si les fichiers existent déjà. L'agent macOS fait cette détection.

**Impact**: Surconsommation bande passante, temps d'upload inutile.

**Recommandation**:
- Court terme: Documenter la limitation
- Moyen terme: Implémenter la détection côté API (comparer hash avant upload)

---

#### INC-04: Vocabulaire incohérent "Supprimer" vs "Archiver"
**Problème**:
- ArchiveDialog dit "Tâche supprimée de l'interface" pour une action d'archivage
- DeleteJobDialog dit "Tâche supprimée définitivement" pour une vraie suppression

**Recommandation**:
- Archiver → "Tâche déplacée vers l'historique"
- Supprimer → "Tâche supprimée définitivement"

**Fichiers concernés**:
- `dashboard/src/components/dialogs/ArchiveDialog.tsx:26`

---

### 4.2 Incohérences mineures (amélioration UX)

#### INC-05: Émojis incohérents entre Dashboard et PWA

| Contexte | Dashboard | PWA |
|----------|-----------|-----|
| Succès | `🚀` | `✅` |
| Archive | `📦` | N/A |
| Suppression | `🗑️` | N/A |
| Vérification | `🔍` | N/A |
| Erreur | Pas d'émoji | `❌`, `🚫`, `⛔` |
| Warning | Pas d'émoji | `⚠️` |

**Recommandation**: Unifier les émojis (préférer ceux de la PWA qui sont plus expressifs).

---

#### INC-06: Messages persistants vs temporaires
**Problème**:
- Dashboard: Les toasts disparaissent après 3-5 secondes
- PWA: Le message de pause admin reste affiché en permanence (via `showPersistentAdminMessage`)

**Impact**: Cohérence UX - certains messages importants peuvent être manqués sur le Dashboard.

**Recommandation**: Ajouter des messages persistants dans le Dashboard pour les actions admin (pause, cancel).

---

#### INC-07: Feedback utilisateur pour validation token
**Problème**:
- Dashboard: Pas de message de succès à la connexion
- PWA: Pas de message de succès non plus (commentaire explicite: "l'absence d'erreur suffit")

**Impact**: L'utilisateur ne sait pas si la connexion est vraiment établie.

**Recommandation**: Ajouter un indicateur visuel de connexion réussie (icône verte, texte "Connecté").

---

#### INC-08: Statuts traduits différemment

| Statut API | Dashboard (StatusBadge) | PWA | Recommandation |
|------------|-------------------------|-----|----------------|
| FAILED | Échec | "échoué" | Unifier → "Échec" |
| CANCELLED | Annulé | "annulé" | OK (cohérent) |
| CORRUPTED | Corrompu | "corruption détectée" | Unifier → "Corrompu" |
| TRANSFER_ERROR | Erreur | "interrompu (erreur réseau)" | PWA plus explicite ✓ |

---

## 5. Recommandations UX

### 5.1 Principes à adopter

1. **Message explicite > Badge silencieux**: Toujours accompagner un changement de statut important d'un message visible.

2. **Cohérence émojis**: Utiliser un set standard:
   - ✅ Succès
   - ❌ Erreur fatale
   - ⚠️ Warning/Attention
   - 🔄 En cours/Traitement
   - ⏸️ Pause
   - 🚀 Démarrage
   - 📦 Archive
   - 🗑️ Suppression

3. **Messages actionnables**: Chaque message d'erreur doit indiquer une action possible:
   - ❌ "Erreur" → ❌ "Erreur: Espace disque insuffisant. Libérez de l'espace sur le NAS."

4. **Durée adaptée au contenu**:
   - Info simple: 3s
   - Warning: 5s
   - Erreur: Persistant jusqu'à action utilisateur
   - Actions admin: Persistant jusqu'à fin de l'action

### 5.2 Propositions de nouveaux messages

#### Pour le Dashboard (actions admin sur agent macOS)

```typescript
// Pause demandée
showToast('⏸️ Pause demandée', 'info');

// Reprise demandée
showToast('▶️ Reprise demandée', 'info');

// Annulation demandée
showToast('🛑 Annulation demandée', 'warning');

// Erreur avec détail
showToast(`❌ Échec: ${job.error_message}`, 'error');
```

#### Pour la PWA (cohérence avec Dashboard)

```javascript
// Remplacer les alerts par des modals
// Blocage: Au lieu de alert(), utiliser une UI dédiée (déjà fait avec showBlockedUI)

// Uniformiser les messages de succès
showStatus('✅ Transfert terminé avec succès', 'success');  // Au lieu de section dédiée
```

---

## 6. Plan d'harmonisation

### Phase 1 - Corrections critiques (1-2h)

| ID | Action | Fichier | Priorité |
|----|--------|---------|----------|
| INC-04 | Corriger "supprimée de l'interface" → "déplacée vers l'historique" | ArchiveDialog.tsx:26 | Haute |
| INC-01 | Ajouter toasts pour Pause/Resume/Cancel dans JobCard | JobCard.tsx | Haute |

### Phase 2 - Améliorations UX (2-4h)

| ID | Action | Fichier | Priorité |
|----|--------|---------|----------|
| INC-02 | Remonter error_message dans l'API et l'afficher | worker.py, JobCard.tsx | Moyenne |
| INC-05 | Unifier les émojis (adopter set standard) | Tous les fichiers UI | Moyenne |
| INC-06 | Ajouter messages persistants pour actions admin | Dashboard | Moyenne |

### Phase 3 - Fonctionnalités manquantes (4-8h)

| ID | Action | Fichier | Priorité |
|----|--------|---------|----------|
| INC-03 | Détection doublon côté API pour PWA | API routes/uploads.py | Basse |
| INC-08 | Harmoniser traductions statuts | StatusBadge.tsx, PWA | Basse |

---

## Annexe: Glossaire des termes utilisés

| Terme technique | Terme utilisateur (FR) | Contexte |
|-----------------|------------------------|----------|
| PENDING | En attente | Job créé mais pas encore démarré |
| RUNNING | En cours | Transfert actif |
| PAUSED | En pause | Transfert suspendu |
| CANCELLED | Annulé | Transfert annulé volontairement |
| FAILED | Échec | Erreur pendant le transfert |
| CORRUPTED | Corrompu | Fichiers ne correspondent pas aux hash |
| VERIFIED_OK | Vérifié | Tous les fichiers intègres |
| DELTA | Nouveaux fichiers | Fichiers ajoutés depuis dernier transfert |
| DUPLICATE | Doublon | Carte déjà transférée identique |
| RESUME | Reprise | Continuer un transfert interrompu |
| REPAIR | Réparation | Recopier uniquement les fichiers corrompus |

---

*Document généré le 5 décembre 2025*
*Audit réalisé par Claude Code*
