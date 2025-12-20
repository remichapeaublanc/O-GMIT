/**
 * O-GMIT PWA - Application Entry Point
 * Module: app.js
 * Version: 11.5.0
 *
 * Point d'entrée qui:
 * - Charge et initialise xxhash local
 * - Charge les listes de configuration (sans token)
 * - Initialise la date à aujourd'hui
 * - Expose les fonctions globales pour les onclick HTML
 */

const PWA_VERSION = '12.8.0';  // v12.8.0: Migration onclick vers addEventListener (CSP strict)

// ============================================================
// INITIALISATION AU CHARGEMENT
// ============================================================

document.addEventListener('DOMContentLoaded', async function() {
    console.log(`O-GMIT Web Upload v${PWA_VERSION} - Initialisation...`);

    // 1. Attendre que xxhash soit chargé et initialisé
    try {
        await waitForXXHash();
        console.log('✓ xxhash initialisé');
    } catch (err) {
        console.error('✗ Erreur initialisation xxhash:', err);
        showStatus(`Erreur: ${err.message}. Rechargez la page.`, 'error');
        return;
    }

    // 2. Initialiser la date à aujourd'hui (timezone-safe)
    initializeDate();
    console.log('✓ Date initialisée');

    // 3. Auto-détecter le serveur et charger les constantes/listes (sans token)
    try {
        await OGMIT.autoDetectServer();
        console.log('✓ Serveur détecté:', OGMIT.config.serverUrl);

        // v12.6: Charger les constantes centralisées depuis le serveur
        // Si échec, les constantes locales (fallback) seront utilisées
        const constantsLoaded = await OGMIT.loadConstantsFromServer();
        if (constantsLoaded) {
            console.log('✓ Constantes serveur chargées');
        } else {
            console.log('⚠ Constantes locales utilisées (fallback)');
        }

        // Charger les listes (public, pas besoin de token)
        await OGMIT.loadConfigLists();
        console.log('✓ Listes chargées');
    } catch (err) {
        console.warn('Auto-détection échouée:', err.message);
        // Continuer quand même, l'utilisateur pourra entrer le token
    }

    // 4. Restaurer le token sauvegardé si présent (et le valider pour récupérer projectName)
    await restoreSavedToken();

    // v11.5.3: Initialiser deviceInfo et heartbeat TOUJOURS (pas seulement à la validation)
    // IMPORTANT: Doit être fait au démarrage pour que le device_id soit présent dans les jobs
    await OGMIT.initDeviceInfo();
    console.log('[PWA] Device info initialisé:', OGMIT.deviceInfo);

    // Démarrer le heartbeat (même si pas de token, il échouera silencieusement)
    OGMIT.startPwaHeartbeat();

    // 5. Setup des event listeners
    setupEventListeners();

    // 6. Cacher l'overlay de chargement
    const overlay = document.getElementById('loadingOverlay');
    if (overlay) {
        overlay.classList.add('hidden');
    }

    console.log(`O-GMIT Web Upload v${PWA_VERSION} prêt`);
});

// ============================================================
// ATTENDRE XXHASH
// ============================================================

async function waitForXXHash(maxAttempts = 100) {
    // Attendre que xxhash-loader.js ait terminé (flag xxhashLoaded)
    for (let i = 0; i < maxAttempts; i++) {
        // Vérifier si erreur de chargement
        if (window.OGMIT && window.OGMIT.xxhashLoadError) {
            throw new Error(`Erreur chargement xxhash: ${window.OGMIT.xxhashLoadError.message}`);
        }

        // Attendre que xxhashLoaded soit true
        if (window.OGMIT && window.OGMIT.xxhashLoaded === true && typeof window.xxhash === 'function') {
            // Maintenant on peut initialiser xxhash (une seule fois)
            await OGMIT.initXXHash();

            // Debug: vérifier ce qu'on a
            console.log('[DEBUG] xxhashInstance:', OGMIT.xxhashInstance);
            console.log('[DEBUG] create64 type:', typeof OGMIT.xxhashInstance?.create64);

            // Vérifier que xxhashInstance est bien initialisé
            if (OGMIT.xxhashInstance && typeof OGMIT.xxhashInstance.create64 === 'function') {
                console.log('[DEBUG] Vérification réussie !');
                return true;  // ← SUCCÈS, sortir immédiatement
            } else {
                // initXXHash() a réussi mais xxhashInstance n'est pas dispo
                throw new Error('xxhash initialisé mais instance non disponible');
            }
        }

        await new Promise(r => setTimeout(r, 100));
    }

    // Si on arrive ici, c'est que xxhashLoaded n'est jamais devenu true
    throw new Error('xxhash non chargé après 10 secondes');
}

