import Link from "next/link";

import MarketReportSignup from "./_components/market-report-signup";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { fetchArticles, formatArticleDate } from "./research/articles/articles";
import { formatReportDate } from "./research/daily/dates";
import { fetchDailyReport } from "./research/daily/report";

const PODCAST_FEED =
  "https://muse.ai/podcasts/feed/1483676718155230/24a073b3-0814-4a39-90a8-8336f5c270b4";

const headers = buildApiHeaders();

type BestBidRow = {
  id?: string | null;
  commodity?: string | null;
  commodity_name?: string | null;
  location?: string | null;
  company_name?: string | null;
  buyer?: string | null;
  cash_price_bu?: number | null;
  basis?: number | null;
  delivery_label?: string | null;
  delivery_month?: string | null;
  captured_at?: string | null;
  currency?: string | null;
};

const PREVIEW_LOCATIONS = [
  "Brinston",
  "Cardinal",
  "Chesterville",
  "Dalkeith",
  "Embrun",
  "Johnstown",
  "Kars",
  "Lansdowne",
  "North Gower",
  "Prescott",
  "Vankleek Hill",
  "Winchester",
];

/**
 * Best-bids preview seam: one small fetch, honest failure state.
 * Uses the normalized-prices preview with the multi-location filter
 * (homepage price-load fix, 2026-12-12): fresh-snapshot rows only,
 * highest cash first, one request. The old /api/best-bids payload is
 * grouped (groups[].bids) and history-wide, so this parser read zero
 * rows from it and the cards never rendered.
 */
async function fetchBestBidsPreview(): Promise<{ rows: BestBidRow[]; failed: boolean }> {
  try {
    const locations = encodeURIComponent(PREVIEW_LOCATIONS.join(","));
    const res = await fetchResilient(
      `${API_BASE}/api/normalized-prices/preview?locations=${locations}&sort=cash_bu_desc&limit=250`,
      {
        cache: "no-store",
        headers,
      }
    );
    if (!res.ok) return { rows: [], failed: true };
    const payload = (await res.json()) as Record<string, unknown> | unknown[];
    const rows = Array.isArray(payload)
      ? payload
      : Array.isArray(payload.bids)
        ? payload.bids
        : Array.isArray(payload.rows)
          ? payload.rows
          : Array.isArray(payload.best_bids)
            ? payload.best_bids
            : Array.isArray(payload.items)
              ? payload.items
              : [];
    return { rows: rows as BestBidRow[], failed: false };
  } catch {
    return { rows: [], failed: true };
  }
}

const COMMODITY_ORDER = ["corn", "soybean", "wheat", "oat", "barley", "sorghum", "rice", "canola"];

function previewCards(rows: BestBidRow[]): BestBidRow[] {
  const byCommodity = new Map<string, BestBidRow>();
  for (const row of rows) {
    const name = (row.commodity_name ?? row.commodity ?? "Grain").trim();
    if (!byCommodity.has(name.toLowerCase())) byCommodity.set(name.toLowerCase(), row);
  }
  return [...byCommodity.values()]
    .sort((a, b) => {
      const rank = (row: BestBidRow) => {
        const name = (row.commodity_name ?? row.commodity ?? "").toLowerCase();
        const idx = COMMODITY_ORDER.findIndex((key) => name.includes(key));
        return idx === -1 ? COMMODITY_ORDER.length : idx;
      };
      return rank(a) - rank(b);
    })
    .slice(0, 6);
}

function money(value: number | null | undefined): string {
  return value == null || Number.isNaN(value) ? "—" : `$${value.toFixed(2)}`;
}

function basisLabel(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "Basis —";
  const sign = value > 0 ? "+" : "";
  return `Basis ${sign}${value.toFixed(2)}`;
}

function capturedLabel(raw?: string | null): string {
  if (!raw) return "";
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return raw;
  return date.toLocaleDateString("en-CA", { month: "short", day: "numeric" });
}

