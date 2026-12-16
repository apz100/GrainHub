import Link from "next/link";

// TODO(vessel-flows): replace this static snapshot with an API feed from the
// terminal-geofence ledger pipeline (real lineup/stocks numbers, no index score)
// (~/workspace/grain-platform/terminal-geofences/). v2 adds charts; dated snapshot.
const AS_OF = "December 15, 2026";

const commodities = [
  { name: "Corn", lineup: 67, stocks: 185, draw: 36, pace: "—", read: "Lineup is over a third of visible stocks ahead of the Dec 24 cutoff" },
  { name: "Soybeans", lineup: 105, stocks: 505, draw: 21, pace: "Terminal shipments +129% week over week", read: "Heavy loadings; big crop (+14% YoY) caps how tight it gets" },
  { name: "Wheat", lineup: 164, stocks: 2724, draw: 6, pace: "Exports +9.9% crop-year", read: "Biggest lineup, but stocks are deep" },
  { name: "Canola", lineup: 16, stocks: 1282, draw: 1, pace: "Exports −51% week over week; deliveries +22% crop-year", read: "Thin lineup against heavy deliveries" },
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
      aria-label="Bar chart: loading lineup versus CGC stocks by commodity, with draw percentage">
      <rect x={labelW} y={2} width={14} height={10} fill={GREEN} rx={2} />
      <text x={labelW + 20} y={11} fontSize={12} fill="#444">Lineup booked to load, next 14 days (est.)</text>
      <rect x={labelW + 320} y={2} width={14} height={10} fill={PALE} rx={2} />
      <text x={labelW + 340} y={11} fontSize={12} fill="#444">CGC visible stocks</text>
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
    { title: "1 · Watch the ships", body: "AIS positions every 2 hours + Port of Quebec, Montreal and HOPA Hamilton schedules + Seaway board + BoatNerd reports." },
    { title: "2 · Geofence the docks", body: "39 grain terminals mapped. Ship tied up inside a terminal's radius = at that company's dock. Draught rising = loading, falling = discharging." },
    { title: "3 · Log the movement", body: "One ledger row per vessel: date, company at each end, commodity when a source names it, estimated tonnes, certainty tier." },
    { title: "4 · Compare to stocks", body: "Lineup booked to load vs CGC stocks and capacity. A high draw means the terminal needs grain before its ships arrive." },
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


/** Plain-English interpretation + provenance note under each data section. */
function Explain({ read, source }: { read: string; source: string }) {
  return (
    <div className="mt-3 grid gap-2 text-[13px] leading-relaxed sm:grid-cols-2">
      <p className="rounded-lg bg-white/70 p-3 text-black/70">
        <strong className="text-black/85">How to read this: </strong>{read}
      </p>
      <p className="rounded-lg bg-white/70 p-3 text-black/70">
        <strong className="text-black/85">Source / how it&apos;s built: </strong>{source}
      </p>
    </div>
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
        grain terminals and compare them with Canadian Grain Commission stocks.
        Lineup pressure is our summary of vessel bookings versus stocks — it is
        not a basis quote. Basis is cash minus futures, in $/bu; see cash bids.
        Snapshot as of {AS_OF}; Seaway acceptance ends December 24, 2026,
        reopening targeted March 22, 2027.
      </p>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">How this data is built</h2>
        <Explain
          read="Follow the four steps left to right: we watch ships, work out which company's dock each one is tied up at, log it as a movement, then set the booked loadings against grain in store. Everything else on this page comes out of that pipeline."
          source="Free AIS ship positions checked by a silent collector every 2 hours against geofences around 39 mapped grain terminals, cross-checked with Port of Quebec, Port of Montreal and HOPA Hamilton schedules, the Seaway transit board, and BoatNerd daily reports."
        />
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
        <p className="mt-1 text-sm text-black/65">
          Next-14-days loading lineup (estimated tonnes, allocated to commodities
          by each region&apos;s CGC shipment mix) against CGC visible stocks
          (week 18, ended Dec 6, 2026). The dark bar is the share of stocks the
          booked ships would draw.
        </p>
        <Explain
          read="The dark bar is how much of the grain currently in store the next 14 days of booked ships would take. A long dark bar (corn at 36%) means terminals need to pull in more grain to fill those ships, which is when bids tend to firm. A short bar (canola at 1%) means stocks easily cover the lineup. This is physical demand, not a basis quote."
          source="Lineup tonnes come from our vessel ledger — ships booked or tied up loading at grain terminals, estimated from vessel size and Seaway draft — allocated to commodities by each region's CGC shipment mix and labelled allocated, since the cargo on most vessels is not publicly named. Stocks are CGC Grain Statistics Weekly commercial stocks (week 18, ended Dec 6, 2026)."
        />
        <LineupVsStocksChart />
        <ul className="mt-2 space-y-1 text-sm text-black/70">
          {commodities.map((c) => (
            <li key={c.name}><strong>{c.name}:</strong> {c.read}.</li>
          ))}
        </ul>
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Which company chases grain first</h2>
        <p className="mt-1 text-sm text-black/65">
          14-day loading lineup as a share of licensed terminal capacity. A high
          draw means the terminal must bid up to fill its ships before the cutoff.
        </p>
        <Explain
          read="Each bar is a company's booked loadings as a share of its total licensed storage. The longest bar is the company with the most ship space to fill relative to its size — the one most likely to bid up first. P&H at 63% is well ahead of the rest, so its bids are the ones to watch into the Dec 24 cutoff."
          source="Lineup from the vessel ledger: a ship counts for the company whose terminal geofence it is tied up in (or booked at, per port schedules), with draught rising confirming loading. Capacity is CGC licensed storage. The company shown is the terminal operator — who owns or sold the grain is not published and is never claimed."
        />
        <CompanyDrawChart />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Recent and booked movements</h2>
        <p className="mt-1 text-sm text-black/65">
          From the vessel ledger (53 movements logged Dec 9–15). Green dot =
          verified grain, gold = very likely (grain-terminal berth, cargo not named).
          Tonnes are estimates.
        </p>
        <Explain
          read="Each line is one vessel movement: loading means grain going on, discharging means grain coming off. Green dots are verified grain — a source said so. Gold dots are very likely — the ship is working a grain-terminal berth but nobody has named the cargo. Tonnes are estimates, so read them as size, not manifest weight."
          source="Built daily from AIS geofence hits (ship inside a terminal radius at speed ~0, draught change showing load vs discharge), Port of Quebec / Montreal / HOPA expected-arrival schedules, and BoatNerd reports. Commodity is named only when a source names it; otherwise the movement is counted in the allocated regional mix above."
        />
        <MovementTimeline />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Export pace vs outlook</h2>
        <p className="mt-1 text-sm text-black/65">
          Cumulative exports as a share of the AAFC outlook, against the share of
          the crop year elapsed (CGC Grain Statistics Weekly, week 18).
        </p>
        <Explain
          read="Green bar longer than gold means exports are running ahead of the calendar — buyers are pulling grain faster than the season requires, which supports bids. Green shorter than gold means the program is behind and buyers can wait. Soybeans at 38% shipped with 25% of the year gone is the clearest pull on this page."
          source="Cumulative exports from CGC Grain Statistics Weekly (week 18) divided by the AAFC crop outlook for the season, compared with the share of the crop year elapsed. Shipments, not sales — grain counted when it loads, not when it is sold."
        />
        <PaceChart />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">How to read this — certainty tiers</h2>
        <Explain
          read="Every movement carries a tier so you know how much to trust it. Verified means a named source stated grain. Very likely means the ship is working a grain dock, which is strong evidence but not proof of cargo. Unknown dry bulk is kept out of the grain numbers entirely rather than guessed at."
          source="Tiers are assigned in the ledger when the movement is logged, from port-authority cargo fields (HOPA names GRAIN), BoatNerd terminal reports, company/watcher posts, and geofence dwell plus draught change. A tier is upgraded only when a named source confirms the cargo — never by inference alone."
        />
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-black/70">
          <li><strong>Verified grain</strong> — a named source (port authority, BoatNerd, company post) states the vessel is carrying grain; commodity named only when a source names it.</li>
          <li><strong>Very likely</strong> — vessel loading/unloading at a grain-terminal berth (geofence dwell + draught change), cargo not named.</li>
          <li><strong>Unknown dry bulk</strong> — could be potash, coal, salt or aggregates; held out of grain totals.</li>
          <li>Tonnages are <strong>estimates</strong> from vessel size and Seaway draft, labelled as such. Allocated commodity splits use CGC regional shipment shares — direction, not manifest data.</li>
          <li>Loadings are pulled forward ahead of the Dec 24 Seaway cutoff; export pull then drops until reopening, and carry pays storage over winter.</li>
        </ul>
        <p className="mt-4 text-xs text-black/50">
          Sources: AIS vessel positions, Port of Quebec / Port of Montreal / HOPA
          Hamilton schedules, BoatNerd daily reports, CGC Grain Statistics Weekly,
          Statistics Canada, Bank of Canada USD/CAD. Directional market information,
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
