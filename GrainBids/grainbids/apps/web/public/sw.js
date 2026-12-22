/*
 * GrainBids service worker.
 *
 * Caching rules, in order of importance:
 *  1. Prices are never served stale as if live. Public price API
 *     GETs are network-first; offline they serve the last-good
 *     response (price tables never blank) stamped with
 *     X-GrainBids-Cached-At, and the offline banner tells the reader
 *     they are looking at the last captured board, not live prices.
 *     Every other API request gets an honest 503 JSON offline.
 *  2. Authenticated / account / billing responses are never cached.
 *  3. The daily report and articles pages are stale-while-revalidate:
 *     the cached page carries its own as-of date in the content, so a
 *     reader offline can see exactly how old it is.
 *  4. Hashed static assets are cache-first; navigations are
 *     network-first with the offline page as last resort.
 */

const VERSION = "grainbids-pwa-v3";
const SHELL_CACHE = `${VERSION}-shell`;
const PAGES_CACHE = `${VERSION}-pages`;
const STATIC_CACHE = `${VERSION}-static`;
const PRICES_CACHE = `${VERSION}-prices`;

// Public, unauthenticated price reads safe to serve last-good offline.
const PUBLIC_PRICE_PATHS = [
  "/api/normalized-prices/preview",
  "/api/normalized-prices/preview-grouped",
  "/api/normalized-prices/top-movers",
  "/api/best-bids",
];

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

function isPublicPriceRequest(url) {
  return PUBLIC_PRICE_PATHS.some((path) => url.pathname.startsWith(path));
}

async function networkFirstPrices(request) {
  const cache = await caches.open(PRICES_CACHE);
  try {
    const response = await fetch(request);
    if (response.ok) {
      const stamped = new Response(await response.clone().text(), response);
      stamped.headers.set("X-GrainBids-Cached-At", new Date().toISOString());
      await cache.put(request, stamped);
    }
    return response;
  } catch {
    const cached = await cache.match(request);
    if (cached) {
      const headers = new Headers(cached.headers);
      headers.set("X-GrainBids-Offline-Cache", "1");
      return new Response(await cached.text(), {
        status: cached.status,
        headers,
      });
    }
    return offlineApiResponse();
  }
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

  // API data: public price reads are network-first with a labelled
  // last-good fallback; everything else is network-only with an
  // honest offline JSON. Authenticated requests never reach here.
  if (isApiRequest(url, request)) {
    if (isPublicPriceRequest(url)) {
      event.respondWith(networkFirstPrices(request));
    } else {
      event.respondWith(fetch(request).catch(() => offlineApiResponse()));
    }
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
