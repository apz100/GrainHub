import Link from "next/link";

// TODO(vessel-flows): replace this static snapshot with an API feed from the
// terminal-geofence ledger pipeline (real lineup/stocks numbers, no index score)
// (~/workspace/grain-platform/terminal-geofences/). v2 adds charts; dated snapshot.
const AS_OF = "December 15, 2026";

// Lineup split by commodity is estimated: total booked lineup (about 352k t)
// allocated by computed regional mix shares from published tonnes (see small
// print under the chart). Stocks are published weekly figures by commodity.
const commodities = [
  { name: "Corn", lineup: 85, stocks: 185, draw: 46, pace: "—", read: "Tightest — estimated corn lineup is close to half of visible corn stocks ahead of the Dec 24 cutoff" },
  { name: "Soybeans", lineup: 45, stocks: 505, draw: 9, pace: "Terminal shipments +129% week over week", read: "Comfortable on stocks — heavy shipment pace, but the estimated lineup is under a tenth of stocks and the crop is big (+14% YoY)" },
  { name: "Wheat", lineup: 160, stocks: 2724, draw: 6, pace: "Exports +9.9% crop-year", read: "Biggest estimated lineup, but stocks are deep" },
  { name: "Canola", lineup: 35, stocks: 1282, draw: 3, pace: "Exports −51% week over week; deliveries +22% crop-year", read: "Thin estimated lineup against heavy deliveries" },
];

const companies = [
  { name: "P&H", lineup: 160, capacity: 253, draw: 63, read: "Tightest — most likely to bid up to fill ships" },
  { name: "G3", lineup: 70, capacity: 413, draw: 17, read: "Firm" },
  { name: "Superior Elevator", lineup: 25, capacity: 176, draw: 14, read: "Firm" },
  { name: "Bunge", lineup: 65, capacity: 625, draw: 10, read: "Comfortable" },
  { name: "Richardson", lineup: 32, capacity: 677, draw: 5, read: "Comfortable" },
];

const pace = [
  { name: "Soybeans", shipped: 38, elapsed: 25, read: "Well ahead — buyers chasing" },
  { name: "Wheat", shipped: 38, elapsed: 35, read: "Ahead of pace" },
  { name: "Canola", shipped: 34, elapsed: 35, read: "On pace" },
];

// Recent movements from the vessel ledger (Dec 9–20 window, snapshot Dec 15).
const movements = [
  { date: "Dec 15", vessel: "Ontario Venture", detail: "Loading · P&H Hamilton", tag: "Verified grain", tonnes: "~15k t" },
  { date: "Dec 15", vessel: "Federal Champlain", detail: "Loading for export · P&H Hamilton", tag: "Verified grain", tonnes: "~20k t" },
  { date: "Dec 15", vessel: "CSL Welland", detail: "Loading · Bunge Montreal (berth 56)", tag: "Very likely", tonnes: "~25k t" },
  { date: "Dec 15", vessel: "Lubie", detail: "Loading · Bunge Thunder Bay", tag: "Very likely", tonnes: "~20k t" },
  { date: "Dec 15", vessel: "G3 Marquis", detail: "Loading · Superior Elevator, Thunder Bay", tag: "Very likely", tonnes: "~25k t" },
  { date: "Dec 15", vessel: "Saginaw", detail: "Discharging · Richardson, Thunder Bay", tag: "Very likely", tonnes: "~15k t" },
  { date: "Dec 15", vessel: "Kathy McKeil", detail: "Discharging · ADM Windsor, ex-Thunder Bay", tag: "Very likely", tonnes: "~15k t" },
  { date: "Dec 16", vessel: "Baie Comeau", detail: "P&H Hamilton → P&H Quebec City", tag: "Verified grain", tonnes: "~25k t" },
  { date: "Dec 16", vessel: "Federal Barents", detail: "Loading · G3 Hamilton", tag: "Verified grain", tonnes: "~20k t" },
  { date: "Dec 18", vessel: "Axion Esti", detail: "Discharging · G3 Quebec City", tag: "Very likely", tonnes: "~20k t" },
  { date: "Dec 19", vessel: "Shoveler", detail: "Loading for export · P&H Quebec City", tag: "Very likely", tonnes: "~15k t" },
  { date: "Dec 20", vessel: "Federal Yukina", detail: "Loading for export · P&H Quebec City", tag: "Very likely", tonnes: "~20k t" },
];

const GREEN = "#1e6b3a";
const GOLD = "#c19a2e";
const PALE = "#d9e4d5";

/** Lineup (dark) drawn against stocks (pale), per commodity. Bar length = tonnes,
 *  scaled per row to that commodity's stocks so the draw share is what you see. */
