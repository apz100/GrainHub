from app.platform.market_data.sources.us_dtn_source import _parse_cash_table
from app.platform.market_data.sources.marketplace_source import parse_marketplace_html
from app.platform.market_data.sources.us_agricharts_source import parse_gold_eagle_html

CIH = """
<div class="cih-loc-card"><div>BOTKINS Corn
<table><tr><th>Delivery</th><th>Futures</th><th>Change</th><th>Basis</th><th>Bid</th></tr>
<tr><td>Dec 26</td><td>Mar 27 4.3925</td><td>0.0150</td><td>-0.05</td><td>4.34</td></tr></table>
</div></div>"""

def test_cihedging_bid_cash_and_card_context():
    df = _parse_cash_table(CIH, "Sunrise")
    assert len(df) == 1
    r = df.iloc[0]
    assert r["Name"] == "Corn"
    assert r["Location"] == "Sunrise - Botkins"
    assert float(r["Bushel Cash Price"]) == 4.34
    assert r["Futures Month"] == "Mar 27"
    assert float(r["Futures Price"]) == 4.3925

FVC = """
<div class="rounded-2xl">Benkelman Location details
<table><tr><th>Benkelman</th><th>Futures Month</th><th>Price</th><th>Basis</th><th></th></tr>
<tr><td>CORN</td></tr>
<tr><td>12/01/26 - 12/31/26</td><td>Mar 27</td><td>4.30</td><td>-.10</td><td></td></tr></table></div>"""

def test_fvc_new_header_location_first():
    df = parse_marketplace_html(FVC)
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Benkelman"
    assert float(df.iloc[0]["Bushel Cash Price"]) == 4.30

GOLD = """
<div id="ac-cashbids1"><h4>69 Mill</h4><div class="ac-table-holder">
<table><tr><th>Name</th><th>Delivery Start</th><th>Delivery End</th><th>Basis Month</th><th>Futures Price</th><th>Fut. Chg.</th><th>Basis</th><th>Cash Price</th></tr>
<tr><td>CORN</td><td>12/01/2026</td><td>12/31/2026</td><td>Mar 2027</td><td>439-4</td><td>1-6</td><td>-32</td><td>$4.080</td></tr></table>
</div></div>"""

def test_gold_eagle_own_site():
    df = parse_gold_eagle_html(GOLD)
    assert len(df) == 1
    r = df.iloc[0]
    assert r["Location"] == "69 Mill"
    assert float(r["Basis"]) == -0.32
    assert float(r["Bushel Cash Price"]) == 4.08


def test_parse_cash_table_coalesces_duplicate_mapped_columns():
    """Ray Carroll / Brubaker 2026-12-18: Delivery + Delivery Label
    both map to Delivery; duplicate labels crashed pd.concat."""
    html = """
    <table><tr><th>Commodity</th><th>Delivery</th><th>Delivery Label</th>
    <th>Cash Price</th><th>Basis</th><th>Futures Month</th></tr>
    <tr><td>Corn</td><td></td><td>December '26</td><td>4.10</td><td>-0.10</td><td>Mar 27</td></tr></table>
    """
    df = _parse_cash_table(html, "Test Co")
    assert len(df) == 1
    assert df.iloc[0]["Delivery"] == "December '26"
    assert float(df.iloc[0]["Bushel Cash Price"]) == 4.10


def test_parse_cash_table_skips_futures_and_finds_offset_header():
    """Wilton/Hoffman 2026-12-18: futures/layout tables returned rows
    that all failed normalization; real header sits below a title row."""
    html = """
    <table><tr><th>Symbol</th><th>Last</th><th>Change</th></tr>
    <tr><td>ZCH27</td><td>439.25</td><td>-2.00</td></tr></table>
    <table><tr><td colspan="5">Corn - Testville</td></tr>
    <tr><th>Delivery</th><th>Cash Price</th><th>Basis</th><th>Futures Month</th><th>Change</th></tr>
    <tr><td>December</td><td>4.10</td><td>-0.10</td><td>Mar 27</td><td>0.01</td></tr></table>
    """
    df = _parse_cash_table(html, "Test Co")
    assert len(df) == 1
    assert float(df.iloc[0]["Bushel Cash Price"]) == 4.10
    assert float(df.iloc[0]["Basis"]) == -0.10


def test_marketplace_card_head_location_commodity():
    """New Vision 2026-12-18: card head 'ADM Mankato Soybeans', no section row."""
    html = """
    <div class="rounded-2xl"><div>ADM Mankato Soybeans</div>
    <table><tr><th>Delivery</th><th>Futures Month</th><th>Price</th><th>Basis</th><th>Futures Price</th><th>Change</th><th></th></tr>
    <tr><td>12/01/26 - 12/31/26</td><td>Jan 27</td><td>12.66</td><td>-.05</td><td>12.7125</td><td>+0.1175</td><td>Make Offer</td></tr></table></div>
    """
    df = parse_marketplace_html(html, "New Vision Co-op")
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "ADM Mankato"
    assert df.iloc[0]["Name"] == "Soybeans"
    assert float(df.iloc[0]["Bushel Cash Price"]) == 12.66


