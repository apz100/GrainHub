"""Source-expansion / broken-source batch (2026-12-23) tests.

Health re-verified live 2026-12-23 09:21 EST: 212 tracked,
0 live / 198 stale / 12 broken / 2 unknown (bunge, Ontario Cash
Bids). Fixtures below reproduce the rendered shapes recorded from
live probes that day; values are the decoded displayNumber outputs
(cash = futures + basis on every row).
"""

from app.platform.market_data.sources import mae_mart_source
from app.platform.market_data.sources.cashbids_embed_source import (
    get_cashbids_embed_site,
)
from app.platform.market_data.sources.fmn_source import (
    futures_month_from_symbol,
    quotes_url_from_page,
)
from app.platform.market_data.sources.us_dtn_source import (
    _parse_cash_table,
    _parse_zeeland_html,
)
from app.services.source_registry import ADAPTERS

# Rendered classic-DTN cell: document.write text + retained script.
def _cell(value: str, raw: str) -> str:
    return (
        f"<td>{value}<script type='text/javascript'>"
        f"<!-- displayNumber({raw},4); //--></script></td>"
    )


HOFFMAN_RENDERED = f"""
<table><caption>CORN</caption>
<thead><tr><th rowspan="2"></th><th colspan="4">Hoffman Ag</th></tr>
<tr><th>Futures Month</th><th>Futures Change</th><th>Basis</th><th>Cash Price</th></tr></thead>
<tr><th>December</th><td>@C7H</td><td>0'6</td>{_cell('-0.1200', '76.5925')}{_cell('4.3150', '81.0275')}</tr>
</table>
<table><caption>SOYBEANS</caption>
<thead><tr><th rowspan="2"></th><th colspan="4">Hoffman Ag</th></tr>
<tr><th>Futures Month</th><th>Futures Change</th><th>Basis</th><th>Cash Price</th></tr></thead>
<tr><th>December</th><td>@S7F</td><td>5'0</td>{_cell('-0.3800', '76.3325')}{_cell('12.3450', '89.0575')}</tr>
</table>
<table><caption>WHEAT/SOFT RED WINTER</caption>
<thead><tr><th rowspan="2"></th><th colspan="4">Hoffman Ag</th></tr>
<tr><th>Futures Month</th><th>Futures Change</th><th>Basis</th><th>Cash Price</th></tr></thead>
<tr><th>JA 27</th><td>@W7N</td><td>0'2</td>{_cell('-0.5800', '76.1325')}{_cell('5.0850', '81.7975')}</tr>
</table>
"""


def test_classic_dtn_script_cells_and_caption_commodity():
    """Hoffman: script source must not pollute cash/basis, and the
    commodity is the table's own caption — not the previous
    table's (soy was labelled Corn, wheat Soybeans)."""
    df = _parse_cash_table(HOFFMAN_RENDERED, "Hoffman Ag")
    assert len(df) == 3
    rows = df.to_dict("records")
    assert [r["Name"] for r in rows] == ["Corn", "Soybeans", "Soft Red Winter"]
    assert [float(r["Bushel Cash Price"]) for r in rows] == [4.315, 12.345, 5.085]
    assert [float(r["Basis"]) for r in rows] == [-0.12, -0.38, -0.58]


BRUBAKER_RENDERED = f"""
<table><caption>BEANS</caption>
<tr><th></th><th colspan="4">West Alexandria</th><th colspan="4">Hamilton</th></tr>
<tr><th>Cash Price</th><th>Basis</th><th>Futures Month</th><th></th>
    <th>Cash Price</th><th>Basis</th><th>Futures Month</th><th></th></tr>
<tr><th>December</th>{_cell('12.10', '-102.7882')}{_cell('-0.55', '-115.5082')}
    <td>@S7F</td><td></td>{_cell('12.05', '-102.8382')}{_cell('-0.60', '-115.5582')}
    <td>@S7F</td><td></td></tr>
</table>
"""


