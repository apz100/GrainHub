import type { Metadata } from "next";

/**
 * Central SEO registry for GrainBids.
 *
 * Every static route has one entry here. Thin per-route layout.tsx files
 * turn an entry into Next metadata + JSON-LD, which also covers client
 * pages (client components cannot export metadata). Dynamic routes
 * (articles, daily reports, county acreage) build on pageMetadata() in
 * their own generateMetadata so titles/canonicals stay exact.
 *
 * Indexing policy: public market/research pages are indexable and listed
 * in app/sitemap.ts. Account, gated, admin, upload, and prototype pages
 * still get complete metadata, but are noindex and excluded from the
 * sitemap (and disallowed in app/robots.ts where they are private).
 */

export const SITE_NAME = "GrainBids";
export const SITE_URL = (
  process.env.NEXT_PUBLIC_SITE_URL || "https://grainbids.com"
).replace(/\/+$/, "");
export const SITE_DESCRIPTION =
  "Search cash grain bids by radius across Canada and the U.S., track basis and regional prices, follow vessel and rail grain flows against local stocks, and read free grain market research.";
export const TWITTER_HANDLE = "@TheGrainBids";
export const OG_IMAGE = {
  url: "/opengraph-image",
  width: 1200,
  height: 630,
  alt: "GrainBids — cash grain bids, basis, grain flows, and market research for Canada and the U.S.",
};

export type SeoPageType = "WebPage" | "CollectionPage" | "Dataset" | "Article";

export type SeoPage = {
  path: string;
  /** Page title without the "| GrainBids" suffix (root template adds it). */
  title: string;
  description: string;
  keywords: string[];
  index: boolean;
  changeFrequency:
    | "always"
    | "hourly"
    | "daily"
    | "weekly"
    | "monthly"
    | "yearly"
    | "never";
  priority: number;
  type: SeoPageType;
  /** Breadcrumb label; defaults to title. */
  breadcrumb?: string;
  /** Dataset source line for Dataset structured data. */
  source?: string;
};

const BASE_KEYWORDS = [
  "grain prices",
  "cash grain bids",
  "grain basis",
  "Canada grain prices",
  "U.S. grain prices",
];

function page(
  path: string,
  title: string,
  description: string,
  keywords: string[],
  options: Partial<Omit<SeoPage, "path" | "title" | "description" | "keywords">> = {}
): SeoPage {
  return {
    path,
    title,
    description,
    keywords: [...keywords, ...BASE_KEYWORDS],
    index: options.index ?? true,
    changeFrequency: options.changeFrequency ?? "daily",
    priority: options.priority ?? 0.7,
    type: options.type ?? "WebPage",
    breadcrumb: options.breadcrumb,
    source: options.source,
  };
}

const research = (
  path: string,
  title: string,
  description: string,
  keywords: string[],
  options: Partial<Omit<SeoPage, "path" | "title" | "description" | "keywords">> = {}
) =>
  page(path, title, description, keywords, {
    type: "Dataset",
    priority: 0.75,
    ...options,
  });