def test_aghost_header_below_location_row():
    """Whiteleather 2026-12-18: location row above the real header."""
    from app.platform.market_data.sources.aghost_source import parse_aghost_html
    html = """
    <div>CORN Minerva</div>
    <table><tr><td></td><td>Minerva</td></tr>
    <tr><th>Futures Month</th><th>Futures Change</th><th>Futures Price</th><th>Basis</th><th>Cash Price</th></tr>
    <tr><td>New crop</td><td>@C7H</td><td>-0'2</td><td>441'2 s</td><td>-0.40</td><td>4.01</td></tr></table>
    """
    df = parse_aghost_html(html, "", "Minerva")
    assert len(df) == 1
    assert df.iloc[0]["Name"] == "Corn"
    assert df.iloc[0]["Delivery"] == "New crop"
    assert float(df.iloc[0]["Bushel Cash Price"]) == 4.01
    assert float(df.iloc[0]["Basis"]) == -0.40


def test_heart_of_missouri_town_header():
    """Heart of Missouri 2026-12-18: town in header, commodity in first cell."""
    from app.platform.market_data.sources.us_dtn_source import _parse_location_tables_html
    html = """
    <table><tr><th>Boonville</th><th>Delivery</th><th>Cash</th><th></th><th>Basis</th></tr>
    <tr><td>#2 Y Corn</td><td>new crop 2026</td><td>4.11</td><td></td><td>-0.30</td></tr></table>
    """
    df = _parse_location_tables_html(html, "Heart of Missouri MFA")
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Boonville"
    assert df.iloc[0]["Name"] == "#2 Y Corn"
    assert float(df.iloc[0]["Bushel Cash Price"]) == 4.11


def test_brubaker_wide_location_table():
    html = """
    <div>CORN</div>
    <table><tr><td></td><td colspan="4">West Alexandria</td><td colspan="4">Hamilton</td></tr>
    <tr><td></td><td>Cash Price</td><td>Basis</td><td>Futures Month</td><td></td>
    <td>Cash Price</td><td>Basis</td><td>Futures Month</td><td></td></tr>
    <tr><td>December</td><td>4.41</td><td>0.00</td><td>@C7H</td><td></td>
    <td>4.36</td><td>-0.05</td><td>@C7H</td><td></td></tr></table>
    """
    df = _parse_cash_table(html, "Brubaker Grain")
    assert len(df) == 2
    assert set(df["Location"]) == {
        "Brubaker Grain - West Alexandria", "Brubaker Grain - Hamilton"}
    assert set(df["Name"]) == {"Corn"}


def test_stonex_div_grid():
    from app.platform.market_data.sources.stonex_source import parse_stonex_divs
    html = """
    <div class="bid-group"><div class="bid-group-name row">Atlanta</div>
    <div class="bid-table"><div class="bid-table-name row">Corn</div>
    <div class="bid-table-header"><div class="date">Dates</div><div class="month">Fut Mo</div>
    <div class="price">Futures</div><div class="basis">Basis</div><div class="cash">Cash</div>
    <div class="change">Fut Chg</div></div>
    <div class="bid-table-row"><div class="date">12/01/26-12/31/26</div><div class="month">Mar 27</div>
    <div class="price">4.4125 s</div><div class="basis">-0.31</div><div class="cash">4.10</div>
    <div class="change"><span class="negative">-0.0025</span></div></div></div></div>
    """
    df = parse_stonex_divs(html, "Ag Valley Co-op")
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Atlanta"
    assert float(df.iloc[0]["Bushel Cash Price"]) == 4.10
    assert float(df.iloc[0]["Basis"]) == -0.31


def test_gateway_chakra_card():
    from app.platform.market_data.sources.us_dtn_source import _parse_gateway_chakra_html
    html = """
    <div class="chakra-card"><div class="chakra-card__header">Chalfin</div>
    <div>Corn Delivery Bid Basis Futures Change Futures Month
    December 2026 4.20 -0.21 4.4125 -0.0025 ZCH27
    Soybeans Delivery Bid Basis Futures Change Futures Month
    December 2026 12.79 0.07 12.7125 0.1175 ZSF27</div></div>
    """
    df = _parse_gateway_chakra_html(html, "Gateway FS")
    assert len(df) == 2
    assert set(df["Location"]) == {"Chalfin"}
    assert set(df["Name"]) == {"Corn", "Soybeans"}


