# Audit Complet Dashboard React O-GMIT
**Date:** 2025-12-02
**Version analysée:** v10.19.x

---

## 1. INVENTAIRE DES FICHIERS

```
ui-react/src/
├── App.tsx                          # Point d'entrée, gestion auth + routing dialogs
├── main.tsx                         # Bootstrap React
├── vite-env.d.ts                    # Types Vite
├── types/
│   └── api.ts                       # Types TypeScript + helpers
├── services/
│   └── api.ts                       # Appels API (fetch wrapper)
├── hooks/
│   └── useApi.ts                    # Hook polling état + stats
├── contexts/
│   └── ToastContext.tsx             # Notifications toast
└── components/
    ├── LoginForm.tsx                # Authentification token
    ├── Sidebar.tsx                  # Barre latérale (agents, stats)
    ├── CreateJobForm.tsx            # Formulaire création job (zone import)
    ├── JobsList.tsx                 # Liste jobs (Aujourd'hui / Historique)
    ├── JobCard.tsx                  # Carte individuelle job + boutons
    ├── ProgressBar.tsx              # Barre de progression
    ├── StatusBadge.tsx              # Badge statut coloré
    ├── AdminPanel.tsx               # Panel admin (non utilisé dans flow principal)
    └── dialogs/
        ├── ResumeDialog.tsx         # Dialog reprise job FAILED/CORRUPTED
        ├── DuplicateDialog.tsx      # Dialog carte DUPLICATE
        ├── DeltaDialog.tsx          # Dialog carte DELTA
        ├── ArchiveDialog.tsx        # Dialog confirmation archive
        ├── DeleteJobDialog.tsx      # Dialog suppression définitive
        └── EditMetadataDialog.tsx   # Dialog modification métadonnées
```

---

## 2. INVENTAIRE DES STATUTS

### 2.1 Statuts définis dans `types/api.ts`

```typescript
export type JobStatus =
  | 'PENDING'           // Job créé, en attente
  | 'RUNNING'           // Transfert en cours
  | 'PAUSED'            // En pause
  | 'PAUSING'           // Mise en pause en cours (transitoire)
  | 'RESUMING'          // Reprise en cours (transitoire)
  | 'CANCELLING'        // Annulation en cours (transitoire)
  | 'CANCELLED'         // Annulé
  | 'VERIFYING_SERVER'  // Vérification côté serveur
  | 'VERIFIED_OK'       // Vérifié OK (succès)
  | 'EJECTED'           // Carte éjectée après succès
  | 'FAILED'            // Échec du transfert
  | 'CORRUPTED'         // Vérification échouée (corruption)
  | 'TRANSFER_ERROR'    // Erreur réseau pendant transfert
  | 'DISCONNECTED'      // Agent déconnecté pendant transfert
  | 'RESUME_AVAILABLE'  // Carte réinsérée pour job FAILED
  | 'REPAIR_AVAILABLE'  // Carte réinsérée pour job CORRUPTED
  | 'REVERIFY'          // Re-vérification en cours
  | 'REPAIR_NEEDED'     // Réparation identifiée requise
  | 'DELTA'             // Job DELTA créé
  | 'DELTA_DETECTED'    // ⚠️ Statut intermédiaire agent
  | 'DUPLICATE_DETECTED'// ⚠️ Statut intermédiaire agent
  | 'PRESCAN_NEW'       // ⚠️ Statut intermédiaire agent
  | 'RETRYING'          // Reconnexion en cours
  | 'TRANSFER_COMPLETE' // Transfert terminé (avant vérification)
  | 'BLOCKED';          // Device bloqué
```

### 2.2 Helpers de catégorisation

