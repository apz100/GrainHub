"""Prairie provincial weekly price tables (SK / AB / MB).

The three Prairie agriculture departments each publish a weekly
price table. These are provincial/regional quotes, NOT
per-elevator bids: every row is price_kind "regional_average"
(migration 0024), location labels say so, and there is no basis
or futures month. They fill the crops PDQ's daily regional
table misses (lentils, chickpeas, flax, oats, feed barley,
mustard, canary seed, corn, soybeans).

SASKATCHEWAN — Saskatchewan's Dashboard, "Grain and Specialty
Crop Prices": one page per crop at dashboard.saskatchewan.ca/
agriculture/grain-and-specialty-crop-prices/<slug>. Each page
embeds an ``indicator-payload`` JSON script whose ``export``
block carries the full weekly series (header names the unit:
$/tonne, $/cwt or $/bu). The adapter reads the latest dated row
of each series. Verified live 2026-12-17: 10 crop pages, latest
week Dec 16, 2026, 22 series (wheat x4 incl. durum + feed,
lentils x5, peas x3, mustard x3, chickpeas x2, canola, flax,
oats, feed barley, canary seed). $/cwt is converted to $/t at
22.0462 cwt/t and the published figure kept in the note;
$/bu peas keep cash_price and let ingestion infer $/t.

ALBERTA — Weekly Crop Market Review (Alberta Agriculture and
Irrigation), a one-page weekly PDF on open.alberta.ca. The
adapter discovers the newest PDF through the open-data CKAN
package API (the publication id changes by year, so it searches
by title for the current year, falling back to the previous
year in early January) and parses two sections only: ELEVATOR
BIDS (delivered, Central = Calgary-to-Edmonton / South, $/t,
this week vs last week) and SPECIAL CROP CASH BIDS (basis
delivered plant, $/t + $/bu or $/lb). Futures tables, U.S. cash
markets and the feed-grain bid RANGES are not parsed (ranges
are not a price). Verified live 2026-12-17: Dec 11, 2026 issue,
8 elevator bids + 10 special-crop bids.

MANITOBA — Grain and Oilseed Prices (Manitoba Agriculture),
weekly PDF linked from the current-year page on gov.mb.ca. Only
the OPEN MARKET table is parsed (farmer's net cash return at a
Winnipeg elevator, $/bu + $/t + weekly change); the closing
futures tables on page 2 are not cash prices and are skipped.
Canola meal is skipped: it has no bushel, so ingestion's
$/t -> $/bu inference would invent one. Verified live
2026-12-17: Dec 11, 2026 issue, 11 rows.

Return shape matches the other direct_dict collectors:
{"company", "location", "rows", "status", "notes"}.
"""

from __future__ import annotations

import io
import json
import re
from datetime import date
from typing import Any

import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"}
CURRENCY = "CAD"
CWT_PER_TONNE = 22.0462


def _row(company, location, commodity, *, cash_price=None, cash_price_mt=None,
         change=None, unit="$/t", note=""):
    return {
        "company": company,
        "location": location,
        "commodity": commodity,
        "delivery_month": None,
        "delivery_start": None,
        "delivery_end": None,
        "delivery_label": "Spot",
        "cash_price": cash_price,
        "cash_price_mt": cash_price_mt,
        "basis": None,
        "futures_price": None,
        "futures_month": None,
        "futures_change": None,
        "change": change,
        "currency": CURRENCY,
        "unit": unit,
        "price_kind": "regional_average",
        "note": note,
    }


def _result(company, location, rows, notes):
    if not rows:
        return {"company": company, "location": location, "rows": [],
                "status": "empty", "notes": notes + ["no rows parsed"]}
    notes.append(f"{len(rows)} regional average(s)")
    return {"company": company, "location": location, "rows": rows,
            "status": "ok", "notes": notes}


