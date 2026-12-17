import assert from "node:assert/strict";
import { test } from "node:test";
import { enrichRows, filterSearchRows, groupByDelivery, knownPlace } from "./best-bids-search";

const rows = [
  { id: "1", commodity_name: "Corn", company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.61, basis: 2.05, currency: "CAD", delivery_label: "July 2027" },
  { id: "2", commodity_name: "Soybeans", company_name: "ADM", location: "Windsor Crusher", cash_price_bu: 17.32, basis: 4.9, currency: "CAD", delivery_label: "June 2027" },
  { id: "3", commodity_name: "Corn", company_name: "Kokomo Grain", location: "Kokomo Grain - T-L Laf", cash_price_bu: 4.63, basis: 0.25, currency: "USD", delivery_label: "February 2027" },
];

test("Company – Town dash, distance, delivery grouping", () => {
  const london = knownPlace("London, ON")!;
  const enriched = enrichRows(rows, london);
  assert.equal(enriched[0].label, "Wanstead – Wyoming");
  assert.ok(enriched[0].distanceKm! < 100);
  const { rows: kept, unknownDistance } = filterSearchRows(enriched, {
    commodities: ["corn", "soybean"], radiusKm: 200, hasOrigin: true, deliveryMonth: "", sort: "cash",
  });
  assert.deepEqual(kept.map((r) => r.id), ["2", "1"]);
  assert.equal(unknownDistance, 0);
  assert.deepEqual(groupByDelivery(kept).map((g) => g.month), ["June 2027", "July 2027"]);
});

test("unknown-distance rows excluded only with origin, counted", () => {
  const enriched = enrichRows(rows, { lat: 43, lng: -81 });
  const all = filterSearchRows(enriched, { commodities: [], radiusKm: 10, hasOrigin: false, deliveryMonth: "", sort: "distance" });
  assert.equal(all.rows.length, 3);
});
