import assert from "node:assert/strict";
import { test } from "node:test";
import {
  aggregateCompanies,
  directoryFacets,
  filterCompanies,
} from "./companies-directory";
import type { BidRow } from "../_components/bid-regions";

const rows: BidRow[] = [
  { id: "1", commodity_name: "Corn", company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.61, basis: 2.05, currency: "CAD", delivery_label: "July 2027", captured_at: "2026-12-16T15:00:00Z" },
  { id: "2", commodity_name: "Soybeans", company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 17.32, basis: 4.9, currency: "CAD", delivery_label: "June 2027", captured_at: "2026-12-16T15:00:00Z" },
  { id: "3", commodity_name: "Soybeans", company_name: "ADM", location: "Windsor Crusher", cash_price_bu: 17.55, basis: 5.19, currency: "CAD", delivery_label: "June 2027" },
  { id: "4", commodity_name: "Corn", company_name: "Kokomo Grain", location: "Kokomo Grain - T-L Laf", cash_price_bu: 4.63, basis: 0.25, currency: "USD", delivery_label: "February 2027" },
  { id: "5", commodity_name: "Wheat", company_name: "Kokomo Grain", location: "Kokomo Grain - Kokomo", cash_price_bu: 5.18, basis: -0.45, currency: "USD", delivery_label: "February 2027" },
  // Duplicate of row 4 (same id) must not double-count.
  { id: "4", commodity_name: "Corn", company_name: "Kokomo Grain", location: "Kokomo Grain - T-L Laf", cash_price_bu: 4.63, basis: 0.25, currency: "USD", delivery_label: "February 2027" },
  // Facility-only row has no buyer and never becomes a company.
  { id: "6", commodity_name: "Corn", company_name: "Port of Prescott", location: "Port of Prescott", cash_price_bu: 6.4, basis: 1.8, currency: "CAD" },
];

test("aggregation: parent companies, towns, counts, dedupe", () => {
  const companies = aggregateCompanies(rows);
  assert.deepEqual(companies.map((c) => c.name), ["ADM", "Kokomo Grain", "Wanstead"]);

  const wanstead = companies.find((c) => c.name === "Wanstead")!;
  assert.deepEqual(wanstead.towns, ["Wyoming, ON"]);
  assert.equal(wanstead.locationCount, 1);
  assert.equal(wanstead.bidCount, 2);
  assert.deepEqual(wanstead.commodityLabels, ["Corn", "Soybeans"]);
  assert.deepEqual(wanstead.countries, ["Canada"]);
  assert.equal(wanstead.latestCaptured, "2026-12-16T15:00:00Z");

  const kokomo = companies.find((c) => c.name === "Kokomo Grain")!;
  assert.equal(kokomo.bidCount, 2);
  assert.deepEqual(kokomo.towns, ["Kokomo, IN", "Lafayette, IN"]);
  assert.deepEqual(kokomo.countries, ["United States"]);

  const adm = companies.find((c) => c.name === "ADM")!;
  assert.deepEqual(adm.towns, ["Windsor"]);
  assert.deepEqual(adm.regions.map((r) => r.label), ["Eastern Canada"]);
});

test("best bids: Company – Town dash, per grain + currency, never blended", () => {
  const companies = aggregateCompanies(rows);
  const wanstead = companies.find((c) => c.name === "Wanstead")!;
  assert.deepEqual(
    wanstead.bestBids.map((b) => [b.label, b.commodityLabel, b.cash, b.currency]),
    [
      ["Wanstead – Wyoming, ON", "Corn", 6.61, "CAD"],
      ["Wanstead – Wyoming, ON", "Soybeans", 17.32, "CAD"],
    ]
  );
  const kokomo = companies.find((c) => c.name === "Kokomo Grain")!;
  assert.ok(kokomo.bestBids.every((b) => b.currency === "USD"));
  assert.equal(kokomo.bestBids[0].delivery, "February 2027");
});

test("filters: search town/company, country, region, grain, sort", () => {
  const companies = aggregateCompanies(rows);
  const base = { query: "", country: "", regionId: "", commodities: [] as string[], sort: "name" as const };

  assert.deepEqual(
    filterCompanies(companies, { ...base, query: "wyoming" }).map((c) => c.name),
    ["Wanstead"]
  );
  assert.deepEqual(
    filterCompanies(companies, { ...base, query: "kokomo wheat" }).map((c) => c.name),
    ["Kokomo Grain"]
  );
  assert.deepEqual(
    filterCompanies(companies, { ...base, country: "Canada" }).map((c) => c.name),
    ["ADM", "Wanstead"]
  );
  assert.deepEqual(
    filterCompanies(companies, { ...base, regionId: "eastern-canada" }).map((c) => c.name),
    ["ADM", "Wanstead"]
  );
  assert.deepEqual(
    filterCompanies(companies, { ...base, commodities: ["wheat"] }).map((c) => c.name),
    ["Kokomo Grain"]
  );
  assert.deepEqual(
    filterCompanies(companies, { ...base, sort: "locations" }).map((c) => c.name),
    ["Kokomo Grain", "ADM", "Wanstead"]
  );
  assert.deepEqual(filterCompanies(companies, { ...base, query: "nowhere" }), []);
});

test("facets: only what is on the board, with counts, alphabetical regions", () => {
  const facets = directoryFacets(aggregateCompanies(rows));
  assert.deepEqual(facets.countries, [
    { name: "Canada", count: 2 },
    { name: "United States", count: 1 },
  ]);
  assert.deepEqual(
    facets.commodities.map((c) => [c.label, c.count]),
    [
      ["Corn", 2],
      ["Soybeans", 2],
      ["Wheat", 1],
    ]
  );
  const labels = facets.regions.map((r) => r.label);
  assert.deepEqual(labels, [...labels].sort((a, b) => a.localeCompare(b)));
  assert.ok(labels.includes("Eastern Canada"));
});
