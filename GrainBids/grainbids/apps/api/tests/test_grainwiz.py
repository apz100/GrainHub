"""GrainWiz Quebec average-price tests (Quebec + Prairies batch, 2026-11-29).

GrainWiz (grainwiz.com) publishes a daily "Valeur moyenne au
Québec ($CAD / Tonne métrique)" — the average cash-equivalent
price for corn, soybeans and feed wheat, immediate delivery.
The homepage table is JS-loaded from Grainwiz's own API host,
plus.grainwiz.com/api/MarketPrice/Local/LastPriceWithVariationsAll.
One polite GET returned 200 with no auth on 2026-11-29: 3 items
dated 2026-11-27 (Maïs 253.02, Soya 607.41, Blé fourrager 293.64
$CAD/t). ``plus.grainwiz.com`` is Grainwiz's own subdomain —
its own API host, the same own-domain rule as the Arthur
Companies' WordPress AJAX endpoint. No Barchart/DTN host fetched.

The fixture is the recorded-live API response (982 bytes).
Values are the live prices at capture time, not invented test
data. No live fetching inside pytest.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import grainwiz_source  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _read_json(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_grainwiz_adapter_registered() -> None:
    adapter = get_adapter("grainwiz")
    assert adapter.module == "grainwiz_source"
    assert adapter.function == "fetch_grainwiz"
    assert adapter.mode == "direct_dict"


def test_grainwiz_fixture_parses_three_averages() -> None:
    result = grainwiz_source.parse_grainwiz_json(_read_json("grainwiz_sample.json"))
    assert result["status"] == "ok"
    assert result["company"] == "GrainWiz"
    assert result["location"] == "Quebec (province average)"
    rows = result["rows"]
    assert len(rows) == 3
    by_commodity = {r["commodity"]: r for r in rows}
    assert by_commodity["Corn"]["cash_price_mt"] == 253.02
    assert by_commodity["Soybeans"]["cash_price_mt"] == 607.41
    assert by_commodity["Feed Wheat"]["cash_price_mt"] == 293.64
    for row in rows:
        # A province average: no basis, no futures, immediate delivery.
        assert row["price_kind"] == "regional_average"
        assert row["currency"] == "CAD"
        assert row["cash_price"] is None  # $/bu is inferred at ingest
        assert row["basis"] is None
        assert row["futures_price"] is None
        assert row["futures_month"] is None
        assert row["delivery_label"] == "Immediate delivery"
        assert "2026-11-27" in row["note"]
    assert any("2026-11-27" in note for note in result["notes"])


def test_grainwiz_unknown_name_kept_as_published() -> None:
    data = [
        {"name": "Avoine", "lastPrice": "300.00", "miseAJourStr": "2026-11-27", "symbol": "ZO"},
        {"name": "Maïs", "lastPrice": "bad", "miseAJourStr": "2026-11-27"},
        {"lastPrice": "100.00"},
    ]
    result = grainwiz_source.parse_grainwiz_json(data)
    assert result["status"] == "ok"
    assert len(result["rows"]) == 1
    # Untranslated, not guessed — "Avoine" stays "Avoine".
    assert result["rows"][0]["commodity"] == "Avoine"
    assert result["rows"][0]["cash_price_mt"] == 300.00
    assert any("skipped 2" in note for note in result["notes"])


def test_grainwiz_non_list_payload_is_unsupported() -> None:
    assert grainwiz_source.parse_grainwiz_json({"name": "Maïs"})["status"] == "unsupported"
    assert grainwiz_source.parse_grainwiz_json([])["status"] == "empty"


def test_grainwiz_fetch_calls_own_api() -> None:
    with patch.object(
        grainwiz_source, "fetch_grainwiz_json", return_value=_read_json("grainwiz_sample.json")
    ) as fetch:
        result = grainwiz_source.fetch_grainwiz()
    fetch.assert_called_once_with()
    assert result["status"] == "ok"
    assert len(result["rows"]) == 3
