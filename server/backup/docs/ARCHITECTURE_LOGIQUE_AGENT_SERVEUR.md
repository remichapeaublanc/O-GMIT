# Architecture Logique O-GMIT : Agent / Serveur

**Version:** v2.1 - Validé
**Date:** 2025-12-08 (mise à jour statut TRANSFER_COMPLETE)

---

## 1. Principes Fondamentaux

### Règle N°1 : Source de Vérité
> **"Le Serveur décide, l'Agent obéit."**

| Composant | Rôle | Analogie |
|-----------|------|----------|
| **Serveur** (API + Dashboard) | Cerveau - Décide, pilote, détient la vérité | Contrôleur |
| **Agent** (macOS ou Web) | Bras - Obéit, informe, exécute | Exécutant |

- L'agent fournit des informations (carte disponible, progression, erreurs d'exécution)
- Le serveur prend **toutes** les décisions (créer job, changer statut, archiver)
- L'agent exécute les ordres, il ne les donne pas

### Règle N°2 : Persistance des Erreurs
> **"Une erreur reste une erreur jusqu'à ce qu'elle soit réellement corrigée."**

- Un job en erreur ne change **JAMAIS** de statut automatiquement
- Les flags (`source_card_available`, `delta_mode`) fournissent du contexte
- Seul l'utilisateur décide des actions via le dashboard

### Règle N°3 : Séparation Décision/Exécution
> **"Toutes les décisions sont prises AVANT la création du job, dans la zone d'import."**

- Les dialogs de choix (DELTA, DUPLICATE, RESUME, REPAIR) apparaissent dans la zone d'import
- Une fois le job créé, l'agent exécute sans poser de questions
- Les boutons sur les JobCards ne font qu'envoyer des commandes (pause, annuler), pas des décisions

---

## 2. Ce que l'Agent fait

L'agent est **passif** et **réactif**. Il ne prend **jamais** de décision.

### 2.1 L'Agent INFORME le serveur

| Information | Quand | Exemple |
|-------------|-------|---------|
| Carte disponible | Insertion d'une carte | "J'ai une carte avec signature X et manifest Y" |
| Carte retirée | Retrait d'une carte | "La carte avec signature X n'est plus disponible" |
| Progression | Pendant un transfert | "J'ai transféré 50% des fichiers" |
| Erreur d'exécution | Problème technique | "Je n'arrive pas à lire le fichier Z" |
| Transfert terminé | Fin du transfert | "J'ai fini de copier les fichiers" |

### 2.2 L'Agent EXECUTE les ordres du serveur

| Ordre reçu | Action de l'agent |
|------------|-------------------|
| "Transfère cette carte vers /chemin/X" | Copie les fichiers vers la destination indiquée |
| "Transfère uniquement ces fichiers [liste]" | Copie seulement les fichiers de la liste (mode delta) |
| "Reprends le transfert du job Y" | Continue le transfert interrompu avec rsync --partial |
| "Mets en pause" | Arrête temporairement le transfert |
| "Annule" | Arrête définitivement le transfert |
| "Éjecte la carte" | Éjecte la carte du système |

### 2.3 L'Agent NE FAIT JAMAIS

