"""Slice-3 research collectors: news, drought, ethanol, barge, river levels.

Every upstream below was verified live on 2026-12-06 before it was
built in (see the slice-3 report) — nothing here rests on a guessed
source:

- News: USDA NASS newsroom RSS (``https://www.nass.usda.gov/rss/news.xml``,
  393 items live). usda.gov's own press-release RSS and the FAS
  newsroom both return HTTP 403 (Akamai) to plain fetches — bot
  evasion was NOT chased; NASS is the feed.
- Drought: U.S. Drought Monitor REST statistics, no key. State
  endpoint ``StateStatistics/GetDroughtSeverityStatisticsByAreaPercent``
  (one FIPS area per call) plus ``USStatistics/...`` with aoi=conus
  for the national aggregate. ``statisticsType=1`` returns
  CUMULATIVE percentages — d1 is "D1 or worse", not "D1 only" — so
  the fields are named ``d1_or_worse_pct`` etc., never bare ``d1``.
- Ethanol: EIA API v2, key-gated. Routes verified live with EIA's
  published DEMO_KEY (discovery only — never used in production):
  ``petroleum/pnp/wprode`` (production, series
  ``W_EPOOXE_YOP_<area>_MBBLD``) and ``petroleum/stoc/wstk``
  (stocks, series ``W_EPOOXE_SAE_<area>_MBBL``). Without a key the
  fetcher raises ``ResearchKeyRequired`` and never calls the API;
  the free key is Adam's step.
- Barge: USDA AMS Grain Transportation Report public XLSX files.
  Table 9 (``GTRFigure10Table9.xlsx``, sheet ``Table 9_data``) is
  the weekly barge spot rate (% of 1976 tariff) by river segment;
  Table 10 (``GTRTable10.xlsx``, sheet ``Socrata_Data``) is weekly
  barged grain movements by lock, in tons. (Tables 6/7 are rail
  tariffs, not barge — checked, not assumed.)
- River levels: USGS NWIS instantaneous values (parameterCd 00065,
  gage height, feet) at three verified Mississippi gauges — St.
  Louis 07010000, Thebes 07022000, Baton Rouge 07374000. Memphis
  07032000 and Cairo 03611500 return NO 00065 series from NWIS, so
  they are not included. Europe: PEGELONLINE (WSV) current
  measurements — Rhine at Kaub, Danube at Korneuburg. Panama:
  the Panama Canal Authority EVTMS daily PDF
  (``GatunWaterIndicators.pdf``) — GrainStats cites the same EVTMS
  reports as its source — parsed with pypdf (already a dependency
  for the AMS PDF adapter). The PDF's text is glyph-fragmented, so
  the parser strips all whitespace and requires the anchor
  ``OfficialGatunWaterLevel`` next to the value; if the anchor or
  the value is absent the gauge is reported unavailable, never
  guessed.

Conventions follow ``app.services.research``: contact User-Agent,
shared 30 s timeout, ``ResearchKeyRequired`` / ``ResearchUpstreamError``,
and parsers never invent a number — a value that is not in the
source is simply absent (recorded in ``unavailable`` where the
payload carries it).
"""

from __future__ import annotations

import email.utils
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any

import requests
from pypdf import PdfReader

from app.core.config import settings
from app.services.research import ResearchKeyRequired, ResearchUpstreamError

# ---------------------------------------------------------------------------
# Shared HTTP helpers (same shape as research.py's fetchers)
# ---------------------------------------------------------------------------


def _headers() -> dict[str, str]:
    return {"User-Agent": settings.research_user_agent}


def _get_json(
    url: str, *, params: dict[str, Any] | None = None, extra_headers: dict[str, str] | None = None
) -> Any:
    """GET a URL and return the decoded JSON payload."""
    headers = _headers()
    if extra_headers:
        headers.update(extra_headers)
    try:
        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=settings.research_http_timeout_seconds,
        )
    except requests.RequestException as exc:
        raise ResearchUpstreamError(f"Request to {url} failed: {exc}") from exc
    if response.status_code == 429:
        raise ResearchUpstreamError(f"Rate limited (429) by {url}; back off and retry later.")
    if response.status_code >= 400:
        raise ResearchUpstreamError(f"Upstream {url} returned HTTP {response.status_code}.")
    try:
        return response.json()
    except ValueError as exc:
        raise ResearchUpstreamError(f"Upstream {url} did not return JSON.") from exc


def _get_bytes(url: str) -> bytes:
    """GET a URL and return the raw bytes (XLSX / PDF downloads)."""
    try:
        response = requests.get(
            url, headers=_headers(), timeout=settings.research_http_timeout_seconds
        )
    except requests.RequestException as exc:
        raise ResearchUpstreamError(f"Download of {url} failed: {exc}") from exc
    if response.status_code == 429:
        raise ResearchUpstreamError(f"Rate limited (429) by {url}; back off and retry later.")
    if response.status_code >= 400:
        raise ResearchUpstreamError(f"Download of {url} returned HTTP {response.status_code}.")
    return response.content


def _get_text(url: str) -> str:
    """GET a URL and return the response text (RSS feed)."""
    try:
        response = requests.get(
            url, headers=_headers(), timeout=settings.research_http_timeout_seconds
        )
    except requests.RequestException as exc:
        raise ResearchUpstreamError(f"Request to {url} failed: {exc}") from exc
    if response.status_code == 429:
        raise ResearchUpstreamError(f"Rate limited (429) by {url}; back off and retry later.")
    if response.status_code >= 400:
        raise ResearchUpstreamError(f"Upstream {url} returned HTTP {response.status_code}.")
    return response.text


