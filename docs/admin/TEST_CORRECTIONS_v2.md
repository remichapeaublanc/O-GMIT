# 🧪 Tests Ciblés - Corrections v9.5 Beta v2

**Date** : 2025-11-24
**Version ZIP** : O-GMIT_Installer_v9.5_Beta_v2.zip
**Objectif** : Valider UNIQUEMENT les 7 corrections apportées suite aux premiers tests

---

## ✅ Tests à Effectuer

### **Test C1 - Montage SMB Automatique**

**Ce qui a changé** : Ajout proposition montage automatique si volume non détecté

**Procédure** :
1. [ ] S'assurer que le volume O-GMIT_Data n'est PAS monté : `umount /Volumes/O-GMIT_Data`
2. [ ] Lancer `INSTALLER.command` → Option 1 (Offline)
3. [ ] Suivre wizard jusqu'à l'étape "Volume NAS"
4. [ ] Vérifier message : `⚠️ Volume 'O-GMIT_Data' non trouvé`
5. [ ] Vérifier proposition : `Voulez-vous monter le volume automatiquement ?`
6. [ ] Répondre **Oui**
7. [ ] Vérifier ouverture Finder avec adresse SMB
8. [ ] Vérifier instructions affichées (utilisateur/mot de passe)
9. [ ] Monter le volume
10. [ ] Appuyer sur Entrée
11. [ ] Vérifier message : `✅ Volume 'O-GMIT_Data' monté avec succès`

**Résultat attendu** : ✅ Volume monté via helper SMB automatique

**Résultat** : ☐ PASS | ☐ FAIL
**Notes** : ________________________________________________

---

### **Test C2 - Protection Dossier Installer**

**Ce qui a changé** : Impossible d'installer dans le dossier de l'installer

**Procédure** :
1. [ ] Lancer `INSTALLER.command` → Option 1 (Offline)
2. [ ] Suivre wizard
3. [ ] Quand demandé le dossier d'installation, entrer le chemin du dossier de l'installer lui-même
   - Exemple : `~/Desktop/O-GMIT_Installer` (si installer décompressé là)
4. [ ] Appuyer sur Entrée

**Résultat attendu** :
```
❌ ERREUR : Installation dans le dossier de l'installer interdite !

Le dossier de l'installer est réservé :
  /Users/.../O-GMIT_Installer

L'installation doit se faire dans un dossier séparé.
Suggestions :
  • ~/Documents/O-GMIT
  • ~/Desktop/O-GMIT
```

**Résultat** : ☐ PASS | ☐ FAIL
**Notes** : ________________________________________________

---

### **Test C3 - Lancement Automatique Agent (Installation)**

**Ce qui a changé** : Agent se lance automatiquement après installation

**Procédure** :
1. [ ] Lancer `INSTALLER.command` → Option 1 (Offline)
2. [ ] Compléter installation avec dossier : `~/Documents/O-GMIT`
3. [ ] Attendre fin installation
4. [ ] Vérifier message : `🚀 Lancement de l'agent...`
5. [ ] Vérifier message : `✅ Agent démarré en arrière-plan`
6. [ ] Vérifier logs : `cat ~/Documents/O-GMIT/agent/agent.log | tail -20`

**Résultat attendu** : Agent démarré automatiquement, logs montrent connexion au serveur

**Résultat** : ☐ PASS | ☐ FAIL
**Notes** : ________________________________________________

---

### **Test C4 - Mémorisation Chemin Installation**

**Ce qui a changé** : Installer se souvient du dernier chemin utilisé

**Procédure** :
1. [ ] Supprimer cache existant : `rm ~/.ogmit_installer_cache`
2. [ ] Première installation : Option 1, dossier `~/Desktop/O-GMIT_Test1`
3. [ ] Attendre fin installation
4. [ ] Vérifier création cache : `cat ~/.ogmit_installer_cache`
   - Devrait contenir : `/Users/.../Desktop/O-GMIT_Test1`
5. [ ] Supprimer installation : `rm -rf ~/Desktop/O-GMIT_Test1`
6. [ ] Relancer `INSTALLER.command` → Option 1
7. [ ] Vérifier proposition par défaut : `~/Desktop/O-GMIT_Test1` (chemin précédent)

**Résultat attendu** : Chemin précédent proposé automatiquement

**Résultat** : ☐ PASS | ☐ FAIL
**Notes** : ________________________________________________

---

### **Test C5 - Reconfiguration Item par Item**

**Ce qui a changé** : Reconfig demande modification de chaque élément individuellement

**Procédure** :
1. [ ] Avoir installation fonctionnelle (Option 1 ou 2)
2. [ ] Lancer `INSTALLER.command` → Option 4 (Reconfigurer)
3. [ ] Vérifier détection installation
4. [ ] Vérifier lecture config actuelle : `📖 Lecture configuration actuelle...`
5. [ ] **Item 1 - API URL** :
   - [ ] Affiche valeur actuelle : `Actuel : http://...`
   - [ ] Demande : `Conserver cette valeur ? [O/n]`
   - [ ] Tester conserver (O) et changer (n)
6. [ ] **Item 2 - Token API** :
   - [ ] Affiche token masqué : `Actuel : abc12345...xyz9`
   - [ ] Demande : `Conserver ce token ? [O/n]`
   - [ ] Tester changer le token
