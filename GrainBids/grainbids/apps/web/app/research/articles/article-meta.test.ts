import assert from "node:assert/strict";
import { test } from "node:test";

import { articleMeta, latestAsOf, sortByAsOfDesc } from "./article-meta";

test("article metadata mirrors the seven registered releases", () => {
  for (const slug of [
    "wasde",
    "export-sales",
    "crop-progress",
    "commitments-of-traders",
    "export-inspections",
    "drought",
    "barge",
  ]) {
    const meta = articleMeta(slug);
    assert.ok(meta, slug);
    assert.ok(meta.cadence.length > 0);
    assert.ok(meta.datasetHref.startsWith("/research/"));
  }
  assert.equal(articleMeta("nope"), null);
  assert.equal(articleMeta(null), null);
  assert.equal(articleMeta(undefined), null);
});

test("articles sort newest data first, undated last in original order", () => {
  const sorted = sortByAsOfDesc([
    { slug: "a", as_of: "2026-12-01" },
    { slug: "b", as_of: null },
    { slug: "c", as_of: "2026-12-15" },
    { slug: "d", as_of: "not-a-date" },
    { slug: "e", as_of: "2026-12-15" },
  ]);
  assert.deepEqual(
    sorted.map((a) => a.slug),
    ["c", "e", "a", "b", "d"]
  );
});

test("latestAsOf returns the newest dated release or null", () => {
  assert.equal(
    latestAsOf([{ as_of: "2026-11-01" }, { as_of: "2026-12-10" }, {}]),
    "2026-12-10"
  );
  assert.equal(latestAsOf([{}, { as_of: null }]), null);
  assert.equal(latestAsOf([]), null);
});
