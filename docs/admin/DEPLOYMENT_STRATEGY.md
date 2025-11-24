# 📦 Stratégie de Déploiement O-GMIT v9.6 Beta

**Date** : 24 Novembre 2024
**Version** : 9.6.0-beta

Ce document explique la stratégie hybride ZIP + Git pour faciliter le déploiement et les mises à jour auprès des beta testeurs.

---

## 🎯 Philosophie

**Installation simple + Mises à jour rapides**

- **Première installation** : ZIP (accessible à tous)
- **Mises à jour** : Git (optionnel, pour utilisateurs avancés)

Les testeurs non-techniques peuvent rester en mode ZIP. Les testeurs techniques peuvent migrer vers Git pour des mises à jour ultra-rapides.

---

## 📁 Structure du Projet

### Repo GitHub Privé
```
O-GMIT_Master/
├── agent/               # Code source de l'agent
│   ├── src/
│   ├── .env.template
│   ├── requirements.txt
│   ├── start_agent.sh
│   ├── update.sh        # Script de mise à jour Git
│   └── ...
├── docs/
│   ├── GUIDE_BETA_TESTEURS.md
│   ├── GUIDE_TAILSCALE.md
│   └── admin/
│       ├── DEPLOYMENT_STRATEGY.md   # Ce document
│       └── TEST_PROCEDURE.md
├── INSTALLER.command    # Installateur unifié
└── .gitignore           # Protège les secrets
```

### Package ZIP de Distribution
```
O-GMIT_Installer_v9.6_Beta.zip
└── O-GMIT_Installer/
    ├── INSTALLER.command   # Installateur unifié
    ├── README.md
    ├── .env.template
    ├── requirements.txt
    ├── start_agent.sh
    ├── setup_wizard.py
    ├── src/                # Code agent
    ├── packages/           # Dépendances Python (offline)
    └── docs/
        ├── GUIDE_BETA_TESTEURS.md
        ├── GUIDE_TAILSCALE.md
        └── admin/
```

---

## 🔄 Workflow de Déploiement

### Phase 1 : Distribution Initiale (ZIP)

**Action admin** :
1. Créer le package :
   ```bash
   cd ~/Documents
   zip -r O-GMIT_Installer_v9.6_Beta.zip O-GMIT_Installer \
     -x "*.DS_Store" -x "*/.git/*" -x "*/venv/*" -x "*/.env" \
     -x "*/TOKENS_DISTRIBUTION.md" -x "*.zip"
   ```
2. Distribuer le ZIP + Token individuels

**Action testeur** :
1. Télécharge `O-GMIT_Installer_v9.6_Beta.zip`
2. Double-clic sur `INSTALLER.command`
3. Choisit **Option 1** (Installation Offline)
4. Suit l'assistant (token, mode connexion, etc.)

**Structure créée** :
```
~/Documents/O-GMIT/
└── agent/
    ├── src/
    ├── venv/
    ├── .env
    ├── requirements.txt
    └── start_agent.sh
```

**Avantages** :
- ✅ Aucune dépendance Git
- ✅ Fonctionne offline (packages inclus)
- ✅ Simple pour non-techniciens

---

### Phase 2 : Mises à Jour

#### Option A : Mise à Jour ZIP (Manuelle)

**Action admin** :
1. Mettre à jour le code dans O-GMIT_Master
2. Recréer le ZIP avec la nouvelle version

**Action testeur** :
1. Lance `INSTALLER.command`
2. Choisit **Option 3** (Mise à Jour)
3. L'installateur utilise le cache pour retrouver l'installation
4. Applique les mises à jour

**Avantages** :
- ✅ Pas besoin de connaissances Git
- ✅ Réutilise l'installer ZIP
- ✅ Configuration préservée automatiquement

---

#### Option B : Installation Git (Automatique) ⭐ Recommandé

**Action testeur (migration)** :
1. Lance `INSTALLER.command`
2. Choisit **Option 2** (Installation Git)
3. Suit les instructions (clone automatique)

**Structure créée** :
```
~/Documents/O-GMIT-GitHub/
└── agent/
    ├── .git/
    ├── src/
    ├── venv/
    ├── .env
    ├── requirements.txt
    ├── start_agent.sh
    └── update.sh
```

**Action testeur (mises à jour futures)** :
```bash
cd ~/Documents/O-GMIT-GitHub/agent
./update.sh
```

**Le script `update.sh` fait automatiquement** :
- ✅ Sauvegarde `.env` temporairement
- ✅ Fetch depuis GitHub
- ✅ Affiche les changements (`git log`)
- ✅ Pull si accepté
- ✅ Restaure `.env`
- ✅ Met à jour les dépendances Python si besoin

**Avantages** :
- 🚀 Mise à jour en 1 commande
- 🔒 Configuration préservée automatiquement
- 📜 Historique complet (`git log`)
- ⏪ Rollback facile (`git checkout <hash>`)

---

## 📊 Comparaison des Modes

