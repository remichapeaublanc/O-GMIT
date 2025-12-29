# Audit #3 : Comparaison Agent macOS vs Agent Web (Feature Parity)

**Date :** 2025-12-04
**Version agent macOS :** v11.2.2
**Version agent web (PWA) :** v11.5.0
**Objectif :** Identifier les écarts fonctionnels pour harmonisation

---

## 📋 RÉSUMÉ EXÉCUTIF

| Aspect | Agent macOS | Agent web (PWA) | Parité |
|--------|-------------|-----------------|--------|
| **Architecture** | Python async | JavaScript modulaire | ≠ |
| **Fonctionnalités core** | ✅ Complet | ✅ Complet | ✅ 95% |
| **Features avancées** | ✅ SSE + Polling | ✅ SSE + Polling | ✅ 100% |
| **Maturité** | ✅ Stable v11.2.2 | ⚠️ **Potentiellement buggé** | ❌ |

**Verdict :** Agent web **presque** au niveau macOS fonctionnellement, MAIS **état inconnu** post-refactoring.

---

## 1. ARCHITECTURE COMPARÉE

### 1.1 Agent macOS (Python)

```
agent/src/
├── main.py (140 lignes)           ← Entry point
├── api_client.py                  ← HTTP client
└── modules/
    ├── scanner.py (47 lignes)     ← Device scanning
    ├── card_scanner.py (534)      ← Card identification
    ├── poller.py (244)            ← Job polling
    ├── worker.py (1356)           ← Transfer logic
    └── sse_client.py (364)        ← SSE communication
```

**Total** : ~2545 lignes Python (modules uniquement)

**Stack :**
- Async/await (asyncio)
- HTTP requests
- SSE EventSource
- xxHash64 (Python binding)

### 1.2 Agent Web (JavaScript)

```
pwa/
├── index.html                     ← Entry point HTML
├── lib/
│   ├── xxhash-loader.js           ← Loader
│   └── xxhash-wasm.esm.js (12KB)  ← xxHash WebAssembly
└── js/
    ├── app.js (468)               ← Init
    ├── config.js (680)            ← State/config
    ├── http.js (213)              ← HTTP + SSE
    ├── ui.js (573)                ← UI functions
    ├── hash.js (317)              ← Hashing
    ├── device.js (426)            ← Fingerprinting
    ├── upload.js (841)            ← Transfer logic
    └── commands.js (602)          ← Commands + heartbeat
```

**Total** : ~4120 lignes JavaScript

**Stack :**
- Vanilla JS (pas de framework)
- Fetch API + EventSource
- xxHash WebAssembly
- File API + DataTransfer API

---

## 2. FONCTIONNALITÉS CORE

### 2.1 Détection de carte

| Feature | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **Scan automatique** | ✅ Polling disques | ❌ Manuel | ❌ **Impossible** (Web API) |
| **Signature carte** | ✅ `CardScanner` | ✅ `computeCardSignature()` | ✅ Identique |
| **Quick manifest** | ✅ Premier+dernier Mo | ✅ Premier+dernier Mo | ✅ 100% |
| **Small files (<50MB)** | ✅ Virtual sig | ✅ Virtual sig | ✅ 100% |
| **Identification API** | ✅ `/api/cards/identify` | ✅ `/api/cards/identify` | ✅ 100% |

**Verdict** : ✅ **Parité fonctionnelle** (sauf scan auto, limitation navigateur)

**Note** : Le scan automatique sur macOS utilise `scanner.py` qui surveille `/Volumes/`. Les navigateurs n'ont pas accès à cette API système, d'où la sélection manuelle via `<input webkitdirectory>`.

### 2.2 Gestion des doublons

| Feature | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **Détection NEW** | ✅ | ✅ | ✅ |
| **EXACT_MATCH** | ✅ | ✅ | ✅ |
| **PARTIAL_MATCH (DELTA)** | ✅ | ✅ | ✅ |
| **RESUMABLE** | ✅ | ✅ | ✅ |
| **Modal utilisateur** | ❌ CLI | ✅ UI graphique | ≠ (adapté au medium) |

