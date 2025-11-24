# 🧪 O-GMIT v9.0 Beta - Procédure de Test Pré-Distribution

**Date** : 24 Novembre 2024
**Version** : 9.0.0-beta
**Pour** : Admin (validation avant envoi aux testeurs)

Cette procédure permet de valider tous les aspects de l'installation avant de distribuer aux beta testeurs.

---

## 📋 **Vue d'Ensemble**

Tests à réaliser :
1. ✅ Test Installation Mode ZIP (simulation testeur non-technique)
2. ✅ Test Installation Mode Git (simulation testeur technique)
3. ✅ Test Authentification API
4. ✅ Test Workflow Complet (copie de carte)
5. ✅ Test Mise à Jour Git (`update.sh`)
6. ✅ Test Migration ZIP → Git
7. ✅ Test Rollback
8. ✅ Validation Documentation

**Temps estimé** : 45-60 minutes

---

## 🎯 **Prérequis pour les Tests**

### **Infrastructure Serveur**
```bash
# Vérifier que le serveur Docker tourne
ssh nas-ogmit
cd /volume1/O-GMIT_Server
sudo docker-compose ps

# Devrait afficher :
# api   running   0.0.0.0:9000->9000/tcp
# ui    running   0.0.0.0:8501->8501/tcp
```

### **Token de Test**
Utilisez votre token admin :
```ini
API_TOKEN=demo_admin_xxxxxxxxxxxxxxxx
```

### **Carte Mémoire de Test**
- 1 carte SD ou CFexpress avec quelques fichiers (100-500 MB recommandé)
- OU : Créez une clé USB de test

---

## 🧪 **Test 1 : Installation Mode ZIP**

**Objectif** : Simuler l'expérience d'un testeur non-technique

### **Étape 1.1 : Préparation**

```bash
# Créer un dossier de test temporaire
mkdir -p ~/Desktop/TEST_ZIP_INSTALL
cd ~/Desktop/TEST_ZIP_INSTALL

# Copier le ZIP
cp ~/Documents/O-GMIT_Beta_v9.0.zip .

# Décompresser
unzip O-GMIT_Beta_v9.0.zip
cd O-GMIT_Release_v10
```

✅ **Validation** : Le dossier contient bien :
- [ ] `BETA_GUIDE.md`
- [ ] `README.md`
- [ ] `.env.template`
- [ ] `start_agent.sh`
- [ ] `setup_wizard.py`
- [ ] `src/` (code agent)
- [ ] `docs/` avec `INSTALLATION_GIT.md` et `MIGRATION_ZIP_TO_GIT.md`

### **Étape 1.2 : Installation Dépendances**

```bash
# Créer environnement virtuel
python3 -m venv venv

# Activer
source venv/bin/activate

# Installer
pip install -r requirements.txt
```

✅ **Validation** :
- [ ] Installation réussie sans erreurs
- [ ] Vérifier packages : `pip list | grep -E "requests|xxhash|psutil|python-dotenv"`

### **Étape 1.3 : Configuration**

```bash
# Copier le template
cp .env.template .env

# Éditer avec nano (ou autre)
nano .env
```

**Configuration de test** :
```ini
API_BASE_URL=http://192.168.1.200:9000
API_TOKEN=demo_admin_xxxxxxxxxxxxxxxx
AGENT_ID=MacBook-TestZIP-001
NAS_LOCAL_MOUNT=/Volumes/O-GMIT_Data
TRANSFER_MODE=LOCAL
LOG_TO_FILE=TRUE
LOG_LEVEL=INFO
```

✅ **Validation** :
- [ ] Fichier `.env` créé et configuré
- [ ] Token correct
- [ ] Agent ID unique

### **Étape 1.4 : Démarrage**

```bash
# Vérifier que le NAS est monté
ls -la /Volumes/O-GMIT_Data

# Lancer l'agent
./start_agent.sh
```

✅ **Validation** :
- [ ] Agent démarre sans erreur
- [ ] Affiche : "Agent MacBook-TestZIP-001 démarré"
- [ ] Aucune erreur d'authentification
- [ ] Log indique : "✅ Connexion au serveur OK"

### **Étape 1.5 : Test Interface Web**

Ouvrir dans le navigateur : `http://192.168.1.200:8501`

✅ **Validation** :
- [ ] Interface charge correctement
- [ ] Aucun agent détecté (normal si pas de carte insérée)
- [ ] Pas d'erreur 401 ou token invalide

