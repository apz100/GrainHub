/**
 * Companies directory (/companies) — aggregation + filtering.
 *
 * Input rows must already pass the display rules (real company
 * bids only, plausible cash, no regional averages, no North Gower
 * featuring — see filterHomepageBids / filterPlausibleBids in
 * bid-regions). This module only groups those rows by parent
 * company and answers the interactive filters: search text,
 * country, region, grains bid, and sort. CAD and USD best bids
 * are kept separate and never converted or ranked raw.
 */

import {
  buyerLocationLabel,
  buyerName,
  commodityKey,
  displayCurrency,
  monthYearLabel,
  regionForRow,
  type BidRow,
} from "../_components/bid-regions";

export type CompanyBestBid = {
  /** "Company – Town" (dash, Adam 2026-12-16). */
  label: string;
  town: string | null;
  commodity: string;
  commodityLabel: string;
  cash: number;
  basis: number | null;
  currency: string | null;
  delivery: string | null;
};

export type CompanySummary = {
  name: string;
  countries: string[];
  regions: { id: string; label: string }[];
  towns: string[];
  /** Canonical commodity keys (corn, soybean, …). */
  commodities: string[];
  commodityLabels: string[];
  currencies: string[];
  bidCount: number;
  locationCount: number;
  bestBids: CompanyBestBid[];
  latestCaptured: string | null;
};

export const COMMODITY_ORDER = [
  "corn",
  "soybean",
  "wheat",
  "oat",
  "canola",
  "barley",
  "sorghum",
  "rice",
];

const COMMODITY_LABELS: Record<string, string> = {
  corn: "Corn",
  soybean: "Soybeans",
  wheat: "Wheat",
  oat: "Oats",
  canola: "Canola",
  barley: "Barley",
  sorghum: "Sorghum",
  rice: "Rice",
};

export function commodityLabel(key: string, fallback?: string | null): string {
  if (COMMODITY_LABELS[key]) return COMMODITY_LABELS[key];
  const raw = (fallback ?? key).trim();
  return raw ? raw.replace(/\b[a-z]/g, (c) => c.toUpperCase()) : key;
}

function townForRow(row: BidRow): string | null {
  const label = buyerLocationLabel(row);
  const parts = label.split(" · ");
  if (parts.length > 1 && parts[1].trim()) return parts.slice(1).join(" · ").trim();
  const town = (row.town ?? "").trim();
  return town || null;
}

function rowKey(row: BidRow, company: string): string {
  if (row.id) return `id:${row.id}`;
  return [
    company,
    row.location ?? "",
    commodityKey(row),
    row.cash_price_bu ?? "",
    row.delivery_label ?? row.delivery_month ?? "",
    row.currency ?? "",
  ].join("|");
}

export function aggregateCompanies(rows: BidRow[]): CompanySummary[] {
  const byName = new Map<
    string,
    {
      countries: Set<string>;
      regions: Map<string, string>;
      towns: Set<string>;
      commodities: Map<string, string>;
      currencies: Set<string>;
      bidCount: number;
      best: Map<string, CompanyBestBid>;
      latestCaptured: string | null;
    }
  >();
  const seen = new Set<string>();

  for (const row of rows) {
    const company = buyerName(row);
    if (!company) continue;
    const key = rowKey(row, company);
    if (seen.has(key)) continue;
    seen.add(key);

    const entry =
      byName.get(company) ??
      {
        countries: new Set<string>(),
        regions: new Map<string, string>(),
        towns: new Set<string>(),
        commodities: new Map<string, string>(),
        currencies: new Set<string>(),
        bidCount: 0,
        best: new Map<string, CompanyBestBid>(),
        latestCaptured: null,
      };

    const region = regionForRow(row);
    const country =
      region?.country ??
      ((row.currency ?? "").toUpperCase() === "USD" ? "United States" : "Canada");
    entry.countries.add(country);
    if (region) entry.regions.set(region.id, region.label);

    const town = townForRow(row);
    if (town) entry.towns.add(town);

    const cKey = commodityKey(row);
    const cLabel = commodityLabel(cKey, row.commodity_name ?? row.commodity);
    if (cKey) entry.commodities.set(cKey, cLabel);

    const currency = displayCurrency(row);
    if (currency) entry.currencies.add(currency);

    entry.bidCount += 1;
    if (row.captured_at && (!entry.latestCaptured || row.captured_at > entry.latestCaptured)) {
      entry.latestCaptured = row.captured_at;
    }

    const cash = row.cash_price_bu;
    if (cash != null && Number.isFinite(cash)) {
      const bestKey = `${cKey}|${currency ?? ""}`;
      const current = entry.best.get(bestKey);
      if (!current || cash > current.cash) {
        entry.best.set(bestKey, {
          label: town ? `${company} – ${town}` : company,
          town,
          commodity: cKey,
          commodityLabel: cLabel,
          cash,
          basis: row.basis != null && Number.isFinite(row.basis) ? row.basis : null,
          currency,
          delivery: monthYearLabel(row.delivery_label ?? row.delivery_month),
        });
      }
    }

    byName.set(company, entry);
  }

  return [...byName.entries()]
    .map(([name, e]) => {
      const commodities = [...e.commodities.keys()].sort(
        (a, b) =>
          (COMMODITY_ORDER.indexOf(a) + 1 || 99) - (COMMODITY_ORDER.indexOf(b) + 1 || 99) ||
          a.localeCompare(b)
      );
      return {
        name,
        countries: [...e.countries].sort(),
        regions: [...e.regions.entries()]
          .map(([id, label]) => ({ id, label }))
          .sort((a, b) => a.label.localeCompare(b.label)),
        towns: [...e.towns].sort((a, b) => a.localeCompare(b)),
        commodities,
        commodityLabels: commodities.map((c) => e.commodities.get(c) ?? commodityLabel(c)),
        currencies: [...e.currencies].sort(),
        bidCount: e.bidCount,
        locationCount: e.towns.size,
        bestBids: [...e.best.values()].sort(
          (a, b) =>
            (COMMODITY_ORDER.indexOf(a.commodity) + 1 || 99) -
              (COMMODITY_ORDER.indexOf(b.commodity) + 1 || 99) ||
            (a.currency ?? "").localeCompare(b.currency ?? "")
        ),
        latestCaptured: e.latestCaptured,
      };
    })
    .sort((a, b) => a.name.localeCompare(b.name));
}

