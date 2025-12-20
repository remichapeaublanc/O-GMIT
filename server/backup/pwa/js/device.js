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

/**
 * SEC CRIT-03: Génération de fingerprint robuste
 * Combine plusieurs sources pour créer une empreinte unique et stable.
 */
async function generateDeviceFingerprint() {
    // Vérifier si on a déjà un fingerprint en cache
    const cached = localStorage.getItem('ogmit_device_fingerprint');
    if (cached) {
        return cached;
    }

    // SEC CRIT-03: Collecter les composants de fingerprint
    const components = [
        // Navigateur
        navigator.userAgent,
        navigator.language,
        (navigator.languages || []).join(','),
        navigator.platform,
        navigator.vendor || '',

        // Écran
        screen.width + 'x' + screen.height + 'x' + screen.colorDepth,
        screen.availWidth + 'x' + screen.availHeight,
        window.devicePixelRatio || 1,

        // Système
        Intl.DateTimeFormat().resolvedOptions().timeZone,
        new Date().getTimezoneOffset(),
        navigator.hardwareConcurrency || 0,
        navigator.maxTouchPoints || 0,
        navigator.deviceMemory || 'unknown',

        // WebGL (rendu GPU)
        getWebGLInfo(),

        // Canvas fingerprint (unique par navigateur/GPU)
        getCanvasFingerprint(),

        // Audio fingerprint (unique par stack audio)
        await getAudioFingerprint(),

        // Fonctionnalités supportées
        getFeatureFingerprint()
    ];

    // Hash robuste des composants
    const fingerprint = 'fp_' + hashStringRobust(components.join('|'));

    // Sauvegarder pour consistance
    localStorage.setItem('ogmit_device_fingerprint', fingerprint);

    console.log('[SEC] Fingerprint généré avec', components.length, 'composants');
    return fingerprint;
}

/**
 * SEC CRIT-03: WebGL fingerprint (GPU info)
 */
function getWebGLInfo() {
    try {
        const canvas = document.createElement('canvas');
        const gl = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
        if (!gl) return 'no-webgl';

        const debugInfo = gl.getExtension('WEBGL_debug_renderer_info');
        const vendor = debugInfo ? gl.getParameter(debugInfo.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR);
        const renderer = debugInfo ? gl.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);

        // Ajouter les extensions supportées
        const extensions = gl.getSupportedExtensions() || [];
        const extHash = extensions.length + ':' + extensions.slice(0, 5).join(',');

        return vendor + '|' + renderer + '|' + extHash;
    } catch (e) {
        return 'webgl-error';
    }
}

/**
 * SEC CRIT-03: Canvas fingerprint
 * Le rendu canvas est unique par navigateur/GPU.
 */
function getCanvasFingerprint() {
    try {
        const canvas = document.createElement('canvas');
        canvas.width = 200;
        canvas.height = 50;
        const ctx = canvas.getContext('2d');
        if (!ctx) return 'no-canvas';

        // Texte avec différentes polices et effets
        ctx.textBaseline = 'top';
        ctx.font = '14px Arial';
        ctx.fillStyle = '#f60';
        ctx.fillRect(10, 1, 62, 20);

        ctx.fillStyle = '#069';
        ctx.font = '11px Times New Roman';
        ctx.fillText('O-GMIT PWA', 2, 15);

        ctx.fillStyle = 'rgba(102, 204, 0, 0.7)';
        ctx.font = '18px Arial';
        ctx.fillText('🔒', 4, 30);

        // Courbe pour tester le rendu
        ctx.beginPath();
        ctx.arc(50, 25, 10, 0, Math.PI * 2);
        ctx.stroke();

        return hashStringRobust(canvas.toDataURL());
    } catch (e) {
        return 'canvas-error';
    }
}

/**
 * SEC CRIT-03: Audio fingerprint
 * L'AudioContext génère une empreinte unique par stack audio.
 */
async function getAudioFingerprint() {
    try {
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        if (!AudioContext) return 'no-audio';

        const context = new AudioContext();
        const oscillator = context.createOscillator();
        const analyser = context.createAnalyser();
        const gain = context.createGain();
        const compressor = context.createDynamicsCompressor();

        // Configuration
        oscillator.type = 'triangle';
        oscillator.frequency.value = 1000;
        gain.gain.value = 0;  // Muet
        analyser.fftSize = 2048;

        // Chaîne audio
        oscillator.connect(compressor);
        compressor.connect(analyser);
        analyser.connect(gain);
        gain.connect(context.destination);

        oscillator.start(0);

        // Attendre un peu pour que l'audio soit traité
        await new Promise(r => setTimeout(r, 50));

        const dataArray = new Float32Array(analyser.frequencyBinCount);
        analyser.getFloatFrequencyData(dataArray);

        oscillator.stop();
        context.close();

        // Utiliser quelques valeurs du spectre
        const sample = Array.from(dataArray.slice(10, 30)).map(v => v.toFixed(2)).join(',');
        return 'audio:' + hashStringRobust(sample);
    } catch (e) {
        return 'audio-error';
    }
}

/**
 * SEC CRIT-03: Fonctionnalités du navigateur
 */
function getFeatureFingerprint() {
    const features = [
        'localStorage' in window,
        'sessionStorage' in window,
        'indexedDB' in window,
        'WebSocket' in window,
        'Worker' in window,
        'ServiceWorker' in navigator,
        'Notification' in window,
        'geolocation' in navigator,
        'cookieEnabled' in navigator && navigator.cookieEnabled,
        'doNotTrack' in navigator,
        'plugins' in navigator ? navigator.plugins.length : 0,
        'mimeTypes' in navigator ? navigator.mimeTypes.length : 0
    ];
    return features.map(f => f ? '1' : '0').join('');
}

/**
 * SEC CRIT-03: Hash robuste (FNV-1a 32-bit)
 * Plus uniforme que djb2.
 */
function hashStringRobust(str) {
    let hash = 2166136261;  // FNV offset basis
    for (let i = 0; i < str.length; i++) {
        hash ^= str.charCodeAt(i);
        hash = Math.imul(hash, 16777619);  // FNV prime
    }
    // Convertir en base36 pour compacité
    return (hash >>> 0).toString(36).padStart(7, '0');
}

// Legacy: garder l'ancien hashString pour compatibilité
function hashString(str) {
    return hashStringRobust(str).substr(0, 10);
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