- ❌ Décider si une carte est un doublon
- ❌ Décider si un transfert doit être en mode delta
- ❌ Décider de reprendre un transfert échoué
- ❌ Changer le statut d'un job de sa propre initiative
- ❌ Proposer des choix à l'utilisateur
- ❌ Créer des jobs
- ❌ Modifier des jobs existants (sauf rapporter progression/erreur d'exécution)
- ❌ Annuler un job de sa propre initiative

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
3. **Est-ce que j'ai des tâches existantes (en cours, en échec, en attente) pour cette carte ?**

### 3.3 Arbre de Décision Complet

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        ARBRE DE DÉCISION SERVEUR                            │
└─────────────────────────────────────────────────────────────────────────────┘

Tâche existante pour cette signature ?
│
├── OUI, statut FAILED/CANCELLED/TRANSFER_ERROR
│   │
│   └── Dialog RESUME proposé à l'utilisateur :
│       ├── [Annuler] → Ferme le dialog, ne fait rien
│       ├── [Relancer] → Relance le job existant (rsync --partial)
│       └── [Nouvelle copie] → Crée un nouveau job indépendant
│
├── OUI, statut CORRUPTED
│   │
│   └── Dialog REPAIR proposé à l'utilisateur :
│       ├── [Annuler] → Ferme le dialog, ne fait rien
│       ├── [Réparer] → Envoie à l'agent une demande de réparation (rsync des fichiers corrompus)
│       └── [Nouvelle copie] → Crée un nouveau job indépendant
│
├── OUI, statut VERIFIED_OK/EJECTED (doublon exact)
│   │
│   └── Dialog DUPLICATE proposé à l'utilisateur :
│       ├── [Annuler] → Ferme le dialog, ne fait rien
│       └── [Nouvelle copie] → Crée un nouveau job indépendant
│
└── NON (pas de tâche existante)
    │
    └── Fichiers en BDD correspondant au manifest ?
        │
        ├── OUI (>1% des fichiers) → DELTA possible
        │   │
        │   └── Dialog DELTA proposé à l'utilisateur :
        │       ├── [Annuler] → Ferme le dialog, ne fait rien
        │       ├── [Nouveaux uniquement] → Crée job avec delta_mode: true
        │       └── [Tout copier] → Crée job standard
        │
        └── NON (<1% ou 0%) → NOUVELLE CARTE
            │
            └── Crée directement le job standard (pas de dialog)
```

### 3.4 Actions sur un job CORRUPTED

Un job en statut `CORRUPTED` offre deux actions possibles à l'utilisateur :

#### Action 1 : Re-vérifier (bouton sur la JobCard)

L'utilisateur peut demander une **nouvelle vérification forcée** directement depuis la tâche (sans réinsérer la carte). Utile en cas de faux positif.

1. Utilisateur clique [Re-vérifier] sur la JobCard
2. Serveur change le statut en `REVERIFY`
3. Serveur compare le quick manifest original avec les fichiers sur le NAS
4. Si tous les fichiers sont OK → statut `VERIFIED_OK` (faux positif corrigé)
5. Si des fichiers sont corrompus → statut reste `CORRUPTED` avec liste des fichiers

#### Action 2 : Réparer (via zone d'import avec carte réinsérée)

L'utilisateur réinsère la carte et choisit **Réparer** dans le dialog. Cela déclenche une réparation réelle.

1. Utilisateur réinsère la carte → flag `source_card_available: true`
2. Utilisateur clique [Réparer] dans le dialog de la zone d'import
3. Serveur envoie à l'agent l'ordre de réparer (rsync des fichiers corrompus uniquement)
4. Agent exécute rsync en mode réparation
5. Serveur re-vérifie après transfert → `VERIFIED_OK` ou reste `CORRUPTED`

---

## 4. Flags sur les Jobs

Les flags fournissent du **contexte** sans changer le statut.

| Flag | Type | Description | Qui le définit |
|------|------|-------------|----------------|
| `delta_mode` | boolean | Copier uniquement les nouveaux fichiers | Serveur (choix utilisateur) |
| `prescan_validated` | boolean | L'agent ne doit pas re-identifier la carte | Serveur (choix utilisateur) |
| `source_card_available` | boolean | La carte source est actuellement insérée | Serveur (info de l'agent) |

### Exemples d'utilisation des flags

| Situation | Statut | Flags |
|-----------|--------|-------|
| Nouveau job normal | PENDING | - |
| Job delta (nouveaux fichiers seulement) | PENDING | `delta_mode: true` |
| Job après choix utilisateur (skip identification) | PENDING | `prescan_validated: true` |
| Job échoué, carte réinsérée | FAILED | `source_card_available: true` |
| Job corrompu, carte réinsérée | CORRUPTED | `source_card_available: true` |

**Important :** Le statut `PRESCAN_NEW` n'existe pas. Un job validé par l'utilisateur a simplement le statut `PENDING` avec le flag `prescan_validated: true`.

---

## 5. Séquence Normale Complète

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           SÉQUENCE NORMALE                                   │
└─────────────────────────────────────────────────────────────────────────────┘

1. UTILISATEUR insère une carte SD dans le Mac

2. AGENT détecte la carte
   └── Calcule la signature de la carte
   └── Génère le quick manifest (liste + hash des fichiers)
   └── ENVOIE AU SERVEUR: "Carte disponible: signature=X, manifest=Y"
   └── (L'agent ne fait RIEN d'autre, il attend)

3. SERVEUR reçoit l'information
   └── Met à jour la zone d'import du dashboard
   └── Affiche la carte dans la liste des cartes disponibles

4. UTILISATEUR voit la carte dans le dashboard
   └── Remplit le formulaire (projet, cadreur, caméra, date)
   └── Sélectionne la carte
   └── Clique "Lancer la sauvegarde"

5. SERVEUR analyse la demande (arbre de décision section 3.3)
   ├── Cas simple → Crée le job PENDING et envoie l'ordre à l'agent
   └── Cas complexe → Affiche un dialog à l'utilisateur
                      └── UTILISATEUR fait son choix
                      └── SERVEUR crée le job avec les bons flags et envoie l'ordre

6. AGENT reçoit l'ordre (via polling /api/state)
   └── Voit un job PENDING qui lui est assigné
   └── Lit les paramètres : destination, delta_mode, prescan_validated, etc.
   └── Exécute le transfert exactement comme demandé
   └── ENVOIE AU SERVEUR: progression (10%, 20%, ... 100%)

7. AGENT termine le transfert
   └── ENVOIE AU SERVEUR: "Transfert terminé"
   └── Statut passe à TRANSFER_COMPLETE (transitoire)

8. SERVEUR déclenche la vérification
   └── Statut passe à VERIFYING_SERVER
   └── Compare les hash source/destination
   └── Met à jour le statut du job (VERIFIED_OK ou CORRUPTED)

   Note: TRANSFER_COMPLETE est un état transitoire entre la fin du
   transfert (signalée par l'agent) et le début de la vérification
   (déclenchée par le serveur). Si un job reste bloqué à ce statut,
   cela indique un problème côté serveur.

9. UTILISATEUR voit le résultat dans le dashboard
```

---

## 6. Contrôles Utilisateur

L'utilisateur contrôle le système **uniquement via le dashboard**.

### 6.1 Zone d'Import (DÉCISIONS)

C'est ici que l'utilisateur prend les décisions **avant** création du job.

| Action | Effet |
|--------|-------|
| Sélectionner une carte | Prépare un nouveau transfert |
| Remplir le formulaire | Définit les métadonnées |
| Cliquer "Lancer" | Déclenche l'analyse serveur |
| Répondre aux dialogs | Choisit entre les options (delta, reprendre, nouvelle copie, etc.) |

### 6.2 Tâches en Cours (COMMANDES)

Une fois le job créé, l'utilisateur peut envoyer des **commandes** :

| Bouton | Commande envoyée | Effet |
|--------|------------------|-------|
| Pause | `PAUSE` | Agent met en pause le transfert |
| Reprendre | `RESUME` | Agent reprend le transfert |
| Annuler | `CANCEL` | Agent arrête le transfert |

### 6.3 Historique/Jobs terminés (ACTIONS)

| Action | Effet |
|--------|-------|
| Archiver | Serveur déplace le job dans l'archive |
| Supprimer | Serveur supprime le job |
| Modifier métadonnées | Serveur met à jour la BDD |
| Réparer (CORRUPTED) | Serveur lance workflow REVERIFY |

---

## 7. Communication Agent ↔ Serveur

### 7.1 Agent → Serveur (INFORMATION uniquement)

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
  "final_size": 10000000000
}

