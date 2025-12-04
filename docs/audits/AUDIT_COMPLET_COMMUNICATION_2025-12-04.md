# Audit Complet - Communication Agents O-GMIT

**Date:** 2025-12-04
**Version analysée:** v11.3.7
**Auteur:** Claude Code
**Méthode:** Lecture INTÉGRALE de tous les fichiers sources

---

## Fichiers Lus (100%)

| Fichier | Lignes | Lu entièrement |
|---------|--------|----------------|
| `pwa/js/app.js` | 3564 | ✅ Oui (8 lectures) |
| `agent/src/modules/poller.py` | 337 | ✅ Oui |
| `agent/src/modules/worker.py` | 1357 | ✅ Oui |
| `agent/src/modules/sse_client.py` | 365 | ✅ Oui |
| `api/src/routes/jobs.py` | 810 | ✅ Oui |
| `api/src/routes/uploads.py` | 453 | ✅ Oui |
| `api/src/state.py` | 1202 | ✅ Oui |
| `api/src/upload.py` | 1475 | ✅ Oui |

**Total: ~9563 lignes de code analysées**

---

## 1. Architecture Globale

### 1.1 Flux de Communication

```
┌─────────────────────────────────────────────────────────────────────────┐
│                            DASHBOARD (React)                             │
│  JobCard.tsx → api.ts → POST /api/jobs/update/{id} {status: CANCELLING} │
└────────────────────────────────────────┬────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                          SERVEUR API (FastAPI)                           │
│                                                                         │
│  routes/jobs.py:347-600                                                 │
│  ┌───────────────────────────────────────────────────────────────────┐ │
│  │ def update_job():                                                  │ │
│  │   1. Si job._pwa_upload: updates["command"] = req.status (L379)   │ │
│  │   2. Si CANCELLING + admin:                                        │ │
│  │      - updates["cancelled_by"] = "admin" (L388)                   │ │
│  │      - SSE broadcast CANCELLING (L400-412)                        │ │
│  │   3. update_job_status(job_id, updates) (L497)                    │ │
│  └───────────────────────────────────────────────────────────────────┘ │
│                                                                         │
│  state.py:445-579                                                       │
│  ┌───────────────────────────────────────────────────────────────────┐ │
│  │ def update_job_status():                                           │ │
│  │   - Anti-zombie: CANCELLING bloque RUNNING/PAUSED (L506-513)      │ │
│  │   - Protection commandes: CANCELLING prioritaire (L517-530)       │ │
│  │   - Broadcast SSE job_updated (L563-571)                          │ │
│  └───────────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────┬────────────────────────────────┘
                                         │
                    ┌────────────────────┴────────────────────┐
                    │                                         │
                    ▼                                         ▼
┌────────────────────────────────┐     ┌────────────────────────────────┐
│      AGENT macOS (Python)      │     │      AGENT WEB PWA (JS)        │
│                                │     │                                │
│  sse_client.py:303-327         │     │  app.js:176-200                │
│  ┌──────────────────────────┐  │     │  ┌──────────────────────────┐  │
│  │ _handle_command():       │  │     │  │ SSE addEventListener:    │  │
│  │  - Met en queue thread-  │  │     │  │  - Filtre par job_id     │  │
│  │    safe (L323)           │  │     │  │  - handleServerCommand() │  │
│  └──────────────────────────┘  │     │  └──────────────────────────┘  │
│                                │     │                                │
│  poller.py:152-202             │     │  app.js:2787-2860              │
│  ┌──────────────────────────┐  │     │  ┌──────────────────────────┐  │
│  │ process_sse_commands():  │  │     │  │ case 'CANCELLING':       │  │
│  │  - Lit queue             │  │     │  │  - isCancelled = true    │  │
│  │  - cancelled_by_user=True│  │     │  │  - syncStatusToServer()  │  │
│  │  - worker.stop()         │  │     │  │  - stopCommandPolling()  │  │
│  │  - update_job_status     │  │     │  │  - reset state           │  │
│  │    ("CANCELLED")         │  │     │  │  - ack-command           │  │
│  └──────────────────────────┘  │     │  └──────────────────────────┘  │
└────────────────────────────────┘     └────────────────────────────────┘
```

---

## 2. Agent macOS - Logique Détaillée

### 2.1 SSE Client (`sse_client.py`)