| Helper | Statuts inclus | Usage |
|--------|---------------|-------|
| `isRunningStatus()` | RUNNING, PAUSING, RESUMING, VERIFYING_SERVER | Jobs actifs |
| `isErrorStatus()` | FAILED, CORRUPTED, TRANSFER_ERROR, CANCELLED | Jobs en erreur |
| `isSuccessStatus()` | VERIFIED_OK, EJECTED | Jobs terminés avec succès |
| `isPendingStatus()` | PENDING, DELTA, RESUME_AVAILABLE, REPAIR_AVAILABLE | Jobs en attente |

### 2.3 Sets locaux dans les composants

**CreateJobForm.tsx - `BUSY_STATUSES`:**
```typescript
const BUSY_STATUSES = new Set([
  'PENDING', 'RUNNING', 'PAUSED', 'CANCELLING', 'PAUSING',
  'RESUMING', 'VERIFYING_SERVER', 'DISCONNECTED'
]);
```
→ Utilisé pour filtrer les drives occupés

**CreateJobForm.tsx - `RESUMABLE_STATUSES`:**
```typescript
const RESUMABLE_STATUSES = new Set([
  'FAILED', 'TRANSFER_ERROR', 'CORRUPTED', 'CANCELLED',
  'RESUME_AVAILABLE', 'REPAIR_AVAILABLE'
]);
```
→ Utilisé pour trouver un job à reprendre

**JobCard.tsx - `ERROR_STATUSES`:**
```typescript
const ERROR_STATUSES = new Set([
  'FAILED', 'CORRUPTED', 'TRANSFER_ERROR', 'CANCELLED', 'FAILED_EJECT'
]);
```
→ Utilisé pour demander confirmation avant archive

**JobCard.tsx - `BLOCKED_STATUSES`:**
```typescript
const BLOCKED_STATUSES = new Set([
  'DELTA_DETECTED', 'DUPLICATE_DETECTED', 'PRESCAN_NEW'
]);
```
→ Statuts qui nécessitent suppression (bouton Delete)

**JobCard.tsx - `TRANSIENT_STATUSES`:**
```typescript
const TRANSIENT_STATUSES = new Set([
  'PAUSING', 'RESUMING', 'CANCELLING', 'RETRYING', 'TRANSFER_COMPLETE'
]);
```
→ États transitoires (bouton Delete après 10s)

**JobsList.tsx - `computeStats()`:**
```typescript
pending: ['PENDING', 'DELTA', 'PAUSED', 'RESUME_AVAILABLE', 'REPAIR_AVAILABLE']
```
→ Pour les statistiques de section

---

## 3. INVENTAIRE DES FONCTIONS API

### 3.1 services/api.ts

| Fonction | Endpoint | Méthode | Usage |
|----------|----------|---------|-------|
| `fetchState()` | `/state` | GET | Polling état global |
| `fetchSystemStats()` | `/system/stats` | GET | Stats stockage |
| `fetchConfigLists()` | `/config/lists` | GET | Listes cadreurs/caméras |
| `fetchClientConfig()` | `/config/client` | GET | Config client + projets |
| `fetchConfigWithProjects()` | - | - | Combine les deux ci-dessus |
| `fetchAvailableCards()` | `/cards/available` | GET | Cartes disponibles |
| `createJob()` | `/jobs/create` | POST | Créer un nouveau job |
| `pauseJob()` | `/jobs/update/{id}` | POST | Mettre en pause |
| `resumeJob()` | `/jobs/update/{id}` | POST | Reprendre |
| `cancelJob()` | `/jobs/update/{id}` | POST | Annuler |
| `retryJob()` | `/jobs/update/{id}` | POST | Réessayer (PENDING) |
| `updateJobStatus()` | `/jobs/update/{id}` | POST | Changer statut générique |
| `archiveJob()` | `/admin/archive/{id}` | POST | Archiver |
| `deleteJob()` | `/admin/job/{id}` | DELETE | Supprimer définitivement |
| `previewMetadataUpdate()` | `/jobs/{id}/metadata/preview` | POST | Prévisualiser modif |
| `executeMetadataUpdate()` | `/jobs/{id}/metadata` | PATCH | Exécuter modif |
| `addOfficialEntry()` | `/config/{type}` | POST | Ajouter cadreur/caméra |
| `blockDevice()` | `/admin/block-device` | POST | Bloquer device |
| `unblockDevice()` | `/admin/unblock-device` | POST | Débloquer device |
| `clearAllBlocks()` | `/admin/clear-all-blocks` | POST | Débloquer tous |
| `cleanSuccess()` | `/admin/clean?force_all=true` | POST | Nettoyer succès |
| `backupJson()` | `/admin/backup` | POST | Backup JSON |
| `cleanAgents()` | `/admin/clean_agents` | POST | Nettoyer agents |
| `unarchiveAll()` | `/admin/unarchive` | POST | Désarchiver tout |
| `verifyToken()` | `/state` + `/config/client` | GET | Vérifier token login |