### **Étape 1.6 : Test Détection Carte**

```bash
# Insérer une carte mémoire ou clé USB de test
# Attendre 2-3 secondes
```

✅ **Validation dans l'interface** :
- [ ] Agent apparaît dans le dropdown "Sélectionner un Agent"
- [ ] Disque détecté affiché
- [ ] Formulaire activé (Projet, Cadreur, etc.)

### **Résultat Test 1**
- [ ] ✅ Installation ZIP fonctionnelle
- [ ] ❌ Problème rencontré (noter ci-dessous)

**Notes** : _____________________________________________________

---

## 🔧 **Test 2 : Installation Mode Git**

**Objectif** : Valider le workflow Git pour testeurs techniques

### **Étape 2.1 : Clone du Repo**

```bash
# Nettoyer
cd ~/Desktop
mkdir TEST_GIT_INSTALL
cd TEST_GIT_INSTALL

# Cloner
git clone https://github.com/remichapeaublanc/O-GMIT.git
cd O-GMIT/agent
```

✅ **Validation** :
- [ ] Clone réussi
- [ ] Branche `main` active
- [ ] Dernier commit visible : `c5bd6ae` (Infrastructure hybride)

### **Étape 2.2 : Configuration**

```bash
# Copier template
cp .env.template .env

# Configurer
nano .env
```

**Configuration de test** :
```ini
API_BASE_URL=http://192.168.1.200:9000
API_TOKEN=demo_admin_xxxxxxxxxxxxxxxx
AGENT_ID=MacBook-TestGIT-002
NAS_LOCAL_MOUNT=/Volumes/O-GMIT_Data
TRANSFER_MODE=LOCAL
LOG_TO_FILE=TRUE
LOG_LEVEL=INFO
```

### **Étape 2.3 : Installation & Démarrage**

```bash
# Créer venv
python3 -m venv venv
source venv/bin/activate

# Installer
pip install -r requirements.txt

# Lancer
./start_agent.sh
```

✅ **Validation** :
- [ ] Agent démarre avec ID différent (MacBook-TestGIT-002)
- [ ] Connexion serveur OK
- [ ] Interface web reconnaît le nouvel agent

### **Résultat Test 2**
- [ ] ✅ Installation Git fonctionnelle
- [ ] ❌ Problème rencontré

**Notes** : _____________________________________________________

---

## 🔐 **Test 3 : Authentification API**

**Objectif** : Valider que les tokens fonctionnent correctement

### **Test 3.1 : Token Admin (Valide)**

```bash
# Depuis le Mac
curl -X POST http://192.168.1.200:9000/api/agent/heartbeat \
  -H "Content-Type: application/json" \
  -H "X-API-Token: demo_admin_xxxxxxxxxxxxxxxx" \
  -d '{
    "agent_id": "MacBook-TestAuth",
    "status": "idle",
    "detected_drives": []
  }'
```

✅ **Validation** :
- [ ] Réponse 200 OK
- [ ] JSON retourné : `{"status":"ok"}`

### **Test 3.2 : Token Invalide (Doit Échouer)**

```bash
curl -X POST http://192.168.1.200:9000/api/agent/heartbeat \
  -H "Content-Type: application/json" \
  -H "X-API-Token: token_invalide_123" \
  -d '{
    "agent_id": "MacBook-TestAuth",
    "status": "idle",
    "detected_drives": []
  }'
```

✅ **Validation** :
- [ ] Réponse 401 Unauthorized
- [ ] Message : `"Token API invalide ou révoqué"`

### **Test 3.3 : Sans Token (Doit Échouer)**

```bash
curl -X POST http://192.168.1.200:9000/api/agent/heartbeat \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "MacBook-TestAuth",
    "status": "idle",
    "detected_drives": []
  }'
```

✅ **Validation** :
- [ ] Réponse 401 Unauthorized
- [ ] Message : `"Token API manquant..."`

### **Test 3.4 : Token Beta Testeur (Valide)**

```bash
curl -X POST http://192.168.1.200:9000/api/agent/heartbeat \
  -H "Content-Type: application/json" \
  -H "X-API-Token: demo_tester_xxxxxxxxxxxxxxxx" \
  -d '{
    "agent_id": "MacBook-Testeur1",
    "status": "idle",
    "detected_drives": []
  }'
```

✅ **Validation** :
- [ ] Réponse 200 OK
- [ ] Token beta_testeur1 fonctionne

### **Vérification Logs Serveur**

