import Link from "next/link";
import { fetchRiverLevels, formatCache } from "../live";

function formatObserved(value: string | null | undefined): string {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function formatLevel(gauge: { value_ft?: number | null; value_cm?: number | null }): string {
  if (gauge.value_ft != null) return `${gauge.value_ft.toFixed(2)} ft`;
  if (gauge.value_cm != null) return `${gauge.value_cm.toFixed(0)} cm`;
  return "-";
}

export default async function RiverLevelsPage() {
  const { payload, failed } = await fetchRiverLevels();
  const gauges = payload?.gauges ?? [];
  const unavailable = payload?.unavailable ?? [];
  const cacheLine = formatCache(payload?.cache);
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / River Levels</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        River Levels
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        Water levels on the rivers grain moves on — the Mississippi
        (USGS gauges), the Rhine and Danube (PEGELONLINE), and Gatun
        Lake on the Panama Canal. Low water slows barges and raises
        freight; the readings refresh hourly.
        {cacheLine ? ` ${cacheLine}.` : ""}
      </p>

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load river levels</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no readings”: the gauges could not
            be checked at all.
          </p>
          <Link href="/research/river-levels" className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass">
            Retry
          </Link>
        </section>
      ) : gauges.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No gauge readings yet</h2>
          <p className="mt-2 text-sm text-field-900/55">
            No river levels are cached yet. They appear here once the
            warmup has fetched them — no readings are shown until a real
            source provides them.
          </p>
        </section>
      ) : (
        <>
          {unavailable.length > 0 ? (
            <p className="mt-4 text-sm text-field-900">
              Unavailable right now: {unavailable.join(", ")}.
            </p>
          ) : null}
          <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
            <h2 className="text-lg font-semibold">Latest readings</h2>
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                    <th className="px-2 py-2">Gauge</th>
                    <th className="px-2 py-2">River</th>
                    <th className="px-2 py-2 text-right">Level</th>
                    <th className="px-2 py-2">Observed</th>
                    <th className="px-2 py-2">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {gauges.map((gauge) => (
                    <tr key={gauge.site_id ?? gauge.gauge ?? "unknown"} className="border-b border-field-900/5">
                      <td className="px-2 py-2 font-medium">{gauge.gauge ?? "-"}</td>
                      <td className="px-2 py-2">{gauge.river ?? "-"}</td>
                      <td className="px-2 py-2 text-right font-semibold tabular-nums">{formatLevel(gauge)}</td>
                      <td className="px-2 py-2">{formatObserved(gauge.observed_at)}</td>
                      <td className="px-2 py-2">{gauge.source ?? payload?.source ?? "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-xs text-field-900/50">
              Sources: USGS National Water Information System · PEGELONLINE ·
              Panama Canal Authority
            </p>
          </section>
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
