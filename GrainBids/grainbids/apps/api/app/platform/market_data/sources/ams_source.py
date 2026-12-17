"""USDA AMS Market News daily state grain bid reports — PDF adapter.

AMS publishes a daily grain-bid report for 27 states/regions as a
PDF at https://www.ams.usda.gov/mnreports/ams_<id>.pdf (the
``.txt`` variant is retired and 404s). The authenticated v1.2
JSON API is NOT used: it needs the key as HTTP Basic
``base64(key:)`` and the credential flow cannot produce that
(the helper never sees the real key to encode it) — Basic+raw
401s, Bearer 403s, ``?api_key=`` 403s, all verified 2026-11-29.
The working path is the public v3.1 catalogue
(``/services/v3.1/public/listPublishedReports`` — 1,695 reports,
53 grain, 27 state bid reports, saved at
``~/workspace/grain-platform/ams-grain-reports-2026-11-29.json``)
plus these PDFs. No key is used anywhere in this module.

SCOPE — the 27 state/regional bid reports plus (2026-12-16
expansion) Louisiana/Texas Gulf export bids (ams_3147), Kansas
City wheat bids (ams_3223), National Daily Ethanol (ams_3617,
corn delivered ethanol plants by state), National Daily
Sunflower/Canola/Millet/Flaxseed (ams_2887, $/Cwt) and National
Organic Grain and Feedstuff (ams_3802, biweekly weighted
averages; Bid rows carry no average and are skipped, and the
$/Ton meal / $/Lb oil by-product tables are skipped — no $/bu
equivalent is invented for them). Barge terminal (ams_3043),
Pacific Northwest, Daily Grain Review, Daily Market Rates and
export inspections remain follow-ups.

MODELLING — these are STATE/REGIONAL AVERAGES, not per-elevator
bids (price_kind "regional_average", migration 0024), and the rows
say so:
- ``location`` is "<Region> (<Place> AMS <market>)" (e.g.
  "Southwest (Iowa AMS country elevators)") — the average of the
  bids posted in that region, not a bid at a place. The market
  (Country / Terminal / Mills and Processors / Barge Loading /
  Export Elevators / Livestock Feeding / FOB Warehouse) is part
  of the label because the same region appears under several
  markets at different prices — without it the rows would
  collapse on the composite key. A protein grade (Portland /
  Minneapolis wheat, e.g. 11.5%) is appended the same way
  ("Pacific Ports 11.5% (Portland, Oregon AMS export
  elevators)") because protein also separates otherwise
  identical keys. A blank region (Minneapolis terminal rows)
  falls back to the report place ("Minneapolis, Minnesota (AMS
  terminal elevators)").
- ``cash_price`` ($/bu) is the published "Average" column value
  — never the midpoint of the published price range. A range is
  not a price point (Johnston's precedent): a row with a price
  range but no Average is skipped, not midpointed. The range is
  carried in the row note.
- ``basis`` ($/bu, the GrainBids standard) is the midpoint of
  the published basis range when one is published, with the raw
  range in the note. Basis units come from the table header:
  "Basis (¢/Bu)" is cents, "Basis ($/Bu)" is dollars. There is
  no futures month — a basis range routinely spans two contracts
  (e.g. -33.00Z to -37.00H) — so ``futures_month`` is None (the
  ingestion gate is relaxed for "regional_average").
- ``delivery_label`` is the published delivery token ("Current",
  "Jan", "Sep - Nov", ...). ``delivery_start``/``delivery_end``
  resolve month tokens against the report date (a month strictly
  before the report month is next year, e.g. Jan after a November
  report is January next year; the report month itself is this
  year) so "Current" and "Jan" rows for the same
  region/commodity do not collapse on the composite key.
  "Current" rows have no start/end (spot).
- The "State Average Price" line (Iowa, Illinois, ...) is stored
  as one row per commodity at "<Place> (AMS state average)".
- "Futures Settlements" is parsed but NOT stored as cash rows: it
  is a futures table, not a cash price, and GrainHub has no futures
  feed wired. The parsed block is attached to the return dict as
  "settlements" (see ``parse_futures_settlements``) so the futures
  strip can read it — the cash parser never turns a settlement
  into a cash price.
- Currency is USD for every AMS report. Reports publish on
  weekdays only; on a state holiday the PDF URL still serves the
  last edition, so a holiday re-polls the same prices and the
  report date in the note shows it is stale. A missing PDF
  (HTTP error) raises — the run is marked failed and the last
  successful fetch stands; it never crashes the poll.

PDF TEXT EXTRACTION — pypdf (pure Python, pinned in
requirements.txt), ``extract_text(extraction_mode="layout")``,
which preserves the fixed-width columns these tables are laid
out in. Verified 2026-11-30 against pdftotext -layout on the
Iowa, Ohio and Portland PDFs: same column structure, same rows
(including the Minneapolis "Bid/Ask/Tra"+"de" split line, which
is re-joined before parsing). No system dependency, no workflow
change: the runner already installs requirements.txt. pypdf is
imported lazily inside the extractor so the pure parser (and
its tests) work without it.

PARSING — the tables are header-driven, not position-driven:
each table's header row ("Region/Location ... Price($/Bu) ...
Average Year Ago ... Freight Delivery") fixes the column
boundaries for the rows under it, so the Protein column, the
$/Bu vs $/Ton price unit and the ¢ vs $ basis unit are all read
from the table itself. A "$/Ton" table (Portland oats) is a US
short ton (2,000 lb) by AMS convention: the value is converted
to metric tonnes (x 1.10231) for ``cash_price_mt`` and to $/bu
at the standard bushel weight, with the published value kept in
the note. An unrecognised commodity header is kept as published
(never guessed) and listed in the notes; an unrecognised
sub-table is kept lowercased in the location label.

Return shape (matches the other direct_dict collectors):
{"company", "location", "rows", "status", "notes"} where
``status`` is "ok" (averages found), "empty" (PDF read but no
parseable rows) or "unsupported" (no commodity tables found).
``location`` is the first row's location. ``company`` is
"USDA AMS".
"""

from __future__ import annotations

import calendar
import io
import re
from datetime import date
from typing import Any

import requests

CONTACT_USER_AGENT = "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"

PDF_URL_TEMPLATE = "https://www.ams.usda.gov/mnreports/ams_{report_id}.pdf"
COMPANY = "USDA AMS"
CURRENCY = "USD"

