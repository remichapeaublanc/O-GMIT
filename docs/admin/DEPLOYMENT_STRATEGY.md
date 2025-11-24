# 📦 Stratégie de Déploiement O-GMIT v9.0 Beta

**Date** : 24 Novembre 2024
**Version** : 9.0.0-beta

Ce document explique la stratégie hybride ZIP + Git pour faciliter le déploiement et les mises à jour auprès des beta testeurs.

---

## 🎯 **Philosophie**

**Installation simple + Mises à jour rapides**

- **Première installation** : ZIP (accessible à tous)
- **Mises à jour** : Git (optionnel, pour utilisateurs avancés)

Les testeurs non-techniques peuvent rester en mode ZIP. Les testeurs techniques peuvent migrer vers Git pour des mises à jour ultra-rapides.

---

## 📁 **Structure du Projet**

### **Repo GitHub Privé**
```
O-GMIT/
├── agent/               # Code source de l'agent
│   ├── src/
│   ├── .env.template
│   ├── requirements.txt
│   ├── start_agent.sh
│   ├── update.sh        # Script de mise à jour Git
│   └── ...
├── docs/
│   ├── INSTALLATION_GIT.md      # Guide installation Git
│   ├── MIGRATION_ZIP_TO_GIT.md  # Guide migration
│   └── DEPLOYMENT_STRATEGY.md   # Ce document
└── .gitignore           # Protège les secrets
```

### **Package ZIP de Distribution**
```
O-GMIT_Beta_v9.0.zip
└── O-GMIT_Release_v10/
    ├── BETA_GUIDE.md    # Guide principal (mode ZIP)
    ├── README.md
    ├── .env.template
    ├── requirements.txt
    ├── start_agent.sh
    ├── setup_wizard.py
    ├── src/             # Code agent
    ├── packages/        # Dépendances Python (offline)
    └── docs/
        ├── INSTALLATION_GIT.md
        └── MIGRATION_ZIP_TO_GIT.md
```

---

## 🔄 **Workflow de Déploiement**

### **Phase 1 : Distribution Initiale (ZIP)**

**Action admin** :
1. Créer le package :
   ```bash
   cd ~/Documents
   zip -r O-GMIT_Beta_v9.0.zip O-GMIT_Release_v10 \
     -x "*/venv/*" "*.log" "*/__pycache__/*" "*/TOKENS_DISTRIBUTION.md"
   ```
2. Distribuer le ZIP + Token individuels (voir TOKENS_DISTRIBUTION.md)

**Action testeur** :
1. Télécharge `O-GMIT_Beta_v9.0.zip`
2. Suit `BETA_GUIDE.md`
3. Configure son `.env` avec son token personnel
4. Lance `./start_agent.sh`

**Avantages** :
- ✅ Aucune dépendance Git
- ✅ Fonctionne offline (packages inclus)
- ✅ Simple pour non-techniciens

---

### **Phase 2 : Mises à Jour**

#### **Option A : Mise à Jour ZIP (Manuelle)**

**Action admin** :
1. Recréer le ZIP avec les nouveautés
2. Distribuer le nouveau ZIP

**Action testeur** :
1. Sauvegarde `.env` : `cp .env ~/.env.ogmit.backup`
2. Télécharge nouveau ZIP
3. Décompresse
4. Restaure `.env` : `cp ~/.env.ogmit.backup .env`
5. Redémarre l'agent

**Inconvénients** :
- ⚠️ Manipulation manuelle répétitive
- ⚠️ Risque d'oublier de sauvegarder `.env`
- ⚠️ Téléchargement complet à chaque fois

---

#### **Option B : Mise à Jour Git (Automatique)** ⭐ Recommandé

**Action testeur (migration une fois)** :
1. Suit `docs/MIGRATION_ZIP_TO_GIT.md`
2. Clone le repo Git privé
3. Configure l'accès GitHub (PAT)
4. Restaure son `.env`

**Action testeur (mises à jour futures)** :
```bash
cd ~/Documents/O-GMIT/agent
./update.sh
```

**Le script `update.sh` fait automatiquement** :
- ✅ Sauvegarde `.env` temporairement
- ✅ Fetch depuis GitHub
- ✅ Affiche les changements (`git log`)
- ✅ Pull si accepté
- ✅ Restaure `.env`
- ✅ Met à jour les dépendances Python si besoin
- ✅ Affiche le résumé

**Avantages** :
- 🚀 Mise à jour en 1 commande
- 🔒 Configuration préservée automatiquement
- 📜 Historique complet (`git log`)
- ⏪ Rollback facile (`git checkout <hash>`)

---

## 📊 **Comparaison des Modes**

