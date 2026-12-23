import {
  LOCAL_AREAS,
  localAreaBoardLocations,
} from "./bid-regions";

/** Homepage bid pools change only when ingestion runs (twice daily). */
export const HOMEPAGE_CACHE_SECONDS = 900; // egress: bids change twice daily

export const PREVIEW_COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola"];
export const REGIONAL_USD_COMMODITIES = ["Corn", "Soybeans", "Wheat"];

/**
 * Western Corn Belt targeted boards: the USD top-200 pool cannot reach
 * WCB wheat or the 3rd WCB corn bid, so fetch the proven boards
 * directly by source_name.
 */
export const WCB_TARGETED_BOARDS: Array<[string, string]> = [
  ["Wheat", "alcivia"],
  ["Wheat", "country_visions"],
  ["Corn", "nexus cooperative"],
  ["Corn", "mid iowa coop"],
  ["Corn", "farmers_win_coop"],
  ["Soybeans", "farmers_win_coop"],
  ["Soybeans", "linn coop"],
];

export type PreviewRequestSpec = {
  key: string;
  commodity: string;
  locations?: string[];
  source_name?: string;
  currency?: string;
  sort: string;
  limit: number;
};

/**
 * Every preview pool the homepage renders, as one aggregated batch.
 * Previously these were 24 parallel HTTP requests against the single
 * free-tier API instance on every homepage load.
 */
export function buildHomepagePreviewRequests(): PreviewRequestSpec[] {
  return [
    ...PREVIEW_COMMODITIES.map((commodity) => ({
      key: `na:${commodity}`,
      commodity,
      sort: "cash_bu_desc",
      limit: 60,
    })),
    // Regional USD pool widened 60 -> 200/commodity: at 60 the
    // cash-ranked pool never surfaced Western Corn Belt boards.
    ...REGIONAL_USD_COMMODITIES.map((commodity) => ({
      key: `usd:${commodity}`,
      commodity,
      currency: "USD",
      sort: "cash_bu_desc",
      limit: 200,
    })),
    ...WCB_TARGETED_BOARDS.map(([commodity, source_name]) => ({
      key: `wcb:${commodity}:${source_name}`,
      commodity,
      source_name,
      currency: "USD",
      sort: "cash_bu_desc",
      limit: 30,
    })),
    ...LOCAL_AREAS.flatMap((area) =>
      REGIONAL_USD_COMMODITIES.map((commodity) => ({
        key: `local:${area.id}:${commodity}`,
        commodity,
        locations: localAreaBoardLocations(area),
        ...(area.currency ? { currency: area.currency } : {}),
        sort: "basis_desc",
        limit: 30,
      }))
    ),
    // Basis movers ranked by |basis_change| directly; the cash-ranked
    // pools cannot answer that.
    ...REGIONAL_USD_COMMODITIES.map((commodity) => ({
      key: `mover:${commodity}`,
      commodity,
      sort: "basis_change_desc",
      limit: 60,
    })),
  ];
}
