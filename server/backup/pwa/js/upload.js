/**
 * O-GMIT PWA - Upload Logic
 * Module: upload.js
 *
 * Contient:
 * - processSelectedFiles (traitement initial des fichiers sélectionnés)
 * - startUpload (orchestration de l'upload)
 * - uploadFile (upload d'un fichier par chunks)
 * - uploadChunkWithRetry (upload d'un chunk avec retry)
 * - completeUpload (finalisation)
 * - togglePause, cancelUpload, resetUploader
 */

// ============================================================
// TRAITEMENT DES FICHIERS SÉLECTIONNÉS
// ============================================================

/**
 * Traite les fichiers sélectionnés par l'utilisateur.
 * Filtre les fichiers système, met à jour l'UI et stocke dans uploadState.
 *
 * @param {File[]} files - Liste des fichiers sélectionnés
 */
async function processSelectedFiles(files) {
    const { uploadState, shouldIgnoreFile, formatBytes, showStatus } = OGMIT;

    if (!files || files.length === 0) {
        showStatus('Aucun fichier sélectionné', 'warning');
        return;
    }

    // Filtrer les fichiers système
    const validFiles = [];
    for (const file of files) {
        const filePath = file.webkitRelativePath || file.name;
        if (!shouldIgnoreFile(filePath)) {
            validFiles.push(file);
        }
    }

    if (validFiles.length === 0) {
        showStatus('Aucun fichier valide trouvé (fichiers système filtrés)', 'warning');
        return;
    }

    // Stocker les fichiers dans uploadState
    uploadState.files = validFiles;
    uploadState.totalBytes = validFiles.reduce((sum, f) => sum + f.size, 0);

    // Mettre à jour l'UI
    const fileList = document.getElementById('fileList');
    const fileSummary = document.getElementById('fileSummary');
    const startBtn = document.getElementById('startUploadBtn');
    const clearBtn = document.getElementById('clearListBtn');

    if (fileList) {
        // SEC CRIT-04: Échapper les noms de fichiers pour éviter XSS
        fileList.innerHTML = validFiles.map(f => {
            const fileName = f.webkitRelativePath || f.name;
            const size = formatBytes(f.size);
            return `<div class="file-item">
                <span class="file-name">${escapeHtml(fileName)}</span>
                <span class="file-size">${size}</span>
            </div>`;
        }).join('');
    }

    if (fileSummary) {
        fileSummary.textContent = `${validFiles.length} fichiers - ${formatBytes(uploadState.totalBytes)}`;
    }

    if (startBtn) {
        startBtn.disabled = false;
    }

    if (clearBtn) {
        clearBtn.style.display = 'block';
    }

    showStatus(`${validFiles.length} fichiers sélectionnés`, 'success');
}

// ============================================================
// DÉMARRAGE DE L'UPLOAD
// ============================================================

/**
 * Démarre le processus d'upload complet.
 * Étapes:
 * 1. Calcul manifest rapide + signature
 * 2. Identification carte (NEW/DUPLICATE/DELTA/RESUME)
 * 3. Initialisation upload sur serveur
 * 4. Upload fichier par fichier
 * 5. Finalisation et vérification
 */
