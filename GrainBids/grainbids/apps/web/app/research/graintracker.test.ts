import assert from "node:assert/strict";
import { test } from "node:test";
import {
  basisRowsForCompany,
  calibrateLineup,
  capacityShares,
  commodityEvidenceLabel,
  estimateDraughtTonnes,
  railReceiptScopeLabel,
} from "./graintracker";

test("capacity shares require a complete same-unit operating denominator", () => {
  const rows = capacityShares([
    { company: "A", port: "Thunder Bay", capacity: 300, unit: "metric_tonnes", status: "operating", sourceLabel: "fixture", sourceUrl: "https://example.com/a" },
    { company: "B", port: "Thunder Bay", capacity: 100, unit: "metric_tonnes", status: "operating", sourceLabel: "fixture", sourceUrl: "https://example.com/b" },
    { company: "Closed", port: "Thunder Bay", capacity: 900, unit: "metric_tonnes", status: "closed", sourceLabel: "fixture", sourceUrl: null },
    { company: "C", port: "Toledo", capacity: 10, unit: "bushels", status: "operating", sourceLabel: "fixture", sourceUrl: null },
    { company: "D", port: "Toledo", capacity: null, unit: null, status: "operating", sourceLabel: "missing", sourceUrl: null },
  ]);
  assert.equal(rows[0].sharePercent, 75);
  assert.equal(rows[1].sharePercent, 25);
  assert.equal(rows[2].sharePercent, null);
  assert.equal(rows[3].sharePercent, null);
});

test("draught tonnes use TPC or hull dimensions with an uncertainty range", () => {
  const published = estimateDraughtTonnes({ draughtChangeM: 2, tonnesPerCm: 50 });
  assert.equal(published.direction, "loading");
  assert.equal(published.tonnes, 10_000);
  assert.ok(published.lowTonnes < published.tonnes);
  assert.ok(published.highTonnes > published.tonnes);

  const hull = estimateDraughtTonnes({
    draughtChangeM: -1,
    lengthM: 225,
    beamM: 24,
    maxCargoTonnes: 4_000,
  });
  assert.equal(hull.direction, "discharging");
  assert.equal(hull.tonnes, 4_000);
  assert.equal(hull.method, "hull_dimensions_estimate");

  assert.equal(estimateDraughtTonnes({ draughtChangeM: 0.05, tonnesPerCm: 50 }).direction, "no_signal");
  assert.equal(estimateDraughtTonnes({ draughtChangeM: 1 }).method, "insufficient_data");
});

test("commodity and rail labels do not overstate granularity", () => {
  assert.match(commodityEvidenceLabel("allocated_mix_estimate"), /estimate/);
  assert.equal(
    railReceiptScopeLabel({
      label: "Thunder Bay receipts",
      valueKt: 197,
      geography: "region",
      period: "week ended Dec 6",
      sourceLabel: "CGC",
      sourceUrl: "https://example.com",
      limitation: "regional",
    }),
    "region total — not a company or terminal receipt",
  );
});

test("basis attaches only to exact company bid rows", () => {
  const rows = [
    { company_name: "Parrish & Heimbecker", basis: 1.2 },
    { company_name: "P&H", basis: 1.1 },
    { company_name: "Richardson", basis: 2 },
    { company_name: "Quebec FOB", basis: 3 },
    { company_name: "Bunge Canada", basis: null },
  ];
  assert.equal(basisRowsForCompany("P&H", rows).length, 2);
  assert.equal(basisRowsForCompany("Bunge", rows).length, 0);
  assert.equal(basisRowsForCompany("Superior Elevator", rows).length, 0);
});

test("calibration separates shipments, receipts and stock change", () => {
  const summary = calibrateLineup([
    { lineupKt: 100, actualShipmentsKt: 120, receiptsKt: 80, stockChangeKt: -40 },
    { lineupKt: 150, actualShipmentsKt: 130, receiptsKt: 90, stockChangeKt: -40 },
  ]);
  assert.equal(summary.observations, 2);
  assert.equal(summary.status, "insufficient_sample");
  assert.equal(summary.biasKt, 0);
  assert.equal(summary.meanAbsoluteErrorKt, 20);
  assert.equal(summary.meanReceiptsKt, 85);
  assert.match(summary.label, /Exploratory/);
  assert.equal(calibrateLineup([]).observations, 0);
});
