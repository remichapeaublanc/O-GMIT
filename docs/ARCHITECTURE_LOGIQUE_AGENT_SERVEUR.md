# Architecture Logique O-GMIT : Agent / Serveur

**Version:** Draft v1 - En attente de validation
**Date:** 2025-12-02

---

## 1. Principe Fondamental

> **"Le Serveur décide, l'Agent obéit."**

| Composant | Rôle | Analogie |
|-----------|------|----------|
| **Serveur** (API + Dashboard) | Cerveau - Décide, pilote, détient la vérité | Contrôleur |
| **Agent** (macOS ou Web) | Bras - Obéit, informe, exécute | Exécutant |

---

## 2. Ce que l'Agent fait

L'agent est **passif** et **réactif**. Il ne prend jamais de décision.

### 2.1 L'Agent INFORME le serveur

| Information | Quand | Exemple |
|-------------|-------|---------|
| Carte disponible | Insertion d'une carte | "J'ai une carte avec signature X et manifest Y" |
| Carte retirée | Retrait d'une carte | "La carte avec signature X n'est plus disponible" |
| Progression | Pendant un transfert | "J'ai transféré 50% des fichiers" |
| Erreur d'exécution | Problème technique | "Je n'arrive pas à lire le fichier Z" |
| Confirmation | Après une action | "J'ai bien terminé le transfert" |

### 2.2 L'Agent EXECUTE les ordres du serveur

| Ordre reçu | Action de l'agent |
|------------|-------------------|
| "Transfère cette carte vers /chemin/X" | Copie les fichiers vers la destination indiquée |
| "Transfère uniquement ces fichiers [liste]" | Copie seulement les fichiers de la liste (mode delta) |
| "Reprends le transfert du job Y" | Continue le transfert interrompu |
| "Mets en pause" | Arrête temporairement le transfert |
| "Annule" | Arrête définitivement le transfert |
| "Éjecte la carte" | Éjecte la carte du système |

### 2.3 L'Agent NE FAIT JAMAIS

