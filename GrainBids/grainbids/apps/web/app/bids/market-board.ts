import {
  BID_REGIONS,
  buyerLocationLabel,
  buyerName,
  commodityKey,
  displayCurrency,
  filterHomepageBids,
  filterPlausibleBids,
  monthYearLabel,
  regionForRow,
  type BidRegion,
  type BidRow,
} from "../_components/bid-regions";

/**
 * Market board (/bids) aggregation.
 *
 * The Market page is the whole-board view: what cash grain is doing
 * across Canada and the U.S. today. It is deliberately NOT the
 * radius search (/best-bids) and NOT the account dashboard
 * (/dashboard) — /bids used to re-export the dashboard, which gave
 * the header's "Market" link no identity of its own.
 *
 * Rules inherited from the homepage (Adam, 2026-12-15/16): every
 * displayed price is a real company bid, Company – Town on every
 * row, CAD and USD labelled and never converted or ranked raw
 * against each other, no regional averages posing as bids, no
 * North Gower featuring. filterHomepageBids + filterPlausibleBids
 * enforce that; this file only aggregates what survives.
 */

export const MARKET_COMMODITIES: Array<{ key: string; label: string }> = [
  { key: "corn", label: "Corn" },
  { key: "soybean", label: "Soybeans" },
  { key: "wheat", label: "Wheat" },
  { key: "oat", label: "Oats" },
  { key: "canola", label: "Canola" },
  { key: "barley", label: "Barley" },
];

/** "Company – Town" with the dash Adam asked for (2026-12-16). */
export function marketLabel(row: BidRow): string {
  return buyerLocationLabel(row).replace(" · ", " – ");
}

function rowKey(row: BidRow): string {
  return (
    row.id ??
    [
      buyerLocationLabel(row),
      row.commodity_name ?? row.commodity ?? "",
      row.delivery_label ?? row.delivery_month ?? "",
      row.cash_price_bu ?? "",
      row.basis ?? "",
      row.currency ?? "",
    ].join("|")
  );
}

/**
 * Rows the Market board may display: real company bids with a
 * Company – Town label, plausible cash, deduped across the CAD/USD
 * and mover fetches (the same row can arrive in two pools).
 */
export function eligibleMarketRows(rows: BidRow[]): BidRow[] {
  const seen = new Set<string>();
  const out: BidRow[] = [];
  for (const row of filterHomepageBids(filterPlausibleBids(rows, rows))) {
    if (!buyerLocationLabel(row).includes(" · ")) continue;
    const key = rowKey(row);
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(row);
  }
  return out;
}

export type BoardStats = {
  companies: number;
  deliveryPoints: number;
  bids: number;
  regions: number;
  latestCapture: string | null;
};

export function boardStats(rows: BidRow[]): BoardStats {
  const companies = new Set<string>();
  const points = new Set<string>();
  const regions = new Set<string>();
  let latest: number | null = null;
  for (const row of rows) {
    const company = buyerName(row);
    if (company) companies.add(company);
    points.add(buyerLocationLabel(row));
    const region = regionForRow(row);
    if (region) regions.add(region.id);
    const captured = row.captured_at ? Date.parse(row.captured_at) : NaN;
    if (!Number.isNaN(captured) && (latest == null || captured > latest)) {
      latest = captured;
    }
  }
  return {
    companies: companies.size,
    deliveryPoints: points.size,
    bids: rows.length,
    regions: regions.size,
    latestCapture: latest == null ? null : new Date(latest).toISOString(),
  };
}

function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

export type CurrencySnapshot = {
  currency: "CAD" | "USD";
  top: BidRow;
  count: number;
  medianCash: number | null;
  medianBasis: number | null;
};

export type CommoditySnapshot = {
  key: string;
  label: string;
  cad: CurrencySnapshot | null;
  usd: CurrencySnapshot | null;
};

