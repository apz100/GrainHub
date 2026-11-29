"""Johnston's Grain daily trade prints tests (Quebec + Prairies batch, 2026-11-29).

Johnston's Grain (Calgary AB / Welwyn SK) publishes a dated
"Johnston's Daily" edition each business day, and each edition
carries a "Trades Update" table: the grain trades done through
its offices. One polite GET of the index plus one of the latest
edition returned 200 on 2026-11-29: the Nov 27 edition, 6 trades
(Yellow Peas 10.00, Canary Seed 0.20/lb, Feed Barley 5.00, Feed
Rye 5.30, Corn 6.00 x2), CAD, all server-rendered on the
company's own domain — no Barchart/DTN host fetched.

The fixture is the trimmed recorded-live capture of the Nov 27
edition (the 3 tables + headings). Values are the live prices at
capture time, not invented test data. No live fetching inside
pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import johnstons_source  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
EDITION_URL = "https://johnstonsgrain.com/johnstons-daily/november-27th-2026/"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_johnstons_adapter_registered() -> None:
    adapter = get_adapter("johnstons")
    assert adapter.module == "johnstons_source"
    assert adapter.function == "fetch_johnstons"
    assert adapter.mode == "direct_dict"


def test_johnstons_fixture_parses_six_trades() -> None:
    result = johnstons_source.parse_johnstons_html(_read("johnstons_sample.html"), edition_url=EDITION_URL)
    assert result["status"] == "ok"
    assert result["company"] == "Johnston's Grain"
    assert result["location"] == "Regina, SK"
    rows = result["rows"]
    assert len(rows) == 6
    by_commodity = {}
    for row in rows:
        by_commodity.setdefault(row["commodity"], []).append(row)
    assert sorted(by_commodity) == ["Canary Seed", "Corn", "Feed Barley", "Feed Rye", "Yellow Peas"]
    # Every row is a trade, in CAD, with no basis and no futures.
    for row in rows:
        assert row["price_kind"] == "trade"
        assert row["currency"] == "CAD"
        assert row["basis"] is None
        assert row["futures_price"] is None
        assert row["futures_month"] is None
        assert row["cash_price"] is not None


def test_johnstons_trade_values_and_windows() -> None:
    result = johnstons_source.parse_johnstons_html(_read("johnstons_sample.html"), edition_url=EDITION_URL)
    rows = {(r["commodity"], r["location"]): r for r in result["rows"]}
    peas = rows[("Yellow Peas", "Regina, SK")]
    assert peas["cash_price"] == 10.00
    assert peas["delivery_start"] == "2027-01-04"
    assert peas["delivery_end"] == "2027-03-31"
    assert "No. 2 Canada" in peas["note"]
    # Canary Seed quotes $/lb: $0.20/lb at the standard 50 lb/bu.
    canary = rows[("Canary Seed", "Kipling, SK")]
    assert canary["cash_price"] == 10.00
    assert "50 lb/bu" in canary["note"]
    rye = rows[("Feed Rye", "Mankota, SK")]
    assert rye["cash_price"] == 5.30
    assert rye["delivery_start"] == "2026-12-01"
    assert rye["delivery_end"] == "2026-12-31"
    # The two Corn trades share town, price and window — they
    # collapse to one stored row at ingest (same composite key).
    corn = [r for r in result["rows"] if r["commodity"] == "Corn"]
    assert len(corn) == 2
    assert {r["cash_price"] for r in corn} == {6.00}
    assert {r["location"] for r in corn} == {"Glen Ewen, SK"}


def test_johnstons_latest_edition_picks_max_date() -> None:
    index_html = (
        "<html><body>"
        '<a href="https://johnstonsgrain.com/johnstons-daily/november-25th-2026/">Nov 25</a>'
        '<a href="/johnstons-daily/november-27th-2026/">Nov 27</a>'
        '<a href="https://johnstonsgrain.com/johnstons-daily/november-26th-2026/">Nov 26</a>'
        "</body></html>"
    )
    assert johnstons_source._latest_edition_url(index_html) == EDITION_URL
    assert johnstons_source._latest_edition_url("<html><body>no editions</body></html>") is None


def test_johnstons_no_trades_table_is_unsupported() -> None:
    result = johnstons_source.parse_johnstons_html("<html><body><p>no tables here</p></body></html>")
    assert result["status"] == "unsupported"
    assert result["rows"] == []


def test_johnstons_ship_window_parsing() -> None:
    assert johnstons_source._parse_ship_window("01/04/27 – 03/31/27") == ("2027-01-04", "2027-03-31")
    assert johnstons_source._parse_ship_window("12/01/26 - 12/31/26") == ("2026-12-01", "2026-12-31")
    assert johnstons_source._parse_ship_window("no dates here") == (None, None)
    assert johnstons_source._parse_ship_window("") == (None, None)


def test_johnstons_unknown_lb_commodity_is_skipped_not_guessed() -> None:
    # A $/lb price for a commodity with no bushel weight on file
    # must not be converted on a guess.
    price, price_mt, _note = johnstons_source._parse_price("CAD $0.30/lb FOB Farm", "Mystery Seed")
    assert price is None
    assert price_mt is None


def test_johnstons_fetch_uses_index_then_latest_edition() -> None:
    index_html = (
        "<html><body>"
        '<a href="https://johnstonsgrain.com/johnstons-daily/november-27th-2026/">Nov 27</a>'
        "</body></html>"
    )
    calls: list[str] = []

    def fake_get(url: str, timeout: int = 30) -> str:
        calls.append(url)
        return index_html if "johnstons-daily/" in url and "november" not in url else _read("johnstons_sample.html")

    with patch.object(johnstons_source, "fetch_johnstons_html", side_effect=fake_get):
        result = johnstons_source.fetch_johnstons()
    assert calls[0] == johnstons_source.INDEX_URL
    assert calls[1] == EDITION_URL
    assert result["status"] == "ok"
    assert len(result["rows"]) == 6
