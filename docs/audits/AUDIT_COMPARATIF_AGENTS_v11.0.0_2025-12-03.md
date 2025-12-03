# Audit Comparatif des Agents O-GMIT v11.0.0

**Date**: 3 décembre 2025
**Version auditée**: v11.0.0
**Auditeur**: Claude Code

---

## Résumé Exécutif

Ce rapport compare en détail les deux agents de transfert d'O-GMIT :
- **Agent macOS** : Application Python native (~2500 lignes réparties sur 5 fichiers)
- **Agent Web (PWA)** : Application JavaScript (~3000 lignes dans app.js)

### Conclusion Principale

Les deux agents sont **fonctionnellement équivalents** pour les opérations de base, mais l'Agent macOS est **significativement plus avancé** grâce à :
- Transfert rsync natif (vs HTTP chunks)
- Détection automatique des cartes
- Gestion du mode RESUME/REPAIR intégrée
- Vérification post-transfert côté serveur

**Recommandation** : Mettre la PWA au niveau de l'Agent macOS sur certaines fonctionnalités clés identifiées ci-dessous.

---

## 1. Comparaison des Constantes

### Constantes de Hash

| Constante | Agent macOS | PWA | Identique |
|-----------|-------------|-----|-----------|
| `QUICK_HASH_SAMPLE_SIZE` | 1 MB (1024*1024) | 1 MB (1024*1024) | ✅ |
| `QUICK_HASH_THRESHOLD` | 50 MB (50*1024*1024) | 50 MB (50*1024*1024) | ✅ |
| Méthode petits fichiers | `virtual_sig_v2` | `small_${hash}` | ✅ |
| Algorithme hash | xxHash64 | xxHash64 (wasm) | ✅ |

**Note** : Les deux agents utilisent exactement la même logique de hash depuis v10.17.12 (harmonisation).

### Constantes de Filtrage

| Constante | Agent macOS | PWA | Identique |
|-----------|-------------|-----|-----------|
| `IGNORED_DIRS` | Set{".Spotlight-V100", ".fseventsd", ".Trashes", "System Volume Information", "$RECYCLE.BIN"} | Array identique | ✅ |
| `IGNORED_FILES` | Set{".DS_Store", ".localized", "Thumbs.db", "desktop.ini"} | Array identique | ✅ |
| `IGNORED_PREFIXES` | Set{".", "._"} | Array{".", "._"} | ✅ |
| Fichiers vides | Ignorés | Ignorés | ✅ |
| Fichiers .mhl.json | Ignorés | Non mentionné | ⚠️ |

**Différence mineure** : L'Agent macOS ignore explicitement les fichiers `.mhl.json`, la PWA ne le fait pas (mais ces fichiers n'existent pas sur les cartes avant import).

### Constantes de Connexion

| Constante | Agent macOS | PWA | Commentaire |
|-----------|-------------|-----|-------------|
| `TIMEOUT` | 10s | 30s | PWA plus tolérante (réseau mobile) |
| `RETRY_ATTEMPTS` | 3 (implicite) | 5 | PWA plus persistante |
| `RETRY_DELAY_BASE` | N/A | 5000ms | PWA avec backoff |
| `RETRY_DELAY_MAX` | N/A | 60000ms | PWA avec backoff |
| `CHUNK_SIZE` | N/A (rsync) | 60 MB | PWA uniquement |
| `CHUNK_TIMEOUT` | N/A | 300s (5 min) | PWA uniquement |

---

## 2. Comparaison des Logiques d'Identification

### Flux d'Identification

```
┌─────────────────────────────────────────────────────────────────┐
│                      AGENT MACOS                                 │
├─────────────────────────────────────────────────────────────────┤
│ 1. Détection automatique carte (polling disques)                │
│ 2. Scan carte via CardScanner:                                  │
│    - _compute_signature() → signature carte                     │
│    - _generate_manifest() → manifest complet                    │
│ 3. Appel API /api/cards/identify                               │
│ 4. Notification serveur via /api/cards/notify-available         │
│ 5. Dashboard affiche les boutons selon le résultat              │
│ 6. Utilisateur crée le job → Agent reçoit via polling           │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                         PWA                                      │
├─────────────────────────────────────────────────────────────────┤
│ 1. Utilisateur sélectionne fichiers manuellement                │
│ 2. Calcul signature via computeQuickManifest()                  │
│ 3. Calcul cardSignature via computeCardSignature()              │
│ 4. Appel API /api/cards/identify                               │
│ 5. Modal de décision affiché à l'utilisateur                    │
│ 6. Création job directe via /api/uploads/init                   │
└─────────────────────────────────────────────────────────────────┘
```

