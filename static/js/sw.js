// service-worker.js - Para funcionamiento offline básico
const CACHE_NAME = 'sigede-v1';
const urlsToCache = [
    '/',
    '/auth/login/',
    '/static/css/bootstrap.min.css',
    '/static/css/styles.css',
    '/static/js/main.js',
    '/static/img/logo.png',
];

// Install: cachear recursos esenciales
self.addEventListener('install', event => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then(cache => {
                return cache.addAll(urlsToCache);
            })
            .then(() => self.skipWaiting())
    );
});

// Activate: limpiar caches viejos
self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys().then(cacheNames => {
            return Promise.all(
                cacheNames.map(cacheName => {
                    if (cacheName !== CACHE_NAME) {
                        return caches.delete(cacheName);
                    }
                })
            );
        }).then(() => self.clients.claim())
    );
});

// Fetch: servir desde cache primero, luego red
self.addEventListener('fetch', event => {
    event.respondWith(
        caches.match(event.request)
            .then(response => {
                if (response) {
                    // Devolver del cache y actualizar en background
                    fetchAndCache(event.request);
                    return response;
                }
                // Si no está en cache, ir a la red
                return fetchAndCache(event.request);
            })
    );
});

async function fetchAndCache(request) {
    try {
        const response = await fetch(request);
        if (response.status === 200) {
            const clone = response.clone();
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, clone);
        }
        return response;
    } catch (error) {
        // Si falla la red, intentar servir versión offline
        const cachedResponse = await caches.match(request);
        if (cachedResponse) {
            return cachedResponse;
        }
        // Página offline genérica
        return caches.match('/offline.html');
    }
}