```bash
ssh nas-ogmit
cd /volume1/O-GMIT_Server
sudo docker-compose logs api | tail -20
```

✅ **Validation** :
- [ ] Logs montrent : `"auth: Remi (Admin)"` pour token admin
- [ ] Logs montrent : `"auth: Beta Testeur 1"` pour token testeur
- [ ] Logs montrent : `"❌ Auth failed"` pour tokens invalides

### **Résultat Test 3**
- [ ] ✅ Authentification fonctionne correctement
- [ ] ❌ Problème

**Notes** : _____________________________________________________

---

## 📂 **Test 4 : Workflow Complet (Copie)**

**Objectif** : Valider une copie complète bout-en-bout

### **Préparation : Carte de Test**

Créer une petite carte de test si besoin :
```bash
# Créer une image disque de test (100 MB)
hdiutil create -size 100m -fs ExFAT -volname "TEST_CARD" ~/Desktop/test_card.dmg

# Monter
hdiutil attach ~/Desktop/test_card.dmg

# Ajouter des fichiers
mkdir -p /Volumes/TEST_CARD/DCIM
echo "Test file 1" > /Volumes/TEST_CARD/DCIM/test1.txt
echo "Test file 2" > /Volumes/TEST_CARD/DCIM/test2.txt
dd if=/dev/urandom of=/Volumes/TEST_CARD/DCIM/video.bin bs=1m count=50
```

### **Étape 4.1 : Détection Automatique**

✅ **Validation** :
- [ ] Agent détecte la carte dans les 2 secondes
- [ ] Carte apparaît dans l'interface web
- [ ] Signature calculée et affichée

### **Étape 4.2 : Remplir le Formulaire**

Dans l'interface web :
- **Projet** : `TEST_PROJECT`
- **Cadreur** : `Test_Admin`
- **Caméra** : `TestCam`
- **Date** : Aujourd'hui

✅ **Validation** :
- [ ] Tous les champs acceptent l'input
- [ ] Bouton "Lancer la Copie" devient actif

### **Étape 4.3 : Lancer la Copie**

Cliquer sur **"Lancer la Copie"**

✅ **Validation pendant la copie** :
- [ ] Status passe à `COPYING`
- [ ] Barre de progression s'affiche
- [ ] Vitesse de transfert affichée (MB/s)
- [ ] ETA calculé
- [ ] Logs agent montrent rsync en cours
- [ ] Pas d'erreurs "Permission Denied"

### **Étape 4.4 : Vérification**

Attendre la fin de la copie...

✅ **Validation après copie** :
- [ ] Status passe à `VERIFYING`
- [ ] Vérification bit-à-bit s'exécute
- [ ] Status final : `VERIFIED_OK` ✅ (vert)
- [ ] Carte éjectée automatiquement

### **Étape 4.5 : Vérification sur NAS**

```bash
# Vérifier que les fichiers sont bien sur le NAS
ls -lR /Volumes/O-GMIT_Data/TEST_PROJECT/RUSHES/$(date +%Y-%m-%d)/Test_Admin/

# Comparer tailles
du -sh /Volumes/TEST_CARD
du -sh /Volumes/O-GMIT_Data/TEST_PROJECT/RUSHES/*/Test_Admin/*
```

✅ **Validation** :
- [ ] Dossier créé : `/PROJET/RUSHES/DATE/CADREUR/CARTE/`
- [ ] Tous les fichiers présents
- [ ] Tailles identiques
- [ ] Checksum valide (si possible)

### **Résultat Test 4**
- [ ] ✅ Copie complète fonctionnelle
- [ ] ❌ Problème

**Notes** : _____________________________________________________

---

## 🔄 **Test 5 : Mise à Jour Git (update.sh)**

**Objectif** : Valider le script de mise à jour automatique

### **Préparation : Créer un Commit de Test**

```bash
cd ~/Documents/O-GMIT_Master

# Créer une petite modification
echo "# Test update" >> agent/README_TEST.md

# Commit
git add agent/README_TEST.md
git commit -m "🧪 Test update script"
git push origin main
```

### **Étape 5.1 : Exécuter update.sh**

```bash
cd ~/Desktop/TEST_GIT_INSTALL/O-GMIT/agent

# Vérifier version actuelle
git log --oneline -1

# Lancer mise à jour
./update.sh
```

