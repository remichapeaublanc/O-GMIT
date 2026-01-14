---
description: Workflow EPCT complet - Explore, Plan, Code, Test (inspiré AIBlueprint)
argument-hint: [B0|B1|B2|B3|B4] [description-tâche]
model: claude-opus-4-5-20251101
---

# Workflow EPCT O-GMIT

Méthodologie systématique d'implémentation pour le projet O-GMIT.
Inspiré d'AIBlueprint, adapté aux spécificités multi-briques.

---

## RÈGLE CRITIQUE : ISOLATION DES BRIQUES

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    RÈGLE CRITIQUE - À RESPECTER ABSOLUMENT              │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Tu travailles UNIQUEMENT sur la brique active.                         │
│                                                                         │
│  - Ne JAMAIS toucher aux autres briques                                 │
│  - B1 Backup est EN PRODUCTION - prudence MAXIMALE                      │
│  - Lire le CLAUDE.md de la brique concernée AVANT toute action          │
│                                                                         │
│  INTERDIT :                                                             │
│  - Modifier /Volumes/appdata/o-gmit/backup/ si tâche sur B2             │
│  - Modifier /Volumes/appdata/o-gmit/prep/ si tâche sur B1               │
│  - Toucher à shared/config/ sans validation explicite                   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## RÈGLE FONDAMENTALE : ULTRA THINK

**AVANT chaque transition de phase**, prendre le temps de réfléchir :
- Ai-je toutes les informations nécessaires ?
- Y a-t-il des zones d'ombre ?
- Dois-je poser une question avant de continuer ?

**Priorité : Correctness > Completeness > Speed**

---

## CONTEXTE O-GMIT

### Briques du projet
| ID | Nom | Chemin | Port | Statut |
|----|-----|--------|------|--------|
| B0 | Hub | `/Volumes/appdata/o-gmit/hub/` | 8090 | Prototype |
| B1 | Backup | `/Volumes/appdata/o-gmit/backup/` | 9001 | **PRODUCTION** |
| B2 | Prep | `/Volumes/appdata/o-gmit/prep/` | 9002 | Production |
| B3 | Notes | `/Volumes/appdata/o-gmit/notes/` | 9003 | Production |
| B4 | Edit | `/Volumes/appdata/o-gmit/edit/` | 9004 | Développement |

### Chemins des CLAUDE.md par brique
- **Global** : `/Users/example/Documents/O-GMIT_Master/CLAUDE.md`
- **B0 Hub** : `/Volumes/appdata/o-gmit/hub/CLAUDE.md`
- **B1 Backup** : `/Volumes/appdata/o-gmit/backup/CLAUDE.md`
- **B2 Prep** : `/Volumes/appdata/o-gmit/prep/CLAUDE.md`
- **B3 Notes** : `/Volumes/appdata/o-gmit/notes/CLAUDE.md`
- **B4 Edit** : `/Volumes/appdata/o-gmit/edit/CLAUDE.md`
- **Agent** : `/Users/example/Documents/O-GMIT_Master/agent/CLAUDE.md`

---

## PHASE 1 : EXPLORE

### Objectif
Comprendre PARFAITEMENT la tâche avant toute action.

### 1.1 Identifier la brique cible
Extraire du message : `[B0|B1|B2|B3|B4]`
Si non spécifié, **DEMANDER** avant de continuer.

### 1.2 Lire le contexte obligatoire
**EN PARALLÈLE**, lire :
```
Read: /Users/example/Documents/O-GMIT_Master/CLAUDE.md
Read: /Volumes/appdata/o-gmit/<brique>/CLAUDE.md
```

### 1.3 Exploration du code
**UTILISER L'AGENT** `explore-brique` pour économiser le contexte :
```
Task: subagent_type="Explore"
prompt="Explorer [brique] pour comprendre [fonctionnalité].
        Identifier les fichiers clés, les patterns existants,
        et les dépendances."
```

