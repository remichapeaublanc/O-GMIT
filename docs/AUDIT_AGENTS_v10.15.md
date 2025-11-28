# Audit comparatif Agents O-GMIT v10.15

**Version:** 1.0
**Date:** 2025-11-28
**Objectif:** Comparaison des fonctionnalités Agent macOS vs Agent Web (PWA)

---

## Résumé exécutif

| Catégorie | macOS | Web | Écart |
|-----------|-------|-----|-------|
| **Identification carte** | ✅ Complet | ⚠️ Partiel | 3 écarts |
| **Contrôle transfert** | ✅ Complet | ⚠️ Partiel | 2 écarts |
| **Gestion erreurs** | ✅ Robuste | ⚠️ Basique | 4 écarts |
| **Post-transfert** | ✅ Complet | ⚠️ Partiel | 2 écarts |
| **UX Dashboard** | ✅ Intégré | ❌ Séparé | Architecture différente |

**Score global:**
- Agent macOS: 95% des scénarios couverts
- Agent Web: 65% des scénarios couverts
- **30% d'écart à combler**

---

## 1. Scénarios d'identification de carte

### 1.1 Nouvelle carte

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| N1 | Carte jamais vue, premier import | ✅ | ✅ | Comportement identique |
| N2 | Carte formatée après import réussi | ✅ | ✅ | Nouvelle signature détectée |
| N3 | Carte avec < 1% fichiers identiques (faux positif) | ✅ | ❌ | **Web n'a pas le seuil 1%** |

**Écart N3:** Le seuil `MIN_MATCH_PERCENT_FOR_PARTIAL = 1%` implémenté en v10.15.5 n'est pas présent dans la PWA. La PWA utilise la réponse brute de l'API sans appliquer le seuil côté client.

### 1.2 Doublon exact (EXACT_MATCH)

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| D1 | Même carte réinsérée | ✅ | ✅ | Prompt utilisateur dans les deux |
| D2 | Carte backup identique | ✅ | ✅ | Détection par hash |
| D3 | Structure modifiée, fichiers identiques | ✅ | ⚠️ | Web: pas de message adapté |

### 1.3 Carte modifiée (PARTIAL_MATCH / DELTA)

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| P1 | Nouveaux fichiers ajoutés | ✅ 3 boutons | ⚠️ confirm() | **UX différente** |
| P2 | Fichiers supprimés | ✅ | ✅ | Transfert ce qui reste |
| P3 | Fichiers modifiés | ✅ | ✅ | Hash différent détecté |
| P4 | Accumulation plusieurs jours | ✅ DELTA | ✅ DELTA | Mode DELTA fonctionnel |
| P5 | Mix nouveaux/supprimés/modifiés | ✅ | ✅ | Transfert nouveaux + modifiés |

**Écart P1:** macOS affiche 3 boutons dédiés (Annuler / Nouvelle copie / DELTA) via le Dashboard. La PWA utilise un simple `confirm()` JavaScript avec OK/Annuler.

### 1.4 Reprise après erreur (RESUMABLE)

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| R1 | Carte éjectée pendant transfert | ✅ | N/A | PWA: pas d'éjection |
| R2 | Crash agent pendant transfert | ✅ | ⚠️ | PWA: localStorage partiel |
| R3 | Coupure réseau pendant transfert | ✅ auto-retry | ⚠️ | PWA: retry manuel |
| R4 | Serveur redémarré | ✅ | ⚠️ | PWA: perd le contexte |
| R5 | Carte réinsérée après FAILED | ✅ RESUME_AVAILABLE | ❌ | **PWA ne gère pas** |
| R6 | Carte réinsérée après TRANSFER_ERROR | ✅ | ❌ | **PWA ne gère pas** |
| R7 | Carte réinsérée après CORRUPTED | ✅ | ❌ | **PWA ne gère pas** |

**Écart critique R5-R7:** L'agent macOS a un mécanisme de scan automatique (`card_scanner.py`) qui détecte les cartes avec jobs FAILED et affiche les 3 boutons appropriés. La PWA n'a pas ce mécanisme - elle ne peut pas "réinsérer" une carte physiquement.

---

## 2. Scénarios pendant le transfert

### 2.1 Contrôle utilisateur

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| C1 | Pause pendant transfert | ✅ SIGSTOP | ✅ isPaused | Implémentation différente |
| C2 | Reprise après pause | ✅ SIGCONT | ✅ | OK |
| C3 | Annulation pendant transfert | ✅ SIGTERM | ✅ isCancelled | OK |
| C4 | Annulation pendant identification | ✅ | ⚠️ | PWA: plus complexe |
| C5 | Annulation pendant vérification | ✅ | ⚠️ | PWA: timeout 60s |

