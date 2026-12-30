/**
 * Compact vs full company display names (Adam, 2026-12-28).
 *
 * Rule: shorten where spacing needs it — bid rows, search results,
 * market board, best-bids lists — and use the full name only where
 * spacing allows, e.g. a company directory heading. "LAC" in tight
 * rows, "London Agricultural Commodities" in spacious headings.
 * Identity/grouping keeps the full name; this is display-only.
 *
 * API mirror: apps/api/app/services/company_display.py — keep in sync.
 */
const COMPACT_COMPANY_NAMES: Record<string, string> = {
  "london agricultural commodities": "LAC",
  "london ag commodities": "LAC",
  lac: "LAC",
  "richardson international": "Richardson Intl", // Adam Dec 29
  "tennessee valley commodities": "TVC", // Adam Dec 29
  tvc: "TVC",
};

const FULL_COMPANY_NAMES: Record<string, string> = {
  lac: "London Agricultural Commodities",
  "london ag commodities": "London Agricultural Commodities",
  "london agricultural commodities": "London Agricultural Commodities",
  "richardson intl": "Richardson International",
  "richardson international": "Richardson International",
  tvc: "Tennessee Valley Commodities",
  "tennessee valley commodities": "Tennessee Valley Commodities",
};

/** Tight-row display name: LAC, Coop (not Cooperative). */
export function compactCompanyName(name: string): string;
export function compactCompanyName(name: null | undefined): null;
export function compactCompanyName(
  name: string | null | undefined
): string | null {
  if (!name) return null;
  const compact = COMPACT_COMPANY_NAMES[name.trim().toLowerCase()];
  if (compact) return compact;
  return name.replace(/\bCo-?operative\b/gi, "Coop");
}

/** Spacious-heading display name: London Agricultural Commodities. */
export function fullCompanyName(name: string): string;
export function fullCompanyName(name: null | undefined): null;
export function fullCompanyName(
  name: string | null | undefined
): string | null {
  if (!name) return null;
  return FULL_COMPANY_NAMES[name.trim().toLowerCase()] ?? name;
}
