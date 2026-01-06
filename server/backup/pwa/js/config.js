/**
 * O-GMIT PWA - Configuration & State
 * Module: config.js
 *
 * Contient:
 * - Constantes globales
 * - Objets d'état (config, uploadState, etc.)
 * - Auto-détection serveur
 * - Chargement des listes de configuration
 */

// ============================================================
// CONSTANTES GLOBALES
// ============================================================

const CHUNK_SIZE = 60 * 1024 * 1024;  // 60 Mo
// v12.1: Retry plus agressif - délai fixe 5s (pas de backoff) pour tenir dans les 30s
const RETRY_ATTEMPTS = 5;
const RETRY_DELAY_BASE = 5000;  // 5 secondes (délai fixe, pas de backoff)
const RETRY_DELAY_MAX = 5000;   // 5 secondes max (= pas de backoff exponentiel)
const DUPLICATE_HISTORY_DAYS = 90;

// v13.0: Token invité préchargé pour mode simplifié
// Ce token doit être activé dans tokens.yaml (guest_enabled: true + active: true)
const GUEST_TOKEN = 'demo_guest_xxxxxxxxxxxxxxxx';

// Clés localStorage pour mode invité
const GUEST_NOM_KEY = 'ogmit_guest_nom';
const GUEST_NUMERO_KEY = 'ogmit_guest_numero';
const GUEST_CAMERA_KEY = 'ogmit_last_camera';

// v10.9: Constantes pour hash rapide (premier+dernier Mo)
const QUICK_HASH_SAMPLE_SIZE = 1024 * 1024;  // 1 Mo
const QUICK_HASH_THRESHOLD = 50 * 1024 * 1024;  // 50 Mo - en dessous on fait un hash spécial

// Fichiers et dossiers a ignorer (metadonnees systeme)
const IGNORED_FILES = ['.DS_Store', 'Thumbs.db', '.Spotlight-V100', '.fseventsd', 'desktop.ini'];
const IGNORED_PREFIXES = ['._', '.Trash'];
const IGNORED_DIRS = ['THMBNL', '.Spotlight-V100', '.fseventsd', '.Trashes', 'BPAV', 'Sub'];

// v11.1: Heartbeat PWA - signaler présence au serveur
const PWA_HEARTBEAT_INTERVAL = 10000;  // 10 secondes
const PWA_SESSION_ID = 'pwa_' + Math.random().toString(36).substr(2, 9) + '_' + Date.now().toString(36);
let pwaHeartbeatInterval = null;

// ============================================================
// OBJETS D'ÉTAT
// ============================================================

// Configuration active
let config = {
    serverUrl: '',
    apiToken: '',
    projectName: '',
    cadreur: '',
    camera: '',
    shootDate: ''
};

// État de l'upload en cours
let uploadState = {
    files: [],
    uploadId: null,
    jobId: null,
    isPaused: false,
    isCancelled: false,
    isUploading: false,
    pausedByAdmin: false,
    cancelledByAdmin: false,
    totalBytes: 0,
    uploadedBytes: 0,
    startTime: null,
    currentFileIndex: 0,
    cardSignature: null,
    quickManifest: null,
    pollingInterval: null,
    // v10.12: Champs pour mode reprise
    isResuming: false,
    completedFiles: [],
    // v10.12.1: Champs pour calcul vitesse en reprise
    skippedBytes: 0,
    resumeStartTime: null,
    currentSpeed: 0,
    // v10.16: Status pour affichage
    status: null,
    corruptedFiles: null,
    // v11.1.2: Flag repair
    isRepairing: false
};

// Configuration des listes (cadreurs, cameras)
let configLists = {
    cadreurs: [],
    cameras: []
};

// Configuration client (depuis token)
let clientConfig = {
    project_name: null,
    server_url: null
};

// ============================================================
// INITIALISATION XXHASH
// ============================================================

let xxhashInstance = null;

async function initXXHash() {
    if (xxhashInstance !== null) {
        console.log('[DEBUG config.js] xxhash déjà initialisé, skip');
        return;
    }
    console.log('[DEBUG config.js] Initialisation xxhash...');

    // Attendre que window.xxhash soit disponible (chargé par le module ESM)
    let attempts = 0;
    const maxAttempts = 50; // 5 secondes max
    while (typeof window.xxhash === 'undefined' && attempts < maxAttempts) {
        await new Promise(resolve => setTimeout(resolve, 100));
        attempts++;
    }

    if (typeof window.xxhash === 'undefined') {
        throw new Error(t('error.xxhashNotLoaded'));
    }

    // xxhash-wasm renvoie directement l'instance
    console.log('[DEBUG config.js] Avant appel window.xxhash(), type:', typeof window.xxhash);
    xxhashInstance = await window.xxhash();
    console.log('[DEBUG config.js] Après appel window.xxhash(), xxhashInstance:', xxhashInstance);

    if (!xxhashInstance || typeof xxhashInstance.create64 !== 'function') {
        throw new Error(t('error.xxhashCreate64'));
    }

    // Exposer aussi directement dans OGMIT pour éviter les problèmes de getter
    window.OGMIT.xxhashInstance = xxhashInstance;
    console.log('[DEBUG config.js] xxhashInstance exposé dans OGMIT:', window.OGMIT.xxhashInstance);

    console.log('xxhash initialise avec succes');
}