const RESEARCH_LINKS = [
  {
    href: "/research/wasde",
    title: "WASDE supply & demand",
    body: "U.S. and world balance sheets, by country, every month.",
  },
  {
    href: "/research/export-sales",
    title: "Export sales",
    body: "Weekly sales and shipments, by destination country.",
  },
  {
    href: "/research/crop-progress",
    title: "Crop progress",
    body: "Planting, emergence, harvest, and conditions by state.",
  },
  {
    href: "/research/commitments-of-traders",
    title: "Commitments of Traders",
    body: "How producers, swap dealers, and managed money are positioned.",
  },
  {
    href: "/research/acreage",
    title: "Acreage by county",
    body: "Planted and harvested acres down to the county level.",
  },
  {
    href: "/research/export-inspections",
    title: "Export inspections",
    body: "What was actually loaded onto ships, by grain and port.",
  },
];

export default async function HomePage() {
  const [bestBids, daily, articles] = await Promise.all([
    fetchBestBidsPreview(),
    fetchDailyReport(),
    fetchArticles(),
  ]);
  const cards = previewCards(bestBids.rows);
  const report = daily.report;
  const futures = (report?.futures?.items ?? []).filter((item) => item.settle != null).slice(0, 4);
  const latestArticles = (articles.list?.articles ?? []).slice(0, 3);

  return (
    <main className="mx-auto w-full max-w-7xl px-4 sm:px-6">
      {/* Hero */}
      <section className="relative mt-4 overflow-hidden rounded-[2rem] bg-field-900 text-cream shadow-lift sm:mt-8">
        <svg
          aria-hidden="true"
          viewBox="0 0 1200 420"
          preserveAspectRatio="none"
          className="pointer-events-none absolute inset-0 h-full w-full opacity-25"
        >
          <path d="M-40 420 C 260 300, 520 340, 1240 190 L1240 420 Z" fill="#3f6b3a" />
          <path d="M-40 420 C 320 350, 640 380, 1240 270 L1240 420 Z" fill="#b88b2a" opacity="0.55" />
          <g stroke="#d9b45d" strokeWidth="2" opacity="0.7">
            <path d="M120 420 L520 250" />
            <path d="M300 420 L640 255" />
            <path d="M500 420 L770 262" />
            <path d="M720 420 L910 272" />
            <path d="M950 420 L1060 285" />
          </g>
          <circle cx="1010" cy="92" r="46" fill="#d9b45d" opacity="0.85" />
        </svg>
        <div className="relative grid gap-10 px-5 py-10 sm:px-10 sm:py-14 lg:grid-cols-[1.25fr_1fr] lg:items-end">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-wheat">
              North American grain prices &amp; research
            </p>
            <h1 className="mt-4 max-w-2xl font-serif text-4xl leading-[1.05] tracking-tight sm:text-5xl lg:text-6xl">
              Know what your grain is worth, before you call the elevator.
            </h1>
            <p className="mt-5 max-w-xl text-base leading-7 text-cream/80 sm:text-lg">
              Cash bids from public boards across North America, futures and basis in one
              view, and the USDA research behind the market — every number dated and sourced.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
              <Link href="#market-report" className="gb-btn-brass">
                Get the free daily report
              </Link>
              <Link
                href="/best-bids"
                className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-cream/40 px-6 py-3 text-sm font-semibold text-cream transition hover:border-cream hover:bg-cream/10"
              >
                See today&apos;s best bids
              </Link>
            </div>
          </div>
          <dl className="grid grid-cols-3 gap-3 text-center lg:text-left">
            {[
              ["Cash bids", "Public boards, captured with source + time"],
              ["USDA research", "WASDE to county acreage, in plain language"],
              ["Every morning", "Daily report + 6-minute podcast"],
            ].map(([term, detail]) => (
              <div key={term} className="rounded-2xl bg-cream/10 p-3 backdrop-blur sm:p-4">
                <dt className="text-sm font-semibold text-wheat">{term}</dt>
                <dd className="mt-1 hidden text-xs leading-5 text-cream/75 sm:block">{detail}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {/* Best bids preview */}
      <section aria-labelledby="best-bids-heading" className="mt-10 sm:mt-14">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="gb-eyebrow">Live preview</p>
            <h2 id="best-bids-heading" className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
              Best cash bids right now
            </h2>
          </div>
          <Link href="/best-bids" className="text-sm font-semibold text-field-700 underline-offset-4 hover:underline">
            All best bids →
          </Link>
        </div>

        {bestBids.failed ? (
          <div className="mt-6 rounded-card border border-amber-300 bg-amber-50 p-5 text-amber-900 shadow-card">
            <h3 className="font-semibold">Prices are waking up</h3>
            <p className="mt-1 text-sm leading-6">
              The price service didn&apos;t respond — first load can take up to a minute.
              That&apos;s different from “no bids”: nothing could be checked yet.
            </p>
            <Link href="/" className="mt-4 inline-flex min-h-[2.75rem] items-center rounded-full border border-amber-400 bg-white px-5 py-2.5 text-sm font-semibold hover:border-amber-500">
              Retry
            </Link>
          </div>
        ) : cards.length === 0 ? (
          <div className="gb-card mt-6 p-5">
            <h3 className="font-semibold">No best bids available yet</h3>
            <p className="mt-1 text-sm leading-6 text-ink/65">
              Bids appear here once a real source provides them — GrainBids never fills
              this space with invented prices.
            </p>
          </div>
        ) : (
          <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {cards.map((row, idx) => (
              <li key={row.id ?? `${row.commodity}-${row.location}-${idx}`} className="gb-card p-5">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="font-semibold text-field-900">
                    {row.commodity_name ?? row.commodity ?? "Grain"}
                  </h3>
                  {row.captured_at ? (
                    <span className="rounded-full bg-field-100 px-2.5 py-1 text-xs font-medium text-field-800">
                      {capturedLabel(row.captured_at)}
                    </span>
                  ) : null}
                </div>
                <p className="mt-3 text-3xl font-semibold tracking-tight">
                  {money(row.cash_price_bu)}
                  <span className="ml-1 text-sm font-medium text-ink/55">/bu{row.currency ? ` ${row.currency}` : ""}</span>
                </p>
                <p className="mt-1 text-sm font-medium text-field-700">{basisLabel(row.basis)}</p>
                <p className="mt-3 text-sm leading-6 text-ink/70">
                  {[row.company_name ?? row.buyer, row.location].filter(Boolean).join(" · ") || "Buyer and location on the full board"}
                </p>
                <p className="text-sm text-ink/55">
                  Delivery: {row.delivery_label ?? row.delivery_month ?? "see board"}
                </p>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-4 text-xs leading-5 text-ink/55">
          Delayed public bids with capture times shown. Confirm price and delivery with
          the buyer before trading.
        </p>
      </section>

      {/* Daily report + podcast */}
      <section className="mt-12 grid gap-4 sm:mt-16 lg:grid-cols-2">
        <article className="gb-card p-6 sm:p-8">
          <p className="gb-eyebrow">Free every morning</p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight">Today&apos;s market report</h2>
          {report ? (
            <>
              <p className="mt-3 text-sm leading-6 text-ink/70">
                {report.subject ?? "Daily Market Report"}
                {report.date ? ` · ${formatReportDate(report.date)}` : ""}
                {report.data_as_of ? ` · Data as of ${formatReportDate(report.data_as_of)}` : ""}
              </p>
              {futures.length > 0 ? (
                <ul className="mt-5 divide-y divide-black/5">
                  {futures.map((item, idx) => (
                    <li key={`${item.symbol}-${idx}`} className="flex items-baseline justify-between gap-4 py-2.5 text-sm">
                      <span className="font-medium">
                        {item.commodity ?? item.symbol ?? "Futures"}
                        {item.contract_month ? <span className="text-ink/55"> · {item.contract_month}</span> : null}
                      </span>
                      <span className="font-semibold tabular-nums">
                        {item.settle?.toFixed(2)}
                        {item.unit ? <span className="ml-1 font-medium text-ink/55">{item.unit}</span> : null}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : null}
            </>
          ) : (
            <p className="mt-3 text-sm leading-6 text-ink/70">
              {daily.failed
                ? "The report service is waking up — the latest report is one click away."
                : "The next report is published each weekday morning."}
            </p>
          )}
          <Link href="/research/daily" className="gb-btn-primary mt-6">
            Read the daily report
          </Link>
        </article>

        <article className="overflow-hidden rounded-card bg-field-900 p-6 text-cream shadow-lift sm:p-8">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">
            GrainBids Daily · Podcast
          </p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight">
            The market in six minutes, on the drive to the field.
          </h2>
          <p className="mt-3 text-sm leading-6 text-cream/75">
            Dale and Alex walk through futures, the best cash bids, and the USDA report
            of the day — every weekday morning, in plain language.
          </p>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            <a href={PODCAST_FEED} className="gb-btn-brass">
              Subscribe by RSS
            </a>
            <Link
              href="/research/articles"
              className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-cream/40 px-6 py-3 text-sm font-semibold text-cream transition hover:border-cream hover:bg-cream/10"
            >
              Read the articles
            </Link>
          </div>
          <p className="mt-4 text-xs text-cream/55">
            Works in Apple Podcasts, Overcast, Pocket Casts, and most podcast apps.
          </p>
        </article>
      </section>

      {/* Latest articles */}
      <section aria-labelledby="articles-heading" className="mt-12 sm:mt-16">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="gb-eyebrow">One article per USDA release</p>
            <h2 id="articles-heading" className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
              Latest research, in plain language
            </h2>
          </div>
          <Link href="/research/articles" className="text-sm font-semibold text-field-700 underline-offset-4 hover:underline">
            All articles →
          </Link>
        </div>
        {latestArticles.length > 0 ? (
          <ul className="mt-6 grid gap-4 md:grid-cols-3">
            {latestArticles.map((article) => (
              <li key={article.slug ?? article.title}>
                <Link href={`/research/articles/${article.slug ?? ""}`} className="gb-card-link block h-full p-5">
                  <h3 className="font-semibold leading-snug text-field-900">
                    {article.headline ?? article.title ?? "Research article"}
                  </h3>
                  {article.as_of ? (
                    <p className="mt-2 text-sm text-ink/55">{formatArticleDate(article.as_of)}</p>
                  ) : null}
                  <span className="mt-4 inline-block text-sm font-semibold text-field-700">Read →</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <div className="gb-card mt-6 p-5 text-sm leading-6 text-ink/70">
            {articles.failed
              ? "Articles are waking up with the price service — they cover WASDE, export sales, crop progress, trader positioning, inspections, drought, and barge freight."
              : "Seven articles, one per USDA release — WASDE, export sales, crop progress, trader positioning, inspections, drought, and barge freight."}{" "}
            <Link href="/research/articles" className="font-semibold text-field-700 underline-offset-4 hover:underline">
              Browse them
            </Link>
          </div>
        )}
      </section>

      {/* Research depth */}
      <section aria-labelledby="research-heading" className="mt-12 sm:mt-16">
        <p className="gb-eyebrow">Research depth</p>
        <h2 id="research-heading" className="mt-2 max-w-2xl font-serif text-3xl tracking-tight sm:text-4xl">
          The reports behind the price, without the spreadsheet headache.
        </h2>
        <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {RESEARCH_LINKS.map((item) => (
            <li key={item.href}>
              <Link href={item.href} className="gb-card-link block h-full p-5">
                <h3 className="font-semibold text-field-900">{item.title}</h3>
                <p className="mt-1.5 text-sm leading-6 text-ink/65">{item.body}</p>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* Pricing teaser */}
      <section className="mt-12 grid gap-6 rounded-[2rem] border border-field-900/10 bg-field-50 p-6 shadow-card sm:mt-16 sm:p-10 lg:grid-cols-[1.3fr_1fr] lg:items-center">
        <div>
          <p className="gb-eyebrow">Pricing</p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
            Start free. Upgrade when the bids pay for it.
          </h2>
          <p className="mt-3 max-w-xl text-sm leading-6 text-ink/70 sm:text-base">
            Best bids, research pages, articles, and the daily report stay free. The
            Grower bundle adds Price Finder Pro and Research Pro for $88/month or
            $1,056/year CAD, with a 30-day founding trial.
          </p>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row lg:flex-col">
          <Link href="/pricing" className="gb-btn-primary">
            See bundles &amp; pricing
          </Link>
          <Link href="#market-report" className="gb-btn-secondary">
            Start with the free report
          </Link>
        </div>
      </section>

      {/* Signup (existing component, kept intact) */}
      <div className="mt-12 sm:mt-16">
        <MarketReportSignup signupSource="homepage_market_report" />
      </div>
    </main>
  );
}
