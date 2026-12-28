import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { pivotAcreage, titleCaseState, type AcreageRecord } from "./pivot";

const headers = buildApiHeaders();

// The seven grains the research pages serve (same list as the API's
// NASS_COMMODITIES). Labels are display-only; the API takes the code.
const COMMODITIES = [
  { code: "CORN", label: "Corn" },
  { code: "SOYBEANS", label: "Soybeans" },
  { code: "WHEAT", label: "Wheat" },
  { code: "BARLEY", label: "Barley" },
  { code: "OATS", label: "Oats" },
  { code: "SORGHUM", label: "Sorghum" },
  { code: "RICE", label: "Rice" },
];

// County acreage lags the state figures by about a year — verified
// live 2026-12-09, 2026 county rows are 0 for every commodity while
// 2025 county rows exist for all 7, so 2025 is the default year.
// The year pills still offer 2026: it honestly shows the empty
// state until NASS publishes it.
const YEARS = ["2025", "2024", "2023", "2026"];
const DEFAULT_YEAR = "2025";

const STATES = [
  "ALABAMA", "ALASKA", "ARIZONA", "ARKANSAS", "CALIFORNIA", "COLORADO",
  "CONNECTICUT", "DELAWARE", "FLORIDA", "GEORGIA", "HAWAII", "IDAHO",
  "ILLINOIS", "INDIANA", "IOWA", "KANSAS", "KENTUCKY", "LOUISIANA",
  "MAINE", "MARYLAND", "MASSACHUSETTS", "MICHIGAN", "MINNESOTA",
  "MISSISSIPPI", "MISSOURI", "MONTANA", "NEBRASKA", "NEVADA",
  "NEW HAMPSHIRE", "NEW JERSEY", "NEW MEXICO", "NEW YORK",
  "NORTH CAROLINA", "NORTH DAKOTA", "OHIO", "OKLAHOMA", "OREGON",
  "PENNSYLVANIA", "RHODE ISLAND", "SOUTH CAROLINA", "SOUTH DAKOTA",
  "TENNESSEE", "TEXAS", "UTAH", "VERMONT", "VIRGINIA", "WASHINGTON",
  "WEST VIRGINIA", "WISCONSIN", "WYOMING",
];

type AcreagePayload = {
  records?: AcreageRecord[];
  total_records?: number;
  filtered_records?: number;
  truncated?: boolean;
  cache?: { state?: string; fetched_at?: string };
};

async function fetchCountyAcreage(
  commodity: string,
  year: string,
  state: string,
): Promise<{ payload: AcreagePayload; state: "ok" | "failed" | "key-required" }> {
  try {
    const params = new URLSearchParams({
      commodity,
      year,
      state,
      level: "county",
      limit: "5000",
    });
    const res = await fetchResilient(`${API_BASE}/api/research/acreage?${params}`, {
      cache: "no-store",
      headers,
    });
    if (res.status === 503) return { payload: {}, state: "key-required" };
    if (!res.ok) return { payload: {}, state: "failed" };
    return { payload: (await res.json()) as AcreagePayload, state: "ok" };
  } catch {
    return { payload: {}, state: "failed" };
  }
}