| Critère | Mode ZIP | Mode Git |
|---------|----------|----------|
| **Installation initiale** | ⭐⭐⭐ Simple | ⭐⭐ Nécessite Git |
| **Mises à jour** | ⚠️ Manuelles | ⭐⭐⭐ Automatiques |
| **Préservation config** | ⚠️ Manuelle | ⭐⭐⭐ Automatique |
| **Offline** | ⭐⭐⭐ Oui | ⚠️ Nécessite connexion |
| **Rollback** | ⚠️ Re-télécharger | ⭐⭐⭐ `git checkout` |
| **Niveau technique** | Débutant | Intermédiaire |
| **Recommandation** | Premier install | Testing régulier |

---

## 🛠 **Workflow Admin : Publier une Mise à Jour**

### **1. Développer dans O-GMIT_Master**

```bash
cd ~/Documents/O-GMIT_Master/agent
# Faire vos modifications
# Tester localement
```

### **2. Commit + Push sur GitHub**

```bash
git add .
git commit -m "✨ Feature X ou 🐛 Fix Y"
git push origin main
```

**🎯 Utilisateurs Git reçoivent la mise à jour instantanément** : `./update.sh`

### **3. Créer Package ZIP (si nécessaire)**

Pour les utilisateurs non-Git :

```bash
# Synchroniser le code vers Release
rsync -av --delete \
  --exclude='venv' --exclude='*.log' --exclude='__pycache__' \
  ~/Documents/O-GMIT_Master/agent/ \
  ~/Documents/O-GMIT_Release_v10/

# Créer le ZIP
cd ~/Documents
zip -r O-GMIT_Beta_v9.1.zip O-GMIT_Release_v10 \
  -x "*/venv/*" "*.log" "*/__pycache__/*" "*/TOKENS_DISTRIBUTION.md"

# Distribuer le nouveau ZIP
```

---

## 🔒 **Sécurité**

### **Fichiers Protégés (.gitignore)**

Ces fichiers ne sont **JAMAIS** versionnés :

```gitignore
# Secrets
.env
*.pem
*.key
**/tokens.yaml
**/TOKENS_DISTRIBUTION.md
credentials.json

# Logs
*.log
logs/

# Environnements
venv/

# Releases
*.zip
```

### **Distribution des Tokens**

**JAMAIS dans Git !**

- Tokens stockés dans `/Volumes/O-GMIT_Server/api/tokens.yaml` (serveur uniquement)
- Testeurs reçoivent leur token **individuellement** par canal sécurisé
- Admin garde `TOKENS_DISTRIBUTION.md` localement (non versionné)

---

## 📈 **Statistiques Attendues**

### **Taux d'Adoption Git (Estimation)**

| Profil | % Testeurs | Mode Préféré |
|--------|-----------|--------------|
| Techniciens | 30% | Git (après 1 update) |
| Mixtes | 40% | ZIP → Git migration |
| Non-techniques | 30% | ZIP permanent |

### **Gain de Temps**

| Scénario | Mode ZIP | Mode Git | Gain |
|----------|----------|----------|------|
| **1 update/semaine** | ~5 min | ~30 sec | **9x plus rapide** |
| **1 update/jour** | ~5 min | ~30 sec | **Essentiel** |

---

## 🎓 **Ressources Testeurs**

Documents à consulter selon le mode :

### **Mode ZIP**
1. `BETA_GUIDE.md` (principal)
2. `README.md` (détails techniques)

### **Mode Git**
1. `docs/INSTALLATION_GIT.md` (installation)
2. `docs/MIGRATION_ZIP_TO_GIT.md` (migration)
3. Puis `./update.sh` pour toutes les mises à jour

---

## ✅ **Checklist Déploiement**

### **Avant Distribution**

- [ ] Code testé localement (Admin)
- [ ] Commit + Push sur GitHub
- [ ] Tokens générés (voir TOKENS_DISTRIBUTION.md)
- [ ] Package ZIP créé et testé
- [ ] Documentation à jour (BETA_GUIDE.md)
- [ ] `.gitignore` protège les secrets

### **Distribution Testeur**

- [ ] ZIP envoyé
- [ ] Token individuel envoyé (canal sécurisé)
- [ ] Email avec instructions (BETA_GUIDE.md)
- [ ] Invitation GitHub envoyée (si accès Git souhaité)

### **Première Mise à Jour**

- [ ] Testeurs ZIP : Nouveau ZIP distribué
- [ ] Testeurs Git : Notifiés (`git pull` disponible)
- [ ] Changelog publié (release notes)

---

## 🚀 **Roadmap**

### **v9.0 (Actuel)**
- ✅ Infrastructure Git + ZIP
- ✅ Documentation complète
- ✅ Scripts automatisés (`update.sh`)

### **v9.1 (Futur)**
- 🔄 Système de notifications (alertes mises à jour)
- 🔄 Vérification automatique de version dans l'agent
- 🔄 Reporting bugs intégré dans l'UI

---

**Créé par** : Claude Code
**Dernière mise à jour** : 24 Novembre 2024