**Architecture Thread-Safe:**
```python
class SSEClient:
    _command_queue: queue.Queue  # Thread-safe (L109)
    _thread: threading.Thread    # Thread dédié pour SSE (L106)

    def _handle_command(self, data):
        # Crée un objet SSECommand et l'ajoute à la queue (L303-327)
        cmd = SSECommand(command=data["command"], job_id=data["job_id"], ...)
        self._command_queue.put_nowait(cmd)  # Non-blocking (L323)

    def get_command(self, timeout=0):
        # Lecture non-blocking depuis le code async (L168-184)
        return self._command_queue.get_nowait()
```

**Point clé:** Le thread SSE **ne traite pas** les commandes, il les met en queue. Le traitement est fait par le poller dans le thread principal.

### 2.2 Poller (`poller.py`)

**Traitement des commandes SSE (L152-202):**
```python
async def process_sse_commands():
    """Appelé régulièrement depuis poll_loop()"""
    while True:
        cmd = sse_client.get_command(timeout=0)  # Non-blocking
        if not cmd:
            break

        if cmd.command.upper() in ["CANCEL", "CANCELLING"]:
            worker.cancelled_by_user = True  # FLAG POSÉ AVANT stop() (L179)
            await worker.stop()
            worker.stop_waiting_event.set()
            update_job_status(job_id, "CANCELLED", error="Annulé par l'utilisateur")
```

**Point critique:** Le flag `cancelled_by_user = True` est posé **AVANT** d'appeler `worker.stop()`.

### 2.3 Worker (`worker.py`)

**Gestion des signaux (L680-720):**
```python
async def stop(self):
    """Arrêt propre via signaux POSIX"""
    if self.proc and self.pgid:
        # D'abord SIGCONT si en pause
        if self.is_paused:
            os.killpg(self.pgid, signal.SIGCONT)
        # Puis SIGTERM
        os.killpg(self.pgid, signal.SIGTERM)
        try:
            await asyncio.wait_for(self.proc.wait(), timeout=1.5)
        except asyncio.TimeoutError:
            # Force SIGKILL si pas terminé
            os.killpg(self.pgid, signal.SIGKILL)
```

**Détection du type d'arrêt (L893-908):**
```python
# Après exécution rsync:
if return_code in [20, -15, -2, -9]:  # Codes d'interruption
    if not os.path.exists(self.source):
        status = "FAILED"
        error = "Carte retirée pendant le transfert"
    elif self.cancelled_by_user:  # FLAG VÉRIFIÉ ICI
        status = "CANCELLED"
        error = "Annulé par l'utilisateur"
    else:
        status = "FAILED"
        error = "Transfert interrompu"

    await self._report_status(status, error=error)
```

### 2.4 Séquence Complète CANCEL (macOS)

```
1. Dashboard → POST /api/jobs/update/{id} {status: CANCELLING}
2. Serveur:
   - update_job_status() met job.command = "CANCELLING"
   - SSE broadcast {command: "CANCELLING", job_id: ...}
3. Agent SSE thread → reçoit event → met SSECommand dans queue
4. Poller → lit queue → trouve commande CANCEL
5. Poller:
   a. worker.cancelled_by_user = True  ← FLAG AVANT STOP
   b. await worker.stop()
   c. worker.stop_waiting_event.set()
6. Worker → rsync reçoit SIGTERM → return code -15
7. Worker → détecte cancelled_by_user = True
8. Worker → _report_status("CANCELLED")
9. Agent → update_job_status(job_id, "CANCELLED", error="...")
10. Serveur → job.status = "CANCELLED"
```

**Caractéristiques clés:**
- Le flag est posé **avant** l'arrêt
- C'est le **Worker** qui reporte le statut final (pas le handler)
- L'état est encapsulé dans le Worker (pas global)

---

## 3. Agent Web PWA - Logique Détaillée

### 3.1 État Global (`app.js`)

**Définition (L252-300):**
```javascript
let uploadState = {
    files: [],
    currentFileIndex: 0,
    uploadId: null,
    jobId: null,
    isPaused: false,
    isCancelled: false,
    isUploading: false,
    pausedByAdmin: false,
    cancelledByAdmin: false,  // v10.14 - Flag problématique
    isResuming: false,
    // ...
};
```

### 3.2 SSE Réception (`app.js:127-227`)

