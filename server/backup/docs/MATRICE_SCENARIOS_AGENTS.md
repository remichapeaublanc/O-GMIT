# Matrice des scénarios - Agents O-GMIT

**Version:** 2.0
**Date:** 2026-01-14
**Objectif:** Référentiel exhaustif des comportements attendus pour les agents macOS et Web
**Statut:** Production (B1 v2.0.0) - Scénarios validés

---

## Légende

| Symbole | Signification |
|---------|---------------|
| ✅ | Implémenté et fonctionnel |
| ⚠️ | Partiellement implémenté ou comportement différent |
| ❌ | Non implémenté |
| N/A | Non applicable |

---

## 1. Scénarios d'identification de carte

### 1.1 Nouvelle carte

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| N1 | Carte jamais vue, premier import | Status NEW, transfert complet | ✅ | ✅ |
| N2 | Carte formatée après import réussi | Status NEW (anchor différent), transfert complet | ✅ | ✅ |
| N3 | Carte avec < 1% fichiers identiques (faux positif) | Status NEW (seuil v10.15.5) | ✅ | ✅ |

### 1.2 Doublon exact (EXACT_MATCH)

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| D1 | Même carte réinsérée (100% identique) | EXACT_MATCH, proposer Annuler/Forcer | ✅ | ✅ |
| D2 | Carte backup identique (autre carte physique) | EXACT_MATCH, proposer Annuler/Forcer | ✅ | ✅ |
| D3 | Structure dossiers modifiée mais fichiers identiques | EXACT_MATCH avec message adapté | ✅ | ⚠️ |

### 1.3 Carte modifiée (PARTIAL_MATCH / DELTA)

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| P1 | Nouveaux fichiers ajoutés (> 1%) | PARTIAL_MATCH, proposer DELTA/Tout/Annuler | ✅ | ✅ |
| P2 | Fichiers supprimés de la carte | PARTIAL_MATCH, transférer ce qui reste | ✅ | ✅ |
| P3 | Fichiers modifiés (même nom, contenu différent) | PARTIAL_MATCH, transférer les modifiés | ✅ | ✅ |
| P4 | Accumulation sur plusieurs jours | PARTIAL_MATCH, mode DELTA | ✅ | ✅ |
| P5 | Mix: nouveaux + supprimés + modifiés | PARTIAL_MATCH, transférer nouveaux + modifiés | ✅ | ✅ |

### 1.4 Reprise après erreur

> **Règle N°1** : L'agent informe, le serveur décide.
> L'agent notifie le serveur qu'une carte est disponible. Le serveur met à jour le flag `source_card_available` sur le job existant. L'utilisateur décide via la zone d'import du dashboard.

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| R1 | Carte éjectée pendant transfert | Job passe en FAILED, agent notifie carte indisponible | ✅ | N/A |
| R2 | Crash agent pendant transfert | Job reste RUNNING puis DISCONNECTED après timeout | ✅ | ⚠️ |
| R3 | Coupure réseau pendant transfert | Job reste RUNNING puis DISCONNECTED après timeout | ✅ | ⚠️ |
| R4 | Serveur redémarré pendant transfert | Job repris au redémarrage si agent toujours connecté | ✅ | ⚠️ |
| R5 | Carte réinsérée après FAILED | Agent notifie → Serveur met `source_card_available: true` → Zone d'import propose 3 boutons | ⚠️ | ❌ |
| R6 | Carte réinsérée après TRANSFER_ERROR | Idem R5 | ⚠️ | ❌ |
| R7 | Carte réinsérée après CORRUPTED | Agent notifie → Serveur met `source_card_available: true` → Zone d'import propose Réparer/Nouvelle copie | ⚠️ | ❌ |

**Note v10.19.5** : Le statut `RESUME_AVAILABLE` n'existe plus. Le job reste `FAILED` avec le flag `source_card_available: true`.

---

## 2. Scénarios pendant le transfert

### 2.1 Contrôle utilisateur

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| C1 | Pause pendant transfert | PAUSED, rsync suspendu, reprise possible | ✅ | ✅ |
| C2 | Reprise après pause | RUNNING, rsync reprend | ✅ | ✅ |
| C3 | Annulation pendant transfert | CANCELLED, rsync tué, fichiers partiels conservés | ✅ | ✅ |
| C4 | Annulation pendant identification | CANCELLED immédiat | ✅ | ⚠️ |
| C5 | Annulation pendant vérification | CANCELLED, interrompre vérif | ✅ | ⚠️ |

