# Guide de Travail Efficace avec Claude Code sur O-GMIT

**Version:** 1.0.0
**Date:** 2025-12-09

Ce guide explique comment travailler efficacement avec Claude Code sur le projet O-GMIT en utilisant l'architecture multi-CLAUDE.md pour éviter les régressions.

---

## 1. Le Principe Fondamental

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    UNE BRIQUE = UN CONTEXTE = UNE SESSION              │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  Quand tu travailles sur une brique, tu dois :                          │
│                                                                         │
│  1. Indiquer la brique avec un PRÉFIXE                                  │
│  2. Rester sur cette brique pendant toute la session                    │
│  3. Ne PAS mélanger plusieurs briques dans la même demande              │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Les Préfixes de Contexte

| Préfixe | Brique | Fichiers concernés |
|---------|--------|-------------------|
| `[B0 HUB]` | Hub | `/Volumes/O-GMIT_Server/hub/` |
| `[B1 BACKUP]` | Backup | `/Volumes/O-GMIT_Server/backup/` |
| `[B2 PREP]` | Prep | `/Volumes/O-GMIT_Server/prep/` |
| `[B3 NOTES]` | Notes | `/Volumes/O-GMIT_Server/notes/` |
| `[B4 EDIT]` | Edit | `/Volumes/O-GMIT_Server/edit/` |
| `[AGENT]` | Agent macOS | `/Users/.../O-GMIT_Master/agent/` |
| `[GLOBAL]` | Multi-briques | Demander avant de toucher |

---

## 3. Exemples de Bonnes Pratiques

### ✅ BON : Une brique, une demande claire

```
[B1 BACKUP] Le dashboard n'affiche pas le device_id des agents.
Peux-tu vérifier les logs et me dire d'où vient le problème ?
```

```
[AGENT] L'agent ne détecte plus les cartes SD.
Voici l'erreur dans le terminal : [erreur]
```

```
[B2 PREP] Je veux ajouter un nouveau codec pour les proxies.
Propose-moi une solution.
```

### ❌ MAUVAIS : Mélange de briques

```
❌ "Corrige le bug dans l'API backup et aussi met à jour le pipeline prep"
   → Risque de régression croisée

❌ "Ajoute une fonctionnalité dans toutes les briques"
   → Faire une demande par brique
```

### ✅ SOLUTION : Séparer les demandes

```
Session 1 : [B1 BACKUP] Corrige le bug dans l'API
Session 2 : [B2 PREP] Met à jour le pipeline
```

---

## 4. Workflow Anti-Régression

### Avant de demander une modification

```
1. IDENTIFIER la brique concernée
   → Quel dossier ? Quel container ?

2. VÉRIFIER l'état actuel
   → Le service fonctionne-t-il ?
   → Y a-t-il des erreurs dans les logs ?

3. DÉCRIRE le problème précisément
   → Qu'est-ce qui ne marche pas ?
   → Quel est le comportement attendu ?
   → Quel est le comportement actuel ?

4. DONNER LE CONTEXTE
   → Logs d'erreur
   → Étapes pour reproduire
   → Dernière modification connue
```

### Pendant la modification

```
1. CLAUDE PROPOSE avant de modifier
   → Pas de modification sans validation

2. VALIDER explicitement
   → "oui", "vas-y", "ok", "fais-le"

3. MODIFIER un fichier à la fois
   → Pas de changements en cascade

4. TESTER après chaque modification
   → Vérifier les logs
   → Tester la fonctionnalité
```

### Après la modification

```
1. VÉRIFIER que ça marche
   → Logs propres ?
   → Fonctionnalité OK ?

2. VÉRIFIER les effets de bord
   → Les autres fonctions marchent-elles encore ?

3. DOCUMENTER si nécessaire
   → Mettre à jour le CLAUDE.md de la brique si changement majeur
```

---

## 5. Commandes de Vérification Rapide

### Avant toute session de travail

```bash
# Vérifier que le NAS est monté
ls /Volumes/O-GMIT_Server/

# Vérifier l'état des containers
ssh nas-ogmit "sudo /usr/local/bin/docker ps --format 'table {{.Names}}\t{{.Status}}'"

# Vérifier qu'il n'y a pas d'erreurs récentes
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 20 | grep -E 'ERROR|WARNING'"
```

### Par brique

```bash
# B1 Backup
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 50"
curl -s http://192.168.1.200:9001/api/health | python3 -m json.tool

# B2 Prep
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-prep-api --tail 50"

# Agent
cd /Users/example/Documents/O-GMIT_Master/agent
python3 -c "import src.main; print('OK')"
```

---

