/**
 * O-GMIT PWA - HTTP & SSE Communication
 * Module: http.js
 *
 * Contient:
 * - fetchWithRetry (requêtes HTTP avec retry automatique)
 * - SSE client (Server-Sent Events pour commandes temps réel)
 */

// ============================================================
// FETCH WITH RETRY
// ============================================================

/**
 * Effectue une requête fetch avec retry automatique et gestion timeout.
 * Utilisé pour les opérations critiques (init, complete, verify).
 *
 * @param {string} url - URL de la requête
 * @param {RequestInit} options - Options fetch standard
 * @param {Object} retryOptions - Options de retry
 * @param {number} retryOptions.maxRetries - Nombre max de tentatives (défaut: 3)
 * @param {number} retryOptions.timeout - Timeout en ms (défaut: 30000)
 * @param {string} retryOptions.context - Contexte pour les logs
 * @returns {Promise<Response>} - Response fetch
 */
async function fetchWithRetry(url, options = {}, retryOptions = {}) {
    const {
        maxRetries = OGMIT.RETRY_ATTEMPTS,
        timeout = 30000,
        context = 'requête'
    } = retryOptions;

    let lastError = null;

    for (let attempt = 0; attempt < maxRetries; attempt++) {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), timeout);

        try {
            const response = await fetch(url, {
                ...options,
                signal: controller.signal
            });

            clearTimeout(timeoutId);

            // Si succès ou erreur client (4xx), retourner la réponse
            if (response.ok || (response.status >= 400 && response.status < 500)) {
                return response;
            }

            // Erreur serveur (5xx), on retry
            lastError = new Error(`HTTP ${response.status}`);
            console.warn(`[fetchWithRetry] ${context}: tentative ${attempt + 1}/${maxRetries} - HTTP ${response.status}`);

        } catch (error) {
            clearTimeout(timeoutId);

            if (error.name === 'AbortError') {
                lastError = new Error(`Timeout (${timeout / 1000}s)`);
            } else {
                lastError = error;
            }

            console.warn(`[fetchWithRetry] ${context}: tentative ${attempt + 1}/${maxRetries} - ${lastError.message}`);
        }

        // Attendre avant retry (backoff exponentiel)
        if (attempt < maxRetries - 1) {
            const delay = Math.min(
                OGMIT.RETRY_DELAY_BASE * Math.pow(2, attempt),
                OGMIT.RETRY_DELAY_MAX
            );
            await new Promise(resolve => setTimeout(resolve, delay));
        }
    }

    throw lastError || new Error(`${context} échoué après ${maxRetries} tentatives`);
}

// ============================================================
// SSE CLIENT (Server-Sent Events)
// ============================================================

let sseEventSource = null;
let sseConnected = false;
let sseReconnectAttempts = 0;
let cachedSSEToken = null;
let sseTokenExpiresAt = 0;
const SSE_MAX_RECONNECT_ATTEMPTS = 5;
const SSE_RECONNECT_DELAY = 2000;

/**
 * SEC D-01: Obtient un token SSE éphémère pour éviter d'exposer le token principal dans l'URL.
 * Le token est mis en cache et renouvelé automatiquement avant expiration.
 * @returns {Promise<string|null>} Token SSE éphémère ou null si erreur
 */
async function fetchSSEToken() {
    const { config } = OGMIT;

    // Utiliser le cache si le token est encore valide (marge de 30s)
    const now = Date.now() / 1000;
    if (cachedSSEToken && sseTokenExpiresAt > now + 30) {
        return cachedSSEToken;
    }

    try {
        const response = await fetch(`${config.serverUrl}/api/sse/token`, {
            method: 'POST',
            headers: {
                'X-API-Token': config.apiToken,
                'Content-Type': 'application/json'
            }
        });

        if (!response.ok) {
            console.warn('[SSE] Échec obtention token SSE éphémère, fallback token principal');
            return null;
        }

        const data = await response.json();
        cachedSSEToken = data.sse_token;
        sseTokenExpiresAt = data.valid_until;
        console.log(`[SSE] Token éphémère obtenu (expire dans ${data.expires_in}s)`);
        return cachedSSEToken;
    } catch (error) {
        console.warn('[SSE] Erreur obtention token SSE:', error);
        return null;
    }
}

