import Link from "next/link";

import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

import RegionalPricesClient from "./regional-prices-client";
import {
  flattenGroups,
  type RegionalGroupPayload,
} from "./regional-prices-data";

export const metadata = {
  title: "Regional grain prices — GrainBids",
  description:
    "Free regional grain averages and completed trades by region, grain and delivery — USDA AMS, PDQ and GrainWiz, labelled in their own currency. Not standing cash bids.",
};

const headers = buildApiHeaders();

async function fetchRegionalPrices(): Promise<{
  groups: RegionalGroupPayload[];
  failed: boolean;
}> {
  try {
    // Public page: no login required. Headers only carry org/role
    // env vars when set. limit caps rows per region (per currency);
    // 100 is the API maximum, so one fetch carries the whole board
    // and filtering/comparison happens client-side.
    const res = await fetchResilient(`${API_BASE}/api/regional-prices?limit=100`, {
      cache: "no-store",
      headers,
    });
    if (!res.ok) return { groups: [], failed: true };
    const payload = (await res.json()) as { groups?: RegionalGroupPayload[] | null };
    return { groups: payload.groups ?? [], failed: false };
  } catch {
    return { groups: [], failed: true };
  }
}

export default async function RegionalPricesPage({
  searchParams,
}: {
  searchParams?: { commodity?: string; region?: string };
}) {
  const params = searchParams ?? {};
  const { groups, failed } = await fetchRegionalPrices();
  const rows = flattenGroups(groups);

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      {failed ? (
        <section className="rounded-card border border-brass/50 bg-wheat/15 p-6 shadow-card">
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-900">
            Regional prices · Free
          </p>
          <h1 className="mt-2 font-serif text-3xl leading-tight tracking-tight text-field-900">
            Could not load regional prices
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can
            take up to a minute). This is different from “no prices”: the data could
            not be checked at all.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/regional-prices"
              className="rounded-full border border-brass/50 bg-cream px-4 py-2 text-sm font-medium text-field-900 hover:border-brass"
            >
              Retry
            </Link>
            <Link
              href="/best-bids"
              className="rounded-full bg-field-900 px-4 py-2 text-sm font-semibold text-cream"
            >
              Search best bids instead
            </Link>
          </div>
        </section>
      ) : rows.length === 0 ? (
        <section className="rounded-card border border-field-900/10 bg-cream p-6 shadow-card">
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">
            Regional prices · Free
          </p>
          <h1 className="mt-2 font-serif text-3xl leading-tight tracking-tight">
            No regional prices yet
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-field-900/60">
            No regional averages or trades are stored yet. They appear here once a
            regional source has been polled — no prices are shown until a real source
            provides them.
          </p>
          <Link
            href="/best-bids"
            className="mt-4 inline-flex rounded-full bg-field-900 px-4 py-2 text-sm font-semibold text-cream"
          >
            View best bids instead
          </Link>
        </section>
      ) : (
        <RegionalPricesClient
          rows={rows}
          initialCommodity={params.commodity}
          initialRegion={params.region}
        />
      )}
    </main>
  );
}