## 6. Règles d'Or Anti-Régression

### Règle 1 : Une modification = Un test

```
Après CHAQUE modification, même mineure :
1. Redémarrer le service si nécessaire
2. Vérifier les logs (pas d'erreur)
3. Tester la fonctionnalité modifiée
4. Tester une fonctionnalité connexe
```

### Règle 2 : Logs AVANT Code

```
Quand quelque chose ne marche pas :
1. D'ABORD regarder les logs Docker
2. ENSUITE vérifier les données (tasks.json, API response)
3. ENFIN regarder le code

Ne JAMAIS modifier le code "au hasard" pour "voir si ça marche"
```

### Règle 3 : Petit changement > Gros changement

```
Préférer :
✅ 5 petites modifications testées individuellement
❌ 1 grosse modification qui change tout

Si un gros refactoring est nécessaire :
1. Le planifier ensemble
2. Le découper en étapes
3. Valider chaque étape
```

### Règle 4 : Pas de "tant qu'on y est"

```
❌ "Je corrige le bug ET j'améliore le code à côté"
✅ "Je corrige le bug. Point."

Les améliorations se font dans une session dédiée.
```

### Règle 5 : Documenter les changements critiques

```
Si modification de :
- Un endpoint API (ajout/suppression/modification)
- Un modèle de données (Pydantic, JSON, SQLite)
- Une logique métier (identification carte, statuts job)

→ Mettre à jour le CLAUDE.md de la brique concernée
```

---

## 7. Template de Demande Idéale

```markdown
[B1 BACKUP]

## Problème
Le dashboard n'affiche pas le nom du cadreur dans les jobs.

## Comportement attendu
La colonne "Opérateur" devrait afficher le nom (ex: "REMI")

## Comportement actuel
La colonne affiche "undefined" ou est vide

## Logs/Erreurs
[coller ici les logs pertinents]

## Étapes pour reproduire
1. Créer un job avec opérateur "REMI"
2. Regarder le dashboard
3. La colonne Opérateur est vide

## Ce que j'ai déjà vérifié
- L'API renvoie bien operator: "REMI" (vérifié avec curl)
- Le problème semble être côté Dashboard
```

---

## 8. Quand Demander une Nouvelle Session

```
CHANGER DE SESSION si :
- Tu passes à une autre brique
- Tu veux faire un refactoring majeur
- Le contexte devient trop long/confus
- On a fait beaucoup de modifications

GARDER LA MÊME SESSION si :
- Tu continues sur la même brique
- Tu debugges un problème lié
- Tu testes ce qu'on vient de modifier
```

---

## 9. Checklist Avant Commit

```
□ Les logs Docker sont propres (pas d'erreur)
□ La fonctionnalité modifiée fonctionne
□ Les fonctionnalités connexes fonctionnent encore
□ Le code est sur le NAS (source de vérité)
□ Le code est synchronisé vers Mac local
□ Le CLAUDE.md de la brique est à jour (si changement majeur)
```

---

## 10. En Cas de Régression

```
SI quelque chose casse après une modification :

1. NE PAS PANIQUER
2. Donner les logs d'erreur à Claude
3. Dire quelle était la dernière modification
4. On peut toujours git revert si nécessaire

CLAUDE PEUT :
- Annuler la dernière modification
- Chercher dans l'historique Git
- Restaurer un fichier spécifique
```

---

## 11. Structure des CLAUDE.md par Brique

Chaque brique a son propre fichier de contexte :

| Fichier | Contenu |
|---------|---------|
| `/Volumes/O-GMIT_Server/CLAUDE.md` | Global : vision, règles, inter-briques |
| `/Volumes/O-GMIT_Server/backup/CLAUDE.md` | B1 Backup : architecture, endpoints, logique |
| `/Volumes/O-GMIT_Server/prep/CLAUDE.md` | B2 Prep : pipeline, proxy factory |
| `/Volumes/O-GMIT_Server/notes/CLAUDE.md` | B3 Notes : PWA offline-first |
| `/Volumes/O-GMIT_Server/edit/CLAUDE.md` | B4 Edit : XML generator |
| `/Volumes/O-GMIT_Server/hub/CLAUDE.md` | B0 Hub : monitoring |
| `/Users/.../agent/CLAUDE.md` | Agent macOS (exception) |

---

## Résumé en 3 points

1. **Préfixe obligatoire** : `[B1 BACKUP]`, `[B2 PREP]`, etc.
2. **Logs d'abord** : Toujours vérifier les logs avant de modifier le code
3. **Valider avant** : Claude propose, tu valides, Claude modifie

---

*Document créé le 2025-12-09*
