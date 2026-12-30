/**
 * Homepage bid regions (Adam, 2026-12-12): best bids by region across
 * North America, plus an opt-in "bids near me" list.
 *
 * Why this file exists: fresh preview rows carry no state/province,
 * no region, and no coordinates (the locations table has lat/lng
 * columns, but they are unpopulated for fresh bid rows — verified
 * live 2026-12-12: a 300 km radius search excluded all 250 rows for
 * unknown distance). So regions are assigned here from the buyer /
 * source board a bid came from, and distances use a region-centre
 * approximation, labelled as approximate wherever shown.
 *
 * Only regions with real fresh coverage are listed. There is no
 * Prairie region yet: no fresh Manitoba/Prairie rows were on the
 * board when this was built (checked Altona/Morden/Harrowby/
 * Winnipeg, 2026-12-12). Add a region here when coverage is real —
 * never invent coverage.
 */

import { compactCompanyName } from "../../lib/company-display";
import {
  SHOW_LAFAYETTE_LOCAL_AREA,
  SHOW_WESTERN_CORN_BELT_HOMEPAGE,
} from "../../lib/features";

export type BidRow = {
  id?: string | null;
  commodity?: string | null;
  commodity_name?: string | null;
  location?: string | null;
  company_name?: string | null;
  buyer?: string | null;
  source_name?: string | null;
  cash_price_bu?: number | null;
  basis?: number | null;
  basis_change?: number | null;
  delivery_label?: string | null;
  delivery_month?: string | null;
  futures_month?: string | null;
  futures_price?: number | null;
  captured_at?: string | null;
  currency?: string | null;
  // Resolved location indexing (API migration 0027): town-centre
  // coordinates for radius search; null until geocoded.
  town?: string | null;
  state_province?: string | null;
  country?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  distance_km?: number | null;
  // Exact facility layer (API migration 0028).
  coordinate_precision?: "exact" | "town_centre" | "pending" | null;
  street_address?: string | null;
  city?: string | null;
};

export type BidRegion = {
  id: string;
  label: string;
  country: "Canada" | "United States";
  /** States/provinces the region covers, shown under its label. */
  states: string;
  /** Region centre, used only for approximate near-me distance. */
  centre: { lat: number; lng: number };
  /** Buyer/source board names (lowercase substrings) in this region. */
  boards: string[];
  /** Location-name substrings (lowercase) in this region. */
  places: string[];
};

export const BID_REGIONS: BidRegion[] = [
  {
    id: "eastern-canada",
    label: "Eastern Canada",
    country: "Canada",
    states: "Ontario · Quebec · Atlantic",
    centre: { lat: 43.25, lng: -80.5 },
    boards: [
      "great lakes grain", "hensall", "snobelen", "london agricultural",
      "north gower", "embrun", "sunderland", "collwest", "broadgrain",
      "vanden bosch", "ganaraska", "wanstead", "dg global", "greenfield",
      "ingredion", "port of prescott", "wilson farms grain", "reesor", "rolling acres",
      "seed solutions", "tara farms", "varna", "parkhill",
      "andersons", "homeland grain", "tgm ontario",
    ],
    // Place keywords beat board names: ADM's Windsor Crusher rows are
    // Eastern Canada bids even though "adm" is a U.S. board. Quebec
    // places map here too — a real Quebec company bid belongs in
    // Eastern Canada; Quebec FOB averages are excluded separately.
    places: ["windsor", "chatham", "london", "wanstead", "hensall", "north gower", "quebec"],
  },
  {
    id: "western-canada",
    label: "Western Canada",
    country: "Canada",
    states: "Manitoba · Saskatchewan · Alberta · B.C.",
    centre: { lat: 52.0, lng: -106.0 },
    // Defined ahead of coverage: renders only when real fresh
    // company bids exist (no Prairie rows on board 2026-12-16).
    boards: [
      "richardson pioneer", "patterson grain", "viterra", "westlock",
      "g3 canada", "parrish & heimbecker west", "cargill prairie",
    ],
    places: ["winnipeg", "regina", "saskatoon", "calgary", "edmonton", "altona", "morden"],
  },
  {
    id: "eastern-corn-belt",
    label: "Eastern Corn Belt",
    country: "United States",
    states: "Ohio · Indiana · Illinois · Michigan · Kentucky",
    centre: { lat: 40.5, lng: -86.5 },
    boards: [
      "heritage cooperative", "luckey farmers", "kokomo", "evergreen fs",
      "fs grain", "star of the west", "andersons", "marquis energy",
      "big river", "cgb", "tgm", "superior ag", "legacy farmers",
      "toledo", "adm", "fac", "heritage_grain", "winchester ag",
      // Ag Plus is Indiana (Monroeville/Raber/South Whitley/Garrett/
      // Churubusco/Edgerton live rows, 2026-12-16) — Eastern Corn
      // Belt, not Western (remapped 2026-12-16).
      "ag plus", "ag_plus",
    ],
    places: [],
  },
  {
    id: "western-corn-belt",
    label: "Western Corn Belt",
    country: "United States",
    states: "Iowa · Minnesota · Missouri · Wisconsin",
    centre: { lat: 42.5, lng: -93.5 },
    boards: [
      "alcivia", "united cooperative", "key cooperative", "linn coop",
      "mid iowa", "pro coop", "five_star", "five star", "farmers_win",
      "ace ethanol", "elite octane", "elite_octane", "al_corn", "al-corn",
      "nexus", "synergy", "allied",
      // Coverage-push boards proven IA/MN/MO/WI (2026-12-16):
      // Ag Partners (MN/WI), Country Visions (Brillion, WI),
      // Gold Eagle (Goldfield, IA), Innovative Ag Services
      // (Monticello, IA), Cooperative Farmers Elevator (NW IA /
      // SW MN). Multi-state boards (Green Plains, Central Valley
      // Ag) stay unmapped — their rows are not all WCB.
      "ag partners", "ag_partners", "country visions", "country_visions",
      "gold eagle", "gold_eagle", "innovative ag",
      "cooperative farmers elevator",
    ],
    places: [],
  },
  {
    id: "northern-plains",
    label: "Northern Plains",
    country: "United States",
    states: "North Dakota · South Dakota · Nebraska · Montana",
    centre: { lat: 45.5, lng: -100.0 },
    boards: [
      "agp", "arthur companies", "james valley", "dakota mill", "agtegra",
      "rugby", "forest river", "wheaton", "lake norden", "central_farmers",
      "stateline", "farmward", "hull coop", "cameron coop", "midway coop",
      "ag state", "ag_state", "pro_ag", "west_con", "fcs", "scoular",
      "cooperative producers", "aurora coop",
    ],
    places: [],
  },
  {
    id: "southern-plains",
    label: "Southern Plains",
    country: "United States",
    states: "Kansas · Oklahoma · Texas",
    centre: { lat: 37.5, lng: -99.0 },
    boards: ["skyland", "garden city", "midland marketing"],
    places: [],
  },
  {
    id: "southeast-delta",
    label: "Southeast & Delta",
    country: "United States",
    states: "N. Carolina · S. Carolina · Virginia · Georgia · Tennessee · Arkansas · Mississippi · Louisiana",
    centre: { lat: 34.5, lng: -83.0 },
    boards: ["smithfield", "pilgrims", "jennie-o"],
    places: [],
  },
  {
    id: "pacific-northwest",
    label: "Pacific Northwest",
    country: "United States",
    states: "Washington · Oregon · Idaho",
    centre: { lat: 46.5, lng: -119.0 },
    boards: ["almota", "ritzville", "thornton", "williams gin"],
    places: [],
  },
];

function haystack(row: BidRow): string {
  return [row.company_name, row.buyer, row.source_name]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}

