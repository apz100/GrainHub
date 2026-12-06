"""Scraped futures strip tests.

The parsers are pure (HTML in, quotes out) and run on fixtures —
no network, no browser. The three table fixtures are SYNTHETIC,
modelled on the table structures the search index returned for the
real pages (CME Month|Last|Change with tick notation, a generic
Month|Last|Change table with dash notation, a generic
Contract/Last/Change table for FMN); the live ingestion runs
replace them with real recorded snapshots when the parsers are
fixed against real HTML. Two fixtures ARE real: the Investing.com
Cloudflare challenge page recorded by run 47459462143, and the
Barchart.com corn page recorded by run 47464801374.

The route tests use real SQLite + a ``get_db`` override, the same
pattern as ``test_futures_strip.py``. The route reads the scraped
cache only and never imports the fetcher, so no route test can
launch a browser.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.api.routes.futures as futures_route  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.jobs import warm_research_cache  # noqa: E402
from app.models.research_cache import ResearchCacheEntry  # noqa: E402
from app.platform.market_data.sources import ams_source  # noqa: E402
from app.platform.market_data.sources import futures_scrape_source as scrape  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FROZEN = date(2026, 12, 4)


class _FrozenDate(date):
    @classmethod
    def today(cls):
        return FROZEN


# ---------------------------------------------------------------- prices


def test_parse_cme_tick_notation() -> None:
    assert scrape.parse_cme_tick("625'2") == 625.25
    assert scrape.parse_cme_tick("-0'4") == -0.5
    assert scrape.parse_cme_tick("+3'0") == 3.0
    assert scrape.parse_cme_tick("474'6") == 474.75
    assert scrape.parse_cme_tick("-0'4 (-0.08%)") == -0.5
    assert scrape.parse_cme_tick("+5-6") == 5.75  # dash form is also read
    assert scrape.parse_cme_tick("439-6") == 439.75
    assert scrape.parse_cme_tick("+6-2") == 6.25


def test_parse_plain_decimals_and_unch() -> None:
    assert scrape.parse_cme_tick("451.50") == 451.5
    assert scrape.parse_cme_tick("350.40") == 350.4
    assert scrape.parse_cme_tick("UNCH") == 0.0
    assert scrape.parse_cme_tick("UNCH (UNCH)") == 0.0
    assert scrape.parse_cme_tick("-") is None
    assert scrape.parse_cme_tick("") is None
    assert scrape.parse_cme_tick("n/a") is None


def test_parse_price_converts_dollars_to_cents() -> None:
    # Grains/oil are stored in cents; a $ quote converts.
    assert scrape.parse_price("$4.50", unit="cents/bushel") == 450.0
    assert scrape.parse_price("$0.5895", unit="cents/pound") == 58.95
    # Meal is stored in $/short ton: never converted.
    assert scrape.parse_price("$350.40", unit="$/short ton") == 350.4
    assert scrape.parse_price("350.40", unit="$/short ton") == 350.4
    # A plain cents quote is untouched.
    assert scrape.parse_price("450.00", unit="cents/bushel") == 450.0


def test_parse_month_label() -> None:
    assert scrape.parse_month_label("DEC 2026 KEZ6") == (12, 2026)
    assert scrape.parse_month_label("Dec 26") == (12, 2026)
    assert scrape.parse_month_label("Mar 2027") == (3, 2027)
    assert scrape.parse_month_label("Jul 2028") == (7, 2028)
    assert scrape.parse_month_label("Cash") is None
    assert scrape.parse_month_label("Dec 26 Corn") == (12, 2026)


def test_symbol_for() -> None:
    assert scrape.symbol_for("ZC", 12, 2026) == "ZCZ26"
    assert scrape.symbol_for("MWE", 3, 2027) == "MWEH27"
    assert scrape.symbol_for("ZM", 1, 2027) == "ZMF27"
    assert scrape.symbol_for("ZL", 10, 2027) == "ZLV27"


# ---------------------------------------------------------------- tables


def test_parse_cme_style_table() -> None:
    html = (FIXTURES / "scrape_cme_corn_synthetic.html").read_text(encoding="utf-8")
    quotes = scrape.parse_quotes_table(html, root="ZC", unit="cents/bushel")
    assert quotes == {
        "ZCZ26": {"price": 450.0, "change": 1.25},
        "ZCH27": {"price": 465.5, "change": 2.0},
        "ZCK27": {"price": 474.75, "change": 0.0},  # UNCH -> 0.0
    }
    # The JUL row has no price ("-") and is skipped, not invented.
    assert "ZCN27" not in quotes


def test_parse_marketplace_style_table_skips_cash() -> None:
    html = (FIXTURES / "scrape_marketplace_corn_synthetic.html").read_text(encoding="utf-8")
    quotes = scrape.parse_quotes_table(html, root="ZC", unit="cents/bushel")
    assert quotes == {
        "ZCZ26": {"price": 439.75, "change": 5.75},
        "ZCH27": {"price": 456.5, "change": 6.25},
        "ZCZ27": {"price": 484.5, "change": 4.75},
    }
    assert not any(symbol.startswith("CASH") for symbol in quotes)


def test_parse_fmn_style_table_uses_commodity_words() -> None:
    html = (FIXTURES / "scrape_fmn_synthetic.html").read_text(encoding="utf-8")
    corn = scrape.parse_quotes_table(html, root="ZC", unit="cents/bushel", commodity_words=("corn",))
    assert corn == {
        "ZCZ26": {"price": 450.0, "change": 1.25},
        "ZCH27": {"price": 465.5, "change": 2.0},
    }
    # The soybeans row is not a corn quote.
    assert "ZCK27" not in corn
    soy = scrape.parse_quotes_table(html, root="ZS", unit="cents/bushel", commodity_words=("soybeans",))
    assert soy == {"ZSK27": {"price": 1243.0, "change": 4.0}}


def test_parse_table_without_last_header_is_skipped() -> None:
    html = "<html><body><table><tr><th>Month</th><th>Volume</th></tr><tr><td>Dec 2026</td><td>1,000</td></tr></table></body></html>"
    assert scrape.parse_quotes_table(html, root="ZC", unit="cents/bushel") == {}


def test_parse_front_month_price() -> None:
    html = '<html><body><div data-field="regularMarketPrice">450.25</div></body></html>'
    assert scrape.parse_front_month_price(html, unit="cents/bushel") == 450.25
    html = "<html><body><p>Last 451.50</p><p>Change +1.25</p></body></html>"
    assert scrape.parse_front_month_price(html, unit="cents/bushel") == 451.5
    html = "<html><body><p>No quotes here</p></body></html>"
    assert scrape.parse_front_month_price(html, unit="cents/bushel") is None


# ---------------------------------------------------------------- merge


def _result(source: str, quotes: dict) -> dict:
    return {"source": source, "url": f"https://example.com/{source}", "quotes": quotes, "notes": []}


def test_merge_agreeing_sources_no_disagreement() -> None:
    merged, disagreements, _notes = scrape.merge_quotes(
        [
            _result("CME", {"ZCZ26": {"price": 450.0, "change": 1.25}}),
            _result("Barchart", {"ZCZ26": {"price": 450.0, "change": 1.25}}),
        ]
    )
    assert merged["ZCZ26"] == {"price": 450.0, "change": 1.25, "source": "CME"}
    assert disagreements == []


def test_merge_disagreement_records_and_cme_wins() -> None:
    merged, disagreements, _notes = scrape.merge_quotes(
        [
            _result("CME", {"ZCZ26": {"price": 450.0, "change": 1.25}}),
            _result("Barchart", {"ZCZ26": {"price": 460.0, "change": 6.0}}),
        ]
    )
    assert merged["ZCZ26"]["price"] == 450.0
    assert merged["ZCZ26"]["source"] == "CME"
    assert disagreements == [
        {
            "symbol": "ZCZ26",
            "served": {"source": "CME", "price": 450.0},
            "other": {"source": "Barchart", "price": 460.0},
        }
    ]


def test_merge_small_difference_is_not_a_disagreement() -> None:
    # 451 vs 450 is 0.22% — inside the 0.5% tolerance.
    _merged, disagreements, _notes = scrape.merge_quotes(
        [
            _result("CME", {"ZCZ26": {"price": 450.0, "change": 1.25}}),
            _result("FMN", {"ZCZ26": {"price": 451.0, "change": 2.0}}),
        ]
    )
    assert disagreements == []


def test_merge_empty_results() -> None:
    merged, disagreements, _notes = scrape.merge_quotes([])
    assert merged == {}
    assert disagreements == []


def test_merge_priority_fmn_beats_investing_cme_beats_fmn() -> None:
    # Investing.com sits last in the chain (Cloudflare challenges
    # it from the runner); FMN beats it, CME beats FMN.
    merged, disagreements, _notes = scrape.merge_quotes(
        [
            _result("Investing.com", {"ZCZ26": {"price": 450.0, "change": 1.25}}),
            _result("FMN", {"ZCZ26": {"price": 440.0, "change": 1.0}}),
        ]
    )
    assert merged["ZCZ26"]["source"] == "FMN"
    assert merged["ZCZ26"]["price"] == 440.0
    assert len(disagreements) == 1  # 440 vs 450 is 2.2%, past the 0.5% tolerance
    merged, disagreements, _notes = scrape.merge_quotes(
        [
            _result("FMN", {"ZCZ26": {"price": 440.0, "change": 1.0}}),
            _result("CME", {"ZCZ26": {"price": 442.0, "change": 2.0}}),
        ]
    )
    assert merged["ZCZ26"]["source"] == "CME"
    assert merged["ZCZ26"]["price"] == 442.0
    assert disagreements == []  # 440 vs 442 is 0.45%, inside tolerance


def test_merge_mwe_marketplace_beats_fmn() -> None:
    # FMN's HRS feed is stale (Mar 2027 reads 638.0 while Marketplace,
    # Barchart and AMS agree ~643.5). For MWE only, Marketplace
    # outranks FMN — Adam's call, 2026-12-05.
    merged, disagreements, _notes = scrape.merge_quotes(
        [
            _result("FMN", {"MWEH27": {"price": 638.0, "change": 0.0}}),
            _result("Marketplace", {"MWEH27": {"price": 643.5, "change": 4.25}}),
            _result("Barchart", {"MWEH27": {"price": 643.5, "change": 4.25}}),
        ]
    )
    assert merged["MWEH27"]["source"] == "Marketplace"
    assert merged["MWEH27"]["price"] == 643.5
    assert len(disagreements) == 1  # FMN 638.0 vs served 643.5 is 0.86%, past tolerance
    # Non-MWE symbols keep the global order: FMN still beats Marketplace on corn.
    merged, _disagreements, _notes = scrape.merge_quotes(
        [
            _result("Marketplace", {"ZCZ26": {"price": 446.0, "change": 1.0}}),
            _result("FMN", {"ZCZ26": {"price": 444.0, "change": 1.0}}),
        ]
    )
    assert merged["ZCZ26"]["source"] == "FMN"
    assert merged["ZCZ26"]["price"] == 444.0


def test_front_month_symbol() -> None:
    assert scrape._front_month_symbol("ZC", (3, 5, 7, 9, 12), date(2026, 12, 4)) == "ZCZ26"
    assert scrape._front_month_symbol("ZS", (1, 3, 5, 7, 8, 9, 11), date(2026, 12, 4)) == "ZSF27"
    assert scrape._front_month_symbol("ZM", (1, 3, 5, 7, 8, 9, 10, 12), date(2026, 12, 4)) == "ZMZ26"


def test_investing_slugs_have_no_us_prefix() -> None:
    # us-corn-futures 404s live (run 47459462143); the real slugs
    # have no "us-" prefix. All eight commodities must be mapped.
    slugs = scrape._INVESTING_SLUGS
    assert set(slugs) == {"ZC", "ZS", "ZW", "KE", "MWE", "ZM", "ZL", "ZO"}
    assert all(not slug.startswith("us-") for slug in slugs.values())
    assert slugs["ZC"] == "corn-futures"
    assert slugs["ZS"] == "soybeans-futures"


def test_real_challenge_page_parses_to_nothing() -> None:
    # The Cloudflare challenge page Investing.com served the
    # runner (run 47459462143, recorded verbatim): it must be
    # detected as a challenge and must never yield a price.
    html = (FIXTURES / "scrape_investing_challenge_real.html").read_text(encoding="utf-8")
    assert scrape._looks_like_challenge(html) is True
    assert scrape.parse_front_month_price(html, unit="cents_per_bushel") is None
    assert scrape.parse_quotes_table(html, root="ZS", unit="cents_per_bushel") == {}


def test_looks_like_challenge_false_on_real_table_page() -> None:
    # The word "cloudflare" alone appears on real pages (the
    # Investing.com 404 page has it) — it must NOT flag a page.
    html = (FIXTURES / "scrape_cme_corn_synthetic.html").read_text(encoding="utf-8")
    assert scrape._looks_like_challenge(html) is False
    assert scrape._looks_like_challenge("<html><body>Powered by Cloudflare</body></html>") is False


def test_looks_like_challenge_title_based() -> None:
    # Barchart's quote pages contain the word "captcha" in a
    # script, but their title is a real quote title — not a
    # challenge (verified on the run 47464801374 snapshot).
    html = (FIXTURES / "scrape_barchart_zc_real.html").read_text(encoding="utf-8")
    assert scrape._looks_like_challenge(html) is False
    assert scrape._looks_like_challenge(
        "<html><head><title>Just a moment...</title></head><body>x</body></html>"
    ) is True


def test_parse_barchart_real_page() -> None:
    # The Barchart.com corn page recorded by run 47464801374:
    # its related-contracts table holds every commodity's front
    # month (Symbol/Latest/Change, dash notation with an "s"
    # settlement flag). Minneapolis wheat is quoted in dollars
    # (6.4350 -> 643.50 cents) and its change too (-0.0625 ->
    # -6.25). Contracts outside the strip (mini corn, rough
    # rice, canola, KC spring) are skipped.
    html = (FIXTURES / "scrape_barchart_zc_real.html").read_text(encoding="utf-8")
    quotes = scrape.parse_quotes_table(html, root="ZC", unit="cents/bushel")
    assert quotes["ZCZ26"] == {"price": 444.5, "change": -5.5}
    assert quotes["ZSF27"] == {"price": 1258.0, "change": -4.0}
    assert quotes["ZMF27"] == {"price": 350.1, "change": -2.8}
    assert quotes["ZLF27"] == {"price": 59.38, "change": -0.57}
    assert quotes["ZWH27"] == {"price": 584.5, "change": -5.0}
    assert quotes["KEH27"] == {"price": 627.0, "change": -6.25}
    assert quotes["MWEH27"] == {"price": 643.5, "change": -6.25}
    assert quotes["ZOH27"] == {"price": 380.25, "change": 0.25}
    assert "KWH27" not in quotes  # KC spring — no root in the strip
    assert "ZRF27" not in quotes  # rough rice
    assert "RSF27" not in quotes  # canola
    assert "XNH27" not in quotes  # mini corn


def test_parse_fmn_404_real_page() -> None:
    # The FMN page recorded by run 47464801374 is a 404 ("Page
    # Not Found" on the Ontario white-label host): no quotes
    # table, no prices, and not a bot challenge either.
    html = (FIXTURES / "scrape_fmn_404_real.html").read_text(encoding="utf-8")
    assert scrape._looks_like_challenge(html) is False
    for root, unit in (
        ("ZC", "cents/bushel"), ("ZS", "cents/bushel"), ("ZW", "cents/bushel"),
        ("ZM", "$/short ton"), ("ZL", "cents/pound"), ("ZO", "cents/bushel"),
    ):
        assert scrape.parse_quotes_table(html, root=root, unit=unit) == {}


def test_parse_symbol() -> None:
    assert scrape.parse_symbol("ZCZ26") == ("ZC", 12, 2026)
    assert scrape.parse_symbol("MWH27") == ("MWE", 3, 2027)
    assert scrape.parse_symbol("ZSF27") == ("ZS", 1, 2027)
    assert scrape.parse_symbol("XNH27") is None
    assert scrape.parse_symbol("Dec 26") is None
    assert scrape.parse_symbol("") is None


class _StubPage:
    """A Playwright page stand-in that records goto calls."""

    def __init__(self, html: str = "<html></html>") -> None:
        self.gotos: list[str] = []
        self._html = html

    def goto(self, url: str, **kwargs: object) -> None:
        self.gotos.append(url)

    def wait_for_load_state(self, *args: object, **kwargs: object) -> None:
        return None

    def wait_for_timeout(self, *args: object, **kwargs: object) -> None:
        return None

    def content(self) -> str:
        return self._html


def test_fetch_fmn_retries_thin_first_parse() -> None:
    # The FMN quoteboard populates its tables by JavaScript after
    # load: a first parse that comes back thin (< 20 contracts)
    # is re-read after 5 s and the fuller result kept. A stub
    # page serving a thin page first (only the corn table) and
    # the full recorded page second must end with the full 55.
    import time

    full = (FIXTURES / "scrape_fmn_quotes_real.html").read_text(encoding="utf-8")
    thin = full[: full.index("Hard Red Spring Wheat")]
    assert len(scrape._fmn_quotes_from_html(thin)) < 20

    class _SequencedPage(_StubPage):
        def __init__(self, pages: list[str]) -> None:
            super().__init__(pages[0])
            self._pages = pages
            self._calls = 0

        def content(self) -> str:
            html = self._pages[min(self._calls, len(self._pages) - 1)]
            self._calls += 1
            return html

    result = scrape._fetch_fmn(_SequencedPage([thin, full]), deadline=time.monotonic() + 60)
    assert len(result[0]["quotes"]) == 55
    assert result[0]["quotes"]["ZSF27"] == {"price": 1258.0, "change": -4.0}


def test_fetch_fmn_real_page() -> None:
    # The FMN quotes page recorded by run 47469225933: each
    # commodity's table is attributed by its "<Name> All Futures"
    # section heading (corn 13 months, HRW 14, soybeans 23, HRS
    # 5 — the full listed curves, not just the front month). The
    # nested template tables with no heading are skipped, so the
    # Dec-2004-corn-at--400 mis-parse from run 47469225933 is
    # gone: no 2004 symbols, no negative prices anywhere.
    import time

    html = (FIXTURES / "scrape_fmn_quotes_real.html").read_text(encoding="utf-8")
    result = scrape._fetch_fmn(_StubPage(html), deadline=time.monotonic() + 60)
    quotes = result[0]["quotes"]
    assert len(quotes) == 55
    assert quotes["ZCZ26"] == {"price": 444.5, "change": -5.5}
    assert quotes["ZCH27"] == {"price": 460.25, "change": -4.75}
    assert quotes["ZCZ29"] == {"price": 499.25, "change": -4.0}
    assert quotes["ZSF27"] == {"price": 1258.0, "change": -4.0}
    assert quotes["ZSX30"] == {"price": 1136.0, "change": -9.0}
    assert quotes["KEH27"] == {"price": 627.0, "change": -6.25}
    assert quotes["MWEH27"] == {"price": 638.0, "change": 0.0}
    assert not any(sym.endswith("04") for sym in quotes)
    assert not any(v["price"] is not None and v["price"] < 0 for v in quotes.values())
    # FMN has no meal, oil, oats or SRW sections on this page.
    assert not any(sym.startswith("ZM") for sym in quotes)
    assert not any(sym.startswith("ZL") for sym in quotes)
    assert not any(sym.startswith("ZO") for sym in quotes)
    assert not any(sym.startswith("ZW") for sym in quotes)


def test_fetch_cme_stops_when_budget_is_gone() -> None:
    # A fetcher whose deadline already passed must not load a
    # single page — run 47459462143 proved a slow early source
    # can starve every later source in the chain.
    import time

    page = _StubPage()
    results = scrape._fetch_cme(page, deadline=time.monotonic() - 1.0)
    assert results == []
    assert page.gotos == []


# ---------------------------------------------------------------- horizon


def test_contracts_in_horizon_december_2026() -> None:
    corn = futures_route.contracts_in_horizon("ZC", (3, 5, 7, 9, 12), FROZEN)
    assert [c["symbol"] for c in corn] == [
        "ZCZ26", "ZCH27", "ZCK27", "ZCN27", "ZCU27", "ZCZ27", "ZCH28",
    ]
    soy = futures_route.contracts_in_horizon("ZS", (1, 3, 5, 7, 8, 9, 11), FROZEN)
    assert [c["symbol"] for c in soy] == [
        "ZSF27", "ZSH27", "ZSK27", "ZSN27", "ZSQ27", "ZSU27", "ZSX27", "ZSF28", "ZSH28",
    ]
    meal = futures_route.contracts_in_horizon("ZM", (1, 3, 5, 7, 8, 9, 10, 12), FROZEN)
    assert [c["symbol"] for c in meal] == [
        "ZMZ26", "ZMF27", "ZMH27", "ZMK27", "ZMN27", "ZMQ27", "ZMU27", "ZMV27", "ZMZ27", "ZMF28", "ZMH28",
    ]
    assert all(c["price"] is None and c["source"] is None for c in corn)


# ---------------------------------------------------------------- route


def _session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["research_cache_entries"].create(bind=engine)
    return Session(bind=engine)


def _client(session: Session) -> TestClient:
    app = FastAPI()
    app.include_router(futures_route.router)
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


def _seed(session: Session, dataset: str, payload: dict, *, age_hours: float = 0) -> None:
    entry = ResearchCacheEntry(
        dataset=dataset,
        cache_key="latest",
        payload=payload,
        source=payload.get("source") or "test",
        fetched_at=datetime.now(timezone.utc) - timedelta(hours=age_hours),
    )
    session.add(entry)
    session.commit()


def _scraped_payload() -> dict:
    return {
        "as_of": "2026-12-04",
        "sources": ["CME", "Barchart"],
        "source": "CME, Barchart",
        "rows": [
            {
                "exchange": "CBOT",
                "commodity": "Corn",
                "contracts": [
                    {"month": 12, "year": 2026, "contract_month": "Dec 2026", "price": 450.0, "change": 1.25, "source": "CME"},
                    {"month": 3, "year": 2027, "contract_month": "Mar 2027", "price": 465.5, "change": 2.0, "source": "CME"},
                    {"month": 5, "year": 2027, "contract_month": "May 2027", "price": 474.75, "change": 0.0, "source": "Barchart"},
                ],
            },
            {
                "exchange": "CBOT",
                "commodity": "Soybean Meal",
                "contracts": [
                    {"month": 1, "year": 2027, "contract_month": "Jan 2027", "price": 350.4, "change": -2.5, "source": "CME"},
                ],
            },
            {
                "exchange": "CBOT",
                "commodity": "Soybean Oil",
                "contracts": [
                    {"month": 1, "year": 2027, "contract_month": "Jan 2027", "price": 58.95, "change": -0.42, "source": "CME"},
                ],
            },
        ],
        "disagreements": [],
        "notes": ["CME: 5 contracts"],
    }


def _iowa_payload() -> dict:
    text = (FIXTURES / "ams_2850_sample.txt").read_text(encoding="utf-8")
    parsed = ams_source.parse_futures_settlements(text)
    return {
        "as_of": parsed["as_of"],
        "source": "USDA AMS Iowa Daily Cash Grain Bids (ams_2850)",
        "source_report": "ams_iowa",
        "rows": parsed["rows"],
    }


def test_strip_serves_scraped_cache_with_sources(monkeypatch) -> None:
    session = _session()
    try:
        _seed(session, "scraped_futures_strip", _scraped_payload())
        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        payload = _client(session).get("/api/futures/strip").json()
        assert payload["available"] is True
        assert payload["feed_status"] == "scraped"
        assert payload["sources"] == ["CME", "Barchart"]
        assert payload["source"] == "CME, Barchart"
        assert payload["as_of"] == "2026-12-04"
        assert "10-15 min" in payload["delay"]
        assert "NOT licensed" in payload["note"]
        assert payload["disagreements"] == []

        by_label = {block["commodity"]: block for block in payload["commodities"]}
        assert list(by_label) == [
            "Corn", "Soybeans", "Wheat (SRW)", "Wheat (HRW)", "Wheat (HRS)",
            "Soybean Meal", "Soybean Oil", "Oats",
        ]
        corn = by_label["Corn"]["contracts"]
        assert len(corn) == 7  # 16-month horizon, not the AMS front 5
        assert [(c["symbol"], c["price"], c["source"]) for c in corn[:3]] == [
            ("ZCZ26", 450.0, "CME"),
            ("ZCH27", 465.5, "CME"),
            ("ZCK27", 474.75, "Barchart"),
        ]
        assert corn[0]["change"] == 1.25
        assert corn[0]["settle"] == 450.0
        assert all(c["price"] is None for c in corn[3:])
        meal = by_label["Soybean Meal"]["contracts"]
        assert len(meal) == 11
        assert meal[0]["symbol"] == "ZMZ26"  # Dec 2026, no quote in the payload
        assert meal[0]["price"] is None
        assert meal[1] == {
            "symbol": "ZMF27", "contract_month": "Jan 2027", "month_code": "F",
            "year": 2027, "price": 350.4, "change": -2.5, "settle": 350.4,
            "as_of": "2026-12-04", "source": "CME",
        }
        assert by_label["Soybean Meal"]["unit"] == "$/short ton"
        oil = by_label["Soybean Oil"]["contracts"]
        assert len(oil) == 11
        assert oil[0]["symbol"] == "ZLZ26"  # Dec 2026, no quote in the payload
        assert oil[0]["price"] is None
        assert oil[1]["price"] == 58.95
        assert oil[1]["source"] == "CME"
        assert by_label["Soybean Oil"]["unit"] == "cents/pound"
        assert all(c["price"] is None for c in by_label["Soybeans"]["contracts"])
    finally:
        session.close()


def test_strip_lists_disagreements_in_note(monkeypatch) -> None:
    session = _session()
    try:
        payload = _scraped_payload()
        payload["disagreements"] = [
            {"symbol": "ZCZ26", "served": {"source": "CME", "price": 450.0},
             "other": {"source": "Barchart", "price": 460.0}}
        ]
        _seed(session, "scraped_futures_strip", payload)
        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        result = _client(session).get("/api/futures/strip").json()
        assert len(result["disagreements"]) == 1
        assert result["disagreements"][0]["symbol"] == "ZCZ26"
        assert "disagreed" in result["note"]
    finally:
        session.close()


def test_strip_falls_back_to_ams_when_scrape_empty(monkeypatch) -> None:
    session = _session()
    try:
        # A scraped row with no contracts at all counts as empty.
        _seed(session, "scraped_futures_strip", {"as_of": "2026-12-04", "sources": [], "rows": [], "disagreements": []})
        _seed(session, "ams_futures_settlements", _iowa_payload())
        monkeypatch.setattr(
            futures_route, "fetch_ams_futures_settlements",
            lambda: (_ for _ in ()).throw(AssertionError("AMS cache hit must not fetch")),
        )
        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        payload = _client(session).get("/api/futures/strip").json()
        assert payload["available"] is True
        assert payload["feed_status"] == "ams_eod"
        assert payload["as_of"] == "2026-11-24"
        by_label = {block["commodity"]: block for block in payload["commodities"]}
        corn = by_label["Corn"]["contracts"]
        assert [(c["symbol"], c["price"]) for c in corn] == [
            ("ZCZ26", 434.00), ("ZCH27", 450.25), ("ZCK27", 459.75),
            ("ZCN27", 467.75), ("ZCU27", 465.25), ("ZCZ27", 479.75), ("ZCH28", 493.50),
        ]
        # Meal/oil are not in the AMS block: null across the horizon.
        assert len(by_label["Soybean Meal"]["contracts"]) == 11
        assert all(c["price"] is None for c in by_label["Soybean Meal"]["contracts"])
        assert all(c["price"] is None for c in by_label["Soybean Oil"]["contracts"])
    finally:
        session.close()


def test_strip_degrades_to_nulls_when_both_feeds_fail(monkeypatch) -> None:
    session = _session()
    try:
        monkeypatch.setattr(
            futures_route, "fetch_ams_futures_settlements",
            lambda: (_ for _ in ()).throw(RuntimeError("ams.usda.gov down")),
        )
        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        payload = _client(session).get("/api/futures/strip").json()
        assert payload["available"] is False
        assert payload["feed_status"] == "ams_unavailable"
        assert payload["as_of"] is None
        assert payload["source"] is None
        assert "temporarily unavailable" in payload["note"]
        expected_counts = {
            "Corn": 7, "Soybeans": 9, "Wheat (SRW)": 7, "Wheat (HRW)": 7,
            "Wheat (HRS)": 7, "Soybean Meal": 11, "Soybean Oil": 11, "Oats": 7,
        }
        for block in payload["commodities"]:
            assert len(block["contracts"]) == expected_counts[block["commodity"]]
            assert all(c["price"] is None for c in block["contracts"])
    finally:
        session.close()


def test_strip_serves_stale_scraped_when_fetch_fails(monkeypatch) -> None:
    session = _session()
    try:
        _seed(session, "scraped_futures_strip", _scraped_payload(), age_hours=48)
        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        payload = _client(session).get("/api/futures/strip").json()
        assert payload["available"] is True
        assert payload["feed_status"] == "scraped"
        assert payload["cache_state"] == "stale"
        assert payload["as_of"] == "2026-12-04"
        assert payload["commodities"][0]["contracts"][0]["price"] == 450.0
    finally:
        session.close()


# ---------------------------------------------------------------- warmup


def test_warmup_targets_end_with_scraped_last() -> None:
    targets = warm_research_cache.build_targets(None, 2026, dry_run=True)
    assert targets[-1].dataset == "scraped_futures_strip"
    assert targets[-1].cache_key == "latest"
    assert targets[-1].source == "Public quotes pages (scraped)"
    assert targets[-1].fetcher is warm_research_cache.fetch_scraped_futures_strip
    datasets = [target.dataset for target in targets]
    assert datasets.index("ams_futures_settlements") < datasets.index("scraped_futures_strip")


# ---------------------------------------------------------------- AgWeb


def test_parse_short_date() -> None:
    assert scrape._parse_short_date("09/25/26") == date(2026, 9, 25)
    assert scrape._parse_short_date("09/25/2026") == date(2026, 9, 25)
    assert scrape._parse_short_date("Sep 25, 2026") == date(2026, 9, 25)
    assert scrape._parse_short_date("25 Sep 2026") == date(2026, 9, 25)
    assert scrape._parse_short_date("2026-09-25") == date(2026, 9, 25)
    assert scrape._parse_short_date("16:40:24 CT 03 Dec 2026") == date(2026, 12, 3)
    assert scrape._parse_short_date("no date here") is None
    assert scrape._parse_short_date("") is None
    assert scrape._parse_short_date("13/40/26") is None  # impossible month/day


def test_parse_quotes_table_with_trade_date_column() -> None:
    html = (FIXTURES / "scrape_agweb_corn_synthetic.html").read_text(encoding="utf-8")
    quotes = scrape.parse_quotes_table(
        html, root="ZC", unit="cents/bushel", include_trade_date=True
    )
    assert len(quotes) == 13
    assert quotes["ZCZ26"] == {"price": 444.5, "change": 5.75, "trade_date": "2026-12-04"}
    assert quotes["ZCH27"] == {"price": 460.25, "change": 6.25, "trade_date": "2026-12-04"}
    # The Dec 2029 row carries the stale trade date observed Dec 4.
    assert quotes["ZCZ29"] == {"price": 498.5, "change": 2.75, "trade_date": "2026-09-25"}
    # Off by default: the CME fixture's "Updated" column must not
    # change the existing exact-dict assertions.
    plain = scrape.parse_quotes_table(html, root="ZC", unit="cents/bushel")
    assert plain["ZCZ26"] == {"price": 444.5, "change": 5.75}
    assert "trade_date" not in plain["ZCZ26"]


def test_agweb_discover_urls_from_index() -> None:
    html = (FIXTURES / "scrape_agweb_index_synthetic.html").read_text(encoding="utf-8")
    urls = scrape._agweb_discover_urls(html)
    assert urls == {
        "ZC": "https://www.agweb.com/markets/futures/corn-price",
        "ZS": "https://www.agweb.com/markets/futures/soybeans-price",
        "ZW": "https://www.agweb.com/markets/futures/chicago-wheat-price",
        "KE": "https://www.agweb.com/markets/futures/kc-wheat-price",
        "MWE": "https://www.agweb.com/markets/futures/minn-wheat-price",
        "ZM": "https://www.agweb.com/markets/futures/soybean-meal-price",
        "ZL": "https://www.agweb.com/markets/futures/soybean-oil-price",
        "ZO": "https://www.agweb.com/markets/futures/oats-price",
    }
    # The "All Futures" index link and the news article link are ignored.
    assert len(urls) == 8


def test_drop_stale_dated_quotes() -> None:
    quotes = {
        "ZCZ26": {"price": 444.5, "change": 5.75, "trade_date": "2026-12-04"},
        "ZCH27": {"price": 460.25, "change": 6.25, "trade_date": "2026-12-03"},
        "ZCZ29": {"price": 498.5, "change": 2.75, "trade_date": "2026-09-25"},
        "ZCZ28": {"price": 516.25, "change": 2.5},  # no date: kept
    }
    kept, notes = scrape._drop_stale_dated_quotes(quotes, source_label="AgWeb Corn")
    assert set(kept) == {"ZCZ26", "ZCH27", "ZCZ28"}
    assert len(notes) == 1
    assert "ZCZ29 (2026-09-25)" in notes[0]
    # Nothing dated at all: nothing dropped, no note.
    kept2, notes2 = scrape._drop_stale_dated_quotes(
        {"ZCZ26": {"price": 444.5, "change": 5.75}}, source_label="AgWeb Corn"
    )
    assert kept2 == {"ZCZ26": {"price": 444.5, "change": 5.75}}
    assert notes2 == []


class _UrlMapPage(_StubPage):
    """A stub page serving different HTML per URL substring."""

    def __init__(self, pages_by_url: dict[str, str]) -> None:
        super().__init__("<html></html>")
        self._pages_by_url = pages_by_url
        self._current = "<html></html>"
        self._last_url = ""

    def goto(self, url: str, **kwargs: object) -> None:
        super().goto(url, **kwargs)
        self._last_url = url
        for key, html in self._pages_by_url.items():
            if key in url:
                self._current = html
                return
        self._current = "<html></html>"

    def reload(self, **kwargs: object) -> None:
        return None

    def content(self) -> str:
        return self._current


def test_fetch_agweb_drops_stale_row(monkeypatch) -> None:
    # The index discovers all eight URLs; only corn has a
    # fixture, so the other commodities parse nothing. The stale
    # Dec 2029 corn row must be dropped, with a note naming it.
    import time

    monkeypatch.setattr(scrape.time, "sleep", lambda *_: None)
    index = (FIXTURES / "scrape_agweb_index_synthetic.html").read_text(encoding="utf-8")
    corn = (FIXTURES / "scrape_agweb_corn_synthetic.html").read_text(encoding="utf-8")
    page = _UrlMapPage({"corn-price": corn, "markets/futures": index})
    result = scrape._fetch_agweb(page, deadline=time.monotonic() + 60)
    assert len(result) == 1
    assert result[0]["source"] == "AgWeb"
    quotes = result[0]["quotes"]
    assert len(quotes) == 12  # 13 corn rows minus the stale Dec 2029
    assert quotes["ZCZ26"] == {"price": 444.5, "change": 5.75, "trade_date": "2026-12-04"}
    assert "ZCZ29" not in quotes
    assert any("discovered 8" in note for note in result[0]["notes"])
    assert any("ZCZ29 (2026-09-25)" in note for note in result[0]["notes"])
    assert page.gotos[0] == "https://www.agweb.com/markets/futures"
    assert any("corn-price" in url for url in page.gotos)


def test_fetch_agweb_retries_thin_first_parse(monkeypatch) -> None:
    # The widget populates by JavaScript after a few seconds: a
    # first parse with only 2 corn contracts is re-read after 5 s
    # and the full 13-contract page kept (the stale Dec 2029 row
    # is then dropped by the trade-date filter, so 12 remain).
    import time

    monkeypatch.setattr(scrape.time, "sleep", lambda *_: None)
    index = (FIXTURES / "scrape_agweb_index_synthetic.html").read_text(encoding="utf-8")
    full = (FIXTURES / "scrape_agweb_corn_synthetic.html").read_text(encoding="utf-8")
    thin = full[: full.index("May 2027")]
    assert len(scrape.parse_quotes_table(thin, root="ZC", unit="cents/bushel")) == 2

    class _SequencedMapPage(_UrlMapPage):
        def __init__(self) -> None:
            super().__init__({"corn-price": thin, "markets/futures": index})
            self._calls = 0

        def content(self) -> str:
            # The widget populates after a few seconds: from the
            # third read on, the corn page serves the full table.
            # Other commodity pages are unaffected.
            self._calls += 1
            if self._calls >= 3 and "corn-price" in self._last_url:
                self._current = full
            return super().content()

    result = scrape._fetch_agweb(_SequencedMapPage(), deadline=time.monotonic() + 60)
    quotes = result[0]["quotes"]
    assert len(quotes) == 12
    assert quotes["ZCH27"] == {"price": 460.25, "change": 6.25, "trade_date": "2026-12-04"}


# ---------------------------------------------------------------- Marketplace


def test_marketplace_classic_heading_attribution() -> None:
    html = (FIXTURES / "scrape_marketplace_classic_synthetic.html").read_text(encoding="utf-8")
    quotes, notes = scrape._marketplace_quotes_from_html(html)
    assert len(quotes) == 35  # 23 in the seven sections + 12 oats
    assert quotes["ZCZ26"] == {"price": 439.75, "change": 5.75}
    assert quotes["ZCZ29"] == {"price": 495.5, "change": 2.75}
    assert quotes["ZSF27"] == {"price": 1244.0, "change": 10.0}
    assert quotes["ZSX30"] == {"price": 1141.5, "change": -0.75}
    assert quotes["ZWZ26"] == {"price": 565.5, "change": -4.25}
    assert quotes["ZLZ26"] == {"price": 58.08, "change": -0.03}
    assert quotes["ZMZ26"] == {"price": 361.6, "change": 8.6}
    assert quotes["KEZ26"] == {"price": 608.25, "change": 2.75}
    # Minneapolis wheat is quoted in dollars, so 6.4150 -> 641.50.
    assert quotes["MWEZ26"] == {"price": 641.5, "change": 4.75}
    assert quotes["MWEH27"] == {"price": 643.5, "change": 4.25}
    # The Jul 2029 dash-notation row is taken at face value.
    assert quotes["MWEN29"] == {"price": 353.0, "change": -1.0}
    # Oats DOES have a board section (real rows from the Dec 5
    # live snapshot): dash notation, 363-6 -> 363.75, +0-2 -> +0.25.
    assert quotes["ZOZ26"] == {"price": 363.75, "change": 0.25}
    assert quotes["ZOU29"] == {"price": 373.0, "change": -2.25}
    assert sum(1 for sym in quotes if sym.startswith("ZO")) == 12
    # The leading table with no commodity heading is skipped, noted.
    assert len(notes) == 1
    assert "1 table(s) with no commodity heading" in notes[0]


def test_fetch_marketplace_real_shape(monkeypatch) -> None:
    import time

    html = (FIXTURES / "scrape_marketplace_classic_synthetic.html").read_text(encoding="utf-8")
    result = scrape._fetch_marketplace(_StubPage(html), deadline=time.monotonic() + 60)
    assert result[0]["source"] == "Marketplace"
    assert len(result[0]["quotes"]) == 35
    assert any("1 hour" in note for note in result[0]["notes"])
    assert result[0]["url"] == "https://tgmfs.marketplace-dev.barchart.com/futures-classic"


def test_source_priority_agweb_marketplace_after_fmn() -> None:
    assert list(scrape.SOURCE_PRIORITY) == [
        "CME", "FMN", "AgWeb", "Marketplace", "Barchart", "MarketWatch", "Investing.com",
    ]


def test_strip_delay_label_mentions_marketplace_hour(monkeypatch) -> None:
    session = _session()
    try:
        payload = _scraped_payload()
        payload["sources"] = ["CME", "Marketplace"]
        payload["source"] = "CME, Marketplace"
        payload["rows"][0]["contracts"][2]["source"] = "Marketplace"
        _seed(session, "scraped_futures_strip", payload)
        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        result = _client(session).get("/api/futures/strip").json()
        assert result["feed_status"] == "scraped"
        assert "10-15 min" in result["delay"]
        assert "Marketplace rows delayed 1 hour" in result["delay"]
    finally:
        session.close()
