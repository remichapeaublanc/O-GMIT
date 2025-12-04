/**
 * O-GMIT PWA - Device Identification & History
 * Module: device.js
 *
 * Contient:
 * - Identification device (fingerprint)
 * - Détection de doublons (historique local)
 * - Sauvegarde/restauration état upload
 * - Vérification upload resumable
 */

// ============================================================
// IDENTIFICATION DEVICE
// ============================================================

// Cache des infos device
let deviceInfo = {
    device_id: null,
    local_ip: null,
    session_id: null
};

/**
 * Initialise les informations du device.
 */
async function initDeviceInfo() {
    // Session ID persistant dans localStorage
    deviceInfo.session_id = getOrCreateSessionId();

    // Fingerprint device (hash de caractéristiques stables)
    deviceInfo.device_id = await generateDeviceFingerprint();

    // IP locale récupérée depuis le serveur
    deviceInfo.local_ip = 'pending';

    console.log('Device info:', deviceInfo);
    return deviceInfo;
}

function getOrCreateSessionId() {
    let sessionId = localStorage.getItem('ogmit_session_id');
    if (!sessionId) {
        sessionId = 'sess_' + Math.random().toString(36).substr(2, 12);
        localStorage.setItem('ogmit_session_id', sessionId);
    }
    return sessionId;
}

async function generateDeviceFingerprint() {
    // Vérifier si on a déjà un fingerprint en cache
    const cached = localStorage.getItem('ogmit_device_fingerprint');
    if (cached) {
        return cached;
    }

    const components = [
        navigator.userAgent,
        navigator.language,
        (navigator.languages || []).join(','),
        screen.width + 'x' + screen.height + 'x' + screen.colorDepth,
        Intl.DateTimeFormat().resolvedOptions().timeZone,
        navigator.hardwareConcurrency || 0,
        navigator.maxTouchPoints || 0,
        navigator.deviceMemory || 'unknown',
        getWebGLInfo()
    ];

    // Hash simple des composants
    const fingerprint = 'fp_' + hashString(components.join('|'));

    // Sauvegarder pour consistance
    localStorage.setItem('ogmit_device_fingerprint', fingerprint);

    return fingerprint;
}

function getWebGLInfo() {
    try {
        const canvas = document.createElement('canvas');
        const gl = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
        if (!gl) return 'no-webgl';

        const debugInfo = gl.getExtension('WEBGL_debug_renderer_info');
        if (!debugInfo) return 'webgl-no-debug';

        const vendor = gl.getParameter(debugInfo.UNMASKED_VENDOR_WEBGL);
        const renderer = gl.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL);
        return vendor + '|' + renderer;
    } catch (e) {
        return 'webgl-error';
    }
}

function hashString(str) {
    // Hash simple (djb2)
    let hash = 5381;
    for (let i = 0; i < str.length; i++) {
        hash = ((hash << 5) + hash) + str.charCodeAt(i);
        hash = hash & hash;
    }
    return Math.abs(hash).toString(36).substr(0, 10);
}

// ============================================================
// DÉTECTION DOUBLONS - Historique des uploads
// ============================================================

function getUploadHistory() {
    try {
        const history = localStorage.getItem('ogmit_upload_history');
        return history ? JSON.parse(history) : { uploads: [] };
    } catch (e) {
        console.warn('Erreur lecture historique:', e);
        return { uploads: [] };
    }
}

function saveUploadHistory(history) {
    try {
        localStorage.setItem('ogmit_upload_history', JSON.stringify(history));
    } catch (e) {
        console.warn('Erreur sauvegarde historique:', e);
    }
}

function cleanOldHistory() {
    const history = getUploadHistory();
    const cutoffDate = Date.now() - (OGMIT.DUPLICATE_HISTORY_DAYS * 24 * 60 * 60 * 1000);
    history.uploads = history.uploads.filter(u => u.timestamp > cutoffDate);
    saveUploadHistory(history);
}

