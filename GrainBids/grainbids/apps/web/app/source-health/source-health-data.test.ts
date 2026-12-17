import assert from "node:assert/strict";
import { test } from "node:test";
import {
  countSourceStatuses,
  filterAndSortSources,
  formatParseRate,
  latestFetchAt,
  parseSourceHealthPayload,
  relativeAge,
  safeErrorText,
  safeSourceUrl,
} from "./source-health-data";

const payload = {
  generated_at: "2026-12-17T05:00:00Z",
  sources: [
    {
      source_id: "1",
      name: "Live Board",
      url: "https://user:pass@example.com/bids?token=secret#top",
      status: "live",
      last_fetch_at: "2026-12-17T04:30:00Z",
      parse_success_rate: 0.985,
      consecutive_failures: 0,
      note: "Latest ingestion run completed successfully.",
    },
    {
      source_id: "2",
      name: "Broken Board",
      url: "https://broken.example/bids",
      status: "broken",
      last_fetch_at: "2026-12-16T20:00:00Z",
      parse_success_rate: 0,
      last_error: "403 for https://x.test/?api_key=abc123 Bearer token-value",
      consecutive_failures: 12,
    },
    {
      source_id: "3",
      name: "Mystery Board",
      status: "surprise",
      last_fetch_at: null,
      parse_success_rate: null,
      consecutive_failures: null,
    },
  ],
};

test("payload normalization keeps real fields and strips URL secrets", () => {
  const parsed = parseSourceHealthPayload(payload);
  assert.equal(parsed.generatedAt, "2026-12-17T05:00:00Z");
  assert.equal(parsed.rows[0].url, "https://example.com/bids");
  assert.equal(parsed.rows[0].host, "example.com");
  assert.equal(parsed.rows[2].status, "unknown");
  assert.deepEqual(countSourceStatuses(parsed.rows), {
    live: 1,
    stale: 0,
    broken: 1,
    unknown: 1,
    total: 3,
  });
  assert.equal(latestFetchAt(parsed.rows), "2026-12-17T04:30:00Z");
});

test("attention sort, search, status, and errors-only filters", () => {
  const { rows } = parseSourceHealthPayload(payload);
  assert.deepEqual(
    filterAndSortSources(rows).map((row) => row.name),
    ["Broken Board", "Mystery Board", "Live Board"],
  );
  assert.deepEqual(
    filterAndSortSources(rows, { query: "example live" }).map((row) => row.name),
    ["Live Board"],
  );
  assert.deepEqual(
    filterAndSortSources(rows, { status: "broken", errorsOnly: true }).map(
      (row) => row.name,
    ),
    ["Broken Board"],
  );
  assert.deepEqual(
    filterAndSortSources(rows, { sort: "parse" }).map((row) => row.name),
    ["Broken Board", "Live Board", "Mystery Board"],
  );
});

test("formatting and redaction are honest about missing values", () => {
  assert.equal(formatParseRate(0.985), "98.5%");
  assert.equal(formatParseRate(100), "100%");
  assert.equal(formatParseRate(null), "—");
  assert.equal(relativeAge(null), "never recorded");
  assert.equal(
    relativeAge("2026-12-17T04:00:00Z", new Date("2026-12-17T05:00:00Z")),
    "1 hour ago",
  );
  assert.equal(safeSourceUrl("javascript:alert(1)"), null);
  assert.equal(
    safeErrorText("api_key=abc123 Bearer token-value"),
    "api_key=[redacted] Bearer [redacted]",
  );
});