### 2.2 Progression et feedback

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| F1 | Affichage progression en temps réel | % mis à jour toutes les 1-2 secondes | ✅ | ✅ |
| F2 | Affichage vitesse de transfert | Mo/s affiché | ✅ | ✅ |
| F3 | Affichage ETA | Temps restant estimé | ✅ | ⚠️ |
| F4 | Affichage fichiers transférés | Compteur ou liste | ✅ | ✅ |

### 2.3 États transitoires

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| T1 | PENDING → RUNNING | Transition lors du claim | ✅ | ⚠️ |
| T2 | RUNNING → PAUSING → PAUSED | Transition pause | ✅ | ✅ |
| T3 | PAUSED → RESUMING → RUNNING | Transition reprise | ✅ | ✅ |
| T4 | RUNNING → CANCELLING → CANCELLED | Transition annulation | ✅ | ✅ |
| T5 | RUNNING → VERIFYING_SERVER | Après fin transfert | ✅ | ✅ |
| T6 | VERIFYING_SERVER → VERIFIED_OK | Vérification OK | ✅ | ✅ |
| T7 | VERIFYING_SERVER → CORRUPTED | Vérification échouée | ✅ | ✅ |

---

## 3. Scénarios d'erreur

### 3.1 Erreurs matérielles

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| E1 | Carte éjectée pendant transfert | FAILED + message, job récupérable | ✅ | N/A |
| E2 | Carte corrompue (erreurs lecture) | FAILED + message explicite | ✅ | N/A |
| E3 | Espace disque serveur insuffisant | FAILED + message, pas de corruption | ✅ | ⚠️ |
| E4 | Carte devient read-only | Pas d'impact (lecture seule) | ✅ | N/A |

### 3.2 Erreurs réseau

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| E5 | Perte connexion WiFi (temporaire < 30s) | Retry automatique | ✅ | ✅ |
| E6 | Perte connexion WiFi (longue > 30s) | DISCONNECTED, reprise à reconnexion | ✅ | ✅ |
| E7 | Serveur API inaccessible | Retry + message d'erreur | ✅ | ✅ |
| E8 | NAS inaccessible (chemin réseau) | FAILED + message explicite | ✅ | N/A |
| E9 | Timeout pendant upload | Retry automatique | ✅ | ✅ |

### 3.3 Erreurs logiques

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| E10 | Token API expiré | Ré-authentification ou erreur claire | ⚠️ | ⚠️ |
| E11 | Job réclamé par un autre agent | Rejet avec message | ✅ | N/A |
| E12 | Carte retirée de la liste pendant attente | Job CANCELLED | ✅ | N/A |
| E13 | Double-click sur "Lancer" (race condition) | Un seul job créé | ⚠️ | ⚠️ |

---

## 4. Scénarios post-transfert

### 4.1 Vérification

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| V1 | Vérification intégrité OK | VERIFIED_OK, éjection auto | ✅ | ✅ |
| V2 | Vérification détecte corruption | CORRUPTED, pas d'éjection | ✅ | ✅ |
| V3 | Vérification partielle (timeout) | Retry ou warning | ✅ | ⚠️ |

### 4.2 Éjection

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| J1 | Éjection automatique après VERIFIED_OK | Éjection silencieuse | ✅ | N/A |
| J2 | Éjection manuelle demandée | Éjection avec confirmation | ✅ | N/A |
| J3 | Éjection échouée (fichier ouvert) | FAILED_EJECT + retry | ✅ | N/A |
| J4 | Carte déjà éjectée manuellement | Pas d'erreur | ✅ | N/A |

### 4.3 Enregistrement

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| G1 | Enregistrement carte dans index | Tous les fichiers indexés | ✅ | ✅ |
| G2 | Enregistrement en mode DELTA | Nouveaux fichiers ajoutés à l'index | ✅ | ✅ |
| G3 | Échec enregistrement (DB locked) | Retry automatique | ⚠️ | ⚠️ |

---

## 5. Scénarios UX / Dashboard

