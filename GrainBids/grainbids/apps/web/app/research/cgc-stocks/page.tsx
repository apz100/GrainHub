"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  METRIC_LABELS,
  buildSeries,
  cropYearLabel,
  cropYearWeek,
  fmtDelta,
  fmtKt,
  lastValueIndex,
  seasonalAverage,
  seasonalSeries,
  totalSeries,
  type CgcData,
  type CgcMetric,
  type Series,
} from "./cgc-stocks-data";

// Interactive CGC terminal stocks: official weekly stocks in store (plus
// receipts / exports / domestic shipments) by region and grain, crop years
// 2013-14 to 2026-27. Dataset is a static extract of the CGC Grain
// Statistics Weekly archive (scripts/build-cgc-stocks-data.py) served from
// /data/cgc-stocks.json; values are thousand tonnes, gaps are unpublished
// weeks and are never interpolated.

const PALETTE = [
  "#1d5c33", "#c79a00", "#2563eb", "#b45309",
  "#7c3aed", "#0f766e", "#be123c", "#4a5568",
];

const RANGES: { label: string; weeks: number | null }[] = [
  { label: "13 weeks", weeks: 13 },
  { label: "26 weeks", weeks: 26 },
  { label: "52 weeks", weeks: 52 },
  { label: "3 years", weeks: 156 },
  { label: "5 years", weeks: 260 },
  { label: "Since 2013", weeks: null },
];

const DEFAULT_REGIONS = ["Bay & Lakes", "St. Lawrence", "Thunder Bay"];

function fmtDate(iso: string): string {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-CA", {
    month: "short", day: "numeric", year: "numeric", timeZone: "UTC",
  });
}

function Chip({
  active, onClick, children, color,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
  color?: string;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={
        active
          ? "rounded-full bg-field-800 px-3 py-1.5 text-sm font-semibold text-cream"
          : "rounded-full border border-field-900/15 bg-cream/80 px-3 py-1.5 text-sm text-field-900/70 hover:border-field-900/40"
      }
    >
      {color && (
        <span
          className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full align-middle"
          style={{ background: active ? "#f5c518" : color }}
        />
      )}
      {children}
    </button>
  );
}

interface ChartLine {
  name: string;
  color: string;
  values: (number | null)[];
  width?: number;
  dash?: string;
  opacity?: number;
}

