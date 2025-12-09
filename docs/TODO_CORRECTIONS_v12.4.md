# TODO - Corrections prioritaires O-GMIT v12.4

**Date:** 2025-12-09
**Base:** Audit complet Brique 1 v12.3.4
**Objectif:** Version stable pour beta testing

---

## LEGENDE

- [ ] A faire
- [x] Termine
- **[FONC]** Bug fonctionnel - impact utilisateur direct
- **[ROBU]** Robustesse - stabilite, edge cases
- **[SECU]** Securite - accepte en beta, a corriger avant prod publique
- **[QUAL]** Qualite code - amelioration continue

---

## PRIORITE 1 - FONCTIONNEL [FONC] (Bloquant beta)

### Agent macOS

- [ ] **[FONC] worker.py:1008-1010** - Perte MHL silencieuse
  ```python
  # AVANT: Erreur ignoree
  except Exception as e:
      logger.error(f"Erreur envoi MHL: {e}")
      # Continue...

  # APRES: Marquer FAILED
  except Exception as e:
      logger.error(f"Erreur envoi MHL: {e}")
      await self._report_status("FAILED", error=f"Echec verification: {e}")
      return
  ```

- [ ] **[FONC] poller.py:110-129** - Workers zombies non nettoyes
  ```python
  # Ajouter cleanup force
  if worker.proc is None and not worker.stop_waiting_event.is_set():
      logger.warning(f"Worker zombie detecte pour {job_id}, cleanup force")
      worker.stop_waiting_event.set()
  ```

### API Server

- [ ] **[FONC] jobs_verify.py:168** - Hash sur mauvais chemin NFD/NFC
  ```python
  # Utiliser f_full (chemin resolu) pas f_rel (peut etre NFC alors que fichier NFD)
  actual_hash = compute_quick_hash(f_full)
  ```

### PWA

- [ ] **[FONC] commands.js:186** - Etat upload incoherent apres cancel admin
  ```javascript
  // Ajouter etat explicite
  uploadState.status = 'CANCELLED_BY_ADMIN';
  uploadState.uploadId = null;  // Forcer nouveau upload
  ```

### Dashboard

- [ ] **[FONC] App.tsx:84-96** - Parsing vitesse fragile
  - Option A: API renvoie `speed_bytes_per_sec: number`
  - Option B: Meilleure regex avec gestion erreur

---

## PRIORITE 2 - ROBUSTESSE [ROBU] (Important pour stabilite)

### Agent macOS

- [ ] **[ROBU] poller.py:14-53** - Deadlock poller
  ```python
  async def stop_workers_for_mountpoint(mountpoint: str):
      # Collecter workers a arreter SANS le lock
      async with _workers_lock:
          workers_to_stop = [
              (job_id, worker) for job_id, worker in active_workers.items()
              if worker.source == mountpoint
          ]

      # Arreter HORS du lock (evite deadlock)
      for job_id, worker in workers_to_stop:
          await asyncio.wait_for(worker.stop(), timeout=5.0)
  ```

- [ ] **[ROBU] worker.py:905-973** - Race condition CancelledError
  ```python
  # Verifier cancelled_by_user AVANT de decider du statut final
  if self.cancelled_by_user:
      await self._report_status("CANCELLED", ...)
  else:
      await self._report_status("FAILED", ...)
  ```

- [ ] **[ROBU] api_client.py** - Circuit breaker API
  ```python
  _consecutive_failures = 0
  _circuit_open_until = 0

  def get_state_from_api():
      global _consecutive_failures, _circuit_open_until
      if time.time() < _circuit_open_until:
          return None  # Circuit ouvert

      try:
          response = requests.get(...)
          _consecutive_failures = 0
          return response.json()
      except:
          _consecutive_failures += 1
          if _consecutive_failures >= 5:
              _circuit_open_until = time.time() + 30
          raise
  ```

- [ ] **[ROBU] worker.py:663-689** - Fuite memoire manifeste
  ```python
  # Apres enregistrement (ligne ~1030)
  self.manifest = None
  self.files_to_transfer = None
  ```

### API Server

- [ ] **[ROBU] state.py:407-441** - Validation JSON
  - Ajouter schema Pydantic pour valider state avant ecriture

- [ ] **[ROBU] upload.py:606-638** - Race condition chunks
  ```python
  # Lock global par (agent_id, card_signature)
  card_lock_key = f"{upload_id}_{card_signature}"
  ```

- [ ] **[ROBU] state.py:47-50** - PWA_JOB_TIMEOUT incoherent
  ```python
  # Augmenter timeout ou reduire intervalle check
  PWA_JOB_TIMEOUT = 90  # Au lieu de 30
  ```

### PWA

