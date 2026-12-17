// Static per-article metadata mirroring the API registry
// (ARTICLE_TYPES in app/services/research_articles.py): cadence,
// publishing source, and the dataset page behind each article.
// The list endpoint returns only slug/title/headline/as_of, so
// these labels live here — they describe the release, never the
// numbers, and unknown slugs simply get no labels.

export type ArticleMeta = {
  cadence: string;
  source: string;
  datasetHref: string;
  datasetLabel: string;
};

export const ARTICLE_META: Record<string, ArticleMeta> = {
  wasde: {
    cadence: "Monthly",
    source: "USDA FAS PSD",
    datasetHref: "/research/wasde",
    datasetLabel: "WASDE dataset",
  },
  "export-sales": {
    cadence: "Weekly",
    source: "USDA FAS Export Sales",
    datasetHref: "/research/export-sales",
    datasetLabel: "Export sales dataset",
  },
  "crop-progress": {
    cadence: "Weekly in season",
    source: "USDA NASS Crop Progress",
    datasetHref: "/research/crop-progress",
    datasetLabel: "Crop progress dataset",
  },
  "commitments-of-traders": {
    cadence: "Weekly",
    source: "CFTC Commitments of Traders",
    datasetHref: "/research/commitments-of-traders",
    datasetLabel: "Commitments of Traders dataset",
  },
  "export-inspections": {
    cadence: "Weekly",
    source: "USDA AMS Export Inspections",
    datasetHref: "/research/export-inspections",
    datasetLabel: "Export inspections dataset",
  },
  drought: {
    cadence: "Weekly",
    source: "U.S. Drought Monitor",
    datasetHref: "/research/drought",
    datasetLabel: "Drought dataset",
  },
  barge: {
    cadence: "Weekly",
    source: "USDA AMS Grain Transportation",
    datasetHref: "/research/barge",
    datasetLabel: "Barge freight dataset",
  },
};

export function articleMeta(slug?: string | null): ArticleMeta | null {
  if (!slug) return null;
  return ARTICLE_META[slug] ?? null;
}

/**
 * Newest data first. Articles without a parseable as_of date keep
 * their relative order at the end — a missing date is never
 * treated as "today".
 */
export function sortByAsOfDesc<T extends { as_of?: string | null }>(
  articles: T[]
): T[] {
  const stamp = (value?: string | null): number => {
    if (!value) return Number.NEGATIVE_INFINITY;
    const parsed = Date.parse(value);
    return Number.isNaN(parsed) ? Number.NEGATIVE_INFINITY : parsed;
  };
  return articles
    .map((article, index) => ({ article, index }))
    .sort((a, b) => {
      const diff = stamp(b.article.as_of) - stamp(a.article.as_of);
      return diff !== 0 ? diff : a.index - b.index;
    })
    .map(({ article }) => article);
}

/** Latest as_of across the list, or null when none is dated. */
export function latestAsOf(
  articles: Array<{ as_of?: string | null }>
): string | null {
  const sorted = sortByAsOfDesc(articles);
  const top = sorted[0]?.as_of;
  if (!top || Number.isNaN(Date.parse(top))) return null;
  return top;
}
