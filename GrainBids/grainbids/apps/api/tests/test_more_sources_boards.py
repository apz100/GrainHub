"""Tests for the more-sources boards batch (2026-12-06).

Adam relaxed the own-domain adapter rule for these six boards
2026-12-05 ("Relax it — scrape the public boards"), so the bid
data may come from a third-party host — the boards themselves are
the companies' own public pages. Contact/pricing/licensing/API
chase with Barchart/DTN stays parked.

  - Marquis Energy + Dakota Mill & Grain: AgriCharts cashbids
    embeds — RECORDED LIVE fixtures (trimmed copies of the live
    cashbids-js.php responses fetched 2026-12-06).
  - Nexus Cooperative: static HTML tables — RECORDED LIVE fixture
    (first two location sections of the live page, 2026-12-06).
  - Cargill Ag: Akamai-guarded + JS-rendered, so no live HTML was
    retrievable from this VM — SYNTHETIC fixture reconstructed
    from the values observed in a real browser 2026-12-05. It locks
    the generic table parser in, not the live DOM; the live proof
    is the GitHub Actions run of fetch_cargill().
  - Farmers Cooperative Society (FCS): modern DTN content-services
    widget — no live HTML retrievable here either (JS-only, ~25s
    render). Only the no-browser path + registry wiring are tested
    here; the live proof is the GitHub Actions run of fetch_fcs().
  - Winchester Ag / Wheaton Grain: already registered (Cycle 11,
    bushel_source) — re-verified live 2026-12-06 via the existing
    fetch functions; only the registry wiring is re-asserted here.

No live fetching inside pytest.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import (  # noqa: E402
    cargill_source,
    cashbids_embed_source,
    nexus_source,
    us_dtn_source,
)
from app.services import currency_rules, source_registry  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SOURCES_DIR = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "platform"
    / "market_data"
    / "sources"
)


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


# ── Marquis Energy (AgriCharts embed, recorded live) ─────────────────────────


def test_marquis_fixture_parses_five_corn_rows():
    result = cashbids_embed_source.parse_cashbids_embed_html(
        _read("cashbids_embed_marquis.html"),
        company="Marquis Energy",
        currency="USD",
        default_location="Hennepin IL",
    )
    assert result["status"] == "ok"
    assert result["company"] == "Marquis Energy"
    assert len(result["rows"]) == 5
    assert result["location"] == "Hennepin IL"
    assert {row["location"] for row in result["rows"]} == {"Hennepin IL"}
    assert {row["commodity"] for row in result["rows"]} == {"Corn"}
    assert all(row["currency"] == "USD" for row in result["rows"])
    assert all(row["unit"] == "$/bu" for row in result["rows"])
    # Dec 2026 anchor — matches the 2026-12-05 rendered browser check.
    dec = [r for r in result["rows"] if r["delivery_month"] == "Dec 2026"]
    assert len(dec) == 3
    assert dec[0]["cash_price"] == 4.49
    assert dec[0]["basis"] == -0.12
    assert dec[0]["futures_price"] == 4.6025
    assert [r["delivery_month"] for r in result["rows"]] == [
        "Dec 2026",
        "Dec 2026",
        "Dec 2026",
        "Jan 2027",
        "Feb 2027",
    ]


def test_marquis_site_is_registered_and_verified():
    site = cashbids_embed_source.CASHBIDS_EMBED_SITES["marquis"]
    assert site.verified is True
    assert site.company == "Marquis Energy"
    assert "marquis.agricharts.com" in site.js_url


# ── Dakota Mill & Grain (AgriCharts embed, recorded live) ────────────────────


def test_dakota_mill_fixture_parses_presho_and_wall():
    result = cashbids_embed_source.parse_cashbids_embed_html(
        _read("cashbids_embed_dakota_mill.html"),
        company="Dakota Mill & Grain",
        currency="USD",
    )
    assert result["status"] == "ok"
    # Presho group (13 rows) + Wall group (18 rows). The Wall group
    # carries two location_names — "Wall" and "Rapid City Elevator"
    # — location_name is authoritative, so three locations appear.
    assert len(result["rows"]) == 31
    assert {row["location"] for row in result["rows"]} == {
        "Presho",
        "Rapid City Elevator",
        "Wall",
    }
    assert {row["commodity"] for row in result["rows"]} == {
        "Corn",
        "Milo",
        "Safflower",
        "Sunflowers",
        "Wheat",
        "Wheat — HRS",
    }
    assert all(row["currency"] == "USD" for row in result["rows"])
    # Presho anchor — matches the 2026-12-05 rendered browser check.
    presho_corn_dec = [
        r
        for r in result["rows"]
        if r["location"] == "Presho"
        and r["commodity"] == "Corn"
        and r["delivery_month"] == "Dec 2026"
    ]
    assert len(presho_corn_dec) == 1
    assert presho_corn_dec[0]["cash_price"] == 3.77
    assert presho_corn_dec[0]["basis"] == -0.83
    assert presho_corn_dec[0]["futures_price"] == 4.6025


def test_dakota_mill_site_is_registered_and_verified():
    site = cashbids_embed_source.CASHBIDS_EMBED_SITES["dakota_mill"]
    assert site.verified is True
    assert site.company == "Dakota Mill & Grain"
    assert "filter=all" in site.js_url
    assert "dakotamill1.agricharts.com" in site.js_url


# ── Nexus Cooperative (static HTML tables, recorded live) ────────────────────


def test_nexus_fixture_parses_wells_and_brownsdale():
    result = nexus_source.parse_nexus_html(_read("nexus_sample.html"))
    assert result["status"] == "ok"
    assert result["company"] == "Nexus Cooperative"
    assert len(result["rows"]) == 33
    assert {row["location"] for row in result["rows"]} == {
        "Wells",
        "Brownsdale, MN",
    }
    assert {row["commodity"] for row in result["rows"]} == {"Corn", "Soybeans"}
    assert all(row["currency"] == "USD" for row in result["rows"])
    assert all(row["unit"] == "$/bu" for row in result["rows"])
    # Wells anchors — match the 2026-12-05 rendered browser check.
    wells_corn_dec = [
        r
        for r in result["rows"]
        if r["location"] == "Wells"
        and r["commodity"] == "Corn"
        and r["delivery_month"] == "Dec 2026"
    ]
    assert len(wells_corn_dec) == 1
    assert wells_corn_dec[0]["cash_price"] == 3.95
    assert wells_corn_dec[0]["basis"] == -0.65
    assert wells_corn_dec[0]["futures_price"] == 4.6025
    wells_soy_dec = [
        r
        for r in result["rows"]
        if r["location"] == "Wells"
        and r["commodity"] == "Soybeans"
        and r["delivery_month"] == "Dec 2026"
    ]
    assert len(wells_soy_dec) == 1
    assert wells_soy_dec[0]["cash_price"] == 11.88
    assert wells_soy_dec[0]["basis"] == -0.70


def test_nexus_empty_page_is_unsupported():
    result = nexus_source.parse_nexus_html("<html><body>no bids here</body></html>")
    assert result["status"] == "unsupported"
    assert result["rows"] == []


def test_nexus_delivery_month_parses_us_dates():
    assert nexus_source._delivery_month("12/01/2026") == "Dec 2026"
    assert nexus_source._delivery_month("01/15/2027") == "Jan 2027"


# ── Cargill Ag (Playwright, synthetic fixture) ───────────────────────────────


def test_cargill_fixture_parses_observed_december_rows():
    frame = cargill_source.parse_cargill_html(_read("cargill_sample.html"))
    assert len(frame) == 3
    assert set(frame["Location"]) == {"Alberta"}
    assert set(frame["Name"]) == {"Corn", "Soybeans"}
    corn_dec = frame[(frame["Name"] == "Corn") & (frame["Delivery"] == "Dec 2026")]
    assert len(corn_dec) == 1
    assert corn_dec.iloc[0]["Bushel Cash Price"] == 3.9025
    assert corn_dec.iloc[0]["Basis"] == -0.70
    assert corn_dec.iloc[0]["Futures Price"] == 4.6025
    assert corn_dec.iloc[0]["MT Cash Price"] == pytest.approx(153.63, abs=0.01)
    soy_dec = frame[frame["Name"] == "Soybeans"]
    assert len(soy_dec) == 1
    assert soy_dec.iloc[0]["Bushel Cash Price"] == 11.78
    assert soy_dec.iloc[0]["Basis"] == -0.80
    # Jan row: only the flat price was recorded on Dec 5 — basis and
    # futures stay missing, never invented.
    corn_jan = frame[(frame["Name"] == "Corn") & (frame["Delivery"] == "Jan 2027")]
    assert len(corn_jan) == 1
    assert corn_jan.iloc[0]["Bushel Cash Price"] == 3.9525
    assert pd.isna(corn_jan.iloc[0]["Basis"])
    assert pd.isna(corn_jan.iloc[0]["Futures Price"])


def test_cargill_parser_ignores_non_bid_tables():
    frame = cargill_source.parse_cargill_html(
        "<html><body><table><tr><th>Page</th><th>Views</th></tr>"
        "<tr><td>home</td><td>12</td></tr></table></body></html>"
    )
    assert frame.empty


def test_cargill_fetch_without_browser_returns_empty():
    assert cargill_source.fetch_cargill(None).empty


# ── Farmers Cooperative Society (DTN widget, playwright) ─────────────────────


def test_fcs_site_entry_points_at_the_cash_bids_page():
    name, url = us_dtn_source.US_DTN_SITES["fcs"]
    assert name == "Farmers Cooperative Society"
    assert url == "https://www.farmerscoopsociety.com/cash-bids"
    # Distinct from "cfs" (CFS Coop, aghost widget, parked).
    assert us_dtn_source.US_DTN_SITES["cfs"][0] == "CFS"


def test_fcs_fetch_without_browser_returns_empty():
    assert us_dtn_source.fetch_fcs(None).empty


# ── Registry, config, currency ───────────────────────────────────────────────


def test_new_adapters_are_registered_with_the_right_modes():
    adapters = source_registry.ADAPTERS
    assert adapters["marquis"].module == "cashbids_embed_source"
    assert adapters["marquis"].mode == "direct_dict"
    assert adapters["dakota_mill"].module == "cashbids_embed_source"
    assert adapters["dakota_mill"].mode == "direct_dict"
    assert adapters["nexus"].module == "nexus_source"
    assert adapters["nexus"].mode == "direct_dict"
    assert adapters["fcs"].module == "us_dtn_source"
    assert adapters["fcs"].mode == "playwright"
    assert adapters["cargill"].module == "cargill_source"
    assert adapters["cargill"].mode == "playwright"
    # Slow widgets get a longer fetch timeout than the 90s default.
    assert adapters["fcs"].default_timeout_seconds == 180
    assert adapters["cargill"].default_timeout_seconds == 180
    # Winchester was already registered and is untouched.
    assert adapters["winchester"].module == "bushel_source"
    assert adapters["winchester_3440"].module == "bushel_source"


def test_new_adapters_are_enabled_in_config_toml():
    config = tomllib.loads((SOURCES_DIR / "config.toml").read_text(encoding="utf-8"))
    sources = config["sources"]
    for key in ("marquis", "dakota_mill", "nexus", "fcs", "cargill"):
        assert sources[key] is True, key


def test_new_companies_are_listed_in_us_elevators_urls_toml():
    text = (SOURCES_DIR / "us_elevators_urls.toml").read_text(encoding="utf-8")
    for name in (
        "Marquis Energy",
        "Dakota Mill & Grain",
        "Nexus Cooperative",
        "Farmers Cooperative Society",
        "Cargill Ag",
    ):
        assert name in text, name


def test_currency_rules_for_the_new_adapters():
    # Marquis / Dakota Mill / Nexus state USD on every row, so the
    # country rule must not apply to them (stated currency wins).
    assert currency_rules.currency_for_adapter("marquis") is None
    assert currency_rules.currency_for_adapter("dakota_mill") is None
    assert currency_rules.currency_for_adapter("nexus") is None
    # FCS states no currency (DTN table) — US location, USD.
    assert currency_rules.currency_for_adapter("fcs") == "USD"
    # Cargill states no currency (no label observed) — Alberta is in
    # Canada, so the country rule gives CAD.
    assert currency_rules.currency_for_adapter("cargill") == "CAD"


def test_registry_adapter_functions_resolve():
    for key in ("marquis", "dakota_mill", "nexus", "fcs", "cargill"):
        fn = source_registry._load_fetch_fn(source_registry.ADAPTERS[key])
        assert callable(fn), key
