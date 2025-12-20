/**
 * O-GMIT PWA - Server Commands & Communication
 * Module: commands.js
 *
 * Contient:
 * - Polling des commandes serveur
 * - Gestion des commandes (PAUSE, RESUME, CANCEL, BLOCK)
 * - Synchronisation status avec serveur
 * - Heartbeat PWA
 * - Repair des fichiers corrompus
 */

// ============================================================
// POLLING DES COMMANDES
// ============================================================

/**
 * Démarre le polling des commandes serveur.
 * Utilise SSE en priorité, HTTP polling en fallback.
 */
function startCommandPolling() {
    const { uploadState, startSSE, sseConnected, syncStatusToServer, config, handleServerCommand } = OGMIT;

    // Arrêter tout polling existant
    stopCommandPolling();

    // Démarrer SSE pour commandes instantanées
    startSSE();

    // Polling HTTP réduit (backup)
    uploadState.pollingInterval = setInterval(async () => {
        if (!uploadState.uploadId) return;

        try {
            // Envoyer les métriques avec chaque poll
            if (uploadState.isUploading && !uploadState.isPaused) {
                syncStatusToServer('RUNNING', true);
            }

            // Si SSE connecté, pas besoin de vérifier les commandes via HTTP
            if (OGMIT.sseConnected) return;

            // Fallback: vérifier les commandes via HTTP
            const response = await fetch(
                `${config.serverUrl}/api/uploads/${uploadState.uploadId}/status`,
                { headers: { 'X-API-Token': config.apiToken } }
            );

            if (!response.ok) return;

            const status = await response.json();

            if (status.command) {
                console.log(`[HTTP] Commande reçue du dashboard: ${status.command}`);
                handleServerCommand(status.command);
            }
        } catch (e) {
            console.warn('Erreur polling serveur:', e);
        }
    }, OGMIT.sseConnected ? 5000 : 1500);

    console.log('Communication serveur démarrée (SSE + polling fallback)');
}

/**
 * Arrête le polling des commandes.
 */
function stopCommandPolling() {
    const { uploadState, stopSSE } = OGMIT;

    stopSSE();

    if (uploadState.pollingInterval) {
        clearInterval(uploadState.pollingInterval);
        uploadState.pollingInterval = null;
        console.log('Polling des commandes arrêté');
    }
}

// ============================================================
// GESTION DES COMMANDES SERVEUR
// ============================================================

/**
 * Traite une commande reçue du serveur (via SSE ou HTTP polling).
 * @param {string} command - Commande à traiter
 */
