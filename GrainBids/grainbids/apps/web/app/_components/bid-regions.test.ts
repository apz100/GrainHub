import assert from "node:assert/strict";
import { test } from "node:test";

import { commodityKey, filterPlausibleBids, topPerCommodity, type BidRow } from "./bid-regions";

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

// Adam, 2026-12-12: one commodity never appears twice in a list.
// Board names vary by class/crop year, so dedupe is canonical.
test("topPerCommodity dedupes wheat classes and crop-year variants", () => {
  const rows: BidRow[] = [
    row({ commodity_name: "Soybeans", location: "Windsor Crusher", cash_price_bu: 17.95 }),
    row({ commodity_name: "Wheat — HRS", location: "A", cash_price_bu: 9.34 }),
    row({ commodity_name: "HRW Wheat (New Crop)", location: "B", cash_price_bu: 8.19 }),
    row({ commodity_name: "Wheat", location: "C", cash_price_bu: 7.87 }),
    row({ commodity_name: "Corn", location: "D", cash_price_bu: 6.89 }),
    row({ commodity_name: "White Corn", location: "E", cash_price_bu: 6.5 }),
    row({ commodity_name: "Soybeans", location: "F", cash_price_bu: 17.44 }),
  ];
  const top = topPerCommodity(rows, 6);
  assert.deepEqual(
    top.map((r) => commodityKey(r)),
    ["soybean", "wheat", "corn"]
  );
  assert.equal(top[1].location, "A"); // best wheat row kept
});

test("topPerCommodity dedupes by basis order for example sections", () => {
  const rows: BidRow[] = [
    row({ commodity_name: "Soybeans", location: "Windsor Crusher", cash_price_bu: 17.95, basis: 5.31 }),
    row({ commodity_name: "Corn", location: "Wanstead Branch", cash_price_bu: 6.61, basis: 2.0 }),
    row({ commodity_name: "HRW Wheat", location: "Wanstead Branch", cash_price_bu: 7.72, basis: 1.95 }),
    row({ commodity_name: "SRW Wheat (New Crop)", location: "G", cash_price_bu: 7.4, basis: 1.6 }),
    row({ commodity_name: "Corn", location: "Windsor", cash_price_bu: 6.6, basis: 1.83 }),
  ].sort((a, b) => (b.basis ?? 0) - (a.basis ?? 0));
  const top = topPerCommodity(rows, 6);
  assert.deepEqual(
    top.map((r) => `${commodityKey(r)}@${r.location}`),
    ["soybean@Windsor Crusher", "corn@Wanstead Branch", "wheat@Wanstead Branch"]
  );
});

// --- Region balance + minimum coverage (Adam, 2026-12-13) ---
import {
  BID_REGIONS,
  meetsHomepageCoverage,
  regionForRow,
} from "./bid-regions";

test("regions: Eastern/Western Canada + multi-state U.S. regions", () => {
  assert.deepEqual(
    BID_REGIONS.map((r) => r.label),
    ["Eastern Canada", "Western Canada", "Eastern Corn Belt", "Western Corn Belt",
     "Northern Plains", "Southern Plains", "Southeast & Delta", "Pacific Northwest"]
  );
  for (const r of BID_REGIONS) assert.ok(r.states.length > 0);
});

test("one-price Quebec never meets front-page coverage", () => {
  const quebec = [row({ location: "Quebec FOB", cash_price_bu: 6.89 })];
  assert.equal(meetsHomepageCoverage(quebec), false);
  const three = [
    row({ commodity_name: "Corn", cash_price_bu: 6.7 }),
    row({ commodity_name: "Soybeans", cash_price_bu: 17.4 }),
    row({ commodity_name: "Wheat — HRS", cash_price_bu: 9.34 }),
  ];
  assert.equal(meetsHomepageCoverage(three), true);
  // Wheat classes count once toward the threshold.
  const wheatOnly = [
    row({ commodity_name: "Wheat", cash_price_bu: 7.1 }),
    row({ commodity_name: "Wheat — HRS", cash_price_bu: 9.34 }),
    row({ commodity_name: "Corn", cash_price_bu: 6.7 }),
  ];
  assert.equal(meetsHomepageCoverage(wheatOnly), false);
});

test("ADM Windsor rows are Eastern Canada, not Eastern Corn Belt", () => {
  const windsor = row({
    company_name: "ADM",
    location: "Windsor Crusher",
    commodity_name: "Soybeans",
    cash_price_bu: 17.95,
  });
  assert.equal(regionForRow(windsor)?.id, "eastern-canada");
});