---

## 4. ARBRE DE DÉCISION - ZONE D'IMPORT (CreateJobForm)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    CLIC SUR "LANCER LA SAUVEGARDE"                          │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
                    ┌───────────────────────────────┐
                    │  Drive sélectionné ?          │
                    └───────────────────────────────┘
                           │                │
                          NON              OUI
                           │                │
                           ▼                ▼
                    Toast warning    ┌───────────────────────────────┐
                    "Sélectionner    │  findFailedJob(agent, mount)  │
                     une source"     │  Cherche job RESUMABLE        │
                                     └───────────────────────────────┘
                                                    │
                                    ┌───────────────┴───────────────┐
                                   OUI                             NON
                                    │                               │
                                    ▼                               ▼
                        ┌─────────────────┐         ┌─────────────────────────┐
                        │ ResumeDialog    │         │ fetchAvailableCards()   │
                        │ (job FAILED/    │         │ Vérifie DUPLICATE/DELTA │
                        │  CORRUPTED)     │         └─────────────────────────┘
                        └─────────────────┘                         │
                              │                     ┌───────────────┼───────────────┐
                    ┌─────────┼─────────┐           │               │               │
                    │         │         │       DUPLICATE      DELTA_AVAILABLE    AUCUN
                    ▼         ▼         ▼           │               │               │
                Annuler   Nouvelle   Reprendre/     ▼               ▼               ▼
                          copie      Réparer   DuplicateDialog  DeltaDialog    createJob()
                            │           │          │               │          prescan_validated
                            │           │     ┌────┴────┐     ┌────┴────┐         =true
                            │           │     │         │     │    │    │
                            ▼           ▼     ▼         ▼     ▼    ▼    ▼
                      createJob()  updateJob  Annuler  Nouvelle  Annuler Tout  Delta
                      (params)    RESUME/              copie           copier  only
                                  REVERIFY             prescan          prescan delta
                                                       =true            =true  =true
```

---

## 5. ARBRE DE DÉCISION - BOUTONS JobCard

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         AFFICHAGE BOUTONS JobCard                            │
└─────────────────────────────────────────────────────────────────────────────┘

STATUT DU JOB                          BOUTONS AFFICHÉS
─────────────────────────────────────────────────────────────────────────────

RUNNING (isRunningStatus)              [⏸ Pause] [✕ Annuler] [▼ Expand]

PAUSED                                 [▶ Reprendre] [✕ Annuler] [▼ Expand]

DISCONNECTED                           [✕ Annuler] [▼ Expand]
                                       + Message "Relancez l'agent..."

PENDING                                [✕ Annuler] [▼ Expand]

FAILED/TRANSFER_ERROR/CANCELLED        [↺ Réessayer] [📦 Archiver] [▼ Expand]
(isErrorStatus)                        + Si source_card_available:
                                         Message "Carte détectée..."

CORRUPTED                              [↺ Réessayer] [🔄 Re-vérifier]
                                       [📦 Archiver] [▼ Expand]

VERIFIED_OK/EJECTED (isSuccessStatus)  [✏️ Modifier méta] [📦 Archiver]
                                       [▼ Expand]

RESUME_AVAILABLE                       [📦 Archiver] [▼ Expand]
                                       + Message "Carte détectée..."

REPAIR_AVAILABLE                       [📦 Archiver] [▼ Expand]
                                       + Message "Corruption possible..."

DELTA_DETECTED/DUPLICATE_DETECTED      [🗑️ Supprimer] [▼ Expand]
/PRESCAN_NEW (isBlocked)               (jobs "bloqués" à nettoyer)

PAUSING/RESUMING/CANCELLING            Après 10s: [🗑️ Supprimer pulse]
/RETRYING/TRANSFER_COMPLETE            (états transitoires bloqués)
(TRANSIENT_STATUSES)

Agent Web + isError                    + [🚫 Bloquer device]
```

