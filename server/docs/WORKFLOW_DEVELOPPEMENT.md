# O-GMIT - Workflow de Développement

**Date:** 2025-12-06
**Version:** 12.0.0

---

## Vue d'ensemble

O-GMIT utilise **deux emplacements** de stockage avec des rôles distincts :

```
┌─────────────────────────────────────────────────────────────────────┐
│  MAC LOCAL                          NAS SYNOLOGY                    │
│  ══════════                         ════════════                    │
│                                                                     │
│  /Users/.../O-GMIT_Master/          /Volumes/O-GMIT_Server/ (SMB)   │
│  └── Repository Git                 └── /volume1/O-GMIT_Server/     │
│      └── Push vers GitHub                                           │
│                                                                     │
│  RÔLE: Backup + Version Control     RÔLE: Production + Docker       │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 1. Rôle de chaque emplacement

### NAS `/Volumes/O-GMIT_Server/` (monté via SMB)

**➜ SOURCE DE VÉRITÉ pour tout le code serveur**

| Dossier | Contenu | Modifiable ? |
|---------|---------|--------------|
| `backup/api/` | API FastAPI Brique 1 | ✅ Éditer ici |
| `backup/dash/` | Dashboard React | ✅ Éditer ici |
| `backup/pwa/` | PWA Agent Web | ✅ Éditer ici |
| `backup/agent/` | **Copie** de l'agent macOS | ⚠️ Copie seulement |
| `hub/` | Prototype Control Center | ✅ Éditer ici |
| `prep/` | Prototype Brique 2 | ✅ Éditer ici |
| `notes/` | Prototype Brique 3 | ✅ Éditer ici |
| `edit/` | Prototype Brique 4 | ✅ Éditer ici |
| `shared/config/` | Configuration | ✅ Éditer ici |
| `shared/data/` | Données runtime | ❌ Ne pas éditer (généré) |
| `docker-compose.yml` | Orchestration | ✅ Éditer ici |

### Mac Local `/Users/.../O-GMIT_Master/`

**➜ SOURCE DE VÉRITÉ pour l'agent macOS + Repository Git**

| Dossier | Contenu | Modifiable ? |
|---------|---------|--------------|
| `agent/` | Agent macOS (développement) | ✅ **MAÎTRE** - Éditer ici |
| `server/` | Miroir du NAS | ❌ Copie seulement (rsync) |
| `docs/` | Documentation | ✅ Sync bidirectionnel |
| `CLAUDE.md` | Instructions Claude | ✅ Éditer ici |

---

## 2. Workflow quotidien

### Modifier le code serveur (API, Dashboard, PWA)

```bash
# 1. Vérifier que le NAS est monté
ls /Volumes/O-GMIT_Server/

# 2. Éditer directement sur le NAS
code /Volumes/O-GMIT_Server/backup/api/src/main.py

# 3. Tester (redémarrer le container)
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api"

# 4. Vérifier les logs
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 50"

# 5. Une fois OK, synchroniser vers Local
rsync -av --exclude 'node_modules' --exclude '__pycache__' --exclude '.git' \
  /Volumes/O-GMIT_Server/ \
  /Users/example/Documents/O-GMIT_Master/server/

# 6. Commit et Push
cd /Users/example/Documents/O-GMIT_Master
git add -A && git commit -m "Description des changements" && git push
```

### Modifier l'agent macOS

```bash
# 1. Éditer sur le Mac local (source de vérité pour l'agent)
code /Users/example/Documents/O-GMIT_Master/agent/src/

# 2. Tester localement
cd /Users/example/Documents/O-GMIT_Master/agent
source venv/bin/activate
python3 src/main.py

# 3. Une fois OK, copier vers NAS (pour avoir une copie déployable)
rsync -av --exclude 'venv' --exclude '__pycache__' \
  /Users/example/Documents/O-GMIT_Master/agent/ \
  /Volumes/O-GMIT_Server/backup/agent/

# 4. Commit et Push
git add -A && git commit -m "Agent: description" && git push
```

---

## 3. Règles critiques

### ❌ NE JAMAIS FAIRE

| Action interdite | Risque |
|------------------|--------|
| Éditer `server/` sur le Mac local | Perte lors du prochain rsync |
| Copier Local → NAS (serveur) | Écrasement du code à jour |
| Push Git sans sync depuis NAS | Code obsolète sur GitHub |
| Éditer `backup/agent/` sur NAS | Sera écrasé par rsync depuis Local |

### ✅ TOUJOURS FAIRE

| Action requise | Raison |
|----------------|--------|
| Vérifier montage NAS avant édition | Éviter édition locale par erreur |
| Sync NAS → Local avant commit | Avoir le code à jour |
| Tester sur Docker avant commit | Éviter commits cassés |

---

## 4. Synchronisation

### Sens unique : NAS → Local (pour le serveur)

```bash
# Synchroniser tout le code serveur vers Local
rsync -av --delete \
  --exclude 'node_modules' \
  --exclude '__pycache__' \
  --exclude 'venv' \
  --exclude '.git' \
  --exclude 'shared/data/' \
  /Volumes/O-GMIT_Server/ \
  /Users/example/Documents/O-GMIT_Master/server/
```

### Sens unique : Local → NAS (pour l'agent)

```bash
# Synchroniser l'agent vers NAS
rsync -av --delete \
  --exclude 'venv' \
  --exclude '__pycache__' \
  --exclude '.git' \
  /Users/example/Documents/O-GMIT_Master/agent/ \
  /Volumes/O-GMIT_Server/backup/agent/
```

---

## 5. Structure finale attendue

### Sur le NAS (Production)

```
/Volumes/O-GMIT_Server/
├── backup/           # Brique 1 - Backup
│   ├── api/          # ← Éditer ici
│   ├── dash/         # ← Éditer ici
│   ├── pwa/          # ← Éditer ici
│   └── agent/        # Copie (source = Mac local)
├── hub/              # Brique 0 - Control Center
├── prep/             # Brique 2 - Preparation
├── notes/            # Brique 3 - Notes
├── edit/             # Brique 4 - Edit
├── shared/
│   ├── config/       # Configuration
│   └── data/         # Runtime (ne pas versionner)
├── docs/             # Documentation
└── docker-compose.yml
```

### Sur le Mac (Git)

```
/Users/.../O-GMIT_Master/
├── agent/            # ← MAÎTRE - Éditer ici
├── server/           # Copie du NAS (rsync)
├── docs/             # Documentation
├── CLAUDE.md
└── .git/             # Repository Git
```

---

## 6. Accès au NAS

### Via SMB (lecture/écriture fichiers)

Monté automatiquement sur `/Volumes/O-GMIT_Server/`

### Via SSH (commandes Docker, logs)

```bash
# Alias configuré
ssh nas-ogmit

# Équivalent
ssh -i ~/.ssh/id_ogmit -p 2222 remi@192.168.1.200
```

### Commandes Docker courantes

```bash
# État des containers
ssh nas-ogmit "sudo /usr/local/bin/docker ps"

# Logs
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-backup-api --tail 100"

# Redémarrer
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-backup-api"

# Rebuild + restart
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose build backup-api"
ssh nas-ogmit "cd /volume1/O-GMIT_Server && sudo /usr/local/bin/docker-compose up -d backup-api"
```
