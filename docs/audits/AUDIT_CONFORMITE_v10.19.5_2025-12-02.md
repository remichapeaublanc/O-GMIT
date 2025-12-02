# Audit de Conformité O-GMIT v10.19.5

**Date:** 2025-12-02
**Document de référence:** `ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md`
**Objectif:** Vérifier la conformité du code avec les règles architecturales

---

## Résumé Exécutif

| Composant | Conformité | Problèmes Critiques | Problèmes Mineurs |
|-----------|------------|---------------------|-------------------|
| Agent macOS | ⚠️ 60% | 3 | 2 |
| API Serveur | ✅ 85% | 1 | 3 |
| Dashboard React | ✅ 90% | 0 | 2 |

**Verdict global:** Le Dashboard est conforme, l'API est majoritairement conforme avec des vestiges legacy, l'Agent macOS nécessite des corrections pour respecter la Règle N°1.

---

## Règles à Respecter (Document de Référence)

### Règle N°1 : Source de Vérité
> **"Le Serveur décide, l'Agent obéit."**
> - L'agent fournit des informations (carte disponible, progression, erreurs d'exécution)
> - Le serveur prend TOUTES les décisions (créer job, changer statut, archiver)
> - L'agent exécute les ordres, il ne les donne pas

### Règle N°2 : Persistance des Erreurs
> Un job FAILED reste FAILED, un job CORRUPTED reste CORRUPTED
> Le statut ne change pas automatiquement tant que le problème n'est pas effectivement corrigé

### Règle N°3 : Séparation Décision/Exécution
> Toutes les décisions sont prises AVANT la création du job, dans la zone d'import du Dashboard
> L'agent ne prend jamais de décision sur quoi faire avec une carte identifiée

### 14 Statuts Valides
```
PENDING, RUNNING, PAUSED, PAUSING, RESUMING, CANCELLING,
VERIFYING_SERVER, VERIFIED_OK, EJECTED, FAILED, TRANSFER_ERROR,
CORRUPTED, CANCELLED, DISCONNECTED, REVERIFY, REPAIR_NEEDED
```

### 9 Statuts Supprimés
```
RESUME_AVAILABLE, REPAIR_AVAILABLE, DELTA, DELTA_DETECTED,
DUPLICATE_DETECTED, PRESCAN_NEW, RETRYING, TRANSFER_COMPLETE, BLOCKED
```

---

## 1. Audit Agent macOS

### 1.1 Fichiers Audités
- `agent/src/main.py`
- `agent/src/api_client.py`
- `agent/src/modules/worker.py`
- `agent/src/modules/poller.py`
- `agent/src/modules/card_scanner.py`

### 1.2 Problèmes Critiques

#### ❌ P1-CRIT: worker.py - Agent prend des décisions (Violation Règle N°1)

**Fichier:** `agent/src/modules/worker.py`
**Lignes:** 766-850 (approximativement)

**Code problématique:**
```python
# L'agent attend une décision utilisateur après identification
elif card_status == "EXACT_MATCH":
    await self._report_status("DUPLICATE_DETECTED", ...)
    decision = await self._wait_for_user_decision(accept_resume=True)
    # Agent DECIDE quoi faire basé sur la réponse

elif card_status == "PARTIAL_MATCH":
    await self._report_status("DELTA_DETECTED", ...)
    decision = await self._wait_for_user_decision(accept_delta=True)
    # Agent DECIDE quoi faire basé sur la réponse

elif card_status == "RESUMABLE":
    # Agent DECIDE de mettre en PENDING et attendre
    await self._report_progress(status="PENDING", ...)
```

**Analyse:**
- L'agent utilise des statuts interdits (`DUPLICATE_DETECTED`, `DELTA_DETECTED`)
- L'agent attend des décisions utilisateur alors que ces décisions doivent être prises AVANT la création du job dans le Dashboard
- L'agent change le statut du job en fonction de l'identification, violant la Règle N°1

**Solution:**
Selon la Règle N°3, ce flow ne devrait jamais arriver. Si un job est créé avec `prescan_validated=true`, l'agent ne doit pas re-identifier la carte. Le code d'identification côté agent devrait être supprimé ou ne s'exécuter que pour les jobs sans `prescan_validated`.

---

