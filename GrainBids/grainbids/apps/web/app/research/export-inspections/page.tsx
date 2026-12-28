import Link from "next/link";
import { fetchExportInspections, formatCache, formatNumber, type InspectionRow } from "../live";

const SECTION_TITLES: Record<string, string> = {
  summary: "Summary by grain",
  soybeans_by_port_country: "Soybeans by port area and country",
  wheat_by_class: "Wheat by class, region and port area",
  grains_by_region_port: "Grains by region and port area",
  grains_by_region_country: "Grains by region and country",
};

const METRIC_LABELS: Record<string, string> = {
  week_current: "This week",
  week_previous: "Last week",
  week_same_last_year: "Same week last year",
  mytd_current: "Marketing year to date",
  mytd_previous: "MYTD last year",
  inspected_tons: "Inspected tons",
  hard_red_spring: "Hard red spring",
  hard_red_winter: "Hard red winter",
  soft_red_winter: "Soft red winter",
  hard_white: "Hard white",
  soft_white: "Soft white",
  total: "Total",
};

function metricLabel(metric: string | null | undefined): string {
  if (!metric) return "-";
  return METRIC_LABELS[metric] ?? metric.replace(/_/g, " ");
}

function SummaryTable({ rows }: { rows: InspectionRow[] }) {
  const commodities = [...new Set(rows.map((r) => r.commodity ?? "Unknown"))];
  const metrics = ["week_current", "week_previous", "week_same_last_year", "mytd_current", "mytd_previous"];
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
            <th className="px-2 py-2">Commodity</th>
            {metrics.map((m) => (
              <th key={m} className="px-2 py-2 text-right">{metricLabel(m)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {commodities.map((commodity) => (
            <tr key={commodity} className="border-b border-field-900/5">
              <td className="px-2 py-2 font-medium">{commodity}</td>
              {metrics.map((m) => {
                const row = rows.find((r) => r.commodity === commodity && r.metric === m);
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

function DetailTable({ rows, section }: { rows: InspectionRow[]; section: string }) {
  const hasRegion = rows.some((r) => r.region);
  const hasPort = rows.some((r) => r.port_area);
  const hasCountry = rows.some((r) => r.country);
  const isWheatClass = section === "wheat_by_class";
  const classMetrics = ["hard_red_spring", "hard_red_winter", "soft_red_winter", "hard_white", "soft_white", "total"];
  if (isWheatClass) {
    const keys = rows.map((r) => `${r.region ?? ""}|${r.port_area ?? ""}`);
    const combos = [...new Set(keys)];
    return (
      <div className="mt-4 overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
              <th className="px-2 py-2">Region</th>
              <th className="px-2 py-2">Port area</th>
              {classMetrics.map((m) => (
                <th key={m} className="px-2 py-2 text-right">{metricLabel(m)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {combos.map((combo) => {
              const [region, port] = combo.split("|");
              const comboRows = rows.filter(
                (r) => (r.region ?? "") === region && (r.port_area ?? "") === port
              );
              if (comboRows.every((r) => r.value === "0" || r.value === 0 || r.value == null)) return null;
              return (
                <tr key={combo} className="border-b border-field-900/5">
                  <td className="px-2 py-2">{region || "-"}</td>
                  <td className="px-2 py-2">{port || "-"}</td>
                  {classMetrics.map((m) => {
                    const row = comboRows.find((r) => r.metric === m);
                    return (
                      <td key={m} className="px-2 py-2 text-right tabular-nums">
                        {row ? formatNumber(row.value) : "-"}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );
  }
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
            <th className="px-2 py-2">Commodity</th>
            {hasRegion ? <th className="px-2 py-2">Region</th> : null}
            {hasPort ? <th className="px-2 py-2">Port area</th> : null}
            {hasCountry ? <th className="px-2 py-2">Country</th> : null}
            <th className="px-2 py-2">Metric</th>
            <th className="px-2 py-2 text-right">Tons</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, idx) => (
            <tr
              key={`${row.commodity}-${row.region}-${row.port_area}-${row.country}-${row.metric}-${idx}`}
              className="border-b border-field-900/5"
            >
              <td className="px-2 py-2 font-medium">{row.commodity ?? "-"}</td>
              {hasRegion ? <td className="px-2 py-2">{row.region ?? "-"}</td> : null}
              {hasPort ? <td className="px-2 py-2">{row.port_area ?? "-"}</td> : null}
              {hasCountry ? <td className="px-2 py-2">{row.country ?? "-"}</td> : null}
              <td className="px-2 py-2">{metricLabel(row.metric)}</td>
              <td className="px-2 py-2 text-right tabular-nums">{formatNumber(row.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default async function ExportInspectionsPage({
  searchParams,
}: {
  searchParams?: { commodity?: string };
}) {
  const params = searchParams ?? {};
  const { payload, failed } = await fetchExportInspections(params.commodity);
  const rows = payload?.rows ?? [];
  const weekEnding = rows[0]?.week_ending ?? null;
  const cacheLine = formatCache(payload?.cache);
  const sections = [...new Set(rows.map((r) => r.section ?? "other"))];
  const commodities = [...new Set(rows.map((r) => r.commodity ?? "Unknown"))].sort();
  const hasExcluded = rows.some((r) => r.excluded_from_total);
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / Export Inspections</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Export Inspections
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        Weekly export grain inspections from USDA AMS / FGIS — what was
        actually loaded onto ships, by grain, port and destination. The
        closest thing to a real-time export pace.
        {weekEnding ? ` Week ending ${weekEnding}.` : ""}
        {cacheLine ? ` ${cacheLine}.` : ""}
      </p>

      <nav className="mt-6 flex flex-wrap gap-2" aria-label="Commodity filter">
        <Link
          href="/research/export-inspections"
          className={`rounded-full border px-3 py-1 text-sm ${
            !params.commodity ? "border-field-900 bg-field-900 text-cream" : "border-field-900/20 text-field-900/70 hover:border-field-900/50"
          }`}
        >
          All commodities
        </Link>
        {commodities.map((c) => (
          <Link
            key={c}
            href={`/research/export-inspections?commodity=${encodeURIComponent(c)}`}
            className={`rounded-full border px-3 py-1 text-sm ${
              params.commodity === c
                ? "border-field-900 bg-field-900 text-cream"
                : "border-field-900/20 text-field-900/70 hover:border-field-900/50"
            }`}
          >
            {c}
          </Link>
        ))}
      </nav>

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load export inspections</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no inspections”: the report could
            not be checked at all.
          </p>
          <Link href="/research/export-inspections" className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass">
            Retry
          </Link>
        </section>
      ) : rows.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No inspection data yet</h2>
          <p className="mt-2 text-sm text-field-900/55">
            No export-inspection data is cached yet. It appears here once
            the warmup has fetched the latest weekly file — no numbers are
            shown until a real source provides them.
          </p>
        </section>
      ) : (
        <>
          {hasExcluded ? (
            <p className="mt-4 text-sm text-field-900">
              Rows flagged in the report as wheat shipped for storage in
              Canada are excluded from the inspection totals, as the report
              itself states.
            </p>
          ) : null}
          {sections.map((section) => {
            const sectionRows = rows.filter((r) => (r.section ?? "other") === section);
            if (sectionRows.length === 0) return null;
            return (
              <section key={section} className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
                <h2 className="text-lg font-semibold">
                  {SECTION_TITLES[section] ?? section.replace(/_/g, " ")}
                </h2>
                <p className="mt-1 text-xs text-field-900/50">Metric tons · {sectionRows.length} rows</p>
                {section === "summary" ? (
                  <SummaryTable rows={sectionRows} />
                ) : (
                  <DetailTable rows={sectionRows} section={section} />
                )}
              </section>
            );
          })}
          <p className="mt-3 text-xs text-field-900/50">
            Source: USDA AMS Export Grain Inspections (FGIS wa_gr101)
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
