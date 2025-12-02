# Suivi des Bugs - Dashboard React O-GMIT
**Créé le:** 2025-12-02
**Dernière mise à jour:** 2025-12-02 (Session 22h - BUG-007 corrigé)

---

## Résumé

| Catégorie | Nombre |
|-----------|--------|
| 🔴 Critiques | 1 |
| 🟠 Importants | 5 |
| 🟡 Mineurs | 3 |
| ✅ Corrigés | 2 |

---

## Bugs Critiques (bloquants)

### BUG-008: DATABASE.BIN toujours détecté comme nouveau fichier (faux DELTA)
- **Statut:** 🔴 CRITIQUE
- **Signalé par:** Rémi (session 20h)
- **Description:**
  1. Carte Sony FX6 (Untitled) transférée avec succès
  2. Carte réinsérée SANS modification
  3. Détecté comme DELTA : "14 existants, 1 nouveau"
  4. Le fichier "nouveau" est toujours `PRIVATE/DATABASE/DATABASE.BIN`
  5. Même après 3 transferts de la même carte, ce fichier est TOUJOURS détecté comme nouveau
- **Cause probable (logs):** Le fichier DATABASE.BIN change de contenu à chaque montage de la carte (fichier de session caméra). Son quick_hash est différent à chaque scan.
- **Solution proposée:** Ajouter `DATABASE.BIN` à la liste IGNORED_PREFIXES dans card_scanner.py
- **Fichier concerné:** Agent `card_scanner.py` - liste des fichiers ignorés
- **Testé Rémi:** ✅ Reproduit 3 fois
- **Corrigé:** ❌

---

## Bugs Importants (fonctionnalité dégradée)

### BUG-002: Fichiers total affiche '—' pendant transfert (CONFIRMÉ)
- **Statut:** 🟠 Important
- **Signalé par:** Rémi
- **Description:** Pendant le transfert macOS, "Fichiers: 5 / —" au lieu de "Fichiers: 5 / 15"
- **Précision session 20h:**
  - Agent macOS : total_files souvent manquant
  - Agent web : total_files présent mais transferred_size manquant
  - Comportement incohérent entre les deux agents
- **Comportement attendu:** Afficher le nombre total de fichiers dès le début
- **Fichier concerné:** API + Agents (les deux envoient des données différentes)
- **Testé Rémi:** ✅ Reproduit
- **Corrigé:** ❌

---

### BUG-009: Taille transférée disparaît lors de la mise en pause
- **Statut:** 🟠 Important
- **Signalé par:** Rémi (session 20h)
- **Description:**
  1. Transfert en cours : "Taille: 2.4 Go / 75.2 Go, Fichiers: 5 / —"
  2. Mise en pause
  3. Après pause : "Taille: — / 75.2 Go, Fichiers: — / —"
  4. Reprise : les valeurs reviennent mais taille transférée "bloquée longtemps à 35.0 Go"
- **Cause probable:** L'agent envoie des updates avec transferred_size=0 ou null pendant la pause
- **Fichier concerné:** Agent `worker.py` - gestion des updates pendant pause
- **Testé Rémi:** ✅ Reproduit
- **Corrigé:** ❌

---

### BUG-010: Agent Web - Mise en pause très lente
- **Statut:** 🟠 Important
- **Signalé par:** Rémi (session 20h)
- **Description:**
  1. Clic sur Pause pendant transfert Agent Web
  2. Statut "Mise en pause..." (jaune clignotant)
  3. Le transfert CONTINUE pendant un long moment
  4. La pause finit par être effective après plusieurs secondes/minutes
- **Cause probable:** L'agent web ne vérifie le statut qu'entre les chunks, et les gros fichiers = longs chunks
- **Fichier concerné:** PWA `app.js` - vérification plus fréquente du statut pendant upload
- **Testé Rémi:** ✅ Reproduit
- **Corrigé:** ❌

---

### BUG-011: Incohérence affichage taille/fichiers entre cartes
- **Statut:** 🟠 Important
- **Signalé par:** Rémi (session 20h)
- **Description:** Deux transferts en parallèle (~30% chacun) :
  - Carte DJI : "Taille: — / 245.8 Go, Fichiers: — / —"
  - Carte SD_Card : "Taille: 13.8 Go / 132.2 Go, Fichiers: 9 / —"
- **Cause probable:** Différence dans la structure des cartes ou timing des updates rsync
- **Fichier concerné:** Agent `worker.py` - parsing rsync progress
- **Testé Rémi:** ✅ Observé
- **Corrigé:** ❌

---

### BUG-006: Statut change en RESUME_AVAILABLE au lieu de rester FAILED (CONFIRMÉ)
- **Statut:** 🟠 Important
- **Signalé par:** Rémi
- **Description:** Quand carte réinsérée, le statut passe de FAILED à "Échec (carte dispo)"
- **Précision session 20h:** Le comportement observé EST le comportement legacy (RESUME_AVAILABLE). Le badge affiche "Échec (carte dispo)" ce qui est notre rétrocompatibilité.
- **Note:** Le dashboard React gère bien le statut legacy, mais l'API continue de changer le statut au lieu d'utiliser le flag.
- **Fichier concerné:** API `/Volumes/O-GMIT_Server/api/src/routes/cards.py`
- **Testé Rémi:** ✅ Confirmé
- **Corrigé:** ❌ (côté API)