async function startUpload() {
    const { config, uploadState, initXXHash, computeQuickManifest, computeCardSignature,
            handleCardIdentification, showSection, showStatus, formatBytes,
            startCommandPolling, stopCommandPolling, fetchWithRetry } = OGMIT;

    // Vérifier qu'on n'est pas déjà en cours
    if (uploadState.isUploading) {
        showStatus('Un upload est déjà en cours', 'warning');
        return;
    }

    uploadState.isUploading = true;
    uploadState.isPaused = false;
    uploadState.isCancelled = false;
    uploadState.pausedByAdmin = false;
    uploadState.cancelledByAdmin = false;
    uploadState.uploadedBytes = 0;
    uploadState.startTime = Date.now();
    uploadState.currentFileIndex = 0;

    showSection('progressSection');

    // v13.2: Activer le wake lock pour empêcher la mise en veille mobile
    if (OGMIT.enableWakeLock) {
        OGMIT.enableWakeLock();
    }

    try {
        // Initialiser xxhash
        await initXXHash();

        // ============================================================
        // ÉTAPE 1: Hash RAPIDE pour détection doublons
        // ============================================================
        showStatus('Analyse rapide de la carte...', 'warning');
        document.getElementById('currentFileName').textContent = 'Calcul des signatures rapides...';

        let quickManifest = await computeQuickManifest();
        const cardSignature = await computeCardSignature(quickManifest);

        uploadState.quickManifest = quickManifest;
        uploadState.cardSignature = cardSignature;
        // v12.3: Conserver le manifest COMPLET pour l'enregistrement (fix bug DELTA)
        // En mode DELTA, quickManifest sera filtré, mais fullManifest reste intact
        uploadState.fullManifest = [...quickManifest];

        console.log(`Signature carte: ${cardSignature.substring(0, 16)}... (${quickManifest.length} fichiers)`);

        // ============================================================
        // ÉTAPE 2: Identification carte
        // ============================================================
        showStatus('Identification carte...', 'warning');
        document.getElementById('currentFileName').textContent = 'Analyse en cours...';

        const identifyResponse = await fetch(`${config.serverUrl}/api/cards/identify`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-API-Token': config.apiToken
            },
            body: JSON.stringify({
                files: quickManifest.map(qm => ({
                    path: qm.path,
                    size: qm.size,
                    quick_hash: qm.quick_hash
                })),
                project_name: config.projectName,
                source: 'pwa',
                signature: cardSignature
            })
        });

        if (!identifyResponse.ok) {
            console.warn('Identification échouée, on continue comme nouvelle carte...');
        } else {
            const identifyResult = await identifyResponse.json();
            console.log('Résultat identification:', identifyResult);

            const userChoice = await handleCardIdentification(identifyResult, quickManifest);

            if (userChoice === 'CANCEL') {
                resetUploadState();
                showSection('configSection');
                showStatus('Upload annulé', 'warning');
                return;
            }

            if (userChoice === 'DELTA') {
                // Filtrer pour ne garder que les nouveaux fichiers
                const newFilePaths = new Set(identifyResult.new_files.map(f => f.path));
                uploadState.files = uploadState.files.filter(f => {
                    const path = f.webkitRelativePath || f.name;
                    return newFilePaths.has(path);
                });
                uploadState.totalBytes = uploadState.files.reduce((sum, f) => sum + f.size, 0);
                quickManifest = quickManifest.filter(qm => newFilePaths.has(qm.path));
                console.log(`Mode DELTA: ${uploadState.files.length} nouveaux fichiers`);
                showStatus(`${uploadState.files.length} nouveaux fichiers à uploader`, 'warning');
            }

            // v11.5.3: Mode FORCE = nouvelle copie complète
            // Réinitialiser l'état pour créer un nouvel upload (cohérence avec agent macOS)
            if (userChoice === 'FORCE') {
                console.log('[PWA] 🆕 Mode FORCE: réinitialisation pour nouvelle copie complète');
                uploadState.uploadId = null;
                uploadState.jobId = null;
                uploadState.isResuming = false;
                uploadState.completedFiles = [];
                uploadState.currentFileIndex = 0;
                uploadState.uploadedBytes = 0;
                uploadState.skippedBytes = 0;
                // Les fichiers et manifest restent intacts (on veut tout recopier)
                showStatus('Nouvelle copie complète...', 'warning');
            }

            if (userChoice === 'RESUME') {
                console.log(`[PWA] Mode RESUME: reprise upload ${uploadState.uploadId}`);
                showStatus('Reprise du transfert précédent...', 'warning');
            }

            // v11.5.3: Sauvegarder l'état après le choix utilisateur
            OGMIT.saveUploadState();
        }

        // ============================================================
        // ÉTAPE 3: Initialisation ou reprise
        // ============================================================
        const filesManifest = quickManifest.map(qm => ({
            path: qm.path,
            size: qm.size,
            xxhash64: qm.quick_hash
        }));

        const manifestTotalBytes = filesManifest.reduce((sum, f) => sum + f.size, 0);
        let initData;

        // Mode reprise?
        console.log('[DEBUG startUpload] isResuming:', uploadState.isResuming, 'uploadId:', uploadState.uploadId);
        if (uploadState.isResuming && uploadState.uploadId) {
            console.log(`[PWA] 🔄 Mode REPRISE détecté: upload ${uploadState.uploadId}, job ${uploadState.jobId}`);
            showStatus('Reprise du transfert...', 'warning');

            const resumeResponse = await fetch(`${config.serverUrl}/api/uploads/${uploadState.uploadId}/resume`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-API-Token': config.apiToken
                }
            });

            if (!resumeResponse.ok) {
                // v11.5.2: Ne plus créer de nouveau job en fallback (alignement macOS)
                const errorData = await resumeResponse.json().catch(() => ({}));
                const errorMsg = errorData.detail || `Erreur ${resumeResponse.status}`;
                console.error(`❌ Reprise échouée: ${errorMsg}`);
                showStatus(`Impossible de reprendre le transfert: ${errorMsg}`, 'error');
                throw new Error(`Reprise échouée: ${errorMsg}`);
            }

            initData = await resumeResponse.json();
            if (initData.status === 'resumable') {
                uploadState.uploadId = initData.upload_id;
                uploadState.jobId = initData.job_id;
                uploadState.currentFileIndex = initData.current_file_index || 0;
                uploadState.completedFiles = initData.completed_files || [];
                console.log(`=== REPRISE UPLOAD ===`);
                console.log(`Upload ID: ${initData.upload_id}, Job ID: ${initData.job_id}`);
                console.log(`Fichiers complétés: ${initData.completed_files?.length || 0}/${initData.total_files}`);
            } else {
                // v11.5.2: Erreur claire si le serveur refuse la reprise
                console.error(`❌ Upload non resumable: ${initData.status}`);
                const reason = initData.message || initData.status;
                showStatus(`Impossible de reprendre: ${reason}`, 'error');
                throw new Error(`Upload non resumable: ${reason}`);
            }
        }

        // Nouveau upload si pas en mode reprise
        if (!uploadState.isResuming || !uploadState.uploadId) {
            // Vérifier blocage device
            if (OGMIT.isDeviceBlocked) {
                throw new Error('Vous êtes temporairement bloqué par un administrateur');
            }

            const initResponse = await fetch(`${config.serverUrl}/api/uploads/init`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-API-Token': config.apiToken
                },
                body: JSON.stringify({
                    project_name: config.projectName,
                    cadreur: config.cadreur,
                    camera: config.camera,
                    shoot_date: config.shootDate,
                    total_files: filesManifest.length,
                    total_size: manifestTotalBytes,
                    client_id: generateClientId(),
                    device_id: OGMIT.deviceInfo?.device_id,
                    local_ip: OGMIT.deviceInfo?.local_ip,
                    session_id: OGMIT.deviceInfo?.session_id,
                    files_manifest: filesManifest,
                    signature: cardSignature
                })
            });

            if (!initResponse.ok) {
                const error = await initResponse.json();
                throw new Error(error.detail || 'Erreur initialisation');
            }

            initData = await initResponse.json();
            uploadState.uploadId = initData.upload_id;
            uploadState.jobId = initData.job_id;
            uploadState.currentFileIndex = 0;
            uploadState.completedFiles = [];
        }

        uploadState.cardSignature = cardSignature;
        uploadState.quickManifest = quickManifest;
        uploadState.totalBytes = manifestTotalBytes;

        console.log('Upload initialized:', initData, `(${filesManifest.length} fichiers, ${formatBytes(manifestTotalBytes)})`);

        // Démarrer le polling des ordres
        startCommandPolling();

        // Sauvegarder l'état pour reprise
        saveUploadState();

        // ============================================================
        // ÉTAPE 4: Upload des fichiers
        // ============================================================
        const manifestByPath = {};
        for (const item of filesManifest) {
            manifestByPath[item.path] = item;
        }

        const completedFilesSet = new Set(uploadState.completedFiles || []);
        let skippedCount = 0;
        let skippedBytes = 0;

        if (uploadState.isResuming) {
            uploadState.resumeStartTime = Date.now();
            console.log(`=== BOUCLE UPLOAD (MODE REPRISE) ===`);
            console.log(`Fichiers dans completedFilesSet: ${completedFilesSet.size}`);
        }

        for (let i = 0; i < uploadState.files.length; i++) {
            if (uploadState.isCancelled) break;

            const file = uploadState.files[i];
            const filePath = file.webkitRelativePath || file.name;

            // Ignorer les fichiers pas dans le manifest
            const manifestItem = manifestByPath[filePath];
            if (!manifestItem) {
                console.log(`Fichier ignoré (pas dans manifest): ${filePath}`);
                continue;
            }

            // En mode reprise, sauter les fichiers déjà complétés
            if (uploadState.isResuming && completedFilesSet.has(filePath)) {
                console.log(`✓ Fichier SAUTÉ (déjà uploadé): ${filePath}`);
                skippedCount++;
                skippedBytes += file.size;
                uploadState.uploadedBytes += file.size;
                uploadState.skippedBytes = (uploadState.skippedBytes || 0) + file.size;
                continue;
            }

            uploadState.currentFileIndex = i;
            await uploadFile(file, manifestItem);

            uploadState.currentFileIndex = i + 1;
            saveUploadState();
        }

        if (skippedCount > 0) {
            console.log(`=== RÉSUMÉ REPRISE ===`);
            console.log(`Fichiers sautés: ${skippedCount}, Données économisées: ${formatBytes(skippedBytes)}`);
        }

        // ============================================================
        // ÉTAPE 5: Finalisation
        // ============================================================
        if (!uploadState.isCancelled) {
            await completeUpload(filesManifest);
        }

    } catch (error) {
        console.error('Upload error:', error);
        stopCommandPolling();
        uploadState.isUploading = false;

        // v13.2: Désactiver le wake lock en cas d'erreur
        if (OGMIT.disableWakeLock) {
            OGMIT.disableWakeLock();
        }

        // Notifier le serveur de l'erreur
        if (uploadState.uploadId) {
            try {
                await fetch(`${config.serverUrl}/api/uploads/${uploadState.uploadId}/error`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-API-Token': config.apiToken
                    },
                    body: JSON.stringify({
                        error_message: error.message,
                        current_file_index: uploadState.currentFileIndex,
                        uploaded_bytes: uploadState.uploadedBytes
                    })
                });
            } catch (reportError) {
                console.warn('Impossible de signaler erreur au serveur:', reportError);
            }
        }

        // Si CORRUPTED, afficher section dédiée
        if (uploadState.status === 'CORRUPTED') {
            OGMIT.showCorruptedSection(error.message);
            return;
        }

        // Proposer de reprendre
        const errorMsg = error.message.includes('fetch')
            ? 'Connexion perdue. Cliquez sur Reprendre quand le réseau est rétabli.'
            : error.message;

        showStatus(`Erreur: ${errorMsg}`, 'error');

        // Conserver la barre de progression
        const currentProgress = (uploadState.uploadedBytes / uploadState.totalBytes) * 100;
        document.getElementById('progressBar').style.width = `${currentProgress}%`;
        document.getElementById('progressBar').textContent = `ERREUR - ${Math.round(currentProgress)}%`;
        document.getElementById('progressBar').style.backgroundColor = '#dc3545';

        // Boutons de reprise
        const pauseBtn = document.getElementById('pauseBtn');
        pauseBtn.textContent = '▶️ Reprendre';
        pauseBtn.onclick = () => retryUpload();
        pauseBtn.disabled = false;
    }
}

