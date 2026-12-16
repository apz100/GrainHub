import Link from "next/link";

// Static snapshot Dec 15, 2026 from free public rail sources pulled into
// ~/workspace/grain-data/rail/. Only numbers actually pulled; gaps labelled.
const AS_OF = "December 15, 2026";
const GREEN = "#1e6b3a"; const GOLD = "#c19a2e"; const PALE = "#d9e4d5"; const BROWN = "#b0894a";

// One railway, crop week 18 (Nov 29-Dec 5, 2026): tonnes by destination.
const destinations = [
  { name: "Vancouver", kt: 372 }, { name: "Thunder Bay", kt: 165 },
  { name: "U.S. destinations", kt: 155 }, { name: "Western Canada", kt: 12 },
  { name: "Eastern Canada", kt: 9 },
];

// Western division monthly carloadings by commodity, thousand metric tonnes,
// Oct 2024 - Sep 2026 (official monthly statistics).
const months = ["Oct 24","Nov","Dec","Jan 25","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct 25","Nov","Dec","Jan 26","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep 26"];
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

function BarChart({ rows, unit, max }: { rows: { name: string; value: number }[]; unit: string; max: number }) {
  const W = 720, rowH = 44, labelW = 150, chartW = W - labelW - 110;
  return (
    <svg viewBox={`0 0 ${W} ${rows.length * rowH + 40}`} className="mt-4 w-full" role="img" aria-label={`Bar chart in ${unit}`}>
      {[0, 0.25, 0.5, 0.75, 1].map((f) => (
        <g key={f}>
          <line x1={labelW + chartW * f} y1={4} x2={labelW + chartW * f} y2={rows.length * rowH} stroke="#e3e8e3" />
          <text x={labelW + chartW * f} y={rows.length * rowH + 18} fontSize={11} fill="#666" textAnchor="middle">{Math.round(max * f).toLocaleString()}</text>
        </g>
      ))}
      <text x={labelW + chartW / 2} y={rows.length * rowH + 36} fontSize={11} fill="#666" textAnchor="middle">{unit}</text>
      {rows.map((r, i) => (
        <g key={r.name}>
          <text x={labelW - 8} y={i * rowH + 24} fontSize={13} fill="#333" textAnchor="end">{r.name}</text>
          <rect x={labelW} y={i * rowH + 8} width={Math.max(2, (r.value / max) * chartW)} height={22} rx={4} fill={i === 0 ? GREEN : PALE} />
          <text x={labelW + (r.value / max) * chartW + 8} y={i * rowH + 24} fontSize={13} fontWeight={700} fill="#1e6b3a">{r.value.toLocaleString()}</text>
        </g>
      ))}
    </svg>
  );
}

function LineChart() {
  const W = 720, H = 280, L = 56, B = 34, T = 14, max = 3500;
  const pw = W - L - 16, ph = H - B - T;
  const X = (i: number) => L + (i * pw) / (months.length - 1);
  const Y = (v: number) => T + ph - (v / max) * ph;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mt-4 w-full" role="img" aria-label="Monthly western rail carloadings by commodity, thousand metric tonnes">
      {[0, 1000, 2000, 3000].map((g) => (
        <g key={g}>
          <line x1={L} y1={Y(g)} x2={W - 16} y2={Y(g)} stroke="#e3e8e3" />
          <text x={L - 6} y={Y(g) + 4} fontSize={11} fill="#666" textAnchor="end">{g.toLocaleString()}</text>
        </g>
      ))}
      <text x={16} y={T + ph / 2} fontSize={11} fill="#666" textAnchor="middle" transform={`rotate(-90 16 ${T + ph / 2})`}>thousand metric tonnes</text>
      {months.map((m, i) => i % 3 === 0 ? (
        <text key={m + i} x={X(i)} y={H - 10} fontSize={11} fill="#666" textAnchor="middle">{m}</text>
      ) : null)}
      {series.map((s) => (
        <g key={s.name}>
          <polyline points={s.values.map((v, i) => `${X(i).toFixed(0)},${Y(v).toFixed(0)}`).join(" ")} fill="none" stroke={s.color} strokeWidth={2.5} />
          <circle cx={X(s.values.length - 1)} cy={Y(s.values[s.values.length - 1])} r={3.5} fill={s.color} />
        </g>
      ))}
    </svg>
  );
}

export default function RailFlowsPage() {
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-sm"><Link href="/research" className="underline">Research</Link> · Rail Flows</p>
      <h1 className="mt-2 text-3xl font-bold">Rail Grain Flows</h1>
      <p className="mt-2 text-black/70">Grain moving by rail across North America — weekly destination tonnes, monthly commodity carloadings and port unloads. Snapshot {AS_OF}.</p>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Where the grain went this week</h2>
        <p className="mt-1 text-sm text-black/65">One major railway, crop week 18 (Nov 29–Dec 5): 713 thousand metric tonnes total, its highest week 18 on record, ninth straight week over 600.</p>
        <BarChart rows={destinations.map((d) => ({ name: d.name, value: d.kt }))} unit="thousand metric tonnes" max={400} />
        <p className="mt-2 text-sm text-black/65">Vancouver takes half; Thunder Bay is the Great Lakes feed. Eastern Canada is a rounding error by rail — Ontario grain mostly moves by truck and vessel.</p>
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Monthly carloadings by commodity</h2>
        <p className="mt-1 text-sm text-black/65">Western division grain loaded into rail cars each month, from official monthly statistics (latest month September 2026).</p>
        <div className="mt-3 flex flex-wrap gap-4 text-sm">
          {series.map((s) => <span key={s.name}><span style={{ color: s.color }}>■</span> {s.name}</span>)}
        </div>
        <LineChart />
        <p className="mt-2 text-sm text-black/65">Wheat dominates every month. Last 12 months vs prior: wheat 31.5 vs 29.7 million tonnes, canola 10.8 vs 9.1, other cereals 8.8 vs 6.7 — rail grain is growing across the board.</p>
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Cars unloaded at ports</h2>
        <p className="mt-1 text-sm text-black/65">Grain cars unloaded at export terminals in week 17 (Nov 23–29), from the weekly grain handling monitor.</p>
        <BarChart rows={unloads.map((u) => ({ name: u.name, value: u.cars }))} unit="rail cars unloaded" max={8000} />
        <p className="mt-2 text-sm text-black/65">Thunder Bay unloads down 35% year over year that week — late-season lake program winding down. Crop-year terminal shipments: Vancouver 10.1, Thunder Bay 3.4, Prince Rupert 1.6 million tonnes.</p>
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">The wider picture</h2>
        <p className="mt-1 text-sm text-black/65">Combined western grain by both major railways: nearly 1.5 million tonnes in crop week 17, 22.9 million crop-year to date, 15% above the three-year average. U.S. grain carloads were 22,218 in the week ending Dec 5, down from a year earlier.</p>
        <p className="mt-2 text-sm text-black/65">What is not public: per-train or per-elevator commodity, and most Ontario rail grain. Weekly figures here are railway-reported; monthly figures are official statistics with a lag. Vessel movements are on the <Link href="/research/vessel-flows" className="underline">vessel flows page</Link>.</p>
      </section>
    </main>
  );
}
