import assert from "node:assert/strict";
import { test } from "node:test";

import type { BidRow } from "../_components/bid-regions";
import {
  basisLevels,
  boardStats,
  companyBoardRows,
  commoditySnapshots,
  deliveryMonthBoard,
  eligibleMarketRows,
  marketLabel,
  regionalBoards,
  sortRegionalBoards,
} from "./market-board";

const rows: BidRow[] = [
  { id: "1", commodity_name: "Corn", company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.61, basis: 2.05, currency: "CAD", delivery_label: "July 2027", captured_at: "2026-12-16T15:00:00Z" },
  { id: "2", commodity_name: "Corn", company_name: "Great Lakes Grain", location: "Embrun", cash_price_bu: 6.4, basis: 1.8, currency: "CAD", delivery_label: "December 2026", captured_at: "2026-12-16T15:00:00Z" },
  { id: "3", commodity_name: "Corn", company_name: "Kokomo Grain", location: "Kokomo Grain - T-L Laf", cash_price_bu: 4.63, basis: 0.25, currency: "USD", delivery_label: "December 2026", captured_at: "2026-12-16T14:00:00Z" },
  { id: "4", commodity_name: "Soybeans", company_name: "ADM", location: "Windsor Crusher", cash_price_bu: 17.55, basis: 5.19, currency: "CAD", delivery_label: "December 2026", captured_at: "2026-12-16T15:00:00Z" },
  { id: "5", commodity_name: "Soybeans", company_name: "Mid Iowa Coop", location: "ADM DSM", cash_price_bu: 12.21, basis: -0.15, currency: "USD", delivery_label: "January 2027", captured_at: "2026-12-16T14:00:00Z" },
  // Duplicate of row 1 arriving via a second pool — deduped.
  { id: "1", commodity_name: "Corn", company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.61, basis: 2.05, currency: "CAD", delivery_label: "July 2027" },
  // Facility/average rows never pose as company bids.
  { id: "6", commodity_name: "Corn", company_name: "Quebec FOB", location: "Quebec FOB", cash_price_bu: 6.9, basis: 2.3, currency: "CAD", delivery_label: "December 2026" },
  { id: "7", commodity_name: "Corn", company_name: "FS Grain", location: "United States", cash_price_bu: 4.7, basis: 0.1, currency: "USD", delivery_label: "December 2026" },
];

test("eligible rows: Company – Town only, deduped, averages out", () => {
  const eligible = eligibleMarketRows(rows);
  assert.deepEqual(eligible.map((r) => r.id), ["1", "2", "3", "4", "5"]);
  assert.equal(marketLabel(eligible[0]), "Wanstead – Wyoming, ON");
  assert.equal(marketLabel(eligible[3]), "ADM – Windsor");
});

test("commodity snapshots keep CAD and USD separate", () => {
  const snapshots = commoditySnapshots(eligibleMarketRows(rows));
  const corn = snapshots.find((s) => s.key === "corn")!;
  assert.equal(corn.cad?.top.id, "1");
  assert.equal(corn.cad?.count, 2);
  assert.equal(corn.usd?.top.id, "3");
  const soy = snapshots.find((s) => s.key === "soybean")!;
  assert.equal(soy.cad?.top.id, "4");
  assert.equal(soy.usd?.top.id, "5");
  // No wheat/oats/canola/barley rows — omitted, never padded.
  assert.equal(snapshots.length, 2);
});

test("board stats count companies, points, regions, latest capture", () => {
  const stats = boardStats(eligibleMarketRows(rows));
  assert.equal(stats.bids, 5);
  assert.equal(stats.companies, 5);
  assert.equal(stats.deliveryPoints, 5);
  assert.ok(stats.regions >= 2);
  assert.equal(stats.latestCapture, "2026-12-16T15:00:00.000Z");
});

test("regional boards: own-currency top bids, thin groups omitted", () => {
  const boards = regionalBoards(eligibleMarketRows(rows));
  const eastern = boards.find((b) => b.region.id === "eastern-canada")!;
  const corn = eastern.groups.find((g) => g.key === "corn")!;
  assert.equal(corn.currency, "CAD");
  assert.deepEqual(corn.top.map((r) => r.id), ["1", "2"]);
  // One soybean bid in Eastern Canada — no lone-row group.
  assert.equal(eastern.groups.find((g) => g.key === "soybean"), undefined);
});

test("delivery months sort chronologically with per-month tops", () => {
  const board = deliveryMonthBoard(eligibleMarketRows(rows));
  assert.deepEqual(board.map((b) => b.month), ["December 2026", "January 2027", "July 2027"]);
  const december = board[0];
  assert.equal(december.count, 3);
  // December corn: 1 CAD vs 1 USD — CAD pool wins the tie, ranked
  // within one currency only.
  assert.equal(december.tops.find((t) => t.key === "corn")?.row.id, "2");
});

test("sort by area orders region cards A–Z, default order untouched", () => {
  const boards = regionalBoards(eligibleMarketRows(rows));
  const labels = boards.map((b) => b.region.label);
  assert.deepEqual(
    sortRegionalBoards(boards, "area").map((b) => b.region.label),
    [...labels].sort((a, b) => a.localeCompare(b))
  );
  assert.deepEqual(sortRegionalBoards(boards, "top"), boards);
  assert.deepEqual(sortRegionalBoards(boards, "company"), boards);
});

test("sort by company flattens regional tops A–Z, no area grouping", () => {
  const boards = regionalBoards(eligibleMarketRows(rows));
  const flat = companyBoardRows(boards);
  const labels = flat.map((entry) => marketLabel(entry.row));
  assert.deepEqual(labels, [...labels].sort((a, b) => a.localeCompare(b)));
  // Every regional top row appears exactly once, with its area kept
  // as a row label only.
  const total = boards.reduce(
    (n, b) => n + b.groups.reduce((m, g) => m + g.top.length, 0),
    0
  );
  assert.equal(flat.length, total);
  assert.ok(flat.every((entry) => entry.regionLabel && entry.commodityLabel));
});

test("basis levels: median of >=3 real bids per region, thin omitted", () => {
  const extra: BidRow[] = [
    { id: "8", commodity_name: "Corn", company_name: "Great Lakes Grain", location: "Embrun", cash_price_bu: 6.3, basis: 1.6, currency: "CAD" },
    { id: "9", commodity_name: "Corn", company_name: "Wanstead", location: "Wanstead Branch", cash_price_bu: 6.5, basis: 1.9, currency: "CAD" },
  ];
  const levels = basisLevels(eligibleMarketRows([...rows, ...extra]));
  const eastern = levels.find((l) => l.region.id === "eastern-canada")!;
  const corn = eastern.levels.find((l) => l.key === "corn")!;
  assert.equal(eastern.currency, "CAD");
  assert.ok(corn.count >= 3);
  assert.ok(corn.medianBasis > 1.5 && corn.medianBasis < 2.1);
  // Soybeans: one CAD basis row in region — no level from a lone bid.
  assert.equal(eastern.levels.find((l) => l.key === "soybean"), undefined);
});