async function handleServerCommand(command) {
    const { uploadState, config, showSection, showStatus, syncStatusToServer,
            showPersistentAdminMessage, hidePersistentAdminMessage,
            showBlockedUI, hideBlockedUI, stopCommandPolling } = OGMIT;

    switch (command) {
        case 'PAUSE':
        case 'PAUSING':
            if (!uploadState.isPaused) {
                uploadState.isPaused = true;
                uploadState.pausedByAdmin = true;
                document.getElementById('pauseBtn').textContent = 'Reprendre';
                document.getElementById('pauseBtn').disabled = true;
                showPersistentAdminMessage('Transfert mis en pause par un administrateur. Veuillez patienter.');
                try {
                    await syncStatusToServer('PAUSED');
                } catch (e) {
                    console.error('[PWA] Erreur sync PAUSED:', e);
                }
            }
            // v11.5.4: Toujours acquitter la commande pour éviter la boucle
            if (uploadState.uploadId) {
                try {
                    await fetch(
                        `${config.serverUrl}/api/uploads/${uploadState.uploadId}/ack-command`,
                        { method: 'POST', headers: { 'X-API-Token': config.apiToken } }
                    );
                    console.log('[PWA] ✅ Commande PAUSE acquittée');
                } catch (e) {
                    console.warn('[PWA] Erreur ack-command PAUSE:', e);
                }
            }
            break;

        case 'RESUME':
        case 'RESUMING':
            if (uploadState.isPaused) {
                uploadState.isPaused = false;
                uploadState.pausedByAdmin = false;
                document.getElementById('pauseBtn').textContent = 'Pause';
                document.getElementById('pauseBtn').disabled = false;
                hidePersistentAdminMessage();
                showStatus('✅ Reprise autorisée par l\'administrateur', 'success');
                try {
                    await syncStatusToServer('RUNNING');
                } catch (e) {
                    console.error('[PWA] Erreur sync RUNNING:', e);
                }
            }
            // v11.5.4: Toujours acquitter la commande pour éviter la boucle
            if (uploadState.uploadId) {
                try {
                    await fetch(
                        `${config.serverUrl}/api/uploads/${uploadState.uploadId}/ack-command`,
                        { method: 'POST', headers: { 'X-API-Token': config.apiToken } }
                    );
                    console.log('[PWA] ✅ Commande RESUME acquittée');
                } catch (e) {
                    console.warn('[PWA] Erreur ack-command RESUME:', e);
                }
            }
            break;

        case 'CANCEL':
        case 'CANCELLING':
            console.log('[PWA] 🛑 Traitement commande CANCEL/CANCELLING');
            uploadState.isCancelled = true;

            // Désactiver les boutons
            const pauseBtnCancel = document.getElementById('pauseBtn');
            const cancelBtnCancel = document.getElementById('cancelBtn');
            if (pauseBtnCancel) pauseBtnCancel.disabled = true;
            if (cancelBtnCancel) cancelBtnCancel.disabled = true;

            // Sauvegarder uploadId AVANT reset pour ack-command
            const cancelledUploadId = uploadState.uploadId;

            // Synchroniser AVANT d'arrêter le polling
            try {
                console.log('[PWA] 🛑 Appel syncStatusToServer CANCELLED...');
                await syncStatusToServer('CANCELLED');
                console.log('[PWA] ✅ Statut CANCELLED confirmé au serveur');
            } catch (e) {
                console.error('[PWA] ❌ Erreur confirmation CANCELLED:', e);
            }

            // Arrêter le polling APRÈS la confirmation
            stopCommandPolling();

            // IMPORTANT: NE PAS supprimer uploadId/jobId pour permettre reprise ultérieure
            // L'utilisateur pourra reprendre ce transfert annulé plus tard
            uploadState.isUploading = false;
            uploadState.cancelledByAdmin = true;  // Marquer comme annulé par admin
            // uploadState.uploadId → CONSERVÉ pour reprise
            // uploadState.jobId → CONSERVÉ pour reprise

            // Sauvegarder l'état pour reprise ultérieure
            OGMIT.saveUploadState();
            console.log('[PWA] 💾 État conservé après annulation (reprise possible avec uploadId:', cancelledUploadId, ')');

            // Acquitter avec l'uploadId sauvegardé
            if (cancelledUploadId) {
                try {
                    await fetch(
                        `${config.serverUrl}/api/uploads/${cancelledUploadId}/ack-command`,
                        { method: 'POST', headers: { 'X-API-Token': config.apiToken } }
                    );
                } catch (e) {
                    console.warn('[PWA] Erreur ack-command CANCEL:', e);
                }
            }

            // Afficher message + retour config
            showStatus('⚠️ Transfert annulé par un administrateur', 'warning');
            setTimeout(() => {
                showSection('uploadSection');
            }, 2000);
            break;

        case 'BLOCK':
            OGMIT.isDeviceBlocked = true;
            uploadState.isCancelled = true;
            stopCommandPolling();
            syncStatusToServer('BLOCKED');
            showBlockedUI();
            startUnblockPolling();
            setTimeout(() => {
                showSection('uploadSection');
            }, 1000);
            break;

        case 'UNBLOCK':
            OGMIT.isDeviceBlocked = false;
            uploadState.cancelledByAdmin = false;
            uploadState.isUploading = false;
            hideBlockedUI();
            hidePersistentAdminMessage();
            showStatus('✅ Vous avez été débloqué par l\'administrateur', 'success');
            break;
    }

    // Acquitter la commande (sauf CANCEL qui le fait lui-même)
    if (uploadState.uploadId && command !== 'CANCEL' && command !== 'CANCELLING') {
        try {
            await fetch(
                `${config.serverUrl}/api/uploads/${uploadState.uploadId}/ack-command`,
                {
                    method: 'POST',
                    headers: { 'X-API-Token': config.apiToken }
                }
            );
        } catch (e) {
            console.warn('Erreur acquittement commande:', e);
        }
    }
}

