"""Scoular tests (beyond-Farmbucks batch, 2026-11-29).

Scoular (The Scoular Company, Omaha NE) was the #1 ranked new
company in the beyond-Farmbucks research: 20 locations, clean
static HTML tables per location. One polite GET of
https://scoularview.com/cashbidssingle-1903 (Grainton, NE)
returned 200 with a standard 7-column ``.cbmod`` Bushel widget —
9 live rows: corn 5, soybeans 2, hard red winter wheat 2 — and the
generic ``bushel_source`` parser handled it with no changes, so
Scoular is now a verified ``BUSHEL_SITES`` entry with a
``fetch_scoular()`` wrapper, a ``scoular`` registry adapter and a
``[sources]`` toggle.

Two Scoular specifics, both pinned here:

* The widget publishes CBOT commodity codes (YC / YSB / HRWW),
  mapped in ``COMMODITY_MAP`` to Corn / Soybeans / Wheat — HRW.
* The location h2 reads "Grainton Cash Bids" and is mapped to
  "Grainton" via ``location_labels`` (same pattern as Rugby's
  "Rugby & York Bids").

The fixture is a trimmed recorded-live capture of the .cbmod
widget (values are the live prices at capture time, not invented
test data). No live fetching inside pytest. This entry covers the
1903 target (Grainton) only; the picker lists ~20 further
per-location IDs — future per-location entries.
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


def test_scoular_registry_entry_is_verified() -> None:
    site = bushel_source.get_bushel_site("scoular")
    assert site.company == "Scoular"
    assert site.url == "https://scoularview.com/cashbidssingle-1903"
    assert site.currency == "USD"
    assert site.default_location == "Grainton"
    assert site.location_labels == {"Grainton Cash Bids": "Grainton"}
    assert site.verified is True


def test_scoular_adapter_registered() -> None:
    adapter = get_adapter("scoular")
    assert adapter.module == "bushel_source"
    assert adapter.function == "fetch_scoular"
    assert adapter.mode == "direct_dict"


def test_scoular_cbot_codes_are_mapped() -> None:
    assert bushel_source.COMMODITY_MAP["yc"] == "Corn"
    assert bushel_source.COMMODITY_MAP["ysb"] == "Soybeans"
    assert bushel_source.COMMODITY_MAP["hrww"] == "Wheat — HRW"


def test_scoular_fixture_parses_all_sections() -> None:
    result = bushel_source.parse_bushel_html(
        _read("bushel_scoular_sample.html"),
        site=bushel_source.get_bushel_site("scoular"),
    )
    assert result["status"] == "ok"
    assert result["company"] == "Scoular"
    assert result["location"] == "Grainton"
    assert any(
        "Cash bids for Friday, November 27, 2026" in note
        for note in result["notes"]
    )
    rows = result["rows"]
    assert len(rows) == 9
    by_key = {(r["commodity"], r["delivery_month"]): r for r in rows}

    corn = by_key[("Corn", "Oct/Nov 2026")]
    assert corn["cash_price"] == 4.52
    assert corn["basis"] == 0.05
    assert corn["futures_price"] == 4.4675
    assert corn["futures_month"] == "Dec 26 Corn"
    assert corn["change"] == 0.07
    assert corn["last_trade"] == "11/27/26"
    assert corn["location"] == "Grainton"
    assert corn["currency"] == "USD"
    assert corn["unit"] == "$/bu"
    assert corn["cash_price_mt"] is None
    assert corn["note"] == ""

    hrww = by_key[("Wheat — HRW", "Instore HRWW")]
    assert hrww["cash_price"] == 5.33
    assert hrww["basis"] == -0.75
    assert hrww["futures_price"] == 6.08
    assert hrww["futures_month"] == "Dec 26 KCBT Red Wheat"

    soy = by_key[("Soybeans", "Instore YSB")]
    assert soy["cash_price"] == 11.76
    assert soy["basis"] == -0.9
    assert soy["futures_price"] == 12.6625
    assert soy["location"] == "Grainton"


def test_scoular_page_without_widget_is_unsupported() -> None:
    result = bushel_source.parse_bushel_html(
        "<html><body><p>No bids here.</p></body></html>",
        site=bushel_source.get_bushel_site("scoular"),
    )
    assert result["status"] == "unsupported"
    assert result["rows"] == []


def test_fetch_scoular_uses_registered_site() -> None:
    with patch.object(
        bushel_source,
        "fetch_bushel_html",
        return_value=_read("bushel_scoular_sample.html"),
    ) as fetch:
        result = bushel_source.fetch_scoular()
    fetch.assert_called_once_with("https://scoularview.com/cashbidssingle-1903")
    assert result["status"] == "ok"
    assert len(result["rows"]) == 9
