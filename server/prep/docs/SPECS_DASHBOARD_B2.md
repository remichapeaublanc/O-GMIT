# Spécifications Dashboard B2 Prep

**Version:** 1.0
**Date:** 2025-12-10
**Statut:** Validé

---

## 1. Vue d'ensemble

**Objectif** : Interface pour suivre et contrôler manuellement le workflow de préparation des rushes en 4 étapes.

### Layout général

```
┌──────────────────────────────────────────────────────────────────────────┐
│  [Sidebar]  │                    [Main Content]                          │
│   240px     │                                                            │
│             │  ┌─────────────────────────────────────────────────────┐   │
│  - Stats    │  │ Header : Titre + User + Actions globales            │   │
│  - Queue    │  └─────────────────────────────────────────────────────┘   │
│  - Stockage │                                                            │
│             │  ┌─────────────────────────────────────────────────────┐   │
│             │  │ Stats Cards : 4 cartes (Pending/Running/Done/Error) │   │
│             │  └─────────────────────────────────────────────────────┘   │
│             │                                                            │
│             │  ┌─────────────────────────────────────────────────────┐   │
│             │  │ Action Bar : [Sync B1] + Filtres rapides            │   │
│             │  └─────────────────────────────────────────────────────┘   │
│             │                                                            │
│             │  ┌─────────────────────────────────────────────────────┐   │
│             │  │ Section "En cours" (auto-expanded)                  │   │
│             │  │   └── TaskCard (dépliable)                          │   │
│             │  │       └── StepProgress + FilesList                  │   │
│             │  └─────────────────────────────────────────────────────┘   │
│             │                                                            │
│             │  ┌─────────────────────────────────────────────────────┐   │
│             │  │ Section "Terminées" (collapsible)                   │   │
│             │  └─────────────────────────────────────────────────────┘   │
│             │                                                            │
│             │  ┌─────────────────────────────────────────────────────┐   │
│             │  │ Section "Archives" (collapsible + tri intelligent)  │   │
│             │  └─────────────────────────────────────────────────────┘   │
│             │                                                            │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Authentification

### 2.1 Flux de connexion

```
┌─────────────────────────────────────────┐
│         O-GMIT Prep Dashboard           │
│                                         │
│  ┌───────────────────────────────────┐  │
│  │  Token d'accès                    │  │
│  │  [________________________]       │  │
│  │                                   │  │
│  │  [Se connecter]                   │  │
│  └───────────────────────────────────┘  │
│                                         │
│  ⚠️ Session expirée (si applicable)     │
└─────────────────────────────────────────┘
```

### 2.2 Gestion du token

| Aspect | Comportement |
|--------|--------------|
| Stockage | `localStorage` (persistant) |
| Header API | `X-API-Token: {token}` |
| Expiration | Jamais (sauf déconnexion manuelle) |
| Déconnexion | Bouton dans le header, efface le token |
| Erreur 401 | Redirige vers login avec message |

### 2.3 Logging des actions

Chaque action utilisateur est loguée avec :
- `token_name` : Nom associé au token
- `action` : Type d'action (sync, start_scan, retry, skip...)
- `task_id` : Tâche concernée
- `timestamp` : Horodatage

---

## 3. Système de priorités

### 3.1 Niveaux de priorité

| Priorité | Valeur | Attribution | Usage |
|----------|--------|-------------|-------|
| `URGENT` | 0 | Manuelle uniquement | Urgence ponctuelle |
| `HIGH` | 1 | Auto (règles) ou manuelle | Tâches prioritaires |
| `NORMAL` | 2 | Par défaut | Tâches standard |
| `LOW` | 3 | Auto (règles) ou manuelle | Tâches déprioritisées |
| `BATCH` | 4 | Manuelle uniquement | Traitement de nuit |

### 3.2 Modes d'utilisation

**Mode Manuel (actuel)** :
- Priorités affichées mais ignorées pour l'ordre d'exécution
- L'utilisateur clique sur la tâche qu'il veut traiter

**Mode Automatique (futur)** :
- Règles automatiques appliquées aux nouvelles tâches
- Override temporaire possible via bouton `[↑ Priorité]`

### 3.3 Modal de configuration priorités

Sources de données :
- `/shared/config/operators.json` → Liste des cadreurs
- `/shared/config/cameras.json` → Liste des caméras

```
┌─────────────────────────────────────────────────────────────────────────┐
│  ⚙️ Configuration des priorités automatiques                            │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ═══════════════════════════════════════════════════════════════════   │
│  🔴 PRIORITÉ HAUTE (1) - Traitement en premier                         │
│  ═══════════════════════════════════════════════════════════════════   │
│                                                                         │
│  Cadreurs :                                                             │
│  [ ] REMI  [ ] SANDRO  [ ] JULES  [ ] ABDELGHANI  [ ] JAVIER           │
│  [ ] TOM   [ ] SYLVAIN [ ] ETIENNE [ ] SEB       [ ] BENOIT            │
│                                                                         │
│  Caméras :                                                              │
│  [ ] FX3   [ ] FX6     [ ] A7S3    [ ] Ronin4D   [ ] A7M4              │
│  [ ] A7M3  [ ] A6700   [ ] OsmoAction5 [ ] OsmoAction4 ...             │
│                                                                         │
│  Source :                                                               │
│  [ ] Agent macOS    [ ] Agent Web                                       │
│                                                                         │
│  ═══════════════════════════════════════════════════════════════════   │
│  🔵 PRIORITÉ BASSE (3) - Traitement en dernier                         │
│  ═══════════════════════════════════════════════════════════════════   │
│                                                                         │
│  Cadreurs : [mêmes options]                                             │
│  Caméras : [mêmes options]                                              │
│  Source : [ ] Agent macOS    [ ] Agent Web                              │
│                                                                         │
│  ─────────────────────────────────────────────────────────────────────  │
│  ℹ️ Les tâches ne correspondant à aucune règle auront la priorité      │
│     NORMALE (2). Les priorités URGENT (0) et BATCH (4) sont            │
│     attribuables uniquement manuellement par tâche.                    │
│  ─────────────────────────────────────────────────────────────────────  │
│                                                                         │
│                                    [Annuler]  [Enregistrer]             │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3.4 Logique d'attribution automatique

