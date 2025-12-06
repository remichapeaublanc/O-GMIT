/**
 * O-GMIT Notes - Service Worker
 * ==============================
 * Stratégie Offline-First avec cache intelligent.
 */

const CACHE_NAME = 'ogmit-notes-v1';
const STATIC_ASSETS = [
    '/',
    '/index.html',
    '/manifest.json',
    '/css/main.css',
    '/js/db.js',
    '/js/sync.js',
    '/js/app.js',
    '/assets/icons/icon-192.png',
    '/assets/icons/icon-512.png',
    'https://unpkg.com/dexie@3.2.4/dist/dexie.min.js'
];

// Installation : mise en cache des assets statiques
self.addEventListener('install', (event) => {
    console.log('[SW] Installing...');

    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => {
                console.log('[SW] Caching static assets');
                return cache.addAll(STATIC_ASSETS);
            })
            .then(() => {
                console.log('[SW] Installation complete');
                return self.skipWaiting();
            })
            .catch((error) => {
                console.error('[SW] Installation failed:', error);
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
                        .filter((name) => name !== CACHE_NAME)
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

// Fetch : stratégie Cache-First pour assets, Network-First pour API
self.addEventListener('fetch', (event) => {
    const url = new URL(event.request.url);

    // API requests : Network-First
    if (url.pathname.startsWith('/api/')) {
        event.respondWith(networkFirst(event.request));
        return;
    }

    // Static assets : Cache-First
    event.respondWith(cacheFirst(event.request));
});

/**
 * Stratégie Cache-First
 * Retourne le cache si disponible, sinon fetch et cache
 */
async function cacheFirst(request) {
    const cached = await caches.match(request);

    if (cached) {
        // Mise à jour en arrière-plan (stale-while-revalidate)
        fetchAndCache(request).catch(() => {});
        return cached;
    }

    return fetchAndCache(request);
}

/**
 * Stratégie Network-First
 * Essaie le réseau d'abord, fallback sur le cache
 */
async function networkFirst(request) {
    try {
        const response = await fetch(request);

        // Cache la réponse si succès
        if (response.ok) {
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, response.clone());
        }

        return response;
    } catch (error) {
        // Fallback sur le cache
        const cached = await caches.match(request);

        if (cached) {
            return cached;
        }

        // Réponse offline pour les requêtes API
        return new Response(
            JSON.stringify({
                error: 'offline',
                message: 'Vous êtes hors ligne. Les modifications seront synchronisées automatiquement.'
            }),
            {
                status: 503,
                headers: { 'Content-Type': 'application/json' }
            }
        );
    }
}

/**
 * Fetch et mise en cache
 */
async function fetchAndCache(request) {
    try {
        const response = await fetch(request);

        if (response.ok) {
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, response.clone());
        }

        return response;
    } catch (error) {
        // Retourner une page offline si disponible
        const offline = await caches.match('/offline.html');
        if (offline) return offline;

        throw error;
    }
}

// Background Sync (si supporté)
self.addEventListener('sync', (event) => {
    console.log('[SW] Background sync:', event.tag);

    if (event.tag === 'sync-notes') {
        event.waitUntil(syncNotes());
    }
});

/**
 * Synchronisation en arrière-plan
 */
async function syncNotes() {
    // Notifier les clients de synchroniser
    const clients = await self.clients.matchAll();

    for (const client of clients) {
        client.postMessage({
            type: 'SYNC_TRIGGERED',
            timestamp: new Date().toISOString()
        });
    }
}

// Push Notifications (pour futures fonctionnalités)
self.addEventListener('push', (event) => {
    console.log('[SW] Push received:', event);

    if (!event.data) return;

    const data = event.data.json();

    event.waitUntil(
        self.registration.showNotification(data.title || 'O-GMIT Notes', {
            body: data.body || 'Nouvelle notification',
            icon: '/assets/icons/icon-192.png',
            badge: '/assets/icons/icon-72.png',
            tag: data.tag || 'default',
            data: data
        })
    );
});

// Clic sur notification
self.addEventListener('notificationclick', (event) => {
    console.log('[SW] Notification clicked:', event);

    event.notification.close();

    event.waitUntil(
        self.clients.matchAll({ type: 'window' })
            .then((clients) => {
                // Focus sur un onglet existant
                for (const client of clients) {
                    if (client.url.includes('/') && 'focus' in client) {
                        return client.focus();
                    }
                }
                // Sinon ouvrir un nouvel onglet
                if (self.clients.openWindow) {
                    return self.clients.openWindow('/');
                }
            })
    );
});

// Messages des clients
self.addEventListener('message', (event) => {
    console.log('[SW] Message received:', event.data);

    if (event.data.type === 'SKIP_WAITING') {
        self.skipWaiting();
    }

    if (event.data.type === 'GET_VERSION') {
        event.ports[0].postMessage({ version: CACHE_NAME });
    }
});