#### ❌ P2-CRIT: worker.py - Utilisation de statuts supprimés

**Fichier:** `agent/src/modules/worker.py`

**Statuts utilisés qui n'existent plus:**
- `DUPLICATE_DETECTED` - utilisé ligne ~770
- `DELTA_DETECTED` - utilisé ligne ~790

**Solution:**
Ces statuts ne devraient jamais être émis. Le code qui les utilise ne devrait jamais s'exécuter si le flow Dashboard → API → Agent est correct.

---

#### ❌ P3-CRIT: card_scanner.py - Enum contient des statuts obsolètes

**Fichier:** `agent/src/modules/card_scanner.py`
**Lignes:** 42-56

**Code actuel:**
```python
class CardScanStatus(Enum):
    SCANNING = "SCANNING"
    AVAILABLE = "AVAILABLE"
    FAILED_JOB_FOUND = "FAILED_JOB_FOUND"  # Devrait être info seulement
    DELTA_AVAILABLE = "DELTA_AVAILABLE"    # ⚠️ Utilisé pour notifier
    DUPLICATE = "DUPLICATE"
    ERROR = "ERROR"
```

**Analyse:**
- `DELTA_AVAILABLE` et `DUPLICATE` sont utilisés pour notifier le serveur (via `/api/cards/notify-available`)
- C'est acceptable CAR l'agent informe seulement, ne prend pas de décision
- Mais le nommage peut prêter à confusion avec les anciens statuts

**Statut:** ⚠️ Acceptable mais potentiellement confus

---

### 1.3 Problèmes Mineurs

#### ⚠️ P4-MIN: poller.py - Référence à RESUME_AVAILABLE dans commentaires

Certains commentaires font encore référence aux anciens statuts. Non bloquant mais source de confusion.

#### ⚠️ P5-MIN: worker.py - Code mort pour gestion DELTA/RESUME

Le code de gestion des cas EXACT_MATCH, PARTIAL_MATCH, RESUMABLE ne devrait jamais s'exécuter si le Dashboard fait son travail. Code mort à nettoyer.

---

### 1.4 Points Conformes ✅

| Aspect | Conformité | Notes |
|--------|------------|-------|
| Heartbeat polling | ✅ | L'agent poll correctement /api/state |
| Report progress | ✅ | L'agent reporte progression sans décider |
| Exécution rsync | ✅ | L'agent exécute les ordres de transfert |
| Notification carte dispo | ✅ | L'agent informe sans décider |
| Notification carte retirée | ✅ | L'agent informe sans décider |

---

## 2. Audit API Serveur

### 2.1 Fichiers Audités
- `server/api/src/routes/jobs.py`
- `server/api/src/routes/cards.py`
- `server/api/src/state.py`
- `server/api/src/main.py`

### 2.2 Problèmes Critiques

#### ❌ P6-CRIT: jobs.py - Utilise PRESCAN_NEW comme statut

**Fichier:** `/Volumes/O-GMIT_Server/api/src/routes/jobs.py`
**Ligne:** 150

**Code problématique:**
```python
if req.prescan_validated:
    new_job["status"] = "PRESCAN_NEW"  # ❌ Ce statut n'existe plus!
else:
    new_job["status"] = "PENDING"
```

**Analyse:**
- Selon le document, `PRESCAN_NEW` n'existe pas
- Un job avec `prescan_validated=true` devrait avoir le statut `PENDING` avec le flag `prescan_validated`

**Solution:**
```python
new_job["status"] = "PENDING"
new_job["prescan_validated"] = req.prescan_validated  # Le flag est le signal
```

---

### 2.3 Problèmes Mineurs

#### ⚠️ P7-MIN: state.py - Référence à RESUME_AVAILABLE et REPAIR_AVAILABLE

**Fichier:** `/Volumes/O-GMIT_Server/api/src/state.py`
**Lignes:** 500, 760-765

**Code:**
```python
# Ligne 500 - dans find_failed_job_for_card
FAILED_STATUSES = {"FAILED", "TRANSFER_ERROR", "CORRUPTED", "CANCELLED",
                   "RESUME_AVAILABLE", "REPAIR_AVAILABLE"}  # ⚠️ Legacy

# Ligne 760 - dans handle_agent_disconnect
if job.get("status") == "RESUME_AVAILABLE":
    job["status"] = "FAILED"  # ⚠️ Legacy
```