function recordUpload(filesManifest, projectName, cadreur, camera, shootDate) {
    const history = getUploadHistory();

    // Créer une signature unique pour cet ensemble de fichiers
    const signature = filesManifest.map(f => f.xxhash64).sort().join('|');

    history.uploads.push({
        signature: signature,
        files: filesManifest.map(f => ({ path: f.path, hash: f.xxhash64, size: f.size })),
        project: projectName,
        cadreur: cadreur,
        camera: camera,
        shootDate: shootDate,
        timestamp: Date.now(),
        date: new Date().toISOString()
    });

    saveUploadHistory(history);
}

function checkForDuplicates(filesManifest) {
    const history = getUploadHistory();

    // Signature de l'upload actuel
    const currentSignature = filesManifest.map(f => f.xxhash64).sort().join('|');

    // Chercher une correspondance exacte
    const exactMatch = history.uploads.find(u => u.signature === currentSignature);
    if (exactMatch) {
        return {
            type: 'exact',
            match: exactMatch,
            message: `Ces fichiers ont déjà été uploadés le ${new Date(exactMatch.timestamp).toLocaleDateString('fr-FR')} ` +
                     `(${exactMatch.project}, ${exactMatch.cadreur}, ${exactMatch.shootDate})`
        };
    }

    // Chercher des fichiers individuels déjà uploadés
    const currentHashes = new Set(filesManifest.map(f => f.xxhash64));
    const duplicateFiles = [];

    for (const upload of history.uploads) {
        for (const file of upload.files) {
            if (currentHashes.has(file.hash)) {
                duplicateFiles.push({
                    path: filesManifest.find(f => f.xxhash64 === file.hash)?.path || file.path,
                    originalPath: file.path,
                    uploadDate: new Date(upload.timestamp).toLocaleDateString('fr-FR'),
                    project: upload.project
                });
            }
        }
    }

    if (duplicateFiles.length > 0) {
        // Dédupliquer par hash
        const uniqueDuplicates = [];
        const seenPaths = new Set();
        for (const dup of duplicateFiles) {
            if (!seenPaths.has(dup.path)) {
                seenPaths.add(dup.path);
                uniqueDuplicates.push(dup);
            }
        }

        return {
            type: 'partial',
            files: uniqueDuplicates,
            message: `${uniqueDuplicates.length} fichier(s) sur ${filesManifest.length} semblent avoir déjà été uploadés`
        };
    }

    return null;
}

async function confirmDuplicateUpload(duplicateInfo) {
    return new Promise((resolve) => {
        let message = '';

        if (duplicateInfo.type === 'exact') {
            message = `ATTENTION: Upload potentiellement en double!\n\n` +
                      `${duplicateInfo.message}\n\n` +
                      `Voulez-vous quand même uploader ces fichiers?`;
        } else {
            message = `ATTENTION: Fichiers potentiellement déjà uploadés!\n\n` +
                      `${duplicateInfo.message}:\n`;

            const filesToShow = duplicateInfo.files.slice(0, 5);
            for (const file of filesToShow) {
                message += `  - ${file.path} (uploadé le ${file.uploadDate})\n`;
            }
            if (duplicateInfo.files.length > 5) {
                message += `  ... et ${duplicateInfo.files.length - 5} autre(s)\n`;
            }

            message += `\nVoulez-vous quand même uploader ces fichiers?`;
        }

        resolve(confirm(message));
    });
}

// ============================================================
// REPRISE UPLOAD - Sauvegarde et restauration d'état
// ============================================================

function saveUploadState() {
    const { uploadState, config } = OGMIT;

    if (!uploadState.uploadId) return;

    const stateToSave = {
        uploadId: uploadState.uploadId,
        config: { ...config },
        totalFiles: uploadState.files.length,
        totalBytes: uploadState.totalBytes,
        currentFileIndex: uploadState.currentFileIndex,
        uploadedBytes: uploadState.uploadedBytes,
        timestamp: Date.now()
    };

    try {
        localStorage.setItem('ogmit_upload_state', JSON.stringify(stateToSave));
        console.log('État upload sauvegardé');
    } catch (e) {
        console.warn('Impossible de sauvegarder l\'état upload:', e);
    }
}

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

    try {
        localStorage.removeItem('ogmit_upload_state');
    } catch (e) {
        console.warn('Impossible de supprimer l\'état upload:', e);
    }
}

