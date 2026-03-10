/**
 * O-GMIT Notes - Gestionnaire de Synchronisation
 * ===============================================
 * Synchronisation MANUELLE avec bouton
 * - Push notes vers serveur
 * - Confirmation serveur
 * - Archivage local après confirmation
 *
 * v1.3.0 - Support HTTPS automatique (same-origin)
 */

// Détection du mode HTTPS (reverse proxy Unraid)
const IS_HTTPS = window.location.protocol === 'https:';

// Configuration des serveurs
// En HTTPS: utilise automatiquement le même domaine (nginx proxy)
// En HTTP: utilise l'IP configurée avec port 8030
// v14.1.0: Interface unique active post-production (Ethernet 192.168.1.100)
const SERVER_CONFIG = {
    // En HTTPS, on utilise le même domaine (le nginx proxy vers l'API)
    httpsUrl: window.location.origin,
    // En HTTP, URL par défaut (Ethernet - seule interface active)
    defaultUrl: 'http://192.168.1.100:8030',
    // INACTIF: fallbackUrl Thunderbolt/WiFi supprimés (interfaces inactives post-production)
    fallbackUrl: 'http://192.168.1.100:8030',
    connectTimeout: 5000,
    // Intervalle de vérification réseau (ms)
    networkCheckIntervalMs: 30000
};

// Clés de stockage
const STORAGE_KEYS = {
    serverUrl: 'server_url',
    workingUrl: 'working_url',
    apiToken: 'api_token',
    defaultOperator: 'default_operator',
    defaultCamera: 'default_camera'
};

// Retry configuration
const RETRY_CONFIG = {
    maxRetries: 3,
    baseDelayMs: 1000,      // 1 second
    maxDelayMs: 10000,      // 10 seconds max
    backoffMultiplier: 2    // Exponential backoff
};

class SyncManager {
    constructor() {
        this.isSyncing = false;
        this.deviceId = null;
        this.operator = null;
        this.apiToken = null;
        this.retryCount = 0;

        // URLs de serveur
        this.serverUrl = null;
        this.workingUrl = null;
        this.isConfigured = false;

        this.init();
    }

    async init() {
        try {
            // Récupérer ou générer le device ID
            this.deviceId = await notesDB.getPreference('device_id');
            if (!this.deviceId) {
                this.deviceId = notesDB.generateUUID();
                await notesDB.savePreference('device_id', this.deviceId);
            }

            // Récupérer l'opérateur et le token
            this.operator = await notesDB.getPreference('operator');
            this.apiToken = await notesDB.getPreference(STORAGE_KEYS.apiToken);

            // Récupérer les URLs de serveur
            this.serverUrl = await notesDB.getPreference(STORAGE_KEYS.serverUrl);
            this.workingUrl = await notesDB.getPreference(STORAGE_KEYS.workingUrl);

            // Vérifier si la configuration est complète
            this.isConfigured = !!(this.serverUrl && this.apiToken);

            // Configurer les listeners réseau
            this.setupNetworkListeners();

            // Mettre à jour le statut initial
            this.updateNetworkStatus();

            console.log('[Sync] Initialized, device:', this.deviceId, 'configured:', this.isConfigured);
        } catch (error) {
            console.error('[Sync] Init failed:', error);
            // Configurer les listeners même en cas d'erreur pour permettre la récupération
            this.setupNetworkListeners();
        }
    }

