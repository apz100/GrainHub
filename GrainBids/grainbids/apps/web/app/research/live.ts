// Types + fetching for the live research datasets (slices 2 + 3).
//
// Every shape below was read from the route code and verified against
// the live production responses on 2026-12-06 — never guessed. All
// fields are optional: a page never assumes a shape the API did not
// actually return, and never invents a number. Fetching follows the
// /regional-prices + /research/daily pattern: fetchResilient,
// no-store, org headers from the environment.

import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

const headers = buildApiHeaders();

export type CacheEnvelope = {
  state?: string | null;
  fetched_at?: string | null;
};

export type FetchResult<T> = {
  payload: T | null;
  failed: boolean;
  status?: number;
};

async function fetchJson<T>(path: string): Promise<FetchResult<T>> {
  try {
    const res = await fetchResilient(`${API_BASE}${path}`, {
      cache: "no-store",
      headers,
    });
    if (!res.ok) return { payload: null, failed: true, status: res.status };
    const payload = (await res.json()) as T;
    if (!payload || typeof payload !== "object") {
      return { payload: null, failed: true, status: res.status };
    }
    return { payload, failed: false, status: res.status };
  } catch {
    return { payload: null, failed: true };
  }
}

// ---------------------------------------------------------------------------
// News — GET /api/research/news (NASS newsroom RSS, cached 6 h)
// ---------------------------------------------------------------------------

export type NewsItem = {
  title?: string | null;
  link?: string | null;
  published?: string | null;
  summary?: string | null;
  grain_related?: boolean | null;
  source?: string | null;
};

export type NewsPayload = {
  source?: string | null;
  feed_url?: string | null;
  items?: NewsItem[] | null;
  count?: number | null;
  grain_related_count?: number | null;
  cache?: CacheEnvelope | null;
};

export async function fetchNews(): Promise<FetchResult<NewsPayload>> {
  return fetchJson<NewsPayload>("/api/research/news?limit=50");
}

// ---------------------------------------------------------------------------
// Drought — GET /api/research/drought (USDM, cached 7 days)
// ---------------------------------------------------------------------------

export type DroughtRow = {
  state?: string | null;
  area?: string | null;
  fips?: string | null;
  map_date?: string | null;
  none_pct?: number | null;
  d0_pct?: number | null;
  d1_or_worse_pct?: number | null;
  d2_or_worse_pct?: number | null;
  d3_or_worse_pct?: number | null;
  d4_pct?: number | null;
  drought_pct?: number | null;
};

export type DroughtPayload = {
  map_date?: string | null;
  states?: DroughtRow[] | null;
  national?: DroughtRow | null;
  failed_states?: string[] | null;
  source?: string | null;
  note?: string | null;
  cache?: CacheEnvelope | null;
};

export async function fetchDrought(): Promise<FetchResult<DroughtPayload>> {
  return fetchJson<DroughtPayload>("/api/research/drought");
}

// ---------------------------------------------------------------------------
// Ethanol — GET /api/research/ethanol (EIA v2, cached 7 days).
// 503 until the free EIA key is configured — the page must show the
// honest "awaiting data" state, never fake numbers.
// ---------------------------------------------------------------------------

export type EthanolSeries = {
  area?: string | null;
  area_label?: string | null;
  metric?: string | null;
  value?: number | null;
  unit?: string | null;
  period?: string | null;
  previous_value?: number | null;
  previous_period?: string | null;
  change_pct?: number | null;
};

export type EthanolPayload = {
  as_of?: string | null;
  production?: EthanolSeries[] | null;
  stocks?: EthanolSeries[] | null;
  source?: string | null;
  cache?: CacheEnvelope | null;
};

export type EthanolResult = FetchResult<EthanolPayload> & {
  notConfigured: boolean;
};

export async function fetchEthanol(): Promise<EthanolResult> {
  const result = await fetchJson<EthanolPayload>("/api/research/ethanol");
  return { ...result, notConfigured: result.status === 503 };
}

