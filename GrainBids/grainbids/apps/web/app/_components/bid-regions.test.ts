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
  displayCurrency,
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
    "ADM · Windsor"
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
    "ADM · Windsor"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Port of Prescott", location: "Prescott" })),
    "Wilson Farms Grain · Prescott"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "fmn", location: "Chatham Ethanol" })),
    "Greenfield Global · Chatham Ethanol"
  );
  assert.equal(
    buyerName(row({ company_name: "Richardson International", location: "Port Colborne Transfer" })),
    "London Agricultural Commodities"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Richardson International", location: "Port Colborne Transfer" })),
    "LAC · Port Colborne, ON"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Wanstead", location: "Wanstead Branch" })),
    "Wanstead · Wyoming, ON"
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
    ["Prescott", "Windsor Crusher", "Wanstead Branch"]
  );
});

test("branch/co-op names display as parent company", () => {
  assert.equal(buyerName(row({ company_name: "Embrun Co-op (GLG)", location: "Embrun" })), "Great Lakes Grain");
  assert.equal(buyerName(row({ company_name: "Embrun Co-op", location: "Embrun" })), "Great Lakes Grain");
  assert.equal(buyerName(row({ company_name: "Agris Co-operative", location: "Mitchell" })), "Great Lakes Grain");
  assert.equal(buyerName(row({ company_name: "Thompsons", location: "Blenheim" })), "The Andersons");
  assert.equal(buyerName(row({ company_name: "Hensall Co-op", location: "Hensall" })), "Hensall Co-operative");
  assert.equal(buyerName(row({ company_name: "LAC", location: "London" })), "London Agricultural Commodities");
  // Tight rows shorten to LAC (Adam, 2026-12-28); buyerName stays
  // full for spacious headings/identity.
  assert.equal(
    buyerLocationLabel(row({ company_name: "London Agricultural Commodities", location: "Alliston" })),
    "LAC · Alliston"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "LAC", location: "Alliston" })),
    "LAC · Alliston"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Embrun Co-op (GLG)", location: "Embrun" })),
    "Great Lakes Grain · Embrun"
  );
});

test("location repeating company shown once", () => {
  assert.equal(buyerLocationLabel(row({ company_name: "Wanstead", location: "Wanstead Branch" })), "Wanstead · Wyoming, ON");
  assert.equal(buyerLocationLabel(row({ company_name: "Hensall Co-op", location: "Hensall" })), "Hensall Coop");
  assert.equal(buyerLocationLabel(row({ company_name: "ADM", location: "Windsor Crusher" })), "ADM · Windsor");
  assert.equal(buyerLocationLabel(row({ company_name: "Evergreen FS", location: "Incobrasa" })), "Evergreen FS · Incobrasa");
  assert.equal(buyerLocationLabel(row({ company_name: "Great Lakes Grain", location: "Embrun" })), "Great Lakes Grain · Embrun");
  assert.equal(buyerLocationLabel(row({ company_name: "Snobelen Farms", location: "Snobelen - Brantford" })), "Snobelen Farms · Brantford");
  assert.equal(buyerLocationLabel(row({ company_name: "ALCIVIA", location: "MENOMONIE FEED MILL" })), "ALCIVIA · Menomonie");
});

// Card previews (Adam, 2026-12-27): Cooperative shortens to Coop
// and the town carries its state/province as often as the data
// proves it — board label, resolved geo, or proven mapped label.
test("card labels: Coop shortening + state/province", () => {
  assert.equal(
    buyerLocationLabel(row({ company_name: "Five Star Cooperative", location: "Klemme", state_province: "IA" })),
    "Five Star Coop · Klemme, IA"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Nexus Cooperative", location: "Chapin, IA" })),
    "Nexus Coop · Chapin, IA"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Cooperative Farmers Elevator", location: "Rock Valley", state_province: "Iowa" })),
    "Coop Farmers Elevator · Rock Valley, IA"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "ADM", location: "Windsor Crusher", state_province: "Ontario" })),
    "ADM · Windsor, ON"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "five_star_coop", location: "Shell Rock" })),
    "Five Star Coop · Shell Rock"
  );
  // Full state name in the board label normalizes to the code.
  assert.equal(
    buyerLocationLabel(row({ company_name: "Kokomo Grain", location: "Kokomo, Indiana" })),
    "Kokomo Grain · Kokomo, IN"
  );
  // No proven state -> no invented state; junk geo never prints.
  assert.equal(
    buyerLocationLabel(row({ company_name: "ADM", location: "Windsor", state_province: "XX" })),
    "ADM · Windsor"
  );
  // buyerName stays canonical for identity/directory matching.
  assert.equal(
    buyerName(row({ company_name: "Five Star Cooperative", location: "Klemme" })),
    "Five Star Cooperative"
  );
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
import { basisMoversByCommodity, topBidsByRegion } from "./bid-regions";

