import assert from "node:assert/strict";
import { test } from "node:test";

import {
  barWidth,
  buildComparison,
  filterRows,
  flattenGroups,
  formatPrice,
  groupRows,
} from "./regional-prices-data";

const rows = flattenGroups([
  {
    region: "Iowa",
    currency: "USD",
    rows: [
      { commodity_name: "Corn", price_kind: "regional_average", price: 4.21, unit: "bu", basis: -0.24, delivery_label: "December 2026", quote_date: "2026-12-16", source: "ams_iowa" },
      { commodity_name: "Soybeans", price_kind: "regional_average", price: 12.17, unit: "bu", basis: -0.24, delivery_label: "December 2026", quote_date: "2026-12-16", source: "ams_iowa" },
    ],
  },
  {
    region: "Illinois",
    currency: "USD",
    rows: [
      { commodity_name: "Corn", price_kind: "regional_average", price: 4.35, unit: "bu", basis: -0.1, delivery_label: "December 2026", quote_date: "2026-12-16", source: "ams_illinois" },
      { commodity_name: "Corn", price_kind: "regional_average", price: 4.5, unit: "bu", basis: 0.05, delivery_label: "March 2027", quote_date: "2026-12-16", source: "ams_illinois" },
    ],
  },
  {
    region: "Saskatchewan",
    currency: "CAD",
    rows: [
      { commodity_name: "Corn", price_kind: "regional_average", price: 267, unit: "mt", basis: null, delivery_label: "December 2026", quote_date: "2026-12-15", source: "pdq" },
    ],
  },
  {
    region: "Ontario",
    currency: "CAD",
    rows: [
      { commodity_name: "Corn", price_kind: "trade", price: 6.4, unit: "bu", basis: 1.9, delivery_label: "December 2026", quote_date: "2026-12-16", source: "johnstons_trades" },
    ],
  },
]);

test("flatten keeps region/currency, formats labelled price", () => {
  assert.equal(rows.length, 6);
  assert.equal(rows[0].region, "Iowa");
  assert.equal(formatPrice(rows[0]), "$4.21/bu USD");
  assert.equal(formatPrice(rows[4]), "$267.00/t CAD");
});

test("filters: kind, currency, commodity, search tokens", () => {
  assert.equal(
    filterRows(rows, { query: "", commodities: [], kind: "trade", currency: "all" }).length,
    1
  );
  assert.equal(
    filterRows(rows, { query: "", commodities: ["Corn"], kind: "all", currency: "CAD" }).length,
    2
  );
  assert.equal(
    filterRows(rows, { query: "iowa corn", commodities: [], kind: "all", currency: "all" }).length,
    1
  );
});

test("comparison ranks only inside currency+unit+delivery buckets", () => {
  const comparison = buildComparison(rows, "Corn", "regional_average");
  assert.equal(comparison.delivery, "December 2026");
  assert.equal(comparison.buckets.length, 2);
  const usd = comparison.buckets.find((b) => b.currency === "USD")!;
  assert.deepEqual(usd.entries.map((e) => e.region), ["Illinois", "Iowa"]);
  const cad = comparison.buckets.find((b) => b.currency === "CAD")!;
  assert.equal(cad.unit, "mt");
  assert.equal(cad.entries.length, 1);
  // Trade rows never leak into the averages comparison.
  assert.ok(comparison.buckets.every((b) => b.entries.every((e) => e.region !== "Ontario")));
});

test("grouping alphabetical, bar width bounded", () => {
  const groups = groupRows(rows, "alpha");
  assert.deepEqual(groups.map((g) => g.region), ["Illinois", "Iowa", "Ontario", "Saskatchewan"]);
  assert.equal(barWidth(4.35, 4.21, 4.35), 100);
  assert.ok(barWidth(4.21, 4.21, 4.35) >= 6);
  assert.equal(barWidth(5, 5, 5), 100);
});