### 5.1 Actions des boutons

| Bouton | Fonction appelée | Statut envoyé |
|--------|------------------|---------------|
| Pause | `pauseJob()` | PAUSING |
| Reprendre | `resumeJob()` | RESUMING |
| Annuler | `cancelJob()` | CANCELLING |
| Réessayer | `retryJob()` | PENDING |
| Re-vérifier | `updateJobStatus(id, 'REVERIFY')` | REVERIFY |
| Archiver | `archiveJob()` ou Dialog | archived=true |
| Supprimer (bloqué) | Dialog → `deleteJob()` | Suppression JSON |
| Modifier méta | Dialog → `executeMetadataUpdate()` | - |

---

## 6. ARBRE DE DÉCISION - DIALOGS

### 6.1 ResumeDialog

```
┌─────────────────────────────────────────────────────────────────┐
│                      ResumeDialog                                │
│  Déclenché par: findFailedJob() dans CreateJobForm              │
│  Jobs concernés: FAILED, TRANSFER_ERROR, CANCELLED,             │
│                  CORRUPTED, RESUME_AVAILABLE, REPAIR_AVAILABLE  │
└─────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼───────────────┐
              │               │               │
              ▼               ▼               ▼
          [Annuler]    [Nouvelle copie]  [Reprendre/Réparer]
              │               │               │
              │               │               │
              ▼               ▼               ▼
           Ferme         createJob()      isCorrupted?
           dialog        (params)          │     │
                                         OUI   NON
                                          │     │
                                          ▼     ▼
                                      REVERIFY  RESUME
```

### 6.2 DuplicateDialog

```
┌─────────────────────────────────────────────────────────────────┐
│                    DuplicateDialog                               │
│  Déclenché par: card.status === 'DUPLICATE' dans CreateJobForm  │
│  Affiche: Info sur le job original                              │
└─────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              │                               │
              ▼                               ▼
          [Annuler]              [Nouvelle copie quand même]
              │                               │
              ▼                               ▼
           Ferme                         createJob({
           dialog                          ...params,
                                           prescan_validated: true
                                         })
```

### 6.3 DeltaDialog

```
┌─────────────────────────────────────────────────────────────────┐
│                      DeltaDialog                                 │
│  Déclenché par: card.status === 'DELTA_AVAILABLE'               │
│  Affiche: Compte fichiers existants/nouveaux                    │
└─────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼───────────────┐
              │               │               │
              ▼               ▼               ▼
          [Annuler]     [Tout copier]   [Nouveaux uniquement]
              │               │               │
              ▼               ▼               ▼
           Ferme         createJob({     createJob({
           dialog          ...params,      ...params,
                           prescan_        delta_mode: true
                           validated:    })
                           true
                         })
```

### 6.4 ArchiveDialog

