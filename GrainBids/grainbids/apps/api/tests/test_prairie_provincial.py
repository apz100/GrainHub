"""Prairie provincial weekly tables (SK / AB / MB, 2026-12-17).

Fixtures are recorded-live captures: Saskatchewan dashboard
payloads (week of Dec 16, 2026, trimmed to the last two weeks),
Alberta Weekly Crop Market Review layout text (Dec 11, 2026
issue) and Manitoba Grain and Oilseed Prices layout text
(Dec 11, 2026 issue). Values are the published prices at
capture time. No live fetching inside pytest.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import prairie_provincial_source as src  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_adapters_registered() -> None:
    for key, function in [
        ("saskatchewan_weekly", "fetch_saskatchewan_weekly"),
        ("alberta_weekly", "fetch_alberta_weekly"),
        ("manitoba_weekly", "fetch_manitoba_weekly"),
    ]:
        adapter = get_adapter(key)
        assert adapter.module == "prairie_provincial_source"
        assert adapter.function == function
        assert adapter.mode == "direct_dict"


def _sask_rows():
    payloads = json.loads((FIXTURES / "saskatchewan_dashboard_sample.json").read_text())
    rows = []
    for slug, export in payloads.items():
        rows.extend(src.parse_saskatchewan_payload({"data": export}, slug))
    return rows


def test_saskatchewan_fixture_22_series() -> None:
    rows = _sask_rows()
    assert len(rows) == 22
    by_commodity = {r["commodity"]: r for r in rows}
    assert by_commodity["Canola"]["cash_price_mt"] == 692.36
    assert by_commodity["Wheat — CWRS"]["cash_price_mt"] == 301.77
    assert by_commodity["Durum"]["cash_price_mt"] == 292.91
    # $/bu peas keep the bushel price; $/t is inferred at ingest.
    assert by_commodity["Yellow Peas"]["cash_price"] == 10.03
    assert by_commodity["Yellow Peas"]["cash_price_mt"] is None
    # $/cwt lentils convert at 22.0462 cwt/t, published kept in note.
    lentils = by_commodity["Lentils — Small Red"]
    assert lentils["cash_price_mt"] == round(20.6 * 22.0462, 2)
    assert "$20.60/cwt" in lentils["note"]
    for row in rows:
        assert row["price_kind"] == "regional_average"
        assert row["location"] == "Saskatchewan (province average)"
        assert row["basis"] is None and row["futures_month"] is None
        assert "2026-12-16" in row["note"]


def test_alberta_fixture_elevator_and_special() -> None:
    result = src.parse_alberta_text((FIXTURES / "alberta_weekly_sample.txt").read_text())
    assert result["status"] == "ok"
    rows = result["rows"]
    assert len(rows) == 18  # 8 elevator bids + 10 special crop bids
    by_commodity = {r["commodity"]: r for r in rows}
    assert by_commodity["Canola"]["cash_price_mt"] == 725.04
    assert by_commodity["Canola"]["change"] == round(725.04 - 732.30, 2)
    assert by_commodity["Durum"]["location"] == "South Alberta (regional elevator bids)"
    assert by_commodity["Yellow Peas"]["cash_price_mt"] == 381.03
    assert by_commodity["Lentils — Laird"]["cash_price_mt"] == 661.38
    assert by_commodity["Mustard — Oriental"]["cash_price_mt"] == 829.48
    # Futures / U.S. cash / feed-grain ranges never leak in.
    assert all(r["price_kind"] == "regional_average" for r in rows)
    assert not any("DNS" in r["commodity"] for r in rows)


def test_manitoba_fixture_open_market_only() -> None:
    result = src.parse_manitoba_text((FIXTURES / "manitoba_weekly_sample.txt").read_text())
    assert result["status"] == "ok"
    rows = result["rows"]
    assert len(rows) == 11
    by_commodity = {r["commodity"]: r for r in rows}
    assert by_commodity["Canola"]["cash_price"] == 16.58
    assert by_commodity["Canola"]["cash_price_mt"] == 731.05
    assert by_commodity["Soybeans"]["cash_price_mt"] == 564.76
    assert by_commodity["Wheat — CWRS"]["change"] == -7.72
    # Canola meal and the futures tables are not cash rows.
    assert "Canola Meal" not in by_commodity
    assert any("canola meal skipped" in note for note in result["notes"])
    assert all(r["location"] == src.MANITOBA_LOCATION for r in rows)
