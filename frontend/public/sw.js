/*
 * Service Worker di CiCasa.
 *
 * Strategia:
 *   - la shell dell'applicazione (HTML, JS, CSS, icone) e' precaricata e
 *     servita dalla cache: l'app si apre anche con rete lenta o assente;
 *   - le richieste `/api` NON sono mai messe in cache: i documenti e le
 *     scadenze devono essere sempre quelli reali, mai una copia stantia;
 *   - la navigazione ricade sull'`index.html` in cache quando la rete manca,
 *     cosi' la PWA installata non mostra la pagina di errore di Safari.
 */

const VERSION = 'cicasa-v1'
const SHELL_CACHE = `${VERSION}-shell`
const ASSET_CACHE = `${VERSION}-assets`

const SHELL_FILES = [
  '/',
  '/index.html',
  '/manifest.webmanifest',
  '/icons/icon.svg',
  '/icons/icon-192.png',
  '/icons/apple-touch-icon.png',
]

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(SHELL_CACHE)
      // `reload` evita di precaricare una copia gia' stantia dalla cache HTTP.
      .then((cache) => cache.addAll(SHELL_FILES.map((url) => new Request(url, { cache: 'reload' }))))
      .then(() => self.skipWaiting())
      .catch(() => undefined),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.filter((key) => !key.startsWith(VERSION)).map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return

  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return

  // I dati applicativi passano sempre dalla rete.
  if (url.pathname.startsWith('/api/')) return

  // Navigazione: rete con fallback sulla shell in cache.
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(() => caches.match('/index.html').then((r) => r ?? Response.error())),
    )
    return
  }

  // Asset statici con hash nel nome: cache-first, sono immutabili.
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached
      return fetch(request)
        .then((response) => {
          if (response.ok && response.type === 'basic') {
            const copy = response.clone()
            caches.open(ASSET_CACHE).then((cache) => cache.put(request, copy))
          }
          return response
        })
        .catch(() => cached ?? Response.error())
    }),
  )
})

// Permette all'app di attivare subito una nuova versione dopo un aggiornamento.
self.addEventListener('message', (event) => {
  if (event.data === 'skip-waiting') self.skipWaiting()
})
