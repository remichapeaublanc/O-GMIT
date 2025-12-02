# Suivi des Bugs - Dashboard React O-GMIT
**Créé le:** 2025-12-02
**Dernière mise à jour:** 2025-12-02

---

## Bugs Actifs

### BUG-001: Champ date texte au lieu de calendrier dans EditMetadataDialog
- **Statut:** 🔴 À corriger
- **Signalé par:** Rémi
- **Description:** Lors de la modification de métadonnées d'une tâche en succès, le champ date affiche le format (jj/mm/aaaa) mais pas de calendrier cliquable quand on clique dessus.
- **Précision:** Le code a bien `type="date"` mais le calendrier natif ne s'affiche pas. Possible problème CSS ou navigateur.
- **Comportement attendu:** Sélecteur de date (calendrier) comme dans CreateJobForm
- **Fichier concerné:** `/Volumes/O-GMIT_Server/ui-react/src/components/dialogs/EditMetadataDialog.tsx`
- **Testé Claude:** ❌
- **Testé Rémi:** ❌
- **Corrigé:** ❌

---

### BUG-002: Fichiers total affiche '—' pendant transfert
- **Statut:** 🔴 À corriger
- **Signalé par:** Rémi
- **Description:** Pendant le transfert, l'affichage montre "Fichiers: 5 / —" au lieu de "Fichiers: 5 / 5". Le bon nombre apparaît seulement une fois la tâche terminée.
- **Comportement attendu:** Afficher le nombre total de fichiers dès le début du transfert
- **Fichier concerné:** `/Volumes/O-GMIT_Server/ui-react/src/components/JobCard.tsx`
- **Testé Claude:** ❌
- **Testé Rémi:** ❌
- **Corrigé:** ❌

---

### BUG-003: Taille transférée non recalculée après re-vérification
- **Statut:** 🔴 À corriger
- **Signalé par:** Rémi
- **Description:** Après une corruption volontaire puis re-vérification réussie, la taille transférée affiche l'ancienne valeur (72.8 Go / 73.4 Go) au lieu de la vraie taille sur le serveur.
- **Comportement attendu:** Recalculer et afficher la taille réelle après REVERIFY
- **Fichier concerné:** API `/Volumes/O-GMIT_Server/api/src/routes/jobs_verify.py` + JobCard.tsx
- **Testé Claude:** ❌
- **Testé Rémi:** ❌
- **Corrigé:** ❌

---

### BUG-004: Delta mode non détecté malgré fichiers existants
- **Statut:** 🔴 À corriger
- **Signalé par:** Rémi
- **Description:** Carte modifiée (1 fichier supprimé, 1 nouveau ajouté) n'est pas reconnue comme DELTA. Le dashboard propose une nouvelle copie complète au lieu de reconnaître les fichiers existants via quick_hash.
- **Précision Rémi:** La carte a une signature différente (normale car modifiée), MAIS plusieurs fichiers sont identiques à des fichiers déjà sauvegardés. Ces fichiers devraient être trouvés dans la base de données par leur quick_hash et déclencher DELTA mode.
- **Comportement attendu:** Comparer fichier par fichier via quick_hash (indépendamment de l'anchor_hash), et proposer DELTA si >1% de fichiers existants trouvés.
- **Fichier concerné:** API `/Volumes/O-GMIT_Server/api/src/card_identity.py` - la logique doit chercher les fichiers par quick_hash dans TOUTE la base, pas seulement par anchor.
- **Testé Claude:** ❌
- **Testé Rémi:** ❌
- **Corrigé:** ❌

---

### BUG-005: Bouton "Réessayer" sur job FAILED carte arrachée
- **Statut:** 🔴 À corriger
- **Signalé par:** Rémi
- **Description:** Job en échec "Carte éjectée pendant le transfert" affiche un bouton "Réessayer" alors qu'il ne devrait pas. Les actions doivent venir de la zone d'import, pas des boutons sur la tâche (sauf CORRUPTED).
- **Comportement attendu:** Pas de bouton Réessayer sur les jobs FAILED/CANCELLED/TRANSFER_ERROR. Seul CORRUPTED garde le bouton "Re-vérifier".
- **Fichier concerné:** `/Volumes/O-GMIT_Server/ui-react/src/components/JobCard.tsx`
- **Testé Claude:** ❌
- **Testé Rémi:** ❌
- **Corrigé:** ❌

---

### BUG-006: Statut change en RESUME_AVAILABLE au lieu de rester FAILED
- **Statut:** 🔴 À corriger
- **Signalé par:** Rémi
- **Description:** Quand la carte est réinsérée, le statut passe de FAILED à RESUME_AVAILABLE. Le statut devrait RESTER en FAILED avec juste un message indiquant qu'une reprise est possible depuis la zone d'import.
- **Règle confirmée par Rémi:**
  1. Un job en erreur (FAILED, CANCELLED, TRANSFER_ERROR) **NE CHANGE JAMAIS de statut** automatiquement
  2. Quand carte réinsérée → ajouter `source_card_available: true` MAIS garder le statut d'erreur
  3. Afficher message dans JobCard : "Carte détectée - reprise possible depuis zone d'import"
  4. Retirer bouton "Réessayer" sur FAILED (sauf CORRUPTED qui garde "Re-vérifier")
  5. CORRUPTED est un cas spécial : permet l'action directe car c'est une vérification, pas un transfert
- **Fichier concerné:** API `/Volumes/O-GMIT_Server/api/src/routes/cards.py` (ne plus changer statut) + JobCard.tsx (affichage message)
- **Testé Claude:** ❌
- **Testé Rémi:** ❌
- **Corrigé:** ❌

---

### BUG-007: "Nouvelle copie" se transforme en RESUME_AVAILABLE + ancienne tâche reste "dispo"
- **Statut:** 🔴 À corriger (CRITIQUE)
- **Signalé par:** Rémi
- **Description:**
  1. Après un transfert annulé, le statut passe en RESUME_AVAILABLE (même bug que BUG-006)
  2. En cliquant "Nouvelle copie" depuis la zone d'import, la nouvelle tâche se transforme très vite en RESUME_AVAILABLE au lieu de faire une copie complète
  3. L'ancienne tâche annulée reste aussi en RESUME_AVAILABLE alors que la carte est utilisée par la nouvelle
- **Comportement attendu (confirmé Rémi):**
  - "Nouvelle copie" doit créer un NOUVEAU job indépendant avec copie complète
  - L'ancien job garde son statut d'erreur (CANCELLED)
  - L'ancien job est archivé automatiquement SI ET SEULEMENT SI la nouvelle copie se termine en SUCCÈS
  - Cela libère l'espace visuel tout en gardant une trace que l'erreur n'a pas été "corrigée" mais "remplacée"
- **Fichier concerné:** API création job + logique agent + API vérification (archivage conditionnel)
- **Testé Claude:** ❌
- **Testé Rémi:** ❌
- **Corrigé:** ❌

---

## Bugs Corrigés

(Aucun pour l'instant)

---

## Historique

| Date | Bug | Action |
|------|-----|--------|
| 2025-12-02 | BUG-001 | Créé |
| 2025-12-02 | BUG-002 | Créé |
