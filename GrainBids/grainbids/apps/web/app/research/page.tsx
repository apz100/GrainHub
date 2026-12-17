import Link from "next/link";
import MarketReportSignup from "../_components/market-report-signup";
import StateCountyPrices from "../_components/state-county-prices";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { formatReportDate } from "./daily/dates";
import { fetchArchive } from "./daily/report";

const headers = buildApiHeaders();

type ResearchReport = {
  id: string;
  report_type: string;
  commodity: string;
  report_date: string;
  vintage?: string | null;
  source: string;
  source_url?: string | null;
  delay_label?: string | null;
  payload?: { values?: Array<Record<string, unknown>> };
};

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

async function fetchStatus() {
  try {
    const res = await fetchResilient(`${API_BASE}/api/research/status`, { cache: "no-store", headers });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

function ReportTable({ reports }: { reports: ResearchReport[] }) {
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-black/10 text-xs uppercase tracking-wide text-black/50">
            <th className="px-2 py-2">Commodity</th>
            <th className="px-2 py-2">Report date</th>
            <th className="px-2 py-2">Values</th>
            <th className="px-2 py-2">Source</th>
            <th className="px-2 py-2">Vintage</th>
            <th className="px-2 py-2">Delay</th>
          </tr>
        </thead>
        <tbody>
          {reports.length === 0 ? (
            <tr>
              <td className="px-2 py-4 text-black/55" colSpan={6}>
                No data ingested yet. Research data appears here only after a public USDA file
                is ingested or a free NASS / FAS key is configured — nothing is invented.
              </td>
            </tr>
          ) : (
            reports.map((row) => {
              const values = row.payload?.values ?? [];
              const summary = values
                .map((v) => `${v.commodity} ${v.metric}: ${v.value} ${v.unit ?? ""}`)
                .join("; ");
              return (
                <tr key={row.id} className="border-b border-black/5">
                  <td className="px-2 py-2">{row.commodity}</td>
                  <td className="px-2 py-2">{row.report_date}</td>
                  <td className="px-2 py-2">{summary || "No values parsed from the file"}</td>
                  <td className="px-2 py-2">{row.source}</td>
                  <td className="px-2 py-2">{row.vintage ?? "-"}</td>
                  <td className="px-2 py-2">{row.delay_label ?? "-"}</td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}

export default async function ResearchIndexPage() {
  const [status, wasde, cropProgress, grainStocks, exportSales, commitments, dailyArchive] =
    await Promise.all([
      fetchStatus(),
      fetchReports("wasde"),
      fetchReports("crop_progress"),
      fetchReports("grain_stocks"),
      fetchReports("export_sales"),
      fetchReports("commitments_of_traders"),
      fetchArchive(1),
    ]);
  const anyFailed =
    [wasde, cropProgress, grainStocks, exportSales, commitments].some(
      (result) => result.failed
    ) || dailyArchive.failed;
  const latestDaily = dailyArchive.entries[0]?.date ?? null;
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Research</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        USDA Research
      </h1>
      <p className="mt-2 text-sm text-black/65">
        Official reports, by report and by commodity. Every number carries its source, vintage
        and delay. NASS Quick Stats: {status?.nass_configured ? "key configured" : "key required"}.
        FAS PSD: {status?.fas_configured ? "key configured" : "key required"}.
      </p>
      <StateCountyPrices />
      {anyFailed ? (
        <div role="alert" className="mt-4 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Some research data could not be loaded — the API did not respond (it may be
          waking up; free tier first load can take up to a minute). Counts below may be
          incomplete.{" "}
          <Link href="/research" className="font-medium underline">
            Retry
          </Link>
        </div>
      ) : null}
      <section className="mt-8 grid gap-4 md:grid-cols-2">
        <Link href="/research/daily" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Daily Market Report</h2>
          <p className="mt-1 text-sm text-black/65">Futures settlements, regional prices and best bids — published every morning, free to read.</p>
          <p className="mt-2 text-sm">
            {dailyArchive.failed
              ? "Latest report could not be checked"
              : latestDaily
                ? `Latest: ${formatReportDate(latestDaily)}`
                : "No report stored yet"}
          </p>
        </Link>
        <Link href="/research/articles" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Research Articles</h2>
          <p className="mt-1 text-sm text-black/65">One short article per USDA release — WASDE, export sales, crop progress, trader positioning, inspections, drought and barge — in plain language.</p>
          <p className="mt-2 text-sm">Seven articles, one per release</p>
        </Link>
        <Link href="/research/wasde" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">WASDE — Supply &amp; Demand</h2>
          <p className="mt-1 text-sm text-black/65">Monthly, ~10th, noon ET. US + world ending stocks.</p>
          <p className="mt-2 text-sm">{wasde.count} report(s) ingested</p>
        </Link>
        <Link href="/research/crop-progress" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Crop Progress</h2>
          <p className="mt-1 text-sm text-black/65">Weekly, Mondays 4pm ET. Planting / harvest progress and conditions.</p>
          <p className="mt-2 text-sm">Live weekly data — progress and conditions by state</p>
        </Link>
        <Link href="/research/grain-stocks" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Grain Stocks</h2>
          <p className="mt-1 text-sm text-black/65">Quarterly, from USDA NASS. Actual grain in bins — the physical count.</p>
          <p className="mt-2 text-sm">{grainStocks.count} report(s) ingested · value parser not built yet</p>
        </Link>
        <Link href="/research/export-sales" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Export Sales</h2>
          <p className="mt-1 text-sm text-black/65">Weekly, Thursdays 8:30am ET, USDA FAS. Sales and shipments by destination.</p>
          <p className="mt-2 text-sm">Live weekly data — national totals and by destination country</p>
        </Link>
        <Link href="/research/commitments-of-traders" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Commitments of Traders</h2>
          <p className="mt-1 text-sm text-black/65">Weekly, Fridays 3:30pm ET, CFTC. Trader positioning in CBOT futures.</p>
          <p className="mt-2 text-sm">{commitments.count} report(s) ingested · value parser not built yet</p>
        </Link>
        <Link href="/research/psd" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">World Supply &amp; Demand (PSD)</h2>
          <p className="mt-1 text-sm text-black/65">USDA FAS Production, Supply &amp; Distribution. World balance sheets, fetched live and cached for 24 hours.</p>
          <p className="mt-2 text-sm">Live from FAS PSD — corn, soybeans, wheat</p>
        </Link>
        <Link href="/research/acreage" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Acreage by County</h2>
          <p className="mt-1 text-sm text-black/65">Planted and harvested acres by county, from USDA NASS Quick Stats — the county-level companion to the state figures.</p>
          <p className="mt-2 text-sm">Latest county year: 2025 · corn, soybeans, wheat, barley, oats, sorghum, rice</p>
        </Link>
        <Link href="/research/analysis" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Daily Market Analysis</h2>
          <p className="mt-1 text-sm text-black/65">A written briefing each morning — futures, drought, barge freight, river levels and USDA news, composed from cached data.</p>
          <p className="mt-2 text-sm">Templated, not AI-written — every line names its source</p>
        </Link>
        <Link href="/research/news" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">USDA News</h2>
          <p className="mt-1 text-sm text-black/65">The USDA NASS newsroom feed, refreshed every 6 hours. Grain-related items flagged.</p>
          <p className="mt-2 text-sm">Live from the NASS newsroom</p>
        </Link>
        <Link href="/research/drought" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Drought Monitor</h2>
          <p className="mt-1 text-sm text-black/65">U.S. Drought Monitor statistics for the grain states, refreshed weekly with the Thursday map.</p>
          <p className="mt-2 text-sm">Live from the U.S. Drought Monitor</p>
        </Link>
        <Link href="/research/ethanol" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Fuel Ethanol</h2>
          <p className="mt-1 text-sm text-black/65">Weekly fuel-ethanol production and stocks from the EIA — the weekly check on the corn grind.</p>
          <p className="mt-2 text-sm">Awaiting the free EIA key — the page says so honestly until then</p>
        </Link>
        <Link href="/research/barge" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Barge Freight</h2>
          <p className="mt-1 text-sm text-black/65">Grain Transportation Report barge rates and barged grain movements, refreshed weekly.</p>
          <p className="mt-2 text-sm">Live from USDA AMS</p>
        </Link>
        <Link href="/research/river-levels" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">River Levels</h2>
          <p className="mt-1 text-sm text-black/65">Mississippi gauges, Rhine / Danube levels and Gatun Lake — the water under the grain trade, refreshed hourly.</p>
          <p className="mt-2 text-sm">Live from USGS, PEGELONLINE and the Panama Canal Authority</p>
        </Link>
        <Link href="/research/vessel-flows" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Vessel Flows &amp; Lineup Pressure</h2>
          <p className="mt-1 text-sm text-black/65">Great Lakes / St. Lawrence grain vessel lineups by company versus CGC stocks — lineup tonnes, draw ratios, and who needs grain first. Not a basis quote.</p>
          <p className="mt-2 text-sm">Snapshot Dec 12, 2026 — AIS, port schedules, CGC weekly</p>
        </Link>
        <Link href="/research/rail-flows" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Rail Grain Flows</h2>
          <p className="mt-1 text-sm text-black/65">Grain by rail across North America — weekly tonnes by destination, monthly carloadings by commodity, port unloads.</p>
          <p className="mt-2 text-sm">Snapshot Dec 15, 2026 — railway reports, official statistics</p>
        </Link>
        <Link href="/research/cgc-stocks" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">CGC Grain Stocks</h2>
          <p className="mt-1 text-sm text-black/65">Weekly terminal stocks in store by region and grain — interactive charts, seasonal history and the full archive back to 2013.</p>
          <p className="mt-2 text-sm">679 weeks — stocks, receipts, exports, domestic shipments</p>
        </Link>
        <Link href="/research/export-inspections" className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift">
          <h2 className="text-lg font-semibold">Export Inspections</h2>
          <p className="mt-1 text-sm text-black/65">Weekly export grain inspections — what was actually loaded onto ships, by grain, port and destination.</p>
          <p className="mt-2 text-sm">Live weekly data from USDA AMS / FGIS</p>
        </Link>
      </section>
      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Latest WASDE</h2>
        <ReportTable reports={wasde.reports} />
      </section>
      <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Latest Crop Progress</h2>
        <ReportTable reports={cropProgress.reports} />
      </section>

      <div className="mt-10">
        <MarketReportSignup signupSource="research_market_report" />
      </div>
    </main>
  );
}
