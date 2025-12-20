/**
 * O-GMIT Notes - Service Worker
 * ==============================
 * Stratégie Offline-First SIMPLE.
 * 
 * v1.1.0 - FIXES:
 * - Removed aggressive stale-while-revalidate (caused infinite requests)
 * - Simple cache-first without background updates
 * - Clear separation between static assets and API calls
 */

const CACHE_NAME = 'ogmit-notes-v4';  // v4: iOS warnings, export, retry logic
const STATIC_ASSETS = [
    '/',
    '/index.html',
    '/manifest.json',
    '/css/main.css',
    '/js/db.js',
    '/js/sync.js',
    '/js/app.js'
];

// Installation : mise en cache des assets statiques
self.addEventListener('install', (event) => {
    console.log('[SW] Installing v4...');

    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => {
                console.log('[SW] Caching static assets');
                // Cache one by one to handle failures gracefully
                return Promise.allSettled(
                    STATIC_ASSETS.map(url => 
                        cache.add(url).catch(err => {
                            console.warn('[SW] Failed to cache:', url, err.message);
                        })
                    )
                );
            })
            .then(() => {
                console.log('[SW] Installation complete');
                return self.skipWaiting();
            })
    );
});

// Activation : nettoyage des anciens caches
self.addEventListener('activate', (event) => {
    console.log('[SW] Activating...');

    event.waitUntil(
        caches.keys()
            .then((cacheNames) => {
                return Promise.all(
                    cacheNames
                        .filter((name) => name.startsWith('ogmit-notes-') && name !== CACHE_NAME)
                        .map((name) => {
                            console.log('[SW] Deleting old cache:', name);
                            return caches.delete(name);
                        })
                );
            })
            .then(() => {
                console.log('[SW] Activation complete');
                return self.clients.claim();
            })
    );
});

// Fetch : stratégies séparées pour assets et API
self.addEventListener('fetch', (event) => {
    const url = new URL(event.request.url);

    // Skip non-GET requests
    if (event.request.method !== 'GET') {
        return;
    }

    // Skip external URLs (like CDN)
    if (url.origin !== location.origin) {
        return;
    }

    // API requests : Network-First (with short timeout)
    if (url.pathname.startsWith('/api/') || url.pathname === '/health') {
        event.respondWith(networkFirst(event.request));
        return;
    }

    // Static assets : Cache-First SIMPLE (no background update)
    event.respondWith(cacheFirstSimple(event.request));
});

/**
 * Stratégie Cache-First SIMPLE
 * Retourne le cache si disponible, sinon fetch.
 * PAS de mise à jour en arrière-plan pour éviter les requêtes infinies.
 */
async function cacheFirstSimple(request) {
    const cached = await caches.match(request);

    if (cached) {
        return cached;
    }

    // Not in cache, try to fetch
    try {
        const response = await fetch(request);

        // Cache the response if successful
        if (response.ok) {
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, response.clone());
        }

        return response;
    } catch (error) {
        // Return offline page if available
        console.log('[SW] Fetch failed, returning offline fallback');
        return caches.match('/index.html');
    }
}

/**
 * Stratégie Network-First avec timeout court
 * Pour les appels API - essaie le réseau d'abord
 */
async function networkFirst(request) {
    try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 5000);

        const response = await fetch(request, { signal: controller.signal });
        clearTimeout(timeoutId);

        return response;
    } catch (error) {
        // For API calls, return error response instead of cached data
        // (cached API data is usually stale)
        return new Response(
            JSON.stringify({
                error: 'offline',
                message: 'Vous êtes hors ligne.'
            }),
            {
                status: 503,
                headers: { 'Content-Type': 'application/json' }
            }
        );
    }
}

// Messages des clients
self.addEventListener('message', (event) => {
    console.log('[SW] Message received:', event.data);

    if (event.data?.type === 'SKIP_WAITING') {
        self.skipWaiting();
    }

    if (event.data?.type === 'GET_VERSION') {
        event.ports[0]?.postMessage({ version: CACHE_NAME });
    }

    if (event.data?.type === 'CLEAR_CACHE') {
        caches.delete(CACHE_NAME).then(() => {
            console.log('[SW] Cache cleared');
        });
    }
});
