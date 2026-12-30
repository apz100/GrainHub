"""Compact vs full company display names (Adam, 2026-12-28).

Rule: shorten where spacing needs it — bid rows, search results,
market board, best-bids lists, email/report bid lines, social/card
labels — and use the full name only where spacing allows, e.g. a
company directory heading. "LAC" in tight rows, "London Agricultural
Commodities" in spacious headings. Identity/canonical records keep
the full name; this module is display-only.

Web mirror: apps/web/lib/company-display.ts — keep the maps in sync.
"""
from __future__ import annotations

import re

# full canonical name (casefolded) -> compact display name
COMPACT_COMPANY_NAMES: dict[str, str] = {
    "london agricultural commodities": "LAC",
    "london ag commodities": "LAC",
    "lac": "LAC",
    "richardson international": "Richardson Intl",  # Adam Dec 29
    "tennessee valley commodities": "TVC",  # Adam Dec 29
    "tvc": "TVC",
}

# compact/alias (casefolded) -> full display name
FULL_COMPANY_NAMES: dict[str, str] = {
    "lac": "London Agricultural Commodities",
    "london ag commodities": "London Agricultural Commodities",
    "london agricultural commodities": "London Agricultural Commodities",
    "richardson intl": "Richardson International",
    "richardson international": "Richardson International",
    "tvc": "Tennessee Valley Commodities",
    "tennessee valley commodities": "Tennessee Valley Commodities",
}

# Search tokens that should also match a company under another name:
# searching "LAC" or "London" finds London Agricultural Commodities
# rows even when the stored company/source carries the other form.
SEARCH_TOKEN_ALIASES: dict[str, tuple[str, ...]] = {
    "lac": ("London Agricultural Commodities", "lac"),
    "london": ("London Agricultural Commodities",),
    "tvc": ("Tennessee Valley Commodities", "tvc"),
}


def compact_company_name(name: str | None) -> str | None:
    """Tight-row display name: LAC, Coop (not Cooperative)."""
    if not name:
        return name
    compact = COMPACT_COMPANY_NAMES.get(str(name).strip().casefold())
    if compact:
        return compact
    return re.sub(r"\bCo-?operative\b", "Coop", str(name), flags=re.I)


def full_company_name(name: str | None) -> str | None:
    """Spacious-heading display name: London Agricultural Commodities."""
    if not name:
        return name
    return FULL_COMPANY_NAMES.get(str(name).strip().casefold(), str(name))


def company_display_names(name: str | None) -> tuple[str | None, str | None]:
    """(compact, full) pair for one company name."""
    return compact_company_name(name), full_company_name(name)
