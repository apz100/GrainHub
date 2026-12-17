// Types + fetching for the research articles pages.
//
// Articles are generated from the warmed research cache by
// GET /api/research/articles (list) and /{slug} (one article).
// Fetching follows the /research/daily pattern: fetchResilient,
// no-store, org headers from the environment. A missing dataset
// returns an honest available:false article — never fake numbers.

import { cache } from "react";

import { API_BASE, buildApiHeaders } from "@/lib/api";
import { fetchResilient } from "@/lib/fetch-resilient";

const headers = buildApiHeaders();

export type ArticleSummary = {
  slug?: string | null;
  title?: string | null;
  headline?: string | null;
  url?: string | null;
  as_of?: string | null;
};

export type ArticleUnavailable = {
  slug?: string | null;
  title?: string | null;
  reason?: string | null;
  url?: string | null;
};

export type ArticleKeyNumber = {
  label?: string | null;
  value?: string | null;
  unit?: string | null;
};

export type Article = {
  slug?: string | null;
  type?: string | null;
  title?: string | null;
  headline?: string | null;
  dek?: string | null;
  paragraphs?: string[] | null;
  key_numbers?: ArticleKeyNumber[] | null;
  as_of?: string | null;
  source?: string | null;
  cadence?: string | null;
  url?: string | null;
  cache_state?: string | null;
  available?: boolean | null;
  unavailable_reason?: string | null;
  generated_at?: string | null;
};

export type ArticleList = {
  articles?: ArticleSummary[] | null;
  unavailable?: ArticleUnavailable[] | null;
  count?: number | null;
  total?: number | null;
};

export const fetchArticles = cache(async function fetchArticles(): Promise<{
  list: ArticleList | null;
  failed: boolean;
}> {
  try {
    const res = await fetchResilient(`${API_BASE}/api/research/articles`, {
      cache: "no-store",
      headers,
    });
    if (!res.ok) return { list: null, failed: true };
    const payload = (await res.json()) as ArticleList;
    if (!payload || typeof payload !== "object") {
      return { list: null, failed: true };
    }
    return { list: payload, failed: false };
  } catch {
    return { list: null, failed: true };
  }
});

export const fetchArticle = cache(async function fetchArticle(slug: string): Promise<{
  article: Article | null;
  failed: boolean;
  notFound: boolean;
}> {
  try {
    const res = await fetchResilient(
      `${API_BASE}/api/research/articles/${encodeURIComponent(slug)}`,
      { cache: "no-store", headers }
    );
    if (res.status === 404) return { article: null, failed: false, notFound: true };
    if (!res.ok) return { article: null, failed: true, notFound: false };
    const payload = (await res.json()) as { article?: Article };
    if (!payload?.article || typeof payload.article !== "object") {
      return { article: null, failed: true, notFound: false };
    }
    return { article: payload.article, failed: false, notFound: false };
  } catch {
    return { article: null, failed: true, notFound: false };
  }
});

/** "2026-11-26" -> "November 26, 2026"; anything else passes through. */
export function formatArticleDate(raw?: string | null): string {
  if (!raw) return "";
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(raw);
  if (!match) return raw;
  const parsed = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return parsed.toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
}