**OU** si recherche simple, utiliser en parallèle :
```
Grep: pattern="<mot-clé>" path="/Volumes/appdata/o-gmit/<brique>/"
Glob: pattern="**/*.py" path="/Volumes/appdata/o-gmit/<brique>/api/src/"
```

### 1.4 Recherche externe (si nécessaire)
Pour technologies/APIs inconnues, utiliser l'agent websearch :
```
Task: subagent_type="websearch"
prompt="Rechercher documentation [technologie] pour [cas d'usage]"
```

### 1.5 CHECKPOINT OBLIGATOIRE

**AVANT de passer à PLAN**, vérifier :

| Question | Réponse requise |
|----------|-----------------|
| Quelle brique ? | [B0/B1/B2/B3/B4] |
| CLAUDE.md lu ? | Oui |
| Fichiers identifiés ? | Liste |
| Patterns existants ? | Décrits |
| Zones d'ombre ? | Aucune / Liste |

**Si zones d'ombre → POSER DES QUESTIONS :**
```
QUESTIONS AVANT DE CONTINUER :

1. [Question technique]
   - Impact : [pourquoi important]
   - Options : A) ... ou B) ...

2. [Question sur le scope]
   - Clarification nécessaire : ...

Merci de répondre avant que je passe au Plan.
```

---

## PHASE 2 : PLAN

### Objectif
Créer un plan d'implémentation validé par l'utilisateur.

### 2.1 Créer la todo list
Utiliser `TodoWrite` pour structurer :
```json
[
  {"content": "Étape 1 : ...", "status": "pending", "activeForm": "..."},
  {"content": "Étape 2 : ...", "status": "pending", "activeForm": "..."}
]
```

### 2.2 Lister les fichiers
**Format obligatoire :**
```
FICHIERS À MODIFIER :
- [ ] /Volumes/.../fichier.py:L42-L67 → Raison
- [ ] /Volumes/.../fichier2.py → Raison

FICHIERS À NE PAS TOUCHER (ISOLATION BRIQUES) :
- /Volumes/appdata/o-gmit/<autres-briques>/ → INTERDIT
```

### 2.3 Identifier les risques
```
POINTS D'ATTENTION :
- [ ] Régression possible sur [fonctionnalité]
- [ ] Impact sur [autre composant]
- [ ] B1 en production → tester avant deploy
```

### 2.4 VALIDATION OBLIGATOIRE

**Présenter le plan et ATTENDRE validation :**
```
PLAN D'IMPLÉMENTATION [Bx] :

Objectif : [Description courte]

Fichiers à modifier :
1. fichier.py → [modification]
2. fichier2.py → [modification]

Étapes :
1. [Action concrète]
2. [Action concrète]
3. [Action concrète]

Risques identifiés :
- [Risque] → Mitigation : [solution]

Tests prévus :
- [Test 1]
- [Test 2]

Valides-tu ce plan ? (oui / non / modifier)
```

**NE PAS PASSER À CODE SANS "oui" EXPLICITE**

---

## PHASE 3 : CODE

### Objectif
Implémenter de manière sûre et incrémentale.

### 3.1 Règles strictes

| Règle | Description |
|-------|-------------|
| UN fichier à la fois | Modifier, vérifier, puis passer au suivant |
| Scope strict | NE JAMAIS dépasser ce qui est prévu dans le Plan |
| Patterns existants | Suivre le style du code existant |
| Pas d'over-engineering | Simple > Complexe |
| **ISOLATION** | **NE JAMAIS toucher aux autres briques** |

### 3.2 Workflow par fichier
```
1. TodoWrite: marquer tâche "in_progress"
2. Read: lire le fichier complet
3. Edit: modifier avec old_string/new_string précis
4. Vérifier syntaxe:
   - Python: python3 -m py_compile fichier.py
   - JS: node --check fichier.js
5. TodoWrite: marquer tâche "completed"
```