// ============================================================
// SYNCHRONISATION STATUS AVEC SERVEUR
// ============================================================

/**
 * Synchronise le statut local avec le serveur.
 * @param {string} status - Statut à envoyer
 * @param {boolean} includeMetrics - Inclure vitesse et ETA
 * @param {number} retryCount - Compteur de retry interne
 */
async function syncStatusToServer(status, includeMetrics = false, retryCount = 0) {
    const { config, uploadState, formatBytes, formatTime } = OGMIT;
    const MAX_RETRIES = 3;
    const RETRY_DELAY = 500;

    if (!uploadState.uploadId) {
        console.warn('[PWA] syncStatusToServer: uploadId manquant!');
        throw new Error('uploadId manquant');
    }

    const payload = { status: status };

    // Inclure les métriques si demandé
    if (includeMetrics && uploadState.isUploading) {
        const progress = Math.round((uploadState.uploadedBytes / uploadState.totalBytes) * 100);
        payload.progress = progress;

        let effectiveStartTime = uploadState.startTime;
        let effectiveBytes = uploadState.uploadedBytes;

        if (uploadState.isResuming && uploadState.resumeStartTime) {
            effectiveStartTime = uploadState.resumeStartTime;
            effectiveBytes = uploadState.uploadedBytes - uploadState.skippedBytes;
        }

        const elapsed = (Date.now() - effectiveStartTime) / 1000;
        const speed = elapsed > 0 ? effectiveBytes / elapsed : 0;
        const remainingBytes = uploadState.totalBytes - uploadState.uploadedBytes;
        const remaining = speed > 0 ? remainingBytes / speed : 0;

        payload.speed = `${formatBytes(speed)}/s`;
        payload.eta = formatTime(remaining);
    }

    const attemptInfo = retryCount > 0 ? ` (tentative ${retryCount + 1}/${MAX_RETRIES + 1})` : '';
    console.log(`[PWA] syncStatusToServer: envoi ${status} pour ${uploadState.uploadId}${attemptInfo}`);

    try {
        const url = `${config.serverUrl}/api/uploads/${uploadState.uploadId}/update-status`;
        const response = await fetch(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-API-Token': config.apiToken
            },
            body: JSON.stringify(payload)
        });

        if (!response.ok) {
            const responseText = await response.text();
            throw new Error(`HTTP ${response.status}: ${responseText}`);
        }
    } catch (fetchError) {
        console.error(`[PWA] syncStatusToServer: erreur${attemptInfo}:`, fetchError.message);

        // Retry pour les statuts critiques
        const criticalStatuses = ['CANCELLED', 'PAUSED', 'RUNNING'];
        if (criticalStatuses.includes(status) && retryCount < MAX_RETRIES) {
            console.log(`[PWA] 🔄 Retry dans ${RETRY_DELAY}ms...`);
            await new Promise(resolve => setTimeout(resolve, RETRY_DELAY * (retryCount + 1)));
            return syncStatusToServer(status, includeMetrics, retryCount + 1);
        }

        throw fetchError;
    }

    if (!includeMetrics) {
        console.log(`[PWA] Statut synchronisé avec serveur: ${status}`);
    }
}

// ============================================================
// HEARTBEAT PWA
// ============================================================

