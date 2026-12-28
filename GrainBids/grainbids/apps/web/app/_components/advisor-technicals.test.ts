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

test("rising series at range top sells next tranche", () => {
  const s = technicalSignal(series(Array.from({ length: 25 }, (_, i) => 5.5 + i * 0.05)));
  assert.equal(s.state, "sell-next-tranche");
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

import { cropPosition, trancheMath } from "./advisor-technicals";

test("strong run-up sells next tranche only, never all-in, ladder above current", () => {
  const s = technicalSignal(series(Array.from({ length: 65 }, (_, i) => 5 + i * 0.03)));
  assert.equal(s.state, "sell-next-tranche");
  assert.ok(s.plan.sellNowPctOfUnsold > 0 && s.plan.sellNowPctOfUnsold <= 20);
  assert.deepEqual(s.plan.targetLadder.map((r) => r.pctAboveCurrent), [5, 10, 15]);
  assert.ok(s.plan.targetLadder.every((r) => r.pricePerBu > (s.latest ?? 0)));
  assert.ok(s.change60dPct !== null && s.change60dPct >= 8);
});

test("weak market sells nothing now, targets still set above current", () => {
  const s = technicalSignal(series(Array.from({ length: 65 }, (_, i) => 7 - i * 0.03)));
  assert.equal(s.state, "hold-off");
  assert.equal(s.plan.sellNowPctOfUnsold, 0);
  assert.equal(s.plan.action, "hold-set-targets");
  assert.ok(s.plan.targetLadder.every((r) => r.pricePerBu > (s.latest ?? 0)));
});

test("crop position: pct sold, unsold, weighted avg from entered sales", () => {
  const pos = cropPosition(1000, [
    { tonnes: 200, pricePerBu: 6.0 },
    { tonnes: 100, pricePerBu: 6.6 },
  ]);
  assert.ok(pos);
  assert.equal(pos.soldTonnes, 300);
  assert.equal(pos.unsoldTonnes, 700);
  assert.equal(pos.pctSold, 30);
  assert.ok(Math.abs((pos.weightedAvgSoldPerBu ?? 0) - 6.2) < 1e-9);
  assert.equal(cropPosition(0, []), null);
  assert.equal(cropPosition(100, [{ tonnes: 150, pricePerBu: 6 }])?.oversold, true);
});

test("tranche tonnes and blended average if all fill", () => {
  const pos = cropPosition(1000, [{ tonnes: 300, pricePerBu: 6.2 }]);
  assert.ok(pos);
  const math = trancheMath(pos, 6.5, {
    action: "sell-next-tranche", sellNowPctOfUnsold: 20,
    targetLadder: [
      { pctAboveCurrent: 5, pricePerBu: 6.83, tranchePctOfUnsold: 15 },
      { pctAboveCurrent: 10, pricePerBu: 7.15, tranchePctOfUnsold: 15 },
      { pctAboveCurrent: 15, pricePerBu: 7.48, tranchePctOfUnsold: 15 },
    ],
    summary: "",
  });
  assert.deepEqual(math.rows.map((r) => Math.round(r.tonnes)), [140, 105, 105, 105]);
  assert.equal(Math.round(math.remainingTonnesAfterPlan), 245);
  const expected = (300 * 6.2 + 140 * 6.5 + 105 * (6.83 + 7.15 + 7.48)) / 755;
  assert.ok(Math.abs((math.blendedAvgIfAllFillPerBu ?? 0) - expected) < 1e-9);
});