| Critère | Mode ZIP | Mode Git |
|---------|----------|----------|
| **Installation initiale** | ⭐⭐⭐ Simple | ⭐⭐ Nécessite Git |
| **Mises à jour** | ⭐⭐ Option 3 | ⭐⭐⭐ update.sh |
| **Préservation config** | ⭐⭐⭐ Automatique | ⭐⭐⭐ Automatique |
| **Offline** | ⭐⭐⭐ Oui | ⚠️ Nécessite connexion |
| **Rollback** | ⚠️ Difficile | ⭐⭐⭐ `git checkout` |
| **Niveau technique** | Débutant | Intermédiaire |
| **Recommandation** | Premier install | Testing régulier |

---

## 🛠 Workflow Admin : Publier une Mise à Jour

### 1. Développer dans O-GMIT_Master

```bash
cd ~/Documents/O-GMIT_Master
# Faire vos modifications
# Tester localement
```

### 2. Commit + Push sur GitHub

```bash
git add .
git commit -m "✨ Feature X ou 🐛 Fix Y"
git push origin main
```

**🎯 Utilisateurs Git reçoivent la mise à jour instantanément** : `./update.sh`

### 3. Créer Package ZIP (si nécessaire)

Pour les utilisateurs non-Git :

```bash
# Copier INSTALLER.command vers O-GMIT_Installer
cp ~/Documents/O-GMIT_Master/INSTALLER.command ~/Documents/O-GMIT_Installer/

# Synchroniser docs si nécessaires
cp -r ~/Documents/O-GMIT_Master/docs/ ~/Documents/O-GMIT_Installer/docs/

# Créer le ZIP
cd ~/Documents
zip -r O-GMIT_Installer_v9.6_Beta.zip O-GMIT_Installer \
  -x "*.DS_Store" -x "*/.git/*" -x "*/venv/*" -x "*/.env" \
  -x "*/TOKENS_DISTRIBUTION.md" -x "*.zip"

# Copier sur Desktop pour distribution
cp O-GMIT_Installer_v9.6_Beta.zip ~/Desktop/
```

---

## 🔒 Sécurité

### Fichiers Protégés (.gitignore)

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

### Distribution des Tokens

**JAMAIS dans Git !**

- Tokens stockés dans `/Volumes/O-GMIT_Server/api/tokens.yaml` (serveur uniquement)
- Testeurs reçoivent leur token **individuellement** par canal sécurisé
- Admin garde `TOKENS_DISTRIBUTION.md` localement (non versionné)

---

## 📈 Nouveautés v9.6

### Installateur Unifié
- ✅ Menu interactif unique (INSTALLER.command)
- ✅ Installation Offline (ZIP) et Git dans le même outil
- ✅ Mise à jour intelligente (Option 3)
- ✅ Reconfiguration item par item (Option 4)
- ✅ Cache des chemins d'installation
- ✅ Protection contre installation dans dossier installer
- ✅ Auto-launch de l'agent après opérations
- ✅ Terminal propre pour beta testing

### Structure Unifiée
- ✅ ZIP crée `~/Documents/O-GMIT/agent/`
- ✅ Git crée `~/Documents/O-GMIT-GitHub/agent/`
- ✅ Structures identiques pour faciliter migration

### UX Améliorée
- ✅ Messages clairs et professionnels
- ✅ Proposition de montage automatique SMB
- ✅ Détection automatique des installations existantes
- ✅ Validation des chemins et erreurs explicites

---

## ✅ Checklist Déploiement

### Avant Distribution

- [ ] Code testé localement (Admin)
- [ ] Commit + Push sur GitHub
- [ ] INSTALLER.command copié dans O-GMIT_Installer/
- [ ] Docs mis à jour (GUIDE_BETA_TESTEURS.md)
- [ ] Tokens générés (voir TOKENS_DISTRIBUTION.md)
- [ ] Package ZIP créé et testé
- [ ] `.gitignore` protège les secrets

### Distribution Testeur

- [ ] ZIP envoyé
- [ ] Token individuel envoyé (canal sécurisé)
- [ ] Email avec instructions (GUIDE_BETA_TESTEURS.md)
- [ ] Invitation GitHub envoyée (si accès Git souhaité)

### Première Mise à Jour

- [ ] Testeurs ZIP : Nouveau ZIP distribué + Option 3
- [ ] Testeurs Git : Notifiés (`./update.sh` disponible)
- [ ] Changelog publié (release notes)

---

## 🚀 Roadmap

### v9.6 (Actuel)
- ✅ Installateur unifié avec menu
- ✅ Infrastructure Git + ZIP mature
- ✅ Documentation simplifiée
- ✅ Scripts automatisés (`update.sh`)
- ✅ UX Terminal optimisée pour beta

### v10.0 (Futur)
- 🔄 Système de notifications (alertes mises à jour)
- 🔄 Vérification automatique de version dans l'agent
- 🔄 Reporting bugs intégré dans l'UI
- 🔄 Installateur GUI (optionnel)

---

**Créé par** : Claude Code
**Dernière mise à jour** : 24 Novembre 2024