    /**
     * Obtient l'URL de base de l'API avec logique de fallback
     * En HTTPS: utilise directement le même domaine (nginx proxy)
     * En HTTP: workingUrl → serverUrl configurée → fallback
     * @returns {Promise<string|null>} URL fonctionnelle ou null si aucune ne répond
     */
    async getApiBaseUrl() {
        // En HTTPS, toujours utiliser le même domaine (évite mixed content)
        if (IS_HTTPS) {
            console.log('[Sync] HTTPS mode - using same origin:', SERVER_CONFIG.httpsUrl);
            const isReachable = await this.testServerConnection(SERVER_CONFIG.httpsUrl);
            return isReachable ? SERVER_CONFIG.httpsUrl : null;
        }

        // En HTTP, logique de fallback classique
        const urlsToTry = [];

        console.log('[Sync] HTTP mode - serverUrl:', this.serverUrl, 'workingUrl:', this.workingUrl);

        // 1. D'abord essayer l'URL qui a fonctionné précédemment
        if (this.workingUrl) {
            urlsToTry.push(this.workingUrl);
        }

        // 2. Ensuite l'URL configurée par l'utilisateur
        if (this.serverUrl && this.serverUrl !== this.workingUrl) {
            urlsToTry.push(this.serverUrl);
        }

        // 3. Fallback vers l'IP par défaut
        if (!urlsToTry.includes(SERVER_CONFIG.fallbackUrl)) {
            urlsToTry.push(SERVER_CONFIG.fallbackUrl);
        }

        console.log('[Sync] URLs to try:', urlsToTry);

        // Tester chaque URL
        for (const url of urlsToTry) {
            const isReachable = await this.testServerConnection(url);
            if (isReachable) {
                // Sauvegarder l'URL qui fonctionne
                if (url !== this.workingUrl) {
                    this.workingUrl = url;
                    await notesDB.savePreference(STORAGE_KEYS.workingUrl, url);
                    console.log('[Sync] Working URL updated:', url);
                }
                return url;
            }
        }

        console.log('[Sync] No reachable server found after trying all URLs');
        return null;
    }

    /**
     * Teste la connexion à un serveur (timeout 5s)
     * @param {string} serverUrl - URL du serveur à tester
     * @returns {Promise<boolean>} true si le serveur répond
     */
    async testServerConnection(serverUrl) {
        console.log('[Sync] Testing connection to:', serverUrl);
        try {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), SERVER_CONFIG.connectTimeout);

            const response = await fetch(`${serverUrl}/health`, {
                method: 'GET',
                cache: 'no-store',
                signal: controller.signal
            });

