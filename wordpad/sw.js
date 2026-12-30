/* Wordpad's service worker. It keeps a copy of the page and its files on the device, so the
   PWA opens with no connection.

   It never reloads a page and never sends one anywhere. A new version reaches a page that is
   already open only when the person taps the page's own "new version" toast, or opens the
   app afresh. So an update cannot interrupt a drawing.

   FILES is everything the page needs besides itself: keep it in step with FILES in
   .github/workflows/deploy-wordpad.yml (the deploy checks this). */
const CACHE = 'wordpad-3';
const FILES = ['manifest.webmanifest', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png', 'favicon.svg', 'favicon.png', 'CalSans-2.021.woff2', 'CalSansNumerals-draft13c.woff2'];
const HOME = new URL('./', location).pathname; // /wordpad/
const ours = text => text.includes('<title>Wordpad</title>'); // not a sign-in wall or an error page

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(['./', ...FILES])).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith('wordpad-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const q = e.request, u = new URL(q.url);
  // The page's own check for a new version asks with no-store: that goes to the network untouched.
  if (q.method !== 'GET' || u.origin !== location.origin || q.cache === 'no-store') return;
  if (q.mode === 'navigate') { if (u.pathname === HOME || u.pathname === HOME + 'index.html') e.respondWith(page(e)); return; }
  if (u.pathname.startsWith(HOME) && FILES.includes(u.pathname.slice(HOME.length))) e.respondWith(file(e));
});

/* The page: the network's copy when there is one within 3 s, and it is kept for next time.
   With no connection, a slow one, or an answer that is not Wordpad, the kept copy. */
async function page(e) {
  const c = await caches.open(CACHE), had = await c.match('./');
  const net = fetch(e.request).then(async r => {
    const good = r.ok && ours(await r.clone().text());
    if (good) await c.put('./', r.clone());
    return good || !had ? r : had.clone();
  }, x => { if (had) return had.clone(); throw x; });
  e.waitUntil(net.catch(() => {}));
  return had ? Promise.race([net, new Promise(done => setTimeout(done, 3000, had.clone()))]) : net;
}

/* The font, the icons and the manifest: the kept copy at once, refreshed behind it. */
async function file(e) {
  const c = await caches.open(CACHE), key = new URL(e.request.url).pathname, had = await c.match(key);
  const net = fetch(e.request).then(r => { if (r.ok) c.put(key, r.clone()); return r; });
  if (!had) return net;
  e.waitUntil(net.catch(() => {}));
  return had;
}
