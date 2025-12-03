# Spécifications de Nettoyage - Dashboard React O-GMIT

**Date:** 2025-12-02
**Version cible:** v10.19.4
**Basé sur:** Audit complet AUDIT_DASHBOARD_REACT_2025-12-02.md

---

## Principes Architecturaux Fondamentaux

### Règle N°1 : Source de Vérité
> **"Le Dashboard et l'API sont les sources de vérité. L'agent informe, le serveur décide."**

- L'agent fournit des informations (carte disponible, déconnexion, progression)
- Le serveur prend toutes les décisions (créer job, changer statut, archiver)
- L'agent exécute les ordres, il ne les donne pas

### Règle N°2 : Persistance des Erreurs
> **"Une erreur reste une erreur jusqu'à ce qu'elle soit réellement corrigée."**

- Un job en erreur ne change JAMAIS de statut automatiquement
- Les flags (`source_card_available`, `delta_mode`) fournissent du contexte
- L'utilisateur décide des actions via la zone d'import ou les boutons appropriés

### Règle N°3 : Séparation Décision/Exécution
> **"Toutes les décisions sont prises AVANT la création du job, dans la zone d'import."**

- Les dialogs de choix (DELTA, DUPLICATE, RESUME) apparaissent dans la zone d'import
- Une fois le job créé, les boutons sur la JobCard ne font qu'exécuter/annuler
- Pas de "Réessayer" sur les jobs en erreur - les actions viennent de la zone d'import

---

## 1. Statuts à Supprimer (9 statuts)

### 1.1 Statuts remplacés par des flags

| Statut à supprimer | Remplacé par | Justification |
|--------------------|--------------|---------------|
| `RESUME_AVAILABLE` | `FAILED` + flag `source_card_available: true` | Erreur reste erreur, flag indique possibilité |
| `REPAIR_AVAILABLE` | `CORRUPTED` + flag `source_card_available: true` | Idem |
| `DELTA` | `PENDING` + flag `delta_mode: true` | Cohérence avec autres flags |

### 1.2 Statuts qui ne devraient pas exister

| Statut à supprimer | Raison |
|--------------------|--------|
| `DELTA_DETECTED` | L'agent ne doit pas créer de statuts "detected" |
| `DUPLICATE_DETECTED` | Idem - décision dans zone d'import |
| `PRESCAN_NEW` | Idem - état intermédiaire inutile |

### 1.3 Statuts transitoires inutiles

| Statut à supprimer | Remplacé par | Justification |
|--------------------|--------------|---------------|
| `RETRYING` | `DISCONNECTED` avec auto-reprise | Couvert par DISCONNECTED + conditions |
| `TRANSFER_COMPLETE` | Transition directe RUNNING → VERIFYING_SERVER | État sans valeur ajoutée |

### 1.4 Fonctionnalité reportée

| Statut à supprimer | Raison |
|--------------------|--------|
| `BLOCKED` | Fonctionnalité blocage device reportée pour meilleure implémentation |

### Liste finale des statuts (14)

```typescript
export type JobStatus =
  // États actifs
  | 'PENDING'           // Job créé, en attente de démarrage
  | 'RUNNING'           // Transfert en cours
  | 'PAUSED'            // Transfert en pause

  // États transitoires (attente confirmation agent)
  | 'PAUSING'           // Pause demandée, attente confirmation
  | 'RESUMING'          // Reprise demandée, attente confirmation
  | 'CANCELLING'        // Annulation demandée, attente confirmation
  | 'VERIFYING_SERVER'  // Vérification en cours sur serveur

  // États de succès
  | 'VERIFIED_OK'       // Transfert réussi et vérifié
  | 'EJECTED'           // Carte éjectée après succès

  // États d'erreur
  | 'FAILED'            // Échec du transfert
  | 'CORRUPTED'         // Vérification échouée (fichiers corrompus)
  | 'TRANSFER_ERROR'    // Erreur réseau pendant transfert
  | 'CANCELLED'         // Annulé par l'utilisateur
  | 'DISCONNECTED'      // Agent déconnecté (perte heartbeat)

  // États de réparation (workflow REVERIFY)
  | 'REVERIFY'          // Re-vérification en cours avec manifest frais
  | 'REPAIR_NEEDED';    // Fichiers spécifiques à recopier identifiés
```

---

## 2. Helpers de Catégorisation

### 2.1 Définitions validées

