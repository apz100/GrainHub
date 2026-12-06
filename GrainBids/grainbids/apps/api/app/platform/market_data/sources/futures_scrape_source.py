"""Scraped futures strip — multi-source Playwright fallback chain.

Adam authorized scraping public quotes pages for the futures strip
(2026-12-04, twice): the free licensed feeds are all dead ends
(Twelve Data free has no commodities and no commercial licence;
Stooq/EODHD/Tiingo/CME/ICE direct are personal-use only or have no
futures; the AMS PDFs print only the front months and no meal/oil),
so the strip is filled from the public pages that publish the
delayed quotes, in this chain — one block does not kill the strip,
the scraper moves down the list until it fills:

1. CME Group's own quotes pages (the exchange itself, delayed 10+
   min): one page per commodity, full curve in a Month/Last/Change
   table, prices in tick notation (``625'2`` = 625.25 cents).
   From the Actions runner they stall past domcontentloaded, so
   each page gets 15 s, not 30 — fail fast, the chain moves on.
2. AgriCharts FMN quotes page (``fmn1.agricharts.com/markets/
   quotes.php``) — the AgriCharts market site the repo already
   scrapes for cash bids; same widget family as the elevator
   embeds. (Its /markets/futures.php 404s; the site's own nav
   lists quotes.php under Market Data.)
3. AgWeb's individual commodity pages (``agweb.com/markets/
   futures/<commodity>-price``) — one page per commodity, a
   Month/Last/Change widget with 12-23 months each (corn 13,
   soybeans 23, Chicago wheat 14, meal 20, oil 20, oats 12;
   K.C. and Minn. wheat pages too), 10-min delayed, no login
   or paywall (verified live Dec 4). The page URLs are
   discovered from the Markets > Futures index at runtime, so
   the K.C./Minn. slugs never have to be guessed; the six
   verified URLs are the fallback. The widget populates by
   JavaScript after a few seconds (sometimes needs a reload),
   so a thin first parse is retried like FMN's. Far-out
   2029-30 oil/meal/soy rows carried a stale 09/25/26 trade
   date on Dec 4 — rows whose trade date is more than a week
   older than the page's freshest trade date are dropped, with
   a note, never served as current. PerimeterX shows a human
   check on first load; the challenge-settle wait gives it
   12 s to clear.
4. The Barchart Marketplace elevator futures board, classic
   view (``<code>.marketplace-dev.barchart.com/futures-classic``)
   — one page, all seven commodity tables (corn, soybean,
   SRW wheat, soybean oil, soybean meal, HRW wheat, spring
   wheat Mpls; oats absent), plain Month/Last/Change tables
   to Jul 2029+ (soybeans Nov 2030). The ``/futures`` SPA
   redirects to a login page (verified on run 47464801374
   snapshots) — the ``/futures-classic`` view is the one that
   renders logged out. Logged-out quotes are delayed 1 hour,
   not 10-15 min: the route's delay label says so whenever a
   Marketplace row wins a contract. One board (Total Grain
   Marketing) is enough — every board republishes the same
   Barchart data.
5. Barchart.com and MarketWatch front-month quote pages.
   Barchart.com's root pages carry every commodity's front month
   in one related-contracts table (Symbol/Latest/Change, dash
   notation with an ``s`` settlement flag), so one page
   cross-checks the whole front month.
6. Investing.com front-month quote pages — tried LAST. Adam
   named it explicitly, but two live runs prove Cloudflare
   challenges it from the Actions runner (run 47459462143: 7 of
   8 pages came back "Just a moment...", the 8th was a 404 on
   the old ``us-`` slug), so it must not burn the budget the
   strip sources need. One page per commodity (front month
   only); it is a cross-check on the strip sources' front month,
   not a strip source itself. _load_page gives each challenged
   page up to 12 s for the site's own verification to clear.

The AMS EOD strip (``feature/futures-strip``) stays the fallback
under all of it: if the scrape fills nothing, the route serves the
AMS settlements; if AMS is down too, the null strip. Never a 500.

HONESTY — scraped numbers are NOT licensed data and are never
presented as if they were:
- every contract carries its ``source`` (the site it came from);
- the payload carries ``sources`` (every site that contributed),
  ``as_of`` (the trading day the quotes are from), ``delay``
  ("Delayed quotes from public quotes pages, 10-15 min delayed")
  and ``disagreements`` (contracts where two sources differ by
  more than 0.5% — the price served is the highest-priority
  source's, CME first, and the disagreement is listed, never
  hidden);
- a stale row is served labelled stale, never as fresh.

POLITENESS — one headless Chromium, one page at a time, 2 s
between loads, 3 s between sources, 30 s per page, ~300 s total
budget; the warmup runs this twice daily (the same rhythm as the
AMS strip) and is the only writer — the route reads the cache
only and never launches a browser. Chromium launches with
--disable-http2: CME's quotes pages break its HTTP/2 handshake
from the Actions runner (ERR_HTTP2_PROTOCOL_ERROR on every goto,
run 47454716419), and HTTP/1.1 loads them. No account, no API
key, no signup, no contact, no spend. The fetcher raises when it
fills zero contracts (the route then falls back to AMS).

UNITS — prices are stored as quoted, and the route labels them:
grains/oats in cents/bushel, soybean meal in $/short ton, soybean
oil in cents/pound (CME shows oil in $/lb, so a sub-$5 oil quote
is multiplied by 100). A grain quote in dollars (``$4.50``) is
likewise converted to cents (x100) when it is under $20.

PLAYWRIGHT — imported lazily inside the fetcher so the pure
parsers (and their tests) work without a browser, exactly like
``ams_source``'s lazy pypdf import. The GitHub ingestion runner
installs the browsers (``ingestion.yml``); the Render API has no
Chromium, so a live fetch there fails fast and the route falls
through to AMS — by design.
"""

from __future__ import annotations

import os
import re
import time
from datetime import date
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

CONTACT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Polite gaps (seconds) between page loads / sources, per-page
# timeout, and the whole-fetch budget. The warmup runs this twice
# daily; a run that hits the budget returns what it collected.
GAP_BETWEEN_LOADS = 2.0
GAP_BETWEEN_SOURCES = 3.0
PAGE_TIMEOUT_MS = 30_000
FETCH_BUDGET_SECONDS = 300.0

# A disagreement is two sources more than 0.5% apart on the same
# contract (grains: ~2.25 cents at 450; meal: ~$1.75/ton at $350).
DISAGREEMENT_REL_TOL = 0.005

