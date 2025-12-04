# Audit #1 : État actuel de l'agent web (PWA) post-refactoring

**Date :** 2025-12-04
**Version PWA :** 11.5.0
**Contexte :** Suite au refactoring (découpage monolithique → modules), l'agent web ne fonctionne plus.

---

## 📋 RÉSUMÉ EXÉCUTIF

| Aspect | État | Gravité |
|--------|------|---------|
| **Architecture modulaire** | ✅ Correct | - |
| **Dépendances externes** | ⚠️ **1 référence trouvée** | **CRITIQUE** |
| **Ordre de chargement** | ✅ Correct | - |
| **Logique métier** | ✅ Préservée | - |
| **État actuel** | ❌ **Non fonctionnel** | **BLOQUANT** |

---

## 1. ARCHITECTURE POST-REFACTORING

### Structure actuelle

```
pwa/
├── index.html                      ← Point d'entrée HTML
├── manifest.json                   ← PWA manifest
├── nginx.conf                      ← Config nginx
├── lib/
│   ├── xxhash-loader.js           ← Loader ESM
│   └── xxhash-wasm.esm.js         ← xxhash local (OK)
├── js/
│   ├── config.js                  ← Constants, state, config
│   ├── http.js                    ← HTTP + SSE
│   ├── ui.js                      ← UI functions
│   ├── hash.js                    ← Hashing + manifest
│   ├── device.js                  ← Device fingerprinting
│   ├── upload.js                  ← Upload logic
│   ├── commands.js                ← Server commands + heartbeat
│   └── app.js                     ← Entry point (init)
└── css/
    └── main.css                   ← Styles
```

### Ordre de chargement (index.html lignes 238-255)

```html
<!-- Ordre critique -->
<script src="lib/xxhash-loader.js?v=11.5"></script>    <!-- 1. Loader xxhash -->
<script src="js/config.js?v=11.5"></script>            <!-- 2. Config/State -->
<script src="js/http.js?v=11.5"></script>              <!-- 3. HTTP -->
<script src="js/ui.js?v=11.5"></script>                <!-- 4. UI -->
<script src="js/hash.js?v=11.5"></script>              <!-- 5. Hash -->
<script src="js/device.js?v=11.5"></script>            <!-- 6. Device -->
<script src="js/upload.js?v=11.5"></script>            <!-- 7. Upload -->
<script src="js/commands.js?v=11.5"></script>          <!-- 8. Commands -->
<script src="js/app.js?v=11.5"></script>               <!-- 9. Init -->
```

✅ **L'ordre est correct** - Respecte les dépendances inter-modules.

---

## 2. ANALYSE DES MODULES

### ✅ config.js (680 lignes)
- **Rôle :** Constantes, state global, validation
- **État :** Complet et fonctionnel
- **Points positifs :**
  - Auto-détection serveur (HTTP fallback)
  - Token validation
  - Date constraints
  - Heartbeat PWA configuré
- **Exports :** `window.OGMIT` avec 30+ fonctions

### ✅ http.js (213 lignes)
- **Rôle :** Communication HTTP + SSE
- **État :** Complet
- **Points positifs :**
  - `fetchWithRetry` avec backoff exponentiel
  - SSE client avec reconnexion automatique
  - Fallback HTTP polling si SSE échoue
- **Endpoint SSE :** `/api/stream?client_type=pwa&filters=command&token=...`

### ✅ ui.js (573 lignes)
- **Rôle :** Interface utilisateur
- **État :** Complet
- **Fonctions :** Navigation, status, modals, formatage, dropzone, progress

### ✅ hash.js (317 lignes)
- **Rôle :** Hashing xxHash64 + manifest
- **État :** Complet
- **Logique :**
  - Quick hash (premier + dernier Mo)
  - Small files signature virtuelle (`<50MB`)
  - Card signature (SHA256 ou xxhash fallback)
  - Compatible avec agent macOS

### ✅ device.js (426 lignes)
- **Rôle :** Device fingerprinting + historique uploads
- **État :** Complet
- **Fonctions :** Session ID, fingerprint WebGL, duplicate detection

### ⚠️ upload.js (300+ lignes, tronqué dans la lecture)
- **Rôle :** Orchestration upload complet
- **État :** **À vérifier** (lecture partielle)
- **Étapes :**
  1. Hash rapide
  2. Identification carte
  3. Init/Resume
  4. Upload fichiers
  5. Finalisation

