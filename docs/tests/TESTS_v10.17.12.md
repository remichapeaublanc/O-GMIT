# Plan de Tests O-GMIT v10.17.12

**Date de création:** 2025-11-30
**Dernière mise à jour:** 2025-12-01
**Objectif:** Vérifier que tous les cas de figure sont correctement gérés avec les dialogs de confirmation AVANT création de job.

---

## Statut des Tests

| Catégorie | Passés | Échoués | Non testés |
|-----------|--------|---------|------------|
| Préliminaires (P) | 3/3 | 0 | 0 |
| NEW (N) | 1/4 | 1 | 2 |
| RESUME (R) | 0/7 | 0 | 7 |
| DUPLICATE (D) | 0/5 | 0 | 5 |
| DELTA (DE) | 0/7 | 0 | 7 |
| HYBRIDE (H) | 0/2 | 0 | 2 |
| SÉCURITÉ (S) | 0/4 | 0 | 4 |
| PROJET (PJ) | 0/3 | 0 | 3 |
| TIMING (T) | 0/3 | 0 | 3 |
| UI (UI) | 0/4 | 0 | 4 |

---

## TESTS PRÉLIMINAIRES

### P1 - Serveur API démarre sans erreur
- **Étapes:** `docker-compose up`
- **Résultat attendu:** Logs sans erreur, API répond sur `/api/health`
- **Statut:** ✅ PASSÉ (2025-11-30)
- **Notes:** -

### P2 - Dashboard accessible
- **Étapes:** Ouvrir Dashboard Streamlit
- **Résultat attendu:** Page de login, puis dashboard après auth
- **Statut:** ✅ PASSÉ (2025-11-30)
- **Notes:** -

### P3 - Agent macOS connecté
- **Étapes:** Lancer l'agent
- **Résultat attendu:** Heartbeat visible dans Dashboard (sidebar)
- **Statut:** ✅ PASSÉ (2025-11-30)
- **Notes:** -

---

## TESTS CAS "NEW" (Nouvelle carte)

### N1 - Carte vierge/formatée
- **Étapes:**
  1. Insérer carte vide ou formatée
  2. Dashboard affiche le disque
  3. Remplir métadonnées + "Lancer"
- **Résultat attendu:** Job créé directement (pas de dialog), status PENDING puis RUNNING
- **Statut:** ✅ PASSÉ (2025-11-30)
- **Notes:** -

### N2 - Carte avec fichiers jamais vus
- **Étapes:**
  1. Insérer carte avec fichiers nouveaux
  2. "Lancer la sauvegarde"
- **Résultat attendu:** Job créé directement, transfert complet
- **Statut:** ⚠️ PARTIEL (2025-11-30)
- **Notes:**
  - Carte avec quelques fichiers dont 1 en commun par erreur → détectée comme DELTA (correct)
  - **BUG:** L'interface Dashboard a créé le job AVANT d'afficher le dialog de choix
  - Le dialog s'est affiché DANS le job créé au lieu de la zone d'importation
  - **Action requise:** Corriger pour que le dialog s'affiche AVANT création du job
  - Carte réellement neuve (0 fichiers en commun) → correctement détectée comme NEW ✅

### N3 - Transfert complet jusqu'à VERIFIED_OK
- **Étapes:** Suite de N2
- **Résultat attendu:** Status passe: PENDING → RUNNING → VERIFYING_SERVER → VERIFIED_OK
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### N4 - Fichiers enregistrés en base
- **Étapes:** Après N3, vérifier SQLite
- **Résultat attendu:** `SELECT COUNT(*) FROM files` = nombre de fichiers transférés
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## TESTS CAS "RESUME" (Reprise après échec)

### R1 - Interruption transfert
- **Étapes:**
  1. Lancer transfert (carte avec gros fichiers)
  2. Éjecter carte pendant transfert
- **Résultat attendu:** Job passe en FAILED ou TRANSFER_ERROR
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### R2 - Dialog RESUME affiché
- **Étapes:**
  1. Réinsérer la même carte
  2. Cliquer "Lancer la sauvegarde"