✅ **Validation du script** :
- [ ] Affiche : "💾 Sauvegarde de votre configuration (.env)..."
- [ ] Affiche : "📥 Récupération des mises à jour..."
- [ ] Affiche : "🆕 1 nouvelle(s) mise(s) à jour disponible(s)"
- [ ] Affiche les changements : `git log --oneline`
- [ ] Demande confirmation : "Appliquer ces mises à jour? (O/n)"

### **Étape 5.2 : Accepter la Mise à Jour**

Appuyer sur **O** (Oui)

✅ **Validation** :
- [ ] Affiche : "⬇️ Téléchargement des mises à jour..."
- [ ] Pull réussi
- [ ] Affiche : "✅ Mise à jour réussie!"
- [ ] Affiche : "♻️ Restauration de votre configuration..."
- [ ] Fichier `.env` préservé (vérifier contenu)
- [ ] Affiche : "▶️ Redémarrez l'agent: ./start_agent.sh"

### **Étape 5.3 : Vérification Post-Mise à Jour**

```bash
# Vérifier version
git log --oneline -1

# Vérifier .env intact
cat .env | grep API_TOKEN

# Redémarrer l'agent
./start_agent.sh
```

✅ **Validation** :
- [ ] Version mise à jour (commit test visible)
- [ ] Configuration `.env` intacte (token présent)
- [ ] Agent redémarre sans erreur
- [ ] Aucun fichier perdu

### **Nettoyage**

```bash
cd ~/Documents/O-GMIT_Master
git reset --hard HEAD~1  # Annuler le commit de test
git push --force origin main
```

### **Résultat Test 5**
- [ ] ✅ Script update.sh fonctionne parfaitement
- [ ] ❌ Problème

**Notes** : _____________________________________________________

---

## 🔀 **Test 6 : Migration ZIP → Git**

**Objectif** : Valider la procédure de migration

### **Étape 6.1 : Point de Départ (ZIP)**

```bash
# Utiliser l'installation ZIP du Test 1
cd ~/Desktop/TEST_ZIP_INSTALL/O-GMIT_Release_v10

# Vérifier que l'agent tourne avec .env configuré
cat .env
```

### **Étape 6.2 : Suivre le Guide Migration**

```bash
# Sauvegarder .env
cp .env ~/.env.ogmit.backup

# Vérifier la sauvegarde
cat ~/.env.ogmit.backup

# Aller dans Documents
cd ~/Desktop

# Renommer ancien dossier
mv TEST_ZIP_INSTALL TEST_ZIP_INSTALL_OLD

# Cloner Git
mkdir TEST_MIGRATION
cd TEST_MIGRATION
git clone https://github.com/remichapeaublanc/O-GMIT.git
cd O-GMIT/agent

# Restaurer .env
cp ~/.env.ogmit.backup .env

# Installer
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

✅ **Validation** :
- [ ] .env sauvegardé correctement
- [ ] Clone Git réussi
- [ ] .env restauré avec token intact
- [ ] Installation dépendances OK

### **Étape 6.3 : Test Post-Migration**

```bash
# Démarrer l'agent
./start_agent.sh

# Vérifier qu'il fonctionne
# (même ID, même config)
```

✅ **Validation** :
- [ ] Agent démarre avec la même configuration
- [ ] Token fonctionne
- [ ] Peut maintenant utiliser `./update.sh`

### **Nettoyage**

```bash
rm ~/.env.ogmit.backup
rm -rf ~/Desktop/TEST_ZIP_INSTALL_OLD
```

### **Résultat Test 6**
- [ ] ✅ Migration ZIP → Git fonctionnelle
- [ ] ❌ Problème

**Notes** : _____________________________________________________

---

## ⏪ **Test 7 : Rollback Git**

**Objectif** : Valider qu'on peut revenir en arrière

### **Étape 7.1 : Voir l'Historique**

```bash
cd ~/Desktop/TEST_GIT_INSTALL/O-GMIT/agent

git log --oneline -5
```

✅ **Validation** :
- [ ] Historique visible avec commits récents

### **Étape 7.2 : Revenir à un Commit Précédent**

```bash
# Revenir au commit d'avant
git checkout HEAD~1

# Vérifier
git log --oneline -1
```

✅ **Validation** :
- [ ] Retour au commit précédent réussi
- [ ] Agent peut toujours démarrer
- [ ] `.env` toujours intact

### **Étape 7.3 : Revenir à la Dernière Version**

```bash
# Retour à main
git checkout main
git pull

