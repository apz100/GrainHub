import assert from "node:assert/strict";
import { test } from "node:test";

import {
  HOMEPAGE_CACHE_SECONDS,
  buildHomepagePreviewRequests,
} from "./homepage-fetch";

test("homepage batch carries every pool once, with unique keys", () => {
  const requests = buildHomepagePreviewRequests();
  // 5 NA + 3 USD regional + 7 WCB targeted + 2 areas x 3 local + 3 movers.
  assert.equal(requests.length, 24);
  assert.equal(new Set(requests.map((r) => r.key)).size, 24);
  assert.ok(requests.every((r) => r.limit >= 1 && r.limit <= 250));
});

test("regional USD and mover pools keep their widened limits and sorts", () => {
  const requests = buildHomepagePreviewRequests();
  const usdCorn = requests.find((r) => r.key === "usd:Corn");
  assert.equal(usdCorn?.currency, "USD");
  assert.equal(usdCorn?.limit, 200);
  const mover = requests.find((r) => r.key === "mover:Wheat");
  assert.equal(mover?.sort, "basis_change_desc");
  const local = requests.filter((r) => r.key.startsWith("local:"));
  assert.equal(local.length, 6);
  assert.ok(local.every((r) => (r.locations?.length ?? 0) > 0));
});

test("homepage cache window matches the API payload cache", () => {
  assert.equal(HOMEPAGE_CACHE_SECONDS, 900);
});

import { parseHomepageSnapshot } from "./homepage-fetch";

function snapshotPayload(generatedAt: string) {
  const pools: Record<string, unknown[]> = {};
  for (const spec of buildHomepagePreviewRequests()) {
    pools[spec.key] = [{ company_name: "Example Grain", location: "London" }];
  }
  return {
    schema_version: 1,
    kind: "homepage",
    generated_at: generatedAt,
    captured_at_max: "2026-12-23T13:05:00+00:00",
    pools,
  };
}

test("fresh snapshot parses; stale/missing/invalid fall back to API", () => {
  const now = new Date("2026-12-23T15:30:00Z");
  const fresh = parseHomepageSnapshot(
    snapshotPayload("2026-12-23T14:05:00Z"),
    now
  );
  assert.ok(fresh);
  assert.equal(fresh.capturedAtMax, "2026-12-23T13:05:00+00:00");
  // Older than 26h: never served as live.
  assert.equal(
    parseHomepageSnapshot(snapshotPayload("2026-12-22T12:00:00Z"), now),
    null
  );
  assert.equal(parseHomepageSnapshot(null, now), null);
  assert.equal(parseHomepageSnapshot({ pools: {} }, now), null);
  const missingPool = snapshotPayload("2026-12-23T14:05:00Z");
  delete missingPool.pools["na:Corn"];
  assert.equal(parseHomepageSnapshot(missingPool, now), null);
  const emptyCore = snapshotPayload("2026-12-23T14:05:00Z");
  emptyCore.pools["na:Wheat"] = [];
  assert.equal(parseHomepageSnapshot(emptyCore, now), null);
});
