import assert from "node:assert/strict";
import { test } from "node:test";

import {
  buildSeries,
  cropYearWeek,
  seasonalAverage,
  seasonalSeries,
  totalSeries,
  type CgcData,
} from "./cgc-stocks-data";

const data: CgcData = {
  source: "test",
  units: "thousand tonnes (kt)",
  latest: "2026-12-06",
  weeks: ["2026-11-22", "2026-11-29", "2026-12-06"],
  regions: ["Bay & Lakes", "Thunder Bay"],
  grains: ["Corn", "Wheat"],
  metrics: ["stocks", "receipts", "exports", "domestic"],
  data: {
    stocks: {
      "Bay & Lakes": { Corn: [10, null, 12], Wheat: [100, 110, 120] },
      "Thunder Bay": { Corn: [1, 2, 3], Wheat: [300, 310, null] },
    },
    receipts: {
      "Bay & Lakes": { Corn: [0, 0, 0], Wheat: [0, 0, 0] },
      "Thunder Bay": { Corn: [0, 0, 0], Wheat: [0, 0, 0] },
    },
    exports: {
      "Bay & Lakes": { Corn: [0, 0, 0], Wheat: [0, 0, 0] },
      "Thunder Bay": { Corn: [0, 0, 0], Wheat: [0, 0, 0] },
    },
    domestic: {
      "Bay & Lakes": { Corn: [0, 0, 0], Wheat: [0, 0, 0] },
      "Thunder Bay": { Corn: [0, 0, 0], Wheat: [0, 0, 0] },
    },
  },
};

test("buildSeries by region sums selected grains, nulls skipped not zeroed", () => {
  const s = buildSeries(data, "stocks", data.regions, data.grains, "region");
  assert.deepEqual(s[0], { name: "Bay & Lakes", values: [110, 110, 132] });
  assert.deepEqual(s[1], { name: "Thunder Bay", values: [301, 312, 3] });
});

test("buildSeries by grain sums selected regions", () => {
  const s = buildSeries(data, "stocks", data.regions, ["Wheat"], "grain");
  assert.deepEqual(s, [{ name: "Wheat", values: [400, 420, 120] }]);
});

test("totalSeries sums the whole selection", () => {
  assert.deepEqual(
    totalSeries(data, "stocks", data.regions, data.grains),
    [411, 422, 135],
  );
});

test("cropYearWeek puts December in the crop year that started in August", () => {
  const { startYear, week } = cropYearWeek("2026-12-06");
  assert.equal(startYear, 2026);
  assert.ok(week >= 18 && week <= 19, `week ${week}`);
  assert.equal(cropYearWeek("2026-07-26").startYear, 2025);
  assert.equal(cropYearWeek("2026-08-09").startYear, 2026);
});

test("seasonalSeries aligns crop years and average skips nulls", () => {
  const years = seasonalSeries(data, "stocks", data.regions, data.grains);
  assert.equal(years.length, 1);
  assert.equal(years[0].label, "2026-27");
  const avg = seasonalAverage([
    { values: [100, null, 300] },
    { values: [200, 50, null] },
  ]);
  assert.deepEqual(avg.slice(0, 3), [150, 50, 300]);
});
