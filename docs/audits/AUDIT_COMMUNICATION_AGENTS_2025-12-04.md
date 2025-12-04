# Audit Communication Agents O-GMIT

**Date:** 2025-12-04
**Version analysée:** v11.3.7
**Auteur:** Claude Code

---

## Objectif

Analyser et comparer la logique de communication entre :
- **Agent macOS** (Python)
- **Agent Web PWA** (JavaScript)
- **Dashboard** (React)
- **Serveur API** (FastAPI)

Pour identifier les incohérences, bugs, et proposer une architecture unifiée.

---

## 1. Architecture de Communication

### 1.1 Canaux de Communication

| Canal | Agent macOS | Agent Web PWA | Direction |
|-------|-------------|---------------|-----------|
| **SSE (Server-Sent Events)** | `/api/stream?client_type=agent` | `/api/stream?client_type=pwa` | Serveur → Agent |
| **HTTP Polling (fallback)** | `/api/state` | `/api/uploads/{id}/status` | Agent → Serveur |
| **HTTP POST status** | `/api/jobs/update/{id}` | `/api/uploads/{id}/update-status` | Agent → Serveur |

### 1.2 Schéma de Communication

```
┌─────────────────────────────────────────────────────────────────┐
│                        DASHBOARD                                 │
│                                                                 │
│  [Pause] ──► POST /api/jobs/update/{id} {status: "PAUSING"}     │
│  [Cancel] ─► POST /api/jobs/update/{id} {status: "CANCELLING"}  │
│  [Resume] ─► POST /api/jobs/update/{id} {status: "RESUMING"}    │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                     SERVEUR API                                  │
│  routes/jobs.py:                                                │
│  1. Met à jour le job dans state                                │
│  2. Envoie SSE: broadcast_sync(EventType.COMMAND, ...)          │
│  3. Retourne {status: "updated"}                                │
└──────────┬─────────────────────────────────┬────────────────────┘
           │                                 │
           │ SSE                             │ SSE
           ▼                                 ▼
┌──────────────────────┐          ┌──────────────────────┐
│   AGENT macOS        │          │   AGENT WEB PWA      │
│                      │          │                      │
│ sse_client.py:       │          │ app.js:              │
│ - Thread SSE dédié   │          │ - EventSource        │
│ - Queue commandes    │          │ - handleServerCommand│
│                      │          │                      │
│ poller.py:           │          │ - Traite commande    │
│ - Lit queue SSE      │          │ - sync status        │
│ - Exécute action     │          │ - ack-command        │
│ - Update status      │          │                      │
└──────────────────────┘          └──────────────────────┘
```

---

## 2. Agent macOS - Logique Détaillée

### 2.1 Architecture SSE (sse_client.py)

L'agent macOS utilise **un thread dédié** pour la connexion SSE :

```python
class SSEClient:
    def __init__(self, api_url, api_token, agent_id):
        self._command_queue = queue.Queue()  # Thread-safe
        self._connected = False
        self._running = False
        self._thread = None

    def start(self):
        """Démarre le thread SSE."""
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def _connect_and_listen(self):
        """Connexion SSE avec sseclient-py."""
        url = f"{self.api_url}/api/stream?client_type=agent&agent_id={self.agent_id}"
        response = requests.get(url, headers={"X-API-Token": ...}, stream=True)
        client = sseclient.SSEClient(response)

        for event in client.events():
            if event.event == "command":
                self._handle_command(json.loads(event.data))

    def _handle_command(self, data):
        """Ajoute la commande à la queue."""
        cmd = SSECommand(command=data["command"], job_id=data["job_id"], ...)
        self._command_queue.put_nowait(cmd)

    def get_command(self, timeout=0) -> Optional[SSECommand]:
        """Récupère une commande (non-blocking)."""
        return self._command_queue.get_nowait()  # ou get(timeout)
```

### 2.2 Traitement Commandes (poller.py)

Le poller traite les commandes SSE **en priorité** :

```python
async def process_sse_commands():
    """Traite les commandes SSE (AVANT le polling HTTP)."""
    sse_client = get_sse_client()
    if not sse_client or not sse_client.is_connected:
        return 0

    while True:
        cmd = sse_client.get_command(timeout=0)  # Non-blocking
        if not cmd:
            break

        job_id = cmd.job_id
        command = cmd.command.upper()

        async with _workers_lock:
            if job_id not in active_workers:
                continue

            worker = active_workers[job_id]

            if command in ["CANCEL", "CANCELLING"]:
                worker.cancelled_by_user = True  # FLAG IMPORTANT
                await worker.stop()
                worker.stop_waiting_event.set()
                update_job_status(job_id, "CANCELLED", error="Annulé par l'utilisateur")

            elif command in ["PAUSE", "PAUSING"]:
                await worker.pause()

            elif command in ["RESUME", "RESUMING"]:
                await worker.resume()
```