// ============================================================
// UPLOAD D'UN FICHIER
// ============================================================

async function uploadFile(file, manifestItem) {
    const { config, uploadState, fetchWithRetry, formatBytes } = OGMIT;
    const filePath = file.webkitRelativePath || file.name;
    const totalChunks = Math.ceil(file.size / OGMIT.CHUNK_SIZE);

    document.getElementById('currentFileName').textContent = filePath;

    // Upload chunk par chunk
    for (let chunkIndex = 0; chunkIndex < totalChunks; chunkIndex++) {
        // Vérifier pause/cancel
        while (uploadState.isPaused) {
            await new Promise(resolve => setTimeout(resolve, 100));
        }
        if (uploadState.isCancelled) return;

        const start = chunkIndex * OGMIT.CHUNK_SIZE;
        const end = Math.min(start + OGMIT.CHUNK_SIZE, file.size);
        const chunk = file.slice(start, end);

        await uploadChunkWithRetry(chunk, filePath, chunkIndex, totalChunks);

        uploadState.uploadedBytes += (end - start);
        OGMIT.updateProgressUI();
    }

    // Vérification fichier côté serveur
    const fileSizeGB = file.size / (1024 * 1024 * 1024);
    if (fileSizeGB > 1) {
        document.getElementById('currentFileName').textContent =
            `Vérification: ${filePath} (${fileSizeGB.toFixed(1)} GB)...`;
    }

    const completeResponse = await fetchWithRetry(
        `${config.serverUrl}/api/uploads/${uploadState.uploadId}/complete-file`,
        {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-API-Token': config.apiToken
            },
            body: JSON.stringify({
                file_path: filePath,
                total_chunks: totalChunks,
                expected_hash: manifestItem.xxhash64,
                expected_size: file.size
            })
        },
        {
            timeout: 60000,
            context: `Vérification ${filePath.split('/').pop()}`
        }
    );

    const completeResult = await completeResponse.json();

    if (completeResult.status === 'error' || completeResult.verified === false) {
        const errorMsg = `Erreur vérification serveur pour ${filePath}: ` +
                         (completeResult.error || 'Hash ou taille incorrect');
        console.error(errorMsg);
        throw new Error(errorMsg);
    }

    console.log(`Fichier vérifié serveur: ${filePath} (hash: ${completeResult.hash})`);
}