# Vérifier
git log --oneline -1
```

✅ **Validation** :
- [ ] Retour à la dernière version réussi
- [ ] Agent fonctionne normalement

### **Résultat Test 7**
- [ ] ✅ Rollback Git fonctionnel
- [ ] ❌ Problème

**Notes** : _____________________________________________________

---

## 📖 **Test 8 : Validation Documentation**

**Objectif** : Vérifier que la documentation est claire et complète

### **Documents à Valider**

#### **8.1 : BETA_GUIDE.md**

```bash
cd ~/Desktop/TEST_ZIP_INSTALL/O-GMIT_Release_v10
open BETA_GUIDE.md
```

✅ **Checklist** :
- [ ] Section "Modes d'Installation" présente et claire
- [ ] Prérequis listés complètement
- [ ] Procédure installation pas-à-pas claire
- [ ] Configuration .env bien expliquée
- [ ] FAQ couvre les erreurs courantes
- [ ] Pas d'erreurs de typo ou liens cassés

#### **8.2 : INSTALLATION_GIT.md**

```bash
cd ~/Desktop/TEST_ZIP_INSTALL/O-GMIT_Release_v10/docs
open INSTALLATION_GIT.md
```

✅ **Checklist** :
- [ ] Commandes Git correctes
- [ ] URL GitHub correct
- [ ] Procédure claire pour non-Git users
- [ ] Section Personal Access Token claire
- [ ] Commandes update.sh expliquées

#### **8.3 : MIGRATION_ZIP_TO_GIT.md**

```bash
open MIGRATION_ZIP_TO_GIT.md
```

✅ **Checklist** :
- [ ] Étapes de migration claires (3 étapes)
- [ ] Sauvegarde .env bien expliquée
- [ ] Rollback documenté si problème
- [ ] Comparaison ZIP vs Git présente

#### **8.4 : DEPLOYMENT_STRATEGY.md**

```bash
cd ~/Documents/O-GMIT_Master/docs
open DEPLOYMENT_STRATEGY.md
```

✅ **Checklist** :
- [ ] Workflow admin clair
- [ ] Commandes rsync correctes
- [ ] Checklist déploiement complète

### **Résultat Test 8**
- [ ] ✅ Documentation complète et claire
- [ ] ❌ Corrections nécessaires

**Corrections à faire** : _____________________________________

---

## 🧹 **Nettoyage Post-Tests**

```bash
# Nettoyer les dossiers de test
rm -rf ~/Desktop/TEST_ZIP_INSTALL
rm -rf ~/Desktop/TEST_GIT_INSTALL
rm -rf ~/Desktop/TEST_MIGRATION
rm -rf ~/Desktop/TEST_ZIP_INSTALL_OLD

# Démonter carte de test
hdiutil detach /Volumes/TEST_CARD
rm ~/Desktop/test_card.dmg

# Nettoyer données test sur NAS
rm -rf /Volumes/O-GMIT_Data/TEST_PROJECT
```

---

## ✅ **Résumé Final**

| Test | Statut | Notes |
|------|--------|-------|
| 1. Installation ZIP | ☐ Pass / ☐ Fail | _________ |
| 2. Installation Git | ☐ Pass / ☐ Fail | _________ |
| 3. Authentification | ☐ Pass / ☐ Fail | _________ |
| 4. Workflow Copie | ☐ Pass / ☐ Fail | _________ |
| 5. update.sh | ☐ Pass / ☐ Fail | _________ |
| 6. Migration ZIP→Git | ☐ Pass / ☐ Fail | _________ |
| 7. Rollback Git | ☐ Pass / ☐ Fail | _________ |
| 8. Documentation | ☐ Pass / ☐ Fail | _________ |

---

## 🚦 **Décision Finale**

**Tous les tests passés ?**

- [ ] ✅ **OUI** → Distribuer `O-GMIT_Beta_v9.0.zip` + Tokens aux testeurs
- [ ] ❌ **NON** → Corriger les problèmes identifiés et re-tester

---

## 📞 **En Cas de Problème**

Si un test échoue :

1. **Noter les détails** :
   - Test concerné
   - Message d'erreur exact
   - Logs agent (`cat agent.log`)
   - Logs serveur (`docker-compose logs api`)

2. **Débugger** :
   - Activer `LOG_LEVEL=DEBUG` dans `.env`
   - Re-tester
   - Analyser les logs détaillés

3. **Corriger & Re-tester** :
   - Faire les modifications nécessaires
   - Git commit + push
   - Re-exécuter les tests concernés

---

**Bonne validation !** 🚀