test("topBidsByRegion: top 3 per commodity, company-town dedupe, max 2/company", () => {
  const rows: BidRow[] = [
    row({ company_name: "ADM", location: "Windsor Crusher", commodity_name: "Soybeans", cash_price_bu: 17.64, basis: 5.25 }),
    row({ company_name: "ADM", location: "Windsor Crusher", commodity_name: "Soybeans", cash_price_bu: 17.64, basis: 5.25 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Soybeans", cash_price_bu: 17.4, basis: 4.9 }),
    row({ company_name: "Hensall Co-op", location: "Seaforth", commodity_name: "Soybeans", cash_price_bu: 17.2, basis: 4.7 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.65, basis: 2.05 }),
    row({ company_name: "Great Lakes Grain", location: "Embrun", cash_price_bu: 6.5, basis: 1.9 }),
    row({ company_name: "Skyland Grain", location: "Hugoton", currency: "USD", cash_price_bu: 5.26, basis: 0.7 }),
    row({ company_name: "Garden City Coop", location: "Garden City", currency: "USD", cash_price_bu: 5.1, basis: 0.55 }),
    row({ company_name: "Skyland Grain", location: "Satanta", currency: "USD", commodity_name: "Wheat", cash_price_bu: 7.07, basis: 1.2 }),
    row({ company_name: "Garden City Coop", location: "Garden City", currency: "USD", commodity_name: "Wheat", cash_price_bu: 6.9, basis: 1.0 }),
    // Western Corn Belt (Adam's second homepage tile).
    row({ company_name: "Mid Iowa Coop", location: "Jewell", currency: "USD", cash_price_bu: 4.29, basis: -0.15 }),
    row({ company_name: "Nexus", location: "Charles City", currency: "USD", cash_price_bu: 4.35, basis: -0.1 }),
    row({ company_name: "Mid Iowa Coop", location: "Des Moines", currency: "USD", commodity_name: "Soybeans", cash_price_bu: 12.26, basis: -0.15 }),
    row({ company_name: "Nexus", location: "Charles City", currency: "USD", commodity_name: "Soybeans", cash_price_bu: 12.4, basis: -0.05 }),
  ];
  const regions = topBidsByRegion(rows);
  // ONLY Eastern Canada + Western Corn Belt tiles (Adam,
  // 2026-12-16) — Southern Plains rows above never render here.
  assert.deepEqual(regions.map((r) => r.region.label), ["Eastern Canada", "Western Corn Belt"]);
  const east = regions[0];
  assert.deepEqual(east.commodities.map((c) => c.label), ["Corn", "Soybeans"]);
  assert.equal(east.commodities[1].top.length, 3);
  assert.equal(east.commodities[1].top[0].company_name, "ADM");
});

test("basisMoversByCommodity: biggest 3 each for corn, soybeans, wheat", () => {
  const rows: BidRow[] = [
    // Corn: 4 companies move; smallest drops out of the top 3.
    row({ company_name: "Great Lakes Grain", location: "Embrun", cash_price_bu: 6.28, basis: 1.85, basis_change: -0.1 }),
    row({ company_name: "Snobelen Farms", location: "Lucknow", cash_price_bu: 5.99, basis: 1.25, basis_change: 0.1 }),
    row({ company_name: "TGM", location: "Watson", currency: "USD", cash_price_bu: 4.26, basis: -0.18, basis_change: 0.08 }),
    row({ company_name: "Wilson Farms", location: "Vankleek Hill", cash_price_bu: 6.09, basis: 1.35, basis_change: -0.07 }),
    // Source discontinuities over the $1.00 cap never show.
    row({ company_name: "Keller", location: "Keller", currency: "USD", cash_price_bu: 4.39, basis: -5.0, basis_change: -5.0 }),
    // No Company - Town label, no mover.
    row({ company_name: "Hensall Co-op", location: "Hensall", cash_price_bu: 6.03, basis: 1.6, basis_change: 0.5 }),
    // Soybeans: DG Global has 4 rows but counts once; P&H is
    // Parrish & Heimbecker, so its two towns count once too.
    row({ company_name: "DG Global", location: "Talbotville", commodity_name: "Soybeans", cash_price_bu: 16.94, basis: 4.5, basis_change: 0.25 }),
    row({ company_name: "DG Global", location: "Princeton", commodity_name: "Soybeans", cash_price_bu: 16.99, basis: 4.55, basis_change: 0.2 }),
    row({ company_name: "DG Global", location: "Becher", commodity_name: "Soybeans", cash_price_bu: 16.89, basis: 4.45, basis_change: 0.2 }),
    row({ company_name: "Parrish & Heimbecker", location: "Winchester", commodity_name: "Soybeans", cash_price_bu: 15.85, basis: 3.99, basis_change: 0.9 }),
    row({ company_name: "P&H", location: "Trenton", commodity_name: "Soybeans", cash_price_bu: 15.38, basis: 3.52, basis_change: -0.38 }),
    row({ company_name: "Snobelen Farms", location: "Brantford", commodity_name: "Soybeans", cash_price_bu: 15.13, basis: 3.5, basis_change: 0.35 }),
    row({ company_name: "Wilson Farms", location: "Vankleek Hill", commodity_name: "Soybeans", cash_price_bu: 15.37, basis: 3.51, basis_change: -0.15 }),
    // Wheat classes canonicalize into one wheat group.
    row({ company_name: "Snobelen Farms", location: "Lucknow", commodity_name: "HRW Wheat (Old Crop)", cash_price_bu: 7.6, basis: 2.0, basis_change: 0.3 }),
    row({ company_name: "The Andersons", location: "Pain Court", commodity_name: "White Wheat", cash_price_bu: 7.0, basis: 1.4, basis_change: 0.1 }),
    row({ company_name: "The Andersons", location: "Blenheim", commodity_name: "SRW Wheat", cash_price_bu: 7.0, basis: 1.4, basis_change: 0.1 }),
    row({ company_name: "Cargill / Putnam Agricultural Services", location: "Putnam", commodity_name: "Wheat", cash_price_bu: 7.0, basis: 1.4, basis_change: 0.1 }),
    // Other commodities never enter the three groups.
    row({ company_name: "ADM", location: "Windsor", commodity_name: "Canola", cash_price_bu: 14.0, basis: 1.0, basis_change: 0.9 }),
  ];
  const groups = basisMoversByCommodity(rows);
  assert.deepEqual(groups.map((g) => g.label), ["Corn", "Soybeans", "Wheat"]);
  assert.deepEqual(groups.map((g) => g.movers.length), [3, 3, 3]);
  assert.equal(groups.reduce((n, g) => n + g.movers.length, 0), 9);
  // Corn: |change| order, gains before drops on the 0.10 tie.
  assert.deepEqual(
    groups[0].movers.map((r) => r.company_name),
    ["Snobelen Farms", "Great Lakes Grain", "TGM"]
  );
  // Soybeans: one per company (DG Global once, P&H merged).
  assert.deepEqual(
    groups[1].movers.map((r) => r.company_name),
    ["Parrish & Heimbecker", "Snobelen Farms", "DG Global"]
  );
  // Wheat: Andersons towns dedupe to one mover.
  assert.deepEqual(
    groups[2].movers.map((r) => r.company_name),
    ["Snobelen Farms", "Cargill / Putnam Agricultural Services", "The Andersons"]
  );
});

test("topBidsByRegion: province suffix does not duplicate a Company-Town", () => {
  // Live 2026-12-19: Eastern Canada soybeans showed
  // "ADM – Windsor, ON" $18.03 and "ADM – Windsor" $17.96.
  const rows: BidRow[] = [
    row({ company_name: "ADM", location: "Windsor, ON", commodity_name: "Soybeans", cash_price_bu: 18.03, basis: 5.34 }),
    row({ company_name: "ADM", location: "Windsor", commodity_name: "Soybeans", cash_price_bu: 17.96, basis: 5.27 }),
    row({ company_name: "Wanstead", location: "Wyoming", commodity_name: "Soybeans", cash_price_bu: 17.69, basis: 4.9 }),
    row({ company_name: "ADM", location: "Windsor, ON", cash_price_bu: 6.79, basis: 2.19 }),
    row({ company_name: "Wanstead", location: "Wyoming", cash_price_bu: 6.67, basis: 2.05 }),
  ];
  const east = topBidsByRegion(rows).find((r) => r.region.id === "eastern-canada");
  const soy = east?.commodities.find((c) => c.commodity === "soybean");
  assert.deepEqual(
    soy?.top.map((r) => buyerLocationLabel(r)),
    ["ADM · Windsor, ON", "Wanstead · Wyoming"]
  );
});

test("lowercase board company names display proper-case", () => {
  // Live 2026-12-19 basis movers: "cfs · Minnesota Lake",
  // "sunrise · Botkins".
  assert.equal(
    buyerLocationLabel(row({ company_name: "cfs", location: "Minnesota Lake", currency: "USD" })),
    "CFS · Minnesota Lake"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "sunrise", location: "Botkins", currency: "USD" })),
    "Sunrise · Botkins"
  );
  // Names already carrying capitals are untouched.
  assert.equal(buyerName(row({ company_name: "ALCIVIA", location: "Evansville" })), "ALCIVIA");
  assert.equal(buyerName(row({ company_name: "ADM", location: "Windsor" })), "ADM");
});

