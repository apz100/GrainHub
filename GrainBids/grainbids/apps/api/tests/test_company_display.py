"""Compact/full company display names (Adam, 2026-12-28).

LAC where spacing needs it, London Agricultural Commodities only
where spacing allows; Coop not Cooperative in tight rows.
"""

from app.services.company_display import (
    compact_company_name,
    company_display_names,
    full_company_name,
)


def test_lac_compact_and_full() -> None:
    assert compact_company_name("London Agricultural Commodities") == "LAC"
    assert compact_company_name("London Ag Commodities") == "LAC"
    assert compact_company_name("LAC") == "LAC"
    assert full_company_name("LAC") == "London Agricultural Commodities"
    assert full_company_name("London Agricultural Commodities") == (
        "London Agricultural Commodities"
    )
    assert company_display_names("LAC") == (
        "LAC",
        "London Agricultural Commodities",
    )


def test_coop_shortening_and_passthrough() -> None:
    assert compact_company_name("Five Star Cooperative") == "Five Star Coop"
    assert compact_company_name("Kokomo Grain") == "Kokomo Grain"
    assert full_company_name("Kokomo Grain") == "Kokomo Grain"
    assert compact_company_name(None) is None
    assert full_company_name(None) is None
