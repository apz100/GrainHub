"""Coverage push 2026-12-15: Farmbucks named-list gap closing.

- IAS AgriCharts embed site registered + verified.
- Blocked-4 adapters (fvc, country_visions, ursa, michael_foods)
  registered in playwright mode.
- 11 DTN JS-widget adapters converted to playwright mode + toggles on;
  cfs (aghost cookie flow) stays off; frontier_coop (StoneX) got its
  collector 2026-12-17 (stonex_source.py) and is on.
  cfs stayed off then; re-enabled 2026-12-17 with a real render.
  frontier_coop (StoneX) stays off.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

from app.platform.market_data.sources import cashbids_embed_source
from app.services.source_registry import ADAPTERS

CONFIG_PATH = (
    Path(__file__).resolve().parents[1]
    / "app" / "platform" / "market_data" / "sources" / "config.toml"
)

DTN_PLAYWRIGHT = [
    "ag_partners", "al_corn", "allied_cooperative", "aurora_coop",
    "elite_octane", "green_plains", "kanza_coop", "sunrise",
    "brubaker_grain", "hoffman_ag", "wilton_farmers_union_elevator",
]


def test_ias_site_registered_and_verified() -> None:
    site = cashbids_embed_source.CASHBIDS_EMBED_SITES["ias"]
    assert site.verified is True
    assert site.company == "Innovative Ag Services"
    assert ADAPTERS["ias"].mode == "direct_dict"


def test_blocked4_registered_playwright() -> None:
    for key in ("fvc", "country_visions", "ursa", "michael_foods", "gold_eagle"):
        assert ADAPTERS[key].mode == "playwright", key


def test_dtn_js_boards_render_via_playwright() -> None:
    for key in DTN_PLAYWRIGHT:
        assert ADAPTERS[key].mode == "playwright", key
        assert ADAPTERS[key].default_timeout_seconds == 180, key


def test_dtn_toggles_on_except_cfs() -> None:
def test_dtn_toggles_on_except_frontier() -> None:
    with CONFIG_PATH.open("rb") as fh:
        sources = tomllib.load(fh)["sources"]
    for key in DTN_PLAYWRIGHT + ["ias"]:
        assert sources.get(key) is True, key
    assert sources.get("cfs") is False
    assert sources.get("frontier_coop") is True  # StoneX collector 2026-12-17
    assert sources.get("cfs") is True  # 2026-12-17 render repair
    assert sources.get("frontier_coop") is False