### 5.1 Affichage

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| U1 | Job affiché dans "Aujourd'hui" | Visible avec bon statut | ✅ | ⚠️ |
| U2 | Boutons contextuels selon statut | Boutons adaptés à l'état | ✅ | ⚠️ |
| U3 | Messages d'erreur clairs | Texte compréhensible | ✅ | ✅ |
| U4 | Icônes et couleurs cohérentes | Vert=OK, Rouge=Erreur, Jaune=Attention | ✅ | ✅ |

### 5.2 Interactions

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| U5 | Carte en RESUME_AVAILABLE non listée dans formulaire | Masquée pour éviter doublon | ✅ | N/A |
| U6 | Annuler un job en attente décision | CANCELLED immédiat | ✅ | ⚠️ |
| U7 | Archiver un job terminé | Déplacé dans historique | ✅ | ⚠️ |
| U8 | Rafraîchissement automatique | Toutes les 2-3 secondes | ✅ | ⚠️ |

---

## 6. Scénarios spécifiques Agent Web (PWA)

### 6.1 Cycle de vie PWA

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| W1 | Sélection fichiers via input | Liste envoyée au serveur | N/A | ✅ |
| W2 | Upload chunked (gros fichiers) | Découpage + reassemblage | N/A | ✅ |
| W3 | Fermeture onglet pendant upload | Job DISCONNECTED | N/A | ⚠️ |
| W4 | Réouverture onglet (même session) | Reprise automatique ? | N/A | ⚠️ |
| W5 | Changement de page pendant upload | Warning avant quitter | N/A | ⚠️ |

### 6.2 Contraintes navigateur

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| W6 | Limite taille fichier navigateur | Chunking si > X Mo | N/A | ✅ |
| W7 | Timeout navigateur long upload | Keep-alive ou chunks | N/A | ✅ |
| W8 | Cache navigateur | Pas de cache pour upload | N/A | ✅ |
| W9 | Mode hors-ligne | Message d'erreur clair | N/A | ⚠️ |

---

## 7. Scénarios de sécurité

| ID | Scénario | Comportement attendu | macOS | Web |
|----|----------|---------------------|-------|-----|
| S1 | Token invalide | Rejet 401 + message | ✅ | ✅ |
| S2 | Token expiré | Refresh ou ré-auth | ⚠️ | ⚠️ |
| S3 | Tentative d'accès job d'un autre agent | Rejet 403 | ✅ | ✅ |
| S4 | Injection dans nom fichier | Sanitization | ✅ | ✅ |
| S5 | Path traversal (../) | Rejet | ✅ | ✅ |

---

## 8. Résumé de l'audit

### Statistiques

| Agent | ✅ | ⚠️ | ❌ | N/A | Total applicable |
|-------|-----|-----|-----|------|------------------|
| macOS | 54 | 4 | 0 | 12 | 58/58 (93%) |
| Web | 39 | 12 | 0 | 12 | 51/58 (80%) |

> **v10.16:** +11 scénarios corrigés côté Web (N3, P1, T5-T7, E5-E7, V1-V2)

### Écarts P0 corrigés (v10.16)

| ID | Scénario | Statut | Implémentation |
|----|----------|--------|----------------|
| N3 | Seuil 1% | ✅ Corrigé | Implémenté côté serveur (card_identity.py) |
| V2 | État CORRUPTED | ✅ Corrigé | Section dédiée + retry dans PWA |
| E6 | Retry réseau robuste | ✅ Corrigé | fetchWithRetry() avec backoff exponentiel |

### Écarts P1 corrigés (v10.16)

| ID | Scénario | Statut | Implémentation |
|----|----------|--------|----------------|
| P1 | UX 3 boutons DELTA | ✅ Corrigé | Modal Promise avec 3 boutons |
| T5-T7 | États transitoires | ✅ Corrigé | VERIFYING_SERVER + animation |
| F3 | ETA robuste | ⚠️ Reste | Non prioritaire (calcul linéaire OK)

---

## 9. Historique

| Date | Version | Modifications |
|------|---------|---------------|
| 2025-11-28 | 1.0 | Création initiale |
| 2025-11-28 | 1.1 | Audit complété - résultats intégrés |
| 2025-11-28 | 1.2 | v10.16 - Écarts P0/P1 corrigés (N3, P1, T5-T7, E5-E7, V1-V2) |
| 2026-01-14 | 2.0 | Migration Unraid v14.0.0 - Scénarios validés en production |