```javascript
function startSSE() {
    sseEventSource = new EventSource(sseUrl);

    sseEventSource.addEventListener('command', async (event) => {
        const data = JSON.parse(event.data);
        const command = data.command;

        // Filtrage: la commande nous concerne-t-elle? (L181-191)
        const isForUs =
            (data.job_id && uploadState.jobId && data.job_id === uploadState.jobId) ||
            (uploadState.uploadId && uploadState.isUploading && !data.job_id) ||
            ...;

        if (isForUs) {
            await handleServerCommand(command);  // TRAITEMENT IMMÉDIAT
        }
    });
}
```

**Différence critique avec macOS:** Le handler SSE appelle `handleServerCommand()` **directement** (pas de queue).

### 3.3 Handler CANCEL v11.3.7 (`app.js:2787-2860`)

```javascript
case 'CANCEL':
case 'CANCELLING':
    console.log('[PWA] 🛑 Traitement commande CANCEL/CANCELLING');
    uploadState.isCancelled = true;

    // Désactiver boutons
    const pauseBtnCancel = document.getElementById('pauseBtn');
    const cancelBtnCancel = document.getElementById('cancelBtn');
    if (pauseBtnCancel) pauseBtnCancel.disabled = true;
    if (cancelBtnCancel) cancelBtnCancel.disabled = true;

    // Sauvegarder uploadId AVANT reset (v11.3.7)
    const cancelledUploadId = uploadState.uploadId;

    // SYNC IMMÉDIAT dans le handler (≠ macOS)
    try {
        await syncStatusToServer('CANCELLED');
    } catch (e) {
        console.error('[PWA] ❌ Erreur confirmation CANCELLED:', e);
    }

    // Fermer SSE
    stopCommandPolling();

    // Reset état
    uploadState.isUploading = false;
    uploadState.uploadId = null;
    uploadState.jobId = null;
    uploadState.cancelledByAdmin = false;
    localStorage.removeItem('ogmit_upload_state');

    // ack-command avec ID sauvegardé (v11.3.7)
    if (cancelledUploadId) {
        await fetch(`${config.serverUrl}/api/uploads/${cancelledUploadId}/ack-command`, ...);
    }

    // Message + retour UI
    showStatus('⚠️ Transfert annulé', 'warning');
    setTimeout(() => showSection('uploadSection'), 2000);
    break;
```

### 3.4 Boucle de Transfert (`app.js:2115-2300`)

**Vérification CANCEL (L2130-2140):**
```javascript
async function uploadAllFiles() {
    for (let i = uploadState.currentFileIndex; i < uploadState.files.length; i++) {
        // Vérifier annulation
        if (uploadState.isCancelled) {
            console.log('[PWA] Upload cancelled, stopping loop');
            return false;  // Sort de la boucle
        }

        // ... upload du fichier
    }
}
```

**Vérification dans uploadFileChunked (L2200-2210):**
```javascript
async function uploadFileChunked(file, fileIndex) {
    for (let chunkIndex = startChunk; chunkIndex < totalChunks; chunkIndex++) {
        if (uploadState.isCancelled) {
            throw new Error('Upload cancelled by user');
        }
        // ... envoi du chunk
    }
}
```

### 3.5 Séquence Complète CANCEL (PWA v11.3.7)

```
1. Dashboard → POST /api/jobs/update/{id} {status: CANCELLING}
2. Serveur:
   - update_job_status() met job.command = "CANCELLING"
   - SSE broadcast {command: "CANCELLING", job_id: ...}
3. PWA SSE → reçoit event → handleServerCommand('CANCELLING')
4. Handler (immédiat, pas de queue):
   a. uploadState.isCancelled = true
   b. Désactive boutons
   c. Sauvegarde cancelledUploadId
   d. await syncStatusToServer('CANCELLED')  ← SYNC DANS HANDLER
   e. stopCommandPolling()  ← FERME SSE
   f. Reset uploadState complet
   g. ack-command avec cancelledUploadId
   h. showStatus() + setTimeout()
5. Boucle de transfert (si elle tournait encore):
   - Détecte isCancelled = true
   - throw Error ou return false
```

---

## 4. Serveur API - Points Critiques

### 4.1 Routes Jobs (`routes/jobs.py`)

**Envoi commande CANCEL (L385-416):**
```python
if req.status in ["CANCEL", "CANCELLING", "CANCELLED"]:
    if token_info.get("role") == "admin":
        updates["cancelled_by"] = "admin"

        # SSE broadcast immédiat
        if SSE_AVAILABLE:
            manager = get_sse_manager()
            manager.broadcast_sync(
                event_type=EventType.COMMAND,
                data={
                    "command": "CANCELLING",
                    "job_id": job_id,
                    "timestamp": time.time()
                },
                target_agent_id=None  # Broadcast à tous pour PWA
            )
```

