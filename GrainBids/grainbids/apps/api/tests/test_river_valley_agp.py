"""River Valley PDF parser + AGP dropdown tests (2026-12-16)."""

from app.platform.market_data.sources.bushel_source import parse_agp_location_options
from app.platform.market_data.sources.river_valley_source import (
    IL_NORTH,
    discover_pdf_urls,
    parse_ia_text,
    parse_il_text,
)

IA_LAYOUT = "Dewitt Walcott Martelle Olin Ryan Sunbury ADM CL\nDewitt Walcott Martelle Olin Ryan Donahue Bunge"
IA_PLAIN = """Dec 26 3.98 -0.40 3.95 -0.43 4.00 -0.38 3.97 -0.41 3.97 -0.41 4.20 -0.18 4.30 -0.08
Dec 26 11.72 -0.70 11.74 -0.68 11.46 -0.96 11.54 -0.88 11.45 -0.97 11.70 -0.72 11.97 -0.45"""


def test_ia_own_locations_only():
    rows = parse_ia_text(IA_PLAIN, IA_LAYOUT)
    assert len(rows) == 12
    corn = [r for r in rows if r["commodity"] == "Corn"]
    soy = [r for r in rows if r["commodity"] == "Soybeans"]
    assert corn[0]["location"] == "Dewitt" and corn[0]["cash_price"] == 3.98
    assert corn[0]["basis"] == -0.40
    assert soy[-1]["location"] == "Donahue" and soy[-1]["cash_price"] == 11.70


def test_ia_layout_change_returns_nothing():
    assert parse_ia_text(IA_PLAIN, "Somewhere Else") == []


def test_il_cents_to_dollars_no_basis():
    layout = "Bradford Cambridge Man/Sheff/Min Sheffield Galva Altona IL River"
    plain = "Dec 11-20 409.0 410.0 414.0 434.0 413.0 420.0 -18.0 H\nDec 11-20 1221.0 1211.0 1218.0 1216.0 1216.0 1246.0 4.0 F"
    rows = parse_il_text(plain, layout, IL_NORTH)
    assert len(rows) == 12
    assert rows[0]["cash_price"] == 4.09 and rows[0]["basis"] is None
    assert rows[-1]["commodity"] == "Soybeans" and rows[-1]["cash_price"] == 12.46


def test_discover_pdfs():
    html = '<a href="/getmedia/x/IA-Bids-1.pdf"></a><a href="/getmedia/y/IL-North.pdf"></a><a href="/getmedia/z/IL-South.pdf"></a>'
    assert set(discover_pdf_urls(html)) == {"ia", "il_north", "il_south"}


def test_agp_dropdown_options():
    html = '<select id="ctl00_MainContent_ctl00_changeLocationDdl_2"><option value="2358">AGP Aberdeen, SD</option><option value="2359">Chester, NE</option></select>'
    assert parse_agp_location_options(html) == [
        ("2358", "AGP Aberdeen, SD"),
        ("2359", "Chester, NE"),
    ]