// --- Homepage sections fix (Adam, 2026-12-15) ---
import {
  buyerLocationLabel,
  buyerName,
  hasRealLocation,
  filterHomepageBids,
  isNorthGowerRow,
  monthYearLabel,
} from "./bid-regions";

test("North Gower excluded from homepage pools only", () => {
  const rows = [
    row({ company_name: "North Gower Grains", location: "North Gower", cash_price_bu: 6.7 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.65 }),
    row({ location: "North Gower", cash_price_bu: 9.34, commodity_name: "Wheat — HRS" }),
  ];
  assert.equal(isNorthGowerRow(rows[0]), true);
  assert.deepEqual(filterHomepageBids(rows).map((r) => r.location), ["Wanstead Branch"]);
});

test("Quebec FOB average excluded from homepage pools", () => {
  const rows = [
    row({ location: "Quebec FOB", cash_price_bu: 6.89, basis: 2.45 }),
    row({ company_name: "Quebec Average", location: "Quebec", cash_price_bu: 6.8 }),
    row({ location: "Quebec", cash_price_bu: 6.75 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.65 }),
    row({ company_name: "ADM", location: "Windsor Crusher", commodity_name: "Soybeans", cash_price_bu: 17.64 }),
  ];
  assert.deepEqual(
    filterHomepageBids(rows).map((r) => r.location),
    ["Wanstead Branch", "Windsor Crusher"]
  );
});

test("adapter names never show as buyer", () => {
  assert.equal(
    buyerLocationLabel(row({ company_name: "fmn", location: "Windsor Crusher" })),
    "ADM · Windsor Crusher"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "FS Grain", location: "United States" })),
    "FS Grain"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Evergreen FS", location: "Incobrasa" })),
    "Evergreen FS · Incobrasa"
  );
});

test("monthYearLabel normalizes without inventing years", () => {
  assert.equal(monthYearLabel("December 2026"), "December 2026");
  assert.equal(monthYearLabel("Dec 2026"), "December 2026");
  assert.equal(monthYearLabel("2027-03"), "March 2027");
  assert.equal(monthYearLabel("July"), "July");
  assert.equal(monthYearLabel(null), null);
});

test("facility names are not shown as companies", () => {
  assert.equal(
    buyerLocationLabel(row({ company_name: "ADM", location: "Windsor Crusher" })),
    "ADM · Windsor Crusher"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Port of Prescott", location: "Prescott" })),
    "Prescott"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "fmn", location: "Chatham Ethanol" })),
    "Greenfield Global · Chatham Ethanol"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Wanstead", location: "Wanstead Branch" })),
    "Wanstead"
  );
});

test("rows with no actual company excluded from homepage pools", () => {
  const rows = [
    row({ company_name: "Port of Prescott", location: "Prescott", cash_price_bu: 6.9 }),
    row({ company_name: "fmn", location: "Kent FOB", cash_price_bu: 6.8 }),
    row({ location: "Cardinal", cash_price_bu: 6.68 }),
    row({ company_name: "fmn", location: "Windsor Crusher", commodity_name: "Soybeans", cash_price_bu: 17.64 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.65 }),
  ];
  assert.deepEqual(
    filterHomepageBids(rows).map((r) => r.location),
    ["Windsor Crusher", "Wanstead Branch"]
  );
});

test("branch/co-op names display as parent company", () => {
  assert.equal(buyerName(row({ company_name: "Embrun Co-op (GLG)", location: "Embrun" })), "Great Lakes Grain");
  assert.equal(buyerName(row({ company_name: "Embrun Co-op", location: "Embrun" })), "Great Lakes Grain");
  assert.equal(buyerName(row({ company_name: "Agris Co-operative", location: "Mitchell" })), "Great Lakes Grain");
  assert.equal(buyerName(row({ company_name: "Thompsons", location: "Blenheim" })), "The Andersons");
  assert.equal(buyerName(row({ company_name: "Hensall Co-op", location: "Hensall" })), "Hensall Co-operative");
  assert.equal(buyerName(row({ company_name: "LAC", location: "London" })), "London Agricultural Commodities");
  assert.equal(
    buyerLocationLabel(row({ company_name: "Embrun Co-op (GLG)", location: "Embrun" })),
    "Great Lakes Grain · Embrun"
  );
});