export const SEO_PAGES: SeoPage[] = [
  page(
    "/",
    "Cash Grain Bids, Basis & Market Research",
    SITE_DESCRIPTION,
    ["best grain bids", "corn bids", "soybean bids", "wheat bids", "grain market report"],
    { priority: 1, changeFrequency: "hourly", breadcrumb: "Home" }
  ),
  page(
    "/best-bids",
    "Search Best Grain Bids by Location & Radius",
    "Enter a location, choose your grains, and set a haul radius to compare cash bids and basis from grain buyers across Canada and the U.S., grouped by delivery month.",
    ["best bids near me", "grain bids by radius", "corn price near me", "soybean price near me"],
    { priority: 0.95, changeFrequency: "hourly", type: "CollectionPage", breadcrumb: "Best Bids" }
  ),
  page(
    "/bids",
    "Grain Market Board — Today's Cash Bids & Basis",
    "Today's cash grain market at a glance: top corn, soybean, and wheat bids by region, basis movers, and delivery-month prices in CAD and USD.",
    ["grain market board", "today's grain prices", "cash corn price", "cash soybean price"],
    { priority: 0.9, changeFrequency: "hourly", type: "CollectionPage", breadcrumb: "Market" }
  ),
  page(
    "/today",
    "Today's Grain Market",
    "Today's top grain bids, basis snapshot, futures reference, and the next market report release, in one place.",
    ["grain market today", "corn price today", "soybean price today"],
    { priority: 0.85, changeFrequency: "hourly" }
  ),
  page(
    "/companies",
    "Grain Buyers We Track",
    "Real bidding companies whose public cash grain bids GrainBids captures across Canada and the U.S., with delivery points and grains on today's board.",
    ["grain buyers", "grain elevators", "who buys corn", "who buys soybeans"],
    { priority: 0.85, type: "CollectionPage", breadcrumb: "Companies" }
  ),
  page(
    "/basis",
    "Grain Basis Tracker",
    "Track corn, soybean, and wheat basis levels and history across regions in Canada and the U.S. — where basis is strongest and where it moved most.",
    ["corn basis", "soybean basis", "wheat basis", "basis levels"],
    { priority: 0.85, changeFrequency: "hourly", type: "Dataset", breadcrumb: "Basis" }
  ),
  page(
    "/regional-prices",
    "Regional Grain Prices",
    "Regional average grain prices and trades, clearly labelled as averages — never presented as a single company's bid.",
    ["regional grain prices", "average corn price", "provincial grain prices", "state grain prices"],
    { priority: 0.8, type: "Dataset" }
  ),
  page(
    "/futures",
    "Grain Futures Settlements",
    "Prior-day grain futures settlement prices for corn, soybeans, and wheat, labelled by trade date and shown in dollars per bushel.",
    ["corn futures", "soybean futures", "wheat futures", "futures settlements"],
    { priority: 0.8, type: "Dataset", breadcrumb: "Futures" }
  ),
  page(
    "/history",
    "Grain Price History & Seasonal Averages",
    "Historical cash grain prices and seasonal averages by commodity, to compare today's bid with the same time in past years.",
    ["grain price history", "seasonal grain prices", "historical corn prices"],
    { priority: 0.7, changeFrequency: "weekly", type: "Dataset" }
  ),
  page(
    "/calendar",
    "Grain Report Calendar",
    "Upcoming USDA and grain market report release dates — WASDE, export sales, crop progress, grain stocks, and more.",
    ["USDA report calendar", "WASDE dates", "grain report schedule"],
    { priority: 0.7, changeFrequency: "weekly", breadcrumb: "Report Calendar" }
  ),
  page(
    "/newsletter",
    "Free Daily Grain Market Newsletter",
    "Preview the free GrainBids daily grain market report: best bids, basis, settlements, and the research behind the market, every morning.",
    ["grain newsletter", "daily grain report", "market briefing"],
    { priority: 0.75 }
  ),
  page(
    "/more-than-bids",
    "More Than Bids — Prices, Flows & Research",
    "Basis movers, regional averages, WASDE, export sales, vessel flows, trader positioning, and more grain market data on GrainBids — free.",
    ["grain market data", "grain flows", "market research"],
    { priority: 0.7, changeFrequency: "weekly" }
  ),
  page(
    "/about",
    "About GrainBids",
    "GrainBids compares cash grain bids from public boards across the U.S. and Canada, with free daily market reports and USDA research in plain language. Independent of every elevator.",
    ["about GrainBids", "independent grain prices"],
    { priority: 0.6, changeFrequency: "monthly" }
  ),
  page(
    "/pricing",
    "Pricing",
    "GrainBids pricing: start free, or upgrade to BidsPro for saved searches, watchlists, price alerts, and research depth. Founding price $29.99 CAD / $19.99 USD per month.",
    ["GrainBids pricing", "BidsPro", "grain price alerts subscription"],
    { priority: 0.8, changeFrequency: "weekly" }
  ),
  page(
    "/signup",
    "Create Your Free Account",
    "Create a free GrainBids account to save searches, build watchlists, and get alerted when your grain price hits.",
    ["GrainBids signup", "free grain price account"],
    { priority: 0.6, changeFrequency: "monthly" }
  ),

  // Research index + datasets (free, indexable).
  page(
    "/research",
    "Grain Market Research — USDA, CGC & Grain Flows",
    "Free grain market research: WASDE, export sales and inspections, crop progress, grain stocks, CGC terminal stocks, vessel and rail flows, drought, and trader positioning.",
    ["USDA research", "grain market research", "WASDE", "export sales"],
    { priority: 0.9, type: "CollectionPage", breadcrumb: "Research" }
  ),
  page(
    "/research/daily",
    "Daily Grain Market Report",
    "The free GrainBids Daily Briefing: best bids on the board, basis, prior-day settlements, and regional prices — the market, before you start the day.",
    ["daily grain market report", "grain market briefing", "today's bids"],
    { priority: 0.9, type: "CollectionPage", breadcrumb: "Daily Report" }
  ),
  page(
    "/research/articles",
    "Grain Market Research Articles",
    "One short article per USDA release — WASDE, export sales, crop progress, trader positioning, export inspections, drought, and barge freight — in plain language.",
    ["grain market articles", "USDA release summary"],
    { priority: 0.8, type: "CollectionPage", breadcrumb: "Articles" }
  ),
  page(
    "/research/analysis",
    "Daily Grain Market Analysis",
    "Daily grain market analysis built from the published USDA and market data behind the GrainBids research pages.",
    ["grain market analysis", "corn market outlook", "soybean market outlook"],
    { priority: 0.75, breadcrumb: "Daily Analysis" }
  ),
  page(
    "/research/news",
    "USDA Grain News",
    "Latest USDA grain and oilseed news releases, collected in one place.",
    ["USDA news", "grain news"],
    { priority: 0.65, type: "CollectionPage", breadcrumb: "USDA News" }
  ),
  research(
    "/research/wasde",
    "WASDE — World Agricultural Supply & Demand",
    "Latest USDA WASDE estimates: U.S. and world ending stocks, production, and use for corn, soybeans, and wheat.",
    ["WASDE", "ending stocks", "USDA supply and demand"],
    { changeFrequency: "monthly", source: "USDA WASDE" }
  ),
  research(
    "/research/psd",
    "World Grain Supply & Demand (PSD)",
    "USDA Foreign Agricultural Service PSD data: world grain and oilseed production, trade, and ending stocks by country.",
    ["world grain production", "PSD", "global ending stocks"],
    { changeFrequency: "monthly", source: "USDA FAS PSD" }
  ),
  research(
    "/research/export-sales",
    "U.S. Grain Export Sales",
    "Weekly USDA export sales for corn, soybeans, and wheat: net sales, shipments, and outstanding sales by destination.",
    ["export sales", "corn exports", "soybean exports"],
    { changeFrequency: "weekly", source: "USDA FAS Export Sales" }
  ),
  research(
    "/research/export-inspections",
    "Grain Export Inspections",
    "Weekly USDA grain export inspections by commodity and port region — grain actually loaded for export.",
    ["export inspections", "grain loadings", "FGIS"],
    { changeFrequency: "weekly", source: "USDA AMS Export Inspections" }
  ),
  research(
    "/research/crop-progress",
    "Crop Progress & Conditions",
    "USDA NASS weekly crop progress and condition ratings for corn, soybeans, and wheat during the growing season.",
    ["crop progress", "crop conditions", "planting progress", "harvest progress"],
    { changeFrequency: "weekly", source: "USDA NASS Crop Progress" }
  ),
  research(
    "/research/grain-stocks",
    "U.S. Grain Stocks",
    "USDA NASS quarterly grain stocks: corn, soybeans, and wheat stored on farms and in commercial elevators.",
    ["grain stocks", "corn stocks", "soybean stocks"],
    { changeFrequency: "monthly", source: "USDA NASS Grain Stocks" }
  ),
  research(
    "/research/acreage",
    "Planted Acreage by County",
    "USDA NASS planted and harvested acres by county and state for corn, soybeans, wheat, barley, oats, sorghum, and rice.",
    ["planted acres", "county acreage", "corn acres"],
    { changeFrequency: "yearly", source: "USDA NASS Quick Stats" }
  ),
  research(
    "/research/cgc-stocks",
    "CGC Grain Stocks — Interactive Charts & Archive",
    "Canadian Grain Commission weekly terminal stocks by region and grain, with interactive charts, seasonal comparisons, and the archive back to 2013.",
    ["CGC stocks", "Canadian grain stocks", "terminal stocks", "Thunder Bay stocks"],
    { changeFrequency: "weekly", source: "Canadian Grain Commission Grain Statistics Weekly", breadcrumb: "CGC Stocks" }
  ),
  research(
    "/research/vessel-flows",
    "Great Lakes Vessel Flows & Lineup Pressure",
    "GrainTracker vessel flows: Great Lakes grain vessel lineup, loading and discharging by port and company, against regional CGC stocks.",
    ["vessel flows", "Great Lakes grain ships", "grain lineup", "GrainTracker"],
    { breadcrumb: "Vessel Flows" }
  ),
  research(
    "/research/rail-flows",
    "Rail Grain Flows",
    "GrainTracker rail flows: Canadian grain rail loadings and unloadings by commodity, destination, and port.",
    ["rail grain flows", "grain car loadings", "GrainTracker"],
    { changeFrequency: "weekly", breadcrumb: "Rail Flows" }
  ),
  research(
    "/research/barge",
    "Barge Freight & Grain Movements",
    "U.S. barge freight rates and grain movements on the Mississippi, Illinois, and Ohio rivers.",
    ["barge freight", "barge rates", "river grain movements"],
    { changeFrequency: "weekly", source: "USDA AMS Barge Rates", breadcrumb: "Barge" }
  ),
  research(
    "/research/river-levels",
    "River Levels for Grain Shipping",
    "River levels and conditions affecting barge grain shipping on U.S. inland waterways.",
    ["river levels", "Mississippi River levels", "barge shipping conditions"],
    { breadcrumb: "River Levels" }
  ),
  research(
    "/research/commitments-of-traders",
    "Commitments of Traders — Grain Positioning",
    "CFTC Commitments of Traders positioning for corn, soybeans, wheat, and canola: managed money and commercial net positions.",
    ["commitments of traders", "COT report", "managed money positioning"],
    { changeFrequency: "weekly", source: "CFTC Commitments of Traders", breadcrumb: "Commitments of Traders" }
  ),
  research(
    "/research/drought",
    "Drought Monitor — Grain Growing Areas",
    "U.S. Drought Monitor conditions across grain growing areas and what they mean for crop prospects.",
    ["drought monitor", "crop drought"],
    { changeFrequency: "weekly", source: "U.S. Drought Monitor", breadcrumb: "Drought" }
  ),
  research(
    "/research/ethanol",
    "Fuel Ethanol Production & Stocks",
    "Weekly U.S. fuel ethanol production, stocks, and corn grind — a core corn demand signal.",
    ["ethanol production", "ethanol stocks", "corn grind"],
    { changeFrequency: "weekly", source: "EIA / USDA AMS", breadcrumb: "Ethanol" }
  ),

  // Account / gated / internal: complete metadata, never indexed.
  page("/login", "Sign In", "Sign in to your GrainBids account to see saved searches, watchlists, and price alerts.", ["GrainBids login"], {
    index: false, changeFrequency: "monthly", priority: 0.3,
  }),
  page("/account", "Your Account", "Your GrainBids account, subscription plan, billing, and saved market preferences.", ["GrainBids account"], {
    index: false, changeFrequency: "monthly", priority: 0.2,
  }),
  page("/alerts", "Price Alerts", "Your GrainBids grain price alerts — target prices that notify you when a bid hits.", ["grain price alerts"], {
    index: false, priority: 0.2,
  }),
  page("/watchlists", "Watchlists & Saved Searches", "Your GrainBids watchlists and saved bid searches for the grains and buyers you follow.", ["grain watchlist"], {
    index: false, priority: 0.2, breadcrumb: "Watchlists",
  }),
  page("/dashboard", "Bid Intelligence Dashboard", "Your GrainBids bid intelligence dashboard: bids, basis, and market signals in one view.", ["grain dashboard"], {
    index: false, priority: 0.2, breadcrumb: "Dashboard",
  }),
  page("/portal", "Elevator Portal", "The GrainBids elevator portal for contracts, tickets, settlements, and signing.", ["elevator portal"], {
    index: false, priority: 0.2,
  }),
  page("/quotes", "Quotes", "Generate delivered-value quote exports from normalized GrainBids cash bid data.", ["grain quotes"], {
    index: false, priority: 0.2,
  }),
  page("/signals", "Forecast Signals", "GrainBids forecast signals, latest model forecasts, and model health checks.", ["forecast signals"], {
    index: false, priority: 0.2,
  }),
  page("/source-health", "Source Health", "GrainBids price source health: which bid sources are live, stale, or failing.", ["source health"], {
    index: false, priority: 0.2,
  }),
  page("/sources", "Source Ingestion", "GrainBids source ingestion administration for price board collectors and schedules.", ["source ingestion"], {
    index: false, priority: 0.1,
  }),
  page("/settings", "Settings", "GrainBids account and workspace settings for signed-in users and administrators.", ["settings"], {
    index: false, changeFrequency: "monthly", priority: 0.1,
  }),
  page("/upload", "Upload Prices", "Upload grain price files to GrainBids for normalization into the bid board.", ["upload prices"], {
    index: false, priority: 0.1,
  }),
  page("/uploads", "Uploads", "Your GrainBids price upload history, status, and processing results.", ["uploads"], {
    index: false, priority: 0.1,
  }),
  page("/prototypes", "Prototypes", "Internal GrainBids design prototypes — not part of the public product.", ["prototypes"], {
    index: false, priority: 0.1,
  }),
  page("/prototypes/onboarding", "Onboarding Prototype", "Internal GrainBids farm-profile onboarding design prototype for testing only.", ["prototype"], {
    index: false, priority: 0.1, breadcrumb: "Onboarding",
  }),
  page("/prototypes/price-finder", "Price Finder Prototype", "Internal GrainBids price finder design prototype for testing only.", ["prototype"], {
    index: false, priority: 0.1, breadcrumb: "Price Finder",
  }),
  page("/prototypes/pricing", "Pricing Prototype", "Internal GrainBids pricing page design prototype for testing only.", ["prototype"], {
    index: false, priority: 0.1, breadcrumb: "Pricing Draft",
  }),
];

