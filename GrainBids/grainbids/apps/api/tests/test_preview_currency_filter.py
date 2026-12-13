"""Preview currency filter (homepage regional best bids, 2026-12-12).

CAD cash/bu is numerically higher than USD, so an unfiltered
cash_bu_desc top-250 is all Canadian rows and US regions never
surface on the homepage. The preview endpoint therefore accepts
``currency=CAD|USD`` and ranks within that stored currency only;
unknown-currency rows are excluded, never assumed.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.dialects import postgresql  # noqa: E402

import app.api.routes.normalized_prices as np_route  # noqa: E402


def _compiled(filters) -> str:
    return " ".join(
        str(f.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
        for f in filters
    )


def _filters(currency):
    return np_route._build_filters(
        commodity=None,
        location=None,
        source_name=None,
        region=None,
        captured_date=None,
        currency=currency,
    )


def test_currency_filter_matches_stored_currency_case_insensitively():
    sql = _compiled(_filters("usd"))
    assert "currency" in sql
    assert "'USD'" in sql


def test_no_currency_filter_by_default():
    assert _filters(None) == []
    assert _filters("") == []
    assert _filters("  ") == []