# Adapter key -> report. Titles are the published report titles
# from the public v3.1 catalogue (2026-11-29 enumeration).
# "place" is the location-label place and the empty-region fallback.
REPORTS: dict[str, dict[str, Any]] = {
    "ams_arkansas": {"report_id": 2960, "title": "Arkansas Daily Grain Bids", "place": "Arkansas"},
    "ams_california": {"report_id": 3146, "title": "California Grain Bids", "place": "California"},
    "ams_colorado": {"report_id": 2912, "title": "Colorado Daily Grain Bids", "place": "Colorado"},
    "ams_illinois": {"report_id": 3192, "title": "Illinois Grain Bids", "place": "Illinois"},
    "ams_indiana": {"report_id": 3463, "title": "Indiana Grain Bids", "place": "Indiana"},
    "ams_iowa": {"report_id": 2850, "title": "Iowa Daily Cash Grain Bids", "place": "Iowa"},
    "ams_kansas": {"report_id": 2886, "title": "Kansas Daily Grain Bids", "place": "Kansas"},
    "ams_kentucky": {"report_id": 2892, "title": "Kentucky Daily Grain Bids", "place": "Kentucky"},
    "ams_maryland": {"report_id": 2714, "title": "Maryland Grain Bids", "place": "Maryland"},
    "ams_minneapolis": {"report_id": 3046, "title": "Minneapolis Daily Grain Report", "place": "Minneapolis, Minnesota"},
    "ams_mississippi": {"report_id": 2928, "title": "Mississippi Daily Grain Bids", "place": "Mississippi"},
    "ams_missouri": {"report_id": 2932, "title": "Missouri Daily Grain Bids", "place": "Missouri"},
    "ams_montana": {"report_id": 2771, "title": "Montana Daily Elevator Grain Bids", "place": "Montana"},
    "ams_nebraska": {"report_id": 3225, "title": "Nebraska Daily Elevator Grain Bids", "place": "Nebraska"},
    "ams_north_carolina": {"report_id": 3156, "title": "North Carolina Cash Grain Bids", "place": "North Carolina"},
    "ams_north_dakota": {"report_id": 3878, "title": "North Dakota Daily Grain Bids", "place": "North Dakota"},
    "ams_ohio": {"report_id": 2851, "title": "Ohio Daily Grain Bids", "place": "Ohio"},
    "ams_oklahoma": {"report_id": 3100, "title": "Oklahoma Daily Grain Bids", "place": "Oklahoma"},
    "ams_pennsylvania": {"report_id": 3091, "title": "Pennsylvania Grain Bids", "place": "Pennsylvania"},
    "ams_portland": {"report_id": 3148, "title": "Portland Daily Grain Bids", "place": "Portland, Oregon"},
    "ams_south_carolina": {"report_id": 2787, "title": "South Carolina Daily Grain Bids", "place": "South Carolina"},
    "ams_south_dakota": {"report_id": 3186, "title": "South Dakota Daily Grain Bids", "place": "South Dakota"},
    "ams_southern_minnesota": {"report_id": 3049, "title": "Southern Minnesota Daily Grain Bids", "place": "Southern Minnesota"},
    "ams_tennessee": {"report_id": 3088, "title": "Tennessee Daily Grain Bids", "place": "Tennessee"},
    "ams_texas": {"report_id": 2711, "title": "Texas Daily Grain Bids", "place": "Texas"},
    "ams_virginia": {"report_id": 3167, "title": "Virginia Daily Grain Bids", "place": "Virginia"},
    "ams_wyoming": {"report_id": 3239, "title": "Wyoming Daily Grain Bids", "place": "Wyoming"},
    # 2026-12-16 expansion: terminal/national reports, same
    # regional_average modelling (never homepage company bids).
    "ams_gulf_export": {"report_id": 3147, "title": "Louisiana and Texas Export Bids", "place": "Louisiana and Texas Gulf"},
    "ams_kansas_city_wheat": {"report_id": 3223, "title": "Kansas City Board of Trade Daily Wheat Bids", "place": "Kansas City, Missouri"},
    "ams_national_ethanol": {"report_id": 3617, "title": "National Daily Ethanol Report", "place": "National"},
    "ams_national_sunflower": {"report_id": 2887, "title": "National Daily Sunflower, Canola, Millet, and Flaxseed Report", "place": "National"},
    "ams_national_organic": {"report_id": 3802, "title": "National Organic Grain and Feedstuff Report", "place": "National"},
}

# Published commodity header (after stripping "US #1/#2" and
# "(Bulk)") -> stored commodity. Only unambiguous equivalences
# are mapped; anything else is kept as published (cleaned) and
# listed in the notes. "Milling" is a quality spec, not a class;
# "NS/DNS" is northern spring / dark northern spring, i.e. hard
# red spring wheat. Sorghum is 56 lb/bu — the same factor the
# ingestion $/t inference falls back to for it (corn), so the
# inferred $/t is exact, not approximate.
_COMMODITY_MAP = {
    "yellow corn": "Corn",
    "soybeans": "Soybeans",
    "soybean": "Soybeans",
    "sorghum": "Sorghum",
    "grain sorghum": "Sorghum",
    "hard red winter wheat": "HRW Wheat",
    "hard red spring wheat": "HRS Wheat",
    "milling hard red spring wheat": "HRS Wheat",
    "northern spring wheat": "HRS Wheat",
    "dark northern spring wheat": "HRS Wheat",
    "ns/dns wheat": "HRS Wheat",
    "milling ns/dns wheat": "HRS Wheat",
    "soft red winter wheat": "SRW Wheat",
    "soft white wheat": "White Wheat",
    "club white wheat": "Club White Wheat",
    "white oats": "Oats",
    "heavy white oats": "Oats",
    "oats": "Oats",
    "barley": "Barley",
    "canola": "Canola",
    "blue corn": "Blue Corn",
    "white corn": "White Corn",
    "soybean meal": "Soybean Meal",
    "soybean oil": "Soybean Oil",
    "white millet": "White Millet",
    "millet": "Millet",
    "flaxseed": "Flaxseed",
    "nu sun sunflower seeds": "Nu Sun Sunflower Seeds",
    "high oleics sunflower seeds": "High Oleic Sunflower Seeds",
    "soft red winter wheat ordinary": "SRW Wheat",
    "hard red winter wheat ordinary": "HRW Wheat",
}

# Standard bushel weights (lb/bu), for the $/Ton -> $/bu and
# $/Ton -> $/t conversions. Only used on "$/Ton" tables.
_LB_PER_BU = {
    "corn": 56,
    "soybeans": 60,
    "sorghum": 56,
    "hrw wheat": 60,
    "hrs wheat": 60,
    "srw wheat": 60,
    "white wheat": 60,
    "club white wheat": 60,
    "oats": 32,
    "barley": 48,
    "canola": 50,
    "rye": 56,
    "blue corn": 56,
    "white corn": 56,
    "white millet": 50,
    "millet": 50,
    "flaxseed": 56,
    # Oil-type sunflower (NuSun / high oleic are oil types):
    # 30 lb/bu is the oil-type standard; the published $/Cwt
    # value is kept in the row note and $/t is exact regardless.
    "nu sun sunflower seeds": 30,
    "high oleic sunflower seeds": 30,
}


def _lb_per_bu(commodity: str) -> int | None:
    """Bushel weight for a stored commodity, organic prefixes aside."""
    key = commodity.lower()
    for prefix in ("organic feed grade ", "organic food grade ", "organic "):
        if key.startswith(prefix):
            key = key[len(prefix):]
            break
    return _LB_PER_BU.get(key)

# Sub-table header (before " - Conventional") -> location label.
_MARKET_LABELS = {
    "country elevators": "country elevators",
    "terminal elevators": "terminal elevators",
    "mills and processors": "mills and processors",
    "barge loading elevators": "barge loading elevators",
    "export elevators": "export elevators",
    "livestock feeding operations": "livestock feeding",
    "fob warehouse (dealer)": "FOB warehouse",
    "delivered chicago / beyond": "delivered Chicago / beyond",
    "terminals/mills/processors": "terminals/mills/processors",
    "ethanol plant": "ethanol plants",
    "feed mill": "feed mill",
    "crush facility": "crush facility",
    "poultry/layer": "poultry/layer",
}

