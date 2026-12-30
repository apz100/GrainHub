"""TVC + Bunge Decatur tests (2026-12-29).

Tennessee Valley Commodities (Lawrenceburg, TN) posts its cash
bids on a public Bushel board (tnvalleyc.o.bushelsites.com) — the
only public bid board within ~50 mi of Lawrenceburg, where
GrainBids' first U.S. newsletter subscriber (John, TVC) had no
captured bids in range. One polite GET on 2026-12-29 returned 200
with a standard 7-column ``.cbmod`` widget (3 rows), so TVC is a
verified ``BUSHEL_SITES`` entry with a ``fetch_tvc()`` wrapper and
a ``tvc`` registry adapter. The fixture is the live widget HTML
captured that day (Corn 4.74/+0.30 Mar 27, Soybeans 12.99/+0.35
Jan 27, Wheat NEW CROP 27 5.47/-0.20 Jul 27, USD/bu).

Bunge Decatur, AL (~47 mi from Lawrenceburg) is the only other
public bid in that ring. The legacy ``bunge`` adapter stays
disabled — investigated 2026-12-29, its Canadian location URLs
are dead (301 to the /locations/ index; Hamilton 404). Decatur's
own page is live but uses the current bungeag.com tabbed template
(no Name column, "Cash" not "Cash Price"), which the generic
table path drops, so Decatur has a dedicated parser
(``_parse_decatur_html``) and adapter (``bunge_decatur``,
playwright mode). Its fixture is the live tab-pane HTML captured
2026-12-29 (Soybeans DEC @SF27 cash 13.3875, basis +0.7500). The
Soybean Meal pane is $/ton and is skipped by design.

No live fetching inside pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import bunge_source, bushel_source  # noqa: E402
from app.services.currency_rules import currency_for_adapter  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_tvc_registry_entry_is_verified() -> None:
    site = bushel_source.get_bushel_site("tvc")
    assert site.company == "Tennessee Valley Commodities"
    assert site.url == "https://tnvalleyc.o.bushelsites.com/cashbids.aspx"
    assert site.currency == "USD"
    assert site.default_location == "Lawrenceburg"
    assert site.location_labels == {"Lawrenceburg Grain Elevator": "Lawrenceburg"}
    assert site.verified is True


def test_tvc_adapter_registered() -> None:
    adapter = get_adapter("tvc")
    assert adapter.module == "bushel_source"
    assert adapter.function == "fetch_tvc"
    assert adapter.mode == "direct_dict"


def test_tvc_fixture_parses_three_rows() -> None:
    result = bushel_source.parse_bushel_html(
        _read("bushel_tvc_sample.html"),
        site=bushel_source.get_bushel_site("tvc"),
    )
    assert result["status"] == "ok"
    assert result["company"] == "Tennessee Valley Commodities"
    assert result["location"] == "Lawrenceburg"
    rows = {(r["commodity"], r["location"]): r for r in result["rows"]}
    assert len(rows) == 3
    corn = rows[("Corn", "Lawrenceburg")]
    assert corn["cash_price"] == 4.74
    assert corn["basis"] == 0.30
    assert corn["futures_month"] == "Mar 27 Corn"
    assert corn["currency"] == "USD"
    soy = rows[("Soybeans", "Lawrenceburg")]
    assert soy["cash_price"] == 12.99
    assert soy["basis"] == 0.35
    wheat = rows[("Wheat", "Lawrenceburg")]
    assert wheat["delivery_month"] == "NEW CROP 27"
    assert wheat["cash_price"] == 5.47
    assert wheat["basis"] == -0.20
    assert wheat["futures_month"] == "Jul 27 Wheat"


def test_bunge_decatur_adapter_registered() -> None:
    adapter = get_adapter("bunge_decatur")
    assert adapter.module == "bunge_source"
    assert adapter.function == "fetch_bunge_decatur"
    assert adapter.mode == "playwright"
    # Decatur states no currency; the country rule supplies USD.
    assert currency_for_adapter("bunge_decatur") == "USD"
    # The legacy Canadian adapter keeps its CA country rule.
    assert currency_for_adapter("bunge") == "CAD"


def test_bunge_decatur_fixture_parses_soybeans_only() -> None:
    df = bunge_source._parse_decatur_html(_read("bunge_decatur_sample.html"))
    assert len(df) == 1
    row = df.iloc[0]
    assert row["Location"] == "Bunge - Decatur AL"
    assert row["Name"] == "Soybeans"
    assert row["Delivery"] == "DEC"
    assert row["Futures Month"] == "Jan 2027"
    assert row["Futures Price"] == "12.6375"
    assert row["Basis"] == "0.7500"
    assert row["Bushel Cash Price"] == "13.3875"


def test_bunge_symbol_decode() -> None:
    assert bunge_source._futures_month_from_symbol("@SF27") == "Jan 2027"
    assert bunge_source._futures_month_from_symbol("@CZ26") == "Dec 2026"
    assert bunge_source._futures_month_from_symbol("not-a-symbol") == ""
    assert bunge_source._futures_month_from_symbol("") == ""