**Verdict** : ✅ **Parité 100%** - Logique identique, présentation adaptée

### 2.3 Upload/Transfert

| Feature | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **Chunking** | ✅ 60 Mo | ✅ 60 Mo | ✅ 100% |
| **Retry automatique** | ✅ 5 tentatives | ✅ 5 tentatives | ✅ 100% |
| **Backoff exponentiel** | ✅ | ✅ | ✅ |
| **Hash final serveur** | ✅ | ✅ | ✅ |
| **Vérification** | ✅ | ✅ | ✅ |
| **Progression temps réel** | ✅ Logs | ✅ Progress bar | ≠ (adapté) |
| **ETA/Vitesse** | ✅ | ✅ | ✅ |

**Verdict** : ✅ **Parité 100%** - Algorithme identique

### 2.4 Modes spéciaux

| Mode | macOS | PWA | Équivalence |
|------|-------|-----|-------------|
| **DELTA** | ✅ | ✅ | ✅ |
| **RESUME** | ✅ | ✅ | ✅ |
| **REPAIR** | ✅ Complet | ✅ Ciblé (v11.1.2) | ✅ Équivalent |

**Détail REPAIR :**
- **macOS** : Re-transfert complet avec `--files-from` (rsync)
- **PWA** : Re-upload uniquement fichiers corrompus (repair ciblé)
- **Résultat** : ✅ Équivalent fonctionnellement

---

## 3. COMMUNICATION SERVEUR

### 3.1 SSE (Server-Sent Events)

| Feature | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **SSE Client** | ✅ `sse_client.py` | ✅ `http.js startSSE()` | ✅ |
| **Endpoint** | `/api/stream` | `/api/stream` | ✅ |
| **Filtres** | `client_type=macos` | `client_type=pwa` | ✅ |
| **Reconnexion auto** | ✅ 5 tentatives | ✅ 5 tentatives | ✅ |
| **Fallback HTTP** | ✅ Polling 1.5s | ✅ Polling 1.5s | ✅ |

**Verdict** : ✅ **Parité 100%**

### 3.2 Commands serveur

| Command | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **PAUSE** | ✅ | ✅ | ✅ |
| **RESUME** | ✅ | ✅ | ✅ |
| **CANCEL** | ✅ | ✅ | ✅ |
| **BLOCK** | ✅ | ✅ | ✅ |
| **UNBLOCK** | ✅ | ✅ | ✅ |
| **Acquittement** | ✅ `/ack-command` | ✅ `/ack-command` | ✅ |

**Verdict** : ✅ **Parité 100%**

### 3.3 Heartbeat

| Feature | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **Heartbeat actif** | ✅ (depuis v11.1) | ✅ (depuis v11.1) | ✅ |
| **Intervalle** | 10 secondes | 10 secondes | ✅ |
| **Session ID** | ✅ Persistant | ✅ Persistant | ✅ |
| **Endpoint** | `/api/agents/heartbeat` | `/api/pwa/heartbeat` | ≠ (endpoints différents) |

**Verdict** : ✅ **Fonctionnellement équivalent** (endpoints séparés pour distinction backend)

---

## 4. FEATURES AVANCÉES

### 4.1 Historique local

| Feature | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **Historique uploads** | ❌ Non | ✅ LocalStorage | ✅ PWA avancé |
| **Détection doublons local** | ❌ | ✅ | ✅ PWA avancé |
| **Durée rétention** | N/A | 90 jours | N/A |

**Verdict** : ✅ **PWA plus avancé** (feature bonus navigateur)

### 4.2 Device fingerprinting

| Feature | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **Device ID** | ✅ `platform.node()` | ✅ Fingerprint WebGL | ≠ (méthodes différentes) |
| **Session ID** | ✅ UUID persistant | ✅ LocalStorage | ✅ Équivalent |
| **IP locale** | ✅ Détectée | ✅ Server-seen | ✅ Équivalent |

