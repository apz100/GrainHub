"use client";

import { usePathname } from "next/navigation";

/**
 * Renders JSON-LD structured data. When `exactPath` is set, the script is
 * only rendered on that exact route — per-route layout.tsx files wrap
 * child routes too (e.g. /research wraps /research/wasde), and each page
 * must carry only its own WebPage/Breadcrumb structured data.
 * Server-rendered into the initial HTML; usePathname resolves during SSR.
 */
export default function JsonLd({
  data,
  exactPath,
}: {
  data: unknown;
  exactPath?: string;
}) {
  const pathname = usePathname();
  if (exactPath && pathname !== exactPath) return null;
  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{
        __html: JSON.stringify(data).replace(/</g, "\\u003c"),
      }}
    />
  );
}
