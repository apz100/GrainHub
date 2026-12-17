import type { BidRow } from "../_components/bid-regions";

export type TodayBidRow = BidRow & {
  cash_price_mt?: number | null;
  quote_date?: string | null;
  source?: string | null;
};

export type TodayBasisRow = {
  rank?: number | null;
  commodity_name?: string | null;
  location?: string | null;
  delivery_label?: string | null;
  futures_month?: string | null;
  basis?: number | null;
  cash_price_bu?: number | null;
  currency?: string | null;
  quote_date?: string | null;
  source?: string | null;
  source_name?: string | null;
};

export type SettlementRow = {
  commodity: string;
  exchange: string | null;
  contract: string;
  settle: number;
  unit: string | null;
};

export type SettlementFeed = {
  feedStatus: string | null;
  asOf: string | null;
  rows: SettlementRow[];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function textOrNull(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/**
 * `/api/best-bids` returns commodity/delivery/currency groups, not a
 * flat bid list. Flatten those groups (and tolerate the older flat
 * shapes) without inventing any field the API did not return.
 */
export function flattenBestBidGroups(payload: unknown): TodayBidRow[] {
  if (Array.isArray(payload)) return payload as TodayBidRow[];
  if (!isRecord(payload)) return [];

  if (Array.isArray(payload.groups)) {
    const rows: TodayBidRow[] = [];
    for (const group of payload.groups) {
      if (!isRecord(group) || !Array.isArray(group.bids)) continue;
      for (const bid of group.bids) {
        if (!isRecord(bid)) continue;
        rows.push({
          ...(bid as TodayBidRow),
          commodity_name:
            textOrNull(bid.commodity_name) ?? textOrNull(group.commodity),
          delivery_month:
            textOrNull(bid.delivery_month) ?? textOrNull(group.delivery_month),
          currency: textOrNull(bid.currency) ?? textOrNull(group.currency),
        });
      }
    }
    return rows;
  }

  for (const key of ["bids", "rows", "best_bids", "items"]) {
    if (Array.isArray(payload[key])) return payload[key] as TodayBidRow[];
  }
  return [];
}

const COMMODITY_ORDER = ["corn", "soybean", "wheat", "oat", "canola", "barley"];
const CURRENCY_ORDER: Record<string, number> = { CAD: 0, USD: 1 };

function commodityRank(row: TodayBidRow): number {
  const name = (row.commodity_name ?? row.commodity ?? "").toLowerCase();
  const index = COMMODITY_ORDER.findIndex((key) => name.includes(key));
  return index === -1 ? COMMODITY_ORDER.length : index;
}

function commodityGroupKey(row: TodayBidRow): string {
  const name = (row.commodity_name ?? row.commodity ?? "").toLowerCase();
  const known = COMMODITY_ORDER.find((key) => name.includes(key));
  return known ?? (name.trim() || "other");
}

/**
 * One representative top cash bid per commodity + currency. Cash
 * prices are never ranked across currencies, and the delivery month
 * stays on the row so different delivery windows are not hidden.
 */
export function topBidPerCommodityCurrency(
  rows: TodayBidRow[],
  limit = 8
): TodayBidRow[] {
  const best = new Map<string, TodayBidRow>();
  for (const row of rows) {
    if (row.cash_price_bu == null || !Number.isFinite(row.cash_price_bu)) continue;
    const currency = (row.currency ?? "").trim().toUpperCase();
    const key = `${commodityGroupKey(row)}|${currency}`;
    const current = best.get(key);
    if (!current || row.cash_price_bu > (current.cash_price_bu ?? -Infinity)) {
      best.set(key, row);
    }
  }
  return [...best.values()]
    .sort((a, b) => {
      const commodity = commodityRank(a) - commodityRank(b);
      if (commodity !== 0) return commodity;
      const currencyA = (a.currency ?? "").trim().toUpperCase();
      const currencyB = (b.currency ?? "").trim().toUpperCase();
      return (
        (CURRENCY_ORDER[currencyA] ?? 2) - (CURRENCY_ORDER[currencyB] ?? 2) ||
        currencyA.localeCompare(currencyB)
      );
    })
    .slice(0, limit);
}

/**
 * CME-safe display gate for Today: only the USDA AMS end-of-day
 * settlement feed may render futures numbers. Scraped/delayed quotes,
 * unknown feed states, intraday price fields, and change fields are
 * all dropped here, before the page receives rows to render.
 */
export function settlementFeedFromPayload(
  payload: unknown,
  perCommodity = 3
): SettlementFeed {
  if (!isRecord(payload)) return { feedStatus: null, asOf: null, rows: [] };
  const feedStatus = textOrNull(payload.feed_status);
  const asOf = textOrNull(payload.as_of);
  if (feedStatus !== "ams_eod") return { feedStatus, asOf, rows: [] };

  const strips = Array.isArray(payload.commodities)
    ? payload.commodities
    : Array.isArray(payload.strips)
      ? payload.strips
      : [];
  const rows: SettlementRow[] = [];
  for (const strip of strips) {
    if (!isRecord(strip) || !Array.isArray(strip.contracts)) continue;
    const commodity = textOrNull(strip.commodity) ?? "Futures";
    const exchange = textOrNull(strip.exchange);
    const unit = textOrNull(strip.unit);
    let shown = 0;
    for (const contract of strip.contracts) {
      if (!isRecord(contract) || shown >= perCommodity) continue;
      const settle = numberOrNull(contract.settle) ?? numberOrNull(contract.price);
      const label =
        textOrNull(contract.contract) ??
        textOrNull(contract.contract_month) ??
        textOrNull(contract.symbol);
      if (settle == null || !label) continue;
      rows.push({ commodity, exchange, contract: label, settle, unit });
      shown += 1;
    }
  }
  return { feedStatus, asOf, rows };
}

/** Today is a public showcase: no North Gower feature, no averages. */
export function isExcludedTodayBasisRow(row: TodayBasisRow): boolean {
  const haystack = [row.location, row.source, row.source_name]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return (
    haystack.includes("north gower") ||
    haystack.includes("quebec fob") ||
    haystack.includes("province average") ||
    haystack.includes("regional average")
  );
}

export function formatCashBu(
  value: number | null | undefined,
  currency?: string | null
): string {
  if (value == null || !Number.isFinite(value)) return "-";
  const code = (currency ?? "").trim().toUpperCase();
  return code ? `$${value.toFixed(2)}/bu ${code}` : `$${value.toFixed(2)}/bu`;
}

export function formatBasis(
  value: number | null | undefined,
  currency?: string | null
): string {
  if (value == null || !Number.isFinite(value)) return "basis -";
  const code = (currency ?? "").trim().toUpperCase();
  const signed = `${value > 0 ? "+" : ""}${value.toFixed(2)}`;
  return code ? `basis ${signed} ${code}` : `basis ${signed}`;
}

/** Settlements display in dollars, never cents (Adam, 2026-12-16). */
export function formatSettlement(row: SettlementRow): string {
  if (row.unit === "cents/bushel") return `$${(row.settle / 100).toFixed(2)}/bu`;
  if (row.unit === "cents/pound") return `$${(row.settle / 100).toFixed(2)}/lb`;
  if (row.unit === "dollars/short ton") return `$${row.settle.toFixed(2)}/short ton`;
  if (row.unit === "CAD/tonne") return `$${row.settle.toFixed(2)}/t CAD`;
  return `$${row.settle.toFixed(2)}`;
}
