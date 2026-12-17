from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

from app.api.routes.quotes import _quote_query, _serialize_export_row, export_quotes
from app.core.request_context import require_admin
from app.services.entitlements import SILO_LABELS


def test_quote_export_is_cme_safe_and_currency_labelled():
    price = SimpleNamespace(
        location="Windsor",
        source_name="ADM",
        price_kind="cash_bid",
        currency="cad",
        commodity_name="Soybeans",
        delivery_start=None,
        delivery_end=None,
        delivery_label="June 2027",
        futures_month="July 2027",
        futures_price=12.42,
        futures_change=0.05,
        basis=4.90,
        cash_price_bu=17.32,
        cash_price_mt=636.46,
        basis_change=0.02,
        cash_price_bu_change=0.03,
        cash_price_mt_change=1.10,
    )
    snapshot = SimpleNamespace(captured_at=datetime(2026, 12, 16, tzinfo=timezone.utc))

    row = _serialize_export_row((price, snapshot, object()), trucking_cost_bu=0.20, trucking_cost_mt=7.35)

    assert row["company_name"] == "ADM"
    assert row["delivery_point"] == "Windsor"
    assert row["currency"] == "CAD"
    assert row["futures_month"] == "July 2027"
    assert "futures_price" not in row
    assert "futures_change" not in row
    assert row["delivered_price_bu"] == 17.12


def test_quote_query_contains_standing_cash_bids_only():
    query = _quote_query(
        org_id=uuid.uuid4(),
        commodity="Corn",
        location=None,
        source_name=None,
        captured_date=None,
    )
    compiled = str(query.compile(compile_kwargs={"literal_binds": True}))
    assert "normalized_prices.price_kind = 'cash_bid'" in compiled
    assert "regional_average" not in compiled
    assert "trade" not in compiled


def test_bidspro_member_export_is_not_admin_only():
    dependency_calls = [
        dependency.call
        for dependency in export_quotes.__defaults__ or ()
        if hasattr(dependency, "call")
    ]
    # FastAPI stores Depends objects in defaults; the silo dependency
    # is a closure, while require_admin would be the function itself.
    assert require_admin not in dependency_calls
    assert SILO_LABELS["pro"] == "BidsPro"
