# 🧪 O-GMIT v9.6 Beta - Procédure de Test Pré-Distribution

**Date** : 24 Novembre 2024
**Version** : 9.6.0-beta
**Temps estimé** : 15-20 minutes (test rapide) | 45-60 minutes (test complet)

---

## 🚀 Test Rapide (15 min) - RECOMMANDÉ

### Test 1 : Installation Offline (5 min)

```bash
# Décompresser le ZIP
cd ~/Desktop
unzip ~/Documents/O-GMIT_Installer_v9.6_Beta.zip

# Lancer l'installateur
cd O-GMIT_Installer
open INSTALLER.command
```

**Suivre l'assistant et répondre** :
1. **Choix menu** : `1` (Installation Offline)
2. **Token API** : `demo_admin_xxxxxxxxxxxxxxxx`
3. **Mode connexion** : `1` (Studio/Local)
4. **Nom agent** : Accepter la proposition (Entrée)
5. **Dossier** : Accepter `~/Documents/O-GMIT` (Entrée)

✅ **Validations** :
- [ ] Menu s'affiche correctement
- [ ] Token API demandé et accepté
- [ ] Volume NAS détecté : "O-GMIT_Data déjà monté" OU proposition montage automatique
- [ ] Installation complète sans erreur
- [ ] Agent démarre automatiquement dans nouveau Terminal
- [ ] Titre Terminal : "O-GMIT Agent"

### Test 2 : Interface Web (2 min)

Ouvrir : http://192.168.1.200:8501

✅ **Validations** :
- [ ] Interface charge correctement
- [ ] Pas d'erreur 401 ou authentification
- [ ] Dropdown agent disponible (peut être vide si pas de carte)

### Test 3 : Copie Complète (6 min)

**Insérer une carte mémoire ou clé USB de test**

✅ **Validations dans l'interface** :
- [ ] Agent apparaît dans le dropdown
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
- [ ] Fichiers présents sur NAS : `/Volumes/O-GMIT_Data/TEST_PROJECT/RUSHES/[DATE]/Test_Admin/`

### Test 4 : Mise à Jour (2 min)

```bash
cd ~/Desktop/O-GMIT_Installer
open INSTALLER.command
```

**Choix menu** : `3` (Mise à Jour)

✅ **Validations** :
- [ ] Détection automatique de l'installation
- [ ] Affiche chemin détecté : `~/Documents/O-GMIT`
- [ ] Propose mise à jour
- [ ] Applique mise à jour sans erreur
- [ ] Agent redémarre automatiquement

---

## ✅ Décision : Prêt à Distribuer ?

**SI tous les tests rapides passent** :
- ✅ **OUI** → Distribuer le ZIP + Tokens aux beta testeurs
- ❌ **NON** → Consulter les tests détaillés ci-dessous pour identifier le problème

---

## 🔬 Tests Détaillés (Optionnels - Si échec)

### Test Détaillé A : Reconfiguration Item par Item

```bash
cd ~/Desktop/O-GMIT_Installer
open INSTALLER.command
```

**Choix menu** : `4` (Reconfigurer)

✅ **Validations** :
- [ ] Détection installation existante
- [ ] Affiche config actuelle :
  - [ ] API URL avec valeur actuelle
  - [ ] Token masqué (abc12345...xyz9)
  - [ ] Nom agent actuel
  - [ ] Volume NAS
  - [ ] Mode transfert
- [ ] Demande confirmation pour chaque item : `Conserver cette valeur ? [O/n]`
- [ ] Permet modification de chaque item
- [ ] Sauvegarde nouvelle config
- [ ] Agent redémarre automatiquement

### Test Détaillé B : Installation Git

```bash
cd ~/Desktop
rm -rf TEST_GIT_INSTALL
open ~/Desktop/O-GMIT_Installer/INSTALLER.command
```

**Choix menu** : `2` (Installation Git)

**Suivre instructions** :
1. **Token API** : `demo_admin_xxxxxxxxxxxxxxxx`
2. **Mode connexion** : `1` (Studio)
3. **Nom agent** : `test-git-agent`
4. **Dossier** : Accepter `~/Documents/O-GMIT-GitHub` (Entrée)

✅ **Validations** :
- [ ] Vérification Git installé
- [ ] Clone du repo réussi
- [ ] Structure créée : `~/Documents/O-GMIT-GitHub/agent/`
- [ ] Dossier `.git/` présent
- [ ] Script `update.sh` présent
- [ ] Installation dépendances OK
- [ ] Agent démarre automatiquement
- [ ] Interface web reconnaît le nouvel agent

### Test Détaillé C : Protection Dossier Installer

```bash
cd ~/Desktop/O-GMIT_Installer
open INSTALLER.command
```

**Choix menu** : `1` (Installation Offline)

**Quand demandé le dossier** : Entrer le chemin du dossier installer lui-même
Exemple : `~/Desktop/O-GMIT_Installer`

✅ **Validation** :
- [ ] Erreur affichée : "Installation dans le dossier de l'installer interdite"
- [ ] Suggestions proposées (`~/Documents/O-GMIT`, etc.)
- [ ] Redemande un chemin valide
- [ ] N'installe rien dans le dossier installer

