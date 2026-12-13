import assert from "node:assert/strict";
import { test } from "node:test";

import { filterPlausibleBids, type BidRow } from "./bid-regions";

function row(partial: Partial<BidRow>): BidRow {
  return { commodity_name: "Corn", currency: "CAD", basis: 1.75, ...partial };
}

// Fresh Ontario corn board, 2026-12-12 (median cash 6.38, median
// basis +1.75) including the Hensall source-board error.
const cornBoard: BidRow[] = [
  row({ location: "Hensall HDC", cash_price_bu: 9.02, basis: 4.58 }),
  row({ location: "Quebec FOB", cash_price_bu: 6.89, basis: 2.45 }),
  row({ location: "North Gower", cash_price_bu: 6.7, basis: 2.05 }),
  row({ location: "Cardinal", cash_price_bu: 6.68, basis: 1.91 }),
  row({ location: "Windsor", cash_price_bu: 6.6, basis: 1.83 }),
  row({ location: "A", cash_price_bu: 6.45, basis: 1.8 }),
  row({ location: "B", cash_price_bu: 6.38, basis: 1.75 }),
  row({ location: "C", cash_price_bu: 6.3, basis: 1.7 }),
  row({ location: "D", cash_price_bu: 6.2, basis: 1.6 }),
  row({ location: "E", cash_price_bu: 6.1, basis: 1.5 }),
];

test("excludes the Hensall $9.02 corn outlier, keeps legitimate tops", () => {
  const kept = filterPlausibleBids(cornBoard);
  assert.equal(kept.some((r) => r.location === "Hensall HDC"), false);
  assert.equal(kept[0].location, "Quebec FOB");
  assert.equal(kept.length, cornBoard.length - 1);
});

test("keeps a legitimate crusher premium (soybeans $17.95 CAD)", () => {
  const soy: BidRow[] = [
    row({ commodity_name: "Soybeans", location: "Windsor Crusher", cash_price_bu: 17.95, basis: 5.31 }),
    row({ commodity_name: "Soybeans", location: "Hamilton", cash_price_bu: 17.79, basis: 5.15 }),
    ...Array.from({ length: 8 }, (_, i) =>
      row({ commodity_name: "Soybeans", location: `S${i}`, cash_price_bu: 17.14 - i * 0.05, basis: 4.5 })
    ),
  ];
  const kept = filterPlausibleBids(soy);
  assert.equal(kept.length, soy.length);
});

test("excludes canola unit error above the USD ceiling, small sample", () => {
  const canola: BidRow[] = [
    row({ commodity_name: "Canola", currency: "USD", location: "Ayr", cash_price_bu: 21.85, basis: -0.64 }),
    row({ commodity_name: "Canola", currency: "USD", location: "Beach", cash_price_bu: 21.73, basis: -0.75 }),
  ];
  assert.equal(filterPlausibleBids(canola).length, 0);
});

test("keeps plausible oats with a small sample", () => {
  const oats: BidRow[] = [
    row({ commodity_name: "Oats", currency: "USD", location: "United States", cash_price_bu: 4.27, basis: 0.6 }),
    row({ commodity_name: "Oats", currency: "USD", location: "Chandler", cash_price_bu: 3.17, basis: -0.5 }),
  ];
  assert.equal(filterPlausibleBids(oats).length, 2);
});

test("subset inherits verdicts from the full pool medians", () => {
  const subset = [cornBoard[0], cornBoard[2]];
  const kept = filterPlausibleBids(subset, cornBoard);
  assert.deepEqual(kept.map((r) => r.location), ["North Gower"]);
});
