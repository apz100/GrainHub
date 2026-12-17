// Types + fetching for the stored daily market report pages.
//
// The report is the SAME content the daily newsletter draft
// carries, read from GET /api/market-report/daily (latest) and
// /{date} (a stored day) — structured fields, never the text blob.
// The archive comes from GET /api/market-report/daily/archive.
// Fetching follows the /regional-prices pattern: fetchResilient,
// no-store, org headers from the environment.

import { cache } from "react";

import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

const headers = buildApiHeaders();

export type FuturesItem = {
  commodity?: string | null;
  exchange?: string | null;
  symbol?: string | null;
  contract_month?: string | null;
  settle?: number | null;
  unit?: string | null;
  currency?: string | null;
  as_of?: string | null;
  priced_months?: number | null;
  furthest_month?: string | null;
};

export type FuturesSection = {
  kind?: string | null;
  title?: string | null;
  items?: FuturesItem[] | null;
  empty?: boolean | null;
  empty_reason?: string | null;
  as_of?: string | null;
  cache_state?: string | null;
  source?: string | null;
  delay_label?: string | null;
  note?: string | null;
};

export type RegionalItem = {
  region?: string | null;
  commodity_name?: string | null;
  price_kind?: string | null;
  price?: number | null;
  unit?: string | null;
  currency?: string | null;
  as_of?: string | null;
  source?: string | null;
};

export type RegionalSection = {
  kind?: string | null;
  title?: string | null;
  items?: RegionalItem[] | null;
  empty?: boolean | null;
  empty_reason?: string | null;
  note?: string | null;
};

export type TopBidRow = {
  company_name?: string | null;
  location?: string | null;
  cash_price_bu?: number | null;
  basis?: number | null;
  delivery_label?: string | null;
  futures_month?: string | null;
};

export type BestBidsSection = {
  commodity?: string | null;
  market_count?: number | null;
  top_bids?: TopBidRow[] | null;
  median_cash_price_bu?: number | null;
  cash_spread_bu?: number | null;
  average_basis?: number | null;
  data_as_of?: string | null;
};

export type BestBidsBlock = {
  sections?: BestBidsSection[] | null;
  data_as_of?: string | null;
  empty?: boolean | null;
};

export type DailyReport = {
  issue_key?: string | null;
  date?: string | null;
  subject?: string | null;
  generated_at?: string | null;
  data_as_of?: string | null;
  futures?: FuturesSection | null;
  regional?: RegionalSection | null;
  best_bids?: BestBidsBlock | null;
};

export type ArchiveEntry = {
  date?: string | null;
  issue_key?: string | null;
  subject?: string | null;
  generated_at?: string | null;
  data_as_of?: string | null;
};

export const fetchDailyReport = cache(async function fetchDailyReport(
  date?: string
): Promise<{ report: DailyReport | null; failed: boolean; notFound: boolean }> {
  try {
    const path = date
      ? `/api/market-report/daily/${encodeURIComponent(date)}`
      : "/api/market-report/daily";
    const res = await fetchResilient(`${API_BASE}${path}`, {
      cache: "no-store",
      headers,
    });
    if (res.status === 404) return { report: null, failed: false, notFound: true };
    if (!res.ok) return { report: null, failed: true, notFound: false };
    const payload = (await res.json()) as DailyReport;
    if (!payload || typeof payload !== "object") {
      return { report: null, failed: true, notFound: false };
    }
    return { report: payload, failed: false, notFound: false };
  } catch {
    return { report: null, failed: true, notFound: false };
  }
});

export const fetchArchive = cache(async function fetchArchive(
  limit = 30
): Promise<{ entries: ArchiveEntry[]; failed: boolean }> {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/market-report/daily/archive?limit=${limit}`,
      { cache: "no-store", headers }
    );
    if (!res.ok) return { entries: [], failed: true };
    const payload = (await res.json()) as { reports?: ArchiveEntry[] };
    return {
      entries: Array.isArray(payload?.reports) ? payload.reports : [],
      failed: false,
    };
  } catch {
    return { entries: [], failed: true };
  }
});