### 2.3 Worker (worker.py) - Gestion Pause/Cancel

```python
class AsyncRsyncWorker:
    def __init__(self, job):
        self.proc = None           # Process rsync
        self.pgid = None           # Process Group ID
        self.is_paused = False
        self.cancelled_by_user = False  # v11.1.3: Flag distinction CANCEL vs FAILED
        self.stop_waiting_event = asyncio.Event()

    async def pause(self):
        """SIGSTOP au process group rsync."""
        if self.proc and not self.is_paused and self.pgid:
            os.killpg(self.pgid, signal.SIGSTOP)
            self.is_paused = True
            await self._report_status("PAUSED", speed="En Pause")

    async def resume(self):
        """SIGCONT au process group rsync."""
        if self.proc and self.is_paused and self.pgid:
            os.killpg(self.pgid, signal.SIGCONT)
            self.is_paused = False
            await self._report_status("RUNNING")

    async def stop(self):
        """Arrêt propre: SIGCONT puis SIGTERM puis SIGKILL."""
        if self.proc and self.pgid:
            if self.is_paused:
                os.killpg(self.pgid, signal.SIGCONT)
            os.killpg(self.pgid, signal.SIGTERM)
            try:
                await asyncio.wait_for(self.proc.wait(), timeout=1.5)
            except asyncio.TimeoutError:
                os.killpg(self.pgid, signal.SIGKILL)
```

### 2.4 Gestion Return Code rsync (worker.py:893-908)

```python
# Après exécution rsync:
if return_code in [20, -15, -2, -9]:  # Interruption
    # v11.1.3: Distinguer arrêt volontaire vs interruption
    if not os.path.exists(self.source):
        await self._report_status("FAILED", error="Carte retirée pendant le transfert")
    elif self.cancelled_by_user:  # FLAG
        await self._report_status("CANCELLED", error="Annulé par l'utilisateur")
    else:
        await self._report_status("FAILED", error="Transfert interrompu")
    return
```

### 2.5 Points Clés Agent macOS

| Aspect | Comportement |
|--------|--------------|
| **Canal principal** | SSE via thread dédié + queue |
| **Fallback HTTP** | Si SSE déconnecté, vérifie job.status via polling |
| **Confirmation** | `POST /api/jobs/update/{id}` avec nouveau status |
| **Flag cancel** | `worker.cancelled_by_user = True` AVANT `stop()` |
| **Distinction CANCEL/FAILED** | Basé sur le flag `cancelled_by_user` |
| **Pas d'acquittement** | Implicite via le status update |
| **Fin propre** | Worker.stop() + stop_waiting_event.set() |

---

## 3. Agent Web PWA - Logique Détaillée

### 3.1 État Global (app.js:252-269)

```javascript
let uploadState = {
    files: [],
    uploadId: null,
    jobId: null,
    isPaused: false,
    isCancelled: false,
    isUploading: false,
    pausedByAdmin: false,     // v10.14 - Flag admin PAUSE
    cancelledByAdmin: false,  // v10.14 - Flag admin CANCEL
    // ...
};
```

### 3.2 Connexion SSE (app.js:127-227)

```javascript
function startSSE() {
    const sseUrl = `${config.serverUrl}/api/stream?client_type=pwa&token=${config.apiToken}`;
    sseEventSource = new EventSource(sseUrl);

    sseEventSource.addEventListener('command', async (event) => {
        const data = JSON.parse(event.data);

        // Filtrage: la commande nous concerne-t-elle?
        const isForUs =
            (data.job_id && uploadState.jobId && data.job_id === uploadState.jobId) ||
            (uploadState.uploadId && uploadState.isUploading && !data.job_id) ||
            (uploadState.uploadId && uploadState.isUploading && data.job_id && !uploadState.jobId);

        if (isForUs) {
            await handleServerCommand(data.command);
        }
    });
}
```

### 3.3 Handler CANCEL - v11.3.7 (app.js:2787-2840)

