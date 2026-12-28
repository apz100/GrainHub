import {
  buyerLocationLabel,
  buyerName,
  filterPlausibleBids,
  isQuebecAverageRow,
  monthYearLabel,
  type BidRow,
} from "./bid-regions";

export type BasisApiRow = BidRow & {
  location_id?: string | null;
  rank?: number | null;
  source?: string | null;
  quote_date?: string | null;
  basis_change?: number | null;
  missing_reason?: string | null;
  price_kind?: string | null;
  source_status?: { status?: string | null; note?: string | null } | null;
};

export type HistoryApiPoint = BidRow & {
  location_id?: string | null;
  date?: string | null;
  quote_date?: string | null;
  captured_at?: string | null;
  cash_price_mt?: number | null;
  price_kind?: string | null;
};

export type SeasonalApiPoint = {
  week?: number | null;
  month?: number | null;
  average_cash_price_bu?: number | null;
  years?: number[] | null;
  observations?: number | null;
  currency?: string | null;
};

export type BasisBoardRow = BasisApiRow & {
  label: string;
  company: string;
  townLabel: string;
  currencyLabel: "CAD" | "USD";
  deliveryGroup: string;
  futuresGroup: string | null;
};

export type ChartSeries = {
  name: string;
  color: string;
  points: { x: number; y: number; label: string }[];
};

export const SERIES_COLORS = [
  "#256b3a",
  "#b45309",
  "#1d4ed8",
  "#be185d",
  "#6d28d9",
  "#0f766e",
];

function asBidRow(row: BasisApiRow | HistoryApiPoint): BidRow {
  return {
    ...row,
    // The resolved town is the display town; the raw board location
    // remains the fallback inside buyerLocationLabel's mappings.
    location: row.town ?? row.city ?? row.location,
    source_name: row.source_name ?? ("source" in row ? row.source : null),
  };
}

export function companyTownLabel(row: BasisApiRow | HistoryApiPoint): string | null {
  const label = buyerLocationLabel(asBidRow(row));
  if (label.includes(" · ")) return label.replace(" · ", " – ");
  // A resolved town from the location record is proven even when it
  // repeats the company name (Hensall Co-operative – Hensall), which
  // buyerLocationLabel intentionally collapses for homepage tiles.
  const company = buyerName(asBidRow(row));
  const town = (row.town ?? row.city ?? "").trim();
  if (company && town && !/^(united states|canada|usa)$/i.test(town)) {
    return `${company} – ${town}`;
  }
  return null;
}

function currencyLabel(row: BasisApiRow | HistoryApiPoint): "CAD" | "USD" | null {
  const currency = (row.currency ?? "").trim().toUpperCase();
  return currency === "CAD" || currency === "USD" ? currency : null;
}

/**
 * Public basis board eligibility: a real standing company bid with a
 * Company – Town label, known currency, plausible cash/basis, and no
 * regional-average rows. CAD and USD are grouped by callers and never
 * ranked or averaged together.
 */
export function eligibleBasisRows(rows: BasisApiRow[]): BasisBoardRow[] {
  const plausible = filterPlausibleBids(rows as BidRow[], rows as BidRow[]) as BasisApiRow[];
  const eligible: BasisBoardRow[] = [];
  for (const row of plausible) {
    if ((row.price_kind ?? "cash_bid") !== "cash_bid") continue;
    if (row.basis == null || !Number.isFinite(row.basis)) continue;
    const currency = currencyLabel(row);
    const label = companyTownLabel(row);
    const company = buyerName(asBidRow(row));
    if (!currency || !label || !company || isQuebecAverageRow(asBidRow(row))) continue;
    eligible.push({
      ...row,
      label,
      company,
      townLabel: label.split(" – ").slice(1).join(" – "),
      currencyLabel: currency,
      deliveryGroup:
        monthYearLabel(row.delivery_label ?? row.delivery_month) ?? "Delivery month on board",
      futuresGroup: monthYearLabel(row.futures_month),
    });
  }
  return eligible.sort(
    (a, b) =>
      a.currencyLabel.localeCompare(b.currencyLabel) ||
      (b.basis ?? 0) - (a.basis ?? 0) ||
      a.label.localeCompare(b.label),
  );
}

