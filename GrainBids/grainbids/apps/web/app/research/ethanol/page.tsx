import Link from "next/link";
import { fetchEthanol, formatCache, formatNumber, formatSignedPct, type EthanolSeries } from "../live";

function SeriesTable({
  title,
  rows,
}: {
  title: string;
  rows: EthanolSeries[];
}) {
  return (
    <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="mt-4 overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
              <th className="px-2 py-2">Region</th>
              <th className="px-2 py-2 text-right">Latest</th>
              <th className="px-2 py-2">Week</th>
              <th className="px-2 py-2 text-right">Previous</th>
              <th className="px-2 py-2 text-right">Change</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.area ?? row.area_label ?? "unknown"} className="border-b border-field-900/5">
                <td className="px-2 py-2 font-medium">{row.area_label ?? row.area ?? "-"}</td>
                <td className="px-2 py-2 text-right font-semibold tabular-nums">
                  {formatNumber(row.value)}
                  {row.unit ? ` ${row.unit}` : ""}
                </td>
                <td className="px-2 py-2">{row.period ?? "-"}</td>
                <td className="px-2 py-2 text-right tabular-nums">
                  {row.previous_value == null ? "-" : formatNumber(row.previous_value)}
                  {row.previous_period ? ` (${row.previous_period})` : ""}
                </td>
                <td className="px-2 py-2 text-right tabular-nums">{formatSignedPct(row.change_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default async function EthanolPage() {
  const { payload, failed, notConfigured } = await fetchEthanol();
  const production = payload?.production ?? [];
  const stocks = payload?.stocks ?? [];
  const cacheLine = formatCache(payload?.cache);
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / Ethanol</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Fuel Ethanol — Production &amp; Stocks
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        Weekly fuel-ethanol production and stocks from the U.S. Energy
        Information Administration (Weekly Petroleum Status Report). Corn
        grind is the demand side of the corn balance sheet, so this is the
        weekly check on it.
        {payload?.as_of ? ` Latest week ending ${payload.as_of}.` : ""}
        {cacheLine ? ` ${cacheLine}.` : ""}
      </p>

      {notConfigured ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">Ethanol data is not available yet</h2>
          <p className="mt-2 text-sm text-field-900/65">
            This page reads the free EIA data service, and the free API key
            has not been set up yet. The key costs nothing — it is created
            at eia.gov/opendata — and once it is configured, this page shows
            the latest weekly production and stocks by region. No numbers
            are shown until the real feed provides them.
          </p>
          <p className="mt-2 text-sm text-field-900/65">
            Source: U.S. Energy Information Administration (Weekly Petroleum
            Status Report).
          </p>
        </section>
      ) : failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load ethanol data</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no ethanol data”: the feed could
            not be checked at all.
          </p>
          <Link href="/research/ethanol" className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass">
            Retry
          </Link>
        </section>
      ) : production.length === 0 && stocks.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No ethanol data yet</h2>
          <p className="mt-2 text-sm text-field-900/55">
            The EIA feed returned no series. They appear here once the
            warmup has fetched them — no numbers are shown until a real
            source provides them.
          </p>
        </section>
      ) : (
        <>
          {production.length > 0 ? (
            <SeriesTable title="Production — thousand barrels/day" rows={production} />
          ) : null}
          {stocks.length > 0 ? (
            <SeriesTable title="Stocks — thousand barrels" rows={stocks} />
          ) : null}
          <p className="mt-3 text-xs text-field-900/50">
            Source: U.S. Energy Information Administration (Weekly Petroleum Status Report)
          </p>
        </>
      )}
      <p className="mt-8">
        <Link href="/research" className="inline-flex rounded-md border border-field-900/20 bg-cream/80 px-3 py-2 text-sm hover:border-field-900/40">
          Back to research
        </Link>
      </p>
    </main>
  );
}