def test_marketplace_heading_fallback():
    html = """
    <h2>Benkelman</h2><h3>CORN</h3>
    <table><tr><th>Delivery</th><th>Futures Month</th><th>Price</th><th>Basis</th>
    <th>Futures Price</th><th>Change</th><th></th></tr>
    <tr><td>12/01/26 - 12/31/26</td><td>Mar 27</td><td>4.31</td><td>-.10</td>
    <td>4.4125</td><td>-0.0025</td><td></td></tr></table>
    """
    df = parse_marketplace_html(html, "Frenchman Valley Coop")
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Benkelman"
    assert df.iloc[0]["Name"] == "Corn"


def test_normalize_columns_unnamed_and_duplicate_headers():
    """Classic DTN detail tables (Brubaker/Hoffman/Wilton/Ray
    Carroll) carry unnamed header cells plus duplicate Cash/Cash
    Price columns; production crashed with "'nan' not found in
    columns" (2026-12-20 ingestion). Coalescing must be positional
    and never key pandas calls by a NaN label."""
    import numpy as np
    import pandas as pd

    from app.platform.market_data.sources.us_dtn_source import _normalize_columns

    df = pd.DataFrame(
        [["December", "x", "4.23", "-0.37", "4.23"]],
        columns=[np.nan, np.nan, "Cash", "Basis", "Cash Price"],
        index=[7],
    )
    out = _normalize_columns(df)
    assert list(out.columns) == ["", "Bushel Cash Price", "Basis"]
    assert out.iloc[0][""] == "December"
    assert out.iloc[0]["Bushel Cash Price"] == "4.23"
    assert out.index.tolist() == [7]

    html = (
        "<h3>CORN</h3><table><tr><th></th><th></th><th>Cash</th>"
        "<th>Basis</th><th>Cash Price</th></tr>"
        "<tr><td>December</td><td></td><td>4.23</td><td>-0.37</td>"
        "<td>4.23</td></tr></table>"
    )
    parsed = _parse_cash_table(html, "Brubaker Grain")
    assert len(parsed) == 1
    assert float(parsed.iloc[0]["Bushel Cash Price"]) == 4.23


def test_aghost_single_table_two_commodity_sections():
    """Whiteleather 2026-12-23: one table, CORN section then SOYBEANS
    section. Soybean cash/basis was labelled Corn and took the
    homepage hero ($12.31 corn, basis -0.35, no currency)."""
    from app.platform.market_data.sources.aghost_source import parse_aghost_html
    from app.services.currency_rules import currency_for_adapter

    html = """
    <table>
    <tr><td>CORN</td></tr>
    <tr><td></td><td>Minerva</td></tr>
    <tr><th>Futures Month</th><th>Futures Change</th><th>Futures Price</th><th>Basis</th><th>Cash Price</th></tr>
    <tr><td>Dec</td><td>@C7H</td><td>0'6</td><td>443'4</td><td>-0.35</td><td>4.08</td></tr>
    <tr><td>SOYBEANS</td></tr>
    <tr><td></td><td>Minerva</td></tr>
    <tr><th>Futures Month</th><th>Futures Change</th><th>Futures Price</th><th>Basis</th><th>Cash Price</th></tr>
    <tr><td>Dec</td><td>@S7F</td><td>5'0</td><td>1272'4</td><td>-0.35</td><td>12.31</td></tr>
    </table>
    """
    df = parse_aghost_html(html, "", "Minerva")
    assert list(df["Name"]) == ["Corn", "Soybeans"]
    assert list(df["Bushel Cash Price"]) == [4.08, 12.31]
    # Minerva, OH / Casselton, ND homepage boards are USD boards.
    assert currency_for_adapter("whiteleather") == "USD"
    assert currency_for_adapter("tharaldson") == "USD"


def test_aghost_futures_symbol_contradiction_excluded():
    """A @S row under a CORN label is excluded, never relabelled."""
    from app.platform.market_data.sources.aghost_source import parse_aghost_html

    html = """
    <div>CORN Minerva</div>
    <table>
    <tr><th>Futures Month</th><th>Futures Change</th><th>Futures Price</th><th>Basis</th><th>Cash Price</th></tr>
    <tr><td>Dec</td><td>@S7F</td><td>5'0</td><td>1272'4</td><td>-0.35</td><td>12.31</td></tr>
    <tr><td>J/F/M</td><td>@C7H</td><td>0'6</td><td>443'4</td><td>-0.35</td><td>4.08</td></tr>
    </table>
    """
    df = parse_aghost_html(html, "", "Minerva")
    assert list(df["Name"]) == ["Corn"]
    assert list(df["Bushel Cash Price"]) == [4.08]
