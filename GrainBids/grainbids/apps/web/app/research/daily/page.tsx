import type { Metadata } from "next";
import Link from "next/link";

import JsonLd from "../../_components/json-ld";
import MarketReportSignup from "../../_components/market-report-signup";
import { articleJsonLd } from "@/lib/seo";
import { formatReportDate } from "./dates";
import { fetchArchive, fetchDailyReport } from "./report";
import ReportView from "./report-view";

export const metadata: Metadata = {
  title: "Daily Market Report | GrainBids",
  description:
    "The GrainBids Daily Briefing — best cash bids, prior-day futures settlements and regional prices for Canada and the U.S., free every morning.",
};

export default async function DailyReportPage() {
  const [{ report, failed, notFound }, { entries, failed: archiveFailed }] =
    await Promise.all([fetchDailyReport(), fetchArchive(30)]);
  return (
    <>
      {report ? (
        <JsonLd
          data={articleJsonLd({
            path: "/research/daily",
            headline: `Daily Grain Market Report — ${formatReportDate(report.date) || "Latest"}`,
            description:
              report.subject ||
              "Best bids, basis, prior-day settlements, and regional grain prices.",
            datePublished: report.generated_at || report.date || undefined,
            dateModified: report.generated_at || undefined,
            section: "Daily Briefing",
          })}
        />
      ) : null}
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="gb-eyebrow">
        <Link href="/research" className="hover:underline">Research</Link>
        {" / Daily Market Report"}
      </p>

      {failed ? (
        <section className="mt-8 rounded-lg border border-amber-300 bg-amber-50 p-5">
          <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
            Daily Market Report
          </h1>
          <h2 className="mt-4 text-lg font-semibold text-amber-900">
            Could not load the daily report
          </h2>
          <p className="mt-2 text-sm text-amber-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no report”: the data could not be
            checked at all.
          </p>
          <Link
            href="/research/daily"
            className="mt-4 inline-flex rounded-md border border-amber-400 bg-white px-3 py-2 text-sm font-medium text-amber-900 hover:border-amber-500"
          >
            Retry
          </Link>
        </section>
      ) : notFound || !report ? (
        <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
            Daily Market Report
          </h1>
          <h2 className="mt-4 text-lg font-semibold">No daily report stored yet</h2>
          <p className="mt-2 text-sm text-black/55">
            No daily report has been generated yet. Reports appear here once the daily
            market-report job has run — nothing is shown until a real report exists.
          </p>
          <Link
            href="/research"
            className="mt-4 inline-flex rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40"
          >
            Browse research instead
          </Link>
        </section>
      ) : (
        <ReportView report={report} />
      )}

      <section className="mt-10 sm:mt-12">
        <p className="gb-eyebrow">Archive</p>
        <h2 className="mt-2 font-serif text-2xl tracking-tight sm:text-4xl">Past reports</h2>
        {archiveFailed ? (
          <p className="gb-card mt-5 p-5 text-sm text-ink/55">
            The archive could not be loaded — the API did not respond. The report above
            is unaffected.
          </p>
        ) : entries.length === 0 ? (
          <p className="gb-card mt-5 p-5 text-sm text-ink/55">
            No past reports yet. Each day&apos;s report is listed here once it is
            generated.
          </p>
        ) : (
          <ul className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {entries.map((entry, idx) => (
              <li key={entry.issue_key ?? entry.date ?? ""}>
                <Link
                  href={`/research/daily/${entry.date ?? ""}`}
                  className="gb-card-link group flex h-full flex-col p-4"
                >
                  <span className="flex items-center justify-between gap-3">
                    <span className="font-semibold text-field-900">
                      {formatReportDate(entry.date) || entry.date}
                    </span>
                    {idx === 0 ? (
                      <span className="rounded-full bg-wheat px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide text-field-900">
                        Latest
                      </span>
                    ) : (
                      <span aria-hidden="true" className="font-semibold text-field-700 transition group-hover:translate-x-0.5">→</span>
                    )}
                  </span>
                  <span className="mt-1.5 flex-1 text-sm leading-6 text-ink/65">
                    {entry.subject ?? "Daily Market Report"}
                  </span>
                  {entry.data_as_of ? (
                    <span className="mt-2 text-xs text-ink/50">
                      Data as of {formatReportDate(entry.data_as_of)}
                    </span>
                  ) : null}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="mt-10 sm:mt-12">
        <MarketReportSignup signupSource="research_daily_market_report" />
      </div>
    </main>
    </>
  );
}