**Analyse:**
- Ces références existent pour la rétrocompatibilité avec les jobs existants
- Acceptable temporairement mais devrait être nettoyé après migration

---

#### ⚠️ P8-MIN: cards.py - Références legacy dans RESUMABLE_STATUSES

**Fichier:** `/Volumes/O-GMIT_Server/api/src/routes/cards.py`
**Ligne:** 328

**Code:**
```python
RESUMABLE_STATUSES = ["FAILED", "TRANSFER_ERROR", "CORRUPTED", "CANCELLED",
                      "RESUME_AVAILABLE", "REPAIR_AVAILABLE"]  # ⚠️ Legacy
```

**Analyse:**
- Rétrocompatibilité pour les jobs créés avant la migration
- Acceptable mais à nettoyer après période de transition

---

#### ⚠️ P9-MIN: cards.py - Notification avec statuts RESUME_AVAILABLE/REPAIR_AVAILABLE

**Fichier:** `/Volumes/O-GMIT_Server/api/src/routes/cards.py`
**Ligne:** 558

**Code:**
```python
if card_status in ("RESUME_AVAILABLE", "REPAIR_AVAILABLE") and failed_job_id:
    # Met à jour source_card_available
```

**Analyse:**
- L'agent envoie ces statuts lors de la notification
- Le serveur les accepte pour rétrocompatibilité
- Devrait utiliser les vrais statuts (FAILED, CORRUPTED) + flag

---

### 2.4 Points Conformes ✅

| Aspect | Conformité | Notes |
|--------|------------|-------|
| Création job via Dashboard | ✅ | Le serveur crée les jobs, pas l'agent |
| Mise à jour statut | ✅ | Le serveur change les statuts |
| Archivage | ✅ | Le serveur archive les jobs |
| Identification carte | ✅ | Le serveur analyse et retourne un verdict |
| Enregistrement carte | ✅ | Le serveur enregistre après succès |
| Flag source_card_available | ✅ | Correctement implémenté |
| REVERIFY automatique | ✅ | Lancé par background task |

---

## 3. Audit Dashboard React

### 3.1 Fichiers Audités
- `ui-react/src/components/CreateJobForm.tsx`
- `ui-react/src/components/JobCard.tsx`
- `ui-react/src/components/JobsList.tsx`
- `ui-react/src/components/dialogs/ResumeDialog.tsx`
- `ui-react/src/components/dialogs/DeltaDialog.tsx`
- `ui-react/src/components/dialogs/DuplicateDialog.tsx`

### 3.2 Problèmes Critiques

**Aucun problème critique.** ✅

Le Dashboard respecte correctement la Règle N°3 : toutes les décisions sont prises AVANT la création du job.

---

### 3.3 Problèmes Mineurs

#### ⚠️ P10-MIN: JobCard.tsx - Références aux statuts legacy

**Fichier:** `/Volumes/O-GMIT_Server/ui-react/src/components/JobCard.tsx`
**Lignes:** 47, 51, 106-109

**Code:**
```typescript
// Ligne 47 - Statuts bloqués (certains n'existent plus)
const BLOCKED_STATUSES = new Set(['DELTA_DETECTED', 'DUPLICATE_DETECTED', 'PRESCAN_NEW']);

// Ligne 51 - Statuts transitoires (certains n'existent plus)
const TRANSIENT_STATUSES = new Set(['PAUSING', 'RESUMING', 'CANCELLING', 'VERIFYING_SERVER',
                                    'RETRYING', 'TRANSFER_COMPLETE']);

// Lignes 106-109 - Variables pour rétrocompat
const isRetrying = job.status === 'RETRYING'; // @deprecated
const isResumeAvailable = job.status === 'RESUME_AVAILABLE'; // @deprecated
const isRepairAvailable = job.status === 'REPAIR_AVAILABLE'; // @deprecated
const isDelta = job.status === 'DELTA'; // @deprecated
```

**Analyse:**
- Commentaires `@deprecated` présents - bonne pratique
- Code de rétrocompatibilité pour les jobs existants avant migration
- Acceptable mais à supprimer après migration complète

---

