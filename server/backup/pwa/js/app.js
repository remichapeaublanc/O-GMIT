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

const PWA_VERSION = '13.2.0';  // v13.2.0: Wake Lock (empêche mise en veille mobile)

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

    // 4. v13.0: Mode invité - précharger le token et restaurer les données
    await initializeGuestMode();

    // v11.5.3: Initialiser deviceInfo et heartbeat TOUJOURS (pas seulement à la validation)
    // IMPORTANT: Doit être fait au démarrage pour que le device_id soit présent dans les jobs
    await OGMIT.initDeviceInfo();
    console.log('[PWA] Device info initialisé:', OGMIT.deviceInfo);

    // Démarrer le heartbeat (même si pas de token, il échouera silencieusement)
    OGMIT.startPwaHeartbeat();

    // 5. Setup des event listeners
    setupEventListeners();

    // 6. v13.2: Initialiser le module Wake Lock (empêche mise en veille mobile)
    if (OGMIT.initWakeLock) {
        OGMIT.initWakeLock();
        console.log('✓ Wake Lock initialisé');
    }

    // 7. Cacher l'overlay de chargement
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
// v13.0: INITIALISATION MODE INVITÉ
// ============================================================

async function initializeGuestMode() {
    // Précharger le token invité (invisible pour l'utilisateur)
    OGMIT.preloadGuestToken();
    console.log('✓ Token invité préchargé');

    // Restaurer les données sauvegardées si "Se souvenir de moi" est activé
    const rememberCheckbox = document.getElementById('rememberMe');
    if (rememberCheckbox) {
        // La checkbox est cochée par défaut dans le HTML
        // On vérifie si l'utilisateur l'avait décochée précédemment
        const wasRememberEnabled = OGMIT.isRememberMeEnabled();
        if (!wasRememberEnabled) {
            rememberCheckbox.checked = false;
        }
    }

    // Restaurer les données invité (nom, numéro, caméra)
    if (OGMIT.isRememberMeEnabled()) {
        const guestData = OGMIT.loadGuestData();

        const nomInput = document.getElementById('cadreurNom');
        if (nomInput && guestData.nom) {
            nomInput.value = guestData.nom;
            console.log('✓ Nom restauré:', guestData.nom);
        }

        const numeroInput = document.getElementById('numeroCourse');
        if (numeroInput && guestData.numero) {
            numeroInput.value = guestData.numero;
            console.log('✓ Numéro restauré:', guestData.numero);
        }

        // La caméra sera restaurée par loadConfigLists() via ogmit_last_camera
    }

    // Valider le token invité pour récupérer projectName
    const token = OGMIT.GUEST_TOKEN;
    try {
        const valid = await OGMIT.validateToken(token);
        if (valid) {
            console.log('✓ Token invité validé, projectName:', OGMIT.config.projectName);
        } else {
            console.warn('⚠ Token invité non activé sur le serveur');
            showStatus('Mode invité non activé. Contactez l\'administrateur.', 'warning');
        }
    } catch (err) {
        console.warn('Erreur validation token invité:', err.message);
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

    // --- v13.0: Champ nom du cadreur (transformation en temps réel) ---
    const cadreurNomInput = document.getElementById('cadreurNom');
    if (cadreurNomInput) {
        cadreurNomInput.addEventListener('input', handleCadreurNomInput);
        cadreurNomInput.addEventListener('blur', handleCadreurNomBlur);
    }

    // --- v13.0: Champ numéro de course ---
    const numeroCourseInput = document.getElementById('numeroCourse');
    if (numeroCourseInput) {
        // v13.0.1: Bloquer les caractères non-numériques (e, E, +, -, .)
        // HTML5 type="number" autorise la notation scientifique par défaut
        numeroCourseInput.addEventListener('keydown', handleNumeroCourseKeydown);
        numeroCourseInput.addEventListener('input', handleNumeroCourseInput);
        numeroCourseInput.addEventListener('blur', handleNumeroCourseBlur);
    }

    // --- Select caméra ---
    const cameraSelect = document.getElementById('camera');
    if (cameraSelect) {
        cameraSelect.addEventListener('change', handleCameraChange);  // v12.8.0
    }

    // --- v13.0.2: Champ caméra custom (sanitisation en temps réel) ---
    const cameraCustomInput = document.getElementById('cameraCustom');
    if (cameraCustomInput) {
        cameraCustomInput.addEventListener('input', handleCameraCustomInput);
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

    // --- v13.2: Wake Lock toggle ---
    const wakeLockToggle = document.getElementById('wakeLockToggle');
    if (wakeLockToggle) {
        wakeLockToggle.addEventListener('change', handleWakeLockToggle);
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

// ============================================================
// v13.0: HANDLERS POUR NOM ET NUMÉRO DE COURSE
// ============================================================

/**
 * Transforme le nom en temps réel pendant la frappe.
 * Convertit en majuscules et filtre les caractères non-alphabétiques.
 */
function handleCadreurNomInput(event) {
    const input = event.target;
    const cursorPos = input.selectionStart;
    const originalLength = input.value.length;

    // Transformer avec sanitizeCadreurNom
    const sanitized = OGMIT.sanitizeCadreurNom(input.value);
    input.value = sanitized;

    // Ajuster la position du curseur
    const lengthDiff = originalLength - sanitized.length;
    const newPos = Math.max(0, cursorPos - lengthDiff);
    input.setSelectionRange(newPos, newPos);
}

/**
 * Sauvegarde le nom au blur si "Se souvenir de moi" est coché.
 */
function handleCadreurNomBlur(event) {
    const nom = event.target.value;
    const rememberCheckbox = document.getElementById('rememberMe');

    if (rememberCheckbox && rememberCheckbox.checked && nom) {
        const guestData = OGMIT.loadGuestData();
        OGMIT.saveGuestData(nom, guestData.numero, guestData.camera);
    }
}

/**
 * v13.0.1: Bloque les caractères non-numériques dans le champ numéro de course.
 * HTML5 type="number" autorise e, E, +, -, . pour la notation scientifique.
 */
function handleNumeroCourseKeydown(event) {
    // Bloquer: e, E, +, -, . (notation scientifique et décimales)
    const blockedKeys = ['e', 'E', '+', '-', '.', ','];
    if (blockedKeys.includes(event.key)) {
        event.preventDefault();
        return false;
    }
}

/**
 * v13.0.1: Limite le numéro à 2 chiffres (00-99).
 * Filtre les caractères non-numériques et tronque à 2 chiffres.
 */
function handleNumeroCourseInput(event) {
    const input = event.target;
    // Supprimer tout ce qui n'est pas un chiffre
    let value = input.value.replace(/\D/g, '');
    // Limiter à 2 chiffres
    if (value.length > 2) {
        value = value.substring(0, 2);
    }
    // Mettre à jour si différent
    if (input.value !== value) {
        input.value = value;
    }
}

/**
 * Sauvegarde le numéro au blur si "Se souvenir de moi" est coché.
 */
function handleNumeroCourseBlur(event) {
    const numero = event.target.value;
    const rememberCheckbox = document.getElementById('rememberMe');

    if (rememberCheckbox && rememberCheckbox.checked && numero) {
        const guestData = OGMIT.loadGuestData();
        OGMIT.saveGuestData(guestData.nom, numero, guestData.camera);
    }
}

/**
 * v13.0.2: Sanitise le nom de caméra custom en temps réel.
 * Autorise uniquement: lettres, chiffres, tiret, underscore.
 */
function handleCameraCustomInput(event) {
    const input = event.target;
    const cursorPos = input.selectionStart;
    const originalLength = input.value.length;

    // Transformer avec sanitizeCameraName
    const sanitized = OGMIT.sanitizeCameraName(input.value);
    input.value = sanitized;

    // Ajuster la position du curseur
    const lengthDiff = originalLength - sanitized.length;
    const newPos = Math.max(0, cursorPos - lengthDiff);
    input.setSelectionRange(newPos, newPos);
}

/**
 * v13.2: Gère le changement du toggle Wake Lock.
 * Active/désactive la protection contre la mise en veille mobile.
 */
function handleWakeLockToggle(event) {
    const enabled = event.target.checked;
    if (OGMIT.setWakeLockPreference) {
        OGMIT.setWakeLockPreference(enabled);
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

    // v13.0: Récupérer les valeurs du formulaire mode invité
    const tokenInput = document.getElementById('apiToken');
    const cadreurNomInput = document.getElementById('cadreurNom');
    const numeroCourseInput = document.getElementById('numeroCourse');
    const cameraSelect = document.getElementById('camera');
    const cameraCustom = document.getElementById('cameraCustom');
    const shootDate = document.getElementById('shootDate');

    // Token invité préchargé (invisible)
    const token = tokenInput ? tokenInput.value.trim() : OGMIT.GUEST_TOKEN;
    if (!token) {
        showStatus('Erreur: token invité non configuré', 'error');
        return;
    }

    // v13.0: Récupérer et valider le nom du cadreur
    const nom = cadreurNomInput ? cadreurNomInput.value.trim() : '';
    if (!nom) {
        showStatus('Veuillez entrer votre nom', 'error');
        if (cadreurNomInput) cadreurNomInput.focus();
        return;
    }

    // v13.0: Récupérer et valider le numéro de course
    const numero = numeroCourseInput ? numeroCourseInput.value.trim() : '';
    if (!numero) {
        showStatus('Veuillez entrer votre numéro de course', 'error');
        if (numeroCourseInput) numeroCourseInput.focus();
        return;
    }

    // v13.0: Fusionner nom + numéro pour créer le cadreurId (format: NOM-NUMERO)
    // Exception: numéro 00 = staff officiel (doit correspondre à un opérateur officiel)
    const result = OGMIT.buildCadreurId(nom, numero);
    if (result.error) {
        showStatus(result.error, 'error');
        return;
    }
    const cadreur = result.cadreurId;
    const isOfficial = result.isOfficial;

    if (!cadreur) {
        showStatus('Nom ou numéro invalide', 'error');
        return;
    }

    // Log pour debug
    if (isOfficial) {
        console.log(`[PWA] Mode crew officiel: ${cadreur}`);
    } else {
        console.log(`[PWA] Mode invité: ${cadreur}`);
    }

    // Récupérer caméra (select ou custom)
    let camera = '';
    let isCustomCamera = false;
    if (cameraSelect && cameraSelect.value && cameraSelect.value !== '__OTHER__') {
        camera = cameraSelect.value;
    } else if (cameraCustom && cameraCustom.value) {
        camera = cameraCustom.value.trim();
        isCustomCamera = true;
    }

    if (!camera) {
        showStatus('Veuillez sélectionner une caméra', 'error');
        return;
    }

    // v13.0.1: Enregistrer la caméra custom dans custom_entries.json via l'API
    if (isCustomCamera && camera) {
        OGMIT.registerCustomCamera(camera);  // Appel asynchrone non-bloquant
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
        showStatus('Validation en cours...', 'warning');
        OGMIT.validateToken(token).then(valid => {
            if (valid) {
                // Relancer validateConfig après validation
                validateConfig(mode);
            } else {
                showStatus('Mode invité non activé. Contactez l\'administrateur.', 'error');
            }
        });
        return;
    }

    // Stocker dans config
    OGMIT.config.apiToken = token;
    OGMIT.config.projectName = projectName;
    OGMIT.config.cadreur = cadreur;  // Format: NOM-NUMERO ou NOM (si officiel)
    OGMIT.config.isOfficialCrew = isOfficial;  // v13.0: true si crew officiel (numéro 00)
    OGMIT.config.camera = camera;
    OGMIT.config.shootDate = shootDate.value;

    // v13.0: Sauvegarder les données si "Se souvenir de moi" est coché
    const rememberCheckbox = document.getElementById('rememberMe');
    if (rememberCheckbox) {
        OGMIT.setRememberMe(rememberCheckbox.checked);
        if (rememberCheckbox.checked) {
            OGMIT.saveGuestData(nom, numero, camera);
        } else {
            OGMIT.clearGuestData();
        }
    }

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

// v13.0: Camera handler (cadreur géré par les nouveaux champs nom + numéro)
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