// ============================================================
// UPLOAD D'UN CHUNK AVEC RETRY
// ============================================================

async function uploadChunkWithRetry(chunk, filePath, chunkIndex, totalChunks) {
    const { config, uploadState, showStatus } = OGMIT;
    const CHUNK_TIMEOUT_MS = 300000;  // 5 minutes par chunk

    for (let attempt = 0; attempt < OGMIT.RETRY_ATTEMPTS; attempt++) {
        // v11.5.3: Vérifier si annulé/bloqué AVANT chaque tentative
        if (uploadState.isCancelled || OGMIT.isDeviceBlocked) {
            console.log(`[PWA] ⏹️ Upload interrompu (cancelled=${uploadState.isCancelled}, blocked=${OGMIT.isDeviceBlocked})`);
            throw new Error('Upload interrompu');
        }

        const controller = new AbortController();
        // v11.5.3: Stocker le controller pour pouvoir l'aborter depuis le heartbeat
        uploadState.abortController = controller;
        const timeoutId = setTimeout(() => controller.abort(), CHUNK_TIMEOUT_MS);

        try {
            const filePathBase64 = btoa(unescape(encodeURIComponent(filePath)));
            const response = await fetch(
                `${config.serverUrl}/api/uploads/${uploadState.uploadId}/chunk`,
                {
                    method: 'POST',
                    headers: {
                        'X-API-Token': config.apiToken,
                        'X-File-Path-B64': filePathBase64,
                        'X-Chunk-Index': chunkIndex.toString(),
                        'X-Total-Chunks': totalChunks.toString()
                    },
                    body: chunk,
                    signal: controller.signal
                }
            );

            clearTimeout(timeoutId);
            uploadState.abortController = null;  // Nettoyer après succès

            if (!response.ok) {
                const errorText = await response.text().catch(() => '');
                throw new Error(`HTTP ${response.status}: ${errorText}`);
            }

            return await response.json();

        } catch (error) {
            clearTimeout(timeoutId);
            uploadState.abortController = null;  // Nettoyer après erreur

            // v11.5.3: Si bloqué ou annulé pendant le fetch, sortir immédiatement
            if (uploadState.isCancelled || OGMIT.isDeviceBlocked) {
                console.log(`[PWA] ⏹️ Upload interrompu pendant fetch`);
                throw new Error('Upload interrompu');
            }

            let errorMsg = error.message;
            if (error.name === 'AbortError') {
                // Vérifier si c'est un abort dû au blocage
                if (OGMIT.isDeviceBlocked) {
                    throw new Error('Upload interrompu - device bloqué');
                }
                errorMsg = `Timeout (${CHUNK_TIMEOUT_MS / 1000}s) - connexion trop lente`;
            } else if (error.message.includes('fetch')) {
                errorMsg = 'Connexion perdue - vérifiez votre réseau';
            }

            console.warn(`Chunk ${chunkIndex}/${totalChunks} tentative ${attempt + 1}/${OGMIT.RETRY_ATTEMPTS} échouée:`, errorMsg);

            if (attempt < OGMIT.RETRY_ATTEMPTS - 1) {
                const delay = Math.min(OGMIT.RETRY_DELAY_BASE * Math.pow(2, attempt), OGMIT.RETRY_DELAY_MAX);
                console.log(`Nouvelle tentative dans ${delay / 1000}s...`);
                showStatus(`Reconnexion... (${attempt + 1}/${OGMIT.RETRY_ATTEMPTS})`, 'warning');
                document.getElementById('currentFileName').textContent =
                    `Reconnexion en cours... Prochaine tentative dans ${delay / 1000}s`;
                await new Promise(resolve => setTimeout(resolve, delay));
                document.getElementById('currentFileName').textContent = filePath;
            } else {
                throw new Error(`Échec upload chunk ${chunkIndex}: ${errorMsg}`);
            }
        }
    }
}

