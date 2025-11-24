# 📥 O-GMIT v9.0 Beta - Installation via Git (Mode Développeur)

**Pour qui** : Beta testeurs qui veulent recevoir les mises à jour facilement
**Prérequis** : Git installé + Accès au repo GitHub privé

---

## ⚙️ **Prérequis**

### **1. Git**
```bash
# Vérifier si Git est installé
git --version

# Si absent, installer via Homebrew
brew install git
```

### **2. Accès GitHub**

Vous devez avoir reçu une **invitation** au repo privé :
- **Repo** : https://github.com/remichapeaublanc/O-GMIT
- **Invitation** : Vérifiez vos emails GitHub

---

## 🚀 **Installation Initiale**

### **Étape 1 : Cloner le Repo**

```bash
# Aller dans le dossier où vous voulez installer O-GMIT
cd ~/Documents

# Cloner le repo (HTTPS)
git clone https://github.com/remichapeaublanc/O-GMIT.git
cd O-GMIT/agent

# OU avec SSH (si vous avez une clé SSH configurée)
git clone git@github.com:remichapeaublanc/O-GMIT.git
cd O-GMIT/agent
```

**Première fois avec GitHub ?**
- Vous devrez vous authentifier
- Username : Votre nom d'utilisateur GitHub
- Password : **Personal Access Token** (pas votre mot de passe!)
  - Créez-en un ici : https://github.com/settings/tokens
  - Permissions : `repo` (accès complet aux repos privés)

### **Étape 2 : Installation des Dépendances**

```bash
# Créer environnement Python isolé
python3 -m venv venv

# Activer l'environnement
source venv/bin/activate

# Installer les dépendances
pip install -r requirements.txt
```

### **Étape 3 : Configuration**

```bash
# Copier le template
cp .env.template .env

# Éditer avec vos paramètres
nano .env  # ou open -e .env
```

**Configuration .env** :
```ini
# Adresse NAS
API_BASE_URL=http://192.168.1.200:9000  # Local
# API_BASE_URL=http://100.64.0.1:9000  # VPN Tailscale

# VOTRE TOKEN (fourni par l'admin)
API_TOKEN=beta_testeurX_xxxxxxxxxxxxx

# Identifiant de votre Mac
AGENT_ID=MacBook-VotreNom-xxxx

# Point de montage NAS
NAS_LOCAL_MOUNT=/Volumes/O-GMIT_Data

# Autres
TRANSFER_MODE=LOCAL
LOG_TO_FILE=TRUE
LOG_LEVEL=INFO
```

### **Étape 4 : Premier Démarrage**

```bash
# Démarrer l'agent
./start_agent.sh
```

✅ **Installation terminée !**

---

## 🔄 **Mises à Jour (Très Simple !)**

### **Méthode Automatique** (Recommandé)

```bash
cd ~/Documents/O-GMIT/agent
./update.sh
```

Le script :
- ✅ Sauvegarde votre `.env`
- ✅ Télécharge les dernières modifications
- ✅ Restaure votre `.env`
- ✅ Met à jour les dépendances Python si nécessaire
- ✅ Affiche les changements

### **Méthode Manuelle**

```bash
# Sauvegarder votre config
cp .env .env.backup

# Mettre à jour
git pull origin main

# Restaurer votre config
cp .env.backup .env

# Si requirements.txt a changé
pip install -r requirements.txt

# Redémarrer l'agent
./start_agent.sh
```

---

## 📋 **Voir les Changements Avant de Mettre à Jour**

```bash
# Vérifier s'il y a des mises à jour
git fetch origin
git log HEAD..origin/main --oneline

# Voir les détails d'une mise à jour
git show <commit-hash>

# Voir les fichiers modifiés
git diff HEAD..origin/main --name-only
```

---

## 🔙 **Rollback (Revenir en Arrière)**

Si une mise à jour pose problème :

```bash
# Voir l'historique
git log --oneline -10

# Revenir à une version précédente
git checkout <commit-hash>

# Ou revenir d'un commit en arrière
git checkout HEAD~1

# Pour revenir à la dernière version
git checkout main
git pull
```

---

## 🆚 **Git vs ZIP - Quand Utiliser Quoi ?**

| Scénario | Recommandation |
|----------|----------------|
| **Première installation** | Git (si à l'aise) ou ZIP (plus simple) |
| **Mises à jour fréquentes** | ✅ **Git** (`./update.sh`) |
| **Pas de Git installé** | ✅ **ZIP** (plus simple) |
| **Testeur technique** | ✅ **Git** (meilleures fonctionnalités) |
| **Testeur non-technique** | ✅ **ZIP** (plus accessible) |
| **Contribution au code** | ✅ **Git** (obligatoire) |

---

## ❓ **FAQ Git Mode**

### **J'ai modifié des fichiers par erreur**

```bash
# Voir ce qui a changé
git status

# Annuler les modifications
git reset --hard HEAD
```

### **Git me demande de "commit" avant de pull**

```bash
# Sauvegarder vos modifications
git stash

# Mettre à jour
git pull origin main

# Récupérer vos modifications
git stash pop
```

### **J'ai un conflit lors du pull**

```bash
# Voir les fichiers en conflit
git status

# Choisir de garder la version du repo (recommandé)
git checkout --theirs <fichier-en-conflit>

# Finaliser
git add .
git commit -m "Résolu conflits"
```

### **Comment savoir si je suis à jour ?**

```bash
git fetch origin
git status

# Si affiché: "Your branch is up to date" → ✅ À jour
# Si affiché: "behind" → ⚠️ Mise à jour disponible
```

---

## 🔒 **Sécurité**

### **Fichiers Protégés (Jamais dans Git)**

Ces fichiers sont dans `.gitignore` et ne seront **jamais** uploadés :
- ✅ `.env` (votre token)
- ✅ `agent.log` (logs)
- ✅ `tokens.yaml` (serveur)

### **Vérifier Avant de Push (si vous contribuez)**

```bash
# Voir ce qui sera envoyé
git status
git diff

# VÉRIFIER qu'il n'y a pas de secrets
git diff | grep -i "token\|password\|secret"
```

---

## 📞 **Support**

**Problème avec Git ?**
- Contactez l'admin : remi@exemple.com
- Vous pouvez toujours passer en mode ZIP si Git est trop complexe

---

## 🎓 **Ressources Git**

**Débutant avec Git ?**
- Guide officiel : https://git-scm.com/book/fr/v2
- Tutoriel interactif : https://learngitbranching.js.org/?locale=fr_FR
- Cheat sheet : https://training.github.com/downloads/fr/github-git-cheat-sheet/

**Commandes essentielles** :
```bash
git status          # État actuel
git log             # Historique
git pull            # Télécharger mises à jour
git checkout <hash> # Revenir à une version
```

---

**Bon beta testing avec Git !** 🚀
