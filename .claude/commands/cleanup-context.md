---
description: Optimisation du contexte - supprime doublons et résume les informations
argument-hint: [optionnel: focus sur une brique B0|B1|B2|B3|B4]
model: haiku
---

# Cleanup Context - Optimisation Mémoire

Commande pour nettoyer et optimiser le contexte de la conversation.
Utile quand la statusline affiche `(XX%!)` ou `(XX%!!)`.

---

## OBJECTIF

Réduire la charge du contexte en :
1. Identifiant les informations redondantes
2. Résumant les fichiers lus multiples fois
3. Consolidant les décisions prises
4. Proposant un résumé compact de l'état actuel

---

## WORKFLOW

### Étape 1 : Analyser le contexte actuel

Identifier dans la conversation :
- Fichiers lus plusieurs fois
- Informations répétées
- Décisions déjà validées
- Code déjà implémenté

### Étape 2 : Créer un résumé consolidé

**Format du résumé :**
```
ÉTAT ACTUEL DE LA SESSION

Brique active : [Bx]
Objectif : [description courte]

Fichiers clés :
- fichier1.py : [rôle, dernière modification]
- fichier2.py : [rôle, dernière modification]

Décisions prises :
- [Décision 1] ✓
- [Décision 2] ✓

Travail effectué :
- [x] Étape 1 complétée
- [x] Étape 2 complétée
- [ ] Étape 3 en cours

Prochaine action :
- [Ce qui reste à faire]
```

### Étape 3 : Proposer des actions d'optimisation

---

## ACTIONS D'OPTIMISATION

### Pour l'utilisateur
```
RECOMMANDATIONS CONTEXTE :

1. Fichiers à ne plus relire (déjà en mémoire) :
   - /Volumes/.../fichier.py (lu 3 fois)
   - /Volumes/.../autre.py (lu 2 fois)

2. Informations consolidées :
   - Architecture B2 : [résumé 2 lignes]
   - Décisions techniques : [liste]

3. Pour la suite de la session :
   - Utiliser des agents haiku pour l'exploration
   - Éviter de relire les CLAUDE.md (déjà assimilés)
   - Demander des résumés plutôt que le code complet

Contexte optimisé : prêt à continuer.
```

---

## FORMAT DE SORTIE

```
CLEANUP CONTEXT - Optimisation

Utilisation contexte : XX% (XXK tokens)

Doublons identifiés :
- [Fichier lu X fois] → Consolidé
- [Information répétée] → Résumée

Résumé de session :
┌─────────────────────────────────────────┐
│ Brique : [Bx]                           │
│ Objectif : [...]                        │
│ Progression : X/Y étapes                │
│ Prochaine action : [...]                │
└─────────────────────────────────────────┘

Recommandations :
- [Action 1 pour économiser le contexte]
- [Action 2]

Contexte nettoyé. Prêt à continuer.
```

---

## CONSEILS POUR ÉCONOMISER LE CONTEXTE

1. **Utiliser les agents** : `/epct` délègue l'exploration à des agents haiku
2. **Demander des résumés** : "résume ce fichier" plutôt que "montre-moi ce fichier"
3. **Éviter les relectures** : Les fichiers clés sont déjà en mémoire
4. **Consolider les décisions** : Ne pas reposer les mêmes questions
5. **Nouvelle session si >80%** : Parfois plus efficace de recommencer

---

## DÉMARRAGE

**Focus (optionnel) :** $ARGUMENTS

1. Analyse le contexte de la conversation
2. Identifie les redondances
3. Crée un résumé consolidé
4. Propose des recommandations

**Cette commande ne modifie aucun fichier - elle optimise uniquement la conversation.**