### 4.2 State (`state.py`)

**Anti-zombie (L502-513):**
```python
def update_job_status(job_id, updates):
    current_status = job.get("status")
    new_status = updates.get("status")

    # Protection: CANCELLING bloque tout retour à RUNNING/PAUSED
    if current_status == "CANCELLING" and new_status in ["RUNNING", "PAUSED"]:
        logger.info(f"🚫 Anti-zombie: blocking {new_status} while CANCELLING")
        updates.pop("status", None)
```

**Auto-timeout CANCELLING (L247-283):**
```python
def _timeout_cancelling_jobs(state, timeout_seconds=30):
    """Si un job reste CANCELLING > 30s, passe automatiquement à CANCELLED"""
    for job in state.get("jobs", []):
        if job.get("status") != "CANCELLING":
            continue

        elapsed = now - job.get("updated_at", 0)
        if elapsed > timeout_seconds:
            job["status"] = "CANCELLED"
            job["error_message"] = f"Annulation automatique (agent non répondu après {timeout_seconds}s)"
```

### 4.3 Upload (`upload.py`)

**Vérification reprise (`resume_upload`, L1056-1162):**
```python
def resume_upload(upload_id, token_name):
    # Vérifier si annulé par admin
    job = get_job(job_id)
    if job.get("status") == "CANCELLED" or job.get("cancelled_by"):
        return {
            "status": "cancelled",
            "message": "Ce transfert a été annulé et ne peut pas être repris"
        }
```

---

## 5. Comparaison des Approches

### 5.1 Tableau Comparatif

| Aspect | Agent macOS | Agent Web PWA |
|--------|-------------|---------------|
| **SSE** | Thread + Queue | EventSource + handler direct |
| **Traitement CANCEL** | Flag → stop → worker reporte | Handler reporte directement |
| **État** | Encapsulé dans Worker | Variables globales |
| **Arrêt transfert** | SIGTERM sur rsync | Flag dans boucle JS |
| **Report status** | Par le Worker après arrêt | Par le Handler immédiatement |
| **Reset état** | Worker se détruit | Reset manuel des globales |

### 5.2 Diagramme de Séquence

**Agent macOS:**
```
SSE → Queue → Poller → Flag → Worker.stop() → rsync arrêté → Worker.report()
                                                                    ↓
                                                              CANCELLED
```

**Agent Web PWA:**
```
SSE → Handler → Flag → sync('CANCELLED') → stopSSE → reset
         ↓              ↓
    (en parallèle)  CANCELLED (immédiat)
         ↓
    Boucle voit flag → arrête
```

---

## 6. Bugs Identifiés

### 6.1 Bug CRITIQUE: Ordre des opérations (v11.3.7)

**Problème:** Le handler PWA fait `syncStatusToServer('CANCELLED')` **avant** que la boucle de transfert ait eu le temps de s'arrêter.

**Conséquence:** Le serveur reçoit CANCELLED alors que des chunks peuvent encore être envoyés, créant une incohérence.

**Code problématique (app.js:2807-2811):**
```javascript
// Handler
await syncStatusToServer('CANCELLED');  // 1. Reporte CANCELLED
stopCommandPolling();                    // 2. Ferme SSE
// PENDANT CE TEMPS, la boucle de transfert peut encore envoyer des chunks!
```

**Solution recommandée:**
```javascript
// 1. Poser le flag (comme macOS)
uploadState.isCancelled = true;

// 2. Attendre que la boucle détecte le flag et s'arrête
// (la boucle vérifie isCancelled à chaque chunk)

// 3. C'est la BOUCLE qui reporte CANCELLED quand elle s'arrête
// (pas le handler)
```

### 6.2 Bug: Double reset uploadState

**Problème:** Le handler fait un reset complet:
```javascript
uploadState.isUploading = false;
uploadState.uploadId = null;
uploadState.jobId = null;
```

Mais la boucle de transfert peut encore essayer d'utiliser ces valeurs.

### 6.3 Bug Potentiel: Race condition SSE/HTTP

**Problème:** Si la boucle de transfert envoie un chunk juste après que le handler ait fermé SSE, le chunk peut arriver au serveur **après** le status CANCELLED.

