// Minimal service worker: makes the app installable (and so able to appear in
// Android's share sheet). It deliberately caches nothing, so you always see
// the latest library.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