test("basisMoversByCommodity: empty commodity omitted, never padded", () => {
  const groups = basisMoversByCommodity([
    row({ company_name: "TGM", location: "Watson", currency: "USD", cash_price_bu: 4.26, basis: -0.18, basis_change: 0.08 }),
    row({ company_name: "DG Global", location: "Talbotville", commodity_name: "Soybeans", cash_price_bu: 16.94, basis: 4.5, basis_change: 0 }),
  ]);
  assert.deepEqual(groups.map((g) => g.label), ["Corn"]);
  assert.equal(groups[0].movers.length, 1);
});

import {
  LOCAL_AREAS,
  localAreaBoardLocations,
  filterRowsToLocalArea,
  haversineKm,
} from "./bid-regions";

test("local areas: London 100 km only (Lafayette hidden Dec 28)", () => {
  assert.deepEqual(
    LOCAL_AREAS.map((a) => a.label),
    ["Best bid within 100 km of London, ON"]
  );
  for (const area of LOCAL_AREAS) {
    for (const town of area.towns) {
      assert.ok(
        haversineKm(area.centre, town) <= area.radiusKm,
        `${town.town} must be inside ${area.label}`
      );
      // API locations= splits on commas — a comma in a board name
      // would search a fragment ("%IA%") across the whole board.
      for (const name of town.boardLocations) assert.ok(!name.includes(","));
    }
  }
});

