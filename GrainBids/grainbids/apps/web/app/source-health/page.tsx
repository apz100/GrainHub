import Link from "next/link";
import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import SourceHealthClient from "./source-health-client";
import {
  countSourceStatuses,
  formatTorontoDateTime,
  latestFetchAt,
  parseSourceHealthPayload,
  relativeAge,
  type SourceHealthPayload,
} from "./source-health-data";

export const metadata = {
  title: "Source health — GrainBids",
  description:
    "Every GrainBids price source, its latest ingestion result, freshness, parse success, and recorded error.",
};

const headers = buildApiHeaders();

type FetchResult =
  | { ok: true; payload: SourceHealthPayload }
  | { ok: false; message: string };

async function fetchSourceHealth(): Promise<FetchResult> {
  try {
    const res = await fetchResilient(`${API_BASE}/api/source-health`, {
      cache: "no-store",
      headers,
      timeoutMs: 60_000,
      retries: 1,
    });
    if (!res.ok) {
      return {
        ok: false,
        message: `The source-health API returned ${res.status}. No statuses are shown until it responds successfully.`,
      };
    }
    return { ok: true, payload: parseSourceHealthPayload(await res.json()) };
  } catch {
    return {
      ok: false,
      message:
        "The source-health API could not be reached. It may still be waking up; no statuses are assumed while it is unavailable.",
    };
  }
}

function SummaryTile({
  label,
  value,
  detail,
  accent = false,
}: {
  label: string;
  value: string;
  detail: string;
  accent?: boolean;
}) {
  return (
    <div
      className={`rounded-card border p-5 shadow-card ${
        accent
          ? "border-wheat/70 bg-wheat text-field-900"
          : "border-field-900/10 bg-white text-ink"
      }`}
    >
      <p className="text-xs font-bold uppercase tracking-[0.14em] opacity-60">{label}</p>
      <p className="mt-2 font-serif text-4xl leading-none tracking-tight">{value}</p>
      <p className="mt-2 text-sm leading-6 opacity-70">{detail}</p>
    </div>
  );
}

