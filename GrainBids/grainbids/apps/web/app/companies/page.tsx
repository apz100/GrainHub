import {
  buyerName,
  filterHomepageBids,
  filterPlausibleBids,
  type BidRow,
} from "../_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import CompaniesClient from "./companies-client";
import { aggregateCompanies } from "./companies-directory";

export const metadata = {
  title: "Grain buyers we track — GrainBids",
  description:
    "Real bidding companies whose public cash bids GrainBids captures across Canada and the U.S. Search by company or town, filter by country, region, and grain.",
};

/**
 * Companies (/companies) — interactive buyer directory.
 *
 * Data: fresh preview pools per commodity in CAD and USD (never
 * ranked raw against each other), filtered to real company bids
 * with a real location (filterHomepageBids: no averages, no
 * facility-only names, no North Gower featuring) and plausible
 * cash. Companies are aggregated server-side; search/filter/sort
 * run client-side over that summary. Counts are labelled "on
 * today's board" — the preview pool, not a company's full network.
 */

const headers = buildApiHeaders();
const COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola", "Barley"];

async function fetchRows(params: string): Promise<BidRow[] | null> {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/normalized-prices/preview?${params}&sort=cash_bu_desc&limit=200`,
      { cache: "no-store", headers }
    );
    if (!res.ok) return null;
    const payload = (await res.json()) as Record<string, unknown> | unknown[];
    const rows = Array.isArray(payload)
      ? payload
      : Array.isArray(payload.rows)
        ? payload.rows
        : [];
    return rows as BidRow[];
  } catch {
    return null;
  }
}

export default async function CompaniesPage({
  searchParams,
}: {
  searchParams: Promise<{ q?: string | string[] }>;
}) {
  const { q } = await searchParams;
  const initialQuery = (Array.isArray(q) ? q[0] : q)?.slice(0, 120) ?? "";
  const pools = await Promise.all([
    ...COMMODITIES.map((c) => fetchRows(`commodity=${encodeURIComponent(c)}&currency=CAD`)),
    ...COMMODITIES.map((c) => fetchRows(`commodity=${encodeURIComponent(c)}&currency=USD`)),
  ]);
  const pool = pools.flatMap((r) => r ?? []);
  const rows = filterHomepageBids(filterPlausibleBids(pool, pool));
  const companies = aggregateCompanies(rows);

  // Major grain buyers wall (moved off the homepage, Adam
  // 2026-12-16 20:40 EST): exactly 12 tiles, alphabetical,
  // mixed — no country categorization. Fresh prices only: a
  // pick with no fresh rows is replaced by the next biggest
  // fresh company so the wall always displays 12.
  const buyersOnBoard = [...new Set(
    rows.map((row) => buyerName(row)).filter(Boolean)
  )] as string[];
  const WALL_BUYERS = [
    "ADM", "Andersons", "CGB", "DG Global", "Great Lakes Grain",
    "Greenfield", "Hensall", "Parrish & Heimbecker", "Scoular",
    "Skyland Grain", "Smithfield Grain", "Snobelen",
  ];
  const WALL_SUBSTITUTES = [
    "Agtegra", "Nexus", "Heritage Cooperative", "Evergreen FS",
    "Kokomo Grain", "Luckey Farmers", "Wheaton Grain", "Wanstead",
    "Ingredion", "Collwest Grain",
  ];
  const WALL_ALIASES: Record<string, string[]> = {
    "Parrish & Heimbecker": ["parrish", "heimbecker", "p&h"],
    Hensall: ["hensall"],
    Andersons: ["andersons", "thompsons"],
    Snobelen: ["snobelen"],
    Greenfield: ["greenfield"],
  };
  const onBoard = (name: string) => {
    const needles = WALL_ALIASES[name] ?? [name.toLowerCase()];
    return buyersOnBoard.some((b) => needles.some((n) => b.toLowerCase().includes(n)));
  };
  const majorBuyers = [
    ...WALL_BUYERS.filter(onBoard),
    ...WALL_SUBSTITUTES.filter(onBoard),
  ].slice(0, 12).sort((a, b) => a.localeCompare(b));

  return (
    <CompaniesClient
      initialQuery={initialQuery}
      companies={companies}
      majorBuyers={majorBuyers}
      failed={pools.every((r) => r === null)}
    />
  );
}
