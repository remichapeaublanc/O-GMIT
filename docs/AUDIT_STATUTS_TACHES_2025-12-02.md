# Audit Complet des Statuts de Tâches O-GMIT

**Date:** 2025-12-02
**Version:** v10.19
**Auditeur:** Claude Code

---

## TABLE DES MATIERES

1. [Vue d'ensemble](#1-vue-densemble)
2. [Catégorie FINIE](#2-catégorie-finie---statuts-terminaux-succès)
3. [Catégorie ERREUR](#3-catégorie-erreur---statuts-terminaux-échec)
4. [Catégorie TRANSITOIRE](#4-catégorie-transitoire---statuts-temporaires)
5. [Catégorie APPEL A ACTION](#5-catégorie-appel-à-action---attente-utilisateur)
6. [Diagramme des Transitions](#6-diagramme-des-transitions)
7. [Matrice de Compatibilité UI](#7-matrice-de-compatibilité-ui)
8. [Anomalies et Recommandations](#8-anomalies-et-recommandations)

---

## 1. VUE D'ENSEMBLE

### Liste Exhaustive des Statuts

| # | Statut | Catégorie | Source | Description courte |
|---|--------|-----------|--------|-------------------|
| 1 | `VERIFIED_OK` | FINIE | API/Agent | Transfert réussi et vérifié |
| 2 | `EJECTED` | FINIE | Agent | Carte éjectée après succès |
| 3 | `FAILED` | ERREUR | Agent/API | Échec du transfert |
| 4 | `CORRUPTED` | ERREUR | API | Vérification intégrité échouée |
| 5 | `TRANSFER_ERROR` | ERREUR | Agent | Erreur réseau pendant transfert |
| 6 | `CANCELLED` | ERREUR | Agent/API | Annulé par utilisateur |
| 7 | `BLOCKED` | ERREUR | API | Device bloqué par admin |
| 8 | `FAILED_EJECT` | ERREUR | Agent | Échec éjection carte |
| 9 | `PENDING` | TRANSITOIRE | API | Job créé, en attente démarrage |
| 10 | `PRESCAN_NEW` | TRANSITOIRE | API | Pré-scan validé NEW |
| 11 | `DELTA` | TRANSITOIRE | API | Mode delta validé |
| 12 | `RUNNING` | TRANSITOIRE | Agent | Transfert en cours |
| 13 | `PAUSED` | TRANSITOIRE | Agent | Transfert en pause |
| 14 | `PAUSING` | TRANSITOIRE | Agent | Passage en pause en cours |
| 15 | `RESUMING` | TRANSITOIRE | Agent | Reprise en cours |
| 16 | `CANCELLING` | TRANSITOIRE | Agent/API | Annulation en cours |
| 17 | `VERIFYING_SERVER` | TRANSITOIRE | API | Vérification serveur en cours |
| 18 | `TRANSFER_COMPLETE` | TRANSITOIRE | Agent | Copie terminée, vérif. à suivre |
| 19 | `RETRYING` | TRANSITOIRE | Agent | Retry automatique après erreur |
| 20 | `REVERIFY` | TRANSITOIRE | Agent/API | Re-vérification en cours |
| 21 | `DISCONNECTED` | TRANSITOIRE | API | Agent déconnecté pendant transfert |
| 22 | `DUPLICATE_DETECTED` | APPEL ACTION | Agent | Carte déjà transférée |
| 23 | `DELTA_DETECTED` | APPEL ACTION | Agent | Nouveaux fichiers détectés |
| 24 | `RESUME_AVAILABLE` | APPEL ACTION | API/Agent | Reprise possible (carte réinsérée) |
| 25 | `REPAIR_AVAILABLE` | APPEL ACTION | API | Réparation possible (CORRUPTED) |
| 26 | `REPAIR_NEEDED` | APPEL ACTION | API | Fichiers à recopier identifiés |

---

## 2. CATÉGORIE FINIE - Statuts Terminaux (Succès)

### 2.1 `VERIFIED_OK`

**Description:** Le transfert est terminé ET la vérification d'intégrité côté serveur a confirmé que tous les fichiers sont corrects.

**Définition dans le code:**
- `routes/jobs_verify.py:174` - Fin de `verify_integrity_task()`
- `routes/jobs_verify.py:305` - Fin de `reverify_from_nas()`
- `routes/jobs_verify.py:438` - Fin de `reverify_with_manifest_task()`

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `VERIFYING_SERVER` | Vérification OK (0 erreur) | jobs_verify.py:174 |
| `REVERIFY` | Re-vérification OK | jobs_verify.py:305 |
| `REPAIR_NEEDED` | Réparation + vérif OK | worker.py:1356 |

**Transitions sortantes:**
| Vers | Action | Fichier |
|------|--------|---------|
| Archivé (`archived: true`) | Bouton "Archiver" | state.py:254 |
| Masqué (`visible: false`) | Bouton "Supprimer" (2e niveau) | state.py:249 |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| Archiver | Archiver | `archive_specific_job()` |
| Edit Metadata | Edit Metadata | `update_job_metadata()` |
| Éjecter | (non implémenté) | `eject_source_secured()` |

**Logique métier:**
- Auto-archive les jobs FAILED avec même signature (state.py:693)
- Affiche durée totale du transfert
- Affiche nombre de fichiers transférés

---

### 2.2 `EJECTED`

**Description:** La carte a été éjectée après un transfert réussi. Statut cosmétique indiquant que la carte est physiquement retirée.

**Définition dans le code:**
- `worker.py:1141` - Après `diskutil eject` réussi

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `VERIFIED_OK` | Commande "Éjecter" | worker.py:1141 |

**Transitions sortantes:**
| Vers | Action | Fichier |
|------|--------|---------|
| Archivé | Automatique ou manuel | state.py |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| Archiver | Archiver | Standard |

**Note:** Ce statut est principalement utilisé par l'agent macOS. La PWA n'a pas de concept d'éjection.

---

## 3. CATÉGORIE ERREUR - Statuts Terminaux (Échec)

### 3.1 `FAILED`

**Description:** Le transfert a échoué pour une raison non récupérable (carte éjectée, erreur I/O fatale, espace disque plein).

**Définition dans le code:**
- `worker.py:934` - Erreur fatale rsync
- `worker.py:942` - Max retries atteint
- `worker.py:924` - Carte retirée pendant transfert
- `state.py:761` - Agent déconnecté (RESUME_AVAILABLE → FAILED)

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING` | Erreur fatale | worker.py:934 |
| `RETRYING` | Max retries dépassé | worker.py:942 |
| `RUNNING` | Carte retirée | worker.py:924 |
| `RESUME_AVAILABLE` | Agent déconnecté | state.py:761 |
| `VERIFYING_SERVER` | Erreur vérification | jobs_verify.py:91 |

**Transitions sortantes:**
| Vers | Action | Fichier |
|------|--------|---------|
| `RESUME_AVAILABLE` | Carte réinsérée | card_scanner.py (scan auto) |
| Archivé | Bouton "Archiver" | state.py:254 |
| Supprimé | Bouton "Supprimer" | state.py:261 |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| Archiver | Archiver | `archive_specific_job()` |
| Bloquer device | Bloquer device | `block_device()` |

**Logique métier:**
- Sera auto-archivé si un nouveau transfert réussit avec la même signature (state.py:693)
- Si la carte est réinsérée, passe en `RESUME_AVAILABLE` (via card_scanner)

---

### 3.2 `CORRUPTED`

**Description:** La vérification d'intégrité côté serveur a détecté des incohérences (fichiers manquants, tailles incorrectes, hashs différents).

**Définition dans le code:**
- `routes/jobs_verify.py:156` - Hash/taille incorrects
- `routes/jobs_verify.py:295` - Re-vérification échouée

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `VERIFYING_SERVER` | Erreurs d'intégrité | jobs_verify.py:156 |
| `REVERIFY` | Re-vérification échouée | jobs_verify.py:295 |

**Transitions sortantes:**
| Vers | Action | Fichier |
|------|--------|---------|
| `REPAIR_AVAILABLE` | Carte réinsérée | card_scanner.py |
| `REVERIFY` | Bouton "Re-vérifier" | routes/jobs.py:324 |
| Archivé | Bouton "Archiver" | state.py |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| Re-vérifier (si carte présente) | Re-vérifier | `update_job_status(REVERIFY)` |
| Archiver | Archiver | Standard |
| Bloquer device | Bloquer device | Standard |

**Logique métier:**
- Stocke le nombre de fichiers valides dans `completed_files`
- Message d'erreur contient le nombre d'erreurs

---

### 3.3 `TRANSFER_ERROR`

**Description:** Erreur réseau récupérable pendant le transfert, mais retry échoué ou abandonné.

**Définition dans le code:**
- `worker.py` - Erreur réseau classifiée comme récupérable mais max retries atteint

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING` | Erreur réseau + max retries | worker.py |
| `RETRYING` | Échec retry final | worker.py |

**Transitions sortantes:**
| Vers | Action | Fichier |
|------|--------|---------|
| `RESUME_AVAILABLE` | Carte réinsérée | card_scanner.py |
| Archivé | Manuel | state.py |

**Logique métier:**
- Inclus dans `FAILED_STATUSES` pour détection reprise (state.py:500)
- Comportement identique à FAILED pour la reprise

---

### 3.4 `CANCELLED`

**Description:** Le transfert a été annulé par l'utilisateur ou automatiquement (timeout CANCELLING).

**Définition dans le code:**
- `state.py:189` - Timeout automatique (30s sans réponse agent)
- `routes/jobs.py:259` - Annulation manuelle via dashboard
- `state.py:658` - Après déblocage device

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `CANCELLING` | Agent confirme / timeout 30s | state.py:189 |
| `BLOCKED` | Déblocage admin | state.py:658 |
| `RUNNING` | Agent confirme CANCEL | worker.py |

**Transitions sortantes:**
| Vers | Action | Fichier |
|------|--------|---------|
| `RESUME_AVAILABLE` | Carte réinsérée | card_scanner.py |
| Archivé | Manuel | state.py |

**Logique métier:**
- Inclus dans `FAILED_STATUSES` pour reprise (state.py:500)
- Timeout configurable via `CANCELLING_AUTO_TIMEOUT` (défaut: 30s)
- Message d'erreur indique si annulation auto ou manuelle

---

### 3.5 `BLOCKED`

**Description:** Le device (téléphone/navigateur PWA) a été bloqué par un admin. Tous ses jobs actifs passent en BLOCKED.

**Définition dans le code:**
- `state.py:611` - `block_device_jobs()`

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING`, `PAUSED`, `PENDING`, etc. | Admin bloque device | state.py:611 |

**Transitions sortantes:**
| Vers | Action | Fichier |
|------|--------|---------|
| `CANCELLED` | Admin débloque device | state.py:658 |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| (via panel admin) | (via panel admin) | `unblock_device()` |

---

### 3.6 `FAILED_EJECT`

**Description:** L'éjection de la carte a échoué (carte occupée, erreur système).

**Définition dans le code:**
- `worker.py:1145` - Erreur `diskutil eject`

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `VERIFIED_OK` | Éjection échouée | worker.py:1145 |

**Note:** Statut mineur, principalement informatif.

---

## 4. CATÉGORIE TRANSITOIRE - Statuts Temporaires

### 4.1 `PENDING`

**Description:** Job créé depuis le dashboard, en attente de prise en charge par un agent.

**Définition dans le code:**
- `routes/jobs.py:153` - Création job sans prescan_validated

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| (nouveau) | Création job standard | routes/jobs.py:153 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Agent démarre transfert | worker.py |
| `DUPLICATE_DETECTED` | Identification carte | worker.py:765 |
| `DELTA_DETECTED` | Identification carte | worker.py:789 |
| `RESUME_AVAILABLE` | Job FAILED existant | worker.py:821 |

**Durée typique:** Quelques secondes (le temps que l'agent poll)

---

### 4.2 `PRESCAN_NEW`

**Description:** Le pré-scan automatique (card_scanner) a identifié la carte comme NEW. Le worker peut démarrer directement sans re-identification.

**Définition dans le code:**
- `routes/jobs.py:151` - Création avec `prescan_validated=True`

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| (nouveau) | Création avec prescan validé | routes/jobs.py:151 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Agent démarre (skip identification) | worker.py:716 |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| Supprimer | Supprimer | `delete_job_permanently()` |

**Logique métier:**
- Évite la double identification (scan + worker)
- Si agent déconnecté, le job reste bloqué → besoin suppression

---

### 4.3 `DELTA`

**Description:** Mode delta activé - seuls les nouveaux fichiers seront transférés.

**Définition dans le code:**
- `routes/jobs.py:149` - Création avec `delta_mode=True`

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| (nouveau) | Création en mode delta | routes/jobs.py:149 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Agent démarre en mode DELTA | worker.py:702 |

---

### 4.4 `RUNNING`

**Description:** Transfert rsync en cours d'exécution.

**Définition dans le code:**
- `worker.py:596` - Démarrage initial
- `worker.py:1104` - Pendant progression rsync

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `PENDING` | Agent démarre | worker.py |
| `PRESCAN_NEW` | Agent démarre | worker.py:716 |
| `DELTA` | Agent démarre | worker.py:702 |
| `PAUSED` | Resume | worker.py:1170 |
| `RESUME_AVAILABLE` | Reprise | worker.py:665 |
| `REPAIR_AVAILABLE` | Réparation | worker.py |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `PAUSED` | Commande pause | worker.py:1158 |
| `TRANSFER_COMPLETE` | rsync terminé OK | worker.py:979 |
| `FAILED` | Erreur fatale | worker.py:934 |
| `RETRYING` | Erreur récupérable | worker.py:948 |
| `DISCONNECTED` | Agent déconnecté | API/polling |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| Pause | Pause | `update_job_status(PAUSING)` |
| Stop | Stop | `update_job_status(CANCELLING)` |

**Données affichées:**
- `progress` (0-100%)
- `speed` (ex: "125.5 MB/s")
- `eta` (ex: "05:32")

---

### 4.5 `PAUSED`

**Description:** Transfert en pause (processus rsync suspendu avec SIGSTOP).

**Définition dans le code:**
- `worker.py:1158` - Après SIGSTOP

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING` | Commande pause | worker.py:1158 |
| `PAUSING` | Agent confirme | worker.py |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Commande resume | worker.py:1170 |
| `CANCELLED` | Commande stop | worker.py |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| Reprendre | Reprendre | `update_job_status(RESUMING)` |
| Stop | Stop | `update_job_status(CANCELLING)` |

---

### 4.6 `PAUSING`

**Description:** Transition vers pause en cours.

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING` | Commande pause UI | dashboard |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `PAUSED` | Agent confirme | worker.py |

**Durée typique:** < 1 seconde

---

### 4.7 `RESUMING`

**Description:** Transition vers reprise en cours.

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `PAUSED` | Commande resume UI | dashboard |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Agent confirme | worker.py |

---

### 4.8 `CANCELLING`

**Description:** Annulation demandée, en attente confirmation agent.

**Définition dans le code:**
- `routes/jobs.py:259` - Dashboard envoie commande

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING`, `PAUSED` | Bouton Stop | dashboard |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `CANCELLED` | Agent confirme | worker.py |
| `CANCELLED` | Timeout 30s | state.py:189 |

**Logique métier:**
- Timeout automatique configurable (défaut: 30s)
- Évite les jobs "zombies" si agent ne répond plus

---

### 4.9 `VERIFYING_SERVER`

**Description:** Vérification d'intégrité en cours côté serveur (comparaison hashes).

**Définition dans le code:**
- `routes/jobs_verify.py:105` - Début vérification
- `routes/jobs_verify.py:242` - Début re-vérification

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `TRANSFER_COMPLETE` | Agent envoie manifest | worker.py |
| `REVERIFY` | Re-vérification lancée | jobs_verify.py |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `VERIFIED_OK` | 0 erreur | jobs_verify.py:174 |
| `CORRUPTED` | Erreurs détectées | jobs_verify.py:156 |
| `FAILED` | Erreur vérification | jobs_verify.py:91 |

**Données affichées:**
- `verification_progress` (0-100%)

---

### 4.10 `TRANSFER_COMPLETE`

**Description:** Copie rsync terminée avec succès, en attente vérification serveur.

**Définition dans le code:**
- `worker.py:979` - rsync return code 0 ou 24

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING` | rsync OK | worker.py:979 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `VERIFYING_SERVER` | Agent envoie manifest | worker.py |

**Durée typique:** Quelques secondes

---

### 4.11 `RETRYING`

**Description:** Retry automatique après erreur réseau récupérable.

**Définition dans le code:**
- `worker.py:948` - Erreur récupérable détectée

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING` | Erreur réseau | worker.py:937 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Retry réussi | worker.py |
| `FAILED` | Max retries atteint | worker.py:942 |

**Logique métier:**
- Max 3 retries (configurable)
- Backoff exponentiel (5s, 10s, 20s)
- Commande rsync reconstruite en mode RESUME

---

### 4.12 `REVERIFY`

**Description:** Re-vérification lancée pour un job CORRUPTED avec carte source.

**Définition dans le code:**
- `worker.py:723` - Agent démarre mode REVERIFY

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `REPAIR_AVAILABLE` | Bouton "Réparer" | dashboard |
| `CORRUPTED` | Bouton "Re-vérifier" | routes/jobs.py:324 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `VERIFYING_SERVER` | Manifest envoyé | worker.py:1244 |
| `VERIFIED_OK` | 0 erreur (faux négatif) | jobs_verify.py:438 |
| `REPAIR_NEEDED` | Erreurs confirmées | jobs_verify.py:426 |
| `FAILED` | Erreur | worker.py:1224 |

---

### 4.13 `DISCONNECTED`

**Description:** L'agent a été déconnecté pendant un transfert actif.

**Définition dans le code:**
- Détecté via polling (heartbeat timeout)

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `RUNNING` | Heartbeat timeout | poller.py/API |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Agent reconnecté | poller.py |
| `FAILED` | Timeout final | API |

**Actions UI disponibles:**
| Streamlit | React | Action |
|-----------|-------|--------|
| Stop | Stop | Force CANCELLED |
| (attente) | (attente) | - |

---

## 5. CATÉGORIE APPEL À ACTION - Attente Utilisateur

### 5.1 `DUPLICATE_DETECTED`

**Description:** La carte a déjà été transférée avec succès (signature identique dans l'index).

**Définition dans le code:**
- `worker.py:765` - Identification = EXACT_MATCH

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `PENDING` | Identification EXACT_MATCH | worker.py:765 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Bouton "Nouvelle copie" (FORCE_NEW) | worker.py:776 |
| `RUNNING` | Bouton "Réparer" (RESUME) | worker.py:774 |
| `CANCELLED` | Bouton "Annuler" | worker.py:772 |
| (supprimé) | Bouton "Supprimer" | state.py:261 |

**Actions UI disponibles:**
| Streamlit | React | Statut implémentation |
|-----------|-------|----------------------|
| Annuler | **MANQUANT** | BUG |
| Nouvelle copie | **MANQUANT** | BUG |
| Réparer | **MANQUANT** | BUG |
| Supprimer | **MANQUANT** | BUG (type manquant) |

**Message utilisateur:**
```
⚠️ DOUBLON DÉTECTÉ
Cette carte a déjà été transférée:
PROJECT | CADREUR | DATE ✓
```

---

### 5.2 `DELTA_DETECTED`

**Description:** Nouveaux fichiers détectés sur une carte partiellement connue.

**Définition dans le code:**
- `worker.py:789` - Identification = PARTIAL_MATCH

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `PENDING` | Identification PARTIAL_MATCH | worker.py:789 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` (mode DELTA) | Bouton "Delta" | worker.py:804 |
| `RUNNING` (mode STANDARD) | Bouton "Tout copier" | worker.py:800 |
| `CANCELLED` | Bouton "Annuler" | worker.py:796 |
| (supprimé) | Bouton "Supprimer" | state.py:261 |

**Actions UI disponibles:**
| Streamlit | React | Statut implémentation |
|-----------|-------|----------------------|
| Annuler | **MANQUANT** | BUG |
| Tout copier | **MANQUANT** | BUG |
| Nouveaux uniquement | **MANQUANT** | BUG |
| Supprimer | **MANQUANT** | BUG (type manquant) |

**Message utilisateur:**
```
📁 FICHIERS EXISTANTS DÉTECTÉS
13 fichiers déjà transférés, 1 nouveaux (7%)
Mode DELTA disponible: transférer uniquement les 1 nouveaux fichiers
```

---

### 5.3 `RESUME_AVAILABLE`

**Description:** Carte réinsérée correspondant à un transfert précédemment échoué. Reprise possible.

**Définition dans le code:**
- `card_scanner.py` - Scan détecte signature d'un job FAILED

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `FAILED` | Carte réinsérée (scan auto) | card_scanner.py |
| `CANCELLED` | Carte réinsérée | card_scanner.py |
| `TRANSFER_ERROR` | Carte réinsérée | card_scanner.py |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` (RESUME) | Bouton "Reprendre" | worker.py:828 |
| `RUNNING` (STANDARD) | Bouton "Nouvelle copie" | worker.py:857 |
| `CANCELLED` | Bouton "Annuler" | - |
| `FAILED` | Agent déconnecté | state.py:761 |

**Actions UI disponibles:**
| Streamlit | React | Statut implémentation |
|-----------|-------|----------------------|
| Annuler | Annuler | OK |
| Nouvelle copie | Nouvelle copie | OK |
| Reprendre | Reprendre | OK |

**Message utilisateur:**
```
🔄 REPRISE DISPONIBLE
Un transfert précédent a échoué pour cette carte.
Progression: 45%
```

---

### 5.4 `REPAIR_AVAILABLE`

**Description:** Carte réinsérée correspondant à un job CORRUPTED. Réparation possible.

**Définition dans le code:**
- `card_scanner.py` - Scan détecte signature d'un job CORRUPTED
- Ajouté en v10.18.2

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `CORRUPTED` | Carte réinsérée (scan auto) | card_scanner.py |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `REVERIFY` | Bouton "Réparer" | worker.py:724 |
| `RUNNING` (STANDARD) | Bouton "Nouvelle copie" | - |
| `CANCELLED` | Bouton "Annuler" | - |

**Actions UI disponibles:**
| Streamlit | React | Statut implémentation |
|-----------|-------|----------------------|
| Annuler | Annuler | OK |
| Nouvelle copie | Nouvelle copie | OK |
| Réparer | Réparer | OK |

**Message utilisateur:**
```
⚠️ CORRUPTION POSSIBLE DÉTECTÉE
Une erreur de corruption possible pour cette carte !
Chemin: /nas/PROJECT/RUSHES/...
```

---

### 5.5 `REPAIR_NEEDED`

**Description:** La re-vérification a confirmé des fichiers corrompus. Liste des fichiers à recopier disponible.

**Définition dans le code:**
- `routes/jobs_verify.py:426` - REVERIFY avec erreurs

**Transitions entrantes:**
| Depuis | Déclencheur | Fichier |
|--------|-------------|---------|
| `VERIFYING_SERVER` | Re-vérification avec erreurs | jobs_verify.py:426 |

**Transitions sortantes:**
| Vers | Déclencheur | Fichier |
|------|-------------|---------|
| `RUNNING` | Agent répare fichiers | worker.py:731 |
| `VERIFIED_OK` | Réparation + vérif OK | worker.py:1356 |
| `FAILED` | Réparation échouée | worker.py:1334 |

**Données stockées:**
- `corrupted_files`: Liste des fichiers à recopier avec path, size, hash, error

---

## 6. DIAGRAMME DES TRANSITIONS

```
                                    ┌─────────────────────────────────────┐
                                    │           CRÉATION JOB              │
                                    └───────────────┬─────────────────────┘
                                                    │
                    ┌───────────────────────────────┼───────────────────────────────┐
                    │                               │                               │
                    ▼                               ▼                               ▼
              ┌─────────┐                    ┌──────────────┐                ┌───────────┐
              │ PENDING │                    │ PRESCAN_NEW  │                │   DELTA   │
              └────┬────┘                    └──────┬───────┘                └─────┬─────┘
                   │                                │                              │
        ┌──────────┼──────────┐                     │                              │
        │          │          │                     │                              │
        ▼          ▼          ▼                     ▼                              ▼
   ┌────────┐ ┌────────┐ ┌────────┐         ┌───────────┐                  ┌───────────┐
   │DUPLICATE│ │ DELTA  │ │RESUME │         │  RUNNING  │◄─────────────────│  RUNNING  │
   │DETECTED │ │DETECTED│ │AVAILAB│         │(STANDARD) │                  │  (DELTA)  │
   └────┬────┘ └───┬────┘ └───┬───┘         └─────┬─────┘                  └─────┬─────┘
        │          │          │                   │                              │
        │  Actions utilisateur│                   │                              │
        │          │          │                   ▼                              │
        ▼          ▼          ▼             ┌───────────┐                        │
   ┌─────────────────────────────────┐      │  PAUSED   │◄───────────────────────┘
   │         RUNNING                 │      └─────┬─────┘
   │    (selon choix utilisateur)    │            │
   └────────────────┬────────────────┘            │
                    │                             │
                    ▼                             │
              ┌───────────┐                       │
              │ RETRYING  │ ←── Erreur réseau ────┤
              └─────┬─────┘                       │
                    │                             │
                    ▼                             │
        ┌───────────────────────────────────────┐
        │              RUNNING                   │
        │         (transfert actif)              │
        └───────────────┬───────────────────────┘
                        │
          ┌─────────────┼─────────────┐
          │             │             │
          ▼             ▼             ▼
    ┌───────────┐ ┌───────────┐ ┌───────────┐
    │CANCELLED  │ │  FAILED   │ │TRANSFER   │
    │           │ │           │ │COMPLETE   │
    └───────────┘ └─────┬─────┘ └─────┬─────┘
                        │             │
         Carte réinsérée│             ▼
                        │       ┌───────────┐
                        │       │VERIFYING  │
                        │       │ SERVER    │
                        │       └─────┬─────┘
                        │             │
                        │    ┌────────┼────────┐
                        │    │        │        │
                        │    ▼        ▼        ▼
                        │ ┌──────┐ ┌──────┐ ┌──────┐
                        │ │VERIFY│ │FAILED│ │CORRUP│
                        │ │ED_OK │ │      │ │TED   │
                        │ └──────┘ └──────┘ └──┬───┘
                        │                      │
                        │       Carte réinsérée│
                        │                      ▼
                        │                ┌───────────┐
                        └───────────────►│REPAIR_    │
                                        │AVAILABLE  │
                                        └─────┬─────┘
                                              │
                                              ▼
                                        ┌───────────┐
                                        │ REVERIFY  │
                                        └─────┬─────┘
                                              │
                                    ┌─────────┼─────────┐
                                    │         │         │
                                    ▼         ▼         ▼
                              ┌──────┐  ┌──────────┐ ┌──────┐
                              │VERIFY│  │REPAIR_   │ │FAILED│
                              │ED_OK │  │NEEDED    │ │      │
                              └──────┘  └──────────┘ └──────┘
```

---

## 7. MATRICE DE COMPATIBILITÉ UI

### Légende
- ✅ Implémenté et fonctionnel
- ⚠️ Partiellement implémenté
- ❌ Non implémenté (BUG)
- N/A Non applicable

| Statut | Streamlit Barre | Streamlit Boutons | React Barre | React Boutons |
|--------|-----------------|-------------------|-------------|---------------|
| PENDING | ✅ | N/A | ✅ | N/A |
| PRESCAN_NEW | ✅ | ✅ Supprimer | ✅ | ❌ Supprimer |
| DELTA | ✅ | N/A | ✅ | N/A |
| RUNNING | ✅ Progress | ✅ Pause/Stop | ✅ Progress | ✅ Pause/Stop |
| PAUSED | ✅ | ✅ Resume/Stop | ✅ | ✅ Resume/Stop |
| PAUSING | ✅ | N/A | ✅ | N/A |
| RESUMING | ✅ | N/A | ✅ | N/A |
| CANCELLING | ✅ | N/A | ✅ | N/A |
| VERIFYING_SERVER | ✅ Progress | N/A | ✅ Progress | N/A |
| TRANSFER_COMPLETE | ✅ | N/A | ✅ | N/A |
| RETRYING | ✅ | N/A | ⚠️ | N/A |
| REVERIFY | ✅ | N/A | ✅ | N/A |
| DISCONNECTED | ✅ | ✅ Stop | ✅ | ⚠️ Stop |
| **DUPLICATE_DETECTED** | ✅ | ✅ 4 boutons | ❌ | ❌ **BUG** |
| **DELTA_DETECTED** | ✅ | ✅ 4 boutons | ❌ | ❌ **BUG** |
| RESUME_AVAILABLE | ✅ | ✅ 3 boutons | ✅ | ✅ 3 boutons |
| REPAIR_AVAILABLE | ✅ | ✅ 3 boutons | ✅ | ✅ 3 boutons |
| REPAIR_NEEDED | ✅ | N/A | ✅ | N/A |
| VERIFIED_OK | ✅ Succès | ✅ Archive/Edit | ✅ Succès | ✅ Archive/Edit |
| EJECTED | ✅ | ✅ Archive | ✅ | ✅ Archive |
| FAILED | ✅ Erreur | ✅ Archive/Block | ✅ Erreur | ✅ Archive |
| CORRUPTED | ✅ | ✅ Reverify/Archive | ✅ | ⚠️ Archive |
| TRANSFER_ERROR | ✅ | ✅ Archive | ✅ | ✅ Archive |
| CANCELLED | ✅ | ✅ Archive | ✅ | ✅ Archive |
| BLOCKED | ✅ | N/A | ✅ | N/A |
| FAILED_EJECT | ✅ | ✅ Archive | ✅ | ✅ Archive |

---

## 8. ANOMALIES ET RECOMMANDATIONS

### 8.1 BUGS CRITIQUES

#### BUG-001: Types manquants dans React
**Problème:** Les types `DUPLICATE_DETECTED`, `DELTA_DETECTED`, `PRESCAN_NEW` ne sont pas définis dans `ui-react/src/types/api.ts`.

**Impact:** Le bouton suppression et les boutons d'action ne s'affichent pas.

**Correction:**
```typescript
// Dans types/api.ts
export type JobStatus =
  | ...
  | 'DUPLICATE_DETECTED'
  | 'DELTA_DETECTED'
  | 'PRESCAN_NEW'
  | ...
```

#### BUG-002: Boutons actions manquants pour statuts bloqués
**Problème:** React n'a pas les boutons Annuler/Nouveau/Delta pour DUPLICATE_DETECTED et DELTA_DETECTED.

**Impact:** Impossible de débloquer un job dans ces statuts depuis React.

**Correction:** Ajouter section boutons dans JobCard.tsx pour ces statuts.

### 8.2 INCOHÉRENCES

#### INC-001: RETRYING non affiché correctement
**Problème:** Le statut RETRYING n'est pas bien géré visuellement dans React.

**Recommandation:** Ajouter badge "Retry X/3" et traiter comme RUNNING.

#### INC-002: BLOCKED sans actions
**Problème:** Un job BLOCKED ne peut être géré que via le panel admin, pas directement.

**Recommandation:** OK - comportement voulu (sécurité).

### 8.3 RECOMMANDATIONS

1. **Harmoniser les types TypeScript** avec tous les statuts existants côté serveur
2. **Ajouter tests E2E** pour chaque transition de statut
3. **Documenter les timeouts** (CANCELLING: 30s, agent inactif: 1h)
4. **Ajouter logs unifiés** pour toutes les transitions de statut

---

## 9. CHECKLIST VALIDATION

### Pour chaque nouveau statut ajouté:
- [ ] Ajouté dans `types/api.ts` (React)
- [ ] Géré dans `JobCard.tsx` (React)
- [ ] Géré dans `main.py` (Streamlit)
- [ ] Transitions documentées
- [ ] Actions UI définies
- [ ] Tests manuels effectués

---

*Rapport généré le 2025-12-02 par Claude Code*
