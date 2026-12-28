import Link from "next/link";
import { unstable_cache } from "next/cache";

import MarketReportSignup from "./_components/market-report-signup";
import {
  buyerLocationLabel,
  displayCurrency,
  buyerName,
  filterHomepageBids,
  filterPlausibleBids,
  monthYearLabel,
  regionForRow,
  topBidsByRegion,
  basisMoversByCommodity,
  commodityKey,
  isPlausibleBid,
  topPerCommodity,
  LOCAL_AREAS,
  localAreaBoardLocations,
  filterRowsToLocalArea,
  distinctCommodityCount,
  type BidRow,
} from "./_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { SHOW_FUTURES } from "@/lib/features";
import { formatReportDate } from "./research/daily/dates";
import { fetchDailyReport } from "./research/daily/report";
import {
  PREVIEW_COMMODITIES,
  REGIONAL_USD_COMMODITIES,
  WCB_TARGETED_BOARDS,
  buildHomepagePreviewRequests,
  parseHomepageSnapshot,
} from "./_components/homepage-fetch";

const PODCAST_FEED =
  "https://muse.ai/podcasts/feed/1483676718155230/24a073b3-0814-4a39-90a8-8336f5c270b4";

const headers = buildApiHeaders();

// ISR: without this the homepage is prerendered once at deploy
// time — if the API is down then, empty price tables are baked in
// forever (2026-12-17). Regenerate every 5 minutes; the cached
// board above keeps last-good prices serving between refreshes.
export const revalidate = 300;

// Force-dynamic (2026-12-17): ISR regeneration kept serving the
// empty board baked in at deploy time (build prerenders while the
// API redeploys on the same push), and background regen never
// replaced it. Rendering per request means the first visitor
// after a deploy waits for the real board (~20s cold batch,
// inside maxDuration) and every load after that hits the
// 15-minute data cache below — tables load, never blank.
export const dynamic = "force-dynamic";

// The aggregated preview batch takes ~20s cold on the free-tier
// API (24 pools, one request). Without maxDuration the Vercel
// regeneration function is killed at the platform default before
// the fetch finishes, so ISR kept re-caching the empty board
// (2026-12-17: tables blank while /best-bids showed rows).
// 60s lets a cold batch + daily report complete; repeat loads
// serve from ISR/data cache and never wait on this.
export const maxDuration = 60;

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

/**
 * Local-area radius cards (Adam, 2026-12-16): "Best bids in your
 * local area" — Best bid within 100 km of London, ON and Best bid
 * within 70 miles of Lafayette, Indiana. Areas, town coordinates,
 * and the exact-name radius gate live in bid-regions.ts
 * (LOCAL_AREAS); bid rows carry no coordinates of their own.
 */