test("local areas: exact-name radius gate, substring traps excluded", () => {
  const [london] = LOCAL_AREAS;
  const rows = [
    row({ location: "Ingredion London" }),
    row({ location: "London, MN" }),
    row({ location: "Chatham Ethanol" }),
    row({ location: "Windsor Crusher" }),
    row({ company_name: "Kokomo Grain", location: "Kokomo Grain - T-L Laf", currency: "USD", commodity_name: "Corn" }),
    row({ company_name: "Kokomo Grain", location: "Kokomo Grain - Adm Fkt", currency: "USD", commodity_name: "Soybeans" }),
    row({ company_name: "kokomo_grain", location: "Kokomo Grain - Kokomo", currency: "USD", commodity_name: "Wheat" }),
    row({ location: "ADM DSM", currency: "USD" }),
    row({ location: "Lafayette, LA", currency: "USD" }),
  ];
  assert.deepEqual(
    filterRowsToLocalArea(rows, london).map((r) => r.location),
    ["Ingredion London"]
  );
  assert.ok(localAreaBoardLocations(london).includes("Hensall HDC"));
  assert.ok(!localAreaBoardLocations(london).includes("ADM DSM"));
});

test("local areas: facility board names display as Company - Town", () => {
  assert.equal(
    buyerLocationLabel(row({ company_name: "Mid Iowa Coop", location: "ADM DSM" })),
    "Mid Iowa Coop · Des Moines, IA"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Mid Iowa Coop", location: "POET IA FALLS" })),
    "Mid Iowa Coop · Iowa Falls, IA"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Mid Iowa Coop", location: "STATE CENTER" })),
    "Mid Iowa Coop · State Center, IA"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Ingredion", location: "Ingredion London" })),
    "Ingredion · London, ON"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Kokomo Grain", location: "Kokomo Grain - T-L Laf" })),
    "Kokomo Grain · Lafayette, IN"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "Kokomo Grain", location: "Kokomo Grain - Adm Fkt" })),
    "Kokomo Grain · Frankfort, IN"
  );
  assert.equal(
    buyerLocationLabel(row({ company_name: "kokomo_grain", location: "Kokomo Grain - Kokomo" })),
    "Kokomo Grain · Kokomo, IN"
  );
});