// ============================================================
// INITIALISER LA DATE
// ============================================================

function initializeDate() {
    const dateInput = document.getElementById('shootDate');
    if (dateInput && OGMIT.formatDateLocal) {
        dateInput.value = OGMIT.formatDateLocal(new Date());
    }
}

// ============================================================
// RESTAURER TOKEN SAUVEGARDÉ
// ============================================================

async function restoreSavedToken() {
    // SEC D-02/CRIT-01: Utiliser loadApiToken() qui gère localStorage/sessionStorage
    const savedToken = OGMIT.loadApiToken();
    if (savedToken) {
        const tokenInput = document.getElementById('apiToken');
        if (tokenInput) {
            tokenInput.value = savedToken;
            const storageType = OGMIT.isRememberMeEnabled() ? 'localStorage' : 'sessionStorage';
            console.log(`✓ Token restauré depuis ${storageType}`);

            // Restaurer l'état de la checkbox "Se souvenir"
            const rememberCheckbox = document.getElementById('rememberMe');
            if (rememberCheckbox) {
                rememberCheckbox.checked = OGMIT.isRememberMeEnabled();
            }

            // v11.5.3: Valider le token automatiquement pour récupérer projectName
            try {
                const valid = await OGMIT.validateToken(savedToken);
                if (valid) {
                    OGMIT.config.apiToken = savedToken;
                    console.log('✓ Token validé automatiquement, projectName:', OGMIT.config.projectName);
                } else {
                    console.warn('Token sauvegardé invalide');
                    OGMIT.clearApiToken();
                }
            } catch (err) {
                console.warn('Erreur validation token sauvegardé:', err.message);
            }
        }
    }
}

// ============================================================
// SETUP EVENT LISTENERS
// v12.8.0: Migration complète des handlers inline vers addEventListener
// Permet de retirer 'unsafe-inline' du CSP script-src
// ============================================================

function setupEventListeners() {
    // --- Inputs fichiers ---
    const folderInput = document.getElementById('folderInput');
    if (folderInput) {
        folderInput.addEventListener('change', handleFolderSelect);
    }

    const filesInput = document.getElementById('filesInput');
    if (filesInput) {
        filesInput.addEventListener('change', handleFilesSelect);
    }

    // --- Drop zone ---
    const dropZone = document.getElementById('dropZone');
    if (dropZone) {
        dropZone.addEventListener('dragover', handleDragOver);
        dropZone.addEventListener('dragleave', handleDragLeave);
        dropZone.addEventListener('drop', handleDrop);
        dropZone.addEventListener('click', triggerFileInput);  // v12.8.0
    }

    // --- Token ---
    const tokenInput = document.getElementById('apiToken');
    if (tokenInput) {
        tokenInput.addEventListener('change', handleTokenChange);
        tokenInput.addEventListener('blur', handleTokenChange);
    }

    const btnClearToken = document.getElementById('btnClearToken');
    if (btnClearToken) {
        btnClearToken.addEventListener('click', clearSavedToken);  // v12.8.0
    }

    // --- Selects configuration ---
    const cadreurSelect = document.getElementById('cadreur');
    if (cadreurSelect) {
        cadreurSelect.addEventListener('change', handleCadreurChange);  // v12.8.0
    }

    const cameraSelect = document.getElementById('camera');
    if (cameraSelect) {
        cameraSelect.addEventListener('change', handleCameraChange);  // v12.8.0
    }

    const shootDateInput = document.getElementById('shootDate');
    if (shootDateInput) {
        shootDateInput.addEventListener('change', validateDate);  // v12.8.0
    }

    // --- Boutons mode import ---
    const btnModeFolder = document.getElementById('btnModeFolder');
    if (btnModeFolder) {
        btnModeFolder.addEventListener('click', () => validateConfig('folder'));  // v12.8.0
    }

    const btnModeFiles = document.getElementById('btnModeFiles');
    if (btnModeFiles) {
        btnModeFiles.addEventListener('click', () => validateConfig('files'));  // v12.8.0
    }

    // --- Navigation upload section ---
    const btnBack = document.getElementById('btnBack');
    if (btnBack) {
        btnBack.addEventListener('click', goToConfig);  // v12.8.0
    }

    const clearListBtn = document.getElementById('clearListBtn');
    if (clearListBtn) {
        clearListBtn.addEventListener('click', clearFileList);  // v12.8.0
    }

    const startUploadBtn = document.getElementById('startUploadBtn');
    if (startUploadBtn) {
        startUploadBtn.addEventListener('click', startUpload);  // v12.8.0
    }

    // --- Progress section ---
    const pauseBtn = document.getElementById('pauseBtn');
    if (pauseBtn) {
        pauseBtn.addEventListener('click', togglePause);  // v12.8.0
    }

    const cancelBtn = document.getElementById('cancelBtn');
    if (cancelBtn) {
        cancelBtn.addEventListener('click', cancelUpload);  // v12.8.0
    }

    // --- Complete section ---
    const btnNewUpload = document.getElementById('btnNewUpload');
    if (btnNewUpload) {
        btnNewUpload.addEventListener('click', resetUploader);  // v12.8.0
    }

    // --- Corrupted section ---
    const btnAbandon = document.getElementById('btnAbandon');
    if (btnAbandon) {
        btnAbandon.addEventListener('click', resetUploader);  // v12.8.0
    }

    const repairBtn = document.getElementById('repairBtn');
    if (repairBtn) {
        repairBtn.addEventListener('click', repairCorruptedFiles);  // v12.8.0
    }
}

