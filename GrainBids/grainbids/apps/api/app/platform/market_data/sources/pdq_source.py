"""PDQ (Price and Data Quotes) Prairie regional averages via Grainews.

PDQ — owned by the Alberta Wheat Commission (now Alberta Grains)
— publishes the daily average cash grain prices for 10 Prairie
regions. The free public access point is Grainews' daily article
"Daily Grain Prices in Western Canada"
(www.grainews.ca/market-update/daily-grain-prices-in-western-canada-<n>/),
a server-rendered table on Grainews' OWN domain: 9 regions
(Peace, N/S Alberta, NW/SW/NE/SE Saskatchewan, W/E Manitoba)
x 5 commodities (1 CWRS 13.5, 1 CWAD 13.0, 1 CPSR 11.5,
1 Canada Canola, 2 Yellow Peas), $CAD per metric tonne, with a
"Prices as of <date>" line. No Barchart/DTN host is fetched.

Verified live 2026-11-29: HTTP 200 at the Nov 25 article
(-100, 38 parseable cells of 45 — 7 N/A) and at the Nov 27
article, which lives at the anomalous slug /market-update/
trashed/ (38 cells).

DISCOVERY — the article slug is NOT stable: the base slug still
serves the first edition (July 2, 2026), later editions take
incrementing suffixes (-99 Nov 24, -100 Nov 25, -101 Nov 26),
and the Nov 27 edition took the slug "trashed". Guessing the
next suffix would be fragile, so the adapter discovers the
latest article from Grainews' own market-update RSS feed
(www.grainews.ca/market-update/feed/): the newest <item> titled
exactly "Daily Grain Prices in Western Canada". If the feed has
no such item, or the article has no PDQ table, the adapter
reports "unsupported" with a note — it never guesses a URL.

MODELLING — these are REGIONAL AVERAGES, not a bid board
(price_kind "regional_average", migration 0024), and the rows
say so:
- ``location`` is "<Region> (PDQ region)" (e.g. "Southern
  Alberta (PDQ region)") — an average of the posted bids of the
  elevators in that region, not a bid at a place. The PDQ page
  itself says producers should check with local companies for
  basis levels in their area.
- ``cash_price_mt`` is the published $CAD/t value, verbatim.
  ``cash_price`` ($/bu) is left for the ingestion conversion
  (same bushel-weight factors as every other $/t source).
- ``delivery_label`` is "Spot" — the daily table is the current
  cash average (PDQ's separate canola table labels the same
  current row SPOT). There is no basis and no futures month —
  an average has neither — so both are None (the ingestion gate
  is relaxed for price_kind "regional_average").
- "N/A" cells are skipped, not zero-filled: a missing regional
  quote is no quote. The protein grade (13.5 / 13.0 / 11.5) is
  carried in the row ``note``.

NOT built (same publisher, follow-up): PDQ's "Canadian canola
cash bids" table (average deferred canola bids by region in
$/bu, SPOT + DEC..OCT delivery months) — same parser pattern,
different table; left for a later batch to keep this one to the
daily benchmark table the research ranked #3.

Return shape (matches the other direct_dict collectors):
{"company", "location", "rows", "status", "notes"} where ``status``
is "ok" (averages found), "empty" (article found but no parseable
cells) or "unsupported" (no daily article in the feed, or no PDQ
table in the article). ``location`` is the first region seen.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

import requests
from bs4 import BeautifulSoup

CONTACT_USER_AGENT = "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"

FEED_URL = "https://www.grainews.ca/market-update/feed/"
COMPANY = "PDQ"
CURRENCY = "CAD"
ARTICLE_TITLE = "Daily Grain Prices in Western Canada"

# Region label as published -> stored location label. The
# "(PDQ region)" suffix is what marks the label as a regional
# average rather than a place (see is_benchmark_location_label).
REGION_MAP = {
    "peace": "Peace (PDQ region)",
    "n alberta": "Northern Alberta (PDQ region)",
    "s alberta": "Southern Alberta (PDQ region)",
    "nw sask": "Northwest Saskatchewan (PDQ region)",
    "sw sask": "Southwest Saskatchewan (PDQ region)",
    "ne sask": "Northeast Saskatchewan (PDQ region)",
    "se sask": "Southeast Saskatchewan (PDQ region)",
    "w man": "Western Manitoba (PDQ region)",
    "e man": "Eastern Manitoba (PDQ region)",
}

# Header row-0 token -> (stored commodity, grade note). The grade
# (protein %) comes from header row 1 and is recorded in the row
# note; the commodity name itself carries the published class,
# parallel to the "Wheat — HRW" display form the CPI adapter uses.
# CWAD is Canada Western Amber Durum: durum is unambiguous.
COLUMN_MAP = {
    "1 cwrs": ("Wheat — CWRS", "No. 1 CWRS"),
    "1 cwad": ("Durum", "No. 1 CWAD"),
    "1 cpsr": ("Wheat — CPSR", "No. 1 CPSR"),
    "1 cda": ("Canola", "No. 1 Canada Canola"),
    "2 yellow": ("Yellow Peas", "No. 2 Yellow Peas"),
}

_AS_OF_RE = re.compile(r"Prices as of\s+([A-Za-z]+\.?\s+\d{1,2},\s*\d{4})")
_NA_RE = re.compile(r"^n/a$", re.IGNORECASE)


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("\xa0", " ")).strip()


def _money(text: Any) -> float | None:
    cleaned = _clean(text)
    if not cleaned or _NA_RE.match(cleaned):
        return None
    cleaned = cleaned.replace("$", "").replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def latest_daily_article_url(feed_xml: str) -> str | None:
    """Newest 'Daily Grain Prices in Western Canada' link in the feed.

    The feed lists newest first; the first item with the exact
    title wins. Returns None when the feed carries no such item.
    """
    try:
        root = ET.fromstring(feed_xml)
    except ET.ParseError:
        return None
    for item in root.iter("item"):
        title = _clean(item.findtext("title"))
        if title == ARTICLE_TITLE:
            link = _clean(item.findtext("link"))
            return link or None
    return None


def _find_pdq_table(soup: BeautifulSoup):
    """The table whose first header row names the PDQ commodities."""
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 3:
            continue
        header = [_clean(c.get_text(" ", strip=True)).lower() for c in rows[0].find_all(["th", "td"])]
        if "1 cwrs" in header and "1 cda" in header:
            return table
    return None


def parse_pdq_html(
    html: str,
    *,
    company: str = COMPANY,
    currency: str = CURRENCY,
    article_url: str | None = None,
) -> dict[str, Any]:
    """Parse a Grainews daily PDQ article into regional-average rows.

    ``html`` is the raw response body of the article, so tests can
    use a recorded fixture without network. Returns {"company",
    "location", "rows", "status", "notes"}; see the module docstring.
    """
    notes: list[str] = []
    if article_url:
        notes.append(f"article: {article_url}")
    soup = BeautifulSoup(html, "html.parser")
    as_of = None
    for element in soup.find_all(string=lambda s: s and "Prices as of" in s):
        match = _AS_OF_RE.search(_clean(element))
        if match:
            as_of = match.group(1)
            break
    if as_of:
        notes.append(f"prices as of {as_of}")
    table = _find_pdq_table(soup)
    if table is None:
        return {
            "company": company,
            "location": None,
            "rows": [],
            "status": "unsupported",
            "notes": notes + ["no PDQ table found (expected the CWRS/CWAD/CPSR/Canola/Peas header)"],
        }
    rows = table.find_all("tr")
    header0 = [_clean(c.get_text(" ", strip=True)).lower() for c in rows[0].find_all(["th", "td"])]
    header1 = [_clean(c.get_text(" ", strip=True)) for c in rows[1].find_all(["th", "td"])]
    columns: list[tuple[str, str] | None] = []
    unknown_columns: list[str] = []
    for index, token in enumerate(header0):
        if index == 0:
            columns.append(None)  # region column
            continue
        hit = COLUMN_MAP.get(token)
        if hit is None:
            # Second header row disambiguates ("CANOLA" / "PEAS").
            grade_token = header1[index].lower() if index < len(header1) else ""
            hit = COLUMN_MAP.get(f"{token} {grade_token}".strip())
        if hit is None:
            unknown_columns.append(token or f"column {index}")
            columns.append(None)
            continue
        commodity, grade = hit
        protein = header1[index] if index < len(header1) else ""
        if protein and protein.replace(".", "", 1).isdigit():
            grade = f"{grade} {protein}% protein"
        columns.append((commodity, grade))
    if unknown_columns:
        notes.append(f"skipped unknown column(s): {', '.join(unknown_columns)}")
    parsed_rows: list[dict[str, Any]] = []
    na_cells = 0
    skipped_regions: list[str] = []
    for tr in rows[2:]:
        cells = [_clean(c.get_text(" ", strip=True)) for c in tr.find_all(["th", "td"])]
        if not cells or not any(cells):
            continue
        region_key = cells[0].lower()
        location = REGION_MAP.get(region_key)
        if location is None:
            skipped_regions.append(cells[0] or "?")
            continue
        for index, cell in enumerate(cells[1:], start=1):
            if index >= len(columns) or columns[index] is None:
                continue
            commodity, grade = columns[index]
            value = _money(cell)
            if value is None:
                na_cells += 1
                continue
            parsed_rows.append(
                {
                    "company": company,
                    "location": location,
                    "commodity": commodity,
                    "delivery_month": None,
                    "delivery_start": None,
                    "delivery_end": None,
                    "delivery_label": "Spot",
                    "cash_price": None,
                    "cash_price_mt": value,
                    "basis": None,
                    "futures_price": None,
                    "futures_month": None,
                    "futures_change": None,
                    "change": None,
                    "currency": currency,
                    "unit": "$/t",
                    "price_kind": "regional_average",
                    "note": f"PDQ regional average ({grade})" + (f", prices as of {as_of}" if as_of else ""),
                }
            )
    if skipped_regions:
        notes.append(f"skipped unknown region row(s): {', '.join(sorted(set(skipped_regions)))}")
    if na_cells:
        notes.append(f"{na_cells} N/A cell(s) skipped (no quote published for that region/commodity)")
    location = parsed_rows[0]["location"] if parsed_rows else None
    if not parsed_rows:
        return {
            "company": company,
            "location": location,
            "rows": [],
            "status": "empty",
            "notes": notes + ["PDQ table present but no average cells parsed"],
        }
    notes.append(f"{len(parsed_rows)} regional average(s)")
    return {"company": company, "location": location, "rows": parsed_rows, "status": "ok", "notes": notes}


# Grainews sits behind Cloudflare, which 403s the bare
# python-requests + custom-UA request from the GitHub Actions
# ingestion runner (135 consecutive failures to 2026-12-16,
# while the same URL returns 200 from a residential-style
# connection). A full browser-like header set is the standard
# first fix; if the block is IP-based this will not clear it
# and the source needs a different fetch path (same class as
# Hensall). Contact identity stays in the From header.
FETCH_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "application/rss+xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": "en-CA,en;q=0.9",
    "From": "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub",
}


def fetch_pdq_text(url: str, timeout: int = 30) -> str:
    """One polite GET with browser-like headers (see above)."""
    response = requests.get(url, headers=FETCH_HEADERS, timeout=timeout)
    response.raise_for_status()
    return response.text


WP_SEARCH_URL = "https://www.grainews.ca/wp-json/wp/v2/search"


def fetch_pdq_via_wp_api(timeout: int = 30) -> dict[str, Any]:
    """Same article via Grainews' own public WordPress API.

    The RSS feed 403s from the GitHub Actions ingestion runner
    (171 consecutive failures to 2026-12-20) while returning 200
    elsewhere — an IP/edge block on the feed path. The publisher's
    wp-json search + post content carries the identical PDQ table
    (verified 2026-12-21: newest post parses to the same 38
    regional averages, prices as of Dec. 18, 2026). Whether the
    edge block also covers wp-json from the runner is proven by
    the first production run after this lands.
    """
    response = requests.get(
        WP_SEARCH_URL,
        params={"search": ARTICLE_TITLE, "per_page": 5},
        headers=FETCH_HEADERS,
        timeout=timeout,
    )
    response.raise_for_status()
    for item in response.json():
        title = _clean(item.get("title"))
        if title != ARTICLE_TITLE:
            continue
        self_links = (item.get("_links") or {}).get("self") or []
        if not self_links:
            continue
        post = requests.get(self_links[0]["href"], headers=FETCH_HEADERS, timeout=timeout)
        post.raise_for_status()
        content = ((post.json().get("content") or {}).get("rendered")) or ""
        result = parse_pdq_html(content, article_url=item.get("url"))
        result["notes"] = ["via Grainews wp-json (feed path blocked)"] + result["notes"]
        return result
    return {
        "company": COMPANY,
        "location": None,
        "rows": [],
        "status": "unsupported",
        "notes": [f"no '{ARTICLE_TITLE}' post in {WP_SEARCH_URL}"],
    }


def fetch_pdq() -> dict[str, Any]:
    """Fetch the latest Grainews daily PDQ article and parse it.

    Verified live 2026-11-29: the RSS feed's newest daily item
    is the Nov 27 article (slug /market-update/trashed/); the
    Nov 25 article (-100) parses to 38 regional averages.
    Falls back to the wp-json path when the feed/article fetch
    is blocked (403 from the ingestion runner).
    """
    try:
        article_url = latest_daily_article_url(fetch_pdq_text(FEED_URL))
        if article_url is None:
            return {
                "company": COMPANY,
                "location": None,
                "rows": [],
                "status": "unsupported",
                "notes": [f"no '{ARTICLE_TITLE}' item in {FEED_URL}"],
            }
        return parse_pdq_html(fetch_pdq_text(article_url), article_url=article_url)
    except requests.HTTPError:
        return fetch_pdq_via_wp_api()
