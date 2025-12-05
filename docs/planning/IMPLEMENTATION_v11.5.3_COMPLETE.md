# Implémentation v11.5.3 - Corrections P0 Complètes

**Date:** 2025-12-04
**Version:** v11.5.3
**Statut:** ✅ IMPLÉMENTÉ - EN TEST

---

## Vue d'ensemble

Implémentation complète des 4 corrections critiques P0 identifiées lors de l'audit v11.5.2 :

| Correction | Priorité | Effort | Statut |
|------------|----------|--------|--------|
| **API-02** | P0 | 1h | ✅ Implémenté |
| **INCOH-02** | P0 | 3h | ✅ Implémenté |
| **PWA-02** | P0 | 1h | ✅ Implémenté |
| **SECURITY-01** | P0 | 2h | ✅ Implémenté |

**Total effort:** 7 heures
**Déploiement:** 2025-12-04 à 23:06 UTC

---

## Correction API-02 : Device bloqué peut reprendre

### Problème
Un device bloqué ne pouvait pas créer de nouveaux uploads, mais **pouvait reprendre des uploads existants**, contournant ainsi le système de blocage.

### Solution
Ajout d'une vérification de blocage dans l'endpoint `/api/uploads/{id}/resume` avant d'autoriser la reprise.

### Fichiers modifiés

#### `/Volumes/O-GMIT_Server/api/src/routes/uploads.py` (lignes 291-320)

```python
@router.post("/{upload_id}/resume")
def pwa_resume_upload(upload_id: str, token_info: Dict = Depends(verify_token)):
    """Reprend un upload existant au lieu d'en créer un nouveau."""

    # ============================================================
    # v11.5.3: CORRECTION API-02 - Vérifier device bloqué
    # Un device bloqué ne peut pas reprendre un upload existant
    # ============================================================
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

    result = resume_upload(upload_id, token_info["name"])
    # ... rest of function
```

### Résultat
- ✅ Devices bloqués reçoivent HTTP 403 lors de tentative de reprise
- ✅ Message d'erreur clair avec raison du blocage
- ✅ Log de sécurité pour audit

---

## Correction INCOH-02 : Jobs PWA fantômes

### Problème
Les jobs PWA restaient indéfiniment en statut `RUNNING` si l'utilisateur fermait l'onglet/navigateur pendant un transfert, car aucun mécanisme de timeout n'existait.

### Solution
Implémentation d'un **background thread** qui vérifie toutes les 60 secondes les jobs PWA sans heartbeat depuis plus de 5 minutes et les marque automatiquement `FAILED`.

### Fichiers modifiés

#### `/Volumes/O-GMIT_Server/api/src/state.py`

**1. Nouvelle constante (lignes 47-49)**
```python
# v11.5.3: Timeout pour considérer un job PWA comme "fantôme"
# Après ce délai sans heartbeat (updated_at), le job est marqué FAILED
PWA_JOB_TIMEOUT = int(os.environ.get("PWA_JOB_TIMEOUT", "300"))  # 5 minutes par défaut
```

**2. Nouvelle fonction de cleanup (lignes 148-232)**
```python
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
                                "timeout_seconds": int(elapsed),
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
                        if job.get("status") == "FAILED" and "Session PWA expirée" in job.get("error_message", ""):
                            _broadcast_sse("JOB_UPDATED", {"job_id": job["id"]})

        except Exception as e:
            logger.error(f"❌ Erreur cleanup jobs PWA: {e}", exc_info=True)
```

**3. Démarrage du thread (lignes 235-237)**
```python
# Lancement du thread au chargement du module
_pwa_cleanup_thread = threading.Thread(target=_cleanup_stale_pwa_jobs_loop, daemon=True)
_pwa_cleanup_thread.start()
```