/**
 * v11.5.3: SECURITY-01 - Heartbeat vérifie device bloqué
 * Envoie un heartbeat au serveur pour signaler la présence de l'agent web.
 * Si le serveur répond que le device est bloqué, arrête immédiatement l'upload.
 * SEC CRIT-06: Device fingerprint dans le body (pas le header) pour sécurité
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

        // SEC CRIT-06: Device fingerprint dans le body (plus sécurisé que header)
        const body = {
            session_id: PWA_SESSION_ID
        };
        if (deviceInfo && deviceInfo.device_id) {
            body.device_fingerprint = deviceInfo.device_id;
        }
        if (deviceInfo && deviceInfo.local_ip) {
            body.local_ip = deviceInfo.local_ip;
        }

        // v11.5.3: Toujours utiliser URL relative pour éviter CORS
        // Le proxy Nginx (local) ou Caddy (public) route /api/* vers le backend
        const heartbeatUrl = '/api/pwa/heartbeat';

        const response = await fetch(heartbeatUrl, {
            method: 'POST',
            headers: headers,
            body: JSON.stringify(body)
        });

        if (!response.ok) {
            console.warn('PWA heartbeat failed:', response.status);
            return;
        }

        // v11.5.3: SECURITY-01 - Vérifier si device bloqué
        const data = await response.json();

        // v11.5.4: Gérer le déblocage via heartbeat
        if (data.blocked === false && OGMIT.isDeviceBlocked) {
            console.log('✅ [HEARTBEAT] Device débloqué détecté !');
            OGMIT.isDeviceBlocked = false;
            uploadState.cancelledByAdmin = false;
            uploadState.isCancelled = false;

            // Cacher les bannières
            OGMIT.hideBlockedUI();
            OGMIT.hidePersistentAdminMessage();
            document.body.classList.remove('device-blocked');

            // Réactiver les boutons
            const pauseBtn = document.getElementById('pauseBtn');
            const cancelBtn = document.getElementById('cancelBtn');
            const retryBtn = document.getElementById('retryBtn');
            if (pauseBtn) pauseBtn.disabled = false;
            if (cancelBtn) cancelBtn.disabled = false;
            if (retryBtn) retryBtn.disabled = false;

            // Arrêter le polling de déblocage si actif
            stopUnblockPolling();

            OGMIT.showStatus('✅ Vous avez été débloqué ! Vous pouvez reprendre votre transfert.', 'success');
            return;
        }

        if (data.blocked === true) {
            const reason = data.block_reason || 'Bloqué par un administrateur';

            console.error(`🚫 [SECURITY] Device bloqué détecté via heartbeat: ${reason}`);

            // v11.5.3: Marquer comme bloqué IMMÉDIATEMENT (avant d'aborter)
            OGMIT.isDeviceBlocked = true;

            // Arrêter immédiatement l'upload en cours si présent
            if (uploadState.isUploading) {
                console.warn('⏹️ Arrêt immédiat de l\'upload suite au blocage');

                // v11.5.3: Marquer comme annulé pour que la boucle d'upload s'arrête
                uploadState.isCancelled = true;

                // Arrêter le transfert en cours (abort fetch)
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

/**
 * Démarre le heartbeat périodique.
 */
function startPwaHeartbeat() {
    stopPwaHeartbeat();
    sendPwaHeartbeat();
    OGMIT.pwaHeartbeatInterval = setInterval(sendPwaHeartbeat, OGMIT.PWA_HEARTBEAT_INTERVAL);
    console.log('🔄 PWA heartbeat started (session:', OGMIT.PWA_SESSION_ID.slice(0, 8) + '...)');
}

/**
 * Arrête le heartbeat périodique.
 */
function stopPwaHeartbeat() {
    if (OGMIT.pwaHeartbeatInterval) {
        clearInterval(OGMIT.pwaHeartbeatInterval);
        OGMIT.pwaHeartbeatInterval = null;
    }
}

// ============================================================
// POLLING DÉBLOCAGE
// ============================================================

let unblockCheckInterval = null;

/**
 * Démarre un polling pour vérifier si on est débloqué.
 */
