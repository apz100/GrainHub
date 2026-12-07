"""Tests for the Farmbucks blocked-4 batch (2026-12-07).

The four Farmbucks names blocked by the old own-domain rule, built
under Adam's Dec 5 relaxation ("scrape the public boards") — the bid
data comes from third-party hosts (Barchart, DTN), but the boards
themselves are the companies' own public pages. Contact/pricing/
licensing/API chase with Barchart/DTN stays parked.

  - Frenchman Valley Coop: Barchart Marketplace cash-bids board
    (Next.js, JS-rendered, 17 location cards) — RECORDED LIVE
    fixture (Benkelman + Burns cards from the rendered dump,
    run 47747756822).
  - Country Visions Cooperative: modern DTN content-services widget
    (same as FCS), one table per location — RECORDED LIVE fixture
    (Valders + Whitelaw tables from the rendered dump).
  - Ursa Farmers Coop: DTN AgHost portal detail page (cmid=all) —
    RECORDED LIVE fixture (Corn table + Location select; the
    "<p>CORN</p>" wrapper stands in for the page's CORN section
    label above the table).
  - Michael Foods: DTN AgHost portal detail page (Wakefield, Corn
    only) — RECORDED LIVE fixture (Corn table + Location select).

No live fetching inside pytest. The live proof is the GitHub Actions
rendered dump (run 47747756822) plus the adapter verification run.
"""

from __future__ import annotations

import sys
import tomllib
import uuid
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import JSON, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.base import Base  # noqa: E402
from app.models.commodity import Commodity  # noqa: E402
from app.models.normalized_price import NormalizedPrice  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.source import Source  # noqa: E402
from app.platform.market_data.sources import (  # noqa: E402
    aghost_source,
    marketplace_source,
    us_dtn_source,
)
from app.services import currency_rules, source_registry  # noqa: E402
from app.services.source_orchestration import _to_csv_bytes  # noqa: E402
from app.services.upload_csv import process_csv_upload  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SOURCES_DIR = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "platform"
    / "market_data"
    / "sources"
)


