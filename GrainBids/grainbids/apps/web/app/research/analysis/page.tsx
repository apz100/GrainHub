import Link from "next/link";
import PaywallNotice from "@/app/_components/paywall-notice";
import { fetchAnalysis } from "../live";
import { formatReportDate } from "../daily/dates";

export const metadata = {
  title: "Daily Market Analysis — GrainBids",
  description:
    "A written morning briefing composed from the latest cached futures, drought, barge freight, river level and USDA news data. Part of Research Pro.",
};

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

const COVERAGE = [
  {
    title: "Futures",
    body: "Prior-day settlements, labelled by trade date — the reference behind every cash bid.",
  },
  {
    title: "Drought",
    body: "U.S. Drought Monitor conditions across the growing regions.",
  },
  {
    title: "Barge freight & river levels",
    body: "What it costs to move grain to export, and whether the river lets it move.",
  },
  {
    title: "USDA news",
    body: "The latest releases, quoted from the cached data — never guessed.",
  },
];

function FreeAlternatives() {
  return (
    <nav aria-label="Free research" className="mt-6 grid gap-4 sm:grid-cols-3">
      {[
        {
          href: "/research/daily",
          title: "Daily Briefing",
          body: "The free daily market report, every morning.",
        },
        {
          href: "/research/articles",
          title: "Release articles",
          body: "WASDE, export sales and more, in plain language.",
        },
        {
          href: "/research",
          title: "All research",
          body: "Every dataset page behind the prices, free to read.",
        },
      ].map((item) => (
        <Link
          key={item.href}
          href={item.href}
          className="group rounded-card border border-field-900/10 bg-white p-5 shadow-card transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift"
        >
          <h2 className="font-serif text-lg tracking-tight">{item.title}</h2>
          <p className="mt-1 text-sm leading-6 text-ink/60">{item.body}</p>
          <span className="mt-3 inline-block text-sm font-semibold text-field-800 group-hover:underline">
            Open free →
          </span>
        </Link>
      ))}
    </nav>
  );
}