/**
 * v12.4: CORRECTION IMP-01 - Garantit que xxhash est prêt avant utilisation
 * Réutilise l'instance existante ou re-initialise si nécessaire.
 * Appelée au début de chaque fonction de hash pour éviter les race conditions.
 */
async function ensureXXHashReady() {
    if (xxhashInstance && typeof xxhashInstance.create64 === 'function') {
        return; // Déjà prêt
    }
    console.log('[DEBUG config.js] xxhash non prêt, initialisation...');
    await initXXHash();
}

// ============================================================
// GESTION TOKEN - Nettoyage et sauvegarde
// SEC D-02/CRIT-01: sessionStorage par défaut, localStorage si "Se souvenir"
// ============================================================

const TOKEN_KEY = 'ogmit_api_token';
const REMEMBER_KEY = 'ogmit_remember_me';

/**
 * v13.3.2: Retourne toujours true - sauvegarde automatique activée par défaut.
 * La checkbox "Se souvenir de moi" a été supprimée de l'interface.
 */
function isRememberMeEnabled() {
    return true;
}

/**
 * Active ou désactive l'option "Se souvenir de moi".
 */
function setRememberMe(enabled) {
    try {
        if (enabled) {
            localStorage.setItem(REMEMBER_KEY, 'true');
        } else {
            localStorage.removeItem(REMEMBER_KEY);
            // Si on désactive, migrer le token vers sessionStorage
            const token = localStorage.getItem(TOKEN_KEY);
            if (token) {
                localStorage.removeItem(TOKEN_KEY);
                sessionStorage.setItem(TOKEN_KEY, token);
            }
        }
    } catch (e) {
        console.warn('[SEC] Erreur setRememberMe:', e);
    }
}

/**
 * Retourne le stockage approprié selon la préférence utilisateur.
 */
function getTokenStorage() {
    return isRememberMeEnabled() ? localStorage : sessionStorage;
}

/**
 * Sauvegarde le token API dans le stockage approprié.
 */
function saveApiToken(token) {
    if (!token) return;

    const storage = getTokenStorage();
    try {
        storage.setItem(TOKEN_KEY, token);
        console.log(`[SEC] Token sauvegardé dans ${isRememberMeEnabled() ? 'localStorage' : 'sessionStorage'}`);
    } catch (e) {
        console.warn('[SEC] Erreur sauvegarde token:', e);
    }
}

/**
 * Charge le token API depuis le stockage.
 * Cherche d'abord dans le stockage préféré, puis dans l'autre.
 */
function loadApiToken() {
    try {
        // Chercher dans le stockage préféré
        let token = getTokenStorage().getItem(TOKEN_KEY);
        if (token) return token;

        // Fallback: chercher dans l'autre stockage (migration)
        const otherStorage = isRememberMeEnabled() ? sessionStorage : localStorage;
        token = otherStorage.getItem(TOKEN_KEY);
        if (token) {
            // Migrer vers le stockage préféré
            saveApiToken(token);
            otherStorage.removeItem(TOKEN_KEY);
            console.log('[SEC] Token migré vers le stockage préféré');
        }
        return token;
    } catch (e) {
        console.warn('[SEC] Erreur chargement token:', e);
        return null;
    }
}

/**
 * Efface le token API de tous les stockages.
 */
function clearApiToken() {
    try {
        localStorage.removeItem(TOKEN_KEY);
        sessionStorage.removeItem(TOKEN_KEY);
    } catch (e) {
        console.warn('[SEC] Erreur suppression token:', e);
    }
}

function cleanAndSaveToken() {
    const tokenInput = document.getElementById('apiToken');
    let token = tokenInput.value;

    // Supprimer les espaces/retours à la ligne au début et à la fin
    token = token.trim();

    // Supprimer les espaces internes (copier-coller cassé)
    token = token.replace(/\s+/g, '');

    // Mettre à jour le champ
    tokenInput.value = token;

    // Sauvegarder si valide
    if (token && token.startsWith('beta_')) {
        saveApiToken(token);
    }

    return token;
}

function clearSavedToken() {
    clearApiToken();
    const tokenInput = document.getElementById('apiToken');
    if (tokenInput) {
        tokenInput.value = '';
    }
    showStatus(t('status.tokenForgotten'), 'warning');
}

// ============================================================
// v13.0: MODE INVITÉ - Validation nom et gestion session
// ============================================================

/**
 * Transforme le nom en majuscules, lettres uniquement.
 * Filtre silencieusement les caractères non-alphabétiques.
 * @param {string} input - Le texte saisi par l'utilisateur
 * @returns {string} - Le nom nettoyé (majuscules, lettres uniquement)
 */
function sanitizeCadreurNom(input) {
    if (!input) return '';
    // Supprimer les accents et convertir en majuscules
    const normalized = input.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    // Ne garder que les lettres A-Z
    return normalized.toUpperCase().replace(/[^A-Z]/g, '');
}