/**
 * Démarre la connexion SSE pour recevoir les commandes en temps réel.
 * Utilise le nouveau endpoint unifié /api/stream.
 * SEC D-01: Utilise un token SSE éphémère pour éviter d'exposer le token principal.
 */
async function startSSE() {
    if (sseEventSource) {
        console.log('[SSE] Connexion déjà active');
        return;
    }

    const { config, uploadState, PWA_SESSION_ID } = OGMIT;
    if (!config.serverUrl || !config.apiToken) {
        console.warn('[SSE] Impossible de démarrer: config manquant');
        return;
    }

    // SEC D-01: Obtenir un token SSE éphémère (plus sécurisé)
    const sseToken = await fetchSSEToken();

    // Construire les paramètres SSE
    // - client_type=pwa : identifier comme agent web
    // - filters=command : recevoir uniquement les commandes
    // - sse_token : token éphémère (préféré) ou token principal en fallback
    const params = new URLSearchParams({
        client_type: 'pwa',
        filters: 'command'
    });

    if (sseToken) {
        params.set('sse_token', sseToken);  // Token éphémère (SEC D-01)
    } else {
        params.set('token', config.apiToken);  // Fallback legacy
        console.warn('[SSE] Utilisation du token principal (moins sécurisé)');
    }

    const sseUrl = `${config.serverUrl}/api/stream?${params.toString()}`;
    console.log(`[SSE] Connexion à /api/stream (session: ${PWA_SESSION_ID?.slice(0, 8)}...)`);

    try {
        sseEventSource = new EventSource(sseUrl);

        sseEventSource.onopen = () => {
            console.log('[SSE] ✅ Connexion établie');
            sseConnected = true;
            sseReconnectAttempts = 0;
        };

        sseEventSource.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);

                // Ignorer les pings (keep-alive)
                if (data.type === 'ping') {
                    return;
                }

                console.log('[SSE] Message reçu:', data);

                // Traiter les commandes
                // Format nouveau: { type: "command", data: { command: "PAUSE", ... } }
                if (data.type === 'command' && data.data?.command) {
                    OGMIT.handleServerCommand(data.data.command);
                }
                // Format legacy: { command: "PAUSE" }
                else if (data.command) {
                    OGMIT.handleServerCommand(data.command);
                }
            } catch (e) {
                console.warn('[SSE] Erreur parsing message:', e);
            }
        };

        sseEventSource.onerror = (error) => {
            console.warn('[SSE] Erreur connexion:', error);
            sseConnected = false;

            // Fermer la connexion actuelle
            if (sseEventSource) {
                sseEventSource.close();
                sseEventSource = null;
            }

            // Tenter une reconnexion
            if (sseReconnectAttempts < SSE_MAX_RECONNECT_ATTEMPTS) {
                sseReconnectAttempts++;
                console.log(`[SSE] Reconnexion dans ${SSE_RECONNECT_DELAY}ms (tentative ${sseReconnectAttempts}/${SSE_MAX_RECONNECT_ATTEMPTS})`);
                setTimeout(() => {
                    if (OGMIT.uploadState.isUploading && !OGMIT.uploadState.isCancelled) {
                        startSSE();
                    }
                }, SSE_RECONNECT_DELAY);
            } else {
                console.warn('[SSE] Nombre max de reconnexions atteint, fallback HTTP polling');
            }
        };

    } catch (e) {
        console.error('[SSE] Erreur création EventSource:', e);
        sseConnected = false;
    }
}

/**
 * Arrête la connexion SSE.
 */
function stopSSE() {
    if (sseEventSource) {
        console.log('[SSE] Fermeture connexion');
        sseEventSource.close();
        sseEventSource = null;
    }
    sseConnected = false;
    sseReconnectAttempts = 0;
}

/**
 * Vérifie si SSE est connecté.
 */
function isSSEConnected() {
    return sseConnected;
}

// Exporter pour les autres modules
window.OGMIT = window.OGMIT || {};
Object.assign(window.OGMIT, {
    fetchWithRetry,
    startSSE,
    stopSSE,
    isSSEConnected,
    get sseConnected() { return sseConnected; }
});