function getSavedUploadState() {
    try {
        const saved = localStorage.getItem('ogmit_upload_state');
        if (!saved) return null;

        const state = JSON.parse(saved);

        // Vérifier que l'état n'est pas trop ancien (4h max)
        if (Date.now() - state.timestamp > 4 * 60 * 60 * 1000) {
            clearUploadState();
            return null;
        }

        return state;
    } catch (e) {
        console.warn('Erreur lecture état upload:', e);
        return null;
    }
}

async function checkForResumableUpload() {
    const savedState = getSavedUploadState();
    if (!savedState) return false;

    try {
        const response = await fetch(
            `${savedState.config.serverUrl}/api/uploads/${savedState.uploadId}/status`,
            { headers: { 'X-API-Token': savedState.config.apiToken } }
        );

        if (!response.ok) {
            clearUploadState();
            return false;
        }

        const status = await response.json();

        if (status.status === 'completed' || status.status === 'error') {
            clearUploadState();
            return false;
        }

        // Construire le nom du dossier attendu
        const savedConfig = savedState.config || {};
        const folderName = [
            savedConfig.cadreur,
            savedConfig.camera,
            savedConfig.shootDate
        ].filter(Boolean).join('_') || savedConfig.projectName || 'dossier inconnu';

        const progressPercent = status.progress_percent || 0;
        const completedCount = status.completed_count ?? status.completed_files?.length ?? 0;
        const totalFiles = status.total_files || savedState.totalFiles;

        const doResume = confirm(
            `Un upload interrompu a été détecté:\n\n` +
            `Dossier: ${folderName}\n` +
            `Fichiers: ${completedCount}/${totalFiles} complétés\n` +
            `Progrès: ${progressPercent}%\n\n` +
            `Voulez-vous reprendre cet upload?`
        );

        if (doResume) {
            // Restaurer la config
            OGMIT.config = { ...savedState.config };
            document.getElementById('serverUrl').value = OGMIT.config.serverUrl;
            document.getElementById('apiToken').value = OGMIT.config.apiToken;
            document.getElementById('projectName').value = OGMIT.config.projectName;

            // Pré-remplir les métadonnées
            if (OGMIT.config.cadreur) {
                const cadreurSelect = document.getElementById('cadreur');
                if (cadreurSelect) cadreurSelect.value = OGMIT.config.cadreur;
            }
            if (OGMIT.config.camera) {
                const cameraSelect = document.getElementById('camera');
                if (cameraSelect) cameraSelect.value = OGMIT.config.camera;
            }
            if (OGMIT.config.shootDate) {
                const dateInput = document.getElementById('shootDate');
                if (dateInput) dateInput.value = OGMIT.config.shootDate;
            }

            // Stocker les infos de reprise
            OGMIT.uploadState.uploadId = savedState.uploadId;
            OGMIT.uploadState.isResuming = true;
            OGMIT.uploadState.currentFileIndex = savedState.currentFileIndex || 0;
            OGMIT.uploadState.completedFiles = status.completed_files || [];

            OGMIT.showStatus(`Reprise en attente (${progressPercent}%) - Sélectionnez le dossier "${folderName}"`, 'warning');
            return true;
        } else {
            clearUploadState();
            return false;
        }

    } catch (e) {
        console.warn('Erreur vérification upload resumable:', e);
        clearUploadState();
        return false;
    }
}

// ============================================================
// NOTIFICATIONS
// ============================================================

function requestNotificationPermission() {
    if ('Notification' in window && Notification.permission === 'default') {
        document.addEventListener('click', function askPermission() {
            Notification.requestPermission();
            document.removeEventListener('click', askPermission);
        }, { once: true });
    }
}

// Exporter pour les autres modules
window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, {
    // Device
    get deviceInfo() { return deviceInfo; },
    initDeviceInfo,
    getOrCreateSessionId,
    generateDeviceFingerprint,

    // History
    getUploadHistory,
    saveUploadHistory,
    cleanOldHistory,
    recordUpload,
    checkForDuplicates,
    confirmDuplicateUpload,

    // State
    saveUploadState,
    clearUploadState,
    getSavedUploadState,
    checkForResumableUpload,

    // Notifications
    requestNotificationPermission
});