/**
 * Précharge le token invité dans le champ hidden.
 * Appelé au démarrage de la PWA.
 */
function preloadGuestToken() {
    const tokenInput = document.getElementById('apiToken');
    if (tokenInput) {
        tokenInput.value = GUEST_TOKEN;
        config.apiToken = GUEST_TOKEN;
        console.log('[PWA] Token invité préchargé');
    }
}

/**
 * Sauvegarde les données invité (nom, numéro, caméra) dans localStorage.
 */
function saveGuestData(nom, numero, camera) {
    try {
        if (nom) localStorage.setItem(GUEST_NOM_KEY, nom);
        if (numero) localStorage.setItem(GUEST_NUMERO_KEY, numero);
        if (camera) localStorage.setItem(GUEST_CAMERA_KEY, camera);
        console.log('[PWA] Données invité sauvegardées:', { nom, numero, camera });
    } catch (e) {
        console.warn('[PWA] Erreur sauvegarde données invité:', e);
    }
}

/**
 * Restaure les données invité depuis localStorage.
 * @returns {Object} - { nom, numero, camera }
 */
function loadGuestData() {
    try {
        return {
            nom: localStorage.getItem(GUEST_NOM_KEY) || '',
            numero: localStorage.getItem(GUEST_NUMERO_KEY) || '',
            camera: localStorage.getItem(GUEST_CAMERA_KEY) || ''
        };
    } catch (e) {
        console.warn('[PWA] Erreur chargement données invité:', e);
        return { nom: '', numero: '', camera: '' };
    }
}

/**
 * Efface les données invité de localStorage.
 */
function clearGuestData() {
    try {
        localStorage.removeItem(GUEST_NOM_KEY);
        localStorage.removeItem(GUEST_NUMERO_KEY);
        localStorage.removeItem(GUEST_CAMERA_KEY);
    } catch (e) {
        console.warn('[PWA] Erreur suppression données invité:', e);
    }
}

/**
 * v13.0.3: Sanitise le nom de caméra custom.
 * Autorise: lettres (a-z, A-Z), chiffres (0-9), tiret (-), underscore (_)
 * Supprime: espaces, emojis, caractères spéciaux, accents
 * @param {string} input - Le texte saisi par l'utilisateur
 * @returns {string} - Le nom nettoyé (caractères autorisés uniquement, casse préservée)
 */
function sanitizeCameraName(input) {
    if (!input) return '';
    // Supprimer les accents
    const normalized = input.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    // Garder a-z, A-Z, 0-9, -, _ (casse préservée)
    return normalized.replace(/[^a-zA-Z0-9\-_]/g, '');
}

/**
 * v13.0.1: Enregistre une caméra custom dans custom_entries.json via l'API.
 * Appel asynchrone non-bloquant - l'upload peut continuer même si ça échoue.
 * @param {string} cameraName - Nom de la caméra à enregistrer
 */
async function registerCustomCamera(cameraName) {
    if (!cameraName || !config.serverUrl) {
        console.warn('[PWA] registerCustomCamera: paramètres manquants');
        return;
    }

    try {
        const response = await fetch(`${config.serverUrl}/api/config/cameras`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-API-Token': config.apiToken || GUEST_TOKEN
            },
            body: JSON.stringify({
                name: cameraName,
                official: false  // C'est une entrée custom
            })
        });

        if (response.ok) {
            const result = await response.json();
            if (result.added) {
                console.log(`[PWA] ✅ Caméra custom enregistrée: ${result.final_name}`);
            } else {
                console.log(`[PWA] ℹ️ Caméra déjà connue: ${result.message}`);
            }
        } else {
            console.warn(`[PWA] ⚠️ Échec enregistrement caméra: HTTP ${response.status}`);
        }
    } catch (e) {
        // Ne pas bloquer l'upload si l'enregistrement échoue
        console.warn('[PWA] ⚠️ Erreur enregistrement caméra custom:', e.message);
    }
}

/**
 * v13.6.0: Enregistre l'email d'un invite apres un transfert reussi.
 * @param {string} email - Adresse email de l'invite
 * @returns {Promise<Object>} - Resultat de l'enregistrement
 */
async function registerGuestEmail(email) {
    if (!email || !config.serverUrl) {
        console.warn('[PWA] registerGuestEmail: parametres manquants');
        return { success: false, message: t('email.error.missing') };
    }

    try {
        const response = await fetch(`${config.serverUrl}/api/config/guest-email`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-API-Token': config.apiToken || GUEST_TOKEN
            },
            body: JSON.stringify({
                email: email,
                cadreur_nom: config.cadreur || '',
                camera: config.camera || ''
            })
        });

        if (response.ok) {
            const result = await response.json();
            if (result.added) {
                console.log(`[PWA] ✅ Email invite enregistre: ${result.email}`);
            } else {
                console.log(`[PWA] ℹ️ Email deja enregistre: ${result.message}`);
            }
            return result;
        } else {
            const errorData = await response.json().catch(() => ({}));
            console.warn(`[PWA] ⚠️ Echec enregistrement email: HTTP ${response.status}`);
            return { success: false, message: errorData.detail || t('email.error.server') };
        }
    } catch (e) {
        console.warn('[PWA] ⚠️ Erreur enregistrement email:', e.message);
        return { success: false, message: t('email.error.network') };
    }
}

