import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

const headers = buildApiHeaders();

async function fetchWasde() {
  try {
    const res = await fetchResilient(`${API_BASE}/api/research/wasde/latest`, { cache: "no-store", headers });
    if (!res.ok) return { rows: [], report_month: null, failed: true };
    const json = await res.json();
    return { ...json, failed: false };
  } catch {
    return { rows: [], report_month: null, failed: true };
  }
}

export default async function WasdePage() {
  const data = await fetchWasde();
  const rows = data.rows ?? [];
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / WASDE</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        WASDE — World Agricultural Supply &amp; Demand
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        Monthly, around the 10th at noon ET, from the USDA World Agricultural Outlook Board.
        U.S. ending stocks for corn, soybeans, wheat and more, collected automatically from
        the official release file.
      </p>
      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">
          U.S. ending stocks{data.report_month ? ` — ${data.report_month} report` : ""}
        </h2>
        {data.failed ? (
          <p className="mt-2 text-sm text-field-900">
            Could not load WASDE data — the API did not respond (it may be waking up; free
            tier first load can take up to a minute).{" "}
            <Link href="/research/wasde" className="font-medium underline">
              Retry
            </Link>
          </p>
        ) : rows.length === 0 ? (
          <p className="mt-2 text-sm text-field-900/55">
            No WASDE data collected yet — no numbers are shown until the official USDA
            release file provides them.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                  <th className="px-2 py-2">Commodity</th>
                  <th className="px-2 py-2">Ending stocks</th>
                  <th className="px-2 py-2">Previous month</th>
                  <th className="px-2 py-2">Unit</th>
                  <th className="px-2 py-2">Source</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row: any) => (
                  <tr key={row.commodity} className="border-b border-field-900/5">
                    <td className="px-2 py-2">{row.commodity}</td>
                    <td className="px-2 py-2">{Number(row.value).toLocaleString()}</td>
                    <td className="px-2 py-2">
                      {row.value_previous_month
                        ? Number(row.value_previous_month).toLocaleString()
                        : "-"}
                    </td>
                    <td className="px-2 py-2">{row.unit ?? ""}</td>
                    <td className="px-2 py-2">{row.source}</td>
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