// ---------------------------------------------------------------------------
// Barge — GET /api/research/barge (GTR Tables 9 + 10, cached 7 days)
// ---------------------------------------------------------------------------

export type BargeRate = {
  location_code?: string | null;
  location?: string | null;
  rate_pct_of_tariff?: number | null;
  week_ending?: string | null;
  previous_week_rate?: number | null;
  change_wow_pct?: number | null;
  year_ago_rate?: number | null;
  change_yoy_pct?: number | null;
};

export type BargeMovement = {
  commodity?: string | null;
  tons?: number | null;
  four_week_avg_tons?: number | null;
  yoy_change_pct?: number | null;
  ytd_thousand_tons?: number | null;
  week_ending?: string | null;
};

export type BargePayload = {
  week_ending?: string | null;
  rates?: BargeRate[] | null;
  movements?: BargeMovement[] | null;
  unavailable?: string[] | null;
  source?: string | null;
  cache?: CacheEnvelope | null;
};

export async function fetchBarge(): Promise<FetchResult<BargePayload>> {
  return fetchJson<BargePayload>("/api/research/barge");
}

// ---------------------------------------------------------------------------
// River levels — GET /api/research/river-levels (cached 1 h).
// A gauge carries value_ft (Mississippi, Gatun) or value_cm
// (Rhine / Danube) — never both, never invented.
// ---------------------------------------------------------------------------

export type RiverGauge = {
  gauge?: string | null;
  site_id?: string | null;
  river?: string | null;
  value_ft?: number | null;
  value_cm?: number | null;
  observed_at?: string | null;
  source?: string | null;
};

export type RiverPayload = {
  gauges?: RiverGauge[] | null;
  unavailable?: string[] | null;
  source?: string | null;
  cache?: CacheEnvelope | null;
};

export async function fetchRiverLevels(): Promise<FetchResult<RiverPayload>> {
  return fetchJson<RiverPayload>("/api/research/river-levels");
}

// ---------------------------------------------------------------------------
// Analysis — GET /api/research/analysis (templated briefing, no LLM)
// ---------------------------------------------------------------------------

export type AnalysisSection = {
  heading?: string | null;
  body?: string | null;
};

export type AnalysisPayload = {
  generated_at?: string | null;
  report_date?: string | null;
  headline?: string | null;
  sections?: AnalysisSection[] | null;
  sources_used?: Array<{ source?: string | null; cache_state?: string | null }> | null;
  unavailable?: string[] | null;
  note?: string | null;
};

export async function fetchAnalysis(): Promise<FetchResult<AnalysisPayload>> {
  return fetchJson<AnalysisPayload>("/api/research/analysis");
}

// ---------------------------------------------------------------------------
// Export sales — GET /api/research/export-sales (FAS, cached 24 h)
// ---------------------------------------------------------------------------

export type ExportSaleRow = {
  commodity?: string | null;
  type?: string | null;
  country?: string | null;
  metric?: string | null;
  value?: string | number | null;
  unit?: string | null;
  week_ending?: string | null;
  marketing_year?: string | null;
  source?: string | null;
};

export type ExportSalesPayload = {
  commodity?: string | null;
  country?: string | null;
  source?: string | null;
  rows?: ExportSaleRow[] | null;
  cache?: CacheEnvelope | null;
};

export async function fetchExportSales(
  commodity?: string,
  country?: string
): Promise<FetchResult<ExportSalesPayload>> {
  const params = new URLSearchParams();
  if (commodity) params.set("commodity", commodity);
  if (country) params.set("country", country);
  const query = params.toString();
  return fetchJson<ExportSalesPayload>(
    `/api/research/export-sales${query ? `?${query}` : ""}`
  );
}

// ---------------------------------------------------------------------------
// Export inspections — GET /api/research/export-inspections (AMS, 24 h)
// ---------------------------------------------------------------------------

export type InspectionRow = {
  commodity?: string | null;
  metric?: string | null;
  value?: string | number | null;
  section?: string | null;
  unit?: string | null;
  week_ending?: string | null;
  source?: string | null;
  port_area?: string | null;
  country?: string | null;
  region?: string | null;
  excluded_from_total?: boolean | null;
};

