"""Research articles: one short, readable article per USDA release.

One article per REPORT — not per commodity. Each article covers all
relevant commodities within that release (one WASDE article for all
seven grains, one export-sales article, and so on).

Templated only — NO LLM anywhere (the LLM provider is parked). Every
article is built from the warmed research cache (never a live upstream
fetch at page time), and every number in an article is a number that
was actually in the cached data. Comparisons against a previous
release are made ONLY where the cached data supports them; where a
dataset holds ``latest`` only, the article says so or omits the
comparison instead of inventing a change.

LLM SEAM
---------
``render_article(article_type, data)`` is the one place templates meet
data: it takes an article type and an already-loaded data dict and
returns the article envelope. Each article type has exactly one
``render_<type>`` function that owns its templates. A future LLM writer
replaces the template functions — same inputs, same envelope out — and
nothing else (fetching, routes, pages, newsletter, social) changes.
``build_article`` / ``build_all_articles`` are the fetching layer and
never contain prose.
"""

from __future__ import annotations

import re
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.models.research_report import ResearchReport
from app.services.research_cache import get_cached
from app.services.social_posts import PUBLIC_URL

# ---------------------------------------------------------------------------
# Registry: one article per report
# ---------------------------------------------------------------------------

ARTICLE_TYPES: tuple[dict[str, str], ...] = (
    {
        "slug": "wasde",
        "title": "WASDE — World Supply & Demand",
        "cadence": "Monthly",
        "source": "USDA FAS Production, Supply and Distribution (PSD)",
        "dataset": "fas_psd_world",
    },
    {
        "slug": "export-sales",
        "title": "Export Sales",
        "cadence": "Weekly",
        "source": "USDA FAS Export Sales",
        "dataset": "fas_export_sales",
    },
    {
        "slug": "crop-progress",
        "title": "Crop Progress",
        "cadence": "Weekly (in season)",
        "source": "USDA NASS Crop Progress",
        "dataset": "crop_progress",
    },
    {
        "slug": "commitments-of-traders",
        "title": "Commitments of Traders",
        "cadence": "Weekly",
        "source": "CFTC Commitments of Traders (Legacy, futures only)",
        "dataset": "research_reports:commitments_of_traders",
    },
    {
        "slug": "export-inspections",
        "title": "Export Inspections",
        "cadence": "Weekly",
        "source": "USDA AMS Export Grain Inspections",
        "dataset": "export_inspections",
    },
    {
        "slug": "drought",
        "title": "Drought Monitor",
        "cadence": "Weekly",
        "source": "U.S. Drought Monitor",
        "dataset": "research_drought",
    },
    {
        "slug": "barge",
        "title": "Barge Freight",
        "cadence": "Weekly",
        "source": "USDA AMS Grain Transportation Report",
        "dataset": "research_barge",
    },
)

ARTICLE_TYPE_BY_SLUG: dict[str, dict[str, str]] = {
    entry["slug"]: entry for entry in ARTICLE_TYPES
}

# PSD commodity codes, in the order the WASDE article covers them.
PSD_CODES: tuple[tuple[str, str], ...] = (
    ("0440000", "Corn"),
    ("2222000", "Soybeans"),
    ("0410000", "Wheat"),
    ("0430000", "Barley"),
    ("0452000", "Oats"),
    ("0459200", "Sorghum"),
    ("0422110", "Rice"),
)

# Commodities that get their own paragraph treatment in the release
# articles, in the order they appear. Everything else is mentioned
# only if it is in the data.
HEADLINE_COMMODITIES: tuple[str, ...] = ("Corn", "Soybeans", "Wheat")

# The CFTC Legacy report's markets, in article order.
COT_MARKETS: tuple[str, ...] = (
    "CORN",
    "SOYBEANS",
    "SOYBEAN OIL",
    "SOYBEAN MEAL",
    "WHEAT-SRW",
    "WHEAT-HRW",
    "WHEAT-HRS",
    "OATS",
    "ROUGH RICE",
)

COT_DISPLAY_NAMES: dict[str, str] = {
    "CORN": "corn",
    "SOYBEANS": "soybeans",
    "SOYBEAN OIL": "soybean oil",
    "SOYBEAN MEAL": "soybean meal",
    "WHEAT-SRW": "soft red winter wheat",
    "WHEAT-HRW": "hard red winter wheat",
    "WHEAT-HRS": "hard red spring wheat",
    "OATS": "oats",
    "ROUGH RICE": "rough rice",
}

# Moisture tables are stored under these commodity labels, not crops.
MOISTURE_COMMODITIES: tuple[str, ...] = ("Topsoil Moisture", "Subsoil Moisture")


# ---------------------------------------------------------------------------
# Small number helpers — every article formats through these so no
# generator invents its own rounding.
# ---------------------------------------------------------------------------