```
┌─────────────────────────────────────────────────────────────────┐
│                     ArchiveDialog                                │
│  Déclenché par: Clic archive sur job ERROR + confirmation       │
│  Action: archive OU delete selon contexte                       │
└─────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              │                               │
         action='archive'              action='delete'
              │                               │
              ▼                               ▼
    "Archiver cette tâche      "Supprimer définitivement
     en erreur?"                cette tâche en erreur?"
              │                               │
              └───────────────┬───────────────┘
                              │
                              ▼
                        archiveJob(id)
```

### 6.5 DeleteJobDialog

```
┌─────────────────────────────────────────────────────────────────┐
│                    DeleteJobDialog                               │
│  Déclenché par: Clic delete sur job BLOCKED ou TRANSIENT        │
│  Action: Suppression DÉFINITIVE du JSON                         │
└─────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              │                               │
              ▼                               ▼
          [Annuler]                     [Supprimer]
              │                               │
              ▼                               ▼
           Ferme                        deleteJob(id)
           dialog                       (backup auto créé)
```

---

## 7. INCOHÉRENCES ET PROBLÈMES IDENTIFIÉS

### 7.1 Statuts non utilisés dans StatusBadge

Les statuts suivants sont définis dans `JobStatus` mais **NON** dans `statusConfig` de StatusBadge:

| Statut | Défini dans types | Dans StatusBadge |
|--------|-------------------|------------------|
| `DELTA_DETECTED` | ✅ | ❌ |
| `DUPLICATE_DETECTED` | ✅ | ❌ |
| `PRESCAN_NEW` | ✅ | ❌ |
| `RETRYING` | ✅ | ❌ |
| `TRANSFER_COMPLETE` | ✅ | ❌ |
| `BLOCKED` | ✅ | ❌ |

**Impact:** Ces statuts s'afficheront avec le label brut et `bg-gray-500`.

### 7.2 Statut `FAILED_EJECT` fantôme

Dans JobCard.tsx, `ERROR_STATUSES` contient `FAILED_EJECT`:
```typescript
const ERROR_STATUSES = new Set([
  'FAILED', 'CORRUPTED', 'TRANSFER_ERROR', 'CANCELLED', 'FAILED_EJECT'
]);
```

**Mais `FAILED_EJECT` n'existe pas dans `JobStatus`!**

### 7.3 Incohérence `isPendingStatus` vs `computeStats`

- `isPendingStatus()` dans types: `PENDING, DELTA, RESUME_AVAILABLE, REPAIR_AVAILABLE`
- `computeStats()` dans JobsList: `PENDING, DELTA, PAUSED, RESUME_AVAILABLE, REPAIR_AVAILABLE`

**PAUSED est considéré "pending" dans les stats mais pas dans le helper.**

### 7.4 Fonction `useJobActions` non utilisée

Le hook `useJobActions()` dans `useApi.ts` est défini mais **jamais importé** nulle part.

### 7.5 Prop `onBlockDevice` non connectée

Dans `JobCard.tsx`, le bouton "Bloquer device" appelle `onBlockDevice(job)`, mais dans `App.tsx` et `JobsList.tsx`, cette prop **n'est jamais passée** !

```tsx
// JobsList.tsx - onBlockDevice n'est PAS passé à JobCard
<JobCard
  key={job.id}
  job={job}
  onAction={onJobAction}
  onEditMetadata={onEditMetadata}
  onArchiveConfirm={onArchiveConfirm}
  onDeleteConfirm={onDeleteConfirm}
  // ❌ onBlockDevice manquant !
/>
```

### 7.6 Double logique archive

Il y a deux chemins pour archiver:
1. **Direct** (`handleArchive` sans dialog) - pour jobs succès
2. **Avec dialog** (`onArchiveConfirm`) - pour jobs erreur

Mais `ArchiveDialog` appelle toujours `archiveJob()` - la même fonction dans les deux cas.
La distinction archive/delete dans le dialog est cosmétique, les deux font `archiveJob()`.

### 7.7 Statuts "bloqués" vs "transitoires"

