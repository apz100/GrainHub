"""Shortlist boards batch (2026-12-17) parser/registry tests.

Fixtures are trimmed shapes with values recorded from live probes
on 2026-12-17; JS-rendered boards use the rendered table shape
their static pages declare.
"""

from app.platform.market_data.sources.aghost_source import parse_aghost_html
from app.platform.market_data.sources.cashbids_embed_source import (
    _sanitize_producer_ag_result,
    get_cashbids_embed_site,
)
from app.platform.market_data.sources.chs_illinois_source import (
    latest_pdf_url,
    parse_chs_illinois_text,
)
from app.platform.market_data.sources.us_dtn_source import (
    _parse_country_visions_html,
    _parse_zeeland_html,
)
from app.services.source_registry import ADAPTERS

KEYS = [
    "one_earth", "north_dakota_mill", "siouxland_energy",
    "farmers_cooperative_elevator", "alliance_ag", "mkc_producer_ag",
    "centerra", "zeeland", "whiteleather", "tharaldson", "chs_illinois",
]


def test_registry_has_shortlist_adapters():
    for key in KEYS:
        assert key in ADAPTERS


def test_embed_sites_verified_filter_all():
    for key in ("alliance_ag", "mkc_producer_ag"):
        site = get_cashbids_embed_site(key)
        assert site.verified
        assert "filter=all" in site.js_url


def test_producer_ag_spot_delivery_sanitized():
    result = {"rows": [{
        "delivery_month": "May 2012", "delivery_start": "05/01/2012",
        "delivery_end": "05/31/2027", "note": "",
    }]}
    row = _sanitize_producer_ag_result(result)["rows"][0]
    assert row["delivery_month"] == "Cash"
    assert row["delivery_start"] is None


def test_centerra_location_tables():
    html = """
    <div><h3>Mansfield</h3><table>
    <tr><th>Commodity</th><th>Delivery Label</th><th>Cash Price</th>
    <th>Basis</th><th>Symbol</th><th>Futures Price</th><th>Change</th></tr>
    <tr><td>Corn</td><td>December '26</td><td>4.20</td><td>-0.20</td>
    <td>@C7H</td><td>440'0</td><td>1'0</td></tr></table></div>
    """
    df = _parse_country_visions_html(html, "Centerra Co-op")
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Mansfield"
    assert df.iloc[0]["Bushel Cash Price"] == 4.20


def test_zeeland_classic_table():
    html = """
    <h3>Zeeland Soybeans</h3><div id="target-167200"><table>
    <tr><th>Delivery</th><th>Futures</th><th>Change</th><th>Basis</th><th>Bid</th></tr>
    <tr><td>Dec 26</td><td>Jan 27 12.6725</td><td>0.01</td><td>0.00</td><td>12.67</td></tr>
    </table></div>
    """
    df = _parse_zeeland_html(html)
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Zeeland"
    assert df.iloc[0]["Name"] == "Soybeans"
    assert df.iloc[0]["Bushel Cash Price"] == 12.67


def test_whiteleather_homepage_variant():
    html = """
    <div>CORN Minerva</div><table>
    <tr><th>Futures Month</th><th>Futures Change</th><th>Futures Price</th>
    <th>Basis</th><th>Cash Price</th></tr>
    <tr><td>Dec</td><td>@C7H</td><td>1'4</td><td>439'2</td><td>-0.20</td><td>4.19</td></tr>
    </table>
    """
    df = parse_aghost_html(html, "", "Minerva")
    assert len(df) == 1
    assert df.iloc[0]["Location"] == "Minerva"
    assert df.iloc[0]["Name"] == "Corn"
    assert df.iloc[0]["Bushel Cash Price"] == 4.19


def _panel_line(panel0="", panel1="", panel2=""):
    return panel0.ljust(110) + panel1.ljust(112) + panel2


def test_chs_illinois_pdf_text_excludes_reference():
    text = "\n".join([
        _panel_line(
            "CORN Meredith Road Newark Steward",
            "CORN Morris Seneca Peru",
            "CORN Rochelle Ingredion",
        ),
        _panel_line(
            "Dec ZCEH27 $3.96 -42 $3.98 -40 $4.01 -37",
            "Dec ZCEH27 $4.14 -24 $4.14 -24 $4.16 -22",
            "Dec 11-20 ZCEH27 $4.24 -14 $4.46 8",
        ),
    ])
    rows = parse_chs_illinois_text(text)
    locations = {r["location"] for r in rows}
    assert "Rochelle" in locations
    assert "Ingredion" not in locations
    rochelle = next(r for r in rows if r["location"] == "Rochelle")
    assert rochelle["cash_price"] == 4.24
    assert rochelle["basis"] == -0.14
    assert rochelle["futures_month"] == "Mar 2027"


def test_chs_latest_pdf_url():
    html = '<a href="/wp-content/uploads/sites/25/2026/12/bids121626.pdf">Dec 16</a>'
    assert latest_pdf_url(html).endswith("/2026/12/bids121626.pdf")