- **Résultat attendu:** Dialog avec : "Transfert précédent interrompu" + Boutons: Annuler / Nouvelle copie / Reprendre
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### R3 - Bouton "Annuler"
- **Étapes:** Cliquer "Annuler"
- **Résultat attendu:** Dialog fermé, pas de job créé
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### R4 - Bouton "Reprendre"
- **Étapes:** Cliquer "Reprendre"
- **Résultat attendu:** Job existant passe en RUNNING, reprend où il en était
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### R5 - Bouton "Nouvelle copie"
- **Étapes:** Cliquer "Nouvelle copie"
- **Résultat attendu:** Nouveau job créé avec nouvelles métadonnées, ancien reste FAILED
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### R6 - Progression conservée
- **Étapes:** Après R4, vérifier progression
- **Résultat attendu:** Barre de progression ne repart pas à 0%
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### R7 - Vérification après reprise
- **Étapes:** Attendre fin transfert
- **Résultat attendu:** VERIFIED_OK (vérifie tous les fichiers)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## TESTS CAS "DUPLICATE" (Carte déjà copiée)

### D1 - Carte identique réinsérée
- **Étapes:**
  1. Après un transfert VERIFIED_OK
  2. Éjecter puis réinsérer la même carte
  3. "Lancer la sauvegarde"
- **Résultat attendu:** Dialog DUPLICATE avec métadonnées du job original
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### D2 - Infos job original affichées
- **Étapes:** Vérifier le dialog
- **Résultat attendu:** Projet, Cadreur, Date, Chemin du job original visibles
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### D3 - Bouton "Annuler"
- **Étapes:** Cliquer "Annuler"
- **Résultat attendu:** Dialog fermé, pas de job créé
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### D4 - Bouton "Nouvelle copie"
- **Étapes:** Cliquer "Nouvelle copie"
- **Résultat attendu:** Nouveau job créé avec nouvelles métadonnées saisies
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### D5 - Nouvelle copie avec date différente
- **Étapes:** Saisir une date différente, puis "Nouvelle copie"
- **Résultat attendu:** Dossier de destination différent (contient nouvelle date)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## TESTS CAS "DELTA" (Nouveaux fichiers sur carte existante)

### DE1 - Ajout fichiers après succès
- **Étapes:**
  1. Après transfert VERIFIED_OK
  2. Éjecter carte
  3. Ajouter 2-3 nouveaux fichiers sur la carte
  4. Réinsérer
  5. "Lancer la sauvegarde"
- **Résultat attendu:** Dialog DELTA affiché
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### DE2 - Compteurs corrects
- **Étapes:** Vérifier le dialog
- **Résultat attendu:** "Fichiers déjà sauvegardés: X ✓" / "Nouveaux fichiers: Y" / "Total sur la carte: X+Y"
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### DE3 - Bouton "Annuler"
- **Étapes:** Cliquer "Annuler"
- **Résultat attendu:** Dialog fermé, pas de job créé
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### DE4 - Bouton "Tout copier"
- **Étapes:** Cliquer "Tout copier"
- **Résultat attendu:** Nouveau job créé, copie TOUS les fichiers (même ceux déjà copiés)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### DE5 - Bouton "Nouveaux uniquement"
- **Étapes:** Cliquer "Nouveaux uniquement"
- **Résultat attendu:** Nouveau job créé avec status DELTA, copie seulement les nouveaux
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### DE6 - Vérification DELTA
- **Étapes:** Après DE5, attendre VERIFIED_OK
- **Résultat attendu:** Vérification porte uniquement sur les nouveaux fichiers
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### DE7 - Dossier destination DELTA
- **Étapes:** Vérifier sur NAS
- **Résultat attendu:** Nouveau dossier avec nouvelles métadonnées (date, etc.)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## TESTS CAS "HYBRIDE" (Carte FAILED + nouveaux fichiers)

### H1 - Carte FAILED + ajout fichiers
- **Étapes:**
  1. Interrompre un transfert (carte éjectée)
  2. Ajouter fichiers sur la carte
  3. Réinsérer
- **Résultat attendu:** Détecté comme **NEW** (signature changée)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### H2 - Création job normal
- **Étapes:** "Lancer la sauvegarde"
- **Résultat attendu:** Pas de dialog RESUME (signature différente), job créé directement
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## TESTS DE SÉCURITÉ

### S1 - Fichiers FAILED non en base
- **Étapes:**
  1. Interrompre transfert
  2. Vérifier SQLite
- **Résultat attendu:** `SELECT * FROM files WHERE card_id LIKE '%job_failed%'` = 0 résultats
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### S2 - Signature stockée pour FAILED
- **Étapes:** Vérifier tasks.json
- **Résultat attendu:** Job FAILED contient bien `"signature": "..."`
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### S3 - Éjection après VERIFIED_OK
- **Étapes:**
  1. Attendre VERIFIED_OK
  2. Éjecter carte
