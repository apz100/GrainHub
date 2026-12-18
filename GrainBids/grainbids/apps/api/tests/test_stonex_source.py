"""StoneX family adapters: Ag Valley, Central United, Frontier Coop."""

from __future__ import annotations

import tomllib
from pathlib import Path

from app.platform.market_data.sources import stonex_source
from app.services.source_registry import ADAPTERS

CONFIG_PATH = (
    Path(__file__).resolve().parents[1]
    / "app" / "platform" / "market_data" / "sources" / "config.toml"
)

# StoneX component shape (cols=date,month,price,basis,cash,change)
# under a location heading, commodity in its own column.
COMPONENT_HTML = """
<html><body>
<h2>Bartley</h2>
<table>
<tr><th>Commodity</th><th>Date</th><th>Month</th><th>Price</th>
<th>Basis</th><th>Cash</th><th>Change</th></tr>
<tr><td>Corn</td><td>Dec 2026</td><td>Mar 2027</td><td>4.39</td>
<td>-0.31</td><td>4.08</td><td>0.02</td></tr>
<tr><td>Soybeans</td><td>Dec 2026</td><td>Jan 2027</td><td>12.42</td>
<td>-0.91</td><td>11.51</td><td>-0.05</td></tr>
<tr><td>Corn</td><td>Oct 2027</td><td>Dec 2027</td><td>4.71</td>
<td>-0.35</td><td>4.36</td><td>0.01</td></tr>
</table>
</body></html>
"""

# Frontier widget shape: commodity section heading, location column,
# tick-notation futures.
WIDGET_HTML = """
<html><body>
<h3>Corn</h3>
<table>
<tr><th>Location</th><th>Delivery</th><th>Futures Month</th>
<th>Futures Price</th><th>Basis</th><th>Cash Price</th><th>Change</th></tr>
<tr><td>Belgrade</td><td>Dec 2026</td><td>Mar 2027</td><td>438'2</td>
<td>-0.31</td><td>$4.07</td><td>1'4</td></tr>
<tr><td>Adams</td><td>Dec 2026</td><td>Mar 2027</td><td>438'2</td>
<td>-0.41</td><td>$3.97</td><td>1'4</td></tr>
</table>
</body></html>
"""


def test_parse_component_table() -> None:
    df = stonex_source.parse_stonex_html(COMPONENT_HTML, "Ag Valley Co-op")
    assert len(df) == 3
    corn = df[(df["Name"] == "Corn") & (df["Delivery"] == "Dec 2026")].iloc[0]
    assert corn["Location"] == "Bartley"
    assert corn["Bushel Cash Price"] == 4.08
    assert corn["Basis"] == -0.31
    assert corn["Futures Month"] == "Mar 2027"
    assert corn["Futures Price"] == 4.39


def test_parse_widget_table_tick_futures() -> None:
    df = stonex_source.parse_stonex_html(WIDGET_HTML, "Frontier Cooperative")
    assert len(df) == 2
    assert set(df["Location"]) == {"Belgrade", "Adams"}
    assert set(df["Name"]) == {"Corn"}
    assert df.iloc[0]["Futures Price"] == 4.3825
    assert df.iloc[0]["Bushel Cash Price"] == 4.07


def test_default_location_and_empty() -> None:
    df = stonex_source.parse_stonex_html(
        COMPONENT_HTML.replace("<h2>Bartley</h2>", ""),
        "Central United Cooperative",
        default_location="Winthrop",
    )
    assert set(df["Location"]) == {"Winthrop"}
    assert stonex_source.parse_stonex_html("<p>no bids</p>", "X").empty
    assert stonex_source.fetch_ag_valley(None).empty


def test_registered_playwright_and_toggles_on() -> None:
    for key in ("ag_valley", "central_united", "frontier_coop"):
        assert ADAPTERS[key].module == "stonex_source", key
        assert ADAPTERS[key].mode == "playwright", key
        assert ADAPTERS[key].default_timeout_seconds == 180, key
    with CONFIG_PATH.open("rb") as fh:
        sources = tomllib.load(fh)["sources"]
    for key in ("ag_valley", "central_united", "frontier_coop"):
        assert sources.get(key) is True, key
