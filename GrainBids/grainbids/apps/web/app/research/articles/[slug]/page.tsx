import Link from "next/link";

import { formatArticleDate, fetchArticle } from "../articles";

export default async function ArticlePage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const { article, failed, notFound } = await fetchArticle(slug);
  return (
    <main className="mx-auto max-w-3xl px-6 py-10">
      <p className="text-xs uppercase tracking-[0.16em] text-black/50">
        GrainBids / Research / Articles
      </p>

      {failed ? (
        <section className="mt-8 rounded-lg border border-amber-300 bg-amber-50 p-5">
          <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
            Article
          </h1>
          <h2 className="mt-4 text-lg font-semibold text-amber-900">
            Could not load this article
          </h2>
          <p className="mt-2 text-sm text-amber-900">
            The API did not respond — it may be waking up (free tier, first load can
            take up to a minute). This is different from “no data”: the article could
            not be checked at all.
          </p>
          <Link
            href={`/research/articles/${slug}`}
            className="mt-4 inline-flex rounded-md border border-amber-400 bg-white px-3 py-2 text-sm font-medium text-amber-900 hover:border-amber-500"
          >
            Retry
          </Link>
        </section>
      ) : notFound || !article ? (
        <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
            No such article
          </h1>
          <p className="mt-2 text-sm text-black/55">
            There is no article called “{slug}”. Articles cover one USDA release
            each — WASDE, export sales, crop progress, commitments of traders,
            export inspections, drought and barge.
          </p>
          <Link
            href="/research/articles"
            className="mt-4 inline-flex rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40"
          >
            Browse articles instead
          </Link>
        </section>
      ) : !article.available ? (
        <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
            {article.title}
          </h1>
          <h2 className="mt-4 text-lg font-semibold">Awaiting data</h2>
          <p className="mt-2 text-sm text-black/55">
            {article.unavailable_reason ||
              "This article is not available yet — it appears once its underlying data is cached."}
          </p>
          <Link
            href="/research/articles"
            className="mt-4 inline-flex rounded-md border border-black/20 bg-white/80 px-3 py-2 text-sm hover:border-black/40"
          >
            Browse articles instead
          </Link>
        </section>
      ) : (
        <article className="mt-8">
          <h1 className="font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
            {article.headline}
          </h1>
          <p className="mt-3 text-lg text-black/70">{article.dek}</p>
          <p className="mt-3 text-sm text-black/55">
            {article.source}
            {article.as_of ? ` · Data: ${formatArticleDate(article.as_of)}` : ""}
            {article.cadence ? ` · ${article.cadence}` : ""}
          </p>
          <div className="mt-6 space-y-4 text-base leading-relaxed text-black/85">
            {(article.paragraphs ?? []).map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
          </div>
          {(article.key_numbers ?? []).length > 0 ? (
            <section className="mt-8 rounded-card border border-black/10 bg-cream/90 p-5 shadow-card backdrop-blur">
              <h2 className="text-lg font-semibold">Key numbers</h2>
              <dl className="mt-3 divide-y divide-black/5 text-sm">
                {(article.key_numbers ?? []).map((item, index) => (
                  <div key={index} className="flex items-baseline justify-between gap-4 py-2">
                    <dt className="text-black/65">
                      {item.label}
                      {item.unit ? ` — ${item.unit}` : ""}
                    </dt>
                    <dd className="shrink-0 font-medium">{item.value}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ) : null}
          <p className="mt-8 text-sm text-black/55">
            Templated from the published release — no AI prose yet. Every number above
            is a number that was actually in the release.
          </p>
        </article>
      )}

      <p className="mt-10 text-sm">
        <Link href="/research/articles" className="font-medium hover:underline">
          ← All articles
        </Link>
        {" · "}
        <Link href="/research" className="font-medium hover:underline">
          Research index
        </Link>
      </p>
    </main>
  );
}
