// 網路優先：每天更新的活動資料一定先抓最新版；沒網路時才用上次存下的版本。
const CACHE = 'khevent-v36';
const SHELL = ['./', './index.html', './manifest.webmanifest', './data/events.json', './data/events-extra.json', './data/events-sheet.json', './data/events-south.json', './data/festivals.json', './data/times.json', './icons/icon-192.png', './icons/icon-512.png', './icons/sodaysnei.png'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;
  e.respondWith(
    fetch(req).then(res => {
      const copy = res.clone();
      caches.open(CACHE).then(c => c.put(req, copy));
      return res;
    }).catch(() => caches.match(req).then(r => r || caches.match('./index.html')))
  );
});
