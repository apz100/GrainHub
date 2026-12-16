import Link from "next/link";
import PaywallNotice from "@/app/_components/paywall-notice";
import { fetchAnalysis, formatCache } from "../live";
import { formatReportDate } from "../daily/dates";

function formatGenerated(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export default async function AnalysisPage() {
  const { payload, failed, status } = await fetchAnalysis();
  const sections = payload?.sections ?? [];
  const sourcesUsed = payload?.sources_used ?? [];
  const unavailable = payload?.unavailable ?? [];
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">GrainBids / Research / Daily Analysis</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Daily Market Analysis
      </h1>
      <p className="mt-2 text-sm text-black/65">
        A written briefing composed each morning from the latest cached
        data — futures, drought, barge freight, river levels and USDA
        news. It is templated, not AI-written: every sentence quotes a
        cached value from its named source, and a missing dataset is
        listed as unavailable rather than guessed.
      </p>

      {status === 402 ? (
        <section className="mt-8">
          <PaywallNotice siloLabel="Research Pro" feature="Daily Market Analysis" />
        </section>
      ) : failed ? (
        <section className="mt-8 rounded-lg border border-amber-300 bg-amber-50 p-5">
          <h2 className="text-lg font-semibold text-amber-900">Could not load the briefing</h2>
          <p className="mt-2 text-sm text-amber-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no briefing”: the data could not be
            checked at all.
          </p>
          <Link href="/research/analysis" className="mt-4 inline-flex rounded-md border border-amber-400 bg-white px-3 py-2 text-sm font-medium text-amber-900 hover:border-amber-500">
            Retry
          </Link>
        </section>
      ) : !payload ? (
        <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No briefing yet</h2>
          <p className="mt-2 text-sm text-black/55">
            The briefing is composed from cached research data. It appears
            here once the warmup has cached the datasets — nothing is
            written until real data provides it.
          </p>
        </section>
      ) : (
        <>
          <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
            <h2 className="text-xl font-semibold leading-snug">{payload.headline ?? "GrainBids research briefing"}</h2>
            <p className="mt-1 text-sm text-black/55">
              {payload.report_date ? formatReportDate(payload.report_date) : ""}
              {payload.generated_at ? ` · generated ${formatGenerated(payload.generated_at)}` : ""}
            </p>
            {sections.length === 0 ? (
              <p className="mt-4 text-sm text-black/55">
                No sections could be composed — every dataset was
                unavailable. The briefing will fill in as the warmup
                caches the data.
              </p>
            ) : (
              sections.map((section, idx) => (
                <div key={`${section.heading ?? "section"}-${idx}`} className="mt-5">
                  <h3 className="text-base font-semibold">{section.heading ?? "Notes"}</h3>
                  <p className="mt-1 text-sm leading-relaxed text-black/75">{section.body ?? ""}</p>
                </div>
              ))
            )}
          </section>
          <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
            <h2 className="text-lg font-semibold">Sources</h2>
            {sourcesUsed.length === 0 ? (
              <p className="mt-2 text-sm text-black/55">No sources were available for this briefing.</p>
            ) : (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-black/70">
                {sourcesUsed.map((s, idx) => (
                  <li key={`${s.source ?? "source"}-${idx}`}>
                    {s.source ?? "Unknown source"}
                    {s.cache_state ? ` (cache: ${s.cache_state})` : ""}
                  </li>
                ))}
              </ul>
            )}
            {unavailable.length > 0 ? (
              <p className="mt-3 text-sm text-black/65">
                Not available for this briefing: {unavailable.join("; ")}.
              </p>
            ) : null}
            {payload.note ? (
              <p className="mt-3 text-xs text-black/50">{payload.note}</p>
            ) : null}
          </section>
          <p className="mt-6 text-sm">
            <Link href="/research/daily" className="font-medium underline">
              Read the full daily market report
            </Link>
            {" · "}
            <Link href="/research" className="font-medium underline">
              Back to research
            </Link>
          </p>
        </>
      )}
    </main>
  );
}
