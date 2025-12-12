---
description: Affiche l'état du contexte et recommandations d'optimisation
argument-hint:
model: haiku
---

# Context Status - État de la Session

Affiche une estimation de l'utilisation du contexte et des recommandations.

---

## CE QUE JE PEUX ESTIMER

- **Longueur de la conversation** : Nombre d'échanges
- **Complexité** : Fichiers lus, outils utilisés
- **Tendance** : Conversation légère vs chargée

## CE QUE JE NE PEUX PAS VOIR

- Quota exact de ton compte Anthropic
- Temps avant réinitialisation du quota
- Tokens précis consommés (pas d'API pour ça)

---

## WORKFLOW

### Étape 1 : Analyser la conversation

Évaluer :
- Nombre de messages échangés
- Quantité de code/fichiers partagés
- Outils utilisés (Read, Bash, etc.)

### Étape 2 : Estimer le niveau

| Niveau | Messages | Indicateur | Action |
|--------|----------|------------|--------|
| 🟢 Léger | < 10 | OK | Continuer |
| 🟡 Modéré | 10-25 | Attention | Surveiller |
| 🟠 Chargé | 25-40 | Optimiser | `/cleanup-context` |
| 🔴 Saturé | > 40 | Critique | Nouvelle session |

### Étape 3 : Recommandations

---

## FORMAT DE SORTIE

```
📊 ÉTAT DU CONTEXTE

Conversation : [niveau emoji] [description]
Échanges : ~XX messages
Fichiers lus : ~XX
Outils utilisés : XX appels

Estimation :
┌────────────────────────────────────┐
│ ████████░░░░░░░░░░░░ ~40%         │
└────────────────────────────────────┘

Recommandations :
- [Action 1]
- [Action 2]

💡 Pour ton quota Anthropic : console.anthropic.com/settings/usage
```

---

## RAPPEL AUTOMATIQUE

À la fin des réponses longues, j'ajouterai :
```
---
📊 ~XX messages | Contexte : [niveau]
```

---

## DÉMARRAGE

Analyse la conversation actuelle et affiche :
1. Estimation du niveau de contexte
2. Indicateur visuel
3. Recommandations adaptées
4. Lien vers le dashboard Anthropic
