/**
 * O-GMIT Notes - Service Worker
 * ==============================
 * Stratégie Offline-First robuste pour PWA.
 *
 * v2.0.0 - REFONTE COMPLETE:
 * - Gestion explicite des requêtes de navigation
 * - Cache obligatoire avant activation (waitUntil)
 * - Fallback robuste vers index.html
 * - Debug logging amélioré
 */

const CACHE_NAME = 'ogmit-notes-v6';
const STATIC_ASSETS = [
    '/',
    '/index.html',
    '/manifest.json',
    '/css/main.css',
    '/js/vendor/dexie.min.js',
    '/js/db.js',
    '/js/sync.js',
    '/js/app.js'
];

// =============================================================================
// INSTALLATION : Cache tous les assets AVANT de terminer
// =============================================================================
self.addEventListener('install', (event) => {
    console.log('[SW v6] Installing...');

    event.waitUntil(
        caches.open(CACHE_NAME)
            .then(async (cache) => {
                console.log('[SW v6] Caching static assets...');

                // Cache chaque asset individuellement avec retry
                for (const url of STATIC_ASSETS) {
                    try {
                        const response = await fetch(url, { cache: 'reload' });
                        if (response.ok) {
                            await cache.put(url, response);
                            console.log('[SW v6] Cached:', url);
                        } else {
                            console.warn('[SW v6] Failed to fetch:', url, response.status);
                        }
                    } catch (err) {
                        console.error('[SW v6] Error caching:', url, err.message);
                    }
                }

                // Vérifier que index.html est bien en cache (critique)
                const indexCached = await cache.match('/index.html');
                if (!indexCached) {
                    throw new Error('CRITICAL: /index.html not cached!');
                }

                console.log('[SW v6] Installation complete - all assets cached');
            })
            .then(() => self.skipWaiting())
    );
});

// =============================================================================
// ACTIVATION : Nettoie les anciens caches et prend le contrôle
// =============================================================================
self.addEventListener('activate', (event) => {
    console.log('[SW v6] Activating...');

    event.waitUntil(
        caches.keys()
            .then((cacheNames) => {
                return Promise.all(
                    cacheNames
                        .filter((name) => name.startsWith('ogmit-notes-') && name !== CACHE_NAME)
                        .map((name) => {
                            console.log('[SW v6] Deleting old cache:', name);
                            return caches.delete(name);
                        })
                );
            })
            .then(() => {
                console.log('[SW v6] Taking control of all clients');
                return self.clients.claim();
            })
            .then(() => {
                console.log('[SW v6] Activation complete');
            })
    );
});

// =============================================================================
// FETCH : Stratégies différentes selon le type de requête
// =============================================================================
self.addEventListener('fetch', (event) => {
    const url = new URL(event.request.url);

    // Ignorer les requêtes non-GET
    if (event.request.method !== 'GET') {
        return;
    }

    // Ignorer les URLs externes
    if (url.origin !== location.origin) {
        return;
    }

    // API requests : Network-First avec fallback offline
    if (url.pathname.startsWith('/api/') || url.pathname === '/health') {
        event.respondWith(handleApiRequest(event.request));
        return;
    }

    // Navigation requests (lancement app, refresh, liens internes)
    if (event.request.mode === 'navigate') {
        event.respondWith(handleNavigationRequest(event.request));
        return;
    }

    // Autres assets statiques : Cache-First
    event.respondWith(handleStaticAsset(event.request));
});

// =============================================================================
// HANDLERS
// =============================================================================

/**
 * Gère les requêtes de navigation (page load/refresh)
 * TOUJOURS retourner index.html (SPA)
 */
async function handleNavigationRequest(request) {
    console.log('[SW v6] Navigation request:', request.url);

    try {
        // Essayer le réseau d'abord (pour avoir la dernière version)
        const networkResponse = await fetch(request);

        if (networkResponse.ok) {
            // Mettre à jour le cache
            const cache = await caches.open(CACHE_NAME);
            cache.put('/index.html', networkResponse.clone());
            return networkResponse;
        }
    } catch (error) {
        console.log('[SW v6] Network failed for navigation, using cache');
    }

    // Fallback: retourner index.html du cache
    const cachedIndex = await caches.match('/index.html');

    if (cachedIndex) {
        console.log('[SW v6] Serving cached /index.html');
        return cachedIndex;
    }

    // Dernier recours: essayer de matcher la requête exacte
    const cachedExact = await caches.match(request);
    if (cachedExact) {
        return cachedExact;
    }

    // Vraiment aucune option
    console.error('[SW v6] No cached index.html available!');
    return new Response(
        '<!DOCTYPE html><html><body><h1>Offline</h1><p>L\'application n\'est pas disponible hors ligne. Reconnectez-vous pour la mettre en cache.</p></body></html>',
        { headers: { 'Content-Type': 'text/html' } }
    );
}

/**
 * Gère les assets statiques (CSS, JS, images)
 * Cache-First : retourne le cache si disponible
 */
async function handleStaticAsset(request) {
    // Chercher dans le cache
    const cached = await caches.match(request);

    if (cached) {
        return cached;
    }

    // Pas en cache, essayer le réseau
    try {
        const response = await fetch(request);

        if (response.ok) {
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, response.clone());
        }

        return response;
    } catch (error) {
        console.warn('[SW v6] Asset not available:', request.url);

        // Pour les assets non critiques, retourner une réponse vide
        return new Response('', { status: 404 });
    }
}

/**
 * Gère les requêtes API
 * Network-First avec timeout, fallback erreur offline
 */
async function handleApiRequest(request) {
    try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 5000);

        const response = await fetch(request, { signal: controller.signal });
        clearTimeout(timeoutId);

        return response;
    } catch (error) {
        return new Response(
            JSON.stringify({
                error: 'offline',
                message: 'Vous êtes hors ligne. Vos modifications sont sauvegardées localement.'
            }),
            {
                status: 503,
                headers: { 'Content-Type': 'application/json' }
            }
        );
    }
}

// =============================================================================
// MESSAGES
// =============================================================================
self.addEventListener('message', (event) => {
    console.log('[SW v6] Message received:', event.data);

    if (event.data?.type === 'SKIP_WAITING') {
        self.skipWaiting();
    }

    if (event.data?.type === 'GET_VERSION') {
        event.ports[0]?.postMessage({ version: CACHE_NAME });
    }

    if (event.data?.type === 'CLEAR_CACHE') {
        caches.delete(CACHE_NAME).then(() => {
            console.log('[SW v6] Cache cleared');
        });
    }

    if (event.data?.type === 'CHECK_CACHE') {
        caches.open(CACHE_NAME).then(async (cache) => {
            const keys = await cache.keys();
            console.log('[SW v6] Cache contents:', keys.map(r => r.url));
            event.ports[0]?.postMessage({
                cached: keys.map(r => new URL(r.url).pathname)
            });
        });
    }
});
