import Link from "next/link";

/**
 * "More than bids" data tiles (Prices / Reports / Flows /
 * Positioning). Moved off the homepage 2026-12-16 (Adam) onto the
 * /more-than-bids reference page, linked from the footer only, so
 * the section is kept for later reference without crowding the
 * homepage. Tile values are descriptive labels, not live numbers —
 * each tile links to the page carrying the dated data.
 */
const GROUPS: Array<[string, Array<[string, string, string, string, string]>]> = [
  ["Prices", [
    ["Basis by region + movers", "Top basis moves", "Today's board", "Where demand is pulling hardest right now.", "/basis"],
    ["Regional averages", "Companies on today's board", "Today's board", "Province/state averages, labelled — never dressed as bids.", "/regional-prices"],
    ["State & county prices", "3,643 counties", "NASS, monthly/annual", "Judge a local bid against what farmers actually received.", "/#county-heading"],
  ]],
  ["Reports", [
    ["Free daily market report", "Latest report inside", "Weekday mornings", "The whole market in five minutes before you call.", "/research/daily"],
    ["WASDE", "Latest balances inside", "Monthly, USDA", "Ending stocks set the price ceiling for the year.", "/research/wasde"],
    ["Grain stocks", "Quarterly by state", "Quarterly, NASS", "How much grain is left tells you who needs yours.", "/research/grain-stocks"],
  ]],
  ["Flows", [
    ["Export sales", "Weekly commitments", "Weekly, FAS", "Export demand is what pulls basis up at the river.", "/research/export-sales"],
    ["Export inspections", "Weekly by port region", "Weekly, FGIS", "Grain actually leaving tells you if sales are real.", "/research/export-inspections"],
    ["Great Lakes vessel flows", "Lineup vs stocks", "Daily while Seaway open", "Ships in line mean elevators need grain soon.", "/research/vessel-flows"],
    ["Barge & river", "Rates + river levels", "Weekly", "Freight moves Gulf basis, and yours with it.", "/research/barge"],
  ]],
  ["Positioning", [
    ["COT positioning", "Managed-money net", "Weekly, CFTC", "Crowded funds mean sharp moves when they run.", "/research/commitments-of-traders"],
    ["Crop progress", "Planting to harvest pace", "Weekly in season", "Late crops shrink supply before USDA says so.", "/research/crop-progress"],
    ["Drought monitor", "Drought area by crop", "Weekly", "Dry acres today are smaller yields at harvest.", "/research/drought"],
  ]],
];

export default function MoreThanBids() {
  return (
    <section aria-labelledby="more-heading" className="mt-10 sm:mt-12">
      <p className="gb-eyebrow">More than bids</p>
      <h1 id="more-heading" className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl">
        The research and river data other bid boards don&apos;t give you — free.
      </h1>
      {GROUPS.map(([group, tiles]) => (
        <div key={group} className="mt-6">
          <h2 className="text-xs font-semibold uppercase tracking-[0.18em] text-field-700">{group}</h2>
          <div className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {tiles.map(([title, value, asOf, soWhat, href]) => (
              <Link key={title} href={href} className="gb-card-link flex h-full flex-col p-4">
                <h3 className="text-sm font-semibold text-field-900 sm:text-base">{title}</h3>
                <p className="mt-1.5 font-serif text-lg tracking-tight text-field-900">{value}</p>
                <p className="text-xs text-ink/50">{asOf}</p>
                <p className="mt-1.5 flex-1 text-sm leading-6 text-ink/65">{soWhat}</p>
                <span className="mt-3 inline-block text-sm font-semibold text-field-700">Open →</span>
              </Link>
            ))}
          </div>
        </div>
      ))}
    </section>
  );
}
