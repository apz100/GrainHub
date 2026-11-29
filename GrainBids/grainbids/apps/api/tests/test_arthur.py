"""The Arthur Companies tests (beyond-Farmbucks batch, 2026-11-29).

Arthur (ND) was the #3 ranked new company in the beyond-Farmbucks
research. One polite GET of the grain page returns an empty
``bushel-bids-container`` shell; the bids come from the company's
OWN WordPress AJAX endpoint
(``admin-ajax.php?action=bushel_get_bids&location=<town>``),
which returns JSON with the board HTML. Verified live 2026-11-29:
200, 6 locations in the select (Anamoose, Arthur, Ayr, Beach,
Harvey Elevator, Pillsbury), 107 rows across all six (Arthur
itself: 24 — Corn 9, Soybeans 8, Wheat — HRS 6, Sunflowers —
High Oleic 1), USD. No Bushel/Barchart/DTN host is fetched.

The fixture is the recorded-live AJAX JSON response for Arthur
(values are the live prices at capture time, not invented test
data). No live fetching inside pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import arthur_source  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _synthetic_board(location: str, *, change_class: str = "pos") -> str:
    """A minimal one-commodity board for ``location`` (test-only)."""
    return (
        f'<div class="bushel-bids-wrapper" data-location="{location}">'
        '<div class="bushel-bids-header">'
        '<select id="bushel-location-select">'
        '<option value="Arthur">Arthur</option>'
        f'<option value="{location}">{location}</option>'
        "</select></div>"
        '<div class="bushel-bids-board"><div class="bushel-bids-group">'
        '<div class="bushel-bids-title">Corn</div>'
        '<table class="bushel-bids-table"><thead><tr>'
        "<th>Delivery</th><th>Bid</th><th>Basis</th><th>Futures</th>"
        "<th>Change</th><th>Month</th></tr></thead><tbody><tr>"
        "<td>November 2026</td><td>3.90</td><td>-0.70</td><td>4.6300</td>"
        f'<td class="{change_class}">0.0650</td><td>MAR27</td>'
        "</tr></tbody></table></div></div></div>"
    )


def _synthetic_json(location: str, **kwargs: str) -> str:
    import json

    return json.dumps(
        {"success": True, "data": {"html": _synthetic_board(location, **kwargs)}}
    )


def test_arthur_adapter_registered() -> None:
    adapter = get_adapter("arthur")
    assert adapter.module == "arthur_source"
    assert adapter.function == "fetch_arthur"
    assert adapter.mode == "direct_dict"


def test_arthur_fixture_parses_arthur_board() -> None:
    result = arthur_source.parse_arthur_json(_read("arthur_sample.json"))
    assert result["status"] == "ok"
    assert result["company"] == "The Arthur Companies"
    assert result["location"] == "Arthur"
    assert result["locations"] == [
        "Anamoose",
        "Arthur",
        "Ayr",
        "Beach",
        "Harvey Elevator",
        "Pillsbury",
    ]
    rows = result["rows"]
    assert len(rows) == 24
    from collections import Counter

    assert Counter(r["commodity"] for r in rows) == {
        "Corn": 9,
        "Soybeans": 8,
        "Wheat — HRS": 6,
        "Sunflowers — High Oleic": 1,
    }

    corn = next(
        r
        for r in rows
        if r["commodity"] == "Corn" and r["delivery_month"] == "November 2026"
    )
    assert corn["cash_price"] == 3.88
    assert corn["basis"] == -0.75
    assert corn["futures_price"] == 4.63
    assert corn["futures_month"] == "MAR27"
    assert corn["change"] == 0.065
    assert corn["location"] == "Arthur"
    assert corn["currency"] == "USD"
    assert corn["unit"] == "$/bu"
    assert corn["cash_price_mt"] is None
    assert corn["note"] == ""

    # The sunflower row is quoted per hundredweight, not per bushel.
    sunflower = next(r for r in rows if "Sunflowers" in r["commodity"])
    assert sunflower["cash_price"] == 24.0
    assert sunflower["unit"] == "$/cwt"
    assert "per hundredweight" in sunflower["note"]

    # cash = futures + basis holds on every complete row (1.1c tolerance).
    for row in rows:
        if row["commodity"].startswith("Sunflowers"):
            continue
        assert None not in (
            row["cash_price"],
            row["futures_price"],
            row["basis"],
        )
        assert (
            abs(row["cash_price"] - (row["futures_price"] + row["basis"]))
            <= 0.011
        )


def test_arthur_change_neg_class_flips_unsigned_number() -> None:
    result = arthur_source.parse_arthur_json(
        _synthetic_json("Ayr", change_class="neg")
    )
    assert result["status"] == "ok"
    assert len(result["rows"]) == 1
    assert result["rows"][0]["change"] == -0.065


def test_arthur_bad_payload_is_unsupported() -> None:
    assert (
        arthur_source.parse_arthur_json("not json")["status"] == "unsupported"
    )
    assert (
        arthur_source.parse_arthur_json('{"success": false, "data": {}}')[
            "status"
        ]
        == "unsupported"
    )


def test_fetch_arthur_fetches_every_board_location() -> None:
    fixture = _read("arthur_sample.json")

    def _fetch(location: str) -> str:
        if location == "Arthur":
            return fixture
        return _synthetic_json(location)

    with patch.object(
        arthur_source, "fetch_arthur_location_json", side_effect=_fetch
    ) as fetch:
        result = arthur_source.fetch_arthur()
    assert fetch.call_count == 6
    assert result["status"] == "ok"
    # 24 live Arthur rows + 1 synthetic row per other location.
    assert len(result["rows"]) == 29
    assert {r["location"] for r in result["rows"]} == {
        "Anamoose",
        "Arthur",
        "Ayr",
        "Beach",
        "Harvey Elevator",
        "Pillsbury",
    }
