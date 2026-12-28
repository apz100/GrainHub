import Link from "next/link";
import { fetchNews, formatCache } from "../live";

function formatDate(value: string | null | undefined): string {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function excerpt(summary: string | null | undefined): string {
  if (!summary) return "";
  const text = summary.replace(/<[^>]*>/g, "").replace(/&amp;/g, "&").trim();
  if (text.length <= 280) return text;
  return `${text.slice(0, 280).trimEnd()}…`;
}

export default async function NewsPage() {
  const { payload, failed } = await fetchNews();
  const items = payload?.items ?? [];
  const grainCount = payload?.grain_related_count ?? items.filter((i) => i.grain_related).length;
  const cacheLine = formatCache(payload?.cache);
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <p className="text-xs uppercase tracking-[0.16em] text-field-900/50">GrainBids / Research / News</p>
      <h1 className="mt-1 font-serif text-3xl leading-tight tracking-tight sm:text-4xl">
        USDA News
      </h1>
      <p className="mt-2 text-sm text-field-900/65">
        The USDA NASS newsroom feed, refreshed every 6 hours. Items about
        grain are flagged — the rest is the wider USDA news flow, shown
        as published. Nothing here is written by GrainBids.
      </p>

      {failed ? (
        <section className="mt-8 rounded-lg border border-brass/50 bg-wheat/15 p-5">
          <h2 className="text-lg font-semibold text-field-900">Could not load the news feed</h2>
          <p className="mt-2 text-sm text-field-900">
            The API did not respond — it may be waking up (free tier, first load can take
            up to a minute). This is different from “no news”: the feed could not be
            checked at all.
          </p>
          <Link href="/research/news" className="mt-4 inline-flex rounded-md border border-brass/50 bg-cream px-3 py-2 text-sm font-medium text-field-900 hover:border-brass">
            Retry
          </Link>
        </section>
      ) : items.length === 0 ? (
        <section className="mt-8 rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur">
          <h2 className="text-lg font-semibold">No news items yet</h2>
          <p className="mt-2 text-sm text-field-900/55">
            The feed returned no items. They appear here once the NASS
            newsroom publishes — no items are shown until a real source
            provides them.
          </p>
        </section>
      ) : (
        <>
          <p className="mt-6 text-sm text-field-900/65">
            {payload?.count ?? items.length} items · {grainCount} grain-related
            {cacheLine ? ` · Source: USDA NASS Newsroom · ${cacheLine}` : " · Source: USDA NASS Newsroom"}
          </p>
          <section className="mt-4 space-y-4">
            {items.map((item, idx) => (
              <article
                key={`${item.link ?? item.title ?? "item"}-${idx}`}
                className="rounded-card border border-field-900/10 bg-cream/90 p-5 shadow-card backdrop-blur"
              >
                <h2 className="text-lg font-semibold leading-snug">
                  {item.link ? (
                    <a href={item.link} target="_blank" rel="noreferrer" className="hover:underline">
                      {item.title ?? "Untitled"}
                    </a>
                  ) : (
                    item.title ?? "Untitled"
                  )}
                  {item.grain_related ? (
                    <span className="ml-2 rounded-full border border-field-900/15 px-2 py-0.5 align-middle text-xs font-medium text-field-900/60">
                      Grain-related
                    </span>
                  ) : null}
                </h2>
                <p className="mt-1 text-xs text-field-900/50">{formatDate(item.published)}</p>
                {excerpt(item.summary) ? (
                  <p className="mt-2 text-sm text-field-900/70">{excerpt(item.summary)}</p>
                ) : null}
                {item.link ? (
                  <p className="mt-2 text-sm">
                    <a href={item.link} target="_blank" rel="noreferrer" className="font-medium underline">
                      Read on USDA NASS
                    </a>
                  </p>
                ) : null}
              </article>
            ))}
          </section>
        </>
      )}
      <p className="mt-8">
        <Link href="/research" className="inline-flex rounded-md border border-field-900/20 bg-cream/80 px-3 py-2 text-sm hover:border-field-900/40">
          Back to research
        </Link>
      </p>
    </main>
  );
}
