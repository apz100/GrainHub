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
  delivery_label?: string | null;
  delivery_month?: string | null;
  futures_month?: string | null;
  futures_price?: number | null;
  captured_at?: string | null;
  currency?: string | null;
};

export type BidRegion = {
  id: string;
  label: string;
  /** Region centre, used only for approximate near-me distance. */
  centre: { lat: number; lng: number };
  /** Buyer/source board names (lowercase substrings) in this region. */
  boards: string[];
  /** Location-name substrings (lowercase) in this region. */
  places: string[];
};

export const BID_REGIONS: BidRegion[] = [
  {
    id: "ontario",
    label: "Ontario",
    centre: { lat: 43.25, lng: -80.5 },
    boards: [
      "great lakes grain",
      "hensall",
      "snobelen",
      "london agricultural",
      "north gower",
      "embrun",
      "sunderland",
      "collwest",
      "broadgrain",
      "vanden bosch",
      "ganaraska",
      "wanstead",
      "dg global",
      "greenfield",
      "ingredion",
      "port of prescott",
      "reesor",
      "rolling acres",
      "seed solutions",
      "tara farms",
      "varna",
      "winchester ag",
      "parkhill",
      "andersons",
    ],
    places: [],
  },
  {
    id: "quebec",
    label: "Quebec",
    centre: { lat: 46.8, lng: -71.2 },
    boards: [],
    places: ["quebec"],
  },
  {
    id: "us-midwest",
    label: "U.S. Midwest",
    centre: { lat: 41.9, lng: -91.5 },
    boards: [
      "alcivia",
      "fs grain",
      "evergreen fs",
      "heritage cooperative",
      "heritage_grain",
      "luckey farmers",
      "kokomo",
      "ag plus",
      "ag_plus",
      "united cooperative",
      "synergy",
      "big river",
      "cgb",
      "adm",
      "fac",
      "nexus",
      "key cooperative",
      "linn coop",
      "mid iowa",
      "pro coop",
      "five_star",
      "five star",
      "central_farmers",
      "farmers_win",
      "legacy_farmers",
      "star of the west",
      "superior ag",
      "toledo",
      "marquis energy",
      "ace ethanol",
      "elite octane",
      "al_corn",
      "allied",
    ],
    places: [],
  },
  {
    id: "us-plains",
    label: "U.S. Plains",
    centre: { lat: 43.5, lng: -98.5 },
    boards: [
      "agp",
      "arthur companies",
      "james valley",
      "dakota mill",
      "agtegra",
      "rugby",
      "forest river",
      "wheaton",
      "lake norden",
      "garden city",
      "skyland",
      "midland marketing",
      "cooperative producers",
      "aurora coop",
      "stateline",
      "farmward",
      "hull coop",
      "cameron coop",
      "midway coop",
      "ag state",
      "ag_state",
      "pro_ag",
      "west_con",
      "fcs",
      "scoular",
      "homeland",
      "thornton",
      "almota",
      "ritzville",
    ],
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
  for (const region of BID_REGIONS) {
    if (region.places.some((p) => place.includes(p))) return region;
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
 * Top bid per commodity from rows already sorted cash-descending.
 * Ties prefer a row with a known currency so the card can label it.
 */
export function topPerCommodity(rows: BidRow[], limit: number): BidRow[] {
  const best = new Map<string, BidRow>();
  for (const row of rows) {
    if (!isPlausibleBid(row)) continue;
    const name = (row.commodity_name ?? row.commodity ?? "Grain").trim().toLowerCase();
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