// ============================================================
// FINALISATION DE L'UPLOAD
// ============================================================

async function completeUpload(filesManifest) {
    const { config, uploadState, fetchWithRetry, showSection, showStatus, hideStatus, formatBytes,
            stopCommandPolling, clearUploadState } = OGMIT;

    stopCommandPolling();

    // État transitoire
    uploadState.status = 'TRANSFER_COMPLETE';
    document.getElementById('progressBar').style.width = '100%';
    document.getElementById('progressBar').textContent = 'Transfert terminé';
    document.getElementById('currentFileName').textContent = 'Vérification en cours...';
    showStatus('Vérification des fichiers...', 'warning');

    uploadState.status = 'VERIFYING_SERVER';
    document.getElementById('progressBar').classList.add('verifying');
    document.getElementById('progressBar').textContent = 'Vérification...';

    const response = await fetchWithRetry(
        `${config.serverUrl}/api/uploads/${uploadState.uploadId}/complete`,
        {
            method: 'POST',
            headers: { 'X-API-Token': config.apiToken }
        },
        {
            timeout: 120000,
            context: 'Finalisation transfert'
        }
    );

    document.getElementById('progressBar').classList.remove('verifying');

    if (!response.ok) {
        throw new Error('Erreur finalisation');
    }

    const data = await response.json();
    console.log('Upload completed:', data);

    if (data.status === 'incomplete') {
        uploadState.status = 'CORRUPTED';
        throw new Error(`Fichiers incomplets: ${data.completed}/${data.total}`);
    }
    if (data.status === 'error') {
        uploadState.status = 'CORRUPTED';
        throw new Error(data.error || 'Erreur serveur lors de la finalisation');
    }

    uploadState.status = 'VERIFIED_OK';

    // Enregistrer dans l'historique local
    recordUpload(filesManifest, config.projectName, config.cadreur, config.camera, config.shootDate);

    // Enregistrer la carte dans l'index serveur
    // v12.3: Utiliser fullManifest (manifest COMPLET) au lieu de quickManifest
    // qui peut être filtré en mode DELTA. Cela garantit que l'anchor_hash
    // sera calculé correctement côté serveur pour les futures détections.
    const manifestForRegistration = uploadState.fullManifest || uploadState.quickManifest;
    if (manifestForRegistration && manifestForRegistration.length > 0) {
        try {
            const cardId = `${data.job_id || uploadState.uploadId}_${uploadState.cardSignature?.substring(0, 16) || Date.now()}`;

            const registerResponse = await fetch(`${config.serverUrl}/api/cards/register-v2`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-API-Token': config.apiToken
                },
                body: JSON.stringify({
                    card_id: cardId,
                    files: manifestForRegistration.map(qm => ({
                        path: qm.path,
                        size: qm.size,
                        quick_hash: qm.quick_hash
                    })),
                    project_name: config.projectName,
                    cadreur: config.cadreur,
                    camera: config.camera,
                    shoot_date: config.shootDate,
                    source: 'pwa'
                })
            });

            if (registerResponse.ok) {
                const regData = await registerResponse.json();
                console.log(`✅ Carte indexée: ${regData.files_indexed || manifestForRegistration.length} fichiers (manifest complet)`);
            }
        } catch (regError) {
            console.warn('Erreur indexation carte (non bloquant):', regError);
        }
    }

    // Sauvegarder stats avant nettoyage
    const finalStats = {
        filesCount: uploadState.files.length,
        totalBytes: uploadState.totalBytes,
        finalPath: data.final_path || config.projectName
    };

    clearUploadState();

    // v13.2: Désactiver le wake lock après succès
    if (OGMIT.disableWakeLock) {
        OGMIT.disableWakeLock();
    }

    // Afficher succès
    showSection('completeSection');
    hideStatus(); // v13.1.1: Cacher le message "Vérification des fichiers..."
    document.getElementById('completeSummary').textContent =
        `${finalStats.filesCount} fichiers (${formatBytes(finalStats.totalBytes)}) transférés vers le serveur.`;

    // Notification navigateur
    if ('Notification' in window && Notification.permission === 'granted') {
        try {
            if ('serviceWorker' in navigator && navigator.serviceWorker.controller) {
                navigator.serviceWorker.ready.then(registration => {
                    registration.showNotification('O-GMIT - Transfert terminé ✅', {
                        body: `${finalStats.filesCount} fichiers vérifiés sans corruption`
                    });
                });
            } else {
                new Notification('O-GMIT - Transfert terminé ✅', {
                    body: `${finalStats.filesCount} fichiers vérifiés sans corruption`
                });
            }
        } catch (e) {
            console.log('Notification non disponible:', e.message);
        }
    }
}

