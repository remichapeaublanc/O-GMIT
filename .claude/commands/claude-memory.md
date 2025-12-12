---
description: Gestion du contexte pour sessions longues - ajoute des notes au CLAUDE.md
argument-hint: [add|show|clear] [note à ajouter]
model: haiku
---

# Claude Memory - Gestion du Contexte

Gère les notes de session pour maintenir le contexte sur les longues sessions.
Stocke les décisions, l'état du travail et les informations à retenir.

---

## COMMANDES DISPONIBLES

| Commande | Usage | Description |
|----------|-------|-------------|
| `add` | `/claude-memory add Décision prise sur X` | Ajoute une note |
| `show` | `/claude-memory show` | Affiche les notes actuelles |
| `clear` | `/claude-memory clear` | Efface les notes de session |

---

## STOCKAGE

Les notes sont stockées dans un fichier dédié :
```
/Users/example/Documents/O-GMIT_Master/.claude/session-notes.md
```

**Format du fichier :**
```markdown
# Notes de Session O-GMIT

Dernière mise à jour : [timestamp]

## Brique active
[Bx] - [Nom]

## Décisions prises
- [Date] : [Décision 1]
- [Date] : [Décision 2]

## État du travail
- [x] Tâche complétée
- [ ] Tâche en cours

## Notes importantes
- [Note 1]
- [Note 2]

## Fichiers clés
- fichier.py : [rôle]
```

---

## WORKFLOW

### `add` - Ajouter une note

1. Lire le fichier session-notes.md (ou créer si n'existe pas)
2. Ajouter la note avec timestamp
3. Sauvegarder

**Exemples :**
```
/claude-memory add Décidé d'utiliser SQLite pour le cache
/claude-memory add B2: Pipeline proxy en 3 étapes validé
/claude-memory add ATTENTION: Ne pas toucher à polling.py
```

### `show` - Afficher les notes

1. Lire le fichier session-notes.md
2. Afficher le contenu formaté

**Sortie :**
```
NOTES DE SESSION

Brique active : B2 Prep
Dernière mise à jour : il y a 15 minutes

Décisions :
- Pipeline en 3 étapes (scan → meta → proxy)
- Utilisation de SQLite pour la queue

Notes :
- Ne pas modifier le worker pendant les tests
- API v2 préférée à v1

Fichiers importants :
- prep/api/src/pipeline.py (logique principale)
- prep/worker/worker.py (traitement FFmpeg)
```

### `clear` - Effacer les notes

1. Demander confirmation
2. Réinitialiser le fichier

---

## TYPES DE NOTES SUGGÉRÉES

### Décisions techniques
```
/claude-memory add Choix: utiliser asyncio pour le polling
/claude-memory add Architecture: workers séparés pour proxy et meta
```

### Points d'attention
```
/claude-memory add ATTENTION: B1 en production, ne pas toucher
/claude-memory add TODO: Refactorer la gestion des erreurs
```

### État du travail
```
/claude-memory add FAIT: Endpoint /api/v2/stats fonctionnel
/claude-memory add EN COURS: Système de pause des workers
```

### Contexte métier
```
/claude-memory add Le client veut des proxies en H264 CRF 23
/claude-memory add Format XML: FCP7 uniquement, pas Premiere
```

---

## UTILISATION AUTOMATIQUE

Cette commande peut être utilisée automatiquement par `/epct` pour :
- Sauvegarder les décisions du Plan
- Noter les fichiers modifiés
- Garder trace de la progression

---

## FORMAT DE SORTIE

### Pour `add`
```
NOTE AJOUTÉE

"[Contenu de la note]"

Session notes : X notes enregistrées
Dernière note : il y a quelques secondes
```

### Pour `show`
```
NOTES DE SESSION O-GMIT

Brique : [Bx]
Notes : X entrées
Dernière MàJ : [timestamp]

[Contenu formaté des notes]
```

### Pour `clear`
```
NOTES EFFACÉES

Les notes de session ont été réinitialisées.
Nouvelle session prête.
```

---

## DÉMARRAGE

**Action demandée :** $ARGUMENTS

1. Parse la commande (add/show/clear)
2. Exécute l'action correspondante
3. Affiche la confirmation

**Fichier de stockage :** `.claude/session-notes.md`