export type InspectionsPayload = {
  commodity?: string | null;
  source?: string | null;
  rows?: InspectionRow[] | null;
  cache?: CacheEnvelope | null;
};

export async function fetchExportInspections(
  commodity?: string
): Promise<FetchResult<InspectionsPayload>> {
  const params = new URLSearchParams();
  if (commodity) params.set("commodity", commodity);
  const query = params.toString();
  return fetchJson<InspectionsPayload>(
    `/api/research/export-inspections${query ? `?${query}` : ""}`
  );
}

// ---------------------------------------------------------------------------
// Crop progress — GET /api/research/crop-progress/latest (NASS, 24 h)
// ---------------------------------------------------------------------------

export type CropProgressRow = {
  commodity?: string | null;
  metric?: string | null;
  state?: string | null;
  unit?: string | null;
  value?: string | number | null;
  value_previous_week?: string | number | null;
  value_last_year?: string | number | null;
  value_average_5yr?: string | number | null;
  very_poor?: string | number | null;
  poor?: string | number | null;
  fair?: string | number | null;
  good?: string | number | null;
  excellent?: string | number | null;
  very_short?: string | number | null;
  short?: string | number | null;
  adequate?: string | number | null;
  surplus?: string | number | null;
  week_ending?: string | null;
  source?: string | null;
};

export type CropProgressPayload = {
  commodity?: string | null;
  state?: string | null;
  source?: string | null;
  rows?: CropProgressRow[] | null;
  cache?: CacheEnvelope | null;
};

export async function fetchCropProgressLatest(
  commodity?: string,
  state?: string
): Promise<FetchResult<CropProgressPayload>> {
  const params = new URLSearchParams();
  if (commodity) params.set("commodity", commodity);
  if (state) params.set("state", state);
  const query = params.toString();
  return fetchJson<CropProgressPayload>(
    `/api/research/crop-progress/latest${query ? `?${query}` : ""}`
  );
}

// ---------------------------------------------------------------------------
// PSD per country — GET /api/research/fas-psd/country (FAS, 24 h)
// ---------------------------------------------------------------------------

export type PsdCountryRow = {
  commodity?: string | null;
  metric?: string | null;
  value?: number | null;
  unit?: string | null;
  market_year?: string | number | null;
  month?: string | null;
  country_code?: string | null;
  country?: string | null;
  source?: string | null;
};

export type PsdCountryPayload = {
  commodity_code?: string | null;
  market_year?: number | null;
  country?: string | null;
  source?: string | null;
  rows?: PsdCountryRow[] | null;
  cache?: CacheEnvelope | null;
};

export async function fetchPsdCountry(
  commodityCode: string,
  year: string,
  country: string
): Promise<FetchResult<PsdCountryPayload>> {
  const params = new URLSearchParams({
    commodity_code: commodityCode,
    year,
    country,
  });
  return fetchJson<PsdCountryPayload>(
    `/api/research/fas-psd/country?${params.toString()}`
  );
}

// ---------------------------------------------------------------------------
// Shared formatting — never invents a number; "-" when there is none.
// ---------------------------------------------------------------------------

export function formatNumber(value: string | number | null | undefined): string {
  if (value == null || value === "") return "-";
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) return String(value);
  return num.toLocaleString("en-US");
}

export function formatPct(value: number | null | undefined, digits = 1): string {
  if (value == null || Number.isNaN(value)) return "-";
  return `${value.toFixed(digits)}%`;
}

export function formatSignedPct(value: number | null | undefined, digits = 1): string {
  if (value == null || Number.isNaN(value)) return "-";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(digits)}%`;
}

export function formatCache(cache?: CacheEnvelope | null): string | null {
  if (!cache) return null;
  const parts: string[] = [];
  if (cache.state) parts.push(`cache: ${cache.state}`);
  if (cache.fetched_at) {
    parts.push(`fetched ${new Date(cache.fetched_at).toLocaleString("en-US")}`);
  }
  return parts.length > 0 ? parts.join(" · ") : null;
}
