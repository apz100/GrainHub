"use client";

import Link from "next/link";
import { useState } from "react";
import { lastRange, percentChange, sharePercent } from "../flow-viz";
import { RailReceiptPanel } from "../vessel-flows/graintracker-panel";

// Static snapshot Dec 15, 2026 from free public rail sources pulled into
// ~/workspace/grain-data/rail/. Only numbers actually pulled; gaps labelled.
const AS_OF = "December 15, 2026";
const GREEN = "#1e6b3a"; const GOLD = "#c19a2e"; const PALE = "#d9e4d5"; const BROWN = "#b0894a";

// One railway, crop week 18 (Nov 29-Dec 5, 2026): tonnes by destination.
// The snapshot does not name the railway, so no company split is shown.
const destinations = [
  { name: "Vancouver", kt: 372 }, { name: "Thunder Bay", kt: 165 },
  { name: "U.S. destinations", kt: 155 }, { name: "Western Canada", kt: 12 },
  { name: "Eastern Canada", kt: 9 },
];

// Western division monthly carloadings by commodity, thousand metric tonnes,
// Oct 2024 - Sep 2026 (official monthly statistics).
const months = ["Oct 24","Nov","Dec","Jan 25","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct 25","Nov","Dec","Jan 26","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep 26"];
const fullMonths = months.map((_, i) => new Date(Date.UTC(2024, 9 + i, 1))
  .toLocaleDateString("en-CA", { month: "long", year: "numeric", timeZone: "UTC" }));
const series = [
  { name: "Wheat", color: GREEN, values: [2621,2718,2543,2458,1856,2837,3073,2655,2638,2015,1420,2850,3129,3055,2487,2227,2135,2341,3083,3006,2671,2391,2570,2377] },
  { name: "Canola", color: GOLD, values: [1304,839,811,881,548,951,805,857,726,559,302,522,831,918,800,791,867,1131,1050,1090,1026,908,571,855] },
  { name: "Other cereals", color: BROWN, values: [492,477,434,605,466,822,736,634,419,363,357,881,749,619,668,784,715,827,849,788,691,595,591,909] },
  { name: "Other oilseeds", color: "#2e6d8a", values: [667,809,272,158,172,87,80,72,51,43,28,16,697,556,463,545,174,150,85,61,20,15,16,102] },
];

// Port car unloads, week 17 (Nov 23-29, 2026).
const unloads = [
  { name: "Vancouver", cars: 7962 }, { name: "Prince Rupert", cars: 1469 },
  { name: "Thunder Bay", cars: 1464 }, { name: "Churchill", cars: 0 },
];

function ToggleButton({ active, onClick, children }: {
  active: boolean; onClick: () => void; children: React.ReactNode;
}) {
  return (
    <button type="button" aria-pressed={active} onClick={onClick}
      className={active
        ? "rounded-full bg-field-800 px-3 py-1.5 text-sm font-semibold text-cream"
        : "rounded-full border border-field-900/15 bg-cream/80 px-3 py-1.5 text-sm text-field-900/70 hover:border-field-900/40"}>
      {children}
    </button>
  );
}

