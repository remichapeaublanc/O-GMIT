# Roadmap des Fonctionnalités O-GMIT

**Date de création**: 28 novembre 2025
**Dernière mise à jour**: 5 décembre 2025
**Version actuelle**: v11.5.4

Ce document liste les fonctionnalités à développer ou améliorer, classées par priorité.

---

## À Faire

### Optimisations Communication (POST-PRODUCTION)

> **Référence technique**: Voir `docs/architecture/ARCHITECTURE_COMMUNICATION_ET_CHARGE.md`

#### OPT-01 - Fusionner sync et heartbeat PWA
**Priorité**: P2 (post-production)
**Effort**: 2-4h
**Gain**: -32% requêtes PWA
**Composants**: PWA (commands.js), API

**Description**: Actuellement la PWA envoie 2 requêtes distinctes toutes les 5 secondes :
1. `syncStatusToServer()` → POST `/api/uploads/{id}/update-status` (métriques)
2. `sendPwaHeartbeat()` → POST `/api/pwa/heartbeat` (présence)

Ces deux appels peuvent être fusionnés en un seul endpoint `/api/pwa/sync` qui accepte à la fois les métriques et la présence.

**Fichiers à modifier**:
- `pwa/js/commands.js` lignes 31-60 et 335-461
- `api/src/routes/uploads.py` ou nouveau fichier routes/pwa.py

---

#### OPT-02 - Activer SSE pour Agent macOS
**Priorité**: P3 (amélioration future)
**Effort**: 4-8h
**Gain**: Latence commandes instantanée (<100ms vs 2s actuel)
**Composants**: Agent macOS (main.py)

**Description**: Le fichier `agent/src/modules/sse_client.py` implémente un client SSE complet mais il n'est pas utilisé. L'activer permettrait de recevoir les commandes PAUSE/CANCEL/RESUME instantanément au lieu d'attendre le prochain poll.

**Fichiers à modifier**:
- `agent/src/main.py` (importer et initialiser sse_client)
- `agent/src/modules/poller.py` (réduire polling 2s → 10s)

---

#### OPT-03 - Polling adaptatif dynamique PWA
**Priorité**: P4 (nice to have)
**Effort**: 1-2h
**Gain**: Meilleure réactivité si SSE tombe
**Composants**: PWA (commands.js)

**Description**: L'intervalle du polling PWA est fixé au démarrage et ne change pas si SSE se connecte/déconnecte pendant l'upload. Rendre cet intervalle dynamique.

---

#### OPT-04 - Compression gzip pour /api/state
**Priorité**: P4 (nice to have)
**Effort**: 0.5h
**Gain**: -70% bande passante pour gros états
**Composants**: API (main.py)

**Description**: Activer le middleware GZip de FastAPI pour compresser automatiquement les réponses volumineuses.

---


### Dashboard - Interface

#### D01 - Sidebar repliable
**Priorité**: Moyenne
**Composants**: Dashboard React

**Description**: Rendre la sidebar de gauche repliable dans le dashboard pour gagner de l'espace sur petits écrans.

---

#### D02 - Afficher les dashboards connectés
**Priorité**: Basse
**Composants**: Dashboard, API

**Description**: Voir le nombre de dashboards en cours, avec les noms des tokens connectés.

---

#### D03 - Bouton d'éjection carte
**Priorité**: Moyenne
**Composants**: Dashboard React

**Description**: Ajouter un bouton d'éjection à côté de la liste de cartes dans la zone d'import.

---

### Dashboard - Zone Historique

#### H01 - Menus de filtrage historique
**Priorité**: Moyenne
**Composants**: Dashboard React

**Description**: Dans la zone historique, mettre des menus pour trier et afficher certaines tâches (par statut, par date, par cadreur, etc.).

---

#### H02 - Statistiques du jour
**Priorité**: Moyenne
**Composants**: Dashboard React

**Description**: Dans la zone historique par jours, afficher les statistiques du jour (nombre de transferts, volume total, etc.).

---

#### H03 - Zone repliable par jour
**Priorité**: Moyenne
**Composants**: Dashboard React

**Description**: Dans la zone historique, faire une zone repliable par jour pour une meilleure lisibilité.

---

#### H04 - Empêcher archivage tâches en cours
**Priorité**: Haute
**Composants**: Dashboard React, API

**Description**: Empêcher de mettre des tâches en cours dans l'historique, même après minuit. Une tâche en cours doit rester visible jusqu'à sa complétion.

---

### Dashboard - Dates

#### DATE01 - Saisie date manuelle
**Priorité**: Moyenne
**Composants**: Dashboard React

**Description**: Comportement de la date étrange, avec possibilité de rentrer une date aberrante au clavier. Améliorer la validation.

---

#### DATE02 - Fuseau horaire date de demain
**Priorité**: Haute
**Composants**: Dashboard React