```
POUR chaque nouvelle tâche :
  SI (cadreur IN priorité_haute.cadreurs
      OU caméra IN priorité_haute.cameras
      OU source IN priorité_haute.sources) :
    → priorité = HIGH (1)

  SINON SI (cadreur IN priorité_basse.cadreurs
            OU caméra IN priorité_basse.cameras
            OU source IN priorité_basse.sources) :
    → priorité = LOW (3)

  SINON :
    → priorité = NORMAL (2)
```

### 3.5 Stockage de la configuration

```yaml
# /shared/config/settings.yaml (section prep)
prep:
  priority_rules:
    high:
      operators: ["REMI", "SANDRO"]
      cameras: ["FX3", "Ronin4D"]
      sources: ["macos"]  # "macos" | "web"
    low:
      operators: []
      cameras: ["OsmoAction3", "OsmoAction4"]
      sources: ["web"]
```

---

## 4. Composants principaux

### 4.1 Sidebar

| Zone | Contenu |
|------|---------|
| **Connexion** | Statut API (connecté/déconnecté) |
| **Queue Proxy** | N proxies en attente, bouton Pause/Resume global |
| **Stats rapides** | Tâches aujourd'hui, fichiers traités, proxies générés |
| **Stockage** | Espace disque (comme B1) |

### 4.2 Header

- Titre : "O-GMIT Prep - Préparation Rushes"
- Nom utilisateur connecté
- Bouton Refresh
- Bouton Déconnexion
- Dernière mise à jour (timestamp)

### 4.3 Stats Cards (4 cartes horizontales)

| Carte | Icône | Couleur | Contenu |
|-------|-------|---------|---------|
| En attente | Clock | Gris | N tâches PENDING |
| En cours | Loader (spin) | Bleu | N tâches RUNNING |
| Terminées | CheckCircle | Vert | N tâches COMPLETED |
| Erreurs | AlertCircle | Rouge | N tâches avec erreurs |

### 4.4 Action Bar

- **Bouton principal** : `[Sync depuis Backup]`
- **Filtres rapides** (pills) : `Toutes` | `En cours` | `Erreurs` | `Terminées`

---

## 5. TaskCard

### 5.1 Header (toujours visible)

```
┌─────────────────────────────────────────────────────────────────────────┐
│ [StatusBadge] │ 10 déc 14:32 │ REMI │ FX3 │ 24 fich │ 18 rushes │ [▼] │
├─────────────────────────────────────────────────────────────────────────┤
│ ● Sync ─── ● Scan ─── ○ Metadata ─── ○ Proxy                           │
│   ✓         ✓         ⏳ 12/24       ⏸ waiting                          │
└─────────────────────────────────────────────────────────────────────────┘
```

**Éléments :**
- StatusBadge : état global
- Date de création
- Opérateur (cadreur)
- Caméra
- Nombre de fichiers total
- Nombre de rushes détectés
- Nombre d'erreurs (si > 0)
- Chevron expand/collapse

