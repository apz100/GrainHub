import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

const headers = buildApiHeaders();

type RegionalRow = {
  region?: string | null;
  commodity_name?: string | null;
  price_kind?: string | null;
  price?: number | null;
  unit?: string | null;
  cash_price_bu?: number | null;
  cash_price_mt?: number | null;
  basis?: number | null;
  delivery_label?: string | null;
  currency?: string | null;
  currency_unknown?: boolean | null;
  quote_date?: string | null;
  captured_at?: string | null;
  source?: string | null;
};

type RegionalGroup = {
  region?: string | null;
  currency?: string | null;
  currency_unknown?: boolean | null;
  row_count?: number | null;
  rows?: RegionalRow[] | null;
};

type RegionalPayload = {
  row_count?: number | null;
  groups?: RegionalGroup[] | null;
};

async function fetchRegionalPrices(
  commodity?: string,
  region?: string
): Promise<{ payload: RegionalPayload; failed: boolean }> {
  try {
    // Public page: no login required. Headers only carry org/role env vars when set.
    const params = new URLSearchParams({ limit: "100" });
    if (commodity) params.set("commodity", commodity);
    if (region) params.set("region", region);
    const res = await fetchResilient(`${API_BASE}/api/regional-prices?${params}`, {
      cache: "no-store",
      headers,
    });
    if (!res.ok) return { payload: {}, failed: true };
    return { payload: (await res.json()) as RegionalPayload, failed: false };
  } catch {
    return { payload: {}, failed: true };
  }
}

function formatPrice(row: RegionalRow): string {
  if (row.price == null || Number.isNaN(row.price)) return "-";
  const unit = row.unit === "mt" ? "$/MT" : "$/bu";
  return `${row.price.toFixed(2)} ${unit}`;
}

function formatNumber(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "-";
  return value.toFixed(2);
}

function kindLabel(kind: string | null | undefined): string {
  if (kind === "trade") return "Trade";
  return "Regional avg";
}

export default async function RegionalPricesPage({
  searchParams,
}: {
  searchParams?: { commodity?: string; region?: string };
}) {
  const params = searchParams ?? {};
  const { payload, failed } = await fetchRegionalPrices(params.commodity, params.region);
  const groups = payload.groups ?? [];
  const rowCount = payload.row_count ?? groups.reduce((n, g) => n + (g.rows?.length ?? 0), 0);
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Regional Prices</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Regional Prices — Free
      </h1>
      <p className="mt-2 text-sm text-black/65">
        Published regional averages (USDA AMS state reports, PDQ, GrainWiz) and completed
        trades (Johnston&apos;s Daily Trades) — free for everyone, no account, no login.
        These are prices for a region, or prices something actually sold for. They are
        not standing cash bids at an elevator, which is why they live here instead of
        on Best Bids. Prices are shown in their stored currency, grouped by region.
      </p>

      {failed ? (
        <section className="mt-8 rounded-lg border border-amber-300 bg-amber-50 p-5">
          <h2 className="text-lg font-semibold text-amber-900">Could not load regional prices</h2>
          <p className="mt-2 text-sm text-amber-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no prices”: the data could not be
            checked at all.
          </p>
          <Link href="/regional-prices" className="mt-4 inline-flex rounded-md border border-amber-400 bg-white px-3 py-2 text-sm font-medium text-amber-900 hover:border-amber-500">
            Retry
          </Link>
        </section>
      ) : rowCount === 0 ? (
        <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No regional prices yet</h2>
          <p className="mt-2 text-sm text-black/55">
            No regional averages or trades are stored yet. They appear here once a
            regional source has been polled — no prices are shown until a real source
            provides them.
          </p>
          <Link href="/best-bids" className="mt-4 inline-flex rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40">
            View best bids instead
          </Link>
        </section>
      ) : (
        groups.map((group) => {
          const rows = group.rows ?? [];
          if (rows.length === 0) return null;
          return (
            <section
              key={`${group.region ?? "unknown"}-${group.currency ?? "unknown"}`}
              className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur"
            >
              <h2 className="text-lg font-semibold">
                {group.region ?? "Unknown region"}
                <span className="ml-2 rounded-full border border-black/15 px-2 py-0.5 text-xs font-medium text-black/60">
                  {group.currency ?? "currency unknown"}
                </span>
              </h2>
              <div className="mt-4 overflow-x-auto">
                <table className="min-w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-black/10 text-xs uppercase tracking-wide text-black/50">
                      <th className="px-2 py-2">Commodity</th>
                      <th className="px-2 py-2">Kind</th>
                      <th className="px-2 py-2 text-right">Price</th>
                      <th className="px-2 py-2 text-right">Basis</th>
                      <th className="px-2 py-2">Delivery</th>
                      <th className="px-2 py-2">As of</th>
                      <th className="px-2 py-2">Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row, idx) => (
                      <tr
                        key={`${row.commodity_name}-${row.delivery_label}-${row.price_kind}-${idx}`}
                        className="border-b border-black/5"
                      >
                        <td className="px-2 py-2">{row.commodity_name ?? "-"}</td>
                        <td className="px-2 py-2">{kindLabel(row.price_kind)}</td>
                        <td className="px-2 py-2 text-right font-semibold">{formatPrice(row)}</td>
                        <td className="px-2 py-2 text-right">{formatNumber(row.basis)}</td>
                        <td className="px-2 py-2">{row.delivery_label ?? "-"}</td>
                        <td className="px-2 py-2">{row.quote_date ?? row.captured_at ?? "-"}</td>
                        <td className="px-2 py-2">{row.source ?? "-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          );
        })
      )}
    </main>
  );
}
