# Vérification des problèmes identifiés - Audit B2 Prep

**Date:** 15 Décembre 2025
**Objectif:** Vérifier chaque problème identifié dans le code source réel

---

## PROBLÈMES CONFIRMÉS (Vérifié dans le code)

### P0-1: Endpoint `/debug/reset` exposé
- **Fichier:** `api_v3.py`
- **Lignes:** 1764-1843
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```python
@router.post("/debug/reset")
async def debug_reset_database():
    """
    [DEV ONLY] Réinitialise complètement les bases de données B2.
    TODO: REMOVE FOR PRODUCTION
    """
```
- **Risque:** L'endpoint est accessible sans authentification et peut supprimer toutes les données.

---

### P0-2: AUTH_ENABLED = false
- **Fichier:** `services/api.ts`
- **Ligne:** 12
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```typescript
// Mode sans authentification (prototype)
const AUTH_ENABLED = false;
```
- **Risque:** Aucune authentification requise pour accéder au dashboard.

---

### P0-3: resetDatabase() exposé dans le frontend
- **Fichier:** `services/api.ts`
- **Lignes:** 741-742
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```typescript
export const resetDatabase = (): Promise<ResetResult> =>
  apiFetch('/debug/reset', { method: 'POST' });
```
- **Risque:** La fonction est exportée et utilisable depuis le dashboard.

---

### P1-1: CORS wildcard
- **Fichier:** `main.py`
- **Lignes:** 90-96
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```
- **Risque:** Permet à n'importe quel site d'appeler l'API.

---

### P1-2: SIGSTOP/SIGCONT non portable
- **Fichier:** `worker.py`
- **Lignes:** 1228-1234
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```python
if command == "PAUSE" and not is_paused:
    logger.info(f"PAUSE reçu - SIGSTOP envoyé à FFmpeg (pid={process.pid})")
    process.send_signal(signal.SIGSTOP)  # N'existe pas sur Windows
```
- **Risque:** Le code crashera sur Windows avec AttributeError.

---

### P1-3: Device QSV hardcodé
- **Fichier:** `worker.py`
- **Ligne:** 909
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```python
qsv_device = "/dev/dri/renderD128"
```
- **Risque:** Si le serveur a plusieurs GPU ou une numérotation différente, le code échouera.

---

### P1-4: Timeout 2h (7200s) hardcodé
- **Fichier:** `worker.py`
- **Ligne:** 1259
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```python
if not is_paused and (now - start_time) > 7200:
    stop_reader.set()
    process.kill()
```
- **Risque:** Les fichiers très longs (>2h de traitement) seront interrompus.

---

### P1-5: process.wait() manquant après kill() dans le timeout
- **Fichier:** `worker.py`
- **Lignes:** 1259-1264
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```python
if not is_paused and (now - start_time) > 7200:
    stop_reader.set()
    process.kill()  # Pas de process.wait() après !
    _current_ffmpeg_process = None
    unregister_progress(rush_id)
    return False, "Timeout FFmpeg (2h)", None
```
- **Note:** Le cas KILL user (lignes 1240-1244) est CORRECT car il fait `process.terminate()` puis `process.wait(timeout=5)` puis `process.kill()`.
- **Risque:** Processus FFmpeg zombie possible après timeout.

---

### P1-6: API_BASE hardcodé
- **Fichier:** `services/api.ts`
- **Ligne:** 8
- **Statut:** ✅ CONFIRMÉ
- **Code réel:**
```typescript
const API_BASE = '/api';
```
- **Risque mineur:** Impossible de changer l'URL API sans recompiler.

---

### P2-1: TasksList.tsx code mort
- **Fichier:** `components/TasksList.tsx`
- **Statut:** ✅ CONFIRMÉ
- **Preuve:** Recherche `import.*TasksList` dans tout `/prep/dash/src` = **0 résultats**
- **Code réel (ligne 1):**
```typescript
// Liste des tâches groupées par section (composant legacy, remplacé par SmartSorter)
```
- **Risque:** Code mort qui pollue la codebase.

---

## PROBLÈMES NUANCÉS (Partiellement vrais)

### Race condition sur variables globales FFmpeg
- **Fichier:** `worker.py`
- **Lignes:** 98-101
- **Statut:** ⚠️ NUANCÉ
- **Code réel:**
```python
_current_ffmpeg_process: Optional[subprocess.Popen] = None
_current_output_path: Optional[str] = None
_current_task_id: Optional[str] = None
_task_killed: bool = False
```
- **Analyse:**
  - Ces variables ne sont PAS protégées par un lock
  - MAIS `MAX_CONCURRENT = 1` par défaut (ligne 363)
  - Le commentaire ligne 137 montre que le problème est connu et anticipé
  - En pratique, un seul thread accède à ces variables
- **Verdict:** Problème THÉORIQUE, pas de risque réel avec la configuration par défaut.

---

### Cache config non thread-safe (worker-meta)
- **Fichier:** `worker_meta.py`
- **Lignes:** 154-177
- **Statut:** ⚠️ NUANCÉ
- **Code réel:**
```python
_config_cache: Optional[Dict] = None