### 5.2 StepProgress (barre d'étapes)

- 4 cercles reliés par des lignes
- Cercle plein vert = étape terminée
- Cercle avec spinner = étape en cours
- Cercle vide = étape à faire
- Sous chaque cercle : mini-stat (ex: "12/24")

### 5.3 Détails (expandable)

```
┌─────────────────────────────────────────────────────────────────────────┐
│ ÉTAPE ACTUELLE : Metadata Extraction                                    │
│ ████████████████████░░░░░░░░  75% (18/24 fichiers)                     │
│                                                                         │
│ En cours : A7S3_0042.MP4 - Extraction FFprobe...                        │
│                                                                         │
│ ─────────────────────────────────────────────────────────────────────  │
│ 📁 Fichiers (24)                                              [▼]      │
│ Afficher : [Tous] [Rushes (18)] [Ignorés (4)] [Erreurs (2)]            │
│                                                                         │
│  ✓ A7S3_0001.MP4    Rush    1.2 Go    00:02:34    HEVC                 │
│  ⚠ A7S3_0015.MP4    Rush    1.1 Go    ERROR: timeout    [Retry] [Skip] │
│  ─ CLIPINFO.BIM     Meta    12 Ko     (ignoré)                         │
│ ─────────────────────────────────────────────────────────────────────  │
│                                                                         │
│ Source : /volume1/RUSHES/PROJECT/2025-12-10/REMI_FX3/                   │
│ Job B1 : backup_abc123                                                  │
│ ─────────────────────────────────────────────────────────────────────  │
│                                                                         │
│ [Relancer erreurs]  [Passer à Proxy →]  [Mettre en pause]  [Annuler]   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 6. Statuts de tâche

| Statut | Couleur | Description |
|--------|---------|-------------|
| `PENDING` | Gris | Tâche créée, aucune étape lancée |
| `SYNCED` | Bleu clair | Sync B1 OK, prête pour Scan |
| `SCANNING` | Bleu | Scan+Filter en cours |
| `SCANNED` | Bleu clair | Scan terminé, prête pour Metadata |
| `EXTRACTING` | Bleu | Extraction metadata en cours |
| `EXTRACTED` | Bleu clair | Metadata terminée, prête pour Proxy |
| `PROXYING` | Vert | Génération proxy en cours |
| `COMPLETED` | Vert foncé | Toutes étapes terminées |
| `COMPLETED_WITH_ERRORS` | Orange | Terminé mais certains fichiers en erreur |
| `PAUSED` | Jaune | Mis en pause par l'utilisateur |
| `ERROR` | Rouge | Erreur bloquante |

---

## 7. Boutons d'action selon l'état

| État | Boutons visibles |
|------|------------------|
| `PENDING` | [Lancer Sync] |
| `SYNCED` | [Lancer Scan] |
| `SCANNED` | [Lancer Metadata] |
| `EXTRACTED` | [Lancer Proxy] |
| `*ING` (en cours) | [Pause] [Annuler] |
| `PAUSED` | [Reprendre] [Annuler] |
| `*_WITH_ERRORS` | [Relancer erreurs] [Passer à suivant] |
| `COMPLETED` | [Archiver] |

---

## 8. Types de fichiers

| Type | Icône | Description |
|------|-------|-------------|
| `rush` | 🎬 | Vidéo à traiter (proxy) |
| `photo` | 📷 | Photo (pas de proxy) |
| `metadata` | 📄 | XML, BIM, THM... (ignoré) |
| `system` | ⚙️ | .DS_Store, ._* (ignoré) |
| `error` | ⚠️ | Fichier en erreur |

---

## 9. Notifications

### 9.1 Toasts (actions non bloquantes)

| Type | Exemple | Durée |
|------|---------|-------|
| Succès | "Sync terminée : 3 nouvelles tâches" | 3s |
| Info | "Extraction metadata lancée" | 2s |
| Warning | "2 fichiers ignorés (format inconnu)" | 5s |
| Erreur simple | "Erreur réseau, réessayez" | 5s |

### 9.2 Modal d'erreur bloquante

```
┌─────────────────────────────────────────────────────────────────────────┐
│  ⚠️ Erreur bloquante                                                    │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  La tâche "REMI_FX3_2025-12-10" a rencontré une erreur critique :      │
│                                                                         │
│  "FFprobe process killed - out of memory"                               │
│                                                                         │
│  Que voulez-vous faire ?                                                │
│                                                                         │
│  [Réessayer]  [Passer les erreurs]  [Mettre en pause]                  │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 10. Responsive Mobile

### 10.1 Breakpoints

