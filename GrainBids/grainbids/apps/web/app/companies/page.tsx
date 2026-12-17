import Link from "next/link";

import {
  buyerName,
  filterHomepageBids,
  filterPlausibleBids,
  regionForRow,
  type BidRow,
} from "../_components/bid-regions";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

export const metadata = {
  title: "Grain buyers we track — GrainBids",
  description:
    "Real bidding companies whose public cash bids GrainBids captures across Canada and the U.S.",
};

const headers = buildApiHeaders();
const COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola"];

async function fetchRows(params: string): Promise<BidRow[]> {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/normalized-prices/preview?${params}&sort=cash_bu_desc&limit=200`,
      { cache: "no-store", headers }
    );
    if (!res.ok) return [];
    const payload = (await res.json()) as Record<string, unknown> | unknown[];
    const rows = Array.isArray(payload)
      ? payload
      : Array.isArray(payload.rows)
        ? payload.rows
        : [];
    return rows as BidRow[];
  } catch {
    return [];
  }
}

export default async function CompaniesPage() {
  const [cad, usd] = await Promise.all([
    Promise.all(COMMODITIES.map((c) => fetchRows(`commodity=${encodeURIComponent(c)}&currency=CAD`))),
    Promise.all(COMMODITIES.map((c) => fetchRows(`commodity=${encodeURIComponent(c)}&currency=USD`))),
  ]);
  const pool = [...cad.flat(), ...usd.flat()];
  const rows = filterHomepageBids(filterPlausibleBids(pool, pool));

  const byCountry = new Map<string, Map<string, Set<string>>>();
  for (const row of rows) {
    const company = buyerName(row);
    if (!company) continue;
    const country = regionForRow(row)?.country ?? ((row.currency ?? "").toUpperCase() === "USD" ? "United States" : "Canada");
    const companies = byCountry.get(country) ?? new Map<string, Set<string>>();
    const locations = companies.get(company) ?? new Set<string>();
    if (row.location) locations.add(row.location);
    companies.set(company, locations);
    byCountry.set(country, companies);
  }
  const total = [...byCountry.values()].reduce((n, m) => n + m.size, 0);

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
    <main className="mx-auto w-full max-w-7xl px-4 py-10 sm:px-6">
      <p className="gb-eyebrow">Coverage</p>
      <h1 className="mt-2 font-serif text-3xl tracking-tight sm:text-5xl">
        Grain buyers we track
      </h1>
      <p className="mt-3 max-w-2xl text-sm leading-6 text-ink/65">
        {total > 0
          ? `${total} bidding companies on today's board, from fresh public bids. Parent companies only — branches and facilities are listed under their company, and regional averages never appear here.`
          : "Company list appears once real bids respond — nothing is shown until then."}
      </p>
      {majorBuyers.length > 0 ? (
        <section aria-label="Major grain buyers on today's board" className="mt-10 text-center">
          <h2 className="font-serif text-2xl tracking-tight sm:text-4xl">
            Major grain buyers, one simple search
          </h2>
          <p className="mx-auto mt-2 max-w-2xl text-sm leading-6 text-ink/65">
            Bids from {buyersOnBoard.length} companies on today&apos;s board — well-known
            grain companies, regional cooperatives, and local elevators across Canada
            and the U.S., compared without checking buyer websites one by one.
          </p>
          <ul aria-label="Grain buyers" className="mx-auto mt-6 grid max-w-5xl grid-cols-2 gap-px overflow-hidden rounded-2xl border border-field-900/10 bg-field-900/10 shadow-sm sm:grid-cols-3 lg:grid-cols-6">
            {majorBuyers.map((name) => (
              <li
                key={name}
                className="flex min-h-[4.25rem] items-center justify-center bg-white px-4 py-3 text-center font-sans text-[0.95rem] font-semibold leading-snug tracking-tight text-field-900"
              >
                {name}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-ink/50">
            Parent companies from fresh public bids captured today — the board changes as boards update.
          </p>
        </section>
      ) : null}
      {["Canada", "United States"].map((country) => {
        const companies = byCountry.get(country);
        if (!companies || companies.size === 0) return null;
        const names = [...companies.keys()].sort((a, b) => a.localeCompare(b));
        return (
          <section key={country} aria-label={`${country} grain buyers`} className="mt-10">
            <h2 className="font-serif text-2xl tracking-tight">{country}</h2>
            <p className="mt-1 text-xs text-ink/55">{names.length} companies</p>
            <ul className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
              {names.map((name) => {
                const locations = companies.get(name)?.size ?? 0;
                return (
                  <li key={name} className="flex min-h-[6rem] flex-col items-center justify-center rounded-xl bg-white p-4 text-center shadow-sm">
                    <p className="font-sans text-lg font-bold tracking-tight text-field-900">{name}</p>
                    {locations > 0 ? (
                      <p className="mt-1 text-xs text-ink/55">
                        {locations} location{locations === 1 ? "" : "s"} on today&apos;s board
                      </p>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
      <p className="mt-10 text-sm">
        <Link href="/best-bids" className="font-semibold text-field-700 underline-offset-4 hover:underline">
          Compare their bids →
        </Link>
      </p>
    </main>
  );
}
