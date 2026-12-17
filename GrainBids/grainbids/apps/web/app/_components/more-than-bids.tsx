import Link from "next/link";

/**
 * "More than bids" reference page: every GrainBids data layer beyond
 * the cash board, grouped Prices / GrainTracker / Reports /
 * Demand & positioning. Moved off the homepage 2026-12-16 (Adam),
 * linked from the footer. Tile values are descriptive labels, not
 * live numbers — each tile links to the page carrying the dated data.
 */
type Tile = { title: string; value: string; asOf: string; soWhat: string; href: string };

const GROUPS: Array<{ group: string; blurb: string; tiles: Tile[] }> = [
  {
    group: "Prices",
    blurb: "The cash board, from every angle.",
    tiles: [
      { title: "Best bids by radius", value: "Company – Town, ranked", asOf: "Today's board", soWhat: "Who is paying what near you, grouped by delivery month.", href: "/best-bids" },
      { title: "Basis + movers", value: "Where basis moved most", asOf: "Today's board", soWhat: "Basis strength shows where demand is pulling hardest right now.", href: "/basis" },
      { title: "Regional averages", value: "Province & state layers", asOf: "Daily / weekly", soWhat: "Averages for regions with no public boards — labelled, never dressed as bids.", href: "/regional-prices" },
      { title: "State & county prices", value: "3,643 counties", asOf: "NASS, monthly/annual", soWhat: "Judge a local bid against what farmers actually received.", href: "/research#state-county-prices" },
    ],
  },
  {
    group: "GrainTracker",
    blurb: "Vessel and rail movements against local stocks — the supply and demand picture behind the bid, terminal by terminal.",
    tiles: [
      { title: "Great Lakes vessel flows", value: "Lineup vs stocks", asOf: "Daily while Seaway open", soWhat: "Ships in line mean terminals need grain soon.", href: "/research/vessel-flows" },
      { title: "Rail flows", value: "Carloads by commodity", asOf: "Weekly / monthly", soWhat: "Rail movement shows grain leaving the interior — or piling up.", href: "/research/rail-flows" },
      { title: "CGC grain stocks", value: "Weekly terminal stocks", asOf: "Weekly, by region & grain", soWhat: "How full the terminals are tells you who still needs yours.", href: "/research/cgc-stocks" },
      { title: "Barge & river", value: "Rates + river levels", asOf: "Weekly", soWhat: "Freight moves Gulf basis, and yours with it.", href: "/research/barge" },
    ],
  },
  {
    group: "Reports",
    blurb: "The releases that move prices, in plain language.",
    tiles: [
      { title: "Daily Briefing", value: "The market before your day", asOf: "Weekday mornings, free", soWhat: "Cash, basis, settlements, and headlines in five minutes.", href: "/research/daily" },
      { title: "Release articles", value: "Every release explained", asOf: "As USDA/CFTC publish", soWhat: "What changed, what it means, no analyst jargon.", href: "/research/articles" },
      { title: "WASDE", value: "Latest balances inside", asOf: "Monthly, USDA", soWhat: "Ending stocks set the price ceiling for the year.", href: "/research/wasde" },
      { title: "Grain stocks", value: "Quarterly by state", asOf: "Quarterly, NASS", soWhat: "How much grain is left tells you who needs yours.", href: "/research/grain-stocks" },
    ],
  },
  {
    group: "Demand & positioning",
    blurb: "Who is buying, who is crowded, and how the crop is doing.",
    tiles: [
      { title: "Export sales", value: "Weekly commitments", asOf: "Weekly, FAS", soWhat: "Export demand is what pulls basis up at the river.", href: "/research/export-sales" },
      { title: "Export inspections", value: "Weekly by port region", asOf: "Weekly, FGIS", soWhat: "Grain actually leaving tells you if sales are real.", href: "/research/export-inspections" },
      { title: "COT positioning", value: "Managed-money net", asOf: "Weekly, CFTC", soWhat: "Crowded funds mean sharp moves when they run.", href: "/research/commitments-of-traders" },
      { title: "Crop progress & drought", value: "Planting to harvest pace", asOf: "Weekly in season", soWhat: "Late or dry crops shrink supply before USDA says so.", href: "/research/crop-progress" },
    ],
  },
];

export default function MoreThanBids() {
  return (
    <>
      <section aria-labelledby="more-heading" className="mt-6 rounded-[2rem] bg-field-900 px-5 py-10 text-white shadow-card sm:mt-10 sm:px-10 sm:py-14">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">More than bids</p>
        <h1 id="more-heading" className="mt-3 max-w-3xl font-serif text-3xl tracking-tight sm:text-5xl">
          The research and river data other bid boards don&apos;t give you — free.
        </h1>
        <p className="mt-4 max-w-2xl text-sm leading-6 text-white/80 sm:text-base sm:leading-7">
          A cash bid tells you the price. These pages tell you why it is that
          price — where grain is moving, how full the terminals are, what
          USDA just said, and where the funds are positioned.
        </p>
        <ul className="mt-6 flex flex-wrap gap-2 text-xs font-semibold">
          {["16 data layers", "Every number dated", "Free to read"].map((chip) => (
            <li key={chip} className="rounded-full border border-white/25 bg-white/10 px-3 py-1.5">{chip}</li>
          ))}
        </ul>
        <div className="mt-7 flex flex-col gap-3 sm:flex-row">
          <Link href="/best-bids" className="gb-btn-primary">Start with best bids</Link>
          <Link href="/research" className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-white/40 px-6 py-3 text-sm font-semibold text-white transition hover:bg-white/10">
            Browse all research
          </Link>
        </div>
      </section>

      {GROUPS.map(({ group, blurb, tiles }) => (
        <section key={group} aria-label={group} className="mt-10 sm:mt-12">
          <h2 className="font-serif text-2xl tracking-tight text-field-900 sm:text-3xl">{group}</h2>
          <p className="mt-1.5 max-w-2xl text-sm leading-6 text-ink/65">{blurb}</p>
          <div className="mt-5 grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 lg:grid-cols-4">
            {tiles.map((tile) => (
              <Link key={tile.title} href={tile.href} className="gb-card-link flex h-full flex-col p-4 sm:p-5">
                <h3 className="text-sm font-semibold text-field-900 sm:text-base">{tile.title}</h3>
                <p className="mt-1.5 font-serif text-lg tracking-tight text-field-900">{tile.value}</p>
                <p className="text-xs text-ink/50">{tile.asOf}</p>
                <p className="mt-1.5 flex-1 text-sm leading-6 text-ink/65">{tile.soWhat}</p>
                <span className="mt-3 inline-block text-sm font-semibold text-field-700">Open →</span>
              </Link>
            ))}
          </div>
        </section>
      ))}

      <section className="mt-10 rounded-[2rem] border border-field-900/10 bg-white px-5 py-8 shadow-card sm:mt-12 sm:px-8 sm:py-10">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-serif text-2xl tracking-tight text-field-900">Want it in your inbox instead?</h2>
            <p className="mt-1.5 max-w-xl text-sm leading-6 text-ink/65">
              The Daily Briefing pulls the cash board, basis movers, and the
              latest releases into one free weekday-morning read.
            </p>
          </div>
          <Link href="/research/daily" className="gb-btn-primary shrink-0">Get the free daily report</Link>
        </div>
      </section>
    </>
  );
}
