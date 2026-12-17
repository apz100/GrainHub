import assert from "node:assert/strict";
import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import {
  PRIVATE_PATHS,
  SEO_PAGES,
  SEO_PAGE_BY_PATH,
  breadcrumbJsonLd,
  pageJsonLd,
  pageMetadata,
} from "./seo";

function staticPageRoutes(dir: string, prefix = ""): string[] {
  const routes: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    if (entry.name.startsWith("_") || entry.name.startsWith("[")) continue;
    const route = `${prefix}/${entry.name}`;
    if (existsSync(join(dir, entry.name, "page.tsx"))) routes.push(route);
    routes.push(...staticPageRoutes(join(dir, entry.name), route));
  }
  return routes;
}

test("every static page route has an SEO registry entry and layout", () => {
  const appDir = join(process.cwd(), "app");
  const routes = ["/", ...staticPageRoutes(appDir)];
  for (const route of routes) {
    assert.ok(SEO_PAGE_BY_PATH.has(route), `missing SEO entry for ${route}`);
    if (route !== "/") {
      assert.ok(
        existsSync(join(appDir, route, "layout.tsx")),
        `missing SEO layout for ${route}`
      );
    }
  }
  for (const entry of SEO_PAGES) {
    assert.ok(routes.includes(entry.path), `registry route has no page: ${entry.path}`);
  }
});

test("registry entries are unique and complete", () => {
  assert.equal(new Set(SEO_PAGES.map((entry) => entry.path)).size, SEO_PAGES.length);
  for (const entry of SEO_PAGES) {
    assert.ok(entry.title.length >= 3, entry.path);
    assert.ok(entry.description.length >= 50, `${entry.path} description too short`);
    assert.ok(entry.description.length <= 220, `${entry.path} description too long`);
    assert.ok(entry.keywords.length >= 3, entry.path);
    assert.ok(entry.priority > 0 && entry.priority <= 1, entry.path);
  }
});

test("public metadata has canonical and social cards; private is noindex", () => {
  const bestBids = pageMetadata("/best-bids");
  assert.equal(bestBids.alternates?.canonical, "/best-bids");
  assert.equal(
    (bestBids.openGraph as { url?: string })?.url,
    "https://grainbids.com/best-bids"
  );
  assert.equal(
    (bestBids.twitter as { card?: string })?.card,
    "summary_large_image"
  );

  for (const path of PRIVATE_PATHS) {
    const metadata = pageMetadata(path);
    assert.equal(
      (metadata.robots as { index?: boolean })?.index,
      false,
      `${path} must be noindex`
    );
  }
  assert.ok(PRIVATE_PATHS.includes("/account"));
  assert.ok(!PRIVATE_PATHS.includes("/best-bids"));
});

test("structured data covers webpage, dataset, breadcrumb, and home app", () => {
  const wasde = pageJsonLd("/research/wasde") as {
    "@graph": Array<Record<string, unknown>>;
  };
  assert.equal(wasde["@graph"][0]["@type"], "Dataset");
  assert.equal(wasde["@graph"][1]["@type"], "BreadcrumbList");

  const home = pageJsonLd("/") as { "@graph": Array<Record<string, unknown>> };
  assert.ok(home["@graph"].some((node) => node["@type"] === "WebApplication"));

  const county = breadcrumbJsonLd(
    "/research/acreage/IOWA/POLK",
    "Polk County, Iowa Acreage"
  ) as { itemListElement: Array<{ name: string; item: string }> };
  assert.deepEqual(
    county.itemListElement.map((item) => item.name),
    ["Home", "Research", "Planted Acreage by County", "Polk County, Iowa Acreage"]
  );
});
