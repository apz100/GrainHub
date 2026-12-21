"""PDQ Prairie regional averages tests (Quebec + Prairies batch, 2026-11-29).

PDQ (Price and Data Quotes, Alberta Wheat Commission) publishes
the daily average cash grain prices for 10 Prairie regions. The
free public access point is Grainews' daily article "Daily Grain
Prices in Western Canada" — a server-rendered table on Grainews'
own domain (9 regions x 5 commodities, $CAD/t, "Prices as of"
line). One polite GET returned 200 on 2026-11-29: the Nov 25
article (-100) parses to 38 averages (7 N/A cells skipped), and
the Nov 27 article was found at the anomalous slug
/market-update/trashed/ via the RSS feed. No Barchart/DTN host
fetched.

The fixture is the trimmed recorded-live capture of the Nov 25
article (heading + as-of line + table). Values are the live
prices at capture time, not invented test data. No live fetching
inside pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import pdq_source  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ARTICLE_URL = "https://www.grainews.ca/market-update/daily-grain-prices-in-western-canada-100/"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_pdq_adapter_registered() -> None:
    adapter = get_adapter("pdq")
    assert adapter.module == "pdq_source"
    assert adapter.function == "fetch_pdq"
    assert adapter.mode == "direct_dict"


def test_pdq_fixture_parses_38_averages() -> None:
    result = pdq_source.parse_pdq_html(_read("pdq_sample.html"), article_url=ARTICLE_URL)
    assert result["status"] == "ok"
    assert result["company"] == "PDQ"
    assert result["location"] == "Peace (PDQ region)"
    rows = result["rows"]
    assert len(rows) == 38
    assert any("Nov. 25, 2026" in note for note in result["notes"])
    assert any("7 N/A" in note for note in result["notes"])
    from collections import Counter

    assert Counter(r["commodity"] for r in rows) == {
        "Wheat — CWRS": 9,
        "Canola": 9,
        "Yellow Peas": 8,
        "Wheat — CPSR": 7,
        "Durum": 5,
    }
    locations = {r["location"] for r in rows}
    assert len(locations) == 9
    assert "Southern Alberta (PDQ region)" in locations
    assert "Eastern Manitoba (PDQ region)" in locations
    for row in rows:
        # A regional average: no basis, no futures, spot delivery.
        assert row["price_kind"] == "regional_average"
        assert row["currency"] == "CAD"
        assert row["cash_price"] is None  # $/bu is inferred at ingest
        assert row["cash_price_mt"] is not None
        assert row["basis"] is None
        assert row["futures_month"] is None
        assert row["delivery_label"] == "Spot"


def test_pdq_spot_values_match_the_live_table() -> None:
    result = pdq_source.parse_pdq_html(_read("pdq_sample.html"), article_url=ARTICLE_URL)
    by_key = {(r["location"], r["commodity"]): r for r in result["rows"]}
    assert by_key[("Southern Alberta (PDQ region)", "Wheat — CWRS")]["cash_price_mt"] == 325.09
    assert by_key[("Southern Alberta (PDQ region)", "Canola")]["cash_price_mt"] == 730.89
    assert by_key[("Southern Alberta (PDQ region)", "Durum")]["cash_price_mt"] == 300.30
    assert by_key[("Peace (PDQ region)", "Canola")]["cash_price_mt"] == 712.36
    # N/A cells publish no row at all — never a zero.
    assert ("Peace (PDQ region)", "Yellow Peas") not in by_key
    assert ("Peace (PDQ region)", "Durum") not in by_key
    assert "13.5% protein" in by_key[("Peace (PDQ region)", "Wheat — CWRS")]["note"]


def test_pdq_feed_discovery_finds_latest_daily_article() -> None:
    feed = (
        '<?xml version="1.0"?><rss version="2.0"><channel>'
        "<item><title>Canadian canola cash bids – Nov. 27</title>"
        "<link>https://www.grainews.ca/market-update/canadian-canola-cash-bids-nov-27/</link></item>"
        "<item><title>Daily Grain Prices in Western Canada</title>"
        "<link>https://www.grainews.ca/market-update/trashed/</link></item>"
        "<item><title>Daily Grain Prices in Western Canada</title>"
        "<link>https://www.grainews.ca/market-update/daily-grain-prices-in-western-canada-101/</link></item>"
        "</channel></rss>"
    )
    # Newest first wins — the feed's first daily item, whatever slug.
    assert pdq_source.latest_daily_article_url(feed) == "https://www.grainews.ca/market-update/trashed/"
    assert pdq_source.latest_daily_article_url("<rss><channel></channel></rss>") is None
    assert pdq_source.latest_daily_article_url("not xml at all") is None


def test_pdq_no_table_is_unsupported() -> None:
    result = pdq_source.parse_pdq_html("<html><body><p>Prices as of Nov. 25, 2026:</p></body></html>")
    assert result["status"] == "unsupported"
    assert result["rows"] == []


def test_pdq_fetch_discovers_via_feed_then_article() -> None:
    feed_xml = (
        '<?xml version="1.0"?><rss version="2.0"><channel>'
        "<item><title>Daily Grain Prices in Western Canada</title>"
        f"<link>{ARTICLE_URL}</link></item>"
        "</channel></rss>"
    )
    calls: list[str] = []

    def fake_get(url: str, timeout: int = 30) -> str:
        calls.append(url)
        return feed_xml if url == pdq_source.FEED_URL else _read("pdq_sample.html")

    with patch.object(pdq_source, "fetch_pdq_text", side_effect=fake_get):
        result = pdq_source.fetch_pdq()
    assert calls[0] == pdq_source.FEED_URL
    assert calls[1] == ARTICLE_URL
    assert result["status"] == "ok"
    assert len(result["rows"]) == 38


def test_fetch_pdq_falls_back_to_wp_api_on_feed_403():
    """Feed 403s from the ingestion runner (171 failures to
    2026-12-20); the wp-json path must carry the same table."""
    import requests as requests_lib

    search_payload = [
        {
            "title": "Daily Grain Prices in Western Canada",
            "url": "https://www.grainews.ca/market-update/daily-grain-prices-in-western-canada-116/",
            "_links": {"self": [{"href": "https://www.grainews.ca/wp-json/wp/v2/market-update/188353"}]},
        }
    ]
    post_payload = {"content": {"rendered": _read("pdq_sample.html")}}

    class FakeResponse:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    def fake_get(url, **kwargs):
        if "wp-json" in url and "search" in url:
            return FakeResponse(search_payload)
        return FakeResponse(post_payload)

    def blocked_feed(url, timeout=30):
        raise requests_lib.HTTPError("403 Client Error: Forbidden")

    with patch.object(pdq_source, "fetch_pdq_text", blocked_feed), patch.object(
        pdq_source.requests, "get", fake_get
    ):
        result = pdq_source.fetch_pdq()
    assert result["status"] == "ok"
    assert len(result["rows"]) > 0
    assert "wp-json" in result["notes"][0]