def _read(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


# ── Country Visions (DTN widget, one table per location) ─────────────────────


def test_country_visions_fixture_parses_both_locations():
    frame = us_dtn_source._parse_country_visions_html(
        _read("farmbucks4_country_visions_valders_whitelaw.html")
    )
    assert len(frame) == 9  # Valders 7 + Whitelaw 2
    assert sorted(frame["Location"].unique().tolist()) == ["Valders", "Whitelaw"]
    assert set(frame["Name"].unique().tolist()) == {
        "Corn",
        "Soybeans",
        "Wheat",
        "Oats",
    }


def test_country_visions_valders_values():
    frame = us_dtn_source._parse_country_visions_html(
        _read("farmbucks4_country_visions_valders_whitelaw.html")
    )
    corn = frame[
        (frame["Location"] == "Valders")
        & (frame["Name"] == "Corn")
        & (frame["Delivery"] == "Cash Bid")
    ]
    assert len(corn) == 1
    assert corn.iloc[0]["Bushel Cash Price"] == 4.02
    assert corn.iloc[0]["Basis"] == -0.60
    assert corn.iloc[0]["Futures Price"] == 4.6225
    assert corn.iloc[0]["Change"] == 0.02
    assert corn.iloc[0]["Futures Month"] == "@C7H"
    assert corn.iloc[0]["Delivery End"] == "Cash Bid"
    assert float(corn.iloc[0]["MT Cash Price"]) == pytest.approx(158.26, abs=0.01)
    oats = frame[(frame["Location"] == "Valders") & (frame["Name"] == "Oats")]
    assert len(oats) == 1
    assert oats.iloc[0]["Bushel Cash Price"] == 3.25
    assert oats.iloc[0]["Basis"] == -0.54
    assert oats.iloc[0]["Futures Price"] == 3.7925  # @O7H 379'2
    assert oats.iloc[0]["Change"] == -0.01  # -1'0
    whitelaw_corn = frame[
        (frame["Location"] == "Whitelaw")
        & (frame["Name"] == "Corn")
        & (frame["Delivery"] == "Cash Bid")
    ]
    assert len(whitelaw_corn) == 1
    assert whitelaw_corn.iloc[0]["Bushel Cash Price"] == 3.97
    assert whitelaw_corn.iloc[0]["Basis"] == -0.65


def test_country_visions_fetch_without_browser_is_empty():
    assert us_dtn_source.fetch_country_visions(None).empty
    assert us_dtn_source.fetch_country_visions().empty


# ── FVC (Barchart Marketplace, one card per location) ─────────────────────────


def test_fvc_fixture_parses_both_locations():
    frame = marketplace_source.parse_marketplace_html(
        _read("farmbucks4_fvc_benkelman_burns.html")
    )
    assert len(frame) == 6  # Benkelman 4 + Burns 2
    assert sorted(frame["Location"].unique().tolist()) == ["Benkelman", "Burns"]
    assert set(frame["Name"].unique().tolist()) == {"Corn", "Wheat"}


def test_fvc_benkelman_values():
    frame = marketplace_source.parse_marketplace_html(
        _read("farmbucks4_fvc_benkelman_burns.html")
    )
    corn_dec = frame[
        (frame["Location"] == "Benkelman")
        & (frame["Name"] == "Corn")
        & (frame["Delivery"] == "12/01/26")
    ]
    assert len(corn_dec) == 1
    assert corn_dec.iloc[0]["Bushel Cash Price"] == 4.52
    assert corn_dec.iloc[0]["Basis"] == -0.10
    assert corn_dec.iloc[0]["Futures Price"] == 4.6225
    assert corn_dec.iloc[0]["Change"] == 0.02
    assert corn_dec.iloc[0]["Futures Month"] == "Mar 27"
    assert corn_dec.iloc[0]["Delivery End"] == "12/31/26"
    wheat_jul = frame[
        (frame["Location"] == "Burns")
        & (frame["Name"] == "Wheat")
        & (frame["Delivery"] == "07/01/27")
    ]
    assert len(wheat_jul) == 1
    assert wheat_jul.iloc[0]["Bushel Cash Price"] == 5.47
    assert wheat_jul.iloc[0]["Basis"] == -0.90
    assert wheat_jul.iloc[0]["Futures Price"] == 6.3725
    assert wheat_jul.iloc[0]["Change"] == -0.0175


def test_marketplace_money_parses_leading_dot_figures():
    # The board publishes basis without a leading zero ("-.10").
    assert marketplace_source._money("-.10") == -0.10
    assert marketplace_source._money(".00") == 0.0
    assert marketplace_source._money("+0.0200") == 0.02
    assert marketplace_source._money("4.52") == 4.52
    assert marketplace_source._money("") is None


def test_fvc_fetch_without_browser_is_empty():
    assert marketplace_source.fetch_fvc(None).empty
    assert marketplace_source.fetch_fvc().empty


# ── AgHost boards (Ursa + Michael Foods) ─────────────────────────────────────


def test_aghost_fractional_cents_to_dollars():
    conv = aghost_source._fractional_cents_to_dollars
    assert conv("462'2") == 4.6225
    assert conv("2'0") == 0.02
    assert conv("-1'6") == -0.0175  # -(1 + 6/8) cents
    assert conv("1256'2") == 12.5625
    assert conv("4.3755") == 4.3755  # plain dollars pass through
    assert conv("-0.2470") == -0.247
    assert conv("") is None
    assert conv(None) is None


def test_ursa_fixture_parses_meyer_corn():
    frame = aghost_source.parse_aghost_html(
        _read("farmbucks4_ursa_corn.html"), "1", "Meyer"
    )
    assert len(frame) == 9
    assert frame["Location"].unique().tolist() == ["Meyer"]
    assert frame["Name"].unique().tolist() == ["Corn"]
    dec = frame[frame["Delivery"] == "Dec\u00a031, 2026"]
    assert len(dec) == 1
    assert dec.iloc[0]["Bushel Cash Price"] == 4.3755
    assert dec.iloc[0]["Basis"] == -0.247
    assert dec.iloc[0]["Futures Price"] == 4.6225
    assert dec.iloc[0]["Change"] == 0.02
    assert dec.iloc[0]["Futures Month"] == "@C7H"
    oct27 = frame[frame["Delivery"] == "Oct\u00a031, 2027"]
    assert len(oct27) == 1
    assert oct27.iloc[0]["Bushel Cash Price"] == 4.505
    assert oct27.iloc[0]["Basis"] == -0.40
    assert oct27.iloc[0]["Futures Price"] == 4.905  # @C7Z 490'4


def test_michael_foods_fixture_parses_wakefield_corn():
    frame = aghost_source.parse_aghost_html(
        _read("farmbucks4_michael_foods_corn.html"), "7", "Wakefield"
    )
    assert len(frame) == 3
    assert frame["Location"].unique().tolist() == ["Wakefield"]
    assert frame["Name"].unique().tolist() == ["Corn"]
    dec = frame[frame["Delivery"] == "DEC 26"]
    assert len(dec) == 1
    assert dec.iloc[0]["Bushel Cash Price"] == 4.12
    assert dec.iloc[0]["Basis"] == -0.50
    assert dec.iloc[0]["Futures Price"] == 4.6225
    assert dec.iloc[0]["Change"] == 0.02
    assert dec.iloc[0]["Futures Month"] == "@C7H"


def test_aghost_fetch_without_browser_is_empty():
    assert aghost_source.fetch_ursa(None).empty
    assert aghost_source.fetch_ursa().empty
    assert aghost_source.fetch_michael_foods(None).empty
    assert aghost_source.fetch_michael_foods().empty


# ── SQLite end-to-end: Ursa + FVC frames through the real loader ─────────────

_TABLES = (
    "organizations",
    "sources",
    "commodities",
    "companies",
    "locations",
    "price_snapshots",
    "normalized_prices",
    "raw_uploads",
)
_ORG_ID = uuid.uuid4()


def _session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for table_name in _TABLES:
        table = Base.metadata.tables[table_name]
        for column in table.columns:
            if isinstance(column.type, JSONB):
                column.type = JSON()
        table.create(bind=engine)
    session = Session(bind=engine)
    session.add(Organization(id=_ORG_ID, name="Farmbucks-4 Test Org"))
    session.flush()
    return session


def _load_frame(session: Session, adapter_key: str, source_name: str, frame: pd.DataFrame, expected_rows: int | None = None) -> dict:
    source = Source(
        id=uuid.uuid4(),
        org_id=_ORG_ID,
        name=source_name,
        adapter_key=adapter_key,
        source_type="automated",
    )
    commodity = Commodity(id=uuid.uuid4(), name="Corn")
    session.add_all([source, commodity])
    session.flush()
    headers = [str(col) for col in frame.columns.tolist()]
    payload = _to_csv_bytes(frame.to_dict(orient="records"), headers)
    result = process_csv_upload(
        session,
        source_id=source.id,
        commodity_id=commodity.id,
        file_name=f"{adapter_key}_test.csv",
        content_type="text/csv",
        payload=payload,
    )
    assert result.inserted_rows == (len(frame) if expected_rows is None else expected_rows), result.row_reject_reasons
    return list(session.execute(select(NormalizedPrice)).scalars().all())


def test_ursa_frame_loads_into_the_database(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.upload_csv.apply_historical_changes",
        lambda *args, **kwargs: None,
    )
    session = _session()
    frame = aghost_source.parse_aghost_html(
        _read("farmbucks4_ursa_corn.html"), "1", "Meyer"
    )
    stored = {
        (p.commodity_name, p.delivery_label): p
        for p in _load_frame(session, "ursa", "Ursa Farmers Coop", frame)
    }
    assert len(stored) == 9
    # The loader keeps the board's full-date delivery verbatim.
    dec = stored[("Corn", "Dec 31, 2026")]
    assert float(dec.cash_price_bu) == 4.3755
    assert float(dec.basis) == -0.247
    assert float(dec.futures_price) == 4.6225
    assert float(dec.futures_change) == 0.02
    # @C7H -> Mar 2027 via the loader's symbol conversion.
    assert dec.futures_month == "Mar 2027"
    assert dec.currency == "USD"
    oct27 = stored[("Corn", "Oct 31, 2027")]
    assert float(oct27.cash_price_bu) == 4.505
    assert float(oct27.futures_price) == 4.905
    assert oct27.futures_month == "Dec 2027"


def test_fvc_frame_loads_into_the_database(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.upload_csv.apply_historical_changes",
        lambda *args, **kwargs: None,
    )
    session = _session()
    frame = marketplace_source.parse_marketplace_html(
        _read("farmbucks4_fvc_benkelman_burns.html")
    )
    # 5 of 6 rows land: the two Benkelman Corn rows (Dec + Jan
    # delivery windows, same Mar 27 contract, same cash 4.52) share
    # the loader's derived delivery label ("February 2027", one month
    # before the contract) and the same location, so the loader keeps
    # one. Known loader limitation, not a parser gap — the Dec-window
    # row is the one dropped, and its cash price is identical here.
    # The loader also keeps the board's "Mar 27" futures month
    # verbatim (no "March 2027" normalization, unlike the @C7H
    # symbol conversion on the Ursa rows above).
    stored = {
        (p.commodity_name, p.delivery_label, p.location): p
        for p in _load_frame(session, "fvc", "Frenchman Valley Coop", frame, expected_rows=5)
    }
    assert len(stored) == 5
    corn_dec = stored[("Corn", "February 2027", "Benkelman")]
    assert float(corn_dec.cash_price_bu) == 4.52
    assert float(corn_dec.basis) == -0.10
    assert float(corn_dec.futures_price) == 4.6225
    assert corn_dec.futures_month == "Mar 27"
    assert corn_dec.currency == "USD"
    # Same contract, same delivery label, different locations stay
    # separate rows — both Wheat June rows land.
    assert float(stored[("Wheat", "June 2027", "Benkelman")].cash_price_bu) == 5.57
    assert float(stored[("Wheat", "June 2027", "Burns")].cash_price_bu) == 5.47


# ── Registry, config, currency ───────────────────────────────────────────────


def test_new_adapters_are_registered_with_the_right_modes():
    adapters = source_registry.ADAPTERS
    assert adapters["fvc"].module == "marketplace_source"
    assert adapters["fvc"].mode == "playwright"
    assert adapters["country_visions"].module == "us_dtn_source"
    assert adapters["country_visions"].mode == "playwright"
    assert adapters["ursa"].module == "aghost_source"
    assert adapters["ursa"].mode == "playwright"
    assert adapters["michael_foods"].module == "aghost_source"
    assert adapters["michael_foods"].mode == "playwright"
    # Slow widgets get a longer fetch timeout than the 90s default.
    for key in ("fvc", "country_visions", "ursa", "michael_foods"):
        assert adapters[key].default_timeout_seconds == 180, key
        assert adapters[key].default_poll_minutes == 15, key


def test_new_adapters_are_enabled_in_config_toml():
    config = tomllib.loads((SOURCES_DIR / "config.toml").read_text(encoding="utf-8"))
    sources = config["sources"]
    for key in ("fvc", "country_visions", "ursa", "michael_foods"):
        assert sources[key] is True, key


def test_new_companies_are_listed_in_us_elevators_urls_toml():
    text = (SOURCES_DIR / "us_elevators_urls.toml").read_text(encoding="utf-8")
    for name in (
        "Frenchman Valley Coop",
        "Country Visions Cooperative",
        "Ursa Farmers Coop",
        "Michael Foods",
    ):
        assert name in text, name


def test_currency_rules_for_the_new_adapters():
    # None of the four boards states a currency — all locations are
    # in the US, so the country rule gives USD.
    for key in ("fvc", "country_visions", "ursa", "michael_foods"):
        assert currency_rules.currency_for_adapter(key) == "USD", key


def test_registry_adapter_functions_resolve():
    for key in ("fvc", "country_visions", "ursa", "michael_foods"):
        fn = source_registry._load_fetch_fn(source_registry.ADAPTERS[key])
        assert callable(fn), key