### 2.2 Progression et feedback

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| F1 | Progression temps réel | ✅ 1-2s | ✅ | OK via polling |
| F2 | Vitesse transfert | ✅ Mo/s | ✅ MB/s | OK |
| F3 | ETA | ✅ RobustEtaEstimator | ⚠️ Simple | **PWA: calcul basique** |
| F4 | Compteur fichiers | ✅ | ✅ | OK |

**Écart F3:** macOS utilise `RobustEtaEstimator` avec lissage exponentiel, variance et pessimisme dynamique. La PWA utilise un calcul linéaire simple `remainingBytes / speed`.

### 2.3 États transitoires

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| T1 | PENDING → RUNNING | ✅ claim | ⚠️ | PWA: pas de claim explicite |
| T2 | RUNNING → PAUSED | ✅ | ✅ | OK |
| T3 | PAUSED → RUNNING | ✅ | ✅ | OK |
| T4 | RUNNING → CANCELLED | ✅ | ✅ | OK |
| T5 | RUNNING → VERIFYING_SERVER | ✅ | ⚠️ | PWA: TRANSFER_COMPLETE |
| T6 | VERIFYING → VERIFIED_OK | ✅ | ⚠️ | PWA: pas de vérif serveur |
| T7 | VERIFYING → CORRUPTED | ✅ | ❌ | **PWA: pas d'état CORRUPTED** |

---

## 3. Scénarios d'erreur

### 3.1 Erreurs matérielles

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| E1 | Carte éjectée | ✅ RsyncFatalError | N/A | PWA: pas applicable |
| E2 | Carte corrompue | ✅ | N/A | PWA: erreur côté navigateur |
| E3 | Espace disque insuffisant | ✅ code 28 | ⚠️ | PWA: HTTP 507 |
| E4 | Carte read-only | ✅ (lecture seule) | N/A | |

### 3.2 Erreurs réseau

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| E5 | Perte WiFi < 30s | ✅ auto-retry 3× | ⚠️ 3 retry/chunk | PWA: par chunk seulement |
| E6 | Perte WiFi > 30s | ✅ DISCONNECTED | ⚠️ | **PWA: perd contexte** |
| E7 | Serveur API inaccessible | ✅ retry + backoff | ⚠️ | PWA: timeout 10s |
| E8 | NAS inaccessible | ✅ | N/A | PWA: pas de montage NAS |
| E9 | Timeout upload | ✅ 3 retry | ✅ 3 retry | OK, timeout différent |

**Écart E6:** macOS a un mécanisme de retry avec backoff exponentiel (5s, 10s, 20s) et peut basculer en RETRYING. La PWA perd le contexte complet et doit relancer.

### 3.3 Erreurs logiques

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| E10 | Token expiré | ⚠️ | ⚠️ | Ni l'un ni l'autre ne refresh |
| E11 | Job réclamé par autre | ✅ | N/A | PWA: job créé par elle-même |
| E12 | Carte retirée | ✅ | N/A | |
| E13 | Double-click | ⚠️ _processing_jobs | ⚠️ isUploading | Protections similaires |

---

## 4. Scénarios post-transfert

### 4.1 Vérification

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| V1 | Vérification OK | ✅ VERIFIED_OK | ⚠️ | **PWA: vérif par fichier** |
| V2 | Corruption détectée | ✅ CORRUPTED | ❌ | **PWA: pas d'état dédié** |
| V3 | Vérification timeout | ✅ | ⚠️ 60s | PWA: timeout fixe |

**Écart V1-V2:** macOS envoie le manifeste complet au serveur pour vérification globale (état VERIFYING_SERVER → VERIFIED_OK/CORRUPTED). La PWA vérifie fichier par fichier à l'upload via `complete-file` avec hash individuel, mais pas de vérification globale finale.

### 4.2 Éjection

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| J1 | Éjection auto VERIFIED_OK | ✅ diskutil eject | N/A | |
| J2 | Éjection manuelle | ✅ | N/A | |
| J3 | Éjection échouée | ✅ FAILED_EJECT | N/A | |
| J4 | Carte déjà éjectée | ✅ | N/A | |

### 4.3 Enregistrement

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| G1 | Enregistrement index | ✅ register_card_request | ✅ register-v2 | OK |
| G2 | Enregistrement DELTA | ✅ | ✅ | OK |
| G3 | Échec DB locked | ⚠️ | ⚠️ | Pas de retry explicite |

---

## 5. Scénarios UX / Dashboard

### 5.1 Affichage

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| U1 | Job dans "Aujourd'hui" | ✅ via Dashboard | ⚠️ | PWA: interface propre |
| U2 | Boutons contextuels | ✅ | ⚠️ | **PWA: boutons limités** |
| U3 | Messages erreur clairs | ✅ | ✅ | OK |
| U4 | Icônes/couleurs | ✅ | ✅ | OK |