/**
 * Vérifie si un nom correspond à un opérateur officiel (crew).
 * Compare en majuscules sans accents.
 * @param {string} nom - Le nom à vérifier (sera sanitized)
 * @returns {boolean} - true si c'est un opérateur officiel
 */
function isOfficialOperator(nom) {
    const cleanNom = sanitizeCadreurNom(nom);
    if (!cleanNom || !configLists.operators) return false;

    // Comparer avec la liste des opérateurs officiels (en majuscules)
    return configLists.operators.some(op =>
        sanitizeCadreurNom(op) === cleanNom
    );
}

/**
 * Fusionne nom et numéro en format API: "NOM-NUMERO"
 * Exception: Si numéro = 00 et nom est un opérateur officiel, retourne juste le nom.
 *
 * @param {string} nom - Le nom du cadreur (déjà sanitized)
 * @param {string|number} numero - Le numéro de course
 * @returns {Object} - { cadreurId, isOfficial, error }
 */
function buildCadreurId(nom, numero) {
    const cleanNom = sanitizeCadreurNom(nom);
    const cleanNumero = String(numero).replace(/\D/g, '');

    if (!cleanNom) {
        return { cadreurId: '', isOfficial: false, error: t('error.invalidName') };
    }

    // Exception: Numéro 00 = staff officiel
    if (cleanNumero === '0' || cleanNumero === '00') {
        if (isOfficialOperator(cleanNom)) {
            // C'est un opérateur officiel (crew) - pas de numéro
            console.log(`[PWA] Cadreur officiel détecté: ${cleanNom}`);
            return { cadreurId: cleanNom, isOfficial: true, error: null };
        } else {
            // Numéro 00 mais pas dans la liste officielle = erreur
            return {
                cadreurId: '',
                isOfficial: false,
                error: t('error.reservedNumber', {name: cleanNom})
            };
        }
    }

    if (!cleanNumero) {
        return { cadreurId: cleanNom, isOfficial: false, error: null };
    }

    // Cas normal: invité avec numéro de course
    return { cadreurId: `${cleanNom}-${cleanNumero}`, isOfficial: false, error: null };
}

// ============================================================
// AUTO-DÉTECTION SERVEUR
// ============================================================

/**
 * Récupère l'URL de l'API depuis la configuration serveur.
 * L'URL est définie dans settings.yaml (source de vérité unique).
 *
 * Stratégie:
 * 1. D'abord, essayer de récupérer la config via le proxy nginx local (/api/config/client)
 * 2. Si ça échoue, essayer les URLs de fallback en HTTP (mode développement local)
 *
 * @returns {string|null} URL de l'API ou null si non trouvée
 */
async function autoDetectServer() {
    const pageOrigin = window.location.origin;
    const isHttps = window.location.protocol === 'https:';

    console.log(`Auto-détection serveur (page: ${pageOrigin})`);

    // Étape 1: Essayer via le proxy nginx local (même origine que la PWA)
    // Cela fonctionne si nginx est configuré pour proxyer /api/* vers l'API
    try {
        const localApiUrl = await tryGetApiUrlFromConfig(pageOrigin);
        if (localApiUrl) {
            console.log(`✅ URL API récupérée via proxy local: ${localApiUrl}`);
            return localApiUrl;
        }
    } catch (e) {
        console.log(`Proxy local non disponible: ${e.message}`);
    }

    // Étape 2: En mode HTTP, essayer les URLs de fallback (dev local)
    // v12.0: Port API = 9001
    if (!isHttps) {
        const fallbackUrls = [
            `http://${window.location.hostname}:9001`,
            'http://localhost:9001'
        ];

        for (const url of fallbackUrls) {
            try {
                const apiUrl = await tryGetApiUrlFromConfig(url);
                if (apiUrl) {
                    console.log(`✅ URL API récupérée depuis ${url}: ${apiUrl}`);
                    return apiUrl;
                }
            } catch (e) {
                console.log(`❌ ${url}: ${e.message}`);
            }
        }
    }

    // En HTTPS sans proxy configuré, afficher un message d'aide
    if (isHttps) {
        console.warn('⚠️ Impossible de contacter l\'API.');
        console.warn('Vérifiez que nginx est configuré pour proxyer /api/* vers l\'API backend.');
    }

    console.warn('Aucun serveur détecté automatiquement');
    return null;
}

/**
 * Tente de récupérer l'URL de l'API depuis un serveur donné.
 *
 * @param {string} baseUrl - URL de base du serveur à tester
 * @returns {string|null} URL de l'API depuis la config, ou baseUrl si config non dispo mais health OK
 */