def load_config(force_reload: bool = False) -> Dict:
    global _config_cache
    if _config_cache is not None and not force_reload:
        return _config_cache
```
- **Analyse:**
  - Le cache est chargé UNE FOIS au démarrage
  - Les accès concurrents seraient un problème seulement si `force_reload=True` est appelé en parallèle
  - En pratique, ce cas ne se produit jamais
- **Verdict:** Problème THÉORIQUE, pas de risque réel en usage normal.

---

## PROBLÈMES NON CONFIRMÉS (FAUX POSITIFS)

### CONFIG_PATH_LOCAL Mac dans worker_meta.py
- **Statut:** ❌ NON CONFIRMÉ - Le problème a été CORRIGÉ
- **Preuve:** Ligne 44 de worker_meta.py:
```python
# NOTE: Le chemin Mac (/Volumes/...) a été supprimé - Ref: AUDIT_B2_HARDCODED_2025-12-11.md
CONFIG_PATH = os.environ.get("CONFIG_DIR", "/app/config") + "/file_categories.yaml"
```
- **Verdict:** Ce problème identifié dans l'audit du 11/12 a été corrigé depuis.

---

## RÉSUMÉ DES VÉRIFICATIONS

| Problème | Statut | Sévérité réelle |
|----------|--------|-----------------|
| /debug/reset exposé | ✅ CONFIRMÉ | **CRITIQUE** |
| AUTH_ENABLED = false | ✅ CONFIRMÉ | **CRITIQUE** |
| resetDatabase() exposé | ✅ CONFIRMÉ | **CRITIQUE** |
| CORS wildcard | ✅ CONFIRMÉ | MOYENNE |
| SIGSTOP non portable | ✅ CONFIRMÉ | HAUTE (Windows) |
| Device QSV hardcodé | ✅ CONFIRMÉ | HAUTE (migration) |
| Timeout 7200 hardcodé | ✅ CONFIRMÉ | MOYENNE |
| process.wait() manquant | ✅ CONFIRMÉ | BASSE |
| API_BASE hardcodé | ✅ CONFIRMÉ | BASSE |
| TasksList.tsx code mort | ✅ CONFIRMÉ | BASSE |
| Race condition variables | ⚠️ NUANCÉ | Théorique (MAX_CONCURRENT=1) |
| Cache non thread-safe | ⚠️ NUANCÉ | Théorique |
| CONFIG_PATH_LOCAL Mac | ❌ FAUX | Déjà corrigé |

---

## CORRECTIONS PRIORITAIRES RÉELLES

### Critiques (à faire immédiatement)
1. Supprimer ou protéger `/debug/reset` → 5 min
2. Activer AUTH_ENABLED = true → 5 min
3. Supprimer resetDatabase() du frontend → 5 min

### Hautes (à faire avant déploiement)
4. Ajouter vérification plateforme pour SIGSTOP → 10 min
5. Externaliser device QSV → 10 min
6. Paramétrer timeout FFmpeg → 10 min

### Moyennes (améliorations)
7. Configurer CORS restrictif → 10 min
8. Ajouter process.wait() après kill timeout → 5 min
9. Supprimer TasksList.tsx → 2 min

**Effort total réel: ~1 heure**

---

*Vérification effectuée le 15 décembre 2025*
