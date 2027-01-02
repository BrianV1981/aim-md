const CACHE_NAME = "aim-md-pwa-v0.5.0";
const SHELL_ASSETS = [
  "/",
  "/index.html",
  "/manifest.webmanifest",
  "/icon.svg",
  "/fonts/inter-latin-wght-normal.woff2",
  "/fonts/jetbrains-mono-latin-wght-normal.woff2",
];

function isCacheableResponse(res) {
  return Boolean(
    res &&
      res.ok &&
      res.status === 200 &&
      (res.type === "basic" || res.type === "default")
  );
}

async function safeCachePut(req, res) {
  if (!isCacheableResponse(res)) return;
  try {
    const clone = res.clone();
    const cache = await caches.open(CACHE_NAME);
    await cache.put(req, clone);
  } catch {
    // Never fail fetch responses if Cache Storage rejects or is out of quota
  }
}

async function evictNoteFromCache(notesPathname, targetPath) {
  if (!targetPath) return;
  try {
    const cache = await caches.open(CACHE_NAME);
    const keys = await cache.keys();
    await Promise.all(
      keys
        .filter((cachedReq) => {
          try {
            const u = new URL(cachedReq.url);
            return u.pathname === notesPathname && u.searchParams.get("path") === targetPath;
          } catch {
            return false;
          }
        })
        .map((cachedReq) => cache.delete(cachedReq))
    );
  } catch {
    // Ignore cache eviction errors
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(SHELL_ASSETS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);

  if (url.pathname.startsWith("/ws/")) return;

  // Evict stale cached GET note responses when a note is deleted via DELETE /api/vaults/:id/notes?path=...
  if (req.method === "DELETE" && /^\/api\/vaults\/[^/]+\/notes$/.test(url.pathname)) {
    const deletedPath = url.searchParams.get("path");
    event.respondWith(
      fetch(req).then(async (res) => {
        if (res && res.ok && deletedPath) {
          await evictNoteFromCache(url.pathname, deletedPath);
        }
        return res;
      })
    );
    return;
  }

  if (req.method !== "GET") return;

  // Never intercept or cache byte-range requests or binary media streams (HTTP 206 Partial Content crashes Cache.put)
  if (req.headers.get("range") || url.pathname.includes("/media/raw")) {
    return;
  }

  // Network-first for HTML navigation so upgrades to v0.4.x are never trapped on stale shells
  const isNavigation =
    req.mode === "navigate" || url.pathname === "/" || url.pathname === "/index.html";
  if (isNavigation) {
    event.respondWith(
      fetch(req)
        .then(async (res) => {
          await safeCachePut(req, res);
          return res;
        })
        .catch(async () => {
          const exact = await caches.match(req);
          if (exact) return exact;
          const indexFallback = await caches.match("/index.html");
          if (indexFallback) return indexFallback;
          return caches.match("/");
        })
    );
    return;
  }

  // Network-first for JSON /api/* endpoints; cache ONLY clean HTTP 200 responses (never 206 or 4xx/5xx)
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(
      fetch(req)
        .then(async (res) => {
          await safeCachePut(req, res);
          return res;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // Stale-while-revalidate for static PWA bundle & self-hosted font assets
  event.respondWith(
    caches.match(req).then((cached) => {
      const networkFetch = fetch(req)
        .then(async (res) => {
          await safeCachePut(req, res);
          return res;
        })
        .catch(() => cached);
      return cached || networkFetch;
    })
  );
});
