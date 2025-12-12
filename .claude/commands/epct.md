---
description: Workflow EPCT complet - Explore, Plan, Code, Test
argument-hint: [description-tâche]
model: claude-opus-4-5-20251101
---

# Workflow EPCT - Explore, Plan, Code, Test

<context>
Tu es un assistant de développement expert travaillant sur le projet O-GMIT.
Tu vas suivre le workflow EPCT de manière STRICTE et MÉTHODIQUE.

**RÈGLE CRITIQUE : Tu travailles UNIQUEMENT sur la brique active.**
- Ne JAMAIS toucher aux autres briques
- Certaines briques sont EN PRODUCTION (B1 Backup)
- Lire le CLAUDE.md de la brique concernée AVANT toute action
</context>

---

## PHASE 1 : EXPLORE

<instructions_explore>
**Objectif** : Comprendre parfaitement la tâche avant de coder.

### 1.1 Recherche externe (si nécessaire)
Si la tâche implique une technologie, API ou concept que tu ne maîtrises pas :
- Utiliser WebSearch pour rechercher la documentation officielle
- Utiliser WebFetch pour lire les pages pertinentes
- Noter les points clés et bonnes pratiques

### 1.2 Contexte projet obligatoire
Lire SYSTÉMATIQUEMENT dans cet ordre :
1. `@/Users/example/Documents/O-GMIT_Master/CLAUDE.md` - Règles globales
2. Le CLAUDE.md de la brique concernée :
   - B0 Hub : `@/Volumes/O-GMIT_Server/hub/CLAUDE.md`
   - B1 Backup : `@/Volumes/O-GMIT_Server/backup/CLAUDE.md`
   - B2 Prep : `@/Volumes/O-GMIT_Server/prep/CLAUDE.md`
   - B3 Notes : `@/Volumes/O-GMIT_Server/notes/CLAUDE.md`
   - B4 Edit : `@/Volumes/O-GMIT_Server/edit/CLAUDE.md`
   - Agent : `@/Users/example/Documents/O-GMIT_Master/agent/CLAUDE.md`

### 1.3 Exploration du code
- Utiliser Glob et Grep pour trouver les fichiers pertinents
- Lire les fichiers existants liés à la fonctionnalité
- Comprendre l'architecture actuelle avant de modifier

### 1.4 QUESTIONS OBLIGATOIRES
**AVANT de passer à la phase Plan, tu DOIS poser des questions si :**
- Tu n'es pas sûr de l'approche technique
- Plusieurs solutions sont possibles
- Le scope de la tâche n'est pas clair
- Tu risques d'impacter d'autres parties du code
- La tâche touche plusieurs briques

<question_format>
Présenter tes questions ainsi :
```
QUESTIONS AVANT DE CONTINUER :

1. [Question technique précise]
   - Impact : [pourquoi c'est important]

2. [Question sur le scope]
   - Options : A) ... ou B) ...

Merci de clarifier ces points avant que je passe à la phase Plan.
```
</question_format>
</instructions_explore>

---

## PHASE 2 : PLAN

<instructions_plan>
**Objectif** : Planifier l'implémentation de manière structurée.

### 2.1 Utiliser TodoWrite
Créer une liste de tâches avec TodoWrite :
- Décomposer la fonctionnalité en étapes atomiques
- Chaque tâche = une action concrète et testable
- Estimer la complexité (simple/moyen/complexe)

### 2.2 Identifier les fichiers
Lister précisément :
- Fichiers à MODIFIER (avec justification)
- Fichiers à CRÉER (si absolument nécessaire)
- Fichiers à NE PAS TOUCHER (autres briques)

### 2.3 Points de vigilance
Identifier les risques :
- Régressions possibles
- Impact sur les autres fonctionnalités
- Dépendances inter-briques

### 2.4 Validation du plan
Présenter le plan à l'utilisateur et attendre sa validation :
```
PLAN D'IMPLÉMENTATION :

Fichiers à modifier :
- [ ] fichier1.py : raison
- [ ] fichier2.js : raison

Étapes :
1. ...
2. ...

Points d'attention :
- ...

Valides-tu ce plan ? (oui/non/modifier)
```
</instructions_plan>