/** Region for a bid row, or null when its board is not mapped yet. */
export function regionForRow(row: BidRow): BidRegion | null {
  const place = (row.location ?? "").toLowerCase();
  const board = haystack(row);
  // Place keywords first (e.g. "Quebec FOB" arrives via an Ontario
  // aggregator board but is a Quebec bid).
  // A U.S. state suffix ("London, MN") is not the Canadian
  // place of the same name — place keywords only match rows
  // without one (live trap 2026-12-16: Nexus London, MN corn
  // landed in Eastern Canada).
  const hasUsStateSuffix = /,\s*(al|ak|az|ar|ca|co|ct|de|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)$/.test(place.trim());
  if (!hasUsStateSuffix) {
    for (const region of BID_REGIONS) {
      if (region.places.some((p) => place.includes(p))) return region;
    }
  }
  for (const region of BID_REGIONS) {
    if (region.boards.some((b) => board.includes(b))) return region;
  }
  return null;
}

/**
 * Plausible dollars-per-bushel guard. Some sources store cents
 * (canola at 713.2 = $7.13/bu in cents); ranking those raw would put
 * a fake $713.20/bu card on the homepage. Rows above the ceiling are
 * excluded from homepage cards, never silently rescaled.
 */
export const MAX_PLAUSIBLE_CASH_BU = 60;

export function isPlausibleBid(row: BidRow): boolean {
  const cash = row.cash_price_bu;
  return cash != null && Number.isFinite(cash) && cash > 0 && cash <= MAX_PLAUSIBLE_CASH_BU;
}

/**
 * Outlier guard (Adam caught Hensall corn at $9.02, 2026-12-12).
 *
 * Root cause of that row: the FMN/AgriCharts board itself publishes
 * basis 458 for Hensall HDC January corn (December 120, October 125;
 * January soybeans 457 — a soybean basis on the corn row). Our parser
 * faithfully replicated the page's own cash rule. Source boards will
 * make this class of error again, so homepage cards must not trust a
 * single row just because it sorts first.
 *
 * A row is excluded from homepage display (never rescaled or
 * "corrected") when any of these holds:
 *  1. Cash above a generous per-commodity ceiling for its currency
 *     (catches unit errors like canola quoted per cwt landing in a
 *     per-bushel field at $21.85 USD).
 *  2. Cash more than 25% above the median cash of fresh rows for the
 *     same commodity + currency (needs >= 8 rows; Hensall 9.02 vs
 *     corn median 6.38 = 1.41x, while legitimate tops that day ran
 *     1.05–1.15x).
 *  3. Basis more than $2.00 above the median basis of the same group
 *     (Hensall +4.58 vs median +1.75; legitimate crusher/plant
 *     premiums that day were under $0.90 over median).
 * Medians come from the full fetched pool, not the displayed subset,
 * so regional/example/near-me sections inherit the same verdict.
 */
const CASH_CEILING_BU: Record<string, { CAD: number; USD: number }> = {
  corn: { CAD: 14, USD: 12 },
  soybean: { CAD: 32, USD: 24 },
  wheat: { CAD: 16, USD: 11 },
  oat: { CAD: 10, USD: 9 },
  canola: { CAD: 24, USD: 16 },
  barley: { CAD: 14, USD: 12 },
  sorghum: { CAD: 14, USD: 12 },
  rice: { CAD: 45, USD: 40 },
};

export const OUTLIER_CASH_RATIO = 1.25;
export const OUTLIER_BASIS_OVER_MEDIAN = 2.0;
export const OUTLIER_MIN_SAMPLE = 8;

function commodityBase(row: BidRow): string {
  const name = (row.commodity_name ?? row.commodity ?? "").toLowerCase();
  for (const key of Object.keys(CASH_CEILING_BU)) {
    if (name.includes(key)) return key;
  }
  return name.trim();
}