export default async function CountyAcreagePage({
  searchParams,
}: {
  searchParams: Promise<{ commodity?: string; year?: string; state?: string }>;
}) {
  const params = await searchParams;
  const commodity = (params.commodity ?? "CORN").toUpperCase();
  const active = COMMODITIES.find((c) => c.code === commodity) ?? COMMODITIES[0];
  const year = params.year ?? DEFAULT_YEAR;
  const state = (params.state ?? "").toUpperCase();
  const stateValid = STATES.includes(state);
  const data = stateValid ? await fetchCountyAcreage(active.code, year, state) : null;
  const rows = data?.state === "ok" ? pivotAcreage(data.payload.records ?? []) : [];
  const recordCount = data?.payload.filtered_records ?? rows.length;
  const hasOtherCounties = rows.some((row) => row.county === "OTHER COUNTIES");

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">
        GrainBids / Research / Acreage by County
      </p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Acreage by County
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        Planted and harvested acres by county, from USDA NASS Quick Stats — the
        county-level companion to the state figures. County estimates are published
        about a year behind the state figures, so the latest county year is 2025.
        Values are exactly as published, in acres; classes (winter / spring wheat,
        grain / silage corn) are kept apart and never summed into a total.
      </p>

      <nav className="mt-6 flex flex-wrap gap-2" aria-label="Acreage commodity">
        {COMMODITIES.map((c) => (
          <Link
            key={c.code}
            href={`/research/acreage?commodity=${c.code}&year=${year}${stateValid ? `&state=${state}` : ""}`}
            className={`rounded-full border px-3 py-1 text-sm ${
              c.code === active.code
                ? "border-field-900 bg-field-900 text-cream"
                : "border-field-900/20 text-field-900/70 hover:border-field-900/50"
            }`}
          >
            {c.label}
          </Link>
        ))}
      </nav>
      <nav className="mt-3 flex flex-wrap gap-2" aria-label="Acreage year">
        {YEARS.map((y) => (
          <Link
            key={y}
            href={`/research/acreage?commodity=${active.code}&year=${y}${stateValid ? `&state=${state}` : ""}`}
            className={`rounded-full border px-3 py-1 text-sm ${
              y === year
                ? "border-field-900 bg-field-900 text-cream"
                : "border-field-900/20 text-field-900/70 hover:border-field-900/50"
            }`}
          >
            {y}
          </Link>
        ))}
      </nav>

      <form method="get" action="/research/acreage" className="mt-6 flex flex-wrap items-end gap-3">
        <input type="hidden" name="commodity" value={active.code} />
        <input type="hidden" name="year" value={year} />
        <label className="text-sm">
          <span className="block text-xs uppercase tracking-wide text-field-900/50">State</span>
          <select
            name="state"
            defaultValue={stateValid ? state : ""}
            className="mt-1 rounded-md border border-field-900/20 bg-cream px-3 py-2 text-sm"
          >
            <option value="">Choose a state…</option>
            {STATES.map((s) => (
              <option key={s} value={s}>
                {titleCaseState(s)}
              </option>
            ))}
          </select>
        </label>
        <button
          type="submit"
          className="rounded-md border border-field-900 bg-field-900 px-4 py-2 text-sm font-medium text-cream"
        >
          Show counties
        </button>
      </form>

      {!stateValid ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">Pick a state to see its counties</h2>
          <p className="mt-2 text-sm text-field-900/55">
            County acreage is fetched on demand, one state at a time — there are
            over 3,600 counties across the seven grains, far too many to load at
            once. Choose a state above; each county links to its own detail page
            with all seven commodities.
          </p>
        </section>
      ) : data?.state === "key-required" ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">NASS key not configured</h2>
          <p className="mt-2 text-sm text-field-900/55">
            The NASS Quick Stats key is not configured on the API yet, so no county
            data can be fetched. Nothing is shown rather than placeholder numbers.
          </p>
        </section>
      ) : data?.state === "failed" ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load county acreage</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no counties”: the data could not be
            checked at all.
          </p>
          <Link
            href={`/research/acreage?commodity=${active.code}&year=${year}&state=${state}`}
            className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass"
          >
            Retry
          </Link>
        </section>
      ) : rows.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">
            No county acreage for {active.label} in {titleCaseState(state)}, {year}
          </h2>
          <p className="mt-2 text-sm text-field-900/55">
            NASS has published no county acreage rows for this commodity, state and
            year. County estimates are published about a year behind the state
            figures, so a recent year may simply not be out yet — try {DEFAULT_YEAR}.
            No numbers are shown until a real source provides them.
          </p>
        </section>
      ) : (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">
            {active.label} — {titleCaseState(state)}, {year}
          </h2>
          <p className="mt-1 text-sm text-field-900/55">
            {recordCount} acreage row{recordCount === 1 ? "" : "s"} · {rows.length} county
            {rows.length === 1 ? "" : " / class"} row{rows.length === 1 ? "" : "s"} · source:
            USDA NASS Quick Stats
            {data?.payload.cache
              ? ` · cache: ${data.payload.cache.state ?? "—"}${data.payload.cache.fetched_at ? ` · fetched ${new Date(data.payload.cache.fetched_at).toLocaleString("en-US")}` : ""}`
              : ""}
            {data?.payload.truncated ? " · table truncated at 5,000 rows" : ""}
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                  <th className="px-2 py-2">County</th>
                  <th className="px-2 py-2">Class</th>
                  <th className="px-2 py-2 text-right">Planted (acres)</th>
                  <th className="px-2 py-2 text-right">Harvested (acres)</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={`${row.county}-${row.className}`} className="border-b border-field-900/5">
                    <td className="px-2 py-2">
                      <Link
                        href={`/research/acreage/${encodeURIComponent(state)}/${encodeURIComponent(row.county)}?year=${year}`}
                        className="font-medium underline hover:text-field-900"
                      >
                        {titleCaseState(row.county)}
                      </Link>
                    </td>
                    <td className="px-2 py-2">{row.className}</td>
                    <td className="px-2 py-2 text-right tabular-nums">
                      {row.planted.length ? row.planted.join(" · ") : "-"}
                    </td>
                    <td className="px-2 py-2 text-right tabular-nums">
                      {row.harvested.length ? row.harvested.join(" · ") : "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {hasOtherCounties ? (
            <p className="mt-3 text-xs text-field-900/50">
              “Other Counties” is NASS&apos;s own aggregate for the counties in this
              state too small to list separately — it is published as one row, not
              a real county.
            </p>
          ) : null}
        </section>
      )}

      <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">FSA county acreage — not here yet</h2>
        <p className="mt-2 text-sm text-field-900/55">
          Planted / prevented-planted / failed acres by county from USDA FSA&apos;s
          Crop Acreage Data files are not shown here yet. The files are confirmed
          live on fsa.usda.gov, but they could not be downloaded from our host, so
          no FSA data has been parsed — it arrives with the runner retry. Nothing
          is shown in its place.
        </p>
      </section>
    </main>
  );
}
