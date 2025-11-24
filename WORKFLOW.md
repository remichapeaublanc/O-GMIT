# 🚀 Workflow Quotidien O-GMIT

## Démarrage
```bash
# Lance l'environnement complet
ogmit
```

Dans VS Code :
1. Terminal Claude Code Chat (bas gauche) : Déjà lancé automatiquement
2. Terminal normal (bas droite) : Pour les commandes ponctuelles

---

## Commandes Fréquentes

### Git (Terminal normal)
```bash
git status              # Voir les modifications
git add .               # Ajouter tous les fichiers
git commit -m "message" # Commit
git push                # Envoyer sur GitHub
```

### Tests Agent (Terminal normal)
```bash
cd agent
python3 src/main.py     # Lance l'agent
```

### Serveur NAS (Terminal normal)
```bash
ssh nas-ogmit           # Connexion SSH
docker-compose restart  # Redémarrer conteneurs
docker logs -f o-gmit-api  # Voir logs
exit                    # Quitter SSH
```

---

## Développement avec Claude Code

### Session Typique
```
> Bonjour Claude ! Je veux ajouter [FONCTIONNALITÉ]. 
> Peux-tu analyser le code et me proposer une solution ?

[Claude analyse]

> Parfait, applique les changements.

[Claude modifie les fichiers]

> Crée un test pour vérifier que ça fonctionne.

[Claude crée le test]

> Lance le test.

[Claude exécute]

> Génial ! Commit avec un message approprié et push.

[Claude fait le commit et push]
```

### Commandes Utiles dans Claude Chat
```
/help       - Aide
/clear      - Efface l'historique
/files      - Liste les fichiers
/search XYZ - Cherche dans le projet
exit        - Quitte Claude
```

---

## Raccourcis VS Code

| Raccourci | Action |
|-----------|--------|
| `Cmd+P` | Recherche fichier |
| `Cmd+Shift+P` | Palette commandes |
| `Cmd+J` | Toggle terminal |
| `Cmd+B` | Toggle explorateur |
| `Cmd+Shift+F` | Recherche globale |
| `Cmd+/` | Commenter |
| `F2` | Renommer variable |

---

## Fin de Journée

1. Commit final (si modifications)
2. Push sur GitHub
3. `exit` dans Claude Chat
4. Ferme VS Code