// ============================================================
// HANDLERS POUR FICHIERS/DOSSIERS
// ============================================================

function handleFolderSelect(event) {
    const files = event.target.files;
    if (files && files.length > 0) {
        OGMIT.processSelectedFiles(Array.from(files));
    }
}

function handleFilesSelect(event) {
    const files = event.target.files;
    if (files && files.length > 0) {
        OGMIT.processSelectedFiles(Array.from(files));
    }
}

function handleDragOver(event) {
    event.preventDefault();
    event.stopPropagation();
    const dropZone = document.getElementById('dropZone');
    if (dropZone) {
        dropZone.classList.add('drag-over');
    }
}

function handleDragLeave(event) {
    event.preventDefault();
    event.stopPropagation();
    const dropZone = document.getElementById('dropZone');
    if (dropZone) {
        dropZone.classList.remove('drag-over');
    }
}

function handleDrop(event) {
    event.preventDefault();
    event.stopPropagation();

    const dropZone = document.getElementById('dropZone');
    if (dropZone) {
        dropZone.classList.remove('drag-over');
    }

    const items = event.dataTransfer.items;
    if (items && items.length > 0) {
        OGMIT.handleDroppedItems(items);
    }
}

async function handleTokenChange() {
    const tokenInput = document.getElementById('apiToken');
    if (!tokenInput || !tokenInput.value) return;

    const token = tokenInput.value.trim();
    if (token.length > 10) {
        try {
            const valid = await OGMIT.validateToken(token);
            if (valid) {
                // SEC D-02/CRIT-01: Sauvegarder selon préférence utilisateur
                OGMIT.saveApiToken(token);
                OGMIT.config.apiToken = token;
                console.log('✓ Token validé et sauvegardé');
            }
        } catch (err) {
            console.warn('Token invalide:', err.message);
        }
    }
}

// ============================================================
// FONCTIONS GLOBALES POUR LES ONCLICK HTML
// ============================================================

