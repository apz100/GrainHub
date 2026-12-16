import Link from "next/link";

// TODO(vessel-flows): replace this static snapshot with an API feed from the
// terminal-geofence ledger pipeline (real lineup/stocks numbers, no index score)
// (~/workspace/grain-platform/terminal-geofences/). v1 is a dated snapshot.
const AS_OF = "December 15, 2026";

const lineupRows = [
  { commodity: "Corn", lineup: "67k t", stocks: "185k t", draw: "36%", pace: "—", read: "Lineup is over a third of visible stocks ahead of the Dec 24 cutoff" },
  { commodity: "Soybeans", lineup: "105k t", stocks: "505k t", draw: "21%", pace: "Terminal shipments +129% week over week", read: "Heavy loadings; big crop (+14% YoY) caps how tight it gets" },
  { commodity: "Wheat", lineup: "164k t", stocks: "2,724k t", draw: "6%", pace: "Exports +9.9% crop-year", read: "Biggest lineup, but stocks are deep" },
  { commodity: "Canola", lineup: "16k t", stocks: "1,282k t", draw: "1%", pace: "Exports −51% week over week; deliveries +22% crop-year", read: "Thin lineup against heavy deliveries" },
];

const terminalRows = [
  { company: "P&H", lineup: "160k t", capacity: "253k t", draw: "63%", read: "Tightest — most likely to bid up to fill ships" },
  { company: "G3", lineup: "70k t", capacity: "413k t", draw: "17%", read: "Firm" },
  { company: "Superior Elevator", lineup: "25k t", capacity: "176k t", draw: "14%", read: "Firm" },
  { company: "Bunge", lineup: "65k t", capacity: "625k t", draw: "10%", read: "Comfortable" },
  { company: "Richardson", lineup: "32k t", capacity: "677k t", draw: "5%", read: "Comfortable" },
];

const paceRows = [
  { commodity: "Soybeans", shipped: "38%", elapsed: "25%", read: "Well ahead — buyers chasing" },
  { commodity: "Wheat", shipped: "38%", elapsed: "35%", read: "Ahead of pace" },
  { commodity: "Canola", shipped: "34%", elapsed: "35%", read: "On pace" },
];

function Table({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-black/10 text-xs uppercase tracking-wide text-black/50">
            {head.map((h) => (
              <th key={h} className="px-2 py-2">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b border-black/5">
              {row.map((cell, j) => (
                <td key={j} className={`px-2 py-2 ${j === 0 ? "font-medium" : ""}`}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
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
        grain terminals (AIS geofencing, port authority schedules, BoatNerd) and
        compare them with Canadian Grain Commission stocks and shipment pace.
        Lineup pressure is our summary of vessel bookings versus stocks — it is
        not a basis quote. Basis is cash minus futures, in $/bu; see cash bids. Snapshot as of {AS_OF}; Seaway
        acceptance ends December 24, 2026, reopening targeted March 22, 2027.
      </p>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Loading lineup vs visible stocks, by commodity</h2>
        <p className="mt-1 text-sm text-black/65">
          Next-14-days loading lineup (estimated tonnes, allocated to commodities
          by each region&apos;s CGC shipment mix) versus CGC visible stocks
          (week 18, ended Dec 6, 2026). Draw = lineup as a share of stocks.
        </p>
        <Table
          head={["Commodity", "Lineup (est.)", "CGC stocks", "Draw", "Shipment pace", "Read"]}
          rows={lineupRows.map((r) => [r.commodity, r.lineup, r.stocks, r.draw, r.pace, r.read])}
        />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Which company chases grain first</h2>
        <p className="mt-1 text-sm text-black/65">
          14-day loading lineup versus licensed terminal capacity. A high draw means
          the terminal must bid up to fill its ships. Company shown is the terminal
          operator — the grain owner/shipper is not published and is never claimed.
        </p>
        <Table
          head={["Company", "Lineup (est.)", "Licensed capacity", "Draw", "Read"]}
          rows={terminalRows.map((r) => [r.company, r.lineup, r.capacity, r.draw, r.read])}
        />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Export pace vs outlook</h2>
        <p className="mt-1 text-sm text-black/65">
          Cumulative exports as a share of the AAFC outlook, against the share of the
          crop year elapsed (CGC Grain Statistics Weekly, week 18 ended Dec 6, 2026).
        </p>
        <Table
          head={["Commodity", "Shipped", "Year elapsed", "Read"]}
          rows={paceRows.map((r) => [r.commodity, r.shipped, r.elapsed, r.read])}
        />
      </section>

      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">How to read this — certainty tiers</h2>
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
          Statistics Canada, Bank of Canada USD/CAD. This page is directional market
          information, not a price forecast and not trading or marketing advice.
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
