import assert from "node:assert/strict";
import test from "node:test";

import { BIDSPRO, bundleDisplayName, siloDisplayName } from "./bidspro";

test("BidsPro founding prices stay in sync across auth pages", () => {
  assert.equal(BIDSPRO.monthlyCad, "$29.99 CAD");
  assert.equal(BIDSPRO.monthlyUsd, "$19.99 USD");
  assert.equal(BIDSPRO.annualCad, "$249.99 CAD");
  assert.equal(BIDSPRO.foundingTrialDays, 30);
});

test("internal bundle and silo keys get customer-facing names", () => {
  assert.equal(bundleDisplayName("grower"), "BidsPro");
  assert.equal(bundleDisplayName(null), "Free");
  assert.match(siloDisplayName("pro"), /Cash bids/);
  assert.match(siloDisplayName("research"), /Research/);
});