async function tryGetApiUrlFromConfig(baseUrl) {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 3000);

    try {
        // D'abord vérifier que le serveur répond
        const healthResponse = await fetch(`${baseUrl}/api/health`, {
            method: 'GET',
            signal: controller.signal
        });

        if (!healthResponse.ok) {
            clearTimeout(timeoutId);
            return null;
        }

        const healthData = await healthResponse.json();
        if (healthData.status !== 'ok' && healthData.status !== 'healthy') {
            clearTimeout(timeoutId);
            return null;
        }

        // v11.5.3: Détection intelligente local vs public
        // Si on accède à une IP locale (192.168.x.x, 10.x.x.x, localhost),
        // utiliser directement l'URL locale plutôt que l'URL publique de la config
        const isLocalNetwork = baseUrl.includes('192.168.') ||
                               baseUrl.includes('10.') ||
                               baseUrl.includes('localhost') ||
                               baseUrl.includes('127.0.0.1');

        if (isLocalNetwork) {
            console.log(`🏠 Réseau local détecté (${baseUrl}), utilisation URL locale`);
            clearTimeout(timeoutId);
            return baseUrl;
        }

        // Si on est sur internet (domaine public), récupérer l'URL publique de la config
        try {
            const configResponse = await fetch(`${baseUrl}/api/config/client`, {
                method: 'GET',
                signal: controller.signal
            });

            if (configResponse.ok) {
                const configData = await configResponse.json();
                // L'URL API est dans urls.api (définie dans settings.yaml)
                if (configData.urls && configData.urls.api) {
                    console.log(`🌐 URL publique utilisée: ${configData.urls.api}`);
                    clearTimeout(timeoutId);
                    return configData.urls.api;
                }
            }
        } catch (configError) {
            console.log(`Config client non disponible depuis ${baseUrl}, utilisation de l'URL directe`);
        }

        // Fallback: utiliser l'URL de base si pas de config
        clearTimeout(timeoutId);
        return baseUrl;

    } catch (e) {
        clearTimeout(timeoutId);
        throw e;
    }
}

// ============================================================
// CHARGEMENT DES LISTES DE CONFIGURATION
// ============================================================

async function loadConfigLists() {
    // Charger les listes même sans token (endpoint public)
    // Le token n'est requis que pour uploader

    var serverUrl = config.serverUrl;

    // Si pas de serverUrl, essayer de le détecter
    if (!serverUrl) {
        serverUrl = await autoDetectServer();
        if (serverUrl) {
            config.serverUrl = serverUrl;
        }
    }

    if (!serverUrl) {
        console.warn('loadConfigLists() abandonné: impossible de trouver le serveur');
        return;
    }

    try {
        // Charger toutes les listes via /api/config/lists (endpoint public, pas besoin de token)
        console.log('Fetching:', serverUrl + '/api/config/lists');
        var headers = {};
        if (config.apiToken) {
            headers['X-API-Token'] = config.apiToken;
        }
        var response = await fetch(serverUrl + '/api/config/lists', {
            headers: headers
        });
        console.log('Response status:', response.status);

        if (response.ok) {
            const data = await response.json();

            // Stocker séparément officiels et custom pour l'affichage groupé
            configLists.operators = data.operators || [];
            configLists.custom_operators = data.custom_operators || [];
            configLists.cameras = data.cameras || [];
            configLists.custom_cameras = data.custom_cameras || [];

            // Garder aussi les listes combinées pour compatibilité
            configLists.cadreurs = data.all_operators || data.operators || [];
            configLists.allCameras = data.all_cameras || data.cameras || [];

            // Récupérer la config de date (max_days_past) depuis le serveur
            if (data.date_config && data.date_config.max_days_past) {
                dateConfig.max_days_past = data.date_config.max_days_past;
            }
        }

        // Peupler les selects avec groupes séparés
        populateSelectWithGroups('cadreur', configLists.operators, configLists.custom_operators, t('form.camera.select'), 'Équipe', 'Invités');
        populateSelectWithGroups('camera', configLists.cameras, configLists.custom_cameras, t('form.camera.select'), 'Caméras', 'Autres');

        // Restaurer les dernières valeurs sauvegardées
        const lastCadreur = localStorage.getItem('ogmit_last_cadreur');
        const lastCamera = localStorage.getItem('ogmit_last_camera');
        console.log('[PWA] Restauration sélections:', { lastCadreur, lastCamera });

        if (lastCadreur) {
            const cadreurSelect = document.getElementById('cadreur');
            if (cadreurSelect) {
                // Vérifier que l'option existe encore dans le select
                const optionExists = Array.from(cadreurSelect.options).some(opt => opt.value === lastCadreur);
                if (optionExists) {
                    cadreurSelect.value = lastCadreur;
                    console.log('[PWA] ✅ Cadreur restauré:', lastCadreur);
                } else {
                    console.log('[PWA] ⚠️ Cadreur non trouvé dans les options:', lastCadreur);
                }
            }
        }
        if (lastCamera) {
            const cameraSelect = document.getElementById('camera');
            if (cameraSelect) {
                // Vérifier que l'option existe encore dans le select
                const optionExists = Array.from(cameraSelect.options).some(opt => opt.value === lastCamera);
                if (optionExists) {
                    cameraSelect.value = lastCamera;
                    console.log('[PWA] ✅ Caméra restaurée:', lastCamera);
                } else {
                    console.log('[PWA] ⚠️ Caméra non trouvée dans les options:', lastCamera);
                }
            }
        }

        // Appliquer les contraintes de date (min/max) sur l'input
        initDateConstraints();

        console.log('Listes config chargées:', configLists);

    } catch (e) {
        console.warn('Erreur chargement listes config:', e);
        // Fallback: permettre saisie libre
        populateSelectWithGroups('cadreur', [], [], t('form.camera.select'), 'Équipe', 'Invités');
        populateSelectWithGroups('camera', [], [], t('form.camera.select'), 'Caméras', 'Autres');
        // Appliquer les contraintes par défaut
        initDateConstraints();
    }
}