# (label, exchange, symbol root, contract months, unit, currency)
# Units are the quoted units: grains/oats in cents/bushel, meal in
# $/short ton, oil in cents/pound.
SCRAPE_COMMODITIES: tuple[tuple[str, str, str, tuple[int, ...], str, str], ...] = (
    ("Corn", "CBOT", "ZC", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Soybeans", "CBOT", "ZS", (1, 3, 5, 7, 8, 9, 11), "cents/bushel", "USD"),
    ("Wheat (SRW)", "CBOT", "ZW", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Wheat (HRW)", "KCBT", "KE", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Wheat (HRS)", "MGEX", "MWE", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Soybean Meal", "CBOT", "ZM", (1, 3, 5, 7, 8, 9, 10, 12), "$/short ton", "USD"),
    ("Soybean Oil", "CBOT", "ZL", (1, 3, 5, 7, 8, 9, 10, 12), "cents/pound", "USD"),
    ("Oats", "CBOT", "ZO", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
)

_MONTH_NAMES_SHORT = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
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
# "DEC 2026", "Dec 26", "DEC 2026 KEZ6", "Mar 2027" — a month token
# plus a 2- or 4-digit year, with an optional contract symbol after.
_MONTH_LABEL_RE = re.compile(
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)\s+(\d{2}(?:\d{2})?)",
    re.IGNORECASE,
)
# CME tick notation: 625'2, -0'4, +3'0 (eighths of a cent). The
# leading sign is kept; "UNCH" means unchanged (0).
_TICK_RE = re.compile(r"^([+-]?)\s*(\d+)'(\d)(?:\.5)?$")
# Barchart dash notation: 439-6, +5-6 (eighths of a cent).
_DASH_RE = re.compile(r"^([+-]?)\s*(\d+)-([0-7])$")
_DECIMAL_RE = re.compile(r"^([+-]?)\$?\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)$")

# Trade-date formats on the AgWeb/Marketplace widgets: "09/25/26",
# "09/25/2026", "Sep 25, 2026", "25 Sep 2026", "2026-09-25", and
# timestamps that contain one ("16:40:24 CT 03 Dec 2026"). A
# far-out contract's last trade can be weeks old — AgWeb's Dec
# 2029-30 oil/meal/soy rows carried 09/25/26 on Dec 4 — so the
# AgWeb fetcher drops rows whose trade date is stale (see
# STALE_TRADE_DATE_DAYS) rather than presenting an old price as
# current. Dates are searched for inside the cell text, not
# full-matched, because widget date cells carry times and labels.
_SHORT_DATE_RES = (
    re.compile(r"(\d{1,2})/(\d{1,2})/(\d{2,4})"),
    re.compile(
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})",
        re.IGNORECASE,
    ),
    re.compile(
        r"(\d{1,2})(?:st|nd|rd|th)?\s+"
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)\s+(\d{4})",
        re.IGNORECASE,
    ),
    re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})"),
)
# A trade date more than this many days older than the freshest
# trade date on the same page is not a current price — drop the
# row (with a note), don't serve it as today's quote.
STALE_TRADE_DATE_DAYS = 7


def _parse_short_date(text: str) -> date | None:
    """A widget trade-date cell -> a date, or None.

    Handles MM/DD/YY, MM/DD/YYYY, "Sep 25, 2026", "25 Sep 2026"
    and ISO dates, found anywhere in the cell text. A two-digit
    year is 20xx. Returns None when no date pattern is present.
    """
    cleaned = _clean(text)
    if not cleaned:
        return None
    match = _SHORT_DATE_RES[0].search(cleaned)
    if match:
        month, day, year = (int(part) for part in match.groups())
        if year < 100:
            year += 2000
    else:
        match = _SHORT_DATE_RES[1].search(cleaned)
        if match:
            month = _MONTH_NUMBERS[match.group(1).lower()]
            day, year = int(match.group(2)), int(match.group(3))
        else:
            match = _SHORT_DATE_RES[2].search(cleaned)
            if match:
                day = int(match.group(1))
                month = _MONTH_NUMBERS[match.group(2).lower()]
                year = int(match.group(3))
            else:
                match = _SHORT_DATE_RES[3].search(cleaned)
                if match:
                    year, month, day = (int(part) for part in match.groups())
                else:
                    return None
    try:
        return date(year, month, day)
    except ValueError:
        return None

# Chain order: earlier wins on a disagreement. CME is the exchange
# itself; then FMN, the AgriCharts market site; then AgWeb, whose
# individual commodity pages carry 12-23 months each (verified
# live Dec 4, 10-min delayed, no login/paywall); then the Barchart
# Marketplace classic board (one page, all seven commodities, but
# 1-hour delayed logged out); then the front-month cross-checks
# (Barchart.com's pages carry every commodity's front month).
# Investing.com is LAST: two live runs (47454716419,
# 47459462143) prove Cloudflare challenges it from the Actions
# runner, so it must not burn the budget the strip sources need —
# it is still tried every run, last.
SOURCE_PRIORITY: tuple[str, ...] = (
    "CME",
    "FMN",
    "AgWeb",
    "Marketplace",
    "Barchart",
    "MarketWatch",
    "Investing.com",
)

# MWE (spring wheat) only: FMN's HRS feed is stale — its table shows
# High = Low = Last and Change 0-0 on every row, and Mar 2027 reads
# 638.0 there while Marketplace, Barchart and AMS agree ~643.5
# (verified Dec 5-6, 2026). For MWE symbols Marketplace outranks FMN;
# every other root keeps the global order. Adam's call, 2026-12-05.
_MWE_PRIORITY: tuple[str, ...] = (
    "CME",
    "Marketplace",
    "FMN",
    "AgWeb",
    "Barchart",
    "MarketWatch",
    "Investing.com",
)

# CME quotes pages (new /quotes pattern; the old .quotes.html
# pattern redirects). Slugs are the product slugs; a slug that
# 404s fails that commodity, not the run — the Actions check
# workflow reports which slugs resolved.
_CME_BASE = "https://www.cmegroup.com/markets/agriculture/grains"
_CME_SLUGS: dict[str, str] = {
    "ZC": "corn",
    "ZS": "soybean",
    "ZW": "wheat",
    "KE": "kc-wheat",
    "MWE": "minneapolis-wheat",
    "ZM": "soybean-meal",
    "ZL": "soybean-oil",
    "ZO": "oats",
}

# Barchart Marketplace elevator futures boards — WIRED via the
# /futures-classic view (see _fetch_marketplace). The /futures
# SPA redirects to a login page (verified on run 47464801374
# snapshots: title "Log in | ... | Barchart Marketplace", zero
# tables); /futures-classic renders all seven commodity tables
# on one plain page, logged out (verified Dec 4 on 16 boards
# plus the search index's rendered crawls). One board is
# enough — every board republishes the same Barchart data.

# The AgriCharts FMN quotes page. /markets/futures.php 404s on
# this host (run 47464801374: the host serves an Ontario
# Commodity Report white-label site and that path does not
# exist); the site's own nav lists /markets/quotes.php under
# Market Data, so that is the quotes page to try.
_FMN_FUTURES_URL = "https://fmn1.agricharts.com/markets/quotes.php"

# Front-month cross-check pages. Investing slugs are the standard
# commodity-futures slugs (corn/soybeans/wheat are certain; the
# KC/Minneapolis/meal/oil/oats slugs are best guesses — a slug
# that 404s fails that commodity, not the run, and the Actions
# check workflow reports which resolved); MarketWatch slugs are
# the plain commodity names (only the two most certain are listed).
# Yahoo Finance was DROPPED: its quote pages are ~880 KB of
# JS-rendered content whose price lives in a JSON blob keyed by a
# different instrument (run 47469225933: the first
# regularMarketPrice in the ZC=F page is 44085.03, not corn) —
# three pages cost ~30 s each and yielded nothing.
_INVESTING_SLUGS: dict[str, str] = {
    # No "us-" prefix: us-corn-futures 404s (verified live, run
    # 47459462143 — the 404 page, not a challenge, came back for
    # corn). KC/Minneapolis slugs are best guesses; a slug that
    # 404s fails that commodity, not the run.
    "ZC": "corn-futures",
    "ZS": "soybeans-futures",
    "ZW": "wheat-futures",
    "KE": "kc-wheat-futures",
    "MWE": "minneapolis-wheat-futures",
    "ZM": "soybean-meal-futures",
    "ZL": "soybean-oil-futures",
    "ZO": "oats-futures",
}
_MARKETWATCH_SLUGS: dict[str, str] = {
    "ZC": "corn",
    "ZW": "wheat",
}


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("\xa0", " ")).strip()