export function median(values: number[]): number | null {
  const sorted = values.filter(Number.isFinite).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

export type BasisCurrencyGroup = {
  currency: "CAD" | "USD";
  rows: BasisBoardRow[];
  medianBasis: number | null;
  strongest: BasisBoardRow | null;
  weakest: BasisBoardRow | null;
  companies: number;
  towns: number;
  latestQuote: string | null;
};

export function groupBasisByCurrency(rows: BasisBoardRow[]): BasisCurrencyGroup[] {
  return (["CAD", "USD"] as const)
    .map((currency) => {
      const group = rows
        .filter((row) => row.currencyLabel === currency)
        .sort((a, b) => (b.basis ?? 0) - (a.basis ?? 0) || a.label.localeCompare(b.label));
      const dates = group.map((row) => row.quote_date).filter(Boolean) as string[];
      return {
        currency,
        rows: group,
        medianBasis: median(group.map((row) => row.basis as number)),
        strongest: group[0] ?? null,
        weakest: group[group.length - 1] ?? null,
        companies: new Set(group.map((row) => row.company)).size,
        towns: new Set(group.map((row) => row.label)).size,
        latestQuote: dates.length ? dates.sort().at(-1) ?? null : null,
      };
    })
    .filter((group) => group.rows.length > 0);
}

export function filterBasisRows(
  rows: BasisBoardRow[],
  opts: { query: string; delivery: string; sort: "basis" | "cash" | "company" },
): BasisBoardRow[] {
  const query = opts.query.trim().toLowerCase();
  const kept = rows.filter((row) => {
    if (opts.delivery && row.deliveryGroup !== opts.delivery) return false;
    if (!query) return true;
    return [row.label, row.company, row.townLabel, row.state_province, row.source]
      .filter(Boolean)
      .join(" ")
      .toLowerCase()
      .includes(query);
  });
  return [...kept].sort((a, b) => {
    if (opts.sort === "cash") return (b.cash_price_bu ?? 0) - (a.cash_price_bu ?? 0);
    if (opts.sort === "company") return a.label.localeCompare(b.label);
    return (b.basis ?? 0) - (a.basis ?? 0) || a.label.localeCompare(b.label);
  });
}

function pointDate(point: HistoryApiPoint | BasisApiRow): string | null {
  const raw =
    ("date" in point ? point.date : null) ??
    point.quote_date ??
    ("captured_at" in point ? point.captured_at : null);
  return raw ? raw.slice(0, 10) : null;
}

/**
 * One series per Company – Town + delivery month + currency, one
 * latest point per day. Delivery months are never mixed into one
 * line — a December bid and a July bid at the same elevator are
 * different bids, and joining them invents a jump that never
 * happened. Cash and basis are separate metrics; currencies are
 * never blended. Missing days stay missing — the chart breaks the
 * line across gaps.
 */
export function historySeries(
  points: (HistoryApiPoint | BasisApiRow)[],
  metric: "cash" | "basis",
  currency: "CAD" | "USD",
  maxSeries = 6,
): { series: ChartSeries[]; hiddenCount: number } {
  const byLabel = new Map<string, Map<string, HistoryApiPoint | BasisApiRow>>();
  for (const point of points) {
    if ((point.price_kind ?? "cash_bid") !== "cash_bid") continue;
    if (currencyLabel(point) !== currency) continue;
    const companyTown = companyTownLabel(point);
    const date = pointDate(point);
    const value = metric === "cash" ? point.cash_price_bu : point.basis;
    if (!companyTown || !date || value == null || !Number.isFinite(value)) continue;
    if (metric === "cash" && (value <= 0 || value > 60)) continue;
    if (metric === "basis" && Math.abs(value) > 15) continue;
    const delivery = monthYearLabel(point.delivery_label ?? point.delivery_month);
    const label = delivery ? `${companyTown} · ${delivery}` : companyTown;
    let days = byLabel.get(label);
    if (!days) {
      days = new Map();
      byLabel.set(label, days);
    }
    const existing = days.get(date);
    const stamp = point.quote_date ?? ("captured_at" in point ? point.captured_at : "") ?? "";
    const existingStamp =
      existing?.quote_date ?? (existing && "captured_at" in existing ? existing.captured_at : "") ?? "";
    if (!existing || stamp >= existingStamp) days.set(date, point);
  }
  const ordered = [...byLabel.entries()].sort((a, b) => {
    const aLatest = [...a[1].keys()].sort().at(-1) ?? "";
    const bLatest = [...b[1].keys()].sort().at(-1) ?? "";
    return b[1].size - a[1].size || bLatest.localeCompare(aLatest) || a[0].localeCompare(b[0]);
  });
  const shown = ordered.slice(0, maxSeries);
  return {
    hiddenCount: Math.max(0, ordered.length - shown.length),
    series: shown.map(([name, days], index) => ({
      name,
      color: SERIES_COLORS[index % SERIES_COLORS.length],
      points: [...days.entries()]
        .sort((a, b) => a[0].localeCompare(b[0]))
        .map(([date, point]) => {
          const value = (metric === "cash" ? point.cash_price_bu : point.basis) as number;
          return {
            x: new Date(`${date}T12:00:00Z`).getTime(),
            y: value,
            label: `${formatDate(date)} — ${metric === "cash" ? formatMoney(value, currency) : formatBasis(value, currency)}`,
          };
        }),
    })),
  };
}

export function seasonalSeries(points: SeasonalApiPoint[], currency: "CAD" | "USD"): ChartSeries[] {
  const plotted = points
    .filter(
      (point) =>
        (!point.currency || point.currency.toUpperCase() === currency) &&
        point.week != null &&
        point.average_cash_price_bu != null &&
        Number.isFinite(point.average_cash_price_bu),
    )
    .sort((a, b) => (a.week as number) - (b.week as number));
  if (!plotted.length) return [];
  return [
    {
      name: `Seasonal average (${currency})`,
      color: SERIES_COLORS[0],
      points: plotted.map((point) => ({
        x: point.week as number,
        y: point.average_cash_price_bu as number,
        label: `Week ${point.week} — ${formatMoney(point.average_cash_price_bu as number, currency)}`,
      })),
    },
  ];
}

export function formatMoney(value: number | null | undefined, currency?: string | null): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return `$${value.toFixed(2)}/bu${currency ? ` ${currency}` : ""}`;
}

export function formatBasis(value: number | null | undefined, currency?: string | null): string {
  if (value == null || !Number.isFinite(value)) return "—";
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return `${sign}$${Math.abs(value).toFixed(2)}/bu${currency ? ` ${currency}` : ""}`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(`${value.slice(0, 10)}T12:00:00Z`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-CA", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}
