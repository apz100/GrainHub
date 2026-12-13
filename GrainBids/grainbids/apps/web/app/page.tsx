import Link from "next/link";

import MarketReportSignup from "./_components/market-report-signup";
import RegionalBestBids from "./_components/regional-best-bids";
import {
  filterPlausibleBids,
  isPlausibleBid,
  topPerCommodity,
  type BidRow,
} from "./_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { fetchArticles, formatArticleDate } from "./research/articles/articles";
import { formatReportDate } from "./research/daily/dates";
import { fetchDailyReport } from "./research/daily/report";

const PODCAST_FEED =
  "https://muse.ai/podcasts/feed/1483676718155230/24a073b3-0814-4a39-90a8-8336f5c270b4";

const headers = buildApiHeaders();

type BestBidRow = BidRow;

/**
 * Best-bids preview seam (Adam, 2026-12-12): North America best bids,
 * not Eastern Ontario. One fresh-snapshot preview request per
 * commodity, highest cash first; the card for a commodity is its top
 * fresh bid anywhere on the board, currency + location + date shown.
 * CAD and USD bids are labelled, never ranked raw against each other
 * across commodities or converted. A second, USD-only fetch per main
 * commodity feeds the U.S. regions in "Best bids by region" — without
 * it the top rows are all Canadian (CAD cash/bu is numerically
 * higher) and U.S. regions would never surface. The old
 * /api/best-bids payload is grouped and history-wide, so it is not
 * used here.
 */
const PREVIEW_COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola"];
const REGIONAL_USD_COMMODITIES = ["Corn", "Soybeans", "Wheat"];

/**
 * Example local-area basis sections (Adam, 2026-12-12): two local
 * areas shown explicitly as EXAMPLES of best basis bids near a
 * place — one Canadian, one U.S. — not the site's default region.
 * Adam's picks: Southwest Ontario for Canada ("prob best southwest
 * Ontario as Canada example"); Ohio for the U.S. (Luckey Farmers'
 * northwest-Ohio towns plus Ada/Harpster — dense fresh corn,
 * soybeans, and wheat on the board, verified live 2026-12-12).
 * Eastern Ontario / North Gower are deliberately not the example.
 * Locations are board location names that actually carry fresh
 * rows; change label + towns here to feature different areas. The
 * visitor's own area is the "Show bids near me" list below.
 */
const EXAMPLE_BASIS_AREAS = [
  {
    id: "southwest-ontario",
    country: "Canada",
    label: "Southwest Ontario",
    currency: null as string | null,
    locations: [
      "Windsor",
      "Windsor Crusher",
      "Chatham Ethanol",
      "London",
      "Ingredion London",
      "Wanstead Branch",
      "Kent FOB",
      "Essex Cty",
      "Wheatley",
      "Blenheim",
      "Arner",
      "McGregor",
      "Stoney Point",
      "South Essex Grain",
      "Lamb FOB",
      "Mdsx FOB",
    ],
  },
  {
    id: "ohio",
    country: "United States",
    label: "Ohio",
    currency: "USD" as string | null,
    locations: [
      "Haskins",
      "Bascom",
      "North Baltimore",
      "Cygnet",
      "Tontogany",
      "Bowling Green",
      "Curtice",
      "Lindsey",
      "Oak Harbor",
      "Sugar Ridge",
      "Ada",
      "Harpster",
    ],
  },
];

