# Audit B2 Prep - Corrections v3.3.0

**Date:** 2025-12-31
**Version:** v3.3.0
**Auditeur:** Claude Code (Deep Analysis)

---

## Contexte

Suite a un audit complet du code B2 Prep via `/deep-analysis`, 11 corrections ont ete identifiees et implementees, classees par priorite (P0 = critique, P1 = majeur, P2 = mineur).

---

## Resume des corrections

| # | Priorite | Fichier | Correction |
|---|----------|---------|------------|
| 1 | P0 | worker.py | Fermeture pipe stderr dans exception handlers |
| 2 | P0 | worker.py | `_safe_int()` pour variables d'environnement int |
| 3 | P0 | worker_meta.py | `_safe_int()` pour variables d'environnement int |
| 4 | P1 | worker_meta.py | `_run_ffprobe_with_retry()` - retry avec timeout double |
| 5 | P1 | App.tsx | `.catch()` sur fetchTasks/fetchStats dans Promise.all |
| 6 | P1 | api.ts | AbortController avec timeout 15s |
| 7 | P1 | TaskCard.tsx | Flag `isMounted` dans useEffect |
| 8 | P1 | ToastContext.tsx | useRef + cleanup pour timeouts |
| 9 | P2 | api_v3.py | Validation status (deja present - faux positif) |
| 10 | P2 | worker.py + worker_meta.py | Whitelist LOG_LEVEL |
| 11 | P2 | TaskCard.tsx | aria-labels sur boutons principaux |

---

## Corrections detaillees

### P0-1: Pipe stderr non ferme (worker.py)

**Probleme:** En cas d'exception pendant le transcodage FFmpeg, le pipe stderr n'etait pas ferme, causant des processus zombies.

**Solution:** Ajout de `stderr.close()` dans tous les handlers d'exception.

**Fichier:** `worker/src/worker.py` (lignes ~1430-1454)

```python
# v3.3.2: Fermer stderr pour debloquer le reader thread
if process and process.stderr:
    try:
        process.stderr.close()
    except Exception:
        pass
```

---

### P0-2: Env int non valide (worker.py)

**Probleme:** Les variables d'environnement POLL_INTERVAL, MAX_CONCURRENT, FFMPEG_TIMEOUT, WORKER_ID utilisaient `int()` sans validation, pouvant crasher au demarrage.

**Solution:** Fonction `_safe_int()` avec fallback securise.

**Fichier:** `worker/src/worker.py` (lignes 362-374)

```python
def _safe_int(env_var: str, default: int) -> int:
    """Parse int depuis env var avec fallback securise (v3.3.2)."""
    try:
        return int(os.environ.get(env_var, str(default)))
    except (ValueError, TypeError):
        logging.warning(f"Invalid {env_var} value, using default: {default}")
        return default

POLL_INTERVAL = _safe_int("POLL_INTERVAL", 5)
MAX_CONCURRENT = _safe_int("MAX_CONCURRENT", 1)
FFMPEG_TIMEOUT = _safe_int("FFMPEG_TIMEOUT", _ffmpeg_timeout_default)
WORKER_ID = _safe_int("WORKER_ID", 1)
```

---

### P0-3: Env int non valide (worker_meta.py)

**Probleme:** Meme probleme que P0-2 pour worker_meta.py.

**Solution:** Meme pattern `_safe_int()`.

**Fichier:** `worker-meta/src/worker_meta.py` (lignes 37-63)

```python
POLL_INTERVAL = _safe_int("POLL_INTERVAL", 5)
MAX_CONCURRENT = _safe_int("MAX_CONCURRENT", 4)
FFPROBE_TIMEOUT = _safe_int("FFPROBE_TIMEOUT", 120)
WORKER_META_ID = _safe_int("WORKER_META_ID", 1)
```

---

### P1-4: FFprobe no retry (worker_meta.py)

**Probleme:** FFprobe pouvait timeout sur gros fichiers (25+ GB) sans retry, causant des echecs de scan.

**Solution:** Fonction `_run_ffprobe_with_retry()` avec 2 tentatives et timeout double au retry.

**Fichier:** `worker-meta/src/worker_meta.py` (lignes 384-451)

```python
def _run_ffprobe_with_retry(
    file_path: str,
    timeout: int = 30,
    max_attempts: int = 2
) -> Optional[Dict[str, Any]]:
    """
    Execute FFprobe avec retry et timeout double en cas d'echec (v2.0.1).
    """
    current_timeout = timeout
    for attempt in range(1, max_attempts + 1):
        try:
            result = subprocess.run(cmd, timeout=current_timeout, ...)
            if result.returncode == 0:
                return json.loads(result.stdout)
        except subprocess.TimeoutExpired:
            current_timeout *= 2  # Double le timeout pour le retry
    return None
```

---

### P1-5: fetchTasks/Stats no catch (App.tsx)

**Probleme:** Dans Promise.all, fetchTasks() et fetchStats() n'avaient pas de `.catch()`, causant l'echec total si un seul echouait.

**Solution:** Ajout de `.catch()` avec valeurs par defaut.

**Fichier:** `dash/src/App.tsx` (lignes 102-110)

```typescript
const [tasksData, statsData, ...] = await Promise.all([
  fetchTasks().catch(() => ({ tasks: [] })),
  fetchStats().catch(() => defaultStats),
  // ...
]);
```

