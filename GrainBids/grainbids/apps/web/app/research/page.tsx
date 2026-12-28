import type { Metadata } from "next";
import Link from "next/link";

import MarketReportSignup from "../_components/market-report-signup";
import StateCountyPrices from "../_components/state-county-prices";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { SHOW_FUTURES } from "@/lib/features";
import { formatReportDate } from "./daily/dates";
import { fetchArchive } from "./daily/report";

export const metadata: Metadata = {
  title: "Research | GrainBids",
  description:
    "Free grain market research for Canada and the U.S. — daily report, WASDE, export sales, crop progress, vessel and rail flows, CGC stocks and more, every number dated and sourced.",
};

const headers = buildApiHeaders();

async function fetchReportCount(reportType: string) {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/research/reports?report_type=${reportType}&limit=1`,
      { cache: "no-store", headers },
    );
    if (!res.ok) return { count: 0, failed: true };
    const json = await res.json();
    return { count: typeof json?.count === "number" ? json.count : 0, failed: false };
  } catch {
    return { count: 0, failed: true };
  }
}

type ResearchCard = {
  href: string;
  title: string;
  body: string;
  cadence: string;
  status: string;
};

type ResearchGroup = {
  eyebrow: string;
  heading: string;
  cards: ResearchCard[];
};

function ResearchCardLink({ card }: { card: ResearchCard }) {
  return (
    <Link href={card.href} className="gb-card-link group flex h-full flex-col p-5">
      <span className="inline-flex w-fit rounded-full bg-field-50 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-field-700">
        {card.cadence}
      </span>
      <h3 className="mt-3 text-base font-semibold text-field-900">{card.title}</h3>
      <p className="mt-1.5 flex-1 text-sm leading-6 text-ink/65">{card.body}</p>
      <p className="mt-3 flex items-center justify-between gap-3 text-sm">
        <span className="text-ink/55">{card.status}</span>
        <span aria-hidden="true" className="font-semibold text-field-700 transition group-hover:translate-x-0.5">
          →
        </span>
      </p>
    </Link>
  );
}

export default async function ResearchIndexPage() {
  const [wasde, grainStocks, commitments, dailyArchive] = await Promise.all([
    fetchReportCount("wasde"),
    fetchReportCount("grain_stocks"),
    fetchReportCount("commitments_of_traders"),
    fetchArchive(1),
  ]);
  const anyFailed = wasde.failed || grainStocks.failed || commitments.failed || dailyArchive.failed;
  const latestDaily = dailyArchive.entries[0]?.date ?? null;

  const groups: ResearchGroup[] = [
    {
      eyebrow: "Start here",
      heading: "The daily read",
      cards: [
        {
          href: "/research/daily",
          title: "Daily Market Report",
          body: SHOW_FUTURES
            ? "Best cash bids, prior-day settlements and regional prices — published every morning, free to read."
            : "Best cash bids and regional prices — published every morning, free to read.",
          cadence: "Daily",
          status: dailyArchive.failed
            ? "Latest report could not be checked"
            : latestDaily
              ? `Latest: ${formatReportDate(latestDaily)}`
              : "No report stored yet",
        },
        {
          href: "/research/articles",
          title: "Research Articles",
          body: "One short article per release — WASDE, export sales, crop progress, trader positioning, inspections, drought and barge — in plain language.",
          cadence: "Per release",
          status: "Seven articles, one per release",
        },
        {
          href: "/research/analysis",
          title: "Daily Market Analysis",
          body: SHOW_FUTURES
            ? "A written briefing each morning — futures, drought, barge freight, river levels and USDA news, composed from cached data."
            : "A written briefing each morning — drought, barge freight, river levels and USDA news, composed from cached data.",
          cadence: "Daily",
          status: "Every line names its source",
        },
      ],
    },
    {
      eyebrow: "Supply & demand",
      heading: "How much grain there is",
      cards: [
        {
          href: "/research/wasde",
          title: "WASDE — Supply & Demand",
          body: "U.S. and world ending stocks for corn, soybeans and wheat, straight from the monthly USDA report.",
          cadence: "Monthly · ~10th, noon ET",
          status: wasde.failed ? "Could not be checked" : `${wasde.count} report(s) ingested`,
        },
        {
          href: "/research/psd",
          title: "World Supply & Demand (PSD)",
          body: "USDA FAS Production, Supply & Distribution — world balance sheets for corn, soybeans and wheat.",
          cadence: "Monthly",
          status: "Live from FAS PSD, cached 24 hours",
        },
        {
          href: "/research/grain-stocks",
          title: "Grain Stocks",
          body: "Actual grain in bins, on and off farm, from USDA NASS — the physical count behind the balance sheet.",
          cadence: "Quarterly",
          status: grainStocks.failed
            ? "Could not be checked"
            : `${grainStocks.count} report(s) ingested`,
        },
        {
          href: "/research/crop-progress",
          title: "Crop Progress",
          body: "Planting, emergence, harvest progress and crop conditions by state through the growing season.",
          cadence: "Weekly · Mondays 4pm ET",
          status: "Progress and conditions by state",
        },
        {
          href: "/research/acreage",
          title: "Acreage by County",
          body: "Planted and harvested acres by county from USDA NASS Quick Stats — the county-level companion to the state figures.",
          cadence: "Annual",
          status: "Latest county year: 2025",
        },
        {
          href: "/research/cgc-stocks",
          title: "CGC Grain Stocks",
          body: "Weekly Canadian terminal stocks in store by region and grain — interactive charts, seasonal history and the full archive back to 2013.",
          cadence: "Weekly",
          status: "679 weeks — stocks, receipts, exports, shipments",
        },
      ],
    },
    {
      eyebrow: "Trade & flows",
      heading: "Where the grain is moving",
      cards: [
        {
          href: "/research/export-sales",
          title: "Export Sales",
          body: "U.S. export sales and shipments by destination country, from USDA FAS.",
          cadence: "Weekly · Thursdays 8:30am ET",
          status: "National totals and by destination",
        },
        {
          href: "/research/export-inspections",
          title: "Export Inspections",
          body: "What was actually loaded onto ships, by grain, port and destination.",
          cadence: "Weekly",
          status: "Live weekly data from USDA AMS / FGIS",
        },
        {
          href: "/research/vessel-flows",
          title: "Vessel Flows & Lineup Pressure",
          body: "Great Lakes / St. Lawrence grain vessel lineups by company against CGC stocks — who needs grain first.",
          cadence: "GrainTracker",
          status: "AIS, port schedules, CGC weekly",
        },
        {
          href: "/research/rail-flows",
          title: "Rail Grain Flows",
          body: "Grain by rail across North America — weekly tonnes by destination, monthly carloadings by commodity, port unloads.",
          cadence: "GrainTracker",
          status: "Railway reports, official statistics",
        },
        {
          href: "/research/barge",
          title: "Barge Freight",
          body: "Grain Transportation Report barge rates and barged grain movements on the river system.",
          cadence: "Weekly",
          status: "Live from USDA AMS",
        },
        {
          href: "/research/river-levels",
          title: "River Levels",
          body: "Mississippi gauges, Rhine / Danube levels and Gatun Lake — the water under the grain trade.",
          cadence: "Hourly",
          status: "USGS, PEGELONLINE, Panama Canal Authority",
        },
      ],
    },
    {
      eyebrow: "Markets & conditions",
      heading: "Positioning, weather and demand",
      cards: [
        {
          href: "/research/commitments-of-traders",
          title: "Commitments of Traders",
          body: "Trader positioning in CBOT futures from the CFTC — who is long, who is short, and by how much.",
          cadence: "Weekly · Fridays 3:30pm ET",
          status: commitments.failed
            ? "Could not be checked"
            : `${commitments.count} report(s) ingested`,
        },
        {
          href: "/research/drought",
          title: "Drought Monitor",
          body: "U.S. Drought Monitor statistics for the grain states, refreshed with the Thursday map.",
          cadence: "Weekly",
          status: "Live from the U.S. Drought Monitor",
        },
        {
          href: "/research/ethanol",
          title: "Fuel Ethanol",
          body: "Weekly fuel-ethanol production and stocks from the EIA — the weekly check on the corn grind.",
          cadence: "Weekly",
          status: "Awaiting the free EIA key",
        },
        {
          href: "/research/news",
          title: "USDA News",
          body: "The USDA NASS newsroom feed, refreshed every 6 hours, with grain-related items flagged.",
          cadence: "Every 6 hours",
          status: "Live from the NASS newsroom",
        },
      ],
    },
  ];

  const cardCount = groups.reduce((total, group) => total + group.cards.length, 0);

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <section className="relative overflow-hidden rounded-[2rem] bg-field-900 px-5 py-8 text-cream shadow-lift sm:px-8 sm:py-10">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">Research</p>
        <h1 className="mt-3 max-w-2xl font-serif text-3xl leading-tight tracking-tight sm:text-5xl">
          The reports behind the price, without the spreadsheet headache.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-cream/75 sm:text-base">
          Official USDA, CGC and market data for Canada and the U.S. in one place.
          Every number carries its source and date — nothing is invented, and a
          dataset with no data yet says so plainly.
        </p>
        <div className="mt-6 flex flex-wrap items-center gap-3">
          <Link href="/research/daily" className="gb-btn-primary">
            Read today&apos;s report
          </Link>
          <Link
            href="/research/articles"
            className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-cream/30 px-6 py-3 text-sm font-semibold text-cream transition hover:border-cream/60 hover:bg-cream/5"
          >
            Research articles
          </Link>
          <p className="text-sm text-cream/70">
            {cardCount} research pages · free to read
            {latestDaily ? ` · latest report ${formatReportDate(latestDaily)}` : ""}
          </p>
        </div>
      </section>

      {anyFailed ? (
        <div
          role="alert"
          className="mt-4 rounded-card border border-brass/50 bg-wheat/15 px-4 py-3 text-sm text-field-900"
        >
          Some research counts could not be loaded — the API did not respond (it may be
          waking up; first load can take up to a minute). The pages below still open.{" "}
          <Link href="/research" className="font-medium underline">
            Retry
          </Link>
        </div>
      ) : null}

      {groups.map((group) => (
        <section key={group.eyebrow} className="mt-10 sm:mt-12">
          <p className="gb-eyebrow">{group.eyebrow}</p>
          <h2 className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl">{group.heading}</h2>
          <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {group.cards.map((card) => (
              <ResearchCardLink key={card.href} card={card} />
            ))}
          </div>
        </section>
      ))}

      <StateCountyPrices />

      <div className="mt-10 sm:mt-12">
        <MarketReportSignup signupSource="research_market_report" />
      </div>
    </main>
  );
}