/**
 * Peuple un select avec des groupes séparés (officiels vs custom).
 */
function populateSelectWithGroups(selectId, officialList, customList, defaultText, officialLabel, customLabel) {
    var select = document.getElementById(selectId);
    if (!select) return;

    select.innerHTML = '';

    // Option par défaut
    var defaultOpt = document.createElement('option');
    defaultOpt.value = '';
    defaultOpt.textContent = defaultText;
    select.appendChild(defaultOpt);

    // Groupe officiel (si non vide)
    if (officialList && officialList.length > 0) {
        var officialGroup = document.createElement('optgroup');
        officialGroup.label = '📋 ' + officialLabel;

        for (var i = 0; i < officialList.length; i++) {
            var opt = document.createElement('option');
            opt.value = officialList[i];
            opt.textContent = officialList[i];
            officialGroup.appendChild(opt);
        }

        select.appendChild(officialGroup);
    }

    // Groupe custom/invités (si non vide)
    if (customList && customList.length > 0) {
        var customGroup = document.createElement('optgroup');
        customGroup.label = '👥 ' + customLabel;

        for (var j = 0; j < customList.length; j++) {
            var optCustom = document.createElement('option');
            optCustom.value = customList[j];
            optCustom.textContent = customList[j];
            customGroup.appendChild(optCustom);
        }

        select.appendChild(customGroup);
    }

    // Ajouter option "Autre..."
    var otherOpt = document.createElement('option');
    otherOpt.value = '__OTHER__';
    otherOpt.textContent = t('form.camera.other');
    select.appendChild(otherOpt);
}

/**
 * Ancienne fonction pour compatibilité (sans groupes).
 */
function populateSelect(selectId, options, defaultText) {
    const select = document.getElementById(selectId);
    if (!select) return;

    select.innerHTML = `<option value="">${defaultText}</option>`;

    for (const option of options) {
        const opt = document.createElement('option');
        opt.value = option;
        opt.textContent = option;
        select.appendChild(opt);
    }

    // Ajouter option "Autre..."
    const otherOpt = document.createElement('option');
    otherOpt.value = '__OTHER__';
    otherOpt.textContent = t('form.camera.other');
    select.appendChild(otherOpt);
}

function handleCadreurChange() {
    const select = document.getElementById('cadreur');
    const customInput = document.getElementById('cadreurCustom');

    if (select.value === '__OTHER__') {
        customInput.style.display = 'block';
        customInput.focus();
    } else {
        customInput.style.display = 'none';
        customInput.value = '';
    }

    // Sauvegarder le choix pour la prochaine session
    if (select.value && select.value !== '__OTHER__') {
        localStorage.setItem('ogmit_last_cadreur', select.value);
    }
}

function handleCameraChange() {
    const select = document.getElementById('camera');
    const customInput = document.getElementById('cameraCustom');

    if (select.value === '__OTHER__') {
        customInput.style.display = 'block';
        customInput.focus();
    } else {
        customInput.style.display = 'none';
        customInput.value = '';
    }

    // Sauvegarder le choix pour la prochaine session
    if (select.value && select.value !== '__OTHER__') {
        localStorage.setItem('ogmit_last_camera', select.value);
    }
}

// ============================================================
// VALIDATION DE LA CONFIGURATION
// ============================================================