- **Résultat attendu:** Job reste VERIFIED_OK (ou passe EJECTED), PAS de retour à FAILED
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### S4 - Projet différent = NEW
- **Étapes:**
  1. Copier carte sur Projet A
  2. Changer config pour Projet B
  3. Réinsérer même carte
- **Résultat attendu:** Détecté comme NEW (pas DUPLICATE) car projet différent
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## TESTS FILTRE PAR PROJET

### PJ1 - DELTA filtré par projet
- **Étapes:**
  1. Copier fichiers sur Projet A
  2. Créer carte avec mêmes fichiers + nouveaux
  3. Configurer Projet B
  4. Scanner carte
- **Résultat attendu:** Tous les fichiers = NEW (pas de DELTA cross-projet)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### PJ2 - DUPLICATE même projet
- **Étapes:** Même carte, même projet
- **Résultat attendu:** Détecté DUPLICATE
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### PJ3 - DUPLICATE projet différent
- **Étapes:** Même carte, projet différent
- **Résultat attendu:** Détecté via anchor (comportement acceptable car contenu identique)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## TESTS DE TIMING / RACE CONDITIONS

### T1 - Pas de re-scan pendant transfert
- **Étapes:**
  1. Lancer transfert
  2. Attendre 10s
  3. Vérifier logs agent
- **Résultat attendu:** Pas de nouveau scan (carte dans `_scanned_cards`)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### T2 - Scan unique par insertion
- **Étapes:**
  1. Insérer carte
  2. Attendre 30s sans action
- **Résultat attendu:** Un seul appel à `/api/cards/identify` dans les logs
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### T3 - Cache nettoyé à l'éjection
- **Étapes:**
  1. Éjecter carte
  2. Réinsérer
- **Résultat attendu:** Nouveau scan effectué (cache nettoyé)
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## TESTS UI / DIALOGS

### UI1 - Dialog RESUME visible
- **Étapes:** Déclencher cas RESUME
- **Résultat attendu:** Dialog s'affiche DANS LA ZONE D'IMPORTATION, boutons fonctionnels
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### UI2 - Dialog DUPLICATE visible
- **Étapes:** Déclencher cas DUPLICATE
- **Résultat attendu:** Dialog s'affiche avec infos job original
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### UI3 - Dialog DELTA visible
- **Étapes:** Déclencher cas DELTA
- **Résultat attendu:** Dialog s'affiche avec compteurs corrects
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

### UI4 - Métadonnées éditables
- **Étapes:** Dans chaque dialog
- **Résultat attendu:** Cadreur/Caméra/Date modifiables avant action
- **Statut:** ⏳ NON TESTÉ
- **Notes:** -

---

## BUGS IDENTIFIÉS

### BUG-001 : Dialog DELTA affiché APRÈS création de job
- **Découvert lors de:** Test N2 (2025-11-30)
- **Description:** Quand une carte DELTA est détectée, le Dashboard crée d'abord le job puis affiche le dialog de choix dans le job créé. Le comportement attendu est d'afficher le dialog AVANT de créer le job, dans la zone d'importation.
- **Fichier concerné:** `/Volumes/O-GMIT_Server/ui/src/main.py`
- **Statut:** ✅ CORRIGÉ (v10.17.10)
- **Priorité:** HAUTE
- **Solution:** Nouveau statut `PRESCAN_NEW` qui skip la re-identification dans le worker

---

## PROCÉDURE DE TEST RECOMMANDÉE

### Matériel nécessaire :
- 2 cartes SD/CF (ou clés USB) de test
- Quelques fichiers vidéo de test (1 gros >100MB + plusieurs petits)

### Ordre d'exécution suggéré :

1. **P1-P3** : Vérifier environnement OK
2. **N1-N4** : Cas nominal NEW (base de référence)
3. **D1-D5** : Cas DUPLICATE (réinsertion même carte)
4. **DE1-DE7** : Cas DELTA (ajout fichiers)
5. **R1-R7** : Cas RESUME (interruption/reprise)
6. **H1-H2** : Cas hybride
7. **S1-S4** : Tests sécurité
8. **T1-T3** : Tests timing

---

## Historique

| Date | Testeur | Tests effectués | Résultat |
|------|---------|-----------------|----------|
| 2025-11-30 | Rémi | P1-P3, N1, N2 | 4 passés, 1 partiel (BUG-001) |
| 2025-12-01 | Rémi | Tests ETA Session 3/4 | BUG-001 corrigé, ETA amélioré |

## Voir aussi

- `docs/TESTS_ETA_2025-12-01.md` - Tests détaillés de l'algorithme ETA