function groupKey(row: BidRow): string {
  return `${commodityBase(row)}|${(row.currency ?? "").toUpperCase()}`;
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

export function filterPlausibleBids(rows: BidRow[], statsPool: BidRow[] = rows): BidRow[] {
  const cashByGroup = new Map<string, number[]>();
  const basisByGroup = new Map<string, number[]>();
  for (const row of statsPool) {
    if (!isPlausibleBid(row)) continue;
    const key = groupKey(row);
    const cash = cashByGroup.get(key) ?? [];
    cash.push(row.cash_price_bu as number);
    cashByGroup.set(key, cash);
    if (row.basis != null && Number.isFinite(row.basis)) {
      const bases = basisByGroup.get(key) ?? [];
      bases.push(row.basis);
      basisByGroup.set(key, bases);
    }
  }
  return rows.filter((row) => {
    if (!isPlausibleBid(row)) return false;
    const cash = row.cash_price_bu as number;
    const ceiling = CASH_CEILING_BU[commodityBase(row)];
    if (ceiling) {
      // Unknown currency gets the stricter ceiling, never the CAD
      // one by default: a currency-unknown Whiteleather (Minerva,
      // OH) soybean row mislabelled Corn at $12.31 passed the $14
      // CAD corn ceiling and took the homepage hero with no
      // currency label (2026-12-23). CAD/USD are never blended,
      // and an unlabelled row must clear both bars.
      const currency = (row.currency ?? "").toUpperCase();
      const limit =
        currency === "USD" ? ceiling.USD
        : currency === "CAD" ? ceiling.CAD
        : Math.min(ceiling.CAD, ceiling.USD);
      if (cash > limit) return false;
    }
    const key = groupKey(row);
    const cashSample = cashByGroup.get(key) ?? [];
    if (cashSample.length >= OUTLIER_MIN_SAMPLE && cash > OUTLIER_CASH_RATIO * median(cashSample)) {
      return false;
    }
    const basisSample = basisByGroup.get(key) ?? [];
    if (
      row.basis != null &&
      basisSample.length >= OUTLIER_MIN_SAMPLE &&
      row.basis - median(basisSample) > OUTLIER_BASIS_OVER_MEDIAN
    ) {
      return false;
    }
    return true;
  });
}

/**
 * Canonical commodity key for dedupe (Adam, 2026-12-12: "It
 * shouldn't be showing one commodity more than once"). Board names
 * vary by class/crop year — "Wheat", "Wheat — HRS", "HRW Wheat
 * (New Crop)", "White Corn" — but a homepage list shows each
 * commodity once, keeping its best row.
 */
export function commodityKey(row: BidRow): string {
  return commodityBase(row);
}


/**
 * Old crop vs new crop (Adam, 2026-12-29): "when showing best
 * prices it should always be old crop or new crop — old crop is
 * nearby delivery and new crop is next harvest, which is always
 * October/November delivery for soybeans traded against November
 * soybean futures, and November/December delivery for corn
 * always against December corn futures."
 *
 * A best price is therefore never a far-deferred row that merely
 * carries the highest cash number (Aug 2028 wheat topped the
 * Dec 29, 2026 Ontario email cards). Best-price pools keep:
 *  - old_crop: nearby delivery, current month through 2 out
 *    (spot/current labels = current month). Nearby rolls on
 *    the 1st (Adam, 2026-12-29): December delivery is nearby
 *    through Dec 31; once January starts, December delivery is
 *    expired/deferred and January is nearby (window Jan–Mar).
 *    A past delivery month never counts as nearby;
 *  - new_crop: next-harvest delivery — soy Oct/Nov vs November
 *    futures, corn Nov/Dec vs December futures; harvest year is
 *    the next harvest season not yet started (Dec 29, 2026 ->
 *    fall 2027). A stated futures month must match the harvest
 *    contract or the row is deferred, not new crop;
 *  - unknown: no parseable delivery month — kept so boards that
 *    post no delivery labels never blank, never labelled either.
 * Everything else is deferred: excluded from best-price picks,
 * still shown in full bid lists/search.
 *
 * Wheat (Adam, 2026-12-29, after harvest research): new crop
 * is by class — winter wheat (HRW/SRW/soft white, and any wheat
 * row with no spring marker; the default) harvests Jun/Jul
 * against JULY futures, with the Aug-delivery tail against
 * SEPTEMBER; spring wheat (HRS/CWRS/"spring"/DNS in the board
 * name) harvests Aug/Sep against SEPTEMBER futures, with the
 * Sep/Oct late tail against DECEMBER. December is never a
 * forward wheat new-crop contract, only the spring late tail.
 * Durum has no futures contract, so it gets no new-crop rule.
 * Same for oats/canola.
 * Mirror of apps/api/app/services/crop_class.py — keep the two
 * in step.
 */
export type CropClass = "old_crop" | "new_crop" | "deferred" | "unknown";

const CROP_MONTHS: Record<string, number> = {
  jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6,
  jul: 7, aug: 8, sep: 9, sept: 9, oct: 10, nov: 11, dec: 12,
};

// commodity -> tiers of [harvest delivery months, futures month
// those deliveries are sold against]; plus harvest season start
// month per commodity. Wheat has two tiers per class (Adam,
// 2026-12-29: "winter Jul harvest / Sep Aug+, spring Sep harvest
// / Dec late tail, match bid futures month"): winter Jun/Jul
// delivery vs July futures, Aug tail vs September; spring
// Aug/Sep delivery vs September futures, Sep/Oct tail vs
// December.
const HARVEST_RULES: Record<string, [number[], number][]> = {
  soybean: [[[10, 11], 11]],
  corn: [[[11, 12], 12]],
  wheat_winter: [[[6, 7], 7], [[8], 9]],
  wheat_spring: [[[8, 9], 9], [[9, 10], 12]],
};

const HARVEST_START_MONTH: Record<string, number> = {
  soybean: 10,
  corn: 11,
  wheat_winter: 6,
  wheat_spring: 8,
};

// Spring-wheat markers in a board's commodity name ("Wheat —
// HRS", "CWRS Wheat", "Hard Red Spring Wheat", "Wheat — DNS").
// Anything else wheat is winter wheat; durum (no futures
// contract) gets no rule.
const SPRING_WHEAT_MARKERS = ["hrs", "cwrs", "cpsr", "spring", "dns"];

function cropRuleKey(row: BidRow): string {
  const base = commodityBase(row);
  if (base !== "wheat") return base;
  const name = (row.commodity_name ?? row.commodity ?? "").toLowerCase();
  if (name.includes("durum")) return "wheat";
  return SPRING_WHEAT_MARKERS.some((marker) => name.includes(marker))
    ? "wheat_spring"
    : "wheat_winter";
}

export function parseMonthYear(
  value: string | null | undefined,
  today: Date
): { year: number; month: number } | null {
  if (!value) return null;
  const text = value.trim().toLowerCase();
  if (!text || ["unspecified", "unknown", "n/a"].includes(text)) return null;
  if (/(spot|current|nearby|prompt|immediate)/.test(text)) {
    return { year: today.getFullYear(), month: today.getMonth() + 1 };
  }
  const named = text.match(
    /\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(\d{4})\b/
  );
  if (named) return { year: Number(named[2]), month: CROP_MONTHS[named[1]] };
  const iso = text.match(/\b(\d{4})-(\d{1,2})(?:-\d{1,2})?\b/);
  if (iso && Number(iso[2]) >= 1 && Number(iso[2]) <= 12) {
    return { year: Number(iso[1]), month: Number(iso[2]) };
  }
  return null;
}

export function cropClass(row: BidRow, today: Date = new Date()): CropClass {
  const delivery =
    parseMonthYear(row.delivery_label ?? row.delivery_month, today) ??
    parseMonthYear(row.futures_month, today);
  if (!delivery) return "unknown";
  // New crop first: in September, October soybean delivery is
  // next-harvest new crop even though it is also nearby. Once
  // harvest starts the harvest year rolls forward, so that
  // delivery then reads old crop (Dec 2026 corn on Dec 29).
  const ruleKey = cropRuleKey(row);
  const tiers = HARVEST_RULES[ruleKey];
  if (tiers) {
    const startMonth = HARVEST_START_MONTH[ruleKey];
    const harvestYear =
      today.getMonth() + 1 >= startMonth
        ? today.getFullYear() + 1
        : today.getFullYear();
    const futures = parseMonthYear(row.futures_month, today);
    for (const [deliveryMonths, futuresMonth] of tiers) {
      if (delivery.year === harvestYear && deliveryMonths.includes(delivery.month)) {
        if (!futures || (futures.year === harvestYear && futures.month === futuresMonth)) {
          return "new_crop";
        }
      }
    }
  }
  const monthsOut =
    (delivery.year - today.getFullYear()) * 12 +
    (delivery.month - (today.getMonth() + 1));
  // Nearby starts at the current month: on Jan 1 a December
  // delivery is last month's contract, not nearby (Adam Dec 29).
  if (monthsOut >= 0 && monthsOut <= 2) return "old_crop";
  return "deferred";
}

export function cropClassLabel(cls: CropClass): string {
  return { old_crop: "Old crop", new_crop: "New crop", deferred: "Deferred", unknown: "" }[cls];
}

/**
 * Top bid per commodity from rows already sorted best-first
 * (cash-descending, or basis-descending for the example sections).
 * Dedupes by canonical commodity, so wheat classes and crop-year
 * variants never repeat in one list. Ties prefer a row with a
 * known currency so the card can label it.
 */
export function topPerCommodity(rows: BidRow[], limit: number): BidRow[] {
  const best = new Map<string, BidRow>();
  for (const row of rows) {
    if (!isPlausibleBid(row)) continue;
    // Best prices are old crop (nearby) or new crop (next
    // harvest) only — never far-deferred (Adam, 2026-12-29).
    if (cropClass(row) === "deferred") continue;
    const name = commodityKey(row);
    const current = best.get(name);
    if (!current) {
      best.set(name, row);
    } else if (
      row.cash_price_bu === current.cash_price_bu &&
      !current.currency &&
      row.currency
    ) {
      best.set(name, row);
    }
  }
  return [...best.values()].slice(0, limit);
}

/**
 * Minimum front-page coverage (Adam, 2026-12-13: "if there's only
 * 1 Quebec price there's no point showing it in the front page").
 * A region/example card renders only with at least this many
 * distinct commodities carrying fresh plausible rows. Quebec had
 * exactly one fresh row (corn, Quebec FOB) when this was added.
 */
export const MIN_HOMEPAGE_COMMODITIES = 3;

export function distinctCommodityCount(rows: BidRow[]): number {
  return new Set(rows.filter(isPlausibleBid).map(commodityKey)).size;
}

export function meetsHomepageCoverage(rows: BidRow[]): boolean {
  return distinctCommodityCount(rows) >= MIN_HOMEPAGE_COMMODITIES;
}

export function haversineKm(
  a: { lat: number; lng: number },
  b: { lat: number; lng: number }
): number {
  const rad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = rad(b.lat - a.lat);
  const dLng = rad(b.lng - a.lng);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

/**
 * Local-area radius cards (Adam, 2026-12-16): "Best bid within
 * 100 km of London, ON" and "Best bid within 70 miles of
 * Lafayette, Indiana" (replaced Des Moines, which had no wheat
 * bid in radius; Lafayette has corn, soybeans, and wheat). Bid rows carry no coordinates, so each card
 * is built from board location names whose town is mapped here
 * with town-centre coordinates and kept only when the haversine
 * distance to the card centre is inside the radius. Matching is
 * EXACT on the board location name: the API locations= filter is
 * a substring match (and splits terms on commas, so "Eagle
 * Grove, IA" would search "%IA%"), which must never decide what
 * is inside a radius — "London, MN" is not London, ON.
 *
 * Towns are only listed where the board name is proven to be that
 * town by the company/source on its live rows (checked
 * 2026-12-16). Ambiguous names stay out even when a same-named
 * town is in range: "Casey" (TGM rows — Illinois, not Casey,
 * Iowa), "Creston" (Evergreen FS — Illinois), "Colfax" (Almota —
 * Washington), "Lehigh" (Evergreen FS — Illinois), "Clinton"
 * (unproven; ADM's Clinton is Iowa). Chatham, ON is ~101 km from
 * London, so Chatham Ethanol / Chatham / Oungah are OUT of the
 * 100 km card. Kokomo Grain board labels "Kokomo Grain - T-L Laf"
 * and "Kokomo Grain - Adm Fkt" are Lafayette and Frankfort, IN
 * (live rows checked 2026-12-16). Add a town here (with coords)
 * when a board starts carrying it — never widen a radius quietly.
 */
export type LocalAreaTown = {
  /** Town name shown to readers. */
  town: string;
  lat: number;
  lng: number;
  /** Exact board location names that are this town. No commas:
   * the API locations= filter splits terms on commas. */
  boardLocations: string[];
};

export type LocalArea = {
  id: string;
  country: "Canada" | "United States";
  /** Card heading, exactly as Adam worded it. */
  label: string;
  centre: { lat: number; lng: number };
  radiusKm: number;
  currency: string | null;
  towns: LocalAreaTown[];
};

export const LOCAL_AREAS: LocalArea[] = [
  {
    id: "london-on-100km",
    country: "Canada",
    label: "Best bid within 100 km of London, ON",
    centre: { lat: 42.9849, lng: -81.2453 },
    radiusKm: 100,
    currency: null,
    towns: [
      { town: "London", lat: 42.985, lng: -81.245, boardLocations: ["London", "Ingredion London"] },
      { town: "Talbotville", lat: 42.838, lng: -81.307, boardLocations: ["Talbotville"] },
      { town: "Aylmer", lat: 42.773, lng: -80.982, boardLocations: ["Aylmer"] },
      { town: "Straffordville", lat: 42.72, lng: -80.785, boardLocations: ["Straffordville"] },
      { town: "Dutton", lat: 42.629, lng: -81.574, boardLocations: ["Dutton"] },
      { town: "Glencoe", lat: 42.701, lng: -81.711, boardLocations: ["Glencoe"] },
      { town: "Shetland", lat: 42.619, lng: -81.935, boardLocations: ["Shetland"] },
      { town: "Highgate", lat: 42.536, lng: -81.796, boardLocations: ["Highgate", "Muirkirk / Highgate"] },
      { town: "Tupperville", lat: 42.591, lng: -82.033, boardLocations: ["Tupperville"] },
      { town: "Kent Bridge", lat: 42.515, lng: -82.087, boardLocations: ["Kent Bridge"] },
      { town: "Thamesville", lat: 42.551, lng: -82.021, boardLocations: ["Thamesville"] },
      { town: "Dresden", lat: 42.591, lng: -82.127, boardLocations: ["Dresden"] },
      { town: "Blenheim", lat: 42.329, lng: -82.004, boardLocations: ["Blenheim"] },
      { town: "Wyoming", lat: 42.917, lng: -82.021, boardLocations: ["Wyoming", "Wanstead Branch"] },
      { town: "Brigden", lat: 42.799, lng: -82.287, boardLocations: ["Brigden"] },
      { town: "Forest", lat: 43.101, lng: -81.992, boardLocations: ["Forest"] },
      { town: "Parkhill", lat: 43.162, lng: -81.712, boardLocations: ["Park Hill"] },
      { town: "Kintore", lat: 43.172, lng: -81.059, boardLocations: ["Kintore"] },
      { town: "Rannoch", lat: 43.263, lng: -81.128, boardLocations: ["Rannoch"] },
      { town: "Exeter", lat: 43.352, lng: -81.482, boardLocations: ["Exeter"] },
      { town: "Hensall", lat: 43.421, lng: -81.554, boardLocations: ["Hensall", "Hensall HDC"] },
      { town: "Varna", lat: 43.576, lng: -81.577, boardLocations: ["Varna"] },
      { town: "Seaforth", lat: 43.554, lng: -81.387, boardLocations: ["Seaforth"] },
      { town: "Mitchell", lat: 43.462, lng: -81.192, boardLocations: ["Mitchell", "Mitchell GLG"] },
      { town: "Monkton", lat: 43.581, lng: -81.131, boardLocations: ["Monkton"] },
      { town: "Milverton", lat: 43.57, lng: -80.931, boardLocations: ["Milverton"] },
      { town: "Listowel", lat: 43.73, lng: -80.953, boardLocations: ["Listowel"] },
      { town: "Tavistock", lat: 43.321, lng: -80.845, boardLocations: ["Tavistock"] },
      { town: "Woodstock", lat: 43.13, lng: -80.746, boardLocations: ["Woodstock"] },
      { town: "Norwich", lat: 42.985, lng: -80.597, boardLocations: ["Norwich"] },
      { town: "Burgessville", lat: 43.023, lng: -80.679, boardLocations: ["Burgessville"] },
      { town: "Delhi", lat: 42.85, lng: -80.503, boardLocations: ["Delhi"] },
      { town: "Burford", lat: 43.196, lng: -80.429, boardLocations: ["Burford"] },
      { town: "Ayr", lat: 43.282, lng: -80.448, boardLocations: ["Ayr"] },
      { town: "Brantford", lat: 43.139, lng: -80.264, boardLocations: ["Brantford", "Snobelen - Brantford"] },
      { town: "Hagersville", lat: 42.958, lng: -80.041, boardLocations: ["Hagersville"] },
    ],
  },
  // Lafayette hidden for now behind SHOW_LAFAYETTE_LOCAL_AREA
  // (Adam, Dec 28 21:11 EST) — definition kept, not deleted.
  ...(SHOW_LAFAYETTE_LOCAL_AREA
    ? [
        {
          id: "lafayette-in-70mi",
          country: "United States" as const,
          label: "Best bid within 70 miles of Lafayette, Indiana",
          centre: { lat: 40.4167, lng: -86.8753 },
          radiusKm: 70 * 1.609344,
          currency: "USD",
          towns: [
            { town: "Lafayette", lat: 40.417, lng: -86.875, boardLocations: ["Kokomo Grain - T-L Laf"] },
            { town: "Frankfort", lat: 40.279, lng: -86.511, boardLocations: ["Kokomo Grain - Adm Fkt"] },
            { town: "Kokomo", lat: 40.486, lng: -86.134, boardLocations: ["Kokomo Grain - Kokomo"] },
          ],
        },
      ]
    : []),
];

/** Board location names whose mapped town is inside the radius. */
export function localAreaBoardLocations(area: LocalArea): string[] {
  return area.towns
    .filter((t) => haversineKm(area.centre, t) <= area.radiusKm)
    .flatMap((t) => t.boardLocations);
}

/**
 * Keep only rows whose board location name exactly matches an
 * in-radius mapped town (case-insensitive). This is the radius
 * gate — the API's substring locations= filter only narrows the
 * fetch, it never decides membership.
 */
export function filterRowsToLocalArea(rows: BidRow[], area: LocalArea): BidRow[] {
  const allowed = new Set(
    localAreaBoardLocations(area).map((name) => name.toLowerCase())
  );
  return rows.filter((row) =>
    allowed.has((row.location ?? "").trim().toLowerCase())
  );
}

/**
 * Homepage exclusion (Adam boundary, restated 2026-12-15): North
 * Gower Grains is one ordinary scraped source in the price finder,
 * but never featured on the homepage — no hero, regional, example,
 * or near-me card. Homepage pools only; ingestion and /best-bids
 * are untouched.
 */
export function isNorthGowerRow(row: BidRow): boolean {
  const text = [row.company_name, row.buyer, row.location, row.source_name]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return text.includes("north gower");
}

/**
 * Quebec FOB / Quebec average rows are regional price averages, not
 * elevator bids (Adam, 2026-12-15: "stop showing Quebec FOB... its
 * just a regional price average its not worth showing off"). They
 * belong only on /regional-prices, labelled as averages — never in
 * homepage hero, snapshot, regional, example, near-me, basis-mover,
 * or buyers-strip pools, where they read as a showcase bid. Matches
 * the FOB/average label in any name field. A real Quebec company
 * bid (no FOB/average label) maps to Eastern Canada and may show.
 */
export function isQuebecAverageRow(row: BidRow): boolean {
  const text = [row.company_name, row.buyer, row.location, row.source_name]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  if (text.includes("quebec") && (text.includes("fob") || text.includes("average") || text.includes("avg"))) {
    return true;
  }
  return false;
}

/** Internal adapter/board-host names that must never show as buyer. */
const ADAPTER_NAMES = new Set([
  "fmn",
  "agricharts",
  "agweb",
  "barchart",
  "dtn",
  "bushel",
  "stonex",
  "grainwiz",
  "pdq",
]);

function cleanName(value?: string | null): string | null {
  const name = (value ?? "").trim();
  if (!name) return null;
  if (ADAPTER_NAMES.has(name.toLowerCase())) return null;
  if (name.includes("_")) return null; // adapter slug, not a buyer
  return name;
}

/**
 * Facility/location names that source boards put in the company
 * field (Adam, 2026-12-15: "Windsor Crusher and Port of Prescott
 * aren't companies with bids"). Mapped to the operating company
 * only where our own data proves it: Windsor Crusher -> ADM
 * (consolidate_company_aliases alias + live rows company_name=ADM),
 * Chatham Ethanol -> Greenfield Global (live rows). Port of
 * Prescott has no company in source rows (company_name is the
 * facility itself), so it displays as a location, never a buyer.
 */
const FACILITY_COMPANY: Record<string, string | null> = {
  "windsor crusher": "ADM",
  "chatham ethanol": "Greenfield Global",
  "ingredion london": "Ingredion",
  // FMN told Adam (Dec 29) the Prescott bid is Wilson Farms Grain's.
  "port of prescott": "Wilson Farms Grain",
  "port prescott": "Wilson Farms Grain",
  // FMN "Port Colborne Transfer" rows arrive labelled Richardson
  // International, but that bid is LAC's: LAC owns the Port Colborne
  // terminal (ex-Ceres, Feb 2023) and FMN's basis matches LAC's own
  // Port Colborne board basis-for-basis (Dec 29, 2026). Evidence:
  // repo-root docs/port-colborne-transfer-owner.md.
  "port colborne transfer": "London Agricultural Commodities",
  "kent fob": null,
  "lamb fob": null,
  "mdsx fob": null,
};

/**
 * Branch/co-op display names mapped to the parent bidding company
 * (Adam, 2026-12-15: don't show "Embrun Co-op (GLG)", show
 * "Great Lakes Grain"). Only mappings proven in our own data:
 * - Embrun: API override labels it "Embrun Co-op (GLG)"
 *   (normalized_prices LOCATION_COMPANY_DISPLAY_OVERRIDES), GLG
 *   scraper lists "Embrun Elevator" as a Great Lakes Grain
 *   location, and consolidate_company_aliases maps glg/agris/
 *   central ontario fs -> Great Lakes Grain.
 * - Thompsons -> The Andersons, LAC -> London Agricultural
 *   Commodities, Hensall variants -> Hensall Co-operative,
 *   Snobelen -> Snobelen Farms, Ganaraska -> Ganaraska Grains:
 *   all from consolidate_company_aliases CANONICAL_COMPANY_ALIASES.
 * Display only; ingestion/company records unchanged.
 */
const PARENT_COMPANY: Record<string, string> = {
  "embrun": "Great Lakes Grain",
  "embrun co-op": "Great Lakes Grain",
  "embrun co-op (glg)": "Great Lakes Grain",
  "embrun elevator": "Great Lakes Grain",
  "glg": "Great Lakes Grain",
  "agris": "Great Lakes Grain",
  "agris co-operative": "Great Lakes Grain",
  "agris cooperative": "Great Lakes Grain",
  "central ontario fs": "Great Lakes Grain",
  "thompsons": "The Andersons",
  "thompsons ltd": "The Andersons",
  "thompsons limited": "The Andersons",
  "andersons": "The Andersons",
  "lac": "London Agricultural Commodities",
  "london ag commodities": "London Agricultural Commodities",
  "hensall": "Hensall Co-operative",
  "hensall hdc": "Hensall Co-operative",
  "hensall co-op": "Hensall Co-operative",
  "hensall cooperative": "Hensall Co-operative",
  "hensall co-op / hdc": "Hensall Co-operative",
  "snobelen": "Snobelen Farms",
  "ganaraska": "Ganaraska Grains",
  "p&h": "Parrish & Heimbecker",
  "wilson farms": "Wilson Farms Grain",
  "wilson farm grain": "Wilson Farms Grain",
  "port of prescott": "Wilson Farms Grain",
};

function parentCompany(name: string): string {
  return PARENT_COMPANY[name.toLowerCase()] ?? name;
}

/**
 * Preview rows can carry the adapter slug as company_name (live
 * 2026-12-16: kokomo_grain, five_star_coop, allied_cooperative);
 * map proven slugs to the buyer so Company - Town can render.
 * Only slugs whose company is proven in the source registry.
 */
const SLUG_COMPANY: Record<string, string> = {
  kokomo_grain: "Kokomo Grain",
  ag_plus: "Ag Plus",
  ag_partners: "Ag Partners",
  al_corn: "Al-Corn",
  allied_cooperative: "Allied Cooperative",
  elite_octane: "Elite Octane",
  country_visions: "Country Visions Cooperative",
  gold_eagle: "Gold Eagle Coop",
  ias: "Innovative Ag Services",
  cfe: "Cooperative Farmers Elevator",
  five_star_coop: "Five Star Cooperative",
  farmers_win_coop: "Farmers Win Coop",
};

/**
 * Proper-case an all-lowercase board name for display (live
 * 2026-12-19 basis movers: "cfs · Minnesota Lake",
 * "sunrise · Botkins"). Known acronyms stay upper-case; names
 * that already carry capitals (ADM, ALCIVIA, Mc…) are untouched.
 * Display only — never expands an acronym we cannot prove.
 */
const DISPLAY_ACRONYMS = new Set(["cfs", "adm", "dg", "fs", "glg", "lac", "chs", "agp", "p&h"]);

export function properCaseName(name: string): string {
  if (name !== name.toLowerCase() || !/[a-z]/.test(name)) return name;
  return name
    .split(" ")
    .map((word) =>
      word
        .split("-")
        .map((part) =>
          DISPLAY_ACRONYMS.has(part.toLowerCase())
            ? part.toUpperCase()
            : part.charAt(0).toUpperCase() + part.slice(1)
        )
        .join("-")
    )
    .join(" ");
}

/** Actual buyer/company for a row, or null when only a facility is known. */
export function buyerName(row: BidRow): string | null {
  const slug = (row.company_name ?? "").trim().toLowerCase();
  if (slug in SLUG_COMPANY) return SLUG_COMPANY[slug];
  const buyer = cleanName(row.company_name) ?? cleanName(row.buyer);
  const location = cleanName(row.location);
  // A proven facility/transfer location beats a wrong stored company
  // (Port Colborne Transfer rows carry Richardson International in
  // the data, but the bid is LAC's — see FACILITY_COMPANY note).
  if (location) {
    const facilityCompany = FACILITY_COMPANY[location.toLowerCase()];
    if (facilityCompany) return facilityCompany;
  }
  if (buyer && buyer.toLowerCase() in FACILITY_COMPANY) {
    return FACILITY_COMPANY[buyer.toLowerCase()];
  }
  if (buyer) return properCaseName(parentCompany(buyer));
  if (location && location.toLowerCase() in FACILITY_COMPANY) {
    return FACILITY_COMPANY[location.toLowerCase()];
  }
  if (location && location.toLowerCase() in PARENT_COMPANY) {
    return PARENT_COMPANY[location.toLowerCase()];
  }
  return null;
}

/**
 * Board location names that are a facility/board label for a town,
 * shown as the town (Company – Town, Adam 2026-12-16). Only
 * mappings proven by the company/source on the live rows:
 * ADM DSM is Mid Iowa Coop's Des Moines delivery point, POET /
 * CARGILL IA FALLS are Iowa Falls, Hensall HDC is Hensall,
 * Mitchell GLG is Mitchell, Park Hill is Parkhill, ON.
 */
const LOCATION_TOWN: Record<string, string> = {
  "adm dsm": "Des Moines",
  "poet ia falls": "Iowa Falls",
  "cargill ia falls": "Iowa Falls",
  "hensall hdc": "Hensall",
  "mitchell glg": "Mitchell",
  "park hill": "Parkhill",
  "ingredion london": "London",
  "port colborne transfer": "Port Colborne",
  "muirkirk / highgate": "Highgate",
  "state center": "State Center",
  "beaman": "Beaman",
  "conrad": "Conrad",
  "liscomb": "Liscomb",
  "green mountain": "Green Mountain",
  "jewell": "Jewell",
  "shell rock soy proc": "Shell Rock",
  "shell rock soy processing": "Shell Rock",
  // Wanstead board posts "Any Wanstead Branch"; HQ/main branch is
  // Wyoming, ON (Agricharts rows for Wanstead carry Wyoming).
  "kokomo grain - t-l laf": "Lafayette",
  "kokomo grain - adm fkt": "Frankfort",
  "kokomo grain - kokomo": "Kokomo, Indiana",
  "wanstead branch": "Wyoming",
  // Farmers Win delivery-point labels that carry their town in
  // the label itself (live rows 2026-12-16). Plant-only labels
  // (Viserion, SRSP, Homeland, Valero) carry no town and are
  // dropped from Company - Town display below.
  "farmers win coop - poet shell rock": "Shell Rock",
  "farmers win coop - poet fairbank": "Fairbank",
  "farmers win coop - agp - mason city": "Mason City",
  "adm cedar rapids": "Cedar Rapids",
  "any wanstead branch": "Wyoming",
};

/**
 * Tight-row company shortening (Adam, 2026-12-27 Coop; 2026-12-28
 * LAC): "Five Star Cooperative – Klemme" wraps and pushes the
 * town/state off the card, and "London Agricultural Commodities –
 * Alliston" does the same, so Cooperative displays as Coop and
 * London Agricultural Commodities as LAC in Company – Town labels.
 * Full names stay in spacious headings (company directory).
 * Display only: buyerName() stays canonical for identity,
 * directory matching, and dedupe keys.
 */
export function shortenCoopName(name: string): string {
  return compactCompanyName(
    name
      .replace(/\bco-?operatives\b/gi, "Coops")
      .replace(/\bco-op\b/gi, "Coop")
  );
}

/**
 * State/province abbreviation for card labels (Adam, 2026-12-27:
 * show the state as much as possible). Accepts a 2-letter code or
 * the full name; anything unrecognized returns null so a junk
 * geo value never prints on a card.
 */
const STATE_PROVINCE_ABBREV: Record<string, string> = {
  alabama: "AL", alaska: "AK", arizona: "AZ", arkansas: "AR",
  california: "CA", colorado: "CO", connecticut: "CT", delaware: "DE",
  florida: "FL", georgia: "GA", hawaii: "HI", idaho: "ID",
  illinois: "IL", indiana: "IN", iowa: "IA", kansas: "KS",
  kentucky: "KY", louisiana: "LA", maine: "ME", maryland: "MD",
  massachusetts: "MA", michigan: "MI", minnesota: "MN",
  mississippi: "MS", missouri: "MO", montana: "MT", nebraska: "NE",
  nevada: "NV", "new hampshire": "NH", "new jersey": "NJ",
  "new mexico": "NM", "new york": "NY", "north carolina": "NC",
  "north dakota": "ND", ohio: "OH", oklahoma: "OK", oregon: "OR",
  pennsylvania: "PA", "rhode island": "RI", "south carolina": "SC",
  "south dakota": "SD", tennessee: "TN", texas: "TX", utah: "UT",
  vermont: "VT", virginia: "VA", washington: "WA",
  "west virginia": "WV", wisconsin: "WI", wyoming: "WY",
  "district of columbia": "DC",
  alberta: "AB", "british columbia": "BC", manitoba: "MB",
  "new brunswick": "NB", "newfoundland and labrador": "NL",
  "nova scotia": "NS", ontario: "ON", "prince edward island": "PE",
  quebec: "QC", "québec": "QC", saskatchewan: "SK",
  "northwest territories": "NT", nunavut: "NU", yukon: "YT",
};
const STATE_PROVINCE_CODES = new Set(Object.values(STATE_PROVINCE_ABBREV));

export function stateProvinceAbbrev(value?: string | null): string | null {
  const raw = (value ?? "").trim().replace(/\.$/, "");
  if (!raw) return null;
  if (/^[A-Za-z]{2}$/.test(raw)) {
    const code = raw.toUpperCase();
    return STATE_PROVINCE_CODES.has(code) ? code : null;
  }
  return STATE_PROVINCE_ABBREV[raw.toLowerCase()] ?? null;
}

/**
 * Proven state/province for LOCATION_TOWN board labels, keyed the
 * same way. Only labels whose board/company proves the place
 * (comments above): Mid Iowa / Farmers Win labels are Iowa,
 * Kokomo Grain labels Indiana, the Ontario boards Ontario. A bare
 * town name is never mapped here — Mitchell alone could be SD;
 * "Mitchell GLG" is proven Ontario. Rows with resolved geo
 * (state_province) do not need this fallback.
 */
const LOCATION_TOWN_STATE: Record<string, string> = {
  "adm dsm": "IA",
  "poet ia falls": "IA",
  "cargill ia falls": "IA",
  "hensall hdc": "ON",
  "mitchell glg": "ON",
  "park hill": "ON",
  "ingredion london": "ON",
  "port colborne transfer": "ON",
  "muirkirk / highgate": "ON",
  "state center": "IA",
  "beaman": "IA",
  "conrad": "IA",
  "liscomb": "IA",
  "green mountain": "IA",
  "jewell": "IA",
  "shell rock soy proc": "IA",
  "shell rock soy processing": "IA",
  "kokomo grain - t-l laf": "IN",
  "kokomo grain - adm fkt": "IN",
  "kokomo grain - kokomo": "IN",
  "wanstead branch": "ON",
  "farmers win coop - poet shell rock": "IA",
  "farmers win coop - poet fairbank": "IA",
  "farmers win coop - agp - mason city": "IA",
  "adm cedar rapids": "IA",
  "any wanstead branch": "ON",
};

/** "Buyer · Location" with adapter names and generic places removed. */
export function buyerLocationLabel(row: BidRow): string {
  const buyer = buyerName(row);
  let location = cleanName(row.location);
  let mappedState: string | null = null;
  // Linn Coop delivery points ADM / Ingredion are Cedar Rapids, IA
  // plants (board locations checked 2026-12-16) — show the town,
  // not the plant name. Scoped to Linn Coop: bare "ADM" elsewhere
  // is not proven Cedar Rapids.
  if (buyer === "Linn Coop" && location && /^(adm|ingredion)$/i.test(location)) {
    location = "Cedar Rapids";
    mappedState = "IA";
  } else if (location && location.toLowerCase() in LOCATION_TOWN) {
    mappedState = LOCATION_TOWN_STATE[location.toLowerCase()] ?? null;
    location = LOCATION_TOWN[location.toLowerCase()];
  }
  // Plant-only delivery labels with no town in them (Farmers Win
  // Viserion/SRSP/Homeland/Valero, live 2026-12-16) are not
  // Company - Town; show the company alone so top-bid tiles,
  // which require a town, exclude them.
  if (location && /^farmers win coop - (viserion|srsp|homeland|valero)$/i.test(location)) {
    location = null;
  }
  // All-caps board towns (ALCIVIA EVANSVILLE, Mid Iowa JEWELL)
  // display title-case; acronyms already mapped above stay.
  if (location && location === location.toUpperCase() && /[A-Z]{3,}/.test(location)) {
    location = location.toLowerCase().replace(/\b[a-z]/g, (c) => c.toUpperCase());
  }
  // All-lowercase board towns display proper-case too.
  if (location) location = properCaseName(location);
  if (!location) {
    const rawBuyer = cleanName(row.company_name) ?? cleanName(row.buyer);
    if (rawBuyer && rawBuyer.toLowerCase() in FACILITY_COMPANY) location = rawBuyer;
  }
  if (location && /^(united states|canada|usa)$/i.test(location)) location = null;
  // Facility suffixes off the town display (Adam, 2026-12-16:
  // "Windsor Crusher" -> "Windsor", ADM · Windsor). Strip when a
  // town name remains.
  if (location) {
    const town = location.replace(
      /\s+(crusher|elevator|terminal|branch|facility|plant|feed mill)$/i,
      ""
    ).trim();
    if (town) location = town;
  }
  // Location repeating the company reads as duplication (Adam,
  // 2026-12-15: "Wanstead - Wanstead branch" looks bad). Strip
  // facility suffixes and drop the location when what remains is
  // the company itself, or is contained in / contains the company
  // name (Hensall Co-operative · Hensall -> Hensall Co-operative).
  // Real distinct locations stay: ADM · Windsor Crusher,
  // Evergreen FS · Incobrasa, Great Lakes Grain · Embrun.
  if (buyer && location) {
    const norm = (s: string) =>
      s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim();
    // "Snobelen - Brantford" under Snobelen Farms is Company - Town
    // once the repeated company prefix comes off the location.
    const parts = location.split(/\s+-\s+/);
    if (parts.length > 1) {
      const head = norm(parts[0]);
      const b0 = norm(buyer);
      if (head && (b0 === head || b0.startsWith(`${head} `) || head.startsWith(`${b0} `))) {
        location = parts.slice(1).join(" - ");
      }
    }
    const stripped = norm(location).replace(
      /\s+(branch|elevator|terminal|location|facility|plant|co operative|cooperative|co op|coop)$/,
      ""
    );
    const b = norm(buyer);
    if (stripped === b || b.startsWith(`${stripped} `) || stripped.startsWith(`${b} `)) {
      location = null;
    }
  }
  // State/province on the town (Adam, 2026-12-27: as much as
  // possible). Priority: a state already in the board label
  // ("Chapin, IA", "Kokomo, Indiana" — normalized to the code),
  // then the row's resolved geo state_province, then the proven
  // state of a mapped board label. Never inferred from region or
  // currency: Eastern Canada is not automatically Ontario.
  if (location) {
    const trailing = location.match(/^(.*),\s*([A-Za-z]{2}|[A-Za-z][A-Za-z .'-]*)$/);
    const labelled = trailing ? stateProvinceAbbrev(trailing[2]) : null;
    if (trailing && labelled && trailing[1].trim()) {
      location = `${trailing[1].trim()}, ${labelled}`;
    } else {
      const state =
        stateProvinceAbbrev(row.state_province) ?? mappedState;
      if (state) location = `${location}, ${state}`;
    }
  }
  return [buyer ? shortenCoopName(buyer) : buyer, location]
    .filter(Boolean)
    .join(" · ");
}

/**
 * Currency to label a bid with (Adam, 2026-12-16: Wanstead showed
 * no currency). Source currency wins; when the source left it
 * blank, fall back to the country rule (Canada -> CAD, U.S. ->
 * USD) via the row's mapped region. Null only when neither the
 * source nor the region proves a currency — never guessed beyond
 * that rule, and amounts are never converted.
 */
export function displayCurrency(row: BidRow): string | null {
  const source = (row.currency ?? "").trim().toUpperCase();
  if (source === "CAD" || source === "USD") return source;
  const region = regionForRow(row);
  if (!region) return null;
  return region.country === "Canada" ? "CAD" : "USD";
}

/**
 * Homepage pools (Adam, 2026-12-15): don't show prices on the
 * homepage if not from an actual company. Excluded: North Gower
 * (boundary), Quebec FOB/averages, and any row with no identifiable
 * bidding company — facility/location-only names (Port of
 * Prescott, Kent FOB) and adapter-only rows. Such rows remain in
 * the price finder / regional-prices where labelled honestly.
 */
export function filterHomepageBids(rows: BidRow[]): BidRow[] {
  return rows.filter(
    (row) =>
      !isNorthGowerRow(row) &&
      !isQuebecAverageRow(row) &&
      buyerName(row) != null &&
      hasRealLocation(row)
  );
}

/**
 * Generic/no location (Adam, 2026-12-15: U.S. Midwest corn showed
 * "FS Grain" with no town — its rows carry location="United
 * States"). A best bid a farmer cannot locate is not actionable,
 * so generic-location rows are excluded from homepage best pools
 * unless a real location is in the row. They remain on the full
 * board. Facility locations (Windsor Crusher) are real places and
 * pass; only country/blank placeholders fail.
 */
export function hasRealLocation(row: BidRow): boolean {
  const location = (row.location ?? "").trim();
  if (!location) return false;
  if (/^(united states|canada|usa|u\.s\.a\.?|unknown|n\/?a|branch|elevator|terminal)$/i.test(location)) {
    return false;
  }
  // Aggregate board labels are not towns (Adam, 2026-12-21:
  // Eastern Canada wheat top-3 showed "Snobelen Farms – Northern
  // Locations"; Hensall posts "HC Locations"). Homepage top bids
  // are Company – Town only, so aggregate/non-town labels are
  // ineligible here; the companies' real town rows (Snobelen
  // Brantford/Lucknow, Hensall Seaforth) still qualify, and the
  // aggregate rows remain on the full board/API.
  if (/\blocations?\b/i.test(location)) return false;
  if (/\b(fob|aggregate|average|benchmark|regional)\b/i.test(location)) return false;
  // Commodity-qualified plant labels ("Cargill (Beans)", live
  // Western Corn Belt soybeans 2026-12-21) name no town.
  if (/\((beans|corn|soybeans?|wheat|oats?|canola|barley)\)/i.test(location)) return false;
  return true;
}

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

/**
 * Consistent "Month Year" label. Never invents a year: a bare month
 * stays a bare month. Handles "December 2026", "Dec 2026", "Dec-26",
 * "2026-12", "12/2026", and ISO dates.
 */
export function monthYearLabel(raw?: string | null): string | null {
  const value = (raw ?? "").trim();
  if (!value) return null;
  const monthYear = value.match(/^([A-Za-z]{3,9})\.?[\s-]+(\d{2,4})$/);
  if (monthYear) {
    const idx = MONTHS.findIndex((m) => m.toLowerCase().startsWith(monthYear[1].toLowerCase().slice(0, 3)));
    if (idx >= 0) {
      const year = monthYear[2].length === 2 ? `20${monthYear[2]}` : monthYear[2];
      return `${MONTHS[idx]} ${year}`;
    }
  }
  const iso = value.match(/^(\d{4})-(\d{1,2})(?:-\d{1,2})?/);
  if (iso) {
    const idx = Number(iso[2]) - 1;
    if (idx >= 0 && idx < 12) return `${MONTHS[idx]} ${iso[1]}`;
  }
  const slash = value.match(/^(\d{1,2})\/(\d{4})$/);
  if (slash) {
    const idx = Number(slash[1]) - 1;
    if (idx >= 0 && idx < 12) return `${MONTHS[idx]} ${slash[2]}`;
  }
  const bare = MONTHS.find((m) => m.toLowerCase() === value.toLowerCase() || m.slice(0, 3).toLowerCase() === value.toLowerCase());
  if (bare) return bare;
  return value;
}


/**
 * Regional top bids (Adam, 2026-12-16): ONE merged snapshot/regional
 * section — top 3 bids per commodity per region, Company – Town,
 * real company bids only (rows must already pass filterHomepageBids
 * + filterPlausibleBids). Ranked by cash within region+commodity+
 * currency; CAD/USD never converted or ranked raw. Dedupe: one row
 * per Company–Town, max 2 rows per company in a top-3, unlabelled-
 * currency duplicates dropped when a labelled row exists. A region
 * renders only with >= 2 commodities carrying bids; a commodity
 * group needs >= 2 distinct Company–Town bids so a lone row never
 * poses as a regional top-3.
 *
 * Homepage tiles are ONLY Eastern Canada and Western Corn Belt
 * (Adam, 2026-12-16 19:42 EST: "i want eastern canada and western
 * cornbelt thats it"). The other BID_REGIONS definitions stay for
 * region mapping elsewhere (/companies, regional pages) — they
 * never render as homepage Top-bids tiles.
 */
// Western Corn Belt hidden for now behind
// SHOW_WESTERN_CORN_BELT_HOMEPAGE (Adam, Dec 28 21:11 EST).
export const HOMEPAGE_TOP_BID_REGION_IDS = SHOW_WESTERN_CORN_BELT_HOMEPAGE
  ? ["eastern-canada", "western-corn-belt"]
  : ["eastern-canada"];
export type RegionalCommodityTop = {
  commodity: string;
  cropClass: CropClass;
  label: string;
  currency: string;
  count: number;
  top: BidRow[];
};
export type RegionalTopBids = { region: BidRegion; commodities: RegionalCommodityTop[] };

// Homepage tiles are corn, soybeans, wheat — top 3 each, both
// tiles the same size (Adam, 2026-12-16 20:39 EST). Oats/canola
// groups made the Eastern tile taller than Western Corn Belt.
const SNAPSHOT_COMMODITIES = ["corn", "soybean", "wheat"];

export function topBidsByRegion(rows: BidRow[], perCommodity = 3): RegionalTopBids[] {
  return BID_REGIONS.filter((region) =>
    HOMEPAGE_TOP_BID_REGION_IDS.includes(region.id)
  ).map((region) => {
    const regionRows = rows.filter((row) => regionForRow(row)?.id === region.id);
    const labelled = new Set(
      regionRows.filter((r) => (r.currency ?? "").trim() !== "").map((r) => commodityKey(r))
    );
    const groups = new Map<string, BidRow[]>();
    const seen = new Set<string>();
    for (const row of regionRows) {
      if (!isPlausibleBid(row)) continue;
      // Old crop and new crop are separate best-price groups;
      // deferred rows never enter (Adam, 2026-12-29).
      const cls = cropClass(row);
      if (cls === "deferred") continue;
      const currency = (row.currency ?? "").toUpperCase();
      if (!currency && labelled.has(commodityKey(row))) continue;
      const key = `${commodityKey(row)}|${cls}|${currency}`;
      const bidKey = `${key}|${buyerLocationLabel(row)}|${row.cash_price_bu}|${row.basis}`;
      if (seen.has(bidKey)) continue;
      seen.add(bidKey);
      const list = groups.get(key) ?? [];
      list.push(row);
      groups.set(key, list);
    }
    const commodities: RegionalCommodityTop[] = [];
    for (const [key, list] of groups) {
      const [commodity, cls, currency] = key.split("|") as [string, CropClass, string];
      if (!SNAPSHOT_COMMODITIES.includes(commodity)) continue;
      const sorted = [...list].sort((a, b) => (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0));
      const top: BidRow[] = [];
      const perCompany = new Map<string, number>();
      const seenPlace = new Set<string>();
      for (const row of sorted) {
        const place = buyerLocationLabel(row);
        // Company - Town or it does not show (Adam, 2026-12-16).
        // Dedupe on the normalized Company-Town, not the raw
        // label: live 2026-12-19 Eastern Canada soybeans showed
        // "ADM – Windsor, ON" AND "ADM – Windsor" (different
        // delivery months, same elevator) because the province
        // suffix made the labels differ. Strip a trailing
        // ", ST" province/state and punctuation for the key;
        // distinct towns (Toeterville, IA vs Dewar, IA) stay
        // distinct.
        const placeKey = place
          .toLowerCase()
          .replace(/,\s*[a-z]{2}\.?$/, "")
          .replace(/[^a-z0-9 ]/g, " ")
          .replace(/\s+/g, " ")
          .trim();
        if (!place.includes(" \u00b7 ") || seenPlace.has(placeKey)) continue;
        const company = (buyerName(row) ?? place).toLowerCase();
        if ((perCompany.get(company) ?? 0) >= 2) continue;
        seenPlace.add(placeKey);
        perCompany.set(company, (perCompany.get(company) ?? 0) + 1);
        top.push(row);
        if (top.length >= perCommodity) break;
      }
      if (top.length < 2) continue;
      const baseLabel =
        { corn: "Corn", soybean: "Soybeans", wheat: "Wheat", canola: "Canola", oat: "Oats", barley: "Barley" }[commodity] ?? commodity;
      commodities.push({
        commodity,
        cropClass: cls,
        label: cropClassLabel(cls) ? `${baseLabel} · ${cropClassLabel(cls).toLowerCase()}` : baseLabel,
        currency,
        count: list.length,
        top,
      });
    }
    // ONE group per commodity (Adam, 2026-12-16: both tiles
    // corn/soybeans/wheat x top 3, same size). A stray USD corn
    // group in Eastern Canada made that tile taller; the group
    // in the region's own currency wins, else the largest.
    const regionCurrency = region.country === "Canada" ? "CAD" : "USD";
    const cropOrder: CropClass[] = ["old_crop", "new_crop", "unknown"];
    const onePerCommodity = SNAPSHOT_COMMODITIES.flatMap((commodity) =>
      cropOrder.flatMap((cls) => {
        const groupsFor = commodities.filter(
          (g) => g.commodity === commodity && g.cropClass === cls
        );
        if (groupsFor.length === 0) return [];
        const own = groupsFor.find((g) => g.currency === regionCurrency);
        return [own ?? [...groupsFor].sort((a, b) => b.count - a.count)[0]];
      })
    );
    return { region, commodities: onePerCommodity };
  }).filter((entry) => new Set(entry.commodities.map((g) => g.commodity)).size >= 2);
}

/**
 * Basis movers (Adam, 2026-12-16): biggest 3 movers for EACH of
 * corn, soybeans, and wheat — 9 total, grouped by commodity —
 * not one mixed list (the old list showed four soybean movers
 * from one company). Within a commodity: ONE mover per company
 * (that company's largest |basis_change| row), largest
 * |basis_change| first. Company - Town on every mover: rows
 * whose label cannot name both a real company and a town are
 * excluded, as are rows with no cash/basis to show beside the
 * change. Sanity cap: a |basis_change| over $1.00/bu at one
 * board update is a source discontinuity, not a market move
 * (live 2026-12-16: Keller corn -5.00, Hensall corn -2.97,
 * Toledo corn +2.00 sat atop the basis-change pool) — excluded,
 * never rescaled. Groups render in corn/soybeans/wheat order;
 * a commodity with no qualifying movers is omitted, never
 * padded with invented rows.
 */
export const MAX_PLAUSIBLE_BASIS_CHANGE = 1.0;

export type BasisMoverGroup = {
  commodity: string;
  label: string;
  movers: BidRow[];
};

const MOVER_COMMODITIES: Array<[string, string]> = [
  ["corn", "Corn"],
  ["soybean", "Soybeans"],
  ["wheat", "Wheat"],
];

export function basisMoversByCommodity(rows: BidRow[], perCommodity = 3): BasisMoverGroup[] {
  return MOVER_COMMODITIES.map(([commodity, label]) => {
    const bestPerCompany = new Map<string, BidRow>();
    for (const row of rows) {
      if (commodityKey(row) !== commodity) continue;
      const change = row.basis_change;
      if (change == null || !Number.isFinite(change) || change === 0) continue;
      if (Math.abs(change) > MAX_PLAUSIBLE_BASIS_CHANGE) continue;
      if (!isPlausibleBid(row) || row.basis == null || !Number.isFinite(row.basis)) continue;
      const company = buyerName(row);
      if (!company) continue;
      // Company - Town or it does not show (Adam, 2026-12-16).
      if (!buyerLocationLabel(row).includes(" \u00b7 ")) continue;
      // "Northern Locations" is a board grouping, not a town.
      if (/\blocations\b/i.test(row.location ?? "")) continue;
      const key = company.toLowerCase();
      const cur = bestPerCompany.get(key);
      if (!cur || Math.abs(change) > Math.abs(cur.basis_change ?? 0)) {
        bestPerCompany.set(key, row);
      }
    }
    const movers = [...bestPerCompany.values()]
      .sort((a, b) => {
        const bySize = Math.abs(b.basis_change ?? 0) - Math.abs(a.basis_change ?? 0);
        if (bySize !== 0) return bySize;
        // Ties: gains before drops, then Company - Town A-Z, so the
        // order is stable between renders of the same board.
        const bySign = (b.basis_change ?? 0) - (a.basis_change ?? 0);
        if (bySign !== 0) return bySign;
        return buyerLocationLabel(a).localeCompare(buyerLocationLabel(b));
      })
      .slice(0, perCommodity);
    return { commodity, label, movers };
  }).filter((group) => group.movers.length > 0);
}