---

## Bugs Mineurs (cosmétiques ou edge cases)

### BUG-012: Flash "État invalide" lors création de tâche
- **Statut:** 🟡 Mineur
- **Signalé par:** Rémi (session 20h)
- **Description:** Brièvement, le badge affiche "⚠️ État invalide" avant de passer à "En cours"
- **Cause probable:** L'agent crée le job avec un statut temporaire (PRESCAN_NEW ou similaire) avant que l'API ne le corrige
- **Fichier concerné:** Agent ou API - statut initial du job
- **Testé Rémi:** ✅ Observé
- **Corrigé:** ❌

---

### BUG-001: Champ date texte au lieu de calendrier dans EditMetadataDialog
- **Statut:** 🟡 Mineur
- **Signalé par:** Rémi
- **Description:** Le champ date affiche le format mais pas de calendrier cliquable
- **Fichier concerné:** `EditMetadataDialog.tsx`
- **Testé Rémi:** ❌
- **Corrigé:** ❌

---

### BUG-003: Taille transférée non recalculée après re-vérification
- **Statut:** 🟡 Mineur
- **Signalé par:** Rémi
- **Description:** Après REVERIFY, la taille transférée affiche l'ancienne valeur
- **Fichier concerné:** API `jobs_verify.py`
- **Testé Rémi:** ❌ (pas testé cette session)
- **Corrigé:** ❌

---

## Bugs Corrigés

### BUG-007: "Nouvelle copie" se transforme immédiatement en erreur
- **Statut:** ✅ Corrigé (v10.19.5)
- **Description:** Quand on clique sur "Nouvelle copie" depuis ResumeDialog, le nouveau job passait immédiatement en RESUME_AVAILABLE au lieu de démarrer le transfert
- **Cause racine:** Le `handleNewCopy` de `ResumeDialog.tsx` n'envoyait pas `prescan_validated: true`, donc l'agent refaisait l'identification et trouvait le job FAILED existant
- **Correction:** Ajout de `prescan_validated: true` dans l'appel à `createJob()` de `ResumeDialog.tsx`
- **Fichier modifié:** `/Volumes/O-GMIT_Server/ui-react/src/components/dialogs/ResumeDialog.tsx`
- **Test:** Job créé avec `prescan_validated: true` → statut = `PRESCAN_NEW` → worker skip l'identification
- **Testé:** ✅ Test unitaire API réussi

---

### BUG-005: Bouton "Réessayer" sur job FAILED
- **Statut:** ✅ Corrigé (v10.19.4)
- **Description:** Le bouton [Réessayer] apparaissait sur les jobs en erreur
- **Correction:** Suppression du bouton dans JobCard.tsx (nettoyage v10.19.4)
- **Testé Rémi:** ✅ Session 20h - Confirmé corrigé (seul bouton [Archiver] visible)

---

## Bugs Obsolètes / Non Reproductibles

### BUG-004: Delta mode non détecté malgré fichiers existants
- **Statut:** ⚪ À re-tester
- **Description originale:** Carte modifiée non reconnue comme DELTA
- **Note session 20h:** Le DELTA fonctionne (trop bien même - voir BUG-008). À re-tester avec une vraie modification de carte.

---

## Analyse des Priorités

### À corriger EN PREMIER (bloque l'utilisation normale) :
1. ~~**BUG-007** : "Nouvelle copie" ne fonctionne pas → empêche de recommencer un transfert~~ ✅ Corrigé v10.19.5
2. **BUG-008** : DATABASE.BIN → pollution de tous les transferts Sony

### À corriger ENSUITE (dégradation UX) :
3. **BUG-002/009/011** : Affichage taille/fichiers incohérent
4. **BUG-006** : Statut RESUME_AVAILABLE (côté API)
5. **BUG-010** : Pause lente Agent Web

### Peut attendre :
6. **BUG-012** : Flash "État invalide"
7. **BUG-001** : Calendrier EditMetadata
8. **BUG-003** : Taille après REVERIFY

---

## Tests Réussis (Comportements Validés)

| Fonctionnalité | Résultat |
|----------------|----------|
| Bouton [Réessayer] supprimé sur FAILED | ✅ OK |
| Message "Carte détectée" sur job en erreur | ✅ OK |
| Bouton [Reprendre] depuis zone d'import | ✅ OK |
| Bouton [Annuler] dans dialog RESUME | ✅ OK |
| Création job DELTA (nouveaux uniquement) | ✅ OK |
| Nouvelle copie complète (bouton) | ✅ OK (v10.19.5) |
| Rétrocompatibilité statuts legacy | ✅ OK |
| Arrachage carte → FAILED | ✅ OK |
| Annulation utilisateur → CANCELLED | ✅ OK |

---

## Historique

| Date | Bug | Action |
|------|-----|--------|
| 2025-12-02 | BUG-001 à 007 | Créés |
| 2025-12-02 20h | BUG-005 | ✅ Corrigé (v10.19.4) |
| 2025-12-02 20h | BUG-008 à 012 | Créés (session tests) |
| 2025-12-02 20h | BUG-002, 006, 007 | Confirmés/précisés |
| 2025-12-02 20h | BUG-004 | Reclassé "à re-tester" |
| 2025-12-02 22h | BUG-007 | ✅ Corrigé (v10.19.5) - prescan_validated manquant dans ResumeDialog |