// ============================================================
// RETRY UPLOAD (après erreur)
// ============================================================

async function retryUpload() {
    const { config, uploadState, initXXHash, computeQuickManifest,
            showStatus, startCommandPolling, stopCommandPolling, saveUploadState } = OGMIT;

    // v11.5.3: Si pas d'uploadId valide, recommencer un nouvel upload complet
    if (!uploadState.uploadId) {
        console.log('[PWA] ⚠️ Pas d\'uploadId - redémarrage complet de l\'upload');
        showStatus('Redémarrage du transfert...', 'warning');

        // Reset l'état pour un nouvel upload
        uploadState.currentFileIndex = 0;
        uploadState.uploadedBytes = 0;
        uploadState.isResuming = false;

        // Relancer startUpload qui va créer un nouvel uploadId
        await startUpload();
        return;
    }

    console.log('Reprise upload depuis fichier', uploadState.currentFileIndex);

    uploadState.isUploading = true;
    uploadState.isPaused = false;
    uploadState.isCancelled = false;

    // Reset l'affichage
    document.getElementById('progressBar').style.backgroundColor = '';
    document.getElementById('pauseBtn').textContent = 'Pause';
    document.getElementById('pauseBtn').onclick = togglePause;

    startCommandPolling();

    try {
        showStatus('Reprise en cours...', 'warning');

        let quickManifest = uploadState.quickManifest;
        if (!quickManifest) {
            await initXXHash();
            quickManifest = await computeQuickManifest();
            uploadState.quickManifest = quickManifest;
        }

        const filesManifest = quickManifest.map(qm => ({
            path: qm.path,
            size: qm.size,
            xxhash64: qm.quick_hash
        }));

        const manifestByPath = {};
        for (const item of filesManifest) {
            manifestByPath[item.path] = item;
        }

        for (let i = uploadState.currentFileIndex; i < uploadState.files.length; i++) {
            if (uploadState.isCancelled) break;

            const file = uploadState.files[i];
            const filePath = file.webkitRelativePath || file.name;

            const manifestItem = manifestByPath[filePath];
            if (!manifestItem) {
                console.log(`Fichier ignoré (reprise): ${filePath}`);
                continue;
            }

            uploadState.currentFileIndex = i;
            await uploadFile(file, manifestItem);

            uploadState.currentFileIndex = i + 1;
            saveUploadState();
        }

        if (!uploadState.isCancelled) {
            await completeUpload(filesManifest);
        }

    } catch (error) {
        console.error('Retry error:', error);
        stopCommandPolling();
        uploadState.isUploading = false;

        const errorMsg = error.message.includes('fetch')
            ? 'Connexion perdue. Cliquez sur Reprendre quand le réseau est rétabli.'
            : error.message;

        showStatus(`Erreur: ${errorMsg}`, 'error');

        const currentProgress = (uploadState.uploadedBytes / uploadState.totalBytes) * 100;
        document.getElementById('progressBar').style.width = `${currentProgress}%`;
        document.getElementById('progressBar').textContent = `ERREUR - ${Math.round(currentProgress)}%`;
        document.getElementById('progressBar').style.backgroundColor = '#dc3545';

        document.getElementById('pauseBtn').textContent = '▶️ Reprendre';
        document.getElementById('pauseBtn').onclick = () => retryUpload();
    }
}