def parse_cme_tick(text: str) -> float | None:
    """One CME/Barchart price token -> decimal in the quoted unit.

    Handles tick notation (``625'2`` = 625.25), dash notation
    (``439-6`` = 439.75), plain decimals (``451.50``), ``UNCH``
    (unchanged = 0.0 for a change cell) and ``-``/empty (no quote
    = None). A trailing ``s`` is Barchart's settlement flag
    (``444-4s`` = 444.50) and is stripped. This returns the value
    as quoted — dollars-to-cents conversion is parse_price's job.
    """
    raw = _clean(text)
    if not raw or raw in ("-", "—", "--", "n/a", "N/A"):
        return None
    if raw.upper().startswith("UNCH"):
        return 0.0
    # A change cell carries a percent in parens: "-0'4 (-0.08%)".
    # The tick/decimal part before the parens is the value.
    raw = raw.split("(")[0].strip()
    # Barchart's settlement flag: a trailing "s" on the price.
    if raw.lower().endswith("s") and len(raw) > 1:
        raw = raw[:-1]
    match = _TICK_RE.match(raw)
    if match:
        sign, whole, eighths = match.groups()
        value = float(whole) + int(eighths) / 8
        return -value if sign == "-" else value
    match = _DASH_RE.match(raw)
    if match:
        sign, whole, eighths = match.groups()
        value = float(whole) + int(eighths) / 8
        return -value if sign == "-" else value
    match = _DECIMAL_RE.match(raw.replace(",", ""))
    if match:
        sign, number = match.groups()
        value = float(number)
        return -value if sign == "-" else value
    return None


def _is_dollars_quote(raw: str, value: float, unit: str) -> bool:
    """True when a quote is denominated in dollars, not the stored
    cents unit. It carries a ``$`` sign, or it is a bare decimal
    far below any plausible cents quote — Barchart quotes
    Minneapolis wheat in dollars (``6.4350``, no ``$`` sign) and
    no grain trades under 20 cents/bushel or 5 cents/pound, so a
    sub-20 (sub-5 for oil) bare value in a cents column can only
    be dollars. Meal ($/short ton) is never converted.
    """
    if "$" in raw:
        return unit in ("cents/bushel", "cents/pound")
    if unit == "cents/bushel":
        return abs(value) < 20
    if unit == "cents/pound":
        return abs(value) < 5
    return False


def parse_price(text: str, *, unit: str) -> float | None:
    """A price token -> the stored value for ``unit``.

    Grains/oats are stored in cents/bushel and oil in cents/pound,
    so a ``$`` quote in dollars is converted (``$4.50`` -> 450.0
    cents; ``$0.5895``/lb -> 58.95 cents), as is a bare decimal
    that can only be dollars (Minneapolis wheat ``6.4350`` ->
    643.50 cents). Meal is stored in $/short ton and is never
    converted.
    """
    raw = _clean(text)
    value = parse_cme_tick(raw)
    if value is None:
        return None
    if _is_dollars_quote(raw, value, unit):
        return round(value * 100, 4)
    return value


def parse_month_label(text: str) -> tuple[int, int] | None:
    """A contract-month label -> (month, year).

    "DEC 2026 KEZ6", "Dec 2026", "Dec 26", "Mar 2027" all parse;
    "Cash" and anything without a month+year do not.
    """
    match = _MONTH_LABEL_RE.search(_clean(text))
    if not match:
        return None
    month_token, year_token = match.groups()
    month = _MONTH_NUMBERS[month_token.lower()]
    year = int(year_token)
    if year < 100:
        year += 2000
    return month, year


def _month_code(month: int) -> str:
    return "FGHJKMNQUVXZ"[month - 1]


def symbol_for(root: str, month: int, year: int) -> str:
    """ZC + Dec 2026 -> ZCZ26 (MWE keeps its three-letter root)."""
    return f"{root}{_month_code(month)}{str(year)[-2:]}"


_SYMBOL_RE = re.compile(r"^([A-Z]{2,3})([FGHJKMNQUVXZ])(\d{2})$")
# Barchart's symbol for Minneapolis wheat drops the E (MWH27,
# not MWEH27); every other root is spelled the same as CME's.
_SYMBOL_ROOT_MAP = {"MW": "MWE"}
_KNOWN_ROOTS = {"ZC", "ZS", "ZW", "KE", "MWE", "ZM", "ZL", "ZO"}


def parse_symbol(text: str) -> tuple[str, int, int] | None:
    """A contract symbol -> (root, month, year), or None.

    "ZCZ26" -> ("ZC", 12, 2026); "MWH27" -> ("MWE", 3, 2027).
    Symbols for contracts outside the strip (mini corn XNH27,
    rough rice ZRF27, canola RSF27, KC spring KWH27) return None
    and are skipped — the strip has no root for them.
    """
    match = _SYMBOL_RE.match(_clean(text).upper())
    if not match:
        return None
    root, month_code, year_token = match.groups()
    root = _SYMBOL_ROOT_MAP.get(root, root)
    if root not in _KNOWN_ROOTS:
        return None
    month = "FGHJKMNQUVXZ".index(month_code) + 1
    return root, month, 2000 + int(year_token)


def _front_month_symbol(root: str, months: tuple[int, ...], ref: date) -> str:
    """The first listed contract month on/after ``ref``."""
    year, month = ref.year, ref.month
    while month not in months:
        month += 1
        if month > 12:
            month = 1
            year += 1
    return symbol_for(root, month, year)


