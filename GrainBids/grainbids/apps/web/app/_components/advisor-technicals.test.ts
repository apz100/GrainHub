import assert from "node:assert/strict";
import { test } from "node:test";

import { dailyMedianSeries, technicalSignal, type DailyPoint } from "./advisor-technicals";

function series(values: number[]): DailyPoint[] {
  return values.map((v, i) => ({
    date: `2026-11-${String(i + 1).padStart(2, "0")}`,
    cashPerBu: v, bidCount: 10,
  }));
}

test("daily median never blends currencies", () => {
  const out = dailyMedianSeries([
    { date: "2026-12-01", cash_price_bu: 6.0, currency: "CAD" },
    { date: "2026-12-01", cash_price_bu: 6.4, currency: "CAD" },
    { date: "2026-12-01", cash_price_bu: 4.5, currency: "USD" },
    { date: "2026-12-02", cash_price_bu: null, currency: "CAD" },
  ], "CAD");
  assert.equal(out.length, 1);
  assert.equal(out[0].cashPerBu, 6.2);
  assert.equal(out[0].bidCount, 2);
});

test("thin history gives no signal", () => {
  const s = technicalSignal(series([6, 6.1, 6.2]));
  assert.equal(s.state, "not-enough-history");
});

test("rising series at range top is a sell window", () => {
  const s = technicalSignal(series(Array.from({ length: 25 }, (_, i) => 5.5 + i * 0.05)));
  assert.equal(s.state, "sell-window");
  assert.ok(s.rangePositionPct !== null && s.rangePositionPct >= 80);
  assert.ok(s.maShort !== null && s.maLong !== null && s.maShort > s.maLong);
});

test("falling series at range bottom is hold-off", () => {
  const s = technicalSignal(series(Array.from({ length: 25 }, (_, i) => 7 - i * 0.05)));
  assert.equal(s.state, "hold-off");
});

test("two-day reversal off a high is flagged", () => {
  const values = [...Array.from({ length: 22 }, (_, i) => 5.5 + i * 0.04), 6.6, 6.5, 6.42];
  const s = technicalSignal(series(values));
  assert.equal(s.twoDayReversal, true);
  assert.ok(s.reasons.some((r) => r.includes("Two-day reversal")));
});
