import assert from "node:assert/strict";
import { test } from "node:test";

import { buildPlan, totalBushels, type AdvisorInputs, type LiveMarket } from "./advisor-plan";

const inputs: AdvisorInputs = {
  crop: "Corn", acres: 500, yieldBuPerAcre: 180, bushelsOverride: null,
  storageBu: 60000, cashNeeded: 45000, cashNeededBy: "2027-03-01",
  breakevenPerBu: 5.5, targetCashPerBu: 6.25, targetBasisPerBu: 1.9,
  percentSold: 20, risk: "medium",
};
const live: LiveMarket = {
  bestCashPerBu: 6.65, bestCashLabel: "Wanstead · Wyoming", bestBasisPerBu: 2.05,
  medianBasisPerBu: 1.75, basisChangeTop: 0.1, currency: "CAD", asOf: "2026-12-16",
};

test("bushels from acres x yield, override wins", () => {
  assert.equal(totalBushels(inputs), 90000);
  assert.equal(totalBushels({ ...inputs, bushelsOverride: 40000 }), 40000);
  assert.equal(totalBushels({ ...inputs, acres: null }), null);
});

test("sell guidance when over breakeven, target hit, storage short", () => {
  const plan = buildPlan(inputs, live);
  assert.equal(plan.unsoldBushels, 72000);
  assert.equal(plan.storageShortfallBu, 12000);
  assert.equal(plan.guidance, "sell");
  assert.equal(plan.tranches.length, 3);
  assert.equal(plan.tranches.reduce((s, t) => s + t.percent, 0), 100);
});

test("hold guidance under breakeven with storage room", () => {
  const plan = buildPlan(
    { ...inputs, storageBu: 200000, cashNeeded: null, risk: "high" },
    { ...live, bestCashPerBu: 4.9, bestBasisPerBu: 1.2, basisChangeTop: null }
  );
  assert.equal(plan.guidance, "hold");
});

test("no live bid means insufficient-data, never invented", () => {
  const plan = buildPlan(inputs, { ...live, bestCashPerBu: null });
  assert.equal(plan.guidance, "insufficient-data");
  assert.equal(plan.tranches.length, 0);
});
