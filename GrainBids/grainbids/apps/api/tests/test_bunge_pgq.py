"""PGQ + Bunge Moose Jaw tests (non-AMS expansion, 2026-12-17).

Fixtures are trimmed recorded-live captures: PGQ Marché local
table (latest week Nov 16, 2026: corn 267, soybeans 618 $CA/t)
and SaskAgToday closing Dec 16, 2026 Bunge Moose Jaw board
(10 crops). No live fetching inside pytest.
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.platform.market_data.sources import bunge_moose_jaw_source as b  # noqa: E402
from app.platform.market_data.sources import pgq_source as p  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402
FIX = Path(__file__).resolve().parent / "fixtures"

def test_registered():
    assert get_adapter("pgq").function == "fetch_pgq"
    assert get_adapter("bunge_moose_jaw").function == "fetch_bunge_moose_jaw"

def test_pgq_latest_week():
    r = p.parse_pgq_html((FIX / "pgq_sample.html").read_text())
    assert r["status"] == "ok" and len(r["rows"]) == 2
    by = {x["commodity"]: x for x in r["rows"]}
    assert by["Corn"]["cash_price_mt"] == 267 and by["Corn"]["basis"] == 2.35
    assert by["Soybeans"]["cash_price_mt"] == 618 and by["Soybeans"]["basis"] == 4.59
    assert all(x["price_kind"] == "regional_average" and x["currency"] == "CAD" for x in r["rows"])

def test_pgq_no_table_unsupported():
    assert p.parse_pgq_html("<html></html>")["status"] == "unsupported"

def test_bunge_moose_jaw_board():
    r = b.parse_bunge_moose_jaw_html((FIX / "bunge_moose_jaw_sample.html").read_text())
    assert r["status"] == "ok" and len(r["rows"]) == 10
    by = {x["commodity"]: x for x in r["rows"]}
    assert by["Canola"]["cash_price_mt"] == 682.83 and by["Canola"]["change"] == 7.3
    assert by["Wheat — CWRS"]["change"] == -0.39  # 39 cents, not dollars
    assert all(x["price_kind"] == "posted_cash" and x["location"] == "Moose Jaw" for x in r["rows"])

def test_bunge_index_discovery():
    idx = '<a href="/grain-prices/closing-grain-prices-wednesday-december-16-13139269">Closing grain prices Wednesday, December 16</a>'
    assert b.latest_article_url(idx).endswith("13139269")
    assert b.latest_article_url("<html></html>") is None