export type CompanySort = "name" | "locations" | "bids" | "commodities";

export type CompanyFilters = {
  query: string;
  country: string; // "" = all
  regionId: string; // "" = all
  commodities: string[]; // canonical keys; empty = all, otherwise any-match
  sort: CompanySort;
};

export function filterCompanies(
  companies: CompanySummary[],
  filters: CompanyFilters
): CompanySummary[] {
  const tokens = filters.query.toLowerCase().split(/\s+/).filter(Boolean);
  const kept = companies.filter((company) => {
    if (filters.country && !company.countries.includes(filters.country)) return false;
    if (filters.regionId && !company.regions.some((r) => r.id === filters.regionId)) return false;
    if (
      filters.commodities.length > 0 &&
      !filters.commodities.some((c) => company.commodities.includes(c))
    ) {
      return false;
    }
    if (tokens.length > 0) {
      const haystack = [
        company.name,
        ...company.towns,
        ...company.regions.map((r) => r.label),
        ...company.countries,
        ...company.commodityLabels,
      ]
        .join(" ")
        .toLowerCase();
      if (!tokens.every((t) => haystack.includes(t))) return false;
    }
    return true;
  });

  const byName = (a: CompanySummary, b: CompanySummary) => a.name.localeCompare(b.name);
  switch (filters.sort) {
    case "locations":
      return kept.sort((a, b) => b.locationCount - a.locationCount || byName(a, b));
    case "bids":
      return kept.sort((a, b) => b.bidCount - a.bidCount || byName(a, b));
    case "commodities":
      return kept.sort(
        (a, b) => b.commodities.length - a.commodities.length || byName(a, b)
      );
    default:
      return kept.sort(byName);
  }
}

export type DirectoryFacets = {
  countries: { name: string; count: number }[];
  regions: { id: string; label: string; count: number }[];
  commodities: { key: string; label: string; count: number }[];
};

/** Filter options that actually exist on today's board, with counts. */
export function directoryFacets(companies: CompanySummary[]): DirectoryFacets {
  const countryCounts = new Map<string, number>();
  const regionCounts = new Map<string, { label: string; count: number }>();
  const commodityCounts = new Map<string, { label: string; count: number }>();

  for (const company of companies) {
    for (const country of company.countries) {
      countryCounts.set(country, (countryCounts.get(country) ?? 0) + 1);
    }
    for (const region of company.regions) {
      const entry = regionCounts.get(region.id) ?? { label: region.label, count: 0 };
      entry.count += 1;
      regionCounts.set(region.id, entry);
    }
    company.commodities.forEach((key, i) => {
      const entry =
        commodityCounts.get(key) ??
        { label: company.commodityLabels[i] ?? commodityLabel(key), count: 0 };
      entry.count += 1;
      commodityCounts.set(key, entry);
    });
  }

  return {
    countries: ["Canada", "United States"]
      .filter((name) => countryCounts.has(name))
      .map((name) => ({ name, count: countryCounts.get(name) ?? 0 })),
    regions: [...regionCounts.entries()]
      .map(([id, v]) => ({ id, label: v.label, count: v.count }))
      .sort((a, b) => a.label.localeCompare(b.label)),
    commodities: [...commodityCounts.entries()]
      .map(([key, v]) => ({ key, label: v.label, count: v.count }))
      .sort(
        (a, b) =>
          (COMMODITY_ORDER.indexOf(a.key) + 1 || 99) -
          (COMMODITY_ORDER.indexOf(b.key) + 1 || 99)
      ),
  };
}