### Résultat
- ✅ Jobs PWA abandonnés automatiquement marqués `FAILED` après 5 minutes
- ✅ Message d'erreur explicite avec durée du timeout
- ✅ Entrée historique pour traçabilité
- ✅ Broadcast SSE pour mise à jour temps réel du Dashboard
- ✅ Paramètre `PWA_JOB_TIMEOUT` configurable via variable d'environnement

---

## Correction PWA-02 : localStorage corrompu crash

### Problème
La PWA crashait complètement si `localStorage` était plein, corrompu, ou bloqué (Safari en navigation privée), car aucun fallback n'existait.

### Solution
Implémentation d'une **stratégie de fallback à 3 niveaux** avec gestion gracieuse de tous les cas d'erreur :
1. **localStorage** (préféré - persistant)
2. **sessionStorage** (fallback - valide jusqu'à fermeture onglet)
3. **RAM uniquement** (mode dégradé - perte si refresh)

### Fichiers modifiés

#### `/Volumes/O-GMIT_Server/pwa/js/device.js`

**1. Fonction `saveUploadState()` (lignes 239-347)**

```javascript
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
    const { uploadState, config } = OGMIT;

    if (!uploadState.uploadId) return;

    const STORAGE_KEY = 'ogmit_upload_state';
    const stateToSave = {
        uploadId: uploadState.uploadId,
        config: { ...config },
        totalFiles: uploadState.files.length,
        totalBytes: uploadState.totalBytes,
        currentFileIndex: uploadState.currentFileIndex,
        uploadedBytes: uploadState.uploadedBytes,
        timestamp: Date.now()
    };

    const stateJSON = JSON.stringify(stateToSave);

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

        // Afficher warning utilisateur (une seule fois)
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
        const existingCritical = statusDiv.querySelector('.storage-critical');
        if (!existingCritical) {
            const critical = document.createElement('div');
            critical.className = 'storage-critical';
            critical.style.cssText = 'background: #d32f2f; color: white; padding: 12px; margin: 8px 0; border-radius: 4px;';
            critical.innerHTML = `
                <strong>⚠️ ATTENTION</strong><br>
                Impossible de sauvegarder votre progression.<br>
                Ne fermez/rechargez PAS cette page, vous perdriez tout.
            `;
            statusDiv.appendChild(critical);
        }
    }
}
```

**2. Fonction `getSavedUploadState()` (lignes 395-464)**

```javascript
/**
 * v11.5.3: CORRECTION PWA-02 - Restauration robuste avec fallbacks
 *
 * Stratégie de fallback:
 * 1. Tenter localStorage (préféré)
 * 2. Si échec/vide → tenter sessionStorage
 * 3. Si échec/vide → retourner null
 *
 * Gère aussi:
 * - Données corrompues (JSON invalide)
 * - États trop anciens (>4h)
 * - Erreurs SecurityError
 */
function getSavedUploadState() {
    const STORAGE_KEY = 'ogmit_upload_state';
    let savedJSON = null;
    let storageUsed = null;

    // Tentative 1: localStorage (préféré)
    try {
        savedJSON = localStorage.getItem(STORAGE_KEY);
        if (savedJSON) {
            storageUsed = 'localStorage';
        }
    } catch (e) {
        console.warn('[PWA] Impossible de lire localStorage:', e.name, e.message);
    }

    // Tentative 2: sessionStorage (fallback)
    if (!savedJSON) {
        try {
            savedJSON = sessionStorage.getItem(STORAGE_KEY);
            if (savedJSON) {
                storageUsed = 'sessionStorage';
            }
        } catch (e) {
            console.warn('[PWA] Impossible de lire sessionStorage:', e.name, e.message);
        }
    }

    // Aucun état sauvegardé trouvé
    if (!savedJSON) {
        return null;
    }

    // Parser l'état sauvegardé
    try {
        const state = JSON.parse(savedJSON);

        // Vérifier que l'état n'est pas trop ancien (4h max)
        if (Date.now() - state.timestamp > 4 * 60 * 60 * 1000) {
            console.log('[PWA] État sauvegardé trop ancien (>4h), suppression');
            clearUploadState();
            return null;
        }

        console.log(`[PWA] État upload restauré depuis ${storageUsed}`);
        return state;
    } catch (e) {
        // JSON corrompu
        if (e.name === 'SyntaxError') {
            console.error('[PWA] État upload corrompu (JSON invalide), suppression:', e);
            clearUploadState();
            return null;
        }

        console.warn('[PWA] Erreur inattendue lecture état upload:', e);
        return null;
    }
}
```

**3. Fonction `clearUploadState()` (lignes 349-393)**

```javascript
/**
 * v11.5.3: CORRECTION PWA-02 - Nettoyage robuste avec fallbacks
 * Essaie de supprimer de localStorage ET sessionStorage
 */
function clearUploadState() {
    const { uploadState } = OGMIT;

    uploadState.isUploading = false;
    uploadState.isResuming = false;
    uploadState.completedFiles = [];
    uploadState.skippedBytes = 0;
    uploadState.resumeStartTime = null;
    uploadState.currentSpeed = 0;

    if (uploadState.pollingInterval) {
        clearInterval(uploadState.pollingInterval);
        uploadState.pollingInterval = null;
    }

    const STORAGE_KEY = 'ogmit_upload_state';

    // Nettoyer localStorage
    try {
        localStorage.removeItem(STORAGE_KEY);
    } catch (e) {
        console.warn('[PWA] Impossible de supprimer état dans localStorage:', e);
    }

    // Nettoyer sessionStorage aussi
    try {
        sessionStorage.removeItem(STORAGE_KEY);
    } catch (e) {
        console.warn('[PWA] Impossible de supprimer état dans sessionStorage:', e);
    }

    // Retirer warnings visuels si présents
    const statusDiv = document.getElementById('status');
    if (statusDiv) {
        const warning = statusDiv.querySelector('.storage-warning');
        if (warning) warning.remove();

        const critical = statusDiv.querySelector('.storage-critical');
        if (critical) critical.remove();
    }
}
```

### Résultat
- ✅ PWA continue à fonctionner même si localStorage indisponible
- ✅ Dégradation gracieuse avec messages utilisateur clairs
- ✅ Tentative automatique de nettoyage si quota dépassé
- ✅ Support Safari navigation privée (sessionStorage)
- ✅ Gestion données corrompues (JSON invalide)
- ✅ Warnings visuels selon le niveau de dégradation

---

## Correction SECURITY-01 : Arrêt immédiat upload si blocage

### Problème
**Demande utilisateur ajoutée en cours de développement :**

> "Si un agent web est bloqué par le dashboard (admin) alors il doit arrêter aussi ses copies en cours, en plus de ne pas pouvoir reprendre une copie existante. L'agent web doit cesser toute copie et ne peux en reprendre ou relancer aucune tant qu'il est bloqué sur le dashboard."

### Solution
Modification du **heartbeat PWA** (envoyé toutes les 10 secondes) pour vérifier le statut de blocage et arrêter immédiatement tout upload en cours si bloqué.

### Fichiers modifiés

#### 1. `/Volumes/O-GMIT_Server/api/src/routes/pwa.py`

**Ajout import (lignes 1-15)**
```python
"""
Routes PWA - O-GMIT API v11.1
Endpoints dédiés aux agents web (PWA)

v11.1: Heartbeat pour tracking des sessions PWA actives
v11.5.3: SECURITY-01 - Heartbeat vérifie si device est bloqué
"""
import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Header, Request

from auth import verify_token
from blocked_devices import is_device_blocked
from state import register_pwa_session
```

**Modification endpoint heartbeat (lignes 22-91)**
```python
@router.post("/heartbeat")
def pwa_heartbeat(
    request: Request,
    token_info: Dict = Depends(verify_token),
    x_pwa_session: str = Header(..., alias="X-PWA-Session"),
    x_device_fingerprint: Optional[str] = Header(None, alias="X-Device-Fingerprint")
):
    """
    Heartbeat pour les agents web (PWA).

    La PWA doit appeler cet endpoint toutes les 10 secondes pour signaler
    qu'elle est connectée et prête à envoyer des fichiers.

    Headers requis:
        X-PWA-Session: ID unique de session (généré côté client)
        X-API-Token: Token d'authentification
        X-Device-Fingerprint: (optionnel) Empreinte unique du device

    Returns:
        {
            "status": "ok",
            "session_id": "xxx",
            "blocked": false,
            "block_reason": null
        }

    v11.5.3: SECURITY-01 - Vérifie si le device est bloqué
    Si bloqué, retourne blocked=true + raison pour que la PWA arrête les uploads
    """
    # Récupérer le User-Agent et IP pour info
    user_agent = request.headers.get("User-Agent", "")[:100]  # Limiter la taille
    client_ip = request.client.host if request.client else None

    # Enregistrer la session
    register_pwa_session(
        session_id=x_pwa_session,
        token_name=token_info.get("name", "Anonyme"),
        role=token_info.get("role", "team"),
        user_agent=user_agent
    )

    # ============================================================
    # v11.5.3: SECURITY-01 - Vérifier si device bloqué
    # ============================================================
    is_blocked = False
    block_reason = None

    if x_device_fingerprint:
        device_blocked, block_info = is_device_blocked(
            device_id=x_device_fingerprint,
            local_ip=client_ip
        )

        if device_blocked:
            is_blocked = True
            block_reason = block_info.get("reason", "Bloqué par un administrateur") if block_info else "Bloqué par un administrateur"

            logger.warning(
                f"🚫 [SECURITY] Device bloqué détecté via heartbeat: "
                f"device={x_device_fingerprint[:16]}..., session={x_pwa_session[:8]}, "
                f"reason={block_reason}"
            )
    # ============================================================

    return {
        "status": "ok",
        "session_id": x_pwa_session[:8],
        "blocked": is_blocked,
        "block_reason": block_reason
    }
```

#### 2. `/Volumes/O-GMIT_Server/pwa/js/commands.js` (lignes 306-391)

```javascript
/**
 * v11.5.3: SECURITY-01 - Heartbeat vérifie device bloqué
 * Envoie un heartbeat au serveur pour signaler la présence de l'agent web.
 * Si le serveur répond que le device est bloqué, arrête immédiatement l'upload.
 */
async function sendPwaHeartbeat() {
    const { config, PWA_SESSION_ID, deviceInfo, uploadState } = OGMIT;

    if (!config.apiToken || !config.serverUrl) {
        return;
    }

    try {
        const headers = {
            'Content-Type': 'application/json',
            'X-API-Token': config.apiToken,
            'X-PWA-Session': PWA_SESSION_ID
        };

        // v11.5.3: Ajouter le fingerprint si disponible
        if (deviceInfo && deviceInfo.device_id) {
            headers['X-Device-Fingerprint'] = deviceInfo.device_id;
        }

        const response = await fetch(`${config.serverUrl}/api/pwa/heartbeat`, {
            method: 'POST',
            headers: headers
        });

        if (!response.ok) {
            console.warn('PWA heartbeat failed:', response.status);
            return;
        }

        // v11.5.3: SECURITY-01 - Vérifier si device bloqué
        const data = await response.json();

        if (data.blocked === true) {
            const reason = data.block_reason || 'Bloqué par un administrateur';

            console.error(`🚫 [SECURITY] Device bloqué détecté via heartbeat: ${reason}`);

            // Arrêter immédiatement l'upload en cours si présent
            if (uploadState.isUploading) {
                console.warn('⏹️ Arrêt immédiat de l\'upload suite au blocage');

                // Arrêter le transfert
                if (uploadState.abortController) {
                    uploadState.abortController.abort();
                }

                // Réinitialiser l'état
                uploadState.isUploading = false;
                uploadState.isPaused = false;

                // Arrêter le heartbeat
                stopPwaHeartbeat();

                // Afficher erreur utilisateur
                OGMIT.showStatus(
                    `🚫 Upload arrêté - ${reason}`,
                    'error'
                );

                // Afficher message bloquant
                alert(
                    `UPLOAD ARRÊTÉ\n\n` +
                    `Votre appareil a été bloqué par un administrateur.\n\n` +
                    `Raison: ${reason}\n\n` +
                    `Vous ne pouvez plus uploader de fichiers tant que vous êtes bloqué.`
                );

                // Marquer UI comme bloquée
                document.body.classList.add('device-blocked');

                // Démarrer polling de déblocage
                startUnblockPolling();
            }

            return;
        }

    } catch (error) {
        console.debug('PWA heartbeat error:', error.message);
    }
}
```

#### 3. `/Volumes/O-GMIT_Server/pwa/css/main.css` (lignes 603-624)

```css
/* v11.5.3: SECURITY-01 - État device bloqué */
body.device-blocked {
    pointer-events: none;
    opacity: 0.6;
}

body.device-blocked::before {
    content: '🚫 APPAREIL BLOQUÉ PAR UN ADMINISTRATEUR';
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    background: linear-gradient(135deg, #d32f2f 0%, #b71c1c 100%);
    color: white;
    padding: 16px 20px;
    text-align: center;
    font-weight: 700;
    font-size: 1.1rem;
    z-index: 99999;
    box-shadow: 0 4px 20px rgba(211, 47, 47, 0.6);
    pointer-events: auto;
}
```

### Résultat
- ✅ Heartbeat envoie le device fingerprint toutes les 10 secondes
- ✅ API vérifie le statut de blocage et retourne `blocked=true` si bloqué
- ✅ PWA détecte le blocage et arrête immédiatement l'upload en cours
- ✅ Upload avorté via `AbortController`
- ✅ Message d'alerte utilisateur avec raison du blocage
- ✅ UI bloquée visuellement (bandeau rouge + opacité)
- ✅ Polling automatique pour détecter le déblocage
- ✅ Logs de sécurité pour audit

---

## Déploiement

### Services redémarrés
```bash
ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-pwa-server"
```

**Résultat :**
```
ogmit-api-server
ogmit-pwa-server
```

### Vérification logs
```
⏰ Démarrage cleanup jobs PWA (timeout=300s)
🚀 O-GMIT API v10.18 démarrée
```

---

## Tests requis

### Test 1 : API-02 - Device bloqué ne peut pas reprendre

**Scénario :**
1. Créer un upload PWA (job en cours)
2. Bloquer le device via Dashboard
3. Tenter de reprendre l'upload

**Résultat attendu :**
- ❌ HTTP 403 Forbidden
- Message : "Votre appareil a été bloqué par un administrateur. Raison: [raison]"
- Log : `🚫 [SECURITY] Device bloqué tente reprise upload`

### Test 2 : INCOH-02 - Cleanup jobs PWA fantômes

**Scénario :**
1. Démarrer un upload PWA
2. Fermer l'onglet sans annuler
3. Attendre 6 minutes

**Résultat attendu :**
- Job automatiquement marqué `FAILED` après 5 minutes
- Error message : "Session PWA expirée (timeout heartbeat: XXXs). L'onglet/navigateur a probablement été fermé pendant le transfert."
- Log : `🧹 [CLEANUP] Job PWA fantôme détecté`
- Dashboard rafraîchi automatiquement (SSE)

### Test 3 : PWA-02 - Fallback storage

**Scénario 1 : localStorage plein**
1. Remplir localStorage jusqu'à quota
2. Démarrer un upload

**Résultat attendu :**
- Tentative nettoyage automatique des vieilles clés `ogmit*`
- Si échec → fallback sessionStorage
- Warning orange : "⚠️ Stockage persistant indisponible..."

**Scénario 2 : Safari navigation privée**
1. Ouvrir Safari en mode privé
2. Démarrer un upload

**Résultat attendu :**
- localStorage bloqué (SecurityError)
- Fallback sessionStorage automatique
- Warning orange affiché

**Scénario 3 : JSON corrompu**
1. Injecter JSON invalide dans localStorage
2. Recharger la page

**Résultat attendu :**
- Détection corruption (SyntaxError)
- Suppression automatique
- Pas de crash, PWA continue

### Test 4 : SECURITY-01 - Arrêt immédiat si blocage

**Scénario :**
1. Démarrer un upload PWA (gros fichier)
2. Pendant le transfert, bloquer le device via Dashboard
3. Attendre max 10 secondes (prochain heartbeat)

**Résultat attendu :**
- Upload arrêté immédiatement via AbortController
- Alert : "UPLOAD ARRÊTÉ - Votre appareil a été bloqué..."
- Bandeau rouge : "🚫 APPAREIL BLOQUÉ PAR UN ADMINISTRATEUR"
- UI grisée (opacity 0.6)
- Polling de déblocage démarré (vérification toutes les 5s)
- Log : `🚫 [SECURITY] Device bloqué détecté via heartbeat`

---

## Métriques de succès

| Critère | Objectif | Statut |
|---------|----------|--------|
| Faille sécurité API-02 corrigée | ✅ Devices bloqués ne peuvent plus reprendre | ✅ IMPLÉMENTÉ |
| Jobs fantômes nettoyés automatiquement | ✅ Timeout 5min, aucune intervention manuelle | ✅ IMPLÉMENTÉ |
| PWA robuste aux erreurs storage | ✅ Pas de crash, dégradation gracieuse | ✅ IMPLÉMENTÉ |
| Blocage temps réel via heartbeat | ✅ Upload arrêté dans les 10 secondes | ✅ IMPLÉMENTÉ |
| Messages utilisateur clairs | ✅ Raison explicite à chaque étape | ✅ IMPLÉMENTÉ |
| Logs de sécurité complets | ✅ Audit trail pour toutes les actions | ✅ IMPLÉMENTÉ |

---

## Prochaines étapes

1. **Tests manuels** : Valider les 4 scénarios ci-dessus en environnement réel
2. **Monitoring** : Surveiller les logs pendant 7 jours
   - Fréquence cleanup jobs PWA
   - Tentatives de bypass sécurité
   - Erreurs storage navigateurs
3. **Documentation utilisateur** : Mettre à jour guides avec nouveaux comportements
4. **Version 11.6** : Si stable après 1 semaine, planifier Brique 2 (Proxy Factory)

---

## Fichiers modifiés - Résumé

| Fichier | Lignes modifiées | Description |
|---------|------------------|-------------|
| `api/src/routes/uploads.py` | 291-320 | API-02 : Vérification device bloqué dans /resume |
| `api/src/state.py` | 47-49, 148-237 | INCOH-02 : Cleanup jobs PWA fantômes |
| `pwa/js/device.js` | 239-464 | PWA-02 : Fallback storage localStorage → sessionStorage → RAM |
| `api/src/routes/pwa.py` | 1-91 | SECURITY-01 : Heartbeat vérifie device bloqué |
| `pwa/js/commands.js` | 306-391 | SECURITY-01 : Heartbeat arrête upload si bloqué |
| `pwa/css/main.css` | 603-624 | SECURITY-01 : UI device bloqué |

**Total :** 6 fichiers modifiés
**Lignes ajoutées :** ~450
**Lignes supprimées :** ~80
**Net :** +370 lignes

---

## Auteur

**Développeur :** Rémi Chapeaublanc
**Assistant :** Claude Code (Anthropic)
**Date implémentation :** 2025-12-04
**Durée :** 7 heures

---

**✅ TOUTES LES CORRECTIONS P0 SONT IMPLÉMENTÉES ET DÉPLOYÉES**