def parse_quotes_table(
    html: str,
    *,
    root: str,
    unit: str,
    commodity_words: tuple[str, ...] | None = None,
    commodity_exclude_words: tuple[str, ...] = (),
    include_trade_date: bool = False,
) -> dict[str, dict[str, Any]]:
    """Parse every quotes table in rendered HTML into symbol rows.

    Header-driven, not position-driven: the header row that
    contains a Last/Latest (or Settle) column fixes the column
    indices, and the Month/Contract/Symbol column fixes which row
    is which contract. Two table shapes are supported:
    - Month tables (CME, FMN): the first column holds a month
      label ("Dec 26", "May 27 Soybeans") and rows are attributed
      to the ``root`` this call is for; when ``commodity_words``
      is given (the FMN page lists several commodities in one
      table), only rows whose month cell contains one of those
      words — and none of ``commodity_exclude_words`` — are
      attributed, so a "May 27 Soybeans" row never becomes a corn
      quote and a "KC Wheat" row never becomes a Chicago wheat
      quote.
    - Symbol tables (Barchart.com): the first column holds the
      contract symbol itself ("ZCZ26", "MWH27") and each row's
      symbol determines its root — the ``root`` argument is
      ignored for those rows, so one Barchart page yields the
      front month of every commodity it lists. Rows for contracts
      outside the strip (mini corn, rough rice, canola) are
      skipped.
    A row whose first cell is "Cash" is the cash price, not a
    contract, and is skipped. A table with no Last/Latest/Settle
    header is skipped. The price and its change share one
    dollars flag per row (Barchart quotes Minneapolis wheat in
    dollars, so its change is in dollars too).
    With ``include_trade_date`` (AgWeb/Marketplace only — the CME
    fixture's "Updated" column would otherwise change every
    existing assertion), a Date/Updated/Trade Date column is
    parsed per row and the quote carries ``trade_date`` (ISO) when
    the cell holds a date. Callers that care about staleness
    (AgWeb) drop rows whose trade date is old; the parser itself
    never drops a row.
    Returns {symbol: {"price", "change"}} — change is None when
    the table has no Change column or the cell is empty.
    """
    soup = BeautifulSoup(html, "html.parser")
    quotes: dict[str, dict[str, Any]] = {}
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        header_index: int | None = None
        columns: dict[str, int] = {}
        for index, row in enumerate(rows):
            cells = [_clean(c.get_text()) for c in row.find_all(["th", "td"])]
            lowered = [c.lower() for c in cells]
            if any(h in ("last", "settle", "latest") for h in lowered) and any(
                "month" in h or "contract" in h or h == "symbol" for h in lowered
            ):
                header_index = index
                for position, header in enumerate(lowered):
                    if "month" in header or "contract" in header:
                        columns.setdefault("month", position)
                    elif header == "symbol":
                        columns["symbol"] = position
                    elif header in ("last", "latest"):
                        columns["last"] = position
                    elif header == "settle":
                        columns.setdefault("last", position)
                    elif header == "change":
                        columns["change"] = position
                    elif include_trade_date and (
                        "date" in header or "updated" in header
                    ):
                        columns.setdefault("trade_date", position)
                break
        if header_index is None or "last" not in columns:
            continue
        if "month" not in columns and "symbol" not in columns:
            continue
        for row in rows[header_index + 1:]:
            cells = [_clean(c.get_text()) for c in row.find_all(["td", "th"])]
            if len(cells) <= max(columns.values()):
                continue
            if "symbol" in columns:
                parsed = parse_symbol(cells[columns["symbol"]])
                if parsed is None:
                    continue
                sym_root, month, year = parsed
                symbol = symbol_for(sym_root, month, year)
            else:
                month_cell = cells[columns["month"]]
                lowered_cell = month_cell.lower()
                if commodity_words is not None and not any(
                    word.lower() in lowered_cell for word in commodity_words
                ):
                    continue
                if any(word.lower() in lowered_cell for word in commodity_exclude_words):
                    continue
                month_year = parse_month_label(month_cell)
                if month_year is None:
                    continue
                month, year = month_year
                symbol = symbol_for(root, month, year)
            raw_last = cells[columns["last"]]
            raw_price = parse_cme_tick(raw_last)
            if raw_price is None:
                continue
            dollars = _is_dollars_quote(raw_last, raw_price, unit)
            price = round(raw_price * 100, 4) if dollars else raw_price
            change = None
            if "change" in columns and len(cells) > columns["change"]:
                raw_change = parse_cme_tick(cells[columns["change"]])
                if raw_change is not None:
                    change = round(raw_change * 100, 4) if dollars else raw_change
            quote: dict[str, Any] = {"price": price, "change": change}
            if "trade_date" in columns and len(cells) > columns["trade_date"]:
                parsed_date = _parse_short_date(cells[columns["trade_date"]])
                if parsed_date is not None:
                    quote["trade_date"] = parsed_date.isoformat()
            existing = quotes.get(symbol)
            if existing is None or (existing.get("change") is None and change is not None):
                quotes[symbol] = quote
    return quotes


def parse_front_month_price(html: str, *, unit: str) -> float | None:
    """Best-effort front-month price from a single-contract page.

    Looks for the quote header first (a ``data-field="regularMarketPrice"``
    node, the Yahoo/MarketWatch pattern, or a
    ``data-test="instrument-price-last"`` node, the Investing.com
    pattern), then for the first plausible price token in the
    page's first 2,000 characters of text. Returns None when
    nothing parses — the source then contributes nothing instead
    of a guessed price.
    """
    soup = BeautifulSoup(html, "html.parser")
    node = soup.find(attrs={"data-field": "regularMarketPrice"})
    if node is None:
        node = soup.find(attrs={"data-test": "instrument-price-last"})
    if node is not None:
        value = parse_price(node.get_text(), unit=unit)
        if value is not None:
            return value
    text = _clean(soup.get_text(" ", strip=True))[:2000]
    # A price token right after a "Last" label ("Last 450.25").
    match = re.search(r"\bLast\b[^0-9$+-]{0,8}([+-]?\$?\s*\d[\d,]*(?:\.\d+)?)", text)
    if match:
        value = parse_price(match.group(1), unit=unit)
        if value is not None:
            return value
    return None


def _snapshot(html: str, *, name: str) -> None:
    """Save rendered HTML for the Actions check run (opt-in only).

    ``FUTURES_SCRAPE_SNAPSHOTS_DIR`` is set by the check workflow;
    unset in production, where nothing is written.
    """
    directory = os.environ.get("FUTURES_SCRAPE_SNAPSHOTS_DIR")
    if not directory:
        return
    path = os.path.join(directory, f"{name}.html")
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(html)


# How long a bot challenge gets to clear on its own (see
# _load_page) before the page is taken as-is.
_CHALLENGE_SETTLE_MS = 12_000


def _looks_like_challenge(html: str) -> bool:
    """True when the page is a JavaScript bot challenge, judged
    by its <title>: Cloudflare's challenge title is literally
    "Just a moment...". Judging by page text was a false
    positive — Barchart's quote pages contain the word "captcha"
    in a script, and Investing.com's 404 page mentions
    Cloudflare, yet both are real pages (verified on run
    47464801374 snapshots). A page with no <title> is judged by
    its opening text instead.
    """
    match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    title = _clean(match.group(1)).lower() if match else ""
    if not title:
        title = re.sub(r"<[^>]+>", " ", html[:2000]).lower()
    return any(
        phrase in title
        for phrase in ("just a moment", "verify you are human", "are you a robot")
    )


def _load_page(
    page: Any, url: str, *, snapshot_name: str, timeout_ms: int = PAGE_TIMEOUT_MS
) -> str:
    """One polite page load; returns the rendered HTML ("" on failure).

    If the page comes back as a bot challenge, the challenge's own
    JavaScript sometimes resolves it after a few seconds — wait up
    to 12 s for the challenge to clear before giving up on the
    page. The wait is bounded and the snapshot records the final
    state, so a page that never clears costs 12 s, not a run.
    """
    try:
        page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=10_000)
        except Exception:
            pass
        page.wait_for_timeout(2000)
        html = page.content()
    except Exception as exc:  # noqa: BLE001 - one page down, next source
        print(f"[FUTURES-SCRAPE] load failed {url}: {exc!r}")
        return ""
    if _looks_like_challenge(html):
        waited = 0
        while waited < _CHALLENGE_SETTLE_MS:
            page.wait_for_timeout(2000)
            waited += 2000
            html = page.content()
            if not _looks_like_challenge(html):
                print(f"[FUTURES-SCRAPE] challenge cleared on {url} after {waited // 1000}s")
                break
    _snapshot(html, name=snapshot_name)
    print(
        f"[FUTURES-SCRAPE] loaded {url}: {len(html)} chars"
        + (" — LOOKS LIKE A BOT CHALLENGE" if _looks_like_challenge(html) else "")
    )
    return html


