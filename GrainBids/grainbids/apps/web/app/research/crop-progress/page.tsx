import Link from "next/link";
import { fetchCropProgressLatest, formatCache, formatNumber, type CropProgressRow } from "../live";

function isAggregateState(state: string | null | undefined): boolean {
  return !!state && /states$/i.test(state);
}

function sortStates(a: string, b: string): number {
  const aAgg = isAggregateState(a);
  const bAgg = isAggregateState(b);
  if (aAgg !== bAgg) return aAgg ? -1 : 1;
  return a.localeCompare(b);
}

function metricLabel(metric: string | null | undefined): string {
  if (!metric) return "-";
  return metric.charAt(0).toUpperCase() + metric.slice(1);
}

function ProgressTable({ rows }: { rows: CropProgressRow[] }) {
  const states = [...new Set(rows.map((r) => r.state ?? "Unknown"))].sort(sortStates);
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
            <th className="px-2 py-2">State</th>
            <th className="px-2 py-2 text-right">This week</th>
            <th className="px-2 py-2 text-right">Last week</th>
            <th className="px-2 py-2 text-right">Last year</th>
            <th className="px-2 py-2 text-right">5-year avg</th>
          </tr>
        </thead>
        <tbody>
          {states.map((state) => {
            const row = rows.find((r) => (r.state ?? "Unknown") === state);
            if (!row) return null;
            return (
              <tr key={state} className="border-b border-field-900/5">
                <td className="px-2 py-2 font-medium">{state}</td>
                <td className="px-2 py-2 text-right font-semibold tabular-nums">
                  {row.value == null ? "-" : `${formatNumber(row.value)}%`}
                </td>
                <td className="px-2 py-2 text-right tabular-nums">
                  {row.value_previous_week == null ? "-" : `${formatNumber(row.value_previous_week)}%`}
                </td>
                <td className="px-2 py-2 text-right tabular-nums">
                  {row.value_last_year == null ? "-" : `${formatNumber(row.value_last_year)}%`}
                </td>
                <td className="px-2 py-2 text-right tabular-nums">
                  {row.value_average_5yr == null ? "-" : `${formatNumber(row.value_average_5yr)}%`}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ConditionTable({ rows, kind }: { rows: CropProgressRow[]; kind: "crop" | "moisture" }) {
  const states = [...new Set(rows.map((r) => r.state ?? "Unknown"))].sort(sortStates);
  const columns =
    kind === "crop"
      ? (["very_poor", "poor", "fair", "good", "excellent"] as const)
      : (["very_short", "short", "adequate", "surplus"] as const);
  const labels: Record<string, string> =
    kind === "crop"
      ? { very_poor: "Very poor", poor: "Poor", fair: "Fair", good: "Good", excellent: "Excellent" }
      : { very_short: "Very short", short: "Short", adequate: "Adequate", surplus: "Surplus" };
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
            <th className="px-2 py-2">State</th>
            {columns.map((c) => (
              <th key={c} className="px-2 py-2 text-right">{labels[c]}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {states.map((state) => {
            const row = rows.find((r) => (r.state ?? "Unknown") === state);
            if (!row) return null;
            return (
              <tr key={state} className="border-b border-field-900/5">
                <td className="px-2 py-2 font-medium">{state}</td>
                {columns.map((c) => (
                  <td key={c} className="px-2 py-2 text-right tabular-nums">
                    {row[c] == null ? "-" : `${formatNumber(row[c])}%`}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function DaysTable({ rows }: { rows: CropProgressRow[] }) {
  const states = [...new Set(rows.map((r) => r.state ?? "Unknown"))].sort(sortStates);
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
            <th className="px-2 py-2">State</th>
            <th className="px-2 py-2 text-right">Days suitable</th>
            <th className="px-2 py-2 text-right">Last week</th>
          </tr>
        </thead>
        <tbody>
          {states.map((state) => {
            const row = rows.find((r) => (r.state ?? "Unknown") === state);
            if (!row) return null;
            return (
              <tr key={state} className="border-b border-field-900/5">
                <td className="px-2 py-2 font-medium">{state}</td>
                <td className="px-2 py-2 text-right font-semibold tabular-nums">{formatNumber(row.value)}</td>
                <td className="px-2 py-2 text-right tabular-nums">{formatNumber(row.value_previous_week)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default async function CropProgressPage({
  searchParams,
}: {
  searchParams?: { commodity?: string; state?: string };
}) {
  const params = searchParams ?? {};
  // One fetch, filtered in-page: the payload is one week (246 rows) and
  // the commodity list stays accurate to what the file holds.
  const { payload, failed } = await fetchCropProgressLatest();
  const allRows = payload?.rows ?? [];
  const weekEnding = allRows[0]?.week_ending ?? null;
  const cacheLine = formatCache(payload?.cache);
  const commodities = [...new Set(allRows.map((r) => r.commodity ?? "Unknown"))];
  const commodityOrder = [
    "Corn",
    "Winter Wheat",
    "Sorghum",
    "Cotton",
    "Peanuts",
    "Sunflowers",
    "Fieldwork",
    "Topsoil Moisture",
    "Subsoil Moisture",
  ];
  const orderedCommodities = [
    ...commodityOrder.filter((c) => commodities.includes(c)),
    ...commodities.filter((c) => !commodityOrder.includes(c)).sort(),
  ];
  const commodity = params.commodity && commodities.includes(params.commodity) ? params.commodity : "Corn";
  const stateFilter = (params.state || "").trim() || null;
  const rows = allRows.filter((r) => (r.commodity ?? "Unknown") === commodity);
  const stateList = [...new Set(rows.map((r) => r.state ?? "").filter((s) => s && !isAggregateState(s)))].sort();
  const shown = stateFilter
    ? rows.filter((r) => (r.state ?? "").toLowerCase() === stateFilter.toLowerCase())
    : rows;
  const metrics = [...new Set(shown.map((r) => r.metric ?? "unknown"))];
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / Crop Progress</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">Crop Progress</h1>
      <p className="mt-2 text-sm text-field-900/65">
        Weekly, Mondays 4pm ET, from USDA NASS. Planting, emergence and
        harvest progress by state, plus crop conditions, soil moisture
        and days suitable for fieldwork — the state-by-state detail
        behind the national percentages.
        {weekEnding ? ` Week ending ${weekEnding}.` : ""}
        {cacheLine ? ` ${cacheLine}.` : ""}
      </p>

      <nav className="mt-6 flex flex-wrap gap-2" aria-label="Commodity filter">
        {orderedCommodities.map((c) => (
          <Link
            key={c}
            href={`/research/crop-progress?commodity=${encodeURIComponent(c)}${stateFilter ? `&state=${encodeURIComponent(stateFilter)}` : ""}`}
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

      <form method="get" action="/research/crop-progress" className="mt-4 flex flex-wrap items-center gap-2">
        <input type="hidden" name="commodity" value={commodity} />
        <label htmlFor="state" className="text-sm text-field-900/65">
          State:
        </label>
        <select
          id="state"
          name="state"
          defaultValue={stateFilter ?? ""}
          className="rounded-md border border-field-900/20 bg-cream px-3 py-1.5 text-sm"
        >
          <option value="">All states</option>
          {stateList.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <button type="submit" className="rounded-md border border-field-900 bg-field-900 px-3 py-1.5 text-sm text-cream">
          Show
        </button>
      </form>

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load crop progress</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no progress data”: the report could
            not be checked at all.
          </p>
          <Link href="/research/crop-progress" className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass">
            Retry
          </Link>
        </section>
      ) : shown.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No crop progress for this selection</h2>
          <p className="mt-2 text-sm text-field-900/55">
            {stateFilter
              ? `No ${commodity} rows for ${stateFilter} in the latest week.`
              : "No crop progress data is cached yet. It appears here once the warmup has fetched the latest weekly file — no numbers are shown until a real source provides them."}
          </p>
        </section>
      ) : (
        <>
          {metrics.map((metric) => {
            const metricRows = shown.filter((r) => (r.metric ?? "unknown") === metric);
            if (metricRows.length === 0) return null;
            const isCondition = metric === "condition";
            const isMoisture =
              isCondition && metricRows.some((r) => r.very_short != null || r.short != null);
            const isDays = metric === "days_suitable";
            return (
              <section key={metric} className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
                <h2 className="text-lg font-semibold">
                  {commodity} — {metricLabel(metric)}
                  {metricRows[0]?.unit ? ` (${metricRows[0].unit})` : ""}
                </h2>
                {isCondition ? (
                  <ConditionTable rows={metricRows} kind={isMoisture ? "moisture" : "crop"} />
                ) : isDays ? (
                  <DaysTable rows={metricRows} />
                ) : (
                  <ProgressTable rows={metricRows} />
                )}
              </section>
            );
          })}
          <p className="mt-3 text-xs text-field-900/50">
            Source: USDA NASS Crop Progress · rows labelled “N States” are
            the national aggregate the file itself publishes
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