### Différences Clés

| Aspect | Agent macOS | PWA |
|--------|-------------|-----|
| **Détection carte** | Automatique (polling 2s) | Manuelle (sélection fichiers) |
| **Scan** | Avant création job | Au moment de l'upload |
| **Notification serveur** | Via `/api/cards/notify-available` | Pas de notification pré-job |
| **Résultat identification** | Transmis au Dashboard | Modal dans la PWA |

### Gestion des Statuts d'Identification

| Statut API | Agent macOS | PWA | Comportement |
|------------|-------------|-----|--------------|
| `NEW` | `CardScanStatus.AVAILABLE` | `CONTINUE` | Nouvelle carte |
| `EXACT_MATCH` | `CardScanStatus.DUPLICATE` | Modal "Fichiers déjà importés" | Doublon |
| `PARTIAL_MATCH` | `CardScanStatus.DELTA_AVAILABLE` | Modal "Fichiers existants" | Delta |
| `RESUMABLE` | `CardScanStatus.FAILED_JOB_FOUND` | Modal "Transfert interrompu" | Reprise |

### Code Comparé - Identification

**Agent macOS (`card_scanner.py:439-516`)**:
```python
def _interpret_identify_result(self, scan_result, identify_result):
    status = identify_result.get("status", "NEW")

    if status == "NEW":
        scan_result.status = CardScanStatus.AVAILABLE

    elif status == "EXACT_MATCH":
        # Vérification seuil anti-faux-positif
        existing_percent = (existing_count / total_files) * 100
        if existing_percent < MIN_MATCH_PERCENT_FOR_PARTIAL:
            scan_result.status = CardScanStatus.AVAILABLE
            return
        scan_result.status = CardScanStatus.DUPLICATE
        # ... récupération métadonnées job original

    elif status == "PARTIAL_MATCH":
        # Même vérification seuil
        scan_result.status = CardScanStatus.DELTA_AVAILABLE
        scan_result.new_files_count = new_files_count
        scan_result.new_files = identify_result.get("new_files", [])

    elif status == "RESUMABLE":
        scan_result.status = CardScanStatus.FAILED_JOB_FOUND
        scan_result.failed_job_id = prev_job_id
        scan_result.failed_job_path = identify_result.get("previous_path")
```

**PWA (`app.js:1647-1722`)**:
```javascript
async function handleCardIdentification(result, quickManifest) {
    const status = result.status;

    if (status === 'NEW') {
        return 'CONTINUE';
    }

    if (status === 'EXACT_MATCH') {
        return await showDecisionModal({
            icon: '⚠️',
            title: 'Fichiers déjà importés',
            message: `Ces ${count} fichiers ont déjà été transférés.`,
            buttons: [
                { label: 'Annuler', value: 'CANCEL' },
                { label: 'Nouvelle copie', value: 'FORCE' }
            ]
        });
    }

    if (status === 'PARTIAL_MATCH') {
        if (result.prompt_required) {
            return await showDecisionModal({...});
        } else {
            return 'DELTA'; // Auto
        }
    }

    if (status === 'RESUMABLE') {
        return await showDecisionModal({
            icon: '🔄',
            title: 'Transfert interrompu',
            buttons: [
                { label: 'Annuler', value: 'CANCEL' },
                { label: 'Recommencer', value: 'FORCE' },
                { label: 'Reprendre', value: 'DELTA' }
            ]
        });
    }
}
```

### Différence Critique : Seuil Anti-Faux-Positif

L'Agent macOS applique un seuil de tolérance (`MIN_MATCH_PERCENT_FOR_PARTIAL = 1%`) pour éviter les faux positifs. Si moins de 1% des fichiers sont identiques, on considère la carte comme nouvelle.

**PWA** : Ce seuil n'est **pas implémenté** côté PWA. C'est l'API qui fait la vérification, mais la PWA pourrait afficher un faux positif si l'API ne le filtre pas.

**Recommandation** : Vérifier que l'API applique bien ce seuil, ou l'implémenter aussi côté PWA.

---

## 3. Comparaison des Logiques de Transfert

### Architecture de Transfert

