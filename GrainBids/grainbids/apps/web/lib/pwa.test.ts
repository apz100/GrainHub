import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import manifest from "../app/manifest.ts";

// PWA part 1 (2026-12-22): installability criteria that are testable
// without a real device. Real-device install (Android prompt, iOS
// Add to Home Screen, offline reload) still needs Adam's phone.
const WEB_ROOT = join(import.meta.dirname, "..");

function pngSize(path: string): [number, number] {
  const buf = readFileSync(path);
  assert.equal(buf.subarray(1, 4).toString("ascii"), "PNG");
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
}

test("manifest is installable-shaped", () => {
  const m = manifest();
  assert.equal(m.name?.startsWith("GrainBids"), true);
  assert.equal(m.short_name, "GrainBids");
  assert.equal(m.start_url, "/");
  assert.equal(m.scope, "/");
  assert.equal(m.display, "standalone");
  assert.equal(m.theme_color, "#123524"); // live field green
  assert.equal(m.background_color, "#f4f6f4");
  const sizes = (m.icons ?? []).map((i) => `${i.sizes}:${i.purpose}`);
  assert.ok(sizes.includes("192x192:any"));
  assert.ok(sizes.includes("512x512:any"));
  assert.ok(sizes.includes("512x512:maskable"));
});

test("icon files exist at declared sizes", () => {
  assert.deepEqual(pngSize(join(WEB_ROOT, "public/icons/icon-192.png")), [192, 192]);
  assert.deepEqual(pngSize(join(WEB_ROOT, "public/icons/icon-512.png")), [512, 512]);
  assert.deepEqual(
    pngSize(join(WEB_ROOT, "public/icons/icon-maskable-512.png")),
    [512, 512]
  );
  assert.deepEqual(
    pngSize(join(WEB_ROOT, "public/icons/apple-touch-icon.png")),
    [180, 180]
  );
});

test("service worker: last-good prices labelled, auth never cached", () => {
  const sw = readFileSync(join(WEB_ROOT, "public/sw.js"), "utf8");
  // Public price reads get a labelled last-good fallback (never blank)
  assert.ok(sw.includes("X-GrainBids-Offline-Cache"));
  assert.ok(sw.includes("X-GrainBids-Cached-At"));
  assert.ok(sw.includes("/api/best-bids"));
  // Authenticated requests bypass the worker entirely
  assert.ok(sw.includes('request.headers.has("authorization")'));
  // Account/auth/billing pages are never cached
  for (const prefix of ["/account", "/login", "/signup", "/pricing"]) {
    assert.ok(sw.includes(`"${prefix}"`), prefix);
  }
  // Offline shell precached
  assert.ok(sw.includes('"/offline.html"'));
});

test("offline banner labels stale data as not live", () => {
  const banner = readFileSync(
    join(WEB_ROOT, "app/_components/offline-banner.tsx"),
    "utf8"
  );
  assert.ok(banner.includes("last captured board"));
  assert.ok(banner.includes("not live"));
});

test("install prompt: dismissible, iOS Add-to-Home-Screen guidance", () => {
  const prompt = readFileSync(
    join(WEB_ROOT, "app/_components/install-prompt.tsx"),
    "utf8"
  );
  assert.ok(prompt.includes("Install GrainBids"));
  assert.ok(prompt.includes("Add to Home Screen"));
  assert.ok(prompt.includes("Not now")); // dismissible
  assert.ok(prompt.includes("beforeinstallprompt"));
  assert.ok(prompt.includes("isStandalone")); // hidden once installed
});

test("offline shell never blank and never presents stale as current", () => {
  const offline = readFileSync(join(WEB_ROOT, "public/offline.html"), "utf8");
  assert.ok(offline.includes("You&rsquo;re offline"));
  assert.ok(offline.includes("nothing here is being shown as"));
  assert.ok(offline.includes("/research/daily"));
  const layout = readFileSync(join(WEB_ROOT, "app/layout.tsx"), "utf8");
  assert.ok(layout.includes("appleWebApp"));
  assert.ok(layout.includes('themeColor: "#123524"'));
  assert.ok(layout.includes("apple-touch-icon.png"));
});
