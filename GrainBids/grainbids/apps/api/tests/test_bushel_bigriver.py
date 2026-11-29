"""Big River Resources tests (beyond-Farmbucks batch, 2026-11-29).

Big River Resources (Dyersville, IA) was the #4 ranked new
company in the beyond-Farmbucks research. One polite GET of
https://bigriverresources.com/cashbidssingle-2162 returned 200
with a standard 7-column ``.cbmod`` Bushel widget — 14 live
rows, all Corn — and the generic ``bushel_source`` parser
handled it after one small shape fix (below), so Big River is
now a verified ``BUSHEL_SITES`` entry with a ``fetch_bigriver()``
wrapper, a ``bigriver`` registry adapter and a ``[sources]``
toggle.

One Big River specific, pinned here:

* The widget publishes CBOT fractional quotes with a trailing
  ``s`` on the futures column (``446-6s`` = 446 6/8 cents);
  the change column has no suffix (``+7-0``). ``_FRAC_RE`` now
  accepts the optional suffix, and ``_money("446-6s")`` is
  446.75. Futures/change on this site are in CENTS (the
  parser's established "published numbers, NOT normalized"
  convention — see the ``bushel_source`` module docstring):
  cash = futures/100 + basis holds on all 14 rows.

The fixture is a trimmed recorded-live capture of the .cbmod
widget (values are the live prices at capture time, not invented
test data). No live fetching inside pytest. This entry covers
the 2162 target (Dyersville) only; the page lists further
per-location IDs (2121, 2163-2167) — future per-location
entries, same as the Scoular precedent.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import bushel_source  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_bigriver_registry_entry_is_verified() -> None:
    site = bushel_source.get_bushel_site("bigriver")
    assert site.company == "Big River Resources"
    assert site.url == "https://bigriverresources.com/cashbidssingle-2162"
    assert site.currency == "USD"
    assert site.default_location == "Dyersville"
    assert site.verified is True


def test_bigriver_adapter_registered() -> None:
    adapter = get_adapter("bigriver")
    assert adapter.module == "bushel_source"
    assert adapter.function == "fetch_bigriver"
    assert adapter.mode == "direct_dict"


def test_bigriver_fractional_s_suffix_is_parsed() -> None:
    # The "s" is a settled marker, not part of the number.
    assert bushel_source._money("446-6s") == 446.75
    assert bushel_source._money("463-0s") == 463.0
    assert bushel_source._money("433-2") == 433.25
    assert bushel_source._money("+7-0") == 7.0


def test_bigriver_fixture_parses_all_rows() -> None:
    result = bushel_source.parse_bushel_html(
        _read("bushel_bigriver_sample.html"),
        site=bushel_source.get_bushel_site("bigriver"),
    )
    assert result["status"] == "ok"
    assert result["company"] == "Big River Resources"
    assert result["location"] == "Dyersville"
    assert any(
        "Cash bids for Friday, November 27, 2026" in note
        for note in result["notes"]
    )
    rows = result["rows"]
    assert len(rows) == 14
    assert {r["commodity"] for r in rows} == {"Corn"}
    by_key = {(r["commodity"], r["delivery_month"]): r for r in rows}

    corn = by_key[("Corn", "Nov' 26")]
    assert corn["cash_price"] == 4.25
    assert corn["basis"] == -0.22
    # Futures/change are published in CENTS on this site.
    assert corn["futures_price"] == 446.75
    assert corn["futures_month"] == "Dec 26 Corn"
    assert corn["change"] == 7.0
    assert corn["last_trade"] == "11/27/26"
    assert corn["location"] == "Dyersville"
    assert corn["currency"] == "USD"
    assert corn["unit"] == "$/bu"
    assert corn["cash_price_mt"] is None
    assert corn["note"] == ""

    jan = by_key[("Corn", "Jan '27")]
    assert jan["cash_price"] == 4.32
    assert jan["basis"] == -0.31
    assert jan["futures_price"] == 463.0
    assert jan["futures_month"] == "Mar 27 Corn"
    assert jan["change"] == 6.5

    # cash = futures/100 + basis holds on every row (1.1c tolerance).
    for row in rows:
        assert (
            abs(row["cash_price"] - (row["futures_price"] / 100 + row["basis"]))
            <= 0.011
        )


def test_bigriver_page_without_widget_is_unsupported() -> None:
    result = bushel_source.parse_bushel_html(
        "<html><body><p>No bids here.</p></body></html>",
        site=bushel_source.get_bushel_site("bigriver"),
    )
    assert result["status"] == "unsupported"
    assert result["rows"] == []


def test_fetch_bigriver_uses_registered_site() -> None:
    with patch.object(
        bushel_source,
        "fetch_bushel_html",
        return_value=_read("bushel_bigriver_sample.html"),
    ) as fetch:
        result = bushel_source.fetch_bigriver()
    fetch.assert_called_once_with(
        "https://bigriverresources.com/cashbidssingle-2162"
    )
    assert result["status"] == "ok"
    assert len(result["rows"]) == 14