```
┌─────────────────────────────────────────────────────────────────┐
│                      AGENT MACOS                                 │
├─────────────────────────────────────────────────────────────────┤
│ Méthode: rsync via subprocess                                   │
│                                                                 │
│ Options rsync:                                                  │
│   --archive --partial --inplace --size-only                     │
│   --progress --itemize-changes                                  │
│   --exclude=".*" --exclude="*.mhl.json"                         │
│                                                                 │
│ Avantages:                                                      │
│   - Transfert natif ultra-rapide (100+ MB/s)                   │
│   - Reprise automatique (--partial)                             │
│   - Détection différentielle (--size-only)                      │
│   - Pas de découpage en chunks                                  │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                         PWA                                      │
├─────────────────────────────────────────────────────────────────┤
│ Méthode: HTTP fetch avec chunks                                 │
│                                                                 │
│ Configuration:                                                  │
│   CHUNK_SIZE = 60 MB                                           │
│   MAX_CONCURRENT_CHUNKS = 3                                     │
│                                                                 │
│ Flux:                                                           │
│   1. /api/uploads/init → obtient upload_id                     │
│   2. Pour chaque fichier:                                       │
│      - Découpe en chunks de 60MB                                │
│      - POST /api/uploads/{id}/chunk (avec retry)               │
│      - POST /api/uploads/{id}/complete-file                    │
│   3. POST /api/uploads/{id}/complete                           │
│                                                                 │
│ Limitations:                                                    │
│   - ~10-20 MB/s max (limitation HTTP)                          │
│   - Overhead découpage/assemblage                               │
│   - Consommation mémoire navigateur                            │
└─────────────────────────────────────────────────────────────────┘
```

### Gestion du Mode DELTA

**Agent macOS** :
- Le serveur fournit `final_path` et `delta_mode: true`
- L'agent utilise les mêmes options rsync (--size-only détecte automatiquement)
- Pas de filtrage côté agent, rsync ignore les fichiers identiques

**PWA** :
- Reçoit `new_files` de l'API
- Filtre `uploadState.files` pour ne garder que les nouveaux
- Filtre aussi `quickManifest` pour cohérence

```javascript
// PWA app.js:1148-1162
if (userChoice === 'DELTA') {
    const newFilePaths = new Set(identifyResult.new_files.map(f => f.path));
    uploadState.files = uploadState.files.filter(f => {
        const path = f.webkitRelativePath || f.name;
        return newFilePaths.has(path);
    });
    uploadState.totalBytes = uploadState.files.reduce((sum, f) => sum + f.size, 0);
    quickManifest = quickManifest.filter(qm => newFilePaths.has(qm.path));
}
```

### Gestion du Mode RESUME

**Agent macOS** :
- Détecte le job FAILED via `CardScanStatus.FAILED_JOB_FOUND`
- Le serveur met `source_card_available = true` sur le job
- Dashboard affiche le bouton "Reprendre"
- L'agent reçoit le job avec `final_path` existant
- rsync --partial reprend où il s'était arrêté

**PWA** :
- Détecte via l'état sauvegardé en localStorage
- Vérifie `checkForResumableUpload()` au chargement
- Appelle `/api/uploads/{id}/resume` pour reprendre
- Utilise `completedFilesSet` pour sauter les fichiers déjà uploadés

```javascript
// PWA app.js:1304-1341
const completedFilesSet = new Set(uploadState.completedFiles || []);
for (let i = 0; i < uploadState.files.length; i++) {
    // ...
    if (uploadState.isResuming && completedFilesSet.has(filePath)) {
        console.log(`✓ Fichier SAUTÉ (déjà uploadé): ${filePath}`);
        skippedCount++;
        skippedBytes += file.size;
        uploadState.uploadedBytes += file.size;
        uploadState.skippedBytes += file.size;
        continue;
    }
    await uploadFile(file, manifestItem);
}
```

### Différence Critique : final_path

L'Agent macOS utilise le `final_path` fourni par le serveur (v11.0.0). La PWA **ne vérifie pas** le final_path et laisse le serveur décider du chemin via l'upload_id.

**Status** : OK - La PWA n'a pas besoin de gérer le path car c'est le serveur qui écrit les fichiers.

---

## 4. Comparaison des Logiques de Vérification

### Vérification Post-Transfert

**Agent macOS** :
1. rsync termine → agent appelle `/api/jobs/{id}/verify`
2. Serveur calcule les hash des fichiers copiés
3. Serveur compare avec le manifest original
4. Statut devient `VERIFIED_OK` ou `CORRUPTED`