### Test Détaillé D : Cache Chemins

**Test 1 : Première installation crée cache**
```bash
rm ~/.ogmit_installer_cache 2>/dev/null
cd ~/Desktop/O-GMIT_Installer
open INSTALLER.command
```

Installation vers : `~/Documents/O-GMIT_TEST1`

✅ **Validations** :
- [ ] Installation réussie
- [ ] Fichier cache créé : `cat ~/.ogmit_installer_cache`
- [ ] Cache contient : `/Users/.../Documents/O-GMIT_TEST1`

**Test 2 : Cache propose chemin précédent**
```bash
rm -rf ~/Documents/O-GMIT_TEST1
open ~/Desktop/O-GMIT_Installer/INSTALLER.command
```

✅ **Validation** :
- [ ] Proposition par défaut : `~/Documents/O-GMIT_TEST1` (chemin du cache)

**Test 3 : Cache intelligent ZIP vs Git**
```bash
# Après installation ZIP vers ~/Documents/O-GMIT
# Puis lancer installation Git
open ~/Desktop/O-GMIT_Installer/INSTALLER.command
```

**Choix menu** : `2` (Installation Git)

✅ **Validation** :
- [ ] Propose `~/Documents/O-GMIT-GitHub` (pas le chemin ZIP du cache)
- [ ] Cache ne confond pas ZIP et Git

### Test Détaillé E : Montage SMB Automatique

**Démonter le volume NAS** :
```bash
umount /Volumes/O-GMIT_Data 2>/dev/null || diskutil unmount /Volumes/O-GMIT_Data
```

**Lancer installation** :
```bash
open ~/Desktop/O-GMIT_Installer/INSTALLER.command
```

✅ **Validations** :
- [ ] Détecte volume non monté : "Volume 'O-GMIT_Data' non trouvé"
- [ ] Propose montage automatique : "Voulez-vous monter le volume automatiquement ?"
- [ ] Si Oui : Ouvre Finder avec adresse SMB
- [ ] Affiche instructions (utilisateur/mot de passe)
- [ ] Attend montage utilisateur
- [ ] Après montage : "Volume 'O-GMIT_Data' monté avec succès"

---

## 🧹 Nettoyage Post-Tests

```bash
# Supprimer installations de test
rm -rf ~/Desktop/O-GMIT_Installer
rm -rf ~/Documents/O-GMIT
rm -rf ~/Documents/O-GMIT-GitHub
rm -rf ~/Documents/O-GMIT_TEST1

# Supprimer données test NAS
rm -rf /Volumes/O-GMIT_Data/TEST_PROJECT

# Supprimer cache
rm ~/.ogmit_installer_cache
```

---

## 📊 Résumé des Tests

| Test | Temps | Critique | Statut |
|------|-------|----------|--------|
| Installation Offline | 5 min | 🔴 | ☐ Pass / ☐ Fail |
| Interface Web | 2 min | 🔴 | ☐ Pass / ☐ Fail |
| Copie Complète | 6 min | 🔴 | ☐ Pass / ☐ Fail |
| Mise à Jour | 2 min | 🔴 | ☐ Pass / ☐ Fail |
| Reconfiguration | 5 min | 🟡 | ☐ Pass / ☐ Fail |
| Installation Git | 10 min | 🟡 | ☐ Pass / ☐ Fail |
| Protection Installer | 3 min | 🟡 | ☐ Pass / ☐ Fail |
| Cache Chemins | 5 min | 🟡 | ☐ Pass / ☐ Fail |
| Montage SMB Auto | 3 min | 🟡 | ☐ Pass / ☐ Fail |

**Légende** : 🔴 Critique | 🟡 Important | 🟢 Optionnel

---

## 🐛 En Cas de Problème

### L'assistant ne démarre pas
→ Vérifiez permissions : `chmod +x INSTALLER.command`

### Erreur "Token API invalide"
→ Vérifiez le token dans tokens.yaml sur le serveur

### Volume NAS introuvable malgré montage manuel
→ Vérifiez le nom exact : `ls /Volumes/` doit montrer `O-GMIT_Data`

### Agent ne démarre pas : "ModuleNotFoundError"
→ Environnement virtuel non créé correctement
→ Relancez : `cd ~/Documents/O-GMIT/agent && rm -rf venv && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`

### Copie échoue : "Permission Denied"
→ Vérifiez rsync moderne : `brew install rsync && which rsync` (doit montrer `/opt/homebrew/bin/rsync`)

### Pour debug avancé
```bash
# Lancer agent en mode debug
cd ~/Documents/O-GMIT/agent
source venv/bin/activate
LOG_LEVEL=DEBUG python3 src/main.py

# Consulter logs
tail -f agent.log
```

---

## 📞 Support

Si un test critique échoue :
1. Noter le message d'erreur exact
2. Capturer les logs : `cat ~/Documents/O-GMIT/agent/agent.log | tail -50`
3. Vérifier logs serveur : `ssh nas-ogmit && docker-compose logs api | tail -50`
4. Analyser et corriger avant distribution

---

**Bonne validation !** 🚀
