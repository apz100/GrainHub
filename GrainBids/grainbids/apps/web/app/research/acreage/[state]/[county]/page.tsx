import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { pivotAcreage, titleCaseState, type AcreageRecord } from "../../pivot";

const headers = buildApiHeaders();

// Same seven grains as the browser page and the API's NASS_COMMODITIES.
const COMMODITIES = [
  { code: "CORN", label: "Corn" },
  { code: "SOYBEANS", label: "Soybeans" },
  { code: "WHEAT", label: "Wheat" },
  { code: "BARLEY", label: "Barley" },
  { code: "OATS", label: "Oats" },
  { code: "SORGHUM", label: "Sorghum" },
  { code: "RICE", label: "Rice" },
];

const DEFAULT_YEAR = "2025";

type CountyResult = {
  code: string;
  label: string;
  state: "ok" | "failed" | "key-required";
  records: AcreageRecord[];
  cache?: { state?: string; fetched_at?: string };
};

async function fetchCountyCommodity(
  commodity: string,
  year: string,
  state: string,
  county: string,
): Promise<CountyResult> {
  const label = COMMODITIES.find((c) => c.code === commodity)?.label ?? commodity;
  try {
    const params = new URLSearchParams({
      commodity,
      year,
      state,
      county,
      level: "county",
      limit: "5000",
    });
    const res = await fetchResilient(`${API_BASE}/api/research/acreage?${params}`, {
      cache: "no-store",
      headers,
    });
    if (res.status === 503) return { code: commodity, label, state: "key-required", records: [] };
    if (!res.ok) return { code: commodity, label, state: "failed", records: [] };
    const json = await res.json();
    return {
      code: commodity,
      label,
      state: "ok",
      records: (json.records ?? []) as AcreageRecord[],
      cache: json.cache as { state?: string; fetched_at?: string } | undefined,
    };
  } catch {
    return { code: commodity, label, state: "failed", records: [] };
  }
}

export default async function CountyDetailPage({
  params,
  searchParams,
}: {
  params: { state: string; county: string };
  searchParams: Promise<{ year?: string }>;
}) {
  const query = await searchParams;
  const state = decodeURIComponent(params.state).toUpperCase();
  const county = decodeURIComponent(params.county).toUpperCase();
  const year = query.year ?? DEFAULT_YEAR;
  const valid = state.trim() !== "" && county.trim() !== "";
  const results = valid
    ? await Promise.all(
        COMMODITIES.map((c) => fetchCountyCommodity(c.code, year, state, county)),
      )
    : [];
  const anyFailed = results.some((r) => r.state === "failed");
  const anyKeyRequired = results.some((r) => r.state === "key-required");
  const loaded = results.filter((r) => r.state === "ok");
  const rows = loaded.flatMap((r) =>
    pivotAcreage(r.records).map((row) => ({ ...row, commodity: r.label, code: r.code })),
  );
  const cacheStates = [...new Set(loaded.map((r) => r.cache?.state).filter(Boolean))];

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">
        GrainBids / Research / Acreage by County
      </p>
      <p className="mt-3 text-sm">
        <Link
          href={`/research/acreage?commodity=CORN&year=${year}&state=${encodeURIComponent(state)}`}
          className="hover:underline"
        >
          ← All counties in {titleCaseState(state)}
        </Link>
      </p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        {valid ? `${titleCaseState(county)}, ${titleCaseState(state)}` : "County acreage"}
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        Planted and harvested acres for every grain NASS publishes for this county,{" "}
        {year}. Values are exactly as published, in acres; classes (winter / spring
        wheat, grain / silage corn) are kept apart and never summed into a total.
      </p>

      {!valid ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">That county could not be read</h2>
          <p className="mt-2 text-sm text-field-900/55">
            The county in the address was empty. Go back to the county browser and
            pick a county from the table.
          </p>
        </section>
      ) : anyKeyRequired ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">NASS key not configured</h2>
          <p className="mt-2 text-sm text-field-900/55">
            The NASS Quick Stats key is not configured on the API yet, so no county
            data can be fetched. Nothing is shown rather than placeholder numbers.
          </p>
        </section>
      ) : anyFailed && loaded.length === 0 ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load this county</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no acreage”: the data could not be
            checked at all.
          </p>
          <Link
            href={`/research/acreage/${encodeURIComponent(state)}/${encodeURIComponent(county)}?year=${year}`}
            className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass"
          >
            Retry
          </Link>
        </section>
      ) : rows.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">
            No county acreage for {titleCaseState(county)}, {titleCaseState(state)}, {year}
          </h2>
          <p className="mt-2 text-sm text-field-900/55">
            NASS has published no county acreage rows for this county and year for any
            of the seven grains. County estimates are published about a year behind
            the state figures, so a recent year may simply not be out yet — try{" "}
            {DEFAULT_YEAR}. No numbers are shown until a real source provides them.
          </p>
          {anyFailed ? (
            <p className="mt-2 text-sm text-field-900">
              Some commodities could not be checked at all (the API did not respond
              for them), so this may be incomplete.
            </p>
          ) : null}
        </section>
      ) : (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">
            {titleCaseState(county)}, {titleCaseState(state)} — {year}
          </h2>
          <p className="mt-1 text-sm text-field-900/55">
            {rows.length} county / class row{rows.length === 1 ? "" : "s"} · source: USDA
            NASS Quick Stats
            {cacheStates.length ? ` · cache: ${cacheStates.join(", ")}` : ""}
          </p>
          {anyFailed ? (
            <p className="mt-2 text-sm text-field-900">
              Some commodities could not be checked (the API did not respond for
              them), so rows below may be incomplete.
            </p>
          ) : null}
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead>
                <tr className="border-b border-field-900/10 text-xs uppercase tracking-wide text-field-900/50">
                  <th className="px-2 py-2">Commodity</th>
                  <th className="px-2 py-2">Class</th>
                  <th className="px-2 py-2 text-right">Planted (acres)</th>
                  <th className="px-2 py-2 text-right">Harvested (acres)</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={`${row.code}-${row.className}`} className="border-b border-field-900/5">
                    <td className="px-2 py-2">{row.commodity}</td>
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
        </section>
      )}
    </main>
  );
}