test("displayCurrency: source wins, country rule fills blanks", () => {
  // Wanstead rows arrive with currency null (live 2026-12-16).
  assert.equal(displayCurrency(row({ company_name: "Wanstead", location: "Wanstead Branch", currency: null })), "CAD");
  assert.equal(displayCurrency(row({ company_name: "ADM", location: "Windsor Crusher", currency: null })), "CAD");
  assert.equal(displayCurrency(row({ company_name: "Heritage Cooperative", location: "Ada", currency: null })), "USD");
  assert.equal(displayCurrency(row({ company_name: "Wanstead", location: "Wyoming", currency: "USD" })), "USD");
  assert.equal(displayCurrency(row({ company_name: "Unknown Co", location: "Nowhere", currency: null })), null);
});

// --- Western Corn Belt tile fix (Adam, 2026-12-16) ---
test("Ag Plus (Indiana) is Eastern Corn Belt, not Western", () => {
  const agPlus = row({
    company_name: "ag_plus",
    location: "Ag Plus - Monroeville",
    commodity_name: "Wheat",
    currency: "USD",
    cash_price_bu: 5.31,
    basis: -0.3,
  });
  assert.equal(regionForRow(agPlus)?.id, "eastern-corn-belt");
  assert.equal(buyerName(agPlus), "Ag Plus");
});

test("coverage-push IA/MN/WI boards map to Western Corn Belt", () => {
  const boards: Array<[string, string]> = [
    ["ag_partners", "Lewiston"],
    ["al_corn", "Claremont"],
    ["allied_cooperative", "Adams"],
    ["elite_octane", "Atlantic"],
    ["country_visions", "Valders"],
    ["gold_eagle", "Goldfield"],
    ["Innovative Ag Services", "Monticello"],
    ["Cooperative Farmers Elevator", "Rock Valley"],
    ["five_star_coop", "Klemme"],
  ];
  for (const [company, location] of boards) {
    const r = row({ company_name: company, location, currency: "USD", cash_price_bu: 4.4, basis: -0.2 });
    assert.equal(regionForRow(r)?.id, "western-corn-belt", company);
    assert.ok(buyerName(r), company);
  }
});

