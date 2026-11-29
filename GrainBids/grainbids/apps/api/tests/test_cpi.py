"""Cooperative Producers, Inc. (CPI Coop) tests (beyond-Farmbucks batch, 2026-11-29).

CPI (Nebraska, 25 facilities, ~120M bu) was the #2 ranked new
company in the beyond-Farmbucks research. One polite GET of
https://cpicoop.com/grain/bids-futures?board=futures returned
200 with 27 server-rendered location tables (class
``bids__table``) on the company's own domain — 147 live rows:
Soybeans 60, Corn 49, Wheat — HRW 28, Milo/Sorghum 10 — parsed
by the new ``cpi_source.py``. The footer credits Barchart for
market data, but the bid values are served in the page HTML from
cpicoop.com itself (no iframe, no barchart.com script or data
endpoint), so the adapter rule is satisfied. Two locations are
third-party buyer boards listed on CPI's page (AGP David City,
AGP Hastings); their rows are recorded exactly as published.

The fixture is a trimmed recorded-live capture of the 27 bid
tables (the 5 futures__table futures-quote tables are dropped).
Values are the live prices at capture time, not invented test
data. No live fetching inside pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import cpi_source  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_cpi_adapter_registered() -> None:
    adapter = get_adapter("cpi")
    assert adapter.module == "cpi_source"
    assert adapter.function == "fetch_cpi"
    assert adapter.mode == "direct_dict"


def test_cpi_fixture_parses_all_locations() -> None:
    result = cpi_source.parse_cpi_html(_read("cpi_sample.html"))
    assert result["status"] == "ok"
    assert result["company"] == "Cooperative Producers, Inc."
    assert result["location"] == "AGP David City"
    assert result["notes"] == ["27 location table(s) on the board"]
    rows = result["rows"]
    assert len(rows) == 147
    locations = {r["location"] for r in rows}
    assert len(locations) == 27
    assert "Hastings" in locations
    assert "AGP Hastings" in locations
    from collections import Counter

    assert Counter(r["commodity"] for r in rows) == {
        "Soybeans": 60,
        "Corn": 49,
        "Wheat — HRW": 28,
        "Milo/Sorghum": 10,
    }


def test_cpi_fixture_row_values_and_unit_conversions() -> None:
    result = cpi_source.parse_cpi_html(_read("cpi_sample.html"))
    rows = result["rows"]
    by_key = {(r["location"], r["commodity"], r["delivery_month"]): r for r in rows}

    # Hastings Corn Nov 2026: cash $4.28, basis -19c, futures 446-6.
    hastings_corn = by_key[("Hastings", "Corn", "Nov 2026")]
    assert hastings_corn["cash_price"] == 4.28
    assert hastings_corn["basis"] == -0.19
    assert hastings_corn["futures_price"] == 4.4675
    assert hastings_corn["futures_month"] == "Dec 2026"
    assert hastings_corn["change"] == 0.07
    assert hastings_corn["currency"] == "USD"
    assert hastings_corn["unit"] == "$/bu"
    assert hastings_corn["cash_price_mt"] is None
    assert hastings_corn["note"] == ""

    # AGP David City Soybeans Nov 2026: the first row on the board.
    agp_soy = by_key[("AGP David City", "Soybeans", "Nov 2026")]
    assert agp_soy["cash_price"] == 12.41
    assert agp_soy["basis"] == -0.25
    assert agp_soy["futures_price"] == 12.6625
    assert agp_soy["futures_month"] == "Jan 2027"

    # Wheat label keeps its full published form, mapped to HRW.
    wheat = by_key[("Hastings", "Wheat — HRW", "Nov 2026")]
    assert wheat["cash_price"] == 5.51
    assert wheat["basis"] == -0.57

    # Milo/Sorghum is kept as published (both synonyms at once).
    milo = [r for r in rows if r["commodity"] == "Milo/Sorghum"]
    assert len(milo) == 10
    assert milo[0]["cash_price"] is not None

    # cash = futures + basis holds on every complete row (1.1c tolerance).
    for row in rows:
        if None not in (
            row["cash_price"],
            row["futures_price"],
            row["basis"],
        ):
            assert (
                abs(row["cash_price"] - (row["futures_price"] + row["basis"]))
                <= 0.011
            )


def test_cpi_change_down_branch_is_synthetic() -> None:
    # Every change in the live snapshot was "up", so the down
    # branch is inferred — covered here with a synthetic row.
    html = (
        "<html><body><h2>Testville</h2>"
        "<table class='bids__table'><tr><th>Commodity</th><th>Delivery</th>"
        "<th>Basis month</th><th>Basis</th><th>Futures</th><th>Change</th>"
        "<th>Cash price</th></tr>"
        "<tr><td>Corn (#2 Yellow)</td><td>Nov 2026</td><td>Dec 2026</td>"
        "<td>-20</td><td>446-6</td><td>▼ down 7-0</td><td>$4.27</td></tr>"
        "<tr><td>Corn (#2 Yellow)</td><td>Dec 2026</td><td>Dec 2026</td>"
        "<td>-20</td><td>446-6</td><td>unchanged</td><td>$4.27</td></tr>"
        "</table></body></html>"
    )
    result = cpi_source.parse_cpi_html(html)
    assert result["status"] == "ok"
    assert len(result["rows"]) == 2
    assert result["rows"][0]["change"] == -0.07
    assert result["rows"][1]["change"] == 0.0


def test_cpi_page_without_tables_is_unsupported() -> None:
    result = cpi_source.parse_cpi_html(
        "<html><body><p>No bids here.</p></body></html>"
    )
    assert result["status"] == "unsupported"
    assert result["rows"] == []


def test_fetch_cpi_uses_board_url() -> None:
    with patch.object(
        cpi_source,
        "fetch_cpi_html",
        return_value=_read("cpi_sample.html"),
    ) as fetch:
        result = cpi_source.fetch_cpi()
    fetch.assert_called_once_with()
    assert result["status"] == "ok"
    assert len(result["rows"]) == 147