test("location repeating company shown once", () => {
  assert.equal(buyerLocationLabel(row({ company_name: "Wanstead", location: "Wanstead Branch" })), "Wanstead");
  assert.equal(buyerLocationLabel(row({ company_name: "Hensall Co-op", location: "Hensall" })), "Hensall Co-operative");
  assert.equal(buyerLocationLabel(row({ company_name: "ADM", location: "Windsor Crusher" })), "ADM · Windsor Crusher");
  assert.equal(buyerLocationLabel(row({ company_name: "Evergreen FS", location: "Incobrasa" })), "Evergreen FS · Incobrasa");
  assert.equal(buyerLocationLabel(row({ company_name: "Great Lakes Grain", location: "Embrun" })), "Great Lakes Grain · Embrun");
});

test("generic-location rows excluded from homepage pools", () => {
  const rows = [
    row({ company_name: "FS Grain", location: "United States", cash_price_bu: 4.7, currency: "USD" }),
    row({ company_name: "James Valley Grain", location: "United States", cash_price_bu: 7.07, currency: "USD" }),
    row({ company_name: "Kokomo Grain", location: "Kokomo", cash_price_bu: 4.55, currency: "USD" }),
    row({ company_name: "Wanstead", location: "", cash_price_bu: 6.65 }),
  ];
  assert.equal(hasRealLocation(rows[0]), false);
  assert.deepEqual(filterHomepageBids(rows).map((r) => r.company_name), ["Kokomo Grain"]);
});


// --- Snapshot/regional redesign (Adam, 2026-12-16) ---
import { basisMovers, topBidsByRegion } from "./bid-regions";

test("topBidsByRegion: top 3 per commodity, company-town dedupe, max 2/company", () => {
  const rows: BidRow[] = [
    row({ company_name: "ADM", location: "Windsor Crusher", commodity_name: "Soybeans", cash_price_bu: 17.64, basis: 5.25 }),
    row({ company_name: "ADM", location: "Windsor Crusher", commodity_name: "Soybeans", cash_price_bu: 17.64, basis: 5.25 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Soybeans", cash_price_bu: 17.4, basis: 4.9 }),
    row({ company_name: "Hensall Co-op", location: "Hensall", commodity_name: "Soybeans", cash_price_bu: 17.2, basis: 4.7 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.65, basis: 2.05 }),
    row({ company_name: "Great Lakes Grain", location: "Embrun", cash_price_bu: 6.5, basis: 1.9 }),
    row({ company_name: "Skyland Grain", location: "Hugoton", currency: "USD", cash_price_bu: 5.26, basis: 0.7 }),
    row({ company_name: "Garden City Coop", location: "Garden City", currency: "USD", cash_price_bu: 5.1, basis: 0.55 }),
    row({ company_name: "Skyland Grain", location: "Satanta", currency: "USD", commodity_name: "Wheat", cash_price_bu: 7.07, basis: 1.2 }),
    row({ company_name: "Garden City Coop", location: "Garden City", currency: "USD", commodity_name: "Wheat", cash_price_bu: 6.9, basis: 1.0 }),
  ];
  const regions = topBidsByRegion(rows);
  assert.deepEqual(regions.map((r) => r.region.label), ["Eastern Canada", "Southern Plains"]);
  const east = regions[0];
  assert.deepEqual(east.commodities.map((c) => c.label), ["Corn", "Soybeans"]);
  assert.equal(east.commodities[1].top.length, 3);
  assert.equal(east.commodities[1].top[0].company_name, "ADM");
});

test("basisMovers: one per company, max 2 per commodity", () => {
  const rows: BidRow[] = [
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Soybeans", basis_change: 0.5 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Soybeans", basis_change: 0.45 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Soybeans", basis_change: 0.4 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Soybeans", basis_change: 0.35 }),
    row({ company_name: "ADM", location: "Windsor Crusher", commodity_name: "Soybeans", basis_change: 0.3 }),
    row({ company_name: "Hensall Co-op", location: "Hensall", commodity_name: "Soybeans", basis_change: 0.28 }),
    row({ company_name: "Great Lakes Grain", location: "Embrun", cash_price_bu: 6.5, basis_change: -0.2 }),
  ];
  const movers = basisMovers(rows);
  assert.equal(movers.filter((r) => r.company_name === "Wanstead").length, 1);
  assert.equal(movers.filter((r) => r.commodity_name === "Soybeans").length, 2);
  assert.equal(movers.length, 3);
});
