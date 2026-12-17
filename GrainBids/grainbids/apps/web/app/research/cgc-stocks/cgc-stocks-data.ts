// Pure helpers for the CGC stocks interactive page. Data shape is produced
// by scripts/build-cgc-stocks-data.py from the CGC Grain Statistics Weekly
// archive (crop years 2013-14 to 2026-27): values are thousand tonnes (kt),
// null where a region/grain was not published that week. Never interpolated.

export type CgcMetric = "stocks" | "receipts" | "exports" | "domestic";

export interface CgcData {
  source: string;
  units: string;
  latest: string;
  weeks: string[]; // week-ending dates, ascending
  regions: string[];
  grains: string[];
  metrics: CgcMetric[];
  // data[metric][region][grain] = per-week kt values aligned to weeks[]
  data: Record<CgcMetric, Record<string, Record<string, (number | null)[]>>>;
}

export interface Series {
  name: string;
  values: (number | null)[];
}

export const METRIC_LABELS: Record<CgcMetric, string> = {
  stocks: "Stocks in store",
  receipts: "Receipts",
  exports: "Exports",
  domestic: "Domestic shipments",
};

function sumCells(cells: (number | null)[][]): (number | null)[] {
  const len = cells[0]?.length ?? 0;
  const out: (number | null)[] = new Array(len).fill(null);
  for (let i = 0; i < len; i++) {
    let total: number | null = null;
    for (const cell of cells) {
      const v = cell[i];
      if (v != null) total = (total ?? 0) + v;
    }
    out[i] = total == null ? null : Math.round(total * 10) / 10;
  }
  return out;
}

/**
 * Build chart series for the selected regions/grains. groupBy "region"
 * gives one series per selected region (grains summed); "grain" gives one
 * series per selected grain (regions summed).
 */
export function buildSeries(
  data: CgcData,
  metric: CgcMetric,
  regions: string[],
  grains: string[],
  groupBy: "region" | "grain",
): Series[] {
  const grid = data.data[metric];
  if (groupBy === "region") {
    return regions.map((region) => ({
      name: region,
      values: sumCells(grains.map((g) => grid[region]?.[g] ?? [])),
    }));
  }
  return grains.map((grain) => ({
    name: grain,
    values: sumCells(regions.map((r) => grid[r]?.[grain] ?? [])),
  }));
}

/** Total across every selected region/grain, per week. */
export function totalSeries(
  data: CgcData,
  metric: CgcMetric,
  regions: string[],
  grains: string[],
): (number | null)[] {
  const grid = data.data[metric];
  return sumCells(
    regions.flatMap((r) => grains.map((g) => grid[r]?.[g] ?? [])),
  );
}

/** Last index at or before `end` with a non-null value, or -1. */
export function lastValueIndex(
  values: (number | null)[],
  end = values.length - 1,
): number {
  for (let i = Math.min(end, values.length - 1); i >= 0; i--) {
    if (values[i] != null) return i;
  }
  return -1;
}

/**
 * CGC crop year runs Aug 1–Jul 31; grain week 1 ends in the first full
 * week of August. Returns the crop-year start year and 1-based week.
 */
export function cropYearWeek(dateStr: string): { startYear: number; week: number } {
  const d = new Date(`${dateStr}T00:00:00Z`);
  const startYear = d.getUTCMonth() >= 7 ? d.getUTCFullYear() : d.getUTCFullYear() - 1;
  const start = Date.UTC(startYear, 7, 1);
  const week = Math.floor((d.getTime() - start) / (7 * 24 * 3600 * 1000)) + 1;
  return { startYear, week: Math.min(week, 53) };
}

export function cropYearLabel(startYear: number): string {
  return `${startYear}-${String(startYear + 1).slice(2)}`;
}

/**
 * Seasonal overlay: one 53-slot array per crop year for the selected
 * total, so the current crop year can be read against prior years at the
 * same grain week.
 */
export function seasonalSeries(
  data: CgcData,
  metric: CgcMetric,
  regions: string[],
  grains: string[],
): { startYear: number; label: string; values: (number | null)[] }[] {
  const totals = totalSeries(data, metric, regions, grains);
  const byYear = new Map<number, (number | null)[]>();
  data.weeks.forEach((w, i) => {
    const { startYear, week } = cropYearWeek(w);
    if (!byYear.has(startYear)) byYear.set(startYear, new Array(53).fill(null));
    byYear.get(startYear)![week - 1] = totals[i];
  });
  return [...byYear.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([startYear, values]) => ({
      startYear,
      label: cropYearLabel(startYear),
      values,
    }));
}

/** Mean of the given seasonal years at each grain week (nulls skipped). */
export function seasonalAverage(
  years: { values: (number | null)[] }[],
): (number | null)[] {
  return Array.from({ length: 53 }, (_, w) => {
    const vals = years
      .map((y) => y.values[w])
      .filter((v): v is number => v != null);
    if (!vals.length) return null;
    return Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 10) / 10;
  });
}

export function fmtKt(v: number | null | undefined): string {
  if (v == null) return "—";
  if (Math.abs(v) >= 1000) return `${(v / 1000).toFixed(2)} Mt`;
  return `${Math.round(v)} kt`;
}

export function fmtDelta(v: number | null | undefined): string {
  if (v == null) return "—";
  const sign = v > 0 ? "+" : v < 0 ? "−" : "";
  return `${sign}${fmtKt(Math.abs(v))}`;
}