```javascript
case 'CANCEL':
case 'CANCELLING':
    console.log('[PWA] 🛑 Traitement commande CANCEL/CANCELLING');
    uploadState.isCancelled = true;
    // v11.3.7: NE PAS mettre cancelledByAdmin=true

    // Désactiver boutons
    const pauseBtnCancel = document.getElementById('pauseBtn');
    const cancelBtnCancel = document.getElementById('cancelBtn');
    if (pauseBtnCancel) pauseBtnCancel.disabled = true;
    if (cancelBtnCancel) cancelBtnCancel.disabled = true;

    // v11.3.7: Sauvegarder uploadId AVANT reset pour ack-command
    const cancelledUploadId = uploadState.uploadId;

    // Confirmer au serveur
    try {
        await syncStatusToServer('CANCELLED');
    } catch (e) {
        console.error('[PWA] ❌ Erreur confirmation CANCELLED:', e);
    }

    // Arrêter SSE/polling
    stopCommandPolling();

    // Reset état
    uploadState.isUploading = false;
    uploadState.uploadId = null;
    uploadState.jobId = null;
    uploadState.cancelledByAdmin = false;
    localStorage.removeItem('ogmit_upload_state');

    // Acquitter
    if (cancelledUploadId) {
        await fetch(`${config.serverUrl}/api/uploads/${cancelledUploadId}/ack-command`, ...);
    }

    // Message + retour UI
    showStatus('⚠️ Transfert annulé par un administrateur', 'warning');
    setTimeout(() => showSection('uploadSection'), 2000);
    break;
```

### 3.4 Points Clés Agent Web PWA

| Aspect | Comportement |
|--------|--------------|
| **Canal principal** | SSE via EventSource natif |
| **Fallback HTTP** | Polling si `sseConnected = false` |
| **Confirmation** | `POST /api/uploads/{id}/update-status` |
| **Flag cancel** | `uploadState.isCancelled = true` |
| **Reset état** | Manuel: `uploadState.X = null/false` + `localStorage.removeItem()` |
| **Acquittement** | Explicite: `POST /api/uploads/{id}/ack-command` |
| **Fin** | Pas de "Worker", juste reset de variables globales |

---

## 4. Comparatif Architectures

### 4.1 Tableau Différences

| Aspect | Agent macOS | Agent Web PWA |
|--------|-------------|---------------|
| **Langage** | Python (async) | JavaScript (browser) |
| **SSE lib** | `sseclient-py` + thread | `EventSource` natif |
| **État** | Encapsulé dans Worker | Variables globales |
| **Cycle de vie** | Worker créé/détruit par job | État persistant, reset manuel |
| **Processus transfert** | `rsync` externe | `fetch` chunks internes |
| **Signal PAUSE** | `os.killpg(SIGSTOP)` | Flag `isPaused` dans boucle |
| **Signal CANCEL** | `os.killpg(SIGTERM/SIGKILL)` | Flag `isCancelled` + break |
| **Confirmation status** | `/api/jobs/update/{id}` | `/api/uploads/{id}/update-status` |
| **Acquittement** | Implicite | Explicite (`ack-command`) |

### 4.2 Flux CANCEL Comparé

#### Agent macOS
```
1. SSE: commande CANCELLING reçue dans queue
2. poller.py: lit queue, trouve worker
3. poller.py: worker.cancelled_by_user = True  ← FLAG AVANT stop()
4. poller.py: await worker.stop()
5. worker.py: SIGTERM → rsync s'arrête
6. worker.py: rsync return_code ≠ 0
7. worker.py: if cancelled_by_user → report_status("CANCELLED")
8. poller.py: worker.stop_waiting_event.set()
9. poller.py: cleanup worker du dict
```

**Point clé:** Le flag `cancelled_by_user` est posé **AVANT** `stop()`, et c'est le Worker qui reporte le status CANCELLED quand il détecte le return code rsync.

#### Agent Web PWA
```
1. SSE: commande CANCELLING reçue
2. handleServerCommand: uploadState.isCancelled = true
3. handleServerCommand: await syncStatusToServer('CANCELLED')  ← SYNC IMMÉDIAT
4. handleServerCommand: stopCommandPolling()  ← FERME SSE
5. handleServerCommand: reset uploadState
6. handleServerCommand: ack-command
7. handleServerCommand: showStatus + setTimeout
```

**Point clé:** La PWA fait le `syncStatusToServer('CANCELLED')` **dans le handler**, pas après la fin du transfert.

---

## 5. Bugs Identifiés

### 5.1 Bug CRITIQUE: Ordre des opérations PWA

**Problème actuel (v11.3.7):**
```javascript
await syncStatusToServer('CANCELLED');  // 1. Envoi CANCELLED
stopCommandPolling();                   // 2. Ferme SSE IMMÉDIATEMENT
uploadState.uploadId = null;            // 3. Reset
```

**Risque:** Si `syncStatusToServer` échoue ou si une race condition existe, le SSE est fermé avant confirmation.

**Solution recommandée:**
```javascript
const savedUploadId = uploadState.uploadId;

try {
    const response = await syncStatusToServer('CANCELLED');
    console.log('CANCELLED confirmé:', response);
} catch (e) {
    console.error('Erreur sync:', e);
}

// ack AVANT de fermer
if (savedUploadId) {
    await fetch(`/api/uploads/${savedUploadId}/ack-command`, ...);
}

// PUIS fermer
stopCommandPolling();
resetState();
```

