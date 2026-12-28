import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { fetchPsdCountry, formatCache } from "../live";

const headers = buildApiHeaders();

// USDA FAS PSD commodity codes (the PSD catalogue's own identifiers;
// corn 0440000 verified live 2026-11-20; barley/oats/sorghum/rice
// codes verified live against the catalogue 2026-12-06).
const COMMODITIES = [
  { code: "0440000", label: "Corn" },
  { code: "2222000", label: "Soybeans" },
  { code: "0410000", label: "Wheat" },
  { code: "0430000", label: "Barley" },
  { code: "0452000", label: "Oats" },
  { code: "0459200", label: "Sorghum" },
  { code: "0422110", label: "Rice" },
];

type PsdRow = {
  metric?: string;
  value?: number | null;
  unit?: string;
  market_year?: string | number;
};

async function fetchWorld(code: string, year: string) {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/research/fas-psd/world?commodity_code=${code}&year=${year}`,
      { cache: "no-store", headers },
    );
    if (res.status === 503) return { rows: [] as PsdRow[], state: "key-required" as const };
    if (!res.ok) return { rows: [] as PsdRow[], state: "failed" as const };
    const json = await res.json();
    return {
      rows: (json.rows ?? []) as PsdRow[],
      state: "ok" as const,
      cache: json.cache as { state?: string; fetched_at?: string } | undefined,
    };
  } catch {
    return { rows: [] as PsdRow[], state: "failed" as const };
  }
}

export default async function PsdWorldPage({
  searchParams,
}: {
  searchParams: Promise<{ commodity_code?: string; year?: string; country?: string }>;
}) {
  const params = await searchParams;
  const code = params.commodity_code || "0440000";
  const year = params.year || "2026";
  const country = (params.country || "").trim() || null;
  const active = COMMODITIES.find((c) => c.code === code);
  const data = await fetchWorld(code, year);
  const rows = data.rows ?? [];
  const countryData = country ? await fetchPsdCountry(code, year, country) : null;
  const countryRows = countryData?.payload?.rows ?? [];
  const countryName = countryRows[0]?.country ?? country;
  const countryCache = formatCache(countryData?.payload?.cache);

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">
        GrainBids / Research / World Supply &amp; Demand (PSD)
      </p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        World Supply &amp; Demand
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        World totals from USDA FAS Production, Supply &amp; Distribution — the same
        balance-sheet lines WASDE reports, for the world aggregate. Values are exactly
        as published; the API caches each table for 24 hours and labels its age below.
      </p>

      <nav className="mt-6 flex flex-wrap gap-2" aria-label="PSD commodity">
        {COMMODITIES.map((c) => (
          <Link
            key={c.code}
            href={`/research/psd?commodity_code=${c.code}&year=${year}`}
            className={`rounded-full border px-3 py-1 text-sm ${
              c.code === code
                ? "border-field-900 bg-field-900 text-cream"
                : "border-field-900/20 text-field-900/70 hover:border-field-900/50"
            }`}
          >
            {c.label}
          </Link>
        ))}
      </nav>

      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">
          {active ? active.label : `Commodity ${code}`} — world, {year} marketing year
        </h2>
        {data.state === "key-required" ? (
          <p className="mt-2 text-sm text-field-900/55">
            The FAS PSD key is not configured on the API yet, so no data can be fetched.
            Nothing is shown rather than placeholder numbers.
          </p>
        ) : data.state === "failed" ? (
          <p className="mt-2 text-sm text-field-900">
            Could not load PSD data — the API did not respond (it may be waking up; free
            tier first load can take up to a minute).{" "}
            <Link
              href={`/research/psd?commodity_code=${code}&year=${year}`}
              className="font-medium underline"
            >
              Retry
            </Link>
          </p>
        ) : rows.length === 0 ? (
          <p className="mt-2 text-sm text-field-900/55">
            USDA returned no world rows for this commodity and year. No numbers are
            shown until a real source provides them.
          </p>
        ) : (
          <>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-field-900/10 text-field-900/55">
                    <th className="py-2 pr-4 font-medium">Metric</th>
                    <th className="py-2 pr-4 font-medium">Value</th>
                    <th className="py-2 font-medium">Unit</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, i) => (
                    <tr key={i} className="border-b border-field-900/5">
                      <td className="py-2 pr-4">{row.metric ?? "—"}</td>
                      <td className="py-2 pr-4 tabular-nums">
                        {row.value == null ? "—" : row.value.toLocaleString("en-US")}
                      </td>
                      <td className="py-2">{row.unit ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {data.cache ? (
              <p className="mt-3 text-xs text-field-900/50">
                Source: USDA FAS PSD · cache: {data.cache.state ?? "—"}
                {data.cache.fetched_at
                  ? ` · fetched ${new Date(data.cache.fetched_at).toLocaleString("en-US")}`
                  : ""}
              </p>
            ) : null}
          </>
        )}
      </section>

      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">By country — the same balance sheet, one country</h2>
        <p className="mt-1 text-sm text-field-900/65">
          The world table above is the aggregate. Pick a country to see its
          full balance sheet — area, stocks, production, trade, consumption
          and ending stocks — for the same commodity and marketing year.
        </p>
        <nav className="mt-4 flex flex-wrap gap-2" aria-label="Major countries">
          {["Brazil", "Argentina", "United States", "China", "Ukraine", "Russia", "Mexico", "Japan", "Canada", "Australia"].map(
            (name) => (
              <Link
                key={name}
                href={`/research/psd?commodity_code=${code}&year=${year}&country=${encodeURIComponent(name)}`}
                className={`rounded-full border px-3 py-1 text-sm ${
                  country === name
                    ? "border-field-900 bg-field-900 text-cream"
                    : "border-field-900/20 text-field-900/70 hover:border-field-900/50"
                }`}
              >
                {name}
              </Link>
            )
          )}
        </nav>
        <form method="get" action="/research/psd" className="mt-4 flex flex-wrap items-center gap-2">
          <input type="hidden" name="commodity_code" value={code} />
          <input type="hidden" name="year" value={year} />
          <label htmlFor="country" className="text-sm text-field-900/65">
            Any other country (name or 2-letter code):
          </label>
          <input
            id="country"
            name="country"
            type="text"
            defaultValue={country ?? ""}
            placeholder="e.g. Egypt, IN"
            className="rounded-md border border-field-900/20 bg-cream px-3 py-1.5 text-sm"
          />
          <button type="submit" className="rounded-md border border-field-900 bg-field-900 px-3 py-1.5 text-sm text-cream">
            Show
          </button>
        </form>
        {country ? (
          countryData?.failed ? (
            <p className="mt-4 text-sm text-field-900">
              Could not load the country table — the API did not respond (it
              may be waking up; free tier first load can take up to a minute).{" "}
              <Link
                href={`/research/psd?commodity_code=${code}&year=${year}&country=${encodeURIComponent(country)}`}
                className="font-medium underline"
              >
                Retry
              </Link>
            </p>
          ) : countryRows.length === 0 ? (
            <p className="mt-4 text-sm text-field-900/55">
              USDA published no {active ? active.label : "commodity"} rows for
              “{country}” in the {year} marketing year. Check the spelling,
              or try the 2-letter country code.
            </p>
          ) : (
            <>
              <h3 className="mt-6 text-base font-semibold">
                {countryName} — {active ? active.label : `Commodity ${code}`}, {year} marketing year
              </h3>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-field-900/10 text-field-900/55">
                      <th className="py-2 pr-4 font-medium">Metric</th>
                      <th className="py-2 pr-4 font-medium">Value</th>
                      <th className="py-2 font-medium">Unit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {countryRows.map((row, i) => (
                      <tr key={i} className="border-b border-field-900/5">
                        <td className="py-2 pr-4">{row.metric ?? "—"}</td>
                        <td className="py-2 pr-4 tabular-nums">
                          {row.value == null ? "—" : row.value.toLocaleString("en-US")}
                        </td>
                        <td className="py-2">{row.unit ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {countryCache ? (
                <p className="mt-3 text-xs text-field-900/50">
                  Source: USDA FAS PSD · {countryCache}
                </p>
              ) : null}
            </>
          )
        ) : null}
      </section>
    </main>
  );
}