export default async function SourceHealthPage() {
  const result = await fetchSourceHealth();
  const rows = result.ok ? result.payload.rows : [];
  const counts = countSourceStatuses(rows);
  const liveShare = counts.total ? Math.round((counts.live / counts.total) * 100) : 0;
  const attention = counts.broken + counts.stale;
  const latest = latestFetchAt(rows);
  const generatedAt = result.ok ? result.payload.generatedAt : null;

  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 sm:py-12">
      <section className="overflow-hidden rounded-[2rem] bg-field-900 text-white shadow-lift">
        <div className="grid gap-8 px-5 py-8 sm:px-8 sm:py-10 lg:grid-cols-[minmax(0,1.35fr)_minmax(280px,0.65fr)] lg:items-end">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-wheat">
              Coverage proof
            </p>
            <h1 className="mt-2 max-w-3xl font-serif text-4xl leading-tight tracking-tight sm:text-6xl">
              Source health, without the guesswork.
            </h1>
            <p className="mt-4 max-w-2xl text-base leading-7 text-white/75">
              Every tracked price source, its last recorded pull, and whether that pull is
              live, stale, broken, or still unknown. A source is healthy only when a real
              ingestion run says so.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link href="/companies" className="gb-btn-primary">
                See companies tracked
              </Link>
              <Link
                href="/best-bids"
                className="inline-flex min-h-[2.75rem] items-center justify-center rounded-full border border-white/35 px-6 py-3 text-sm font-bold text-white transition hover:border-wheat hover:text-wheat"
              >
                Search best bids
              </Link>
            </div>
          </div>
          <div className="rounded-card border border-white/15 bg-white/10 p-5 backdrop-blur">
            <p className="text-xs font-bold uppercase tracking-[0.14em] text-white/60">
              Latest recorded fetch
            </p>
            <p className="mt-2 font-serif text-3xl tracking-tight">
              {result.ok && rows.length ? relativeAge(latest) : "Not available"}
            </p>
            <p className="mt-1 text-sm leading-6 text-white/65">
              {result.ok && rows.length
                ? formatTorontoDateTime(latest)
                : "Shown only after the API returns recorded ingestion data."}
            </p>
            {generatedAt ? (
              <p className="mt-4 border-t border-white/15 pt-3 text-xs leading-5 text-white/55">
                Health snapshot generated {formatTorontoDateTime(generatedAt)}.
              </p>
            ) : null}
          </div>
        </div>
      </section>

      {!result.ok ? (
        <section
          role="alert"
          className="mt-8 rounded-card border border-amber-700/25 bg-amber-50 p-6 shadow-card"
        >
          <p className="gb-eyebrow text-amber-800">API unavailable</p>
          <h2 className="mt-1 font-serif text-3xl tracking-tight text-amber-950">
            Source statuses could not be loaded
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-amber-950/75">
            {result.message}
          </p>
          <Link href="/source-health" className="gb-btn-secondary mt-5">
            Retry source health
          </Link>
        </section>
      ) : rows.length === 0 ? (
        <section className="mt-8 rounded-card border border-dashed border-field-900/20 bg-white p-6 shadow-card">
          <p className="gb-eyebrow">No recorded sources</p>
          <h2 className="mt-1 font-serif text-3xl tracking-tight text-field-900">
            Nothing to report yet
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/65">
            The API responded, but it returned no source rows. Statuses appear only after
            configured sources and ingestion records exist — none are invented here.
          </p>
        </section>
      ) : (
        <>
          <section
            aria-label="Source health summary"
            className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
          >
            <SummaryTile
              label="Sources tracked"
              value={counts.total.toLocaleString("en-CA")}
              detail="One row for every source returned by the health API."
              accent
            />
            <SummaryTile
              label="Live now"
              value={counts.live.toLocaleString("en-CA")}
              detail={`${liveShare}% of tracked sources completed inside their freshness window.`}
            />
            <SummaryTile
              label="Needs attention"
              value={attention.toLocaleString("en-CA")}
              detail={`${counts.broken} broken · ${counts.stale} stale. Broken sources sort first below.`}
            />
            <SummaryTile
              label="Unknown"
              value={counts.unknown.toLocaleString("en-CA")}
              detail="No completed ingestion run or snapshot is recorded for these sources."
            />
          </section>

          <SourceHealthClient rows={rows} />
        </>
      )}

      <section className="mt-12 grid gap-4 lg:grid-cols-3">
        <div className="rounded-card border border-field-900/10 bg-white p-5 shadow-card">
          <h2 className="font-serif text-2xl tracking-tight text-field-900">How status works</h2>
          <ul className="mt-3 space-y-2 text-sm leading-6 text-ink/65">
            <li><strong className="text-field-900">Live:</strong> latest run completed inside its freshness window.</li>
            <li><strong className="text-field-900">Stale:</strong> last success is older than that window.</li>
            <li><strong className="text-field-900">Broken:</strong> latest completed run failed.</li>
            <li><strong className="text-field-900">Unknown:</strong> no completed run or snapshot recorded.</li>
          </ul>
        </div>
        <div className="rounded-card border border-field-900/10 bg-white p-5 shadow-card">
          <h2 className="font-serif text-2xl tracking-tight text-field-900">What parse success means</h2>
          <p className="mt-3 text-sm leading-6 text-ink/65">
            It is the recorded share of source rows the parser accepted on the latest run or
            snapshot. A dash means the API did not record a rate; it is never treated as
            zero or filled in from another source.
          </p>
        </div>
        <div className="rounded-card border border-field-900/10 bg-white p-5 shadow-card">
          <h2 className="font-serif text-2xl tracking-tight text-field-900">Errors stay visible</h2>
          <p className="mt-3 text-sm leading-6 text-ink/65">
            Expand “Why this status?” on any card for the API note and latest recorded
            error. Obvious credentials in an error or source URL are redacted before
            display.
          </p>
          <Link
            href="/sources"
            className="mt-4 inline-flex font-bold text-field-700 underline-offset-4 hover:underline"
          >
            Manage sources →
          </Link>
        </div>
      </section>
    </main>
  );
}