| Taille | Comportement |
|--------|--------------|
| `>1024px` (desktop) | Sidebar fixe 240px + contenu |
| `768-1024px` (tablet) | Sidebar cachée, hamburger menu |
| `<768px` (mobile) | Layout vertical, cards pleine largeur |

### 10.2 Adaptations mobile

- Bouton hamburger en haut à gauche
- Sidebar slide depuis la gauche
- StepProgress : icônes seules, labels en dessous
- Actions : menu `...` au lieu de boutons inline

---

## 11. Section Archives (tri intelligent)

Inspiré du HistoryPanel de B1 :

- **Grouper par** : Date | Opérateur | Caméra | Statut
- **Filtres multi-sélection** : Opérateur, Caméra, Statut
- **Stats par groupe** : count, taille, succès, erreurs
- **Actions** : Tout déplier/replier, réinitialiser filtres

---

## 12. Structure des composants React

```
src/
├── App.tsx                    # Layout + routing login/dashboard
├── main.tsx                   # Entry point
├── index.css                  # Tailwind + customs
│
├── components/
│   ├── LoginForm.tsx          # Formulaire connexion
│   ├── Sidebar.tsx            # Barre latérale responsive
│   ├── Header.tsx             # Titre + user + refresh + logout
│   ├── StatsCards.tsx         # 4 cartes stats horizontales
│   ├── ActionBar.tsx          # Sync + filtres + toggle mode
│   │
│   ├── TasksList.tsx          # Container des 3 sections
│   ├── TaskCard.tsx           # Carte tâche dépliable
│   ├── StepProgress.tsx       # Barre 4 étapes horizontale
│   ├── FilesList.tsx          # Liste fichiers dépliable + filtres
│   ├── FileItem.tsx           # Ligne fichier (rush/meta/error)
│   │
│   ├── ProgressBar.tsx        # Barre progression
│   ├── StatusBadge.tsx        # Badge statut
│   │
│   ├── ArchivePanel.tsx       # Section archives + tri intelligent
│   │
│   ├── dialogs/
│   │   ├── ErrorDialog.tsx    # Modal erreur bloquante
│   │   └── PriorityConfigDialog.tsx  # Config priorités
│   │
│   └── Toast.tsx              # Notifications toast
│
├── contexts/
│   └── ToastContext.tsx       # Provider notifications
│
├── services/
│   └── api.ts                 # Appels API + gestion token
│
├── hooks/
│   └── useApi.ts              # Hook polling données
│
└── types/
    └── api.ts                 # Types TypeScript
```

---

## 13. Workflow manuel typique

```
Utilisateur                          Dashboard B2
    │                                     │
    │──── Clique [Sync depuis Backup] ───►│
    │                                     │ POST /api/sync
    │◄─── Affiche nouvelles tâches ───────│
    │                                     │
    │──── Déplie TaskCard ───────────────►│
    │                                     │
    │──── Clique [Lancer Scan] ──────────►│
    │                                     │ POST /api/tasks/{id}/scan
    │◄─── Affiche progression ────────────│
    │                                     │
    │──── Clique [Lancer Metadata] ──────►│
    │                                     │ POST /api/tasks/{id}/extract
    │◄─── Affiche progression ────────────│
    │                                     │
    │      (voit 2 erreurs)               │
    │──── Clique [Skip] sur erreur 1 ────►│
    │──── Clique [Retry] sur erreur 2 ───►│
    │                                     │
    │──── Clique [Lancer Proxy] ─────────►│
    │                                     │ POST /api/tasks/{id}/proxy/start
    │◄─── Affiche progression ────────────│
    │                                     │
    │◄─── Tâche passe en COMPLETED ───────│
    │──── Clique [Archiver] ─────────────►│
```

---

## 14. Polling API

| Donnée | Intervalle | Endpoint |
|--------|------------|----------|
| Liste tâches | 5s | GET /api/v2/tasks |
| Stats globales | 10s | GET /api/v2/stats |
| Queue proxy | 5s | GET /api/v2/proxy/queue |

---

## 15. Palette de couleurs (Tailwind)

```javascript
// tailwind.config.js
colors: {
  'ogmit': {
    'bg': '#0f1419',
    'card': '#1a1f2e',
    'card-hover': '#242b3d',
    'border': '#2d3748',
    'text': '#e2e8f0',
    'text-muted': '#a0aec0',
    'accent': '#10b981',
    'accent-hover': '#059669',
    'warning': '#f59e0b',
    'error': '#ef4444',
    'info': '#3b82f6',
  }
}
```

---

## Historique du document

| Date | Version | Auteur | Changements |
|------|---------|--------|-------------|
| 2025-12-10 | 1.0 | Claude | Création initiale |