**PWA** :
1. Chaque fichier : `/api/uploads/{id}/complete-file` avec `expected_hash`
2. Serveur vérifie le quick_hash du fichier assemblé
3. Si OK → continue, sinon → erreur
4. Fin : `/api/uploads/{id}/complete` → `VERIFIED_OK` ou erreur

### Workflow REVERIFY (macOS uniquement)

L'Agent macOS supporte le workflow `REVERIFY` pour les jobs `CORRUPTED` :
1. Carte réinsérée → scan génère nouveau manifest
2. Serveur compare avec fichiers sur NAS
3. Identifie les fichiers corrompus
4. Statut `REPAIR_NEEDED` avec liste des fichiers à recopier

**PWA** : Ce workflow n'existe pas. En cas de corruption, l'utilisateur doit recommencer.

---

## 5. Comparaison de la Gestion des Erreurs

### Types d'Erreurs

| Type | Agent macOS | PWA |
|------|-------------|-----|
| **Timeout** | httpx.TimeoutException | AbortController + timeout |
| **Réseau** | httpx.RequestError | fetch error / TypeError |
| **Serveur 5xx** | Retry automatique | Retry avec backoff |
| **Client 4xx** | Erreur fatale | Erreur fatale |

### Retry Automatique

**Agent macOS (`api_client.py`)**:
- Retry simple avec `tenacity` (implicite)
- 3 tentatives par défaut

**PWA (`app.js:40-105`)**:
```javascript
async function fetchWithRetry(url, options = {}, retryOptions = {}) {
    const maxRetries = retryOptions.maxRetries ?? RETRY_ATTEMPTS; // 5
    const baseDelay = retryOptions.baseDelay ?? RETRY_DELAY_BASE; // 5s
    const maxDelay = retryOptions.maxDelay ?? RETRY_DELAY_MAX;    // 60s

    for (let attempt = 0; attempt < maxRetries; attempt++) {
        try {
            const response = await fetch(url, {...});
            if (response.ok || (response.status >= 400 && response.status < 500)) {
                return response;
            }
            throw new Error(`HTTP ${response.status}`);
        } catch (error) {
            // Backoff exponentiel: 5s, 10s, 20s, 40s, 60s
            const delay = Math.min(baseDelay * Math.pow(2, attempt), maxDelay);
            await new Promise(resolve => setTimeout(resolve, delay));
        }
    }
}
```

**Avantage PWA** : Backoff exponentiel plus robuste pour les connexions mobiles instables.

### Sauvegarde d'État pour Reprise

**Agent macOS** :
- L'état est sur le serveur (tasks.json)
- L'agent récupère les jobs via polling
- Pas de sauvegarde locale (stateless)

**PWA** :
- Sauvegarde en `localStorage` :
  - `ogmit_config` : config sans token
  - `ogmit_token` : token en sessionStorage (sécurité)
  - `ogmit_upload_state` : état complet de l'upload
  - `ogmit_session_id` : ID session persistant
  - `ogmit_device_fingerprint` : fingerprint device

```javascript
// PWA sauvegarde complète de l'état
function saveUploadState() {
    localStorage.setItem('ogmit_upload_state', JSON.stringify({
        uploadId: uploadState.uploadId,
        jobId: uploadState.jobId,
        currentFileIndex: uploadState.currentFileIndex,
        uploadedBytes: uploadState.uploadedBytes,
        totalBytes: uploadState.totalBytes,
        cardSignature: uploadState.cardSignature,
        completedFiles: uploadState.completedFiles,
        // ... métadonnées
    }));
}
```

---

## 6. Comparaison des Fonctionnalités Admin

### Commandes Dashboard → Agent

| Commande | Agent macOS | PWA |
|----------|-------------|-----|
| `PAUSE` | Via polling `/api/state` | Via polling `/api/uploads/{id}/status` |
| `RESUME` | ✅ | ✅ |
| `CANCEL` | ✅ | ✅ |
| `BLOCK` | N/A (pas de device ID) | ✅ avec blocage device |
| `UNBLOCK` | N/A | ✅ |

### Identification Device

**Agent macOS** :
- Identifié par `agent_id` (hostname + PID)
- Pas de blocage device (fait confiance au réseau local)

**PWA** :
- `device_id` : fingerprint navigateur (WebGL, screen, etc.)
- `session_id` : ID persistant localStorage
- `local_ip` : récupérée depuis le serveur
- Peut être bloqué par l'admin