async function validateToken() {
    const token = cleanAndSaveToken();

    if (!token) {
        showStatus(t('error.enterToken'), 'error');
        return false;
    }

    // Auto-détecter le serveur si pas configuré
    if (!config.serverUrl) {
        showStatus(t('status.searchingServer'), 'warning');
        const detectedUrl = await autoDetectServer();
        if (detectedUrl) {
            config.serverUrl = detectedUrl;
            document.getElementById('serverUrl').value = detectedUrl;
            // Effacer le message de recherche
            hideStatus();
        } else {
            showStatus(t('error.serverNotFound'), 'error');
            return false;
        }
    }

    // Valider le token
    try {
        const response = await fetch(`${config.serverUrl}/api/auth/validate`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-API-Token': token
            }
        });

        if (!response.ok) {
            if (response.status === 401) {
                showStatus(t('error.invalidToken'), 'error');
            } else {
                showStatus(t('error.serverStatus', {status: response.status}), 'error');
            }
            return false;
        }

        const data = await response.json();

        // Stocker la config du client
        clientConfig.project_name = data.project_name;
        clientConfig.server_url = data.server_url || config.serverUrl;

        // Mettre à jour la config
        config.apiToken = token;
        config.projectName = data.project_name;
        document.getElementById('projectName').value = data.project_name;

        // Masquer le message d'info serveur (pas besoin d'afficher si tout va bien)
        const infoEl = document.getElementById('autoDetectInfo');
        if (infoEl) {
            infoEl.style.display = 'none';
        }

        // Charger les listes de configuration
        await loadConfigLists();

        // v11.5.3: Initialiser deviceInfo (fingerprint + session_id)
        // IMPORTANT: Doit être fait AVANT startPwaHeartbeat pour que le heartbeat
        // puisse envoyer le device_id au serveur (SECURITY-01)
        await initDeviceInfo();
        console.log('[PWA] Device info initialisé:', OGMIT.deviceInfo);

        // Démarrer le heartbeat
        startPwaHeartbeat();

        // Pas de message de succès - l'absence d'erreur suffit
        // L'utilisateur voit que les listes se chargent = connexion OK
        return true;

    } catch (e) {
        console.error('Erreur validation token:', e);
        showStatus(t('error.connectionFailed'), 'error');

        // Afficher l'erreur de manière persistante
        const infoEl = document.getElementById('autoDetectInfo');
        if (infoEl) {
            infoEl.textContent = t('ui.connectionError', {server: config.serverUrl || 'serveur'});
            infoEl.style.display = 'block';
            infoEl.style.color = 'var(--error)';
        }

        return false;
    }
}

// ============================================================
// VALIDATION DE LA DATE
// ============================================================

// Cache pour la config de date (max_days_past)
let dateConfig = {
    max_days_past: 20,  // Valeur par défaut, sera mise à jour depuis le serveur
    initialized: false
};

/**
 * Formate une date en YYYY-MM-DD (fuseau horaire local).
 */
function formatDateLocal(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

/**
 * Initialise les contraintes min/max sur le champ date.
 * Appelé après chargement de la config serveur.
 */
function initDateConstraints() {
    const dateInput = document.getElementById('shootDate');
    if (!dateInput) return;

    const today = new Date();
    today.setHours(0, 0, 0, 0);

    // Date max = aujourd'hui (pas de futur)
    const maxDate = formatDateLocal(today);

    // Date min = aujourd'hui - max_days_past
    const minDate = new Date(today);
    minDate.setDate(minDate.getDate() - dateConfig.max_days_past);
    const minDateStr = formatDateLocal(minDate);

    // Appliquer les contraintes HTML5
    dateInput.setAttribute('max', maxDate);
    dateInput.setAttribute('min', minDateStr);

    dateConfig.initialized = true;
    console.log(`Contraintes date: ${minDateStr} à ${maxDate} (${dateConfig.max_days_past} jours max)`);
}

/**
 * Valide la date sélectionnée et affiche un message uniquement en cas d'erreur.
 * Retourne true si la date est valide, false sinon.
 */
function validateDate() {
    const dateInput = document.getElementById('shootDate');
    const dateHint = document.getElementById('dateHint');
    const value = dateInput.value;

    if (!value) {
        dateHint.textContent = '';
        return false;
    }

    // Parser la date comme locale (YYYY-MM-DD -> composants locaux)
    const parts = value.split('-');
    const selectedDate = new Date(parseInt(parts[0]), parseInt(parts[1]) - 1, parseInt(parts[2]));
    selectedDate.setHours(0, 0, 0, 0);

    const today = new Date();
    today.setHours(0, 0, 0, 0);

    const diffDays = Math.round((today - selectedDate) / (1000 * 60 * 60 * 24));

    // Vérification : pas dans le futur
    if (diffDays < 0) {
        dateHint.textContent = t('error.futureDateNotAllowed');
        dateHint.style.color = 'var(--error)';
        // Remettre à aujourd'hui
        dateInput.value = formatDateLocal(today);
        setTimeout(() => validateDate(), 100);
        return false;
    }

    // Vérification : pas trop dans le passé
    if (diffDays > dateConfig.max_days_past) {
        dateHint.textContent = t('error.tooOldDate', {days: dateConfig.max_days_past});
        dateHint.style.color = 'var(--error)';
        // Remettre à la date min autorisée
        const minDate = new Date(today);
        minDate.setDate(minDate.getDate() - dateConfig.max_days_past);
        dateInput.value = formatDateLocal(minDate);
        setTimeout(() => validateDate(), 100);
        return false;
    }

    // Date valide : pas de message (l'absence d'erreur suffit)
    dateHint.textContent = '';
    return true;
}

// ============================================================
// CHARGEMENT DES CONSTANTES DEPUIS LE SERVEUR (v12.6)
// ============================================================

/**
 * v12.6: Charge les constantes depuis l'API au lieu d'utiliser les valeurs hardcodées.
 * Cette fonction est appelée au démarrage de la PWA (app.js).
 *
 * Les constantes locales (définies en haut de ce fichier) servent de fallback
 * si le serveur n'est pas accessible.
 *
 * @returns {Promise<boolean>} true si chargement réussi, false sinon
 */
async function loadConstantsFromServer() {
    try {
        // Récupérer l'URL du serveur (peut déjà être configurée ou auto-détectée)
        let serverUrl = config.serverUrl;
        if (!serverUrl) {
            serverUrl = await autoDetectServer();
            if (!serverUrl) {
                console.warn('[PWA] loadConstantsFromServer: serveur non trouvé, utilisation constantes locales');
                return false;
            }
        }

        // Timeout court pour ne pas bloquer le démarrage
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 5000);

        const response = await fetch(`${serverUrl}/api/config/constants`, {
            method: 'GET',
            signal: controller.signal
        });

        clearTimeout(timeoutId);

        if (!response.ok) {
            console.warn(`[PWA] loadConstantsFromServer: HTTP ${response.status}, utilisation constantes locales`);
            return false;
        }

        const data = await response.json();

        // Mettre à jour les constantes dans OGMIT
        // Note: On utilise Object.assign car les const ne peuvent pas être réassignées
        Object.assign(window.OGMIT, {
            // Upload
            CHUNK_SIZE: data.upload?.chunk_size_bytes ?? CHUNK_SIZE,

            // Retry
            RETRY_ATTEMPTS: data.pwa?.retry_attempts ?? RETRY_ATTEMPTS,
            RETRY_DELAY_BASE: data.pwa?.retry_delay_base_ms ?? RETRY_DELAY_BASE,
            RETRY_DELAY_MAX: data.pwa?.retry_delay_max_ms ?? RETRY_DELAY_MAX,

            // Hash
            QUICK_HASH_SAMPLE_SIZE: data.hash?.sample_size_bytes ?? QUICK_HASH_SAMPLE_SIZE,
            QUICK_HASH_THRESHOLD: data.hash?.threshold_bytes ?? QUICK_HASH_THRESHOLD,

            // Ignored (arrays)
            IGNORED_FILES: data.ignored?.files ?? IGNORED_FILES,
            IGNORED_PREFIXES: data.ignored?.prefixes ?? IGNORED_PREFIXES,
            IGNORED_DIRS: data.ignored?.directories ?? IGNORED_DIRS,

            // PWA specific
            DUPLICATE_HISTORY_DAYS: data.pwa?.duplicate_history_days ?? DUPLICATE_HISTORY_DAYS,
            PWA_HEARTBEAT_INTERVAL: data.pwa?.heartbeat_interval_ms ?? PWA_HEARTBEAT_INTERVAL
        });

        console.log('[PWA] ✅ Constantes chargées depuis serveur:', {
            chunk_size: window.OGMIT.CHUNK_SIZE,
            ignored_dirs: window.OGMIT.IGNORED_DIRS.length,
            ignored_files: window.OGMIT.IGNORED_FILES.length
        });

        return true;

    } catch (e) {
        if (e.name === 'AbortError') {
            console.warn('[PWA] loadConstantsFromServer: timeout, utilisation constantes locales');
        } else {
            console.warn('[PWA] loadConstantsFromServer: erreur', e.message, ', utilisation constantes locales');
        }
        return false;
    }
}

