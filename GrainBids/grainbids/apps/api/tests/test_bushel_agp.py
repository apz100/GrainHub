"""AGP iframe-target tests (Cycle 7).

The AGP cash-bids page (agp.com/grain/bids) embeds a Bushel widget via
``<iframe src="https://agp.o.bushelsites.com/cash-bids">``. One polite
GET of that iframe target (2026-11-19, GrainHub-Research/1.0) returned
200 with a standard 7-column ``.cbmod`` widget — a single location/row
(Chester, NE, Soybeans, Nov 2026) — and the generic
``bushel_source`` parser handled it with no changes, so AGP is now a
verified ``BUSHEL_SITES`` entry with a ``fetch_agp()`` wrapper.

The fixture below is synthetic: same widget shape as the live page,
invented prices. No live fetching inside pytest.

Cycle 33 (2026-11-19): the live iframe target no longer serves
Chester, NE — it now serves AGP Aberdeen, SD (8 rows: Soybeans 3 +
Soybean Meal 5). The registry ``default_location`` was updated to
Aberdeen; the Chester fixture is kept as a parse test of that
widget shape (its location comes from the fixture's own h2).
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import bushel_source  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_agp_registry_entry_is_verified() -> None:
    site = bushel_source.get_bushel_site("agp")
    assert site.company == "AGP"
    assert site.url == "https://agp.o.bushelsites.com/cash-bids"
    assert site.currency == "USD"
    assert site.default_location == "Aberdeen"
    assert "Aberdeen" in site.notes
    assert site.verified is True


def test_agp_fixture_parses_single_soybean_row() -> None:
    result = bushel_source.parse_bushel_html(
        _read("bushel_agp_sample.html"), site=bushel_source.get_bushel_site("agp")
    )
    assert result["status"] == "ok"
    assert result["company"] == "AGP"
    assert result["location"] == "Chester, NE"
    rows = result["rows"]
    assert len(rows) == 1
    row = rows[0]
    assert row["commodity"] == "Soybeans"
    assert row["delivery_month"] == "Nov 2026"
    assert row["cash_price"] == 10.50
    assert row["basis"] == -0.60
    assert row["futures_price"] == 11.10
    assert row["change"] == -0.02
    assert row["futures_month"] == "Jan 27 Soybeans"
    assert row["last_trade"] == "9:00 AM"
    assert row["currency"] == "USD"
    assert row["unit"] == "$/bu"
    assert row["cash_price_mt"] is None
    assert row["note"] == ""
    assert any("Cash bids as of" in n for n in result["notes"])


def test_fetch_agp_uses_verified_registry_entry() -> None:
    # Multi-location fetch: session GET, then one postback per dropdown
    # location. Fixture has no dropdown, so it falls back to parsing
    # the initial page.
    fixture = _read("bushel_agp_sample.html")
    response = MagicMock(text=fixture)
    response.raise_for_status.return_value = None
    session = MagicMock()
    session.get.return_value = response
    with patch.object(bushel_source.requests, "Session", return_value=session):
        result = bushel_source.fetch_agp()
    session.get.assert_called_once()
    assert session.get.call_args[0][0] == "https://agp.o.bushelsites.com/cash-bids"
    assert result["status"] == "ok"
    assert len(result["rows"]) == 1
    assert result["rows"][0]["location"] == "Chester, NE"