Logique actuelle:
- `BLOCKED_STATUSES` = statuts qui affichent immédiatement le bouton Delete
- `TRANSIENT_STATUSES` = statuts qui affichent Delete après 10s

**Mais `PRESCAN_NEW` est dans BLOCKED alors que c'est un état transitoire normal!**
Un job PRESCAN_NEW devrait passer à RUNNING rapidement, pas être supprimé.

### 7.8 Champ `visible` non documenté

Dans `JobsList.tsx`:
```typescript
const visibleJobs = jobs.filter((j) => (j as Job & { visible?: boolean }).visible !== false);
```

Ce champ `visible` n'est pas dans l'interface `Job` et n'est utilisé nulle part côté API.

---

## 8. MATRICE STATUT → ACTIONS DISPONIBLES

| Statut | Pause | Play | Cancel | Retry | Reverify | Archive | Delete | Edit |
|--------|:-----:|:----:|:------:|:-----:|:--------:|:-------:|:------:|:----:|
| PENDING | | | ✅ | | | | | |
| RUNNING | ✅ | | ✅ | | | | | |
| PAUSED | | ✅ | ✅ | | | | | |
| PAUSING | | | | | | | (10s) | |
| RESUMING | | | | | | | (10s) | |
| CANCELLING | | | | | | | (10s) | |
| CANCELLED | | | | ✅ | | ✅ | | |
| VERIFYING_SERVER | | | | | | | | |
| VERIFIED_OK | | | | | | ✅ | | ✅ |
| EJECTED | | | | | | ✅ | | ✅ |
| FAILED | | | | ✅ | | ✅ | | |
| CORRUPTED | | | | ✅ | ✅ | ✅ | | |
| TRANSFER_ERROR | | | | ✅ | | ✅ | | |
| DISCONNECTED | | | ✅ | | | | | |
| RESUME_AVAILABLE | | | | | | ✅ | | |
| REPAIR_AVAILABLE | | | | | | ✅ | | |
| REVERIFY | | | | | | | | |
| REPAIR_NEEDED | | | | | | | | |
| DELTA | | | | | | | | |
| DELTA_DETECTED | | | | | | | ✅ | |
| DUPLICATE_DETECTED | | | | | | | ✅ | |
| PRESCAN_NEW | | | | | | | ✅ | |
| RETRYING | | | | | | | (10s) | |
| TRANSFER_COMPLETE | | | | | | | (10s) | |
| BLOCKED | | | | | | | | |

---

## 9. RECOMMANDATIONS

### 9.1 Corrections urgentes

1. **Ajouter les statuts manquants à StatusBadge:**
```typescript
DELTA_DETECTED: { label: 'Delta détecté', color: 'bg-purple-400' },
DUPLICATE_DETECTED: { label: 'Doublon détecté', color: 'bg-yellow-400' },
PRESCAN_NEW: { label: 'Pré-scan', color: 'bg-blue-400', pulse: true },
RETRYING: { label: 'Reconnexion', color: 'bg-yellow-400', pulse: true },
TRANSFER_COMPLETE: { label: 'Transfert fini', color: 'bg-green-400', pulse: true },
BLOCKED: { label: 'Bloqué', color: 'bg-red-700' },
```

