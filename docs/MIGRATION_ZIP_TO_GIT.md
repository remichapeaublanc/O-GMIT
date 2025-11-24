# 🔄 Migration ZIP → Git (Mode Développeur)

**Pour qui** : Beta testeurs qui ont installé O-GMIT depuis le ZIP et veulent passer en mode Git pour des mises à jour plus simples

**Temps requis** : ~5 minutes

---

## 🤔 **Pourquoi Migrer ?**

| Mode ZIP (Actuel) | Mode Git (Recommandé) |
|-------------------|----------------------|
| ❌ Télécharger le ZIP à chaque update | ✅ Mise à jour en 1 commande : `./update.sh` |
| ❌ Devoir reconfigurer `.env` à chaque fois | ✅ Configuration préservée automatiquement |
| ❌ Risque de perdre des logs | ✅ Vos fichiers locaux sont protégés |
| ⚠️ Pas d'historique des versions | ✅ Rollback facile si problème |

**TL;DR** : Git = Mises à jour ultra rapides sans perdre votre config

---

## ⚙️ **Prérequis**

### **1. Git Installé**
```bash
# Vérifier
git --version

# Installer si absent
brew install git
```

### **2. Accès GitHub**
Vous devez avoir reçu une **invitation** au repo privé :
- **Repo** : https://github.com/remichapeaublanc/O-GMIT
- Vérifiez vos emails GitHub pour accepter l'invitation

---

## 🚀 **Migration en 3 Étapes**

### **Étape 1 : Sauvegarde (Important !)**

```bash
# Aller dans votre installation actuelle
cd ~/Documents/O-GMIT_Beta_v9.0/agent  # Adaptez si différent

# Sauvegarder votre configuration
cp .env ~/.env.ogmit.backup

# Optionnel : Sauvegarder vos logs
cp agent.log ~/agent.log.backup 2>/dev/null || true
```

✅ **Votre config est sauvegardée dans votre dossier personnel**

---

### **Étape 2 : Cloner le Repo Git**

```bash
# Retourner dans Documents
cd ~/Documents

# Renommer l'ancien dossier (pour ne pas le perdre)
mv O-GMIT_Beta_v9.0 O-GMIT_Beta_v9.0_OLD

# Cloner le repo Git
git clone https://github.com/remichapeaublanc/O-GMIT.git
cd O-GMIT/agent
```

**Première fois avec GitHub ?**
- Vous devrez vous authentifier
- Username : Votre nom d'utilisateur GitHub
- Password : **Personal Access Token** (PAS votre mot de passe!)
  - Créez-en un ici : https://github.com/settings/tokens
  - Permissions requises : `repo` (accès complet aux repos privés)

---

### **Étape 3 : Restaurer Votre Config**

```bash
# Vous êtes maintenant dans ~/Documents/O-GMIT/agent

# Restaurer votre .env
cp ~/.env.ogmit.backup .env

# Installer les dépendances (si venv n'existe pas)
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Vérifier que tout fonctionne
./start_agent.sh
```

✅ **Migration terminée !**

---

## 🎉 **Résultat : Mises à Jour Ultra Simples**

Désormais, pour toute mise à jour :

```bash
cd ~/Documents/O-GMIT/agent
./update.sh
```

Le script fait **TOUT automatiquement** :
- ✅ Sauvegarde votre `.env`
- ✅ Télécharge les nouveautés
- ✅ Restaure votre config
- ✅ Met à jour Python si besoin
- ✅ Affiche les changements

**Fini les téléchargements manuels !**

---

## 🧹 **Nettoyage (Optionnel)**

Une fois que vous avez vérifié que tout fonctionne bien :

```bash
# Supprimer l'ancien dossier ZIP
rm -rf ~/Documents/O-GMIT_Beta_v9.0_OLD

# Supprimer la sauvegarde temporaire
rm ~/.env.ogmit.backup
```

---

## 🔙 **Rollback (Si Problème)**

Si vous voulez revenir en arrière :

### **Option A : Revenir à l'ancien dossier ZIP**
```bash
cd ~/Documents
mv O-GMIT O-GMIT_GIT  # Renommer le Git
mv O-GMIT_Beta_v9.0_OLD O-GMIT_Beta_v9.0  # Restaurer l'ancien
cd O-GMIT_Beta_v9.0/agent
./start_agent.sh
```

### **Option B : Revenir à une version Git précédente**
```bash
cd ~/Documents/O-GMIT/agent
git log --oneline -5  # Voir les 5 dernières versions
git checkout <commit-hash>  # Revenir à une version
./start_agent.sh
```

---

## ❓ **FAQ Migration**

### **Est-ce que je vais perdre mes données ?**
❌ **Non.** Les données sont sur le NAS, pas sur votre Mac. Cette migration ne concerne que le logiciel agent.

### **Et si je rate la migration ?**
✅ L'ancien dossier ZIP est renommé (pas supprimé), vous pouvez toujours revenir en arrière.

### **Git est-il obligatoire pour continuer les tests ?**
❌ **Non.** Le mode ZIP continuera de fonctionner. Git est juste plus pratique.

### **Je peux migrer au milieu d'un test ?**
⚠️ **Attendez la fin.** Si vous avez une copie en cours, laissez-la finir avant de migrer.

### **J'ai modifié des fichiers Python par erreur**
```bash
# Annuler toutes vos modifications
git reset --hard HEAD
```

### **Git me demande de "commit" avant de pull**
```bash
# Sauvegarder temporairement vos modifications
git stash

# Mettre à jour
git pull origin main

# Récupérer vos modifications
git stash pop
```

---

## 🆚 **Comparaison Détaillée**

| Tâche | Mode ZIP | Mode Git |
|-------|----------|----------|
| **Installation initiale** | Télécharger + Dézipper | `git clone` |
| **Mise à jour** | Re-télécharger ZIP entier | `./update.sh` (quelques secondes) |
| **Config .env** | À re-créer manuellement | Préservée automatiquement |
| **Voir les changements** | Lire les release notes | `git log` (historique complet) |
| **Rollback** | Re-télécharger ancien ZIP | `git checkout <hash>` (instantané) |
| **Espace disque** | ~50 MB par version | ~50 MB total (+historique léger) |

---

## 📞 **Support**

**Problème pendant la migration ?**
- Contactez l'admin : remi@exemple.com
- Précisez à quelle étape vous êtes bloqué

**GitHub vous refuse l'accès ?**
- Vérifiez que vous avez accepté l'invitation (emails GitHub)
- Créez un Personal Access Token si demandé

---

## 🎓 **Ressources Git pour Débutants**

Si Git vous semble complexe :
- Guide officiel français : https://git-scm.com/book/fr/v2
- Tutoriel interactif : https://learngitbranching.js.org/?locale=fr_FR
- Cheat sheet : https://training.github.com/downloads/fr/github-git-cheat-sheet/

**Commandes essentielles** (90% du temps) :
```bash
git status          # "Où j'en suis ?"
git log --oneline   # "Quelles versions existent ?"
git pull            # "Télécharger les nouveautés"
```

---

**Bon passage en mode Git !** 🚀
