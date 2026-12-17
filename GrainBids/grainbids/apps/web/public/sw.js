/*
 * GrainBids service worker.
 *
 * Caching rules, in order of importance:
 *  1. Prices are never served stale as if live. API requests are
 *     network-first with NO cache fallback; offline they get an honest
 *     503 JSON the UI can show as "offline".
 *  2. Authenticated / account / billing responses are never cached.
 *  3. The daily report and articles pages are stale-while-revalidate:
 *     the cached page carries its own as-of date in the content, so a
 *     reader offline can see exactly how old it is.
 *  4. Hashed static assets are cache-first; navigations are
 *     network-first with the offline page as last resort.
 */

const VERSION = "grainbids-pwa-v2";
const SHELL_CACHE = `${VERSION}-shell`;
const PAGES_CACHE = `${VERSION}-pages`;
const STATIC_CACHE = `${VERSION}-static`;

const PRECACHE = [
  "/offline.html",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/icons/apple-touch-icon.png",
];

// Pages whose content is dated in-page and safe to read offline.
const SWR_PAGE_PREFIXES = ["/research/daily", "/research/articles"];

// Never cache anything account-, auth-, or billing-shaped.
const NEVER_CACHE = ["/api/", "/account", "/login", "/signup", "/pricing"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(SHELL_CACHE)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => !key.startsWith(VERSION))
            .map((key) => caches.delete(key))
        )
      )
      .then(() => self.clients.claim())
  );
});

function isApiRequest(url, request) {
  // Same-origin API routes, or the cross-origin GrainBids API host.
  return (
    url.pathname.startsWith("/api/") ||
    url.hostname === "grainhub-api.onrender.com" ||
    url.hostname === "api.grainbids.com"
  );
}

function offlineApiResponse() {
  return new Response(
    JSON.stringify({
      offline: true,
      error: "You are offline. Live prices need a connection — nothing here is being shown as current.",
    }),
    {
      status: 503,
      headers: { "Content-Type": "application/json" },
    }
  );
}

async function staleWhileRevalidate(request, cacheName) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  const network = fetch(request)
    .then((response) => {
      if (response.ok) cache.put(request, response.clone());
      return response;
    })
    .catch(() => null);
  return cached || (await network) || caches.match("/offline.html");
}

async function networkFirstPage(request) {
  const cache = await caches.open(PAGES_CACHE);
  try {
    const response = await fetch(request);
    if (response.ok) cache.put(request, response.clone());
    return response;
  } catch {
    return (await cache.match(request)) || caches.match("/offline.html");
  }
}

async function cacheFirstStatic(request) {
  const cache = await caches.open(STATIC_CACHE);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) cache.put(request, response.clone());
  return response;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  if (request.headers.has("authorization")) return;

  const url = new URL(request.url);

  // API / price data: network only, honest offline JSON, never cached.
  if (isApiRequest(url, request)) {
    event.respondWith(fetch(request).catch(() => offlineApiResponse()));
    return;
  }

  if (url.origin !== self.location.origin) return;

  if (NEVER_CACHE.some((prefix) => url.pathname.startsWith(prefix))) {
    return; // straight to network, no caching
  }

  if (request.mode === "navigate") {
    if (SWR_PAGE_PREFIXES.some((prefix) => url.pathname.startsWith(prefix))) {
      event.respondWith(staleWhileRevalidate(request, PAGES_CACHE));
    } else {
      event.respondWith(networkFirstPage(request));
    }
    return;
  }

  if (
    url.pathname.startsWith("/_next/static/") ||
    url.pathname.startsWith("/icons/") ||
    /\.(?:css|js|woff2?|png|jpg|jpeg|svg|webp|ico)$/.test(url.pathname)
  ) {
    event.respondWith(cacheFirstStatic(request));
  }
});
