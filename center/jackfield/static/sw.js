// On a paired device: keeps the page itself, so that it opens while the Mac is asleep. The data is kept by app.js.
const NAME = "jackfield-page";
const FILES = ["./", "style.css", "theme.js", "onest-latin.woff2", "onest-cyrillic.woff2", "app.js", "map.js", "pan.js", "i18n.js", "qr.js", "icon.svg", "icon-180.png", "icon-512.png", "app.webmanifest"];
let silent = 0;         // when the Mac last did not answer, so that not every file waits for it

self.addEventListener("install", (e) => { self.skipWaiting(); e.waitUntil(caches.open(NAME).then((c) => c.addAll(FILES))); });
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method === "GET" && url.origin === location.origin && !url.pathname.startsWith("/api/")) e.respondWith(newest(e.request));
});

async function newest(request) {
  const saved = () => caches.match(request, { ignoreSearch: true });
  if (Date.now() - silent < 10000) { const old = await saved(); if (old) return old; }
  try {
    const answer = await fetch(request, { signal: AbortSignal.timeout(4000) });
    if (answer.ok) { const copy = answer.clone(); (await caches.open(NAME)).put(request, copy); return answer; }
    return (await saved()) || answer;       // Tailscale answers for a Jackfield that is not running
  } catch {
    silent = Date.now();
    return (await saved()) || Response.error();
  }
}
