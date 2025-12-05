# Plan de Corrections P0 - v11.5.3
## Fixes Critiques Post-Audit v11.5.2

**Date:** 2025-12-04
**Version cible:** v11.5.3
**Effort total estimé:** 5 heures
**Priorité:** 🔴 Critique (P0)

---

## 📋 TABLE DES MATIÈRES

1. [Vue d'ensemble](#1-vue-densemble)
2. [Correction 1: API-02 - Device bloqué peut reprendre](#2-correction-1-api-02)
3. [Correction 2: INCOH-02 - Jobs PWA fantômes](#3-correction-2-incoh-02)
4. [Correction 3: PWA-02 - localStorage corrompu](#4-correction-3-pwa-02)
5. [Plan de tests](#5-plan-de-tests)
6. [Plan de déploiement](#6-plan-de-déploiement)

---

## 1. VUE D'ENSEMBLE

### 1.1 Contexte

Suite à l'audit complet v11.5.2, **3 problèmes critiques** ont été identifiés qui peuvent impacter la production :

| ID | Problème | Impact Production | Effort |
|----|----------|-------------------|--------|
| **API-02** | Device bloqué peut reprendre uploads | Contournement sécurité | 1h |
| **INCOH-02** | Jobs PWA restent RUNNING après timeout | Dashboard pollué, métriques fausses | 3h |
| **PWA-02** | localStorage plein crash PWA | PWA inutilisable | 1h |

### 1.2 Priorité d'Implémentation

**Ordre recommandé:**
1. **API-02** (plus simple, impact sécurité)
2. **PWA-02** (robustesse client)
3. **INCOH-02** (plus complexe, nécessite tests)

### 1.3 Compatibilité

✅ **Rétrocompatible** - Aucun breaking change
✅ **Déploiement indépendant** - Chaque fix peut être déployé séparément
✅ **Pas de migration données** - Aucune modification schéma

---

## 2. CORRECTION 1: API-02

### 2.1 Problème

**Titre:** Device bloqué peut reprendre un upload existant

**Description:**
```
Workflow actuel:
1. Admin bloque device (fingerprint "fp_xxx") via Dashboard
2. Device tente NOUVEAU upload → API bloque (403) ✅
3. Device tente REPRENDRE upload existant → API accepte ❌

Cause:
- /api/uploads/init vérifie is_device_blocked() ✅
- /api/uploads/{id}/resume NE vérifie PAS is_device_blocked() ❌
```

**Impact:**
- Sécurité: Device malveillant peut contourner le blocage
- Cohérence: Incohérent avec la logique de blocage

**Sévérité:** 🔴 Critique (P0)

### 2.2 Solution

**Fichier:** `/Volumes/O-GMIT_Server/api/src/routes/uploads.py`
**Fonction:** `pwa_resume_upload()` (ligne ~275)

#### Code à Ajouter

```python
@router.post("/{upload_id}/resume")
def pwa_resume_upload(upload_id: str, token_info: Dict = Depends(verify_token)):
    """Reprend un upload existant au lieu d'en créer un nouveau."""
    result = resume_upload(upload_id, token_info["name"])

    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=f"Upload {upload_id} introuvable")

    if result["status"] == "expired":
        raise HTTPException(status_code=410, detail=result.get("message", "Upload expiré"))

    # ============================================================
    # v11.5.3: CORRECTION API-02 - Vérifier device bloqué
    # ============================================================
    # Récupérer les infos de l'upload pour extraire client_id
    from upload import _load_uploads_state
    state = _load_uploads_state()
    upload_info = state["uploads"].get(upload_id)

    if upload_info and upload_info.get("client_id"):
        from blocked_devices import is_device_blocked
        is_blocked, block_info = is_device_blocked(
            device_id=upload_info["client_id"],
            local_ip=upload_info.get("local_ip")
        )

        if is_blocked:
            reason = block_info.get("reason", "Aucune raison fournie") if block_info else "Aucune raison fournie"
            blocked_by = block_info.get("blocked_by", "admin") if block_info else "admin"

            logger.warning(
                f"🚫 [SECURITY] Device bloqué tente reprise upload: "
                f"device={upload_info['client_id']}, upload={upload_id}, "
                f"blocked_by={blocked_by}, reason={reason}"
            )

            raise HTTPException(
                status_code=403,
                detail=f"Votre appareil a été bloqué par un administrateur. Raison: {reason}"
            )
    # ============================================================

    return result
```

### 2.3 Tests

#### Test Automatisé

```python
# tests/test_api_02_device_blocked_resume.py

import pytest
from fastapi.testclient import TestClient

def test_blocked_device_cannot_resume(client: TestClient, admin_token: str):
    """
    Test API-02: Un device bloqué ne peut pas reprendre un upload.

    Étapes:
    1. Device crée upload (avant blocage)
    2. Admin bloque device
    3. Device tente reprendre upload
    4. Vérifier 403 Forbidden
    """
    # 1. Créer upload avec device_id
    response = client.post(
        "/api/uploads/init",
        headers={"X-API-Token": admin_token},
        json={
            "project_name": "TEST",
            "cadreur": "REMI",
            "camera": "OsmoAction5",
            "shoot_date": "2025-12-04",
            "total_files": 1,
            "total_size": 1000,
            "client_id": "test_device_blocked",
            "files_manifest": [{"path": "test.mp4", "size": 1000, "xxhash64": "abc123"}],
            "signature": "test_sig"
        }
    )
    assert response.status_code == 200
    upload_id = response.json()["upload_id"]

    # 2. Bloquer le device
    response = client.post(
        "/api/admin/devices/block",
        headers={"X-API-Token": admin_token},
        json={
            "device_id": "test_device_blocked",
            "reason": "Test blocage"
        }
    )
    assert response.status_code == 200

    # 3. Tenter reprendre upload
    response = client.post(
        f"/api/uploads/{upload_id}/resume",
        headers={"X-API-Token": admin_token}
    )

    # 4. Vérifier blocage
    assert response.status_code == 403
    assert "bloqué" in response.json()["detail"].lower()
```

#### Test Manuel

```bash
# 1. Créer upload PWA
curl -X POST http://192.168.1.200:9000/api/uploads/init \
  -H "X-API-Token: beta_admin_..." \
  -H "Content-Type: application/json" \
  -d '{
    "project_name": "TEST_BLOCK",
    "cadreur": "TEST",
    "camera": "Test",
    "shoot_date": "2025-12-04",
    "total_files": 1,
    "total_size": 1000,
    "client_id": "test_fp_123",
    "files_manifest": [{"path": "test.mp4", "size": 1000, "xxhash64": "abc"}],
    "signature": "test"
  }'

# Réponse: {"upload_id": "upl_xxx", ...}

# 2. Bloquer device
curl -X POST http://192.168.1.200:9000/api/admin/devices/block \
  -H "X-API-Token: beta_admin_..." \
  -H "Content-Type: application/json" \
  -d '{
    "device_id": "test_fp_123",
    "reason": "Test blocage reprise"
  }'

# 3. Tenter reprendre (doit échouer)
curl -X POST http://192.168.1.200:9000/api/uploads/upl_xxx/resume \
  -H "X-API-Token: beta_admin_..."

# Résultat attendu: HTTP 403
# {"detail": "Votre appareil a été bloqué par un administrateur. Raison: Test blocage reprise"}
```

### 2.4 Déploiement

```bash
# 1. Éditer le fichier
vim /Volumes/O-GMIT_Server/api/src/routes/uploads.py

# 2. Redémarrer API
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server"

# 3. Vérifier logs
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 20"
```

**Durée estimée:** 1 heure (30 min code + 30 min tests)

---

## 3. CORRECTION 2: INCOH-02

### 3.1 Problème

**Titre:** Jobs PWA fantômes après timeout heartbeat

**Description:**
```
Scénario:
1. Utilisateur démarre upload PWA (job status = RUNNING)
2. Utilisateur ferme onglet/navigateur (crash, coupure réseau, etc.)
3. Heartbeat PWA s'arrête (plus de POST /api/pwa/heartbeat)
4. Job reste RUNNING indéfiniment ❌

Impact:
- Dashboard pollué par jobs "zombies"
- Métriques fausses (nb transferts actifs)
- Confusion utilisateurs/admins
```

**Comparaison Agent macOS:**
```
Agent macOS:
- Heartbeat toutes les 2s (POST /api/agent/drives)
- cleanup_inactive_agents() détecte timeout > 1h
- Jobs RUNNING → DISCONNECTED ✅

Agent PWA:
- Heartbeat toutes les 10s (POST /api/pwa/heartbeat)
- Aucun cleanup automatique ❌
```

**Sévérité:** 🔴 Critique (P0)

### 3.2 Solution

**Approche:** Background task qui scanne périodiquement les jobs PWA et détecte les timeouts.

**Fichier:** `/Volumes/O-GMIT_Server/api/src/state.py`

#### Code à Ajouter

```python
# À ajouter après les imports (ligne ~50)

# v11.5.3: Timeout pour considérer un job PWA comme "fantôme"
PWA_JOB_TIMEOUT = int(os.environ.get("PWA_JOB_TIMEOUT", "300"))  # 5 minutes par défaut


# À ajouter après _backup_loop() (ligne ~141)

def _cleanup_stale_pwa_jobs_loop():
    """
    v11.5.3: CORRECTION INCOH-02 - Nettoie jobs PWA abandonnés.

    Détecte les jobs PWA qui n'ont pas été mis à jour depuis PWA_JOB_TIMEOUT
    et les marque comme FAILED avec error_message explicite.

    Un job PWA est considéré "fantôme" si:
    - source == "Agent Web"
    - status == "RUNNING" ou "PAUSED"
    - updated_at > PWA_JOB_TIMEOUT secondes

    Boucle infinie qui s'exécute toutes les 60 secondes.
    """
    logger.info(f"⏰ Démarrage cleanup jobs PWA (timeout={PWA_JOB_TIMEOUT}s)")

    while True:
        time.sleep(60)  # Vérifier toutes les minutes

        try:
            current_time = time.time()
            jobs_cleaned = 0

            with STATE_LOCK:
                state = _load_state()

                for job in state["jobs"]:
                    # Filtrer uniquement jobs PWA en cours
                    if job.get("source") != "Agent Web":
                        continue

                    if job["status"] not in ["RUNNING", "PAUSED"]:
                        continue

                    # Vérifier timeout
                    last_update = job.get("updated_at", 0)
                    elapsed = current_time - last_update

                    if elapsed > PWA_JOB_TIMEOUT:
                        job_id = job["id"]
                        progress = job.get("progress", 0)
                        upload_id = job.get("upload_id", "N/A")

                        logger.warning(
                            f"🧹 [CLEANUP] Job PWA fantôme détecté: {job_id} "
                            f"(upload={upload_id}, progress={progress}%, "
                            f"last_update={elapsed:.0f}s ago)"
                        )

                        # Marquer comme FAILED
                        job["status"] = "FAILED"
                        job["error_message"] = (
                            f"Session PWA expirée (timeout heartbeat: {elapsed:.0f}s). "
                            f"L'onglet/navigateur a probablement été fermé pendant le transfert."
                        )
                        job["updated_at"] = current_time

                        # Ajouter entrée historique
                        add_history_entry(
                            job_id=job_id,
                            action="ERROR",
                            actor_type="system",
                            actor_name="cleanup_pwa_jobs",
                            details={
                                "reason": "pwa_timeout",
                                "timeout_seconds": elapsed,
                                "previous_status": "RUNNING" if job["status"] == "RUNNING" else "PAUSED",
                                "progress": progress
                            }
                        )

                        jobs_cleaned += 1

                if jobs_cleaned > 0:
                    _save_state(state)
                    logger.info(f"🧹 {jobs_cleaned} job(s) PWA fantôme(s) nettoyé(s)")

                    # Broadcast SSE pour chaque job nettoyé
                    for job in state["jobs"]:
                        if job.get("_just_cleaned"):
                            _broadcast_sse("JOB_UPDATED", {"job_id": job["id"]})
                            del job["_just_cleaned"]

        except Exception as e:
            logger.error(f"❌ Erreur cleanup jobs PWA: {e}", exc_info=True)


# Lancer le thread au démarrage (après backup_thread, ligne ~142)
# v11.5.3: Thread cleanup jobs PWA fantômes
_pwa_cleanup_thread = threading.Thread(target=_cleanup_stale_pwa_jobs_loop, daemon=True)
_pwa_cleanup_thread.start()
```

#### Configuration (optionnel)

Ajouter dans `/Volumes/O-GMIT_Server/.env` :

```bash
# v11.5.3: Timeout jobs PWA (en secondes)
# Après ce délai sans heartbeat, le job est marqué FAILED
PWA_JOB_TIMEOUT=300  # 5 minutes (défaut)
```

### 3.3 Tests

#### Test Automatisé

```python
# tests/test_incoh_02_pwa_stale_jobs.py

import pytest
import time
from unittest.mock import patch

def test_pwa_job_timeout_cleanup(monkeypatch):
    """
    Test INCOH-02: Jobs PWA fantômes sont nettoyés après timeout.

    Étapes:
    1. Créer job PWA RUNNING
    2. Simuler timeout (updated_at vieux)
    3. Déclencher cleanup
    4. Vérifier job → FAILED
    """
    from state import _cleanup_stale_pwa_jobs_loop, _load_state, STATE_LOCK, PWA_JOB_TIMEOUT

    # 1. Créer job PWA test
    with STATE_LOCK:
        state = _load_state()
        test_job = {
            "id": "job_test_stale",
            "source": "Agent Web",
            "status": "RUNNING",
            "progress": 45,
            "upload_id": "upl_test",
            "updated_at": time.time() - (PWA_JOB_TIMEOUT + 10),  # Expiré
            # ... autres champs
        }
        state["jobs"].append(test_job)
        _save_state(state)

    # 2. Simuler une itération du cleanup (sans sleep 60s)
    monkeypatch.setattr("time.sleep", lambda x: None)

    # Lancer une seule itération
    with patch("state._cleanup_stale_pwa_jobs_loop") as mock_cleanup:
        # Code de la fonction inline pour test unitaire
        current_time = time.time()
        with STATE_LOCK:
            state = _load_state()
            for job in state["jobs"]:
                if job["id"] == "job_test_stale":
                    assert job["status"] == "FAILED"
                    assert "Session PWA expirée" in job["error_message"]
```

#### Test Manuel

```bash
# 1. Créer job PWA test via Dashboard ou curl
# (Laisser tourner quelques secondes)

# 2. Forcer updated_at ancien dans tasks.json
ssh nas-ogmit "sudo /usr/local/bin/docker exec ogmit-api-server python3 -c \"
import json
import time
with open('/app/data/tasks.json', 'r') as f:
    data = json.load(f)
for job in data['jobs']:
    if job.get('source') == 'Agent Web' and job['status'] == 'RUNNING':
        job['updated_at'] = time.time() - 400  # 400s ago (> 300s timeout)
with open('/app/data/tasks.json', 'w') as f:
    json.dump(data, f, indent=2)
\""

# 3. Attendre 60s (prochain cycle cleanup)
sleep 60

# 4. Vérifier logs
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50 | grep CLEANUP"

# Résultat attendu:
# 🧹 [CLEANUP] Job PWA fantôme détecté: job_xxx
# 🧹 1 job(s) PWA fantôme(s) nettoyé(s)

# 5. Vérifier tasks.json
ssh nas-ogmit "cat /volume1/O-GMIT_Server/data/tasks.json" | jq '.jobs[] | select(.source=="Agent Web")'
# Vérifier status = "FAILED", error_message = "Session PWA expirée..."
```

### 3.4 Monitoring

Ajouter métriques dans logs pour suivre l'efficacité du cleanup :

```python
# Dans _cleanup_stale_pwa_jobs_loop(), à la fin de la boucle

if jobs_cleaned > 0:
    # Log structuré pour monitoring
    logger.info(
        f"🧹 [METRICS] PWA cleanup: "
        f"jobs_cleaned={jobs_cleaned}, "
        f"timeout={PWA_JOB_TIMEOUT}s"
    )
```

Dashboard Grafana (futur) pourrait tracker :
- Nombre de jobs PWA fantômes par jour
- Temps moyen avant timeout
- Distribution progress au moment du timeout

### 3.5 Déploiement

```bash
# 1. Éditer state.py
vim /Volumes/O-GMIT_Server/api/src/state.py

# 2. (Optionnel) Configurer timeout
vim /Volumes/O-GMIT_Server/.env
# Ajouter: PWA_JOB_TIMEOUT=300

# 3. Redémarrer API
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server"

# 4. Vérifier thread démarre
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50 | grep 'cleanup jobs PWA'"
# Résultat attendu: "⏰ Démarrage cleanup jobs PWA (timeout=300s)"
```

**Durée estimée:** 3 heures (1h code + 1h tests + 1h monitoring)

---

## 4. CORRECTION 3: PWA-02

### 4.1 Problème

**Titre:** localStorage corrompu ou plein crash PWA

**Description:**
```
Scénario 1 - localStorage plein:
1. Utilisateur a 5-10 MB données dans localStorage
2. PWA tente saveUploadState() → Exception QuotaExceededError
3. Exception non catchée → Script crash
4. PWA inutilisable ❌

Scénario 2 - localStorage corrompu:
1. Navigateur/OS crash pendant setItem()
2. Donnée partielle/corrompue dans localStorage
3. Prochain JSON.parse() → Exception SyntaxError
4. PWA inutilisable ❌

Scénario 3 - Navigation privée Safari:
1. localStorage désactivé en mode privé
2. setItem() → Exception SecurityError
3. PWA inutilisable ❌
```

**Impact:**
- Utilisateur ne peut plus uploader
- Pas de fallback gracieux
- Perte de confiance dans la PWA

**Sévérité:** 🔴 Critique (P0)

### 4.2 Solution

**Approche:** Try/catch avec fallback sessionStorage et mode dégradé.

**Fichier:** `/Volumes/O-GMIT_Server/pwa/js/upload.js`
**Fonction:** `saveUploadState()` (ligne ~293)

#### Code à Remplacer

```javascript
// AVANT v11.5.3 (fragile)
function saveUploadState() {
    localStorage.setItem('ogmitUploadState', JSON.stringify(uploadState));
}

function restoreUploadState() {
    const saved = localStorage.getItem('ogmitUploadState');
    if (saved) {
        Object.assign(uploadState, JSON.parse(saved));
    }
}
```

```javascript
// APRÈS v11.5.3 (robuste)

/**
 * v11.5.3: CORRECTION PWA-02 - Sauvegarde robuste avec fallbacks
 *
 * Stratégie de fallback:
 * 1. Tenter localStorage (persistant entre sessions)
 * 2. Si échec → tenter sessionStorage (valide jusqu'à fermeture onglet)
 * 3. Si échec → mode dégradé en RAM uniquement (perte si refresh)
 *
 * Gère les cas:
 * - QuotaExceededError (localStorage plein)
 * - SyntaxError (données corrompues)
 * - SecurityError (navigation privée Safari)
 * - DOMException (autre erreur navigateur)
 */
function saveUploadState() {
    const { uploadState } = OGMIT;

    // Clés de sauvegarde (préfixe pour éviter conflits)
    const STORAGE_KEY = 'ogmitUploadState';
    const stateJSON = JSON.stringify(uploadState);

    // Tentative 1: localStorage (préféré - persistant)
    try {
        localStorage.setItem(STORAGE_KEY, stateJSON);
        console.log('[PWA] État sauvegardé dans localStorage');
        return;
    } catch (e) {
        if (e.name === 'QuotaExceededError') {
            console.warn('[PWA] localStorage plein, tentative nettoyage...');

            // Essayer de libérer de l'espace
            try {
                // Supprimer anciennes clés O-GMIT obsolètes
                const keysToRemove = [];
                for (let i = 0; i < localStorage.length; i++) {
                    const key = localStorage.key(i);
                    if (key && key.startsWith('ogmit') && key !== STORAGE_KEY) {
                        keysToRemove.push(key);
                    }
                }
                keysToRemove.forEach(key => localStorage.removeItem(key));

                // Réessayer
                localStorage.setItem(STORAGE_KEY, stateJSON);
                console.log('[PWA] État sauvegardé dans localStorage (après nettoyage)');
                return;
            } catch (e2) {
                console.warn('[PWA] Impossible de libérer espace localStorage:', e2);
            }
        } else if (e.name === 'SecurityError') {
            console.warn('[PWA] localStorage bloqué (navigation privée?):', e.message);
        } else {
            console.warn('[PWA] Erreur inattendue localStorage:', e.name, e.message);
        }
    }

    // Tentative 2: sessionStorage (fallback - valide jusqu'à fermeture onglet)
    try {
        sessionStorage.setItem(STORAGE_KEY, stateJSON);
        console.warn('[PWA] ⚠️ État sauvegardé dans sessionStorage (mode dégradé - perdu si onglet fermé)');

        // Afficher warning utilisateur
        const statusDiv = document.getElementById('status');
        if (statusDiv && !statusDiv.querySelector('.storage-warning')) {
            const warning = document.createElement('div');
            warning.className = 'storage-warning';
            warning.style.cssText = 'background: #ff9800; color: white; padding: 8px; margin: 8px 0; border-radius: 4px; font-size: 0.9em;';
            warning.textContent = '⚠️ Stockage persistant indisponible. Votre progression sera perdue si vous fermez l\'onglet.';
            statusDiv.appendChild(warning);
        }
        return;
    } catch (e) {
        console.error('[PWA] sessionStorage aussi échoué:', e);
    }

    // Tentative 3: RAM uniquement (mode dégradé maximal)
    console.error(
        '[PWA] ❌ Impossible de sauvegarder état (localStorage et sessionStorage échoués). ' +
        'Mode RAM uniquement - progression perdue si refresh.'
    );

    // Afficher erreur critique utilisateur
    const statusDiv = document.getElementById('status');
    if (statusDiv) {
        statusDiv.innerHTML = `
            <div style="background: #d32f2f; color: white; padding: 12px; margin: 8px 0; border-radius: 4px;">
                <strong>⚠️ ATTENTION</strong><br>
                Impossible de sauvegarder votre progression.<br>
                Ne fermez/rechargez PAS cette page, vous perdriez tout.
            </div>
        `;
    }
}


/**
 * v11.5.3: Restauration robuste avec gestion erreurs
 */
function restoreUploadState() {
    const STORAGE_KEY = 'ogmitUploadState';

    // Tentative 1: localStorage
    try {
        const saved = localStorage.getItem(STORAGE_KEY);
        if (saved) {
            const parsed = JSON.parse(saved);
            Object.assign(OGMIT.uploadState, parsed);
            console.log('[PWA] État restauré depuis localStorage');
            return true;
        }
    } catch (e) {
        if (e.name === 'SyntaxError') {
            console.error('[PWA] localStorage corrompu, suppression...', e);
            try {
                localStorage.removeItem(STORAGE_KEY);
            } catch (e2) {
                console.error('[PWA] Impossible de supprimer état corrompu:', e2);
            }
        } else {
            console.warn('[PWA] Erreur lecture localStorage:', e);
        }
    }

    // Tentative 2: sessionStorage
    try {
        const saved = sessionStorage.getItem(STORAGE_KEY);
        if (saved) {
            const parsed = JSON.parse(saved);
            Object.assign(OGMIT.uploadState, parsed);
            console.log('[PWA] État restauré depuis sessionStorage');
            return true;
        }
    } catch (e) {
        console.warn('[PWA] Erreur lecture sessionStorage:', e);
    }

    // Aucune sauvegarde trouvée
    console.log('[PWA] Aucun état sauvegardé trouvé (nouveau démarrage)');
    return false;
}


// Exporter les nouvelles fonctions
Object.assign(window.OGMIT, {
    saveUploadState,
    restoreUploadState
});
```

### 4.3 Tests

#### Test Automatisé (Jest/Playwright)

```javascript
// tests/pwa/test_pwa_02_storage_fallback.spec.js

const { test, expect } = require('@playwright/test');

test.describe('PWA-02: Storage robustesse', () => {

    test('localStorage plein → fallback sessionStorage', async ({ page, context }) => {
        // 1. Remplir localStorage (quota ~5-10MB selon navigateur)
        await page.goto('http://192.168.1.200:8080');

        await page.evaluate(() => {
            // Remplir localStorage jusqu'à QuotaExceededError
            const filler = 'x'.repeat(1024 * 1024); // 1MB chunks
            let i = 0;
            try {
                while (i < 20) {
                    localStorage.setItem(`filler_${i}`, filler);
                    i++;
                }
            } catch (e) {
                console.log('localStorage plein à', i, 'MB');
            }
        });

        // 2. Tenter saveUploadState()
        await page.evaluate(() => {
            OGMIT.uploadState.uploadId = 'test_123';
            OGMIT.uploadState.progress = 50;
            OGMIT.saveUploadState();
        });

        // 3. Vérifier fallback sessionStorage
        const sessionData = await page.evaluate(() => {
            return sessionStorage.getItem('ogmitUploadState');
        });

        expect(sessionData).toBeTruthy();
        const parsed = JSON.parse(sessionData);
        expect(parsed.uploadId).toBe('test_123');

        // 4. Vérifier warning affiché
        const warning = await page.locator('.storage-warning').textContent();
        expect(warning).toContain('stockage persistant indisponible');
    });


    test('localStorage corrompu → suppression et continue', async ({ page }) => {
        await page.goto('http://192.168.1.200:8080');

        // 1. Injecter donnée corrompue
        await page.evaluate(() => {
            localStorage.setItem('ogmitUploadState', '{invalid json');
        });

        // 2. Tenter restaurer (ne doit pas crasher)
        const restored = await page.evaluate(() => {
            return OGMIT.restoreUploadState();
        });

        expect(restored).toBe(false);

        // 3. Vérifier donnée corrompue supprimée
        const corrupt = await page.evaluate(() => {
            return localStorage.getItem('ogmitUploadState');
        });

        expect(corrupt).toBeNull();
    });


    test('Navigation privée Safari → mode dégradé', async ({ browser }) => {
        // Simuler mode privé (context incognito)
        const context = await browser.newContext({ incognito: true });
        const page = await context.newPage();

        await page.goto('http://192.168.1.200:8080');

        // Tenter saveUploadState (doit fallback sessionStorage)
        await page.evaluate(() => {
            OGMIT.uploadState.uploadId = 'test_private';
            OGMIT.saveUploadState();
        });

        // Vérifier console logs
        const logs = [];
        page.on('console', msg => logs.push(msg.text()));

        expect(logs.some(log => log.includes('sessionStorage'))).toBe(true);

        await context.close();
    });
});
```

#### Test Manuel

```javascript
// Ouvrir Console Développeur du navigateur

// Test 1: localStorage plein
(() => {
    // Remplir localStorage
    const filler = 'x'.repeat(1024 * 1024);
    for (let i = 0; i < 15; i++) {
        try {
            localStorage.setItem(`test_filler_${i}`, filler);
        } catch (e) {
            console.log('localStorage plein');
            break;
        }
    }

    // Tenter saveUploadState
    OGMIT.uploadState.test = 'quota_test';
    OGMIT.saveUploadState();

    // Vérifier fallback
    console.log('sessionStorage:', sessionStorage.getItem('ogmitUploadState'));
})();

// Test 2: localStorage corrompu
(() => {
    localStorage.setItem('ogmitUploadState', '{corrupt json');
    OGMIT.restoreUploadState();
    // Ne doit pas crasher, doit logger erreur
})();

// Test 3: Désactiver localStorage (DevTools)
// Chrome: F12 → Application → Storage → Local Storage → Right-click → Clear
// Puis tenter saveUploadState() → doit fallback sessionStorage
```

### 4.4 Déploiement

```bash
# 1. Éditer upload.js
vim /Volumes/O-GMIT_Server/pwa/js/upload.js

# 2. Redémarrer PWA server (nginx cache)
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-pwa-server"

# 3. Tester dans navigateur (Ctrl+Shift+R pour hard refresh)
# Ouvrir http://192.168.1.200:8080
# Console → vérifier nouvelles fonctions disponibles:
# > typeof OGMIT.saveUploadState
# > "function"
```

**Durée estimée:** 1 heure (30 min code + 30 min tests)

---

## 5. PLAN DE TESTS

### 5.1 Tests Unitaires

```bash
# Lancer tests automatisés
cd /Users/example/Documents/O-GMIT_Master/server/api
pytest tests/test_api_02_device_blocked_resume.py -v
pytest tests/test_incoh_02_pwa_stale_jobs.py -v

cd /Users/example/Documents/O-GMIT_Master/server/pwa
npm test -- test_pwa_02_storage_fallback.spec.js
```

### 5.2 Tests d'Intégration

#### Scénario 1: Blocage device (API-02)

```
1. Créer upload PWA avec device "test_blocked"
2. Admin bloque device via Dashboard
3. Device tente reprendre upload
4. ✅ Vérifier: 403 Forbidden
5. ✅ Vérifier: Log sécurité dans api.log
```

#### Scénario 2: Job fantôme (INCOH-02)

```
1. Démarrer upload PWA
2. Fermer onglet brutalement (kill process)
3. Attendre 6 minutes
4. ✅ Vérifier: Job status = FAILED
5. ✅ Vérifier: error_message = "Session PWA expirée"
6. ✅ Vérifier: Entrée history "ERROR" par "system"
```

#### Scénario 3: Storage fallback (PWA-02)

```
1. Remplir localStorage navigateur
2. Démarrer upload PWA
3. ✅ Vérifier: Warning sessionStorage affiché
4. ✅ Vérifier: Upload continue normalement
5. Refresh page (F5)
6. ⚠️ Vérifier: Progression perdue (attendu en mode dégradé)
```

### 5.3 Tests de Régression

Vérifier que les corrections n'ont pas cassé les fonctionnalités existantes :

```
✅ Upload PWA normal (new card)
✅ Upload PWA RESUMABLE (après FAILED)
✅ Upload PWA REPAIR (après CORRUPTED)
✅ Commandes Dashboard (PAUSE/RESUME/CANCEL)
✅ Agent macOS (claim job, rsync, verify)
✅ Blocage device sur /init (existant v11.5.2)
```

### 5.4 Tests de Performance

```bash
# Vérifier que le thread cleanup n'impacte pas les performances

# 1. Créer 100 jobs PWA fictifs (mix RUNNING/FAILED/VERIFIED_OK)
python3 scripts/generate_test_jobs.py --count 100 --source pwa

# 2. Monitorer CPU API pendant 5 minutes
ssh nas-ogmit "docker stats ogmit-api-server --no-stream"

# 3. Vérifier logs cleanup
ssh nas-ogmit "docker logs ogmit-api-server | grep CLEANUP | tail -20"

# Résultat attendu:
# - CPU < 5% (thread cleanup négligeable)
# - Cleanup détecte jobs fantômes correctement
# - Pas de faux positifs (jobs actifs marqués FAILED)
```

---

## 6. PLAN DE DÉPLOIEMENT

### 6.1 Ordre de Déploiement

**Recommandation:** Déployer les 3 fixes en une seule fois (v11.5.3) pour simplifier le suivi.

**Séquence:**
```
1. API-02 (éditer routes/uploads.py)
2. INCOH-02 (éditer state.py, optionnel .env)
3. PWA-02 (éditer pwa/js/upload.js)
4. Redémarrer services
5. Tests de validation
6. Monitoring 24h
```

### 6.2 Commandes de Déploiement

```bash
# ============================================================
# ÉTAPE 1: BACKUP PRÉ-DÉPLOIEMENT
# ============================================================

# Backup code serveur
ssh nas-ogmit "sudo tar -czf /volume1/O-GMIT_Server/backups/pre_v11.5.3_$(date +%Y%m%d_%H%M%S).tar.gz \
    /volume1/O-GMIT_Server/api/src \
    /volume1/O-GMIT_Server/pwa/js"

# Backup données
ssh nas-ogmit "sudo cp /volume1/O-GMIT_Server/data/tasks.json \
    /volume1/O-GMIT_Server/data/backups/tasks.pre_v11.5.3.json"


# ============================================================
# ÉTAPE 2: APPLIQUER CORRECTIONS (depuis Mac)
# ============================================================

# Éditer fichiers sur le NAS monté en SMB
# (Utiliser les codes fournis dans sections 2.2, 3.2, 4.2)

# Correction API-02
vim /Volumes/O-GMIT_Server/api/src/routes/uploads.py
# → Ajouter vérification is_device_blocked dans pwa_resume_upload()

# Correction INCOH-02
vim /Volumes/O-GMIT_Server/api/src/state.py
# → Ajouter _cleanup_stale_pwa_jobs_loop() + lancer thread

# (Optionnel) Configurer timeout
vim /Volumes/O-GMIT_Server/.env
# → Ajouter PWA_JOB_TIMEOUT=300

# Correction PWA-02
vim /Volumes/O-GMIT_Server/pwa/js/upload.js
# → Remplacer saveUploadState() et restoreUploadState()


# ============================================================
# ÉTAPE 3: REDÉMARRER SERVICES
# ============================================================

# API + PWA (pas besoin rebuild, volumes montés)
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-pwa-server"

# Vérifier démarrage propre
ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 50"
# Rechercher: "⏰ Démarrage cleanup jobs PWA (timeout=300s)"


# ============================================================
# ÉTAPE 4: TESTS DE VALIDATION (voir section 5)
# ============================================================

# Test API-02 (manuel rapide)
curl -X POST http://192.168.1.200:9000/api/uploads/init \
  -H "X-API-Token: beta_admin_..." \
  -d '{...}'
# → Bloquer device
# → Tenter reprendre
# → Vérifier 403

# Test INCOH-02 (automatique)
# → Attendre 6 minutes après fermeture onglet PWA
# → Vérifier job FAILED dans Dashboard

# Test PWA-02 (manuel Console)
# → Remplir localStorage
# → Vérifier fallback sessionStorage


# ============================================================
# ÉTAPE 5: SYNCHRONISER VERS GIT
# ============================================================

# Synchroniser NAS → Local
rsync -av --exclude 'node_modules' --exclude '__pycache__' \
    /Volumes/O-GMIT_Server/ \
    /Users/example/Documents/O-GMIT_Master/server/

# Commit + Push
cd /Users/example/Documents/O-GMIT_Master
git add .
git commit -m "🔧 v11.5.3 - Corrections P0 (API-02, INCOH-02, PWA-02)"
git push


# ============================================================
# ÉTAPE 6: MONITORING 24H
# ============================================================

# Surveiller logs API (jobs fantômes nettoyés)
ssh nas-ogmit "docker logs ogmit-api-server -f | grep -E 'CLEANUP|SECURITY'"

# Surveiller Dashboard (plus de jobs RUNNING fantômes)
# → Ouvrir http://192.168.1.200:8501
# → Vérifier section "Aujourd'hui" propre

# Surveiller PWA (storage fallback)
# → Ouvrir http://192.168.1.200:8080
# → Console → vérifier pas d'erreurs storage
```

### 6.3 Rollback (si problème)

```bash
# Restaurer code
ssh nas-ogmit "sudo tar -xzf /volume1/O-GMIT_Server/backups/pre_v11.5.3_*.tar.gz -C /"

# Restaurer données
ssh nas-ogmit "sudo cp /volume1/O-GMIT_Server/data/backups/tasks.pre_v11.5.3.json \
    /volume1/O-GMIT_Server/data/tasks.json"

# Redémarrer
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-pwa-server"
```

### 6.4 Checklist Post-Déploiement

```
✅ API démarrée sans erreur
✅ Thread cleanup PWA lancé (log "⏰ Démarrage cleanup")
✅ PWA charge sans erreur console
✅ Test API-02 passé (device bloqué ne peut pas reprendre)
✅ Test INCOH-02 passé (job fantôme nettoyé après 5 min)
✅ Test PWA-02 passé (fallback sessionStorage OK)
✅ Tests régression OK (uploads normaux fonctionnent)
✅ Synchronisé vers Git
✅ Documentation CHANGELOG.md mise à jour
```

---

## 7. CONCLUSION

### 7.1 Récapitulatif

| Correction | Impact | Effort | Priorité | Fichier(s) |
|-----------|--------|--------|----------|-----------|
| **API-02** | Sécurité | 1h | 🔴 P0 | routes/uploads.py |
| **INCOH-02** | Stabilité | 3h | 🔴 P0 | state.py, .env |
| **PWA-02** | Fiabilité | 1h | 🔴 P0 | pwa/js/upload.js |
| **TOTAL** | — | **5h** | — | 3 fichiers |

### 7.2 Bénéfices Attendus

**Après v11.5.3:**
- ✅ Sécurité: Device bloqué ne peut plus contourner via /resume
- ✅ Dashboard propre: Plus de jobs PWA "zombies" RUNNING
- ✅ PWA robuste: Gère storage plein/corrompu sans crash
- ✅ Confiance utilisateurs: Moins d'erreurs inexpliquées

### 7.3 Métriques à Surveiller (Post-Déploiement)

**Semaine 1:**
- Nombre de jobs PWA nettoyés par jour (INCOH-02)
- Nombre de tentatives reprise bloquées (API-02)
- Nombre de fallbacks sessionStorage (PWA-02)

**Objectifs:**
- Jobs fantômes < 2 par jour
- Aucune tentative reprise malveillante réussie
- Fallback storage < 5% des sessions PWA

### 7.4 Prochaines Étapes

**Après v11.5.3 déployé et stable (1 semaine):**
1. Implémenter corrections P1 (API-01, PWA-01)
2. Tests E2E automatisés (Playwright)
3. Lancer développement Brique 2 (Proxy Factory)

---

**Fin du document**

*Généré le 2025-12-04 par Claude Code*
*Pour O-GMIT v11.5.3*
