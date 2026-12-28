"""Alerts are free (Adam Dec 28, 2026): no BidsPro silo gate on
/api/alerts routes. Price history stays BidsPro-gated."""

from app.api.routes.alerts import router as alerts_router
from app.api.routes.price_history import router as history_router


def _dep_names(router):
    return {
        getattr(dep.call, "__name__", "")
        for route in router.routes
        for dep in route.dependant.dependencies
    }


def test_alert_routes_have_no_silo_gate():
    # require_silo's dependency is named "_require".
    assert "_require" not in _dep_names(alerts_router)


def test_price_history_stays_gated():
    assert "_require" in _dep_names(history_router)