async function fetchPreviewRows(
  params: string,
  sort = "cash_bu_desc",
  limit = 60
): Promise<BestBidRow[] | null> {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/normalized-prices/preview?${params}&sort=${sort}&limit=${limit}`,
      { cache: "no-store", headers }
    );
    if (!res.ok) return null;
    const payload = (await res.json()) as Record<string, unknown> | unknown[];
    const rows = Array.isArray(payload)
      ? payload
      : Array.isArray(payload.rows)
        ? payload.rows
        : [];
    return rows as BestBidRow[];
  } catch {
    return null;
  }
}

async function fetchBestBidsPreview(): Promise<{
  rows: BestBidRow[];
  regionalRows: BestBidRow[];
  exampleBasisByArea: Record<string, BestBidRow[]>;
  failed: boolean;
}> {
  const [naResults, usdResults, basisResultsByArea] = await Promise.all([
    Promise.all(
      PREVIEW_COMMODITIES.map((c) => fetchPreviewRows(`commodity=${encodeURIComponent(c)}`))
    ),
    Promise.all(
      REGIONAL_USD_COMMODITIES.map((c) =>
        fetchPreviewRows(`commodity=${encodeURIComponent(c)}&currency=USD`)
      )
    ),
    Promise.all(
      EXAMPLE_BASIS_AREAS.map((area) => {
        const locations = encodeURIComponent(area.locations.join(","));
        const currency = area.currency ? `&currency=${area.currency}` : "";
        return Promise.all(
          REGIONAL_USD_COMMODITIES.map((c) =>
            fetchPreviewRows(
              `commodity=${encodeURIComponent(c)}&locations=${locations}${currency}`,
              "basis_desc",
              30
            )
          )
        );
      })
    ),
  ]);
  const rows = naResults.flatMap((r) => r ?? []);
  // Guard: until the currency filter is deployed, the API ignores the
  // parameter and returns unfiltered rows — only true USD rows may
  // feed the U.S. regions, so they stay honestly empty until then.
  const usdRows = usdResults
    .flatMap((r) => r ?? [])
    .filter((row) => (row.currency ?? "").toUpperCase() === "USD");
  const exampleRowsByArea = EXAMPLE_BASIS_AREAS.map((area, idx) => ({
    area,
    rows: basisResultsByArea[idx].flatMap((r) => r ?? []),
  }));
  const exampleRows = exampleRowsByArea.flatMap((entry) => entry.rows);
  // Outlier guard: source boards occasionally publish a wrong basis
  // (Hensall corn $9.02, 2026-12-12). Every homepage list is filtered
  // against medians from the full fetched pool; implausible rows are
  // excluded, never rescaled. See bid-regions.ts.
  const pool = [...rows, ...usdRows, ...exampleRows];
  return {
    rows: filterPlausibleBids(rows, pool),
    regionalRows: filterPlausibleBids([...rows, ...usdRows], pool),
    exampleBasisByArea: Object.fromEntries(
      exampleRowsByArea.map((entry) => [
        entry.area.id,
        filterPlausibleBids(entry.rows, pool),
      ])
    ),
    failed: naResults.every((r) => r === null),
  };
}

const COMMODITY_ORDER = ["corn", "soybean", "wheat", "oat", "barley", "sorghum", "rice", "canola"];

function previewCards(rows: BestBidRow[]): BestBidRow[] {
  const sorted = [...rows]
    .filter(isPlausibleBid)
    .sort((a, b) => (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0));
  return topPerCommodity(sorted, 12)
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
    icon: "M4 20V10m6 10V4m6 16v-7m4 7H2",
  },
  {
    href: "/research/export-sales",
    title: "Export sales",
    body: "Weekly sales and shipments, by destination country.",
    icon: "M3 17l6-6 4 4 8-8m0 0h-5m5 0v5",
  },
  {
    href: "/research/crop-progress",
    title: "Crop progress",
    body: "Planting, emergence, harvest, and conditions by state.",
    icon: "M12 21v-8m0 0c0-4 3-7 8-7 0 5-3 8-8 7Zm0-2c0-4-3-7-8-7 0 5 3 8 8 7Z",
  },
  {
    href: "/research/commitments-of-traders",
    title: "Commitments of Traders",
    body: "How producers, swap dealers, and managed money are positioned.",
    icon: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
  },
  {
    href: "/research/acreage",
    title: "Acreage by county",
    body: "Planted and harvested acres down to the county level.",
    icon: "M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Zm0 0v14m6-12v14",
  },
  {
    href: "/research/export-inspections",
    title: "Export inspections",
    body: "What was actually loaded onto ships, by grain and port.",
    icon: "M3 17h18l-2 4H5l-2-4Zm9-13v13m0-13 7 9H5l7-9Z",
  },
];

function GbIcon({ path, className = "h-6 w-6" }: { path: string; className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      <path d={path} />
    </svg>
  );
}

const PROOF_STATS = [
  ["500 markets", "in the daily report's best-bid scan"],
  ["7,548 county rows", "acreage across 3,643 counties (2025)"],
  ["66 / 66 contracts", "futures horizon priced, dated + sourced"],
  ["7 articles", "one per USDA release, in plain language"],
];

const HOW_IT_WORKS = [
  {
    step: "1",
    title: "See the best bids, by region",
    body: "Cash bids from public boards, captured with source and time — compare buyers before you call.",
  },
  {
    step: "2",
    title: "Read the why behind the price",
    body: "WASDE, export sales, crop progress, and trader positioning, turned into short plain-language articles.",
  },
  {
    step: "3",
    title: "Start every morning informed",
    body: "The free daily report and six-minute podcast land before the elevator opens. No spreadsheet homework.",
  },
];

const FAQS = [
  {
    q: "Where do the prices come from?",
    a: "Public elevator bid boards and USDA sources, captured with the source and time shown. Bids are delayed public postings, not a live trading feed — confirm price and delivery with the buyer before trading.",
  },
  {
    q: "Is GrainBids affiliated with an elevator company?",
    a: "No. GrainBids is independent and does not buy grain, broker sales, or take commissions. Every buyer is shown by the same price sort.",
  },
  {
    q: "What is free, and what costs money?",
    a: "Best bids, research pages, articles, the daily report, and the podcast are free. The Grower bundle adds Price Finder Pro and Research Pro. Paid checkout opens once payments are connected — pricing is shown honestly until then.",
  },
  {
    q: "Is there a mobile app?",
    a: "GrainBids installs as an app from your browser — Add to Home Screen on iPhone, Install on Android/Chrome. Prices always load live; the daily report and articles you have opened stay readable offline with their dates shown.",
  },
  {
    q: "Is this marketing advice?",
    a: "No. GrainBids is market information — prices, basis, and research with sources and dates. Selling decisions stay yours.",
  },
];

export default async function HomePage() {
  const [bestBids, daily, articles] = await Promise.all([
    fetchBestBidsPreview(),
    fetchDailyReport(),
    fetchArticles(),
  ]);
  const cards = previewCards(bestBids.rows);
  // Best basis per commodity in each example area — deduped by
  // canonical commodity (Adam: never one commodity twice in a list).
  const exampleBasisAreas = EXAMPLE_BASIS_AREAS.map((area) => ({
    area,
    cards: topPerCommodity(
      [...(bestBids.exampleBasisByArea[area.id] ?? [])]
        .filter((row) => isPlausibleBid(row) && row.basis != null)
        .sort((a, b) => (b.basis ?? 0) - (a.basis ?? 0)),
      6
    ),
  }));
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
          {/* Live product visual: real best-bid rows in a device frame.
              No screenshot, no invented numbers — same data as the cards
              below, honest empty state when the service is waking. */}
          <div className="gb-device" aria-label="Live preview of GrainBids best cash bids">
            <div className="gb-device-screen">
              <div className="flex items-center justify-between bg-field-900 px-5 py-3 text-cream">
                <span className="text-sm font-semibold">GrainBids</span>
                <span className="rounded-full bg-cream/15 px-2.5 py-1 text-[11px] font-medium">
                  North America · live preview
                </span>
              </div>
              {cards.length > 0 ? (
                <ul className="divide-y divide-black/5">
                  {cards.slice(0, 4).map((row, idx) => (
                    <li key={row.id ?? `hero-${idx}`} className="flex items-center justify-between gap-3 px-5 py-3.5">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-field-900">
                          {row.commodity_name ?? row.commodity ?? "Grain"}
                        </p>
                        <p className="truncate text-xs text-ink/55">
                          {[row.company_name ?? row.buyer, row.location].filter(Boolean).join(" · ") || "See full board"}
                        </p>
                      </div>
                      <div className="text-right">
                        <p className="text-base font-semibold tabular-nums">
                          {money(row.cash_price_bu)}
                          <span className="text-xs font-medium text-ink/55">/bu{row.currency ? ` ${row.currency}` : ""}</span>
                        </p>
                        <p className="text-xs font-medium text-field-700">{basisLabel(row.basis)}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="px-5 py-8 text-sm leading-6 text-ink/65">
                  {bestBids.failed
                    ? "Prices are waking up — first load can take up to a minute. Nothing is shown until real bids respond."
                    : "Best bids appear here once a real source provides them."}
                </p>
              )}
              <div className="border-t border-black/5 bg-field-50 px-5 py-3 text-xs leading-5 text-ink/60">
                Delayed public bids, capture times on the full board.
                <Link href="/best-bids" className="ml-1 font-semibold text-field-700 underline-offset-4 hover:underline">
                  All best bids →
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Honest proof strip: data scale, not user claims. */}
      <section aria-label="GrainBids data scale" className="mt-6">
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {PROOF_STATS.map(([term, detail]) => (
            <div key={term} className="gb-card p-4 text-center sm:p-5">
              <dt className="font-serif text-2xl tracking-tight text-field-900 sm:text-3xl">{term}</dt>
              <dd className="mt-1 text-xs leading-5 text-ink/60">{detail}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-center text-xs text-ink/50">
          Independent — no elevator affiliation, no commissions, every number dated and sourced.
        </p>
      </section>

      {/* Best bids preview */}
      <section aria-labelledby="best-bids-heading" className="mt-10 sm:mt-14">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="gb-eyebrow">Live preview</p>
            <h2 id="best-bids-heading" className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
              Best bids in North America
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
          Top fresh bid per commodity across the whole board, ranked within its
          own currency — CAD and USD bids are labelled, never converted or
          compared raw. Delayed public bids; confirm price and delivery with the
          buyer before trading.
        </p>
      </section>

      <RegionalBestBids rows={bestBids.regionalRows} />

      {/* Example local-area basis: two examples, Canadian + U.S.,
          explicitly examples — not a default region (Adam, Dec 12). */}
      <section aria-labelledby="example-basis-heading" className="mt-10 sm:mt-14">
        <p className="gb-eyebrow">Example local areas</p>
        <h2
          id="example-basis-heading"
          className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl"
        >
          Example: best basis, Canada and the U.S.
        </h2>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/65">
          Two local boards shown as examples of how basis compares across nearby
          buyers — best basis per commodity in each. Use “Bids near you” below
          for your own area.
        </p>
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          {exampleBasisAreas.map(({ area, cards: areaCards }) => (
            <article key={area.id} className="gb-card p-5">
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">
                Example · {area.country}
              </p>
              <h3 className="mt-1 font-serif text-2xl tracking-tight text-field-900">
                Best basis near {area.label}
              </h3>
              {areaCards.length === 0 ? (
                <p className="mt-4 text-sm leading-6 text-ink/65">
                  {bestBids.failed
                    ? "Prices are waking up — first load can take up to a minute. Nothing is shown until real bids respond."
                    : "Best basis bids appear here once a real source provides them."}
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-black/5">
                  {areaCards.map((row, idx) => (
                    <li
                      key={row.id ?? `${area.id}-basis-${idx}`}
                      className="flex items-baseline justify-between gap-3 py-3"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-field-900">
                          {row.commodity_name ?? row.commodity ?? "Grain"}
                          {row.captured_at ? (
                            <span className="ml-2 rounded-full bg-field-100 px-2 py-0.5 text-[11px] font-medium text-field-800">
                              {capturedLabel(row.captured_at)}
                            </span>
                          ) : null}
                        </p>
                        <p className="truncate text-xs leading-5 text-ink/55">
                          {[row.company_name ?? row.buyer, row.location]
                            .filter(Boolean)
                            .join(" · ") || "Buyer and location on the full board"}
                        </p>
                        <p className="truncate text-xs leading-5 text-ink/55">
                          Cash {money(row.cash_price_bu)}/bu
                          {row.currency ? ` ${row.currency}` : ""} · Delivery:{" "}
                          {row.delivery_label ?? row.delivery_month ?? "see board"}
                          {row.futures_month ? ` · Futures: ${row.futures_month}` : ""}
                        </p>
                      </div>
                      <p className="shrink-0 text-right">
                        <span className="text-xl font-semibold tabular-nums text-field-700">
                          {basisLabel(row.basis).replace("Basis ", "")}
                        </span>
                        <span className="block text-[11px] font-medium text-ink/55">
                          basis/bu
                        </span>
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          ))}
        </div>
      </section>

      <RegionalBestBids rows={bestBids.regionalRows} mode="near" />

      {/* How it works + audience split */}
      <section aria-labelledby="how-heading" className="gb-band mt-12 sm:mt-16">
        <p className="gb-eyebrow">How GrainBids works</p>
        <h2 id="how-heading" className="mt-2 max-w-2xl font-serif text-3xl tracking-tight sm:text-4xl">
          From “what’s it worth?” to a confident call, in three steps.
        </h2>
        <ol className="mt-8 grid gap-4 md:grid-cols-3">
          {HOW_IT_WORKS.map((item) => (
            <li key={item.step} className="rounded-card bg-field-50 p-5">
              <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-field-800 font-serif text-lg text-wheat">
                {item.step}
              </span>
              <h3 className="mt-4 font-semibold text-field-900">{item.title}</h3>
              <p className="mt-1.5 text-sm leading-6 text-ink/65">{item.body}</p>
            </li>
          ))}
        </ol>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <article className="rounded-card border border-field-900/10 p-5">
            <h3 className="font-semibold text-field-900">For farmers</h3>
            <p className="mt-1.5 text-sm leading-6 text-ink/65">
              Compare nearby bids by delivery month, follow basis against futures, and
              hear the market in six minutes on the drive to the field.
            </p>
            <Link href="/best-bids" className="mt-3 inline-block text-sm font-semibold text-field-700 underline-offset-4 hover:underline">
              Compare best bids →
            </Link>
          </article>
          <article className="rounded-card border border-field-900/10 p-5">
            <h3 className="font-semibold text-field-900">For merchandisers &amp; elevators</h3>
            <p className="mt-1.5 text-sm leading-6 text-ink/65">
              Regional averages, trader positioning, export pace, and county acreage —
              the research layer behind the bid, in one place.
            </p>
            <Link href="/research" className="mt-3 inline-block text-sm font-semibold text-field-700 underline-offset-4 hover:underline">
              Open the research →
            </Link>
          </article>
        </div>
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
                <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-field-100 text-field-700">
                  <GbIcon path={item.icon} />
                </span>
                <h3 className="mt-4 font-semibold text-field-900">{item.title}</h3>
                <p className="mt-1.5 text-sm leading-6 text-ink/65">{item.body}</p>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* Pricing cards */}
      <section aria-labelledby="pricing-heading" className="mt-12 sm:mt-16">
        <p className="gb-eyebrow">Pricing</p>
        <h2 id="pricing-heading" className="mt-2 max-w-2xl font-serif text-3xl tracking-tight sm:text-4xl">
          Start free. Upgrade when the bids pay for it.
        </h2>
        <div className="mt-8 grid gap-4 lg:grid-cols-2">
          <article className="gb-card p-6 sm:p-8">
            <h3 className="font-semibold text-field-900">Free</h3>
            <p className="mt-2 font-serif text-4xl tracking-tight">
              $0<span className="ml-1 text-base font-medium text-ink/55">forever</span>
            </p>
            <ul className="mt-5 grid gap-2.5">
              {[
                "Best cash bids with source + capture time",
                "Daily market report + GrainBids Daily podcast",
                "Seven research articles, one per USDA release",
                "WASDE, export sales, COT, county acreage pages",
              ].map((line) => (
                <li key={line} className="gb-check">
                  <span aria-hidden="true" className="mt-0.5 text-field-700">✓</span>
                  <span>{line}</span>
                </li>
              ))}
            </ul>
            <Link href="#market-report" className="gb-btn-secondary mt-6 w-full sm:w-auto">
              Start with the free report
            </Link>
          </article>
          <article className="relative overflow-hidden rounded-card bg-field-900 p-6 text-cream shadow-lift sm:p-8">
            <span className="absolute right-5 top-5 rounded-full bg-wheat px-3 py-1 text-xs font-semibold text-ink">
              Founding trial · 30 days
            </span>
            <h3 className="font-semibold">Grower bundle</h3>
            <p className="mt-2 font-serif text-4xl tracking-tight">
              $88<span className="ml-1 text-base font-medium text-cream/65">/month CAD</span>
            </p>
            <p className="mt-1 text-sm text-cream/65">or $1,056/year CAD · Price Finder Pro + Research Pro</p>
            <ul className="mt-5 grid gap-2.5">
              {[
                "Everything in Free",
                "Full price-finder depth across buyers and delivery months",
                "Research Pro depth behind every report",
                "Cancel anytime; founding trial first",
              ].map((line) => (
                <li key={line} className="gb-check">
                  <span aria-hidden="true" className="mt-0.5 text-wheat">✓</span>
                  <span>{line}</span>
                </li>
              ))}
            </ul>
            <Link href="/pricing" className="gb-btn-brass mt-6 w-full sm:w-auto">
              See bundles &amp; pricing
            </Link>
            <p className="mt-3 text-xs leading-5 text-cream/55">
              Paid checkout opens once payments are connected — no card is taken today.
            </p>
          </article>
        </div>
      </section>

      {/* App / PWA */}
      <section aria-labelledby="app-heading" className="gb-band mt-12 sm:mt-16">
        <div className="grid items-center gap-8 lg:grid-cols-[1.2fr_1fr]">
          <div>
            <p className="gb-eyebrow">GrainBids on your phone</p>
            <h2 id="app-heading" className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
              Install it like an app. No app store needed.
            </h2>
            <p className="mt-3 max-w-xl text-sm leading-6 text-ink/70 sm:text-base">
              Add GrainBids to your home screen and it opens full-screen like an app.
              Prices always load live — stale numbers are never shown as current — and
              the daily report and articles you have opened stay readable offline,
              dates shown.
            </p>
            <ul className="mt-5 grid gap-2.5">
              {[
                "iPhone: Share → Add to Home Screen",
                "Android / Chrome: tap Install when prompted",
                "Daily report + podcast ready before the elevator opens",
              ].map((line) => (
                <li key={line} className="gb-check">
                  <span aria-hidden="true" className="mt-0.5 text-field-700">✓</span>
                  <span>{line}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="gb-device" aria-hidden="true">
            <div className="gb-device-screen p-5">
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-field-700">
                GrainBids Daily
              </p>
              <p className="mt-2 font-serif text-2xl leading-tight tracking-tight text-field-900">
                The market in six minutes.
              </p>
              <div className="mt-5 flex items-center gap-3">
                <span className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-field-800 text-wheat">
                  <GbIcon path="M8 5v14l11-7z" className="h-6 w-6" />
                </span>
                <div>
                  <p className="text-sm font-semibold">Today&apos;s episode</p>
                  <p className="text-xs text-ink/55">Futures · best bids · report of the day</p>
                </div>
              </div>
              <div className="mt-5 grid gap-2 text-sm">
                {cards.slice(0, 3).map((row, idx) => (
                  <p key={row.id ?? `app-${idx}`} className="flex items-baseline justify-between gap-3 rounded-xl bg-field-50 px-3.5 py-2.5">
                    <span className="truncate font-medium">{row.commodity_name ?? row.commodity ?? "Grain"}</span>
                    <span className="font-semibold tabular-nums">{money(row.cash_price_bu)}/bu</span>
                  </p>
                ))}
                {cards.length === 0 ? (
                  <p className="rounded-xl bg-field-50 px-3.5 py-2.5 text-ink/60">
                    Best bids load live when you open the app.
                  </p>
                ) : null}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section aria-labelledby="faq-heading" className="mt-12 sm:mt-16">
        <p className="gb-eyebrow">Questions</p>
        <h2 id="faq-heading" className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
          Straight answers, before you sign up.
        </h2>
        <div className="mt-6 grid gap-3">
          {FAQS.map((item) => (
            <details key={item.q} className="gb-faq">
              <summary>
                {item.q}
                <span aria-hidden="true" className="text-field-700">+</span>
              </summary>
              <p className="px-5 pb-5 text-sm leading-6 text-ink/70">{item.a}</p>
            </details>
          ))}
        </div>
      </section>

      {/* Signup (existing component, kept intact) */}
      <div className="mt-12 sm:mt-16">
        <MarketReportSignup signupSource="homepage_market_report" />
      </div>

      {/* Closing CTA */}
      <section className="mt-12 pb-24 text-center sm:mt-16 sm:pb-16">
        <h2 className="mx-auto max-w-2xl font-serif text-3xl tracking-tight sm:text-4xl">
          Your best bid is easier to find than you think.
        </h2>
        <p className="mx-auto mt-3 max-w-xl text-sm leading-6 text-ink/65 sm:text-base">
          Without a comparison, you are calling around and guessing. With GrainBids,
          the bids, the research, and the morning report are in one place — free to start.
        </p>
        <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row">
          <Link href="#market-report" className="gb-btn-primary">
            Get the free daily report
          </Link>
          <Link href="/best-bids" className="gb-btn-secondary">
            See today&apos;s best bids
          </Link>
        </div>
      </section>

      {/* Sticky mobile CTA */}
      <div className="gb-sticky-cta fixed inset-x-0 bottom-0 z-40 border-t border-field-900/10 bg-cream/95 px-4 pt-3 backdrop-blur sm:hidden">
        <Link href="#market-report" className="gb-btn-primary w-full">
          Get the free daily report
        </Link>
      </div>
    </main>
  );
}