// ============================================================
// CONTRÔLES: PAUSE / CANCEL / RESET
// ============================================================

function togglePause() {
    // v11.5.4: Accès direct à OGMIT pour éviter problèmes de référence
    const uploadState = OGMIT.uploadState;
    const syncStatusToServer = OGMIT.syncStatusToServer;
    const showPersistentAdminMessage = OGMIT.showPersistentAdminMessage;

    console.log('[PWA] togglePause appelé:', {
        uploadId: uploadState.uploadId,
        isPaused: uploadState.isPaused,
        isUploading: uploadState.isUploading,
        pausedByAdmin: uploadState.pausedByAdmin
    });

    // Vérifier si pause admin
    if (uploadState.pausedByAdmin && uploadState.isPaused) {
        showPersistentAdminMessage('Transfert mis en pause par un administrateur. Veuillez patienter.');
        return;
    }

    // Basculer l'état de pause
    OGMIT.uploadState.isPaused = !OGMIT.uploadState.isPaused;
    const newPauseState = OGMIT.uploadState.isPaused;

    console.log('[PWA] Nouvel état isPaused:', newPauseState);

    document.getElementById('pauseBtn').textContent = newPauseState ? 'Reprendre' : 'Pause';

    // Synchroniser avec le serveur si on a un uploadId
    if (uploadState.uploadId) {
        const newStatus = newPauseState ? 'PAUSED' : 'RUNNING';
        console.log('[PWA] Envoi syncStatusToServer:', newStatus);
        syncStatusToServer(newStatus);
    } else {
        console.warn('[PWA] ⚠️ togglePause: pas d\'uploadId, sync ignorée');
    }
}

async function cancelUpload() {
    const { uploadState, showSection, showStatus, stopCommandPolling, syncStatusToServer } = OGMIT;

    if (confirm('Voulez-vous vraiment annuler le transfert ?')) {
        uploadState.isCancelled = true;
        uploadState.isUploading = false;

        // v13.2: Désactiver le wake lock
        if (OGMIT.disableWakeLock) {
            OGMIT.disableWakeLock();
        }

        // Synchroniser AVANT d'arrêter le polling
        if (uploadState.uploadId) {
            try {
                await syncStatusToServer('CANCELLED');
                console.log('[PWA] ✅ Annulation utilisateur confirmée au serveur');
            } catch (e) {
                console.error('[PWA] ❌ Erreur confirmation annulation:', e);
            }
        }

        stopCommandPolling();

        showSection('uploadSection');
        showStatus('Upload annulé - vous pourrez reprendre plus tard', 'warning');
    }
}

