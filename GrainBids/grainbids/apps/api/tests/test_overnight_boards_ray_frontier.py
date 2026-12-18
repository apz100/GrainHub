"""Overnight batch 2026-12-17: Ray Carroll, NEW Coop, New Vision,
Mercer Landmark, Cardinal Ethanol, Frontier Ag adapters."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import (  # noqa: E402
    marketplace_source,
    new_coop_source,
    us_agricharts_source,
    us_dtn_source,
)
from app.services.source_registry import ADAPTERS  # noqa: E402

KEYS = ["mercer_landmark", "new_vision", "frontier_ag",
        "ray_carroll", "cardinal_ethanol", "new_coop"]


def test_registry_keys_present():
    for key in KEYS:
        assert key in ADAPTERS, key
    assert ADAPTERS["mercer_landmark"].mode == "direct"
    for key in KEYS[1:]:
        assert ADAPTERS[key].mode == "playwright", key


def test_no_browser_returns_empty_honestly():
    assert marketplace_source.fetch_new_vision(None).empty
    assert us_dtn_source.fetch_frontier_ag(None).empty
    assert us_dtn_source.fetch_ray_carroll(None).empty
    assert us_dtn_source.fetch_cardinal_ethanol(None).empty
    assert new_coop_source.fetch_new_coop(None).empty


MERCER_HTML = """
<html><body>
<select><option value="">All Locations</option>
<option value="25681">Convoy</option>
<option value="25687">Payne</option></select>
<script src="https://www.agricharts.com/marketdata/jsquote.php?varname=quotes&symbols=ZCH27"></script>
<script>
writeBidRow('Corn',15,false,false,false,-1,'12/11/2026','12/31/2026','All','&nbsp;','Dec 26',56,'even','c=13604&l=25681&d=Z26',quotes['ZCH27'], 0-0, false, false,false,'AG_ONLY');
writeBidRow('Corn',10,false,false,false,-1,'12/11/2026','12/31/2026','All','&nbsp;','Dec 26',56,'odd','c=13604&l=25687&d=Z26',quotes['ZCH27'], 0-0, false, false,false,'AG_ONLY');
</script></body></html>
"""


def test_mercer_towns_from_chartsym_location_ids(monkeypatch):
    class Resp:
        text = MERCER_HTML

        def raise_for_status(self):
            pass

    monkeypatch.setattr(us_agricharts_source.requests, "get", lambda *a, **k: Resp())
    monkeypatch.setattr(
        us_agricharts_source, "_fetch_jsquote",
        lambda varname, symbols: {"ZCH27": {"last": "439.25", "month": "March 2027"}},
    )
    df = us_agricharts_source.fetch_mercer_landmark()
    assert len(df) == 2
    assert sorted(df["Location"]) == [
        "Mercer Landmark - Convoy", "Mercer Landmark - Payne"]
    convoy = df[df["Location"].str.endswith("Convoy")].iloc[0]
    assert convoy["Bushel Cash Price"] == "$4.54"
    assert convoy["Basis"] == "+15"


def test_dtn_location_column_keeps_town():
    html = """<table><tr><th>Location</th><th>Commodity</th>
    <th>Delivery Label</th><th>Cash Price</th><th>Basis</th>
    <th>Symbol</th><th>Futures Price</th><th>Change</th></tr>
    <tr><td>Goodland</td><td>Corn</td><td>December '26</td>
    <td>4.10</td><td>-0.30</td><td>@C7H</td><td>440'0</td><td>-2'0</td></tr>
    </table>"""
    df = us_dtn_source._parse_cash_table(html, "Frontier Ag")
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Frontier Ag - Goodland"
    assert df.iloc[0]["Futures Price"] == 4.40


def test_marketplace_fallback_company_is_not_fvc():
    html = """<div class="rounded-2xl"><div>Adrian Location details</div>
    <table><tr><th>Delivery</th><th>Futures Month</th><th>Price</th>
    <th>Basis</th><th>Futures Price</th><th>Change</th><th></th></tr>
    <tr><td>CORN</td></tr>
    <tr><td>12/01/26 - 12/31/26</td><td>Mar 27</td><td>4.20</td>
    <td>-0.20</td><td>4.40</td><td>0.01</td><td></td></tr></table></div>"""
    df = marketplace_source.parse_marketplace_html(html, "New Vision Co-op")
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Adrian"
    assert df.iloc[0]["Bushel Cash Price"] == 4.20


NEW_COOP_HTML = """
<html><body><h3>Afton</h3>
<table><tr><th>Commodity</th><th>Delivery</th><th>Cash Price</th>
<th>Basis</th><th>Future Price</th><th>Future Change</th></tr>
<tr><td>Corn</td><td>Dec 2026</td><td>4.16</td><td>-23</td>
<td>439-4</td><td>-2-4</td></tr>
<tr><td>Soybeans</td><td>Dec 2026</td><td>11.90</td><td>-45</td>
<td>1235-0</td><td>3-0</td></tr></table>
<h3>Algona</h3>
<table><tr><th>Commodity</th><th>Delivery</th><th>Cash Price</th>
<th>Basis</th><th>Future Price</th><th>Future Change</th></tr>
<tr><td>Corn</td><td>Jan 2027</td><td>4.25</td><td>-20</td>
<td>445-0</td><td>1-0</td></tr></table>
</body></html>
"""


def test_new_coop_parser_converts_cents():
    df = new_coop_source.parse_new_coop_html(NEW_COOP_HTML)
    assert len(df) == 3
    afton_corn = df.iloc[0]
    assert afton_corn["Location"] == "NEW Cooperative - Afton"
    assert afton_corn["Bushel Cash Price"] == 4.16
    assert afton_corn["Basis"] == -0.23
    assert afton_corn["Futures Price"] == 4.395
    assert afton_corn["Change"] == -0.025
    assert df.iloc[2]["Location"] == "NEW Cooperative - Algona"