- [ ] **[ROBU] config.js:101, hash.js:58** - Race condition xxhash
  ```javascript
  // Verifier dans chaque fonction
  if (!xxhashInstance || typeof xxhashInstance.create64 !== 'function') {
      await initXXHash();  // Re-init si necessaire
  }
  ```

- [ ] **[ROBU] commands.js:356** - Heartbeat URL relative
  ```javascript
  // AVANT
  const heartbeatUrl = '/api/pwa/heartbeat';
  // APRES
  const heartbeatUrl = `${config.serverUrl}/api/pwa/heartbeat`;
  ```

### Dashboard

- [ ] **[ROBU] hooks/useApi.ts:107** - Erreurs silencieuses
  ```typescript
  catch (error) {
      console.error('Erreur stats:', error);  // Au minimum
  }
  ```

---

## PRIORITE 3 - QUALITE CODE [QUAL] (Amelioration continue)

### Duplication

- [ ] **[QUAL] Dashboard** - Creer utils/agent.ts
  ```typescript
  // src/utils/agent.ts
  export function cleanAgentName(raw: string): string {
    if (!raw) return 'Inconnu';
    return raw.replace(/-[a-fA-F0-9]{4,6}$/, '').trim() || 'Inconnu';
  }

  export function isWebAgent(job: Job): boolean {
    return job.source === 'Agent Web' || job.drive_mountpoint === 'Agent Web';
  }
  ```

- [ ] Mettre a jour les 5 fichiers qui utilisent cleanAgentName

### Types TypeScript

- [ ] **[QUAL] AdminPanel.tsx:40** - Typer blockedDevices
  ```typescript
  const [blockedDevices, setBlockedDevices] = useState<BlockedDevice[]>([]);
  ```

- [ ] **[QUAL] services/api.ts:314** - Typer return getBlockedDevices

### Code Mort

- [ ] **[QUAL] API** - Supprimer card_registry.py
- [ ] **[QUAL] Agent poller.py:56** - Supprimer `_processing_jobs`
- [ ] **[QUAL] Agent worker.py:1039-1046** - Supprimer code DEPRECATED

### Logs

- [ ] **[QUAL] PWA** - Ajouter flag debug pour console.log

---

## PRIORITE 4 - SECURITE [SECU] (Avant production publique)

**Note:** Ces corrections sont **acceptees** pour le beta testing en environnement controle.
A corriger AVANT deploiement en production publique.

### XSS et Injection

- [ ] **[SECU] PWA ui.js:209** - Remplacer innerHTML par escapeHtml()

- [ ] **[SECU] PWA index.html** - Ajouter Content Security Policy

- [ ] **[SECU] API upload.py:586-591** - Renforcer protection path traversal

### Tokens et Authentication

- [ ] **[SECU] Dashboard useSSE.ts:120** - Ne plus passer token en URL

- [ ] **[SECU] Dashboard api.ts:18** - Migrer localStorage vers sessionStorage

- [ ] **[SECU] PWA config.js:154** - Meme correction que Dashboard

- [ ] **[SECU] API auth.py** - Hasher les tokens (bcrypt)

### Fingerprint

- [ ] **[SECU] PWA device.js:49-75** - Fingerprint plus robuste

- [ ] **[SECU] PWA commands.js:351** - Device ID dans body, pas header

---

## PRIORITE 5 - TESTS (Long terme)

### Backend (pytest)

- [ ] Tests auth.py
- [ ] Tests upload.py
- [ ] Tests jobs_verify.py
- [ ] Tests state.py

### Frontend (vitest)

- [ ] Tests services/api.ts
- [ ] Tests hooks/useSSE.ts
- [ ] Tests components/JobCard.tsx

---

## CHECKLIST BETA

### Fonctionnel (P1)
- [ ] Perte MHL corrigee
- [ ] Workers zombies nettoyes
- [ ] Hash NFD/NFC correct
- [ ] Etat upload apres cancel coherent

### Robustesse (P2)
- [ ] Pas de deadlock poller
- [ ] Circuit breaker API actif
- [ ] Race conditions corrigees

---

## CHECKLIST PRE-PRODUCTION (apres beta)

### Securite (P4)
- [ ] Tous les innerHTML echappes
- [ ] CSP active
- [ ] Path traversal impossible
- [ ] Tokens non visibles dans URL
- [ ] localStorage remplace par sessionStorage

---

## HISTORIQUE

| Date | Version | Actions |
|------|---------|---------|
| 2025-12-09 | v12.3.4 | Corrections hash leading zeros, NFD/NFC fallback |
| 2025-12-09 | - | Creation TODO v12.4 avec classification [FONC]/[ROBU]/[SECU]/[QUAL] |

---

*Document genere le 2025-12-09*
*Classification: [FONC] Fonctionnel / [ROBU] Robustesse / [SECU] Securite / [QUAL] Qualite*