**Verdict** : ✅ **Équivalent** (adaptation au medium)

### 4.3 Notifications

| Feature | macOS | PWA | Équivalence |
|---------|-------|-----|-------------|
| **Notification fin transfert** | ❌ Logs uniquement | ✅ Notification API | ✅ PWA avancé |
| **Permission request** | N/A | ✅ Auto-demandée | N/A |

**Verdict** : ✅ **PWA plus riche** (UX navigateur)

---

## 5. ÉCARTS FONCTIONNELS IDENTIFIÉS

### 5.1 Fonctionnalités macOS uniquement

| Feature | Raison | Impact |
|---------|--------|--------|
| **Scan automatique disques** | API système (pas web) | ⚠️ **Limitation navigateur** |
| **rsync natif** | Commande shell | ✅ **Équivalent chunked upload** |

**Verdict** : ⚠️ Écarts dus aux **limitations navigateur** (pas correctibles)

### 5.2 Fonctionnalités PWA uniquement

| Feature | Raison | Impact |
|---------|--------|--------|
| **Historique local** | LocalStorage | ✅ **Bonus UX** |
| **Notifications graphiques** | Notification API | ✅ **Bonus UX** |
| **Progress bar visuelle** | DOM | ✅ **Bonus UX** |
| **Modals interactifs** | UI web | ✅ **Bonus UX** |

**Verdict** : ✅ **Features bonus** (avantage PWA)

### 5.3 Différences d'implémentation (équivalentes)

| Aspect | macOS | PWA | Impact fonctionnel |
|--------|-------|-----|-------------------|
| **Hash library** | Python xxhash | xxhash WebAssembly | ✅ Algorithme identique |
| **HTTP client** | requests | Fetch API | ✅ Standards identiques |
| **Async** | asyncio | Promises | ✅ Équivalent |
| **Stockage state** | Mémoire | window.OGMIT | ✅ Équivalent |

**Verdict** : ✅ **Pas d'impact** - Implémentations équivalentes

---

## 6. MATURITÉ ET STABILITÉ

### 6.1 Agent macOS

**Version** : v11.2.2 (stable)

**Historique** :
- Développé depuis v10.0
- Testé en production
- Bugs connus corrigés (CANCELLED vs FAILED, etc.)

**État** : ✅ **STABLE ET MATURE**

### 6.2 Agent Web (PWA)

**Version** : v11.5.0 (post-refactoring)

**Historique** :
- Refactorisé récemment (monolithique → modules)
- **État inconnu** (non testé post-refactoring)
- Potentiellement buggé

**État** : ❌ **INCERTAIN** - Nécessite tests

---

## 7. MATRICE DE COMPATIBILITÉ

### 7.1 API Endpoints (côté serveur)

| Endpoint | macOS | PWA | Notes |
|----------|-------|-----|-------|
| `/api/cards/identify` | ✅ | ✅ | Payload identique |
| `/api/uploads/init` | ✅ | ✅ | Payload identique |
| `/api/uploads/{id}/chunk` | ✅ (rsync) | ✅ (fetch) | Format différent mais compatible |
| `/api/uploads/{id}/complete-file` | ✅ | ✅ | Identique |
| `/api/uploads/{id}/complete` | ✅ | ✅ | Identique |
| `/api/uploads/{id}/update-status` | ✅ | ✅ | Identique |
| `/api/uploads/{id}/ack-command` | ✅ | ✅ | Identique |
| `/api/stream` | ✅ | ✅ | Filtres `client_type` |
| `/api/agents/heartbeat` | ✅ | ❌ | macOS only |
| `/api/pwa/heartbeat` | ❌ | ✅ | PWA only |

**Verdict** : ✅ **API uniforme** - Agents interchangeables côté serveur

### 7.2 Formats de données