```typescript
// États où un transfert/vérification est en cours
export const isRunningStatus = (status: JobStatus): boolean =>
  ['RUNNING', 'PAUSING', 'RESUMING', 'CANCELLING', 'VERIFYING_SERVER'].includes(status);

// États d'erreur (nécessitent intervention)
export const isErrorStatus = (status: JobStatus): boolean =>
  ['FAILED', 'CORRUPTED', 'TRANSFER_ERROR', 'CANCELLED', 'DISCONNECTED'].includes(status);

// États de succès (job terminé correctement)
export const isSuccessStatus = (status: JobStatus): boolean =>
  ['VERIFIED_OK', 'EJECTED'].includes(status);

// États en attente de démarrage
export const isPendingStatus = (status: JobStatus): boolean =>
  status === 'PENDING';

// État de pause (nouveau helper pour cohérence)
export const isPausedStatus = (status: JobStatus): boolean =>
  status === 'PAUSED';
```

### 2.2 Justification de chaque helper

| Helper | Statuts inclus | Usage |
|--------|---------------|-------|
| `isRunningStatus` | RUNNING, PAUSING, RESUMING, CANCELLING, VERIFYING_SERVER | Animation spinner, barre progression |
| `isErrorStatus` | FAILED, CORRUPTED, TRANSFER_ERROR, CANCELLED, DISCONNECTED | Badge rouge, bouton archive |
| `isSuccessStatus` | VERIFIED_OK, EJECTED | Badge vert, actions succès |
| `isPendingStatus` | PENDING | Badge jaune/attente |
| `isPausedStatus` | PAUSED | Badge orange/pause |

### 2.3 Cas particuliers

- **DISCONNECTED** : Catégorisé comme erreur car nécessite attention utilisateur
- **PAUSING/RESUMING/CANCELLING** : Dans `isRunningStatus` car en attente de confirmation agent
- **VERIFYING_SERVER** : Dans `isRunningStatus` car processus actif côté serveur

---

## 3. Fonctions API à Supprimer (6 fonctions)

### 3.1 Fonction retryJob()

```typescript
// À SUPPRIMER
export const retryJob = (jobId: string): Promise<{ status: string }> =>
  apiFetch(`/jobs/update/${jobId}`, {
    method: 'POST',
    body: JSON.stringify({ status: 'PENDING', command: 'retry' }),
  });
```

**Raison:** Les actions de retry/relance doivent venir de la zone d'import, pas des boutons sur la JobCard.

### 3.2 Fonctions blocked devices (5 fonctions)

```typescript
// À SUPPRIMER - fonctionnalité reportée
export const fetchBlockedDevices = ...
export const blockDevice = ...
export const unblockDevice = ...
export const clearAllBlocks = ...
```

**Raison:** Fonctionnalité blocage device reportée pour meilleure implémentation future.

### 3.3 Fonction à garder avec avertissement

```typescript
// GARDER mais ajouter commentaire d'avertissement
/**
 * ⚠️ ATTENTION: Cette fonction modifie directement le statut d'un job.
 * À utiliser avec précaution uniquement pour :
 * - Transitions légitimes (PAUSING → PAUSED, etc.)
 * - Corrections administratives
 * NE PAS utiliser pour retry/resume depuis JobCard.
 */
export const updateJobStatus = (jobId: string, status: string, errorMessage?: string): Promise<{ status: string }> =>
  apiFetch(`/jobs/update/${jobId}`, {
    method: 'POST',
    body: JSON.stringify({ status, error_message: errorMessage || '' }),
  });
```

---

## 4. Comportement des Dialogs

### 4.1 Règles générales des boutons

| Bouton | Comportement |
|--------|-------------|
| **ANNULER** | Ferme le dialog, ne crée/modifie rien |
| **NOUVELLE COPIE** | Crée TOUJOURS un nouveau job indépendant |
| Autres boutons | Spécifiques au contexte, peuvent modifier jobs existants |

### 4.2 Nomenclature des boutons

| Contexte | Bouton | Action |
|----------|--------|--------|
| Après PAUSE | **Reprendre** | Continue le job en cours (même job_id) |
| Après FAILED/CANCELLED | **Relancer** | Relance avec rsync --partial (nouveau job ou même selon contexte) |
| Après CORRUPTED | **Réparer** | Lance workflow REVERIFY |

### 4.3 DuplicateDialog

**Déclencheur:** Carte identifiée comme EXACT_MATCH (signature identique, tous fichiers présents)

| Bouton | Action |
|--------|--------|
| Annuler | Ferme le dialog |
| Nouvelle copie | Crée nouveau job, copie complète |

**Note:** Pas de bouton "Ignorer" - l'utilisateur doit explicitement choisir.

### 4.4 DeltaDialog

**Déclencheur:** Carte identifiée comme PARTIAL_MATCH (>1% fichiers existants, nouveaux fichiers détectés)

| Bouton | Action |
|--------|--------|
| Annuler | Ferme le dialog |
| Tout copier | Crée job avec `prescan_validated: true` |
| Nouveaux uniquement | Crée job avec `delta_mode: true` |

### 4.5 ResumeDialog

**Déclencheur:** Carte correspond à un job FAILED/CANCELLED avec fichiers partiellement transférés