function startUnblockPolling() {
    if (unblockCheckInterval) return;

    console.log('🔄 Démarrage polling de déblocage (toutes les 3s)');
    unblockCheckInterval = setInterval(async () => {
        const stillBlocked = await checkDeviceBlocked();
        if (!stillBlocked) {
            console.log('✅ Device débloqué !');
            stopUnblockPolling();

            // v11.5.4: Restaurer complètement l'interface après déblocage
            const { uploadState, showStatus, hideBlockedUI, hidePersistentAdminMessage } = OGMIT;

            // Réinitialiser les flags de blocage
            OGMIT.isDeviceBlocked = false;
            uploadState.cancelledByAdmin = false;
            uploadState.isCancelled = false;

            // Cacher les bannières
            hideBlockedUI();
            hidePersistentAdminMessage();
            document.body.classList.remove('device-blocked');

            // Réactiver les boutons
            const pauseBtn = document.getElementById('pauseBtn');
            const cancelBtn = document.getElementById('cancelBtn');
            const retryBtn = document.getElementById('retryBtn');
            if (pauseBtn) pauseBtn.disabled = false;
            if (cancelBtn) cancelBtn.disabled = false;
            if (retryBtn) retryBtn.disabled = false;

            // Redémarrer le heartbeat (arrêté lors du blocage)
            startPwaHeartbeat();

            // Message de confirmation
            showStatus('✅ Vous avez été débloqué ! Vous pouvez reprendre votre transfert.', 'success');
        }
    }, 3000);  // Vérifier toutes les 3s pour réactivité
}

function stopUnblockPolling() {
    if (unblockCheckInterval) {
        clearInterval(unblockCheckInterval);
        unblockCheckInterval = null;
        console.log('⏹️ Arrêt polling de déblocage');
    }
}

async function checkDeviceBlocked() {
    const { config, showBlockedUI, hideBlockedUI, deviceInfo } = OGMIT;

    if (!config.serverUrl || !config.apiToken) return false;

    try {
        const response = await fetch(`${config.serverUrl}/api/device/check-blocked`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-API-Token': config.apiToken
            },
            body: JSON.stringify({
                device_id: deviceInfo?.device_id,
                local_ip: deviceInfo?.local_ip
            })
        });

        if (response.ok) {
            const result = await response.json();
            OGMIT.isDeviceBlocked = result.blocked;

            if (result.server_seen_ip && deviceInfo) {
                deviceInfo.local_ip = result.server_seen_ip;
            }

            if (OGMIT.isDeviceBlocked) {
                showBlockedUI();
                startUnblockPolling();
            } else {
                hideBlockedUI();
                stopUnblockPolling();
            }

            return OGMIT.isDeviceBlocked;
        }
    } catch (e) {
        console.warn('Erreur vérification blocage:', e);
    }
    return false;
}

// ============================================================
// REPAIR DES FICHIERS CORROMPUS
// ============================================================

/**
 * Répare uniquement les fichiers corrompus (repair ciblé).
 */
