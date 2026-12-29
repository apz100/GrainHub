"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { groupSum, lastRange, sharePercent } from "../flow-viz";
import GrainTrackerPanel from "./graintracker-panel";

// TODO(vessel-flows): replace this static snapshot with an API feed from the
// terminal-geofence ledger pipeline (real lineup/stocks numbers, no index score)
// (~/workspace/grain-platform/terminal-geofences/). v2 adds charts; dated snapshot.
// Per-port filter (Dec 15): port lineup/company split from the same ledger
// snapshot; commodity mix shares computed from published tonnes
// (terminal-geofences/commodity_mix.json), basis printed per port.
const AS_OF = "December 29, 2026";

// Lineup split by commodity is estimated: total booked lineup in the next-14-days window (about 64k t; ships that started loading before Dec 29 are in the movements list, not this window)
// allocated by computed regional mix shares from published tonnes (see small
// print under the chart). Stocks are published weekly figures by commodity.
const commodities = [
  { name: "Corn", lineup: 7, stocks: 185, draw: 4, pace: "—", read: "Estimated corn lineup is still the biggest draw on visible stocks, now past the Dec 24 cutoff" },
  { name: "Soybeans", lineup: 5, stocks: 505, draw: 1, pace: "Terminal shipments +129% week over week", read: "Comfortable on stocks — heavy shipment pace, but the estimated lineup is small against stocks and the crop is big (+14% YoY)" },
  { name: "Wheat", lineup: 36, stocks: 2724, draw: 1, pace: "Exports +9.9% crop-year", read: "Biggest estimated lineup, but stocks are deep" },
  { name: "Canola", lineup: 10, stocks: 1282, draw: 1, pace: "Exports \u221251% week over week; deliveries +22% crop-year", read: "Estimated lineup still small against stocks and heavy deliveries" },
];

const companies = [
  { name: "P&H", lineup: 40, capacity: 253, draw: 16, read: "Shoveler booked loading at Quebec City Dec 29 and Federal Nagara Dec 30" },
  { name: "Richardson", lineup: 0, capacity: 677, draw: 0, read: "No loadings booked in the window; Algoma Intrepid left the Thunder Bay dock by Dec 27" },
  { name: "G3", lineup: 0, capacity: 413, draw: 0, read: "Federal Barents sailed Hamilton Dec 23 for Ireland; no new bookings dated in window" },
  { name: "Bunge", lineup: 0, capacity: 625, draw: 0, read: "Resko was booked loading at Montreal Dec 26, outside the booked window; Manitoulin left the Thunder Bay dock by Dec 27" },
  { name: "Superior Elevator", lineup: 25, capacity: 176, draw: 14, read: "Algoma Endeavour loading at Thunder Bay Dec 29; Kathy McKeil left the dock by Dec 29" },
];

const capacityOf = (name: string) =>
  companies.find((c) => c.name === name)?.capacity ?? 0;

const pace = [
  { name: "Soybeans", shipped: 38, elapsed: 25, read: "Well ahead — buyers chasing" },
  { name: "Wheat", shipped: 38, elapsed: 35, read: "Ahead of pace" },
  { name: "Canola", shipped: 34, elapsed: 35, read: "On pace" },
];

// Recent movements from the vessel ledger (Dec 25–Jan 2 window, snapshot Dec 29).
// ports = every port the movement touches, for the port filter.
const movements = [
  { date: "Dec 25", vessel: "Manitoulin", detail: "Loading · Bunge, Thunder Bay, no longer at dock Dec 27", tag: "Very likely", tonnes: "~15k t", ports: ["Thunder Bay"] },
  { date: "Dec 26", vessel: "Resko", detail: "Loading · Bunge Montreal, arrival unconfirmed Dec 27", tag: "Very likely", tonnes: "~20k t", ports: ["Montreal"] },
  { date: "Dec 27", vessel: "Noelle G", detail: "Loading · Superior Elevator, Thunder Bay", tag: "Very likely", tonnes: "~20k t", ports: ["Thunder Bay"] },
  { date: "Dec 27", vessel: "Algoma Conveyor", detail: "Loading · Superior Elevator, Thunder Bay, bound for Quebec City", tag: "Very likely", tonnes: "~25k t", ports: ["Thunder Bay", "Quebec City"] },
  { date: "Dec 27", vessel: "Kaministiqua", detail: "Unloading · Quebec City, ex-Thunder Bay, sailing Dec 27", tag: "Very likely", tonnes: "~25k t", ports: ["Quebec City", "Thunder Bay"] },
  { date: "Dec 27", vessel: "Garganey", detail: "Discharging · Richardson Sorel, ex-Sept-Iles", tag: "Very likely", tonnes: "~20k t", ports: ["Sorel"] },
  { date: "Dec 27", vessel: "Federal Nagara", detail: "Discharging · Richardson Sorel", tag: "Very likely", tonnes: "~20k t", ports: ["Sorel"] },
  { date: "Dec 28", vessel: "Kathy McKeil", detail: "Loading · Superior Elevator, Thunder Bay, no longer at dock Dec 29", tag: "Very likely", tonnes: "~15k t", ports: ["Thunder Bay"] },
  { date: "Dec 28", vessel: "Ontario Venture", detail: "At ADM Windsor, direction unverified, no longer at dock Dec 29", tag: "Very likely", tonnes: "~15k t", ports: ["Windsor"] },
  { date: "Dec 29", vessel: "Shoveler", detail: "Loading · P&H Quebec City, ex-Sept-Iles", tag: "Very likely", tonnes: "~20k t", ports: ["Quebec City"] },
  { date: "Dec 29", vessel: "Federal Franklin", detail: "Loading · Quebec City, ex-Becancour, sailing Dec 29", tag: "Very likely", tonnes: "~20k t", ports: ["Quebec City"] },
  { date: "Dec 30", vessel: "Axion Esti", detail: "Unloading · Quebec City, ex-Ceuta, sailing Dec 30", tag: "Very likely", tonnes: "~20k t", ports: ["Quebec City"] },
  { date: "Dec 30", vessel: "Radcliffe R. Latimer", detail: "Unloading · Quebec City, ex-Thunder Bay", tag: "Unknown dry bulk", tonnes: "~25k t", ports: ["Quebec City", "Thunder Bay"] },
  { date: "Dec 29", vessel: "Velebit", detail: "Unloading · Quebec City, ex-Corpus Christi", tag: "Unknown dry bulk", tonnes: "~20k t", ports: ["Quebec City"] },
  { date: "Dec 30", vessel: "Algoma Sault", detail: "Unloading grain · P&H Hamilton, ex-Thunder Bay", tag: "Verified grain", tonnes: "~25k t", ports: ["Hamilton", "Thunder Bay"] },
  { date: "Jan 2", vessel: "Chestnut", detail: "Loading · Quebec City, ex-Rotterdam", tag: "Very likely", tonnes: "~20k t", ports: ["Quebec City"] },
  { date: "Jan 1", vessel: "Algoma Niagara", detail: "Unloading · Quebec City, ex-Silver Bay", tag: "Unknown dry bulk", tonnes: "~25k t", ports: ["Quebec City"] },
  { date: "Dec 29", vessel: "Algoma Endeavour", detail: "Loading · Superior Elevator, Thunder Bay", tag: "Very likely", tonnes: "~25k t", ports: ["Thunder Bay"] },
  { date: "Dec 30", vessel: "Federal Nagara", detail: "Loading · P&H Quebec City, ex-Sorel, bound for Norway", tag: "Very likely", tonnes: "~20k t", ports: ["Quebec City", "Sorel"] },
];

