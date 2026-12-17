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
  assert.equal(HOMEPAGE_CACHE_SECONDS, 300);
});