export const SEO_PAGE_BY_PATH = new Map(SEO_PAGES.map((entry) => [entry.path, entry]));

/** Private/gated prefixes disallowed in robots.txt (noindex pages). */
export const PRIVATE_PATHS = SEO_PAGES.filter((entry) => !entry.index).map(
  (entry) => entry.path
);

export function absoluteUrl(path: string): string {
  return path === "/" ? `${SITE_URL}/` : `${SITE_URL}${path}`;
}

export type PageMetadataInput = {
  path: string;
  title: string;
  description: string;
  keywords?: string[];
  index?: boolean;
  type?: "website" | "article";
  publishedTime?: string;
  modifiedTime?: string;
  section?: string;
};

export function buildMetadata(input: PageMetadataInput): Metadata {
  const index = input.index ?? true;
  const url = absoluteUrl(input.path);
  return {
    // Absolute: Next title templates do not cascade through intermediate
    // layouts that define their own title (e.g. /research/wasde), so the
    // suffix is baked in here to keep every route consistent.
    title: { absolute: `${input.title} | ${SITE_NAME}` },
    description: input.description,
    keywords: input.keywords,
    alternates: { canonical: input.path },
    robots: index
      ? {
          index: true,
          follow: true,
          googleBot: {
            index: true,
            follow: true,
            "max-image-preview": "large",
            "max-snippet": -1,
            "max-video-preview": -1,
          },
        }
      : { index: false, follow: true },
    openGraph: {
      type: input.type ?? "website",
      url,
      siteName: SITE_NAME,
      title: `${input.title} | ${SITE_NAME}`,
      description: input.description,
      locale: "en_CA",
      alternateLocale: ["en_US"],
      images: [OG_IMAGE],
      ...(input.type === "article"
        ? {
            publishedTime: input.publishedTime,
            modifiedTime: input.modifiedTime,
            section: input.section,
            authors: [SITE_NAME],
          }
        : {}),
    },
    twitter: {
      card: "summary_large_image",
      site: TWITTER_HANDLE,
      creator: TWITTER_HANDLE,
      title: `${input.title} | ${SITE_NAME}`,
      description: input.description,
      images: [OG_IMAGE.url],
    },
  };
}