export default async function AnalysisPage() {
  const { payload, failed, status } = await fetchAnalysis();
  const sections = payload?.sections ?? [];
  const sourcesUsed = payload?.sources_used ?? [];
  const unavailable = payload?.unavailable ?? [];

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <section className="rounded-card bg-field-900 px-6 py-8 text-white shadow-card sm:px-10 sm:py-10">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-wheat">
          Research · Daily Analysis · Research Pro
        </p>
        <h1 className="mt-2 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
          The morning briefing, written out.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-white/80 sm:text-base">
          A written briefing composed each morning from the latest cached data
          — futures, drought, barge freight, river levels and USDA news. It is
          templated, not AI-written: every sentence quotes a cached value from
          its named source, and a missing dataset is listed as unavailable
          rather than guessed.
        </p>
        <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
          {payload?.report_date ? (
            <span className="rounded-full bg-white/10 px-3 py-1 font-medium">
              {formatReportDate(payload.report_date)}
            </span>
          ) : null}
          {payload?.generated_at ? (
            <span className="rounded-full bg-white/10 px-3 py-1">
              Generated {formatGenerated(payload.generated_at)}
            </span>
          ) : null}
          {sections.length > 0 ? (
            <span className="rounded-full bg-white/10 px-3 py-1">
              {sections.length} {sections.length === 1 ? "section" : "sections"}
            </span>
          ) : null}
          <span className="rounded-full bg-wheat px-3 py-1 font-semibold text-field-900">
            Research Pro
          </span>
        </div>
      </section>

      {status === 402 ? (
        <>
          <section className="mt-8">
            <PaywallNotice siloLabel="Research Pro" feature="Daily Market Analysis" />
          </section>
          <section className="mt-6 rounded-card border border-field-900/10 bg-white p-6 shadow-card sm:p-8">
            <h2 className="font-serif text-xl tracking-tight sm:text-2xl">
              What the briefing covers
            </h2>
            <div className="mt-4 grid gap-5 text-sm leading-6 text-ink/65 sm:grid-cols-2">
              {COVERAGE.map((item) => (
                <div key={item.title}>
                  <p className="font-semibold text-ink">{item.title}</p>
                  <p className="mt-1">{item.body}</p>
                </div>
              ))}
            </div>
            <p className="mt-5 text-sm leading-6 text-ink/55">
              The raw dataset pages stay free for everyone — Research Pro is
              the written analysis layer on top of them.
            </p>
          </section>
          <FreeAlternatives />
        </>
      ) : failed ? (
        <>
          <section className="mt-8 rounded-card border border-amber-300 bg-amber-50 p-6 sm:p-8">
            <h2 className="font-serif text-xl tracking-tight text-amber-900">
              Could not load the briefing
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-amber-900">
              The API did not respond — it may be waking up (free tier, first
              load can take up to a minute). This is different from “no
              briefing”: the data could not be checked at all.
            </p>
            <Link
              href="/research/analysis"
              className="mt-5 inline-flex rounded-full bg-field-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-field-700"
            >
              Retry
            </Link>
          </section>
          <FreeAlternatives />
        </>
      ) : !payload ? (
        <>
          <section className="mt-8 rounded-card border border-field-900/10 bg-white p-6 shadow-card sm:p-8">
            <h2 className="font-serif text-xl tracking-tight">No briefing yet</h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/60">
              The briefing is composed from cached research data. It appears
              here once the warmup has cached the datasets — nothing is written
              until real data provides it.
            </p>
          </section>
          <FreeAlternatives />
        </>
      ) : (
        <>
          <section className="mt-8 rounded-card border border-field-900/10 bg-white p-6 shadow-card sm:p-8">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-field-700">
              Today&apos;s briefing
            </p>
            <h2 className="mt-2 font-serif text-2xl leading-tight tracking-tight sm:text-3xl">
              {payload.headline ?? "GrainBids research briefing"}
            </h2>
            {sections.length === 0 ? (
              <p className="mt-4 max-w-2xl text-sm leading-6 text-ink/60">
                No sections could be composed — every dataset was unavailable.
                The briefing will fill in as the warmup caches the data.
              </p>
            ) : (
              <div className="mt-6 space-y-4">
                {sections.map((section, idx) => (
                  <article
                    key={`${section.heading ?? "section"}-${idx}`}
                    className="rounded-card border border-field-900/10 bg-field-50/60 p-5 sm:p-6"
                  >
                    <div className="flex items-start gap-4">
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-field-800 text-sm font-bold tabular-nums text-wheat">
                        {idx + 1}
                      </span>
                      <div>
                        <h3 className="font-serif text-lg leading-tight tracking-tight">
                          {section.heading ?? "Notes"}
                        </h3>
                        <p className="mt-2 text-sm leading-7 text-ink/75">
                          {section.body ?? ""}
                        </p>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="mt-4 rounded-card border border-field-900/10 bg-white p-6 shadow-card sm:p-8">
            <h2 className="font-serif text-xl tracking-tight">Sources</h2>
            {sourcesUsed.length === 0 ? (
              <p className="mt-2 text-sm leading-6 text-ink/60">
                No sources were available for this briefing.
              </p>
            ) : (
              <ul className="mt-4 flex flex-wrap gap-2">
                {sourcesUsed.map((s, idx) => (
                  <li
                    key={`${s.source ?? "source"}-${idx}`}
                    className="rounded-full bg-field-100 px-3 py-1.5 text-xs font-medium text-field-900"
                  >
                    {s.source ?? "Unknown source"}
                    {s.cache_state ? (
                      <span className="text-field-800/60">
                        {" "}
                        · cache: {s.cache_state}
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
            {unavailable.length > 0 ? (
              <p className="mt-4 text-sm leading-6 text-ink/60">
                Not available for this briefing: {unavailable.join("; ")}. Those
                sections are left out rather than estimated.
              </p>
            ) : null}
            {payload.note ? (
              <p className="mt-3 text-xs leading-5 text-ink/50">{payload.note}</p>
            ) : null}
          </section>

          <FreeAlternatives />
        </>
      )}
    </main>
  );
}