test("WCB tile: corn/soybeans/wheat top 3, Company - Town only", () => {
  // Live rows 2026-12-16: WCB wheat sits below the USD pool
  // cutoff; targeted board fetches surface ALCIVIA + Country
  // Visions. Plant-only Farmers Win labels carry no town.
  const rows: BidRow[] = [
    row({ company_name: "Linn Coop", location: "ADM", currency: "USD", cash_price_bu: 4.4, basis: -0.15 }),
    row({ company_name: "five_star_coop", location: "Klemme", currency: "USD", cash_price_bu: 4.39, basis: -0.3 }),
    row({ company_name: "Nexus Cooperative", location: "Denison, IA", currency: "USD", cash_price_bu: 4.38, basis: -0.45 }),
    row({ company_name: "Mid Iowa Coop", location: "ADM DSM", currency: "USD", commodity_name: "Soybeans", cash_price_bu: 12.21, basis: -0.15 }),
    row({ company_name: "farmers_win_coop", location: "Farmers Win Coop - Viserion", currency: "USD", commodity_name: "Soybeans", cash_price_bu: 12.21, basis: -0.19 }),
    row({ company_name: "Mid Iowa Coop", location: "SHELL ROCK SOY PROC", currency: "USD", commodity_name: "Soybeans", cash_price_bu: 12.16, basis: -0.2 }),
    row({ company_name: "five_star_coop", location: "Shell Rock Soy Processing", currency: "USD", commodity_name: "Soybeans", cash_price_bu: 12.14, basis: -0.2 }),
    row({ company_name: "ALCIVIA", location: "EVANSVILLE", currency: "USD", commodity_name: "Wheat", cash_price_bu: 4.75, basis: -1.0 }),
    row({ company_name: "ALCIVIA", location: "WHITEWATER", currency: "USD", commodity_name: "Wheat", cash_price_bu: 4.75, basis: -1.0 }),
    row({ company_name: "country_visions", location: "Chilton", currency: "USD", commodity_name: "Wheat", cash_price_bu: 4.62, basis: -1.0 }),
    // Eastern oats must not make the Eastern tile taller.
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Oats", cash_price_bu: 5.1, basis: 1.0 }),
    row({ company_name: "Great Lakes Grain", location: "Embrun", commodity_name: "Oats", cash_price_bu: 5.0, basis: 0.9 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.65, basis: 2.05 }),
    row({ company_name: "Great Lakes Grain", location: "Embrun", cash_price_bu: 6.5, basis: 1.9 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Soybeans", cash_price_bu: 17.4, basis: 4.9 }),
    row({ company_name: "Great Lakes Grain", location: "Embrun", commodity_name: "Soybeans", cash_price_bu: 17.2, basis: 4.7 }),
  ];
  const regions = topBidsByRegion(rows);
  const wcb = regions.find((r) => r.region.id === "western-corn-belt");
  assert.ok(wcb);
  assert.deepEqual(wcb.commodities.map((c) => c.label), ["Corn", "Soybeans", "Wheat"]);
  for (const group of wcb.commodities) assert.equal(group.top.length, 3, group.label);
  assert.deepEqual(
    wcb.commodities[2].top.map((r) => buyerLocationLabel(r)),
    ["ALCIVIA · Evansville", "ALCIVIA · Whitewater", "Country Visions Coop · Chilton"]
  );
  // Plant-only label never poses as Company - Town.
  assert.ok(!wcb.commodities[1].top.some((r) => (r.location ?? "").includes("Viserion")));
  const east = regions.find((r) => r.region.id === "eastern-canada");
  assert.ok(east);
  assert.deepEqual(east.commodities.map((c) => c.label), ["Corn", "Soybeans"]);
});

test("London, MN is not Eastern Canada; one corn group per tile", () => {
  const rows: BidRow[] = [
    row({ company_name: "Nexus Cooperative", location: "London, MN", currency: "USD", cash_price_bu: 4.28, basis: -0.55 }),
    row({ company_name: "TGM", location: "Windsor", currency: "USD", cash_price_bu: 4.48, basis: -0.35 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.61, basis: 2.05 }),
    row({ company_name: "Great Lakes Grain", location: "Embrun", cash_price_bu: 6.5, basis: 1.9 }),
    row({ company_name: "Wanstead", location: "Wanstead Branch", commodity_name: "Soybeans", cash_price_bu: 17.4, basis: 4.9 }),
    row({ company_name: "Great Lakes Grain", location: "Embrun", commodity_name: "Soybeans", cash_price_bu: 17.2, basis: 4.7 }),
  ];
  const east = topBidsByRegion(rows).find((r) => r.region.id === "eastern-canada");
  assert.ok(east);
  assert.deepEqual(east.commodities.map((c) => `${c.label} ${c.currency}`), ["Corn CAD", "Soybeans CAD"]);
});

// Aggregate labels are not towns (Adam, 2026-12-21): Snobelen
// "Northern Locations" sat in Eastern Canada wheat top-3 and
// Hensall posts "HC Locations". They must leave homepage top-bid
// eligibility while the same companies' town rows stay.
test("aggregate location labels are not homepage towns", () => {
  for (const location of [
    "Northern Locations",
    "Snobelen - Northern Locations",
    "HC Locations",
    "All Locations",
    "Quebec FOB",
    "Cargill (Beans)",
  ]) {
    assert.equal(hasRealLocation(row({ location })), false, location);
  }
  for (const location of ["Brantford", "Lucknow", "Seaforth", "Windsor Crusher"]) {
    assert.equal(hasRealLocation(row({ location })), true, location);
  }
  const rows = [
    row({ company_name: "Snobelen Farms", location: "Northern Locations", commodity_name: "Wheat", cash_price_bu: 8.27 }),
    row({ company_name: "Snobelen Farms", location: "Brantford", commodity_name: "Wheat", cash_price_bu: 8.1 }),
    row({ company_name: "Hensall Co-operative", location: "HC Locations", commodity_name: "Wheat", cash_price_bu: 8.2 }),
    row({ company_name: "Hensall Co-operative", location: "Seaforth", commodity_name: "Wheat", cash_price_bu: 8.0 }),
  ];
  assert.deepEqual(
    filterHomepageBids(rows).map((r) => r.location),
    ["Brantford", "Seaforth"]
  );
});

// Whiteleather hero defect (2026-12-23): currency-unknown $12.31
// "corn" passed the $14 CAD ceiling by default. Unknown currency
// must clear the stricter ceiling; a labelled CAD row at the same
// price is a different claim and stays.
test("currency-unknown corn above the USD ceiling is excluded", () => {
  const rows: BidRow[] = [
    row({ company_name: "Whiteleather", location: "Minerva", currency: null, cash_price_bu: 12.31, basis: -0.35 }),
    row({ company_name: "ADM", location: "Windsor", currency: "CAD", cash_price_bu: 6.8, basis: 2.17 }),
  ];
  assert.deepEqual(
    filterPlausibleBids(rows).map((r) => r.location),
    ["Windsor"]
  );
});

// Old crop vs new crop (Adam, 2026-12-29): best prices are old
// crop (nearby delivery) or new crop (next harvest — soy Oct/Nov
// vs Nov futures, corn Nov/Dec vs Dec futures), never far
// deferred. Dec 29, 2026: nearby = Dec 2026–Feb 2027, new crop
// = fall 2027.
import { cropClass } from "./bid-regions";

test("cropClass: old nearby, new harvest, far deferred excluded", () => {
  const today = new Date(2026, 11, 29);
  assert.equal(cropClass(row({ delivery_label: "January 2027", futures_month: "Jan 2027" }), today), "old_crop");
  assert.equal(cropClass(row({ commodity_name: "Soybeans", delivery_label: "October 2027", futures_month: "Nov 2027" }), today), "new_crop");
  assert.equal(cropClass(row({ delivery_label: "December 2027", futures_month: "Dec 2027" }), today), "new_crop");
  assert.equal(cropClass(row({ commodity_name: "Soybeans", delivery_label: "October 2027", futures_month: "Jan 2028" }), today), "deferred");
  // The rows that topped the Dec 29, 2026 Ontario email cards.
  assert.equal(cropClass(row({ commodity_name: "Wheat", delivery_label: "August 2028" }), today), "deferred");
  assert.equal(cropClass(row({ delivery_label: "October 2027" }), today), "deferred");
  assert.equal(cropClass(row({ commodity_name: "Soybeans", delivery_label: "March 2027" }), today), "deferred");
  assert.equal(cropClass(row({}), today), "unknown");
});

test("cropClass: nearby rolls on the 1st — Dec out, Jan in", () => {
  // Adam, 2026-12-29: December delivery is replaced by January
  // when January starts.
  const jan1 = new Date(2027, 0, 1);
  assert.equal(cropClass(row({ delivery_label: "December 2026", futures_month: "Dec 2026" }), jan1), "deferred");
  assert.equal(cropClass(row({ delivery_label: "January 2027", futures_month: "Jan 2027" }), jan1), "old_crop");
  assert.equal(cropClass(row({ delivery_label: "March 2027" }), jan1), "old_crop");
  assert.equal(cropClass(row({ delivery_label: "April 2027" }), jan1), "deferred");
  // Still December: December delivery stays nearby.
  const dec31 = new Date(2026, 11, 31);
  assert.equal(cropClass(row({ delivery_label: "December 2026", futures_month: "Dec 2026" }), dec31), "old_crop");
});

test("cropClass: wheat new crop by class, tails, futures must match", () => {
  const today = new Date(2026, 11, 29);
  // Winter wheat (default class): Jun/Jul delivery vs July futures.
  assert.equal(cropClass(row({ commodity_name: "Wheat", delivery_label: "July 2027", futures_month: "Jul 2027" }), today), "new_crop");
  assert.equal(cropClass(row({ commodity_name: "SRW Wheat", delivery_label: "June 2027", futures_month: "Jul 2027" }), today), "new_crop");
  // Winter tail: August delivery vs September futures.
  assert.equal(cropClass(row({ commodity_name: "Wheat", delivery_label: "August 2027", futures_month: "Sep 2027" }), today), "new_crop");
  // Spring wheat: Aug/Sep delivery vs September futures.
  assert.equal(cropClass(row({ commodity_name: "Wheat — HRS", delivery_label: "September 2027", futures_month: "Sep 2027" }), today), "new_crop");
  assert.equal(cropClass(row({ commodity_name: "Wheat — HRS", delivery_label: "August 2027", futures_month: "Sep 2027" }), today), "new_crop");
  assert.equal(cropClass(row({ commodity_name: "Wheat — CPSR", delivery_label: "September 2027", futures_month: "Sep 2027" }), today), "new_crop");
  assert.equal(cropClass(row({ commodity_name: "Wheat — DNS", delivery_label: "August 2027", futures_month: "Sep 2027" }), today), "new_crop");
  assert.equal(cropClass(row({ commodity_name: "Club White Wheat", delivery_label: "July 2027", futures_month: "Jul 2027" }), today), "new_crop");
  // Spring late tail: Sep/Oct delivery vs December futures.
  assert.equal(cropClass(row({ commodity_name: "Wheat — HRS", delivery_label: "September 2027", futures_month: "Dec 2027" }), today), "new_crop");
  assert.equal(cropClass(row({ commodity_name: "Wheat — HRS", delivery_label: "October 2027", futures_month: "Dec 2027" }), today), "new_crop");
  // Futures month must match the delivery tier.
  assert.equal(cropClass(row({ commodity_name: "Wheat", delivery_label: "July 2027", futures_month: "Sep 2027" }), today), "deferred");
  assert.equal(cropClass(row({ commodity_name: "Wheat", delivery_label: "August 2027", futures_month: "Jul 2027" }), today), "deferred");
  assert.equal(cropClass(row({ commodity_name: "Wheat — HRS", delivery_label: "August 2027", futures_month: "Dec 2027" }), today), "deferred");
  // December delivery is never forward new crop for wheat.
  assert.equal(cropClass(row({ commodity_name: "Wheat", delivery_label: "December 2027", futures_month: "Dec 2027" }), today), "deferred");
  // Durum has no futures contract: no new-crop rule.
  assert.equal(cropClass(row({ commodity_name: "Durum Wheat", delivery_label: "September 2027" }), today), "deferred");
});

test("topPerCommodity never picks a far-deferred best", () => {
  const rows: BidRow[] = [
    row({ location: "Far Wheat", commodity_name: "Wheat", cash_price_bu: 8.77, delivery_label: "July 2028" }),
    row({ location: "Near Wheat", commodity_name: "Wheat", cash_price_bu: 7.29, delivery_label: "January 2027" }),
  ];
  const top = topPerCommodity(rows, 3);
  assert.equal(top.length, 1);
  assert.equal(top[0].location, "Near Wheat");
});