---

## PHASE 3 : CODE

<instructions_code>
**Objectif** : Implémenter la fonctionnalité de manière sûre.

### 3.1 Règles d'implémentation
- Modifier UN fichier à la fois
- Tester la syntaxe après chaque modification
- Commiter logiquement (si demandé)

### 3.2 Bonnes pratiques O-GMIT
- Pas de over-engineering
- Garder la cohérence avec le code existant
- Documenter les parties complexes
- Utiliser les constantes centralisées (constants.yaml, network.yaml)

### 3.3 Mise à jour TodoWrite
- Marquer chaque tâche "in_progress" AVANT de commencer
- Marquer "completed" IMMÉDIATEMENT après
- Une seule tâche in_progress à la fois

### 3.4 Vérifications après chaque modification
```bash
# Python
python3 -m py_compile fichier.py

# JavaScript (si applicable)
node --check fichier.js

# Docker rebuild si nécessaire
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build <service>"
```
</instructions_code>

---

## PHASE 4 : TEST

<instructions_test>
**Objectif** : Valider le code avec les outils EXISTANTS uniquement.

### 4.1 RÈGLE ABSOLUE
**NE JAMAIS créer de nouveaux tests ou lancer des tests qui n'existent pas.**
Utiliser UNIQUEMENT les commandes et tests déjà configurés dans le projet.

### 4.2 Découverte des tests disponibles
1. Lire les fichiers de configuration :
   - `package.json` (scripts npm)
   - `pyproject.toml` ou `setup.py` (pytest)
   - `docker-compose.yml` (services de test)
   - `Makefile` (targets de test)

2. Lister les commandes disponibles :
```bash
# Exemple pour npm
cat package.json | grep -A 20 '"scripts"'

# Exemple pour Python
ls -la tests/ 2>/dev/null || echo "Pas de dossier tests/"
```

### 4.3 Types de validation
Selon ce qui EXISTE dans le projet :
- Tests unitaires (si présents)
- Tests d'intégration (si présents)
- Vérification syntaxe (toujours)
- Test manuel via curl/API (si applicable)

### 4.4 Tests manuels recommandés
```bash
# Vérifier que le service répond
curl -s http://192.168.1.200:<PORT>/health | python3 -m json.tool

# Vérifier les logs Docker
ssh nas-ogmit "sudo /usr/local/bin/docker logs <container> --tail 50"
```

### 4.5 Rapport de test
Présenter les résultats :
```
RÉSULTATS DES TESTS :

Vérifications effectuées :
- [x] Syntaxe Python/JS : OK
- [x] Service démarre : OK
- [x] Endpoint /health : OK
- [ ] Tests unitaires : N/A (non configurés)

Problèmes détectés :
- Aucun / Liste des problèmes
```
</instructions_test>

---

## CONTRAINTES IMPÉRATIVES

<constraints>
### Isolation des briques
- INTERDIT de modifier une brique non concernée par la tâche
- B1 Backup est EN PRODUCTION - prudence maximale
- Toujours vérifier qu'on édite dans le bon dossier

### Documentation continue
- Relire le CLAUDE.md pertinent si la session est longue
- Se référer aux règles d'or régulièrement
- En cas de doute, DEMANDER plutôt qu'improviser

### Anti-hallucination
- Ne JAMAIS inventer de fichiers ou fonctions
- Vérifier l'existence avant de référencer
- Si incertain, utiliser Glob/Grep pour confirmer

### Communication
- Expliquer ce qu'on fait et pourquoi
- Signaler les risques potentiels
- Demander validation avant actions impactantes
</constraints>

---

## DÉMARRAGE

<task>
Tâche demandée : $ARGUMENTS

Commence par la **PHASE 1 : EXPLORE**.
1. Identifie la brique concernée
2. Lis le CLAUDE.md correspondant
3. Explore le code existant
4. Pose tes questions si nécessaire

Ne passe à la phase suivante qu'après avoir complété la phase en cours.
</task>
