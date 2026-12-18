"""Canada boards repair 2026-12-17: LAC Bushel, Hensall AgHost, CFS render.

Fixtures are synthetic shapes matching the live pages verified
2026-12-17 — no live fetching inside pytest.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import lac_source, us_dtn_source  # noqa: E402
from app.platform.market_data.sources.aghost_source import parse_aghost_html  # noqa: E402
from app.services.source_registry import ADAPTERS  # noqa: E402

CONFIG = (
    Path(__file__).resolve().parents[1]
    / "app" / "platform" / "market_data" / "sources" / "config.toml"
)


def test_registry_modes_and_toggles() -> None:
    assert ADAPTERS["lac"].mode == "direct_dict"
    assert ADAPTERS["hensall"].mode == "playwright"
    assert ADAPTERS["hensall"].default_timeout_seconds == 180
    assert ADAPTERS["cfs"].mode == "playwright"
    assert ADAPTERS["cfs"].default_timeout_seconds == 180
    sources = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["sources"]
    assert sources["lac"] is True
    assert sources["hensall"] is True
    assert sources["cfs"] is True


def test_lac_discovery_from_page_js() -> None:
    html = """
    <input id="x_CashBidsLocationIDHf" value="3707" />
    <script>var locs = [["3707", "Charwen"], ["9999", "Invented"],
    ["123", "Unrelated"]];</script>
    """
    found = lac_source.discover_locations(html)
    assert found["3707"] == "Charwen"
    assert "9999" not in found
    assert "123" not in found
    # Verified locations are never silently dropped.
    assert set(lac_source.FALLBACK_LOCATIONS) <= set(found)


def test_lac_discovery_fallback_when_shape_changes() -> None:
    assert lac_source.discover_locations("<html></html>") == lac_source.FALLBACK_LOCATIONS
    assert len(lac_source.FALLBACK_LOCATIONS) == 16


def test_lac_fetch_aggregates_and_dedupes(monkeypatch) -> None:
    bushel_page = """
    <div class="cbmod">
    <div class="cashBidLocation"><h2 class="fcControls">Charwen</h2></div>
    <div class="cbCommodity"><h3 class="fcControls">Wheat, HRS</h3>
    <ul class="sevenColumnsBigFirst fcControlsSubHdr">
    <li class="c1"><h4>Delivery</h4></li><li class="c2"><h4>Bid</h4></li>
    <li class="c3"><h4>Basis</h4></li><li class="c4"><h4>Futures</h4></li>
    <li class="c5"><h4>Change</h4></li><li class="c6"><h4>Futures Month</h4></li>
    <li class="c7"><h4>Last Trade</h4></li></ul>
    <ul class="sevenColumnsBigFirst fcControls1">
    <li class="c1"><span class="cashBidsColumnOne">2026 Crop</span></li>
    <li class="c2">8.10</li><li class="c3">1.90</li><li class="c4">6.20</li>
    <li class="c5">0.01</li><li class="c6">Mar 27</li><li class="c7"></li></ul>
    </div></div>
    """
    monkeypatch.setattr(
        lac_source, "_get", lambda url, timeout=30: bushel_page
    )
    monkeypatch.setattr(
        lac_source, "discover_locations",
        lambda html: {"3707": "Charwen", "3709": "Hallview"},
    )
    result = lac_source.fetch_lac_all()
    assert result["status"] == "ok"
    assert result["company"] == "London Agricultural Commodities"
    assert {r["location"] for r in result["rows"]} == {"Charwen", "Hallview"}
    assert {r["commodity"] for r in result["rows"]} == {"Wheat — HRS"}
    assert {r["currency"] for r in result["rows"]} == {"CAD"}


HENSALL_AGHOST_HTML = """
<html><body>
<select name="Location">
<option value="1" selected>HC Locations</option>
<option value="6">Manitoba</option>
</select>
<div>#2 YELLOW CORN</div>
<table name="cashbids-data-table"><thead><tr>
<th>Delivery</th><th>Cash Price</th><th>Futures Month</th>
<th>Futures Price</th><th>Futures Change</th><th>Basis</th>
<th>Converted Price (Tonnes)</th></tr></thead>
<tbody><tr><td>2026 Crop</td><td>6.46</td><td>@C7H</td>
<td>439'6</td><td>2'0</td><td>2.06</td><td>254.16</td></tr></tbody></table>
<div>SOYBEANS</div>
<table name="cashbids-data-table"><thead><tr>
<th>Delivery</th><th>Cash Price</th><th>Futures Month</th>
<th>Futures Price</th><th>Futures Change</th><th>Basis</th>
<th>Converted Price (Tonnes)</th></tr></thead>
<tbody><tr><td>2026 Crop</td><td>17.64</td><td>@S7F</td>
<td>1242'6</td><td>0'6</td><td>5.22</td><td>650.12</td></tr></tbody></table>
<div>HARD RED SPRING WHEAT</div>
<table name="cashbids-data-table"><thead><tr>
<th>Delivery</th><th>Cash Price</th><th>Futures Month</th>
<th>Futures Price</th><th>Futures Change</th><th>Basis</th>
<th>Converted Price (Tonnes)</th></tr></thead>
<tbody><tr><td>2026 Crop</td><td>8.88</td><td>@MW7H</td>
<td>6.2050</td><td>0.0400</td><td>2.68</td><td>327.80</td></tr></tbody></table>
</body></html>
"""


def test_hensall_aghost_parse() -> None:
    df = parse_aghost_html(HENSALL_AGHOST_HTML, "1", "HC Locations")
    assert len(df) == 3
    assert set(df["Location"]) == {"HC Locations"}
    assert list(df["Name"]) == ["Corn", "Soybeans", "Wheat — HRS"]
    corn = df.iloc[0]
    assert float(corn["Bushel Cash Price"]) == 6.46
    assert float(corn["Basis"]) == 2.06
    assert float(corn["Futures Price"]) == 4.3975  # 439'6 = 439.75c
    assert float(corn["MT Cash Price"]) == 254.16  # published converted, not recomputed


CFS_HTML = """
<html><body>
<table class="dtn-quote"><tr><th>Symbol</th><th>Last</th><th>Change</th></tr>
<tr><td>@C7H</td><td>439'6</td><td>2'0</td></tr></table>
<table><tr><td><table><tr><td>CORN</td></tr></table>
<table><thead><tr><th>Del</th><th>Cash</th><th>Month</th><th>Basis</th>
<th>Chg</th><th>Cbot</th></tr></thead><tbody>
<tr><td>Dec26</td><td>3.9950</td><td>@C7H</td><td>-0.4000</td>
<td>1'6</td><td>439'4</td></tr>
<tr><td>Jan27</td><td>4.0150</td><td>@C7H</td><td>-0.3800</td>
<td>1'6</td><td>439'4</td></tr>
</tbody></table>
<table><tr><td>BEANS</td></tr></table>
<table><thead><tr><th>Del</th><th>Cash</th><th>Month</th><th>Basis</th>
<th>Chg</th><th>Cbot</th></tr></thead><tbody>
<tr><td>Dec26</td><td>11.5300</td><td>@S7H</td><td>-0.8500</td>
<td>3'2</td><td>1238'0</td></tr>
</tbody></table>
</td></tr></table>
</body></html>
"""


def test_cfs_parse_excludes_futures_table_and_keeps_town() -> None:
    df = us_dtn_source._parse_cfs_html(CFS_HTML, "Randolph")  # noqa: SLF001
    assert len(df) == 3
    assert set(df["Location"]) == {"Randolph"}
    assert list(df["Name"]) == ["Corn", "Corn", "Soybeans"]
    assert list(df["Delivery"]) == ["Dec26", "Jan27", "Dec26"]
    assert float(df.iloc[0]["Bushel Cash Price"]) == 3.995
    assert float(df.iloc[0]["Futures Price"]) == 4.395  # 439'4


def test_cfs_without_browser_returns_empty() -> None:
    assert us_dtn_source.fetch_cfs(None).empty
