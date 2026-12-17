import Link from "next/link";

export default function StateCountyPrices() {
  return (
    <>
{/* State & county prices — moved off homepage to /research (Adam, 2026-12-16). NASS price-received and county data, labelled as published averages/estimates —
    NOT elevator bids, kept separate from bid sections. */}
<section id="state-county-prices" aria-labelledby="county-heading" className="mt-10 sm:mt-12">
  <p className="gb-eyebrow">State &amp; county prices</p>
  <h2 id="county-heading" className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl">
    What farmers actually received, by state and county
  </h2>
  <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/65">
    USDA NASS price-received averages and county-level production data —
    published monthly/state averages and county estimates, not elevator
    bids. Use them to judge whether a local bid is fair for your area.
  </p>
  <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
    {[
      ["State price received", "Monthly average price farmers received, by state and commodity.", "/research"],
      ["County acreage & production", "Planted and harvested acres for 3,643 counties, each with its own page.", "/research/acreage"],
      ["County detail pages", "Pick a state, then a county — acreage, production, and yield history.", "/research/acreage"],
      ["Grain stocks by state", "On- and off-farm stocks that set the local supply picture.", "/research/grain-stocks"],
    ].map(([title, body, href]) => (
      <Link key={title} href={href} className="gb-card-link block h-full p-4">
        <h3 className="text-sm font-semibold text-field-900 sm:text-base">{title}</h3>
        <p className="mt-1.5 text-sm leading-6 text-ink/65">{body}</p>
        <span className="mt-3 inline-block text-sm font-semibold text-field-700">Open →</span>
      </Link>
    ))}
  </div>
</section>
    </>
  );
}