**Écart U2:** Le Dashboard affiche des boutons dynamiques selon l'état (Pause/Resume, Cancel, Retry, 3 boutons RESUME_AVAILABLE). La PWA a une interface plus simple avec Pause/Cancel seulement.

### 5.2 Interactions

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| U5 | RESUME_AVAILABLE masquée | ✅ busy_statuses | N/A | PWA: pas de formulaire cartes |
| U6 | Annuler job en attente | ✅ | ⚠️ | PWA: pas d'état "en attente" |
| U7 | Archiver job terminé | ✅ | ⚠️ | PWA: historique local |
| U8 | Rafraîchissement auto | ✅ 2-3s | ⚠️ polling | PWA: polling commandes |

---

## 6. Scénarios spécifiques Agent Web (PWA)

| ID | Scénario | Implémenté | Notes |
|----|----------|------------|-------|
| W1 | Sélection fichiers | ✅ | `<input webkitdirectory>` |
| W2 | Upload chunked | ✅ | 60 MB chunks |
| W3 | Fermeture onglet | ⚠️ | `beforeunload` warning |
| W4 | Réouverture onglet | ⚠️ | `checkForResumableUpload()` localStorage |
| W5 | Changement page | ⚠️ | Warning seulement |
| W6 | Limite taille | ✅ | Chunking automatique |
| W7 | Timeout long upload | ✅ | 5 min/chunk |
| W8 | Cache navigateur | ✅ | Pas de cache |
| W9 | Mode hors-ligne | ⚠️ | Message erreur basique |

---

## 7. Scénarios de sécurité

| ID | Scénario | macOS | Web | Notes |
|----|----------|-------|-----|-------|
| S1 | Token invalide | ✅ | ✅ | HTTP 401 |
| S2 | Token expiré | ⚠️ | ⚠️ | Pas de refresh auto |
| S3 | Accès job autre agent | ✅ | ✅ | API vérifie agent_id |
| S4 | Injection nom fichier | ✅ | ✅ | escapeHtml + sanitize |
| S5 | Path traversal | ✅ _ui_to_local_path | ✅ | Validation serveur |

---

## 8. Plan d'action priorisé

### P0 - Critique (à faire avant production)

| Priorité | Écart | Effort | Impact |
|----------|-------|--------|--------|
| P0-1 | Seuil 1% (N3) | 0.5j | Faux positifs |
| P0-2 | Vérification CORRUPTED (V2) | 1j | Intégrité données |
| P0-3 | Retry réseau robuste (E6) | 1j | Fiabilité |

### P1 - Important (amélioration significative)

| Priorité | Écart | Effort | Impact |
|----------|-------|--------|--------|
| P1-1 | UX 3 boutons DELTA (P1) | 0.5j | UX cohérente |
| P1-2 | ETA robuste (F3) | 0.5j | UX |
| P1-3 | États transitoires complets (T5-T7) | 1j | Traçabilité |

### P2 - Souhaitable (polish)

| Priorité | Écart | Effort | Impact |
|----------|-------|--------|--------|
| P2-1 | Reprise session perdue (W4) | 1j | Robustesse |
| P2-2 | Polling commandes serveur | 0.5j | Contrôle admin |
| P2-3 | Token refresh auto (S2) | 1j | Sécurité |

---

## 9. Différences architecturales fondamentales

| Aspect | macOS | Web |
|--------|-------|-----|
| **Transfert** | rsync via SSH/SMB | HTTP chunked upload |
| **Détection carte** | Polling mountpoints | Sélection fichiers manuelle |
| **Persistance** | Job côté serveur | localStorage + serveur |
| **Vérification** | Manifeste global serveur | Hash par fichier à l'upload |
| **Éjection** | diskutil | N/A |
| **Dashboard** | Intégré (poller.py) | Séparé (interface propre) |

Ces différences sont **fondamentales** et certains scénarios (R5-R7, J1-J4, E1) ne peuvent pas être portés sur Web car ils reposent sur la détection physique de cartes.

---

## 10. Conclusion

L'Agent macOS est significativement plus mature que l'Agent Web, principalement car:

1. **Historique:** macOS développé en premier, plus itéré
2. **Architecture:** rsync + mountpoints = plus de contrôle
3. **Fonctionnalités natives:** éjection, pause SIGSTOP, etc.

L'Agent Web a des **limitations intrinsèques** (pas de détection carte, pas d'éjection) mais peut être amélioré sur:
- Gestion erreurs réseau (P0-3)
- Vérification intégrité globale (P0-2)
- UX cohérente avec Dashboard (P1-1)

**Estimation effort total:** ~7 jours de développement pour combler les écarts P0 et P1.

---

## Historique

| Date | Version | Modifications |
|------|---------|---------------|
| 2025-11-28 | 1.0 | Audit initial complet |