async function repairCorruptedFiles() {
    const { config, uploadState, initXXHash, computeQuickHashForFile,
            showStatus, showSection, showCorruptedSection, startCommandPolling,
            stopCommandPolling, formatBytes, saveUploadState, uploadFile, completeUpload } = OGMIT;

    console.log('🔧 [REPAIR] Démarrage repair ciblé...');

    if (!uploadState.uploadId) {
        showStatus('Erreur: pas d\'upload en cours', 'error');
        return;
    }

    try {
        // Étape 1: Récupérer la liste des fichiers corrompus
        showStatus('Récupération des fichiers corrompus...', 'warning');

        const corruptedResponse = await fetch(
            `${config.serverUrl}/api/uploads/${uploadState.uploadId}/corrupted-files`,
            { headers: { 'X-API-Token': config.apiToken } }
        );

        if (!corruptedResponse.ok) {
            throw new Error(`Erreur serveur: ${corruptedResponse.status}`);
        }

        const corruptedData = await corruptedResponse.json();
        console.log('🔧 [REPAIR] Données corrompus:', corruptedData);

        if (corruptedData.status === 'not_repairable') {
            showStatus(`Repair impossible: ${corruptedData.message}`, 'error');
            return;
        }

        const corruptedFiles = corruptedData.corrupted_files || [];
        if (corruptedFiles.length === 0) {
            showStatus('Aucun fichier corrompu à réparer', 'warning');
            return;
        }

        console.log(`🔧 [REPAIR] ${corruptedFiles.length} fichiers à réparer`);

        // Étape 2: Vérifier que les fichiers source sont disponibles
        const corruptedPaths = new Set(corruptedFiles.map(f => f.path));
        let filesToRepair = [];

        if (uploadState.files && uploadState.files.length > 0) {
            filesToRepair = uploadState.files.filter(f => {
                const path = f.webkitRelativePath || f.name;
                return corruptedPaths.has(path);
            });

            if (filesToRepair.length === 0) {
                showStatus('Les fichiers source ne sont plus disponibles. Veuillez re-sélectionner la carte.', 'error');
                document.getElementById('repairInfo').style.display = 'block';
                return;
            }
        } else {
            showStatus('Veuillez re-sélectionner la carte source pour réparer les fichiers.', 'error');
            document.getElementById('repairInfo').style.display = 'block';
            return;
        }

        // Étape 3: Préparer le manifest des fichiers à réparer
        showStatus(`Préparation de ${filesToRepair.length} fichiers à réparer...`, 'warning');

        await initXXHash();
        const repairManifest = [];

        for (const file of filesToRepair) {
            const path = file.webkitRelativePath || file.name;
            const quickHash = await computeQuickHashForFile(file);
            repairManifest.push({
                path: path,
                size: file.size,
                xxhash64: quickHash
            });
        }

        // Étape 4: Initialiser le repair côté serveur
        showStatus('Initialisation du repair...', 'warning');

        const repairResponse = await fetch(
            `${config.serverUrl}/api/uploads/${uploadState.uploadId}/repair`,
            {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-API-Token': config.apiToken
                },
                body: JSON.stringify({ files_manifest: repairManifest })
            }
        );

        if (!repairResponse.ok) {
            const errData = await repairResponse.json().catch(() => ({}));
            throw new Error(errData.detail || `Erreur serveur: ${repairResponse.status}`);
        }

        console.log('🔧 [REPAIR] Repair initialisé');

        // Étape 5: Upload des fichiers corrompus
        showSection('progressSection');
        showStatus(`Réparation de ${filesToRepair.length} fichiers...`, 'warning');

        uploadState.isUploading = true;
        uploadState.isPaused = false;
        uploadState.isCancelled = false;
        uploadState.isRepairing = true;
        uploadState.uploadedBytes = 0;
        uploadState.totalBytes = filesToRepair.reduce((sum, f) => sum + f.size, 0);
        uploadState.startTime = Date.now();
        uploadState.currentFileIndex = 0;

        startCommandPolling();

        const manifestByPath = {};
        for (const item of repairManifest) {
            manifestByPath[item.path] = item;
        }

        for (let i = 0; i < filesToRepair.length; i++) {
            if (uploadState.isCancelled) break;

            const file = filesToRepair[i];
            const filePath = file.webkitRelativePath || file.name;
            const manifestItem = manifestByPath[filePath];

            uploadState.currentFileIndex = i;
            document.getElementById('statFiles').textContent = `${i + 1}/${filesToRepair.length}`;

            console.log(`🔧 [REPAIR] Upload ${i + 1}/${filesToRepair.length}: ${filePath}`);
            await uploadFile(file, manifestItem);

            saveUploadState();
        }

        // Étape 6: Finaliser
        if (!uploadState.isCancelled) {
            await completeUpload(repairManifest);
        }

    } catch (error) {
        console.error('🔧 [REPAIR] Erreur:', error);
        stopCommandPolling();
        uploadState.isUploading = false;
        uploadState.isRepairing = false;

        showStatus(`Erreur repair: ${error.message}`, 'error');
        showCorruptedSection(error.message, uploadState.corruptedFiles);
    }
}

// Exporter pour les autres modules
window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, {
    startCommandPolling,
    stopCommandPolling,
    handleServerCommand,
    syncStatusToServer,
    sendPwaHeartbeat,
    startPwaHeartbeat,
    stopPwaHeartbeat,
    startUnblockPolling,
    stopUnblockPolling,
    checkDeviceBlocked,
    repairCorruptedFiles,
    get isDeviceBlocked() { return OGMIT._isDeviceBlocked || false; },
    set isDeviceBlocked(v) { OGMIT._isDeviceBlocked = v; }
});