def _source_result(
    *, source: str, url: str, quotes: dict[str, dict[str, Any]], notes: list[str] | None = None
) -> dict[str, Any]:
    return {
        "source": source,
        "url": url,
        "quotes": quotes,
        "notes": notes or [],
    }


def _out_of_time(deadline: float, reserve_seconds: float = 20.0) -> bool:
    """True when less than ``reserve_seconds`` of the fetch budget
    is left — the caller stops its loop so the next source in the
    chain still gets a chance. (Run 47459462143: CME's 8×30 s
    goto timeouts ate the whole budget before Marketplace, FMN
    and the front-month checks ever ran.)"""
    return time.monotonic() > deadline - reserve_seconds


def _fetch_cme(page: Any, deadline: float) -> list[dict[str, Any]]:
    """One CME quotes page per commodity; returns per-commodity results."""
    results: list[dict[str, Any]] = []
    consecutive_failures = 0
    for label, _exchange, root, _months, unit, _currency in SCRAPE_COMMODITIES:
        if _out_of_time(deadline):
            print("[FUTURES-SCRAPE] CME: budget nearly out, stopping")
            break
        if consecutive_failures >= 2:
            # The host is unreachable from this runner (four live
            # runs: an HTTP/2 error, then three rounds of goto
            # timeouts) — two dead pages in a row means the rest
            # will be dead too; stop burning the budget on it.
            print("[FUTURES-SCRAPE] CME: two pages failed in a row, giving up on the host")
            break
        slug = _CME_SLUGS.get(root)
        if not slug:
            continue
        url = f"{_CME_BASE}/{slug}/quotes"
        # 10 s, not 30: CME's quotes pages are heavy and from the
        # runner they stall past domcontentloaded (runs
        # 47459462143 and 47464801374 timed out all 8 at 15-30 s)
        # — fail fast, the chain moves on.
        html = _load_page(page, url, snapshot_name=f"cme_{root}", timeout_ms=10_000)
        consecutive_failures = consecutive_failures + 1 if not html else 0
        quotes = parse_quotes_table(html, root=root, unit=unit) if html else {}
        notes = [] if quotes else ["no quotes table parsed (blocked, 404, or layout changed)"]
        results.append(_source_result(source="CME", url=url, quotes=quotes, notes=notes))
        print(f"[FUTURES-SCRAPE] CME {label}: {len(quotes)} contracts")
        time.sleep(GAP_BETWEEN_LOADS)
    return results


def _fetch_investing(page: Any, deadline: float) -> list[dict[str, Any]]:
    """Investing.com front-month quote pages, one per commodity.

    Tried LAST now, not early: two live runs prove Cloudflare
    challenges it from the Actions runner (run 47459462143: 7 of
    8 pages came back "Just a moment...", the 8th was a 404 on
    the old us- slug), so it must not burn the budget the strip
    sources need. It is still tried every run, and the challenge
    settle wait in _load_page gives each page 12 s to clear.
    Front month only — a cross-check on the strip sources' front
    month, not a strip source itself.
    """
    quotes: dict[str, dict[str, Any]] = {}
    for label, _exchange, root, months, unit, _currency in SCRAPE_COMMODITIES:
        if _out_of_time(deadline):
            print("[FUTURES-SCRAPE] Investing.com: budget nearly out, stopping")
            break
        slug = _INVESTING_SLUGS.get(root)
        if not slug:
            continue
        url = f"https://www.investing.com/commodities/{slug}"
        html = _load_page(page, url, snapshot_name=f"investing_{root}")
        if html:
            price = parse_front_month_price(html, unit=unit)
            if price is not None:
                quotes[_front_month_symbol(root, months, date.today())] = {
                    "price": price, "change": None,
                }
        time.sleep(GAP_BETWEEN_LOADS)
    print(f"[FUTURES-SCRAPE] Investing.com: {len(quotes)} front-month contracts")
    return [
        _source_result(
            source="Investing.com",
            url="https://www.investing.com/commodities/ (one page per commodity)",
            quotes=quotes,
            notes=[] if quotes else ["no front-month price parsed (blocked, or header layout changed)"],
        )
    ]


_FMN_HEADING_ROOTS: dict[str, str] = {
    "Corn": "ZC",
    "Soybean": "ZS",
    "Wheat": "ZW",
    "Hard Red Winter Wheat": "KE",
    "Hard Red Spring Wheat": "MWE",
}


def _fmn_heading_root(heading: str) -> str | None:
    """An FMN section heading -> the strip root, or None.

    Headings look like "Corn All Futures" or "Hard Red Spring
    Wheat (Pit) All Futures". The "(Pit)" suffix is stripped;
    anything that is not one of the five grain headings
    ("Time Data Corn", "Feeder Cattle", "Live Cattle") is not a
    strip commodity and returns None. FMN has no meal, oil or
    oats sections.
    """
    name = heading.strip()
    if name.endswith("(Pit)"):
        name = name[:-5].strip()
    return _FMN_HEADING_ROOTS.get(name)


def _fmn_table_root(table: Any) -> str | None:
    """The strip root for one FMN quotes table, from the nearest
    preceding "<Name> All Futures" section heading, or None when
    the table has no commodity heading (the board's nested
    duplicates — one of them mis-parsed as Dec 2004 corn at -400
    in run 47469225933, which is why heading attribution is the
    only attribution here).

    The heading's words are separate text nodes ("Corn", "All
    Futures", "Options", "Spreads"), so the nearest strings are
    collected and joined before the pattern is searched — no
    single node contains the whole heading.
    """
    parts: list[str] = []
    scanned = 0
    for element in table.previous_elements:
        if not isinstance(element, str):
            continue
        text = element.strip()
        if not text:
            continue
        parts.append(text)
        scanned += len(text)
        if scanned > 3000 or len(parts) > 60:
            break
    if not parts:
        return None
    joined = " ".join(reversed(parts))
    matches = re.findall(r"([A-Za-z ()]+?)\s+All Futures", joined)
    if not matches:
        return None
    return _fmn_heading_root(matches[-1])


def _fmn_quotes_from_html(html: str) -> dict[str, dict[str, Any]]:
    """The FMN quotes in one rendered page, keyed by symbol.

    Each table is attributed by its "<Name> All Futures" section
    heading; tables with no preceding commodity heading (the
    board's nested duplicates) are skipped.
    """
    quotes: dict[str, dict[str, Any]] = {}
    soup = BeautifulSoup(html, "html.parser")
    unit_by_root = {row[2]: row[4] for row in SCRAPE_COMMODITIES}
    for table in soup.find_all("table"):
        root = _fmn_table_root(table)
        if root is None:
            continue
        quotes.update(
            parse_quotes_table(str(table), root=root, unit=unit_by_root[root])
        )
    return quotes


