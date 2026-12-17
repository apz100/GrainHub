import type { MetadataRoute } from "next";

import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";
import { SEO_PAGES, absoluteUrl } from "@/lib/seo";

/**
 * Sitemap: every indexable static route from the SEO registry, plus the
 * dynamic article and daily-report pages that actually exist (fetched
 * from the API; if the API is asleep/down the static sitemap still
 * serves). County acreage pages are intentionally not enumerated —
 * there are thousands and no list endpoint; they are reachable (and
 * indexable) through /research/acreage internal links.
 */
export const revalidate = 3600;

async function fetchJson(path: string): Promise<unknown> {
  try {
    const res = await fetchResilient(`${API_BASE}${path}`, {
      headers: buildApiHeaders(),
      timeoutMs: 8_000,
      retries: 0,
      next: { revalidate: 3600 },
    } as RequestInit);
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

function asDate(value: unknown): Date | undefined {
  if (typeof value !== "string" || !value) return undefined;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? undefined : parsed;
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const entries: MetadataRoute.Sitemap = SEO_PAGES.filter(
    (entry) => entry.index
  ).map((entry) => ({
    url: absoluteUrl(entry.path),
    changeFrequency: entry.changeFrequency,
    priority: entry.priority,
  }));

  const [articlesPayload, archivePayload] = await Promise.all([
    fetchJson("/api/research/articles"),
    fetchJson("/api/market-report/daily/archive?limit=365"),
  ]);

  const articles = (
    articlesPayload as { articles?: Array<Record<string, unknown>> } | null
  )?.articles;
  if (Array.isArray(articles)) {
    for (const article of articles) {
      if (typeof article.slug !== "string" || !article.slug) continue;
      entries.push({
        url: absoluteUrl(`/research/articles/${article.slug}`),
        lastModified: asDate(article.as_of),
        changeFrequency: "weekly",
        priority: 0.7,
      });
    }
  }

  const reports = (
    archivePayload as { reports?: Array<Record<string, unknown>> } | null
  )?.reports;
  if (Array.isArray(reports)) {
    for (const report of reports) {
      if (typeof report.date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(report.date)) {
        continue;
      }
      entries.push({
        url: absoluteUrl(`/research/daily/${report.date}`),
        lastModified: asDate(report.generated_at) ?? asDate(report.date),
        changeFrequency: "never",
        priority: 0.6,
      });
    }
  }

  return entries;
}
