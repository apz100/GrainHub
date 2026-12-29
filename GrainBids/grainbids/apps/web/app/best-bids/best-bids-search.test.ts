import assert from "node:assert/strict";
import { test } from "node:test";
import { distanceLabel, enrichRows, filterSearchRows, groupByDelivery, knownPlace, originCandidates, placeSuggestions } from "./best-bids-search";

const rows = [
  { id: "1", commodity_name: "Corn", company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.61, basis: 2.05, currency: "CAD", delivery_label: "July 2027" },
  { id: "2", commodity_name: "Soybeans", company_name: "ADM", location: "Windsor Crusher", cash_price_bu: 17.32, basis: 4.9, currency: "CAD", delivery_label: "June 2027" },
  { id: "3", commodity_name: "Corn", company_name: "Kokomo Grain", location: "Kokomo Grain - T-L Laf", cash_price_bu: 4.63, basis: 0.25, currency: "USD", delivery_label: "February 2027" },
];

test("Company – Town dash, distance, delivery grouping", () => {
  const london = knownPlace("London, ON")!;
  const enriched = enrichRows(rows, london);
  assert.equal(enriched[0].label, "Wanstead – Wyoming, ON");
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

test("server coordinates win over hardcoded town map (Ottawa)", () => {
  const ottawaRows = [
    { id: "ng", commodity_name: "Corn", company_name: "North Gower Grains", location: "North Gower", town: "North Gower", latitude: 45.132, longitude: -75.717, cash_price_bu: 6.1, basis: 1.5, currency: "CAD", delivery_label: "December 2026" },
    { id: "br", commodity_name: "Soybeans", company_name: "Brinston", location: "Brinston", town: "Brinston", latitude: 44.83, longitude: -75.32, cash_price_bu: 16.9, basis: 4.5, currency: "CAD", delivery_label: "December 2026" },
  ];
  const enriched = enrichRows(ottawaRows, { lat: 45.421, lng: -75.697 });
  assert.ok(enriched.every((r) => r.distanceKm != null && r.distanceKm <= 100));
  const { rows: kept, unknownDistance } = filterSearchRows(enriched, {
    commodities: [], radiusKm: 100, hasOrigin: true, deliveryMonth: "December 2026", sort: "cash",
  });
  assert.equal(kept.length, 2);
  assert.equal(unknownDistance, 0);
});

test("distance label: exact plain, town-centre fallback labelled", () => {
  const exact = enrichRows([{ ...rows[1], distance_km: 12.4, coordinate_precision: "exact" as const, street_address: "5550 Maplewood Dr Ojibway", city: "Windsor" }], null);
  assert.equal(distanceLabel(exact[0]), "12 km away");
  const fallback = enrichRows([{ ...rows[0], distance_km: 12.4, coordinate_precision: "town_centre" as const }], null);
  assert.equal(distanceLabel(fallback[0]), "~12 km away (town centre)");
});

test("user address: ambiguous town never silently guessed", () => {
  assert.ok(knownPlace("London, ON"));
  // Adam 2026-12-28: Simcoe origin must resolve instantly so the
  // radius search can surface nearby Delhi bids (~12 km).
  assert.equal(knownPlace("Simcoe")?.label, "Simcoe");
  assert.equal(knownPlace("Delhi")?.label, "Delhi");
  assert.equal(knownPlace("London"), null);
  assert.equal(knownPlace("London, KY"), null);
  const choices = originCandidates([
    { lat: "42.985", lon: "-81.245", display_name: "London, Ontario, Canada" },
    { lat: "37.129", lon: "-84.083", display_name: "London, Kentucky, United States" },
    { lat: "42.9851", lon: "-81.2451", display_name: "London, Ontario, Canada" },
  ]);
  assert.equal(choices.length, 2);
  assert.equal(choices[0].label, "London, Ontario, Canada");
});

test("sort by area and by company are separate options (Adam 2026-12-28)", () => {
  const enriched = enrichRows(rows, null);
  const base = { commodities: [], radiusKm: 10, hasOrigin: false, deliveryMonth: "" };
  // Company A–Z: ADM, Kokomo Grain, Wanstead.
  assert.deepEqual(
    filterSearchRows(enriched, { ...base, sort: "company" }).rows.map((r) => r.id),
    ["2", "3", "1"]
  );
  // Area A–Z: Eastern Canada rows first (ADM, Wanstead), then
  // Eastern Corn Belt (Kokomo) — company order does not nest inside.
  assert.deepEqual(
    filterSearchRows(enriched, { ...base, sort: "area" }).rows.map((r) => r.id),
    ["2", "1", "3"]
  );
});

test("confirm dropdown: typing a town offers tappable suggestions (Adam 2026-12-28)", () => {
  assert.equal(placeSuggestions("Sim")[0]?.label, "Simcoe");
  assert.equal(placeSuggestions("del")[0]?.label, "Delhi");
  // Ambiguous town carries its province so the tap is explicit.
  assert.equal(placeSuggestions("Lon")[0]?.label, "London, ON");
  assert.deepEqual(placeSuggestions("S"), []);
  assert.deepEqual(placeSuggestions("zzzz"), []);
  // Geocoder junk filtered: Canada/U.S. + typed-word relevance.
  const junk = originCandidates([
    { lat: "1", lon: "1", display_name: "Baddhasima, Northeast 133rd Avenue, United States" },
    { lat: "2", lon: "2", display_name: "Sim Smith Bridge, Arabia" },
    { lat: "3", lon: "3", display_name: "Simcoe, Ontario, Canada" },
  ], "Simcoe");
  assert.deepEqual(junk.map((c) => c.label), ["Simcoe, Ontario, Canada"]);
  assert.deepEqual(originCandidates([
    { lat: "3", lon: "3", display_name: "Simcoe, Ontario, Canada" },
  ], "Sim"), []); // short query: mapped towns only
  const simcoe = placeSuggestions("Simcoe")[0];
  assert.ok(Math.abs(simcoe.lat - 42.837) < 0.01);
});