### ✅ commands.js (602 lignes)
- **Rôle :** Commands serveur (PAUSE/RESUME/CANCEL/BLOCK) + heartbeat
- **État :** Complet
- **Fonctions :**
  - Polling SSE + HTTP fallback
  - `handleServerCommand`
  - `syncStatusToServer` avec retry
  - Heartbeat PWA toutes les 10s
  - Repair ciblé des fichiers corrompus

### ✅ app.js (468 lignes)
- **Rôle :** Point d'entrée, initialisation
- **État :** Complet
- **Séquence init :**
  1. Attend xxhash
  2. Init date
  3. Auto-detect serveur
  4. Load config lists
  5. Restore token
  6. Setup event listeners

---

## 3. DÉPENDANCES EXTERNES (Audit préliminaire)

### ❌ **PROBLÈME CRITIQUE TROUVÉ**

**Fichier :** `pwa/lib/xxhash-wasm.esm.js`
**Ligne 1 :** Commentaire mentionnant `jsdelivr`

```javascript
/**
 * Bundled by jsDelivr using Rollup v2.79.2 and Terser v5.39.0.
 * Original file: /npm/xxhash-wasm@1.0.2/esm/xxhash-wasm.js
 *
 * Do NOT use SRI with dynamically generated files! More information: https://www.jsdelivr.com/using-sri-with-dynamic-files
 */
```

**Analyse :**
- ⚠️ Référence URL externe dans commentaire : `https://www.jsdelivr.com/using-sri-with-dynamic-files`
- ✅ **MAIS** : C'est uniquement un commentaire (pas de code chargé)
- ✅ Le fichier est bien **local** (pas de `import()` ou `fetch()` externe)
- ✅ Le code est du **WebAssembly compilé** (pas de dépendance runtime)

**Verdict :** ✅ **Faux positif** - Pas de problème fonctionnel offline.

### ✅ Autres modules

Aucune référence externe trouvée dans :
- `config.js` : Pas d'URL externe
- `http.js` : Uniquement `config.serverUrl` (local)
- `ui.js` : Pas d'URL externe
- `hash.js` : Pas d'URL externe
- `device.js` : Pas d'URL externe
- `commands.js` : Pas d'URL externe
- `app.js` : Pas d'URL externe

---

## 4. BUGS POTENTIELS IDENTIFIÉS

### 🔍 Hypothèses sur pourquoi ça ne marche plus

#### A. Problème de namespace global `OGMIT`

**Observation :** Chaque module exporte vers `window.OGMIT`

**Risque :** Race condition si modules se chargent dans le mauvais ordre.

**Vérification nécessaire :**
```javascript
// Chaque fichier fait:
window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, { ... });
```

**Solution :** ✅ Déjà implémentée (pattern safe)

#### B. Erreurs de référence entre modules

**Problèmes possibles :**
1. `upload.js` appelle `OGMIT.handleCardIdentification` avant que `hash.js` soit chargé
2. `app.js` appelle `OGMIT.validateToken` avant que `config.js` soit prêt

**Solution :** Vérifier l'ordre dans `index.html` (déjà fait → OK)

#### C. Callbacks HTML vs modules

**Fichiers HTML avec `onclick` :**
```html
<button onclick="validateConfig('folder')">  <!-- app.js -->
<button onclick="startUpload()">             <!-- upload.js -->
<button onclick="togglePause()">             <!-- upload.js -->
```

**Vérification :**
- ✅ `app.js` définit `window.validateConfig` (ligne 223)
- ⚠️ `upload.js` doit définir `window.startUpload`, `window.togglePause`

**ACTION :** Lire `upload.js` en entier pour vérifier les exports globaux.

#### D. Problème xxhash loading

**Séquence critique :**
1. `xxhash-loader.js` → charge `xxhash-wasm.esm.js` (ESM import)
2. `config.js` → `initXXHash()` attend `window.xxhash`
3. `app.js` → `waitForXXHash()` polling 50x100ms

**Risque :** ESM `import()` asynchrone peut échouer silencieusement.

**Solution :** Vérifier `window.OGMIT.xxhashLoadError` dans console

---

## 5. TESTS À EFFECTUER

### Test 1 : Console Browser
```javascript
// Ouvrir PWA dans navigateur, console DevTools:
console.log(window.OGMIT);           // Doit contenir tous les exports
console.log(window.xxhash);          // Doit être une fonction
console.log(window.OGMIT.xxhashInstance);  // Doit être un objet après init
```