def _as_float(value: Any) -> float | None:
    """Coerce a cell value to float; 'n/a', '-', '' and None become None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if text in ("", "n/a", "N/A", "-", "--"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# News — USDA NASS newsroom RSS
# ---------------------------------------------------------------------------

NASS_NEWS_RSS_URL = "https://www.nass.usda.gov/rss/news.xml"
NASS_NEWS_SOURCE = "USDA NASS Newsroom"

_GRAIN_KEYWORDS = re.compile(
    r"\b(corn|soybean|soy|wheat|grain|crop|ethanol|barge|export|harvest|"
    r"planting|oat|barley|sorghum|rice|canola|livestock|cattle|hog)\b",
    re.IGNORECASE,
)
_HTML_TAG = re.compile(r"<[^>]+>")


def parse_nass_rss_text(text: str, *, limit: int = 50) -> list[dict[str, Any]]:
    """Parse the NASS news RSS feed into item dicts.

    Every item in the feed is kept (NASS news is all agriculture);
    ``grain_related`` flags the items matching grain keywords so the
    research page can lead with them. A malformed item is skipped,
    never partially invented.
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ResearchUpstreamError(f"NASS news feed is not valid XML: {exc}") from exc
    channel = root.find("channel")
    if channel is None:
        raise ResearchUpstreamError("NASS news feed has no <channel> element.")
    items: list[dict[str, Any]] = []
    for element in channel.findall("item"):
        title = (element.findtext("title") or "").strip()
        link = (element.findtext("link") or "").strip()
        if not title or not link:
            continue
        raw_date = (element.findtext("pubDate") or "").strip()
        published: str | None = None
        if raw_date:
            try:
                published = email.utils.parsedate_to_datetime(raw_date).isoformat()
            except (TypeError, ValueError):
                published = None
        description = (element.findtext("description") or "").strip()
        summary = _HTML_TAG.sub("", description)
        summary = re.sub(r"\s+", " ", summary).strip()
        if len(summary) > 500:
            summary = summary[:497].rstrip() + "..."
        haystack = f"{title} {summary}"
        items.append(
            {
                "title": title,
                "link": link,
                "published": published,
                "summary": summary,
                "grain_related": bool(_GRAIN_KEYWORDS.search(haystack)),
                "source": NASS_NEWS_SOURCE,
            }
        )
        if len(items) >= limit:
            break
    return items


def fetch_nass_news(*, limit: int = 50) -> dict[str, Any]:
    """Fetch the NASS news feed (cache payload for dataset ``research_news``)."""
    text = _get_text(NASS_NEWS_RSS_URL)
    items = parse_nass_rss_text(text, limit=limit)
    return {
        "items": items,
        "count": len(items),
        "grain_related_count": sum(1 for item in items if item["grain_related"]),
        "source": NASS_NEWS_SOURCE,
        "feed_url": NASS_NEWS_RSS_URL,
    }


# ---------------------------------------------------------------------------
# Drought — U.S. Drought Monitor REST statistics
# ---------------------------------------------------------------------------

USDM_BASE_URL = "https://usdmdataservices.unl.edu/api"
USDM_SOURCE = "U.S. Drought Monitor (UNL / NOAA / USDA)"

# The grain states, as (abbreviation, 2-digit FIPS). One API call per
# state; the warmup runs this twice daily and each call is a small
# JSON document. Colorado / Arkansas / Kentucky / Tennessee are
# omitted — the list is the top corn / soybean / wheat states.
DROUGHT_STATES: tuple[tuple[str, str], ...] = (
    ("IA", "19"),
    ("IL", "17"),
    ("NE", "31"),
    ("MN", "27"),
    ("IN", "18"),
    ("MO", "29"),
    ("SD", "46"),
    ("ND", "38"),
    ("KS", "20"),
    ("OH", "39"),
    ("WI", "55"),
    ("MI", "26"),
    ("TX", "48"),
    ("OK", "40"),
    ("WA", "53"),
    ("MT", "30"),
)


def _usdm_window() -> tuple[str, str]:
    """Date window for the USDM call: the last 14 days, m/d/Y.

    The Monitor publishes weekly (Thursdays); a 14-day window always
    contains the latest map even if a release slips a few days.
    """
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=13)
    return f"{start.month}/{start.day}/{start.year}", f"{end.month}/{end.day}/{end.year}"