# Market sub-table headers published without a
# "- Conventional/- Organic" suffix (ethanol, organic reports).
_BARE_MARKETS = {
    "country elevators", "terminal elevators", "mills and processors",
    "export elevators", "ethanol plant", "feed mill",
    "crush facility", "poultry/layer",
}

_MONTH_NUMBERS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_RE = re.compile(
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)",
    re.IGNORECASE,
)

_REPORT_DATE_RE = re.compile(r"(?:Grain )?Report for\s+(\d{1,2})/(\d{1,2})/(\d{4})")
_SETTLEMENTS_HEADER_RE = re.compile(r"Futures Settlements", re.IGNORECASE)
_SETTLEMENTS_ASOF_RE = re.compile(r"as of\s+(\d{1,2})/(\d{1,2})/(\d{4})")
_SETTLEMENT_ROW_RE = re.compile(
    r"^\s*(CBOT|KCBT|MGE)\s+(.+?)\s+((?:\d+(?:\.\d+)?\s*\([A-Za-z]{3}\s+\d{2}\)\s*)+)\s*$"
)
_SETTLEMENT_PAIR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*\(([A-Za-z]{3})\s+(\d{2})\)")
_SETTLEMENT_PAIRS_ONLY_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)?\s*\([A-Za-z]{3}\s+\d{2}\)\s*)+$"
)

# (exchange, commodity) pairs the futures strip needs. Anything else
# is kept as published in the parsed rows but never mapped to a
# strip block (never guessed).
EXPECTED_SETTLEMENT_ROWS: frozenset[tuple[str, str]] = frozenset(
    {
        ("CBOT", "Corn"),
        ("CBOT", "Soybeans"),
        ("CBOT", "Wheat"),
        ("CBOT", "White Oats"),
        ("KCBT", "Wheat"),
        ("MGE", "Wheat"),
    }
)

_MONTH_NAMES_SHORT = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
_COMMODITY_HEADER_RE = re.compile(
    r"^\s*(?:US #\d+(?:/\d+)?\s+)?(.+?)\s*(?:\(Bulk(?:\s*-\s*\$/(Bu|Ton|Lb))?\)|-Bulk)\s*$"
)
_SECTION_GRADE_RE = re.compile(r"^(?:Coarse|Oil Seed|Grain By-Products)\s*-\s*(Feed|Food) Grade$")
_MARKET_HEADER_RE = re.compile(r"^(.+?)\s+-\s+(Conventional|Organic)\s*$")
_PRICE_HEADER_RE = re.compile(r"Price\s*\(\$/(Bu|Ton|Cwt)\)", re.IGNORECASE)
# State-average pairs: "Corn -- $4.01 (-.33Z)" and "Corn: 4.25
# (-22Z)". The basis number carries a decimal point when it is
# dollars (-.33) and no point when it is cents (-22); the code
# below applies exactly that rule.
_AVG_PAIR_RE = re.compile(
    r"(Corn|Soybeans|Wheat|Oats|Barley|Sorghum|Milo|Canola|Rye|Sunflowers?)"
    r"\s*:?\s*-*\s*\$?\s*(\d+(?:\.\d+)?)\s*\(\s*([-+]?(?:\d+\.\d+|\.\d+|\d+))"
    r"([FGHJKMNQUVXZ])\)"
)
_BASIS_NUM_RE = re.compile(r"([-+]?\d+(?:\.\d+)?)\s*([FGHJKMNQUVXZ])?")
_NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_FOOTNOTE_RE = re.compile(r"[¹²³⁴⁵⁶⁷⁸⁹⁰*†‡]")
_SPLIT_TAIL_RE = re.compile(r"^\s*[a-z]{1,6}\s*$")

# Header tokens in table order; "Protein" is optional.
_HEADER_TOKENS = [
    "Region/Location", "Sale Type", "Protein", "Basis", "Basis Change",
    "Price", "Price Change", "Average", "Year Ago", "Freight", "Delivery",
]


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("\xa0", " ")).strip()


