# 🧪 O-GMIT v9.0 Beta - Procédure de Test Pré-Distribution

**Date** : 24 Novembre 2024
**Version** : 9.0.0-beta
**Temps estimé** : 15-20 minutes (test rapide) | 45-60 minutes (test complet)

---

## 🚀 **Test Rapide (15 min) - RECOMMANDÉ**

### **Test 1 : Installation Simplifiée (5 min)**

```bash
# Décompresser le ZIP
cd ~/Desktop
unzip ~/Documents/O-GMIT_Beta_v9.0.zip

# Lancer l'assistant
cd O-GMIT_Agent
open 0_INSTALL.command
```

**Suivre l'assistant et répondre** :
1. **Nom agent** : Accepter la proposition (Entrée)
2. **Mode connexion** : `1` (Studio/Local)
3. **Token API** : `demo_admin_xxxxxxxxxxxxxxxx`

✅ **Validations** :
- [ ] Assistant démarre sans erreur
- [ ] Token API demandé (NOUVEAU!)
- [ ] Volume NAS détecté : "O-GMIT_Data déjà monté"
- [ ] Configuration sauvegardée : "📝 Configuration sauvegardée"
- [ ] Raccourci créé sur le Bureau : `LANCER_OGMIT.command`

### **Test 2 : Démarrage Agent (2 min)**

```bash
# Double-clic sur le raccourci Bureau OU :
cd ~/Desktop/O-GMIT_Agent
./start_agent.sh
```

✅ **Validations** :
- [ ] Agent démarre : "Agent MacBook-xxx démarré"
- [ ] Connexion serveur OK : "✅ Connexion au serveur OK"
- [ ] Aucune erreur "Token invalide"

### **Test 3 : Interface Web (2 min)**

Ouvrir : http://192.168.1.200:8501

✅ **Validations** :
- [ ] Interface charge correctement
- [ ] Pas d'erreur 401 ou authentification
- [ ] Dropdown agent vide (normal si pas de carte)

### **Test 4 : Copie Complète (6 min)**

**Insérer une carte mémoire ou clé USB de test**

✅ **Validations dans l'interface** :
- [ ] Agent apparaît dans le dropdown (< 2 secondes)
- [ ] Disque détecté affiché
- [ ] Formulaire actif

**Remplir** :
- Projet : `TEST_PROJECT`
- Cadreur : `Test_Admin`
- Caméra : `TestCam`
- Date : Aujourd'hui

**Cliquer "Lancer la Copie"**

✅ **Validations pendant/après copie** :
- [ ] Status : `COPYING` → `VERIFYING` → `VERIFIED_OK` ✅
- [ ] Barre de progression fonctionne
- [ ] Carte éjectée automatiquement
- [ ] Fichiers présents sur NAS : `/Volumes/O-GMIT_Data/TEST_PROJECT/RUSHES/[DATE]/Test_Admin/`

---

## ✅ **Décision : Prêt à Distribuer ?**

**SI tous les tests rapides passent** :
- ✅ **OUI** → Distribuer le ZIP + Tokens aux beta testeurs
- ❌ **NON** → Consulter les tests détaillés ci-dessous pour identifier le problème

---

## 🔬 **Tests Détaillés (Optionnels - Si échec)**

### **Test Détaillé A : Authentification API**

```bash
# Test avec token admin (doit passer)
curl -X POST http://192.168.1.200:9000/api/agent/heartbeat \
  -H "Content-Type: application/json" \
  -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" \
  -d '{"agent_id":"test","status":"idle","detected_drives":[]}'

# Résultat attendu : {"status":"ok"}

# Test sans token (doit échouer 401)
curl -X POST http://192.168.1.200:9000/api/agent/heartbeat \
  -H "Content-Type: application/json" \
  -d '{"agent_id":"test","status":"idle","detected_drives":[]}'

# Résultat attendu : {"detail":"Token API manquant..."}

# Test token beta testeur (doit passer)
curl -X POST http://192.168.1.200:9000/api/agent/heartbeat \
  -H "Content-Type: application/json" \
  -H "X-API-Token: demo_tester_xxxxxxxxxxxxxxxx" \
  -d '{"agent_id":"test","status":"idle","detected_drives":[]}'

# Résultat attendu : {"status":"ok"}
```

✅ **Validations** :
- [ ] Token admin accepté (200 OK)
- [ ] Sans token refusé (401 Unauthorized)
- [ ] Token testeur1 accepté (200 OK)

**Vérifier logs serveur** :
```bash
ssh nas-ogmit
cd /volume1/O-GMIT_Server
sudo docker-compose logs api | tail -20
```

✅ **Validation logs** :
- [ ] Affiche "auth: Remi (Admin)" pour token admin
- [ ] Affiche "auth: Beta Testeur 1" pour token testeur
- [ ] Affiche "❌ Auth failed" pour tokens invalides

---

### **Test Détaillé B : Installation Mode Git**

```bash
cd ~/Desktop
mkdir TEST_GIT && cd TEST_GIT

# Cloner
git clone https://github.com/remichapeaublanc/O-GMIT.git
cd O-GMIT/agent

# Configurer
cp .env.template .env
nano .env  # Ajouter token admin + Agent ID différent

# Installer
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Démarrer
./start_agent.sh
```

✅ **Validations** :
- [ ] Clone réussi, commit `c5bd6ae` visible
- [ ] Installation dépendances OK
- [ ] Agent démarre avec nouveau ID
- [ ] Interface web reconnaît le nouvel agent

---

### **Test Détaillé C : Mise à Jour Git (update.sh)**