function SortableBars({ rows, unit, selected, onSelect }: {
  rows: { name: string; value: number }[];
  unit: string;
  selected: string;
  onSelect: (name: string) => void;
}) {
  const [sort, setSort] = useState<"value" | "name">("value");
  const total = rows.reduce((sum, row) => sum + row.value, 0);
  const shown = [...rows].sort((a, b) => sort === "value" ? b.value - a.value : a.name.localeCompare(b.name));
  const max = Math.max(1, ...rows.map((row) => row.value));
  const active = rows.find((row) => row.name === selected) ?? shown[0];
  return (
    <>
      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label={`Sort ${unit}`}>
        <ToggleButton active={sort === "value"} onClick={() => setSort("value")}>Largest first</ToggleButton>
        <ToggleButton active={sort === "name"} onClick={() => setSort("name")}>Alphabetical</ToggleButton>
      </div>
      <div className="mt-4 space-y-2">
        {shown.map((row) => (
          <button key={row.name} type="button" aria-pressed={selected === row.name}
            title={`${row.name}: ${row.value.toLocaleString()} ${unit}, ${sharePercent(row.value, total).toFixed(1)}% of shown total`}
            onClick={() => onSelect(row.name)}
            className={`grid w-full grid-cols-[minmax(110px,180px)_1fr_auto] items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-field-900/5 ${selected === row.name ? "bg-field-700/10 ring-1 ring-[#1e6b3a]/30" : ""}`}>
            <span className="font-semibold">{row.name}</span>
            <span className="h-4 overflow-hidden rounded-full bg-field-900/5">
              <span className="block h-full rounded-full" style={{ width: `${Math.max(1, (row.value / max) * 100)}%`, background: row.name === shown[0].name && sort === "value" ? GREEN : "#9db89a" }} />
            </span>
            <span className="whitespace-nowrap font-bold">{row.value.toLocaleString()}</span>
            <span className="col-start-2 text-xs text-field-900/55">{sharePercent(row.value, total).toFixed(1)}% of {total.toLocaleString()} {unit}</span>
          </button>
        ))}
      </div>
      {active && (
        <p className="mt-3 rounded-lg bg-cream/70 p-3 text-sm text-field-900/70">
          <strong>{active.name}:</strong> {active.value.toLocaleString()} {unit}, {sharePercent(active.value, total).toFixed(1)}% of the shown total.
        </p>
      )}
    </>
  );
}