- Décider si une carte est un doublon
- Décider si un transfert doit être en mode delta
- Décider de reprendre un transfert échoué
- Changer le statut d'un job de sa propre initiative
- Proposer des choix à l'utilisateur
- Créer des jobs
- Modifier des jobs existants (sauf progression/erreur d'exécution)

---

## 3. Ce que le Serveur fait

Le serveur est **actif** et **décisionnel**. Il détient toute la logique métier.

### 3.1 Le Serveur DÉTIENT la vérité

| Donnée | Description |
|--------|-------------|
| Historique des tâches | Tous les jobs passés et en cours |
| Base de données fichiers | Index SQLite de tous les fichiers transférés |
| Signatures des cartes | Historique des cartes déjà vues |
| État des agents | Qui est connecté, quelles cartes sont disponibles |

### 3.2 Le Serveur DÉCIDE

Quand l'utilisateur clique "Lancer la sauvegarde", le serveur analyse 3 questions :

1. **Est-ce que j'ai cette signature de carte dans mon historique ?**
2. **Est-ce que j'ai des fichiers correspondant au manifest en base de données ?**
3. **Est-ce que j'ai des tâches en cours/échec/attente pour cette carte ?**

En fonction des réponses, le serveur suit un **arbre de décision** :

```
Signature connue ?
├── NON → Fichiers en BDD ?
│         ├── NON (0%) → NOUVELLE CARTE → Créer job standard
│         └── OUI (>1%) → DELTA POSSIBLE → Proposer choix à l'utilisateur
│                         ├── "Nouveaux uniquement" → Créer job delta
│                         └── "Tout recopier" → Créer job standard
│
└── OUI → Tâche existante ?
          ├── OUI (FAILED/CORRUPTED) → REPRISE POSSIBLE → Proposer choix
          │                            ├── "Reprendre" → Envoyer ordre reprise
          │                            └── "Nouvelle copie" → Créer nouveau job
          │
          └── NON (ou VERIFIED_OK) → DOUBLON → Proposer choix
                                     ├── "Recopier quand même" → Créer job
                                     └── "Annuler" → Ne rien faire
```

### 3.3 Le Serveur PILOTE l'agent

Une fois la décision prise, le serveur envoie un **ordre précis** à l'agent :

| Décision serveur | Ordre envoyé à l'agent |
|------------------|------------------------|
| Nouvelle carte | "Transfère tout vers /projet/date/cadreur/dossier" |
| Mode delta | "Transfère uniquement [liste fichiers] vers /chemin" |
| Reprise | "Reprends le job X, continue vers /chemin existant" |
| Nouvelle copie (doublon) | "Transfère tout vers /chemin_02" |

---

## 4. Séquence Normale Complète

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           SÉQUENCE NORMALE                                   │
└─────────────────────────────────────────────────────────────────────────────┘

1. UTILISATEUR insère une carte SD dans le Mac

2. AGENT détecte la carte
   └── Calcule la signature de la carte
   └── Génère le quick manifest (liste + hash des fichiers)
   └── ENVOIE AU SERVEUR: "Carte disponible: signature=X, manifest=Y"

3. SERVEUR reçoit l'information
   └── Met à jour la zone d'import du dashboard
   └── Affiche la carte dans la liste des cartes disponibles

4. UTILISATEUR voit la carte dans le dashboard
   └── Remplit le formulaire (projet, cadreur, caméra, date)
   └── Sélectionne la carte
   └── Clique "Lancer la sauvegarde"

5. SERVEUR analyse la demande
   └── Question 1: Signature connue ? → Consulte historique
   └── Question 2: Fichiers en BDD ? → Consulte SQLite
   └── Question 3: Tâche existante ? → Consulte jobs

6. SERVEUR prend une décision
   ├── Cas simple → Crée le job et envoie l'ordre
   └── Cas complexe → Affiche des choix à l'utilisateur
                      └── UTILISATEUR choisit
                      └── SERVEUR crée le job et envoie l'ordre

7. AGENT reçoit l'ordre
   └── "Transfère [fichiers] vers [destination]"
   └── Exécute le transfert
   └── ENVOIE AU SERVEUR: progression (10%, 20%, ... 100%)

8. AGENT termine le transfert
   └── ENVOIE AU SERVEUR: "Transfert terminé"

9. SERVEUR vérifie l'intégrité
   └── Compare les hash source/destination
   └── Met à jour le statut du job (VERIFIED_OK ou CORRUPTED)

10. UTILISATEUR voit le résultat dans le dashboard
```

---

## 5. Contrôles Utilisateur

L'utilisateur contrôle le système **uniquement via le dashboard** :

### 5.1 Zone d'Import

| Action | Effet |
|--------|-------|
| Sélectionner une carte | Prépare un nouveau transfert |
| Remplir le formulaire | Définit les métadonnées |
| Cliquer "Lancer" | Déclenche l'analyse serveur → ordre à l'agent |

### 5.2 Tâches en Cours

| Action | Effet |
|--------|-------|
| Pause | Serveur envoie ordre "pause" à l'agent |
| Annuler | Serveur envoie ordre "annuler" à l'agent |
| Reprendre | Serveur envoie ordre "reprendre" à l'agent |

### 5.3 Historique

| Action | Effet |
|--------|-------|
| Modifier métadonnées | Serveur met à jour la BDD |
| Archiver | Serveur déplace le job dans l'archive |
| Supprimer | Serveur supprime le job |
| Relancer | Serveur crée un nouveau job avec mêmes paramètres |

---

## 6. Communication Agent ↔ Serveur

### 6.1 Agent → Serveur (INFORMATION uniquement)

```
POST /api/cards/notify
{
  "agent_id": "MacBook-Pro-xxx",
  "card": {
    "signature": "123456789_abcdef",
    "manifest": [...],
    "mountpoint": "/Volumes/SD_Card"
  }
}

POST /api/jobs/{id}/progress
{
  "progress": 50,
  "speed": "120 MB/s",
  "eta": "2 min",
  "transferred_files": 10,
  "transferred_size": 5000000000
}

POST /api/jobs/{id}/complete
{
  "status": "completed",
  "final_size": 10000000000
}

POST /api/jobs/{id}/error
{
  "error": "Impossible de lire le fichier X"
}
```

### 6.2 Serveur → Agent (ORDRES)

```
# Via le champ "command" du job que l'agent poll régulièrement

GET /api/state → job.command = "START"
GET /api/state → job.command = "PAUSE"
GET /api/state → job.command = "CANCEL"
GET /api/state → job.command = "RESUME"

# Les paramètres du job contiennent toutes les instructions :
job.destination_path = "/nas/projet/rushes/date/cadreur/dossier"
job.delta_mode = true/false
job.files_to_transfer = [...] (si delta)
job.resume_from_job_id = "job_xxx" (si reprise)
```

---

## 7. Résumé des Responsabilités

| Responsabilité | Agent | Serveur |
|----------------|:-----:|:-------:|
| Détecter les cartes | ✓ | |
| Calculer signatures/manifest | ✓ | |
| Informer de la disponibilité | ✓ | |
| Analyser l'historique | | ✓ |
| Consulter la BDD | | ✓ |
| Décider du type de transfert | | ✓ |
| Proposer des choix à l'utilisateur | | ✓ |
| Créer les jobs | | ✓ |
| Envoyer les ordres | | ✓ |
| Exécuter les transferts | ✓ | |
| Rapporter la progression | ✓ | |
| Vérifier l'intégrité | | ✓ |
| Mettre à jour les statuts finaux | | ✓ |

---

## 8. Validation

- [ ] Document validé par Rémi
- [ ] Consolidé avec les autres documents du projet
- [ ] Code agent corrigé en conséquence

---

*Document en attente de validation avant toute modification de code.*
