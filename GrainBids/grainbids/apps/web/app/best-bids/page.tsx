import { filterPlausibleBids, type BidRow } from "../_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import BestBidsClient from "./best-bids-client";

const headers = buildApiHeaders();
const COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola", "Barley"];

async function fetchCommodity(commodity: string): Promise<BidRow[] | null> {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/normalized-prices/preview?commodity=${encodeURIComponent(commodity)}&sort=cash_bu_desc&limit=200`,
      { cache: "no-store", headers }
    );
    if (!res.ok) return null;
    const payload = (await res.json()) as { rows?: BidRow[] };
    return payload.rows ?? [];
  } catch {
    return null;
  }
}

export default async function BestBidsPage() {
  const results = await Promise.all(COMMODITIES.map(fetchCommodity));
  const rows = results.flatMap((r) => r ?? []);
  return (
    <BestBidsClient
      rows={filterPlausibleBids(rows)}
      failed={results.every((r) => r === null)}
    />
  );
}