function currencySnapshot(
  rows: BidRow[],
  currency: "CAD" | "USD"
): CurrencySnapshot | null {
  const inCurrency = rows.filter((row) => displayCurrency(row) === currency);
  if (inCurrency.length === 0) return null;
  const top = [...inCurrency].sort(
    (a, b) => (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0)
  )[0];
  return {
    currency,
    top,
    count: inCurrency.length,
    medianCash: median(
      inCurrency.map((r) => r.cash_price_bu).filter((v): v is number => v != null)
    ),
    medianBasis: median(
      inCurrency.map((r) => r.basis).filter((v): v is number => v != null && Number.isFinite(v))
    ),
  };
}

/**
 * One snapshot per commodity, Canada (CAD) and U.S. (USD) side by
 * side — never one blended ranking, because a CAD cash price is
 * numerically higher and would bury every U.S. bid. Commodities
 * with no eligible bid in either currency are omitted, not padded.
 */
export function commoditySnapshots(rows: BidRow[]): CommoditySnapshot[] {
  return MARKET_COMMODITIES.flatMap(({ key, label }) => {
    const inCommodity = rows.filter((row) => commodityKey(row) === key);
    const cad = currencySnapshot(inCommodity, "CAD");
    const usd = currencySnapshot(inCommodity, "USD");
    if (!cad && !usd) return [];
    return [{ key, label, cad, usd }];
  });
}

export type RegionalBoard = {
  region: BidRegion;
  groups: Array<{ key: string; label: string; currency: string; top: BidRow[] }>;
};

/**
 * Top bids in EVERY region with real coverage (the homepage shows
 * only Eastern Canada + Western Corn Belt; the Market page is
 * where the rest of the map lives). Corn/soybeans/wheat top 3 in
 * the region's own currency, one row per Company – Town, max two
 * rows per company. A commodity group needs >= 2 distinct bids and
 * a region needs >= 1 group — thin coverage renders nothing rather
 * than a lone row posing as a regional board.
 */
export function regionalBoards(rows: BidRow[], perCommodity = 3): RegionalBoard[] {
  return BID_REGIONS.flatMap((region) => {
    const currency = region.country === "Canada" ? "CAD" : "USD";
    const regionRows = rows.filter(
      (row) => regionForRow(row)?.id === region.id && displayCurrency(row) === currency
    );
    const groups = MARKET_COMMODITIES.slice(0, 3).flatMap(({ key, label }) => {
      const sorted = regionRows
        .filter((row) => commodityKey(row) === key)
        .sort((a, b) => (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0));
      const top: BidRow[] = [];
      const seenPlace = new Set<string>();
      const perCompany = new Map<string, number>();
      for (const row of sorted) {
        const place = buyerLocationLabel(row);
        if (seenPlace.has(place)) continue;
        const company = buyerName(row) ?? place;
        if ((perCompany.get(company) ?? 0) >= 2) continue;
        seenPlace.add(place);
        perCompany.set(company, (perCompany.get(company) ?? 0) + 1);
        top.push(row);
        if (top.length >= perCommodity) break;
      }
      return top.length >= 2 ? [{ key, label, currency, top }] : [];
    });
    return groups.length > 0 ? [{ region, groups }] : [];
  });
}

/**
 * Sort choices for the regional board (Adam, 2026-12-28): "Area"
 * and "Company" are separate options, not nested within each
 * other. Area orders the region cards A–Z; Company flattens every
 * regional top bid into one list ordered by company A–Z (then
 * town, then grain) with no area grouping. "top" is the board's
 * existing order, unchanged.
 */
export type MarketSort = "top" | "area" | "company";

export function sortRegionalBoards(
  boards: RegionalBoard[],
  sort: MarketSort
): RegionalBoard[] {
  if (sort !== "area") return boards;
  return [...boards].sort((a, b) => a.region.label.localeCompare(b.region.label));
}

export type CompanyBoardRow = {
  row: BidRow;
  regionLabel: string;
  commodityLabel: string;
  currency: string;
};

