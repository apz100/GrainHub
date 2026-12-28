import Link from "next/link";
import { fetchExportSales, formatCache, formatNumber, type ExportSaleRow } from "../live";

const COMMODITIES = ["Corn", "Soybeans", "Wheat"];

const METRIC_LABELS: Record<string, string> = {
  net_sales: "Net sales",
  weekly_exports: "Weekly exports",
  outstanding_sales: "Outstanding sales",
  total_commitments: "Total commitments",
};

function metricLabel(metric: string | null | undefined): string {
  if (!metric) return "-";
  return METRIC_LABELS[metric] ?? metric.replace(/_/g, " ");
}

function SalesTable({ rows }: { rows: ExportSaleRow[] }) {
  const types = [...new Set(rows.map((r) => r.type ?? "All classes"))];
  const metrics = ["net_sales", "weekly_exports", "outstanding_sales", "total_commitments"].filter(
    (m) => rows.some((r) => r.metric === m)
  );
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
            <th className="px-2 py-2">Class</th>
            {metrics.map((m) => (
              <th key={m} className="px-2 py-2 text-right">{metricLabel(m)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {types.map((type) => (
            <tr key={type} className="border-b border-field-900/5">
              <td className="px-2 py-2 font-medium">{type}</td>
              {metrics.map((m) => {
                const row = rows.find((r) => (r.type ?? "All classes") === type && r.metric === m);
                return (
                  <td key={m} className="px-2 py-2 text-right tabular-nums">
                    {row ? formatNumber(row.value) : "-"}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default async function ExportSalesPage({
  searchParams,
}: {
  searchParams?: { commodity?: string; country?: string };
}) {
  const params = searchParams ?? {};
  const commodity = params.commodity || null;
  const country = (params.country || "").trim() || null;
  // One fetch, filtered in-page: the payload is one week (800 rows) and
  // the commodity / country lists stay accurate to what the file holds.
  const { payload, failed } = await fetchExportSales();
  const allRows = payload?.rows ?? [];
  const weekEnding = allRows[0]?.week_ending ?? null;
  const cacheLine = formatCache(payload?.cache);
  const shown = allRows.filter((r) => {
    if (commodity && r.commodity !== commodity) return false;
    if (country) return (r.country ?? "").toLowerCase() === country.toLowerCase();
    return r.country === "TOTAL";
  });
  const shownCommodities = [...new Set(shown.map((r) => r.commodity ?? "Unknown"))];
  const countryList = [...new Set(allRows.map((r) => r.country ?? "").filter((c) => c && c !== "TOTAL"))].sort();
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / Export Sales</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">Export Sales</h1>
      <p className="mt-2 text-sm text-field-900/65">
        Weekly, Thursdays 8:30 am ET, from USDA FAS — US export sales and
        shipments by commodity and destination country. The demand side of
        the balance sheet. By default the national totals; pick a country
        to see who is actually buying.
        {weekEnding ? ` Week ending ${weekEnding}.` : ""}
        {cacheLine ? ` ${cacheLine}.` : ""}
      </p>

      <nav className="mt-6 flex flex-wrap gap-2" aria-label="Commodity filter">
        <Link
          href={`/research/export-sales${country ? `?country=${encodeURIComponent(country)}` : ""}`}
          className={`rounded-full border px-3 py-1 text-sm ${
            !commodity ? "border-field-900 bg-field-900 text-cream" : "border-field-900/20 text-field-900/70 hover:border-field-900/50"
          }`}
        >
          All commodities
        </Link>
        {COMMODITIES.map((c) => (
          <Link
            key={c}
            href={`/research/export-sales?commodity=${c}${country ? `&country=${encodeURIComponent(country)}` : ""}`}
            className={`rounded-full border px-3 py-1 text-sm ${
              commodity === c
                ? "border-field-900 bg-field-900 text-cream"
                : "border-field-900/20 text-field-900/70 hover:border-field-900/50"
            }`}
          >
            {c}
          </Link>
        ))}
      </nav>

      <form method="get" action="/research/export-sales" className="mt-4 flex flex-wrap items-center gap-2">
        {commodity ? <input type="hidden" name="commodity" value={commodity} /> : null}
        <label htmlFor="country" className="text-sm text-field-900/65">
          Destination country:
        </label>
        <input
          id="country"
          name="country"
          type="text"
          defaultValue={country ?? ""}
          placeholder="e.g. China, Mexico, Japan"
          list="export-countries"
          className="rounded-md border border-field-900/20 bg-cream px-3 py-1.5 text-sm"
        />
        <datalist id="export-countries">
          {countryList.map((c) => (
            <option key={c} value={c} />
          ))}
        </datalist>
        <button type="submit" className="rounded-md border border-field-900 bg-field-900 px-3 py-1.5 text-sm text-cream">
          Show
        </button>
        {country ? (
          <Link
            href={`/research/export-sales${commodity ? `?commodity=${commodity}` : ""}`}
            className="text-sm font-medium underline"
          >
            Back to national totals
          </Link>
        ) : null}
      </form>

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load export sales</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no sales”: the data could not be
            checked at all.
          </p>
          <Link href="/research/export-sales" className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass">
            Retry
          </Link>
        </section>
      ) : shown.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No export sales for this selection</h2>
          <p className="mt-2 text-sm text-field-900/55">
            {country
              ? `No sales rows for “${country}” in the latest week — the destination may be spelled differently, or it bought nothing this week.`
              : "No export sales data is cached yet. It appears here once the warmup has fetched the latest weekly file — no numbers are shown until a real source provides them."}
          </p>
        </section>
      ) : (
        <>
          <p className="mt-6 text-sm text-field-900/65">
            {country ? `Destination: ${country}` : "National totals (all destinations)"} · metric tons
          </p>
          {shownCommodities.map((c) => {
            const rows = shown.filter((r) => (r.commodity ?? "Unknown") === c);
            return (
              <section key={c} className="mt-4 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
                <h2 className="text-lg font-semibold">{c}</h2>
                <SalesTable rows={rows} />
              </section>
            );
          })}
          <p className="mt-3 text-xs text-field-900/50">
            Source: USDA FAS Export Sales · marketing year {shown[0]?.marketing_year ?? "-"}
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
