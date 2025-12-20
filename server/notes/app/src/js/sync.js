/**
 * O-GMIT Notes - Gestionnaire de Synchronisation (Capacitor)
 * ==========================================================
 * Version Capacitor avec support natif
 */

// Configuration API
const API_BASE = '/api';
const API_TOKEN_KEY = 'api_token';

// Retry configuration
const RETRY_CONFIG = {
    maxRetries: 3,
    baseDelayMs: 1000,
    maxDelayMs: 10000,
    backoffMultiplier: 2
};

class SyncManager {
    constructor() {
        this.isSyncing = false;
        this.deviceId = null;
        this.operator = null;
        this.apiToken = null;
        this.apiBaseUrl = '';
        this.retryCount = 0;
    }

    async init() {
        // Récupérer ou générer le device ID
        this.deviceId = await notesDB.getPreference('device_id');
        if (!this.deviceId) {
            this.deviceId = this.generateUUID();
            await notesDB.savePreference('device_id', this.deviceId);
        }

        // Récupérer l'opérateur, le token et l'URL API
        this.operator = await notesDB.getPreference('operator');
        this.apiToken = await notesDB.getPreference(API_TOKEN_KEY);
        this.apiBaseUrl = await notesDB.getPreference('api_base_url') || '';

        // Configurer les listeners réseau (via Capacitor)
        if (window.CapacitorPlugins?.NetworkManager) {
            window.CapacitorPlugins.NetworkManager.addListener((isOnline) => {
                this.updateNetworkStatus();
            });
        }

        // Mettre à jour le statut initial
        this.updateNetworkStatus();

        console.log('[Sync] Initialized, device:', this.deviceId);
    }

    /**
     * Génère un UUID v4
     */
    generateUUID() {
        return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
            const r = (Math.random() * 16) | 0;
            const v = c === 'x' ? r : (r & 0x3) | 0x8;
            return v.toString(16);
        });
    }

    /**
     * Vérifie si on est en ligne
     */
    isOnline() {
        if (window.CapacitorPlugins?.NetworkManager) {
            return window.CapacitorPlugins.NetworkManager.getStatus();
        }
        return navigator.onLine;
    }

    updateNetworkStatus() {
        const statusEl = document.getElementById('sync-status');
        if (!statusEl) return;

        const dotEl = statusEl.querySelector('.dot');
        const textEl = statusEl.querySelector('.text');

        if (this.isOnline()) {
            dotEl.className = 'dot online';
            textEl.textContent = 'En ligne';
        } else {
            dotEl.className = 'dot offline';
            textEl.textContent = 'Offline';
        }
    }

    /**
     * Construit l'URL complète de l'API
     */
    getApiUrl(endpoint) {
        if (this.apiBaseUrl) {
            return `${this.apiBaseUrl}${endpoint}`;
        }
        return endpoint;
    }

    /**
     * Vérifie si on peut atteindre l'API
     */
    async checkApiReachable() {
        try {
            const response = await fetch(this.getApiUrl('/health'), {
                method: 'GET',
                cache: 'no-store',
                signal: AbortSignal.timeout(5000)
            });
            return response.ok;
        } catch (e) {
            console.log('[Sync] API not reachable:', e.message);
            return false;
        }
    }

    /**
     * Définit le token API
     */
    async setApiToken(token) {
        this.apiToken = token;
        await notesDB.savePreference(API_TOKEN_KEY, token);
    }

    /**
     * Définit l'URL de base de l'API
     */
    async setApiBaseUrl(url) {
        this.apiBaseUrl = url;
        await notesDB.savePreference('api_base_url', url);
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
                const timeoutId = setTimeout(() => controller.abort(), 15000);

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
     * Lance la synchronisation manuelle
     */
    async syncNow() {
        if (this.isSyncing) {
            console.log('[Sync] Already syncing');
            return { success: false, message: 'Synchronisation déjà en cours' };
        }

        if (!this.isOnline()) {
            return { success: false, message: 'Pas de connexion réseau' };
        }

        if (!this.apiToken) {
            return { success: false, message: 'Token API non configuré' };
        }

        if (!this.operator) {
            return { success: false, message: 'Opérateur non sélectionné' };
        }

        this.isSyncing = true;
        this.retryCount = 0;
        this.updateSyncingStatus(true);

        try {
            // 1. Récupérer les notes à synchroniser
            const notesToSync = await notesDB.getNotesToSync();

            if (notesToSync.length === 0) {
                return { success: true, message: 'Aucune note à synchroniser', synced: 0 };
            }

            console.log('[Sync] Notes to sync:', notesToSync.length);

            // 2. Envoyer au serveur
            const response = await this.fetchWithRetry(this.getApiUrl(`${API_BASE}/sync`), {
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
                await notesDB.markNotesSynced(result.synced_ids);

                // 4. Confirmer l'archivage
                try {
                    const archiveResponse = await this.fetchWithRetry(this.getApiUrl(`${API_BASE}/sync/confirm-archive`), {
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
                        await notesDB.archiveNotes(result.synced_ids);
                    }
                } catch (archiveError) {
                    console.warn('[Sync] Archive confirmation failed:', archiveError);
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
            console.error('[Sync] Error:', error);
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
        message = `${result.synced} note(s) synchronisée(s)`;
    }

    showSyncResult(result.success, message);

    if (typeof refreshNotesList === 'function') {
        await refreshNotesList();
    }
}

// Export global
window.showSyncModal = showSyncModal;
window.closeSyncModal = closeSyncModal;
window.performSync = performSync;