def _num(value: object) -> float | None:
    """Coerce a cached value to a float; None when it is not a number."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _trim(value: float, decimals: int = 1) -> str:
    """Format with up to ``decimals`` places, dropping trailing zeros."""
    text = f"{value:,.{decimals}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _fmt(value: object, decimals: int = 0) -> str:
    num = _num(value)
    if num is None:
        return "n/a"
    return _trim(num, decimals)


def _fmt_mt(value: object, unit: object) -> str:
    """Format a PSD quantity: PSD values are in THOUSAND metric tons."""
    num = _num(value)
    if num is None:
        return "n/a"
    label = str(unit or "").lower()
    if "1000" in label and ("mt" in label or "metric ton" in label):
        return f"{_trim(num / 1000, 1)} million metric tons"
    if "mt" in label or "metric ton" in label:
        return f"{_trim(num, 0)} metric tons"
    return f"{_trim(num, 0)} {unit}" if unit else _trim(num, 0)


def _fmt_tons(value: object) -> str:
    num = _num(value)
    if num is None:
        return "n/a"
    return f"{_trim(num, 0)} metric tons"


def _fmt_pct(value: object, decimals: int = 1) -> str:
    num = _num(value)
    if num is None:
        return "n/a"
    return f"{_trim(num, decimals)}%"


def _points(new: object, old: object) -> float | None:
    a, b = _num(new), _num(old)
    if a is None or b is None:
        return None
    return a - b


def _pct_change(new: object, old: object) -> float | None:
    a, b = _num(new), _num(old)
    if a is None or b is None or b == 0:
        return None
    return (a - b) / b * 100


def _points_phrase(delta: float | None, unit: str = "points") -> str:
    if delta is None or delta == 0:
        return "unchanged"
    direction = "up" if delta > 0 else "down"
    return f"{direction} {_trim(abs(delta), 1)} {unit}"


def _date_phrase(raw: object) -> str:
    """'2026-11-26' -> 'November 26, 2026'; anything else passes through."""
    if raw is None:
        return ""
    text = str(raw).strip()
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
    if not match:
        return text
    year, month, day = (int(part) for part in match.groups())
    try:
        return date(year, month, day).strftime("%B %-d, %Y")
    except ValueError:
        return text


def _as_of_date(raw: object) -> date | None:
    """Parse a YYYY-MM-DD data date, or None when there is none."""
    if raw is None:
        return None
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(raw).strip())
    if not match:
        return None
    try:
        return date(*[int(part) for part in match.groups()])
    except ValueError:
        return None


def _marketing_year(rows: list[dict]) -> str | None:
    """'2026/27 marketing year' from the largest market_year present."""
    years = [
        int(row["market_year"])
        for row in rows
        if isinstance(row.get("market_year"), int)
    ]
    if not years:
        return None
    year = max(years)
    return f"{year}/{str(year + 1)[2:]} marketing year"


def _find_metric(rows: list[dict], *names: str) -> dict | None:
    """First row whose metric contains one of ``names`` (case-insensitive)."""
    for row in rows:
        metric = str(row.get("metric", "")).lower()
        if any(name.lower() in metric for name in names):
            return row
    return None


def _rows_for(rows: list[dict], **match: object) -> list[dict]:
    return [row for row in rows if all(row.get(key) == value for key, value in match.items())]


def _article_url(slug: str) -> str:
    return f"{PUBLIC_URL}/research/articles/{slug}"


def _envelope(
    slug: str,
    *,
    headline: str,
    dek: str,
    paragraphs: list[str],
    key_numbers: list[dict[str, str]],
    as_of: str | None,
    cache_state: str | None = None,
) -> dict:
    meta = ARTICLE_TYPE_BY_SLUG[slug]
    return {
        "slug": slug,
        "type": slug,
        "title": meta["title"],
        "headline": headline,
        "dek": dek,
        "paragraphs": paragraphs,
        "key_numbers": key_numbers,
        "as_of": as_of,
        "source": meta["source"],
        "cadence": meta["cadence"],
        "url": _article_url(slug),
        "cache_state": cache_state,
        "available": True,
        "unavailable_reason": None,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }


def _unavailable(slug: str, reason: str) -> dict:
    meta = ARTICLE_TYPE_BY_SLUG[slug]
    return {
        "slug": slug,
        "type": slug,
        "title": meta["title"],
        "headline": meta["title"],
        "dek": "This article is not available yet.",
        "paragraphs": [reason],
        "key_numbers": [],
        "as_of": None,
        "source": meta["source"],
        "cadence": meta["cadence"],
        "url": _article_url(slug),
        "cache_state": None,
        "available": False,
        "unavailable_reason": reason,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------------------
# WASDE — world + per-country PSD balance sheets (all 7 grains)
#
# Comparison support: NONE against a prior vintage. The cache holds the
# latest PSD table only, so this article compares world vs United
# States and ranks countries within the current vintage. It never
# claims a change from last month.
# ---------------------------------------------------------------------------


def render_wasde(world: dict[str, list[dict]], country: dict[str, list[dict]]) -> dict:
    rows_by_code: dict[str, list[dict]] = {}
    for code, _name in PSD_CODES:
        rows = world.get(code) or []
        if rows:
            rows_by_code[code] = rows
    if not rows_by_code:
        return _unavailable(
            "wasde",
            "The WASDE balance sheets are not cached yet. They refresh "
            "twice daily from USDA FAS, so this article will appear once "
            "the next warmup runs.",
        )

    all_rows = [row for rows in rows_by_code.values() for row in rows]
    marketing_year = _marketing_year(all_rows)
    year_label = marketing_year or "the current marketing year"

    def _metric(code: str, *names: str) -> dict | None:
        return _find_metric(rows_by_code.get(code, []), *names)

    def _us(code: str, *names: str) -> dict | None:
        for row in country.get(code) or []:
            if row.get("country_code") == "US" or str(row.get("country", "")) == "United States":
                metric = str(row.get("metric", "")).lower()
                if any(name.lower() in metric for name in names):
                    return row
        return None

    def _top_producers(code: str, limit: int = 3) -> list[dict]:
        produced = []
        for row in country.get(code) or []:
            if str(row.get("metric", "")).lower() != "production":
                continue
            if row.get("country_code") in ("00", "WLD"):
                continue
            value = _num(row.get("value"))
            if value is not None:
                produced.append((value, str(row.get("country") or row.get("country_code"))))
        produced.sort(reverse=True)
        return [{"country": name, "value": value} for value, name in produced[:limit]]

    # Paragraph 1: world production + ending stocks for the headline grains.
    world_bits: list[str] = []
    for code, name in PSD_CODES[:3]:
        production = _metric(code, "production")
        ending = _metric(code, "ending stocks")
        if production is None and ending is None:
            continue
        bits = [name.lower()]
        if production is not None:
            bits.append(
                f"production of {_fmt_mt(production.get('value'), production.get('unit'))}"
            )
        if ending is not None:
            bits.append(f"ending stocks of {_fmt_mt(ending.get('value'), ending.get('unit'))}")
        world_bits.append(" with ".join(bits))
    paragraph_1 = (
        f"World grain balance sheets for {year_label} show "
        + "; ".join(world_bits)
        + ". These are the USDA's published supply-and-demand estimates — "
        "production, use and stocks for the marketing year, not a forecast "
        "of where prices go next."
    )

    # Paragraph 2: United States numbers.
    us_bits: list[str] = []
    for code, name in PSD_CODES[:3]:
        production = _us(code, "production")
        ending = _us(code, "ending stocks")
        if production is None and ending is None:
            continue
        bits = [name.lower()]
        if production is not None:
            bits.append(f"production of {_fmt_mt(production.get('value'), production.get('unit'))}")
        if ending is not None:
            bits.append(f"ending stocks of {_fmt_mt(ending.get('value'), ending.get('unit'))}")
        us_bits.append(" with ".join(bits))
    if us_bits:
        paragraph_2 = (
            "In the United States, the same balance sheets show "
            + "; ".join(us_bits)
            + ". Ending stocks are the grain left over after a year's "
            "use — a bigger number means more supply still on hand."
        )
    else:
        paragraph_2 = (
            "The per-country table does not carry a United States row for "
            "this release, so this article covers the world figures only."
        )

    # Paragraph 3: top producers, plus the other four grains.
    paragraphs = [paragraph_1, paragraph_2]
    corn_producers = _top_producers("0440000")
    if len(corn_producers) >= 2:
        ranked = ", ".join(
            f"{entry['country']} ({_fmt_mt(entry['value'], '1000 MT')})"
            for entry in corn_producers
        )
        paragraphs.append(
            "The largest corn producers in this release are "
            + ranked
            + ". The full per-country tables list every reporting country "
            "for each grain."
        )
    other_bits: list[str] = []
    for code, name in PSD_CODES[3:]:
        production = _metric(code, "production")
        if production is not None:
            other_bits.append(
                f"{name.lower()}: {_fmt_mt(production.get('value'), production.get('unit'))}"
            )
    if other_bits:
        paragraphs.append(
            "Beyond the three headline grains, world production for "
            f"{year_label} is " + "; ".join(other_bits) + "."
        )
    paragraphs.append(
        "One thing this article cannot tell you: how these numbers moved "
        "from last month. Only the latest balance sheet is kept, so there "
        "is no previous vintage to compare against — the figures above "
        "are levels, not changes."
    )

    key_numbers: list[dict[str, str]] = []
    for code, name in PSD_CODES[:3]:
        production = _metric(code, "production")
        ending = _metric(code, "ending stocks")
        if production is not None:
            key_numbers.append(
                {
                    "label": f"World {name.lower()} production",
                    "value": _fmt_mt(production.get("value"), production.get("unit")),
                    "unit": year_label,
                }
            )
        if ending is not None:
            key_numbers.append(
                {
                    "label": f"World {name.lower()} ending stocks",
                    "value": _fmt_mt(ending.get("value"), ending.get("unit")),
                    "unit": year_label,
                }
            )
        us_ending = _us(code, "ending stocks")
        if us_ending is not None:
            key_numbers.append(
                {
                    "label": f"U.S. {name.lower()} ending stocks",
                    "value": _fmt_mt(us_ending.get("value"), us_ending.get("unit")),
                    "unit": year_label,
                }
            )

    # Headline: the first world ending-stocks number we have.
    headline = "WASDE balance sheets for " + year_label
    for code, name in PSD_CODES[:3]:
        ending = _metric(code, "ending stocks")
        if ending is not None:
            headline = (
                f"World {name.lower()} ending stocks: "
                f"{_fmt_mt(ending.get('value'), ending.get('unit'))} ({year_label})"
            )
            break

    return _envelope(
        "wasde",
        headline=headline,
        dek="World and U.S. supply and demand for corn, soybeans and wheat — "
        "plus barley, oats, sorghum and rice — from the latest USDA FAS "
        "balance sheets.",
        paragraphs=paragraphs,
        key_numbers=key_numbers,
        as_of=year_label,
    )


# ---------------------------------------------------------------------------
# Export sales — FAS weekly export sales (all commodities, all destinations)
#
# Comparison support: NONE week over week. The cache holds the latest
# week's table only, so this article ranks destinations within the
# week and reports totals. It never claims sales rose or fell from
# the previous week.
# ---------------------------------------------------------------------------


def render_export_sales(rows: list[dict]) -> dict:
    if not rows:
        return _unavailable(
            "export-sales",
            "The latest export sales table is not cached yet. It refreshes "
            "weekly from USDA FAS, so this article will appear once the "
            "next warmup runs.",
        )

    week_endings = [str(row.get("week_ending")) for row in rows if row.get("week_ending")]
    week_ending = max(week_endings) if week_endings else None
    week_label = _date_phrase(week_ending) if week_ending else "the latest week"

    # Totals and destinations are keyed by (commodity, type): wheat has
    # separate HRW / SRW series, and keying by commodity alone would
    # drop one class. The display label keeps the class: "Wheat (HRW)".
    totals: dict[tuple[str, str | None], dict[str, dict]] = {}
    destinations: dict[tuple[str, str | None], list[dict]] = {}
    for row in rows:
        key = (str(row.get("commodity", "")), row.get("type") or None)
        metric = str(row.get("metric", ""))
        if row.get("country") == "TOTAL":
            totals.setdefault(key, {})[metric] = row
        elif metric == "net_sales":
            destinations.setdefault(key, []).append(row)

    def _label(key: tuple[str, str | None]) -> str:
        commodity, type_ = key
        return f"{commodity.lower()} ({type_})" if type_ else commodity.lower()

    # Series ordered by net sales, biggest first.
    def _net(key: tuple[str, str | None]) -> float:
        row = totals.get(key, {}).get("net_sales")
        return _num(row.get("value")) if row else 0.0

    ordered = sorted(totals, key=_net, reverse=True)

    total_bits: list[str] = []
    for key in ordered:
        metrics = totals[key]
        net = metrics.get("net_sales")
        exports = metrics.get("weekly_exports")
        commitments = metrics.get("total_commitments")
        bits = [_label(key)]
        if net is not None:
            bits.append(f"net sales of {_fmt_tons(net.get('value'))}")
        if exports is not None:
            bits.append(f"weekly exports of {_fmt_tons(exports.get('value'))}")
        if commitments is not None:
            bits.append(f"total commitments of {_fmt_tons(commitments.get('value'))}")
        total_bits.append(" with ".join(bits))
    paragraph_1 = (
        f"U.S. export sales for the week ending {week_label} show "
        + "; ".join(total_bits)
        + ". Net sales are new sales booked in the week; weekly exports "
        "are grain that actually shipped; total commitments are everything "
        "sold but not yet shipped, plus what has already shipped this "
        "marketing year."
    )

    destination_bits: list[str] = []
    for key in ordered:
        buyers = [
            (row, _num(row.get("value")))
            for row in destinations.get(key, [])
        ]
        buyers = [(row, value) for row, value in buyers if value is not None]
        buyers.sort(key=lambda item: item[1], reverse=True)
        top = buyers[:3]
        if not top:
            continue
        names = ", ".join(
            f"{row.get('country')} ({_fmt_tons(row.get('value'))})" for row, _ in top
        )
        destination_bits.append(f"{_label(key)}: {names}")
    if destination_bits:
        paragraph_2 = (
            "The largest buyers this week were " + "; ".join(destination_bits) + "."
        )
    else:
        paragraph_2 = (
            "No destination breakdown is in this week's table, so this "
            "article covers the totals only."
        )

    outstanding_bits: list[str] = []
    for key in ordered:
        outstanding = totals[key].get("outstanding_sales")
        if outstanding is not None:
            outstanding_bits.append(
                f"{_label(key)} {_fmt_tons(outstanding.get('value'))}"
            )
    if outstanding_bits:
        paragraph_3 = (
            "Outstanding sales — grain sold but not yet shipped — stand at "
            + "; ".join(outstanding_bits)
            + "."
        )
    else:
        paragraph_3 = (
            "No outstanding-sales figure is in this week's table."
        )
    paragraphs = [
        paragraph_1,
        paragraph_2,
        paragraph_3,
        "This article compares destinations within one week only. The "
        "previous week's table is not kept, so it cannot say whether "
        "sales rose or fell from last week.",
    ]

    key_numbers: list[dict[str, str]] = []
    for key in ordered:
        metrics = totals[key]
        for metric, label in (
            ("net_sales", "net sales"),
            ("weekly_exports", "weekly exports"),
            ("total_commitments", "total commitments"),
        ):
            row = metrics.get(metric)
            if row is not None:
                key_numbers.append(
                    {
                        "label": f"{_label(key)} {label}",
                        "value": _fmt_tons(row.get("value")),
                        "unit": f"week ending {week_label}",
                    }
                )

    lead = ordered[0] if ordered else None
    headline = "Export sales for the week ending " + week_label
    if lead is not None:
        net = totals[lead].get("net_sales")
        if net is not None:
            lead_label = _label(lead)
            headline = (
                f"{lead_label[0].upper()}{lead_label[1:]} "
                f"leads export sales at {_fmt_tons(net.get('value'))} "
                f"for the week ending {week_label}"
            )

    return _envelope(
        "export-sales",
        headline=headline,
        dek="Weekly U.S. export sales by destination, from USDA FAS.",
        paragraphs=paragraphs,
        key_numbers=key_numbers,
        as_of=week_ending,
    )


# ---------------------------------------------------------------------------
# Crop progress — NASS weekly crop progress, conditions, moisture, days
#
# Comparison support: YES — week over week, vs last year, and vs the
# five-year average are all stored in the cached rows (progress and
# days fields), and condition rows carry a "Previous week" comparison
# row. This is the one article that can honestly say what changed.
# ---------------------------------------------------------------------------


def render_crop_progress(rows: list[dict]) -> dict:
    if not rows:
        return _unavailable(
            "crop-progress",
            "The latest crop progress report is not cached yet. It refreshes "
            "weekly from USDA NASS in season, so this article will appear "
            "once the next warmup runs.",
        )

    week_endings = [str(row.get("week_ending")) for row in rows if row.get("week_ending")]
    week_ending = max(week_endings) if week_endings else None
    week_label = _date_phrase(week_ending) if week_ending else "the latest week"

    progress_rows = [
        row
        for row in rows
        if str(row.get("metric", "")).lower() != "condition"
        and str(row.get("metric", "")).lower() != "days_suitable"
    ]
    days_rows = [row for row in rows if str(row.get("metric", "")).lower() == "days_suitable"]
    condition_rows = [
        row
        for row in rows
        if str(row.get("metric", "")).lower() == "condition"
        and str(row.get("commodity", "")) not in MOISTURE_COMMODITIES
    ]
    moisture_rows = [
        row
        for row in rows
        if str(row.get("metric", "")).lower() == "condition"
        and str(row.get("commodity", "")) in MOISTURE_COMMODITIES
    ]

    def _is_aggregate(state: object) -> bool:
        return str(state or "").strip().endswith("States")

    paragraphs: list[str] = []
    key_numbers: list[dict[str, str]] = []

    # Paragraph 1: progress stages (harvest / planting) with comparisons.
    seen: set[tuple[str, str]] = set()
    progress_bits: list[str] = []
    for row in progress_rows:
        key = (str(row.get("commodity")), str(row.get("metric")))
        if key in seen or not _is_aggregate(row.get("state")):
            continue
        seen.add(key)
        commodity, stage = key
        value = _num(row.get("value"))
        if value is None:
            continue
        state_label = str(row.get("state"))
        bits = (
            f"{commodity.lower()} {stage} is {_fmt_pct(value)} complete across "
            f"the {state_label}"
        )
        comparisons: list[str] = []
        if _num(row.get("value_previous_week")) is not None:
            comparisons.append(
                f"{_points_phrase(_points(row.get('value'), row.get('value_previous_week')))} "
                f"on the week ({_fmt_pct(row.get('value_previous_week'))})"
            )
        if _num(row.get("value_last_year")) is not None:
            comparisons.append(f"{_fmt_pct(row.get('value_last_year'))} a year ago")
        if _num(row.get("value_average_5yr")) is not None:
            comparisons.append(
                f"a five-year average of {_fmt_pct(row.get('value_average_5yr'))}"
            )
        if comparisons:
            bits += ", " + ", ".join(comparisons)
        # The leading state for this stage.
        state_rows = [
            other
            for other in progress_rows
            if (str(other.get("commodity")), str(other.get("metric"))) == key
            and not _is_aggregate(other.get("state"))
            and _num(other.get("value")) is not None
        ]
        if state_rows:
            leader = max(state_rows, key=lambda other: _num(other.get("value")) or 0)
            bits += (
                f"; {leader.get('state')} leads at "
                f"{_fmt_pct(leader.get('value'))}"
            )
        progress_bits.append(bits)
        key_numbers.append(
            {
                "label": f"{commodity} {stage}",
                "value": _fmt_pct(value),
                "unit": f"week ending {week_label}",
            }
        )
    if progress_bits:
        paragraphs.append(
            "For the week ending " + week_label + ", " + "; ".join(progress_bits) + "."
        )

    # Paragraph 2: crop conditions (good + excellent, vs previous week).
    condition_bits: list[str] = []
    for commodity in sorted({str(row.get("commodity")) for row in condition_rows}):
        aggregate = next(
            (
                row
                for row in condition_rows
                if str(row.get("commodity")) == commodity and _is_aggregate(row.get("state"))
            ),
            None,
        )
        if aggregate is None:
            continue
        good, excellent = _num(aggregate.get("good")), _num(aggregate.get("excellent"))
        if good is None or excellent is None:
            continue
        good_excellent = good + excellent
        previous = next(
            (
                row
                for row in condition_rows
                if str(row.get("commodity")) == commodity
                and str(row.get("state")) == "Previous week"
            ),
            None,
        )
        bits = (
            f"{commodity.lower()} is rated {_fmt_pct(good_excellent)} good to "
            "excellent"
        )
        if previous is not None:
            prev_good, prev_excellent = _num(previous.get("good")), _num(previous.get("excellent"))
            if prev_good is not None and prev_excellent is not None:
                bits += (
                    f", {_points_phrase(_points(good_excellent, prev_good + prev_excellent))} "
                    f"from {_fmt_pct(prev_good + prev_excellent)} last week"
                )
        state_rows = [
            row
            for row in condition_rows
            if str(row.get("commodity")) == commodity
            and not _is_aggregate(row.get("state"))
            and str(row.get("state")) != "Previous week"
            and _num(row.get("good")) is not None
            and _num(row.get("excellent")) is not None
        ]
        if state_rows:
            best = max(
                state_rows,
                key=lambda row: (_num(row.get("good")) or 0) + (_num(row.get("excellent")) or 0),
            )
            worst = min(
                state_rows,
                key=lambda row: (_num(row.get("good")) or 0) + (_num(row.get("excellent")) or 0),
            )
            best_ge = (_num(best.get("good")) or 0) + (_num(best.get("excellent")) or 0)
            worst_ge = (_num(worst.get("good")) or 0) + (_num(worst.get("excellent")) or 0)
            bits += (
                f"; {best.get('state')} leads at {_fmt_pct(best_ge)}, "
                f"{worst.get('state')} is lowest at {_fmt_pct(worst_ge)}"
            )
        condition_bits.append(bits)
        key_numbers.append(
            {
                "label": f"{commodity} good to excellent",
                "value": _fmt_pct(good_excellent),
                "unit": f"week ending {week_label}",
            }
        )
    if condition_bits:
        paragraphs.append("Conditions: " + "; ".join(condition_bits) + ".")

    # Paragraph 3: moisture + fieldwork days.
    field_bits: list[str] = []
    if moisture_rows:
        driest = max(
            moisture_rows,
            key=lambda row: (_num(row.get("very_short")) or 0) + (_num(row.get("short")) or 0),
        )
        short_total = (_num(driest.get("very_short")) or 0) + (_num(driest.get("short")) or 0)
        field_bits.append(
            f"{driest.get('commodity')} is shortest in {driest.get('state')}, "
            f"where {_fmt_pct(short_total)} is short or very short"
        )
    if days_rows:
        usable = [row for row in days_rows if _num(row.get("value")) is not None]
        if usable:
            most = max(usable, key=lambda row: _num(row.get("value")) or 0)
            least = min(usable, key=lambda row: _num(row.get("value")) or 0)
            field_bits.append(
                f"{most.get('state')} had {_trim(_num(most.get('value')) or 0, 1)} days "
                "suitable for fieldwork, against "
                f"{_trim(_num(least.get('value')) or 0, 1)} in {least.get('state')}"
            )
    if field_bits:
        paragraphs.append(
            "Field conditions: " + "; ".join(field_bits) + "."
        )

    if not paragraphs:
        return _unavailable(
            "crop-progress",
            "The cached crop progress report has no progress, condition or "
            "fieldwork rows this week, so there is nothing to write about "
            "yet.",
        )

    headline = "Crop progress for the week ending " + week_label
    if progress_bits:
        aggregate = next(
            (row for row in progress_rows if _is_aggregate(row.get("state"))), None
        )
        if aggregate is not None:
            headline = (
                f"{aggregate.get('commodity')} {aggregate.get('metric')} "
                f"{_fmt_pct(aggregate.get('value'))} complete"
            )
            delta = _points(aggregate.get("value"), aggregate.get("value_previous_week"))
            if delta is not None and delta != 0:
                headline += f", {_points_phrase(delta)} on the week"

    return _envelope(
        "crop-progress",
        headline=headline,
        dek="Weekly planting, harvest, conditions and fieldwork, from USDA NASS.",
        paragraphs=paragraphs,
        key_numbers=key_numbers,
        as_of=week_ending,
    )


# ---------------------------------------------------------------------------
# Commitments of Traders — CFTC Legacy futures-only (manual ingest)
#
# Comparison support: NONE week over week. Only the latest ingested
# report is stored, so this article reports net positioning and open
# interest for the week in hand. It never claims positions rose or
# fell.
#
# DISAGGREGATED PLUG-IN: the USDA-gaps build is adding the CFTC
# Disaggregated report (futures + options, with producers, swap
# dealers and managed money split out). When it lands, this generator
# gains a second render path keyed on the disaggregated dataset — the
# envelope, routes and pages do not change.
# ---------------------------------------------------------------------------


def render_commitments_of_traders(
    values: list[dict], report_date: str | None
) -> dict:
    if not values:
        return _unavailable(
            "commitments-of-traders",
            "No Commitments of Traders report has been ingested yet. The "
            "Legacy futures-only report is ingested by hand, and the "
            "Disaggregated feed is being built — this article will appear "
            "once the first report lands.",
        )

    by_market: dict[str, dict[str, float]] = {}
    for row in values:
        market = str(row.get("market", ""))
        metric = str(row.get("metric", ""))
        value = _num(row.get("value"))
        if not market or value is None:
            continue
        by_market.setdefault(market, {})[metric] = value

    week_label = _date_phrase(report_date) if report_date else "the latest week"

    # Paragraph 1: net non-commercial positioning per market.
    position_bits: list[str] = []
    key_numbers: list[dict[str, str]] = []
    for market in COT_MARKETS:
        metrics = by_market.get(market)
        if not metrics:
            continue
        long = metrics.get("noncommercial_long")
        short = metrics.get("noncommercial_short")
        if long is None or short is None:
            continue
        net = long - short
        side = "net long" if net >= 0 else "net short"
        position_bits.append(
            f"{COT_DISPLAY_NAMES.get(market, market.lower())}: non-commercial "
            f"traders are {side} {_fmt(abs(net))} contracts "
            f"({_fmt(long)} long, {_fmt(short)} short)"
        )
        key_numbers.append(
            {
                "label": f"{COT_DISPLAY_NAMES.get(market, market.lower()).title()} net non-commercial",
                "value": f"{'+' if net >= 0 else '−'}{_fmt(abs(net))} contracts",
                "unit": f"week ending {week_label}",
            }
        )
    if not position_bits:
        return _unavailable(
            "commitments-of-traders",
            "The ingested Commitments of Traders report has no "
            "non-commercial position rows, so there is nothing to write "
            "about yet.",
        )
    paragraph_1 = (
        f"For the week ending {week_label}, " + "; ".join(position_bits) + ". "
        "Non-commercial traders are mostly funds and other speculators — "
        "their net position is the market's best public read on whether "
        "big money is betting prices up or down."
    )

    # Paragraph 2: open interest + commercial (hedger) net.
    interest_bits: list[str] = []
    for market in COT_MARKETS:
        metrics = by_market.get(market)
        if not metrics:
            continue
        open_interest = metrics.get("open_interest")
        if open_interest is None:
            continue
        bits = (
            f"{COT_DISPLAY_NAMES.get(market, market.lower())} open interest "
            f"was {_fmt(open_interest)} contracts"
        )
        commercial_long = metrics.get("commercial_long")
        commercial_short = metrics.get("commercial_short")
        if commercial_long is not None and commercial_short is not None:
            net = commercial_long - commercial_short
            side = "net long" if net >= 0 else "net short"
            bits += f", with commercial traders (hedgers) {side} {_fmt(abs(net))}"
        interest_bits.append(bits)
        key_numbers.append(
            {
                "label": f"{COT_DISPLAY_NAMES.get(market, market.lower()).title()} open interest",
                "value": f"{_fmt(open_interest)} contracts",
                "unit": f"week ending {week_label}",
            }
        )
    paragraphs = [paragraph_1]
    if interest_bits:
        paragraphs.append("Open interest: " + "; ".join(interest_bits) + ".")
    paragraphs.append(
        "These are the Legacy futures-only figures. They do not include "
        "options, and they do not split traders into producers, swap "
        "dealers and managed money the way the Disaggregated report does "
        "— that report is not in this article yet. And this article "
        "compares nothing against last week: only the latest report is "
        "kept, so the positions above are levels, not changes."
    )

    lead = next((market for market in COT_MARKETS if market in by_market), None)
    headline = "Commitments of Traders for the week ending " + week_label
    if lead is not None:
        metrics = by_market[lead]
        long = metrics.get("noncommercial_long")
        short = metrics.get("noncommercial_short")
        if long is not None and short is not None:
            net = long - short
            side = "net long" if net >= 0 else "net short"
            headline = (
                f"Non-commercial traders {side} {_fmt(abs(net))} contracts in "
                f"{COT_DISPLAY_NAMES.get(lead, lead.lower())}"
            )

    return _envelope(
        "commitments-of-traders",
        headline=headline,
        dek="Weekly trader positioning in grain futures, from the CFTC Legacy "
        "Commitments of Traders report.",
        paragraphs=paragraphs,
        key_numbers=key_numbers,
        as_of=report_date,
    )


# ---------------------------------------------------------------------------
# Export inspections — AMS weekly export grain inspections
#
# Comparison support: YES — week over week, vs the same week last
# year, and marketing-year-to-date vs last year are all stored in
# the cached summary rows.
# ---------------------------------------------------------------------------


def render_export_inspections(rows: list[dict]) -> dict:
    if not rows:
        return _unavailable(
            "export-inspections",
            "The latest export inspections table is not cached yet. It "
            "refreshes weekly from USDA AMS, so this article will appear "
            "once the next warmup runs.",
        )

    week_endings = [str(row.get("week_ending")) for row in rows if row.get("week_ending")]
    week_ending = max(week_endings) if week_endings else None
    week_label = _date_phrase(week_ending) if week_ending else "the latest week"

    summary: dict[str, dict[str, float]] = {}
    for row in rows:
        commodity = str(row.get("commodity", ""))
        metric = str(row.get("metric", ""))
        value = _num(row.get("value"))
        if value is None:
            continue
        summary.setdefault(commodity, {})[metric] = value

    total = summary.get("Total", {})
    if not total:
        return _unavailable(
            "export-inspections",
            "The cached inspections table has no all-grains total row, so "
            "there is nothing to write about yet.",
        )

    week_current = total.get("week_current")
    week_previous = total.get("week_previous")
    week_last_year = total.get("week_same_last_year")
    mytd_current = total.get("mytd_current")
    mytd_previous = total.get("mytd_previous")

    total_bits = (
        f"Total grain inspected for export was {_fmt_tons(week_current)} "
        f"for the week ending {week_label}"
    )
    comparisons: list[str] = []
    if week_previous is not None:
        change = _pct_change(week_current, week_previous)
        if change is not None:
            comparisons.append(
                f"{'up' if change >= 0 else 'down'} {_trim(abs(change), 1)}% "
                f"from {_fmt_tons(week_previous)} last week"
            )
    if week_last_year is not None:
        change = _pct_change(week_current, week_last_year)
        if change is not None:
            comparisons.append(
                f"{'up' if change >= 0 else 'down'} {_trim(abs(change), 1)}% "
                f"from {_fmt_tons(week_last_year)} a year ago"
            )
    if comparisons:
        total_bits += ", " + ", ".join(comparisons)
    if mytd_current is not None and mytd_previous is not None:
        change = _pct_change(mytd_current, mytd_previous)
        mytd = (
            f" Marketing-year-to-date inspections total {_fmt_tons(mytd_current)}"
        )
        if change is not None:
            mytd += (
                f", {'up' if change >= 0 else 'down'} {_trim(abs(change), 1)}% "
                f"on {_fmt_tons(mytd_previous)} last year"
            )
        total_bits += "." + mytd
    paragraph_1 = total_bits + "."

    grain_bits: list[str] = []
    key_numbers: list[dict[str, str]] = [
        {
            "label": "Total inspected",
            "value": _fmt_tons(week_current),
            "unit": f"week ending {week_label}",
        }
    ]
    if mytd_current is not None:
        key_numbers.append(
            {
                "label": "Marketing-year-to-date inspected",
                "value": _fmt_tons(mytd_current),
                "unit": "marketing year to date",
            }
        )
    for commodity in HEADLINE_COMMODITIES:
        grain = summary.get(commodity)
        if not grain or grain.get("week_current") is None:
            continue
        bits = f"{commodity.lower()} {_fmt_tons(grain.get('week_current'))}"
        if grain.get("week_previous") is not None:
            change = _pct_change(grain.get("week_current"), grain.get("week_previous"))
            if change is not None:
                bits += (
                    f", {'up' if change >= 0 else 'down'} {_trim(abs(change), 1)}% "
                    f"from {_fmt_tons(grain.get('week_previous'))} last week"
                )
        grain_bits.append(bits)
        key_numbers.append(
            {
                "label": f"{commodity} inspected",
                "value": _fmt_tons(grain.get("week_current")),
                "unit": f"week ending {week_label}",
            }
        )
    paragraphs = [paragraph_1]
    if grain_bits:
        paragraphs.append(
            "By grain: " + "; ".join(grain_bits) + "."
        )

    # Paragraph 3: where soybeans went (port areas / destination countries).
    destinations = [
        row
        for row in rows
        if str(row.get("commodity", "")) == "Soybeans"
        and str(row.get("metric", "")) == "inspected_tons"
        and not row.get("excluded_from_total")
        and _num(row.get("value")) is not None
    ]
    destinations.sort(key=lambda row: _num(row.get("value")) or 0, reverse=True)
    top = destinations[:3]
    if top:
        names = ", ".join(
            f"{row.get('country') or row.get('port_area')} "
            f"({_fmt_tons(row.get('value'))})"
            for row in top
        )
        paragraphs.append(
            "The largest soybean destinations this week were " + names + "."
        )

    headline = f"Export inspections: {_fmt_tons(week_current)} for the week ending {week_label}"
    if week_previous is not None:
        change = _pct_change(week_current, week_previous)
        if change is not None:
            headline += f", {'up' if change >= 0 else 'down'} {_trim(abs(change), 1)}% on the week"

    return _envelope(
        "export-inspections",
        headline=headline,
        dek="Weekly export grain inspections by grain and destination, from USDA AMS.",
        paragraphs=paragraphs,
        key_numbers=key_numbers,
        as_of=week_ending,
    )


# ---------------------------------------------------------------------------
# Drought — U.S. Drought Monitor (latest map only)
#
# Comparison support: NONE. The cache holds the latest map only, so
# this article ranks states within the current map. It never claims
# drought grew or shrank from last week.
# ---------------------------------------------------------------------------


def render_drought(payload: dict) -> dict:
    states = payload.get("states") or []
    national = payload.get("national") or {}
    map_date = payload.get("map_date")
    if not states and not national:
        return _unavailable(
            "drought",
            "The latest drought map is not cached yet. It refreshes weekly "
            "from the U.S. Drought Monitor, so this article will appear "
            "once the next warmup runs.",
        )

    map_label = _date_phrase(map_date) if map_date else "the latest map"
    conus_d1 = _num(national.get("d1_or_worse_pct"))
    conus_any = _num(national.get("drought_pct"))

    paragraph_1 = "Drought covers "
    if conus_d1 is not None:
        paragraph_1 += f"{_fmt_pct(conus_d1)} of the contiguous United States "
        "at D1 (moderate drought) or worse"
    elif conus_any is not None:
        paragraph_1 += f"{_fmt_pct(conus_any)} of the contiguous United States"
    else:
        paragraph_1 += "part of the contiguous United States"
    paragraph_1 += (
        f" as of {map_label}. D1 is moderate drought; D2 severe, D3 "
        "extreme and D4 exceptional. For grain, the number that matters "
        "is how much of the growing region is in drought at all."
    )

    ranked = [
        state
        for state in states
        if _num(state.get("drought_pct")) is not None
    ]
    ranked.sort(key=lambda state: _num(state.get("drought_pct")) or 0, reverse=True)
    paragraphs = [paragraph_1]
    key_numbers: list[dict[str, str]] = []
    if conus_d1 is not None:
        key_numbers.append(
            {
                "label": "Contiguous U.S. in drought (D1 or worse)",
                "value": _fmt_pct(conus_d1),
                "unit": f"map dated {map_label}",
            }
        )
    if ranked:
        driest = ranked[:5]
        names = ", ".join(
            f"{state.get('state')} ({_fmt_pct(state.get('drought_pct'))})"
            for state in driest
        )
        paragraphs.append("The driest grain states are " + names + ".")
        key_numbers.append(
            {
                "label": f"Driest grain state ({ranked[0].get('state')})",
                "value": _fmt_pct(ranked[0].get("drought_pct")),
                "unit": f"map dated {map_label}",
            }
        )
        dry_free = [state for state in states if (_num(state.get("drought_pct")) or 0) == 0]
        if dry_free:
            paragraphs.append(
                f"{len(dry_free)} of the {len(states)} grain states in this "
                "map show no drought at all."
            )
        worst = ranked[0]
        d2 = _num(worst.get("d2_or_worse_pct"))
        d4 = _num(worst.get("d4_pct"))
        if d2 is not None or d4 is not None:
            bits = f"In {worst.get('state')}, the worst state, "
            if d2 is not None:
                bits += f"{_fmt_pct(d2)} is in D2 (severe) or worse"
            if d4 is not None:
                bits += f" and {_fmt_pct(d4)} is in D4 (exceptional)"
            paragraphs.append(bits + ".")
    paragraphs.append(
        "This article reads one map only. The previous week's map is not "
        "kept, so it cannot say whether drought grew or shrank from "
        "last week."
    )

    headline = "Drought Monitor for " + map_label
    if conus_d1 is not None:
        headline = f"Drought covers {_fmt_pct(conus_d1)} of the contiguous U.S."

    return _envelope(
        "drought",
        headline=headline,
        dek="The latest U.S. Drought Monitor map, ranked by the driest grain states.",
        paragraphs=paragraphs,
        key_numbers=key_numbers,
        as_of=map_date if isinstance(map_date, str) else None,
    )


# ---------------------------------------------------------------------------
# Barge — AMS Grain Transportation Report, Tables 9 + 10
#
# Comparison support: YES — week-over-week and year-over-year rate
# changes and movement changes are stored in the cached rows.
# ---------------------------------------------------------------------------

BARGE_LOCATIONS: dict[str, str] = {
    "TWC": "Twin Cities",
    "MM": "Mid-Mississippi",
    "ILL": "Illinois River",
    "ST LOUIS": "St. Louis",
    "CINC": "Cincinnati",
    "LOH": "Lower Ohio",
    "CAR-MEM": "Cairo-Memphis",
}


def render_barge(payload: dict) -> dict:
    rates = payload.get("rates") or []
    movements = payload.get("movements") or []
    week_ending = payload.get("week_ending")
    if not rates and not movements:
        return _unavailable(
            "barge",
            "The latest barge freight tables are not cached yet. They "
            "refresh weekly from the USDA Grain Transportation Report, so "
            "this article will appear once the next warmup runs.",
        )

    week_label = _date_phrase(week_ending) if week_ending else "the latest week"
    paragraphs: list[str] = []
    key_numbers: list[dict[str, str]] = []

    illinois = next(
        (rate for rate in rates if str(rate.get("location_code", "")).upper() == "ILL"),
        None,
    )
    if illinois is not None:
        rate = _num(illinois.get("rate_pct_of_tariff"))
        bits = (
            f"The Illinois River barge rate is {_fmt_pct(rate, 1)} of tariff "
            f"for the week ending {week_label}"
        )
        wow = _num(illinois.get("change_wow_pct"))
        yoy = _num(illinois.get("change_yoy_pct"))
        if wow is not None:
            bits += f", {'up' if wow >= 0 else 'down'} {_trim(abs(wow), 1)}% on the week"
        if yoy is not None:
            bits += f" and {'up' if yoy >= 0 else 'down'} {_trim(abs(yoy), 1)}% on a year ago"
        paragraphs.append(
            bits + ". Barge rates are quoted as a percentage of the 1976 "
            "tariff benchmark — 100% is the benchmark, so 600% means six "
            "times that benchmark rate."
        )
        if rate is not None:
            key_numbers.append(
                {
                    "label": "Illinois River barge rate",
                    "value": _fmt_pct(rate, 1) + " of tariff",
                    "unit": f"week ending {week_label}",
                }
            )

    total = next(
        (
            row
            for row in movements
            if str(row.get("commodity", "")).lower() in ("all grains", "total")
        ),
        None,
    )
    if total is not None:
        tons = _num(total.get("tons"))
        bits = f"Barged grain through the Mississippi River locks totaled {_fmt_tons(tons)}"
        yoy = _num(total.get("yoy_change_pct"))
        if yoy is not None:
            bits += f", {'up' if yoy >= 0 else 'down'} {_trim(abs(yoy), 1)}% on a year ago"
        avg = _num(total.get("four_week_avg_tons"))
        if avg is not None:
            bits += f", against a four-week average of {_fmt_tons(avg)}"
        grain_bits: list[str] = []
        for row in movements:
            commodity = str(row.get("commodity", ""))
            if commodity.lower() in ("all grains", "total"):
                continue
            value = _num(row.get("value")) or _num(row.get("tons"))
            if value is not None:
                grain_bits.append(f"{commodity.lower()} {_fmt_tons(value)}")
        if grain_bits:
            bits += ". By grain: " + "; ".join(grain_bits)
        paragraphs.append(bits + ".")
        if tons is not None:
            key_numbers.append(
                {
                    "label": "Barged grain (all grains)",
                    "value": _fmt_tons(tons),
                    "unit": f"week ending {week_label}",
                }
            )

    other_rates = [
        rate
        for rate in rates
        if str(rate.get("location_code", "")).upper() != "ILL"
        and _num(rate.get("rate_pct_of_tariff")) is not None
    ]
    other_rates.sort(
        key=lambda rate: abs(_num(rate.get("change_wow_pct")) or 0), reverse=True
    )
    if other_rates:
        names = ", ".join(
            f"{BARGE_LOCATIONS.get(str(rate.get('location_code', '')).upper(), rate.get('location'))} "
            f"({_fmt_pct(rate.get('rate_pct_of_tariff'), 1)} of tariff)"
            for rate in other_rates[:3]
        )
        paragraphs.append("Elsewhere on the river system: " + names + ".")

    if not paragraphs:
        return _unavailable(
            "barge",
            "The cached barge tables have no rates or movements this week, "
            "so there is nothing to write about yet.",
        )

    headline = "Barge freight for the week ending " + week_label
    if illinois is not None and _num(illinois.get("rate_pct_of_tariff")) is not None:
        headline = (
            "Illinois River barge rate at "
            f"{_fmt_pct(illinois.get('rate_pct_of_tariff'), 1)} of tariff"
        )

    return _envelope(
        "barge",
        headline=headline,
        dek="Weekly barge freight rates and grain movements on the Mississippi "
        "River system, from the USDA Grain Transportation Report.",
        paragraphs=paragraphs,
        key_numbers=key_numbers,
        as_of=week_ending if isinstance(week_ending, str) else None,
    )


# ---------------------------------------------------------------------------
# LLM seam: render_article — templates in, envelope out.
#
# This is the one function a future LLM writer replaces. Everything
# else in this module (fetching, registry, envelope) stays the same.
# ---------------------------------------------------------------------------

_RENDERERS = {
    "wasde": lambda data: render_wasde(
        data.get("world") or {}, data.get("country") or {}
    ),
    "export-sales": lambda data: render_export_sales(data.get("rows") or []),
    "crop-progress": lambda data: render_crop_progress(data.get("rows") or []),
    "commitments-of-traders": lambda data: render_commitments_of_traders(
        data.get("values") or [], data.get("report_date")
    ),
    "export-inspections": lambda data: render_export_inspections(data.get("rows") or []),
    "drought": lambda data: render_drought(data.get("payload") or {}),
    "barge": lambda data: render_barge(data.get("payload") or {}),
}


def render_article(article_type: str, data: dict) -> dict:
    """Render one article from already-loaded data (never fetches)."""
    renderer = _RENDERERS.get(article_type)
    if renderer is None:
        raise ValueError(f"Unknown article type: {article_type}")
    article = renderer(data)
    article["cache_state"] = data.get("cache_state")
    return article


# ---------------------------------------------------------------------------
# Fetching layer — reads the warmed cache only, never a live upstream.
# ---------------------------------------------------------------------------


def _current_year() -> int:
    return datetime.now().year


def _load_article_data(db: Session, slug: str) -> dict:
    """Load the cached data one article needs. No live upstream fetches."""
    if slug == "wasde":
        year = _current_year()
        world: dict[str, list[dict]] = {}
        country: dict[str, list[dict]] = {}
        for code, _name in PSD_CODES:
            world_payload = get_cached(db, dataset="fas_psd_world", cache_key=f"{code}/{year}")
            if world_payload is not None:
                world[code] = world_payload.payload or []
            country_payload = get_cached(db, dataset="fas_psd_country", cache_key=f"{code}/{year}/all")
            if country_payload is not None:
                country[code] = country_payload.payload or []
        return {"world": world, "country": country}

    if slug == "export-sales":
        cached = get_cached(db, dataset="fas_export_sales", cache_key="latest")
        return {"rows": cached.payload if cached else [], "cache_state": cached.cache_state if cached else None}

    if slug == "crop-progress":
        cached = get_cached(db, dataset="crop_progress", cache_key="latest")
        return {"rows": cached.payload if cached else [], "cache_state": cached.cache_state if cached else None}

    if slug == "commitments-of-traders":
        rows = (
            db.query(ResearchReport)
            .filter(ResearchReport.report_type == "commitments_of_traders")
            .order_by(ResearchReport.report_date.desc())
            .all()
        )
        if not rows:
            return {"values": [], "report_date": None}
        latest_date = max(str(row.report_date) for row in rows)
        values: list[dict] = []
        for row in rows:
            if str(row.report_date) != latest_date:
                continue
            payload = row.payload or {}
            values.extend(payload.get("values") or [])
        return {"values": values, "report_date": latest_date}

    if slug == "export-inspections":
        cached = get_cached(db, dataset="export_inspections", cache_key="latest")
        return {"rows": cached.payload if cached else [], "cache_state": cached.cache_state if cached else None}

    if slug == "drought":
        cached = get_cached(db, dataset="research_drought", cache_key="latest")
        return {"payload": cached.payload if cached else {}, "cache_state": cached.cache_state if cached else None}

    if slug == "barge":
        cached = get_cached(db, dataset="research_barge", cache_key="latest")
        return {"payload": cached.payload if cached else {}, "cache_state": cached.cache_state if cached else None}

    raise ValueError(f"Unknown article type: {slug}")


def build_article(db: Session, slug: str) -> dict:
    """Build one article (slug must be in the registry)."""
    if slug not in ARTICLE_TYPE_BY_SLUG:
        raise ValueError(f"Unknown article type: {slug}")
    data = _load_article_data(db, slug)
    return render_article(slug, data)


def build_all_articles(db: Session) -> list[dict]:
    """Build every article, in registry order. A missing dataset yields
    an honest 'awaiting data' article, never an exception."""
    articles = []
    for entry in ARTICLE_TYPES:
        try:
            articles.append(build_article(db, entry["slug"]))
        except Exception:  # an article must never break the report
            articles.append(
                _unavailable(
                    entry["slug"],
                    "This article could not be built from the cached data. "
                    "It will appear once the underlying dataset refreshes.",
                )
            )
    return articles


def article_summaries(articles: list[dict]) -> list[dict]:
    """The newsletter feed: one line per available article."""
    return [
        {
            "slug": article["slug"],
            "title": article["title"],
            "headline": article["headline"],
            "url": article["url"],
            "as_of": article["as_of"],
        }
        for article in articles
        if article.get("available")
    ]