export function companyBoardRows(boards: RegionalBoard[]): CompanyBoardRow[] {
  return boards
    .flatMap((board) =>
      board.groups.flatMap((group) =>
        group.top.map((row) => ({
          row,
          regionLabel: board.region.label,
          commodityLabel: group.label,
          currency: group.currency,
        }))
      )
    )
    .sort(
      (a, b) =>
        (buyerName(a.row) ?? marketLabel(a.row)).localeCompare(
          buyerName(b.row) ?? marketLabel(b.row)
        ) ||
        marketLabel(a.row).localeCompare(marketLabel(b.row)) ||
        a.commodityLabel.localeCompare(b.commodityLabel)
    );
}

export type DeliveryMonthBoard = {
  month: string;
  sortKey: number;
  count: number;
  tops: Array<{ key: string; label: string; row: BidRow }>;
};

const MONTH_INDEX: Record<string, number> = {
  january: 0, february: 1, march: 2, april: 3, may: 4, june: 5,
  july: 6, august: 7, september: 8, october: 9, november: 10, december: 11,
};

function monthSortKey(label: string): number {
  const match = label.match(/^([A-Za-z]+)\s+(\d{4})$/);
  if (!match) return Number.MAX_SAFE_INTEGER;
  const month = MONTH_INDEX[match[1].toLowerCase()];
  if (month == null) return Number.MAX_SAFE_INTEGER;
  return Number(match[2]) * 12 + month;
}

/**
 * The board by delivery month: how many bids are posted for each
 * month and the best corn/soybean/wheat bid in it. Best is ranked
 * within the month's dominant currency per commodity (the currency
 * with more bids), so CAD and USD are still never ranked raw.
 * Months with no parseable label are grouped last, honestly.
 */
export function deliveryMonthBoard(rows: BidRow[], limit = 6): DeliveryMonthBoard[] {
  const byMonth = new Map<string, BidRow[]>();
  for (const row of rows) {
    const month =
      monthYearLabel(row.delivery_label ?? row.delivery_month) ?? "Month on board";
    const list = byMonth.get(month) ?? [];
    list.push(row);
    byMonth.set(month, list);
  }
  return [...byMonth.entries()]
    .map(([month, monthRows]) => {
      const tops = MARKET_COMMODITIES.slice(0, 3).flatMap(({ key, label }) => {
        const inCommodity = monthRows.filter((row) => commodityKey(row) === key);
        if (inCommodity.length === 0) return [];
        const cad = inCommodity.filter((r) => displayCurrency(r) === "CAD");
        const usd = inCommodity.filter((r) => displayCurrency(r) === "USD");
        const pool = cad.length >= usd.length ? cad : usd;
        if (pool.length === 0) return [];
        const row = [...pool].sort(
          (a, b) => (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0)
        )[0];
        return [{ key, label, row }];
      });
      return { month, sortKey: monthSortKey(month), count: monthRows.length, tops };
    })
    .filter((entry) => entry.tops.length > 0)
    .sort((a, b) => a.sortKey - b.sortKey || b.count - a.count)
    .slice(0, limit);
}

export type BasisLevel = {
  region: BidRegion;
  currency: string;
  levels: Array<{ key: string; label: string; medianBasis: number; count: number }>;
};

/**
 * Basis levels by region (Adam, 2026-12-28 Markets refocus):
 * median posted basis for corn/soybeans/wheat in each region's own
 * currency, labelled as a median of real bids — never a bid itself.
 * A level needs >= 3 basis rows so one plant never poses as a region.
 */
export function basisLevels(rows: BidRow[]): BasisLevel[] {
  return BID_REGIONS.flatMap((region) => {
    const currency = region.country === "Canada" ? "CAD" : "USD";
    const regionRows = rows.filter(
      (row) =>
        regionForRow(row)?.id === region.id &&
        displayCurrency(row) === currency &&
        row.basis != null &&
        Number.isFinite(row.basis)
    );
    const levels = MARKET_COMMODITIES.slice(0, 3).flatMap(({ key, label }) => {
      const values = regionRows
        .filter((row) => commodityKey(row) === key)
        .map((row) => row.basis as number);
      const med = values.length >= 3 ? median(values) : null;
      return med == null ? [] : [{ key, label, medianBasis: med, count: values.length }];
    });
    return levels.length > 0 ? [{ region, currency, levels }] : [];
  });
}