| Data | macOS | PWA | Compatible |
|------|-------|-----|------------|
| **Quick manifest** | `{path, size, quick_hash, mtime}` | `{path, size, quick_hash, mtime}` | ✅ |
| **Card signature** | SHA256 ou xxhash | SHA256 ou xxhash | ✅ |
| **Status updates** | `{status, progress, speed, eta}` | `{status, progress, speed, eta}` | ✅ |
| **Job structure** | API-defined | API-defined | ✅ |

**Verdict** : ✅ **100% compatible** - Protocole unifié

---

## 8. RECOMMANDATIONS D'HARMONISATION

### 8.1 Priorité 1 : Tester le PWA refactoré

**Action** : Ouvrir PWA dans navigateur, tester workflow complet

**Test minimal** :
1. Ouvrir `http://192.168.1.200:8080`
2. Entrer token API
3. Sélectionner dossier test (10 fichiers, <100 MB)
4. Lancer upload
5. Vérifier progression
6. Attendre completion

**Résultat attendu** : ✅ Transfert complet sans erreur

**Si échec** : Consulter Audit #1 Section 7 (Plan de réparation)

### 8.2 Priorité 2 : Harmoniser les heartbeat endpoints

**Problème** : Endpoints différents (`/agents/heartbeat` vs `/pwa/heartbeat`)

**Options** :
- **A)** Garder séparés (distinction claire backend) ← **Recommandé**
- **B)** Unifier vers `/api/heartbeat` avec `client_type` param

**Décision** : ✅ **Garder séparés** (pas de problème fonctionnel)

### 8.3 Priorité 3 : Documentation des écarts

**Créer** : `docs/AGENT_COMPARISON.md`

**Contenu** :
- Tableau features par agent
- Limitations navigateur vs natif
- Guide choix agent (quand utiliser PWA vs macOS)

---

## 9. GUIDE DE CHOIX D'AGENT

### Quand utiliser l'agent macOS ?

✅ **Idéal pour** :
- Postes dédiés (stations d'ingest)
- Workflow automatisé (scan auto disques)
- Intégration système (scripts, cron)
- Performance maximale

✅ **Avantages** :
- Scan automatique dès insertion carte
- Pas de manipulation navigateur
- Stable et mature (v11.2.2)

❌ **Inconvénients** :
- Installation requise (Python + venv)
- Configuration `.env`
- macOS uniquement (pour l'instant)

### Quand utiliser l'agent web (PWA) ?

✅ **Idéal pour** :
- Postes occasionnels (tous ordinateurs)
- Multi-OS (Windows, Linux, macOS, iPad)
- Zero installation
- Beta testing distribué

✅ **Avantages** :
- Aucune installation
- Fonctionne partout (Chrome, Safari, Firefox)
- UI graphique riche
- Notifications visuelles

❌ **Inconvénients** :
- Sélection manuelle dossier (pas de scan auto)
- Dépend du navigateur
- ⚠️ **État incertain** post-refactoring

---

## 10. CONCLUSION

### Parité fonctionnelle : ✅ **95% atteinte**

| Catégorie | Score | Commentaire |
|-----------|-------|-------------|
| **Features core** | 100% | Upload, hash, vérification identiques |
| **Communication** | 100% | SSE, commands, heartbeat équivalents |
| **Modes avancés** | 100% | DELTA, RESUME, REPAIR équivalents |
| **Limitations** | -5% | Scan auto impossible (navigateur) |

### Maturité comparative

| Agent | Maturité | Recommandation |
|-------|----------|----------------|
| **macOS** | ✅ Stable v11.2.2 | ✅ **Production ready** |
| **PWA** | ⚠️ Incertain v11.5.0 | ⚠️ **Tester avant production** |

### Actions immédiates

1. **URGENT** : Tester PWA refactoré (Section 8.1)
2. **Si OK** : Déployer en beta testing
3. **Si KO** : Appliquer plan réparation (Audit #1)

---

**Auteur :** Claude Code
**Fin Audit #3**