### 3.3 Vérifications après modification
```bash
# Syntaxe Python
python3 -m py_compile /Volumes/appdata/o-gmit/<brique>/api/src/fichier.py

# Rebuild Docker (API avec volume = restart suffit)
ssh unraid "docker restart ogmit-<brique>-api"

# Pour workers/dashboards (code copié = rebuild requis)
ssh unraid "docker build -t ogmit-<brique>-dash:latest /mnt/user/appdata/o-gmit/<brique>/dash"
ssh unraid "docker stop ogmit-<brique>-dash && docker rm ogmit-<brique>-dash"
# Puis docker run avec les paramètres (voir Dockge http://192.168.0.1:5001)
```

### 3.4 Anti-patterns à éviter
- **NE PAS** ajouter de features non demandées
- **NE PAS** refactorer du code non lié
- **NE PAS** ajouter de commentaires inutiles
- **NE PAS** créer de fichiers sans nécessité absolue
- **NE PAS** toucher aux autres briques

---

## PHASE 4 : TEST

### Objectif
Valider avec les outils EXISTANTS uniquement.

### 4.1 RÈGLE ABSOLUE
**NE JAMAIS créer de nouveaux tests.**
Utiliser uniquement ce qui existe dans le projet.

### 4.2 Découvrir les tests disponibles
```bash
# Chercher les scripts de test
cat /Volumes/appdata/o-gmit/<brique>/package.json 2>/dev/null | grep -A 20 '"scripts"'
ls /Volumes/appdata/o-gmit/<brique>/tests/ 2>/dev/null

# Chercher pytest config
cat /Volumes/appdata/o-gmit/<brique>/pyproject.toml 2>/dev/null
```

### 4.3 Validations obligatoires
```bash
# 1. Syntaxe
python3 -m py_compile <fichiers modifiés>

# 2. Service démarre
ssh unraid "docker restart ogmit-<brique>-api"
ssh unraid "docker logs ogmit-<brique>-api --tail 20"

# 3. Health check (WiFi = interface principale)
curl -s http://192.168.0.1:<PORT>/health | python3 -m json.tool

# 4. Test fonctionnel manuel (⚠️ Token requis sur /api/*)
curl -s -H "X-API-Token: demo_admin_xxx" http://192.168.0.1:<PORT>/api/<endpoint>
```

### 4.4 Rapport de test obligatoire
```
RÉSULTATS DES TESTS [Bx] :

Vérifications effectuées :
- [x] Syntaxe Python : OK
- [x] Service démarre : OK
- [x] Logs sans erreur : OK
- [x] Health check : OK
- [ ] Tests unitaires : N/A (non configurés)

Fonctionnalités testées :
- [x] [Fonctionnalité 1] : OK
- [x] [Fonctionnalité 2] : OK

Problèmes détectés :
- Aucun

Prêt pour production : OUI / NON
```

### 4.5 Si tests échouent
**RETOUR À PHASE 2 (PLAN)**
- Analyser l'échec
- Ajuster le plan
- Recommencer CODE avec le nouveau plan

---

## CONTRAINTES IMPÉRATIVES (RAPPEL)

### Anti-hallucination
```
OBLIGATOIRE :
- Vérifier existence avec Glob/Grep AVANT de référencer
- NE JAMAIS inventer de fichiers/fonctions
- Citer les lignes exactes (fichier.py:42)
```

### Communication
```
OBLIGATOIRE :
- Expliquer ce qu'on fait et pourquoi
- Signaler les risques potentiels
- DEMANDER validation avant actions impactantes
- NE JAMAIS implémenter sans validation du plan
```

---

## DÉMARRAGE

**Tâche demandée :** $ARGUMENTS

**Commence par PHASE 1 : EXPLORE**

1. Identifie la brique concernée (B0/B1/B2/B3/B4)
2. Lis le CLAUDE.md correspondant
3. Lance l'exploration (agent ou recherche directe)
4. Complète le CHECKPOINT
5. Pose tes questions si nécessaire

**NE PASSE À PLAN QUE SI :**
- Brique identifiée
- CLAUDE.md lu
- Fichiers pertinents identifiés
- Aucune zone d'ombre

**RAPPEL : Tu travailles UNIQUEMENT sur la brique active. B1 est en PRODUCTION.**