export function pageMetadata(path: string): Metadata {
  const entry = SEO_PAGE_BY_PATH.get(path);
  if (!entry) throw new Error(`No SEO registry entry for ${path}`);
  return buildMetadata({
    path: entry.path,
    title: entry.title,
    description: entry.description,
    keywords: entry.keywords,
    index: entry.index,
  });
}

/* ------------------------------------------------------------------ */
/* Structured data (JSON-LD)                                           */
/* ------------------------------------------------------------------ */

export const ORGANIZATION_ID = `${SITE_URL}/#organization`;
export const WEBSITE_ID = `${SITE_URL}/#website`;

export function organizationJsonLd() {
  return {
    "@type": "Organization",
    "@id": ORGANIZATION_ID,
    name: SITE_NAME,
    url: `${SITE_URL}/`,
    logo: `${SITE_URL}/icons/icon-512.png`,
    description: SITE_DESCRIPTION,
    sameAs: [
      "https://x.com/TheGrainBids",
      "https://www.facebook.com/profile.php?id=61597391140969",
    ],
  };
}

export function websiteJsonLd() {
  return {
    "@type": "WebSite",
    "@id": WEBSITE_ID,
    name: SITE_NAME,
    url: `${SITE_URL}/`,
    description: SITE_DESCRIPTION,
    inLanguage: "en-CA",
    publisher: { "@id": ORGANIZATION_ID },
  };
}