def parse_usdm_rows(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Take the latest map date from one USDM statistics response.

    ``statisticsType=1`` is cumulative, so d1 means "D1 or worse".
    Returns None when the response holds no usable row.
    """
    best: dict[str, Any] | None = None
    best_date = ""
    for row in rows:
        map_date = str(row.get("mapDate") or "")[:10]
        if not map_date or map_date < best_date:
            continue
        none = _as_float(row.get("none"))
        if none is None:
            continue
        best_date = map_date
        best = {
            "map_date": map_date,
            "none_pct": none,
            "d0_pct": _as_float(row.get("d0")),
            "d1_or_worse_pct": _as_float(row.get("d1")),
            "d2_or_worse_pct": _as_float(row.get("d2")),
            "d3_or_worse_pct": _as_float(row.get("d3")),
            "d4_pct": _as_float(row.get("d4")),
            "drought_pct": round(100.0 - none, 2),
        }
    return best


def _fetch_usdm_area(endpoint: str, aoi: str) -> dict[str, Any] | None:
    # The USDM service defaults to XML without an explicit Accept
    # header — verified 2026-12-06: no Accept header means the
    # response is not JSON and every state fails identically.
    start, end = _usdm_window()
    payload = _get_json(
        f"{USDM_BASE_URL}/{endpoint}/GetDroughtSeverityStatisticsByAreaPercent",
        params={
            "aoi": aoi,
            "startdate": start,
            "enddate": end,
            "statisticsType": "1",
        },
        extra_headers={"Accept": "application/json"},
    )
    if not isinstance(payload, list):
        raise ResearchUpstreamError(f"USDM {endpoint} did not return a list.")
    return parse_usdm_rows(payload)


def fetch_drought() -> dict[str, Any]:
    """Fetch drought statistics for the grain states + CONUS.

    A state whose call fails is recorded in ``failed_states`` and the
    rest still land — one slow state must not sink the whole dataset.
    """
    states: list[dict[str, Any]] = []
    failed_states: list[str] = []
    for abbreviation, fips in DROUGHT_STATES:
        try:
            parsed = _fetch_usdm_area("StateStatistics", fips)
        except ResearchUpstreamError:
            failed_states.append(abbreviation)
            continue
        if parsed is None:
            failed_states.append(abbreviation)
            continue
        states.append(
            {"state": abbreviation, "fips": fips, **parsed}
        )
    national: dict[str, Any] | None = None
    try:
        parsed = _fetch_usdm_area("USStatistics", "conus")
        if parsed is not None:
            national = {"area": "CONUS", **parsed}
    except ResearchUpstreamError:
        national = None
    if not states and national is None:
        raise ResearchUpstreamError("USDM drought statistics returned nothing usable.")
    map_date = None
    dates = [row["map_date"] for row in states]
    if national is not None:
        dates.append(national["map_date"])
    if dates:
        map_date = max(dates)
    return {
        "map_date": map_date,
        "states": states,
        "national": national,
        "failed_states": failed_states,
        "source": USDM_SOURCE,
        "note": (
            "Percentages are cumulative (statisticsType=1): d1 means "
            "D1 drought or worse, d4 is exceptional drought only."
        ),
    }

# ---------------------------------------------------------------------------
# Ethanol — EIA API v2 (key-gated; the free key is Adam's step)
# ---------------------------------------------------------------------------

EIA_BASE_URL = "https://api.eia.gov/v2"
EIA_SOURCE = "U.S. Energy Information Administration (Weekly Petroleum Status Report)"

# EIA v2 facet area codes: NUS = U.S. total, R10/R20/R30/R40/R50 =
# PADD 1-5 (East Coast / Midwest / Gulf Coast / Rocky Mountain /
# West Coast). Series ids verified live against the v2 facet lists
# 2026-12-06: production W_EPOOXE_YOP_<area>_MBBLD (thousand
# barrels/day), stocks W_EPOOXE_SAE_<area>_MBBL (thousand barrels).
EIA_AREA_LABELS: dict[str, str] = {
    "NUS": "U.S.",
    "R10": "East Coast (PADD 1)",
    "R20": "Midwest (PADD 2)",
    "R30": "Gulf Coast (PADD 3)",
    "R40": "Rocky Mountain (PADD 4)",
    "R50": "West Coast (PADD 5)",
}
EIA_PRODUCTION_SERIES: dict[str, str] = {
    area: f"W_EPOOXE_YOP_{area}_MBBLD" for area in EIA_AREA_LABELS
}
EIA_STOCKS_SERIES: dict[str, str] = {
    area: f"W_EPOOXE_SAE_{area}_MBBL" for area in EIA_AREA_LABELS
}


def parse_eia_series_rows(
    data: list[dict[str, Any]], series_ids: dict[str, str], *, metric: str, unit: str
) -> list[dict[str, Any]]:
    """Collapse EIA v2 data rows to one latest + previous value per series.

    ``data`` is the ``response.data`` list from a v2 ``/data/`` call
    (rows carry ``period``, ``value``, ``series``). Only series in
    ``series_ids`` are kept; a series with fewer than one row is
    omitted, never filled from another series.
    """
    by_series: dict[str, list[tuple[str, float]]] = {}
    for row in data:
        series = str(row.get("series") or "")
        value = _as_float(row.get("value"))
        period = str(row.get("period") or "")
        if series not in series_ids.values() or value is None or not period:
            continue
        by_series.setdefault(series, []).append((period, value))
    output: list[dict[str, Any]] = []
    for area, series in series_ids.items():
        points = sorted(by_series.get(series, []))
        if not points:
            continue
        period, value = points[-1]
        previous_value: float | None = None
        previous_period: str | None = None
        if len(points) >= 2:
            previous_period, previous_value = points[-2]
        change_pct: float | None = None
        if previous_value:
            change_pct = round((value - previous_value) / previous_value * 100.0, 1)
        output.append(
            {
                "area": area,
                "area_label": EIA_AREA_LABELS[area],
                "metric": metric,
                "value": value,
                "unit": unit,
                "period": period,
                "previous_value": previous_value,
                "previous_period": previous_period,
                "change_pct": change_pct,
            }
        )
    return output


def _fetch_eia_route(route: str, series_ids: dict[str, str], *, api_key: str) -> list[dict[str, Any]]:
    """One EIA v2 ``/data/`` call for a route, all series at once."""
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=90)
    payload = _get_json(
        f"{EIA_BASE_URL}/{route}/data/",
        params={
            "api_key": api_key,
            "frequency": "weekly",
            "data[0]": "value",
            "facets[series][]": list(series_ids.values()),
            "start": start.isoformat(),
            "end": end.isoformat(),
        },
    )
    response = payload.get("response") if isinstance(payload, dict) else None
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        raise ResearchUpstreamError(f"EIA {route} did not return a data list.")
    return response["data"]


def fetch_ethanol(*, api_key: str | None = None) -> dict[str, Any]:
    """Fetch weekly fuel-ethanol production + stocks from EIA v2.

    ``api_key`` defaults to ``settings.eia_api_key``; an empty key
    raises ``ResearchKeyRequired`` and never calls the API. EIA's
    published DEMO_KEY is for route discovery only and is never used
    here.
    """
    key = (api_key if api_key is not None else settings.eia_api_key or "").strip()
    if not key:
        raise ResearchKeyRequired(
            "EIA API key not configured. The free key is Adam's step: "
            "create it at eia.gov/opendata, then set EIA_API_KEY."
        )
    production = parse_eia_series_rows(
        _fetch_eia_route("petroleum/pnp/wprode", EIA_PRODUCTION_SERIES, api_key=key),
        EIA_PRODUCTION_SERIES,
        metric="production",
        unit="thousand barrels/day",
    )
    stocks = parse_eia_series_rows(
        _fetch_eia_route("petroleum/stoc/wstk", EIA_STOCKS_SERIES, api_key=key),
        EIA_STOCKS_SERIES,
        metric="stocks",
        unit="thousand barrels",
    )
    if not production and not stocks:
        raise ResearchUpstreamError("EIA ethanol routes returned no series.")
    periods = [row["period"] for row in production + stocks]
    return {
        "as_of": max(periods) if periods else None,
        "production": production,
        "stocks": stocks,
        "source": EIA_SOURCE,
    }


# ---------------------------------------------------------------------------
# Barge — USDA AMS Grain Transportation Report (public XLSX files)
# ---------------------------------------------------------------------------

GTR_TABLE9_URL = "https://www.ams.usda.gov/sites/default/files/media/GTRFigure10Table9.xlsx"
GTR_TABLE10_URL = "https://www.ams.usda.gov/sites/default/files/media/GTRTable10.xlsx"
GTR_SOURCE = "USDA AMS Grain Transportation Report"

# Table 9 location codes, as the file itself labels them, with the
# segment names the GTR's own Table 9 redesign sheet uses. MEM-SO
# has no verified expansion, so it keeps its code as the label —
# a name is never invented for a code not in this map.
BARGE_LOCATION_NAMES: dict[str, str] = {
    "TWC": "Twin Cities",
    "MM": "Mid-Mississippi",
    "ILL": "Illinois River",
    "ST LOUIS": "St. Louis",
    "CINC": "Cincinnati",
    "LOH": "Lower Ohio",
    "CAR-MEM": "Cairo-Memphis",
}


def _load_xlsx(data: bytes, sheet: str) -> list[tuple[Any, ...]]:
    """Read one sheet of an XLSX download into plain row tuples."""
    import openpyxl

    workbook = openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=True)
    if sheet not in workbook.sheetnames:
        raise ResearchUpstreamError(f"GTR workbook has no sheet {sheet!r}.")
    return list(workbook[sheet].iter_rows(values_only=True))


def parse_gtr_table9_bytes(data: bytes) -> list[dict[str, Any]]:
    """Parse Table 9 (weekly barge spot rates, % of 1976 tariff).

    Layout verified live 2026-12-06: a header row whose first cell is
    ``Date``, the row above it carrying the location codes in
    columns B.., then data rows (date + one rate per location; a
    rate may be the string ``n/a``). Returns one row per location
    for the latest week, with week-over-week and year-over-year
    change where the history supports it.
    """
    rows = _load_xlsx(data, "Table 9_data")
    header_idx: int | None = None
    for idx, row in enumerate(rows):
        first = row[0] if row else None
        if isinstance(first, str) and first.strip().lower() == "date":
            header_idx = idx
            break
    if header_idx is None or header_idx == 0:
        raise ResearchUpstreamError("GTR Table 9: no 'Date' header row found.")
    # The codes row carries FIVE sections side by side (spot rates,
    # 4-wk average, 3-yr average, % change vs 3-yr, % change vs last
    # year), each repeating the same location codes — verified live
    # 2026-12-06: reading the whole row yields 27 "locations".
    # The spot-rate section is the FIRST contiguous run of codes
    # starting at column B, ending at the first blank column.
    codes: list[str] = []
    for cell in rows[header_idx - 1][1:]:
        if isinstance(cell, str) and cell.strip():
            codes.append(cell.strip())
        else:
            break
    if not codes:
        raise ResearchUpstreamError("GTR Table 9: no location codes above the header row.")
    history: list[tuple[datetime, list[float | None]]] = []
    for row in rows[header_idx + 1 :]:
        if not row or not isinstance(row[0], datetime):
            continue
        history.append((row[0], [_as_float(cell) for cell in row[1 : 1 + len(codes)]]))
    if not history:
        raise ResearchUpstreamError("GTR Table 9: no data rows found.")
    history.sort(key=lambda item: item[0])
    latest_date, latest = history[-1]
    previous = history[-2][1] if len(history) >= 2 else None
    year_ago: list[float | None] | None = None
    target = latest_date - timedelta(days=364)
    candidates = [item for item in history if abs((item[0] - target).days) <= 14]
    if candidates:
        year_ago = min(candidates, key=lambda item: abs((item[0] - target).days))[1]
    week_ending = latest_date.date().isoformat()
    output: list[dict[str, Any]] = []
    for pos, code in enumerate(codes):
        value = latest[pos]
        if value is None:
            continue
        row: dict[str, Any] = {
            "location_code": code,
            "location": BARGE_LOCATION_NAMES.get(code, code),
            "rate_pct_of_tariff": value,
            "week_ending": week_ending,
            "previous_week_rate": None,
            "change_wow_pct": None,
            "year_ago_rate": None,
            "change_yoy_pct": None,
        }
        if previous is not None and previous[pos] is not None and previous[pos]:
            row["previous_week_rate"] = previous[pos]
            row["change_wow_pct"] = round(
                (value - previous[pos]) / previous[pos] * 100.0, 1
            )
        if year_ago is not None and year_ago[pos] is not None and year_ago[pos]:
            row["year_ago_rate"] = year_ago[pos]
            row["change_yoy_pct"] = round(
                (value - year_ago[pos]) / year_ago[pos] * 100.0, 1
            )
        output.append(row)
    return output


def parse_gtr_table10_bytes(data: bytes) -> list[dict[str, Any]]:
    """Parse Table 10 (weekly barged grain movements, tons).

    Uses the machine-readable ``Socrata_Data`` sheet: header row
    whose first cell is ``Week Ending``, columns
    ``<Commodity>_Total``, ``<Commodity>_4_weeks_AVG``,
    ``<Commodity>_%_Change_thisweek_to_sameweek_lastyear`` and
    ``<Commodity>_YTD`` (YTD in thousand tons). Returns one row per
    commodity for the latest week.
    """
    rows = _load_xlsx(data, "Socrata_Data")
    header_idx: int | None = None
    for idx, row in enumerate(rows):
        first = row[0] if row else None
        if isinstance(first, str) and first.strip().lower() == "week ending":
            header_idx = idx
            break
    if header_idx is None:
        raise ResearchUpstreamError("GTR Table 10: no 'Week Ending' header row found.")
    columns = {
        str(cell).strip(): pos
        for pos, cell in enumerate(rows[header_idx])
        if isinstance(cell, str) and cell.strip()
    }
    history: list[tuple[datetime, tuple[Any, ...]]] = []
    for row in rows[header_idx + 1 :]:
        if row and isinstance(row[0], datetime):
            history.append((row[0], row))
    if not history:
        raise ResearchUpstreamError("GTR Table 10: no data rows found.")
    history.sort(key=lambda item: item[0])
    latest_date, latest = history[-1]
    week_ending = latest_date.date().isoformat()

    def _cell(column: str) -> float | None:
        pos = columns.get(column)
        if pos is None:
            return None
        return _as_float(latest[pos])

    specs: tuple[tuple[str, str], ...] = (
        ("Corn", "Corn"),
        ("Wheat", "Wheat"),
        ("Soybean", "Soybeans"),
        ("Total", "All grains"),
    )
    output: list[dict[str, Any]] = []
    for prefix, label in specs:
        total_col = "Total_lockTotal" if prefix == "Total" else f"{prefix}_Total"
        tons = _cell(total_col)
        if tons is None:
            continue
        output.append(
            {
                "commodity": label,
                "tons": tons,
                "four_week_avg_tons": _cell(f"{prefix}_4_weeks_AVG"),
                "yoy_change_pct": _cell(
                    f"{prefix}_%_Change_thisweek_to_sameweek_lastyear"
                ),
                "ytd_thousand_tons": _cell(f"{prefix}_YTD"),
                "week_ending": week_ending,
            }
        )
    return output


def fetch_barge() -> dict[str, Any]:
    """Fetch GTR Table 9 rates + Table 10 movements.

    One file failing does not sink the other: the failure is
    recorded in ``unavailable`` and the surviving half still lands.
    """
    rates: list[dict[str, Any]] = []
    movements: list[dict[str, Any]] = []
    unavailable: list[str] = []
    try:
        rates = parse_gtr_table9_bytes(_get_bytes(GTR_TABLE9_URL))
    except ResearchUpstreamError as exc:
        unavailable.append(f"barge rates (Table 9): {exc}")
    try:
        movements = parse_gtr_table10_bytes(_get_bytes(GTR_TABLE10_URL))
    except ResearchUpstreamError as exc:
        unavailable.append(f"barge movements (Table 10): {exc}")
    if not rates and not movements:
        raise ResearchUpstreamError(
            "GTR barge files both failed: " + "; ".join(unavailable)
        )
    week_ending = None
    dates = [row["week_ending"] for row in rates + movements if row.get("week_ending")]
    if dates:
        week_ending = max(dates)
    return {
        "week_ending": week_ending,
        "rates": rates,
        "movements": movements,
        "unavailable": unavailable,
        "source": GTR_SOURCE,
    }

# ---------------------------------------------------------------------------
# River levels — USGS NWIS, PEGELONLINE, Panama Canal Gatun Lake
# ---------------------------------------------------------------------------

USGS_IV_URL = "https://waterservices.usgs.gov/nwis/iv/"
USGS_SOURCE = "USGS National Water Information System"
# Mississippi River gauges verified live 2026-12-06 to return a
# gage-height (00065) series: St. Louis 3.73 ft, Thebes 12.48 ft,
# Baton Rouge 7.59 ft. Memphis (07032000) and Cairo (03611500)
# return no 00065 series and are NOT included.
USGS_SITES: tuple[str, ...] = ("07010000", "07022000", "07374000")

PEGELONLINE_BASE_URL = "https://www.pegelonline.wsv.de/webservices/rest-api/v2"
PEGELONLINE_SOURCE = "PEGELONLINE (WSV, Germany)"
# Station UUIDs from the live stations list 2026-12-06: Kaub is the
# Rhine grain gauge, Korneuburg the Danube gauge near Vienna.
PEGEL_STATIONS: tuple[tuple[str, str, str], ...] = (
    ("Kaub", "Rhine", "1d26e504-7f9e-480a-b52c-5932be6549ab"),
    ("Korneuburg", "Danube", "ff44be4a-f934-446c-afb0-a1cf7702c48c"),
)

GATUN_PDF_URL = "https://evtms-rpts.pancanal.com/eng/h2o/GatunWaterIndicators.pdf"
GATUN_SOURCE = "Panama Canal Authority (EVTMS daily water indicators)"
# The EVTMS PDF is a Tableau export whose text comes out
# glyph-fragmented ("8\n6\n.\n4\nf\nt\nOfficial..."), so the parser
# strips ALL whitespace first, then requires the anchor
# "OfficialGatunWaterLevel" immediately after the value. Verified
# live 2026-12-06: 86.4 ft for Dec. 06, 2026.
_GATUN_RE = re.compile(r"(\d{2}\.\d)ftOfficialGatunWaterLevelfor([A-Za-z]{3}\.\d{2},\d{4})")


def parse_nwis_json(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse a USGS NWIS IV response into gauge readings (feet)."""
    readings: list[dict[str, Any]] = []
    for series in (payload.get("value") or {}).get("timeSeries", []):
        info = series.get("sourceInfo") or {}
        codes = info.get("siteCode") or []
        site_id = str(codes[0].get("value")) if codes else ""
        site_name = str(info.get("siteName") or "").strip()
        values = (series.get("values") or [{}])[0].get("value") or []
        latest: dict[str, Any] | None = None
        for point in values:
            value = _as_float(point.get("value"))
            if value is None:
                continue
            latest = {"value_ft": value, "observed_at": str(point.get("dateTime") or "")}
        if latest is None or not site_id:
            continue
        readings.append(
            {
                "gauge": site_name or site_id,
                "site_id": site_id,
                "river": "Mississippi River",
                "value_ft": latest["value_ft"],
                "observed_at": latest["observed_at"],
                "source": USGS_SOURCE,
            }
        )
    return readings


def parse_pegel_measurement(
    station: str, river: str, payload: dict[str, Any]
) -> dict[str, Any] | None:
    """Parse one PEGELONLINE current-measurement response (value in cm)."""
    value = _as_float(payload.get("value"))
    if value is None:
        return None
    return {
        "gauge": station,
        "river": river,
        "value_cm": value,
        "observed_at": str(payload.get("timestamp") or ""),
        "state": str(payload.get("stateMnwMhw") or ""),
        "source": PEGELONLINE_SOURCE,
    }


def parse_gatun_text(text: str) -> dict[str, Any] | None:
    """Extract the official Gatun Lake level from EVTMS PDF text.

    Returns None when the anchor or the value is absent — the level
    is never guessed from a nearby number.
    """
    joined = re.sub(r"\s+", "", text)
    match = _GATUN_RE.search(joined)
    if not match:
        return None
    return {
        "gauge": "Gatun Lake",
        "river": "Panama Canal",
        "value_ft": float(match.group(1)),
        "observed_date": match.group(2),
        "source": GATUN_SOURCE,
    }


def fetch_river_levels() -> dict[str, Any]:
    """Fetch the Mississippi gauges, Rhine/Danube gauges, and Gatun Lake.

    Each sub-source failing is recorded in ``unavailable`` and the
    rest still land; only a total failure raises.
    """
    gauges: list[dict[str, Any]] = []
    unavailable: list[str] = []
    try:
        payload = _get_json(
            USGS_IV_URL,
            params={
                "format": "json",
                "sites": ",".join(USGS_SITES),
                "parameterCd": "00065",
            },
        )
        readings = parse_nwis_json(payload) if isinstance(payload, dict) else []
        if readings:
            gauges.extend(readings)
        else:
            unavailable.append("USGS NWIS: no gage-height series returned")
    except ResearchUpstreamError as exc:
        unavailable.append(f"USGS NWIS: {exc}")
    for station, river, uuid in PEGEL_STATIONS:
        try:
            payload = _get_json(
                f"{PEGELONLINE_BASE_URL}/stations/{uuid}/W/currentmeasurement.json"
            )
            reading = (
                parse_pegel_measurement(station, river, payload)
                if isinstance(payload, dict)
                else None
            )
            if reading is not None:
                gauges.append(reading)
            else:
                unavailable.append(f"PEGELONLINE {station}: no current measurement")
        except ResearchUpstreamError as exc:
            unavailable.append(f"PEGELONLINE {station}: {exc}")
    try:
        pdf_bytes = _get_bytes(GATUN_PDF_URL)
        reader = PdfReader(BytesIO(pdf_bytes))
        text = "".join((page.extract_text() or "") for page in reader.pages)
        reading = parse_gatun_text(text)
        if reading is not None:
            gauges.append(reading)
        else:
            unavailable.append("Gatun Lake: official level not found in EVTMS PDF")
    except (ResearchUpstreamError, Exception) as exc:  # noqa: BLE001 - PDF parse is best-effort
        unavailable.append(f"Gatun Lake: {exc}")
    if not gauges:
        raise ResearchUpstreamError(
            "All river-level sources failed: " + "; ".join(unavailable)
        )
    return {
        "gauges": gauges,
        "unavailable": unavailable,
        "source": "USGS NWIS / PEGELONLINE / Panama Canal Authority",
    }


# ---------------------------------------------------------------------------
# Templated analysis — written summaries from data the platform has
# ---------------------------------------------------------------------------
#
# Templates only. No LLM anywhere: the LLM provider choice is parked
# (Adam, 2026-11-19), so this builder reads the already-cached
# research datasets + the latest daily report and fills fixed
# sentence templates with their real numbers. A section whose data
# is absent is omitted and named in ``unavailable`` — never
# papered over with a generic paragraph.

# Settlements arrive in cents/bushel; display dollars and cents
# (Adam, 2026-12-16). Meal keeps $/short ton.
FUTURES_UNIT_LABELS: dict[str, str] = {
    "Corn": "/bu",
    "Soybeans": "/bu",
    "Wheat (SRW)": "/bu",
    "Wheat (HRW)": "/bu",
    "Wheat (HRS)": "/bu",
    "Soybean Meal": "/short ton",
    "Soybean Oil": "/lb",
    "Oats": "/bu",
}

_CENTS_QUOTED = {"Corn", "Soybeans", "Wheat (SRW)", "Wheat (HRW)",
                 "Wheat (HRS)", "Soybean Oil", "Oats"}


def _futures_money(commodity: str, value: float | None) -> str:
    """'$4.38/bu' from a cents-quoted settlement; meal stays $/short ton."""
    if value is None:
        return "n/a"
    scaled = value / 100 if commodity in _CENTS_QUOTED else value
    return f"${scaled:,.2f}{FUTURES_UNIT_LABELS.get(commodity, '')}"

_MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def _contract_label(contract: dict[str, Any]) -> str:
    month = contract.get("month")
    year = contract.get("year")
    if isinstance(month, int) and 1 <= month <= 12 and year:
        return f"{_MONTH_NAMES[month - 1]} {year}"
    return str(contract.get("symbol") or contract.get("contract") or "front month")


def _fmt(value: float | None, *, decimals: int = 2) -> str:
    return "n/a" if value is None else f"{value:,.{decimals}f}"


def _front_months(strip_payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Front-month contract per strip commodity, in strip order."""
    fronts: list[dict[str, Any]] = []
    for block in strip_payload.get("rows", []) or []:
        if not isinstance(block, dict):
            continue
        commodity = str(block.get("commodity") or "")
        contracts = [c for c in (block.get("contracts") or []) if isinstance(c, dict)]
        priced = [c for c in contracts if _as_float(c.get("price")) is not None]
        if not commodity or not priced:
            continue
        priced.sort(key=lambda c: (c.get("year") or 0, c.get("month") or 0))
        front = priced[0]
        fronts.append(
            {
                "commodity": commodity,
                "label": _contract_label(front),
                "price": _as_float(front.get("price")),
                "change": _as_float(front.get("change")),
            }
        )
    return fronts


def _section_futures(fronts: list[dict[str, Any]], as_of: str | None) -> dict[str, str] | None:
    if not fronts:
        return None
    lines: list[str] = []
    for front in fronts:
        price = _futures_money(front["commodity"], front["price"])
        change = front["change"]
        if change is None:
            move = "with no day change published"
        elif change > 0:
            move = f"up {_futures_money(front['commodity'], abs(change))} on the day"
        elif change < 0:
            move = f"down {_futures_money(front['commodity'], abs(change))} on the day"
        else:
            move = "unchanged on the day"
        lines.append(
            f"{front['commodity']} ({front['label']}): {price}, {move}."
        )
    movers = [f for f in fronts if f["change"] is not None]
    lead = ""
    if movers:
        biggest = max(movers, key=lambda f: abs(f["change"] or 0))
        direction = "rose" if (biggest["change"] or 0) > 0 else "fell"
        lead = (
            f"The biggest daily move was {biggest['commodity']}, which {direction} "
            f"{_futures_money(biggest['commodity'], abs(biggest['change'] or 0))}. "
        )
    body = lead + " ".join(lines)
    if as_of:
        body += f" (Futures as of {as_of}.)"
    return {"heading": "Futures", "body": body}


def _section_drought(drought: dict[str, Any]) -> dict[str, str] | None:
    states = drought.get("states") or []
    national = drought.get("national") or {}
    map_date = drought.get("map_date")
    if not states and not national:
        return None
    parts: list[str] = []
    national_d1 = _as_float(national.get("d1_or_worse_pct"))
    if national_d1 is not None:
        parts.append(
            f"Drought (D1 or worse) covers {national_d1:.2f}% of the contiguous "
            f"U.S. as of {national.get('map_date', map_date)}."
        )
    dry = sorted(
        (s for s in states if (_as_float(s.get("drought_pct")) or 0) > 0),
        key=lambda s: _as_float(s.get("drought_pct")) or 0,
        reverse=True,
    )
    if dry:
        worst = ", ".join(
            f"{s['state']} {(_as_float(s.get('drought_pct')) or 0):.1f}%"
            for s in dry[:5]
        )
        parts.append(f"Driest grain states (any drought): {worst}.")
    else:
        parts.append("No grain state shows any drought on the latest map.")
    return {"heading": "Drought", "body": " ".join(parts)}


def _pct_phrase(change: float | None, *, period: str) -> str:
    """'up 1.3% from the prior week' / 'down ...' / 'unchanged ...' / ''.

    A 0.0% change is 'unchanged', never 'up 0.0%' or 'down 0.0%';
    a missing change is '' (the caller supplies its own fallback).
    """
    if change is None:
        return ""
    if change > 0:
        return f"up {change:.1f}% {period}"
    if change < 0:
        return f"down {abs(change):.1f}% {period}"
    return f"unchanged {period}"


def _section_ethanol(ethanol: dict[str, Any]) -> dict[str, str] | None:
    production = ethanol.get("production") or []
    stocks = ethanol.get("stocks") or []
    if not production and not stocks:
        return None
    parts: list[str] = []
    us_prod = next((r for r in production if r.get("area") == "NUS"), None)
    if us_prod is not None:
        move = _pct_phrase(us_prod.get("change_pct"), period="from the prior week")
        parts.append(
            f"U.S. fuel ethanol production was {_fmt(us_prod.get('value'), decimals=0)} "
            f"thousand barrels per day for the week ending {us_prod.get('period')}"
            f"{', ' + move if move else ', with no prior-week comparison'}."
        )
        midwest = next((r for r in production if r.get("area") == "R20"), None)
        if midwest is not None:
            parts.append(
                f"The Midwest (PADD 2) produced {_fmt(midwest.get('value'), decimals=0)} "
                f"thousand barrels per day."
            )
    us_stocks = next((r for r in stocks if r.get("area") == "NUS"), None)
    if us_stocks is not None:
        move = _pct_phrase(us_stocks.get("change_pct"), period="from the prior week")
        parts.append(
            f"Fuel ethanol stocks were {_fmt(us_stocks.get('value'), decimals=0)} "
            f"thousand barrels for the week ending {us_stocks.get('period')}"
            f"{', ' + move if move else ''}."
        )
    return {"heading": "Ethanol", "body": " ".join(parts)}


def _section_barge(barge: dict[str, Any]) -> dict[str, str] | None:
    rates = barge.get("rates") or []
    movements = barge.get("movements") or []
    if not rates and not movements:
        return None
    parts: list[str] = []
    illinois = next((r for r in rates if r.get("location_code") == "ILL"), None)
    if illinois is not None:
        wow = _pct_phrase(illinois.get("change_wow_pct"), period="from the prior week")
        yoy = _pct_phrase(illinois.get("change_yoy_pct"), period="from a year ago")
        tail = ""
        if wow:
            tail += f", {wow}"
        if yoy:
            tail += f" and {yoy}" if tail else f", {yoy}"
        parts.append(
            f"The Illinois River barge spot rate was "
            f"{_fmt(illinois.get('rate_pct_of_tariff'), decimals=1)}% of tariff "
            f"for the week ending {illinois.get('week_ending')}{tail}."
        )
    total = next((m for m in movements if m.get("commodity") == "All grains"), None)
    if total is not None:
        yoy = _pct_phrase(
            total.get("yoy_change_pct"), period="from the same week last year"
        )
        parts.append(
            f"Barged grain through Mississippi River locks totaled "
            f"{_fmt(total.get('tons'), decimals=0)} tons for the week ending "
            f"{total.get('week_ending')}{', ' + yoy if yoy else ''}."
        )
    return {"heading": "Barge freight", "body": " ".join(parts)}


def _section_rivers(rivers: dict[str, Any]) -> dict[str, str] | None:
    gauges = rivers.get("gauges") or []
    if not gauges:
        return None
    bits: list[str] = []
    for gauge in gauges:
        value_ft = _as_float(gauge.get("value_ft"))
        value_cm = _as_float(gauge.get("value_cm"))
        if value_ft is not None:
            observed = gauge.get("observed_at") or gauge.get("observed_date") or ""
            bits.append(f"{gauge.get('gauge')}: {_fmt(value_ft)} ft ({observed})")
        elif value_cm is not None:
            observed = gauge.get("observed_at") or ""
            bits.append(f"{gauge.get('river')} at {gauge.get('gauge')}: {_fmt(value_cm, decimals=0)} cm ({observed})")
    if not bits:
        return None
    return {
        "heading": "River levels",
        "body": "Latest gauge readings — " + "; ".join(bits) + ".",
    }


def _section_news(news: dict[str, Any]) -> dict[str, str] | None:
    items = news.get("items") or []
    if not items:
        return None
    grain = [item for item in items if item.get("grain_related")] or items
    picked = grain[:3]
    lines = []
    for item in picked:
        published = (item.get("published") or "")[:10]
        lines.append(f"{item.get('title')} ({published}).")
    return {"heading": "USDA news", "body": "Latest from USDA NASS: " + " ".join(lines)}


def build_templated_analysis(db: Any, org_id: Any) -> dict[str, Any]:
    """Compose a written research briefing from cached data only.

    Reads the research-cache rows (never fetches live — the warmup
    keeps them fresh) plus the latest daily report for the org, and
    fills fixed templates. Every section names its source; a missing
    dataset is listed in ``unavailable``, never invented.
    """
    from sqlalchemy import select

    from app.models.daily_market_report import DailyMarketReport
    from app.services.research_cache import get_cached

    def _cached(dataset: str) -> tuple[dict[str, Any] | None, str | None]:
        cached = get_cached(db, dataset=dataset, cache_key="latest")
        if cached is None:
            return None, None
        return cached.payload, cached.cache_state

    strip_payload, strip_state = _cached("scraped_futures_strip")
    if not strip_payload:
        strip_payload, strip_state = _cached("ams_futures_settlements")
    drought, drought_state = _cached("research_drought")
    ethanol, ethanol_state = _cached("research_ethanol")
    barge, barge_state = _cached("research_barge")
    rivers, rivers_state = _cached("research_river_levels")
    news, news_state = _cached("research_news")

    report = None
    if org_id is not None:
        report = db.execute(
            select(DailyMarketReport)
            .where(DailyMarketReport.org_id == org_id)
            .order_by(DailyMarketReport.report_date.desc())
            .limit(1)
        ).scalars().first()
    report_date = (
        report.report_date.isoformat()
        if report is not None and report.report_date is not None
        else datetime.now(timezone.utc).date().isoformat()
    )

    sections: list[dict[str, str]] = []
    sources_used: list[dict[str, Any]] = []
    unavailable: list[str] = []

    fronts = _front_months(strip_payload or {})
    section = _section_futures(fronts, (strip_payload or {}).get("as_of"))
    if section is not None:
        sections.append(section)
        sources_used.append({"source": "Futures strip", "cache_state": strip_state})
    else:
        unavailable.append("futures strip")

    if drought:
        section = _section_drought(drought)
        if section is not None:
            sections.append(section)
            sources_used.append({"source": "U.S. Drought Monitor", "cache_state": drought_state})
    else:
        unavailable.append("drought monitor")
    if ethanol:
        section = _section_ethanol(ethanol)
        if section is not None:
            sections.append(section)
            sources_used.append({"source": "EIA ethanol", "cache_state": ethanol_state})
    else:
        # Name the blocker honestly: only the missing key is
        # claimed as the cause when the key is actually missing.
        if not (settings.eia_api_key or "").strip():
            unavailable.append("ethanol (EIA key not configured)")
        else:
            unavailable.append("ethanol (not cached yet)")
    if barge:
        section = _section_barge(barge)
        if section is not None:
            sections.append(section)
            sources_used.append({"source": "GTR barge", "cache_state": barge_state})
    else:
        unavailable.append("barge freight")
    if rivers:
        section = _section_rivers(rivers)
        if section is not None:
            sections.append(section)
            sources_used.append({"source": "River levels", "cache_state": rivers_state})
    else:
        unavailable.append("river levels")
    if news:
        section = _section_news(news)
        if section is not None:
            sections.append(section)
            sources_used.append({"source": "USDA NASS news", "cache_state": news_state})
    else:
        unavailable.append("USDA news")

    if fronts:
        movers = [f for f in fronts if f["change"] is not None]
        if movers:
            biggest = max(movers, key=lambda f: abs(f["change"] or 0))
            direction = "up" if (biggest["change"] or 0) > 0 else "down"
            headline = (
                f"{biggest['commodity']} {direction} "
                f"{_futures_money(biggest['commodity'], abs(biggest['change'] or 0))} — "
                f"GrainBids research briefing for {report_date}"
            )
        else:
            headline = f"GrainBids research briefing for {report_date}"
    else:
        headline = f"GrainBids research briefing for {report_date}"

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "report_date": report_date,
        "headline": headline,
        "sections": sections,
        "sources_used": sources_used,
        "unavailable": unavailable,
        "note": (
            "Templated summary only — no LLM is involved. Each section "
            "quotes the latest cached value from its source; a section "
            "is omitted when its data is not cached yet."
        ),
    }
