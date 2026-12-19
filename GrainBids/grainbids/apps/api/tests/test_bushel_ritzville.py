"""Ritzville Warehouse tests (beyond-Farmbucks batch, 2026-11-29).

Ritzville Warehouse Co. (eastern WA, 29 facilities) was the #7
ranked new company in the beyond-Farmbucks research — the best
PNW wheat coverage in the batch. One polite GET of
https://ritzwhse.com/cashbidssingle-1490 returned 200 with a
standard wrapped 7-column ``.cbmod`` Bushel widget — 16 live
rows — and the generic ``bushel_source``
parser handled it with no changes, so Ritzville is now a
verified ``BUSHEL_SITES`` entry with a ``fetch_ritzville()``
wrapper, a ``ritzville`` registry adapter and a ``[sources]``
toggle.

Two Ritzville specifics, pinned here:

* Wheat class codes: ``20-HRW`` maps to Wheat — HRW (futures
  month "Dec 26 KCBT Red Wheat" confirms hard red winter) and
  ``30-DNS`` maps to Wheat — DNS (futures month "Dec 26 MIAX
  Spring Wheat" confirms dark northern spring — a distinct PNW
  class, kept as its own label rather than folded into HRS).
* The soft-white / white-club codes pass through as published:
  ``10-SWH (Max Pro 10.5)`` and ``12-WHC (Max Pro 12.0)`` —
  the protein qualifier is part of the product spec and WHC has
  no canonical repo label, so no guessing (same rule as the
  registry-hygiene pass that left ambiguous wheat labels
  unpinned).

The fixture is a trimmed recorded-live capture of the .cbmod
widget (values are the live prices at capture time, not invented
test data). No live fetching inside pytest. This entry covers
the 1490 target (Batum) only; the homepage location picker
lists 32 further per-location IDs — future per-location
entries, same as the Scoular precedent.

The widget header is dated Wednesday, November 25, 2026,
08:57 AM; the values cross-check against AGSIST's Nov 28
confirmation (HRW $5.68, DNS $6.26), so the bids are current
even though the header date is two days old.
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


def test_ritzville_registry_entry_is_verified() -> None:
    site = bushel_source.get_bushel_site("ritzville")
    assert site.company == "Ritzville Warehouse"
    assert site.url == "https://ritzwhse.com/cashbidssingle-1490"
    assert site.currency == "USD"
    assert site.default_location == "Batum"
    assert site.verified is True


def test_ritzville_adapter_registered() -> None:
    adapter = get_adapter("ritzville")
    assert adapter.module == "bushel_source"
    assert adapter.function == "fetch_ritzville"
    assert adapter.mode == "playwright"  # cbmod JS-filled since 2026-12-18


def test_ritzville_class_codes_are_mapped() -> None:
    assert bushel_source.COMMODITY_MAP["20-hrw"] == "Wheat — HRW"
    assert bushel_source.COMMODITY_MAP["30-dns"] == "Wheat — DNS"
    assert bushel_source.COMMODITY_MAP["dns"] == "Wheat — DNS"


def test_ritzville_fixture_parses_all_sections() -> None:
    result = bushel_source.parse_bushel_html(
        _read("bushel_ritzville_sample.html"),
        site=bushel_source.get_bushel_site("ritzville"),
    )
    assert result["status"] == "ok"
    assert result["company"] == "Ritzville Warehouse"
    assert result["location"] == "Batum"
    assert any(
        "Cash bids as of Wednesday, November 25, 2026" in note
        for note in result["notes"]
    )
    rows = result["rows"]
    assert len(rows) == 16
    from collections import Counter

    assert Counter(r["commodity"] for r in rows) == {
        "10-SWH (Max Pro 10.5)": 4,
        "12-WHC (Max Pro 12.0)": 4,
        "Wheat — HRW": 4,
        "Wheat — DNS": 4,
    }
    by_key = {(r["commodity"], r["delivery_month"]): r for r in rows}

    hrw = by_key[("Wheat — HRW", "NOV")]
    assert hrw["cash_price"] == 5.68
    assert hrw["basis"] == -0.4
    assert hrw["futures_price"] == 6.08
    assert hrw["futures_month"] == "Dec 26 KCBT Red Wheat"
    assert hrw["change"] == 0.04
    assert hrw["last_trade"] == "11/27/26"  # the 1490 page's widget is 7-col
    assert hrw["location"] == "Batum"
    assert hrw["currency"] == "USD"
    assert hrw["unit"] == "$/bu"
    assert hrw["cash_price_mt"] is None
    assert hrw["note"] == ""

    dns = by_key[("Wheat — DNS", "NOV")]
    assert dns["cash_price"] == 6.26
    assert dns["basis"] == -0.2
    assert dns["futures_price"] == 6.4575
    assert dns["futures_month"] == "Dec 26 MIAX Spring Wheat"

    swh = by_key[("10-SWH (Max Pro 10.5)", "NOV")]
    assert swh["cash_price"] == 5.35
    assert swh["basis"] == -0.32
    assert swh["futures_price"] == 5.665
    assert swh["futures_month"] == "Dec 26 Wheat"

    # cash = futures + basis holds on every row (1.1c tolerance).
    for row in rows:
        assert (
            abs(row["cash_price"] - (row["futures_price"] + row["basis"]))
            <= 0.011
        )


def test_ritzville_page_without_widget_is_unsupported() -> None:
    result = bushel_source.parse_bushel_html(
        "<html><body><p>No bids here.</p></body></html>",
        site=bushel_source.get_bushel_site("ritzville"),
    )
    assert result["status"] == "unsupported"
    assert result["rows"] == []


def test_fetch_ritzville_uses_registered_site() -> None:
    with patch.object(
        bushel_source,
        "fetch_bushel_html",
        return_value=_read("bushel_ritzville_sample.html"),
    ) as fetch:
        result = bushel_source.fetch_ritzville()
    fetch.assert_called_once_with("https://ritzwhse.com/cashbidssingle-1490")
    assert result["status"] == "ok"
    assert len(result["rows"]) == 16