**Code concerné:**
```javascript
// Handler
await syncStatusToServer('CANCELLED');  // Envoi HTTP
stopCommandPolling();                    // Ferme SSE

// Boucle (en parallèle)
await sendChunk(...);  // Ce chunk peut arriver APRÈS CANCELLED!
```

### 6.4 Bug: Flag `cancelledByAdmin` résiduel

**Historique:**
- v10.14: `cancelledByAdmin = true` ajouté pour bloquer les reprises
- v11.3.5: On a essayé de ne plus le mettre
- v11.3.7: On le reset à `false`

**Problème actuel:** Ce flag est encore vérifié à plusieurs endroits et peut causer des comportements inattendus.

---

## 7. Recommandations

### 7.1 Court Terme: Aligner sur l'architecture macOS

Le handler CANCEL ne devrait **QUE** poser un flag:

```javascript
case 'CANCEL':
case 'CANCELLING':
    // 1. Poser le flag (seule action du handler)
    uploadState.isCancelled = true;
    uploadState.cancelReason = 'admin';

    // 2. Désactiver UI
    disableButtons();

    // 3. NE PAS reporter le status ici
    // NE PAS fermer SSE ici
    // NE PAS reset l'état ici

    // La BOUCLE de transfert va:
    // - Détecter isCancelled = true
    // - S'arrêter proprement
    // - Reporter CANCELLED
    // - Puis reset l'état
    break;
```

Et modifier la boucle de transfert:
```javascript
async function uploadAllFiles() {
    try {
        for (...) {
            if (uploadState.isCancelled) {
                console.log('[PWA] Cancel détecté, arrêt propre');
                throw new CancelledError();
            }
            // ... upload
        }
    } catch (e) {
        if (e instanceof CancelledError) {
            // C'est la BOUCLE qui reporte
            await syncStatusToServer('CANCELLED');
            await ackCommand();
            stopCommandPolling();
            resetState();
            showStatus('⚠️ Transfert annulé', 'warning');
        }
    }
}
```

### 7.2 Moyen Terme: Machine à États

Remplacer les flags multiples par une machine à états:

```javascript
const State = {
    IDLE: 'idle',
    UPLOADING: 'uploading',
    PAUSED: 'paused',
    CANCELLING: 'cancelling',  // Transition en cours
    CANCELLED: 'cancelled',
    COMPLETED: 'completed',
    ERROR: 'error'
};

const Transitions = {
    'idle': ['uploading'],
    'uploading': ['paused', 'cancelling', 'completed', 'error'],
    'paused': ['uploading', 'cancelling'],
    'cancelling': ['cancelled'],  // Une seule sortie possible
    'cancelled': ['idle'],
    'completed': ['idle'],
    'error': ['idle', 'uploading']  // Retry possible
};
```

### 7.3 Long Terme: Découpage en Modules

Séparer `app.js` (3564 lignes) en modules:
- `state.js` (~100 lignes) - Machine à états
- `sse.js` (~200 lignes) - Communication SSE
- `upload.js` (~500 lignes) - Logique d'upload
- `ui.js` (~300 lignes) - Interface utilisateur
- `commands.js` (~200 lignes) - Handlers PAUSE/CANCEL/RESUME

---

## 8. Plan d'Action

### Phase 1: Fix Immédiat (v11.3.8)

1. **Ne plus reporter CANCELLED dans le handler**
   - Le handler pose juste le flag
   - La boucle de transfert reporte quand elle s'arrête

2. **Attendre l'arrêt de la boucle avant reset**
   - Utiliser un Promise/Event pour synchroniser

3. **Supprimer `cancelledByAdmin`**
   - Plus nécessaire avec le nouveau flow

### Phase 2: Refactoring (v11.4)

1. **Implémenter une machine à états**
2. **Découper app.js en modules**
3. **Ajouter des tests unitaires**

---

## Conclusion

Le problème fondamental est la **différence de modèle** entre les deux agents:

- **macOS**: Flag → Arrêt → Report (séquentiel, propre)
- **PWA**: Flag + Report (parallèle, race conditions)

La solution est d'**aligner la PWA sur le modèle macOS**, où le handler ne fait que poser un flag, et c'est la boucle de transfert qui détecte ce flag, s'arrête proprement, et reporte le statut final.

C'est exactement ce que fait l'agent macOS avec `cancelled_by_user = True` suivi de `worker.stop()`, et c'est le Worker qui décide du statut final en vérifiant ce flag.