---

## 7. Fonctionnalités Absentes par Agent

### Fonctionnalités PWA absentes de l'Agent macOS

| Fonctionnalité | Impact |
|----------------|--------|
| Blocage device | Faible (réseau local de confiance) |
| Backoff exponentiel robuste | Moyen (rsync gère les erreurs) |
| Mode "fichiers individuels" | Faible (usage différent) |

### Fonctionnalités macOS absentes de la PWA

| Fonctionnalité | Impact | Recommandation |
|----------------|--------|----------------|
| Détection automatique cartes | Technique (impossible en web) | N/A |
| Transfert rsync | Technique (impossible en web) | N/A |
| Workflow REVERIFY | **Élevé** | **Implémenter** |
| Workflow REPAIR | **Élevé** | **Implémenter** |
| Notification pré-job | Moyen | Considérer |
| Seuil anti-faux-positif | Faible | Vérifier API |

---

## 8. Recommandations d'Harmonisation

### Priorité Haute

1. **Mettre à jour la version PWA**
   - Changer `Version 10.17.16` → `Version 11.0.0`
   - Fichier : `pwa/js/app.js:2`

2. **Ajouter gestion REVERIFY/REPAIR à la PWA**
   - Détecter les jobs `CORRUPTED` lors de l'identification
   - Afficher modal de choix "Réparer" vs "Recommencer"
   - Filtrer les fichiers corrompus à re-uploader

3. **Harmoniser les statuts PWA avec Dashboard**
   - Ajouter gestion des statuts : `REVERIFY`, `REPAIR_NEEDED`, `REPAIR_AVAILABLE`, `DISCONNECTED`

### Priorité Moyenne

4. **Ajouter notification pré-job PWA**
   - Après identification, appeler `/api/cards/notify-available`
   - Permettrait de voir la carte dans le Dashboard avant l'upload

5. **Vérifier seuil anti-faux-positif**
   - S'assurer que l'API filtre bien les PARTIAL_MATCH < 1%
   - Ou ajouter la vérification côté PWA

### Priorité Basse

6. **Ajouter exclusion .mhl.json à la PWA**
   - Dans `shouldIgnoreFile()`, ajouter :
   ```javascript
   if (fileName.endsWith('.mhl.json')) return true;
   ```

7. **Documenter les différences de timeout**
   - PWA : 30s (réseau mobile)
   - macOS : 10s (réseau local)

---

## 9. Matrice de Compatibilité

| Fonctionnalité | API | Dashboard | macOS | PWA | Notes |
|----------------|-----|-----------|-------|-----|-------|
| Création job | ✅ | ✅ | ❌ | ✅ | macOS ne crée pas de job |
| Transfert fichiers | ✅ | - | ✅ | ✅ | Méthodes différentes |
| Vérification hash | ✅ | - | ✅ | ✅ | quick_hash partout |
| Mode DELTA | ✅ | ✅ | ✅ | ✅ | Identique |
| Mode RESUME | ✅ | ✅ | ✅ | ✅ | Implémentations différentes |
| Mode REVERIFY | ✅ | ✅ | ✅ | ❌ | **À implémenter PWA** |
| Mode REPAIR | ✅ | ✅ | ✅ | ❌ | **À implémenter PWA** |
| Pause/Resume admin | ✅ | ✅ | ✅ | ✅ | Identique |
| Cancel admin | ✅ | ✅ | ✅ | ✅ | Identique |
| Block device | ✅ | ✅ | ❌ | ✅ | macOS pas concerné |
| Signature carte | ✅ | - | ✅ | ✅ | Algorithme identique |
| Hash petits fichiers | ✅ | - | ✅ | ✅ | virtual_sig_v2 |

---

## 10. Annexe : Fichiers Analysés

### Agent macOS
- `main.py` : Point d'entrée, orchestration (~200 lignes)
- `api_client.py` : Communication API (~400 lignes)
- `modules/worker.py` : Transfert rsync (~1200 lignes)
- `modules/poller.py` : Polling état serveur (~150 lignes)
- `modules/card_scanner.py` : Scan automatique cartes (~535 lignes)
- `modules/scanner.py` : Détection disques (~100 lignes)

### PWA
- `js/app.js` : Application complète (~3000 lignes)
- `index.html` : Structure HTML
- `css/main.css` : Styles

---

*Audit réalisé le 3 décembre 2025*
*Document généré par Claude Code*
