import Link from "next/link";

import { formatArticleDate, fetchArticles } from "./articles";

export default async function ArticlesIndexPage() {
  const { list, failed } = await fetchArticles();
  const articles = list?.articles ?? [];
  const unavailable = list?.unavailable ?? [];
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">
        GrainBids / Research / Articles
      </p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        Research Articles
      </h1>
      <p className="mt-2 text-sm text-black/65">
        One short article per USDA release — WASDE, export sales, crop progress,
        trader positioning, export inspections, drought and barge freight — written
        in plain language from the same data behind the research pages. Every number
        is a number that was actually in the release; where a release cannot be
        compared with the previous one, the article says so instead of guessing.
      </p>
      {failed ? (
        <div role="alert" className="mt-4 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          The articles could not be loaded — the API did not respond (it may be
          waking up; free tier first load can take up to a minute).{" "}
          <Link href="/research/articles" className="font-medium underline">
            Retry
          </Link>
        </div>
      ) : null}
      <section className="mt-8 grid gap-4 md:grid-cols-2">
        {articles.map((article) => (
          <Link
            key={article.slug ?? ""}
            href={`/research/articles/${article.slug ?? ""}`}
            className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift"
          >
            <h2 className="text-lg font-semibold">{article.title}</h2>
            <p className="mt-1 text-sm text-black/65">{article.headline}</p>
            <p className="mt-2 text-sm">
              {article.as_of ? `Data: ${formatArticleDate(article.as_of)}` : "Latest release"}
            </p>
          </Link>
        ))}
        {unavailable.map((entry) => (
          <Link
            key={entry.slug ?? ""}
            href={`/research/articles/${entry.slug ?? ""}`}
            className="rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift"
          >
            <h2 className="text-lg font-semibold">{entry.title}</h2>
            <p className="mt-1 text-sm text-black/65">Awaiting data — this article appears once its release is cached.</p>
            <p className="mt-2 text-sm text-black/55">Read why →</p>
          </Link>
        ))}
      </section>
      {!failed && articles.length === 0 && unavailable.length === 0 ? (
        <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No articles yet</h2>
          <p className="mt-2 text-sm text-black/55">
            No articles are available yet. Articles appear once their underlying
            datasets are cached — nothing is shown until a real release exists.
          </p>
        </section>
      ) : null}
    </main>
  );
}