// Exporter pour les autres modules
window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, {
    // Constants
    CHUNK_SIZE,
    RETRY_ATTEMPTS,
    RETRY_DELAY_BASE,
    RETRY_DELAY_MAX,
    DUPLICATE_HISTORY_DAYS,
    QUICK_HASH_SAMPLE_SIZE,
    QUICK_HASH_THRESHOLD,
    IGNORED_FILES,
    IGNORED_PREFIXES,
    IGNORED_DIRS,
    PWA_HEARTBEAT_INTERVAL,
    PWA_SESSION_ID,
    // v13.0: Mode invité
    GUEST_TOKEN,

    // State
    get config() { return config; },
    set config(v) { config = v; },
    get uploadState() { return uploadState; },
    set uploadState(v) { uploadState = v; },
    get configLists() { return configLists; },
    get clientConfig() { return clientConfig; },
    get xxhashInstance() { return xxhashInstance; },
    get pwaHeartbeatInterval() { return pwaHeartbeatInterval; },
    set pwaHeartbeatInterval(v) { pwaHeartbeatInterval = v; },

    // Functions
    initXXHash,
    ensureXXHashReady,
    // SEC D-02/CRIT-01: Fonctions de gestion token sécurisée
    isRememberMeEnabled,
    setRememberMe,
    saveApiToken,
    loadApiToken,
    clearApiToken,
    cleanAndSaveToken,
    clearSavedToken,
    autoDetectServer,
    loadConstantsFromServer,  // v12.6: Chargement constantes centralisées
    loadConfigLists,
    populateSelect,
    handleCadreurChange,
    handleCameraChange,
    validateToken,
    validateDate,
    initDateConstraints,
    formatDateLocal,
    get dateConfig() { return dateConfig; },
    // v13.0: Mode invité
    sanitizeCadreurNom,
    preloadGuestToken,
    saveGuestData,
    loadGuestData,
    clearGuestData,
    buildCadreurId,
    isOfficialOperator,
    // v13.0.1: Enregistrement caméra custom
    registerCustomCamera,
    // v13.0.2: Sanitisation caméra custom
    sanitizeCameraName,
    // v13.6.0: Enregistrement email invité
    registerGuestEmail
});