### 5.2 Bug: Boucle de transfert ne vérifie pas `isCancelled`

**Dans la boucle d'upload (non montré dans l'audit):** La PWA doit vérifier `uploadState.isCancelled` régulièrement pour arrêter proprement le transfert en cours.

### 5.3 Bug: Message non visible

**Symptôme:** L'utilisateur ne voit pas le message d'annulation.

**Cause (v11.3.6):** `showPersistentAdminMessage()` puis `hidePersistentAdminMessage()` après 2s.

**Fix (v11.3.7):** Utilise `showStatus()` mais:
- Le `setTimeout` de 2s est trop court pour lire
- Devrait être 3-5s

### 5.4 Bug potentiel: `cancelledByAdmin` inutile maintenant

**Observation:** En v11.3.7, on ne met plus `cancelledByAdmin = true` lors du CANCEL, mais ce flag existe encore et pourrait causer des confusions.

**Recommandation:** Supprimer complètement ce flag ou le remplacer par une machine à états.

---

## 6. Recommandations

### 6.1 Court Terme (v11.3.8)

1. **Garantir l'ordre des opérations:**
   ```javascript
   case 'CANCEL':
   case 'CANCELLING':
       uploadState.isCancelled = true;
       disableButtons();

       const savedUploadId = uploadState.uploadId;

       // 1. Confirmer CANCELLED
       await syncStatusToServer('CANCELLED');

       // 2. Acquitter
       if (savedUploadId) {
           await fetch(`/api/uploads/${savedUploadId}/ack-command`, ...);
       }

       // 3. PUIS fermer SSE
       stopCommandPolling();

       // 4. Reset complet
       resetUploadState();

       // 5. Message + délai suffisant
       showStatus('⚠️ Transfert annulé', 'warning');
       setTimeout(() => showSection('uploadSection'), 3000);
       break;
   ```

2. **Vérifier `isCancelled` dans la boucle de transfert:**
   ```javascript
   for (const file of files) {
       if (uploadState.isCancelled) {
           console.log('Upload cancelled, stopping loop');
           break;
       }
       // ... upload du fichier
   }
   ```

3. **Supprimer les flags inutiles:**
   - `cancelledByAdmin` → supprimer
   - `pausedByAdmin` → garder (utile pour désactiver le bouton)

### 6.2 Moyen Terme

1. **Machine à états:**
   ```javascript
   const State = {
       IDLE: 'idle',
       UPLOADING: 'uploading',
       PAUSED: 'paused',
       CANCELLING: 'cancelling',
       COMPLETED: 'completed',
       ERROR: 'error'
   };

   let currentState = State.IDLE;

   function transition(newState) {
       const allowed = {
           'idle': ['uploading'],
           'uploading': ['paused', 'cancelling', 'completed', 'error'],
           'paused': ['uploading', 'cancelling'],
           'cancelling': ['idle'],  // Reset après annulation
           'completed': ['idle'],
           'error': ['idle']
       };

       if (!allowed[currentState]?.includes(newState)) {
           console.error(`Invalid: ${currentState} → ${newState}`);
           return false;
       }

       currentState = newState;
       onStateChange(newState);
       return true;
   }
   ```

2. **Unifier les endpoints:**
   - Actuellement: `/api/jobs/*` vs `/api/uploads/*`
   - Cible: Un seul set avec paramètre `agent_type`

### 6.3 Long Terme

1. **Adopter l'architecture macOS pour la PWA:**
   - Encapsuler l'état dans une classe `UploadWorker`
   - Le "Worker" gère son propre cycle de vie
   - Pas de variables globales

2. **WebSocket bidirectionnel** (optionnel):
   - Remplacer SSE par WebSocket pour full-duplex
   - Meilleure gestion reconnexion

---

## 7. Conclusion

Le principal problème est la **différence de modèle** entre les deux agents:

| Agent macOS | Agent Web PWA |
|-------------|---------------|
| **Worker encapsulé** | **État global fragmenté** |
| Flag avant stop → report après | Sync immédiat dans handler |
| Worker se nettoie naturellement | Reset manuel requis |
| Pas de flags "admin" complexes | Multiples flags qui s'accumulent |

**La PWA devrait adopter le pattern de l'agent macOS:**
1. Poser un flag `isCancelled` (équivalent `cancelled_by_user`)
2. Laisser la boucle de transfert détecter ce flag et s'arrêter proprement
3. C'est la boucle qui reporte CANCELLED quand elle s'arrête
4. Le handler ne fait que poser le flag + désactiver UI
