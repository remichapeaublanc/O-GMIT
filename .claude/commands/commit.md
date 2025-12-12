---
description: Commit rapide avec message conventionnel et push
argument-hint: [message-optionnel]
model: haiku
---

# Commit Rapide O-GMIT

Commit automatisé avec conventions de message et push immédiat.
Inspiré d'AIBlueprint - Priorité : **Speed > Detail**

---

## CONVENTIONS DE COMMIT O-GMIT

### Préfixes
| Préfixe | Usage |
|---------|-------|
| `feat:` | Nouvelle fonctionnalité |
| `fix:` | Correction de bug |
| `update:` | Amélioration existante |
| `refactor:` | Refactoring sans changement fonctionnel |
| `docs:` | Documentation uniquement |
| `style:` | Formatage, pas de changement de code |
| `test:` | Ajout/modification de tests |
| `chore:` | Maintenance, dépendances |

### Format du message
```
<prefix>: <description courte en minuscules>
```

**Règles :**
- UNE SEULE LIGNE - pas de body
- Maximum 50 caractères
- Minuscules après le préfixe
- Pas de point final
- Verbe au présent ("add" pas "added")

### Exemples
```
feat: add job pause functionality
fix: resolve memory leak in polling
update: improve error handling in api
refactor: simplify file validation logic
docs: update readme installation steps
```

---

## WORKFLOW

### Étape 1 : Analyser les changements

```bash
# Vérifier les changements en attente
git status --short

# Différences détaillées
git diff --stat
```

**Si aucun changement → STOP avec message "Rien à commiter"**

### Étape 2 : Identifier le type de changement

Analyser les fichiers modifiés pour déterminer :
- Le préfixe approprié (feat/fix/update/etc.)
- La brique concernée (si applicable)
- Une description concise

### Étape 3 : Proposer le commit

---

## FORMAT DE SORTIE

```
COMMIT RAPIDE

Changements détectés :
- [M] server/backup/api/src/main.py
- [A] server/backup/api/src/utils.py

Brique(s) concernée(s) : B1 Backup

Message proposé :
  fix: resolve job status update issue

Confirmes-tu ce commit et push ? (oui / non / modifier)
```

---

## EXÉCUTION (après confirmation)

```bash
# Ajouter tous les fichiers
git add -A

# Commit
git commit -m "$(cat <<'EOF'
<message>

🤖 Generated with [Claude Code](https://claude.com/claude-code)

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>
EOF
)"

# Push immédiat
git push origin main

# Vérification
git status
```

---

## RÈGLES

1. **NE JAMAIS commiter sans confirmation** de l'utilisateur
2. **Message court** - une ligne, 50 chars max
3. **Push immédiat** après commit validé
4. **Vérifier le succès** avec git status après push

---

## CAS PARTICULIERS

### Message fourni par l'utilisateur
Si `$ARGUMENTS` contient un message :
- L'utiliser directement (ajouter préfixe si manquant)
- Demander confirmation quand même

### Plusieurs briques modifiées
```
update: sync changes across B1 and B2
```

### Commit d'urgence (hotfix)
```
fix: critical hotfix for production issue
```

---

## DÉMARRAGE

**Message fourni :** $ARGUMENTS

1. Analyse les changements (git status/diff)
2. Détermine le préfixe approprié
3. Propose le message de commit
4. Attend confirmation
5. Commit + push si validé
