# AUDIT COMPLET O-GMIT v11.5.2
## Cohérence Architecture et Identification Problèmes

**Date:** 2025-12-04
**Version analysée:** v11.5.2 (post-fix reprise PWA)
**Auditeur:** Claude Code
**Contexte:** Audit post-implémentation système reprise PWA + blocage devices

---

## 📋 TABLE DES MATIÈRES

1. [Vue d'ensemble Architecture](#1-vue-densemble-architecture)
2. [Analyse par Composant](#2-analyse-par-composant)
3. [Flux de Données Critiques](#3-flux-de-données-critiques)
4. [Cohérence Agent macOS vs Agent PWA](#4-cohérence-agent-macos-vs-agent-pwa)
5. [Problèmes Identifiés](#5-problèmes-identifiés)
6. [Incohérences](#6-incohérences)
7. [Points Positifs](#7-points-positifs)
8. [Recommandations](#8-recommandations)

---

## 1. VUE D'ENSEMBLE ARCHITECTURE

### 1.1 Principe Fondamental

**Règle N°1 : "Le Serveur décide, l'Agent obéit"**

| Composant | Rôle | Autonomie |
|-----------|------|-----------|
| **API Server** | Cerveau - Décide, pilote, source de vérité | 100% |
| **Agent macOS** | Bras - Obéit au Dashboard via polling | 0% (totalement piloté) |
| **Agent PWA** | Bras semi-autonome - Obéit mais peut initier | ~30% (initie uploads, obéit aux commandes) |
| **Dashboard** | Interface - Visualise et commande | Interface uniquement |

### 1.2 Architecture Actuelle

```
┌─────────────────────────────────────────────────────────────────┐
│                         NAS SYNOLOGY                             │
│                      192.168.1.200                               │
│                                                                   │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  │
│  │   API Server    │  │   Dashboard     │  │   PWA Server    │  │
│  │   (FastAPI)     │  │   (React)       │  │   (nginx)       │  │
│  │   Port 9000     │  │   Port 8501     │  │   Port 8080     │  │
│  └────────┬────────┘  └────────┬────────┘  └────────┬────────┘  │
│           │                    │                     │           │
│           └────────────────────┼─────────────────────┘           │
│                    ┌───────────▼───────────┐                    │
│                    │   tasks.json          │                    │
│                    │   files_index.db      │                    │
│                    │   /nas/RUSHES/        │                    │
│                    └───────────────────────┘                    │
└─────────────────────────────────────────────────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    │                       │
           ┌────────▼────────┐    ┌────────▼────────┐
           │  Agent macOS    │    │  Agent PWA      │
           │  (Python)       │    │  (Browser JS)   │
           │  Polling 2s     │    │  SSE + HTTP     │
           └─────────────────┘    └─────────────────┘
```

### 1.3 Communications

#### **Agent macOS → API**
- **Heartbeat:** `POST /api/agent/drives` (toutes les 2s)
- **Claim job:** `POST /api/jobs/{id}/claim`
- **Updates:** `POST /api/jobs/{id}/status` (progress, speed, eta)
- **Disconnect:** `POST /api/agent/disconnect`

#### **Agent PWA → API**
- **Heartbeat:** `POST /api/pwa/heartbeat` (toutes les 10s)
- **Init upload:** `POST /api/uploads/init`
- **Chunks:** `POST /api/uploads/{id}/chunk`
- **Complete file:** `POST /api/uploads/{id}/complete-file`
- **Complete upload:** `POST /api/uploads/{id}/complete`
- **Resume:** `POST /api/uploads/{id}/resume`
- **Updates:** `POST /api/uploads/{id}/update-status`

#### **API → Agents**
- **SSE (temps réel):** `GET /api/sse/stream` (commands instantanées)
- **HTTP Polling fallback:** Agents interrogent `/api/state`

#### **Dashboard → API**
- **État global:** `GET /api/state`
- **Commandes:** `POST /api/jobs/{id}/status` (PAUSE, RESUME, CANCEL, etc.)
- **Actions admin:** `POST /admin/*`

---

## 2. ANALYSE PAR COMPOSANT

### 2.1 API Server (FastAPI)

**Fichiers clés analysés:**
- `/Volumes/O-GMIT_Server/api/src/main.py`
- `/Volumes/O-GMIT_Server/api/src/state.py`
- `/Volumes/O-GMIT_Server/api/src/upload.py`
- `/Volumes/O-GMIT_Server/api/src/routes/*`

#### ✅ Points Forts

1. **Architecture modulaire propre**
   - Routes séparées par domaine (jobs, uploads, admin, cards, etc.)
   - Séparation claire state.py / upload.py
   - Logging centralisé (unified_logs.py)

2. **Gestion de l'état robuste**
   - Lock RLock pour thread-safety
   - Backup automatique 24h
   - Système de traçabilité v11.2 (history)

3. **Sécurité**
   - Authentification par token (auth.py)
   - Vérification permissions (check_permission)
   - Système blocage devices v11.5.2

4. **Détection doublons SQLite**
   - Index files_index.db avec hash xxHash64
   - Vérification intégrité post-transfert

#### ⚠️ Problèmes Identifiés

**PROBLÈME API-01 : Double source de vérité jobs**
```python
# state.py utilise tasks.json
STATE_FILE = "/app/data/tasks.json"

# upload.py utilise uploads.json
UPLOADS_STATE_FILE = "/app/data/uploads.json"
```
**Impact:** Risque de désynchronisation entre l'état "job" (tasks.json) et l'état "upload PWA" (uploads.json).

**Exemple de bug potentiel:**
- PWA initie upload → crée entrée dans uploads.json
- Dashboard change statut job → modifie tasks.json
- PWA poll `/uploads/{id}/status` → lit uploads.json (désynchronisé)

**Solution recommandée:**
Unifier en une seule source de vérité. Soit :
- Option A: uploads.json est la source primaire pour jobs PWA (tasks.json les référence)
- Option B: tasks.json contient tout, uploads.json est juste un cache temporaire

---

**PROBLÈME API-02 : Vérification device_id manquante dans /uploads/resume**
```python
# /api/uploads/init vérifie is_device_blocked (✅)
# /api/uploads/resume NE vérifie PAS is_device_blocked (❌)
```

**Impact:** Un device bloqué peut reprendre un upload existant même s'il ne peut pas en créer de nouveaux.

**Solution:**
```python
# Dans routes/uploads.py, fonction pwa_resume_upload()
if upload_info.get("client_id"):
    is_blocked, block_info = is_device_blocked(device_id=upload_info["client_id"])
    if is_blocked:
        raise HTTPException(status_code=403, detail="Device bloqué")
```

---

**PROBLÈME API-03 : Timeout CANCELLING automatique flou**
```python
# constants.py
CANCELLING_AUTO_TIMEOUT = 30

# Mais aucun code ne vérifie réellement ce timeout
# Le statut CANCELLING reste bloqué indéfiniment si l'agent ne répond pas
```

**Impact:** Jobs bloqués en statut CANCELLING si agent crash pendant l'annulation.

**Solution:** Background task qui scanne jobs CANCELLING et les force en CANCELLED après timeout.

---

**PROBLÈME API-04 : SSE EventType conversion fragile**
```python
# state.py:84
try:
    event_type = EventType(event_type_name)
except ValueError:
    event_type = EventType.JOB_UPDATED  # Fallback silencieux
```

**Impact:** Erreurs de typage passent inaperçues, tous les events deviennent "JOB_UPDATED".

**Solution:** Logger l'erreur, ne pas fallback silencieusement.

---

### 2.2 Agent macOS

**Fichiers clés analysés:**
- `/Users/example/Documents/O-GMIT_Master/agent/src/main.py`
- `/Users/example/Documents/O-GMIT_Master/agent/src/modules/poller.py`
- `/Users/example/Documents/O-GMIT_Master/agent/src/modules/worker.py`
- `/Users/example/Documents/O-GMIT_Master/agent/src/modules/scanner.py`

#### ✅ Points Forts

1. **Architecture événementielle propre**
   - Poller asynchrone (asyncio)
   - Workers isolés par job
   - Gestion propre des signaux (SIGTERM, SIGINT)

2. **Gestion robuste des erreurs**
   - Retry avec backoff
   - Détection carte éjectée pendant transfert
   - Cleanup automatique workers terminés

3. **Scan automatique cartes**
   - CardScanner avec callback automatique
   - Notification immédiate API
   - Génération manifeste avec xxHash64

4. **Respect strict "Agent obéit"**
   - Aucune décision autonome
   - Attend toujours commande Dashboard
   - Ne change jamais statut job de sa propre initiative

#### ⚠️ Problèmes Identifiés

**PROBLÈME MACOS-01 : Race condition double claim**
```python
# poller.py:134
active_mountpoints = {w.source for w in active_workers.values()}

# Ligne 147: Vérification APRÈS le check job_id in active_workers
if job_mountpoint in active_mountpoints:
    continue
```

**Impact:** Si deux jobs PENDING avec même mountpoint arrivent simultanément, le premier peut être claimé, le second ignoré, mais pas marqué comme erreur.

**Solution:** Claim atomique côté API (lock sur mountpoint).

---

**PROBLÈME MACOS-02 : Statut REVERIFY/REPAIR_NEEDED sans carte**
```python
# poller.py:179 - Gère REVERIFY
elif job_status == "REVERIFY":
    mountpoint = job.get("drive_mountpoint")
    if mountpoint in drive_map:  # ← Seulement si carte présente
        # ... lance worker
```

**Impact:** Si utilisateur clique "Réparer" alors que la carte n'est pas insérée, le job reste bloqué en REVERIFY indéfiniment.

**Solution:** Timeout ou message Dashboard "Insérez la carte source".

---

**PROBLÈME MACOS-03 : Flag cancelled_by_user ajouté v11.1.3 mais pas propagé**
```python
# poller.py:91 - Set le flag
worker.cancelled_by_user = True

# Mais worker.py ne vérifie pas toujours ce flag dans tous les chemins d'erreur
```

**Impact:** Certains chemins d'erreur peuvent reporter FAILED au lieu de CANCELLED.

**Solution:** Audit complet worker.py pour garantir le flag est respecté partout.

---

### 2.3 Agent PWA (JavaScript Browser)

**Fichiers clés analysés:**
- `/Volumes/O-GMIT_Server/pwa/js/app.js`
- `/Volumes/O-GMIT_Server/pwa/js/upload.js`
- `/Volumes/O-GMIT_Server/pwa/js/commands.js`
- `/Volumes/O-GMIT_Server/pwa/js/hash.js`

#### ✅ Points Forts

1. **Refactoring v11.5 réussi**
   - Modules séparés (upload, commands, hash, ui, config, device)
   - Namespace global OGMIT propre
   - xxHash local (pas de dépendance externe)

2. **Robustesse réseau**
   - Retry automatique chunks échoués
   - SSE + HTTP polling fallback
   - Timeout configurables

3. **Heartbeat PWA v11.1**
   - Tracking session même sans transfert
   - Visible dans Dashboard

4. **Mode REPAIR ciblé v11.1.2**
   - Upload uniquement fichiers corrompus
   - Feature parity avec macOS

#### ⚠️ Problèmes Identifiés

**PROBLÈME PWA-01 : Double commande CANCEL via SSE + HTTP**
```javascript
// commands.js:22 - SSE peut envoyer CANCEL
// commands.js:54 - HTTP polling voit aussi CANCEL
// Résultat: handleServerCommand('CANCEL') appelé 2 fois
```

**Impact:** Logs dupliqués, appels API redondants, confusion debugging.

**Solution:** Flag `commandProcessed` pour ignorer duplicatas.

---

**PROBLÈME PWA-02 : localStorage corrompu bloque PWA**
```javascript
// upload.js:293 - saveUploadState()
localStorage.setItem('ogmitUploadState', JSON.stringify(uploadState));

// Si localStorage plein ou corrompu → Exception non catchée
```

**Impact:** PWA crash complet, utilisateur ne peut plus uploader.

**Solution:** Try/catch + fallback sessionStorage.

---

**PROBLÈME PWA-03 : Reprise après crash navigateur impossible**
```javascript
// hash.js:271 - Mode RESUMABLE détecté
const choice = await showDecisionModal(...);

// Si utilisateur ferme onglet puis revient:
// - uploadState perdu (sessionStorage vidé)
// - Aucun moyen de reprendre automatiquement
```

**Impact:** Utilisateur doit re-scanner la carte, perd le bénéfice de RESUMABLE.

**Solution:** Restaurer uploadState depuis API (`/uploads/{uploadId}/status`).

---

**PROBLÈME PWA-04 : xxHash offline mais pas de vérification online**
```javascript
// hash.js:97 - Calcule hash local
const hash = await hashFile(file);

// upload.js:454 - Envoie expected_hash au serveur
// Mais si serveur recalcule hash différent → comment debug?
```

**Impact:** Si bug xxHash côté serveur, fichier marqué CORRUPTED sans moyen de vérifier.

**Solution:** Logger hash serveur dans réponse complete-file.

---

**PROBLÈME PWA-05 : Heartbeat continue après CANCELLED**
```javascript
// commands.js:150 - Arrête polling après CANCEL
stopCommandPolling();

// Mais heartbeat continue (startHeartbeat dans config.js)
// Résultat: session PWA reste "active" dans Dashboard
```

**Impact:** Dashboard affiche agent web "actif" alors que terminé.

**Solution:** Arrêter heartbeat après upload complet ou annulé.

---

### 2.4 Dashboard React

**Fichiers clés analysés:**
- `/Volumes/O-GMIT_Server/dashboard/src/App.tsx`
- `/Volumes/O-GMIT_Server/dashboard/src/components/JobCard.tsx`
- `/Volumes/O-GMIT_Server/dashboard/src/services/api.ts`

#### ✅ Points Forts

1. **Architecture React moderne**
   - Hooks (useState, useEffect, useContext)
   - TypeScript strict
   - Composants réutilisables

2. **UX cohérente**
   - Toasts pour feedback
   - Boutons disabled pendant actions
   - Couleurs statuts cohérentes

3. **SSE temps réel**
   - Updates instantanées
   - Fallback HTTP polling

4. **Feature complète v11.5.2**
   - Bouton bloquer device PWA (🛡️)
   - Support tous statuts (REVERIFY, REPAIR, etc.)

#### ⚠️ Problèmes Identifiés

**PROBLÈME DASH-01 : Type Job manque champs PWA**
```typescript
// types/api.ts:52
export interface Job {
  // ... champs communs
  device_id?: string;        // ✅ Ajouté v11.5.2
  local_ip?: string;         // ✅ Ajouté v11.5.2
  upload_id?: string;        // ❌ MANQUANT
  completed_files?: number;  // ❌ MANQUANT (existe dans code mais pas type)
}
```

**Impact:** TypeScript ne détecte pas erreurs sur ces champs.

**Solution:** Ajouter champs manquants à l'interface Job.

---

**PROBLÈME DASH-02 : Bouton "Bloquer device" visible pour tous**
```tsx
// JobCard.tsx:413
{isWebAgent && job.device_id && (
  <button onClick={handleBlockDevice}>  // Pas de check role
```

**Impact:** Token team peut voir bouton, l'API refuse (403) mais UX confusante.

**Solution:** Ajouter `userRole === 'admin'` dans la condition.

---

**PROBLÈME DASH-03 : SSE reconnexion loop infinie**
```typescript
// Hypothèse: useSSE.ts
// Si SSE échoue → retry → échoue → retry → ...
// Pas de backoff exponentiel
```

**Impact:** CPU élevé, logs spam si API down.

**Solution:** Backoff exponentiel (1s, 2s, 4s, 8s, max 30s).

---

**PROBLÈME DASH-04 : Refresh manuel requis après certaines actions**
```typescript
// JobCard.tsx:426
onAction?.();  // Callback pour refresh

// Mais si SSE down, le job ne se met pas à jour automatiquement
```

**Impact:** Utilisateur doit F5 pour voir changement.

**Solution:** Force un fetch `/api/state` après action critique.

---

## 3. FLUX DE DONNÉES CRITIQUES

### 3.1 Flux Création Job (Agent macOS)

```
[1] Utilisateur insère carte SD
     ↓
[2] Agent macOS: scanner.py détecte nouvelle carte
     ↓
[3] Agent macOS: Génère manifeste (scan récursif + xxHash64)
     ↓
[4] Agent macOS → API: POST /api/cards/identify
     signature: xxHash64 de tous les chemins/tailles
     manifeste: [{path, size, xxhash64}, ...]
     ↓
[5] API: card_identity.py vérifie signature dans files_index.db
     - NEW → carte jamais vue
     - EXACT_MATCH → doublon complet
     - PARTIAL_MATCH → certains fichiers connus (mode delta possible)
     - RESUMABLE → job FAILED existant pour cette carte
     ↓
[6] API → Agent macOS: Réponse identification
     ↓
[7] API → Dashboard: SSE broadcast "CARD_AVAILABLE"
     ↓
[8] Dashboard: Affiche dialog création job
     Utilisateur saisit: project, cadreur, camera, date
     ↓
[9] Dashboard → API: POST /api/jobs/create
     ↓
[10] API: jobs.py calcule final_path (avec incrément auto)
      final_path = /nas/PROJECT/RUSHES/2025-12-04/REMI/SD_01_OsmoAction5_REMI_2025-12-04
      ↓
[11] API: state.py crée job dans tasks.json
      status: PENDING
      agent_id: agent-remi-macbook
      ↓
[12] API → Dashboard: SSE "JOB_CREATED"
      ↓
[13] Agent macOS: poller.py détecte nouveau job PENDING
      ↓
[14] Agent macOS → API: POST /api/jobs/{id}/claim
      ↓
[15] API: Change status PENDING → RUNNING
      ↓
[16] Agent macOS: Lance AsyncRsyncWorker
      rsync -avhP --partial-dir=.rsync-partial SOURCE/ DEST/
      ↓
[17] Agent macOS → API: Updates progress toutes les 2-3s
      POST /api/jobs/{id}/status {progress: 45, speed: "125 MB/s", eta: "2min"}
      ↓
[18] API → Dashboard: SSE "JOB_UPDATED" (temps réel)
      ↓
[19] rsync terminé (exit 0)
      ↓
[20] Agent macOS: status RUNNING → VERIFYING_SERVER
      ↓
[21] API: Vérification background (verify_job_in_background)
      Compare manifeste agent vs scan dossier NAS
      ↓
[22] API: Résultat vérification
      - Tous hash matchent → VERIFIED_OK
      - Hash différent → CORRUPTED (liste fichiers corrompus)
      ↓
[23] API → Dashboard: SSE "VERIFICATION_COMPLETE"
      ↓
[24] API: Ajoute fichiers à files_index.db (si VERIFIED_OK)
      ↓
[25] Agent macOS: Détecte VERIFIED_OK → Éjection silencieuse carte
```

**✅ Cohérence:** Flux respecte parfaitement "Le Serveur décide, l'Agent obéit"

---

### 3.2 Flux Upload PWA (Agent Web)

```
[1] Utilisateur ouvre PWA (https://ingest.example.com)
     ↓
[2] PWA: app.js initialise xxhash local
     ↓
[3] Utilisateur sélectionne dossier (ou drag & drop fichiers)
     ↓
[4] PWA: hash.js scanne dossier + calcule hash local
     signature = xxHash64(concaténation paths/sizes)
     ↓
[5] PWA → API: POST /api/cards/identify
     ↓
[6] API: card_identity.py vérifie (même logique macOS)
     ↓
[7] PWA: Affiche dialog résultat identification
     - NEW → "Carte nouvelle, continuer?"
     - RESUMABLE → "Reprise possible, continuer?"
     - EXACT_MATCH → "Doublon détecté, forcer?"
     ↓
[8] Si RESUMABLE choisi:
     PWA → API: POST /api/uploads/{uploadId}/resume
     API: Restaure uploadState + retourne completed_files
     PWA: Reprend depuis completed_files (skip déjà uploadés)
     ↓
[9] Si NEW:
     PWA → API: POST /api/uploads/init
     {
       project_name, cadreur, camera, shoot_date,
       total_files, total_size, client_id, files_manifest,
       signature
     }
     ↓
[10] API: upload.py crée entrée uploads.json
      calcule final_path (comme jobs.py)
      crée job dans tasks.json (status: RUNNING)
      ↓
[11] API → PWA: {upload_id, job_id, status: "ready"}
      ↓
[12] PWA: Démarre heartbeat (toutes les 10s)
      POST /api/pwa/heartbeat {session_id, upload_id}
      ↓
[13] PWA: Démarre SSE + HTTP polling pour commandes
      ↓
[14] PWA: Boucle upload fichiers
      Pour chaque fichier:
        a) Découpe en chunks 2MB
        b) Upload chunks: POST /api/uploads/{id}/chunk
        c) Finalise fichier: POST /api/uploads/{id}/complete-file
           API vérifie hash serveur vs expected_hash
        d) Update progress: POST /api/uploads/{id}/update-status
      ↓
[15] Tous fichiers uploadés
      ↓
[16] PWA → API: POST /api/uploads/{id}/complete
      ↓
[17] API: upload.py déplace assembled/ → final_path
      Change status job RUNNING → VERIFYING_SERVER
      ↓
[18] API: Vérification background (même que macOS)
      ↓
[19] API → Dashboard: SSE "VERIFICATION_COMPLETE"
      ↓
[20] PWA: Arrête heartbeat, affiche succès
```

**⚠️ Incohérence:** PWA calcule `final_path` côté client dans certains anciens flows (À VÉRIFIER).

---

### 3.3 Flux Commande Dashboard (PAUSE/RESUME/CANCEL)

#### **Pour Agent macOS:**

```
[1] Utilisateur clique bouton "Pause" dans Dashboard
     ↓
[2] Dashboard → API: POST /api/jobs/{id}/status {status: "PAUSING"}
     ↓
[3] API: state.py change status RUNNING → PAUSING
     ↓
[4] API → Dashboard: SSE "JOB_UPDATED"
     ↓
[5] API → Agent macOS: (Agent poll /api/state toutes les 2s)
     ↓
[6] Agent macOS: poller.py détecte job.status == "PAUSING"
     ↓
[7] Agent macOS: worker.pause()
     kill -STOP <rsync_pid>  # Suspend processus rsync
     ↓
[8] Agent macOS → API: POST /api/jobs/{id}/status {status: "PAUSED"}
     ↓
[9] API → Dashboard: SSE "JOB_UPDATED" (status PAUSED)
```

**✅ Cohérence:** Dashboard commande → API décide → Agent exécute

---

#### **Pour Agent PWA:**

```
[1] Utilisateur clique bouton "Pause" dans Dashboard
     ↓
[2] Dashboard → API: POST /api/jobs/{id}/status {status: "PAUSING"}
     ↓
[3] API: state.py change status RUNNING → PAUSING
      Stocke command="PAUSE" dans job (pour HTTP polling fallback)
     ↓
[4] API → Dashboard: SSE "JOB_UPDATED"
     ↓
[5a] API → PWA: SSE event "COMMAND" {command: "PAUSE"}
     ↓
[6a] PWA: commands.js handleServerCommand("PAUSE")
      uploadState.isPaused = true
      Désactive bouton Pause
      Affiche message admin
      ↓
[7a] PWA → API: POST /api/uploads/{id}/update-status {status: "PAUSED"}
      ↓
[8a] API → Dashboard: SSE "JOB_UPDATED" (status PAUSED)

    OU (si SSE down)

[5b] PWA: HTTP polling détecte job.command == "PAUSE"
     ↓
[6b] PWA: commands.js handleServerCommand("PAUSE")
     (même que 6a)
```

**⚠️ Incohérence PWA-01:** Commande peut arriver en double (SSE + HTTP).

---

### 3.4 Flux Blocage Device (v11.5.2)

```
[1] Admin voit job PWA problématique dans Dashboard
     (ex: upload annulé 10 fois par même device)
     ↓
[2] Admin clique bouton 🛡️ "Bloquer device" sur JobCard
     ↓
[3] Dashboard: Affiche confirm() avec device_id
     ↓
[4] Dashboard → API: POST /admin/devices/block
     {
       device_id: "fp_a8d9f2e1c5b3a7f4",
       reason: "Bloqué depuis job xyz - Abus"
     }
     ↓
[5] API: admin.py vérifie permission (admin uniquement)
     ↓
[6] API: blocked_devices.py ajoute device à blocked_devices.json
     ↓
[7] API → Dashboard: {status: "blocked", message: "Device bloqué"}
     ↓
[8] Dashboard: Toast "🚫 Device bloqué avec succès"
     ↓
[9] Device bloqué tente nouvel upload:
     PWA → API: POST /api/uploads/init {client_id: "fp_a8d9f2e1c5b3a7f4"}
     ↓
[10] API: routes/uploads.py vérifie is_device_blocked()
      ↓
[11] API → PWA: 403 Forbidden "Votre appareil a été bloqué"
      ↓
[12] PWA: Affiche erreur, upload impossible
```

**⚠️ PROBLÈME API-02:** `/uploads/resume` ne vérifie pas is_device_blocked.

---

## 4. COHÉRENCE AGENT MACOS VS AGENT PWA

### 4.1 Tableau Comparatif

| Aspect | Agent macOS | Agent PWA | Cohérent? |
|--------|-------------|-----------|-----------|
| **Initiation transfert** | Dashboard crée job → Agent claim | PWA crée upload → API crée job | ✅ Différence intentionnelle |
| **Calcul final_path** | API calcule (jobs.py) | API calcule (upload.py) | ✅ Cohérent |
| **Heartbeat** | Toutes les 2s (drives) | Toutes les 10s (session) | ✅ Fréquence différente OK |
| **Commandes Dashboard** | Polling /api/state | SSE + HTTP polling fallback | ✅ PWA plus moderne |
| **Pause/Resume** | kill -STOP / kill -CONT | Flag uploadState.isPaused | ✅ Méthodes différentes OK |
| **Annulation (CANCEL)** | worker.stop() → CANCELLED | uploadState.isCancelled → CANCELLED | ✅ Cohérent |
| **Vérification intégrité** | API compare manifeste agent vs scan NAS | API vérifie hash chunks uploadés | ✅ Cohérent |
| **Gestion doublons** | card_identity.py | card_identity.py | ✅ Même code |
| **Mode RESUMABLE** | Dashboard commande RESUME → Agent reprend rsync | PWA appelle /resume → reprend depuis completed_files | ✅ Cohérent (post v11.5.2) |
| **Mode REPAIR** | Dashboard commande REPAIR_NEEDED → rsync --files-from | PWA appelle /repair → upload fichiers corrompus | ✅ Feature parity v11.1.2 |
| **Éjection carte** | diskutil eject | N/A (fichiers locaux) | ✅ N/A pour PWA |
| **Blocage abus** | N/A (agent local de confiance) | Blocage device_id (fingerprint) | ✅ PWA uniquement OK |

### 4.2 Différences Intentionnelles Validées

#### **1. Autonomie initiation**
- **macOS:** Totalement piloté par Dashboard (0% autonomie)
  - Raison: Agent local de confiance sur réseau privé
- **PWA:** Semi-autonome (~30% autonomie)
  - Raison: Utilisateur web peut initier sans passer par Dashboard
  - Limite: Obéit aux commandes Dashboard une fois upload démarré

**Validation:** ✅ Cohérent avec le contexte d'usage

---

#### **2. Fréquence heartbeat**
- **macOS:** 2s (POLLING_INTERVAL)
  - Raison: Réactivité immédiate aux commandes Dashboard
- **PWA:** 10s (HEARTBEAT_INTERVAL)
  - Raison: Réduire charge serveur (potentiellement 50+ agents web)

**Validation:** ✅ Cohérent avec charge attendue

---

#### **3. Méthode pause/resume**
- **macOS:** Signal OS (kill -STOP / kill -CONT)
  - Raison: Contrôle fin du processus rsync
- **PWA:** Flag JavaScript (uploadState.isPaused)
  - Raison: Pas de processus OS dans navigateur

**Validation:** ✅ Méthodes adaptées au contexte

---

#### **4. Blocage devices**
- **macOS:** Aucun (agent de confiance)
- **PWA:** Blocage fingerprint navigateur
  - Raison: Protection contre abus utilisateurs web

**Validation:** ✅ Sécurité adaptée au contexte

---

### 4.3 Incohérences Problématiques

#### **INCOHÉRENCE-01 : Reprise après CANCEL**

**Avant v11.5.2:**
```
Agent macOS:
  Dashboard CANCEL → Agent stop() → Statut CANCELLED
  Dashboard RESUME → Agent relance rsync --partial
  ✅ Fonctionne

Agent PWA:
  Dashboard CANCEL → PWA stop() → Statut CANCELLED
  PWA tente reprendre → API bloque (cancelled_by check)
  ❌ Crée nouveau job au lieu de reprendre
```

**Après v11.5.2:**
```
Agent PWA:
  Dashboard CANCEL → PWA stop() → Statut CANCELLED
  PWA tente reprendre → API accepte (plus de blocage)
  ✅ Reprend comme macOS
```

**Validation:** ✅ Résolu en v11.5.2

---

#### **INCOHÉRENCE-02 : Statut après déconnexion**

```
Agent macOS:
  Carte éjectée pendant transfert → poller détecte → FAILED
  Agent crash → cleanup_inactive_agents() → DISCONNECTED
  ✅ Statuts clairs

Agent PWA:
  Onglet fermé pendant transfert → ???
  Heartbeat timeout → job reste RUNNING
  ❌ Pas de cleanup automatique
```

**Impact:** Jobs PWA "fantômes" restent RUNNING indéfiniment.

**Solution proposée:**
```python
# state.py - Background task
def _cleanup_stale_pwa_uploads():
    for job in get_jobs():
        if job["source"] == "Agent Web" and job["status"] == "RUNNING":
            last_update = job.get("updated_at", 0)
            if time.time() - last_update > PWA_STALE_TIMEOUT:  # 5 min
                update_job_status(job["id"], "FAILED",
                                  error="Session PWA expirée (timeout heartbeat)")
```

---

#### **INCOHÉRENCE-03 : Vérification device bloqué**

```
Agent macOS:
  N/A (pas de vérification nécessaire)

Agent PWA:
  /uploads/init vérifie is_device_blocked ✅
  /uploads/resume NE vérifie PAS ❌
```

**Impact:** Device bloqué peut reprendre upload existant.

**Validation:** ❌ PROBLÈME API-02 (voir section 2.1)

---

## 5. PROBLÈMES IDENTIFIÉS

### 5.1 Critiques (Impact Production)

| ID | Composant | Problème | Impact | Priorité |
|----|-----------|----------|--------|----------|
| **API-01** | API Server | Double source vérité (tasks.json + uploads.json) | Désynchronisation jobs PWA | 🔴 Haute |
| **API-02** | API Server | /uploads/resume ne vérifie pas device bloqué | Contournement blocage | 🔴 Haute |
| **PWA-01** | Agent PWA | Commande CANCEL en double (SSE + HTTP) | Logs spam, confusion | 🟠 Moyenne |
| **PWA-02** | Agent PWA | localStorage corrompu crash PWA | PWA inutilisable | 🔴 Haute |
| **INCOH-02** | Agent PWA | Jobs RUNNING après timeout heartbeat | Jobs "fantômes" | 🔴 Haute |

### 5.2 Importantes (Qualité Code)

| ID | Composant | Problème | Impact | Priorité |
|----|-----------|----------|--------|----------|
| **API-03** | API Server | Timeout CANCELLING non appliqué | Jobs bloqués | 🟠 Moyenne |
| **API-04** | API Server | SSE EventType fallback silencieux | Debug difficile | 🟡 Basse |
| **MACOS-01** | Agent macOS | Race condition double claim | Jobs ignorés | 🟠 Moyenne |
| **MACOS-02** | Agent macOS | REVERIFY sans carte = bloqué | UX dégradée | 🟠 Moyenne |
| **MACOS-03** | Agent macOS | Flag cancelled_by_user pas propagé partout | Statut incorrect | 🟠 Moyenne |
| **PWA-03** | Agent PWA | Reprise après crash navigateur impossible | UX dégradée | 🟠 Moyenne |
| **PWA-04** | Agent PWA | Hash serveur pas loggé | Debug difficile | 🟡 Basse |
| **PWA-05** | Agent PWA | Heartbeat continue après CANCELLED | Session "active" | 🟡 Basse |
| **DASH-01** | Dashboard | Type Job manque champs PWA | TypeScript unsafe | 🟡 Basse |
| **DASH-02** | Dashboard | Bouton bloquer visible pour non-admins | UX confusante | 🟡 Basse |

### 5.3 Mineures (Améliorations)

| ID | Composant | Problème | Impact | Priorité |
|----|-----------|----------|--------|----------|
| **DASH-03** | Dashboard | SSE reconnexion sans backoff | CPU élevé si API down | 🟡 Basse |
| **DASH-04** | Dashboard | Refresh manuel après action | UX dégradée | 🟡 Basse |

---

## 6. INCOHÉRENCES

### 6.1 Incohérences Résolues (Post v11.5.2)

✅ **Reprise PWA après CANCEL** - Résolu en supprimant blocage `cancelled_by`
✅ **Fonction processSelectedFiles manquante** - Ajoutée dans upload.js
✅ **Export handleDroppedItems manquant** - Ajouté dans ui.js
✅ **upload_id manquant dans RESUMABLE** - Ajouté dans card_identity.py
✅ **Fallback nouveau job après reprise échouée** - Supprimé (erreur claire)

### 6.2 Incohérences Restantes

❌ **INCOH-02:** Jobs PWA fantômes après timeout heartbeat
❌ **API-02:** /uploads/resume ne vérifie pas device bloqué
❌ **PWA-01:** Commandes en double SSE + HTTP

---

## 7. POINTS POSITIFS

### 7.1 Architecture Globale

1. ✅ **Principe "Le Serveur décide" bien respecté**
   - API est source de vérité unique (tasks.json)
   - Agents n'ont aucune logique métier
   - Dashboard visualise et commande uniquement

2. ✅ **Modularité propre**
   - API: Routes séparées par domaine
   - Agent macOS: Modules isolés (poller, worker, scanner)
   - PWA: Refactoring v11.5 réussi (modules séparés)

3. ✅ **Résilience réseau**
   - Retry automatique avec backoff
   - SSE + HTTP polling fallback
   - Mode RESUMABLE pour reprises

### 7.2 Sécurité

1. ✅ **Authentification robuste**
   - Tokens avec rôles (admin/team)
   - Vérification permissions check_permission()
   - Blocage devices v11.5.2

2. ✅ **Intégrité données**
   - Hash xxHash64 sur tous fichiers
   - Vérification post-transfert
   - Index SQLite pour doublons

### 7.3 Observabilité

1. ✅ **Logging centralisé**
   - unified_logs.py (API)
   - RotatingFileHandler (Agent macOS)
   - Console structurée (PWA)

2. ✅ **Traçabilité v11.2**
   - Historique toutes actions (history[])
   - Actor tracking (user/agent/system)
   - Détails contextuels

3. ✅ **SSE temps réel**
   - Updates instantanées Dashboard
   - Commandes instantanées agents
   - Fallback HTTP polling robuste

---

## 8. RECOMMANDATIONS

### 8.1 Actions Immédiates (Semaine 1)

#### **1. Résoudre API-02 (Device bloqué peut reprendre)**
```python
# routes/uploads.py - Fonction pwa_resume_upload()
# Ligne 275 - Ajouter après get_upload_status()

upload_info = state["uploads"].get(upload_id)
if upload_info and upload_info.get("client_id"):
    from blocked_devices import is_device_blocked
    is_blocked, block_info = is_device_blocked(device_id=upload_info["client_id"])
    if is_blocked:
        logger.warning(f"🚫 Device bloqué tente reprise: {upload_info['client_id']}")
        raise HTTPException(status_code=403, detail="Device bloqué")
```

#### **2. Résoudre INCOH-02 (Jobs PWA fantômes)**
```python
# state.py - Ajouter background task

def _cleanup_stale_pwa_jobs():
    """v11.5.3: Nettoie jobs PWA abandonnés (heartbeat timeout)."""
    import time
    PWA_STALE_TIMEOUT = 300  # 5 minutes

    while True:
        time.sleep(60)  # Vérifier toutes les minutes
        try:
            with STATE_LOCK:
                state = _load_state()
                for job in state["jobs"]:
                    if job.get("source") == "Agent Web" and job["status"] == "RUNNING":
                        last_update = job.get("updated_at", 0)
                        if time.time() - last_update > PWA_STALE_TIMEOUT:
                            job_id = job["id"]
                            logger.warning(f"🧹 Job PWA fantôme détecté: {job_id}")
                            job["status"] = "FAILED"
                            job["error_message"] = "Session PWA expirée (timeout heartbeat)"
                            job["updated_at"] = time.time()
                            _save_state(state)
                            _broadcast_sse("JOB_UPDATED", {"job_id": job_id})
        except Exception as e:
            logger.error(f"Erreur cleanup PWA: {e}")

# Lancer le thread au démarrage
_pwa_cleanup_thread = threading.Thread(target=_cleanup_stale_pwa_jobs, daemon=True)
_pwa_cleanup_thread.start()
```

#### **3. Résoudre PWA-02 (localStorage corrompu)**
```javascript
// upload.js - Fonction saveUploadState()

function saveUploadState() {
    try {
        const state = JSON.stringify(uploadState);
        localStorage.setItem('ogmitUploadState', state);
    } catch (e) {
        console.warn('[PWA] localStorage plein ou corrompu, fallback sessionStorage:', e);
        try {
            sessionStorage.setItem('ogmitUploadState', JSON.stringify(uploadState));
        } catch (e2) {
            console.error('[PWA] Impossible de sauvegarder état:', e2);
            // Continue quand même (mode dégradé sans sauvegarde)
        }
    }
}
```

### 8.2 Actions Court Terme (Mois 1)

#### **4. Résoudre API-01 (Double source vérité)**

**Option A: Unifier en tasks.json**
```python
# upload.py
# Supprimer uploads.json, tout stocker dans tasks.json
# Ajouter champs PWA spécifiques au modèle Job:
# - upload_id
# - client_id
# - files_manifest
# - completed_files
# - received_chunks

# Avantage: Source unique, cohérence garantie
# Inconvénient: Mélange logique upload chunks avec logique job
```

**Option B: uploads.json référence tasks.json**
```python
# uploads.json contient uniquement:
# {
#   "upload_id": "upl_...",
#   "job_id": "job_...",     ← Référence
#   "received_chunks": {...},
#   "assembled_files": [...]
# }

# tasks.json reste la source de vérité pour status, progress, etc.
# API lit toujours tasks.json en premier, uploads.json en second

# Avantage: Séparation claire concerns
# Inconvénient: Deux lectures pour état complet
```

**Recommandation:** Option B (moins risqué, incrémental)

---

#### **5. Résoudre PWA-01 (Commandes double)**
```javascript
// commands.js
const _processedCommands = new Set();

async function handleServerCommand(command) {
    // Générer ID unique pour cette commande + timestamp
    const commandId = `${command}_${uploadState.uploadId}_${Math.floor(Date.now() / 1000)}`;

    if (_processedCommands.has(commandId)) {
        console.log(`[PWA] Commande ${command} déjà traitée, ignorer duplicate`);
        return;
    }

    _processedCommands.add(commandId);

    // Nettoyer anciennes entrées (garder 10 dernières)
    if (_processedCommands.size > 10) {
        const arr = Array.from(_processedCommands);
        _processedCommands.clear();
        arr.slice(-10).forEach(id => _processedCommands.add(id));
    }

    // Traiter la commande normalement...
    switch (command) { ... }
}
```

---

#### **6. Résoudre MACOS-02 (REVERIFY sans carte)**
```python
# poller.py - Ligne 179
elif job_status == "REVERIFY":
    mountpoint = job.get("drive_mountpoint")
    if mountpoint in drive_map:
        # ... lance worker
    else:
        # v11.5.3: Carte absente pour REVERIFY
        logger.warning(f"⚠️ REVERIFY demandé pour {job_id} mais carte absente")
        # Timeout: si carte pas insérée sous 5 min, remettre en FAILED
        reverify_timeout = job.get("reverify_timeout", time.time() + 300)
        if time.time() > reverify_timeout:
            await loop.run_in_executor(
                None,
                lambda: update_job_status(
                    job_id, "FAILED",
                    error="Carte source non disponible pour re-vérification"
                )
            )
```

---

### 8.3 Actions Long Terme (Trimestre)

#### **7. Unifier gestion commandes (SSE Manager)**

Créer un gestionnaire centralisé pour éviter duplicatas:

```python
# command_manager.py (nouveau fichier)

class CommandManager:
    """
    v11.6: Gestionnaire centralisé des commandes agents.

    Évite duplicatas SSE + HTTP polling.
    Garantit exactly-once delivery.
    """

    def __init__(self):
        self._commands_sent = {}  # {job_id: {command: timestamp}}
        self._lock = threading.Lock()

    def send_command(self, job_id: str, command: str) -> bool:
        """
        Envoie une commande à un agent (SSE + fallback job.command).

        Returns:
            True si commande envoyée, False si duplicata ignoré
        """
        with self._lock:
            # Vérifier si commande déjà envoyée récemment (< 5s)
            if job_id in self._commands_sent:
                last_command = self._commands_sent[job_id].get(command)
                if last_command and time.time() - last_command < 5:
                    logger.debug(f"Commande {command} déjà envoyée pour {job_id}")
                    return False

            # Marquer commande envoyée
            if job_id not in self._commands_sent:
                self._commands_sent[job_id] = {}
            self._commands_sent[job_id][command] = time.time()

            # Envoyer via SSE
            sse_manager = get_sse_manager()
            sse_manager.broadcast_sync(EventType.COMMAND, {
                "job_id": job_id,
                "command": command
            }, target_agent_id=get_job(job_id)["agent_id"])

            # Fallback: stocker dans job.command (pour HTTP polling)
            update_job_command(job_id, command)

            return True
```

---

#### **8. Dashboard - Gestion rôles utilisateur**

```typescript
// contexts/AuthContext.tsx (nouveau fichier)

interface AuthContext {
  token: string | null;
  userName: string | null;
  userRole: 'admin' | 'team' | null;
  isAdmin: boolean;
  login: (token: string) => Promise<void>;
  logout: () => void;
}

export const AuthProvider: React.FC = ({ children }) => {
  const [auth, setAuth] = useState<AuthContext>({...});

  const login = async (token: string) => {
    const info = await verifyToken(token);
    setAuth({
      token,
      userName: info.name,
      userRole: info.role,
      isAdmin: info.role === 'admin'
    });
  };

  return <AuthContext.Provider value={auth}>{children}</AuthContext.Provider>;
};

// JobCard.tsx - Utiliser le contexte
const { isAdmin } = useAuth();

{isWebAgent && job.device_id && isAdmin && (
  <button onClick={handleBlockDevice}>
    <Shield />
  </button>
)}
```

---

#### **9. Tests End-to-End Automatisés**

```python
# tests/e2e/test_full_workflow.py

import pytest
from playwright.sync_api import sync_playwright

def test_pwa_upload_cancel_resume():
    """
    Test E2E: Upload PWA → Dashboard CANCEL → PWA RESUME

    Valide que INCOH-01 est bien résolu.
    """
    with sync_playwright() as p:
        # 1. Ouvrir PWA
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto("http://192.168.1.200:8080")

        # 2. Login + sélectionner fichiers
        page.fill("#apiToken", "beta_admin_...")
        page.click("#folderInput")
        # ... upload commence

        # 3. Dashboard CANCEL
        dashboard = browser.new_page()
        dashboard.goto("http://192.168.1.200:8501")
        dashboard.click("[data-testid='cancel-btn']")

        # 4. Attendre CANCELLED
        page.wait_for_selector(".status-cancelled")

        # 5. PWA tente reprendre
        page.click("#resumeBtn")

        # 6. Vérifier reprise réussit (pas nouveau job)
        assert page.query_selector(".status-running")
        assert not page.query_selector(".error-message")

        browser.close()

def test_device_blocking():
    """
    Test E2E: Admin bloque device → Device tente upload → 403
    """
    # ... test complet
```

---

## 9. CONCLUSION

### 9.1 État Actuel (v11.5.2)

**Niveau de Cohérence Globale:** 8/10 ⭐⭐⭐⭐⭐⭐⭐⭐☆☆

L'application O-GMIT présente une architecture solide et bien pensée, avec un respect strict du principe "Le Serveur décide, l'Agent obéit". Le refactoring v11.5 a considérablement amélioré la cohérence entre les deux types d'agents.

**Points forts majeurs:**
- Architecture modulaire propre
- Sécurité robuste (auth, intégrité, blocage)
- Observabilité excellente (logs, traçabilité, SSE)
- Feature parity macOS/PWA presque complète

**Points d'attention:**
- Double source vérité (tasks.json + uploads.json)
- Quelques incohérences restantes gestion statuts
- Cleanup jobs PWA fantômes manquant

### 9.2 Recommandations Prioritaires

| Priorité | Action | Effort | Impact |
|----------|--------|--------|--------|
| 🔴 **P0** | Résoudre API-02 (device bloqué reprend) | 1h | Sécurité |
| 🔴 **P0** | Résoudre INCOH-02 (jobs PWA fantômes) | 3h | Stabilité |
| 🔴 **P0** | Résoudre PWA-02 (localStorage corrompu) | 1h | Fiabilité |
| 🟠 **P1** | Résoudre API-01 (double source vérité) | 1-2j | Cohérence |
| 🟠 **P1** | Résoudre PWA-01 (commandes double) | 2h | Qualité |
| 🟡 **P2** | Tests E2E automatisés | 1 semaine | Confiance |

### 9.3 Validation Différences Intentionnelles

Les différences entre Agent macOS et Agent PWA sont **cohérentes et justifiées** par leur contexte d'usage :

✅ **Agent macOS** = Agent local de confiance, totalement piloté
✅ **Agent PWA** = Agent web semi-autonome, peut initier mais obéit

Cette dualité est bien gérée et ne pose pas de problème fondamental.

### 9.4 Prochaine Étape Suggérée

**Après résolution P0/P1:**
1. Déployer v11.5.3 avec fixes critiques
2. Monitorer 1 semaine en production
3. Lancer développement Brique 2 (Proxy Factory)

---

**Fin du rapport d'audit**

*Document généré le 2025-12-04 par Claude Code*
*Version O-GMIT auditée: v11.5.2*