def _get(url: str, timeout: int = 60) -> requests.Response:
    response = requests.get(url, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return response


# ---------------------------------------------------------------- Saskatchewan

SASK_COMPANY = "Saskatchewan Agriculture"
SASK_LOCATION = "Saskatchewan (province average)"
SASK_BASE = "https://dashboard.saskatchewan.ca/agriculture/grain-and-specialty-crop-prices/"
SASK_SLUGS = ["barley", "canary-seed", "canola", "chickpeas", "field-peas",
              "flax", "lentils", "mustard", "oats", "wheat"]

# Dashboard series label (unit stripped) -> stored commodity.
SASK_SERIES = {
    "barley feed": "Feed Barley",
    "canada canary seed": "Canary Seed",
    "canola 1can": "Canola",
    "chickpeas 1cw - kabuli 9mm": "Chickpeas — Kabuli",
    "chickpeas 1cw - desi": "Chickpeas — Desi",
    "field peas 1can - yellow": "Yellow Peas",
    "field peas 1can - green": "Green Peas",
    "field peas 1can - feed": "Feed Peas",
    "flax 1can": "Flax",
    "lentils small red": "Lentils — Small Red",
    "lentils large green": "Lentils — Large Green",
    "lentils small green": "Lentils — Small Green",
    "lentils medium green": "Lentils — Medium Green",
    "lentils french green": "Lentils — French Green",
    "mustard 1can - yellow": "Mustard — Yellow",
    "mustard 1can - brown": "Mustard — Brown",
    "mustard 1can - oriental": "Mustard — Oriental",
    "oats 2cw": "Oats",
    "1cwrs": "Wheat — CWRS",
    "1crsred": "Wheat — CRS",
    "1cwad": "Durum",
    "cw feed": "Feed Wheat",
}

_HEADER_RE = re.compile(r"^(.*?)\s*\(\$ per (tonne|cwt|bu)\)\s*$", re.IGNORECASE)


def parse_saskatchewan_payload(payload: dict[str, Any], slug: str) -> list[dict[str, Any]]:
    """Latest dated row of every series in one dashboard payload."""
    export = (payload.get("data") or {}).get("export") or {}
    header = export.get("header") or []
    data = export.get("data") or []
    if len(header) < 2 or not data:
        return []
    latest = None
    for entry in reversed(data):
        if entry and any(v is not None for v in entry[1:]):
            latest = entry
            break
    if latest is None:
        return []
    as_of = str(latest[0]).replace("/", "-")
    rows = []
    for index, label in enumerate(header[1:], start=1):
        if index >= len(latest) or latest[index] is None:
            continue
        match = _HEADER_RE.match(str(label).strip())
        if not match:
            continue
        name, unit = match.group(1).strip(), match.group(2).lower()
        commodity = SASK_SERIES.get(re.sub(r"\s+", " ", name).lower())
        if commodity is None:
            continue
        value = float(latest[index])
        note = (f"Saskatchewan weekly average ({name}), week of {as_of}; "
                f"published ${value:,.2f}/{unit}")
        if unit == "tonne":
            rows.append(_row(SASK_COMPANY, SASK_LOCATION, commodity,
                             cash_price_mt=value, note=note))
        elif unit == "cwt":
            rows.append(_row(SASK_COMPANY, SASK_LOCATION, commodity,
                             cash_price_mt=round(value * CWT_PER_TONNE, 2),
                             note=note + f", converted at {CWT_PER_TONNE} cwt/t"))
        else:  # $/bu: ingestion infers $/t from the bushel weight
            rows.append(_row(SASK_COMPANY, SASK_LOCATION, commodity,
                             cash_price=value, unit="$/bu", note=note))
    return rows


def parse_saskatchewan_html(html: str, slug: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    script = soup.find("script", id="indicator-payload")
    if script is None or not script.string:
        return []
    try:
        payload = json.loads(script.string)
    except json.JSONDecodeError:
        return []
    return parse_saskatchewan_payload(payload, slug)


def fetch_saskatchewan_weekly() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    notes: list[str] = []
    for slug in SASK_SLUGS:
        try:
            parsed = parse_saskatchewan_html(_get(SASK_BASE + slug).text, slug)
        except requests.RequestException as exc:
            notes.append(f"{slug}: fetch failed ({exc.__class__.__name__})")
            continue
        if not parsed:
            notes.append(f"{slug}: no series parsed")
        rows.extend(parsed)
    return _result(SASK_COMPANY, SASK_LOCATION, rows, notes)


# --------------------------------------------------------------------- Alberta

ALBERTA_COMPANY = "Alberta Agriculture"
ALBERTA_CKAN = "https://open.alberta.ca/api/3/action/package_search"

_ALBERTA_ELEVATOR = {
    "FEED WHEAT": "Feed Wheat",
    "FEED OATS": "Oats",
    "FEED BARLEY": "Feed Barley",
    "FLAXSEED": "Flax",
    "CANOLA": "Canola",
    "DURUM": "Durum",
    "SWS WHEAT": "Wheat — SWS",
    "CPS": "Wheat — CPS",
}
_ALBERTA_SPECIAL = {
    "PEA GREEN #2 OR BETTER": "Green Peas",
    "PEA FEED": "Feed Peas",
    "PEA LARGE YELLOW #2 OR BETTER": "Yellow Peas",
    "FABABEAN": "Fababeans",
    "LENTILS #1 LAIRD": "Lentils — Laird",
    "LENTILS #1 ESTON": "Lentils — Eston",
    "LENTILS #1 RED": "Lentils — Red",
    "MUSTARD #1 YELLOW": "Mustard — Yellow",
    "MUSTARD #1 BROWN": "Mustard — Brown",
    "MUSTARD #1 ORIENTAL": "Mustard — Oriental",
}
# The PDF is two columns; layout text interleaves them. Elevator
# and special-crop rows live in the right column, so anchor on
# the known row labels and take the trailing numbers on the line.
_ELEVATOR_RE = re.compile(
    r"(FEED WHEAT|FEED OATS|FEED BARLEY|FLAXSEED|CANOLA|DURUM|SWS WHEAT|CPS)"
    r"\s+-\*?(Central|South)\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s*$"
)
_SPECIAL_RE = re.compile(
    r"(PEA\s+GREEN #2 OR BETTER|FEED|LARGE YELLOW #2 OR BETTER|FABABEAN|"
    r"LENTILS\s+#1 LAIRD|#1 ESTON|#1 RED|MUSTARD\s+#1 YELLOW|#1 BROWN|#1 ORIENTAL)"
    r"\s+([\d,]+\.\d{2})\s+([\d.]+)\s+([\d.]+)\s*$"
)
_SPECIAL_CONTEXT = {"FEED": "PEA FEED", "LARGE YELLOW #2 OR BETTER": "PEA LARGE YELLOW #2 OR BETTER",
                    "#1 ESTON": "LENTILS #1 ESTON", "#1 RED": "LENTILS #1 RED",
                    "#1 BROWN": "MUSTARD #1 BROWN", "#1 ORIENTAL": "MUSTARD #1 ORIENTAL"}


def parse_alberta_text(text: str) -> dict[str, Any]:
    """Parse the Weekly Crop Market Review layout text."""
    notes: list[str] = []
    as_of = None
    match = re.search(r"ELEVATOR BIDS \(CDN \$/TONNE\) on (\w{3} \d{1,2}/\d{4})", text)
    if match:
        as_of = match.group(1)
        notes.append(f"elevator bids on {as_of}")
    rows: list[dict[str, Any]] = []
    in_special = False
    for line in text.splitlines():
        if "SPECIAL CROP CASH BIDS" in line:
            in_special = True
            special_as_of = re.search(r"on (\w{3} \d{1,2}/\d{4})", line)
            if special_as_of:
                notes.append(f"special crop cash bids on {special_as_of.group(1)}")
            continue
        if "US CASH MARKETS" in line:
            in_special = False
        if not in_special:
            hit = _ELEVATOR_RE.search(line)
            if hit:
                label, area, this_week, last_week = hit.groups()
                value, prior = float(this_week.replace(",", "")), float(last_week.replace(",", ""))
                rows.append(_row(
                    ALBERTA_COMPANY,
                    f"{area} Alberta (regional elevator bids)",
                    _ALBERTA_ELEVATOR[label],
                    cash_price_mt=value,
                    change=round(value - prior, 2),
                    note=(f"Alberta weekly elevator bid, delivered {area} Alberta"
                          + (f", {as_of}" if as_of else "")
                          + f"; last week ${prior:,.2f}/t"),
                ))
                continue
        if in_special:
            hit = _SPECIAL_RE.search(line)
            if hit:
                label, per_tonne, per_unit, _year_ago = hit.groups()
                label = re.sub(r"\s+", " ", label)
                label = _SPECIAL_CONTEXT.get(label, label)
                commodity = _ALBERTA_SPECIAL.get(label)
                if commodity is None:
                    continue
                rows.append(_row(
                    ALBERTA_COMPANY,
                    "Alberta (regional special crop cash bids)",
                    commodity,
                    cash_price_mt=float(per_tonne.replace(",", "")),
                    note=(f"Alberta weekly special crop cash bid ({label.title()}), "
                          f"basis delivered plant; published ${per_unit} "
                          f"{'per lb' if commodity.startswith(('Lentils', 'Mustard')) else 'per bu'}"),
                ))
    location = rows[0]["location"] if rows else "Central Alberta (regional elevator bids)"
    return _result(ALBERTA_COMPANY, location, rows, notes)


def _alberta_latest_pdf_url(year: int) -> str | None:
    result = requests.get(
        ALBERTA_CKAN,
        params={"q": f'title:"Weekly crop market review [{year}]"', "rows": 5},
        headers=HEADERS, timeout=30,
    )
    result.raise_for_status()
    packages = result.json().get("result", {}).get("results", [])
    for package in packages:
        if package.get("title", "").strip().lower() != f"weekly crop market review [{year}]":
            continue
        pdfs = [r for r in package.get("resources", [])
                if str(r.get("format", "")).upper() == "PDF" and r.get("url")]
        if pdfs:
            # Resources are newest-first in the catalogue.
            return pdfs[0]["url"]
    return None


def fetch_alberta_weekly() -> dict[str, Any]:
    year = date.today().year
    url = _alberta_latest_pdf_url(year) or _alberta_latest_pdf_url(year - 1)
    if url is None:
        return {"company": ALBERTA_COMPANY, "location": None, "rows": [],
                "status": "unsupported",
                "notes": ["no Weekly Crop Market Review package found on open.alberta.ca"]}
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(_get(url).content))
    text = "\n".join((page.extract_text(extraction_mode="layout") or "")
                     for page in reader.pages)
    result = parse_alberta_text(text)
    result["notes"].insert(0, f"pdf: {url}")
    return result


# -------------------------------------------------------------------- Manitoba

MANITOBA_COMPANY = "Manitoba Agriculture"
MANITOBA_LOCATION = "Manitoba (weekly average, Winnipeg elevator)"
MANITOBA_PAGE = ("https://www.gov.mb.ca/agriculture/markets-and-statistics/"
                 "crop-statistics/grains-oilseeds-market-prices-current-year.html")

_MANITOBA_ROWS = {
    ("Wheat", "Western Red Spring"): "Wheat — CWRS",
    ("Wheat", "Northern Hard Red"): "Wheat — Northern Hard Red",
    ("Wheat", "Red Winter"): "Wheat — Red Winter",
    ("Wheat", "Special Purpose (Low Vomi)"): "Wheat — Special Purpose",
    ("Barley", "#1CW"): "Barley",
    ("Flaxseed", "#1CW"): "Flax",
    ("Canola", "#1CR"): "Canola",
    ("Peas", "#2 Yellow"): "Yellow Peas",
    ("Corn", "#2"): "Corn",
    ("Oats", "#2CW"): "Oats",
    ("Soybeans", ""): "Soybeans",
}
_MANITOBA_RE = re.compile(
    r"^(Wheat|Barley|Flaxseed|Canola|Peas|Corn|Oats|Soybeans)\s+"
    r"(.*?)\s+([\d.]+)\s+([\d,]+\.\d{2})\s+(-?[\d.]+)\s+([\d,]+\.\d{2})\s*$"
)


def parse_manitoba_text(text: str) -> dict[str, Any]:
    """Parse the OPEN MARKET table; futures tables are skipped."""
    notes: list[str] = []
    as_of = None
    match = re.search(r"Grain and Oilseed Prices\s+([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    if match:
        as_of = match.group(1)
        notes.append(f"prices as of {as_of}")
    rows: list[dict[str, Any]] = []
    in_open_market = False
    for line in text.splitlines():
        if line.strip().startswith("OPEN MARKET"):
            in_open_market = True
            continue
        if in_open_market and ("CLOSING FUTURES" in line or "Canola Meal" in line):
            if "Canola Meal" in line:
                notes.append("canola meal skipped (no bushel for $/t -> $/bu inference)")
                continue
            break
        if not in_open_market:
            continue
        hit = _MANITOBA_RE.match(line.strip())
        if not hit:
            continue
        crop, grade, per_bu, per_tonne, weekly_change, _year_ago = hit.groups()
        commodity = _MANITOBA_ROWS.get((crop, grade.strip()))
        if commodity is None:
            notes.append(f"skipped unknown row: {crop} {grade}".strip())
            continue
        rows.append(_row(
            MANITOBA_COMPANY, MANITOBA_LOCATION, commodity,
            cash_price=float(per_bu),
            cash_price_mt=float(per_tonne.replace(",", "")),
            change=float(weekly_change),
            note=(f"Manitoba weekly open-market price ({crop} {grade}), "
                  f"farmer net cash return at Winnipeg elevator"
                  + (f", {as_of}" if as_of else "")),
        ))
    return _result(MANITOBA_COMPANY, MANITOBA_LOCATION, rows, notes)


def fetch_manitoba_weekly() -> dict[str, Any]:
    soup = BeautifulSoup(_get(MANITOBA_PAGE, timeout=30).text, "html.parser")
    pdf_url = None
    for anchor in soup.find_all("a", href=True):
        if "Grain and Oilseed Prices" in anchor.get_text() and anchor["href"].endswith(".pdf"):
            pdf_url = requests.compat.urljoin(MANITOBA_PAGE, anchor["href"])
            break
    if pdf_url is None:
        return {"company": MANITOBA_COMPANY, "location": MANITOBA_LOCATION, "rows": [],
                "status": "unsupported",
                "notes": [f"no Grain and Oilseed Prices PDF linked from {MANITOBA_PAGE}"]}
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(_get(pdf_url).content))
    text = "\n".join((page.extract_text(extraction_mode="layout") or "")
                     for page in reader.pages)
    result = parse_manitoba_text(text)
    result["notes"].insert(0, f"pdf: {pdf_url}")
    return result