const movementCompany = (detail: string) =>
  ["Superior Elevator", "Richardson", "Bunge", "G3", "P&H"].find((name) => detail.includes(name)) ?? "Not named";
const movementActivity = (detail: string) =>
  detail.startsWith("Loading") ? "Loading"
  : detail.startsWith("Unloading") ? "Unloading"
  : detail.startsWith("Discharging") ? "Discharging"
  : "At terminal";
const movementKt = (tonnes: string) => Number.parseInt(tonnes.replace(/[^0-9]/g, ""), 10) || 0;

type PortInfo = {
  name: string;
  lineup: number; // kt booked to load, next 14 days, snapshot Dec 29 (est.)
  ships: number;
  mix: [string, number][]; // computed shares from published tonnes
  mixBasis: string;
  history?: string;
  companies: { name: string; lineup: number }[];
};

const ONTARIO_MIX: [string, number][] = [
  ["Corn", 0.577], ["Soybeans", 0.24], ["Wheat", 0.169],
];
const ONTARIO_BASIS =
  "Ontario production, 2021–25 average — regional supply; this port's own split is not published.";
const STLAWRENCE_MIX: [string, number][] = [
  ["Wheat", 0.594], ["Corn", 0.16], ["Soybeans", 0.112], ["Canola", 0.069], ["Other grains", 0.061],
];
const STLAWRENCE_BASIS =
  "2025 Seaway grain traffic — regional system; this port's own split is not published.";
const WELLAND_MIX: [string, number][] = [
  ["Wheat", 0.688], ["Corn", 0.091], ["Canola", 0.087], ["Other grains", 0.072], ["Soybeans", 0.056],
];
const WELLAND_BASIS =
  "2025 Welland section grain traffic — regional; this port's own split is not published, and U.S. corn and soybean loadings are likely underrepresented.";

const ports: PortInfo[] = [
  {
    name: "Johnstown", lineup: 0, ships: 0,
    mix: [["Soybeans", 0.528], ["Corn", 0.357], ["Wheat", 0.115]],
    mixBasis: "Port receipts by commodity, 2015–25 — this port's own published tonnes.",
    history:
      "About 965k t of grain handled in 2025 (receipts plus shipments), with record soybean receipts of 277k t and 23 grain vessels. Licensed storage is 213k t, turning about 2.5 times a year; most grain leaves by vessel in the fall.",
    companies: [],
  },
  {
    name: "Hamilton", lineup: 0, ships: 0,
    mix: ONTARIO_MIX, mixBasis: ONTARIO_BASIS,
    companies: [],
  },
  {
    name: "Thunder Bay", lineup: 15, ships: 1,
    mix: [["Wheat", 0.473], ["Canola", 0.293], ["Barley", 0.132], ["Oats", 0.051], ["Corn", 0.028], ["Soybeans", 0.025]],
    mixBasis:
      "Prairie production, 2021–25 average — regional supply; this port's own split is not published, and vessel loadings run heavier to wheat and canola than production.",
    companies: [{ name: "Superior Elevator", lineup: 15 }],
  },
  {
    name: "Quebec City", lineup: 40, ships: 2,
    mix: STLAWRENCE_MIX, mixBasis: STLAWRENCE_BASIS,
    companies: [{ name: "P&H", lineup: 40 }],
  },
  {
    name: "Montreal", lineup: 0, ships: 0,
    mix: STLAWRENCE_MIX, mixBasis: STLAWRENCE_BASIS,
    companies: [],
  },
  {
    name: "Sorel", lineup: 0, ships: 0,
    mix: STLAWRENCE_MIX, mixBasis: STLAWRENCE_BASIS, companies: [],
  },
  {
    name: "Duluth-Superior", lineup: 0, ships: 0,
    mix: [["Spring wheat", 0.574], ["Durum", 0.285], ["Beet pulp pellets", 0.141]],
    mixBasis: "Port grain breakdown, 2025 year to October — this port's own published tonnes.",
    companies: [],
  },
  {
    name: "Toledo", lineup: 0, ships: 0,
    mix: WELLAND_MIX, mixBasis: WELLAND_BASIS, companies: [],
  },
  {
    name: "Buffalo", lineup: 0, ships: 0,
    mix: WELLAND_MIX, mixBasis: WELLAND_BASIS, companies: [],
  },
  {
    name: "Goderich", lineup: 0, ships: 0,
    mix: ONTARIO_MIX, mixBasis: ONTARIO_BASIS, companies: [],
  },
  {
    name: "Windsor", lineup: 0, ships: 0,
    mix: ONTARIO_MIX, mixBasis: ONTARIO_BASIS, companies: [],
  },
  {
    name: "Sarnia", lineup: 0, ships: 0,
    mix: ONTARIO_MIX, mixBasis: ONTARIO_BASIS, companies: [],
  },
  {
    name: "Baie-Comeau", lineup: 0, ships: 0,
    mix: STLAWRENCE_MIX, mixBasis: STLAWRENCE_BASIS, companies: [],
  },
];

const GREEN = "#1e6b3a";
const GOLD = "#c19a2e";
const PALE = "#d9e4d5";

/** Lineup (dark) drawn against stocks (pale), per commodity. Bar length = tonnes,
 *  scaled per row to that commodity's stocks so the draw share is what you see. */
