---
description: Synchronisation NAS vers Mac local puis commit/push Git
argument-hint: [message-commit-optionnel]
model: haiku
---

# Synchronisation Git O-GMIT

Workflow complet de synchronisation :
1. NAS (source de vérité) → Mac local
2. Git status/diff
3. Commit et push (si demandé)

---

## ARCHITECTURE DE SYNCHRONISATION

```
┌─────────────────────────────────────────────────────────────────┐
│                    FLUX DE SYNCHRONISATION                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  SOURCE DE VÉRITÉ (NAS Unraid)                                  │
│  /Volumes/appdata/o-gmit/                                       │
│  ├── backup/    (B1)                                            │
│  ├── prep/      (B2)                                            │
│  ├── notes/     (B3)                                            │
│  ├── edit/      (B4)                                            │
│  ├── hub/       (B0)                                            │
│  └── shared/                                                    │
│           │                                                     │
│           │ rsync                                               │
│           ▼                                                     │
│  MAC LOCAL (pour Git)                                           │
│  /Users/.../O-GMIT_Master/server/                               │
│           │                                                     │
│           │ git add/commit/push                                 │
│           ▼                                                     │
│  GITHUB                                                         │
│  github.com/remichapeaublanc/O-GMIT                             │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## WORKFLOW

### Étape 1 : Vérifier le montage NAS

```bash
# Vérifier que le NAS est monté (via Thunderbolt SMB)
ls /Volumes/appdata/o-gmit/ > /dev/null 2>&1 && echo "NAS monté" || echo "NAS NON MONTÉ"
```

**Si NAS non monté → STOP et informer l'utilisateur.**

### Étape 2 : Synchroniser NAS → Mac

```bash
# Sync du code serveur (exclut les fichiers lourds/temporaires)
rsync -av --delete \
  --exclude 'node_modules' \
  --exclude '__pycache__' \
  --exclude 'venv' \
  --exclude '.venv' \
  --exclude '*.pyc' \
  --exclude '.DS_Store' \
  --exclude 'logs/' \
  --exclude '*.log' \
  --exclude 'data/*.db' \
  --exclude 'data/*.json' \
  /Volumes/appdata/o-gmit/ \
  /Users/example/Documents/O-GMIT_Master/server/
```

### Étape 3 : Afficher les changements

```bash
# Se positionner dans le repo Git
cd /Users/example/Documents/O-GMIT_Master

# Status Git
git status

# Diff résumé
git diff --stat
```

### Étape 4 : Rapport de synchronisation

---

## FORMAT DE SORTIE OBLIGATOIRE

```
SYNCHRONISATION O-GMIT

1. État NAS :
   - [x] NAS monté : OK
   - [x] Connexion : OK

2. Rsync NAS → Mac :
   - [x] Fichiers synchronisés : XX fichiers
   - [x] Taille transférée : XX MB
   - [x] Durée : X secondes

3. État Git :
   - Branche : main
   - Fichiers modifiés : XX
   - Fichiers ajoutés : XX
   - Fichiers supprimés : XX

4. Changements détectés :
   [Liste des fichiers modifiés groupés par brique]

   B1 Backup :
   - server/backup/api/src/fichier.py

   B2 Prep :
   - server/prep/api/src/autre.py

Veux-tu que je crée un commit ? (oui / non)
Si oui, quel message de commit ?
```

---

## ÉTAPE 5 : COMMIT (si demandé)

**ATTENDRE la validation de l'utilisateur avant de commiter.**

```bash
# Ajouter tous les fichiers
git add -A

# Commit avec message
git commit -m "$(cat <<'EOF'
[Message fourni par l'utilisateur]

🤖 Generated with [Claude Code](https://claude.com/claude-code)

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>
EOF
)"

# Push
git push origin main
```

---

## RÈGLES IMPORTANTES

1. **NE JAMAIS commiter sans validation explicite**
2. **Vérifier le NAS monté AVANT rsync**
3. **Exclure les fichiers sensibles** (.env, credentials, data/*.db)
4. **Grouper les changements par brique** dans le rapport
5. **Proposer un message de commit descriptif** si non fourni

---

## GESTION DES ERREURS

### NAS non monté
```
ERREUR : Le NAS n'est pas monté.

Actions possibles :
1. Monter le NAS via Finder (Cmd+K → smb://10.10.1.1/appdata)
2. Vérifier la connexion Thunderbolt (10.10.1.1) ou WiFi (192.168.0.1)
3. Relancer la commande après montage
```

### Conflit Git
```
ERREUR : Conflit Git détecté.

Actions possibles :
1. git pull origin main (récupérer les changements distants)
2. Résoudre les conflits manuellement
3. Relancer la synchronisation
```

---

## DÉMARRAGE

**Message de commit (optionnel) :** $ARGUMENTS

1. Vérifie le montage NAS
2. Lance rsync NAS → Mac
3. Affiche le rapport Git
4. Propose le commit (si changements)

**Note : Aucun commit sans accord explicite.**