def test_brubaker_wide_table_offset_and_caption():
    """Wide table: header has no delivery cell, data rows do —
    without the +1 shift cash read the delivery label. Caption
    BEANS must win over any previous-section heading."""
    df = _parse_cash_table(BRUBAKER_RENDERED, "Brubaker Grain")
    assert len(df) == 2
    rows = df.to_dict("records")
    assert {r["Location"] for r in rows} == {
        "Brubaker Grain - West Alexandria",
        "Brubaker Grain - Hamilton",
    }
    assert all(r["Name"] == "Soybeans" for r in rows)
    assert sorted(float(r["Bushel Cash Price"]) for r in rows) == [12.05, 12.10]
    assert all(r["Delivery"] == "December" for r in rows)


def test_zeeland_nearest_heading_wins():
    html = """
    <h2>Soybeans</h2><h3>Zeeland Corn</h3>
    <div id="target-167200"><table>
    <tr><th>Delivery</th><th>Futures</th><th>Change</th><th>Basis</th><th>Bid</th></tr>
    <tr><td>December</td><td>Mar 27 4.43</td><td>0.01</td><td>-0.14</td><td>4.29</td></tr>
    </table></div>
    """
    df = _parse_zeeland_html(html)
    assert len(df) == 1
    assert df.iloc[0]["Name"] == "Corn"
    assert float(df.iloc[0]["Bushel Cash Price"]) == 4.29


def test_fmn_quotes_url_from_page_and_one_digit_symbol():
    html = (
        '<script src="https://www.agricharts.com/marketdata/jsquote.php'
        '?varname=quotes&amp;symbols=ZWN7,ZCH7&amp;fields=name,month,last">'
        "</script>"
    )
    url = quotes_url_from_page(html)
    assert url is not None and "symbols=ZWN7,ZCH7" in url and "&amp;" not in url
    assert quotes_url_from_page("<p>no feed</p>") is None
    assert futures_month_from_symbol("ZWN7") == "Jul 2027"
    assert futures_month_from_symbol("ZWN27") == "Jul 2027"
    assert futures_month_from_symbol("ZCH7") == "Mar 2027"


MAE_HTML = """
<table id="gp-table-corn"><tbody>
<tr><td>Best Bid HARVEST 2026</td><td>—</td><td>+1.3500</td><td>—</td><td>—</td></tr>
</tbody></table>
<table id="gp-table-rye"><tbody>
<tr><td>Current Bid</td><td>—</td><td>0</td><td>—</td><td>—</td></tr>
</tbody></table>
<script>var ALL_BIDS = {"corn":[{"symbol":"ZCH27=F","basis":1.35,"manualPrice":null}],
"rye":[{"symbol":"","basis":0,"manualPrice":6.35}]};</script>
"""


def test_mae_mart_symbols_from_page_and_cash_formula(monkeypatch):
    assert mae_mart_source.symbols_from_page(MAE_HTML) == {"Corn": "ZCH27=F"}
    monkeypatch.setattr(mae_mart_source, "fetch_mae_mart_html", lambda url: MAE_HTML)
    monkeypatch.setattr(
        mae_mart_source,
        "fetch_mae_mart_futures",
        lambda symbols=None: {"Corn": 4.435},
    )
    result = mae_mart_source.fetch_mae_mart()
    rows = {r["commodity"]: r for r in result["rows"]}
    # Page's own formula: cash = futures + basis (CAD/bu).
    assert rows["Corn"]["cash_price"] == 5.785
    assert rows["Corn"]["currency"] == "CAD"
    assert rows["Rye"]["cash_price"] == 6.35


def test_premier_coop_registered_verified_usd():
    assert "premier_coop" in ADAPTERS
    site = get_cashbids_embed_site("premier_coop")
    assert site.verified
    assert "filter=all" in site.js_url
    assert site.currency == "USD"
    assert site.company == "Premier Cooperative"
