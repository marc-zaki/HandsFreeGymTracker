// Network first, cache fallback: the app keeps working when gym Wi-Fi drops.
const CACHE = 'hfgt-v1'

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()))
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET' || !e.request.url.startsWith(self.location.origin)) return
  e.respondWith(
    caches.open(CACHE).then(async (cache) => {
      try {
        const res = await fetch(e.request)
        cache.put(e.request, res.clone())
        return res
      } catch {
        return (await cache.match(e.request)) ?? Response.error()
      }
    }),
  )
})