            clearTimeout(timeoutId);
            console.log('[Sync] Connection test result:', response.ok, 'status:', response.status);
            return response.ok;
        } catch (e) {
            console.error('[Sync] Connection test failed:', e.name, e.message);
            return false;
        }
    }

    /**
     * Définit l'URL du serveur
     */
    async setServerUrl(url) {
        this.serverUrl = url;
        this.workingUrl = null; // Reset working URL pour forcer le re-test
        await notesDB.savePreference(STORAGE_KEYS.serverUrl, url);
        await notesDB.savePreference(STORAGE_KEYS.workingUrl, null);
        this.isConfigured = !!(this.serverUrl && this.apiToken);
    }

    /**
     * Vérifie si l'application est configurée
     */
    checkConfigured() {
        return this.isConfigured;
    }

    setupNetworkListeners() {
        window.addEventListener('online', () => {
            console.log('[Sync] Network: online');
            this.updateNetworkStatus();
        });

        window.addEventListener('offline', () => {
            console.log('[Sync] Network: offline');
            this.updateNetworkStatus();
        });

        // Vérification périodique du réseau
        setInterval(() => {
            this.updateNetworkStatus();
        }, SERVER_CONFIG.networkCheckIntervalMs);
    }

    /**
     * Obtient l'URL effective du serveur selon le contexte
     * En HTTPS: utilise le même domaine (nginx proxy)
     * En HTTP: utilise l'URL configurée ou par défaut
     */
    getEffectiveServerUrl() {
        if (IS_HTTPS) {
            // En HTTPS, toujours utiliser le même domaine
            return SERVER_CONFIG.httpsUrl;
        }
        // En HTTP, utiliser la configuration
        return this.workingUrl || this.serverUrl || SERVER_CONFIG.defaultUrl;
    }

    /**
     * Teste rapidement si le serveur est accessible (timeout 3s)
     * @returns {Promise<boolean>}
     */
    async checkServerReachable() {
        const urlToTest = this.getEffectiveServerUrl();

        try {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 3000); // 3s timeout court

            const response = await fetch(`${urlToTest}/health`, {
                method: 'GET',
                cache: 'no-store',
                signal: controller.signal
            });

            clearTimeout(timeoutId);
            return response.ok;
        } catch (e) {
            console.log('[Sync] Server unreachable:', e.name);
            return false;
        }
    }

    async updateNetworkStatus() {
        const statusEl = document.getElementById('sync-status');
        if (!statusEl) return;

        const dotEl = statusEl.querySelector('.dot');
        const textEl = statusEl.querySelector('.text');

        // Vérification rapide de l'interface réseau
        if (!navigator.onLine) {
            dotEl.className = 'dot offline';
            textEl.textContent = 'Hors ligne';
            return;
        }

        // Interface réseau OK, tester le serveur réel
        dotEl.className = 'dot checking';
        textEl.textContent = 'Vérification...';

        const serverReachable = await this.checkServerReachable();

        if (serverReachable) {
            dotEl.className = 'dot online';
            textEl.textContent = 'En ligne';
        } else {
            dotEl.className = 'dot offline';
            textEl.textContent = 'Serveur inaccessible';
        }
    }

    /**
     * Vérifie si on peut atteindre l'API (avec fallback silencieux)
     */
    async checkApiReachable() {
        const apiUrl = await this.getApiBaseUrl();
        return apiUrl !== null;
    }

    /**
     * Définit le token API
     */
    async setApiToken(token) {
        this.apiToken = token;
        await notesDB.savePreference(STORAGE_KEYS.apiToken, token);
        this.isConfigured = !!(this.serverUrl && this.apiToken);
    }

    /**
     * Définit l'opérateur courant
     */
    async setOperator(operator) {
        this.operator = operator;
        await notesDB.savePreference('operator', operator);
    }

    /**
     * Calcule le délai de retry avec exponential backoff
     */
    getRetryDelay(attempt) {
        const delay = Math.min(
            RETRY_CONFIG.baseDelayMs * Math.pow(RETRY_CONFIG.backoffMultiplier, attempt),
            RETRY_CONFIG.maxDelayMs
        );
        // Ajouter un peu de jitter (±20%)
        const jitter = delay * 0.2 * (Math.random() - 0.5);
        return Math.round(delay + jitter);
    }

    /**
     * Exécute une requête fetch avec retry automatique
     */
    async fetchWithRetry(url, options, maxRetries = RETRY_CONFIG.maxRetries) {
        let lastError;

        for (let attempt = 0; attempt <= maxRetries; attempt++) {
            try {
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 15000); // 15s timeout

                const response = await fetch(url, {
                    ...options,
                    signal: controller.signal
                });

                clearTimeout(timeoutId);

                // Si erreur serveur (5xx), on peut retry
                if (response.status >= 500 && attempt < maxRetries) {
                    console.log(`[Sync] Server error ${response.status}, retry ${attempt + 1}/${maxRetries}`);
                    const delay = this.getRetryDelay(attempt);
                    await new Promise(r => setTimeout(r, delay));
                    continue;
                }

                return response;

            } catch (error) {
                lastError = error;

                // Si c'est un timeout ou erreur réseau, on peut retry
                if (attempt < maxRetries && (error.name === 'AbortError' || error.name === 'TypeError')) {
                    console.log(`[Sync] Network error, retry ${attempt + 1}/${maxRetries}:`, error.message);
                    const delay = this.getRetryDelay(attempt);
                    this.updateRetryStatus(attempt + 1, maxRetries, delay);
                    await new Promise(r => setTimeout(r, delay));
                    continue;
                }

                throw error;
            }
        }

        throw lastError;
    }

    /**
     * Met à jour le statut pendant un retry
     */
    updateRetryStatus(attempt, maxRetries, delayMs) {
        const statusEl = document.getElementById('sync-status');
        if (!statusEl) return;

        const textEl = statusEl.querySelector('.text');
        if (textEl) {
            textEl.textContent = `Retry ${attempt}/${maxRetries}...`;
        }
    }

    /**
     * Lance la synchronisation manuelle avec retry automatique
     */
    async syncNow() {
        if (this.isSyncing) {
            console.log('[Sync] Already syncing');
            return { success: false, message: 'Synchronisation déjà en cours' };
        }

        if (!navigator.onLine) {
            return { success: false, message: 'Pas de connexion réseau' };
        }

        // Vérifier le token
        if (!this.apiToken) {
            return { success: false, message: 'Token API non configuré. Allez dans Paramètres.' };
        }

        // Vérifier l'opérateur
        if (!this.operator) {
            return { success: false, message: 'Opérateur non sélectionné' };
        }

        this.isSyncing = true;
        this.retryCount = 0;
        this.updateSyncingStatus(true);

        try {
            // 0. Obtenir l'URL du serveur (avec fallback silencieux)
            const apiBaseUrl = await this.getApiBaseUrl();
            if (!apiBaseUrl) {
                return { success: false, message: 'Serveur non accessible. Vérifiez votre connexion WiFi.' };
            }

            // 1. Récupérer les notes à synchroniser
            const notesToSync = await notesDB.getNotesToSync();

            if (notesToSync.length === 0) {
                return { success: true, message: 'Aucune note à synchroniser', synced: 0 };
            }

            console.log('[Sync] Notes to sync:', notesToSync.length, 'to', apiBaseUrl);

            // 2. Envoyer au serveur (avec retry automatique)
            const response = await this.fetchWithRetry(`${apiBaseUrl}/api/sync`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-API-Token': this.apiToken
                },
                body: JSON.stringify({
                    device_id: this.deviceId,
                    operator: this.operator,
                    notes: notesToSync,
                    last_sync: await notesDB.getPreference('last_sync')
                })
            });

            if (!response.ok) {
                const error = await response.json().catch(() => ({}));
                throw new Error(error.detail || `Erreur HTTP ${response.status}`);
            }

            const result = await response.json();
            console.log('[Sync] Server response:', result);

            // 3. Traiter la réponse
            if (result.synced_ids && result.synced_ids.length > 0) {
                // Marquer comme synced localement
                await notesDB.markNotesSynced(result.synced_ids);

                // 4. Confirmer l'archivage auprès du serveur (avec retry)
                try {
                    const archiveResponse = await this.fetchWithRetry(`${apiBaseUrl}/api/sync/confirm-archive`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-API-Token': this.apiToken
                        },
                        body: JSON.stringify({
                            note_ids: result.synced_ids
                        })
                    });

                    if (archiveResponse.ok) {
                        // 5. Ne pas archiver - garder visible dans "Synchronisées"
                        // Les notes restent synced: true, archived: false
                        await notesDB.clearSyncQueue(result.synced_ids);
                    }
                } catch (archiveError) {
                    // L'archivage a échoué mais les notes sont sync
                    console.warn('[Sync] Archive confirmation failed:', archiveError);
                    // On ne lance pas d'erreur, les notes sont déjà synchronisées
                }
            }

            // Sauvegarder le timestamp de sync
            await notesDB.savePreference('last_sync', result.server_time);

            return {
                success: result.success,
                synced: result.synced_count,
                conflicts: result.conflicts?.length || 0,
                message: result.message
            };

        } catch (error) {
            console.error('[Sync] Error after retries:', error);
            return {
                success: false,
                message: error.message || 'Erreur de synchronisation'
            };
        } finally {
            this.isSyncing = false;
            this.retryCount = 0;
            this.updateSyncingStatus(false);
        }
    }

    updateSyncingStatus(isSyncing) {
        const statusEl = document.getElementById('sync-status');
        if (!statusEl) return;

        const dotEl = statusEl.querySelector('.dot');
        const textEl = statusEl.querySelector('.text');

        if (isSyncing) {
            dotEl.className = 'dot syncing';
            textEl.textContent = 'Sync...';
        } else {
            this.updateNetworkStatus();
        }
    }
}