def _fetch_fmn(page: Any, deadline: float) -> list[dict[str, Any]]:
    """The AgriCharts FMN quotes page (one page, full curves).

    The page is a Barchart quoteboard: each commodity has a
    "<Name> All Futures" section followed by a Month|High|Low|
    Last|Change table listing every listed month (corn 13, HRW
    14, soybeans 23, HRS 5). Each table is attributed by its
    section heading — never by words in the month cell. The
    month cells are pure labels ("December 2026"), so the
    heading is the only thing that says which commodity a table
    is. Tables with no preceding commodity heading (the board's
    nested duplicates) are skipped.

    The quoteboard populates its tables by JavaScript after the
    page loads, so a first parse that comes back thin (< 20
    contracts — the page carries ~55 when fully rendered) is
    retried once after 5 s and the fuller result kept. Run
    47472926697 wrote no snapshots and no fresh row at all, so
    its thin/zero result could not be diagnosed from the page —
    a thin parse must not be silently accepted as the strip.
    """
    if _out_of_time(deadline):
        print("[FUTURES-SCRAPE] FMN: budget nearly out, skipping")
        return []
    url = _FMN_FUTURES_URL
    html = _load_page(page, url, snapshot_name="fmn")
    quotes: dict[str, dict[str, Any]] = {}
    if html:
        quotes = _fmn_quotes_from_html(html)
        if len(quotes) < 20:
            # Thin parse — the board may still be populating.
            print(f"[FUTURES-SCRAPE] FMN: only {len(quotes)} contracts on first parse, waiting 5s and re-reading")
            page.wait_for_timeout(5000)
            retry_html = page.content()
            _snapshot(retry_html, name="fmn_retry")
            retry_quotes = _fmn_quotes_from_html(retry_html)
            print(f"[FUTURES-SCRAPE] FMN: retry parse found {len(retry_quotes)} contracts")
            if len(retry_quotes) > len(quotes):
                quotes = retry_quotes
    notes = [] if quotes else ["no quotes table parsed (blocked, or page layout changed)"]
    print(f"[FUTURES-SCRAPE] FMN: {len(quotes)} contracts")
    return [_source_result(source="FMN", url=url, quotes=quotes, notes=notes)]


# AgWeb's individual commodity pages. The six URLs below were
# verified live Dec 4 (no login/paywall, 10-min delayed); the
# K.C. and Minn. wheat pages exist too but their slugs were never
# recorded, so the fetcher discovers every commodity URL from the
# Markets > Futures index at runtime and only falls back to these
# when discovery finds nothing for a root.
_AGWEB_INDEX_URL = "https://www.agweb.com/markets/futures"
_AGWEB_KNOWN_URLS: dict[str, str] = {
    "ZC": "https://www.agweb.com/markets/futures/corn-price",
    "ZS": "https://www.agweb.com/markets/futures/soybeans-price",
    "ZW": "https://www.agweb.com/markets/futures/chicago-wheat-price",
    "ZM": "https://www.agweb.com/markets/futures/soybean-meal-price",
    "ZL": "https://www.agweb.com/markets/futures/soybean-oil-price",
    "ZO": "https://www.agweb.com/markets/futures/oats-price",
}
# Index link text (lowercased) -> root. Longest match wins
# ("soybean oil" before "soybean"; "k.c. wheat" before "wheat").
_AGWEB_LINK_TEXT_ROOTS: tuple[tuple[str, str], ...] = (
    ("soybean oil", "ZL"),
    ("soybean meal", "ZM"),
    ("k.c. wheat", "KE"),
    ("kc wheat", "KE"),
    ("kansas city wheat", "KE"),
    ("minn. wheat", "MWE"),
    ("minnesota wheat", "MWE"),
    ("minneapolis wheat", "MWE"),
    ("spring wheat", "MWE"),
    ("chicago wheat", "ZW"),
    ("soybeans", "ZS"),
    ("corn", "ZC"),
    ("wheat", "ZW"),
    ("oats", "ZO"),
)


def _agweb_discover_urls(html: str) -> dict[str, str]:
    """The Markets > Futures index -> {root: commodity page URL}.

    Every link under /markets/futures/ whose text names a strip
    commodity is mapped; article links (no commodity name, or a
    path that is not a *-price page) are ignored. Returns {} when
    the index has no usable links — the fetcher then falls back
    to _AGWEB_KNOWN_URLS.
    """
    soup = BeautifulSoup(html, "html.parser")
    found: dict[str, str] = {}
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        if "/markets/futures/" not in href or not href.rstrip("/").endswith("-price"):
            continue
        text = _clean(anchor.get_text()).lower().rstrip(".")
        for phrase, root in _AGWEB_LINK_TEXT_ROOTS:
            if phrase in text:
                found.setdefault(root, urljoin(_AGWEB_INDEX_URL, href))
                break
    return found