// Configuration
window.validateConfig = function(mode) {
    // IMPORTANT: Stocker le mode dans OGMIT (pas une variable locale)
    OGMIT.currentImportMode = mode;
    console.log('Mode sélectionné:', mode);

    // Récupérer les valeurs du formulaire
    const tokenInput = document.getElementById('apiToken');
    const cadreurSelect = document.getElementById('cadreur');
    const cadreurCustom = document.getElementById('cadreurCustom');
    const cameraSelect = document.getElementById('camera');
    const cameraCustom = document.getElementById('cameraCustom');
    const shootDate = document.getElementById('shootDate');

    // Valider le token
    const token = tokenInput ? tokenInput.value.trim() : '';
    if (!token) {
        showStatus('Veuillez entrer votre token API', 'error');
        return;
    }

    // Récupérer cadreur (select ou custom)
    let cadreur = '';
    if (cadreurSelect && cadreurSelect.value && cadreurSelect.value !== '__OTHER__') {
        cadreur = cadreurSelect.value;
    } else if (cadreurCustom && cadreurCustom.value) {
        cadreur = cadreurCustom.value.toUpperCase().trim();
    }

    if (!cadreur) {
        showStatus('Veuillez sélectionner ou saisir un cadreur', 'error');
        return;
    }

    // Récupérer caméra (select ou custom)
    let camera = '';
    if (cameraSelect && cameraSelect.value && cameraSelect.value !== '__OTHER__') {
        camera = cameraSelect.value;
    } else if (cameraCustom && cameraCustom.value) {
        camera = cameraCustom.value.toUpperCase().trim();
    }

    if (!camera) {
        showStatus('Veuillez sélectionner ou saisir une caméra', 'error');
        return;
    }

    // Valider la date
    if (!shootDate || !shootDate.value) {
        showStatus('Veuillez sélectionner une date de tournage', 'error');
        return;
    }

    // v11.5.3: Récupérer le projectName depuis le champ hidden (rempli par validateToken)
    const projectNameInput = document.getElementById('projectName');
    const projectName = projectNameInput ? projectNameInput.value.trim() : '';

    if (!projectName) {
        console.warn('[PWA] ⚠️ projectName vide - token peut-être pas encore validé');
        // Tenter de valider le token maintenant pour récupérer le projectName
        showStatus('Validation du token en cours...', 'warning');
        OGMIT.validateToken(token).then(valid => {
            if (valid) {
                // Relancer validateConfig après validation
                validateConfig(mode);
            } else {
                showStatus('Token invalide - impossible de récupérer le projet', 'error');
            }
        });
        return;
    }

    // Stocker dans config
    OGMIT.config.apiToken = token;
    OGMIT.config.projectName = projectName;  // v11.5.3: Ne pas oublier le projectName !
    OGMIT.config.cadreur = cadreur;
    OGMIT.config.camera = camera;
    OGMIT.config.shootDate = shootDate.value;

    // SEC D-02/CRIT-01: Mettre à jour préférence "Se souvenir" et sauvegarder
    const rememberCheckbox = document.getElementById('rememberMe');
    if (rememberCheckbox) {
        OGMIT.setRememberMe(rememberCheckbox.checked);
    }
    OGMIT.saveApiToken(token);

    // Mettre à jour le résumé
    const summary = document.getElementById('configSummary');
    if (summary) {
        summary.innerHTML = `
            <strong>Cadreur:</strong> ${cadreur} |
            <strong>Caméra:</strong> ${camera} |
            <strong>Date:</strong> ${shootDate.value}
        `;
    }

    // Mettre à jour l'interface selon le mode
    updateUploadUI(mode);

    // Aller à la section upload
    showSection('uploadSection');
};

function updateUploadUI(mode) {
    const title = document.getElementById('uploadTitle');
    const icon = document.getElementById('dropZoneIcon');
    const text = document.getElementById('dropZoneText');
    const hint = document.getElementById('dropZoneHint');

    if (mode === 'folder') {
        if (title) title.textContent = 'Sélection de la carte';
        if (icon) icon.textContent = '📁';
        if (text) text.textContent = 'Glissez votre dossier ici';
        if (hint) hint.textContent = 'ou cliquez pour sélectionner un dossier';
    } else {
        if (title) title.textContent = 'Sélection des fichiers';
        if (icon) icon.textContent = '📄';
        if (text) text.textContent = 'Glissez vos fichiers ici';
        if (hint) hint.textContent = 'ou cliquez pour sélectionner des fichiers';
    }
}

// Navigation
window.goToConfig = function() {
    showSection('configSection');
};