#### ⚠️ P11-MIN: ResumeDialog.tsx - Envoie RESUME au lieu de PENDING+command

**Fichier:** `/Volumes/O-GMIT_Server/ui-react/src/components/dialogs/ResumeDialog.tsx`
**Ligne:** 73

**Code:**
```typescript
// Pour FAILED/CANCELLED: lancer RESUME
await updateJobStatus(job.id, 'RESUME');
```

**Analyse:**
- `RESUME` n'est pas un statut valide dans la liste des 14 statuts
- Devrait probablement être traité comme une commande, pas un statut
- Le serveur doit interpréter cette requête et changer le statut en `PENDING` ou `RUNNING`

**Note:** Ce peut être intentionnel si l'API intercepte `RESUME` comme une action spéciale.

---

### 3.4 Points Conformes ✅

| Aspect | Conformité | Notes |
|--------|------------|-------|
| Zone d'import | ✅ | Décisions prises AVANT création du job |
| CreateJobForm | ✅ | Vérifie FAILED/DUPLICATE/DELTA avant création |
| ResumeDialog | ✅ | 3 boutons (Annuler/Nouvelle copie/Reprendre) |
| DeltaDialog | ✅ | 3 boutons (Annuler/Tout copier/Nouveaux uniquement) |
| DuplicateDialog | ✅ | Dialog pour cas doublon |
| prescan_validated | ✅ | Passé à true pour éviter re-identification |
| delta_mode | ✅ | Flag utilisé correctement |
| Bouton Re-vérifier | ✅ | Envoie REVERIFY pour CORRUPTED |
| Affichage source_card_available | ✅ | Message informatif correct |

---

## 4. Récapitulatif des Actions Correctives

### Actions Critiques (P0)

| ID | Fichier | Ligne | Description | Effort |
|----|---------|-------|-------------|--------|
| P6-CRIT | jobs.py | 150 | Remplacer `PRESCAN_NEW` par `PENDING` | 5 min |

### Actions Importantes (P1)

| ID | Fichier | Description | Effort |
|----|---------|-------------|--------|
| P1-CRIT | worker.py | Supprimer logique de décision EXACT_MATCH/PARTIAL_MATCH/RESUMABLE | 2h |
| P2-CRIT | worker.py | Supprimer utilisation statuts DUPLICATE_DETECTED/DELTA_DETECTED | 30 min |
| P3-CRIT | card_scanner.py | Clarifier nommage enum (optionnel) | 15 min |

### Actions Mineures (P2)

| ID | Fichier | Description | Effort |
|----|---------|-------------|--------|
| P7-MIN | state.py | Nettoyer références RESUME_AVAILABLE/REPAIR_AVAILABLE | 15 min |
| P8-MIN | cards.py | Nettoyer RESUMABLE_STATUSES | 5 min |
| P9-MIN | cards.py | Nettoyer notification legacy | 10 min |
| P10-MIN | JobCard.tsx | Supprimer code legacy après migration | 10 min |
| P11-MIN | ResumeDialog.tsx | Vérifier que RESUME est bien intercepté | 5 min |

---

## 5. Conclusion

### État Actuel

Le système O-GMIT v10.19.5 est **partiellement conforme** au document de référence :

1. **Dashboard React (90% conforme)** - Excellent, respecte la Règle N°3
2. **API Serveur (85% conforme)** - Bon, avec un bug critique (PRESCAN_NEW) à corriger
3. **Agent macOS (60% conforme)** - Problématique, contient encore de la logique décisionnelle

### Priorités

1. **Immédiat:** Corriger P6-CRIT (PRESCAN_NEW → PENDING) dans l'API
2. **Court terme:** Refactorer worker.py pour supprimer la logique de décision
3. **Moyen terme:** Nettoyer le code legacy une fois que tous les jobs existants sont archivés

### Note Finale

La plupart des problèmes côté Agent ne se manifesteront pas si le Dashboard fait correctement son travail (création avec `prescan_validated=true`). Le code problématique est du "code mort" qui ne devrait jamais s'exécuter dans le flow normal. Cependant, il reste une source de bugs potentiels et de confusion, et devrait être nettoyé.

---

**Audit réalisé par:** Claude Code
**Version auditée:** v10.19.5
**Date:** 2025-12-02
