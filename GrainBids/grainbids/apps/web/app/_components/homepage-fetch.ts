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

/**
 * Static snapshot (2026-12-23 egress fix): after each ingestion the
 * API publishes the exact homepage pools as JSON to Cloudflare R2;
 * the homepage reads that CDN copy first and only falls back to the
 * API batch when the snapshot is missing, invalid, or stale. Rows
 * keep captured_at, so capture-date labelling is unchanged and a
 * stale snapshot is never silently served as live: past the limit
 * below it is ignored and the API (last-good labelled) answers.
 */
export const SNAPSHOT_MAX_AGE_MS = 26 * 60 * 60 * 1000;

export type HomepageSnapshot = {
  pools: Record<string, unknown[]>;
  generatedAt: string;
  capturedAtMax: string | null;
};

export function parseHomepageSnapshot(
  payload: unknown,
  now: Date = new Date()
): HomepageSnapshot | null {
  if (!payload || typeof payload !== "object") return null;
  const env = payload as Record<string, unknown>;
  if (env.schema_version !== 1 || env.kind !== "homepage") return null;
  const generatedAt = typeof env.generated_at === "string" ? env.generated_at : "";
  const generatedMs = Date.parse(generatedAt);
  if (!generatedAt || Number.isNaN(generatedMs)) return null;
  if (now.getTime() - generatedMs > SNAPSHOT_MAX_AGE_MS) return null;
  if (generatedMs - now.getTime() > 60 * 60 * 1000) return null; // clock skew guard
  const pools = env.pools;
  if (!pools || typeof pools !== "object") return null;
  const record = pools as Record<string, unknown>;
  for (const spec of buildHomepagePreviewRequests()) {
    if (!Array.isArray(record[spec.key])) return null;
  }
  for (const key of ["na:Corn", "na:Soybeans", "na:Wheat"]) {
    if ((record[key] as unknown[]).length === 0) return null;
  }
  return {
    pools: record as Record<string, unknown[]>,
    generatedAt,
    capturedAtMax:
      typeof env.captured_at_max === "string" ? env.captured_at_max : null,
  };
}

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