window.triggerFileInput = function() {
    // Utiliser le mode stocké dans OGMIT (pas une variable locale!)
    const mode = OGMIT.currentImportMode || 'folder';
    console.log('triggerFileInput - mode:', mode);

    if (mode === 'folder') {
        const folderInput = document.getElementById('folderInput');
        if (folderInput) folderInput.click();
    } else {
        const filesInput = document.getElementById('filesInput');
        if (filesInput) filesInput.click();
    }
};

// Token
window.clearSavedToken = function() {
    // SEC D-02/CRIT-01: Effacer de tous les stockages
    OGMIT.clearApiToken();
    const tokenInput = document.getElementById('apiToken');
    if (tokenInput) {
        tokenInput.value = '';
    }
    showStatus('Token oublié', 'info');
};

// Cadreur/Camera handlers
window.handleCadreurChange = function() {
    const select = document.getElementById('cadreur');
    const custom = document.getElementById('cadreurCustom');
    if (select && custom) {
        if (select.value === '__OTHER__') {
            custom.style.display = 'block';
            custom.focus();
        } else {
            custom.style.display = 'none';
            custom.value = '';
        }
    }
    // v11.5.4: Sauvegarder le choix pour la prochaine session
    if (select && select.value && select.value !== '__OTHER__') {
        localStorage.setItem('ogmit_last_cadreur', select.value);
        console.log('[PWA] 💾 Cadreur sauvegardé:', select.value);
    }
};

window.handleCameraChange = function() {
    const select = document.getElementById('camera');
    const custom = document.getElementById('cameraCustom');
    if (select && custom) {
        if (select.value === '__OTHER__') {
            custom.style.display = 'block';
            custom.focus();
        } else {
            custom.style.display = 'none';
            custom.value = '';
        }
    }
    // v11.5.4: Sauvegarder le choix pour la prochaine session
    if (select && select.value && select.value !== '__OTHER__') {
        localStorage.setItem('ogmit_last_camera', select.value);
        console.log('[PWA] 💾 Caméra sauvegardée:', select.value);
    }
};

// Date validation
window.validateDate = function() {
    if (OGMIT.validateDate) {
        OGMIT.validateDate();
    }
};

// File list
window.clearFileList = function() {
    OGMIT.selectedFiles = [];
    const fileList = document.getElementById('fileList');
    const fileSummary = document.getElementById('fileSummary');
    const clearBtn = document.getElementById('clearListBtn');
    const startBtn = document.getElementById('startUploadBtn');

    if (fileList) fileList.innerHTML = '';
    if (fileSummary) fileSummary.textContent = '';
    if (clearBtn) clearBtn.style.display = 'none';
    if (startBtn) startBtn.disabled = true;
};

// Upload controls
window.startUpload = function() {
    if (OGMIT.startUpload) {
        OGMIT.startUpload();
    }
};

window.togglePause = function() {
    if (OGMIT.togglePause) {
        OGMIT.togglePause();
    }
};

window.cancelUpload = function() {
    if (OGMIT.cancelUpload) {
        OGMIT.cancelUpload();
    }
};

window.resetUploader = function() {
    if (OGMIT.resetUploader) {
        OGMIT.resetUploader();
    } else {
        // Fallback: reload la page
        window.location.reload();
    }
};

// Repair
window.repairCorruptedFiles = function() {
    if (OGMIT.repairCorruptedFiles) {
        OGMIT.repairCorruptedFiles();
    }
};

// ============================================================
// FONCTIONS UI DE BASE
// ============================================================

// v11.5.3: showSection et showStatus sont définis dans ui.js
// On les expose simplement globalement depuis OGMIT
window.showSection = function(sectionId) {
    if (OGMIT.showSection) {
        OGMIT.showSection(sectionId);
    } else {
        // Fallback si ui.js pas encore chargé
        document.querySelectorAll('.config-section').forEach(section => {
            section.classList.remove('active');
        });
        const target = document.getElementById(sectionId);
        if (target) {
            target.classList.add('active');
        }
    }
};

window.showStatus = function(message, type = 'info') {
    if (OGMIT.showStatus) {
        OGMIT.showStatus(message, type);
    } else {
        // Fallback si ui.js pas encore chargé
        const statusEl = document.getElementById('statusMessage');
        if (statusEl) {
            statusEl.textContent = message;
            statusEl.className = `status-message ${type}`;
            statusEl.style.display = 'block';
        }
    }
};
