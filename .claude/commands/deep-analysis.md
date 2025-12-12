---
description: Investigation approfondie d'une brique ou fonctionnalité
argument-hint: [B0|B1|B2|B3|B4] [sujet à analyser]
model: claude-opus-4-5-20251101
---

# Deep Analysis - Investigation Approfondie

Analyse complète et détaillée d'une brique ou d'une fonctionnalité spécifique.
Utilise des agents pour économiser le contexte principal.

---

## RÈGLE CRITIQUE

```
┌─────────────────────────────────────────────────────────────────────────┐
│  ANALYSE EN LECTURE SEULE - Aucune modification de fichier             │
│  Cette commande explore et documente, elle ne modifie rien.            │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## WORKFLOW

### Phase 1 : Cadrage

Identifier depuis `$ARGUMENTS` :
- Brique cible (B0/B1/B2/B3/B4)
- Sujet spécifique à analyser

### Phase 2 : Exploration déléguée

**Lancer l'agent explore-codebase :**
```
Task: subagent_type="Explore"
prompt="Analyser en profondeur [brique] pour comprendre [sujet].
        Rechercher :
        - Points d'entrée et flux de données
        - Dépendances et imports
        - Patterns utilisés
        - Points de complexité
        - Tests existants"
```

### Phase 3 : Recherche complémentaire (si nécessaire)

**Si technologie externe à comprendre :**
```
Task: subagent_type="websearch"
prompt="Rechercher documentation [technologie] pour comprendre [aspect]"
```

### Phase 4 : Synthèse et rapport

---

## FORMAT DE SORTIE OBLIGATOIRE

```
DEEP ANALYSIS - [Brique] : [Sujet]

## Vue d'ensemble
[Description en 2-3 phrases du composant analysé]

## Architecture

┌─────────────────────────────────────────────────────────┐
│                    [Nom du composant]                    │
├─────────────────────────────────────────────────────────┤
│                                                         │
│   [Diagramme ASCII du flux de données]                  │
│                                                         │
└─────────────────────────────────────────────────────────┘

## Fichiers clés

| Fichier | Rôle | Lignes clés |
|---------|------|-------------|
| fichier1.py | Point d'entrée | L42-L67 |
| fichier2.py | Logique métier | L100-L150 |

## Flux de données

1. [Entrée] →
2. [Traitement] →
3. [Sortie]

## Dépendances

### Internes (même brique)
- module1 → module2 : [relation]

### Externes (autres briques)
- B1 tasks.json : [lecture/écriture]

### Librairies
- FastAPI : [usage]
- Pydantic : [usage]

## Points de complexité

1. **[Zone complexe 1]**
   - Fichier : path/to/file.py:L42
   - Raison : [explication]
   - Risque : [impact potentiel]

2. **[Zone complexe 2]**
   ...

## Tests existants

| Test | Couverture | Fichier |
|------|------------|---------|
| test_feature | Partielle | tests/test_x.py |

## Recommandations

### Améliorations possibles
- [ ] [Suggestion 1]
- [ ] [Suggestion 2]

### Points d'attention
- ⚠️ [Risque identifié]
- ⚠️ [Dette technique]

## Conclusion
[Résumé en 2-3 phrases de l'état du composant]
```

---

## SUJETS D'ANALYSE SUGGÉRÉS

### B1 Backup
- Système de polling des cartes
- Gestion des jobs de transfert
- Communication API ↔ Agent

### B2 Prep
- Pipeline de génération proxies
- Workers et queue management
- Système de scan des fichiers

### B3 Notes
- Stockage offline-first
- Synchronisation PWA

### B4 Edit
- Génération XML FCP7
- Parsing des métadonnées

---

## DÉMARRAGE

**Analyse demandée :** $ARGUMENTS

1. Identifie la brique et le sujet
2. Lance l'agent d'exploration
3. Complète avec recherche web si nécessaire
4. Génère le rapport au format demandé

**Rappel : Cette analyse est en lecture seule.**