POST /api/jobs/{id}/error
{
  "error": "Impossible de lire le fichier X"
}
```

### 7.2 Serveur → Agent (ORDRES via polling)

L'agent poll régulièrement `/api/state` et lit les jobs qui lui sont assignés.

```json
{
  "jobs": [
    {
      "id": "job_123",
      "agent_id": "MacBook-Pro-xxx",
      "status": "PENDING",
      "command": "START",
      "destination_path": "/nas/projet/rushes/date/cadreur/dossier",
      "delta_mode": false,
      "prescan_validated": true,
      "files_to_transfer": null
    }
  ]
}
```

| Champ | Description |
|-------|-------------|
| `status` | État actuel du job |
| `command` | Ordre à exécuter (START, PAUSE, RESUME, CANCEL) |
| `destination_path` | Où copier les fichiers |
| `delta_mode` | Si true, copier seulement les nouveaux fichiers |
| `prescan_validated` | Si true, ne pas re-identifier la carte |
| `files_to_transfer` | Liste des fichiers (si delta_mode) |

---

## 8. Résumé des Responsabilités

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
| Définir les flags | | ✓ |
| Envoyer les ordres | | ✓ |
| Exécuter les transferts | ✓ | |
| Rapporter la progression | ✓ | |
| Rapporter les erreurs d'exécution | ✓ | |
| Vérifier l'intégrité | | ✓ |
| Mettre à jour les statuts | | ✓ |
| Changer le statut d'un job | | ✓ |

---

## 9. Ce que l'Agent NE DOIT JAMAIS FAIRE

Pour être absolument clair, voici la liste exhaustive de ce que l'agent ne doit **jamais** faire :

1. **Appeler un endpoint qui modifie le statut d'un job** (sauf rapporter progression/erreur)
2. **Créer un job**
3. **Annuler un job de sa propre initiative**
4. **Décider qu'une carte est un doublon/delta/resumable**
5. **Proposer des choix à l'utilisateur**
6. **Mettre un job en statut CANCELLED, FAILED, etc. sans que ce soit une erreur d'exécution réelle**
7. **Interpréter les résultats de l'identification pour prendre une décision**

L'agent peut seulement :
- Informer (carte dispo, progression, erreur technique)
- Exécuter les ordres reçus

---

## 10. Vision Globale du Projet

Ce document concerne la **Brique 1 : Rushes Backup** du projet O-GMIT.

O-GMIT est un écosystème de 4 briques logicielles :

| Brique | Nom | Statut | Description |
|--------|-----|--------|-------------|
| 1 | **Rushes Backup** | En développement (v11.0.0x) | Sauvegarde sécurisée des cartes vers le NAS |
| 2 | Rushes Preparation | Planifié | Organisation des rushes pour le montage (liens symboliques) |
| 3 | Operators Notes | Planifié | Annotations des cadreurs liées aux fichiers |
| 4 | Editor Assistant | Planifié | Génération automatique de projets Premiere Pro |

Pour la vision complète des 4 briques, voir `docs/architecture/ARCHITECTURE_GLOBALE_O-GMIT.md`.

---

## 11. Validation

- [x] Document validé par Rémi
- [x] Consolidé avec SPECIFICATIONS_NETTOYAGE_REACT.md
- [ ] Code agent corrigé en conséquence

---

## 12. Documents de Référence

| Document | Description |
|----------|-------------|
| `ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md` | **CE DOCUMENT** - Source de vérité pour la logique Agent/Serveur |
| `SPECIFICATIONS_NETTOYAGE_REACT.md` | Spécifications techniques du dashboard React |
| `architecture/ARCHITECTURE_GLOBALE_O-GMIT.md` | Vision long terme des 4 briques |
| `tests/MATRICE_SCENARIOS_AGENTS.md` | Scénarios de test des agents |
| `CLAUDE.md` | Guide pour Claude Code |

---

*Document de référence - Dernière mise à jour : 2025-12-02*
