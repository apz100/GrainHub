import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

const headers = buildApiHeaders();

async function fetchReports(reportType: string) {
  try {
    const res = await fetchResilient(`${API_BASE}/api/research/reports?report_type=${reportType}&limit=50`, {
      cache: "no-store",
      headers,
    });
    if (!res.ok) return { reports: [], count: 0, failed: true };
    const json = await res.json();
    return { ...json, failed: false };
  } catch {
    return { reports: [], count: 0, failed: true };
  }
}

async function fetchDisaggregated() {
  try {
    const res = await fetchResilient(`${API_BASE}/api/research/commitments-of-traders`, {
      cache: "no-store",
      headers,
    });
    if (!res.ok) return { rows: [], failed: true };
    const json = await res.json();
    return { ...json, failed: false };
  } catch {
    return { rows: [], failed: true };
  }
}

export default async function CommitmentsPage() {
  const data = await fetchReports("commitments_of_traders");
  const disagg = await fetchDisaggregated();
  const reports = data.reports ?? [];
  const disaggRows = (disagg.rows ?? []) as any[];
  const disaggByCommodity = new Map<string, any[]>();
  for (const row of disaggRows) {
    const list = disaggByCommodity.get(row.commodity) ?? [];
    list.push(row);
    disaggByCommodity.set(row.commodity, list);
  }
  const disaggDate = disaggRows[0]?.report_date ?? null;
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / Commitments of Traders</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Commitments of Traders
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        Weekly, Fridays 3:30 pm ET, from the CFTC — how managed money, commercials and other
        traders are positioned in CBOT corn, soybeans and wheat futures. Positioning, not price.
      </p>
      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">
          Disaggregated — futures + options combined
          {disaggDate ? <span className="ml-2 text-sm font-normal text-field-900/55">positions as of {disaggDate}</span> : null}
        </h2>
        <p className="mt-1 text-sm text-field-900/65">
          Producer/Merchant, Swap Dealers, Managed Money and Other Reportables, long / short /
          spreading, from the CFTC Disaggregated dataset — auto-ingested weekly. Includes
          Canola, which the CFTC already covers.
        </p>
        {disagg.failed ? (
          <p className="mt-2 text-sm text-field-900">
            Could not load Disaggregated data — the API did not respond (it may be waking up; free
            tier first load can take up to a minute).
            <Link href="/research/commitments-of-traders" className="font-medium underline">
              Retry
            </Link>
          </p>
        ) : disaggRows.length === 0 ? (
          <p className="mt-2 text-sm text-field-900/55">
            No Disaggregated data cached yet — it warms with the twice-daily ingestion run.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                  <th className="px-2 py-2">Commodity</th>
                  <th className="px-2 py-2">Market</th>
                  <th className="px-2 py-2">Positions (contracts)</th>
                </tr>
              </thead>
              <tbody>
                {[...disaggByCommodity.entries()].map(([commodity, rows]) => (
                  <tr key={commodity} className="border-b border-field-900/5">
                    <td className="px-2 py-2 font-medium">{commodity}</td>
                    <td className="px-2 py-2">{rows[0]?.market ?? "-"}</td>
                    <td className="px-2 py-2">
                      {rows.map((v: any) => `${v.metric}: ${v.value}`).join("; ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Legacy — futures only (manual ingest)</h2>
        {data.failed ? (
          <p className="mt-2 text-sm text-field-900">
            Could not load Commitments of Traders data — the API did not respond (it may be waking up; free
            tier first load can take up to a minute). 
            <Link href="/research/commitments-of-traders" className="font-medium underline">
              Retry
            </Link>
          </p>
        ) : reports.length === 0 ? (
          <p className="mt-2 text-sm text-field-900/55">
            No Commitments of Traders data ingested yet. A value parser for the CFTC release
            format is not built yet — the ingest endpoint accepts the file and records its
            source and vintage, but values are not parsed until the parser exists. No numbers
            are shown until a real source provides them.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                  <th className="px-2 py-2">Commodity</th>
                  <th className="px-2 py-2">Report date</th>
                  <th className="px-2 py-2">Values</th>
                  <th className="px-2 py-2">Source</th>
                  <th className="px-2 py-2">Vintage</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((row: any) => (
                  <tr key={row.id} className="border-b border-field-900/5">
                    <td className="px-2 py-2">{row.commodity}</td>
                    <td className="px-2 py-2">{row.report_date}</td>
                    <td className="px-2 py-2">
                      {(row.payload?.values ?? [])
                        .map((v: any) => `${v.metric}: ${v.value} ${v.unit ?? ""}`)
                        .join("; ") || "No values parsed from the file yet"}
                    </td>
                    <td className="px-2 py-2">{row.source}</td>
                    <td className="px-2 py-2">{row.vintage ?? "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Link href="/research" className="mt-4 inline-flex rounded-md border border-field-900/20 bg-cream/80 px-3 py-2 text-sm hover:border-field-900/40">
          Back to research
        </Link>
      </section>
    </main>
  );
}