function MonthlyExplorer() {
  const [selected, setSelected] = useState<string[]>(series.map((row) => row.name));
  const [range, setRange] = useState(12);
  const [mode, setMode] = useState<"line" | "stacked">("line");
  const [activeOffset, setActiveOffset] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);
  const start = months.length - range;
  const activeIndex = start + (activeOffset ?? range - 1);
  const shownSeries = series.filter((row) => selected.includes(row.name));
  const W = 720, H = 300, L = 56, B = 38, T = 16;
  const pw = W - L - 16, ph = H - B - T;
  const max = mode === "stacked"
    ? Math.ceil(Math.max(...Array.from({ length: range }, (_, i) =>
        shownSeries.reduce((sum, row) => sum + row.values[start + i], 0)), 1) / 1000) * 1000
    : 3500;
  const X = (i: number) => L + (range === 1 ? pw / 2 : (i * pw) / (range - 1));
  const Y = (v: number) => T + ph - (v / max) * ph;
  const gridStep = max > 4000 ? 2000 : 1000;
  const grid = Array.from({ length: Math.floor(max / gridStep) + 1 }, (_, i) => i * gridStep);

  const summaries = shownSeries.map((row) => {
    const values = lastRange(row.values, range);
    const total = values.reduce((sum, value) => sum + value, 0);
    const prior = range < row.values.length
      ? row.values.slice(row.values.length - range * 2, row.values.length - range)
      : [];
    const priorTotal = prior.reduce((sum, value) => sum + value, 0);
    return {
      ...row,
      total,
      average: total / values.length,
      latest: row.values[row.values.length - 1],
      change: prior.length === range ? percentChange(total, priorTotal) : null,
    };
  });

  return (
    <>
      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Commodities">
        {series.map((row) => (
          <ToggleButton key={row.name} active={selected.includes(row.name)}
            onClick={() => setSelected(selected.includes(row.name) ? selected.filter((name) => name !== row.name) : [...selected, row.name])}>
            <span style={{ color: selected.includes(row.name) ? "#f5c518" : row.color }}>■</span> {row.name}
          </ToggleButton>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Time range and chart type">
        {[6, 12, 24].map((value) => (
          <ToggleButton key={value} active={range === value} onClick={() => { setRange(value); setActiveOffset(null); }}>
            {value} months
          </ToggleButton>
        ))}
        <ToggleButton active={mode === "line"} onClick={() => setMode("line")}>Lines</ToggleButton>
        <ToggleButton active={mode === "stacked"} onClick={() => setMode("stacked")}>Stacked bars</ToggleButton>
        <ToggleButton active={showTable} onClick={() => setShowTable(!showTable)}>Data table</ToggleButton>
      </div>

      {shownSeries.length === 0 ? (
        <p className="mt-4 text-sm text-field-900/65">Choose at least one commodity.</p>
      ) : (
        <svg viewBox={`0 0 ${W} ${H}`} className="mt-4 w-full" role="img"
          aria-label={`Monthly western rail carloadings by selected commodity, ${range} months, thousand metric tonnes`}>
          {grid.map((g) => (
            <g key={g}>
              <line x1={L} x2={W - 16} y1={Y(g)} y2={Y(g)} stroke="#e3e8e3" />
              <text x={L - 6} y={Y(g) + 4} fontSize={11} fill="#666" textAnchor="end">{g.toLocaleString()}</text>
            </g>
          ))}
          <text x={16} y={T + ph / 2} fontSize={11} fill="#666" textAnchor="middle" transform={`rotate(-90 16 ${T + ph / 2})`}>thousand metric tonnes</text>
          <line x1={X(activeIndex - start)} x2={X(activeIndex - start)} y1={T} y2={T + ph} stroke="#1e6b3a" strokeOpacity={0.35} strokeDasharray="4 4" />
          {Array.from({ length: range }, (_, i) => (range <= 12 || i % 3 === 0 || i === range - 1) ? (
            <text key={start + i} x={X(i)} y={H - 10} fontSize={11} fill="#666" textAnchor="middle">{months[start + i]}</text>
          ) : null)}
          {mode === "line" ? shownSeries.map((row) => (
            <g key={row.name}>
              <polyline points={lastRange(row.values, range).map((v, i) => `${X(i).toFixed(0)},${Y(v).toFixed(0)}`).join(" ")}
                fill="none" stroke={row.color} strokeWidth={2.5} />
              {lastRange(row.values, range).map((v, i) => (
                <circle key={i} cx={X(i)} cy={Y(v)} r={activeIndex === start + i ? 5 : 3}
                  fill={row.color} stroke="#fff" strokeWidth={1} style={{ cursor: "pointer" }}
                  onMouseEnter={() => setActiveOffset(i)} onClick={() => setActiveOffset(i)}>
                  <title>{fullMonths[start + i]} · {row.name}: {v.toLocaleString()} thousand metric tonnes</title>
                </circle>
              ))}
            </g>
          )) : Array.from({ length: range }, (_, i) => {
            let base = 0;
            const barW = Math.max(8, pw / range - 5);
            return (
              <g key={i} onMouseEnter={() => setActiveOffset(i)} onClick={() => setActiveOffset(i)} style={{ cursor: "pointer" }}>
                <title>{fullMonths[start + i]}: {shownSeries.reduce((sum, row) => sum + row.values[start + i], 0).toLocaleString()} thousand metric tonnes selected total</title>
                {shownSeries.map((row) => {
                  const value = row.values[start + i];
                  const y = Y(base + value);
                  const height = (value / max) * ph;
                  base += value;
                  return <rect key={row.name} x={X(i) - barW / 2} y={y} width={barW} height={height} fill={row.color} opacity={activeIndex === start + i ? 1 : 0.78} />;
                })}
              </g>
            );
          })}
        </svg>
      )}

      <div className="rounded-lg bg-cream/70 p-3 text-sm text-field-900/70">
        <strong>{fullMonths[activeIndex]}:</strong>{" "}
        {shownSeries.map((row) => `${row.name} ${row.values[activeIndex].toLocaleString()}k t`).join(" · ") || "No commodity selected"}
        {shownSeries.length > 1 ? ` · selected total ${shownSeries.reduce((sum, row) => sum + row.values[activeIndex], 0).toLocaleString()}k t` : ""}
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {summaries.map((row) => (
          <div key={row.name} className="rounded-xl bg-cream/75 p-4 text-sm">
            <div className="font-bold"><span style={{ color: row.color }}>■</span> {row.name}</div>
            <div className="mt-1 text-xl font-bold">{(row.total / 1000).toFixed(1)} Mt</div>
            <div className="text-field-900/60">
              {range}-month total · avg {Math.round(row.average).toLocaleString()}k t/mo
              {row.change !== null ? ` · ${row.change >= 0 ? "+" : ""}${row.change.toFixed(1)}% vs prior ${range} months` : ""}
            </div>
          </div>
        ))}
      </div>

      {showTable && shownSeries.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead><tr className="border-b border-field-900/10"><th className="py-2 pr-3">Month</th>{shownSeries.map((row) => <th key={row.name} className="py-2 pr-3">{row.name}</th>)}</tr></thead>
            <tbody>
              {Array.from({ length: range }, (_, i) => (
                <tr key={start + i} className={activeIndex === start + i ? "bg-field-700/10" : "border-b border-field-900/5"}>
                  <td className="py-1.5 pr-3 font-medium">{fullMonths[start + i]}</td>
                  {shownSeries.map((row) => <td key={row.name} className="py-1.5 pr-3">{row.values[start + i].toLocaleString()}k t</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export default function RailFlowsPage() {
  const [destination, setDestination] = useState("Vancouver");
  const [port, setPort] = useState("Vancouver");
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-sm"><Link href="/research" className="underline">Research</Link> · Rail Flows</p>
      <h1 className="mt-2 text-3xl font-bold">Rail Grain Flows</h1>
      <p className="mt-2 text-field-900/70">Grain moving by rail across North America — weekly destination tonnes, monthly commodity carloadings and port unloads. Snapshot {AS_OF}.</p>

      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Where the grain went this week</h2>
        <p className="mt-1 text-sm text-field-900/65">One major railway, crop week 18 (Nov 29–Dec 5): 713 thousand metric tonnes total, its highest week 18 on record, ninth straight week over 600. The snapshot does not publish a company split, so none is shown.</p>
        <SortableBars rows={destinations.map((d) => ({ name: d.name, value: d.kt }))} unit="thousand metric tonnes" selected={destination} onSelect={setDestination} />
        <p className="mt-2 text-sm text-field-900/65">Vancouver takes half; Thunder Bay is the Great Lakes feed. Eastern Canada is a rounding error by rail — Ontario grain mostly moves by truck and vessel.</p>
      </section>

      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Monthly carloadings by commodity</h2>
        <p className="mt-1 text-sm text-field-900/65">Western division grain loaded into rail cars each month, from official monthly statistics (latest month September 2026). Toggle commodities, change the time range, or tap a month.</p>
        <MonthlyExplorer />
        <p className="mt-2 text-sm text-field-900/65">Wheat dominates every month. Last 12 months vs prior: wheat 31.5 vs 29.7 million tonnes, canola 10.8 vs 9.1, other cereals 8.8 vs 6.7 — rail grain is growing across the board.</p>
      </section>

      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Cars unloaded at ports</h2>
        <p className="mt-1 text-sm text-field-900/65">Grain cars unloaded at export terminals in week 17 (Nov 23–29), from the weekly grain handling monitor.</p>
        <SortableBars rows={unloads.map((u) => ({ name: u.name, value: u.cars }))} unit="rail cars unloaded" selected={port} onSelect={setPort} />
        <p className="mt-2 text-sm text-field-900/65">Thunder Bay unloads down 35% year over year that week — late-season lake program winding down. Crop-year terminal shipments: Vancouver 10.1, Thunder Bay 3.4, Prince Rupert 1.6 million tonnes.</p>
      </section>

      <RailReceiptPanel />

      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">The wider picture</h2>
        <p className="mt-1 text-sm text-field-900/65">Combined western grain by both major railways: nearly 1.5 million tonnes in crop week 17, 22.9 million crop-year to date, 15% above the three-year average. U.S. grain carloads were 22,218 in the week ending Dec 5, down from a year earlier.</p>
        <p className="mt-2 text-sm text-field-900/65">What is not public: per-train or per-elevator commodity, and most Ontario rail grain. Weekly figures here are railway-reported; monthly figures are official statistics with a lag. Vessel movements are on the <Link href="/research/vessel-flows" className="underline">vessel flows page</Link>.</p>
      </section>
    </main>
  );
}
