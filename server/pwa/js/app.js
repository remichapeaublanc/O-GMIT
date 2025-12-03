        // O-GMIT PWA Uploader - Client JavaScript
        // Version 11.1 - Heartbeat pour tracking sessions PWA actives
        // ============================================================

        // Configuration
        const CHUNK_SIZE = 60 * 1024 * 1024; // 60MB chunks (v10.9 - above 50MB quick hash threshold)
        const MAX_CONCURRENT_CHUNKS = 3;

        // v10.16: Retry réseau robuste avec backoff exponentiel plus agressif
        const RETRY_ATTEMPTS = 5;           // 5 tentatives au lieu de 3
        const RETRY_DELAY_BASE = 5000;      // 5s de base (au lieu de 1s)
        const RETRY_DELAY_MAX = 60000;      // 60s maximum
        const RETRY_DELAY = RETRY_DELAY_BASE; // Compatibilité avec ancien code

        // Configuration Hash Rapide (compatible agent macOS)
        const QUICK_HASH_SAMPLE_SIZE = 1024 * 1024; // 1 MB
        const QUICK_HASH_THRESHOLD = 50 * 1024 * 1024; // 50 MB - fichiers plus petits = pas de hash partiel

        // Fichiers/dossiers a ignorer (compatibilite macOS)
        const IGNORED_FILES = ['.DS_Store', '.localized', 'Thumbs.db', 'desktop.ini'];
        const IGNORED_PREFIXES = ['.', '._'];  // Fichiers caches et resource forks
        const IGNORED_DIRS = ['.Spotlight-V100', '.fseventsd', '.Trashes', 'System Volume Information', '$RECYCLE.BIN'];

        // PWA-M01: Configuration detection doublons
        const DUPLICATE_HISTORY_DAYS = 30; // Garder historique 30 jours pour detection doublons

        // v11.1: Heartbeat pour tracking sessions PWA
        const PWA_HEARTBEAT_INTERVAL = 10000; // 10 secondes
        const PWA_SESSION_ID = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;
        let pwaHeartbeatInterval = null;

        // ============================================================
        // v10.16: FETCH AVEC RETRY ROBUSTE
        // ============================================================

        /**
         * Wrapper fetch avec retry automatique et backoff exponentiel.
         * Utiliser pour toutes les requêtes critiques (init, complete, etc.)
         *
         * @param {string} url - URL à appeler
         * @param {object} options - Options fetch standard
         * @param {object} retryOptions - Options de retry
         * @returns {Promise<Response>} - Réponse fetch
         */
        async function fetchWithRetry(url, options = {}, retryOptions = {}) {
            const maxRetries = retryOptions.maxRetries ?? RETRY_ATTEMPTS;
            const baseDelay = retryOptions.baseDelay ?? RETRY_DELAY_BASE;
            const maxDelay = retryOptions.maxDelay ?? RETRY_DELAY_MAX;
            const timeout = retryOptions.timeout ?? 30000;  // 30s par défaut
            const showRetryUI = retryOptions.showRetryUI ?? true;
            const context = retryOptions.context ?? 'requête';

            let lastError;

            for (let attempt = 0; attempt < maxRetries; attempt++) {
                // Créer un AbortController pour le timeout
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), timeout);

                try {
                    const response = await fetch(url, {
                        ...options,
                        signal: controller.signal
                    });

                    clearTimeout(timeoutId);

                    // Succès ou erreur client (4xx) = pas de retry
                    if (response.ok || (response.status >= 400 && response.status < 500)) {
                        return response;
                    }

                    // Erreur serveur (5xx) = retry
                    throw new Error(`HTTP ${response.status}`);

                } catch (error) {
                    clearTimeout(timeoutId);
                    lastError = error;

                    // Déterminer le message d'erreur
                    let errorType = 'réseau';
                    if (error.name === 'AbortError') {
                        errorType = 'timeout';
                    } else if (error.message.includes('HTTP 5')) {
                        errorType = 'serveur';
                    }

                    // Dernière tentative = on abandonne
                    if (attempt >= maxRetries - 1) {
                        console.error(`❌ ${context}: échec après ${maxRetries} tentatives (${errorType})`);
                        throw lastError;
                    }

                    // Calculer le délai avec backoff exponentiel (5s, 10s, 20s, 40s, 60s max)
                    const delay = Math.min(baseDelay * Math.pow(2, attempt), maxDelay);

                    console.warn(`⚠️ ${context}: tentative ${attempt + 1}/${maxRetries} échouée (${errorType}), retry dans ${delay/1000}s...`);

                    // Afficher l'indicateur de reconnexion
                    if (showRetryUI && typeof showStatus === 'function') {
                        showStatus(`Reconnexion... (${attempt + 1}/${maxRetries})`, 'warning');
                    }

                    // Attendre avant de réessayer
                    await new Promise(resolve => setTimeout(resolve, delay));
                }
            }

            throw lastError;
        }

        // State
        let config = {
            serverUrl: '',
            apiToken: '',
            projectName: '',
            cadreur: '',
            camera: '',
            shootDate: '',
            importMode: 'folder'  // 'folder' ou 'files'
        };

        let uploadState = {
            files: [],
            uploadId: null,
            jobId: null,           // v10.10 - ID du job dans tasks.json
            isPaused: false,
            isCancelled: false,
            isUploading: false,    // PWA-M02 - Protection contre uploads multiples
            pausedByAdmin: false,  // v10.14 - Pause initiée par admin (empêche reprise user)
            cancelledByAdmin: false, // v10.14 - Annulation initiée par admin (bloque jusqu'à archivage)
            totalBytes: 0,
            uploadedBytes: 0,
            startTime: null,
            currentFileIndex: 0,
            cardSignature: null,    // Signature de carte pour detection doublons serveur
            quickManifest: null,    // Quick manifest pour enregistrement serveur
            pollingInterval: null,  // v10.10 - Interval ID pour polling serveur
            isResuming: false,      // v10.12 - Mode reprise (true si reprise d'upload existant)
            completedFiles: [],     // v10.12 - Fichiers deja completes (pour reprise)
            skippedBytes: 0,        // v10.12.1 - Bytes des fichiers sautés (pour calcul vitesse correct)
            resumeStartTime: null   // v10.12.1 - Timestamp du début de reprise (pour calcul vitesse)
        };

        // Configuration des listes (chargees depuis l'API)
        let configLists = {
            operators: [],
            cameras: [],
            custom_operators: [],
            custom_cameras: [],
            all_operators: [],
            all_cameras: [],
            date_config: {
                max_days_past: 14,
                today: new Date().toISOString().split('T')[0],
                min_date: ''
            }
        };

        // Configuration client (chargee depuis l'API)
        let clientConfig = {
            project_name: '',
            server_urls: [],
            pwa_settings: {
                allow_project_edit: false,
                allow_server_edit: false,
                auto_detect_server: true
            }
        };

        let xxhashInstance = null;

        // Initialize xxhash - Charge dynamiquement la librairie
        async function initXXHash() {
            if (!xxhashInstance) {
                try {
                    // Charger xxhash-wasm dynamiquement via ESM
                    console.log('Chargement xxhash-wasm...');
                    const xxhashModule = await import('https://cdn.jsdelivr.net/npm/xxhash-wasm@1.0.2/+esm');
                    xxhashInstance = await xxhashModule.default();
                    console.log('xxhash-wasm charge avec succes');

                    // Verifier que l'instance fonctionne
                    if (!xxhashInstance || typeof xxhashInstance.create64 !== 'function') {
                        throw new Error('xxhash-wasm: instance invalide');
                    }
                } catch (error) {
                    console.error('Erreur chargement xxhash-wasm:', error);
                    xxhashInstance = null;
                    throw new Error(`Impossible de charger la librairie de hash: ${error.message}. Verifiez votre connexion internet.`);
                }
            }
            return xxhashInstance;
        }

        // ============================================================
        // NETTOYAGE TOKEN (v10.13.1)
        // ============================================================

        // Nettoyage agressif des tokens (espaces invisibles, retours ligne, etc.)
        function cleanToken(token) {
            if (!token) return '';
            // Supprimer tous les caractères de contrôle, espaces invisibles, retours ligne
            return token
                .replace(/[\u0000-\u001F\u007F-\u009F]/g, '')  // Caractères de contrôle
                .replace(/[\u00A0\u2000-\u200F\u2028-\u202F\u205F\u3000]/g, '')  // Espaces spéciaux Unicode
                .replace(/\s+/g, '')  // Tous les espaces restants (y compris \n, \r, \t)
                .trim();
        }

        // ============================================================
        // AUTO-DETECTION DU SERVEUR
        // ============================================================

        function detectServerUrl() {
            // Detecter l'URL du serveur API basee sur l'URL actuelle de la PWA
            const currentHost = window.location.hostname;
            const protocol = window.location.protocol;

            // Cas 1: Acces via reverse proxy avec sous-domaine dedie
            // ingest.xxx.com -> api-ingest.xxx.com
            if (currentHost === 'ingest.example.com') {
                return 'https://api-ingest.example.com';
            }
            if (currentHost === 'ingest.example.com') {
                return 'https://api-ingest.example.com';
            }

            // Cas 2: Acces local avec port explicite
            // 192.168.1.200:8080 -> 192.168.1.200:9000
            // nas-wwp:8080 -> nas-wwp:9000
            return `${protocol}//${currentHost}:9000`;
        }

        async function initializeServerConnection() {
            // 1. Essayer d'auto-detecter le serveur
            const detectedUrl = detectServerUrl();
            console.log('URL detectee:', detectedUrl);

            const serverInfo = document.getElementById('autoDetectInfo');

            try {
                // Tester si le serveur répond
                const response = await fetch(`${detectedUrl}/`, { timeout: 3000 });
                if (response.ok) {
                    // Serveur détecté avec succès
                    document.getElementById('serverUrl').value = detectedUrl;
                    serverInfo.style.display = 'block';
                    serverInfo.className = 'server-info success';
                    serverInfo.textContent = `Serveur détecté: ${detectedUrl}`;

                    // Charger la config client
                    await loadClientConfig(detectedUrl);
                    return true;
                }
            } catch (error) {
                console.warn('Auto-détection échouée:', error);
            }

            // 2. Si auto-détection échoue, afficher les champs manuels et message erreur
            document.getElementById('advancedFields').style.display = 'block';
            document.getElementById('serverUrl').disabled = false;
            serverInfo.style.display = 'block';
            serverInfo.className = 'server-info error';
            serverInfo.textContent = `Serveur non trouvé: ${detectedUrl}`;
            return false;
        }

        async function loadClientConfig(serverUrl) {
            try {
                const response = await fetch(`${serverUrl}/api/config/client`);
                if (response.ok) {
                    clientConfig = await response.json();
                    console.log('Config client chargee:', clientConfig);

                    // Appliquer la config
                    applyClientConfig();
                }
            } catch (error) {
                console.warn('Erreur chargement config client:', error);
            }
        }

        function applyClientConfig() {
            // Nom du projet
            if (clientConfig.project_name) {
                document.getElementById('projectName').value = clientConfig.project_name;
            }

            // Permissions d'edition
            const pwaSettings = clientConfig.pwa_settings || {};

            // Champ projet
            if (!pwaSettings.allow_project_edit) {
                document.getElementById('projectName').disabled = true;
            } else {
                document.getElementById('projectName').disabled = false;
                // Retirer le message "Configuration admin"
                const projectLock = document.getElementById('projectName').parentElement.querySelector('.field-locked');
                if (projectLock) projectLock.style.display = 'none';
            }

            // Champ serveur
            if (!pwaSettings.allow_server_edit) {
                document.getElementById('advancedFields').style.display = 'none';
            }
        }

        // ============================================================
        // CHARGEMENT DES LISTES DYNAMIQUES
        // ============================================================

        async function loadConfigLists() {
            const serverUrl = document.getElementById('serverUrl').value.trim().replace(/\/$/, '');
            const apiToken = cleanToken(document.getElementById('apiToken').value);

            if (!serverUrl) {
                // Utiliser des listes par defaut si pas de serveur configure
                console.log('Pas de serveur configure, utilisation des listes par defaut');
                populateSelectsWithDefaults();
                return;
            }

            try {
                const headers = {};
                if (apiToken) {
                    headers['X-API-Token'] = apiToken;
                }

                const response = await fetch(`${serverUrl}/api/config/lists`, { headers });

                if (response.ok) {
                    configLists = await response.json();
                    console.log('Listes chargées:', configLists);
                    populateSelects();
                    updateDateConstraints();
                    showStatus('Listes mises à jour', 'success', 1500);
                } else {
                    console.warn('Erreur chargement listes:', response.status);
                    populateSelectsWithDefaults();
                }
            } catch (error) {
                console.error('Erreur connexion pour listes:', error);
                populateSelectsWithDefaults();
            }
        }

        function populateSelects() {
            // Cadreurs
            const cadreurSelect = document.getElementById('cadreur');
            cadreurSelect.innerHTML = '';

            // Option vide
            const emptyOpt = document.createElement('option');
            emptyOpt.value = '';
            emptyOpt.textContent = '-- Selectionnez --';
            cadreurSelect.appendChild(emptyOpt);

            // Cadreurs officiels
            configLists.operators.forEach(op => {
                const opt = document.createElement('option');
                opt.value = op;
                opt.textContent = op;
                cadreurSelect.appendChild(opt);
            });

            // Separateur si customs existent
            if (configLists.custom_operators.length > 0) {
                const sep = document.createElement('option');
                sep.disabled = true;
                sep.textContent = '--- Ajoutes recemment ---';
                cadreurSelect.appendChild(sep);

                configLists.custom_operators.forEach(op => {
                    const opt = document.createElement('option');
                    opt.value = op;
                    opt.textContent = op;
                    cadreurSelect.appendChild(opt);
                });
            }

            // Option "Autre"
            const otherOpt = document.createElement('option');
            otherOpt.value = '__CUSTOM__';
            otherOpt.textContent = '+ Autre (saisie libre)';
            cadreurSelect.appendChild(otherOpt);

            // Cameras
            const cameraSelect = document.getElementById('camera');
            cameraSelect.innerHTML = '';

            // Option vide
            const emptyOptCam = document.createElement('option');
            emptyOptCam.value = '';
            emptyOptCam.textContent = '-- Selectionnez --';
            cameraSelect.appendChild(emptyOptCam);

            // Cameras officielles
            configLists.cameras.forEach(cam => {
                const opt = document.createElement('option');
                opt.value = cam;
                opt.textContent = cam;
                cameraSelect.appendChild(opt);
            });

            // Separateur si customs existent
            if (configLists.custom_cameras.length > 0) {
                const sep = document.createElement('option');
                sep.disabled = true;
                sep.textContent = '--- Ajoutees recemment ---';
                cameraSelect.appendChild(sep);

                configLists.custom_cameras.forEach(cam => {
                    const opt = document.createElement('option');
                    opt.value = cam;
                    opt.textContent = cam;
                    cameraSelect.appendChild(opt);
                });
            }

            // Option "Autre"
            const otherOptCam = document.createElement('option');
            otherOptCam.value = '__CUSTOM__';
            otherOptCam.textContent = '+ Autre (saisie libre)';
            cameraSelect.appendChild(otherOptCam);

            // Restaurer les valeurs sauvegardees si elles existent
            const savedConfig = getSavedConfig();
            if (savedConfig.cadreur && configLists.all_operators.includes(savedConfig.cadreur)) {
                cadreurSelect.value = savedConfig.cadreur;
            }
            if (savedConfig.camera && configLists.all_cameras.includes(savedConfig.camera)) {
                cameraSelect.value = savedConfig.camera;
            }
        }

        function populateSelectsWithDefaults() {
            // Listes par defaut si pas de connexion serveur
            const defaultOperators = ['REMI', 'SANDRO', 'JAVIER'];
            const defaultCameras = ['FX3', 'FX6', 'A7S3', 'Ronin4D', 'BMPCC', 'RED', 'ALEXA', 'GoPro', 'DJI', 'iPhone', 'OTHER'];

            configLists.operators = defaultOperators;
            configLists.cameras = defaultCameras;
            configLists.all_operators = defaultOperators;
            configLists.all_cameras = defaultCameras;

            populateSelects();
        }

        function handleCadreurChange() {
            const select = document.getElementById('cadreur');
            const customInput = document.getElementById('cadreurCustom');

            if (select.value === '__CUSTOM__') {
                customInput.classList.add('visible');
                customInput.focus();
            } else {
                customInput.classList.remove('visible');
                customInput.value = '';
            }
        }

        function handleCameraChange() {
            const select = document.getElementById('camera');
            const customInput = document.getElementById('cameraCustom');

            if (select.value === '__CUSTOM__') {
                customInput.classList.add('visible');
                customInput.focus();
            } else {
                customInput.classList.remove('visible');
                customInput.value = '';
            }
        }

        function getCadreurValue() {
            const select = document.getElementById('cadreur');
            if (select.value === '__CUSTOM__') {
                return document.getElementById('cadreurCustom').value.trim().toUpperCase();
            }
            return select.value;
        }

        function getCameraValue() {
            const select = document.getElementById('camera');
            if (select.value === '__CUSTOM__') {
                return document.getElementById('cameraCustom').value.trim().toUpperCase();
            }
            return select.value;
        }

        // ============================================================
        // VALIDATION DATE
        // ============================================================

        function updateDateConstraints() {
            const dateInput = document.getElementById('shootDate');
            const dateHint = document.getElementById('dateHint');

            if (configLists.date_config) {
                const maxDays = configLists.date_config.max_days_past || 14;
                const today = new Date();
                const minDate = new Date(today);
                minDate.setDate(today.getDate() - maxDays);

                dateInput.max = today.toISOString().split('T')[0];
                dateInput.min = minDate.toISOString().split('T')[0];

                dateHint.textContent = `Date entre ${minDate.toLocaleDateString('fr-FR')} et aujourd'hui (max ${maxDays} jours)`;
                dateHint.classList.remove('date-error');
            }
        }

        function validateDate() {
            const dateInput = document.getElementById('shootDate');
            const dateHint = document.getElementById('dateHint');
            const value = dateInput.value;

            if (!value) {
                dateHint.textContent = 'Veuillez selectionner une date';
                dateHint.classList.add('date-error');
                return false;
            }

            // CORRECTION BUG TIMEZONE: Utiliser des dates locales, pas UTC
            // Fonction helper pour formater une date locale en YYYY-MM-DD
            function toLocalDateString(d) {
                const year = d.getFullYear();
                const month = String(d.getMonth() + 1).padStart(2, '0');
                const day = String(d.getDate()).padStart(2, '0');
                return `${year}-${month}-${day}`;
            }

            const today = new Date();
            const todayStr = toLocalDateString(today);

            // Verification date future (comparaison de chaines YYYY-MM-DD)
            if (value > todayStr) {
                dateHint.textContent = 'La date ne peut pas etre dans le futur';
                dateHint.classList.add('date-error');
                return false;
            }

            // Verification date trop ancienne
            const maxDays = configLists.date_config?.max_days_past || 14;
            const minDate = new Date(today);
            minDate.setDate(today.getDate() - maxDays);
            const minDateStr = toLocalDateString(minDate);

            if (value < minDateStr) {
                dateHint.textContent = `La date ne peut pas etre plus de ${maxDays} jours dans le passe`;
                dateHint.classList.add('date-error');
                return false;
            }

            // Afficher la date selectionnee en format FR
            const parts = value.split('-');
            const selectedDate = new Date(parts[0], parts[1] - 1, parts[2]);
            dateHint.textContent = `Date valide: ${selectedDate.toLocaleDateString('fr-FR')}`;
            dateHint.classList.remove('date-error');
            return true;
        }

        // ============================================================
        // UI Functions
        // ============================================================

        function showSection(sectionId) {
            document.querySelectorAll('.config-section').forEach(s => s.classList.remove('active'));
            document.getElementById(sectionId).classList.add('active');
        }

        // Variable pour tracker le timeout en cours
        let statusTimeoutId = null;

        // Masquer le message de status immédiatement
        function hideStatus() {
            const el = document.getElementById('statusMessage');
            if (statusTimeoutId) {
                clearTimeout(statusTimeoutId);
                statusTimeoutId = null;
            }
            el.classList.remove('visible');
        }

        function showStatus(message, type = 'success', duration = null) {
            const el = document.getElementById('statusMessage');

            // Annuler tout timeout précédent pour éviter qu'il masque le nouveau message
            if (statusTimeoutId) {
                clearTimeout(statusTimeoutId);
                statusTimeoutId = null;
            }

            el.textContent = message;
            el.className = `status-message visible ${type}`;

            // Les erreurs restent visibles jusqu'à action utilisateur
            // Les succès et warnings disparaissent après quelques secondes
            if (type === 'error') {
                // Erreur: reste visible indéfiniment
                // L'utilisateur doit cliquer pour fermer ou l'action suivante la remplacera
                el.style.cursor = 'pointer';
                el.onclick = () => el.classList.remove('visible');
            } else {
                el.style.cursor = 'default';
                el.onclick = null;
                // Durée par défaut: 8s pour warning, 3s pour success, ou durée personnalisée
                const delay = duration ?? (type === 'warning' ? 8000 : 3000);
                statusTimeoutId = setTimeout(() => {
                    el.classList.remove('visible');
                    statusTimeoutId = null;
                }, delay);
            }
        }

        function formatBytes(bytes) {
            if (bytes === 0) return '0 B';
            const k = 1024;
            const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
        }

        function formatTime(seconds) {
            if (!seconds || !isFinite(seconds)) return '--:--';
            const h = Math.floor(seconds / 3600);
            const m = Math.floor((seconds % 3600) / 60);
            const s = Math.floor(seconds % 60);
            if (h > 0) return `${h}:${m.toString().padStart(2,'0')}:${s.toString().padStart(2,'0')}`;
            return `${m}:${s.toString().padStart(2,'0')}`;
        }

        // SEC-02: Separation du stockage - token en sessionStorage (volatile), reste en localStorage
        function getSavedConfig() {
            try {
                const saved = localStorage.getItem('ogmit_config');
                const config = saved ? JSON.parse(saved) : {};
                // SEC-02: Recuperer le token depuis sessionStorage (plus securise)
                const sessionToken = sessionStorage.getItem('ogmit_token');
                if (sessionToken) {
                    config.apiToken = sessionToken;
                }
                return config;
            } catch (e) {
                return {};
            }
        }

        function clearSavedToken() {
            if (confirm('Voulez-vous oublier le token sauvegardé et vous déconnecter?')) {
                try {
                    // SEC-02: Supprimer le token de sessionStorage
                    sessionStorage.removeItem('ogmit_token');

                    // Vider le champ token
                    document.getElementById('apiToken').value = '';

                    showStatus('Token oublié - Vous êtes déconnecté', 'success');
                } catch (e) {
                    console.warn('Erreur suppression token:', e);
                }
            }
        }

        function saveConfig() {
            // SEC-02: Sauvegarder config SANS le token dans localStorage
            localStorage.setItem('ogmit_config', JSON.stringify({
                serverUrl: document.getElementById('serverUrl').value,
                // apiToken: NON stocke en localStorage (securite XSS)
                projectName: document.getElementById('projectName').value,
                cadreur: getCadreurValue(),
                camera: getCameraValue()
            }));
            // SEC-02: Token stocke separement en sessionStorage (efface a la fermeture du navigateur)
            const token = document.getElementById('apiToken').value;
            if (token) {
                sessionStorage.setItem('ogmit_token', token);
            }
        }

        // ============================================================
        // Step 1: Configuration
        // ============================================================

        async function validateConfig(importMode = 'folder') {
            config.serverUrl = document.getElementById('serverUrl').value.trim().replace(/\/$/, '');
            config.apiToken = cleanToken(document.getElementById('apiToken').value);
            config.projectName = document.getElementById('projectName').value.trim().toUpperCase().replace(/\s+/g, '-');
            config.cadreur = getCadreurValue();
            config.camera = getCameraValue();
            config.shootDate = document.getElementById('shootDate').value;
            config.importMode = importMode;

            // Validation avec alertes modales (visibles sur mobile)
            if (!config.serverUrl) {
                await showAlert('Veuillez entrer l\'URL du serveur');
                return;
            }
            if (!config.apiToken) {
                await showAlert('Veuillez entrer votre token API', '🔑');
                return;
            }
            if (!config.projectName) {
                await showAlert('Veuillez entrer le nom du projet');
                return;
            }
            if (!config.cadreur) {
                await showAlert('Veuillez sélectionner ou entrer un cadreur');
                return;
            }
            if (!config.camera) {
                await showAlert('Veuillez sélectionner ou entrer une caméra');
                return;
            }
            if (!validateDate()) {
                await showAlert('Veuillez sélectionner une date valide');
                return;
            }

            // Test connection
            await testConnection();
        }

        async function testConnection() {
            try {
                // PWA-M04: Ajouter timeout de 10 secondes sur le fetch initial
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 10000);

                const response = await fetch(`${config.serverUrl}/`, {
                    headers: { 'X-API-Token': config.apiToken },
                    signal: controller.signal
                });

                clearTimeout(timeoutId);

                if (!response.ok) {
                    throw new Error('Connexion echouee');
                }

                const data = await response.json();
                console.log('Server version:', data.version);

                // v11.1: Démarrer le heartbeat PWA après connexion réussie
                startPwaHeartbeat();

                // Sauvegarder la config
                saveConfig();

                // Ajouter le cadreur/camera custom si necessaire
                await saveCustomEntries();

                // Adapter l'interface selon le mode d'import
                setupUploadSection();

                // Show upload section
                showSection('uploadSection');
                updateConfigSummary();

            } catch (error) {
                if (error.name === 'AbortError') {
                    showStatus('Timeout: Le serveur ne répond pas (10s)', 'error');
                } else {
                    showStatus(`Erreur de connexion: ${error.message}`, 'error');
                }
            }
        }

        async function saveCustomEntries() {
            // Si cadreur custom, l'enregistrer sur le serveur
            const cadreurSelect = document.getElementById('cadreur');
            if (cadreurSelect.value === '__CUSTOM__' && config.cadreur) {
                try {
                    await fetch(`${config.serverUrl}/api/config/operators`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-API-Token': config.apiToken
                        },
                        body: JSON.stringify({ name: config.cadreur, official: false })
                    });
                    console.log('Cadreur custom enregistre:', config.cadreur);
                } catch (e) {
                    console.warn('Impossible d\'enregistrer le cadreur custom:', e);
                }
            }

            // Si camera custom, l'enregistrer sur le serveur
            const cameraSelect = document.getElementById('camera');
            if (cameraSelect.value === '__CUSTOM__' && config.camera) {
                try {
                    await fetch(`${config.serverUrl}/api/config/cameras`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-API-Token': config.apiToken
                        },
                        body: JSON.stringify({ name: config.camera, official: false })
                    });
                    console.log('Camera custom enregistree:', config.camera);
                } catch (e) {
                    console.warn('Impossible d\'enregistrer la camera custom:', e);
                }
            }
        }

        // SEC-03: Helper pour echapper le HTML et prevenir XSS
        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }

        function updateConfigSummary() {
            // SEC-03: Utiliser escapeHtml pour prevenir les injections XSS
            const cadreur = escapeHtml(config.cadreur || '?');
            const camera = escapeHtml(config.camera || '?');
            const date = escapeHtml(config.shootDate || '?');
            const modeIcon = config.importMode === 'folder' ? '💾' : '📄';
            const modeText = config.importMode === 'folder' ? 'Carte' : 'Fichiers';
            document.getElementById('configSummary').innerHTML = `
                👤 <strong>${cadreur}</strong> · 📷 ${camera} · 📅 ${date} · ${modeIcon} ${modeText}
            `;
        }

        function goToConfig() {
            showSection('configSection');
        }

        // ============================================================
        // Step 2: File Selection
        // ============================================================

        // Configure l'interface de la section upload selon le mode choisi
        function setupUploadSection() {
            const isFolder = config.importMode === 'folder';

            // Mettre à jour le titre
            document.getElementById('uploadTitle').textContent = isFolder
                ? 'Selection du dossier'
                : 'Selection des fichiers';

            // Mettre à jour la drop zone
            document.getElementById('dropZoneIcon').textContent = isFolder ? '📁' : '📄';
            document.getElementById('dropZoneText').textContent = isFolder
                ? 'Glissez votre dossier ici'
                : 'Glissez vos fichiers ici';
            document.getElementById('dropZoneHint').textContent = isFolder
                ? 'ou cliquez pour selectionner un dossier'
                : 'ou cliquez pour selectionner des fichiers';
        }

        // Déclenche le bon input file selon le mode
        function triggerFileInput() {
            if (config.importMode === 'folder') {
                document.getElementById('folderInput').click();
            } else {
                document.getElementById('filesInput').click();
            }
        }

        // Setup drop zone
        document.addEventListener('DOMContentLoaded', async function() {
            const dropZone = document.getElementById('dropZone');
            const folderInput = document.getElementById('folderInput');
            const filesInput = document.getElementById('filesInput');

            dropZone.addEventListener('dragover', (e) => {
                e.preventDefault();
                dropZone.classList.add('dragover');
            });

            dropZone.addEventListener('dragleave', () => {
                dropZone.classList.remove('dragover');
            });

            dropZone.addEventListener('drop', (e) => {
                e.preventDefault();
                dropZone.classList.remove('dragover');
                handleFiles(e.dataTransfer.files);
            });

            // Gestionnaire pour les deux inputs
            folderInput.addEventListener('change', (e) => {
                handleFiles(e.target.files);
            });

            filesInput.addEventListener('change', (e) => {
                handleFiles(e.target.files);
            });

            // Afficher l'overlay de chargement
            document.getElementById('loadingOverlay').classList.remove('hidden');

            // Charger le token sauvegarde (le seul element editable par l'utilisateur)
            const savedConfig = getSavedConfig();
            if (savedConfig.apiToken) {
                document.getElementById('apiToken').value = savedConfig.apiToken;
            }

            // Definir la date par defaut a aujourd'hui
            document.getElementById('shootDate').valueAsDate = new Date();

            try {
                // Auto-detection du serveur et chargement de la config admin
                const serverDetected = await initializeServerConnection();

                if (serverDetected) {
                    // Charger les listes depuis le serveur
                    await loadConfigLists();
                } else {
                    // Pas de serveur detecte, utiliser les valeurs par defaut
                    populateSelectsWithDefaults();
                }
            } catch (error) {
                console.error('Erreur initialisation:', error);
                populateSelectsWithDefaults();
            }

            // v10.14: Initialiser l'identification du device
            await initDeviceInfo();

            // v10.14: Vérifier si ce device est bloqué
            await checkDeviceBlocked();

            // Masquer l'overlay de chargement
            document.getElementById('loadingOverlay').classList.add('hidden');

            // Verifier si un upload peut etre repris
            await checkForResumableUpload();

            // Mettre a jour les contraintes de date
            updateDateConstraints();

            // v11.1: Démarrer le heartbeat si token présent et serveur détecté
            if (savedConfig.apiToken && config.serverUrl) {
                config.apiToken = savedConfig.apiToken;
                startPwaHeartbeat();
            }
        });

        async function handleFiles(fileList) {
            const files = Array.from(fileList);

            // Filter out hidden files and system files
            const validFiles = files.filter(f => {
                const name = f.name;
                return !name.startsWith('.') &&
                       !name.includes('.DS_Store') &&
                       !name.includes('Thumbs.db');
            });

            if (validFiles.length === 0) {
                showStatus('Aucun fichier valide trouvé', 'warning');
                return;
            }

            uploadState.files = validFiles;
            uploadState.totalBytes = validFiles.reduce((sum, f) => sum + f.size, 0);

            renderFileList();
            updateFileSummary();
            updateFileListButtons();
        }

        function renderFileList() {
            const listEl = document.getElementById('fileList');
            // SEC-03: Echapper les noms de fichiers pour prevenir XSS
            listEl.innerHTML = uploadState.files.map((file, index) => {
                const fileName = escapeHtml(file.webkitRelativePath || file.name);
                return `
                <div class="file-item">
                    <div class="file-info">
                        <span>&#128196;</span>
                        <span class="file-name" title="${fileName}">
                            ${fileName}
                        </span>
                    </div>
                    <span class="file-size">${formatBytes(file.size)}</span>
                    <button class="file-remove" onclick="removeFile(${index})">x</button>
                </div>
            `}).join('');
        }

        function removeFile(index) {
            uploadState.files.splice(index, 1);
            uploadState.totalBytes = uploadState.files.reduce((sum, f) => sum + f.size, 0);
            renderFileList();
            updateFileSummary();
            updateFileListButtons();
        }

        function clearFileList() {
            uploadState.files = [];
            uploadState.totalBytes = 0;
            renderFileList();
            updateFileSummary();
            updateFileListButtons();
            // Reset les inputs file pour permettre de re-selectionner
            document.getElementById('folderInput').value = '';
            document.getElementById('filesInput').value = '';
            showStatus('Liste des fichiers vidée', 'success');
        }

        function updateFileListButtons() {
            const hasFiles = uploadState.files.length > 0;
            document.getElementById('startUploadBtn').disabled = !hasFiles;
            document.getElementById('clearListBtn').style.display = hasFiles ? 'inline-flex' : 'none';
        }

        function updateFileSummary() {
            document.getElementById('fileSummary').textContent =
                `${uploadState.files.length} fichier(s) - ${formatBytes(uploadState.totalBytes)}`;
        }

        // ============================================================
        // Step 3: Upload
        // ============================================================

        async function startUpload() {
            if (uploadState.files.length === 0) return;

            // v10.14.1: Vérifier si bloqué par un administrateur AVANT isUploading
            if (uploadState.cancelledByAdmin) {
                // v10.14.1: Vérifier auprès du serveur si le job a été archivé
                if (uploadState.jobId) {
                    try {
                        const response = await fetch(
                            `${config.serverUrl}/api/jobs/${uploadState.jobId}/status`,
                            { headers: { 'X-API-Token': config.apiToken } }
                        );
                        if (response.ok) {
                            const jobStatus = await response.json();
                            if (jobStatus.archived || jobStatus.status === 'ARCHIVED') {
                                // L'admin a archivé → débloquer l'utilisateur
                                console.log('Job archivé par admin - déblocage utilisateur');
                                uploadState.cancelledByAdmin = false;
                                uploadState.isUploading = false;
                                hidePersistentAdminMessage();
                                // Continuer avec l'upload
                            } else {
                                // Toujours bloqué - réafficher le bandeau (cohérent)
                                showPersistentAdminMessage('Transfert annulé par un administrateur. Veuillez réessayer plus tard.');
                                return;
                            }
                        }
                    } catch (e) {
                        console.warn('Impossible de vérifier le statut du job:', e);
                        // En cas d'erreur réseau, réafficher le bandeau
                        showPersistentAdminMessage('Transfert annulé par un administrateur. Veuillez réessayer plus tard.');
                        return;
                    }
                } else {
                    // Pas de jobId mais flag actif - réafficher le bandeau
                    showPersistentAdminMessage('Transfert annulé par un administrateur. Veuillez réessayer plus tard.');
                    return;
                }
            }

            // PWA-M02: Protection contre les uploads multiples simultanes
            if (uploadState.isUploading) {
                showStatus('Un upload est déjà en cours', 'error');
                return;
            }
            uploadState.isUploading = true;

            uploadState.isPaused = false;
            uploadState.isCancelled = false;
            // v10.14.1: NE PAS reset cancelledByAdmin ici - seul l'archivage peut le faire
            uploadState.uploadedBytes = 0;
            uploadState.startTime = Date.now();
            uploadState.currentFileIndex = 0;

            showSection('progressSection');

            try {
                // Initialize xxhash
                await initXXHash();

                // ============================================================
                // ETAPE 1: Hash RAPIDE pour detection doublons (serveur)
                // ============================================================
                showStatus('Analyse rapide de la carte...', 'warning');
                document.getElementById('currentFileName').textContent = 'Calcul des signatures rapides...';

                // v10.13.1: let au lieu de const car quickManifest peut être filtré en mode DELTA
                let quickManifest = await computeQuickManifest();
                const cardSignature = await computeCardSignature(quickManifest);

                // Stocker pour enregistrement serveur apres upload
                uploadState.quickManifest = quickManifest;
                uploadState.cardSignature = cardSignature;

                console.log(`Signature carte: ${cardSignature.substring(0, 16)}... (${quickManifest.length} fichiers)`);

                // v10.15: Identification carte via nouveau systeme HashMap+SQLite (ultra-rapide)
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
                        source: 'pwa'
                    })
                });

                if (!identifyResponse.ok) {
                    console.warn('Identification echouee, on continue comme nouvelle carte...');
                } else {
                    const identifyResult = await identifyResponse.json();
                    console.log('Resultat identification v10.15:', identifyResult);

                    // Gerer les differents cas avec le nouveau format
                    const userChoice = await handleCardIdentification(identifyResult, quickManifest);

                    if (userChoice === 'CANCEL') {
                        // Réinitialiser complètement l'état
                        uploadState.files = [];
                        uploadState.totalBytes = 0;
                        uploadState.isUploading = false;
                        uploadState.uploadId = null;
                        uploadState.jobId = null;
                        uploadState.cardSignature = null;
                        uploadState.quickManifest = null;

                        // Réinitialiser l'UI de progression
                        document.getElementById('progressBar').style.width = '0%';
                        document.getElementById('progressBar').textContent = '0%';
                        document.getElementById('progressBar').classList.remove('verifying');
                        document.getElementById('currentFileName').textContent = '-';
                        document.getElementById('statFiles').textContent = '0/0';
                        document.getElementById('statSpeed').textContent = '-- MB/s';
                        document.getElementById('statEta').textContent = '--:--';

                        // Vider l'UI de la liste des fichiers
                        document.getElementById('fileList').innerHTML = '';
                        document.getElementById('fileSummary').textContent = '';
                        document.getElementById('startUploadBtn').disabled = true;
                        document.getElementById('clearListBtn').style.display = 'none';

                        // Reset les inputs file
                        document.getElementById('folderInput').value = '';
                        document.getElementById('filesInput').value = '';

                        // Revenir à la page de configuration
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

                        // Filtrer aussi quickManifest pour coherence avec serveur
                        quickManifest = quickManifest.filter(qm => newFilePaths.has(qm.path));

                        console.log(`Mode DELTA: ${uploadState.files.length} nouveaux fichiers`);
                        showStatus(`${uploadState.files.length} nouveaux fichiers a uploader`, 'warning');
                    }

                    // FORCE ou CONTINUE: on continue normalement avec tous les fichiers
                    console.log(`[DEBUG] userChoice=${userChoice}, quickManifest.length=${quickManifest.length}`);
                }

                console.log('[DEBUG] Après identification, préparation du manifest...');

                // ============================================================
                // ETAPE 2: Upload des fichiers (PAS de hash complet - v10.9)
                // ============================================================
                // On utilise le quickManifest pour l'upload.
                // Le serveur verifiera l'integrite via quick_hash (premier+dernier Mo)
                // C'est suffisant et BEAUCOUP plus rapide que le hash complet.

                // Construire le manifest pour l'API init (format attendu par le serveur)
                // v10.13.1: quickManifest est maintenant filtré en mode DELTA
                console.log(`[DEBUG] Construction filesManifest à partir de ${quickManifest.length} fichiers`);
                const filesManifest = quickManifest.map(qm => ({
                    path: qm.path,
                    size: qm.size,
                    xxhash64: qm.quick_hash  // Le serveur utilisera ce quick_hash pour verifier
                }));
                console.log(`[DEBUG] filesManifest créé: ${filesManifest.length} fichiers`);

                // Calculer la taille totale des fichiers qui seront RÉELLEMENT uploadés (ceux du manifest)
                const manifestTotalBytes = filesManifest.reduce((sum, f) => sum + f.size, 0);
                console.log(`[DEBUG] manifestTotalBytes = ${manifestTotalBytes}`);

                let initData;

                // v10.12: Mode reprise ou nouveau upload?
                if (uploadState.isResuming && uploadState.uploadId) {
                    // ============================================================
                    // REPRISE: Utiliser l'upload existant (pas de nouveau job)
                    // ============================================================
                    console.log(`Mode REPRISE: upload ${uploadState.uploadId}`);
                    showStatus('Reprise du transfert...', 'warning');

                    const resumeResponse = await fetch(`${config.serverUrl}/api/uploads/${uploadState.uploadId}/resume`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-API-Token': config.apiToken
                        }
                    });

                    if (!resumeResponse.ok) {
                        // Si la reprise echoue, on repart de zero
                        console.warn('Reprise echouee, demarrage nouveau upload...');
                        uploadState.isResuming = false;
                        uploadState.uploadId = null;
                        uploadState.completedFiles = [];
                    } else {
                        initData = await resumeResponse.json();

                        if (initData.status === 'resumable') {
                            uploadState.uploadId = initData.upload_id;
                            uploadState.jobId = initData.job_id;
                            // Utiliser l'index du serveur pour savoir ou reprendre
                            uploadState.currentFileIndex = initData.current_file_index || 0;
                            uploadState.completedFiles = initData.completed_files || [];
                            // v10.12.1: Logs détaillés pour debug reprise
                            console.log(`=== REPRISE UPLOAD ===`);
                            console.log(`Upload ID: ${initData.upload_id}`);
                            console.log(`Job ID: ${initData.job_id}`);
                            console.log(`Fichiers complétés: ${initData.completed_files?.length || 0}/${initData.total_files}`);
                            console.log(`Progress serveur: ${initData.progress}%`);
                            if (initData.completed_files?.length > 0) {
                                console.log(`Liste fichiers déjà uploadés:`);
                                initData.completed_files.forEach((f, i) => console.log(`  ${i+1}. ${f}`));
                            }
                        } else {
                            // Upload non resumable (completed, expired, etc.)
                            console.warn(`Upload non resumable: ${initData.status}`);
                            uploadState.isResuming = false;
                            uploadState.uploadId = null;
                        }
                    }
                }

                // Si pas en mode reprise (ou reprise echouee), initialiser un nouveau upload
                // v10.14: Vérifier si device bloqué avant de commencer
                if (isDeviceBlocked) {
                    throw new Error('Vous êtes temporairement bloqué par un administrateur');
                }

                if (!uploadState.isResuming || !uploadState.uploadId) {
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
                            // v10.14: Identification device pour traçabilité et blocage
                            device_id: deviceInfo.device_id,
                            local_ip: deviceInfo.local_ip,
                            session_id: deviceInfo.session_id,
                            files_manifest: filesManifest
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
                // Mettre à jour totalBytes pour refléter uniquement les fichiers qui seront uploadés
                uploadState.totalBytes = manifestTotalBytes;
                console.log('Upload initialized:', initData, `(${filesManifest.length} fichiers, ${formatBytes(manifestTotalBytes)})`);

                // v10.10 - Démarrer le polling des ordres du dashboard
                startCommandPolling();

                // Sauvegarder l'etat pour reprise eventuelle
                saveUploadState();

                // Upload each file
                // v10.9.1 FIX: Créer un index par chemin pour éviter le désalignement
                // uploadState.files peut contenir des fichiers ignorés que quickManifest n'a pas
                const manifestByPath = {};
                for (const item of filesManifest) {
                    manifestByPath[item.path] = item;
                }

                // v10.12: Creer un Set des fichiers deja completes (pour mode reprise)
                const completedFilesSet = new Set(uploadState.completedFiles || []);
                let skippedCount = 0;
                let skippedBytes = 0;

                // v10.12.1: Log détaillé du mode reprise
                if (uploadState.isResuming) {
                    console.log(`=== BOUCLE UPLOAD (MODE REPRISE) ===`);
                    console.log(`Fichiers dans completedFilesSet: ${completedFilesSet.size}`);
                    console.log(`Contenu du Set:`, Array.from(completedFilesSet));
                    // v10.12.1: Réinitialiser le timestamp pour calcul vitesse correct
                    uploadState.resumeStartTime = Date.now();
                }

                for (let i = 0; i < uploadState.files.length; i++) {
                    if (uploadState.isCancelled) break;

                    const file = uploadState.files[i];
                    const filePath = file.webkitRelativePath || file.name;

                    // Ignorer les fichiers qui ne sont pas dans le manifest (fichiers système)
                    const manifestItem = manifestByPath[filePath];
                    if (!manifestItem) {
                        console.log(`Fichier ignoré (pas dans manifest): ${filePath}`);
                        continue;
                    }

                    // v10.12: En mode reprise, sauter les fichiers deja completes
                    if (uploadState.isResuming && completedFilesSet.has(filePath)) {
                        console.log(`✓ Fichier SAUTÉ (déjà uploadé): ${filePath} (${formatBytes(file.size)})`);
                        skippedCount++;
                        skippedBytes += file.size;
                        // Mettre a jour uploadedBytes pour refleter les fichiers deja uploades
                        uploadState.uploadedBytes += file.size;
                        // v10.12.1: Tracker séparément les bytes sautés pour calcul vitesse
                        uploadState.skippedBytes += file.size;
                        continue;
                    }

                    // v10.12.1: Log pour fichier qui sera uploadé
                    if (uploadState.isResuming) {
                        console.log(`→ Fichier à uploader: ${filePath} (${formatBytes(file.size)})`);
                    }

                    // PWA-M05: Mettre a jour currentFileIndex AVANT l'upload pour tracking
                    // mais sauvegarder APRES completion pour eviter de sauter des fichiers
                    uploadState.currentFileIndex = i;
                    await uploadFile(file, manifestItem);

                    // PWA-M05: Sauvegarder l'etat avec l'index du PROCHAIN fichier
                    // pour que la reprise ne re-uploade pas le fichier actuel
                    uploadState.currentFileIndex = i + 1;
                    saveUploadState();
                }

                if (skippedCount > 0) {
                    console.log(`=== RÉSUMÉ REPRISE ===`);
                    console.log(`Fichiers sautés: ${skippedCount}`);
                    console.log(`Données économisées: ${formatBytes(skippedBytes)}`);
                }

                if (!uploadState.isCancelled) {
                    // Complete upload et enregistrer la carte
                    await completeUpload(filesManifest);
                }

            } catch (error) {
                console.error('Upload error:', error);

                // v10.12.2: Arrêter le polling en cas d'erreur
                stopCommandPolling();

                // v10.12.2: Marquer comme non-uploading pour permettre la reprise
                uploadState.isUploading = false;

                // Notifier le serveur de l'erreur (pour historique)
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
                        console.log('Erreur signalee au serveur');
                    } catch (reportError) {
                        console.warn('Impossible de signaler erreur au serveur:', reportError);
                    }
                }

                // v10.16: Si l'état est CORRUPTED, afficher la section dédiée
                if (uploadState.status === 'CORRUPTED') {
                    showCorruptedSection(error.message);
                    return;
                }

                // Proposer de reprendre ou abandonner
                const errorMsg = error.message.includes('fetch')
                    ? 'Connexion perdue. Cliquez sur Reprendre quand le reseau est retabli.'
                    : error.message;

                showStatus(`Erreur: ${errorMsg}`, 'error');

                // Conserver la barre de progression à sa position actuelle
                const currentProgress = (uploadState.uploadedBytes / uploadState.totalBytes) * 100;
                document.getElementById('progressBar').style.width = `${currentProgress}%`;
                document.getElementById('progressBar').textContent = `ERREUR - ${Math.round(currentProgress)}%`;
                document.getElementById('progressBar').style.backgroundColor = '#dc3545';

                // Afficher boutons de reprise
                const pauseBtn = document.getElementById('pauseBtn');
                pauseBtn.textContent = '▶️ Reprendre';
                pauseBtn.onclick = () => retryUpload();
                pauseBtn.disabled = false;

                const cancelBtn = document.getElementById('cancelBtn');
                cancelBtn.textContent = '❌ Abandonner';
                cancelBtn.onclick = () => abandonUpload();
            }
        }

        // v10.16: Afficher l'écran d'erreur de vérification (CORRUPTED)
        function showCorruptedSection(errorMessage) {
            document.getElementById('corruptedMessage').textContent = errorMessage || 'Certains fichiers n\'ont pas ete transferes correctement.';

            // Afficher les détails si disponibles
            const detailsEl = document.getElementById('corruptedDetails');
            if (uploadState.corruptedFiles && uploadState.corruptedFiles.length > 0) {
                detailsEl.innerHTML = uploadState.corruptedFiles.map(f =>
                    `<div style="color: var(--error);">❌ ${escapeHtml(f)}</div>`
                ).join('');
                detailsEl.style.display = 'block';
            } else {
                detailsEl.style.display = 'none';
            }

            showSection('corruptedSection');
        }

        // v10.12.2: Abandonner proprement un upload en erreur
        function abandonUpload() {
            if (confirm('Voulez-vous vraiment abandonner ce transfert ?\n\nVous pourrez le reprendre plus tard en sélectionnant les mêmes fichiers.')) {
                // Sauvegarder l'état pour reprise ultérieure
                saveUploadState();

                // Réinitialiser l'interface
                uploadState.isUploading = false;
                uploadState.isPaused = false;
                uploadState.isCancelled = true;

                // Retourner à la page de sélection
                showSection('uploadSection');
                showStatus('Transfert abandonné - Vous pouvez le reprendre plus tard', 'warning');

                // Reset de l'affichage
                document.getElementById('progressBar').style.backgroundColor = '';
                document.getElementById('progressBar').style.width = '0%';
                document.getElementById('progressBar').textContent = '';
                document.getElementById('pauseBtn').textContent = 'Pause';
                document.getElementById('pauseBtn').onclick = togglePause;
                document.getElementById('cancelBtn').textContent = 'Annuler';
                document.getElementById('cancelBtn').onclick = cancelUpload;
            }
        }

        async function retryUpload() {
            // v10.12.2: Reprendre l'upload après une erreur (même session)
            console.log('Reprise upload depuis fichier', uploadState.currentFileIndex);

            // v10.12.2: Remettre le flag uploading
            uploadState.isUploading = true;
            uploadState.isPaused = false;
            uploadState.isCancelled = false;

            // Reset l'affichage
            document.getElementById('progressBar').style.backgroundColor = '';
            document.getElementById('pauseBtn').textContent = 'Pause';
            document.getElementById('pauseBtn').onclick = togglePause;
            document.getElementById('cancelBtn').textContent = 'Annuler';
            document.getElementById('cancelBtn').onclick = cancelUpload;

            // v10.12.2: Redémarrer le polling
            startCommandPolling();

            try {
                showStatus('Reprise en cours...', 'warning');

                // Utiliser le quickManifest stocke (v10.9 - plus de hash complet)
                // Si pas disponible, le recalculer
                let quickManifest = uploadState.quickManifest;
                if (!quickManifest) {
                    await initXXHash();
                    quickManifest = await computeQuickManifest();
                    uploadState.quickManifest = quickManifest;
                }

                // Construire filesManifest depuis quickManifest
                const filesManifest = quickManifest.map(qm => ({
                    path: qm.path,
                    size: qm.size,
                    xxhash64: qm.quick_hash
                }));

                // v10.9.1 FIX: Index par chemin pour éviter le désalignement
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

                    // PWA-M05: Mettre a jour currentFileIndex AVANT pour tracking UI
                    uploadState.currentFileIndex = i;
                    await uploadFile(file, manifestItem);

                    // PWA-M05: Sauvegarder avec l'index du PROCHAIN fichier apres completion
                    uploadState.currentFileIndex = i + 1;
                    saveUploadState();
                }

                if (!uploadState.isCancelled) {
                    await completeUpload(filesManifest);
                }

            } catch (error) {
                console.error('Retry error:', error);

                // v10.12.2: Même gestion d'erreur que startUpload()
                stopCommandPolling();
                uploadState.isUploading = false;

                const errorMsg = error.message.includes('fetch')
                    ? 'Connexion perdue. Cliquez sur Reprendre quand le reseau est retabli.'
                    : error.message;

                showStatus(`Erreur: ${errorMsg}`, 'error');

                // Conserver la barre de progression à sa position actuelle
                const currentProgress = (uploadState.uploadedBytes / uploadState.totalBytes) * 100;
                document.getElementById('progressBar').style.width = `${currentProgress}%`;
                document.getElementById('progressBar').textContent = `ERREUR - ${Math.round(currentProgress)}%`;
                document.getElementById('progressBar').style.backgroundColor = '#dc3545';

                // Afficher boutons de reprise
                document.getElementById('pauseBtn').textContent = '▶️ Reprendre';
                document.getElementById('pauseBtn').onclick = () => retryUpload();
                document.getElementById('cancelBtn').textContent = '❌ Abandonner';
                document.getElementById('cancelBtn').onclick = () => abandonUpload();
            }
        }

        async function handleDuplicateCheck(checkResult, quickManifest) {
            // DEPRECATED v10.15: Utiliser handleCardIdentification a la place
            // Conserve pour compatibilite avec ancien endpoint check-v2
            console.warn('handleDuplicateCheck est deprecated, utiliser handleCardIdentification');
            return handleCardIdentification(checkResult, quickManifest);
        }

        // ============================================================
        // v11.1.2: REPAIR CIBLÉ DES FICHIERS CORROMPUS
        // ============================================================

        /**
         * Affiche la section des fichiers corrompus avec les détails.
         * @param {string} errorMessage - Message d'erreur principal
         * @param {Array} corruptedFiles - Liste des fichiers corrompus (optionnel)
         */
        function showCorruptedSection(errorMessage, corruptedFiles = null) {
            showSection('corruptedSection');

            document.getElementById('corruptedMessage').textContent =
                errorMessage || 'Certains fichiers n\'ont pas été transférés correctement.';

            // Afficher les détails si disponibles
            const detailsEl = document.getElementById('corruptedDetails');
            if (corruptedFiles && corruptedFiles.length > 0) {
                detailsEl.innerHTML = corruptedFiles.map(f =>
                    `❌ ${f.path || f} (${f.error || 'erreur'})`
                ).join('<br>');
                detailsEl.style.display = 'block';

                // Stocker pour le repair
                uploadState.corruptedFiles = corruptedFiles;
            } else {
                detailsEl.style.display = 'none';
            }

            // Afficher info si fichiers source disponibles
            const repairInfo = document.getElementById('repairInfo');
            if (uploadState.files && uploadState.files.length > 0) {
                repairInfo.style.display = 'none'; // Fichiers encore en mémoire
            } else {
                repairInfo.style.display = 'block'; // Devra re-sélectionner
            }
        }

        /**
         * v11.1.2: Répare uniquement les fichiers corrompus (repair ciblé).
         *
         * Flux:
         * 1. Récupère la liste des fichiers corrompus depuis le serveur
         * 2. Vérifie que les fichiers source sont disponibles (en mémoire ou re-sélection)
         * 3. Filtre pour ne garder que les fichiers à réparer
         * 4. Initialise le repair côté serveur
         * 5. Upload uniquement les fichiers corrompus
         * 6. Finalise et re-vérifie
         */
        async function repairCorruptedFiles() {
            console.log('🔧 [REPAIR] Démarrage repair ciblé...');

            // Vérifier qu'on a un upload_id
            if (!uploadState.uploadId) {
                showStatus('Erreur: pas d\'upload en cours', 'error');
                return;
            }

            try {
                // Étape 1: Récupérer la liste des fichiers corrompus depuis le serveur
                showStatus('Récupération des fichiers corrompus...', 'warning');

                const corruptedResponse = await fetch(
                    `${config.serverUrl}/api/uploads/${uploadState.uploadId}/corrupted-files`,
                    {
                        headers: { 'X-API-Token': config.apiToken }
                    }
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
                    // Peut-être relancer une vérification?
                    return;
                }

                console.log(`🔧 [REPAIR] ${corruptedFiles.length} fichiers à réparer`);

                // Étape 2: Vérifier que les fichiers source sont disponibles
                const corruptedPaths = new Set(corruptedFiles.map(f => f.path));
                let filesToRepair = [];

                if (uploadState.files && uploadState.files.length > 0) {
                    // Fichiers encore en mémoire - filtrer pour ne garder que les corrompus
                    filesToRepair = uploadState.files.filter(f => {
                        const path = f.webkitRelativePath || f.name;
                        return corruptedPaths.has(path);
                    });

                    if (filesToRepair.length === 0) {
                        // Les fichiers corrompus ne sont plus dans la liste
                        showStatus('Les fichiers source ne sont plus disponibles. Veuillez re-sélectionner la carte.', 'error');
                        document.getElementById('repairInfo').style.display = 'block';
                        return;
                    }

                    if (filesToRepair.length < corruptedFiles.length) {
                        console.warn(`⚠️ [REPAIR] Seulement ${filesToRepair.length}/${corruptedFiles.length} fichiers trouvés`);
                    }
                } else {
                    // Fichiers non disponibles - demander re-sélection
                    showStatus('Veuillez re-sélectionner la carte source pour réparer les fichiers.', 'error');
                    document.getElementById('repairInfo').style.display = 'block';

                    // TODO: Implémenter re-sélection et filtrage automatique
                    // Pour l'instant, on demande à l'utilisateur de recommencer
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
                        body: JSON.stringify({
                            files_manifest: repairManifest
                        })
                    }
                );

                if (!repairResponse.ok) {
                    const errData = await repairResponse.json().catch(() => ({}));
                    throw new Error(errData.detail || `Erreur serveur: ${repairResponse.status}`);
                }

                const repairData = await repairResponse.json();
                console.log('🔧 [REPAIR] Repair initialisé:', repairData);

                // Étape 5: Upload des fichiers corrompus
                showSection('progressSection');
                showStatus(`Réparation de ${filesToRepair.length} fichiers...`, 'warning');

                // Configurer l'état pour le repair
                uploadState.isUploading = true;
                uploadState.isPaused = false;
                uploadState.isCancelled = false;
                uploadState.isRepairing = true;
                uploadState.uploadedBytes = 0;
                uploadState.totalBytes = filesToRepair.reduce((sum, f) => sum + f.size, 0);
                uploadState.startTime = Date.now();
                uploadState.currentFileIndex = 0;

                // Démarrer le polling
                startCommandPolling();

                // Créer index par chemin
                const manifestByPath = {};
                for (const item of repairManifest) {
                    manifestByPath[item.path] = item;
                }

                // Upload chaque fichier corrompu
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

                // Rester sur la section corrupted pour permettre de réessayer
                showCorruptedSection(error.message, uploadState.corruptedFiles);
            }
        }

        /**
         * Calcule le quick hash pour un seul fichier.
         * Utilisé par repairCorruptedFiles() pour recalculer le manifest.
         */
        async function computeQuickHashForFile(file) {
            const SAMPLE_SIZE = QUICK_HASH_SAMPLE_SIZE;
            const THRESHOLD = QUICK_HASH_THRESHOLD;

            // Petits fichiers: hash spécial
            if (file.size < THRESHOLD) {
                return `small_${file.size}`;
            }

            const hasher = xxhashInstance.create64();

            // Premier Mo
            const firstChunk = file.slice(0, SAMPLE_SIZE);
            const firstData = new Uint8Array(await firstChunk.arrayBuffer());
            hasher.update(firstData);

            // Dernier Mo
            const lastChunk = file.slice(-SAMPLE_SIZE);
            const lastData = new Uint8Array(await lastChunk.arrayBuffer());
            hasher.update(lastData);

            return hasher.digest().toString(16);
        }

        // ============================================================
        // v10.16: MODAL DE DÉCISION UTILISATEUR
        // ============================================================

        // Variable pour stocker le resolver de la promesse du modal
        let modalResolver = null;

        /**
         * Affiche le modal de décision et retourne une promesse avec le choix
         */
        function showDecisionModal(options) {
            return new Promise((resolve) => {
                modalResolver = resolve;

                // Masquer le status message pour éviter confusion avec le modal
                hideStatus();

                // Configurer le modal
                document.getElementById('modalIcon').textContent = options.icon || '📁';
                document.getElementById('modalTitle').textContent = options.title || 'Choix requis';
                document.getElementById('modalMessage').textContent = options.message || '';

                // Stats (si présentes)
                const statsEl = document.getElementById('modalStats');
                if (options.existingCount !== undefined && options.newCount !== undefined) {
                    document.getElementById('modalExisting').textContent = options.existingCount;
                    document.getElementById('modalNew').textContent = options.newCount;
                    statsEl.style.display = 'flex';
                } else {
                    statsEl.style.display = 'none';
                }

                // Générer les boutons
                const buttonsEl = document.getElementById('modalButtons');
                buttonsEl.innerHTML = '';

                options.buttons.forEach((btn, index) => {
                    const button = document.createElement('button');
                    button.className = `btn ${btn.primary ? 'btn-primary' : 'btn-secondary'} ${btn.recommended ? 'btn-recommended' : ''}`;
                    button.textContent = btn.label;
                    button.onclick = () => {
                        // Capturer la référence AVANT hideDecisionModal qui la met à null
                        const resolver = modalResolver;
                        hideDecisionModal();
                        if (resolver) resolver(btn.value);
                    };
                    buttonsEl.appendChild(button);
                });

                // Afficher le modal
                document.getElementById('decisionModal').style.display = 'flex';
            });
        }

        function hideDecisionModal() {
            document.getElementById('decisionModal').style.display = 'none';
            modalResolver = null;
        }

        // Affiche une alerte modale simple (pour erreurs de validation)
        function showAlert(message, icon = '⚠️') {
            return showDecisionModal({
                icon: icon,
                title: 'Attention',
                message: message,
                buttons: [{ label: 'OK', value: 'ok', primary: true }]
            });
        }

        async function handleCardIdentification(result, quickManifest) {
            // v10.16: Gere le resultat du nouveau systeme d'identification
            // Retourne: 'CONTINUE', 'CANCEL', 'DELTA', 'FORCE'

            const status = result.status;

            if (status === 'NEW') {
                // Carte nouvelle, on continue normalement
                console.log('Nouvelle carte detectee');
                return 'CONTINUE';
            }

            if (status === 'EXACT_MATCH') {
                // v10.17.20: Messages simplifiés pour mobile
                console.log('Doublon exact detecte:', result);
                const count = result.existing_files_count || quickManifest.length;

                return await showDecisionModal({
                    icon: '⚠️',
                    title: 'Fichiers déjà importés',
                    message: `Ces ${count} fichiers ont déjà été transférés.`,
                    buttons: [
                        { label: 'Annuler', value: 'CANCEL', primary: false },
                        { label: 'Nouvelle copie', value: 'FORCE', primary: true }
                    ]
                });
            }

            if (status === 'PARTIAL_MATCH') {
                const newCount = result.new_files_count || 0;
                const existingCount = result.existing_files_count || 0;

                // Si prompt requis, demander confirmation
                if (result.prompt_required) {
                    // v10.17.20: Messages simplifiés pour mobile
                    console.log('PARTIAL_MATCH avec prompt:', result);

                    return await showDecisionModal({
                        icon: '📁',
                        title: 'Fichiers existants détectés',
                        message: `${existingCount} fichiers déjà copiés, ${newCount} nouveaux.`,
                        existingCount: existingCount,
                        newCount: newCount,
                        buttons: [
                            { label: 'Annuler', value: 'CANCEL', primary: false },
                            { label: 'Tout recopier', value: 'FORCE', primary: false },
                            { label: `${newCount} nouveaux`, value: 'DELTA', primary: true, recommended: true }
                        ]
                    });
                } else {
                    // DELTA automatique (peu de nouveaux fichiers)
                    console.log(`Mode DELTA automatique: ${newCount} nouveaux fichiers`);
                    return 'DELTA';
                }
            }

            if (status === 'RESUMABLE') {
                // v10.17.20: Messages simplifiés pour mobile
                console.log('RESUMABLE detecte:', result);

                return await showDecisionModal({
                    icon: '🔄',
                    title: 'Transfert interrompu',
                    message: 'Un transfert précédent peut être repris.',
                    buttons: [
                        { label: 'Annuler', value: 'CANCEL', primary: false },
                        { label: 'Recommencer', value: 'FORCE', primary: false },
                        { label: 'Reprendre', value: 'DELTA', primary: true, recommended: true }
                    ]
                });
            }

            // Cas inconnu, on continue comme nouvelle carte (securite)
            console.warn('Status inconnu:', status);
            return 'CONTINUE';
        }

        // computeFilesManifest() SUPPRIMEE en v10.9
        // On utilise maintenant uniquement computeQuickManifest()
        // Le hash complet etait une perte de temps enorme (~60s pour 25 Go)

        async function computeQuickManifest() {
            // Manifeste RAPIDE pour detection doublons (premier+dernier Mo)
            const manifest = [];

            for (const file of uploadState.files) {
                const filePath = file.webkitRelativePath || file.name;

                // Ignorer les fichiers systeme
                if (shouldIgnoreFile(filePath)) {
                    continue;
                }

                // Ignorer les fichiers vides (0 octets) - souvent des fichiers système/metadata
                if (file.size === 0) {
                    console.log(`Fichier vide ignoré: ${filePath}`);
                    continue;
                }

                const quickHash = await computeFileHashQuick(file, filePath);
                manifest.push({
                    path: filePath,
                    size: file.size,
                    quick_hash: quickHash,
                    mtime: file.lastModified / 1000  // Timestamp en secondes
                });
            }

            return manifest;
        }

        function shouldIgnoreFile(filePath) {
            const fileName = filePath.split('/').pop();

            // Fichiers explicitement ignores
            if (IGNORED_FILES.includes(fileName)) return true;

            // v11.0.0: Exclure les fichiers MHL JSON (manifestes générés)
            if (fileName.endsWith('.mhl.json')) return true;

            // Prefixes ignores (fichiers caches, resource forks)
            for (const prefix of IGNORED_PREFIXES) {
                if (fileName.startsWith(prefix)) return true;
            }

            // Dossiers ignores
            const pathParts = filePath.split('/');
            for (const dir of pathParts.slice(0, -1)) {
                if (IGNORED_DIRS.includes(dir)) return true;
                if (dir.startsWith('.')) return true;  // Dossiers caches
            }

            return false;
        }

        async function computeFileHashQuick(file, filePath) {
            // Hash RAPIDE: premier Mo + dernier Mo (pour fichiers > 50 Mo)
            // Compatible avec l'agent macOS _generate_quick_manifest()
            // v10.17.12: Harmonisation avec macOS - virtual_sig_v2 pour petits fichiers

            if (file.size < QUICK_HASH_THRESHOLD) {
                // v10.17.12: Petits fichiers: signature virtuelle (taille + chemin)
                // Identique à macOS card_scanner.py virtual_sig_v2
                const hasher = xxhashInstance.create64();
                const sigData = `${file.size}_${filePath}`;
                hasher.update(new TextEncoder().encode(sigData));
                return `small_${hasher.digest().toString(16)}`;
            }

            // Verifier que xxhash est initialise
            if (!xxhashInstance || typeof xxhashInstance.create64 !== 'function') {
                throw new Error('xxhash non initialise. Rechargez la page.');
            }

            try {
                const hasher = xxhashInstance.create64();

                // Premier Mo
                const firstChunk = file.slice(0, QUICK_HASH_SAMPLE_SIZE);
                const firstBuffer = await firstChunk.arrayBuffer();
                hasher.update(new Uint8Array(firstBuffer));

                // Dernier Mo (si fichier assez grand)
                if (file.size > QUICK_HASH_SAMPLE_SIZE) {
                    const lastStart = Math.max(0, file.size - QUICK_HASH_SAMPLE_SIZE);
                    const lastChunk = file.slice(lastStart, file.size);
                    const lastBuffer = await lastChunk.arrayBuffer();
                    hasher.update(new Uint8Array(lastBuffer));
                }

                const digest = hasher.digest();
                if (!digest) {
                    throw new Error('Hash digest retourne null');
                }
                return digest.toString(16);
            } catch (error) {
                console.error(`Erreur hash rapide ${file.name}:`, error);
                throw new Error(`Erreur calcul hash pour ${file.name}: ${error.message}`);
            }
        }

        // computeFileHashFull() SUPPRIMEE en v10.9
        // Le hash complet n'est plus necessaire - on utilise quick_hash uniquement

        async function computeCardSignature(quickManifest) {
            // Signature de carte = hash SHA256 de tous les fichiers tries
            // Compatible avec card_registry.compute_card_signature()

            const sortedFiles = quickManifest.slice().sort((a, b) => a.path.localeCompare(b.path));
            const signatureParts = sortedFiles.map(f => `${f.path}|${f.size}|${f.quick_hash}`);
            const signatureString = signatureParts.join('\n');

            // SHA256 en JS
            // Note: crypto.subtle n'est disponible qu'en HTTPS ou localhost
            // En HTTP, on utilise une alternative simple basee sur xxhash
            if (window.crypto && window.crypto.subtle) {
                // HTTPS ou localhost: utiliser SubtleCrypto (standard)
                try {
                    const buffer = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(signatureString));
                    return Array.from(new Uint8Array(buffer))
                        .map(b => b.toString(16).padStart(2, '0'))
                        .join('');
                } catch (error) {
                    console.warn('crypto.subtle.digest echoue, fallback xxhash:', error);
                }
            }

            // Fallback HTTP: utiliser xxhash (deja charge) comme alternative
            // Moins securise mais suffisant pour la detection de doublons
            console.log('Mode HTTP: utilisation xxhash pour signature carte');
            if (!xxhashInstance) {
                throw new Error('xxhash non initialise pour calculer la signature');
            }
            const hasher = xxhashInstance.create64();
            hasher.update(new TextEncoder().encode(signatureString));
            return hasher.digest().toString(16);
        }

        async function uploadFile(file, manifestItem) {
            const filePath = file.webkitRelativePath || file.name;
            const totalChunks = Math.ceil(file.size / CHUNK_SIZE);

            document.getElementById('currentFileName').textContent = filePath;

            for (let chunkIndex = 0; chunkIndex < totalChunks; chunkIndex++) {
                // Check for pause/cancel
                while (uploadState.isPaused) {
                    await new Promise(resolve => setTimeout(resolve, 100));
                }
                if (uploadState.isCancelled) return;

                const start = chunkIndex * CHUNK_SIZE;
                const end = Math.min(start + CHUNK_SIZE, file.size);
                const chunk = file.slice(start, end);

                // Upload chunk with retry
                await uploadChunkWithRetry(chunk, filePath, chunkIndex, totalChunks);

                // Update progress
                uploadState.uploadedBytes += (end - start);
                updateProgress();
            }

            // Complete file - verification rapide via quick_hash (v10.9)
            // Plus d'assemblage grace a l'ecriture directe, juste verification quick_hash
            const fileSizeGB = file.size / (1024 * 1024 * 1024);
            if (fileSizeGB > 1) {
                document.getElementById('currentFileName').textContent =
                    `Verification: ${filePath} (${fileSizeGB.toFixed(1)} GB)...`;
            }

            // v10.16: Utiliser fetchWithRetry pour la vérification de fichier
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
                    timeout: 60000,  // 1 minute max
                    context: `Vérification ${filePath.split('/').pop()}`
                }
            );

            const completeResult = await completeResponse.json();

            // Verifier l'integrite cote serveur
            if (completeResult.status === 'error' || completeResult.verified === false) {
                const errorMsg = `Erreur verification serveur pour ${filePath}: ` +
                                 (completeResult.error || 'Hash ou taille incorrect');
                console.error(errorMsg);
                throw new Error(errorMsg);
            }

            console.log(`Fichier verifie serveur: ${filePath} (hash: ${completeResult.hash})`);
        }

        async function uploadChunkWithRetry(chunk, filePath, chunkIndex, totalChunks) {
            const CHUNK_TIMEOUT_MS = 300000; // 5 minutes par chunk (pour connexions lentes)

            for (let attempt = 0; attempt < RETRY_ATTEMPTS; attempt++) {
                // AbortController pour timeout
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), CHUNK_TIMEOUT_MS);

                try {
                    // Encoder le chemin en Base64 pour eviter les problemes avec espaces/caracteres speciaux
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

                    if (!response.ok) {
                        const errorText = await response.text().catch(() => '');
                        throw new Error(`HTTP ${response.status}: ${errorText}`);
                    }

                    return await response.json();

                } catch (error) {
                    clearTimeout(timeoutId);

                    // Message d'erreur plus explicite
                    let errorMsg = error.message;
                    let errorType = 'réseau';
                    if (error.name === 'AbortError') {
                        errorMsg = `Timeout (${CHUNK_TIMEOUT_MS/1000}s) - connexion trop lente`;
                        errorType = 'timeout';
                    } else if (error.message.includes('fetch')) {
                        errorMsg = 'Connexion perdue - verifiez votre reseau';
                        errorType = 'réseau';
                    } else if (error.message.includes('HTTP 5')) {
                        errorType = 'serveur';
                    }

                    console.warn(`Chunk ${chunkIndex}/${totalChunks} tentative ${attempt + 1}/${RETRY_ATTEMPTS} echouee (${errorType}):`, errorMsg);

                    if (attempt < RETRY_ATTEMPTS - 1) {
                        // v10.16: Backoff exponentiel plus agressif (5s, 10s, 20s, 40s, 60s max)
                        const delay = Math.min(RETRY_DELAY_BASE * Math.pow(2, attempt), RETRY_DELAY_MAX);
                        console.log(`Nouvelle tentative dans ${delay/1000}s...`);

                        // v10.16: Afficher indicateur de reconnexion
                        showStatus(`Reconnexion... (${attempt + 1}/${RETRY_ATTEMPTS})`, 'warning');
                        document.getElementById('currentFileName').textContent =
                            `Reconnexion en cours... Prochaine tentative dans ${delay/1000}s`;

                        await new Promise(resolve => setTimeout(resolve, delay));

                        // Restaurer l'affichage normal
                        document.getElementById('currentFileName').textContent = filePath;
                    } else {
                        throw new Error(`Echec upload chunk ${chunkIndex}: ${errorMsg}`);
                    }
                }
            }
        }

        function updateProgress() {
            const progress = (uploadState.uploadedBytes / uploadState.totalBytes) * 100;

            // v10.12.1: Calcul vitesse correct en mode reprise
            // En reprise, on utilise resumeStartTime et on exclut les bytes sautés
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

            // v10.12.1: Stocker la vitesse pour transmission au dashboard
            uploadState.currentSpeed = speed;

            document.getElementById('progressBar').style.width = `${progress}%`;
            document.getElementById('progressBar').textContent = `${Math.round(progress)}%`;
            document.getElementById('statFiles').textContent =
                `${uploadState.currentFileIndex + 1}/${uploadState.files.length}`;
            document.getElementById('statSpeed').textContent = `${formatBytes(speed)}/s`;
            document.getElementById('statEta').textContent = formatTime(remaining);
        }

        async function completeUpload(filesManifest) {
            // v10.10 - Arreter le polling des commandes
            stopCommandPolling();

            // v10.16: État transitoire - TRANSFER_COMPLETE
            uploadState.status = 'TRANSFER_COMPLETE';
            document.getElementById('progressBar').style.width = '100%';
            document.getElementById('progressBar').textContent = 'Transfert terminé';
            document.getElementById('currentFileName').textContent = 'Vérification en cours...';
            showStatus('Vérification des fichiers...', 'warning');

            // v10.17.19: Notification VERIFYING_SERVER supprimée (route non existante)
            // Le serveur met à jour le statut automatiquement via /complete

            // v10.16: État transitoire - VERIFYING_SERVER
            uploadState.status = 'VERIFYING_SERVER';
            document.getElementById('progressBar').classList.add('verifying');
            document.getElementById('progressBar').textContent = 'Vérification...';

            // v10.16: Utiliser fetchWithRetry pour la finalisation (critique)
            const response = await fetchWithRetry(
                `${config.serverUrl}/api/uploads/${uploadState.uploadId}/complete`,
                {
                    method: 'POST',
                    headers: {
                        'X-API-Token': config.apiToken
                    }
                },
                {
                    timeout: 120000,  // 2 minutes (peut prendre du temps pour les gros transferts)
                    context: 'Finalisation transfert'
                }
            );

            // Retirer l'animation de vérification
            document.getElementById('progressBar').classList.remove('verifying');

            if (!response.ok) {
                throw new Error('Erreur finalisation');
            }

            const data = await response.json();
            console.log('Upload completed:', data);

            // Vérifier le status retourné par le serveur (pas juste HTTP 200)
            if (data.status === 'incomplete') {
                // v10.16: État CORRUPTED - fichiers incomplets
                uploadState.status = 'CORRUPTED';
                throw new Error(`Fichiers incomplets: ${data.completed}/${data.total} - certains fichiers n'ont pas été transférés`);
            }
            if (data.status === 'error') {
                uploadState.status = 'CORRUPTED';
                throw new Error(data.error || 'Erreur serveur lors de la finalisation');
            }

            // v10.16: État VERIFIED_OK
            uploadState.status = 'VERIFIED_OK';

            // Enregistrer dans l'historique LOCAL pour detection doublons futurs
            recordUpload(filesManifest, config.projectName, config.cadreur, config.camera, config.shootDate);
            console.log('Upload enregistre dans historique local');

            // v10.15: Enregistrer la carte dans le nouvel index HashMap+SQLite
            if (uploadState.quickManifest && uploadState.quickManifest.length > 0) {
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
                            files: uploadState.quickManifest.map(qm => ({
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
                        console.log(`✅ Carte indexee: ${regData.files_indexed || uploadState.quickManifest.length} fichiers`);
                    } else {
                        console.warn('Echec indexation carte (non bloquant)');
                    }
                } catch (regError) {
                    console.warn('Erreur indexation carte (non bloquant):', regError);
                }
            }

            // Sauvegarder les stats AVANT de nettoyer l'état
            const finalStats = {
                filesCount: uploadState.files.length,
                totalBytes: uploadState.totalBytes,
                finalPath: data.final_path || config.projectName
            };

            // Nettoyer l'etat de reprise (upload termine avec succes)
            clearUploadState();

            // Show completion
            showSection('completeSection');
            document.getElementById('completeSummary').textContent =
                `${finalStats.filesCount} fichiers (${formatBytes(finalStats.totalBytes)}) transférés vers le serveur.`;

            // Notification navigateur si autorisé (avec fallback pour mobile)
            if ('Notification' in window && Notification.permission === 'granted') {
                try {
                    // Essayer d'abord via ServiceWorker (requis sur mobile)
                    if ('serviceWorker' in navigator && navigator.serviceWorker.controller) {
                        navigator.serviceWorker.ready.then(registration => {
                            registration.showNotification('O-GMIT - Transfert terminé ✅', {
                                body: `${finalStats.filesCount} fichiers vérifiés sans corruption`,
                                icon: 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><text y=".9em" font-size="90">🎬</text></svg>'
                            });
                        });
                    } else {
                        // Fallback desktop
                        new Notification('O-GMIT - Transfert terminé ✅', {
                            body: `${finalStats.filesCount} fichiers vérifiés sans corruption`
                        });
                    }
                } catch (e) {
                    // Notification non supportée sur cette plateforme, ignorer silencieusement
                    console.log('Notification non disponible:', e.message);
                }
            }
        }

        function togglePause() {
            // v10.14.1: Vérifier si pause admin avant d'autoriser la reprise
            if (uploadState.pausedByAdmin && uploadState.isPaused) {
                // L'utilisateur essaie de reprendre mais c'est l'admin qui a pausé
                // Réafficher le bandeau (cohérent avec les autres messages admin)
                showPersistentAdminMessage('Transfert mis en pause par un administrateur. Veuillez patienter.');
                return;
            }

            uploadState.isPaused = !uploadState.isPaused;
            document.getElementById('pauseBtn').textContent =
                uploadState.isPaused ? 'Reprendre' : 'Pause';

            // v10.10 - Synchroniser avec le serveur (pour que le dashboard voie le changement)
            if (uploadState.uploadId) {
                const newStatus = uploadState.isPaused ? 'PAUSED' : 'RUNNING';
                syncStatusToServer(newStatus);
            }
        }

        function cancelUpload() {
            if (confirm('Voulez-vous vraiment annuler le transfert ?')) {
                uploadState.isCancelled = true;
                // v10.13.2: Fix - Reset isUploading pour permettre un nouvel upload
                uploadState.isUploading = false;

                // v10.10 - Synchroniser avec le serveur
                if (uploadState.uploadId) {
                    syncStatusToServer('CANCELLED');
                }

                // Arreter le polling
                stopCommandPolling();

                // v10.15.1: Ne PAS effacer l'état - permettre la reprise après annulation
                // L'utilisateur pourra reprendre là où il s'était arrêté
                // clearUploadState(); // Commenté pour permettre la reprise

                showSection('uploadSection');
                showStatus('Upload annulé - vous pourrez reprendre plus tard', 'warning');
            }
        }

        function resetUploader() {
            // v10.14.1: Si annulé par admin, ne pas autoriser le reset
            if (uploadState.cancelledByAdmin) {
                // Réafficher le bandeau (cohérent avec les autres messages admin)
                showPersistentAdminMessage('Transfert annulé par un administrateur. Veuillez réessayer plus tard.');
                return;
            }

            // v10.10 - Arrêter le polling si actif
            stopCommandPolling();

            // v10.15.1: Ne PAS effacer l'état localStorage - la reprise sera proposée
            // si l'utilisateur sélectionne le même dossier
            // clearUploadState(); // Commenté pour permettre la reprise

            uploadState = {
                files: [],
                uploadId: null,
                jobId: null,
                isPaused: false,
                isCancelled: false,
                isUploading: false,  // v10.13.2: Ajout explicite pour éviter le bug "upload déjà en cours"
                pausedByAdmin: false,  // v10.14.1: Reset flags admin
                cancelledByAdmin: false,
                totalBytes: 0,
                uploadedBytes: 0,
                startTime: null,
                currentFileIndex: 0,
                cardSignature: null,
                quickManifest: null,
                pollingInterval: null
            };

            document.getElementById('fileList').innerHTML = '';
            document.getElementById('fileSummary').textContent = '';
            document.getElementById('startUploadBtn').disabled = true;
            document.getElementById('clearListBtn').style.display = 'none';
            // Reset les inputs file pour permettre de re-selectionner
            document.getElementById('folderInput').value = '';
            document.getElementById('filesInput').value = '';

            showSection('uploadSection');
        }

        // ============================================================
        // COMMUNICATION SERVEUR - Polling & Synchronisation (v10.10)
        // ============================================================

        function startCommandPolling() {
            // Arreter tout polling existant
            stopCommandPolling();

            // Demarrer le polling toutes les 2 secondes (v10.12.1: réduit pour métriques temps réel)
            uploadState.pollingInterval = setInterval(async () => {
                if (!uploadState.uploadId) return;

                try {
                    // v10.12.1: Envoyer les métriques (vitesse, ETA) avec chaque poll
                    if (uploadState.isUploading && !uploadState.isPaused) {
                        syncStatusToServer('RUNNING', true);
                    }

                    const response = await fetch(
                        `${config.serverUrl}/api/uploads/${uploadState.uploadId}/status`,
                        { headers: { 'X-API-Token': config.apiToken } }
                    );

                    if (!response.ok) return;

                    const status = await response.json();

                    // Verifier s'il y a une commande du dashboard
                    if (status.command) {
                        console.log(`Commande recue du dashboard: ${status.command}`);
                        handleServerCommand(status.command);
                    }
                } catch (e) {
                    console.warn('Erreur polling serveur:', e);
                }
            }, 1500);  // v10.12.3: Réduit de 2s à 1.5s pour réactivité accrue

            console.log('Polling des commandes demarre (1.5s interval avec métriques)');
        }

        function stopCommandPolling() {
            if (uploadState.pollingInterval) {
                clearInterval(uploadState.pollingInterval);
                uploadState.pollingInterval = null;
                console.log('Polling des commandes arrete');
            }
        }

        async function handleServerCommand(command) {
            // Traiter la commande recue du dashboard
            switch (command) {
                case 'PAUSE':
                case 'PAUSING':
                    if (!uploadState.isPaused) {
                        uploadState.isPaused = true;
                        // v10.14: Marquer que la pause vient de l'admin (empêche reprise par agent)
                        uploadState.pausedByAdmin = true;
                        document.getElementById('pauseBtn').textContent = 'Reprendre';
                        document.getElementById('pauseBtn').disabled = true;  // v10.14: Désactiver bouton
                        // v10.14.1: Message persistant pour PAUSE admin (au lieu de showStatus qui disparaît)
                        showPersistentAdminMessage('Transfert mis en pause par un administrateur. Veuillez patienter.');
                        // Synchroniser le statut PAUSED avec le serveur
                        syncStatusToServer('PAUSED');
                    }
                    break;

                case 'RESUME':
                case 'RESUMING':
                    if (uploadState.isPaused) {
                        uploadState.isPaused = false;
                        uploadState.pausedByAdmin = false;  // v10.14: Reset flag admin
                        document.getElementById('pauseBtn').textContent = 'Pause';
                        document.getElementById('pauseBtn').disabled = false;  // v10.14: Réactiver bouton
                        // v10.14.1: Cacher le message persistant et afficher confirmation
                        hidePersistentAdminMessage();
                        showStatus('✅ Reprise autorisée par l\'administrateur', 'success');
                        // Synchroniser le statut RUNNING avec le serveur
                        syncStatusToServer('RUNNING');
                    }
                    break;

                case 'CANCEL':
                case 'CANCELLING':
                    uploadState.isCancelled = true;
                    // v10.14: NE PAS reset isUploading - l'agent reste bloqué jusqu'à archivage
                    // uploadState.isUploading reste à true intentionnellement
                    uploadState.cancelledByAdmin = true;  // v10.14: Marquer annulation admin
                    // Arreter le polling
                    stopCommandPolling();
                    // Synchroniser le statut CANCELLED avec le serveur
                    syncStatusToServer('CANCELLED');
                    // v10.14.1: Message persistant immédiat (cohérent avec PAUSE)
                    showPersistentAdminMessage('Transfert annulé par un administrateur. Veuillez réessayer plus tard.');
                    // Désactiver les boutons
                    document.getElementById('pauseBtn').disabled = true;
                    document.getElementById('cancelBtn').disabled = true;
                    // Retourner a la page de selection apres un court delai
                    setTimeout(() => {
                        showSection('uploadSection');
                    }, 2000);
                    break;

                case 'BLOCK':
                    // v10.14: Device bloqué par admin
                    // v10.15.1: Continue à vérifier périodiquement si débloqué
                    isDeviceBlocked = true;
                    uploadState.isCancelled = true;
                    stopCommandPolling();
                    syncStatusToServer('BLOCKED');
                    showBlockedUI();
                    startUnblockPolling(); // v10.15.1: Vérifier périodiquement le déblocage
                    setTimeout(() => {
                        showSection('uploadSection');
                    }, 1000);
                    break;

                case 'UNBLOCK':
                    // v10.14: Nouveau - Device débloqué par admin
                    isDeviceBlocked = false;
                    uploadState.cancelledByAdmin = false;
                    uploadState.isUploading = false;
                    hideBlockedUI();
                    hidePersistentAdminMessage();
                    showStatus('✅ Vous avez été débloqué par l\'administrateur', 'success');
                    break;
            }

            // Acquitter la commande pour eviter de la re-traiter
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

        async function syncStatusToServer(status, includeMetrics = false) {
            // Synchroniser notre statut avec le serveur
            // v10.12.1: includeMetrics = true pour envoyer vitesse et ETA
            if (!uploadState.uploadId) return;

            try {
                const payload = { status: status };

                // v10.12.1: Inclure les métriques de transfert si demandé
                if (includeMetrics && uploadState.isUploading) {
                    const progress = Math.round((uploadState.uploadedBytes / uploadState.totalBytes) * 100);
                    payload.progress = progress;

                    // Calculer vitesse et ETA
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

                await fetch(
                    `${config.serverUrl}/api/uploads/${uploadState.uploadId}/update-status`,
                    {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-API-Token': config.apiToken
                        },
                        body: JSON.stringify(payload)
                    }
                );
                // Ne pas logger chaque sync pour éviter le spam
                if (!includeMetrics) {
                    console.log(`Statut synchronise avec serveur: ${status}`);
                }
            } catch (e) {
                console.warn('Erreur synchronisation statut:', e);
            }
        }

        function generateClientId() {
            return 'pwa_' + Math.random().toString(36).substr(2, 9) + '_' + Date.now().toString(36);
        }

        // ============================================================
        // IDENTIFICATION DEVICE - Fingerprint & IP (v10.14)
        // ============================================================

        // Cache des infos device (calculé une seule fois au chargement)
        let deviceInfo = {
            device_id: null,
            local_ip: null,
            session_id: null
        };

        // ============================================================
        // v11.1: HEARTBEAT PWA - Signaler présence au serveur
        // ============================================================

        /**
         * Envoie un heartbeat au serveur pour signaler que l'agent web est connecté.
         * Appelé toutes les 10 secondes quand l'utilisateur est authentifié.
         */
        async function sendPwaHeartbeat() {
            if (!config.apiToken || !config.serverUrl) {
                return; // Pas encore authentifié
            }

            try {
                const response = await fetch(`${config.serverUrl}/api/pwa/heartbeat`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-API-Token': config.apiToken,
                        'X-PWA-Session': PWA_SESSION_ID
                    }
                });

                if (!response.ok) {
                    console.warn('PWA heartbeat failed:', response.status);
                }
            } catch (error) {
                // Silencieux - le heartbeat n'est pas critique
                console.debug('PWA heartbeat error:', error.message);
            }
        }

        /**
         * Démarre le heartbeat périodique.
         * Appelé après authentification réussie.
         */
        function startPwaHeartbeat() {
            // Arrêter le précédent si existant
            stopPwaHeartbeat();

            // Envoyer immédiatement puis toutes les 10 secondes
            sendPwaHeartbeat();
            pwaHeartbeatInterval = setInterval(sendPwaHeartbeat, PWA_HEARTBEAT_INTERVAL);
            console.log('🔄 PWA heartbeat started (session:', PWA_SESSION_ID.slice(0, 8) + '...)');
        }

        /**
         * Arrête le heartbeat périodique.
         */
        function stopPwaHeartbeat() {
            if (pwaHeartbeatInterval) {
                clearInterval(pwaHeartbeatInterval);
                pwaHeartbeatInterval = null;
            }
        }

        // ============================================================
        // v10.14: IDENTIFICATION DEVICE
        // ============================================================

        async function initDeviceInfo() {
            // Session ID persistant dans localStorage
            deviceInfo.session_id = getOrCreateSessionId();

            // Fingerprint device (hash de caractéristiques stables)
            deviceInfo.device_id = await generateDeviceFingerprint();

            // v10.14.1: IP locale récupérée depuis le serveur (plus fiable que WebRTC)
            // L'IP sera mise à jour après le premier appel à checkDeviceBlocked()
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
                hash = hash & hash; // Convert to 32bit integer
            }
            return Math.abs(hash).toString(36).substr(0, 10);
        }

        // v10.14.1: getLocalIP() supprimée - WebRTC bloqué par la plupart des navigateurs
        // L'IP est maintenant récupérée depuis le serveur via checkDeviceBlocked()

        // État de blocage (vérifié périodiquement)
        let isDeviceBlocked = false;
        let blockMessage = '';
        let unblockCheckInterval = null;

        // v10.15.1: Démarre un polling pour vérifier si on est débloqué
        function startUnblockPolling() {
            if (unblockCheckInterval) return; // Déjà en cours

            console.log('🔄 Démarrage polling de déblocage (toutes les 5s)');
            unblockCheckInterval = setInterval(async () => {
                const stillBlocked = await checkDeviceBlocked();
                if (!stillBlocked) {
                    console.log('✅ Device débloqué !');
                    stopUnblockPolling();
                    showStatus('✅ Vous avez été débloqué par l\'administrateur', 'success');
                }
            }, 5000); // Vérifier toutes les 5 secondes
        }

        function stopUnblockPolling() {
            if (unblockCheckInterval) {
                clearInterval(unblockCheckInterval);
                unblockCheckInterval = null;
                console.log('⏹️ Arrêt polling de déblocage');
            }
        }

        async function checkDeviceBlocked() {
            if (!config.serverUrl || !config.apiToken) return false;

            try {
                const response = await fetch(`${config.serverUrl}/api/device/check-blocked`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-API-Token': config.apiToken
                    },
                    body: JSON.stringify({
                        device_id: deviceInfo.device_id,
                        local_ip: deviceInfo.local_ip
                    })
                });

                if (response.ok) {
                    const result = await response.json();
                    isDeviceBlocked = result.blocked;
                    blockMessage = result.message || '';

                    // v10.14.1: Toujours utiliser l'IP vue par le serveur (plus fiable que WebRTC)
                    if (result.server_seen_ip) {
                        deviceInfo.local_ip = result.server_seen_ip;
                        console.log('IP depuis serveur:', result.server_seen_ip);
                    }

                    if (isDeviceBlocked) {
                        showBlockedUI();
                        startUnblockPolling(); // v10.15.1: Vérifier périodiquement
                    } else {
                        hideBlockedUI();
                        stopUnblockPolling(); // v10.15.1: Arrêter si débloqué
                    }

                    return isDeviceBlocked;
                }
            } catch (e) {
                console.warn('Erreur vérification blocage:', e);
            }
            return false;
        }

        function showBlockedUI() {
            // v10.14.2: Utilise la classe CSS .admin-banner au lieu de style inline
            let blockedBanner = document.getElementById('blockedBanner');
            if (!blockedBanner) {
                blockedBanner = document.createElement('div');
                blockedBanner.id = 'blockedBanner';
                blockedBanner.className = 'admin-banner';
                document.body.prepend(blockedBanner);
                // Décaler le contenu
                document.body.style.paddingTop = '50px';
            }
            // SEC: textContent au lieu de innerHTML pour éviter XSS
            blockedBanner.textContent = '⚠️ Vous avez été temporairement bloqué. Veuillez contacter un administrateur.';
            blockedBanner.style.display = 'block';
        }

        function hideBlockedUI() {
            const blockedBanner = document.getElementById('blockedBanner');
            if (blockedBanner) {
                blockedBanner.style.display = 'none';
                document.body.style.paddingTop = '0';
            }
        }

        // v10.14: Message persistant pour actions admin (différent du blocage total)
        function showPersistentAdminMessage(message) {
            let adminBanner = document.getElementById('adminMessageBanner');
            if (!adminBanner) {
                adminBanner = document.createElement('div');
                adminBanner.id = 'adminMessageBanner';
                adminBanner.style.cssText = `
                    position: fixed;
                    top: 0;
                    left: 0;
                    right: 0;
                    background: linear-gradient(135deg, #ffc107 0%, #e0a800 100%);
                    color: #212529;
                    padding: 12px 20px;
                    text-align: center;
                    font-weight: 600;
                    z-index: 9999;
                    box-shadow: 0 2px 10px rgba(255, 193, 7, 0.4);
                `;
                document.body.prepend(adminBanner);
                document.body.style.paddingTop = '50px';
            }
            // SEC: textContent au lieu de innerHTML pour éviter XSS
            adminBanner.textContent = '⚠️ ' + message;
            adminBanner.style.display = 'block';
        }

        function hidePersistentAdminMessage() {
            const adminBanner = document.getElementById('adminMessageBanner');
            if (adminBanner) {
                adminBanner.style.display = 'none';
                // Restaurer le padding seulement si pas de blockedBanner
                const blockedBanner = document.getElementById('blockedBanner');
                if (!blockedBanner || blockedBanner.style.display === 'none') {
                    document.body.style.paddingTop = '0';
                }
            }
        }

        // ============================================================
        // DETECTION DOUBLONS - Historique des uploads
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
            const cutoffDate = Date.now() - (DUPLICATE_HISTORY_DAYS * 24 * 60 * 60 * 1000);
            history.uploads = history.uploads.filter(u => u.timestamp > cutoffDate);
            saveUploadHistory(history);
        }

        function recordUpload(filesManifest, projectName, cadreur, camera, shootDate) {
            const history = getUploadHistory();

            // Creer une signature unique pour cet ensemble de fichiers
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

            // Chercher une correspondance exacte (meme ensemble de fichiers)
            const exactMatch = history.uploads.find(u => u.signature === currentSignature);
            if (exactMatch) {
                return {
                    type: 'exact',
                    match: exactMatch,
                    message: `Ces fichiers ont deja ete uploades le ${new Date(exactMatch.timestamp).toLocaleDateString('fr-FR')} ` +
                             `(${exactMatch.project}, ${exactMatch.cadreur}, ${exactMatch.shootDate})`
                };
            }

            // Chercher des fichiers individuels deja uploades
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
                // Dedupliquer par hash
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
                    message: `${uniqueDuplicates.length} fichier(s) sur ${filesManifest.length} semblent avoir deja ete uploades`
                };
            }

            return null; // Pas de doublons
        }

        // ============================================================
        // REPRISE UPLOAD - Sauvegarde et restauration d'etat
        // ============================================================

        function saveUploadState() {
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
                console.log('Etat upload sauvegarde');
            } catch (e) {
                console.warn('Impossible de sauvegarder l\'etat upload:', e);
            }
        }

        function clearUploadState() {
            // PWA-M02 + PWA-M03: Reset complet de l'etat upload
            uploadState.isUploading = false;

            // v10.12: Reset des champs de reprise
            uploadState.isResuming = false;
            uploadState.completedFiles = [];
            // v10.12.1: Reset des champs de calcul vitesse
            uploadState.skippedBytes = 0;
            uploadState.resumeStartTime = null;
            uploadState.currentSpeed = 0;

            // PWA-M03: Nettoyer le polling interval pour eviter memory leak
            if (uploadState.pollingInterval) {
                clearInterval(uploadState.pollingInterval);
                uploadState.pollingInterval = null;
            }

            try {
                localStorage.removeItem('ogmit_upload_state');
            } catch (e) {
                console.warn('Impossible de supprimer l\'etat upload:', e);
            }
        }

        function getSavedUploadState() {
            try {
                const saved = localStorage.getItem('ogmit_upload_state');
                if (!saved) return null;

                const state = JSON.parse(saved);

                // Verifier que l'etat n'est pas trop ancien (4h max)
                if (Date.now() - state.timestamp > 4 * 60 * 60 * 1000) {
                    clearUploadState();
                    return null;
                }

                return state;
            } catch (e) {
                console.warn('Erreur lecture etat upload:', e);
                return null;
            }
        }

        async function checkForResumableUpload() {
            const savedState = getSavedUploadState();
            if (!savedState) return false;

            // Verifier que l'upload existe toujours sur le serveur
            try {
                const response = await fetch(
                    `${savedState.config.serverUrl}/api/uploads/${savedState.uploadId}/status`,
                    {
                        headers: { 'X-API-Token': savedState.config.apiToken }
                    }
                );

                if (!response.ok) {
                    clearUploadState();
                    return false;
                }

                const status = await response.json();

                // Si l'upload est deja complete ou en erreur, pas de reprise
                if (status.status === 'completed' || status.status === 'error') {
                    clearUploadState();
                    return false;
                }

                // v10.14.1: Construire le nom du dossier attendu pour aider l'utilisateur
                const savedConfig = savedState.config || {};
                const folderName = [
                    savedConfig.cadreur,
                    savedConfig.camera,
                    savedConfig.shootDate
                ].filter(Boolean).join('_') || savedConfig.projectName || 'dossier inconnu';
                const progressPercent = status.progress_percent || 0;

                // v10.15.1: Utiliser completed_count (nombre) ou calculer depuis la liste
                const completedCount = status.completed_count ?? status.completed_files?.length ?? 0;
                const totalFiles = status.total_files || savedState.totalFiles;

                // Proposer la reprise
                const doResume = confirm(
                    `Un upload interrompu a ete detecte:\n\n` +
                    `Dossier: ${folderName}\n` +
                    `Fichiers: ${completedCount}/${totalFiles} completes\n` +
                    `Progres: ${progressPercent}%\n\n` +
                    `Voulez-vous reprendre cet upload?`
                );

                if (doResume) {
                    // Restaurer la config
                    config = { ...savedState.config };
                    document.getElementById('serverUrl').value = config.serverUrl;
                    document.getElementById('apiToken').value = config.apiToken;
                    document.getElementById('projectName').value = config.projectName;

                    // v10.14.1: Pré-remplir les métadonnées pour faciliter la reprise
                    if (config.cadreur) {
                        const cadreurSelect = document.getElementById('cadreur');
                        if (cadreurSelect) cadreurSelect.value = config.cadreur;
                    }
                    if (config.camera) {
                        const cameraSelect = document.getElementById('camera');
                        if (cameraSelect) cameraSelect.value = config.camera;
                    }
                    if (config.shootDate) {
                        const dateInput = document.getElementById('shootDate');
                        if (dateInput) dateInput.value = config.shootDate;
                    }

                    // v10.12: Stocker les infos de reprise dans uploadState
                    uploadState.uploadId = savedState.uploadId;
                    uploadState.isResuming = true;
                    uploadState.currentFileIndex = savedState.currentFileIndex || 0;
                    uploadState.completedFiles = status.completed_files || [];

                    // v10.14.1: Message amélioré avec nom du dossier et pourcentage
                    showStatus(`Reprise en attente (${progressPercent}%) - Selectionnez le dossier "${folderName}"`, 'warning');
                    return true;
                } else {
                    clearUploadState();
                    return false;
                }

            } catch (e) {
                console.warn('Erreur verification upload resumable:', e);
                clearUploadState();
                return false;
            }
        }

        async function confirmDuplicateUpload(duplicateInfo) {
            return new Promise((resolve) => {
                let message = '';

                if (duplicateInfo.type === 'exact') {
                    message = `ATTENTION: Upload potentiellement en double!\n\n` +
                              `${duplicateInfo.message}\n\n` +
                              `Voulez-vous quand meme uploader ces fichiers?`;
                } else {
                    message = `ATTENTION: Fichiers potentiellement deja uploades!\n\n` +
                              `${duplicateInfo.message}:\n`;

                    // Lister les 5 premiers fichiers
                    const filesToShow = duplicateInfo.files.slice(0, 5);
                    for (const file of filesToShow) {
                        message += `  - ${file.path} (uploade le ${file.uploadDate})\n`;
                    }
                    if (duplicateInfo.files.length > 5) {
                        message += `  ... et ${duplicateInfo.files.length - 5} autre(s)\n`;
                    }

                    message += `\nVoulez-vous quand meme uploader ces fichiers?`;
                }

                resolve(confirm(message));
            });
        }

        // ============================================================
        // Notifications
        // ============================================================

        // Demander la permission pour les notifications au chargement
        if ('Notification' in window && Notification.permission === 'default') {
            // On ne demande pas immediatement, on attend une interaction utilisateur
            document.addEventListener('click', function askNotificationPermission() {
                Notification.requestPermission();
                document.removeEventListener('click', askNotificationPermission);
            }, { once: true });
        }

        console.log('O-GMIT PWA Uploader v11.1 initialized');