**Description**: Erreur sur le fuseau horaire : la date de demain apparaît comme impossible à sélectionner dans certains cas.

---

### Dashboard - Bugs à corriger

#### BUG01 - Suppression tâche archivée échouée
**Priorité**: Haute
**Composants**: Dashboard React, API

**Description**: Lorsqu'une tâche en échec est archivée, si on clique de nouveau sur la corbeille, elle n'est pas supprimée de l'interface, comme le message le dit pourtant.

---

### Agent macOS - Rsync

#### RSYNC01 - Relecture carte après reprise
**Priorité**: Haute
**Composants**: Agent (worker.py)

**Description**: Vérifier pourquoi rsync en cas de reprise après arrachage, relit une énorme quantité de la carte (rsync ou l'agent macOS). Optimiser le comportement.

---

#### RSYNC02 - Compteur fichiers/taille transférés
**Priorité**: Moyenne
**Composants**: Agent (worker.py), Dashboard

**Description**: Essayer de régler le problème du compte des fichiers et taille déjà transférés. Les compteurs ne reflètent pas toujours la réalité.

**Note**: Partiellement corrigé en v11.0.0 (total_files envoyé au démarrage).

---

#### RSYNC03 - Pause et reprise sur erreur
**Priorité**: Moyenne
**Composants**: Agent (worker.py)

**Description**: Vérifier précisément comment fonctionne rsync avec sa pause et reprise sur erreur (fichiers temporaires parfois, et fichiers finaux parfois). Documenter le comportement.

---

#### F07 - Vérification reprise/réparation rsync
**Priorité**: Haute
**Composants**: Agent (worker.py)

**Description**: Vérifier et améliorer le mécanisme de reprise et réparation des cartes via rsync.

**Points à vérifier**:
1. Mode `--inplace --size-only` fonctionne correctement en reprise
2. Les fichiers partiels sont bien détectés et complétés
3. Le hash de vérification est recalculé après reprise
4. Le workflow RESUME fonctionne correctement

**Tests à effectuer**:
- [ ] Interrompre un transfert à 50%, reprendre
- [ ] Éjecter la carte pendant transfert, réinsérer, reprendre
- [ ] Simuler une corruption réseau, vérifier intégrité finale

---

### Sécurité

#### SEC01 - Vérifier droits utilisateurs
**Priorité**: Moyenne
**Composants**: API, tokens.yaml

**Description**: Vérifier les droits utilisateurs et s'assurer que les permissions sont correctement appliquées pour chaque token.

---

### Affichage vitesses

#### F02 - Affichage vitesses optimisé
**Priorité**: Moyenne
**Composants**: Dashboard, PWA

**Description**: Afficher le total des transferts en Mo/s et les vitesses individuelles en Mb/s, avec un nombre de décimales adapté à la vitesse détectée.

**Règles proposées**:
| Vitesse | Affichage |
|---------|-----------|
| < 1 Mo/s | `0.XX Mo/s` (2 décimales) |
| 1-10 Mo/s | `X.X Mo/s` (1 décimale) |
| 10-100 Mo/s | `XX Mo/s` (0 décimale) |
| > 100 Mo/s | `XXX Mo/s` (0 décimale) |

**Conversion**: 1 Mo/s = 8 Mb/s

---

### Internationalisation

#### F03 - Interface multilangue
**Priorité**: Basse (post-beta)
**Composants**: PWA, Dashboard

**Description**: Rendre l'interface, les logs et les messages d'erreur disponibles en plusieurs langues via un fichier de langue.

**Structure proposée**:
```
config/
  i18n/
    fr.yaml
    en.yaml
```

**Langues prévues**:
- Français (défaut)
- Anglais

---

### Double interface

#### F04 - Double interface officiels/invités
**Priorité**: Moyenne
**Composants**: PWA, API, tokens.yaml

**Description**: Proposer deux interfaces distinctes :
- **Officiels** (cadreurs équipe) : accès complet avec token personnel
- **Invités** : interface simplifiée avec token générique ou mot de passe journalier

**Options d'implémentation**:
1. Token invité activable dans `tokens.yaml` (déjà partiellement implémenté)
2. Mot de passe journalier généré automatiquement
3. QR code à scanner pour accès invité

**Différences UI invité**:
- Pas de choix de projet (forcé)
- Pas de choix de date (aujourd'hui)
- Liste cadreurs/caméras réduite
- Pas d'historique

---

### Gestion des erreurs

#### F06 - Meilleure gestion des erreurs
**Priorité**: Haute
**Composants**: PWA, Dashboard, Agent

**Description**: Améliorer les messages d'erreur pour qu'ils soient plus explicites et proposent des actions.

**Exemples à améliorer**:

| Erreur actuelle | Erreur améliorée |
|-----------------|------------------|
| "Erreur réseau" | "Connexion perdue avec le serveur. Nouvelle tentative dans 5s..." |
| "Échec transfert" | "Le transfert a échoué : carte éjectée. Réinsérez la carte pour reprendre." |
| "Erreur 500" | "Le serveur a rencontré un problème. Contactez l'administrateur si le problème persiste." |

**Actions proposées**:
- Bouton "Réessayer" quand applicable
- Lien vers documentation/aide
- Code erreur pour le support (ex: `ERR-NET-001`)

---

## Terminé

### v11.0.0 (3 décembre 2025)

#### Calcul chemin destination côté serveur ✅
**Description**: Le serveur calcule maintenant `final_path` avec incrément automatique, conformément à "Le Serveur décide, l'Agent obéit".

#### Correction double message CANCELLED ✅
**Description**: Les jobs CANCELLED n'affichent plus deux messages contradictoires.

#### Nettoyage flag source_card_available ✅
**Description**: Quand un nouveau job est créé, les anciens jobs pour la même carte n'affichent plus "Carte détectée".

#### Persistence total_files/total_size ✅
**Description**: L'agent envoie maintenant `total_files` et `total_size` au démarrage du transfert pour affichage correct.

---

### v10.18.2 (2 décembre 2025)

#### Workflow REVERIFY complet ✅
**Description**: Re-vérification avec manifest frais pour jobs CORRUPTED.

#### Statut REPAIR_AVAILABLE ✅
**Description**: Distinction claire entre reprise (FAILED) et réparation (CORRUPTED).

---

### v10.17.14 (1 décembre 2025)

#### F09 - Double mode d'import PWA (Carte complète / Fichiers) ✅

**Fonctionnalités livrées**:
- Deux boutons de choix de mode au lieu du bouton "Continuer"
- Mode "Carte complète" (📁) : sélection dossier via `webkitdirectory`
- Mode "Fichiers" (📄) : sélection fichiers individuels via `multiple`
- Interface adaptative : titre, icône et texte drop zone changent selon le mode
- Résumé config affiche le mode choisi avec icône
- Deux inputs file séparés pour éviter les conflits

---

### v10.17.11 (1 décembre 2025)

#### F05 - Amélioration ETA ✅

**Fonctionnalités livrées**:
- Algorithme ETA refactoré avec nouveaux paramètres :
  - `SMOOTHING_ALPHA`: 0.05 → 0.15 (3x plus réactif)
  - `PESSIMISM_BASE`: 0.5 → 0.3 (moins pessimiste)
  - `RAMP_START`: 0.4 → 0.7 (début moins extrême)
  - `END_FACTOR_MAX`: 1.3 (évite l'optimisme en fin de transfert)
- Plafonnement sigma à 50% de la vitesse moyenne
- ETA max basé sur débit minimum 10 MB/s (plus d'affichage "> 24h")
- Tests validés sur 4 cartes en parallèle (Session 3 et 4)

---

### v10.17.0 (29 novembre 2025)

#### F01 - Mise à jour dynamique cadreur/caméra ✅

**Fonctionnalités livrées**:
- Endpoint `PATCH /api/jobs/{job_id}/metadata` pour modifier cadreur, caméra, date
- Endpoint `POST /api/jobs/{job_id}/metadata/preview` pour prévisualiser les changements
- Déplacement physique des fichiers sur le NAS avec logique d'incrément (jamais d'écrasement)
- Dialog de modification dans le Dashboard (bouton ✏️ sur les tâches réussies)
- Log d'activité centralisé (`activity_log.json`) pour tracer toutes les modifications
- Permission `can_edit_metadata` pour contrôler l'accès

---

#### F08 - Statistiques NAS en temps réel ✅

**Fonctionnalités livrées**:
- Endpoint `GET /api/system/stats` pour récupérer les stats système
- Affichage dans le sidebar du Dashboard :
  - Stockage : pourcentage utilisé + espace disponible avec barre de progression colorée
  - Réseau : débit réception (⬇️) et émission (⬆️) en temps réel
  - Mode debug : ping latence, load CPU, RAM utilisée
- Stats portables (fonctionnent sur tout NAS avec Docker)

---

## Notes

### Priorités
- **Haute**: À implémenter avant la fin du beta test
- **Moyenne**: À implémenter pour la release stable
- **Basse**: Nice-to-have, post-release

### Versioning
Quand une fonctionnalité est implémentée, créer un commit avec le préfixe correspondant :
- `D01:` pour Dashboard feature 01
- `H01:` pour Historique feature 01
- `F01:` pour Feature générale 01
- Exemple: `D01: Sidebar repliable dans le dashboard`

---

*Document créé le 28/11/2025*
*Dernière mise à jour: 03/12/2025*
