import type { MetadataRoute } from "next";

import { PRIVATE_PATHS, SITE_URL } from "@/lib/seo";

/**
 * robots.txt: public market/research pages are crawlable; account,
 * gated, admin, upload, and prototype routes (the noindex set in the
 * SEO registry) are disallowed. Query-string variants of public pages
 * canonicalize to the clean URL via per-page canonical tags.
 */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: [...PRIVATE_PATHS, "/api/"],
      },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