// Instance globale
window.syncManager = new SyncManager();

// Fonctions utilitaires globales

/**
 * Affiche le modal de sync
 */
function showSyncModal() {
    const modal = document.getElementById('sync-modal');
    const progress = document.getElementById('sync-progress');
    const result = document.getElementById('sync-result');

    modal.classList.remove('hidden');
    progress.classList.remove('hidden');
    result.classList.add('hidden');

    document.body.classList.add('modal-open');
}

/**
 * Ferme le modal de sync
 */
function closeSyncModal() {
    const modal = document.getElementById('sync-modal');
    modal.classList.add('hidden');
    document.body.classList.remove('modal-open');
}

/**
 * Affiche le résultat de la sync
 */
function showSyncResult(success, message) {
    const progress = document.getElementById('sync-progress');
    const result = document.getElementById('sync-result');
    const icon = document.getElementById('sync-result-icon');
    const msg = document.getElementById('sync-result-message');

    progress.classList.add('hidden');
    result.classList.remove('hidden');

    if (success) {
        icon.textContent = '✓';
        icon.style.color = 'var(--success)';
    } else {
        icon.textContent = '✗';
        icon.style.color = 'var(--danger)';
    }

    msg.textContent = message;
}

/**
 * Lance la synchronisation avec UI
 */
async function performSync() {
    showSyncModal();

    const result = await window.syncManager.syncNow();

    let message = result.message;
    if (result.success && result.synced > 0) {
        message = `${result.synced} note(s) synchronisée(s) et archivée(s)`;
    }

    showSyncResult(result.success, message);

    // Rafraîchir la liste des notes
    if (typeof refreshNotesList === 'function') {
        await refreshNotesList();
    }
}