| Bouton | Action |
|--------|--------|
| Annuler | Ferme le dialog |
| Nouvelle copie | Crée nouveau job indépendant, archive l'ancien si succès |
| Relancer | Relance le job existant avec rsync --partial |

### 4.6 RepairDialog (CORRUPTED)

**Déclencheur:** Job en statut CORRUPTED avec carte réinsérée

| Bouton | Action |
|--------|--------|
| Annuler | Ferme le dialog |
| Réparer | Lance workflow REVERIFY sur le job existant |
| Nouvelle copie | Crée nouveau job, archive l'ancien si succès |

### 4.7 DeleteJobDialog (Garde-fou)

**Déclencheur:** Job bloqué en état transitoire depuis trop longtemps

| État | Timeout | Bouton affiché |
|------|---------|----------------|
| PAUSING | 30s | Supprimer |
| RESUMING | 30s | Supprimer |
| CANCELLING | 30s | Supprimer |
| VERIFYING_SERVER | 5min | Supprimer |
| DISCONNECTED | 60s | Archiver |

**Note:** Ce dialog apparaît automatiquement quand le timeout est atteint.

---

## 5. Boutons JobCard par Statut

### 5.1 Matrice des boutons

| Statut | Boutons disponibles | Notes |
|--------|---------------------|-------|
| PENDING | [Annuler] | Avant démarrage |
| RUNNING | [Pause] [Annuler] | Transfert actif |
| PAUSED | [Reprendre] [Annuler] | En pause |
| PAUSING | aucun (puis [Supprimer] après 30s) | Attente confirmation |
| RESUMING | aucun (puis [Supprimer] après 30s) | Attente confirmation |
| CANCELLING | aucun (puis [Supprimer] après 30s) | Attente confirmation |
| VERIFYING_SERVER | aucun (puis [Supprimer] après 5min) | Vérification serveur |
| VERIFIED_OK | [Archiver] | Succès |
| EJECTED | [Archiver] | Succès, carte retirée |
| FAILED | [Archiver] | + message si carte dispo |
| TRANSFER_ERROR | [Archiver] | + message si carte dispo |
| CANCELLED | [Archiver] | + message si carte dispo |
| CORRUPTED | [Réparer] [Archiver] | Seul état erreur avec action |
| DISCONNECTED | aucun (puis [Archiver] après 60s) | Attente reconnexion |
| REVERIFY | aucun | Vérification en cours |
| REPAIR_NEEDED | [Réparer] | Fichiers à recopier identifiés |

### 5.2 Messages contextuels

Quand `source_card_available: true` sur un job en erreur :

| Statut | Message affiché |
|--------|-----------------|
| FAILED | "💡 Carte détectée - reprise possible depuis la zone d'import" |
| TRANSFER_ERROR | "💡 Carte détectée - reprise possible depuis la zone d'import" |
| CANCELLED | "💡 Carte détectée - nouvelle copie possible depuis la zone d'import" |
| CORRUPTED | "💡 Carte détectée - réparation possible" |

### 5.3 Suppression du bouton Réessayer

**Important:** Le bouton [Réessayer] / [Retry] est supprimé de TOUS les états d'erreur.

- FAILED : ~~[Réessayer]~~ → [Archiver] uniquement
- CANCELLED : ~~[Réessayer]~~ → [Archiver] uniquement
- TRANSFER_ERROR : ~~[Réessayer]~~ → [Archiver] uniquement
- CORRUPTED : [Réparer] reste (cas spécial pour vérification)

**Justification:** Les actions de reprise doivent venir de la zone d'import pour respecter l'architecture "décision avant création".

---

## 6. Code Mort à Supprimer

### 6.1 Hook useJobActions()

**Fichier:** `/Volumes/O-GMIT_Server/ui-react/src/hooks/useApi.ts`
**Raison:** Fonction définie mais jamais importée/utilisée

```typescript
// À SUPPRIMER
export function useJobActions() {
  // ... tout le contenu
}
```

### 6.2 Prop onBlockDevice

**Fichier:** `/Volumes/O-GMIT_Server/ui-react/src/components/JobCard.tsx`
**Raison:** Prop définie dans l'interface mais jamais passée au composant

```typescript
// Dans JobCardProps, SUPPRIMER:
onBlockDevice?: (deviceId: string, localIp: string, tokenName: string) => void;
```

### 6.3 FAILED_EJECT dans ERROR_STATUSES

**Fichier:** `/Volumes/O-GMIT_Server/ui-react/src/types/api.ts`
**Raison:** Statut fantôme, n'existe pas dans JobStatus

```typescript
// Vérifier et supprimer si présent:
export const ERROR_STATUSES = [..., 'FAILED_EJECT', ...];  // FAILED_EJECT à retirer
```

### 6.4 Champ visible sur les jobs

