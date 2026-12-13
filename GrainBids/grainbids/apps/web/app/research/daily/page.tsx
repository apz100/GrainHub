import Link from "next/link";

import MarketReportSignup from "../../_components/market-report-signup";
import { formatReportDate } from "./dates";
import { fetchArchive, fetchDailyReport } from "./report";
import ReportView from "./report-view";

export default async function DailyReportPage() {
  const [{ report, failed, notFound }, { entries, failed: archiveFailed }] =
    await Promise.all([fetchDailyReport(), fetchArchive(30)]);
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">
        GrainBids / Research / Daily Market Report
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

      <section className="mt-10 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
        <h2 className="text-lg font-semibold">Past reports</h2>
        {archiveFailed ? (
          <p className="mt-2 text-sm text-black/55">
            The archive could not be loaded — the API did not respond. The report above
            is unaffected.
          </p>
        ) : entries.length === 0 ? (
          <p className="mt-2 text-sm text-black/55">
            No past reports yet. Each day&apos;s report is listed here once it is
            generated.
          </p>
        ) : (
          <ul className="mt-4 divide-y divide-black/5 text-sm">
            {entries.map((entry) => (
              <li key={entry.issue_key ?? entry.date ?? ""} className="py-2">
                <Link
                  href={`/research/daily/${entry.date ?? ""}`}
                  className="font-medium hover:underline"
                >
                  {formatReportDate(entry.date) || entry.date}
                </Link>
                <span className="text-black/55">
                  {" — "}
                  {entry.subject ?? "Daily Market Report"}
                  {entry.data_as_of
                    ? ` · Data as of ${formatReportDate(entry.data_as_of)}`
                    : ""}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="mt-10">
        <MarketReportSignup signupSource="research_daily_market_report" />
      </div>
    </main>
  );
}