function LineupVsStocksChart({ selected, onSelect }: { selected: string; onSelect: (name: string) => void }) {
  const W = 720, rowH = 64, labelW = 92, chartW = W - labelW - 150;
  return (
    <svg viewBox={`0 0 ${W} ${commodities.length * rowH + 34}`} className="mt-4 w-full" role="img"
      aria-label="Bar chart: loading lineup versus stocks in store by commodity, with draw percentage">
      <rect x={labelW} y={2} width={14} height={10} fill={GREEN} rx={2} />
      <text x={labelW + 20} y={11} fontSize={12} fill="#444">Lineup booked to load, next 14 days (est.)</text>
      <rect x={labelW + 320} y={2} width={14} height={10} fill={PALE} rx={2} />
      <text x={labelW + 340} y={11} fontSize={12} fill="#444">Visible stocks in store</text>
      {commodities.map((c, i) => {
        const y = 30 + i * rowH;
        const lineupW = Math.max(4, (c.lineup / c.stocks) * chartW);
        return (
          <g key={c.name} onClick={() => onSelect(c.name)} style={{ cursor: "pointer" }}>
            <title>{c.name}: {c.lineup}k t estimated lineup against {c.stocks.toLocaleString()}k t stocks. Select to filter the explorer.</title>
            {selected === c.name && <rect x={4} y={y - 5} width={W - 8} height={56} rx={8} fill="#1e6b3a" fillOpacity={0.08} />}
            <text x={labelW - 10} y={y + 22} fontSize={14} fontWeight={600} textAnchor="end" fill="#222">{c.name}</text>
            <rect x={labelW} y={y} width={chartW} height={26} fill={PALE} rx={5} />
            <rect x={labelW} y={y} width={lineupW} height={26} fill={c.draw >= 20 ? "#b34724" : GREEN} rx={5} />
            <text x={labelW + chartW + 12} y={y + 19} fontSize={15} fontWeight={700} fill={c.draw >= 20 ? "#b34724" : "#222"}>
              {c.draw}% draw
            </text>
            <text x={labelW} y={y + 44} fontSize={12} fill="#666">
              {c.lineup}k t lineup vs {c.stocks.toLocaleString()}k t stocks{c.pace !== "—" ? ` · ${c.pace}` : ""}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

type CompanyRow = { name: string; lineup: number; capacity: number; draw: number; read: string };

function CompanyDrawChart({ rows, selected, onSelect }: { rows: CompanyRow[]; selected: string; onSelect: (name: string) => void }) {
  const W = 720, rowH = 52, labelW = 150, chartW = W - labelW - 170;
  if (rows.length === 0) {
    return (
      <p className="mt-4 text-sm text-black/65">
        No booked loadings at this port in the current snapshot.
      </p>
    );
  }
  return (
    <svg viewBox={`0 0 ${W} ${rows.length * rowH + 8}`} className="mt-4 w-full" role="img"
      aria-label="Horizontal bar chart: company lineup as a share of licensed capacity">
      {rows.map((c, i) => {
        const y = 4 + i * rowH;
        const w = Math.max(4, (c.draw / 100) * chartW);
        return (
          <g key={c.name} onClick={() => onSelect(selected === c.name ? "All companies" : c.name)} style={{ cursor: "pointer" }}>
            <title>{c.name}: {c.lineup}k t lineup, {c.draw}% of capacity. Select to filter movements.</title>
            {selected === c.name && <rect x={4} y={y - 4} width={W - 8} height={50} rx={8} fill="#1e6b3a" fillOpacity={0.08} />}
            <text x={labelW - 10} y={y + 20} fontSize={14} fontWeight={600} textAnchor="end" fill="#222">{c.name}</text>
            <rect x={labelW} y={y} width={chartW} height={24} fill="#eee7d6" rx={5} />
            <rect x={labelW} y={y} width={w} height={24} fill={c.draw >= 40 ? "#b34724" : c.draw >= 14 ? GOLD : GREEN} rx={5} />
            <text x={labelW + w + 10} y={y + 18} fontSize={15} fontWeight={700} fill="#222">{c.draw}%</text>
            <text x={labelW} y={y + 42} fontSize={12} fill="#666">
              {c.lineup}k t lineup / {c.capacity}k t capacity{c.read ? ` · ${c.read}` : ""}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function PaceChart() {
  const W = 720, rowH = 56, labelW = 92, chartW = W - labelW - 190;
  return (
    <svg viewBox={`0 0 ${W} ${pace.length * rowH + 30}`} className="mt-4 w-full" role="img"
      aria-label="Bar chart: export pace versus crop year elapsed">
      <rect x={labelW} y={2} width={14} height={10} fill={GREEN} rx={2} />
      <text x={labelW + 20} y={11} fontSize={12} fill="#444">Shipped, share of outlook</text>
      <rect x={labelW + 230} y={2} width={14} height={10} fill={GOLD} rx={2} />
      <text x={labelW + 250} y={11} fontSize={12} fill="#444">Crop year elapsed</text>
      {pace.map((c, i) => {
        const y = 26 + i * rowH;
        return (
          <g key={c.name}>
            <title>{c.name}: {c.shipped}% shipped versus {c.elapsed}% of crop year elapsed.</title>
            <text x={labelW - 10} y={y + 20} fontSize={14} fontWeight={600} textAnchor="end" fill="#222">{c.name}</text>
            <rect x={labelW} y={y} width={(c.shipped / 50) * chartW} height={13} fill={GREEN} rx={3} />
            <rect x={labelW} y={y + 16} width={(c.elapsed / 50) * chartW} height={13} fill={GOLD} rx={3} />
            <text x={labelW + (c.shipped / 50) * chartW + 10} y={y + 22} fontSize={13} fontWeight={700} fill="#222">
              {c.shipped}% vs {c.elapsed}%
            </text>
            <text x={labelW} y={y + 47} fontSize={12} fill="#666">{c.read}</text>
          </g>
        );
      })}
    </svg>
  );
}

function SystemDiagram() {
  const steps = [
    { title: "1 · Watch the ships", body: "Ship positions every 2 hours, plus port arrival schedules and daily harbour reports." },
    { title: "2 · Geofence the docks", body: "39 grain terminals mapped. Ship tied up inside a terminal's radius = at that company's dock. Draught rising usually means loading; falling usually means discharging." },
    { title: "3 · Log the movement", body: "One ledger row per vessel: date, company at each end, commodity when a source names it, estimated tonnes, certainty tier." },
    { title: "4 · Compare to stocks", body: "Lineup booked to load vs stocks in store and capacity. A high draw means the terminal needs grain before its ships arrive." },
  ];
  return (
    <div className="mt-4 grid gap-3 sm:grid-cols-4">
      {steps.map((s, i) => (
        <div key={s.title} className="relative rounded-xl border border-black/10 bg-white/80 p-4">
          <div className="text-sm font-bold" style={{ color: GREEN }}>{s.title}</div>
          <p className="mt-1 text-[13px] leading-relaxed text-black/70">{s.body}</p>
          {i < steps.length - 1 && (
            <span aria-hidden className="absolute -right-3 top-1/2 z-10 hidden -translate-y-1/2 text-lg font-bold text-black/35 sm:block">→</span>
          )}
        </div>
      ))}
    </div>
  );
}

function MovementTimeline({ rows }: { rows: typeof movements }) {
  if (rows.length === 0) {
    return (
      <p className="mt-4 text-sm text-black/65">
        No movements at this port in the current snapshot window.
      </p>
    );
  }
  return (
    <ol className="relative mt-5 space-y-4 border-l-2 border-black/10 pl-5">
      {rows.map((m, i) => (
        <li key={i} className="relative">
          <span className="absolute -left-[27px] top-1 h-3 w-3 rounded-full border-2 border-white"
            style={{ background: m.tag === "Verified grain" ? GREEN : GOLD }} />
          <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
            <span className="font-semibold text-black/50">{m.date}</span>
            <span className="font-bold">{m.vessel}</span>
            <span className="text-black/70">{m.detail}</span>
            <span className="rounded-full bg-black/5 px-2 py-0.5 text-[11px] font-medium text-black/60">{m.tag}</span>
            <span className="text-black/50">{m.tonnes} est.</span>
          </div>
        </li>
      ))}
    </ol>
  );
}

// --- Port history / stocks visualizations (Dec 15) ---
// Johnstown history: published port tonnage tables, 2015–25 (kt, rounded).
// 2024 soybean receipts were not published; that year is shown incomplete,
// never filled in. Johnstown weekly stocks: modelled estimate, receipts
// minus shipments — not published stocks (see note under the chart).
// Regional stocks: official weekly terminal stocks summed over all grains
// for the region, 52 weeks ended Dec 14, 2025 – Dec 6, 2026 (kt, rounded).
// Regional totals are not any single port's own stocks.
const johnstownHandled = [
  { year: 2015, kt: 731 }, { year: 2016, kt: 786 }, { year: 2017, kt: 624 },
  { year: 2018, kt: 743 }, { year: 2019, kt: 603 }, { year: 2020, kt: 722 },
  { year: 2021, kt: 804 }, { year: 2022, kt: 772 }, { year: 2023, kt: 936 },
  { year: 2024, kt: 982 }, { year: 2025, kt: 965 },
];
// Receipts by commodity (kt). soy: null = not published (2024).
const johnstownReceipts: { year: number; wheat: number; corn: number; soy: number | null }[] = [
  { year: 2015, wheat: 51, corn: 181, soy: 152 },
  { year: 2016, wheat: 51, corn: 130, soy: 199 },
  { year: 2017, wheat: 27, corn: 97, soy: 180 },
  { year: 2018, wheat: 44, corn: 111, soy: 233 },
  { year: 2019, wheat: 26, corn: 104, soy: 140 },
  { year: 2020, wheat: 31, corn: 132, soy: 197 },
  { year: 2021, wheat: 39, corn: 187, soy: 200 },
  { year: 2022, wheat: 60, corn: 79, soy: 216 },
  { year: 2023, wheat: 65, corn: 185, soy: 208 },
  { year: 2024, wheat: 51, corn: 167, soy: null },
  { year: 2025, wheat: 42, corn: 147, soy: 277 },
];
// Grain shipped by vessel as a share of all grain shipments (%).
const johnstownVesselShare = [
  { year: 2015, pct: 70 }, { year: 2016, pct: 66 }, { year: 2017, pct: 63 },
  { year: 2018, pct: 72 }, { year: 2019, pct: 60 }, { year: 2020, pct: 65 },
  { year: 2021, pct: 73 }, { year: 2022, pct: 63 }, { year: 2023, pct: 70 },
  { year: 2024, pct: 85 },
];
// Estimated weekly stocks at Johnstown (kt), weeks ended Dec 14, 2025 to
// Dec 6, 2026. Modelled from receipts minus shipments; ±20–30k t on total.
const johnstownStocksEst = {
  total: [150, 140, 130, 130, 125, 125, 125, 120, 120, 120, 120, 115, 110, 105, 105, 100, 90, 80, 70, 60, 55, 45, 40, 30, 20, 15, 15, 10, 10, 10, 15, 15, 20, 20, 25, 25, 30, 30, 45, 60, 70, 85, 120, 150, 140, 175, 180, 180, 180, 155, 155, 115],
  soy: [80, 75, 65, 60, 60, 60, 55, 55, 55, 55, 50, 50, 45, 45, 40, 40, 35, 30, 25, 20, 15, 10, 10, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 15, 30, 45, 60, 85, 110, 95, 120, 115, 105, 95, 75, 65, 40],
  corn: [55, 55, 55, 55, 55, 55, 55, 55, 55, 60, 60, 55, 55, 55, 55, 55, 50, 45, 40, 40, 35, 30, 25, 20, 20, 15, 10, 10, 5, 5, 5, 5, 5, 5, 5, 0, 0, 0, 0, 0, 0, 0, 5, 15, 20, 25, 35, 45, 55, 60, 70, 50],
  wheat: [15, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 0, 0, 0, 0, 5, 10, 10, 15, 20, 20, 25, 25, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 25, 25, 25],
};

const WEEK_TICKS: [number, string][] = [
  [0, "Dec 14, 2025"], [13, "Mar 15"], [26, "Jun 14"], [39, "Sep 13"], [51, "Dec 6, 2026"],
];

// Which published weekly-stocks region each port sits in. U.S. ports have
// no regional series in the weekly data used here — shown as no data.
const REGION_OF: Record<string, string | null> = {
  Johnstown: "Bay & Lakes",
  Hamilton: "Bay & Lakes",
  Goderich: "Bay & Lakes",
  Windsor: "Bay & Lakes",
  Sarnia: "Bay & Lakes",
  "Thunder Bay": "Thunder Bay",
  Montreal: "St. Lawrence",
  Sorel: "St. Lawrence",
  "Quebec City": "St. Lawrence",
  "Baie-Comeau": "St. Lawrence",
  "Duluth-Superior": null,
  Toledo: null,
  Buffalo: null,
};

const REGIONAL_STOCKS: Record<string, { values: number[]; latestByGrain: string; peakLabel: string }> = {
  "Thunder Bay": {
    values: [637, 531, 510, 460, 350, 334, 334, 338, 338, 351, 397, 414, 453, 494, 598, 656, 654, 627, 563, 499, 585, 566, 482, 546, 502, 497, 565, 518, 542, 607, 657, 661, 600, 545, 598, 549, 519, 454, 502, 581, 668, 520, 561, 551, 606, 568, 628, 706, 690, 628, 677, 631],
    peakLabel: "week ended November 8, 2026",
    latestByGrain: "wheat 272k t, durum 192k t, canola 119k t, oats 45k t, soybeans 2k t, barley 1k t",
  },
  "Bay & Lakes": {
    values: [447, 498, 434, 371, 360, 382, 373, 362, 353, 338, 320, 328, 316, 312, 310, 291, 300, 327, 311, 200, 259, 231, 249, 297, 295, 335, 278, 300, 310, 280, 274, 322, 299, 369, 327, 365, 323, 334, 357, 324, 301, 330, 365, 455, 422, 666, 437, 494, 496, 364, 479, 331],
    peakLabel: "week ended October 25, 2026",
    latestByGrain: "wheat 113k t, corn 83k t, soybeans 64k t, canola 53k t, durum 18k t",
  },
  "St. Lawrence": {
    values: [805, 812, 822, 763, 660, 631, 569, 587, 579, 585, 612, 568, 497, 511, 461, 420, 424, 395, 476, 474, 409, 469, 472, 522, 448, 490, 705, 643, 593, 460, 519, 589, 548, 521, 542, 587, 629, 619, 667, 718, 673, 654, 802, 868, 973, 916, 886, 854, 931, 849, 799, 852],
    peakLabel: "week ended October 18, 2026",
    latestByGrain: "wheat 436k t, soybeans 221k t, durum 124k t, corn 57k t, canola 12k t, barley 3k t",
  },
};

const RUST = "#b34724";
const SAGE = "#7a8b6f";

type LineSeries = { name: string; color: string; values: number[]; width?: number };

/** Weekly line chart (52 points), kt. Optional dashed capacity line. */
function WeeklyLineChart({
  series, yMax, ariaLabel, capacityKt, capacityLabel, ticks = WEEK_TICKS,
}: {
  series: LineSeries[];
  yMax: number;
  ariaLabel: string;
  capacityKt?: number;
  capacityLabel?: string;
  ticks?: [number, string][];
}) {
  const W = 720, H = 240, left = 44, right = 16, top = 26, bottom = 30;
  const chartW = W - left - right, chartH = H - top - bottom;
  const n = series[0].values.length;
  const x = (i: number) => left + (i / (n - 1)) * chartW;
  const y = (v: number) => top + chartH - (v / yMax) * chartH;
  const grid = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(yMax * f));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mt-3 w-full" role="img" aria-label={ariaLabel}>
      {series.map((s, i) => (
        <g key={s.name}>
          <rect x={left + i * 170} y={2} width={14} height={10} fill={s.color} rx={2} />
          <text x={left + i * 170 + 20} y={11} fontSize={12} fill="#444">{s.name}</text>
        </g>
      ))}
      {grid.map((v) => (
        <g key={v}>
          <line x1={left} x2={W - right} y1={y(v)} y2={y(v)} stroke="#000" strokeOpacity={0.08} />
          <text x={left - 6} y={y(v) + 4} fontSize={11} textAnchor="end" fill="#777">{v}</text>
        </g>
      ))}
      {capacityKt !== undefined && (
        <g>
          <line x1={left} x2={W - right} y1={y(capacityKt)} y2={y(capacityKt)}
            stroke="#999" strokeDasharray="5 4" />
          <text x={W - right} y={y(capacityKt) - 5} fontSize={11} textAnchor="end" fill="#777">
            {capacityLabel}
          </text>
        </g>
      )}
      {series.map((s) => (
        <polyline key={s.name} fill="none" stroke={s.color} strokeWidth={s.width ?? 2}
          strokeLinejoin="round"
          points={s.values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ")} />
      ))}
      {ticks.map(([i, label]) => (
        <text key={label} x={x(i)} y={H - 8} fontSize={11} fill="#777"
          textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"}>
          {label}
        </text>
      ))}
    </svg>
  );
}

function JohnstownHistory() {
  const W = 720, H = 210, left = 44, right = 16, top = 24, bottom = 28;
  const chartW = W - left - right, chartH = H - top - bottom;
  const handledMax = 1000, receiptsMax = 550;
  const shareTop = 28, shareH = 134; // 190px chart, labels above bars
  const sy = (v: number) => shareTop + shareH - (v / 100) * shareH;
  const slot = chartW / johnstownHandled.length;
  const barW = Math.min(38, slot - 14);
  const bx = (i: number) => left + i * slot + (slot - barW) / 2;
  const by = (v: number, max: number) => top + chartH - (v / max) * chartH;
  return (
    <>
      <h3 className="mt-6 text-base font-semibold">Grain handled by year</h3>
      <p className="mt-1 text-sm text-black/65">
        Receipts plus shipments each year, in thousand tonnes — near a million
        tonnes a year in 2023–25.
      </p>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-3 w-full" role="img"
        aria-label="Bar chart: grain handled at Johnstown by year, 2015 to 2025, in thousand tonnes">
        {[0, 250, 500, 750, 1000].map((v) => (
          <g key={v}>
            <line x1={left} x2={W - right} y1={by(v, handledMax)} y2={by(v, handledMax)} stroke="#000" strokeOpacity={0.08} />
            <text x={left - 6} y={by(v, handledMax) + 4} fontSize={11} textAnchor="end" fill="#777">{v}</text>
          </g>
        ))}
        {johnstownHandled.map((d, i) => (
          <g key={d.year}>
            <rect x={bx(i)} y={by(d.kt, handledMax)} width={barW}
              height={top + chartH - by(d.kt, handledMax)} fill={GREEN} rx={3} />
            <text x={bx(i) + barW / 2} y={by(d.kt, handledMax) - 5} fontSize={11}
              textAnchor="middle" fill="#444">{d.kt}</text>
            <text x={bx(i) + barW / 2} y={H - 8} fontSize={11} textAnchor="middle" fill="#777">{d.year}</text>
          </g>
        ))}
      </svg>

      <h3 className="mt-6 text-base font-semibold">Receipts by commodity</h3>
      <p className="mt-1 text-sm text-black/65">
        Grain received each year by commodity, in thousand tonnes — soybeans
        are usually the largest share, and 2025 soybean receipts of 277k t
        were a record.
      </p>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-3 w-full" role="img"
        aria-label="Stacked bar chart: Johnstown receipts by commodity by year; 2024 soybeans not published">
        <rect x={left} y={2} width={14} height={10} fill={GREEN} rx={2} />
        <text x={left + 20} y={11} fontSize={12} fill="#444">Soybeans</text>
        <rect x={left + 120} y={2} width={14} height={10} fill={GOLD} rx={2} />
        <text x={left + 140} y={11} fontSize={12} fill="#444">Corn</text>
        <rect x={left + 210} y={2} width={14} height={10} fill={SAGE} rx={2} />
        <text x={left + 230} y={11} fontSize={12} fill="#444">Wheat</text>
        {[0, 150, 300, 450].map((v) => (
          <g key={v}>
            <line x1={left} x2={W - right} y1={by(v, receiptsMax)} y2={by(v, receiptsMax)} stroke="#000" strokeOpacity={0.08} />
            <text x={left - 6} y={by(v, receiptsMax) + 4} fontSize={11} textAnchor="end" fill="#777">{v}</text>
          </g>
        ))}
        {johnstownReceipts.map((d, i) => {
          const soyH = d.soy === null ? 0 : (d.soy / receiptsMax) * chartH;
          const cornH = (d.corn / receiptsMax) * chartH;
          const wheatH = (d.wheat / receiptsMax) * chartH;
          const base = top + chartH;
          return (
            <g key={d.year}>
              <rect x={bx(i)} y={base - wheatH} width={barW} height={wheatH} fill={SAGE} />
              <rect x={bx(i)} y={base - wheatH - cornH} width={barW} height={cornH} fill={GOLD} />
              {d.soy !== null && (
                <rect x={bx(i)} y={base - wheatH - cornH - soyH} width={barW} height={soyH} fill={GREEN} rx={3} />
              )}
              {d.soy === null && (
                <>
                  <rect x={bx(i)} y={top + 14} width={barW} height={base - wheatH - cornH - top - 14}
                    fill="none" stroke="#999" strokeDasharray="4 3" rx={3} />
                  <text x={bx(i) + barW / 2} y={top + 10} fontSize={10} textAnchor="middle" fill="#777">
                    soy n/p
                  </text>
                </>
              )}
              <text x={bx(i) + barW / 2} y={H - 8} fontSize={11} textAnchor="middle" fill="#777">{d.year}</text>
            </g>
          );
        })}
      </svg>
      <p className="mt-2 text-xs leading-relaxed text-black/55">
        2024 soybean receipts were not published, so that bar is left
        incomplete rather than filled in; 2024 wheat and corn are worked back
        from the published 2025 change. Small amounts of other grains are not
        shown.
      </p>

      <h3 className="mt-6 text-base font-semibold">Share leaving by vessel</h3>
      <p className="mt-1 text-sm text-black/65">
        Grain shipped by vessel as a share of all grain shipments rose from
        under 40% in 2000 to 85% in 2024, and 23 grain vessels loaded here
        in 2025.
      </p>
      <svg viewBox={`0 0 ${W} 190`} className="mt-3 w-full" role="img"
        aria-label="Bar chart: share of Johnstown grain shipments leaving by vessel, 2015 to 2024, plus under 40 percent in 2000">
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line x1={left} x2={W - right} y1={sy(v)} y2={sy(v)} stroke="#000" strokeOpacity={0.08} />
            <text x={left - 6} y={sy(v) + 4} fontSize={11} textAnchor="end" fill="#777">{v}%</text>
          </g>
        ))}
        <g>
          <rect x={bx(0)} y={sy(40)} width={barW}
            height={shareTop + shareH - sy(40)} fill={PALE} rx={3} />
          <text x={bx(0) + barW / 2} y={sy(40) - 6} fontSize={11} textAnchor="middle" fill="#444">
            &lt;40%
          </text>
          <text x={bx(0) + barW / 2} y={182} fontSize={11} textAnchor="middle" fill="#777">2000</text>
        </g>
        {johnstownVesselShare.map((d, i) => (
          <g key={d.year}>
            <rect x={bx(i + 1)} y={sy(d.pct)} width={barW}
              height={shareTop + shareH - sy(d.pct)} fill={GREEN} rx={3} />
            <text x={bx(i + 1) + barW / 2} y={sy(d.pct) - 6} fontSize={11}
              textAnchor="middle" fill="#444">{d.pct}%</text>
            <text x={bx(i + 1) + barW / 2} y={182} fontSize={11} textAnchor="middle" fill="#777">{d.year}</text>
          </g>
        ))}
      </svg>
      <p className="mt-2 text-xs leading-relaxed text-black/55">
        The rest leaves by truck and rail, mostly to local processors. The
        2025 vessel share is not published the same way; the count was 23
        grain vessels of 53 total vessel calls.
      </p>

      <h3 className="mt-6 text-base font-semibold">Estimated stocks in store, weekly</h3>
      <p className="mt-1 text-sm text-black/65">
        An estimate only: about 115k t in store in the week ended December 6,
        down from a peak near 180k t in mid-November as fall vessels loaded
        out ahead of the Seaway close.
      </p>
      <WeeklyLineChart
        ariaLabel="Line chart: estimated weekly stocks at Johnstown by commodity, thousand tonnes, December 2025 to December 2026"
        yMax={200}
        capacityKt={187}
        capacityLabel="practical storage ~187k t"
        series={[
          { name: "Total (est.)", color: GREEN, values: johnstownStocksEst.total, width: 3 },
          { name: "Soybeans (est.)", color: GOLD, values: johnstownStocksEst.soy },
          { name: "Corn (est.)", color: RUST, values: johnstownStocksEst.corn },
          { name: "Wheat (est.)", color: SAGE, values: johnstownStocksEst.wheat },
        ]}
      />
      <p className="mt-2 text-xs leading-relaxed text-black/55">
        Stocks at this port are not published. This curve is modelled from
        receipts minus shipments — seasonal receipts scaled to published
        annual totals, fall vessel loadings from the ship ledger — and is
        rounded to the nearest 5k t, with roughly ±20–30k t of error on the
        total. Treat the shape and the drawdown as the signal, not the exact
        level. Latest week by commodity, estimated: soybeans ~40k t, corn
        ~50k t, wheat ~25k t.
      </p>
    </>
  );
}

function RegionalStocks({ portName }: { portName: string }) {
  const region = REGION_OF[portName];
  if (!region) {
    return (
      <>
        <h3 className="mt-6 text-base font-semibold">Weekly stocks</h3>
        <p className="mt-1 text-sm text-black/65">
          No weekly regional stocks series is published for this port in the
          data used here, so no stocks curve is shown rather than inventing
          one.
        </p>
      </>
    );
  }
  const data = REGIONAL_STOCKS[region];
  const values = data.values;
  const latest = values[values.length - 1];
  const fourWeeksAgo = values[values.length - 5];
  const change = latest - fourWeeksAgo;
  const peak = Math.max(...values);
  const yMax = Math.ceil(peak / 100) * 100;
  return (
    <>
      <h3 className="mt-6 text-base font-semibold">Regional stocks in store, weekly</h3>
      <p className="mt-1 text-sm text-black/65">
        All grains in store across the {region} region — {latest}k t in the
        week ended December 6, {change === 0 ? "unchanged" : `${change > 0 ? "up" : "down"} ${Math.abs(change)}k t`} over
        the past four weeks.
      </p>
      <WeeklyLineChart
        ariaLabel={`Line chart: weekly regional terminal stocks for the ${region} region, thousand tonnes, past 52 weeks`}
        yMax={yMax}
        series={[{ name: `${region} region, all grains`, color: GREEN, values, width: 2.5 }]}
      />
      <p className="mt-2 text-xs leading-relaxed text-black/55">
        This is the published regional total for {region}, not this
        port&rsquo;s own stocks — per-port stocks are not published. Past 52
        weeks, thousand tonnes; the regional peak in that window was {peak}k t
        ({data.peakLabel}). Latest week by grain, regional:{" "}
        {data.latestByGrain}.
      </p>
    </>
  );
}

type MovementFilters = {
  company: string;
  tag: string;
  activity: string;
  date: string;
};

function FilterSelect({
  label, value, options, onChange,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="text-sm font-medium text-black/70">
      {label}
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-1 block w-full rounded-lg border border-black/15 bg-white px-3 py-2 text-sm text-black"
      >
        {options.map((option) => <option key={option}>{option}</option>)}
      </select>
    </label>
  );
}

function ClickableBars({
  rows, unit, selected, onSelect,
}: {
  rows: { name: string; value: number; detail: string }[];
  unit: string;
  selected: string;
  onSelect: (name: string) => void;
}) {
  const max = Math.max(1, ...rows.map((row) => row.value));
  if (rows.length === 0) return <p className="mt-4 text-sm text-black/65">No rows in this snapshot for that filter.</p>;
  return (
    <div className="mt-4 space-y-2">
      {rows.map((row) => (
        <button
          key={row.name}
          type="button"
          aria-pressed={selected === row.name}
          title={`${row.name}: ${row.value.toLocaleString()} ${unit}. ${row.detail}`}
          onClick={() => onSelect(row.name)}
          className={`grid w-full grid-cols-[minmax(105px,170px)_1fr_auto] items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-black/5 ${selected === row.name ? "bg-[#1e6b3a]/10 ring-1 ring-[#1e6b3a]/30" : ""}`}
        >
          <span className="font-semibold">{row.name}</span>
          <span className="h-4 overflow-hidden rounded-full bg-black/5">
            <span className="block h-full rounded-full" style={{ width: `${Math.max(2, (row.value / max) * 100)}%`, background: GREEN }} />
          </span>
          <span className="whitespace-nowrap font-bold">{row.value.toLocaleString()} {unit}</span>
          <span className="col-start-2 text-xs text-black/55">{row.detail}</span>
        </button>
      ))}
    </div>
  );
}

function VesselExplorer({
  port, selectedPort, onPort, filters, onFilters, shownMovements,
  selectedCommodity, onCommodity,
}: {
  port?: PortInfo;
  selectedPort: string;
  onPort: (name: string) => void;
  filters: MovementFilters;
  onFilters: (filters: MovementFilters) => void;
  shownMovements: typeof movements;
  selectedCommodity: string;
  onCommodity: (name: string) => void;
}) {
  const [dimension, setDimension] = useState<"Port" | "Company" | "Commodity">("Port");
  const companiesInScope = port ? port.companies : companies;
  const dimensionRows = dimension === "Port"
    ? ports.filter((row) => row.lineup > 0).sort((a, b) => b.lineup - a.lineup)
        .map((row) => ({ name: row.name, value: row.lineup, detail: `${row.ships} ships booked · estimated lineup` }))
    : dimension === "Company"
      ? [...companiesInScope].sort((a, b) => b.lineup - a.lineup)
          .map((row) => ({ name: row.name, value: row.lineup, detail: port ? `booked at ${port.name}` : `${Math.round((row.lineup / capacityOf(row.name)) * 100)}% of company capacity` }))
      : commodities.map((row) => ({ name: row.name, value: row.lineup, detail: `estimated split · ${row.draw}% of ${row.stocks.toLocaleString()}k t stocks` }));
  const selectedDimension = dimension === "Port" ? selectedPort : dimension === "Company" ? filters.company : selectedCommodity;
  const timeRows = groupSum(shownMovements, (row) => row.date, (row) => movementKt(row.tonnes))
    .sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }))
    .map((row) => ({ name: row.name, value: row.value, detail: `${row.count} movement${row.count === 1 ? "" : "s"} · estimated tonnes` }));
  const commodity = commodities.find((row) => row.name === selectedCommodity) ?? commodities[0];
  const portMix = port?.mix.find(([name]) => name === selectedCommodity);
  const totalKt = shownMovements.reduce((sum, row) => sum + movementKt(row.tonnes), 0);
  const verified = shownMovements.filter((row) => row.tag === "Verified grain").length;
  const options = (values: string[], all: string) => [all, ...[...new Set(values)].sort((a, b) => a.localeCompare(b))];

  return (
    <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">Explore the lineup</h2>
      <p className="mt-1 text-sm text-black/65">
        Switch the chart by port, company or commodity, then filter the ship
        movements below. Commodity lineup is the labelled estimate already
        explained on this page; individual ships are not assigned a commodity
        unless a source names it.
      </p>

      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Chart grouping">
        {(["Port", "Company", "Commodity"] as const).map((name) => (
          <button key={name} type="button" aria-pressed={dimension === name} onClick={() => setDimension(name)}
            className={dimension === name ? "rounded-full bg-[#1d5c33] px-3 py-1.5 text-sm font-semibold text-white" : "rounded-full border border-black/15 bg-white/80 px-3 py-1.5 text-sm text-black/70"}>
            By {name.toLowerCase()}
          </button>
        ))}
      </div>
      <ClickableBars
        rows={dimensionRows}
        unit="k t"
        selected={selectedDimension}
        onSelect={(name) => {
          if (dimension === "Port") {
            onPort(name);
            onFilters({ company: "All companies", tag: "All certainty tiers", activity: "All activity", date: "All dates" });
          } else if (dimension === "Company") {
            onFilters({ ...filters, company: filters.company === name ? "All companies" : name });
          } else {
            onCommodity(name);
          }
        }}
      />
      <p className="mt-3 rounded-lg bg-white/70 p-3 text-sm text-black/70">
        <strong>{commodity.name}:</strong> {commodity.lineup}k t estimated lineup against {commodity.stocks.toLocaleString()}k t stocks ({commodity.draw}% draw).
        {port && portMix ? ` At ${port.name}, the computed mix is ${Math.round(portMix[1] * 100)}%${port.lineup > 0 ? `, about ${Math.round(port.lineup * portMix[1])}k t of the booked lineup (estimate)` : ""}.` : ""}
        {port && !portMix ? ` ${commodity.name} is not in ${port.name}'s computed mix shown above.` : ""}
      </p>

      <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <FilterSelect label="Company" value={filters.company}
          options={options(movements.map((row) => movementCompany(row.detail)), "All companies")}
          onChange={(company) => onFilters({ ...filters, company })} />
        <FilterSelect label="Activity" value={filters.activity}
          options={options(movements.map((row) => movementActivity(row.detail)), "All activity")}
          onChange={(activity) => onFilters({ ...filters, activity })} />
        <FilterSelect label="Certainty" value={filters.tag}
          options={options(movements.map((row) => row.tag), "All certainty tiers")}
          onChange={(tag) => onFilters({ ...filters, tag })} />
        <FilterSelect label="Date" value={filters.date}
          options={options(movements.map((row) => row.date), "All dates")}
          onChange={(date) => onFilters({ ...filters, date })} />
      </div>

      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        <div className="rounded-xl bg-white/75 p-4"><div className="text-2xl font-bold">{shownMovements.length}</div><div className="text-sm text-black/60">movements shown</div></div>
        <div className="rounded-xl bg-white/75 p-4"><div className="text-2xl font-bold">~{totalKt}k t</div><div className="text-sm text-black/60">estimated tonnes shown</div></div>
        <div className="rounded-xl bg-white/75 p-4"><div className="text-2xl font-bold">{verified}</div><div className="text-sm text-black/60">verified grain</div></div>
      </div>

      <h3 className="mt-6 text-base font-semibold">Estimated tonnes by movement date</h3>
      <ClickableBars rows={timeRows} unit="k t" selected={filters.date}
        onSelect={(date) => onFilters({ ...filters, date: filters.date === date ? "All dates" : date })} />
      <button type="button" className="mt-4 rounded-full border border-black/15 bg-white/80 px-3 py-1.5 text-sm"
        onClick={() => { onPort("All ports"); onFilters({ company: "All companies", tag: "All certainty tiers", activity: "All activity", date: "All dates" }); }}>
        Reset explorer filters
      </button>
    </section>
  );
}

function RegionalStocksExplorer() {
  const regionNames = Object.keys(REGIONAL_STOCKS);
  const [selected, setSelected] = useState<string[]>(regionNames);
  const [range, setRange] = useState(52);
  const colors: Record<string, string> = { "Thunder Bay": GREEN, "Bay & Lakes": GOLD, "St. Lawrence": "#2e6d8a" };
  const shown = regionNames.filter((name) => selected.includes(name));
  const series = shown.map((name) => ({
    name,
    color: colors[name],
    values: lastRange(REGIONAL_STOCKS[name].values, range),
    width: 2.5,
  }));
  const yMax = Math.max(100, Math.ceil(Math.max(...series.flatMap((row) => row.values), 0) / 100) * 100);
  const startIndex = 52 - range;
  const dateLabel = (index: number) => new Date(Date.UTC(2025, 11, 14 + index * 7))
    .toLocaleDateString("en-CA", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
  const ticks: [number, string][] = range === 52
    ? WEEK_TICKS
    : [[0, dateLabel(startIndex)], [Math.floor((range - 1) / 2), dateLabel(startIndex + Math.floor((range - 1) / 2))], [range - 1, dateLabel(51)]];

  return (
    <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">Compare regional stocks over time</h2>
      <p className="mt-1 text-sm text-black/65">
        Published weekly terminal stocks, all grains, by region. These are
        regional totals, not a single port&rsquo;s stocks.
      </p>
      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Regions">
        {regionNames.map((name) => (
          <button key={name} type="button" aria-pressed={selected.includes(name)}
            onClick={() => setSelected(selected.includes(name) ? selected.filter((row) => row !== name) : [...selected, name])}
            className={selected.includes(name) ? "rounded-full bg-[#1d5c33] px-3 py-1.5 text-sm font-semibold text-white" : "rounded-full border border-black/15 bg-white/80 px-3 py-1.5 text-sm text-black/70"}>
            {name}
          </button>
        ))}
        {[13, 26, 52].map((weeks) => (
          <button key={weeks} type="button" aria-pressed={range === weeks} onClick={() => setRange(weeks)}
            className={range === weeks ? "rounded-full bg-[#c19a2e] px-3 py-1.5 text-sm font-semibold text-black" : "rounded-full border border-black/15 bg-white/80 px-3 py-1.5 text-sm text-black/70"}>
            {weeks} weeks
          </button>
        ))}
      </div>
      {series.length > 0 ? (
        <WeeklyLineChart
          ariaLabel="Line chart comparing weekly regional grain stocks"
          yMax={yMax}
          ticks={ticks}
          series={series}
        />
      ) : <p className="mt-4 text-sm text-black/65">Choose at least one region.</p>}
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        {shown.map((name) => {
          const values = REGIONAL_STOCKS[name].values;
          const latest = values[values.length - 1];
          const change = latest - values[values.length - 5];
          return (
            <div key={name} className="rounded-xl bg-white/75 p-4 text-sm">
              <div className="font-bold">{name}</div>
              <div className="mt-1 text-xl font-bold">{latest}k t</div>
              <div className="text-black/60">{change >= 0 ? "+" : ""}{change}k t over four weeks · {sharePercent(latest, shown.reduce((sum, region) => sum + REGIONAL_STOCKS[region].values[51], 0)).toFixed(0)}% of shown regions</div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function PortPanel({ port }: { port: PortInfo }) {
  const split = port.mix
    .map(([name, share]) => ({ name, share, kt: Math.round(port.lineup * share) }))
    .filter((s) => s.share >= 0.02);
  return (
    <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">{port.name}</h2>
      <p className="mt-1 text-sm text-black/65">
        {port.lineup > 0
          ? `About ${port.lineup}k t booked to load on ${port.ships} ships in the next 14 days, estimated from vessel size.`
          : "No loadings booked at this port in the current snapshot."}
      </p>
      {port.history && (
        <p className="mt-3 text-sm leading-relaxed text-black/70">{port.history}</p>
      )}
      <div className="mt-4 space-y-2">
        {split.map((s) => (
          <div key={s.name} className="flex items-center gap-3 text-sm">
            <span className="w-32 shrink-0 font-medium">{s.name}</span>
            <span className="h-3.5 flex-1 overflow-hidden rounded-full bg-black/5">
              <span
                className="block h-full rounded-full"
                style={{ width: `${Math.round(s.share * 100)}%`, background: GREEN }}
              />
            </span>
            <span className="w-24 shrink-0 text-right text-black/65">
              {Math.round(s.share * 100)}%
              {port.lineup > 0 ? ` · ~${s.kt}k t est.` : ""}
            </span>
          </div>
        ))}
      </div>
      <p className="mt-3 text-xs leading-relaxed text-black/55">
        Commodity mix computed from published tonnes: {port.mixBasis}
        {port.lineup > 0
          ? " Tonnes shown are that mix applied to the booked lineup — an estimate, since ships rarely name their commodity."
          : ""}
      </p>
      {port.name === "Johnstown" && <JohnstownHistory />}
      <RegionalStocks portName={port.name} />
    </section>
  );
}

export default function VesselFlowsPage() {
  const [selected, setSelected] = useState<string>("All ports");
  const [filters, setFilters] = useState<MovementFilters>({
    company: "All companies", tag: "All certainty tiers", activity: "All activity", date: "All dates",
  });
  const [selectedCommodity, setSelectedCommodity] = useState("Corn");
  const port = ports.find((p) => p.name === selected);
  const shownMovements = useMemo(() => movements.filter((m) =>
    (!port || m.ports.includes(port.name)) &&
    (filters.company === "All companies" || movementCompany(m.detail) === filters.company) &&
    (filters.tag === "All certainty tiers" || m.tag === filters.tag) &&
    (filters.activity === "All activity" || movementActivity(m.detail) === filters.activity) &&
    (filters.date === "All dates" || m.date === filters.date)
  ), [port, filters]);
  const companyRows: CompanyRow[] = port
    ? port.companies.map((c) => {
        const capacity = capacityOf(c.name);
        return {
          name: c.name,
          lineup: c.lineup,
          capacity,
          draw: capacity > 0 ? Math.round((c.lineup / capacity) * 100) : 0,
          read: `at ${port.name}, against total company capacity`,
        };
      })
    : companies;

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Research / Vessel Flows</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Great Lakes Vessel Flows &amp; Lineup Pressure
      </h1>
      <p className="mt-2 text-sm text-black/65">
        Ships booked to load at grain terminals are demand made visible — days before
        the grain moves. We track vessel lineups at 39 Great Lakes / St. Lawrence
        grain terminals and compare them with official weekly stocks.
        Lineup pressure is our summary of vessel bookings versus stocks.
        Snapshot as of {AS_OF}; Seaway acceptance ended December 24, 2026,
        reopening targeted March 22, 2027.
      </p>

      <div className="mt-6 flex flex-wrap gap-2" role="group" aria-label="Filter by port">
        {["All ports", ...ports.map((p) => p.name).sort((a, b) => a.localeCompare(b))].map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={selected === name}
            onClick={() => setSelected(name)}
            className={
              selected === name
                ? "rounded-full bg-[#1d5c33] px-3 py-1.5 text-sm font-semibold text-white"
                : "rounded-full border border-black/15 bg-white/80 px-3 py-1.5 text-sm text-black/70 hover:border-black/40"
            }
          >
            {name}
          </button>
        ))}
      </div>

      {port && <PortPanel port={port} />}

      <VesselExplorer
        port={port}
        selectedPort={selected}
        onPort={setSelected}
        filters={filters}
        onFilters={setFilters}
        shownMovements={shownMovements}
        selectedCommodity={selectedCommodity}
        onCommodity={setSelectedCommodity}
      />

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">How this data is built</h2>
        <p className="mt-1 text-sm text-black/65">Ship-tracking positions and port schedules, checked against mapped grain-terminal docks every two hours.</p>
        <SystemDiagram />
        <p className="mt-3 text-xs text-black/50">
          Fertilizer and steel docks in Hamilton are exclusion zones and tankers are
          filtered out, so non-grain ships never enter these numbers. Company shown
          is the terminal operator — the grain owner/shipper is not published and
          is never claimed.
        </p>
      </section>

      <section id="cgc-stocks" className="mt-8 scroll-mt-24 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Loading lineup vs visible stocks, by commodity</h2>
        <p className="mt-1 text-sm text-black/65">Grain booked to load on ships in the next 14 days, set against grain currently in store from official weekly stocks.</p>
        <LineupVsStocksChart selected={selectedCommodity} onSelect={setSelectedCommodity} />
        <ul className="mt-2 space-y-1 text-sm text-black/70">
          {commodities.map((c) => (
            <li key={c.name}><strong>{c.name}:</strong> {c.read}.</li>
          ))}
        </ul>
        <p className="mt-3 text-sm">
          <Link href="/research/cgc-stocks" className="font-semibold text-field-800 underline underline-offset-2 hover:text-field-600">
            Explore the full CGC stocks archive — charts by region, grain and week back to 2013
          </Link>
        </p>
        <p className="mt-3 text-xs leading-relaxed text-black/55">
          Ships rarely name their commodity, so the roughly 55k t total lineup
          is split by computed regional mix shares from published tonnes:
          Johnstown soybeans 53% / corn 36% / wheat 12% (port receipts,
          2015–25); Thunder Bay wheat 47% / canola 29% (Prairie production,
          2021–25 average); Ontario ports corn 58% / soybeans 24% / wheat
          17% (provincial production, 2021–25 average); St. Lawrence ports
          wheat 59% / corn 16% / soybeans 11% / canola 7% (2025 Seaway
          grain traffic). About 4k t of the lineup falls to barley, oats and other grains.
          Lineup tonnes are rounded to the nearest 5k t; the split is an
          estimate, the stocks are published figures.
        </p>
      </section>

      <RegionalStocksExplorer />

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Which company chases grain first</h2>
        <p className="mt-1 text-sm text-black/65">Each company&rsquo;s booked ship loadings as a share of its storage capacity — the highest is likeliest to bid up first.</p>
        <CompanyDrawChart rows={companyRows} selected={filters.company} onSelect={(company) => setFilters({ ...filters, company })} />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Recent and booked movements</h2>
        <p className="mt-1 text-sm text-black/65">Individual ships loading or unloading at grain terminals, filtered by the explorer above; tonnes are estimates.</p>
        <MovementTimeline rows={shownMovements} />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Export pace vs outlook</h2>
        <p className="mt-1 text-sm text-black/65">Exports shipped so far this crop year against the expected season total, from official weekly export figures.</p>
        <PaceChart />
      </section>

      <GrainTrackerPanel />

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Certainty tiers</h2>
        <p className="mt-1 text-sm text-black/65">How sure we are that each ship is carrying grain, based on what the available reports actually say.</p>
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-black/70">
          <li><strong>Verified grain</strong> — a public report states the vessel is carrying grain; the commodity is named only when a report names it.</li>
          <li><strong>Very likely</strong> — vessel loading/unloading at a grain-terminal berth (geofence dwell + draught change), cargo not named.</li>
          <li><strong>Unknown dry bulk</strong> — could be potash, coal, salt or aggregates; held out of grain totals.</li>
          <li>Tonnages are <strong>estimates</strong> from vessel size and Seaway draft, labelled as such. Allocated commodity splits use regional shipment shares — direction, not manifest data.</li>
          <li>Loadings were pulled forward ahead of the Dec 24 Seaway cutoff; export pull now drops until reopening, and carry pays storage over winter.</li>
        </ul>
        <p className="mt-4 text-xs text-black/50">
          Built from ship-tracking positions, port schedules, official weekly
          grain statistics and public market reports. Directional market information,
          not a price forecast and not trading or marketing advice.
        </p>
      </section>

      <p className="mt-8">
        <Link href="/research" className="inline-flex rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40">
          Back to research
        </Link>
      </p>
    </main>
  );
}
