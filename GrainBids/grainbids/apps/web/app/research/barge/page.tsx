import Link from "next/link";
import { fetchBarge, formatCache, formatNumber, formatSignedPct } from "../live";

export default async function BargePage() {
  const { payload, failed } = await fetchBarge();
  const rates = payload?.rates ?? [];
  const movements = payload?.movements ?? [];
  const unavailable = payload?.unavailable ?? [];
  const cacheLine = formatCache(payload?.cache);
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / Barge Freight</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Barge Freight &amp; Grain Movements
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        USDA AMS Grain Transportation Report — barge spot rates as a
        percentage of tariff (Table 9) and barged grain movements
        (Table 10), refreshed weekly. Barge freight is the cost of
        moving corn and soybeans down the Mississippi to export.
        {payload?.week_ending ? ` Week ending ${payload.week_ending}.` : ""}
        {cacheLine ? ` ${cacheLine}.` : ""}
      </p>

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load barge data</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no barge data”: the report could
            not be checked at all.
          </p>
          <Link href="/research/barge" className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass">
            Retry
          </Link>
        </section>
      ) : rates.length === 0 && movements.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No barge data yet</h2>
          <p className="mt-2 text-sm text-field-900/55">
            No Grain Transportation Report data is cached yet. It appears
            here once the warmup has fetched it — no numbers are shown until
            a real source provides them.
          </p>
        </section>
      ) : (
        <>
          {unavailable.length > 0 ? (
            <p className="mt-4 text-sm text-field-900">
              Unavailable in the latest report: {unavailable.join(", ")}.
            </p>
          ) : null}
          {rates.length > 0 ? (
            <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
              <h2 className="text-lg font-semibold">Spot rates — % of tariff</h2>
              <div className="mt-4 overflow-x-auto">
                <table className="min-w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                      <th className="px-2 py-2">River segment</th>
                      <th className="px-2 py-2 text-right">Rate</th>
                      <th className="px-2 py-2 text-right">Last week</th>
                      <th className="px-2 py-2 text-right">WoW</th>
                      <th className="px-2 py-2 text-right">Year ago</th>
                      <th className="px-2 py-2 text-right">YoY</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rates.map((row) => (
                      <tr key={row.location_code ?? row.location ?? "unknown"} className="border-b border-field-900/5">
                        <td className="px-2 py-2 font-medium">{row.location ?? row.location_code ?? "-"}</td>
                        <td className="px-2 py-2 text-right font-semibold tabular-nums">
                          {row.rate_pct_of_tariff == null ? "-" : `${row.rate_pct_of_tariff.toFixed(1)}%`}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums">
                          {row.previous_week_rate == null ? "-" : `${row.previous_week_rate.toFixed(1)}%`}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums">{formatSignedPct(row.change_wow_pct)}</td>
                        <td className="px-2 py-2 text-right tabular-nums">
                          {row.year_ago_rate == null ? "-" : `${row.year_ago_rate.toFixed(1)}%`}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums">{formatSignedPct(row.change_yoy_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ) : null}
          {movements.length > 0 ? (
            <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
              <h2 className="text-lg font-semibold">Barged grain movements — tons</h2>
              <div className="mt-4 overflow-x-auto">
                <table className="min-w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                      <th className="px-2 py-2">Commodity</th>
                      <th className="px-2 py-2 text-right">This week</th>
                      <th className="px-2 py-2 text-right">4-week avg</th>
                      <th className="px-2 py-2 text-right">YoY</th>
                      <th className="px-2 py-2 text-right">Year to date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {movements.map((row, idx) => (
                      <tr key={`${row.commodity ?? "unknown"}-${idx}`} className="border-b border-field-900/5">
                        <td className="px-2 py-2 font-medium">{row.commodity ?? "-"}</td>
                        <td className="px-2 py-2 text-right font-semibold tabular-nums">{formatNumber(row.tons)}</td>
                        <td className="px-2 py-2 text-right tabular-nums">{formatNumber(row.four_week_avg_tons)}</td>
                        <td className="px-2 py-2 text-right tabular-nums">{formatSignedPct(row.yoy_change_pct)}</td>
                        <td className="px-2 py-2 text-right tabular-nums">
                          {row.ytd_thousand_tons == null ? "-" : `${formatNumber(row.ytd_thousand_tons)} thousand tons`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-3 text-xs text-field-900/50">
                Source: USDA AMS Grain Transportation Report
              </p>
            </section>
          ) : null}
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