def _money(text: Any) -> float | None:
    cleaned = _clean(text).replace("$", "").replace(",", "")
    if not cleaned or cleaned in ("-", "—", "--"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _map_commodity(raw_header: str) -> tuple[str, bool]:
    """Clean an AMS commodity header to the stored label.

    Returns (label, was_mapped). Only unambiguous equivalences
    are mapped; anything else is kept as published (cleaned),
    never guessed.
    """
    cleaned = raw_header.strip()
    cleaned = re.sub(r"^US #\d+(?:/\d+)?\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*\(Bulk\)\s*$", "", cleaned, flags=re.IGNORECASE)
    key = _clean(cleaned).lower()
    if key.startswith("milling "):
        key = key[len("milling "):]
    mapped = _COMMODITY_MAP.get(key)
    if mapped:
        return mapped, True
    return _clean(cleaned), False


def _parse_basis_range(raw: str, unit: str, commodity: str) -> float | None:
    """Midpoint of a published basis range, in $/bu.

    ``unit`` is "cents" (Basis (¢/Bu)), "dollars" (Basis ($/Bu))
    or "ton" (Basis ($/Ton), a US short ton). A single value is
    returned as-is. Empty or unparseable -> None.
    """
    numbers = [float(m.group(1)) for m in _BASIS_NUM_RE.finditer(raw or "") if m.group(1)]
    if not numbers:
        return None
    midpoint = sum(numbers) / len(numbers)
    if unit == "cents":
        return round(midpoint / 100, 4)
    if unit == "dollars":
        return round(midpoint, 4)
    if unit == "cwt":
        lb = _lb_per_bu(commodity)
        if lb is None:
            return None
        return round(midpoint * lb / 100, 4)
    # $/short-ton -> $/bu at the standard bushel weight.
    lb = _lb_per_bu(commodity)
    if lb is None:
        return None
    return round(midpoint * lb / 2000, 4)


def _resolve_delivery(
    raw: str, report_date: date | None
) -> tuple[str, str | None, str | None, str | None]:
    """Resolve a published delivery token against the report date.

    Returns (label, start, end, extra_note). "Current" is spot
    (no start/end). A month strictly before the report month is
    next year; the report month itself and later months are this
    year — a November delivery quoted on a November report is
    this November (its window is still open), while January
    after November is next January.
    """
    footnote = "".join(_FOOTNOTE_RE.findall(_clean(raw)))
    text = _FOOTNOTE_RE.sub("", _clean(raw))
    extra = None
    if "river open" in text.lower():
        text = re.sub(r"\s*river open\s*$", "", text, flags=re.IGNORECASE).strip()
        extra = "River Open"
    if not text or text.lower() == "current":
        return "Current", None, None, extra
    # Organic forward windows publish explicit years: Dec26 - Sep27.
    explicit = re.findall(r"([A-Za-z]{3})(\d{2})", text)
    if explicit and len(explicit) == len(_MONTH_RE.findall(text)):
        resolved = []
        for mon, yr in explicit:
            month = _MONTH_NUMBERS.get(mon.lower())
            if month is None:
                break
            resolved.append((2000 + int(yr), month))
        if len(resolved) == len(explicit):
            start_year, start_month = resolved[0]
            end_year, end_month = resolved[-1]
            start = f"{start_year:04d}-{start_month:02d}-01"
            last_day = calendar.monthrange(end_year, end_month)[1]
            end = f"{end_year:04d}-{end_month:02d}-{last_day:02d}"
            return text, start, end, extra
    months = [m.group(1).lower() for m in _MONTH_RE.finditer(text)]
    if not months or report_date is None:
        # Unparsed delivery, or no report date to resolve against:
        # keep the published token as the start so the composite
        # key still separates it from the Current row.
        return text, text, None, extra
    resolved: list[tuple[int, int]] = []
    first_month = _MONTH_NUMBERS[months[0]]
    # The window's year is decided by its first month: a window
    # starting strictly before the report month is next year
    # (Jan after a November report is January next year; Sep - Nov
    # after a November report is next harvest, not the one just
    # ended), a window starting in the report month or later is
    # this year (Dec after November is December this year; Nov
    # after November is this November, its window still open).
    # A window that crosses the year boundary ("Dec - Feb") rolls
    # its later leg into the following year.
    year = report_date.year if first_month >= report_date.month else report_date.year + 1
    previous_month: int | None = None
    for token in months:
        month = _MONTH_NUMBERS[token]
        if previous_month is not None and month < previous_month:
            year += 1
        resolved.append((year, month))
        previous_month = month
    start_year, start_month = resolved[0]
    end_year, end_month = resolved[-1]
    start = f"{start_year:04d}-{start_month:02d}-01"
    last_day = calendar.monthrange(end_year, end_month)[1]
    end = f"{end_year:04d}-{end_month:02d}-{last_day:02d}"
    label = " - ".join(m.group(1).capitalize() for m in _MONTH_RE.finditer(text))
    if footnote:
        # e.g. Gulf Jan¹ / Jan²: keep the published marker in the
        # label and note; its meaning is not stated in the PDF,
        # so no half-month window is invented for start/end.
        label = f"{label}{footnote}"
        extra = f"delivery footnote {footnote} as published" + (f"; {extra}" if extra else "")
    return label, start, end, extra


def _table_columns(header_line: str) -> dict[str, Any] | None:
    """Column anchors from a table header row, or None.

    Each header token's start offset anchors its column. Data
    values are NOT assumed to start at the anchor: the header
    labels are roughly centred over their columns while values
    are left-aligned a few characters either side (e.g. the
    protein value "Ordinary" starts one character before the
    "Protein" header), and a table's right-hand columns can sit
    several characters right of where its header says (the
    average value of a wide-basis row lands nearer the "Year
    Ago" anchor than the "Average" one). ``_assign_cells``
    therefore walks the row's fields in order and assigns each
    to the earliest column it plausibly belongs to, instead of
    slicing at the anchors or picking the nearest one. Also
    reads the basis unit and the price unit from the header.
    """
    first_token = (
        "Region/Location" if "Region/Location" in header_line
        else "State/Province/Region" if "State/Province/Region" in header_line
        else None
    )
    if first_token is None:
        return None
    price_match = _PRICE_HEADER_RE.search(header_line)
    if not price_match:
        return None
    price_unit = {"bu": "bu", "ton": "ton", "cwt": "cwt"}[price_match.group(1).lower()]
    basis_match = re.search(r"Basis\s*\(([^)]+)\)", header_line)
    basis_unit_raw = basis_match.group(1) if basis_match else ""
    if "$/Cwt" in basis_unit_raw:
        basis_unit = "cwt"
    elif "$/Ton" in basis_unit_raw:
        basis_unit = "ton"
    elif "$/Bu" in basis_unit_raw:
        basis_unit = "dollars"
    else:
        basis_unit = "cents"
    anchors: list[tuple[str, int]] = []
    previous = -1
    for token in [first_token, *_HEADER_TOKENS[1:]]:
        index = header_line.find(token)
        if token == "Protein" and index < 0:
            continue
        if index < 0 or index <= previous:
            return None
        anchors.append((token, index))
        previous = index
    return {"anchors": anchors, "basis_unit": basis_unit, "price_unit": price_unit}


_FIELD_RE = re.compile(r"\S+(?: \S+)*")

# Sale types a data row can carry. Used twice: a first field that
# is a sale type means the region cell is empty, and a row whose
# sale cell is not one of these is not a bid row.
_SALE_TYPES = ("bid", "dealer bid", "bid/ask/trade", "bid/ask/tra")

# A field may start this many characters right of its column's
# header anchor and still belong to that column (values sit a few
# characters either side of the anchor; the widest observed shift
# is +8). Past it, the column is empty and the field belongs to a
# later one. 10 is inside the smallest inter-anchor gap (11,
# Average -> Year Ago), so an empty column is still detected.
_ASSIGN_TOLERANCE = 10


def _assign_cells(line: str, columns: dict[str, Any]) -> dict[str, str]:
    """Assign a data row's fields to columns by an ordered walk.

    The row is split into fields at runs of 2+ spaces (single
    spaces stay inside a field: "Toledo - On River", "Sep - Nov",
    "UP 0.0175-UP 0.0400"). Fields appear in column order, so
    each field goes to the earliest not-yet-filled column whose
    anchor it starts at or near (within _ASSIGN_TOLERANCE to the
    right); a column whose anchor the field starts well past is
    empty and is skipped. The first field is the region unless
    it is a sale type, in which case the region is empty. This
    beats nearest-anchor on the rows nearest-anchor loses: a
    shifted average ("5.3050" starting 7 right of the "Average"
    anchor, nearer "Year Ago") still lands in Average, because
    Average is reached first and the field fits its window.
    """
    anchors = columns["anchors"]
    fields = [(match.start(), match.group()) for match in _FIELD_RE.finditer(line)]
    cells: dict[str, list[str]] = {name: [] for name, _ in anchors}
    col = 0
    for field_index, (start, text) in enumerate(fields):
        if field_index == 0:
            if text.lower() in _SALE_TYPES:
                # Region cell empty: the sale type is the first
                # field. Advance to the Sale Type column.
                while col < len(anchors) and anchors[col][0] != "Sale Type":
                    col += 1
                if col >= len(anchors):
                    continue
                cells["Sale Type"].append(text)
                col += 1
                continue
            # The region is always the first field, however far
            # right of its anchor it starts ("Alva, OK" is
            # indented 11 characters into its column).
            cells[anchors[0][0]].append(text)
            col = 1
            continue
        while col < len(anchors) and start > anchors[col][1] + _ASSIGN_TOLERANCE:
            col += 1
        if col >= len(anchors):
            # More fields than columns: attach the rest to the
            # last column rather than dropping them silently.
            cells[anchors[-1][0]].append(text)
            continue
        cells[anchors[col][0]].append(text)
        col += 1
    return {name: " ".join(parts) for name, parts in cells.items()}


def _state_average_rows(
    lines: list[str], *, place: str, report_date: date | None
) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse the "State Average Price" line(s) into rows."""
    rows: list[dict[str, Any]] = []
    notes: list[str] = []
    for index, line in enumerate(lines):
        if "Average Price" not in line:
            continue
        joined = line
        if index + 1 < len(lines):
            joined += " " + lines[index + 1]
        found = False
        for match in _AVG_PAIR_RE.finditer(joined):
            raw_name, price_raw, basis_raw, _month = match.groups()
            commodity, _mapped = _map_commodity(raw_name)
            price = _money(price_raw)
            if price is None:
                continue
            basis: float | None = None
            basis_number = float(basis_raw)
            basis = basis_number if "." in basis_raw else round(basis_number / 100, 4)
            rows.append(
                {
                    "company": COMPANY,
                    "location": f"{place} (AMS state average)",
                    "commodity": commodity,
                    "delivery_month": None,
                    "delivery_start": None,
                    "delivery_end": None,
                    "delivery_label": "Current",
                    "cash_price": price,
                    "cash_price_mt": None,
                    "basis": basis,
                    "futures_price": None,
                    "futures_month": None,
                    "futures_change": None,
                    "change": None,
                    "currency": CURRENCY,
                    "unit": "$/bu",
                    "price_kind": "regional_average",
                    "note": f"AMS state average, report {report_date}" if report_date else "AMS state average",
                }
            )
            found = True
        if found:
            notes.append(f"state average line parsed ({len(rows)} commodit{'y' if len(rows) == 1 else 'ies'})")
        else:
            notes.append(f"state average line present but no price pairs parsed: {line.strip()[:80]!r}")
        break
    return rows, notes


def _settlement_contracts(
    pairs: list[tuple[str, str, str]],
) -> list[dict[str, Any]]:
    """Price/month pairs -> contract dicts (month, year, label, price)."""
    contracts: list[dict[str, Any]] = []
    for price_raw, month_raw, year_raw in pairs:
        month = _MONTH_NUMBERS.get(month_raw.lower())
        if month is None:
            continue
        year = 2000 + int(year_raw)
        contracts.append(
            {
                "month": month,
                "year": year,
                "contract_month": f"{_MONTH_NAMES_SHORT[month - 1]} {year}",
                "price": float(price_raw),
            }
        )
    return contracts


def parse_futures_settlements(text: str) -> dict[str, Any]:
    """Parse the "Futures Settlements" block of one AMS report.

    Returns {"as_of": "YYYY-MM-DD" | None, "rows": [...], "notes":
    [...]}. Each row is {"exchange", "commodity", "contracts":
    [{"month", "year", "contract_month", "price"}, ...]} — 7
    contract months per row in the published block, prices in
    cents/bushel. A settlement row split across two extraction
    lines is re-joined from the bare pairs-only continuation line.
    Rows whose (exchange, commodity) is not one of
    EXPECTED_SETTLEMENT_ROWS are kept as published and flagged in
    the notes, never mapped to the strip. A missing block returns
    empty rows (not an error) — the fetcher decides whether to
    fall back to another report.
    """
    notes: list[str] = []
    lines = text.split("\n")
    start = next(
        (index for index, line in enumerate(lines) if _SETTLEMENTS_HEADER_RE.search(line)),
        None,
    )
    if start is None:
        return {"as_of": None, "rows": [], "notes": ["no Futures Settlements block found"]}
    as_of: date | None = None
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    index = start + 1
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            if rows:
                break
            index += 1
            continue
        if as_of is None:
            asof_match = _SETTLEMENTS_ASOF_RE.search(line)
            if asof_match:
                month, day, year = (
                    int(asof_match.group(1)),
                    int(asof_match.group(2)),
                    int(asof_match.group(3)),
                )
                try:
                    as_of = date(year, month, day)
                except ValueError:
                    as_of = None
                index += 1
                continue
        row_match = _SETTLEMENT_ROW_RE.match(line)
        if row_match is None:
            # A line that is neither a settlement row nor the header
            # ends the block (e.g. the next "US #..." commodity
            # table). Before any row, it is just skipped.
            if rows:
                break
            index += 1
            continue
        exchange, commodity, pairs_text = row_match.groups()
        pairs = _SETTLEMENT_PAIR_RE.findall(pairs_text)
        # A settlement row can wrap across two extraction lines; a
        # bare pairs-only line right after it is its continuation.
        while (
            len(pairs) < 7
            and index + 1 < len(lines)
            and _SETTLEMENT_PAIRS_ONLY_RE.match(lines[index + 1])
        ):
            index += 1
            pairs.extend(_SETTLEMENT_PAIR_RE.findall(lines[index]))
        key = (exchange, _clean(commodity))
        if key in seen:
            notes.append(f"duplicate settlement row ignored: {exchange} {key[1]}")
            index += 1
            continue
        seen.add(key)
        rows.append(
            {
                "exchange": exchange,
                "commodity": key[1],
                "contracts": _settlement_contracts(pairs),
            }
        )
        index += 1
    found = {(row["exchange"], row["commodity"]) for row in rows}
    missing = EXPECTED_SETTLEMENT_ROWS - found
    if missing:
        notes.append(
            "settlement block incomplete: missing "
            + ", ".join(sorted(f"{exchange} {commodity}" for exchange, commodity in missing))
        )
    unexpected = found - EXPECTED_SETTLEMENT_ROWS
    if unexpected:
        notes.append(
            "settlement row(s) kept as published, not on the strip: "
            + ", ".join(sorted(f"{exchange} {commodity}" for exchange, commodity in unexpected))
        )
    short = [
        f"{row['exchange']} {row['commodity']}"
        for row in rows
        if len(row["contracts"]) != 7
    ]
    if short:
        notes.append(f"settlement row(s) with != 7 contracts: {', '.join(short)}")
    if as_of is None:
        notes.append("settlement block has no as-of date")
    else:
        notes.append(
            f"settlements as of {as_of.isoformat()}: {len(rows)} rows, "
            f"{sum(len(row['contracts']) for row in rows)} contracts"
        )
    return {
        "as_of": as_of.isoformat() if as_of else None,
        "rows": rows,
        "notes": notes,
    }


def _append_ams_row(
    rows: list[dict[str, Any]],
    commodity: str,
    market: str,
    place: str,
    report_date: date | None,
    cells: dict[str, str],
    columns: dict[str, Any],
    price_raw: str,
    average: float,
    unparsed_deliveries: list[str],
    skipped: list[str],
) -> None:
    """Build one regional-average row from parsed table cells."""
    region = cells.get("Region/Location", "") or cells.get("State/Province/Region", "") or place
    protein = cells.get("Protein", "")
    if region == place:
        # An empty region falls back to the place, but the protein
        # still distinguishes the row (three protein grades can
        # share one place, commodity and delivery — without it
        # they would collapse to one stored row).
        location = f"{place} {protein} (AMS {market})" if protein else f"{place} (AMS {market})"
    elif protein:
        location = f"{region} {protein} ({place} AMS {market})"
    else:
        location = f"{region} ({place} AMS {market})"
    basis = _parse_basis_range(cells.get("Basis", ""), columns["basis_unit"], commodity)
    delivery_label, delivery_start, delivery_end, delivery_extra = _resolve_delivery(
        cells.get("Delivery", ""), report_date
    )
    if delivery_label not in ("Current",) and delivery_start == delivery_label:
        unparsed_deliveries.append(delivery_label)
    price_unit = columns["price_unit"]
    cash_price: float | None = None
    cash_price_mt: float | None = None
    unit = "$/bu"
    if price_unit == "bu":
        cash_price = average
        lb = _lb_per_bu(commodity)
        if lb is not None:
            # Set $/t explicitly so ingestion never infers it with
            # a fallback factor for organic/specialty names.
            cash_price_mt = round(average * 2204.62 / lb, 2)
    elif price_unit == "cwt":
        # $/Cwt (sunflower/canola/millet/flax): $/t is exact
        # (1 cwt = 100 lb); $/bu uses the standard bushel weight.
        lb = _lb_per_bu(commodity)
        if lb is None:
            skipped.append(f"{commodity} @ {region}: $/Cwt table, no bushel weight — row skipped")
            return
        cash_price_mt = round(average * 22.0462, 2)
        cash_price = round(average * lb / 100, 4)
        unit = "$/Cwt"
    else:
        # $/Ton table: a US short ton. Convert to metric tonnes
        # for cash_price_mt and to $/bu at the standard bushel
        # weight; the published value stays in the note.
        lb = _lb_per_bu(commodity)
        if lb is None:
            skipped.append(f"{commodity} @ {region}: $/Ton table, no bushel weight — row skipped")
            return
        cash_price_mt = round(average * 1.10231, 2)
        cash_price = round(average * lb / 2000, 4)
        unit = "$/Ton"
    year_ago = _money(cells.get("Year Ago", ""))
    note_parts = [f"AMS {place} regional average"]
    if report_date:
        note_parts.append(f"report {report_date.isoformat()}")
    note_parts.append(f"price range {price_raw}")
    if cells.get("Basis", ""):
        note_parts.append(f"basis range {cells['Basis']}")
    if cells.get("Freight", ""):
        note_parts.append(f"freight {cells['Freight']}")
    if year_ago is not None:
        note_parts.append(f"year ago {year_ago}")
    if delivery_extra:
        note_parts.append(delivery_extra)
    if price_unit == "ton":
        note_parts.append(f"published ${average:.2f}/Ton (short ton)")
    if price_unit == "cwt":
        note_parts.append(f"published ${average:.2f}/Cwt")
    rows.append(
        {
            "company": COMPANY,
            "location": location,
            "commodity": commodity,
            "delivery_month": None,
            "delivery_start": delivery_start,
            "delivery_end": delivery_end,
            "delivery_label": delivery_label,
            "cash_price": cash_price,
            "cash_price_mt": cash_price_mt,
            "basis": basis,
            "futures_price": None,
            "futures_month": None,
            "futures_change": None,
            "change": None,
            "currency": CURRENCY,
            "unit": unit,
            "price_kind": "regional_average",
            "note": "; ".join(note_parts),
        }
    )


_ORGANIC_ROW_RE = re.compile(
    r"^\s*(National|Central|Midwest|Northeast|Northwest|Southeast|Southwest|West|East|South|North)"
    r"\s+(Grower|Dealer)\s+(Spot|Fwd Ct \(Base\)|Fwd Ct \(Net\)|Bid)"
    r"\s+(Current|[A-Z][a-z]{2}\d{2} - [A-Z][a-z]{2}\d{2})"
    r"\s+([\d.]+ - [\d.]+)\s+(?:([\d.]+)\s+)?"
    r"(F\.O\.B\.-[A-Z/]+|DLVD-[A-Z/]+|CIF-[A-Z/]+)\b(.*?)\s*(Old Crop|New Crop)?\s*$"
)


def _append_organic_row(
    rows: list[dict[str, Any]],
    commodity: str,
    market: str,
    place: str,
    report_date: date | None,
    match: re.Match[str],
    skipped: list[str],
) -> None:
    """One National Organic weighted-average row.

    Bid rows publish a range with no average (report footnote:
    "Avg Price for Bid is not calculated or shown") — skipped,
    never midpointed, same rule as the state tables. Seller,
    sale type, freight and crop desc are part of the location
    label because each separates otherwise identical keys.
    """
    region, seller, sale, delivery, price_range, avg_raw, freight, _tail, desc = match.groups()
    average = _money(avg_raw)
    if average is None:
        skipped.append(f"organic {sale} row range-only, no average: {region} {commodity} {delivery}")
        return
    delivery_label, delivery_start, delivery_end, _extra = _resolve_delivery(delivery, report_date)
    label_bits = [market, sale, freight] + ([desc] if desc else [])
    location = f"{region} {seller} ({place} AMS {', '.join(label_bits)})"
    lb = _lb_per_bu(commodity)
    note_parts = [f"AMS {place} organic weighted average"]
    if report_date:
        note_parts.append(f"report period from {report_date.isoformat()}")
    note_parts.append(f"price range {price_range}")
    note_parts.append(f"freight {freight}")
    if desc:
        note_parts.append(desc)
    rows.append(
        {
            "company": COMPANY,
            "location": location,
            "commodity": commodity,
            "delivery_month": None,
            "delivery_start": delivery_start,
            "delivery_end": delivery_end,
            "delivery_label": delivery_label,
            "cash_price": average,
            "cash_price_mt": round(average * 2204.62 / lb, 2) if lb else None,
            "basis": None,
            "futures_price": None,
            "futures_month": None,
            "futures_change": None,
            "change": None,
            "currency": CURRENCY,
            "unit": "$/bu",
            "price_kind": "regional_average",
            "note": "; ".join(note_parts),
        }
    )


def parse_ams_text(
    text: str,
    *,
    report_id: int,
    title: str,
    place: str,
) -> dict[str, Any]:
    """Parse the extracted text of one AMS report PDF into rows.

    ``text`` is the pypdf layout-mode extraction, so tests can use
    a recorded fixture without network. Returns {"company",
    "location", "rows", "settlements", "status", "notes"}; see the
    module docstring. "settlements" is the parsed Futures
    Settlements block (as_of, rows, notes) for the futures strip.
    """
    notes: list[str] = [f"report: {title} (ams_{report_id})"]
    raw_lines = text.split("\n")
    # A word can split across two lines in the extraction
    # ("Bid/Ask/Tra" + "de" in Minneapolis). The tail is handled
    # where the sale type is read, below — never by joining lines,
    # which would corrupt the delivery cell at the line end.
    lines = raw_lines
    report_date: date | None = None
    for line in lines:
        match = _REPORT_DATE_RE.search(line)
        if match:
            month, day, year = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
            try:
                report_date = date(year, month, day)
            except ValueError:
                report_date = None
            break
    if report_date:
        notes.append(f"report date {report_date.isoformat()}")
    # The Futures Settlements block rides along for the futures
    # strip; it is never turned into a cash row (see module
    # docstring). The poller only reads "rows", so this key is
    # invisible to ingestion.
    settlements = parse_futures_settlements(text)
    notes.extend(f"settlements: {note}" for note in settlements["notes"])
    rows: list[dict[str, Any]] = []
    state_rows, state_notes = _state_average_rows(lines, place=place, report_date=report_date)
    rows.extend(state_rows)
    notes.extend(state_notes)

    commodity: str | None = None
    commodity_unit: str | None = None
    grade_prefix: str | None = None
    organic_table = False
    market: str | None = None
    columns: dict[str, Any] | None = None
    tables_seen = 0
    skipped: list[str] = []
    unmapped_commodities: list[str] = []
    unparsed_deliveries: list[str] = []
    # A table that continues across a page break can sit under
    # slightly different column positions on the new page (the
    # pypdf layout spacing shifts a few characters), while its
    # header only re-appears AFTER the first continued row. A
    # data-looking line that fails under the current anchors is
    # deferred and retried below with the next header's anchors.
    headers_seen: list[tuple[int, dict[str, Any]]] = []
    deferred: list[tuple[int, str, str | None, str | None]] = []
    for line_index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        grade_match = _SECTION_GRADE_RE.match(stripped)
        if grade_match:
            grade_prefix = grade_match.group(1)
            continue
        if stripped in ("Coarse", "Oil Seed", "Grains", "Feedstuffs"):
            grade_prefix = None
            continue
        # A wrapped region tail ("Gulf Coast Ports -" / "LA" on
        # the next line) belongs to the row just parsed.
        if re.fullmatch(r"[A-Z]{2}", stripped) and rows and (
            " - " in rows[-1]["location"].split(" (")[0]
            or rows[-1]["location"].split(" (")[0].endswith(" -")
        ):
            # "Gulf Coast Ports - (…)" or, with a protein grade,
            # "Gulf Coast Ports - Ordinary (…)" -> insert the state.
            rows[-1]["location"] = rows[-1]["location"].replace(" - ", f" - {stripped} ", 1)
            continue
        header_match = _COMMODITY_HEADER_RE.match(line)
        if header_match:
            raw_header = header_match.group(1)
            commodity, was_mapped = _map_commodity(raw_header)
            if grade_prefix and "organic" in title.lower():
                commodity = f"Organic {grade_prefix} Grade {commodity}"
            commodity_unit = header_match.group(2)
            if not was_mapped:
                unmapped_commodities.append(raw_header.strip())
            market = None
            columns = None
            organic_table = False
            continue
        market_match = _MARKET_HEADER_RE.match(stripped)
        if market_match and commodity is not None:
            market = _MARKET_LABELS.get(market_match.group(1).strip().lower(), market_match.group(1).strip().lower())
            columns = None
            organic_table = False
            continue
        if commodity is not None and stripped.lower() in _BARE_MARKETS:
            market = _MARKET_LABELS.get(stripped.lower(), stripped.lower())
            columns = None
            organic_table = False
            continue
        if "Seller" in line and "Avg" in line and "Price Range" in line:
            # National Organic table shape (Region/Seller/...).
            if commodity_unit in ("Ton", "Lb"):
                skipped.append(
                    f"{commodity}: $/{commodity_unit} by-product table skipped (no $/bu equivalent invented)"
                )
                organic_table = False
                columns = None
                market = None
                continue
            organic_table = True
            tables_seen += 1
            continue
        if organic_table and commodity is not None and market is not None:
            organic_match = _ORGANIC_ROW_RE.match(line)
            if organic_match:
                _append_organic_row(rows, commodity, market, place, report_date, organic_match, skipped)
                continue
            if re.search(r"\d+\.\d+ - \d", line):
                skipped.append(f"organic row not parsed: {stripped[:80]!r}")
                continue
        if ("Region/Location" in line or "State/Province/Region" in line) and _PRICE_HEADER_RE.search(line):
            found = _table_columns(line)
            if found is not None:
                columns = found
                tables_seen += 1
                headers_seen.append((line_index, found))
            else:
                skipped.append(f"table header not parsed: {stripped[:80]!r}")
            continue
        if commodity is None or market is None or columns is None:
            continue
        cells = _assign_cells(line, columns)
        price_raw = cells.get("Price", "")
        average = _money(cells.get("Average", ""))
        sale = _clean(cells.get("Sale Type", "")).lower()
        # A split sale type ("Bid/Ask/Tra" + "de" on the next line)
        # is re-joined from the following line, which is a bare
        # short lowercase fragment.
        if sale == "bid/ask/tra" and line_index + 1 < len(lines) and _SPLIT_TAIL_RE.match(lines[line_index + 1]):
            sale = "bid/ask/trade"
        if sale not in _SALE_TYPES:
            # A real data row with an unrecognized sale type is
            # worth noting; a page-footer line (its URL lands in
            # the Price column) is not — the Price cell of a data
            # row always holds a number with a decimal point.
            if re.search(r"\d+\.\d", price_raw) or average is not None:
                skipped.append(f"unknown sale type {sale!r}: {stripped[:80]!r}")
            continue
        if not price_raw or average is None:
            deferred.append((line_index, line, commodity, market))
            continue
        _append_ams_row(
            rows, commodity, market, place, report_date, cells,
            columns, price_raw, average, unparsed_deliveries, skipped,
        )
    for line_index, line, deferred_commodity, deferred_market in deferred:
        following = [cols for at, cols in headers_seen if at > line_index]
        if not following:
            skipped.append(f"row not parsed under any table header: {line.strip()[:80]!r}")
            continue
        cells = _assign_cells(line, following[0])
        sale = _clean(cells.get("Sale Type", "")).lower()
        if sale == "bid/ask/tra" and line_index + 1 < len(lines) and _SPLIT_TAIL_RE.match(lines[line_index + 1]):
            sale = "bid/ask/trade"
        if sale not in _SALE_TYPES:
            skipped.append(f"row not parsed under any table header: {line.strip()[:80]!r}")
            continue
        price_raw = cells.get("Price", "")
        average = _money(cells.get("Average", ""))
        if not price_raw or average is None or deferred_commodity is None or deferred_market is None:
            skipped.append(f"row not parsed under any table header: {line.strip()[:80]!r}")
            continue
        _append_ams_row(
            rows, deferred_commodity, deferred_market, place, report_date,
            cells, following[0], price_raw, average, unparsed_deliveries, skipped,
        )
        notes.append("1 row parsed with the following page's table header (column positions shift across the page break)")
    if unmapped_commodities:
        notes.append(f"commodity header(s) kept as published (no canonical map): {', '.join(sorted(set(unmapped_commodities)))}")
    if unparsed_deliveries:
        notes.append(f"delivery token(s) kept as published (no month parsed): {', '.join(sorted(set(unparsed_deliveries)))}")
    if skipped:
        notes.append(f"skipped {len(skipped)} item(s): " + "; ".join(skipped[:5]))
    if not tables_seen:
        return {
            "company": COMPANY,
            "location": None,
            "rows": [],
            "settlements": settlements,
            "status": "unsupported",
            "notes": notes + ["no AMS price table found (expected a Region/Location + Price($/Bu) header)"],
        }
    if not rows:
        return {
            "company": COMPANY,
            "location": None,
            "rows": [],
            "settlements": settlements,
            "status": "empty",
            "notes": notes + [f"{tables_seen} table(s) found but no average rows parsed"],
        }
    notes.append(f"{len(rows)} regional average(s) from {tables_seen} table(s)")
    return {"company": COMPANY, "location": rows[0]["location"], "rows": rows, "settlements": settlements, "status": "ok", "notes": notes}


def extract_ams_pdf_text(pdf_bytes: bytes) -> str:
    """Extract layout-preserved text from one AMS report PDF.

    pypdf is imported here, not at module import, so the pure
    parser (and its tests) work without it. Raises a clear error
    when pypdf is missing or the PDF has no extractable text.
    """
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "pypdf is required to read AMS report PDFs; add it to requirements.txt"
        ) from exc
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages = [(page.extract_text(extraction_mode="layout") or "") for page in reader.pages]
    text = "\n\f\n".join(pages)
    if not text.strip():
        raise RuntimeError("AMS PDF has no extractable text (scanned image?)")
    return text


def fetch_ams_pdf_bytes(url: str, timeout: int = 60) -> bytes:
    """One polite GET of an AMS report PDF. Raises on HTTP error."""
    response = requests.get(
        url, headers={"User-Agent": CONTACT_USER_AGENT}, timeout=timeout
    )
    response.raise_for_status()
    if not response.content:
        raise RuntimeError(f"empty PDF at {url}")
    return response.content


def fetch_ams_report(adapter_key: str) -> dict[str, Any]:
    """Fetch one AMS report PDF and parse it into average rows.

    A download failure raises (the run is marked failed and the
    last successful fetch stands); a PDF with no parseable rows
    returns status "empty"/"unsupported" with no rows, which the
    poller likewise records as a failed run.
    """
    spec = REPORTS[adapter_key]
    url = PDF_URL_TEMPLATE.format(report_id=spec["report_id"])
    text = extract_ams_pdf_text(fetch_ams_pdf_bytes(url))
    result = parse_ams_text(
        text, report_id=spec["report_id"], title=spec["title"], place=spec["place"]
    )
    report_date = next((n for n in result["notes"] if n.startswith("report date ")), "")
    print(f"[AMS] {adapter_key}: {result['status']}, {len(result['rows'])} rows, {report_date}")
    return result


# Reports tried, in order, for the futures settlements feed. The
# settlements are the same exchange closes in every report published
# the same day, so any complete report stands for the strip.
_FUTURES_SOURCE_REPORTS: tuple[str, ...] = (
    "ams_iowa",
    "ams_texas",
    "ams_ohio",
    "ams_illinois",
    "ams_kansas",
    "ams_minneapolis",
)


def fetch_ams_futures_settlements() -> dict[str, Any]:
    """Fetch the Futures Settlements block from one AMS state report.

    Returns the cache payload for dataset "ams_futures_settlements":
    {"as_of", "source", "source_report", "rows"} — the parsed block
    (see ``parse_futures_settlements``). Tries the reports in
    _FUTURES_SOURCE_REPORTS order (Iowa first) and takes the first
    that parses with all six expected rows. The as-of date is carried
    in the payload and shown on the page, so a holiday re-poll that
    serves the last edition is labelled with its real date, never
    fresh-looking. Raises when no report yields a complete block —
    the cache service then serves a stale row, or the route degrades
    to the null strip.
    """
    errors: list[str] = []
    for key in _FUTURES_SOURCE_REPORTS:
        spec = REPORTS[key]
        try:
            text = extract_ams_pdf_text(
                fetch_ams_pdf_bytes(PDF_URL_TEMPLATE.format(report_id=spec["report_id"]))
            )
        except Exception as exc:  # noqa: BLE001 - one report down, try the next
            errors.append(f"{key}: download failed ({exc!r})")
            continue
        parsed = parse_futures_settlements(text)
        found = {(row["exchange"], row["commodity"]) for row in parsed["rows"]}
        if EXPECTED_SETTLEMENT_ROWS <= found:
            print(f"[AMS] futures settlements: {key}, as of {parsed['as_of']}, 6 rows")
            return {
                "as_of": parsed["as_of"],
                "source": f"USDA AMS {spec['title']} (ams_{spec['report_id']})",
                "source_report": key,
                "rows": parsed["rows"],
            }
        errors.append(
            f"{key}: only {len(found & EXPECTED_SETTLEMENT_ROWS)}/6 settlement rows"
        )
    raise RuntimeError(
        "no AMS report returned a complete Futures Settlements block: "
        + "; ".join(errors)
    )


def fetch_ams_arkansas() -> dict[str, Any]:
    return fetch_ams_report("ams_arkansas")


def fetch_ams_california() -> dict[str, Any]:
    return fetch_ams_report("ams_california")


def fetch_ams_colorado() -> dict[str, Any]:
    return fetch_ams_report("ams_colorado")


def fetch_ams_illinois() -> dict[str, Any]:
    return fetch_ams_report("ams_illinois")


def fetch_ams_indiana() -> dict[str, Any]:
    return fetch_ams_report("ams_indiana")


def fetch_ams_iowa() -> dict[str, Any]:
    return fetch_ams_report("ams_iowa")


def fetch_ams_kansas() -> dict[str, Any]:
    return fetch_ams_report("ams_kansas")


def fetch_ams_kentucky() -> dict[str, Any]:
    return fetch_ams_report("ams_kentucky")


def fetch_ams_maryland() -> dict[str, Any]:
    return fetch_ams_report("ams_maryland")


def fetch_ams_minneapolis() -> dict[str, Any]:
    return fetch_ams_report("ams_minneapolis")


def fetch_ams_mississippi() -> dict[str, Any]:
    return fetch_ams_report("ams_mississippi")


def fetch_ams_missouri() -> dict[str, Any]:
    return fetch_ams_report("ams_missouri")


def fetch_ams_montana() -> dict[str, Any]:
    return fetch_ams_report("ams_montana")


def fetch_ams_nebraska() -> dict[str, Any]:
    return fetch_ams_report("ams_nebraska")


def fetch_ams_north_carolina() -> dict[str, Any]:
    return fetch_ams_report("ams_north_carolina")


def fetch_ams_north_dakota() -> dict[str, Any]:
    return fetch_ams_report("ams_north_dakota")


def fetch_ams_ohio() -> dict[str, Any]:
    return fetch_ams_report("ams_ohio")


def fetch_ams_oklahoma() -> dict[str, Any]:
    return fetch_ams_report("ams_oklahoma")


def fetch_ams_pennsylvania() -> dict[str, Any]:
    return fetch_ams_report("ams_pennsylvania")


def fetch_ams_portland() -> dict[str, Any]:
    return fetch_ams_report("ams_portland")


def fetch_ams_south_carolina() -> dict[str, Any]:
    return fetch_ams_report("ams_south_carolina")


def fetch_ams_south_dakota() -> dict[str, Any]:
    return fetch_ams_report("ams_south_dakota")


def fetch_ams_southern_minnesota() -> dict[str, Any]:
    return fetch_ams_report("ams_southern_minnesota")


def fetch_ams_tennessee() -> dict[str, Any]:
    return fetch_ams_report("ams_tennessee")


def fetch_ams_texas() -> dict[str, Any]:
    return fetch_ams_report("ams_texas")


def fetch_ams_virginia() -> dict[str, Any]:
    return fetch_ams_report("ams_virginia")


def fetch_ams_wyoming() -> dict[str, Any]:
    return fetch_ams_report("ams_wyoming")


def fetch_ams_gulf_export() -> dict[str, Any]:
    return fetch_ams_report("ams_gulf_export")


def fetch_ams_kansas_city_wheat() -> dict[str, Any]:
    return fetch_ams_report("ams_kansas_city_wheat")


def fetch_ams_national_ethanol() -> dict[str, Any]:
    return fetch_ams_report("ams_national_ethanol")


def fetch_ams_national_sunflower() -> dict[str, Any]:
    return fetch_ams_report("ams_national_sunflower")


def fetch_ams_national_organic() -> dict[str, Any]:
    return fetch_ams_report("ams_national_organic")