2. **Supprimer `FAILED_EJECT` de ERROR_STATUSES** (n'existe pas)

3. **Connecter `onBlockDevice`** si la fonctionnalité est souhaitée, sinon retirer le bouton

4. **Retirer `PRESCAN_NEW` de BLOCKED_STATUSES** - c'est un état transitoire normal

5. **Supprimer `useJobActions`** - code mort

### 9.2 Nettoyage recommandé

1. **Harmoniser isPendingStatus avec computeStats** (ajouter PAUSED ou le retirer)

2. **Documenter ou supprimer le champ `visible`**

3. **Clarifier la distinction archive/delete** - actuellement cosmétique

### 9.3 Architecture suggérée

1. **Centraliser les sets de statuts** dans `types/api.ts` au lieu de les redéfinir dans chaque composant

2. **Créer un helper `getAvailableActions(status)`** qui retourne la liste des actions possibles

---

## 10. FLUX COMPLET - DIAGRAMME RÉSUMÉ

```
┌────────────────────────────────────────────────────────────────────────────┐
│                           DASHBOARD REACT                                   │
└────────────────────────────────────────────────────────────────────────────┘

  ┌─────────────────────────────────────────────────────────────────────────┐
  │                       ZONE D'IMPORT (CreateJobForm)                      │
  │                                                                          │
  │   [Sélection drive] → [Métadonnées] → [Lancer]                          │
  │         │                                  │                             │
  │         │                    ┌─────────────┴─────────────┐               │
  │         │                    │                           │               │
  │         │              Job FAILED?                 Carte status?         │
  │         │                    │                           │               │
  │         │              ┌─────┴─────┐           ┌─────────┼─────────┐     │
  │         │             OUI        NON        DUPLICATE  DELTA    NEW     │
  │         │              │          │            │         │        │      │
  │         │         ResumeDialog    │     DuplicateDialog DeltaDialog │    │
  │         │              │          │            │         │        │      │
  │         │              └──────────┴────────────┴─────────┴────────┘      │
  │         │                                      │                         │
  │         │                              createJob() avec flags            │
  │         │                              prescan_validated / delta_mode    │
  │         │                                      │                         │
  │         └──────────────────────────────────────┴─────────────────────────┤
  │                                                                          │
  └─────────────────────────────────────────────────────────────────────────┘

  ┌─────────────────────────────────────────────────────────────────────────┐
  │                       LISTE DES JOBS (JobsList)                          │
  │                                                                          │
  │   ┌─────────────────────────────────────────────────────────────────┐   │
  │   │ AUJOURD'HUI (non archivés)                                       │   │
  │   │                                                                  │   │
  │   │   ┌─────────────────────────────────────────────────────────┐   │   │
  │   │   │ JobCard                                                  │   │   │
  │   │   │  [Status] [Date] [Agent] [Cadreur] [Camera] [Taille]    │   │   │
  │   │   │  [Boutons selon statut] ──────────────────────────────► │   │   │
  │   │   │                                                          │   │   │
  │   │   │  RUNNING: [Pause] [Cancel]                              │   │   │
  │   │   │  PAUSED:  [Play] [Cancel]                               │   │   │
  │   │   │  ERROR:   [Retry] [Archive]                             │   │   │
  │   │   │  SUCCESS: [Edit] [Archive]                              │   │   │
  │   │   │  BLOCKED: [Delete]                                      │   │   │
  │   │   └─────────────────────────────────────────────────────────┘   │   │
  │   └─────────────────────────────────────────────────────────────────┘   │
  │                                                                          │
  │   ┌─────────────────────────────────────────────────────────────────┐   │
  │   │ HISTORIQUE (archivés + anciens) [Collapsible]                   │   │
  │   └─────────────────────────────────────────────────────────────────┘   │
  │                                                                          │
  └─────────────────────────────────────────────────────────────────────────┘

  ┌─────────────────────────────────────────────────────────────────────────┐
  │                           DIALOGS                                        │
  │                                                                          │
  │   ResumeDialog ←── Job FAILED trouvé pour ce drive                      │
  │   DuplicateDialog ←── Carte status DUPLICATE                            │
  │   DeltaDialog ←── Carte status DELTA_AVAILABLE                          │
  │   ArchiveDialog ←── Clic archive sur job ERROR                          │
  │   DeleteJobDialog ←── Clic delete sur job BLOCKED/TRANSIENT             │
  │   EditMetadataDialog ←── Clic edit sur job SUCCESS                      │
  │                                                                          │
  └─────────────────────────────────────────────────────────────────────────┘
```

---

**Fin de l'audit - Document généré le 2025-12-02**