**Fichier:** `/Volumes/O-GMIT_Server/ui-react/src/components/JobsList.tsx`
**Raison:** Filtrage par `visible` n'est plus utilisé

```typescript
// Vérifier et supprimer le filtrage:
jobs.filter(j => j.visible !== false)  // À retirer si présent
```

### 6.5 Composant StatusIcon

**Fichier:** `/Volumes/O-GMIT_Server/ui-react/src/components/StatusBadge.tsx`
**Raison:** Composant défini mais jamais importé ailleurs

```typescript
// À SUPPRIMER si non utilisé:
export function StatusIcon({ status }: { status: JobStatus }) {
  // ...
}
```

---

## 7. Flags sur les Jobs

### 7.1 Flags existants à conserver

| Flag | Type | Description |
|------|------|-------------|
| `delta_mode` | boolean | Copier uniquement les nouveaux fichiers |
| `prescan_validated` | boolean | Skip re-identification par l'agent |
| `source_card_available` | boolean | Carte source actuellement insérée |

### 7.2 Nouveaux flags potentiels

| Flag | Type | Description | Usage |
|------|------|-------------|-------|
| `archived_reason` | string | Raison de l'archivage automatique | Quand archivé suite à nouvelle copie réussie |
| `replaced_by` | string (job_id) | ID du job qui remplace celui-ci | Traçabilité des remplacements |

---

## 8. Ordre d'Implémentation Recommandé

### Phase 1 : Nettoyage (sans casser l'existant)

1. Supprimer le code mort (6.1 à 6.5)
2. Supprimer les fonctions API inutilisées (3.1 et 3.2)
3. Ajouter le commentaire d'avertissement sur updateJobStatus (3.3)

### Phase 2 : Refactoring des helpers

4. Mettre à jour les helpers dans types/api.ts (section 2)
5. Ajouter isPausedStatus()
6. Vérifier tous les usages des helpers dans le code

### Phase 3 : Simplification des statuts

7. Retirer les 9 statuts de la définition JobStatus
8. Mettre à jour les switch/case et conditions dans tout le code
9. Convertir les usages de RESUME_AVAILABLE → FAILED + flag
10. Convertir les usages de REPAIR_AVAILABLE → CORRUPTED + flag
11. Convertir les usages de DELTA → PENDING + delta_mode flag

### Phase 4 : Mise à jour des composants

12. Mettre à jour JobCard.tsx (boutons selon section 5)
13. Mettre à jour les dialogs (section 4)
14. Ajouter les messages contextuels (section 5.2)
15. Implémenter les timeouts et garde-fous (section 4.7)

### Phase 5 : Correction des bugs

16. BUG-001 : Calendrier EditMetadataDialog
17. BUG-002 : Fichiers total pendant transfert
18. BUG-003 : Taille après re-vérification
19. BUG-004 : Détection DELTA par quick_hash
20. BUG-005 : Retirer bouton Réessayer (fait en phase 4)
21. BUG-006 : Garder FAILED au lieu de RESUME_AVAILABLE (fait en phase 3)
22. BUG-007 : Nouvelle copie indépendante + archivage conditionnel

---

## 9. Référence Croisée avec les Bugs

| Bug | Sections concernées | Phase |
|-----|---------------------|-------|
| BUG-001 | Hors scope nettoyage | 5 |
| BUG-002 | Hors scope nettoyage | 5 |
| BUG-003 | Hors scope nettoyage | 5 |
| BUG-004 | Hors scope nettoyage | 5 |
| BUG-005 | Section 5.3 | 4 |
| BUG-006 | Section 1.1 | 3 |
| BUG-007 | Section 4.5 | 4 |

---

## 10. Checklist de Validation

### Avant de commencer

- [ ] Document BUGS_DASHBOARD_REACT.md à jour
- [ ] Backup du code actuel effectué
- [ ] Tests manuels de l'état actuel documentés

### Après Phase 1

- [ ] Code mort supprimé
- [ ] Fonctions API supprimées
- [ ] Aucune régression (dashboard fonctionne)

### Après Phase 2

- [ ] Helpers mis à jour
- [ ] isPausedStatus() ajouté
- [ ] Tous les usages vérifiés

### Après Phase 3

- [ ] 9 statuts retirés
- [ ] Flags utilisés correctement
- [ ] Pas de référence aux anciens statuts

### Après Phase 4

- [ ] Boutons JobCard conformes à la matrice
- [ ] Dialogs conformes aux spécifications
- [ ] Timeouts implémentés

### Après Phase 5

- [ ] 7 bugs corrigés
- [ ] Tests utilisateur validés
- [ ] Documentation mise à jour

---

## Historique du Document

| Date | Action |
|------|--------|
| 2025-12-02 | Création - consolidation de l'audit LOGIQUE 1-11 |