function LineChart({
  lines, labels, hover, setHover, height = 320,
}: {
  lines: ChartLine[];
  labels: string[];
  hover: number | null;
  setHover: (i: number | null) => void;
  height?: number;
}) {
  const ref = useRef<SVGSVGElement>(null);
  const W = 960;
  const H = height;
  const pad = { l: 56, r: 16, t: 14, b: 30 };
  const n = labels.length;
  const max = Math.max(
    1,
    ...lines.flatMap((l) => l.values.filter((v): v is number => v != null)),
  );
  const yMax = max * 1.08;
  const x = (i: number) => pad.l + (n <= 1 ? 0 : (i / (n - 1)) * (W - pad.l - pad.r));
  const y = (v: number) => pad.t + (1 - v / yMax) * (H - pad.t - pad.b);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => yMax * f);
  const labelEvery = Math.max(1, Math.ceil(n / 8));

  const path = (values: (number | null)[]) => {
    let d = "";
    let pen = false;
    values.forEach((v, i) => {
      if (v == null) { pen = false; return; }
      d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)} `;
      pen = true;
    });
    return d;
  };

  const onMove = (e: React.MouseEvent) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect || n === 0) return;
    const px = ((e.clientX - rect.left) / rect.width) * W;
    const i = Math.round(((px - pad.l) / (W - pad.l - pad.r)) * (n - 1));
    setHover(Math.max(0, Math.min(n - 1, i)));
  };

  return (
    <div className="relative">
      <svg
        ref={ref}
        viewBox={`0 0 ${W} ${H}`}
        className="w-full touch-none"
        role="img"
        aria-label="Line chart of weekly grain stocks"
        onMouseMove={onMove}
        onMouseLeave={() => setHover(null)}
        onTouchMove={(e) => {
          const t = e.touches[0];
          if (t) onMove(t as unknown as React.MouseEvent);
        }}
        onTouchEnd={() => setHover(null)}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="rgba(18,53,36,0.08)" />
            <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" fontSize="12" fill="rgba(18,53,36,0.5)">
              {t >= 1000 ? `${(t / 1000).toFixed(1)}Mt` : `${Math.round(t)}kt`}
            </text>
          </g>
        ))}
        {labels.map((lab, i) =>
          i % labelEvery === 0 || i === n - 1 ? (
            <text key={i} x={x(i)} y={H - 8} textAnchor="middle" fontSize="12" fill="rgba(18,53,36,0.5)">
              {lab}
            </text>
          ) : null,
        )}
        {lines.map((l) => (
          <path
            key={l.name}
            d={path(l.values)}
            fill="none"
            stroke={l.color}
            strokeWidth={l.width ?? 2.2}
            strokeDasharray={l.dash}
            opacity={l.opacity ?? 1}
            strokeLinejoin="round"
          />
        ))}
        {hover != null && hover < n && (
          <g>
            <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={H - pad.b} stroke="rgba(18,53,36,0.35)" strokeDasharray="3 3" />
            {lines.map((l) =>
              l.values[hover] != null ? (
                <circle key={l.name} cx={x(hover)} cy={y(l.values[hover]!)} r="4" fill={l.color} stroke="#fff" strokeWidth="1.5" />
              ) : null,
            )}
          </g>
        )}
      </svg>
      {hover != null && hover < n && (
        <div
          className="pointer-events-none absolute top-2 z-10 min-w-44 rounded-lg border border-field-900/10 bg-cream/95 p-3 text-sm shadow-card"
          style={{ left: `${Math.min(72, Math.max(2, (hover / Math.max(1, n - 1)) * 100 - 8))}%` }}
        >
          <p className="font-semibold">{labels[hover]}</p>
          <ul className="mt-1 space-y-0.5">
            {lines.map((l) => (
              <li key={l.name} className="flex items-center justify-between gap-4">
                <span>
                  <span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full" style={{ background: l.color }} />
                  {l.name}
                </span>
                <span className="font-medium">{fmtKt(l.values[hover])}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export default function CgcStocksPage() {
  const [data, setData] = useState<CgcData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [metric, setMetric] = useState<CgcMetric>("stocks");
  const [groupBy, setGroupBy] = useState<"region" | "grain">("region");
  const [regions, setRegions] = useState<string[]>(DEFAULT_REGIONS);
  const [grains, setGrains] = useState<string[] | null>(null); // null = all
  const [range, setRange] = useState<number | null>(52);
  const [hover, setHover] = useState<number | null>(null);
  const [seasonHover, setSeasonHover] = useState<number | null>(null);
  const [archiveYear, setArchiveYear] = useState<number | null>(null);

  useEffect(() => {
    fetch("/data/cgc-stocks.json")
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d: CgcData) => setData(d))
      .catch((e) => setError(String(e)));
  }, []);

  const selGrains = useMemo(
    () => (data ? grains ?? data.grains : []),
    [data, grains],
  );

  const view = useMemo(() => {
    if (!data) return null;
    const total = data.weeks.length;
    const start = range == null ? 0 : Math.max(0, total - range);
    const weeks = data.weeks.slice(start);
    const series: Series[] = buildSeries(data, metric, regions, selGrains, groupBy)
      .map((s) => ({ name: s.name, values: s.values.slice(start) }));
    const totalsAll = totalSeries(data, metric, regions, selGrains);
    return { start, weeks, series, totalsAll };
  }, [data, metric, regions, selGrains, groupBy, range]);

  const seasonal = useMemo(() => {
    if (!data) return null;
    const years = seasonalSeries(data, metric, regions, selGrains);
    const current = years[years.length - 1];
    const prior = years.slice(-6, -1);
    return { years, current, prior, avg: seasonalAverage(prior) };
  }, [data, metric, regions, selGrains]);

  if (error) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
        <h1 className="font-serif text-3xl">CGC Grain Stocks</h1>
        <p className="mt-3 text-sm text-field-900/65">
          The stocks dataset could not be loaded ({error}). Nothing is shown
          rather than showing stale or invented numbers.
        </p>
      </main>
    );
  }
  if (!data || !view || !seasonal) {
    return (
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
        <h1 className="font-serif text-3xl">CGC Grain Stocks</h1>
        <p className="mt-3 text-sm text-field-900/65">Loading weekly stocks back to 2013…</p>
      </main>
    );
  }

  const latestIdx = lastValueIndex(view.totalsAll);
  const latestWeek = data.weeks[latestIdx];
  const latestTotal = view.totalsAll[latestIdx];
  const prevTotal = latestIdx > 0 ? view.totalsAll[latestIdx - 1] : null;
  const yearAgoIdx = lastValueIndex(view.totalsAll, latestIdx - 52);
  const yearAgoTotal = yearAgoIdx >= 0 ? view.totalsAll[yearAgoIdx] : null;
  const { week: latestGrainWeek } = cropYearWeek(latestWeek);
  const fiveYearAvg = seasonal.avg[latestGrainWeek - 1];
  const rangeValues = view.series.flatMap((s) =>
    s.values.filter((v): v is number => v != null),
  );
  const toggle = (
    list: string[], set: (v: string[]) => void, value: string,
  ) => {
    const next = list.includes(value)
      ? list.filter((v) => v !== value)
      : [...list, value].sort((a, b) => a.localeCompare(b));
    if (next.length) set(next);
  };

  const lines: ChartLine[] = view.series.map((s, i) => ({
    name: s.name,
    color: PALETTE[i % PALETTE.length],
    values: s.values,
  }));

  const seasonLines: ChartLine[] = [
    ...seasonal.prior.map((y) => ({
      name: y.label, color: "#9db3a4", values: y.values, width: 1.2, opacity: 0.65,
    })),
    { name: "Prior 5-yr avg", color: "#4a5568", values: seasonal.avg, width: 1.8, dash: "6 4" },
    { name: seasonal.current.label, color: "#1d5c33", values: seasonal.current.values, width: 2.8 },
  ];

  // Latest-week breakdown heatmap (all regions/grains, selection highlighted)
  const grid = data.data[metric];
  const cellMax = Math.max(
    1,
    ...data.regions.flatMap((r) =>
      data.grains.map((g) => grid[r][g][latestIdx] ?? 0),
    ),
  );

  const archiveYears = seasonal.years.map((y) => y.startYear).reverse();
  const shownArchiveYear = archiveYear ?? archiveYears[0];
  const archiveRows = data.weeks
    .map((w, i) => ({ w, i, ...cropYearWeek(w) }))
    .filter((r) => r.startYear === shownArchiveYear)
    .reverse();
  const archiveSeries = buildSeries(data, metric, regions, selGrains, groupBy);

  const downloadCsv = () => {
    const header = ["week_ending", ...archiveSeries.map((s) => s.name), "selected_total_kt"];
    const rows = data.weeks.map((w, i) => [
      w,
      ...archiveSeries.map((s) => s.values[i] ?? ""),
      view.totalsAll[i] ?? "",
    ]);
    const csv = [header, ...rows].map((r) => r.join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `cgc-${metric}-${groupBy}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const stats: { label: string; value: string; sub: string }[] = [
    {
      label: `${METRIC_LABELS[metric]} — selected`,
      value: fmtKt(latestTotal),
      sub: `Week ended ${fmtDate(latestWeek)}`,
    },
    {
      label: "Week over week",
      value: fmtDelta(
        latestTotal != null && prevTotal != null ? latestTotal - prevTotal : null,
      ),
      sub: prevTotal != null ? `from ${fmtKt(prevTotal)}` : "no prior week",
    },
    {
      label: "Vs a year ago",
      value: fmtDelta(
        latestTotal != null && yearAgoTotal != null ? latestTotal - yearAgoTotal : null,
      ),
      sub: yearAgoTotal != null ? `${fmtKt(yearAgoTotal)} a year ago` : "no year-ago week",
    },
    {
      label: "Vs prior 5-yr avg",
      value: fmtDelta(
        latestTotal != null && fiveYearAvg != null ? latestTotal - fiveYearAvg : null,
      ),
      sub: fiveYearAvg != null
        ? `${fmtKt(fiveYearAvg)} avg at grain week ${latestGrainWeek}`
        : "no seasonal average",
    },
  ];

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">
        GrainBids / Research / GrainTracker
      </p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        CGC Grain Stocks
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        Weekly grain in store at Canadian terminal elevators, by region and
        grain — {data.weeks.length} weeks from {fmtDate(data.weeks[0])} to{" "}
        {fmtDate(latestWeek)}. Pick regions, grains and a range; every chart
        and table below follows your selection.
      </p>

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Metric">
          {data.metrics.map((m) => (
            <Chip key={m} active={metric === m} onClick={() => setMetric(m)}>
              {METRIC_LABELS[m]}
            </Chip>
          ))}
          <span className="mx-1 hidden h-6 w-px bg-field-900/15 sm:block" />
          <Chip active={groupBy === "region"} onClick={() => setGroupBy("region")}>By region</Chip>
          <Chip active={groupBy === "grain"} onClick={() => setGroupBy("grain")}>By grain</Chip>
        </div>
        <p className="mt-4 text-xs font-semibold uppercase tracking-[0.12em] text-field-900/45">Regions</p>
        <div className="mt-1.5 flex flex-wrap gap-2" role="group" aria-label="Regions">
          <Chip
            active={regions.length === data.regions.length}
            onClick={() => setRegions([...data.regions])}
          >
            All regions
          </Chip>
          {data.regions.map((r) => (
            <Chip
              key={r}
              active={regions.includes(r)}
              onClick={() => toggle(regions, setRegions, r)}
            >
              {r}
            </Chip>
          ))}
        </div>
        <p className="mt-4 text-xs font-semibold uppercase tracking-[0.12em] text-field-900/45">Grains</p>
        <div className="mt-1.5 flex flex-wrap gap-2" role="group" aria-label="Grains">
          <Chip active={grains == null} onClick={() => setGrains(null)}>All grains</Chip>
          {data.grains.map((g) => (
            <Chip
              key={g}
              active={selGrains.includes(g)}
              onClick={() => {
                const next = selGrains.includes(g)
                  ? selGrains.filter((v) => v !== g)
                  : [...selGrains, g].sort((a, b) => a.localeCompare(b));
                if (next.length) {
                  setGrains(next.length === data.grains.length ? null : next);
                }
              }}
            >
              {g}
            </Chip>
          ))}
        </div>
        <p className="mt-4 text-xs font-semibold uppercase tracking-[0.12em] text-field-900/45">Range</p>
        <div className="mt-1.5 flex flex-wrap gap-2" role="group" aria-label="Range">
          {RANGES.map((r) => (
            <Chip key={r.label} active={range === r.weeks} onClick={() => setRange(r.weeks)}>
              {r.label}
            </Chip>
          ))}
        </div>
      </section>

      <section className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {stats.map((s) => (
          <div key={s.label} className="rounded-card border border-field-900/10 bg-cream/90 p-4 shadow-card backdrop-blur">
            <p className="text-xs font-semibold uppercase tracking-[0.12em] text-field-900/45">{s.label}</p>
            <p className="mt-1 text-2xl font-bold text-field-900">{s.value}</p>
            <p className="mt-0.5 text-xs text-field-900/55">{s.sub}</p>
          </div>
        ))}
      </section>

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">
          {METRIC_LABELS[metric]} by {groupBy === "region" ? "region" : "grain"}
        </h2>
        <p className="mt-1 text-sm text-field-900/65">
          Thousand tonnes per week. Hover or touch the chart to read any week.
        </p>
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {lines.map((l) => (
            <span key={l.name}>
              <span className="mr-1.5 inline-block h-2.5 w-2.5 rounded-full" style={{ background: l.color }} />
              {l.name}
            </span>
          ))}
        </div>
        <LineChart
          lines={lines}
          labels={view.weeks.map((w) =>
            range != null && range <= 52
              ? fmtDate(w).replace(/, \d{4}$/, "")
              : w.slice(0, 7),
          )}
          hover={hover}
          setHover={setHover}
        />
        {rangeValues.length > 0 && (
          <p className="text-xs text-field-900/50">
            In this range the largest single series week is{" "}
            {fmtKt(Math.max(...rangeValues))}. Gaps are weeks the figure was
            not published — never filled in.
          </p>
        )}
      </section>

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">This crop year against history</h2>
        <p className="mt-1 text-sm text-field-900/65">
          Selected total by grain week: {seasonal.current.label} in dark
          green, the prior five crop years in pale green, their average dashed.
        </p>
        <LineChart
          lines={seasonLines}
          labels={Array.from({ length: 53 }, (_, i) => `Wk ${i + 1}`)}
          hover={seasonHover}
          setHover={setSeasonHover}
          height={280}
        />
      </section>

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">
          Latest week breakdown — week ended {fmtDate(latestWeek)}
        </h2>
        <p className="mt-1 text-sm text-field-900/65">
          {METRIC_LABELS[metric]} in thousand tonnes, every region and grain.
          Darker cells hold more grain; your selected regions and grains are
          outlined in the totals.
        </p>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse text-sm">
            <thead>
              <tr>
                <th className="p-2 text-left font-semibold">Region</th>
                {data.grains.map((g) => (
                  <th key={g} className="p-2 text-right font-semibold">{g}</th>
                ))}
                <th className="p-2 text-right font-semibold">Total</th>
              </tr>
            </thead>
            <tbody>
              {data.regions.map((r) => {
                const rowTotal = data.grains.reduce(
                  (a, g) => a + (grid[r][g][latestIdx] ?? 0), 0,
                );
                return (
                  <tr key={r} className={regions.includes(r) ? "" : "opacity-55"}>
                    <th className="p-2 text-left font-medium">{r}</th>
                    {data.grains.map((g) => {
                      const v = grid[r][g][latestIdx];
                      const prev = latestIdx > 0 ? grid[r][g][latestIdx - 1] : null;
                      const delta = v != null && prev != null ? v - prev : null;
                      return (
                        <td
                          key={g}
                          className="p-2 text-right tabular-nums"
                          style={{
                            background: v
                              ? `rgba(29,92,51,${0.06 + 0.5 * (v / cellMax)})`
                              : undefined,
                            color: v && v / cellMax > 0.55 ? "#fff" : undefined,
                          }}
                        >
                          {v == null ? "—" : Math.round(v)}
                          {delta != null && delta !== 0 && (
                            <span className="block text-[11px] opacity-75">
                              {fmtDelta(delta)}
                            </span>
                          )}
                        </td>
                      );
                    })}
                    <td className="p-2 text-right font-semibold tabular-nums">
                      {Math.round(rowTotal)}
                    </td>
                  </tr>
                );
              })}
              <tr className="border-t border-field-900/15">
                <th className="p-2 text-left font-semibold">All regions</th>
                {data.grains.map((g) => (
                  <td key={g} className="p-2 text-right font-semibold tabular-nums">
                    {Math.round(
                      data.regions.reduce(
                        (a, r) => a + (grid[r][g][latestIdx] ?? 0), 0,
                      ),
                    )}
                  </td>
                ))}
                <td className="p-2 text-right font-bold tabular-nums">
                  {Math.round(
                    data.regions.reduce(
                      (a, r) =>
                        a + data.grains.reduce(
                          (b, g) => b + (grid[r][g][latestIdx] ?? 0), 0,
                        ),
                      0,
                    ),
                  )}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-6 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Historical archive</h2>
            <p className="mt-1 text-sm text-field-900/65">
              Every published week for your selection, by crop year. The full
              archive runs {fmtDate(data.weeks[0])} to {fmtDate(latestWeek)}.
            </p>
          </div>
          <button
            type="button"
            onClick={downloadCsv}
            className="rounded-full bg-field-800 px-4 py-2 text-sm font-semibold text-cream hover:bg-field-700"
          >
            Download CSV (all weeks)
          </button>
        </div>
        <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Crop year">
          {archiveYears.map((y) => (
            <Chip
              key={y}
              active={shownArchiveYear === y}
              onClick={() => setArchiveYear(y)}
            >
              {cropYearLabel(y)}
            </Chip>
          ))}
        </div>
        <div className="mt-4 max-h-[480px] overflow-auto">
          <table className="w-full min-w-[640px] border-collapse text-sm">
            <thead className="sticky top-0 bg-cream">
              <tr>
                <th className="p-2 text-left font-semibold">Week ended</th>
                <th className="p-2 text-right font-semibold">Grain week</th>
                {archiveSeries.map((s) => (
                  <th key={s.name} className="p-2 text-right font-semibold">{s.name}</th>
                ))}
                <th className="p-2 text-right font-semibold">Selected total</th>
              </tr>
            </thead>
            <tbody>
              {archiveRows.map((r) => (
                <tr key={r.w} className="border-t border-field-900/5">
                  <td className="p-2">{fmtDate(r.w)}</td>
                  <td className="p-2 text-right tabular-nums">{r.week}</td>
                  {archiveSeries.map((s) => (
                    <td key={s.name} className="p-2 text-right tabular-nums">
                      {s.values[r.i] == null ? "—" : Math.round(s.values[r.i]!)}
                    </td>
                  ))}
                  <td className="p-2 text-right font-semibold tabular-nums">
                    {view.totalsAll[r.i] == null
                      ? "—"
                      : Math.round(view.totalsAll[r.i]!)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-xs leading-relaxed text-field-900/55">
          Source: Canadian Grain Commission, Grain Statistics Weekly —{" "}
          {data.source}. Values in thousand tonnes. Regional stocks are
          published by region, not by individual terminal, so no per-elevator
          split is shown or estimated.
        </p>
      </section>

      <p className="mt-8 flex flex-wrap gap-2">
        <Link href="/research/vessel-flows" className="inline-flex rounded-md border border-field-900/20 bg-cream/80 px-3 py-2 text-sm hover:border-field-900/40">
          Vessel flows
        </Link>
        <Link href="/research/rail-flows" className="inline-flex rounded-md border border-field-900/20 bg-cream/80 px-3 py-2 text-sm hover:border-field-900/40">
          Rail flows
        </Link>
        <Link href="/research" className="inline-flex rounded-md border border-field-900/20 bg-cream/80 px-3 py-2 text-sm hover:border-field-900/40">
          Back to research
        </Link>
      </p>
    </main>
  );
}
