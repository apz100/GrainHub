"""GrainWiz (Quebec) daily province-average cash prices — own-company API.

GrainWiz (grainwiz.com) publishes a daily "Valeur moyenne au
Québec ($CAD / Tonne métrique)" — the average cash-equivalent
price for corn, soybeans and feed wheat, immediate delivery.
The homepage table is JS-loaded from Grainwiz's own API host:

    GET https://plus.grainwiz.com/api/MarketPrice/Local/LastPriceWithVariationsAll

Verified live 2026-11-29: HTTP 200, no auth, 3 items dated
2026-11-27 (Maïs 253.02, Soya 607.41, Blé fourrager 293.64
$CAD/t). ``plus.grainwiz.com`` is Grainwiz's own subdomain —
its own API host, the same own-domain rule as the Arthur
Companies' WordPress AJAX endpoint: the data is published by
Grainwiz on Grainwiz infrastructure. No Barchart/DTN host is
fetched, and no third-party feed is involved.

MODELLING — this is a PROVINCE AVERAGE, not a bid board
(price_kind "regional_average", migration 0024), and the rows
say so:
- ``location`` is "Quebec (province average)" — Grainwiz's own
  FAQ says the value "n'est pas un prix à un endroit précis"
  (it is not a price at a specific place). The average is built
  from confidential data of Quebec grain companies (published
  with permission as an average) plus a weekly survey of buyers
  and sellers — see grainwiz.com/industry/faq#q2.
- ``cash_price_mt`` is the published $CAD/t value, verbatim.
  ``cash_price`` ($/bu) is left for the ingestion conversion
  (same bushel-weight factors as every other $/t source).
- ``delivery_label`` is "Immediate delivery" (the site's
  "Livr. Imm." contract). There is no basis and no futures month
  — an average has neither — so both are None (the ingestion
  gate is relaxed for price_kind "regional_average").
- The API also returns open/high/low, the CBOT symbol (ZC/ZS/ZW)
  and a day ``variation``. None of those is stored: the variation
  is a change in the average itself (not a futures change), and
  day-over-day changes are computed by ingestion from prior
  snapshots. The update date (``miseAJourStr``) is carried in
  the adapter result notes.

Return shape (matches the other direct_dict collectors):
{"company", "location", "rows", "status", "notes"} where ``status``
is "ok" (averages found), "empty" (API answered but no usable
items) or "unsupported" (unexpected payload shape).
``location`` is "Quebec (province average)".
"""

from __future__ import annotations

from typing import Any

import requests

CONTACT_USER_AGENT = "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"

API_URL = "https://plus.grainwiz.com/api/MarketPrice/Local/LastPriceWithVariationsAll"
COMPANY = "GrainWiz"
CURRENCY = "CAD"
LOCATION = "Quebec (province average)"

# API "name" (French, as published) -> stored commodity name.
# Unknown names are kept as published — never translated on a guess.
COMMODITY_MAP = {
    "maïs": "Corn",
    "mais": "Corn",
    "soya": "Soybeans",
    "blé fourrager": "Feed Wheat",
}


def _money(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    cleaned = str(value).replace("$", "").replace(",", "").strip()
    if cleaned in ("", "-", "—", "--"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_grainwiz_json(
    data: Any,
    *,
    company: str = COMPANY,
    currency: str = CURRENCY,
) -> dict[str, Any]:
    """Parse the GrainWiz average-price JSON into normalized rows.

    ``data`` is the decoded JSON of GET ``API_URL`` (a list of
    items), so tests can use a recorded fixture without network.
    Returns {"company", "location", "rows", "status", "notes"};
    see the module docstring.
    """
    notes: list[str] = []
    if not isinstance(data, list):
        return {
            "company": company,
            "location": LOCATION,
            "rows": [],
            "status": "unsupported",
            "notes": notes + [f"unexpected payload: expected a JSON list, got {type(data).__name__}"],
        }
    rows: list[dict[str, Any]] = []
    skipped: list[str] = []
    update_dates: list[str] = []
    for item in data:
        if not isinstance(item, dict):
            skipped.append(f"non-object item: {item!r:.80}")
            continue
        raw_name = str(item.get("name") or "").strip()
        if not raw_name:
            skipped.append("item with no name")
            continue
        commodity = COMMODITY_MAP.get(raw_name.lower(), raw_name)
        price_mt = _money(item.get("lastPrice"))
        if price_mt is None:
            skipped.append(f"{raw_name}: no lastPrice")
            continue
        update_date = str(item.get("miseAJourStr") or "").strip()
        if update_date:
            update_dates.append(update_date)
        note_parts = [f"Quebec average, immediate delivery, updated {update_date}" if update_date else "Quebec average, immediate delivery"]
        symbol = str(item.get("symbol") or "").strip()
        if symbol:
            note_parts.append(f"underlying futures symbol {symbol}")
        rows.append(
            {
                "company": company,
                "location": LOCATION,
                "commodity": commodity,
                "delivery_month": None,
                "delivery_start": None,
                "delivery_end": None,
                "delivery_label": "Immediate delivery",
                "cash_price": None,
                "cash_price_mt": price_mt,
                "basis": None,
                "futures_price": None,
                "futures_month": None,
                "futures_change": None,
                "change": None,
                "currency": currency,
                "unit": "$/t",
                "price_kind": "regional_average",
                "note": "; ".join(note_parts),
            }
        )
    if skipped:
        notes.append(f"skipped {len(skipped)} item(s): " + "; ".join(skipped))
    if update_dates:
        notes.append(f"price date(s): {', '.join(sorted(set(update_dates)))}")
    if not rows:
        return {
            "company": company,
            "location": LOCATION,
            "rows": [],
            "status": "empty",
            "notes": notes + ["API answered but no average rows parsed"],
        }
    notes.append(f"{len(rows)} Quebec average(s)")
    return {"company": company, "location": LOCATION, "rows": rows, "status": "ok", "notes": notes}


def fetch_grainwiz_json(url: str = API_URL, timeout: int = 30) -> Any:
    """One polite GET of the GrainWiz average-price API."""
    response = requests.get(
        url, headers={"User-Agent": CONTACT_USER_AGENT}, timeout=timeout
    )
    response.raise_for_status()
    return response.json()


def fetch_grainwiz() -> dict[str, Any]:
    """Fetch the GrainWiz Quebec averages from its own API.

    Verified live 2026-11-29: HTTP 200, 3 averages dated
    2026-11-27 (Corn 253.02, Soybeans 607.41, Feed Wheat 293.64
    $CAD/t).
    """
    return parse_grainwiz_json(fetch_grainwiz_json())