export function webApplicationJsonLd() {
  return {
    "@type": "WebApplication",
    "@id": `${SITE_URL}/#app`,
    name: SITE_NAME,
    url: `${SITE_URL}/`,
    description: SITE_DESCRIPTION,
    applicationCategory: "BusinessApplication",
    operatingSystem: "Web",
    offers: {
      "@type": "Offer",
      price: "0",
      priceCurrency: "CAD",
      description: "Free cash bid search, daily market report, and research.",
    },
    publisher: { "@id": ORGANIZATION_ID },
  };
}

function breadcrumbItems(path: string): Array<{ name: string; path: string }> {
  if (path === "/") return [{ name: "Home", path: "/" }];
  const parts = path.split("/").filter(Boolean);
  const items = [{ name: "Home", path: "/" }];
  let current = "";
  parts.forEach((part, index) => {
    current += `/${part}`;
    const entry = SEO_PAGE_BY_PATH.get(current);
    // Skip intermediate dynamic segments that are not routes themselves
    // (e.g. the state segment in /research/acreage/[state]/[county]).
    if (!entry && index < parts.length - 1) return;
    items.push({
      name:
        entry?.breadcrumb ??
        entry?.title ??
        part.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()),
      path: current,
    });
  });
  return items;
}

export function breadcrumbJsonLd(path: string, leafName?: string) {
  const items = breadcrumbItems(path);
  if (leafName && items.length > 0) {
    items[items.length - 1] = { ...items[items.length - 1], name: leafName };
  }
  return {
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: item.name,
      item: absoluteUrl(item.path),
    })),
  };
}

