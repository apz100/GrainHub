"""Next-shortlist US coop boards batch (2026-12-17) tests.

Bartlett Grain (Barchart Marketplace), Gateway FS (FS Cooperatives
DTN widget), Heart of Missouri MFA (classic DTN town tables).
Fixtures use the table shapes the public pages declare; values are
illustrative shapes, not claimed live rows — first production
ingestion after merge + seed proves rows.
"""

from app.platform.market_data.sources.marketplace_source import (
    BARTLETT_COMPANY,
    fetch_bartlett_grain,
    parse_marketplace_html,
)
from app.platform.market_data.sources.us_dtn_source import (
    US_DTN_SITES,
    _parse_location_tables_html,
    fetch_gateway_fs,
    fetch_heart_of_missouri_mfa,
)
from app.services.source_registry import ADAPTERS

KEYS = ["bartlett_grain", "gateway_fs", "heart_of_missouri_mfa"]


def test_registry_has_next_shortlist_adapters():
    for key in KEYS:
        assert key in ADAPTERS
        assert ADAPTERS[key].mode == "playwright"


def test_no_browser_returns_empty_honestly():
    assert fetch_bartlett_grain().empty
    assert fetch_gateway_fs().empty
    assert fetch_heart_of_missouri_mfa().empty


def test_dtn_sites_registered():
    assert US_DTN_SITES["gateway_fs"][0] == "Gateway FS"
    assert "fscooperatives.com/gatewayfs" in US_DTN_SITES["gateway_fs"][1]
    assert "heartofmissourimfa.com" in US_DTN_SITES["heart_of_missouri_mfa"][1]


def test_bartlett_marketplace_cards_keep_town_and_commodity():
    html = """
    <div class="rounded-2xl"><div>Atchison Location details</div>
    <table>
    <tr><th>Delivery</th><th>Futures Month</th><th>Price</th><th>Basis</th>
    <th>Futures Price</th><th>Change</th></tr>
    <tr><td>Yellow Soybeans</td></tr>
    <tr><td>12/01/26 - 12/31/26</td><td>Jan 27</td><td>12.51</td>
    <td>-.15</td><td>12.6575</td><td>+0.0475</td></tr>
    <tr><td>Hard Red Winter Wheat</td></tr>
    <tr><td>12/01/26 - 12/31/26</td><td>Mar 27</td><td>5.92</td>
    <td>-.45</td><td>6.3675</td><td>+0.1000</td></tr>
    </table></div>
    <div class="rounded-2xl"><div>Gladstone - On Farm Location details</div>
    <p>Log in to see these bids</p></div>
    """
    df = parse_marketplace_html(html, BARTLETT_COMPANY)
    assert len(df) == 2
    assert set(df["Location"]) == {"Atchison"}
    assert list(df["Name"]) == ["Soybeans", "Wheat — HRW"]
    assert df.iloc[0]["Bushel Cash Price"] == 12.51
    assert df.iloc[0]["Basis"] == -0.15


def test_marketplace_fallback_company_is_not_fvc():
    html = """
    <table>
    <tr><th>Delivery</th><th>Futures Month</th><th>Price</th><th>Basis</th>
    <th>Futures Price</th><th>Change</th></tr>
    <tr><td>Yellow Corn</td></tr>
    <tr><td>12/01/26 - 12/31/26</td><td>Mar 27</td><td>4.54</td>
    <td>-.06</td><td>4.6000</td><td>+0.0325</td></tr>
    </table>
    """
    df = parse_marketplace_html(html, BARTLETT_COMPANY)
    assert df.iloc[0]["Location"] == "Bartlett Grain"
    assert df.iloc[0]["Name"] == "Corn"


def test_gateway_fs_location_column_table():
    html = """
    <h3>Corn</h3>
    <table>
    <tr><th>Location</th><th>Delivery Label</th><th>Cash Price</th>
    <th>Basis</th><th>Symbol</th><th>Futures Price</th><th>Change</th></tr>
    <tr><td>Chalfin</td><td>December '26</td><td>4.21</td><td>-0.18</td>
    <td>@C7H</td><td>439'4</td><td>1'6</td></tr>
    <tr><td>Evansville</td><td>December '26</td><td>4.30</td><td>-0.09</td>
    <td>@C7H</td><td>439'4</td><td>1'6</td></tr>
    </table>
    """
    df = _parse_location_tables_html(html, "Gateway FS")
    assert len(df) == 2
    assert list(df["Location"]) == ["Chalfin", "Evansville"]
    assert list(df["Name"]) == ["Corn", "Corn"]
    assert df.iloc[0]["Bushel Cash Price"] == 4.21


def test_heart_of_missouri_town_tables_and_futures_excluded():
    html = """
    <div><h4>Boonville</h4>
    <table>
    <tr><th></th><th>Delivery</th><th>Cash</th><th>Basis</th></tr>
    <tr><td>#2 Y Corn</td><td>new crop 2026</td><td>4.10</td><td>-0.29</td></tr>
    <tr><td>#2 Soybeans</td><td>new crop 2026</td><td>11.90</td><td>-0.52</td></tr>
    </table></div>
    <div><h4>Glasgow</h4>
    <table>
    <tr><th></th><th>Delivery</th><th>Cash</th><th>Basis</th></tr>
    <tr><td>#2 Y Corn</td><td>new crop 2026</td><td>4.05</td><td>-0.34</td></tr>
    </table></div>
    <table>
    <tr><th>Month</th><th>Open</th><th>High</th><th>Low</th><th>Last</th>
    <th>Change</th><th>Close</th></tr>
    <tr><td>Mar 27</td><td>438'0</td><td>440'0</td><td>437'6</td>
    <td>439'4</td><td>1'6</td><td>437'6</td></tr>
    </table>
    """
    df = _parse_location_tables_html(html, "Heart of Missouri MFA")
    assert len(df) == 3
    assert list(df["Location"]) == ["Boonville", "Boonville", "Glasgow"]
    assert df.iloc[1]["Name"] == "#2 Soybeans"
    assert df.iloc[0]["Basis"] == -0.29