async function fetchPreviewRows(
  params: string,
  sort = "cash_bu_desc",
  limit = 60
): Promise<BestBidRow[] | null> {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/normalized-prices/preview?${params}&sort=${sort}&limit=${limit}`,
      { cache: "no-store", headers, timeoutMs: 45_000, retries: 0 }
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

type PreviewPools = {
  naResults: Array<BestBidRow[] | null>;
  usdResults: Array<BestBidRow[] | null>;
  wcbResults: Array<BestBidRow[] | null>;
  basisResultsByArea: Array<Array<BestBidRow[] | null>>;
  moverResults: Array<BestBidRow[] | null>;
};

function assembleBestBidsPreview({
  naResults,
  usdResults,
  wcbResults,
  basisResultsByArea,
  moverResults,
}: PreviewPools) {
  const rows = naResults.flatMap((r) => r ?? []);
  // Guard: until the currency filter is deployed, the API ignores the
  // parameter and returns unfiltered rows — only true USD rows may
  // feed the U.S. regions, so they stay honestly empty until then.
  const usdRows = [
    ...usdResults.flatMap((r) => r ?? []),
    ...wcbResults.flatMap((r) => r ?? []),
  ].filter((row) => (row.currency ?? "").toUpperCase() === "USD");
  const localRowsByArea = LOCAL_AREAS.map((area, idx) => ({
    area,
    // Exact-name radius gate: the API locations= filter is a
    // substring match, so membership is decided here, never there.
    rows: filterRowsToLocalArea(basisResultsByArea[idx].flatMap((r) => r ?? []), area),
  }));
  const localRows = localRowsByArea.flatMap((entry) => entry.rows);
  const moverRows = moverResults.flatMap((r) => r ?? []);
  // Outlier guard: source boards occasionally publish a wrong basis
  // (Hensall corn $9.02, 2026-12-12). Every homepage list is filtered
  // against medians from the full fetched pool; implausible rows are
  // excluded, never rescaled. See bid-regions.ts.
  const pool = [...rows, ...usdRows, ...localRows];
  // North Gower never featured on homepage pools (Adam boundary).
  return {
    rows: filterHomepageBids(filterPlausibleBids(rows, pool)),
    regionalRows: filterHomepageBids(filterPlausibleBids([...rows, ...usdRows], pool)),
    moverRows: filterHomepageBids(filterPlausibleBids(moverRows, [...pool, ...moverRows])),
    localBasisByArea: Object.fromEntries(
      localRowsByArea.map((entry) => [
        entry.area.id,
        // Fallback pool (Adam, 2026-12-16: Lafayette showed 2
        // commodities live): if a dedicated local fetch times
        // out, rows already in the regional pool still fill
        // the card. The exact-name radius gate decides
        // membership either way — never the fetch.
        filterHomepageBids(
          filterPlausibleBids(
            filterRowsToLocalArea([...entry.rows, ...rows, ...usdRows], entry.area),
            pool
          )
        ),
      ])
    ),
    failed: naResults.every((r) => r === null),
  };
}


async function fetchBestBidsPreviewLegacy(): Promise<{
  rows: BestBidRow[];
  regionalRows: BestBidRow[];
  moverRows: BestBidRow[];
  localBasisByArea: Record<string, BestBidRow[]>;
  failed: boolean;
}> {
  const [naResults, usdResults, wcbResults, basisResultsByArea, moverResults] = await Promise.all([
    Promise.all(
      PREVIEW_COMMODITIES.map((c) => fetchPreviewRows(`commodity=${encodeURIComponent(c)}`))
    ),
    // Regional USD pool widened 60 -> 200/commodity (Adam,
    // 2026-12-16): at 60 the cash-ranked pool was all Eastern Corn
    // Belt / Plains tops and Western Corn Belt (IA/MN/MO/WI) never
    // surfaced, so its Top-bids tile went missing. 200 reaches the
    // WCB boards (live check: corn + soybeans render).
    Promise.all(
      REGIONAL_USD_COMMODITIES.map((c) =>
        fetchPreviewRows(
          `commodity=${encodeURIComponent(c)}&currency=USD`,
          "cash_bu_desc",
          200
        )
      )
    ),
    // Western Corn Belt targeted boards (Adam, 2026-12-16
    // 20:39 EST: corn + soybeans + wheat, top 3 each). The USD
    // top-200 pool cannot reach WCB wheat (ALCIVIA Evansville
    // $4.75 / Country Visions Chilton $4.62 sit below the pool
    // cutoff ~$5.13) or the 3rd WCB corn bid (Nexus $4.38), so
    // fetch the proven WCB boards directly by source_name.
    // Checked live 2026-12-16: ALCIVIA + Country Visions are
    // the only mapped WCB boards carrying wheat.
    Promise.all(
      WCB_TARGETED_BOARDS.map(([c, source]) =>
        fetchPreviewRows(
          `commodity=${encodeURIComponent(c)}&currency=USD&source_name=${encodeURIComponent(source)}`,
          "cash_bu_desc",
          30
        )
      )
    ),
    Promise.all(
      LOCAL_AREAS.map((area) => {
        const locations = encodeURIComponent(localAreaBoardLocations(area).join(","));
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
    // Basis movers (Adam, 2026-12-16): biggest 3 movers each for
    // corn/soybeans/wheat. The cash-ranked pools above cannot
    // answer that (wheat's cash pool held 2 mover companies), so
    // fetch each commodity ranked by |basis_change| directly.
    Promise.all(
      REGIONAL_USD_COMMODITIES.map((c) =>
        fetchPreviewRows(
          `commodity=${encodeURIComponent(c)}`,
          "basis_change_desc",
          60
        )
      )
    ),
  ]);
  return assembleBestBidsPreview({
    naResults,
    usdResults,
    wcbResults,
    basisResultsByArea,
    moverResults,
  });
}

type BestBidsPreview = Awaited<ReturnType<typeof fetchBestBidsPreviewLegacy>>;

/**
 * Aggregated homepage fetch (speed pass): one POST returns all 24
 * named preview pools, computed once and cached server-side for
 * 5 minutes; Next's data cache holds the assembled result for the
 * same window, so repeat homepage loads make zero API requests.
 * Any failure (e.g. API deploy lagging the web deploy) falls back
 * to the legacy parallel fetch rather than rendering empty.
 */
function assembleFromPools(
  pools: Record<string, BestBidRow[]>
): BestBidsPreview {
  const pool = (key: string): BestBidRow[] => {
    const rows = pools[key];
    if (!Array.isArray(rows)) throw new Error(`preview-batch missing ${key}`);
    return rows;
  };
  return assembleBestBidsPreview({
    naResults: PREVIEW_COMMODITIES.map((c) => pool(`na:${c}`)),
    usdResults: REGIONAL_USD_COMMODITIES.map((c) => pool(`usd:${c}`)),
    wcbResults: WCB_TARGETED_BOARDS.map(([c, source]) =>
      pool(`wcb:${c}:${source}`)
    ),
    basisResultsByArea: LOCAL_AREAS.map((area) =>
      REGIONAL_USD_COMMODITIES.map((c) => pool(`local:${area.id}:${c}`))
    ),
    moverResults: REGIONAL_USD_COMMODITIES.map((c) => pool(`mover:${c}`)),
  });
}

/**
 * Static snapshot first (2026-12-23 egress fix): the ingestion job
 * publishes the exact homepage pools to Cloudflare R2 twice daily;
 * reading that CDN copy keeps public homepage reads off Supabase
 * entirely. Unset env, missing/invalid/stale snapshot, or any fetch
 * failure falls through to the API batch below -- display, rows and
 * capture-date labelling are identical either way.
 */
async function fetchBestBidsPreviewFromSnapshot(): Promise<BestBidsPreview | null> {
  const base = (process.env.SNAPSHOT_BASE_URL || "").trim().replace(/\/$/, "");
  if (!base) return null;
  try {
    const res = await fetchResilient(`${base}/snapshots/homepage-latest.json`, {
      cache: "no-store",
      timeoutMs: 10_000,
      retries: 0,
    });
    if (!res.ok) return null;
    const snapshot = parseHomepageSnapshot(await res.json());
    if (!snapshot) return null;
    return assembleFromPools(
      snapshot.pools as Record<string, BestBidRow[]>
    );
  } catch {
    return null;
  }
}

async function fetchBestBidsPreviewAggregated(): Promise<BestBidsPreview> {
  const fromSnapshot = await fetchBestBidsPreviewFromSnapshot();
  if (fromSnapshot && !fromSnapshot.failed && fromSnapshot.regionalRows.length > 0) {
    return fromSnapshot;
  }
  const requests = buildHomepagePreviewRequests();
  const res = await fetchResilient(
    `${API_BASE}/api/normalized-prices/preview-batch`,
    {
      method: "POST",
      cache: "no-store",
      headers: { ...headers, "Content-Type": "application/json" },
      body: JSON.stringify({ requests }),
      // Cold batch measured ~20s; 30s raced the platform
      // function limit and lost. ISR regen is background work,
      // so waiting for real rows beats caching an empty board.
      timeoutMs: 55_000,
      retries: 0,
    }
  );
  if (!res.ok) throw new Error(`preview-batch ${res.status}`);
  const payload = (await res.json()) as {
    pools?: Record<string, BestBidRow[]>;
  };
  return assembleFromPools(payload.pools ?? {});
}

/**
 * Never-blank price tables (Adam, 2026-12-17): a failed/empty
 * refresh throws so the last good board stays cached and keeps
 * serving (stale-while-revalidate), labelled by capture date.
 * Only a cold cache with the API down renders the honest empty
 * state.
 */

/**
 * Price-cache window key: ingestion runs ~08:05 + ~15:05 Toronto
 * and takes up to ~1h, so the homepage board refreshes at
 * 10:00 / 17:00 Toronto instead of every 30 min (Supabase egress).
 * Web refetch every 15 min is cheap: the API serves its saved
 * copy until new captures land, so Supabase is only re-read
 * after ingestion finishes. Failed refresh still throws,
 * keeping last-good board serving (never blank).
 */
function priceRefreshWindowKey(now = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Toronto",
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hour12: false,
  }).formatToParts(now);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "00";
  const hour = Number(get("hour")) % 24;
  const window = hour >= 17 ? "pm" : hour >= 10 ? "am" : "overnight";
  return `${get("year")}-${get("month")}-${get("day")}-${window}`;
}

const fetchBestBidsPreviewCached = unstable_cache(
  async (_window: string): Promise<BestBidsPreview> => {
    let result: BestBidsPreview;
    try {
      result = await fetchBestBidsPreviewAggregated();
    } catch {
      result = await fetchBestBidsPreviewLegacy();
    }
    if (result.failed || result.regionalRows.length === 0) {
      throw new Error("Homepage price board unavailable; keeping last good board");
    }
    return result;
  },
  ["homepage-preview-batch-v4"],
  { revalidate: 900, tags: ["homepage-bids"] }
);

async function fetchBestBidsPreview(): Promise<BestBidsPreview> {
  try {
    return await fetchBestBidsPreviewCached(priceRefreshWindowKey());
  } catch {
    return {
      rows: [],
      regionalRows: [],
      moverRows: [],
      localBasisByArea: {},
      failed: true,
    };
  }
}

const fetchDailyReportCached = unstable_cache(
  async (_window: string) => {
    const daily = await fetchDailyReport();
    // Never cache a failed fetch as an empty report for 5 minutes.
    if (daily.failed) throw new Error("daily report fetch failed");
    return daily;
  },
  ["homepage-daily-report-v4"],
  { revalidate: 900, tags: ["homepage-daily-report"] }
);

async function fetchHomepageDailyReport() {
  try {
    return await fetchDailyReportCached(priceRefreshWindowKey());
  } catch {
    return { report: null, failed: true, notFound: false };
  }
}

const COMMODITY_ORDER = ["corn", "soybean", "wheat", "oat", "barley", "sorghum", "rice", "canola"];

function previewCards(rows: BestBidRow[]): BestBidRow[] {
  const sorted = [...rows]
    .filter(isPlausibleBid)
    // Hero phone preview (Adam, 2026-12-16): Company - Town on
    // every row, no bare company names.
    .filter((row) => buyerLocationLabel(row).includes(" \u00b7 "))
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

function settlementLabel(value: number | null | undefined, unit?: string | null): string {
  // Settlements arrive in cents/bushel; display $/bu (Adam, 2026-12-16).
  if (value == null || Number.isNaN(value)) return "—";
  if (unit === "$/short ton") return `$${value.toFixed(2)}/short ton`;
  if (unit === "cents/pound") return `$${(value / 100).toFixed(2)}/lb`;
  return `$${(value / 100).toFixed(2)}/bu`;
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

/** Latest capture date across board rows, Toronto calendar day. */
function latestCapturedDay(rows: BestBidRow[]): string | null {
  let latest: Date | null = null;
  for (const row of rows) {
    if (!row.captured_at) continue;
    const date = new Date(row.captured_at);
    if (!Number.isNaN(date.getTime()) && (!latest || date > latest)) latest = date;
  }
  if (!latest) return null;
  return latest.toLocaleDateString("en-CA", {
    timeZone: "America/Toronto",
    month: "short",
    day: "numeric",
  });
}

function torontoTodayLabel(): string {
  return new Date().toLocaleDateString("en-CA", {
    timeZone: "America/Toronto",
    month: "short",
    day: "numeric",
  });
}

const RESEARCH_LINKS = [
  {
    href: "/research/wasde",
    title: "WASDE supply & demand",
    body: "U.S. and world balance sheets, by country, every month.",
    example: "Example · Dec 2026: U.S. corn ending stocks 1,858 million bu, soybeans 300, wheat 748.",
    icon: "M4 20V10m6 10V4m6 16v-7m4 7H2",
  },
  {
    href: "/research/export-sales",
    title: "Export sales",
    body: "Weekly sales and shipments, by destination country.",
    example: "Example: this week\u2019s corn and soybean sales, split by buyer country.",
    icon: "M3 17l6-6 4 4 8-8m0 0h-5m5 0v5",
  },
  {
    href: "/research/crop-progress",
    title: "Crop progress",
    body: "Planting, emergence, harvest, and conditions by state.",
    example: "Example: harvest progress by state, updated weekly in season.",
    icon: "M12 21v-8m0 0c0-4 3-7 8-7 0 5-3 8-8 7Zm0-2c0-4-3-7-8-7 0 5 3 8 8 7Z",
  },
  {
    href: "/research/commitments-of-traders",
    title: "Commitments of Traders",
    body: "How producers, swap dealers, and managed money are positioned.",
    example: "Example: managed-money net position in corn, week by week.",
    icon: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
  },
  {
    href: "/research/acreage",
    title: "Acreage by county",
    body: "Planted and harvested acres down to the county level.",
    example: "Example · 2025 planted acres for 3,643 counties.",
    icon: "M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Zm0 0v14m6-12v14",
  },
  {
    href: "/research/export-inspections",
    title: "Export inspections",
    body: "What was actually loaded onto ships, by grain and port.",
    example: "Example: weekly corn inspections by port region.",
    icon: "M3 17h18l-2 4H5l-2-4Zm9-13v13m0-13 7 9H5l7-9Z",
  },
  {
    href: "/research/grain-stocks",
    title: "Grain stocks",
    body: "How much grain is sitting in bins and elevators, by state.",
    example: "Example: quarterly on-farm vs off-farm corn stocks.",
    icon: "M4 21V8l8-5 8 5v13M4 21h16M9 21v-6h6v6",
  },
  {
    href: "/research/drought",
    title: "Drought monitor",
    body: "Where dryness is building across corn and soybean country.",
    example: "Example: share of corn area in drought, updated weekly.",
    icon: "M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1m0-12.8-2.1 2.1M7.7 16.3l-2.1 2.1",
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

const MAIN_FEATURE_SECTIONS = [
  {
    eyebrow: "Search bids",
    title: "Find nearby cash bids in seconds",
    body: "Use your location, choose a grain, and set how far you will haul. GrainBids ranks fresh public bids near you by flat cash price and basis, grouped so delivery months compare cleanly before you sell.",
    features: [
      "Search by grain, location, and haul radius",
      "Best bids grouped by delivery month",
      "Cash price and basis on every bid",
      "Save searches and get price alerts",
    ],
    href: "/best-bids",
    cta: "Search best bids",
  },
  {
    eyebrow: "Grain price coverage",
    title: "One search instead of checking buyer websites one by one",
    body: "Cash bids from public elevator boards across Ontario and the U.S. Midwest and Plains, plus USDA state and regional bids — captured with source and time, outliers excluded, never invented.",
    features: [
      "Regional best bids: Ontario and U.S. Midwest on the front page",
      "Best cash and best basis by region, per commodity",
      "Province and state averages labelled as averages, never as bids",
      "Every number dated, sourced, and currency-labelled",
    ],
    href: "/regional-prices",
    cta: "Explore regional prices",
  },
  {
    eyebrow: "Watchlist & price alerts",
    title: "Save your searches. Get told when the bid hits your number.",
    body: "Keep your frequent grain, location, and delivery-month searches in a watchlist, set a target cash price or basis, and restrict alerts to the months you actually want to sell in.",
    features: [
      "Saved searches for your grains and delivery points",
      "Target cash-price and target-basis alerts",
      "Restrict alerts to specific delivery months",
      "Price alerts are free",
    ],
    href: "/watchlists",
    cta: "Open watchlists",
  },
];

const ONLY_ON_GRAINBIDS_SECTIONS = [
  {
    eyebrow: "Vessel flows",
    title: "Great Lakes vessel flows and stocks pressure",
    body: "We track which grain ships are loading and unloading at each company dock on the Seaway and Great Lakes, how much each vessel can carry, and how much grain is left in local terminal and port stocks — so you can see the full supply-and-demand picture of grain moving by vessel across Eastern Canada, including grain headed for export.",
    features: [
      "Ships loading and unloading, by terminal and company dock",
      "Vessel size and capacity, so lineup tonnage is real",
      "Local stocks left against the lineup — supply vs. demand",
    ],
    href: "/research/vessel-flows",
    cta: "See vessel flows",
  },
  {
    eyebrow: "Rail flows",
    title: "Rail flows: where grain moves by rail",
    body: "Grain moving by rail across North America — weekly destination tonnes, monthly commodity carloadings, and port unloads, from free public rail sources with gaps labelled.",
    features: [
      "Weekly destination tonnes: Vancouver, Thunder Bay, U.S. and domestic",
      "Monthly carloadings by commodity — wheat, canola, cereals, oilseeds",
      "Grain cars unloaded at export terminals each week",
    ],
    href: "/research/rail-flows",
    cta: "See rail flows",
  },
  {
    eyebrow: "CGC grain stocks",
    title: "Weekly terminal stocks, by region and grain",
    body: "Official Canadian Grain Commission weekly stocks in store at Thunder Bay, Bay & Lakes, and St. Lawrence terminals — the grain already positioned against vessel and rail demand.",
    features: [
      "Week ended Dec 6, 2026: Thunder Bay 631k t, Bay & Lakes 331k t, St. Lawrence 852k t",
      "Stocks by grain — wheat, durum, corn, soybeans, canola, oats, and barley",
      "Interactive charts and archive back to 2013, by region, grain and week",
    ],
    href: "/research/cgc-stocks",
    cta: "See CGC stocks",
  },
];

// Adam, 2026-12-16 (reorder): main feature section directly
// underneath the four proof tiles — Search bids, Grain price coverage,
// Watchlist & price alerts only. Then a separate "Only on
// GrainBids" section: Great Lakes vessel flows, Rail flows.
// Those two tiles use a distinct dark data-panel design so the
// flow data reads as its own thing, not more feature cards.

// Adam, 2026-12-16: every feature tile same left-to-right order —
// text left, key features right. No alternating flip anywhere
// (main three and Only-on-GrainBids vessel/rail alike).
//
// The main Features list uses its own row-tile design: segmented
// pale-green rows with a numbered rail, copy column, feature chips,
// and an arrow CTA. Deliberately unlike the white pricing cards,
// the previous open editorial rows, and the dark Only-on-GrainBids
// data panels below it.
function FeatureSectionList({
  features,
  label,
  className = "mt-10 sm:mt-12",
  variant = "light",
}: {
  features: typeof MAIN_FEATURE_SECTIONS;
  label: string;
  className?: string;
  variant?: "light" | "dark";
}) {
  const dark = variant === "dark";
  return (
    <section aria-label={label} className={`${className} grid ${dark ? "gap-4" : "gap-3 sm:gap-4"}`}>
      {features.map((f, index) => {
        if (!dark) {
          return (
            <article
              key={f.title}
              className="group relative overflow-hidden rounded-[1.75rem] border border-field-900/10 bg-gradient-to-r from-field-50 via-cream to-field-100/70 shadow-[0_1px_2px_rgba(18,53,36,0.05),0_18px_40px_-28px_rgba(18,53,36,0.45)] transition duration-300 hover:-translate-y-0.5 hover:border-field-600/35 hover:shadow-[0_2px_4px_rgba(18,53,36,0.06),0_24px_48px_-28px_rgba(18,53,36,0.55)]"
            >
              <div className="grid lg:grid-cols-[4.75rem_minmax(0,1.05fr)_minmax(0,0.95fr)]">
                <div className="flex items-center gap-3 border-b border-field-900/10 px-5 py-4 lg:flex-col lg:justify-center lg:border-b-0 lg:border-r lg:px-0 lg:py-8">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-field-800 text-sm font-bold tabular-nums text-wheat ring-4 ring-field-100">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span aria-hidden="true" className="h-px flex-1 bg-gradient-to-r from-field-600/40 to-transparent lg:h-16 lg:w-px lg:flex-none lg:bg-gradient-to-b" />
                </div>

                <div className="px-5 py-6 sm:px-7 sm:py-7 lg:py-8">
                  <p className="inline-flex rounded-full bg-field-100 px-3 py-1 text-[11px] font-bold uppercase tracking-[0.16em] text-field-800">
                    {f.eyebrow}
                  </p>
                  <h2 className="mt-3 max-w-xl text-2xl font-bold leading-tight tracking-tight text-field-900 sm:text-[1.7rem]">
                    {f.title}
                  </h2>
                  <p className="mt-3 max-w-xl text-sm leading-6 text-ink/70 sm:text-base sm:leading-7">
                    {f.body}
                  </p>
                  <Link
                    href={f.href}
                    className="mt-5 inline-flex items-center gap-2 rounded-full bg-field-800 py-2 pl-4 pr-2 text-sm font-bold text-cream transition hover:bg-field-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-wheat focus-visible:ring-offset-2"
                  >
                    {f.cta}
                    <span
                      aria-hidden="true"
                      className="flex h-7 w-7 items-center justify-center rounded-full bg-wheat text-base leading-none text-field-900 transition-transform duration-300 group-hover:translate-x-0.5"
                    >
                      →
                    </span>
                  </Link>
                </div>

                <div className="border-t border-field-900/10 bg-cream/45 px-5 py-6 sm:px-7 lg:border-l lg:border-t-0 lg:py-8">
                  <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-field-700">
                    Included
                  </p>
                  <ul className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
                    {f.features.map((line) => (
                      <li
                        key={line}
                        className="flex items-start gap-2 rounded-2xl border border-field-900/[0.07] bg-cream/80 px-3 py-2.5 text-[13px] font-medium leading-5 text-ink/75 shadow-[0_1px_2px_rgba(18,53,36,0.04)]"
                      >
                        <span
                          aria-hidden="true"
                          className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-field-100 text-[10px] font-bold text-field-800"
                        >
                          ✓
                        </span>
                        <span>{line}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </article>
          );
        }

        return (
          <article
            key={f.title}
            className="relative overflow-hidden rounded-card border border-field-900 bg-gradient-to-br from-field-900 to-field-800 p-5 text-cream shadow-lift sm:p-8"
          >
            <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1 bg-wheat" />
            <div className="grid gap-6 lg:grid-cols-2 lg:items-center">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.22em] text-wheat">{f.eyebrow}</p>
                <h2 className="mt-2 font-serif text-2xl tracking-tight text-cream sm:text-3xl">{f.title}</h2>
                <p className="mt-3 text-sm leading-6 text-cream/75 sm:text-base">{f.body}</p>
                <Link href={f.href} className="gb-btn-primary mt-5">{f.cta}</Link>
              </div>
              <ul className="divide-y divide-cream/10 rounded-card border border-cream/15 bg-cream/[0.06] px-5 py-2">
                <li className="py-3 text-xs font-semibold uppercase tracking-[0.14em] text-wheat">
                  What we measure
                </li>
                {f.features.map((line) => (
                  <li key={line} className="gb-check py-3 text-cream/90">
                    <span aria-hidden="true" className="mt-0.5 text-wheat">✓</span>
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </div>
          </article>
        );
      })}
    </section>
  );
}

export default async function HomePage() {
  const [bestBids, daily] = await Promise.all([
    fetchBestBidsPreview(),
    // Homepage must never hang on a dead API (2026-12-17).
    Promise.race([
      fetchHomepageDailyReport(),
      new Promise<{ report: null; failed: boolean; notFound: boolean }>(
        (resolve) =>
          setTimeout(
            () => resolve({ report: null, failed: true, notFound: false }),
            30_000
          )
      ),
    ]),
  ]);
  const cards = previewCards(bestBids.rows);
  // Best basis per commodity in each local area — deduped by
  // canonical commodity (Adam: never one commodity twice in a list).
  // A radius card renders only with >= 2 commodities of fresh
  // plausible rows — a one-price card never reaches the front
  // page, and a card is never padded. (The 70-mile Lafayette
  // radius carries corn, soybeans, and wheat on today's board.)
  const localBasisAreas = LOCAL_AREAS.map((area) => ({
    area,
    cards: topPerCommodity(
      [...(bestBids.localBasisByArea[area.id] ?? [])]
        .filter((row) => isPlausibleBid(row) && row.basis != null)
        .sort((a, b) => (b.basis ?? 0) - (a.basis ?? 0)),
      3
    ),
  })).filter((entry) => distinctCommodityCount(entry.cards) >= 2);
  // ONE regional section (Adam, 2026-12-16): snapshot and
  // best-bids-by-region were duplicating each other — merged into
  // top-3 bids per commodity, ONLY Eastern Canada and Western
  // Corn Belt tiles (Adam, 2026-12-16 19:42 EST), Company - Town,
  // real company bids only. Basis movers: biggest 3 each for corn, soybeans, and
  // wheat, grouped by commodity, one per company within each.
  const regionalTop = topBidsByRegion(bestBids.regionalRows);
  const basisMoverGroups = basisMoversByCommodity([
    ...bestBids.regionalRows,
    ...bestBids.moverRows,
  ]);
  // Capture-date label (Adam, 2026-12-17): yesterday's board is
  // fine when today's hasn't loaded, but it must say so.
  const boardCapturedDay = latestCapturedDay(bestBids.regionalRows);
  const boardIsStale =
    boardCapturedDay !== null && boardCapturedDay !== torontoTodayLabel();
  const boardDateNote = boardCapturedDay
    ? boardIsStale
      ? `Latest available bids, captured ${boardCapturedDay} — today's update hasn't loaded yet.`
      : `Bids captured ${boardCapturedDay}.`
    : null;

  // Coverage wall (Adam, 2026-12-15): flex real company coverage
  // like Farmbucks' logo wall — parent bidding companies only,
  // deduped from today's fresh homepage board rows. Count is
  // computed from the same rows, never a marketing claim.
  const buyersOnBoard = [...new Set(
    bestBids.regionalRows.map((row) => buyerName(row)).filter(Boolean)
  )].sort((a, b) => (a as string).localeCompare(b as string)) as string[];
  // Major grain buyers wall moved off the homepage to
  // /companies (Adam, 2026-12-16 20:40 EST).
  // Proof tiles (Adam, 2026-12-16): reinvented real estate —
  // 1 cash-bid coverage, 2 decision value, 3 grain flow,
  // 4 daily report + research in ONE tile. Counts computed from
  // today's fresh board rows, never marketing claims.
  const deliveryPoints = new Set(
    bestBids.regionalRows
      .map((row) => buyerLocationLabel(row))
      .filter((label) => label.includes(" \u00b7 "))
  ).size;
  // Different bids (Adam, 2026-12-16): distinct bid rows in the
  // same live homepage pool the company/delivery counts come from,
  // deduped by row id (composite fields when id is absent).
  const distinctBids = new Set(
    bestBids.regionalRows.map(
      (row) =>
        row.id ??
        [
          buyerLocationLabel(row),
          row.commodity_name ?? row.commodity ?? "",
          row.delivery_label ?? row.delivery_month ?? "",
          row.cash_price_bu ?? "",
          row.basis ?? "",
          row.currency ?? "",
        ].join("|")
    )
  ).size;
  const proofTiles = [
    {
      term: buyersOnBoard.length > 0 ? `${buyersOnBoard.length} grain companies` : "Canada + U.S. bids",
      detail:
        deliveryPoints > 0
          ? `${deliveryPoints} delivery points · ${distinctBids.toLocaleString("en-US")} bids on today's board`
          : "Fresh cash bids from public elevator boards",
      href: "/companies",
    },
    {
      term: "Best bid near you",
      detail: "Top bids by region, basis movers, and the best bid in your local area",
      href: "/best-bids",
    },
    {
      term: "Vessel + rail flows",
      detail: "Ships and trains against local stocks — the grain-flow picture behind the bid",
      href: "/research/vessel-flows",
    },
    {
      term: "Free daily report",
      detail: "The market report plus USDA research, in plain language",
      href: "/research/daily",
    },
  ];
  const report = daily.report;
  const futures = (SHOW_FUTURES ? (report?.futures?.items ?? []) : []).filter((item) => item.settle != null).slice(0, 3);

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
          <path d="M-40 420 C 320 350, 640 380, 1240 270 L1240 420 Z" fill="#c79a00" opacity="0.55" />
          <g stroke="#f5c518" strokeWidth="2" opacity="0.7">
            <path d="M120 420 L520 250" />
            <path d="M300 420 L640 255" />
            <path d="M500 420 L770 262" />
            <path d="M720 420 L910 272" />
            <path d="M950 420 L1060 285" />
          </g>
          <circle cx="1010" cy="92" r="46" fill="#f5c518" opacity="0.85" />
        </svg>
        <div className="relative grid gap-8 px-5 py-8 sm:px-10 sm:py-12 lg:grid-cols-[1.25fr_1fr] lg:items-end">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-wheat">
              North American grain prices &amp; research
            </p>
            <h1 className="mt-4 max-w-2xl font-serif text-4xl leading-[1.05] tracking-tight sm:text-5xl lg:text-6xl">
              Know what your grain is worth, before you call the elevator.
            </h1>
            <p className="mt-5 max-w-xl text-base leading-7 text-cream/80 sm:text-lg">
              Search cash bids by radius and get alerted when your price hits, track
              regional prices and basis movements, follow vessel and rail grain flows
              against local stocks, and read the research behind the market — Canada
              and the U.S. in one place.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
              <Link href="#market-report" className="gb-btn-brass">
                Get started for free
              </Link>
              <Link
                href="/best-bids"
                className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-cream/40 px-6 py-3 text-sm font-semibold text-cream transition hover:border-cream hover:bg-cream/10"
              >
                Explore grain prices
              </Link>
            </div>
          </div>
          {/* Live product visual: real best-bid rows in a device frame.
              No screenshot, no invented numbers — same data as the cards
              below, honest empty state when the service is waking. */}
          <div className="gb-device" aria-label="Live preview of GrainBids best cash bids">
            <div className="gb-device-screen">
              <div className="flex items-center justify-between bg-field-900 px-5 py-3.5 text-cream">
                <span className="text-sm font-semibold tracking-tight">Today&apos;s top bids</span>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-cream/15 px-2.5 py-1 text-[11px] font-semibold">
                  <span className="h-1.5 w-1.5 rounded-full bg-wheat" aria-hidden="true" />
                  Live board
                </span>
              </div>
              {cards.length > 0 ? (
                <ul className="divide-y divide-field-900/5">
                  {cards.slice(0, 3).map((row, idx) => (
                    <li key={row.id ?? `hero-${idx}`} className="flex items-center justify-between gap-3 px-5 py-3.5">
                      <div className="min-w-0">
                        <p className="truncate text-[15px] font-semibold tracking-tight text-field-900">
                          {row.commodity_name ?? row.commodity ?? "Grain"}
                        </p>
                        <p className="mt-0.5 truncate text-xs font-medium text-ink/55">
                          {buyerLocationLabel(row)}
                        </p>
                      </div>
                      <div className="shrink-0 text-right">
                        <p className="text-lg font-bold tabular-nums tracking-tight text-field-900">
                          {money(row.cash_price_bu)}
                          <span className="ml-1 text-[11px] font-semibold text-ink/50">
                            /bu{displayCurrency(row) ? ` ${displayCurrency(row)}` : ""}
                          </span>
                        </p>
                        <p className="mt-1 inline-block rounded-full bg-field-50 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-field-700">
                          {basisLabel(row.basis)}
                        </p>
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
              <div className="border-t border-field-900/5 bg-field-50 px-5 py-3 text-xs leading-5 text-ink/60">
                Public bids, checked twice a day. Capture times on the full board.
                <Link href="/best-bids" className="ml-1 font-semibold text-field-700 underline-offset-4 hover:underline">
                  All best bids →
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Search every bid (Adam, 2026-12-28, Variant A dark):
          dark green card under hero, gold button; submit/chips
          land on Companies full-set search. */}
      <section
        aria-labelledby="homepage-search-heading"
        className="mt-6 overflow-hidden rounded-[1.75rem] bg-gradient-to-br from-field-900 to-field-800 p-6 text-cream shadow-lift sm:mt-8 sm:p-8"
      >
        <div className="grid items-center gap-6 lg:grid-cols-2 lg:gap-10">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.22em] text-wheat">
              Company · Town · Commodity
            </p>
            <h2 id="homepage-search-heading" className="mt-3 font-serif text-[33px] leading-tight tracking-tight sm:text-[40px]">
              Search every bid
            </h2>
            <p className="mt-3 max-w-xl text-base leading-7 text-cream/75">
              Every company and town we track — type a name and see all its current bids.
            </p>
          </div>
          <div>
            <form action="/companies" method="get" role="search" className="flex flex-col gap-3 sm:flex-row">
              <label htmlFor="homepage-search-input" className="sr-only">
                Search company or town
              </label>
              <div className="relative min-w-0 flex-1">
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                  className="pointer-events-none absolute left-5 top-1/2 h-5 w-5 -translate-y-1/2 text-field-700"
                >
                  <circle cx="11" cy="11" r="7" />
                  <path d="m20 20-3.5-3.5" />
                </svg>
                <input
                  id="homepage-search-input"
                  name="q"
                  type="search"
                  autoComplete="off"
                  placeholder="Search company or town…"
                  className="h-[52px] w-full sm:h-[62px] min-w-0 rounded-2xl border border-transparent bg-cream pl-12 pr-4 text-base text-field-900 placeholder:text-ink/45 focus:border-wheat focus:outline-none focus:ring-2 focus:ring-wheat/60"
                />
              </div>
              <button
                type="submit"
                className="h-[52px] shrink-0 sm:h-[62px] rounded-2xl bg-wheat px-8 text-base font-bold text-field-900 transition hover:brightness-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cream/70"
              >
                Search
              </button>
            </form>
            <p className="mt-5 text-xs font-bold uppercase tracking-[0.22em] text-wheat">
              Try an example
            </p>
            <div className="mt-2 grid grid-cols-3 overflow-hidden rounded-2xl border border-cream/25 bg-cream/5">
              {[
                { label: "Snobelen", kind: "Company", q: "Snobelen", icon: "building" },
                { label: "Alliston", kind: "Town", q: "Alliston", icon: "pin" },
                { label: "Corn", kind: "Commodity", q: "Corn", icon: "grain" },
              ].map((example, index) => (
                <Link
                  key={example.q}
                  href={`/companies?q=${encodeURIComponent(example.q)}`}
                  className={`flex min-h-[76px] flex-col items-center justify-center gap-1 px-2 py-3 text-center transition hover:bg-cream/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-wheat/70 ${
                    index > 0 ? "border-l border-cream/25" : ""
                  }`}
                >
                  <svg
                    aria-hidden="true"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="h-5 w-5 text-wheat"
                  >
                    {example.icon === "building" ? (
                      <>
                        <path d="M4 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16" />
                        <path d="M16 9h3a1 1 0 0 1 1 1v11" />
                        <path d="M2 21h20" />
                        <path d="M8 7h2M8 11h2M8 15h2" />
                      </>
                    ) : example.icon === "pin" ? (
                      <>
                        <path d="M12 21s-7-5.5-7-11a7 7 0 0 1 14 0c0 5.5-7 11-7 11Z" />
                        <circle cx="12" cy="10" r="2.5" />
                      </>
                    ) : (
                      <>
                        <path d="M12 22V10" />
                        <path d="M12 10C12 7 10 5 7 5c0 3 2 5 5 5Z" />
                        <path d="M12 10c0-3 2-5 5-5 0 3-2 5-5 5Z" />
                        <path d="M12 15c0-3-2-5-5-5 0 3 2 5 5 5Z" />
                        <path d="M12 15c0-3 2-5 5-5 0 3-2 5-5 5Z" />
                      </>
                    )}
                  </svg>
                  <span className="text-[15px] font-bold leading-tight text-cream">{example.label}</span>
                  <span className="text-[10px] font-bold uppercase tracking-[0.16em] text-wheat">
                    {example.kind}
                  </span>
                </Link>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Proof tiles: coverage / decision value / grain flow /
          report+research. Counts from today's board. */}
      <section aria-label="What GrainBids covers" className="mt-8 sm:mt-10">
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {proofTiles.map((tile) => (
            <Link
              key={tile.term}
              href={tile.href}
              className="gb-card block min-w-0 p-3.5 text-left transition hover:-translate-y-0.5 hover:shadow-lift sm:p-5"
            >
              <dt className="font-serif text-lg leading-snug tracking-tight text-field-900 sm:text-2xl">{tile.term}</dt>
              <dd className="mt-1.5 text-xs leading-5 text-ink/60">{tile.detail}</dd>
            </Link>
          ))}
        </dl>
        <p className="mt-3 text-center text-xs text-ink/50">
          Independent — no elevator affiliation, no commissions, every number dated and sourced.
        </p>
      </section>

      {/* Adam, 2026-12-16 (reorder): Features directly under
          the four proof tiles — Search bids, Grain price
          coverage, Watchlist & price alerts only. */}
      <section aria-labelledby="features-heading" className="mt-6 border-t border-field-900/10 pt-6 sm:mt-8 sm:pt-8">
        <p className="gb-eyebrow">Features</p>
        <h2 id="features-heading" className="mt-2 max-w-2xl font-serif text-3xl tracking-tight text-field-900 sm:text-4xl">
          Built around the bid.
        </h2>
      </section>
      <FeatureSectionList
        features={MAIN_FEATURE_SECTIONS}
        label="GrainBids features"
        className="mt-4 sm:mt-6"
      />

      {/* Only on GrainBids — separate section, distinct dark
          data-panel tiles: Great Lakes vessel flows, Rail flows. */}
      <section id="graintracker" aria-labelledby="only-on-grainbids-heading" className="mt-12 scroll-mt-20 border-t border-field-900/10 pt-8 sm:mt-16 sm:pt-10">
        <p className="gb-eyebrow">Only on GrainBids</p>
        <h2 id="only-on-grainbids-heading" className="mt-2 max-w-2xl font-serif text-3xl tracking-tight text-field-900 sm:text-4xl">
          GrainTracker
        </h2>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/70 sm:text-base">
          Vessel and rail movements against local stocks — the supply and demand picture behind the bid, terminal by terminal.
        </p>
      </section>
      <FeatureSectionList
        features={ONLY_ON_GRAINBIDS_SECTIONS}
        label="Only on GrainBids"
        className="mt-6 sm:mt-8"
        variant="dark"
      />

      {/* Local-area radius cards (Adam, Dec 16): London, ON
          100 km + Lafayette, Indiana 70 miles. */}
      {localBasisAreas.length > 0 ? (
      <section aria-labelledby="local-basis-heading" className="mt-12 border-t border-field-900/10 pt-8 sm:mt-16 sm:pt-10">
        <p className="gb-eyebrow">Local areas</p>
        <h2
          id="local-basis-heading"
          className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl"
        >
          Best bids in your local area
        </h2>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/65">
          Best basis per commodity from buyers inside each radius.
        </p>
        <div className="mt-6 grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 24rem), 1fr))" }}>
          {localBasisAreas.map(({ area, cards: areaCards }) => (
            <article key={area.id} className="gb-card min-w-0 p-4 sm:p-5">
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">
                {area.country}
              </p>
              <h3 className="mt-1 font-serif text-2xl tracking-tight text-field-900">
                {area.label}
              </h3>
              {areaCards.length === 0 ? (
                <p className="mt-4 text-sm leading-6 text-ink/65">
                  {bestBids.failed
                    ? "Prices are waking up — first load can take up to a minute. Nothing is shown until real bids respond."
                    : "Best basis bids appear here once a real source provides them."}
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-field-900/5">
                  {areaCards.map((row, idx) => (
                    <li
                      key={row.id ?? `${area.id}-basis-${idx}`}
                      className="flex items-baseline justify-between gap-3 py-2"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-semibold text-field-900">
                          {row.commodity_name ?? row.commodity ?? "Grain"}
                          {row.captured_at ? (
                            <span className="ml-2 rounded-full bg-field-100 px-2 py-0.5 text-[11px] font-medium text-field-800">
                              {capturedLabel(row.captured_at)}
                            </span>
                          ) : null}
                        </p>
                        <p className="truncate text-xs leading-5 text-ink/55">
                          {buyerLocationLabel(row) || "Buyer and location on the full board"}
                        </p>
                        {/* No leading "Cash"; month before
                            "delivery"; pipe separates delivery
                            from futures (Adam, 2026-12-16
                            21:06 EST), e.g. "$17.32/bu CAD ·
                            June delivery | Futures: July 2027". */}
                        <p className="break-words text-xs leading-5 text-ink/55">
                          {money(row.cash_price_bu)}/bu
                          {row.currency ? ` ${row.currency}` : ""} ·{" "}
                          {monthYearLabel(row.delivery_label ?? row.delivery_month)
                            ? `${monthYearLabel(row.delivery_label ?? row.delivery_month)} delivery`
                            : "delivery on board"}
                          {row.futures_month ? ` | Futures: ${monthYearLabel(row.futures_month)}` : ""}
                        </p>
                      </div>
                      {/* Cash price with basis underneath,
                          like Top bids by region (Adam,
                          2026-12-16 21:06 EST). */}
                      <p className="shrink-0 text-right tabular-nums">
                        <span className="font-semibold text-field-900">
                          {money(row.cash_price_bu)}/bu
                        </span>
                        <span className="block text-xs font-medium text-field-700">
                          {row.basis != null
                            ? `${row.basis >= 0 ? "+" : ""}${row.basis.toFixed(2)} basis`
                            : "\u00a0"}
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
      ) : null}

      {/* ONE regional section (Adam, 2026-12-16): top-3 bids per
          commodity per region + deduped basis movers. */}
      {regionalTop.length > 0 ? (
        <section aria-labelledby="snapshot-heading" className="mt-8 sm:mt-10">
          <p className="gb-eyebrow">Market snapshot</p>
          <h2 id="snapshot-heading" className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl">
            Top bids by region
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/65">
            Top three fresh company bids per commodity in each region —
            company and town on every price. CAD and USD are labelled and
            never converted. Regional averages live on the regional-prices
            page, labelled as averages.
            {boardDateNote ? <> {boardDateNote}</> : null}
          </p>
          <div className="mt-5 grid items-stretch gap-4 lg:grid-cols-2">
            {regionalTop.map(({ region, commodities }) => (
              <article key={region.id} className="gb-card h-full min-w-0 p-4 sm:p-5">
                <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">{region.country}</p>
                <h3 className="mt-1 font-serif text-xl tracking-tight text-field-900">{region.label}</h3>
                <p className="text-xs text-ink/55">{region.states}</p>
                {commodities.map((g) => (
                  <div key={`${g.commodity}-${g.currency}`} className="mt-4">
                    <h4 className="flex items-baseline justify-between text-sm font-semibold text-field-900">
                      {g.label}
                      <span className="text-xs font-normal text-ink/55">{g.count} bids{g.currency ? ` · ${g.currency}` : ""}</span>
                    </h4>
                    <table className="mt-1 w-full table-fixed border-collapse">
                      <tbody className="divide-y divide-field-900/5">
                        {g.top.map((row, idx) => (
                          <tr key={row.id ?? `${region.id}-${g.commodity}-${idx}`} className="h-12">
                            <td className="break-words py-1.5 pr-2 align-top text-sm leading-snug text-ink/80 sm:pr-3">
                              <span className="mr-1.5 font-semibold text-field-700">{idx + 1}.</span>
                              {/* Company – Town with a dash in Top
                                  bids by region (Adam, 2026-12-16
                                  20:45 EST), not the dot. */}
                              {buyerLocationLabel(row).replace(" \u00b7 ", " \u2013 ")}
                            </td>
                            <td className="w-[6.5rem] whitespace-nowrap py-1.5 text-right align-top tabular-nums sm:w-28">
                              <span className="font-semibold text-field-900">{money(row.cash_price_bu)}/bu</span>
                              <span className="block text-xs font-medium text-field-700">
                                {row.basis != null
                                  ? `${row.basis >= 0 ? "+" : ""}${row.basis.toFixed(2)} basis`
                                  : "\u00a0"}
                              </span>
                            </td>
                          </tr>
                        ))}
                        {/* Both tiles exactly corn/soybeans/wheat x
                            top 3, same size (Adam, 2026-12-16):
                            empty slots keep heights equal, never
                            padded with invented bids. */}
                        {Array.from({ length: Math.max(0, 3 - g.top.length) }).map((_, i) => (
                          <tr key={`empty-${g.commodity}-${i}`} className="h-12" aria-hidden="true">
                            <td className="py-1.5 pr-3 text-sm">{"\u00a0"}</td>
                            <td className="py-1.5">{"\u00a0"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ))}
              </article>
            ))}
          </div>
        </section>
      ) : null}

      {/* Basis movers — own section header (Adam, 2026-12-16),
          same eyebrow + heading + subline pattern as Features
          and Only on GrainBids. */}
      {basisMoverGroups.length > 0 ? (
        <section aria-labelledby="basis-movers-heading" className="mt-10 sm:mt-12">
          <p className="gb-eyebrow">Basis movers</p>
          <h2 id="basis-movers-heading" className="mt-2 max-w-2xl font-serif text-3xl tracking-tight text-field-900 sm:text-4xl">
            Where basis moved most.
          </h2>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/70 sm:text-base">
            Biggest basis changes at the last board update — top three
            each for corn, soybeans, and wheat, one per company. Cash
            and basis stay in the bid&apos;s own currency, labelled and
            never converted.
            {boardDateNote ? <> {boardDateNote}</> : null}
          </p>
          <div className="gb-card mt-6 p-3.5 sm:mt-8 sm:p-5">
              <div className="grid gap-4 md:grid-cols-3">
                {/* Mover tiles plain white like surrounding
                    gb-card cards (bg-cream), not pale-green
                    bg-field-50 (Adam, 2026-12-16 21:07 EST). */}
                {basisMoverGroups.map((group) => (
                  <div key={group.commodity} className="min-w-0 rounded-card bg-cream p-3.5 sm:p-4">
                    <h3 className="text-sm font-semibold uppercase tracking-[0.14em] text-field-700">
                      {group.label}
                    </h3>
                    {/* ul + manual rank: an <ol> marker doubled
                        the numbering ("1. 1.cfs", live 2026-12-19). */}
                    <ul className="mt-2 list-none divide-y divide-field-900/5">
                      {group.movers.map((row, idx) => (
                        <li key={row.id ?? `mover-${group.commodity}-${idx}`} className="py-2.5">
                          <div className="flex items-baseline justify-between gap-3">
                            <p className="min-w-0 break-words text-sm font-semibold leading-snug text-field-900">
                              <span className="mr-1.5 text-field-700">{idx + 1}.</span>
                              {buyerLocationLabel(row)}
                            </p>
                            <p
                              className={`shrink-0 text-lg font-semibold tabular-nums ${
                                (row.basis_change ?? 0) >= 0 ? "text-field-700" : "text-rose-700"
                              }`}
                            >
                              {(row.basis_change ?? 0) >= 0 ? "+" : ""}
                              {(row.basis_change ?? 0).toFixed(2)}
                            </p>
                          </div>
                          <p className="mt-0.5 text-xs tabular-nums text-ink/55">
                            Cash {money(row.cash_price_bu)}/bu{row.currency ? ` ${row.currency}` : ""}
                            {" · "}
                            {basisLabel(row.basis)}/bu
                            {regionForRow(row) ? ` · ${regionForRow(row)?.label}` : ""}
                          </p>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
          </div>
        </section>
      ) : null}

      {/* Research depth — Adam, 2026-12-16: hairline divider
          right above Research depth (moved from above
          State & county prices). */}
      <section aria-labelledby="research-heading" className="mt-12 border-t border-field-900/10 pt-8 sm:mt-16 sm:pt-10">
        <p className="gb-eyebrow">Research depth</p>
        <h2 id="research-heading" className="mt-2 max-w-2xl font-serif text-2xl tracking-tight sm:text-4xl">
          The reports behind the price, without the spreadsheet headache.
        </h2>
        <ul className="mt-5 grid gap-3" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 17rem), 1fr))" }}>
          {RESEARCH_LINKS.map((item) => (
            <li key={item.href}>
              <Link href={item.href} className="gb-card-link block h-full p-4">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-field-100 text-field-700">
                  <GbIcon path={item.icon} />
                </span>
                <h3 className="mt-2.5 text-sm font-semibold text-field-900 sm:text-base">{item.title}</h3>
                <p className="mt-1.5 text-sm leading-6 text-ink/65">{item.body}</p>
                <p className="mt-2 text-xs leading-5 text-field-700">{item.example}</p>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* Daily report + podcast — hairline divider above, above these tiles (Adam, 2026-12-16). */}
      <section aria-labelledby="daily-report-heading" className="mt-12 border-t border-field-900/10 pt-8 sm:mt-16 sm:pt-10">
        <p className="gb-eyebrow">Daily Briefing</p>
        <h2 id="daily-report-heading" className="mt-2 max-w-2xl font-serif text-2xl tracking-tight sm:text-4xl">
          The market, before you start the day.
        </h2>
        <div className="mt-8 grid gap-4 lg:grid-cols-2">
        <article className="gb-card p-5 sm:p-6">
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
                <>
                <p className="mt-5 text-xs font-semibold uppercase tracking-[0.14em] text-ink/55">
                  Prior-day settlement{report.data_as_of ? ` · ${formatReportDate(report.data_as_of)}` : ""}
                </p>
                <ul className="mt-2 divide-y divide-field-900/5">
                  {futures.map((item, idx) => (
                    <li key={`${item.symbol}-${idx}`} className="flex items-baseline justify-between gap-4 py-2.5 text-sm">
                      <span className="min-w-0 break-words font-medium">
                        {item.commodity ?? item.symbol ?? "Futures"}
                        {item.contract_month ? <span className="text-ink/55"> · {item.contract_month}</span> : null}
                      </span>
                      <span className="shrink-0 whitespace-nowrap font-semibold tabular-nums">
                        {settlementLabel(item.settle, item.unit)}
                      </span>
                    </li>
                  ))}
                </ul>
                </>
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

        <article className="overflow-hidden rounded-card bg-field-900 p-5 text-cream shadow-lift sm:p-6">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-wheat">
            GrainBids Daily · Podcast
          </p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight">
            The market in six minutes, on the drive to the field.
          </h2>
          <p className="mt-3 text-sm leading-6 text-cream/75">
            Dale and Alex walk through the best cash bids and the USDA report of the
            day in plain language. The sample episode is live now; the daily show
            returns once our social channels are fully launched.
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
        </div>
      </section>


      {/* Pricing cards */}
      <section aria-labelledby="pricing-heading" className="mt-12 border-t border-field-900/10 pt-8 sm:mt-16 sm:pt-10">
        <p className="gb-eyebrow">Pricing</p>
        <h2 id="pricing-heading" className="mt-2 max-w-2xl font-serif text-2xl tracking-tight sm:text-4xl">
          Start free. Upgrade when the bids pay for it.
        </h2>
        <div className="mt-8 grid gap-4 lg:grid-cols-2">
          <article className="gb-card p-5 sm:p-6">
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
          <article className="relative overflow-hidden rounded-card bg-field-900 p-5 text-cream shadow-lift sm:p-6">
            <span className="mb-3 inline-flex rounded-full bg-wheat px-3 py-1 text-xs font-semibold text-ink sm:absolute sm:right-5 sm:top-5 sm:mb-0">
              Founding trial · 30 days
            </span>
            <h3 className="font-semibold">BidsPro bundle</h3>
            <p className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
              $29.99 CAD
              <span className="mx-2 text-cream/40">/</span>
              $19.99 USD
              <span className="ml-2 text-base font-medium text-cream/65">per month</span>
            </p>
            <p className="mt-1 text-sm text-cream/65">founding price · or $249.99/year CAD</p>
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


      {/* Signup (existing component, kept intact) */}
      <div className="mt-10 sm:mt-12">
        <MarketReportSignup signupSource="homepage_market_report" />
      </div>

      <div className="pb-24 sm:pb-16" />

      {/* Sticky mobile CTA */}
      <div className="gb-sticky-cta fixed inset-x-0 bottom-0 z-40 border-t border-field-900/10 bg-cream/95 px-4 pt-3 backdrop-blur sm:hidden">
        <Link href="#market-report" className="gb-btn-primary w-full">
          Get the free daily report
        </Link>
      </div>
    </main>
  );
}