**Créer un commit de test** :
```bash
cd ~/Documents/O-GMIT_Master
echo "# Test" >> agent/README_TEST.md
git add agent/README_TEST.md
git commit -m "🧪 Test update"
git push origin main
```

**Exécuter update.sh** :
```bash
cd ~/Desktop/TEST_GIT/O-GMIT/agent
./update.sh
```

✅ **Validations** :
- [ ] Affiche "💾 Sauvegarde de votre configuration"
- [ ] Affiche "🆕 1 nouvelle(s) mise(s) à jour"
- [ ] Demande confirmation
- [ ] Pull réussi après confirmation
- [ ] .env préservé (vérifier token intact)
- [ ] Affiche "✅ Mise à jour réussie!"

**Nettoyage** :
```bash
cd ~/Documents/O-GMIT_Master
git reset --hard HEAD~1
git push --force origin main
```

---

### **Test Détaillé D : Migration ZIP → Git**

```bash
# Sauvegarder .env du test ZIP
cp ~/Desktop/O-GMIT_Agent/.env ~/.env.ogmit.backup

# Cloner dans nouveau dossier
cd ~/Desktop
mkdir TEST_MIGRATION && cd TEST_MIGRATION
git clone https://github.com/remichapeaublanc/O-GMIT.git
cd O-GMIT/agent

# Restaurer .env
cp ~/.env.ogmit.backup .env

# Installer
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Tester
./start_agent.sh
```

✅ **Validations** :
- [ ] .env restauré avec token intact
- [ ] Agent démarre avec même config
- [ ] Peut maintenant utiliser `./update.sh`

---

### **Test Détaillé E : Documentation**

#### **BETA_GUIDE.md**
```bash
cd ~/Desktop/O-GMIT_Agent
open BETA_GUIDE.md
```

✅ **Checklist** :
- [ ] Section "Installation Rapide" en premier (NOUVEAU!)
- [ ] Mention que le token API est demandé par l'assistant (NOUVEAU!)
- [ ] Procédure en 3 étapes claire
- [ ] Prérequis complets
- [ ] FAQ couvre erreurs courantes

#### **Documentation Git**
```bash
cd ~/Desktop/O-GMIT_Agent/docs
open INSTALLATION_GIT.md
open MIGRATION_ZIP_TO_GIT.md
```

✅ **Checklist** :
- [ ] Commandes Git correctes
- [ ] URL GitHub correctes
- [ ] Guide migration clair (3 étapes)

---

## 🧹 **Nettoyage Post-Tests**

```bash
# Supprimer dossiers de test
rm -rf ~/Desktop/O-GMIT_Agent
rm -rf ~/Desktop/TEST_GIT
rm -rf ~/Desktop/TEST_MIGRATION

# Supprimer données test NAS
rm -rf /Volumes/O-GMIT_Data/TEST_PROJECT

# Supprimer raccourci Bureau
rm ~/Desktop/LANCER_OGMIT.command

# Nettoyer sauvegarde
rm ~/.env.ogmit.backup
```

---

## 📊 **Résumé des Tests**

| Test | Temps | Critique | Statut |
|------|-------|----------|--------|
| Installation Simplifiée | 5 min | 🔴 | ☐ Pass / ☐ Fail |
| Démarrage Agent | 2 min | 🔴 | ☐ Pass / ☐ Fail |
| Interface Web | 2 min | 🔴 | ☐ Pass / ☐ Fail |
| Copie Complète | 6 min | 🔴 | ☐ Pass / ☐ Fail |
| Authentification API | 5 min | 🟡 | ☐ Pass / ☐ Fail |
| Installation Git | 10 min | 🟢 | ☐ Pass / ☐ Fail |
| update.sh | 5 min | 🟡 | ☐ Pass / ☐ Fail |
| Migration ZIP→Git | 10 min | 🟢 | ☐ Pass / ☐ Fail |
| Documentation | 5 min | 🟡 | ☐ Pass / ☐ Fail |

**Légende** : 🔴 Critique | 🟡 Important | 🟢 Optionnel

---

## 🐛 **En Cas de Problème**

### **L'assistant ne demande pas le token API**
→ Vérifiez que vous utilisez le bon fichier ZIP (v9.0 avec setup_wizard.py mis à jour)

### **Erreur "Token API manquant" au démarrage**
→ Le fichier .env n'a pas été créé ou est incomplet
→ Éditez manuellement `.env` et ajoutez : `API_TOKEN=demo_admin_xxxxxxxxxxxxxxxx`

### **Agent ne démarre pas : "ModuleNotFoundError"**
→ L'environnement virtuel n'est pas activé
→ Relancez : `cd O-GMIT_Agent && source venv/bin/activate && python3 src/main.py`

### **Volume NAS introuvable**
→ Montez manuellement : Finder → Cmd+K → `smb://192.168.1.200` → Volume `O-GMIT_Data`

### **Copie échoue : "Permission Denied"**
→ Vérifiez que rsync moderne est installé : `brew install rsync`

### **Pour debug avancé**
```bash
# Activer logs debug
echo "LOG_LEVEL=DEBUG" >> .env

# Relancer agent
./start_agent.sh

# Consulter logs
tail -f agent.log
```

---

## 📞 **Support**

Si un test critique échoue :
1. Noter le message d'erreur exact
2. Capturer les logs : `cat agent.log | tail -50`
3. Vérifier logs serveur : `ssh nas-ogmit && docker-compose logs api | tail -50`
4. Contacter admin avec ces informations

---

**Bonne validation !** 🚀
