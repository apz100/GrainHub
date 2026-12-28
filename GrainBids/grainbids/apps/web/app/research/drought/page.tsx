import Link from "next/link";
import { fetchDrought, formatCache, formatPct, type DroughtRow } from "../live";

function pctCell(value: number | null | undefined): string {
  return formatPct(value);
}

function Stat({ label, value }: { label: string; value: number | null | undefined }) {
  return (
    <div className="rounded-lg border border-field-900/10 bg-cream/65 p-4 backdrop-blur">
      <p className="text-xs uppercase tracking-wide text-field-900/50">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{pctCell(value)}</p>
    </div>
  );
}

export default async function DroughtPage() {
  const { payload, failed } = await fetchDrought();
  const states = [...(payload?.states ?? [])].sort(
    (a, b) => (b.drought_pct ?? 0) - (a.drought_pct ?? 0)
  );
  const national = payload?.national ?? null;
  const failedStates = payload?.failed_states ?? [];
  const cacheLine = formatCache(payload?.cache);
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / Drought</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Drought Monitor
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        U.S. Drought Monitor statistics for the grain states, refreshed
        weekly with the Thursday map. “Drought” means D1 (moderate) or
        worse; D0 is abnormally dry, not yet drought.
        {payload?.map_date ? ` Map date: ${payload.map_date}.` : ""}
        {cacheLine ? ` ${cacheLine}.` : ""}
      </p>

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load drought data</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no drought”: the data could not be
            checked at all.
          </p>
          <Link href="/research/drought" className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass">
            Retry
          </Link>
        </section>
      ) : states.length === 0 && !national ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No drought data yet</h2>
          <p className="mt-2 text-sm text-field-900/55">
            No Drought Monitor statistics are cached yet. They appear here
            once the warmup has fetched them — no numbers are shown until a
            real source provides them.
          </p>
        </section>
      ) : (
        <>
          {national ? (
            <section className="mt-8">
              <h2 className="text-lg font-semibold">Contiguous U.S. — {national.map_date ?? payload?.map_date ?? ""}</h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
                <Stat label="No drought" value={national.none_pct} />
                <Stat label="D0 — abnormally dry" value={national.d0_pct} />
                <Stat label="D1+ — moderate or worse" value={national.d1_or_worse_pct} />
                <Stat label="D2+ — severe or worse" value={national.d2_or_worse_pct} />
                <Stat label="D3+ — extreme or worse" value={national.d3_or_worse_pct} />
                <Stat label="D4 — exceptional" value={national.d4_pct} />
              </div>
            </section>
          ) : null}
          {failedStates.length > 0 ? (
            <p className="mt-4 text-sm text-field-900">
              These states could not be fetched this run and are missing
              below: {failedStates.join(", ")}.
            </p>
          ) : null}
          <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
            <h2 className="text-lg font-semibold">Grain states — share of area in each category</h2>
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                    <th className="px-2 py-2">State</th>
                    <th className="px-2 py-2 text-right">None</th>
                    <th className="px-2 py-2 text-right">D0</th>
                    <th className="px-2 py-2 text-right">D1+</th>
                    <th className="px-2 py-2 text-right">D2+</th>
                    <th className="px-2 py-2 text-right">D3+</th>
                    <th className="px-2 py-2 text-right">D4</th>
                    <th className="px-2 py-2 text-right">Drought</th>
                  </tr>
                </thead>
                <tbody>
                  {states.map((row: DroughtRow) => (
                    <tr key={row.state ?? row.fips ?? "unknown"} className="border-b border-field-900/5">
                      <td className="px-2 py-2 font-medium">{row.state ?? "-"}</td>
                      <td className="px-2 py-2 text-right tabular-nums">{pctCell(row.none_pct)}</td>
                      <td className="px-2 py-2 text-right tabular-nums">{pctCell(row.d0_pct)}</td>
                      <td className="px-2 py-2 text-right tabular-nums">{pctCell(row.d1_or_worse_pct)}</td>
                      <td className="px-2 py-2 text-right tabular-nums">{pctCell(row.d2_or_worse_pct)}</td>
                      <td className="px-2 py-2 text-right tabular-nums">{pctCell(row.d3_or_worse_pct)}</td>
                      <td className="px-2 py-2 text-right tabular-nums">{pctCell(row.d4_pct)}</td>
                      <td className="px-2 py-2 text-right font-semibold tabular-nums">{pctCell(row.drought_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-xs text-field-900/50">
              Source: U.S. Drought Monitor (UNL / NOAA / USDA)
              {payload?.note ? ` · ${payload.note}` : ""}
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