function resetUploader() {
    const { stopCommandPolling, showSection, showStatus, clearUploadState } = OGMIT;

    // v11.5.3: Toujours autoriser le reset, même après annulation admin
    // L'utilisateur doit pouvoir relancer un nouvel upload
    if (OGMIT.uploadState.cancelledByAdmin) {
        console.log('[PWA] Reset après annulation admin - autorisé pour nouvel upload');
    }

    // v13.2: Désactiver le wake lock
    if (OGMIT.disableWakeLock) {
        OGMIT.disableWakeLock();
    }

    stopCommandPolling();

    // Reset COMPLET de l'état (y compris tous les flags admin)
    OGMIT.uploadState = {
        files: [],
        uploadId: null,
        jobId: null,
        isPaused: false,
        isCancelled: false,
        isUploading: false,
        pausedByAdmin: false,
        cancelledByAdmin: false,  // v11.5.3: Réinitialiser pour permettre nouvel upload
        totalBytes: 0,
        uploadedBytes: 0,
        startTime: null,
        currentFileIndex: 0,
        cardSignature: null,
        quickManifest: null,
        fullManifest: null,  // v12.3: Manifest complet pour enregistrement
        pollingInterval: null,
        isResuming: false,
        completedFiles: [],
        skippedBytes: 0,
        resumeStartTime: null,
        currentSpeed: 0,
        status: null,
        corruptedFiles: null,
        isRepairing: false,
        abortController: null
    };

    // Nettoyer le localStorage
    if (clearUploadState) {
        clearUploadState();
    }

    // Reset UI
    document.getElementById('fileList').innerHTML = '';
    document.getElementById('fileSummary').textContent = '';
    document.getElementById('startUploadBtn').disabled = true;
    document.getElementById('clearListBtn').style.display = 'none';
    document.getElementById('folderInput').value = '';
    document.getElementById('filesInput').value = '';

    // Reset barre de progression
    const progressBar = document.getElementById('progressBar');
    if (progressBar) {
        progressBar.style.width = '0%';
        progressBar.textContent = '0%';
        progressBar.style.backgroundColor = '';
        progressBar.classList.remove('verifying');
    }

    showSection('uploadSection');
    showStatus('Prêt pour un nouvel upload', 'info');
}

function abandonUpload() {
    const { uploadState, showSection, showStatus, saveUploadState } = OGMIT;

    if (confirm('Voulez-vous vraiment abandonner ce transfert ?\n\nVous pourrez le reprendre plus tard.')) {
        saveUploadState();
        uploadState.isUploading = false;
        uploadState.isPaused = false;
        uploadState.isCancelled = true;

        showSection('uploadSection');
        showStatus('Transfert abandonné - Vous pouvez le reprendre plus tard', 'warning');

        document.getElementById('progressBar').style.backgroundColor = '';
        document.getElementById('progressBar').style.width = '0%';
        document.getElementById('progressBar').textContent = '';
        document.getElementById('pauseBtn').textContent = 'Pause';
        document.getElementById('pauseBtn').onclick = togglePause;
    }
}

// ============================================================
// HELPERS
// ============================================================

function generateClientId() {
    return 'pwa_' + Math.random().toString(36).substr(2, 9) + '_' + Date.now().toString(36);
}

function resetUploadState() {
    const { uploadState, showSection } = OGMIT;

    uploadState.files = [];
    uploadState.totalBytes = 0;
    uploadState.isUploading = false;
    uploadState.uploadId = null;
    uploadState.jobId = null;
    uploadState.cardSignature = null;
    uploadState.quickManifest = null;

    // Reset UI
    document.getElementById('progressBar').style.width = '0%';
    document.getElementById('progressBar').textContent = '0%';
    document.getElementById('progressBar').classList.remove('verifying');
    document.getElementById('currentFileName').textContent = '-';
    document.getElementById('statFiles').textContent = '0/0';
    document.getElementById('statSpeed').textContent = '-- MB/s';
    document.getElementById('statEta').textContent = '--:--';

    document.getElementById('fileList').innerHTML = '';
    document.getElementById('fileSummary').textContent = '';
    document.getElementById('startUploadBtn').disabled = true;
    document.getElementById('clearListBtn').style.display = 'none';

    document.getElementById('folderInput').value = '';
    document.getElementById('filesInput').value = '';
}

// Exporter pour les autres modules
window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, {
    processSelectedFiles,  // v11.5.1: Fonction manquante après refactoring
    startUpload,
    uploadFile,
    uploadChunkWithRetry,
    completeUpload,
    retryUpload,
    togglePause,
    cancelUpload,
    resetUploader,
    abandonUpload,
    generateClientId,
    resetUploadState
});
