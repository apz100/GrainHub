import Link from "next/link";

import { articleMeta, latestAsOf, sortByAsOfDesc } from "./article-meta";
import {
  formatArticleDate,
  fetchArticles,
  type ArticleSummary,
  type ArticleUnavailable,
} from "./articles";

export const metadata = {
  title: "Research articles — GrainBids",
  description:
    "One short plain-language article per USDA release — WASDE, export sales, crop progress, trader positioning, export inspections, drought and barge freight. Free to read.",
};

function MetaChips({ slug, asOf }: { slug?: string | null; asOf?: string | null }) {
  const meta = articleMeta(slug);
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      {meta ? (
        <span className="rounded-full bg-field-100 px-2.5 py-1 font-semibold text-field-800">
          {meta.cadence}
        </span>
      ) : null}
      {meta ? <span className="text-ink/55">{meta.source}</span> : null}
      <span className="text-ink/55">
        {asOf ? `Data: ${formatArticleDate(asOf)}` : "Latest release"}
      </span>
    </div>
  );
}

function ArticleCard({
  article,
  featured = false,
}: {
  article: ArticleSummary;
  featured?: boolean;
}) {
  return (
    <Link
      href={`/research/articles/${article.slug ?? ""}`}
      className={`group flex flex-col rounded-card border border-field-900/10 bg-white shadow-card transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift ${
        featured ? "p-6 sm:p-8" : "p-5"
      }`}
    >
      {featured ? (
        <p className="mb-3 text-xs font-semibold uppercase tracking-[0.16em] text-field-700">
          Latest release
        </p>
      ) : null}
      <MetaChips slug={article.slug} asOf={article.as_of} />
      <h2
        className={`mt-3 font-serif leading-tight tracking-tight ${
          featured ? "text-2xl sm:text-3xl" : "text-lg"
        }`}
      >
        {article.title}
      </h2>
      {article.headline ? (
        <p
          className={`mt-2 leading-6 text-ink/65 ${
            featured ? "max-w-3xl text-base" : "text-sm"
          }`}
        >
          {article.headline}
        </p>
      ) : null}
      <span className="mt-auto pt-4 text-sm font-semibold text-field-800 group-hover:underline">
        Read the article →
      </span>
    </Link>
  );
}

function UnavailableCard({ entry }: { entry: ArticleUnavailable }) {
  const meta = articleMeta(entry.slug);
  return (
    <Link
      href={`/research/articles/${entry.slug ?? ""}`}
      className="group flex flex-col rounded-card border border-dashed border-field-900/20 bg-field-50/60 p-5 transition hover:border-field-600/50"
    >
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {meta ? (
          <span className="rounded-full bg-white px-2.5 py-1 font-semibold text-ink/60">
            {meta.cadence}
          </span>
        ) : null}
        <span className="font-semibold uppercase tracking-wide text-ink/45">
          Awaiting data
        </span>
      </div>
      <h2 className="mt-3 font-serif text-lg leading-tight tracking-tight text-ink/70">
        {entry.title}
      </h2>
      <p className="mt-2 text-sm leading-6 text-ink/55">
        {entry.reason ??
          "This article appears once its release is cached — nothing is written until a real release exists."}
      </p>
      <span className="mt-auto pt-4 text-sm font-semibold text-ink/55 group-hover:underline">
        Read why →
      </span>
    </Link>
  );
}

export default async function ArticlesIndexPage() {
  const { list, failed } = await fetchArticles();
  const articles = sortByAsOfDesc(list?.articles ?? []);
  const unavailable = list?.unavailable ?? [];
  const [featured, ...rest] = articles;
  const latest = latestAsOf(articles);
  const total = articles.length + unavailable.length;

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <section className="rounded-card bg-field-900 px-6 py-8 text-white shadow-card sm:px-10 sm:py-10">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-wheat">
          Research · Articles
        </p>
        <h1 className="mt-2 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
          Every release, in plain language.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-white/80 sm:text-base">
          One short article per USDA release — WASDE, export sales, crop
          progress, trader positioning, export inspections, drought and barge
          freight — written from the same data behind the research pages.
        </p>
        <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
          <span className="rounded-full bg-white/10 px-3 py-1 font-medium">
            {total > 0 ? `${total} releases covered` : "7 releases covered"}
          </span>
          <span className="rounded-full bg-white/10 px-3 py-1">Free to read</span>
          {latest ? (
            <span className="rounded-full bg-white/10 px-3 py-1">
              Latest data: {formatArticleDate(latest)}
            </span>
          ) : null}
        </div>
      </section>

      {failed ? (
        <div
          role="alert"
          className="mt-8 rounded-card border border-amber-300 bg-amber-50 px-5 py-4 text-sm text-amber-900"
        >
          <p className="font-semibold">The articles could not be loaded.</p>
          <p className="mt-1">
            The API did not respond — it may be waking up (free tier first load
            can take up to a minute). This is different from “no articles”: the
            list could not be checked at all.{" "}
            <Link href="/research/articles" className="font-medium underline">
              Retry
            </Link>
          </p>
        </div>
      ) : null}

      {!failed && articles.length === 0 && unavailable.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-white p-6 shadow-card">
          <h2 className="font-serif text-xl tracking-tight">No articles yet</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/60">
            Articles appear once their underlying datasets are cached — nothing
            is shown until a real release exists.
          </p>
        </section>
      ) : null}

      {featured ? (
        <section className="mt-8">
          <ArticleCard article={featured} featured />
        </section>
      ) : null}

      {rest.length > 0 || unavailable.length > 0 ? (
        <section className="mt-4 grid gap-4 md:grid-cols-2">
          {rest.map((article) => (
            <ArticleCard key={article.slug ?? ""} article={article} />
          ))}
          {unavailable.map((entry) => (
            <UnavailableCard key={entry.slug ?? ""} entry={entry} />
          ))}
        </section>
      ) : null}

      <section className="mt-10 rounded-card border border-field-900/10 bg-white p-6 shadow-card sm:p-8">
        <h2 className="font-serif text-xl tracking-tight sm:text-2xl">
          How these articles are written
        </h2>
        <div className="mt-4 grid gap-5 text-sm leading-6 text-ink/65 sm:grid-cols-3">
          <div>
            <p className="font-semibold text-ink">One article per release</p>
            <p className="mt-1">
              Each article covers a single published release and links back to
              the full dataset behind it.
            </p>
          </div>
          <div>
            <p className="font-semibold text-ink">Real numbers only</p>
            <p className="mt-1">
              Every number is a number that was actually in the release —
              templated from the data, not AI-written prose.
            </p>
          </div>
          <div>
            <p className="font-semibold text-ink">No guessing</p>
            <p className="mt-1">
              Where a release cannot be compared with the previous one, the
              article says so instead of estimating.
            </p>
          </div>
        </div>
      </section>

      <nav
        aria-label="More research"
        className="mt-6 grid gap-4 sm:grid-cols-3"
      >
        {[
          {
            href: "/research/daily",
            title: "Daily Briefing",
            body: "The market, before you start the day — free every morning.",
          },
          {
            href: "/research/analysis",
            title: "Daily Market Analysis",
            body: "The written briefing composed from the latest cached data.",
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
              Open →
            </span>
          </Link>
        ))}
      </nav>
    </main>
  );
}