### Test 2 : Ordre de chargement
```javascript
// Ajouter en haut de chaque module:
console.log('[MODULE_NAME] Chargé');
// Vérifier l'ordre dans console
```

### Test 3 : Erreurs réseau
```javascript
// Network tab DevTools:
// - Vérifier qu'aucun fichier .js ne 404
// - Vérifier qu'aucun CDN externe n'est appelé
```

### Test 4 : Mode offline
```javascript
// DevTools → Application → Service Workers → Offline
// Recharger la page → doit charger
```

---

## 6. COMPARAISON AVEC VERSION MONOLITHIQUE

### Avantages du refactoring
✅ Lisibilité : 9 fichiers de ~200-600 lignes vs 1 fichier de ~3000 lignes
✅ Maintenabilité : Modifications ciblées
✅ Séparation des préoccupations : 1 module = 1 responsabilité
✅ Debugging : Stack traces plus claires

### Inconvénients introduits
❌ Complexité de chargement : 9 fichiers à synchroniser
❌ Namespace global : `window.OGMIT` partagé
❌ Debugging : Erreurs peuvent être cachées dans l'ordre de chargement

---

## 7. POINTS BLOQUANTS SUSPECTÉS

### 🔴 Priorité 1 : Vérifier `upload.js` complet

**Raison :** Lecture tronquée (300 lignes sur ?)

**Action :**
```bash
wc -l /Volumes/O-GMIT_Server/pwa/js/upload.js
cat /Volumes/O-GMIT_Server/pwa/js/upload.js | grep "window\."
```

**Ce qu'on cherche :**
- `window.startUpload = ...`
- `window.togglePause = ...`
- `window.cancelUpload = ...`
- `window.resetUploader = ...`

### 🔴 Priorité 2 : Tester dans un navigateur

**Action :**
1. Ouvrir `http://localhost:8080` (ou IP PWA)
2. Ouvrir DevTools Console
3. Noter toutes les erreurs JavaScript
4. Vérifier `window.OGMIT` après chargement

### 🔴 Priorité 3 : Comparer avec backup monolithique

**Si existe :**
```bash
diff /Volumes/O-GMIT_Server/pwa/index_backup.html /Volumes/O-GMIT_Server/pwa/index.html
```

**Chercher :** Différences dans les scripts chargés

---

## 8. RECOMMANDATIONS IMMÉDIATES

### Option A : Rollback temporaire
Si `index_backup.html` contient l'ancienne version monolithique :
```bash
# Backup version refactorée
mv /Volumes/O-GMIT_Server/pwa/index.html /Volumes/O-GMIT_Server/pwa/index_refactored.html

# Restaurer version monolithique
cp /Volumes/O-GMIT_Server/pwa/index_backup.html /Volumes/O-GMIT_Server/pwa/index.html

# Tester
docker restart ogmit-pwa-server
```

**Avantage :** Débloque immédiatement la production
**Inconvénient :** Perd le travail de refactoring

### Option B : Debug méthodique du refactoring
1. Lire `upload.js` en entier
2. Vérifier tous les `window.*` exports
3. Tester dans navigateur avec console ouverte
4. Corriger les erreurs une par une

**Avantage :** Conserve le refactoring
**Inconvénient :** Peut prendre du temps

### Option C : Refactoring progressif
1. Rollback vers monolithique
2. Extraire **1 module à la fois** (commencer par `config.js`)
3. Tester après chaque extraction
4. Continuer si tests OK

**Avantage :** Approche sécurisée
**Inconvénient :** Plus long (1-2h par module)

---

## 9. CONCLUSION AUDIT #1

### État actuel
- ✅ **Architecture modulaire correcte**
- ✅ **Pas de dépendances externes critiques**
- ❌ **État fonctionnel non vérifié** (nécessite test browser)
- ⚠️ **Lecture partielle de `upload.js`** (bloquant)

### Prochaines étapes
1. **URGENT :** Lire `upload.js` en entier
2. **URGENT :** Tester dans navigateur
3. **CRITIQUE :** Décider rollback vs debug vs refactoring progressif

### Estimation temps de réparation
- **Si bugs mineurs** (exports manquants) : 30 min - 1h
- **Si bugs logiques** (race conditions) : 2-4h
- **Si architecture cassée** : Recommander rollback

---

**Auteur :** Claude Code
**Fin Audit #1**
