"""London Agricultural Commodities (LAC) cash bids — Bushel board.

The old DTN AgHost portal (londonag-dtn.com) is dead at the backend:
verified 2026-12-17 it answers "There are no current Cash Bids to be
displayed" with an empty location select ("No Locations Listed").
That is why this source sat disabled from 2026-12-05 after 87
consecutive failures.

LAC's own site (londonag.com/bids/) now iframes a public Bushel
board at londonag.o.bushelsites.com/cash-bids. The main page carries
the location list in page JS (``["3707", "Charwen"], ...``) and each
location has a public per-location page
``/cashbidssingle-<id>?embed=y`` in the standard Bushel .cbmod
shape. Verified live 2026-12-17: 16 locations, 157 rows total, CAD,
corn / soybeans / wheat classes ("Wheat, HRS" etc., mapped in
bushel_source.COMMODITY_MAP), cash + basis + futures on every row.

Location labels are as published (partner/farm names such as
"Charwen", "Reesor - Lindsay") — no town is invented for them.

Return shape: direct_dict {company, location, rows, status, notes},
same as the other Bushel collectors.
"""

from __future__ import annotations

import re
from typing import Any

import requests

from app.platform.market_data.sources.bushel_source import (
    CONTACT_USER_AGENT,
    parse_bushel_html,
)

LAC_COMPANY = "London Agricultural Commodities"
LAC_BUSHEL_BASE = "https://londonag.o.bushelsites.com"
LAC_BUSHEL_URL = f"{LAC_BUSHEL_BASE}/cash-bids"

# Verified live 2026-12-17. Used only if runtime discovery from the
# main page finds nothing (shape change) — discovery is primary so
# new/removed locations are picked up without a code change.
FALLBACK_LOCATIONS: dict[str, str] = {
    "3707": "Charwen",
    "3773": "Greydafton",
    "3709": "Hallview",
    "3774": "Hasta",
    "3783": "L.F Mattice",
    "3711": "Munro",
    "3775": "Port Colborne",
    "3776": "Reesor - Lindsay",
    "3777": "Reesor - Port Perry",
    "3778": "Sandison",
    "3779": "Seed Solutions",
    "3784": "Shawridge Farms",
    "3780": "Tara Farms",
    "3781": "Thamesville",
    "3782": "Tupperville",
    "3710": "Van Kessel",
}

_LOCATION_PAIR_RE = re.compile(r'\[\s*"(\d{3,6})"\s*,\s*"([^"]{1,80})"\s*\]')


def discover_locations(html: str) -> dict[str, str]:
    """Location id -> published label from the main Bushel page JS.

    Only pairs whose id also appears as a CashBidsLocationID hidden
    input or in the verified fallback set are trusted when hidden
    inputs exist, so unrelated [id, label] JS arrays elsewhere on
    the page cannot invent locations. Falls back to the verified
    set when discovery finds nothing.
    """
    hidden_ids = set(re.findall(r'CashBidsLocationIDHf"\s+value="(\d+)"', html))
    found: dict[str, str] = {}
    for loc_id, label in _LOCATION_PAIR_RE.findall(html):
        label = label.strip()
        if not label:
            continue
        if hidden_ids and loc_id not in hidden_ids and loc_id not in FALLBACK_LOCATIONS:
            continue
        found.setdefault(loc_id, label)
    if not found:
        return dict(FALLBACK_LOCATIONS)
    for loc_id, label in FALLBACK_LOCATIONS.items():
        found.setdefault(loc_id, label)
    return found


def _get(url: str, timeout: int = 30) -> str:
    response = requests.get(
        url, headers={"User-Agent": CONTACT_USER_AGENT}, timeout=timeout
    )
    response.raise_for_status()
    return response.text


def fetch_lac_all() -> dict[str, Any]:
    """Fetch every LAC Bushel location; aggregate + dedupe rows."""
    notes: list[str] = []
    try:
        locations = discover_locations(_get(LAC_BUSHEL_URL))
    except Exception as exc:
        notes.append(f"location discovery failed ({exc}); using verified ids")
        locations = dict(FALLBACK_LOCATIONS)

    rows: list[dict[str, Any]] = []
    seen: set[tuple] = set()
    failures: list[str] = []
    for loc_id, label in locations.items():
        url = f"{LAC_BUSHEL_BASE}/cashbidssingle-{loc_id}?embed=y"
        try:
            result = parse_bushel_html(
                _get(url),
                company=LAC_COMPANY,
                currency="CAD",
                default_location=label,
            )
        except Exception as exc:
            failures.append(f"{label} ({loc_id}): {exc}")
            continue
        for row in result.get("rows", []):
            row = {**row, "company": LAC_COMPANY, "location": label}
            key = (
                row.get("location"),
                row.get("commodity"),
                row.get("delivery_month"),
                row.get("cash_price"),
                row.get("basis"),
                row.get("futures_month"),
            )
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)

    if failures:
        notes.append("location failures: " + "; ".join(failures))
    notes.append(
        f"{len(locations)} locations checked, {len(rows)} rows "
        "(public Bushel board behind londonag.com/bids/)"
    )
    return {
        "company": LAC_COMPANY,
        "location": rows[0]["location"] if rows else None,
        "rows": rows,
        "status": "ok" if rows else "empty",
        "notes": notes,
    }