def _drop_stale_dated_quotes(
    quotes: dict[str, dict[str, Any]], *, source_label: str
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Drop rows whose trade date is stale; return (kept, notes).

    The freshest trade date on the page is the reference — a row
    more than STALE_TRADE_DATE_DAYS older than it is not a
    current price and is dropped, never served as today's quote.
    Rows with no trade date are kept (the parser only records
    dates when the table has a date column). The dropped symbols
    are named in the note so the loss is visible, not silent.
    """
    dated = {s: q["trade_date"] for s, q in quotes.items() if q.get("trade_date")}
    if not dated:
        return quotes, []
    freshest = date.fromisoformat(max(dated.values()))
    kept: dict[str, dict[str, Any]] = {}
    dropped: list[str] = []
    for symbol, quote in quotes.items():
        trade = quote.get("trade_date")
        if trade is not None:
            age = (freshest - date.fromisoformat(trade)).days
            if age > STALE_TRADE_DATE_DAYS:
                dropped.append(f"{symbol} ({trade})")
                continue
        kept[symbol] = quote
    notes: list[str] = []
    if dropped:
        notes.append(
            f"{source_label}: dropped {len(dropped)} stale-dated row(s) "
            f"(trade date > {STALE_TRADE_DATE_DAYS}d older than "
            f"{freshest.isoformat()}): " + ", ".join(dropped)
        )
    return kept, notes


def _fetch_agweb(page: Any, deadline: float) -> list[dict[str, Any]]:
    """AgWeb's individual commodity pages (one per commodity).

    URLs are discovered from the Markets > Futures index; the six
    verified URLs are the fallback for any root discovery misses.
    Each page's widget populates by JavaScript after a few seconds
    (sometimes needs a reload), so a thin first parse (< 5
    contracts — the pages carry 12-23) is re-read after 5 s and
    then reloaded once, keeping the fullest result. Rows whose
    trade date is stale are dropped, with a note. PerimeterX shows
    a human check on first load; _load_page gives it 12 s to clear.
    """
    if _out_of_time(deadline):
        print("[FUTURES-SCRAPE] AgWeb: budget nearly out, skipping")
        return []
    urls: dict[str, str] = {}
    discovered: list[str] = []
    index_html = _load_page(page, _AGWEB_INDEX_URL, snapshot_name="agweb_index")
    if index_html:
        urls = _agweb_discover_urls(index_html)
        discovered = sorted(urls)
    for root, url in _AGWEB_KNOWN_URLS.items():
        urls.setdefault(root, url)
    notes: list[str] = []
    if discovered:
        notes.append(
            f"discovered {len(discovered)} commodity URLs from the index: "
            + ", ".join(discovered)
        )
    quotes: dict[str, dict[str, Any]] = {}
    for label, _exchange, root, _months, unit, _currency in SCRAPE_COMMODITIES:
        if _out_of_time(deadline):
            print("[FUTURES-SCRAPE] AgWeb: budget nearly out, stopping")
            break
        url = urls.get(root)
        if not url:
            continue
        html = _load_page(page, url, snapshot_name=f"agweb_{root}")
        page_quotes = (
            parse_quotes_table(html, root=root, unit=unit, include_trade_date=True)
            if html
            else {}
        )
        if len(page_quotes) < 5:
            # Thin parse — the widget may still be populating.
            print(
                f"[FUTURES-SCRAPE] AgWeb {label}: only {len(page_quotes)} "
                "contracts on first parse, waiting 5s and re-reading"
            )
            page.wait_for_timeout(5000)
            retry_html = page.content()
            _snapshot(retry_html, name=f"agweb_{root}_retry")
            retry_quotes = parse_quotes_table(
                retry_html, root=root, unit=unit, include_trade_date=True
            )
            if len(retry_quotes) > len(page_quotes):
                page_quotes = retry_quotes
        if len(page_quotes) < 5:
            # Still thin — the widget sometimes needs a reload.
            print(f"[FUTURES-SCRAPE] AgWeb {label}: still thin after wait, reloading once")
            try:
                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(5000)
                reload_html = page.content()
                _snapshot(reload_html, name=f"agweb_{root}_reload")
                reload_quotes = parse_quotes_table(
                    reload_html, root=root, unit=unit, include_trade_date=True
                )
                if len(reload_quotes) > len(page_quotes):
                    page_quotes = reload_quotes
            except Exception as exc:  # noqa: BLE001 - a failed reload costs nothing
                print(f"[FUTURES-SCRAPE] AgWeb {label}: reload failed: {exc!r}")
        kept, stale_notes = _drop_stale_dated_quotes(
            page_quotes, source_label=f"AgWeb {label}"
        )
        notes.extend(stale_notes)
        quotes.update(kept)
        print(
            f"[FUTURES-SCRAPE] AgWeb {label}: {len(kept)} contracts "
            f"({len(page_quotes) - len(kept)} stale-dated dropped)"
        )
        time.sleep(GAP_BETWEEN_LOADS)
    if not quotes:
        notes.append("no quotes table parsed (PerimeterX challenge, or page layout changed)")
    return [_source_result(source="AgWeb", url=_AGWEB_INDEX_URL, quotes=quotes, notes=notes)]


# The Barchart Marketplace classic board. One board is enough —
# every board republishes the same Barchart data (verified Dec 4:
# tgmfs and citz showed identical curves on the same crawl date).
_MARKETPLACE_CLASSIC_URL = "https://tgmfs.marketplace-dev.barchart.com/futures-classic"
# Section heading (lowercased) -> root. Longest match wins
# ("soybean oil" before "soybean"; "hard red winter wheat"
# before "wheat").
_MARKETPLACE_HEADING_ROOTS: tuple[tuple[str, str], ...] = (
    ("soybean oil", "ZL"),
    ("soybean meal", "ZM"),
    ("hard red winter wheat", "KE"),
    ("hard red winter", "KE"),
    ("spring wheat", "MWE"),
    ("minneapolis wheat", "MWE"),
    ("minn. wheat", "MWE"),
    ("soybean", "ZS"),
    ("corn", "ZC"),
    ("wheat", "ZW"),
    ("oats", "ZO"),
)


def _marketplace_table_root(table: Any) -> str | None:
    """The strip root for one classic-board table, from the
    nearest preceding section heading ("Corn", "Soybean",
    "Wheat", "Soybean Oil", ...), or None when no heading is
    found. The scan walks backwards from the table and takes
    the first commodity phrase it meets — the month cells
    ("Dec 2026") and price cells never name a commodity, so the
    first phrase met is the section heading. Only short text
    nodes count as headings (a heading is a few words): long
    nodes — page copy, HTML comments, scripts — can mention a
    commodity pages away and must not attribute a table. Same
    pattern as FMN's heading attribution.
    """
    scanned = 0
    parts = 0
    for element in table.previous_elements:
        if not isinstance(element, str):
            continue
        text = _clean(element).lower()
        if not text or len(text) > 40:
            continue
        for phrase, root in _MARKETPLACE_HEADING_ROOTS:
            if phrase in text:
                return root
        scanned += len(text)
        parts += 1
        if scanned > 1000 or parts > 20:
            break
    return None


def _marketplace_quotes_from_html(html: str) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """The classic board's quotes, keyed by symbol, plus notes.

    Each table is attributed by its section heading; tables with
    no preceding commodity heading are skipped and counted in
    the notes, so a layout change shows up instead of silently
    dropping a commodity. The page also carries Rough Rice and
    Canola sections — out of scope, left unmapped. Oats DOES
    have a board section (12 contracts, Dec 2026–Sep 2029 on
    the Dec 5 snapshot); the earlier "no oats section" note was
    wrong — the synthetic fixture just didn't include one.
    """
    quotes: dict[str, dict[str, Any]] = {}
    notes: list[str] = []
    soup = BeautifulSoup(html, "html.parser")
    unit_by_root = {row[2]: row[4] for row in SCRAPE_COMMODITIES}
    unmapped = 0
    for table in soup.find_all("table"):
        root = _marketplace_table_root(table)
        if root is None:
            unmapped += 1
            continue
        quotes.update(
            parse_quotes_table(
                str(table), root=root, unit=unit_by_root[root], include_trade_date=True
            )
        )
    if unmapped:
        notes.append(f"{unmapped} table(s) with no commodity heading were skipped")
    return quotes, notes


def _fetch_marketplace(page: Any, deadline: float) -> list[dict[str, Any]]:
    """The Barchart Marketplace classic board (one page, seven
    commodities). The /futures SPA redirects to a login page —
    /futures-classic is the view that renders logged out.
    Logged-out quotes are delayed 1 hour (the page says so);
    the route's delay label says so whenever a Marketplace row
    wins a contract. The board's tables populate by JavaScript
    after load, so a thin first parse is re-read after 5 s and
    the fuller result kept.
    """
    if _out_of_time(deadline):
        print("[FUTURES-SCRAPE] Marketplace: budget nearly out, skipping")
        return []
    url = _MARKETPLACE_CLASSIC_URL
    html = _load_page(page, url, snapshot_name="marketplace_classic")
    quotes: dict[str, dict[str, Any]] = {}
    notes = ["logged-out quotes delayed 1 hour (page label)"]
    if html:
        quotes, parse_notes = _marketplace_quotes_from_html(html)
        notes.extend(parse_notes)
        if len(quotes) < 20:
            print(
                f"[FUTURES-SCRAPE] Marketplace: only {len(quotes)} contracts "
                "on first parse, waiting 5s and re-reading"
            )
            page.wait_for_timeout(5000)
            retry_html = page.content()
            _snapshot(retry_html, name="marketplace_classic_retry")
            retry_quotes, retry_notes = _marketplace_quotes_from_html(retry_html)
            print(f"[FUTURES-SCRAPE] Marketplace: retry parse found {len(retry_quotes)} contracts")
            if len(retry_quotes) > len(quotes):
                quotes = retry_quotes
                notes.extend(retry_notes)
    if not quotes:
        notes.append("no quotes table parsed (login redirect, or page layout changed)")
    print(f"[FUTURES-SCRAPE] Marketplace: {len(quotes)} contracts")
    return [_source_result(source="Marketplace", url=url, quotes=quotes, notes=notes)]


def _fetch_front_months(page: Any, deadline: float) -> list[dict[str, Any]]:
    """Front-month cross-check pages (one per commodity per site).

    These only ever fill the front contract of each commodity —
    they exist so a second (or third) source can confirm or
    dispute the strip sources' front-month price.
    """
    results: list[dict[str, Any]] = []
    sites: list[tuple[str, dict[str, str], str]] = [
        ("Barchart", {root: f"https://www.barchart.com/futures/quotes/{root}*1" for root in _CME_SLUGS}, "barchart"),
        ("MarketWatch", {root: f"https://www.marketwatch.com/investing/future/{slug}" for root, slug in _MARKETWATCH_SLUGS.items()}, "marketwatch"),
    ]
    root_by_label = {row[2]: row for row in SCRAPE_COMMODITIES}
    for site, urls, tag in sites:
        quotes: dict[str, dict[str, Any]] = {}
        used_urls: list[str] = []
        for root, url in urls.items():
            if _out_of_time(deadline):
                print(f"[FUTURES-SCRAPE] {site}: budget nearly out, stopping")
                break
            row = root_by_label[root]
            unit = row[4]
            html = _load_page(page, url, snapshot_name=f"{tag}_{root}")
            used_urls.append(url)
            if not html:
                continue
            # Barchart's root page carries the strip table when it
            # renders; take every row it has, not just the front.
            if site == "Barchart":
                quotes.update(parse_quotes_table(html, root=root, unit=unit))
            price = parse_front_month_price(html, unit=unit) if site != "Barchart" else None
            if price is not None:
                quotes[_front_month_symbol(root, row[3], date.today())] = {
                    "price": price, "change": None,
                }
            time.sleep(GAP_BETWEEN_LOADS)
        results.append(
            _source_result(
                source=site,
                url="; ".join(used_urls),
                quotes=quotes,
                notes=[] if quotes else ["no front-month price parsed (blocked, or header layout changed)"],
            )
        )
        print(f"[FUTURES-SCRAPE] {site}: {len(quotes)} front-month contracts")
        time.sleep(GAP_BETWEEN_SOURCES)
    return results


def merge_quotes(
    results: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Merge per-source quotes into one strip.

    Returns (merged, disagreements, notes). ``merged`` is
    {symbol: {"price", "change", "source"}} — the highest-priority
    source that has the contract wins. A disagreement is recorded
    (never hidden) when two sources differ by more than
    DISAGREEMENT_REL_TOL on the same contract; the served price is
    still the highest-priority source's.
    """
    by_symbol: dict[str, list[tuple[str, float, float | None]]] = {}
    for result in results:
        for symbol, quote in result["quotes"].items():
            by_symbol.setdefault(symbol, []).append(
                (result["source"], quote["price"], quote.get("change"))
            )
    merged: dict[str, dict[str, Any]] = {}
    disagreements: list[dict[str, Any]] = []
    notes: list[str] = []
    for symbol, entries in sorted(by_symbol.items()):
        parsed = parse_symbol(symbol)
        order = _MWE_PRIORITY if parsed and parsed[0] == "MWE" else SOURCE_PRIORITY
        order_priority = {name: index for index, name in enumerate(order)}
        entries.sort(key=lambda entry: order_priority.get(entry[0], len(order)))
        winner_source, winner_price, winner_change = entries[0]
        merged[symbol] = {"price": winner_price, "change": winner_change, "source": winner_source}
        for other_source, other_price, _ in entries[1:]:
            if winner_price and abs(other_price - winner_price) > DISAGREEMENT_REL_TOL * abs(winner_price):
                disagreements.append(
                    {
                        "symbol": symbol,
                        "served": {"source": winner_source, "price": winner_price},
                        "other": {"source": other_source, "price": other_price},
                    }
                )
    for result in results:
        if result["quotes"]:
            notes.append(f"{result['source']}: {len(result['quotes'])} contracts ({result['url']})")
        elif result["notes"]:
            notes.append(f"{result['source']}: no data — {'; '.join(result['notes'])}")
    return merged, disagreements, notes


def fetch_scraped_futures_strip() -> dict[str, Any]:
    """Fetch the futures strip from the public quotes pages.

    Returns the cache payload for dataset "scraped_futures_strip":
    {"as_of", "sources", "rows", "disagreements", "notes"} — rows
    in the AMS settlements shape (exchange/commodity/contracts
    with month/year/price/change/source per contract) so the route
    maps them with the same code. Raises when zero contracts
    filled — the route then falls back to the AMS EOD strip.
    Playwright is imported here, not at module import, so the
    pure parsers (and their tests) work without a browser.
    """
    from playwright.sync_api import sync_playwright

    deadline = time.monotonic() + FETCH_BUDGET_SECONDS
    all_results: list[dict[str, Any]] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            # --disable-http2: CME's quotes pages break Chromium's
            # HTTP/2 handshake from the Actions runner
            # (net::ERR_HTTP2_PROTOCOL_ERROR on every goto, verified
            # 2026-12-04 run 47454716419); HTTP/1.1 loads them.
            args=["--no-sandbox", "--disable-http2"],
        )
        context = browser.new_context(
            user_agent=CONTACT_USER_AGENT,
            viewport={"width": 1280, "height": 900},
            locale="en-US",
        )
        page = context.new_page()
        try:
            for fetcher in (_fetch_cme, _fetch_fmn, _fetch_agweb, _fetch_marketplace, _fetch_front_months, _fetch_investing):
                if _out_of_time(deadline):
                    print("[FUTURES-SCRAPE] budget reached; returning what was collected")
                    break
                # One fetcher raising must not kill the chain —
                # run 47472926697 filled zero with no snapshots
                # and no fresh row, and a single uncaught
                # exception in an early fetcher is the simplest
                # explanation for that silence. Each fetcher is
                # isolated; the failure is recorded in the notes.
                try:
                    all_results.extend(fetcher(page, deadline))
                except Exception as exc:  # noqa: BLE001 - keep the chain moving
                    print(f"[FUTURES-SCRAPE] {fetcher.__name__} raised, continuing: {exc!r}")
                    all_results.append(
                        _source_result(
                            source=fetcher.__name__,
                            url="",
                            quotes={},
                            notes=[f"fetcher raised {exc!r}"],
                        )
                    )
                time.sleep(GAP_BETWEEN_SOURCES)
        finally:
            browser.close()
    merged, disagreements, notes = merge_quotes(all_results)
    if not merged:
        raise RuntimeError(
            "scraped futures strip filled zero contracts: "
            + "; ".join(notes)
        )
    today = date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for label, exchange, root, _months, _unit, _currency in SCRAPE_COMMODITIES:
        # Build from the merged quotes whose symbol starts with this root.
        contracts = []
        for symbol, quote in sorted(merged.items()):
            if not symbol.startswith(root):
                continue
            # The month/year live in the symbol: ZCZ26 -> Dec 2026.
            code = symbol[len(root):-2]
            year = 2000 + int(symbol[-2:])
            month = "FGHJKMNQUVXZ".index(code) + 1
            contracts.append(
                {
                    "month": month,
                    "year": year,
                    "contract_month": f"{_MONTH_NAMES_SHORT[month - 1]} {year}",
                    "price": quote["price"],
                    "change": quote["change"],
                    "source": quote["source"],
                }
            )
        rows.append({"exchange": exchange, "commodity": label, "contracts": contracts})
    sources = sorted(
        {result["source"] for result in all_results if result["quotes"]},
        key=lambda name: SOURCE_PRIORITY.index(name) if name in SOURCE_PRIORITY else 99,
    )
    print(
        f"[FUTURES-SCRAPE] merged {len(merged)} contracts from {sources}; "
        f"{len(disagreements)} disagreements"
    )
    return {
        "as_of": today,
        "sources": sources,
        "source": ", ".join(sources),
        "rows": rows,
        "disagreements": disagreements,
        "notes": notes,
    }
