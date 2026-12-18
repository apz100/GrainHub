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