function LineupVsStocksChart() {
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
          <g key={c.name}>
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

function CompanyDrawChart() {
  const W = 720, rowH = 52, labelW = 150, chartW = W - labelW - 170;
  return (
    <svg viewBox={`0 0 ${W} ${companies.length * rowH + 8}`} className="mt-4 w-full" role="img"
      aria-label="Horizontal bar chart: company lineup as a share of licensed capacity">
      {companies.map((c, i) => {
        const y = 4 + i * rowH;
        const w = Math.max(4, (c.draw / 100) * chartW);
        return (
          <g key={c.name}>
            <text x={labelW - 10} y={y + 20} fontSize={14} fontWeight={600} textAnchor="end" fill="#222">{c.name}</text>
            <rect x={labelW} y={y} width={chartW} height={24} fill="#eee7d6" rx={5} />
            <rect x={labelW} y={y} width={w} height={24} fill={c.draw >= 40 ? "#b34724" : c.draw >= 14 ? GOLD : GREEN} rx={5} />
            <text x={labelW + w + 10} y={y + 18} fontSize={15} fontWeight={700} fill="#222">{c.draw}%</text>
            <text x={labelW} y={y + 42} fontSize={12} fill="#666">
              {c.lineup}k t lineup / {c.capacity}k t capacity · {c.read}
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
    { title: "2 · Geofence the docks", body: "39 grain terminals mapped. Ship tied up inside a terminal's radius = at that company's dock. Draught rising = loading, falling = discharging." },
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

function MovementTimeline() {
  return (
    <ol className="relative mt-5 space-y-4 border-l-2 border-black/10 pl-5">
      {movements.map((m, i) => (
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



export default function VesselFlowsPage() {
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
        Lineup pressure is our summary of vessel bookings versus stocks — it is
        not a basis quote. Basis is cash minus futures, in $/bu; see cash bids.
        Snapshot as of {AS_OF}; Seaway acceptance ends December 24, 2026,
        reopening targeted March 22, 2027.
      </p>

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

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Loading lineup vs visible stocks, by commodity</h2>
        <p className="mt-1 text-sm text-black/65">Grain booked to load on ships in the next 14 days, set against grain currently in store from official weekly stocks.</p>
        <LineupVsStocksChart />
        <ul className="mt-2 space-y-1 text-sm text-black/70">
          {commodities.map((c) => (
            <li key={c.name}><strong>{c.name}:</strong> {c.read}.</li>
          ))}
        </ul>
        <p className="mt-3 text-xs leading-relaxed text-black/55">
          Ships rarely name their commodity, so the roughly 352k t total lineup
          is split by computed regional mix shares from published tonnes:
          Johnstown soybeans 53% / corn 36% / wheat 12% (port receipts,
          2015–25); Thunder Bay wheat 47% / canola 29% (Prairie production,
          2021–25 average); Ontario ports corn 58% / soybeans 24% / wheat
          17% (provincial production, 2021–25 average); St. Lawrence ports
          wheat 59% / corn 16% / soybeans 11% / canola 7% (2025 Seaway
          grain traffic). About 25k t of the lineup falls to other grains.
          Lineup tonnes are rounded to the nearest 5k t; the split is an
          estimate, the stocks are published figures.
        </p>
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Which company chases grain first</h2>
        <p className="mt-1 text-sm text-black/65">Each company&rsquo;s booked ship loadings as a share of its storage capacity — the highest is likeliest to bid up first.</p>
        <CompanyDrawChart />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Recent and booked movements</h2>
        <p className="mt-1 text-sm text-black/65">Individual ships loading or unloading at grain terminals, from ship-tracking positions and port schedules; tonnes are estimates.</p>
        <MovementTimeline />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Export pace vs outlook</h2>
        <p className="mt-1 text-sm text-black/65">Exports shipped so far this crop year against the expected season total, from official weekly export figures.</p>
        <PaceChart />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Certainty tiers</h2>
        <p className="mt-1 text-sm text-black/65">How sure we are that each ship is carrying grain, based on what the available reports actually say.</p>
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-black/70">
          <li><strong>Verified grain</strong> — a public report states the vessel is carrying grain; the commodity is named only when a report names it.</li>
          <li><strong>Very likely</strong> — vessel loading/unloading at a grain-terminal berth (geofence dwell + draught change), cargo not named.</li>
          <li><strong>Unknown dry bulk</strong> — could be potash, coal, salt or aggregates; held out of grain totals.</li>
          <li>Tonnages are <strong>estimates</strong> from vessel size and Seaway draft, labelled as such. Allocated commodity splits use regional shipment shares — direction, not manifest data.</li>
          <li>Loadings are pulled forward ahead of the Dec 24 Seaway cutoff; export pull then drops until reopening, and carry pays storage over winter.</li>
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
