import type { Metadata } from "next";
import Link from "next/link";

import { articleMeta, sortByAsOfDesc } from "../article-meta";
import { formatArticleDate, fetchArticle, fetchArticles } from "../articles";
import JsonLd from "../../../_components/json-ld";
import { articleJsonLd, buildMetadata } from "@/lib/seo";

function Breadcrumb({ title }: { title?: string | null }) {
  return (
    <p className="text-xs font-semibold uppercase tracking-[0.16em] text-ink/45">
      <Link href="/research" className="hover:text-field-800 hover:underline">
        Research
      </Link>
      {" / "}
      <Link
        href="/research/articles"
        className="hover:text-field-800 hover:underline"
      >
        Articles
      </Link>
      {title ? <span className="text-ink/60">{" / "}{title}</span> : null}
    </p>
  );
}

function StateCard({
  title,
  heading,
  body,
  retryHref,
}: {
  title: string;
  heading: string;
  body: string;
  retryHref?: string;
}) {
  return (
    <section className="mt-8 rounded-card border border-field-900/10 bg-white p-6 shadow-card sm:p-8">
      <h1 className="font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        {title}
      </h1>
      <h2 className="mt-4 text-lg font-semibold">{heading}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-ink/60">{body}</p>
      <div className="mt-5 flex flex-wrap gap-3">
        {retryHref ? (
          <Link
            href={retryHref}
            className="inline-flex rounded-full bg-field-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-field-700"
          >
            Retry
          </Link>
        ) : null}
        <Link
          href="/research/articles"
          className="inline-flex rounded-full border border-field-900/20 px-4 py-2 text-sm font-semibold text-field-900 transition hover:border-field-600/60"
        >
          Browse articles instead
        </Link>
      </div>
    </section>
  );
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const { article, failed, notFound } = await fetchArticle(slug);
  const path = `/research/articles/${slug}`;
  if (!article || notFound || !article.available) {
    return buildMetadata({
      path,
      title: article?.title || "Research Article",
      description:
        "GrainBids research articles: one short, plain-language article per USDA release.",
      // API failure is transient — do not noindex a real article for it.
      index: failed,
    });
  }
  return buildMetadata({
    path,
    title: article.headline || article.title || "Research Article",
    description:
      article.dek ||
      "Plain-language summary of the latest USDA grain release, with every key number from the release.",
    keywords: [article.title || "USDA release", "grain market research", "USDA report summary"],
    type: "article",
    publishedTime: article.as_of || undefined,
    modifiedTime: article.generated_at || article.as_of || undefined,
    section: "Research Articles",
  });
}