export function pageJsonLd(path: string) {
  const entry = SEO_PAGE_BY_PATH.get(path);
  if (!entry) throw new Error(`No SEO registry entry for ${path}`);
  const url = absoluteUrl(path);
  const main: Record<string, unknown> = {
    "@type": entry.type,
    "@id": `${url}#webpage`,
    url,
    name: `${entry.title} | ${SITE_NAME}`,
    description: entry.description,
    inLanguage: "en-CA",
    isPartOf: { "@id": WEBSITE_ID },
    publisher: { "@id": ORGANIZATION_ID },
  };
  if (entry.type === "Dataset") {
    main.creator = { "@id": ORGANIZATION_ID };
    main.isAccessibleForFree = true;
    if (entry.source) {
      main.description = `${entry.description} Source: ${entry.source}.`;
    }
    main.keywords = entry.keywords.join(", ");
    main.spatialCoverage = ["Canada", "United States"];
  }
  const graph: unknown[] = [main, breadcrumbJsonLd(path)];
  if (path === "/") {
    // Organization + WebSite are emitted sitewide by the root layout.
    graph.push(webApplicationJsonLd());
  }
  return { "@context": "https://schema.org", "@graph": graph };
}

export function articleJsonLd(input: {
  path: string;
  headline: string;
  description: string;
  datePublished?: string;
  dateModified?: string;
  section?: string;
}) {
  const url = absoluteUrl(input.path);
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Article",
        "@id": `${url}#article`,
        url,
        headline: input.headline,
        description: input.description,
        inLanguage: "en-CA",
        isAccessibleForFree: true,
        ...(input.datePublished ? { datePublished: input.datePublished } : {}),
        ...(input.dateModified ? { dateModified: input.dateModified } : {}),
        ...(input.section ? { articleSection: input.section } : {}),
        author: { "@id": ORGANIZATION_ID },
        publisher: { "@id": ORGANIZATION_ID },
        isPartOf: { "@id": WEBSITE_ID },
        image: `${SITE_URL}${OG_IMAGE.url}`,
        mainEntityOfPage: url,
      },
      breadcrumbJsonLd(input.path, input.headline),
    ],
  };
}