---

### P1-6: Timeout fetch (api.ts)

**Probleme:** Les requetes fetch n'avaient pas de timeout, pouvant bloquer indefiniment.

**Solution:** AbortController avec timeout configurable (defaut 15s).

**Fichier:** `dash/src/services/api.ts` (lignes 107-144)

```typescript
const DEFAULT_TIMEOUT = 15000;

async function apiFetch<T>(endpoint: string, options?: RequestInit & { timeout?: number }) {
  const controller = new AbortController();
  const timeout = options?.timeout ?? DEFAULT_TIMEOUT;
  const timeoutId = setTimeout(() => controller.abort(), timeout);

  try {
    response = await fetch(url, { ...options, signal: controller.signal });
  } catch (error) {
    if (error.name === 'AbortError') {
      throw new ApiError(`Timeout apres ${timeout / 1000}s`, 408);
    }
  } finally {
    clearTimeout(timeoutId);
  }
}
```

---

### P1-7: Memory leak useEffect (TaskCard.tsx)

**Probleme:** Le useEffect de chargement des fichiers pouvait appeler setState sur un composant demonte.

**Solution:** Flag `isMounted` avec cleanup dans le return du useEffect.

**Fichier:** `dash/src/components/TaskCard.tsx` (lignes 57-113)

```typescript
useEffect(() => {
  let isMounted = true;

  // ... async operations ...
  .then(([filesResult, proxiesResult]) => {
    if (!isMounted) return;
    setFiles(rushFiles);
  })
  .finally(() => {
    if (isMounted) setFilesLoading(false);
  });

  return () => { isMounted = false; };
}, [expanded, task.id, files.length, filesLoading]);
```

---

### P1-8: Memory leak Toast (ToastContext.tsx)

**Probleme:** Les timeouts des toasts n'etaient pas nettoyes au demontage du provider.

**Solution:** useRef pour stocker les timeout IDs + cleanup dans useEffect.

**Fichier:** `dash/src/contexts/ToastContext.tsx` (lignes 51-80)

```typescript
const timeoutRefs = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());

const removeToast = useCallback((id: string) => {
  setToasts((prev) => prev.filter((t) => t.id !== id));
  const timeoutId = timeoutRefs.current.get(id);
  if (timeoutId) {
    clearTimeout(timeoutId);
    timeoutRefs.current.delete(id);
  }
}, []);

useEffect(() => {
  return () => {
    timeoutRefs.current.forEach((timeoutId) => clearTimeout(timeoutId));
    timeoutRefs.current.clear();
  };
}, []);
```

---

### P2-9: Validation API status (api_v3.py)

**Statut:** Faux positif - la validation existe deja.

L'endpoint `/api/tasks` valide le parametre status via `TaskStatus(status)` avec try/except qui leve HTTPException(400) si invalide.

---

### P2-10: LOG_LEVEL validation (worker.py + worker_meta.py)

**Probleme:** LOG_LEVEL acceptait n'importe quelle valeur sans validation.

**Solution:** Whitelist avec fallback sur "INFO".

**Fichiers:** `worker/src/worker.py` et `worker-meta/src/worker_meta.py`

```python
_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
if _log_level not in _VALID_LOG_LEVELS:
    _log_level = "INFO"  # Fallback securise
```

---

### P2-11: Accessibilite React (TaskCard.tsx)

**Probleme:** Les boutons d'action n'avaient pas d'aria-labels pour les lecteurs d'ecran.

**Solution:** Ajout d'aria-label sur les boutons principaux + aria-hidden sur les icones decoratives.

**Fichier:** `dash/src/components/TaskCard.tsx` (lignes 195-244)

```tsx
<button
  aria-label={`Traiter la tache ${task.source_folder}`}
>
  <Play className="w-3 h-3" aria-hidden="true" />
  Traiter
</button>
```

---

## Tests effectues

- [x] Syntaxe Python (py_compile) sur worker.py et worker_meta.py
- [x] Rebuild Docker containers (prep-worker-1, prep-worker-meta-1, prep-dash)
- [x] Restart containers et verification logs demarrage
- [x] Verification absence d'erreurs dans les logs

---

## Impact

### Robustesse amelioree

- Plus de processus zombies FFmpeg (P0-1)
- Demarrage garanti meme avec variables d'environnement invalides (P0-2, P0-3)
- FFprobe plus resilient sur gros fichiers (P1-4)

### Stabilite frontend

- Dashboard ne crash plus sur erreur reseau temporaire (P1-5)
- Timeout evite les requetes bloquees indefiniment (P1-6)
- Pas de memory leaks sur navigation rapide (P1-7, P1-8)

### Accessibilite

- Boutons accessibles aux lecteurs d'ecran (P2-11)

---

## Fichiers modifies

| Fichier | Lignes modifiees |
|---------|-----------------|
| worker/src/worker.py | +50 (v3.3.2) |
| worker-meta/src/worker_meta.py | +80 (v2.0.1) |
| dash/src/App.tsx | +8 (v1.1.0) |
| dash/src/services/api.ts | +20 (v1.1.0) |
| dash/src/components/TaskCard.tsx | +25 (v1.1.0) |
| dash/src/contexts/ToastContext.tsx | +20 (v1.1.0) |
