"""Tests for the daily report's date handling (Toronto dates, real as-of).

Regression tests for the Dec 5 2026 report, which was generated
Dec 4 at 21:40 EST (02:40 UTC Dec 5), dated Dec 5, and printed
"Data as of: not available" even though the AMS settlements in it
were dated Dec 4:

- The issue date is the America/Toronto calendar date at
  generation time, not UTC — a Toronto-evening report belongs to
  that Toronto day.
- The 'Data as of' line carries a real date (AMS settlements
  first, else the latest data date actually used) and is omitted
  entirely when no section carries a date — never 'not available'.

Build tests inject all data — no database, no network.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.jobs.daily_market_report import default_report_date  # noqa: E402
from app.services.daily_market_report import build_daily_market_report  # noqa: E402
from app.services.daily_newsletter import parse_draft_date, toronto_today  # noqa: E402
from app.services.market_report import compile_market_report  # noqa: E402

TORONTO = ZoneInfo("America/Toronto")
REPORT_DATE = date(2026, 12, 4)
# The Dec 4 21:40 EST generation that produced the bad Dec 5 report:
# 02:40 UTC on Dec 5, still Dec 4 in Toronto.
TORONTO_EVENING = datetime(2026, 12, 4, 21, 40, tzinfo=TORONTO)


def _settlements_payload(as_of="2026-12-03") -> dict:
    return {
        "as_of": as_of,
        "source": "USDA AMS Market News",
        "rows": [
            {
                "exchange": "CBOT",
                "commodity": "Corn",
                "contracts": [
                    {"month": 12, "year": 2026, "price": 449.0},
                    {"month": 3, "year": 2027, "price": 464.5},
                ],
            },
            {
                "exchange": "CBOT",
                "commodity": "Soybeans",
                "contracts": [{"month": 1, "year": 2027, "price": 1244.0}],
            },
            {
                "exchange": "CBOT",
                "commodity": "Wheat",
                "contracts": [{"month": 12, "year": 2026, "price": 565.5}],
            },
            {
                "exchange": "KCBT",
                "commodity": "Wheat",
                "contracts": [{"month": 12, "year": 2026, "price": 604.0}],
            },
            {
                "exchange": "MGE",
                "commodity": "Wheat",
                "contracts": [{"month": 12, "year": 2026, "price": 641.5}],
            },
            {
                "exchange": "CBOT",
                "commodity": "White Oats",
                "contracts": [{"month": 12, "year": 2026, "price": 353.25}],
            },
        ],
    }


def _regional_payload(quote_date="2026-12-03") -> dict:
    return {
        "groups": [
            {
                "region": "Iowa (AMS state average)",
                "currency": "USD",
                "rows": [
                    {
                        "region": "Iowa (AMS state average)",
                        "commodity_name": "Corn",
                        "price_kind": "regional_average",
                        "price": 4.01,
                        "unit": "bu",
                        "currency": "USD",
                        "quote_date": quote_date,
                        "source": "USDA AMS",
                    }
                ],
            }
        ]
    }


def _price_rows_with_captures() -> dict[str, list[dict]]:
    return {
        "Corn": [
            {
                "cash_price_bu": 5.45,
                "basis": 1.30,
                "location": "Testville",
                "company_name": "Test Elevator Co.",
                "delivery_label": "December 2026",
                "futures_month": "Dec 2026",
                "captured_at": "2026-12-04T13:00:00+00:00",
            }
        ],
        "Soybeans": [],
        "Wheat": [],
    }


def _price_rows_without_captures() -> dict[str, list[dict]]:
    # Same bids, no captured_at anywhere: the compiled report's
    # data_as_of is None, so the as-of must come from elsewhere.
    return {
        "Corn": [
            {
                "cash_price_bu": 5.45,
                "basis": 1.30,
                "location": "Testville",
                "company_name": "Test Elevator Co.",
                "delivery_label": "December 2026",
                "futures_month": "Dec 2026",
            }
        ],
        "Soybeans": [],
        "Wheat": [],
    }


def _compiled_no_captures():
    compiled = compile_market_report(
        _price_rows_without_captures(),
        generated_at=TORONTO_EVENING,
        region="Eastern Ontario",
    )
    assert compiled.data_as_of is None
    return compiled


def _build(**overrides):
    kwargs = {
        "settlements_payload": _settlements_payload(),
        "regional_payload": _regional_payload(),
        "price_rows": _price_rows_with_captures(),
        "research_rows": [],
        "upcoming_events": [],
        "generated_at": TORONTO_EVENING,
    }
    kwargs.update(overrides)
    return build_daily_market_report(None, REPORT_DATE, org_id=None, **kwargs)


# --- Toronto dates -------------------------------------------------------


def test_toronto_today_toronto_evening_is_toronto_day() -> None:
    # 21:40 EST Dec 4 == 02:40 UTC Dec 5: still Dec 4 in Toronto.
    assert toronto_today(datetime(2026, 12, 5, 2, 40, tzinfo=timezone.utc)) == date(
        2026, 12, 4
    )


def test_toronto_today_after_midnight_toronto() -> None:
    # 00:30 EST Dec 5 == 05:30 UTC Dec 5: Dec 5 in Toronto.
    assert toronto_today(datetime(2026, 12, 5, 5, 30, tzinfo=timezone.utc)) == date(
        2026, 12, 5
    )


def test_toronto_today_utc_midnight_is_previous_toronto_day() -> None:
    # 00:30 UTC Dec 5 == 19:30 EST Dec 4: still Dec 4 in Toronto.
    assert toronto_today(datetime(2026, 12, 5, 0, 30, tzinfo=timezone.utc)) == date(
        2026, 12, 4
    )


def test_toronto_today_dst() -> None:
    # 23:30 EDT Jul 4 == 03:30 UTC Jul 5: still Jul 4 in Toronto.
    assert toronto_today(datetime(2026, 7, 5, 3, 30, tzinfo=timezone.utc)) == date(
        2026, 7, 4
    )


def test_job_default_report_date_is_toronto_day() -> None:
    assert default_report_date(datetime(2026, 12, 5, 2, 40, tzinfo=timezone.utc)) == date(
        2026, 12, 4
    )


def test_parse_draft_date_defaults_to_toronto_day() -> None:
    assert parse_draft_date(None, now=datetime(2026, 12, 5, 2, 40, tzinfo=timezone.utc)) == date(
        2026, 12, 4
    )


def test_issue_key_and_subject_use_toronto_date() -> None:
    # The weekly subject line inside the report text is built from
    # generated_at: with a Toronto-evening generation it must say
    # December 4, not the UTC day (December 5).
    compiled = compile_market_report(
        _price_rows_with_captures(),
        generated_at=TORONTO_EVENING,
        region="Eastern Ontario",
    )
    data = _build(compiled_report=compiled)
    assert data.issue_key == "daily-2026-12-04"
    assert data.subject == "GrainBids Daily Market Report — December 4, 2026"
    first_line = data.text.split("\n")[0]
    assert first_line == "GrainBids Eastern Ontario Market Report — December 4, 2026"
    assert data.generated_at.tzinfo is not None
    assert data.generated_at.utcoffset() is not None


# --- 'Data as of' line ---------------------------------------------------


def test_as_of_line_uses_ams_date_when_bids_have_none() -> None:
    # Bids exist but carry no capture date; regional quotes are
    # Dec 2; the AMS settlements are Dec 3: the line must say Dec 3.
    data = build_daily_market_report(
        None,
        REPORT_DATE,
        org_id=None,
        settlements_payload=_settlements_payload(as_of="2026-12-03"),
        regional_payload=_regional_payload(quote_date="2026-12-02"),
        price_rows=_price_rows_without_captures(),
        research_rows=[],
        upcoming_events=[],
        compiled_report=_compiled_no_captures(),
        generated_at=TORONTO_EVENING,
    )
    assert data.data_as_of == date(2026, 12, 3)
    assert "Data as of: December 3, 2026" in data.text
    assert "Data as of December 3, 2026" in data.html
    assert "not available" not in data.text
    assert "not available" not in data.html


def test_as_of_line_falls_back_to_latest_bid_date() -> None:
    # No AMS date at all; the bids were captured Dec 4: the line
    # must say Dec 4, not 'not available'.
    data = build_daily_market_report(
        None,
        REPORT_DATE,
        org_id=None,
        settlements_payload={"as_of": None, "rows": []},
        regional_payload={"groups": []},
        price_rows=_price_rows_with_captures(),
        research_rows=[],
        upcoming_events=[],
        compiled_report=compile_market_report(
            _price_rows_with_captures(),
            generated_at=TORONTO_EVENING,
            region="Eastern Ontario",
        ),
        generated_at=TORONTO_EVENING,
    )
    assert data.data_as_of == date(2026, 12, 4)
    assert "Data as of: December 4, 2026" in data.text
    assert "Data as of December 4, 2026" in data.html
    assert "not available" not in data.text


def test_as_of_line_falls_back_to_regional_date() -> None:
    # No AMS date, no bids at all; the regional quotes are Dec 3.
    data = build_daily_market_report(
        None,
        REPORT_DATE,
        org_id=None,
        settlements_payload={"as_of": None, "rows": []},
        regional_payload=_regional_payload(quote_date="2026-12-03"),
        price_rows={"Corn": [], "Soybeans": [], "Wheat": []},
        research_rows=[],
        upcoming_events=[],
        compiled_report=compile_market_report(
            {"Corn": [], "Soybeans": [], "Wheat": []},
            generated_at=TORONTO_EVENING,
            region="Eastern Ontario",
        ),
        generated_at=TORONTO_EVENING,
    )
    assert data.data_as_of == date(2026, 12, 3)
    assert "Data as of: December 3, 2026" in data.text
    assert "not available" not in data.text


def test_as_of_line_omitted_when_nothing_is_dated() -> None:
    # Nothing in the report carries a date: no 'Data as of' line
    # at all, and no 'not available' anywhere.
    data = build_daily_market_report(
        None,
        REPORT_DATE,
        org_id=None,
        settlements_payload={"as_of": None, "rows": []},
        regional_payload={"groups": []},
        price_rows=_price_rows_without_captures(),
        research_rows=[],
        upcoming_events=[],
        compiled_report=_compiled_no_captures(),
        generated_at=TORONTO_EVENING,
    )
    assert data.data_as_of is None
    assert "Data as of" not in data.text
    assert "Data as of" not in data.html
    assert "not available" not in data.text
    assert "not available" not in data.html


def test_futures_block_still_inserted_when_as_of_line_omitted() -> None:
    # Futures exist but carry no as-of, and nothing else is dated:
    # the line is omitted, yet the futures block must still be in
    # the report (right after the header), in text and HTML.
    data = build_daily_market_report(
        None,
        REPORT_DATE,
        org_id=None,
        settlements_payload=_settlements_payload(as_of=None),
        regional_payload={"groups": []},
        price_rows=_price_rows_without_captures(),
        research_rows=[],
        upcoming_events=[],
        compiled_report=_compiled_no_captures(),
        generated_at=TORONTO_EVENING,
    )
    assert data.data_as_of is None
    assert "Data as of" not in data.text
    assert "Futures settlements" in data.text
    assert "ZCZ26" in data.text
    assert "Futures settlements" in data.html
    assert "ZCZ26" in data.html
    # Futures block comes before the bid sections, not appended last.
    assert data.text.index("Futures settlements") < data.text.index("Corn")