export default async function ArticlePage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const [{ article, failed, notFound }, { list }] = await Promise.all([
    fetchArticle(slug),
    fetchArticles(),
  ]);
  const meta = articleMeta(slug);
  const others = sortByAsOfDesc(list?.articles ?? []).filter(
    (entry) => entry.slug && entry.slug !== slug
  );
  const keyNumbers = (article?.key_numbers ?? []).filter(
    (item) => item.label && item.value
  );

  return (
    <>
      {article?.available ? (
        <JsonLd
          data={articleJsonLd({
            path: `/research/articles/${slug}`,
            headline: article.headline || article.title || "Research Article",
            description:
              article.dek ||
              "Plain-language summary of the latest USDA grain release.",
            datePublished: article.as_of || undefined,
            dateModified: article.generated_at || article.as_of || undefined,
            section: "Research Articles",
          })}
        />
      ) : null}
    <main className="mx-auto w-full max-w-4xl px-4 py-8 sm:px-6 sm:py-12">
      <Breadcrumb title={article?.title} />

      {failed ? (
        <StateCard
          title="Article"
          heading="Could not load this article"
          body="The API did not respond — it may be waking up (free tier, first load can take up to a minute). This is different from “no data”: the article could not be checked at all."
          retryHref={`/research/articles/${slug}`}
        />
      ) : notFound || !article ? (
        <StateCard
          title="No such article"
          heading="That release is not covered"
          body={`There is no article called “${slug}”. Articles cover one USDA release each — WASDE, export sales, crop progress, commitments of traders, export inspections, drought and barge freight.`}
        />
      ) : !article.available ? (
        <StateCard
          title={article.title ?? "Article"}
          heading="Awaiting data"
          body={
            article.unavailable_reason ||
            "This article is not available yet — it appears once its underlying data is cached. Nothing is written until a real release exists."
          }
        />
      ) : (
        <article className="mt-6">
          <section className="rounded-card bg-field-900 px-6 py-8 text-white shadow-card sm:px-10 sm:py-10">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-wheat">
              {article.title}
              {meta ? ` · ${meta.cadence}` : article.cadence ? ` · ${article.cadence}` : ""}
            </p>
            <h1 className="mt-2 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
              {article.headline}
            </h1>
            {article.dek ? (
              <p className="mt-3 max-w-2xl text-base leading-7 text-white/80">
                {article.dek}
              </p>
            ) : null}
            <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
              {article.as_of ? (
                <span className="rounded-full bg-white/10 px-3 py-1 font-medium">
                  Data: {formatArticleDate(article.as_of)}
                </span>
              ) : null}
              {article.source || meta ? (
                <span className="rounded-full bg-white/10 px-3 py-1">
                  {article.source ?? meta?.source}
                </span>
              ) : null}
              <span className="rounded-full bg-white/10 px-3 py-1">
                Free to read
              </span>
            </div>
          </section>

          {keyNumbers.length > 0 ? (
            <section
              aria-label="Key numbers"
              className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4"
            >
              {keyNumbers.map((item, index) => (
                <div
                  key={index}
                  className="rounded-card border border-field-900/10 bg-white p-5 shadow-card"
                >
                  <p className="text-xs font-semibold uppercase tracking-wide text-ink/50">
                    {item.label}
                    {item.unit ? ` — ${item.unit}` : ""}
                  </p>
                  <p className="mt-2 font-serif text-2xl tracking-tight text-field-900">
                    {item.value}
                  </p>
                </div>
              ))}
            </section>
          ) : null}

          <section className="mt-4 rounded-card border border-field-900/10 bg-white p-6 shadow-card sm:p-8">
            <div className="space-y-4 text-base leading-7 text-ink/85">
              {(article.paragraphs ?? []).map((paragraph, index) => (
                <p key={index}>{paragraph}</p>
              ))}
            </div>
            <p className="mt-8 border-t border-field-900/10 pt-4 text-sm leading-6 text-ink/55">
              Templated from the published release — no AI prose yet. Every
              number above is a number that was actually in the release.
              {meta ? (
                <>
                  {" "}
                  <Link
                    href={meta.datasetHref}
                    className="font-semibold text-field-800 hover:underline"
                  >
                    See the full {meta.datasetLabel} →
                  </Link>
                </>
              ) : null}
            </p>
          </section>
        </article>
      )}

      {others.length > 0 ? (
        <section className="mt-10">
          <h2 className="font-serif text-xl tracking-tight sm:text-2xl">
            More release articles
          </h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {others.slice(0, 4).map((entry) => {
              const entryMeta = articleMeta(entry.slug);
              return (
                <Link
                  key={entry.slug ?? ""}
                  href={`/research/articles/${entry.slug ?? ""}`}
                  className="group rounded-card border border-field-900/10 bg-white p-5 shadow-card transition hover:-translate-y-0.5 hover:border-field-600/50 hover:shadow-lift"
                >
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    {entryMeta ? (
                      <span className="rounded-full bg-field-100 px-2.5 py-1 font-semibold text-field-800">
                        {entryMeta.cadence}
                      </span>
                    ) : null}
                    <span className="text-ink/55">
                      {entry.as_of
                        ? `Data: ${formatArticleDate(entry.as_of)}`
                        : "Latest release"}
                    </span>
                  </div>
                  <h3 className="mt-3 font-serif text-lg leading-tight tracking-tight">
                    {entry.title}
                  </h3>
                  {entry.headline ? (
                    <p className="mt-1 text-sm leading-6 text-ink/60">
                      {entry.headline}
                    </p>
                  ) : null}
                  <span className="mt-3 inline-block text-sm font-semibold text-field-800 group-hover:underline">
                    Read the article →
                  </span>
                </Link>
              );
            })}
          </div>
        </section>
      ) : null}

      <p className="mt-10 text-sm">
        <Link
          href="/research/articles"
          className="font-semibold text-field-800 hover:underline"
        >
          ← All articles
        </Link>
        {" · "}
        <Link href="/research" className="font-semibold text-field-800 hover:underline">
          Research index
        </Link>
        {" · "}
        <Link
          href="/research/daily"
          className="font-semibold text-field-800 hover:underline"
        >
          Daily Briefing
        </Link>
      </p>
    </main>
    </>
  );
}