7. [ ] **Item 3 - Nom Agent** :
   - [ ] Affiche nom actuel
   - [ ] Demande : `Conserver ce nom ? [O/n]`
   - [ ] Changer pour `test-reconfig`
8. [ ] **Item 4 - Chemin Volume** :
   - [ ] Affiche chemin actuel
   - [ ] Proposer conserver
9. [ ] **Item 5 - Mode Transfert** :
   - [ ] Affiche mode actuel
   - [ ] Proposer conserver
10. [ ] Vérifier message : `✅ Reconfiguration terminée !`
11. [ ] Vérifier lancement auto agent : `🚀 Lancement de l'agent...`
12. [ ] Vérifier nouveau nom dans logs : `grep "test-reconfig" ~/Documents/O-GMIT/agent/agent.log`

**Résultat attendu** : Chaque item modifiable, agent relancé avec nouvelle config

**Résultat** : ☐ PASS | ☐ FAIL
**Notes** : ________________________________________________

---

### **Test C6 - Lancement Auto après Mise à Jour**

**Ce qui a changé** : Agent se lance automatiquement après update

**Procédure** :
1. [ ] Avoir installation Git : `~/Documents/O-GMIT`
2. [ ] Arrêter agent si démarré : `pkill -f start_agent.sh`
3. [ ] Lancer `INSTALLER.command` → Option 3 (Update)
4. [ ] Vérifier détection installation
5. [ ] Attendre fin update.sh
6. [ ] Vérifier message : `🚀 Lancement de l'agent...`
7. [ ] Vérifier message : `✅ Agent démarré en arrière-plan`
8. [ ] Vérifier processus : `ps aux | grep start_agent`

**Résultat attendu** : Agent relancé automatiquement après mise à jour

**Résultat** : ☐ PASS | ☐ FAIL
**Notes** : ________________________________________________

---

### **Test C7 - Structure Dossiers Unifiée (ZIP)**

**Ce qui a changé** : Installation ZIP crée maintenant un dossier séparé (comme Git)

**Procédure** :
1. [ ] Lancer `INSTALLER.command` → Option 1 (Offline)
2. [ ] Dossier d'installation : `~/Documents/O-GMIT`
3. [ ] Compléter installation
4. [ ] Vérifier structure créée :
```bash
ls -la ~/Documents/O-GMIT/
# Devrait montrer :
# agent/
#   ├── src/
#   ├── venv/
#   ├── .env
#   ├── requirements.txt
#   ├── setup_wizard.py
#   └── start_agent.sh
```
5. [ ] Vérifier que le dossier installer (`O-GMIT_Installer/`) est intact et séparé
6. [ ] Vérifier que l'agent fonctionne depuis `~/Documents/O-GMIT/agent/`

**Résultat attendu** : Structure identique à Git, installer séparé et réutilisable

**Résultat** : ☐ PASS | ☐ FAIL
**Notes** : ________________________________________________

---

### **Test C8 - Chemin Personnalisé avec Cache**

**Ce qui a changé** : Cache fonctionne même avec chemins personnalisés

**Procédure** :
1. [ ] Supprimer cache : `rm ~/.ogmit_installer_cache`
2. [ ] Option 1, installer dans : `~/Desktop/Mon_O-GMIT_Perso`
3. [ ] Attendre fin installation
4. [ ] Vérifier cache : `cat ~/.ogmit_installer_cache`
5. [ ] Lancer Option 3 (Update)
6. [ ] Vérifier proposition automatique : `~/Desktop/Mon_O-GMIT_Perso`
7. [ ] Vérifier que l'update fonctionne (pas d'erreur "introuvable")

**Résultat attendu** : Cache et update fonctionnent avec chemins personnalisés

**Résultat** : ☐ PASS | ☐ FAIL
**Notes** : ________________________________________________

---

## 📊 Récapitulatif

| Test | Description | Statut |
|------|-------------|--------|
| C1 | Montage SMB auto | ☐ |
| C2 | Protection installer | ☐ |
| C3 | Auto-launch install | ☐ |
| C4 | Cache chemins | ☐ |
| C5 | Reconfig item/item | ☐ |
| C6 | Auto-launch update | ☐ |
| C7 | Structure unifiée | ☐ |
| C8 | Cache perso | ☐ |

---

## ✅ Validation Finale

**Critères de succès** : TOUS les tests C1-C8 doivent passer

- [ ] C1 : Montage SMB automatique fonctionne
- [ ] C2 : Installation dans installer interdite
- [ ] C3 : Agent se lance après installation
- [ ] C4 : Chemin mémorisé entre sessions
- [ ] C5 : Reconfig modifie chaque item
- [ ] C6 : Agent se lance après update
- [ ] C7 : ZIP crée structure séparée
- [ ] C8 : Cache fonctionne avec chemins perso

**Si tous passent** : ✅ Version prête pour beta testeurs

**Si échecs** : Noter problèmes, corriger, recréer ZIP, re-tester

---

## 📝 Notes de Test

**Testeur** : _______________
**Date** : _______________
**Mac** : _______________

**Observations** :
```
[Espace pour notes libres]
```

**Problèmes rencontrés** :
```
[Espace pour notes libres]
```

---

**⚠️ IMPORTANT** : Ces tests sont focalisés sur les 7 corrections. Si vous voulez tester l'ensemble du système, utilisez `TEST_PLAN_BETA.md`.
