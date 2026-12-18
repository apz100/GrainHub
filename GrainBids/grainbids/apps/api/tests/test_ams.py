"""AMS Market News state grain bid reports (PDF adapter, 2026-11-30).

USDA AMS publishes a daily grain bid report for 27 states as a PDF
at https://www.ams.usda.gov/mnreports/ams_<id>.pdf. The
authenticated v1.2 JSON API is NOT usable: it needs the key as HTTP
Basic base64(key:), which the credential flow cannot produce, so
this adapter never touches the stored AMS key — it downloads the
public PDF and parses the tables with pypdf (layout mode).

The fixtures are pypdf layout extractions of the live PDFs
(Iowa Nov 24, Ohio Nov 23, Portland Nov 25, Texas/California/
North Dakota/Illinois/Minneapolis Nov 19–27, 2026). Values are the
live prices at capture time, not invented test data. The PDF
binaries are NOT checked in — they are re-downloadable. No live
fetching inside pytest.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import ams_source  # noqa: E402
from app.services.source_registry import get_adapter  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"

# (adapter key, fixture, report id, title, place, expected rows)
ALL_FIXTURES = [
    ("ams_iowa", "ams_2850_sample.txt", 2850, "Iowa Daily Cash Grain Bids", "Iowa", 17),
    ("ams_ohio", "ams_2851_sample.txt", 2851, "Ohio Daily Grain Bids", "Ohio", 24),
    ("ams_portland", "ams_3148_sample.txt", 3148, "Portland Daily Grain Bids", "Portland, Oregon", 24),
    ("ams_texas", "ams_2711_sample.txt", 2711, "Texas Daily Grain Bids", "Texas", 11),
    ("ams_california", "ams_3146_sample.txt", 3146, "California Grain Bids", "California", 4),
    ("ams_north_dakota", "ams_3878_sample.txt", 3878, "North Dakota Daily Grain Bids", "North Dakota", 15),
    ("ams_illinois", "ams_3192_sample.txt", 3192, "Illinois Grain Bids", "Illinois", 51),
    ("ams_minneapolis", "ams_3046_sample.txt", 3046, "Minneapolis Daily Grain Report", "Minneapolis, Minnesota", 11),
    # 2026-12-16 expansion fixtures (live PDFs that day; organic
    # period 2026-11-23–12-04).
    ("ams_gulf_export", "ams_3147_sample.txt", 3147, "Louisiana and Texas Export Bids", "Louisiana and Texas Gulf", 17),
    ("ams_kansas_city_wheat", "ams_3223_sample.txt", 3223, "Kansas City Board of Trade Daily Wheat Bids", "Kansas City, Missouri", 17),
    ("ams_national_ethanol", "ams_3617_sample.txt", 3617, "National Daily Ethanol Report", "National", 12),
    ("ams_national_sunflower", "ams_2887_sample.txt", 2887, "National Daily Sunflower, Canola, Millet, and Flaxseed Report", "National", 41),
    ("ams_national_organic", "ams_3802_sample.txt", 3802, "National Organic Grain and Feedstuff Report", "National", 83),
]


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _parse(name: str, report_id: int, title: str, place: str) -> dict:
    return ams_source.parse_ams_text(_read(name), report_id=report_id, title=title, place=place)


def test_all_32_ams_adapters_registered() -> None:
    assert len(ams_source.REPORTS) == 32
    for key, spec in ams_source.REPORTS.items():
        adapter = get_adapter(key)
        assert adapter.module == "ams_source"
        assert adapter.function == f"fetch_{key}"
        assert adapter.mode == "direct_dict"
        assert spec["report_id"] > 0
        assert spec["title"]
        assert spec["place"]


def test_all_fixtures_parse_expected_row_counts() -> None:
    total = 0
    for _key, name, report_id, title, place, expected in ALL_FIXTURES:
        result = _parse(name, report_id, title, place)
        assert result["status"] == "ok", title
        assert len(result["rows"]) == expected, title
        total += len(result["rows"])
    assert total == 157 + 17 + 17 + 12 + 41 + 83


def test_iowa_state_average_and_spot_values() -> None:
    result = _parse("ams_2850_sample.txt", 2850, "Iowa Daily Cash Grain Bids", "Iowa")
    by_key = {(r["location"], r["commodity"]): r for r in result["rows"]}
    assert by_key[("Iowa (AMS state average)", "Corn")]["cash_price"] == 4.01
    assert by_key[("Iowa (AMS state average)", "Corn")]["basis"] == -0.33
    assert by_key[("Iowa (AMS state average)", "Soybeans")]["cash_price"] == 11.63
    assert by_key[("Iowa (AMS state average)", "Soybeans")]["basis"] == -0.71
    assert by_key[("Northwest (Iowa AMS country elevators)", "Corn")]["cash_price"] == 4.0679
    assert by_key[("Northwest (Iowa AMS country elevators)", "Corn")]["basis"] == -0.35
    assert by_key[("North Central (Iowa AMS country elevators)", "Corn")]["cash_price"] == 4.0108
    assert by_key[("Southwest (Iowa AMS country elevators)", "Corn")]["cash_price"] == 4.0279
    assert by_key[("Southwest (Iowa AMS country elevators)", "Corn")]["basis"] == -0.305
    for row in result["rows"]:
        # A regional average: no futures, spot delivery, USD.
        assert row["price_kind"] == "regional_average"
        assert row["currency"] == "USD"
        assert row["company"] == "USDA AMS"
        assert row["futures_month"] is None
        assert row["futures_price"] is None
        assert row["cash_price"] is not None


def test_ohio_delivery_months_resolve_to_next_year() -> None:
    result = _parse("ams_2851_sample.txt", 2851, "Ohio Daily Grain Bids", "Ohio")
    assert result["status"] == "ok"
    assert len(result["rows"]) == 24
    rows = result["rows"]
    # The Toledo - Off River row continues across a page break
    # whose header only re-appears after it; its right-hand
    # columns sit several characters right of the previous page's
    # anchors, and the ordered walk still lands its average in
    # the Average column (nearest-anchor put it in Year Ago).
    off_river = [
        r
        for r in rows
        if r["location"] == "Toledo - Off River Ordinary (Ohio AMS terminal elevators)"
        and r["commodity"] == "SRW Wheat"
        and r["delivery_label"] == "Jun - Jul"
    ]
    assert len(off_river) == 1
    assert off_river[0]["cash_price"] == 5.785
    assert off_river[0]["delivery_label"] == "Jun - Jul"
    assert Counter(r["delivery_label"] for r in rows) == {
        "Current": 12,
        "Sep - Nov": 3,
        "Jan": 5,
        "Jun - Jul": 4,
    }
    # A November report: Jan / Sep - Nov / Jun - Jul are next year.
    sep = [r for r in rows if r["delivery_label"] == "Sep - Nov"][0]
    assert (sep["delivery_start"], sep["delivery_end"]) == ("2027-09-01", "2027-11-30")
    jan = [r for r in rows if r["delivery_label"] == "Jan"][0]
    assert (jan["delivery_start"], jan["delivery_end"]) == ("2027-01-01", "2027-01-31")
    jun = [r for r in rows if r["delivery_label"] == "Jun - Jul"][0]
    assert (jun["delivery_start"], jun["delivery_end"]) == ("2027-06-01", "2027-07-31")
    by_key = {(r["location"], r["commodity"], r["delivery_label"]): r for r in rows}
    assert by_key[("East (Ohio AMS country elevators)", "Corn", "Current")]["cash_price"] == 3.8092
    assert by_key[("East (Ohio AMS country elevators)", "Corn", "Current")]["basis"] == -0.55
    assert by_key[("East (Ohio AMS country elevators)", "Corn", "Sep - Nov")]["cash_price"] == 4.1992


def test_portland_protein_and_dollar_per_ton_table() -> None:
    result = _parse("ams_3148_sample.txt", 3148, "Portland Daily Grain Bids", "Portland, Oregon")
    assert result["status"] == "ok"
    assert len(result["rows"]) == 24
    by_key = {(r["location"], r["commodity"]): r for r in result["rows"]}
    # Protein sits in the location label, never in the commodity.
    assert by_key[("Pacific Ports 11.0% (Portland, Oregon AMS export elevators)", "HRW Wheat")]["cash_price"] == 6.476
    assert by_key[("Pacific Ports Ordinary (Portland, Oregon AMS export elevators)", "HRW Wheat")]["basis"] == 0.025
    # Basis is cents here ("32.50H") but dollars elsewhere in the
    # same report ("$0.40") — the header decides the unit.
    assert by_key[("Pacific Ports 11.0% (Portland, Oregon AMS export elevators)", "HRW Wheat")]["basis"] == 0.325
    # Club White Wheat has an empty basis cell: None, never zero.
    assert by_key[("Pacific Ports 10.5% (Portland, Oregon AMS export elevators)", "Club White Wheat")]["basis"] is None
    # The oats table is priced in $/Ton (a US short ton).
    oats = by_key[("Pacific Ports (Portland, Oregon AMS export elevators)", "Oats")]
    assert oats["unit"] == "$/Ton"
    assert oats["cash_price"] == 4.16  # 260.00 x 32 lb/bu / 2000
    assert oats["cash_price_mt"] == 286.6  # 260.00 x 1.10231
    assert "published $260.00/Ton" in oats["note"]
    # A December delivery after a November report is this year.
    dec = [r for r in result["rows"] if r["delivery_label"] == "Dec"][0]
    assert dec["cash_price"] == 6.6225
    assert (dec["delivery_start"], dec["delivery_end"]) == ("2026-12-01", "2026-12-31")


def test_illinois_two_line_state_average_and_jan_delivery() -> None:
    result = _parse("ams_3192_sample.txt", 3192, "Illinois Grain Bids", "Illinois")
    assert result["status"] == "ok"
    assert len(result["rows"]) == 51
    by_key = {(r["location"], r["commodity"]): r for r in result["rows"]}
    assert by_key[("Illinois (AMS state average)", "Corn")]["cash_price"] == 4.25
    assert by_key[("Illinois (AMS state average)", "Corn")]["basis"] == -0.22
    assert by_key[("Illinois (AMS state average)", "Soybeans")]["cash_price"] == 12.4
    assert by_key[("Illinois (AMS state average)", "Soybeans")]["basis"] == -0.27
    assert Counter(r["delivery_label"] for r in result["rows"])["Jan"] == 20
    jan = [r for r in result["rows"] if r["delivery_label"] == "Jan"][0]
    assert (jan["delivery_start"], jan["delivery_end"]) == ("2027-01-01", "2027-01-31")


def test_minneapolis_split_sale_type_and_oats_header() -> None:
    result = _parse("ams_3046_sample.txt", 3046, "Minneapolis Daily Grain Report", "Minneapolis, Minnesota")
    assert result["status"] == "ok"
    assert len(result["rows"]) == 11
    by_key = {(r["location"], r["commodity"]): r for r in result["rows"]}
    # Empty region cells fall back to the place itself, with the
    # protein kept in the label so grades stay distinct.
    corn_current = [
        r
        for r in result["rows"]
        if r["location"] == "Minneapolis, Minnesota (AMS terminal elevators)"
        and r["commodity"] == "Corn"
        and r["delivery_label"] == "Current"
    ]
    assert len(corn_current) == 1
    assert corn_current[0]["cash_price"] == 3.8075
    proteins = {
        r["location"]
        for r in result["rows"]
        if r["commodity"] == "HRS Wheat" and "terminal elevators" in r["location"]
    }
    assert "Minneapolis, Minnesota 11.0% (AMS terminal elevators)" in proteins
    assert "Minneapolis, Minnesota 13.0% (AMS terminal elevators)" in proteins
    # The split sale type ("Bid/Ask/Tra" + "de" on the next line)
    # still parses: the two Delivered Chicago / Beyond milling
    # wheat rows land with their published averages.
    delivered = [
        r for r in result["rows"] if "delivered Chicago / beyond" in r["location"]
    ]
    assert {r["cash_price"] for r in delivered} == {8.465, 8.615, 9.065}
    assert all(r["commodity"] == "HRS Wheat" for r in delivered)
    # The "US #1/2 White Oats" header (a #1/2 grade) maps to Oats.
    assert by_key[("Minneapolis, Minnesota (AMS terminal elevators)", "Oats")]["cash_price"] == 4.2825
    assert by_key[("Minneapolis, Minnesota (AMS terminal elevators)", "Oats")]["basis"] == 0.75
    apr = [r for r in result["rows"] if r["delivery_label"] == "Apr"][0]
    assert (apr["delivery_start"], apr["delivery_end"]) == ("2027-04-01", "2027-04-30")


def test_delivery_same_month_is_this_year() -> None:
    # A November delivery quoted on a November 25 report is this
    # November — its window is still open. Only a month strictly
    # before the report month rolls to next year.
    from datetime import date

    assert ams_source._resolve_delivery("Nov", date(2026, 11, 25)) == (
        "Nov",
        "2026-11-01",
        "2026-11-30",
        None,
    )
    assert ams_source._resolve_delivery("Nov - Dec", date(2026, 11, 25)) == (
        "Nov - Dec",
        "2026-11-01",
        "2026-12-31",
        None,
    )
    assert ams_source._resolve_delivery("Oct", date(2026, 11, 25))[1] == "2027-10-01"
    # A range's year comes from its first month, and a range that
    # crosses the year boundary rolls its later leg forward.
    assert ams_source._resolve_delivery("Sep - Nov", date(2026, 11, 25))[1:] == (
        "2027-09-01",
        "2027-11-30",
        None,
    )
    assert ams_source._resolve_delivery("Dec - Feb", date(2026, 11, 25))[1:] == (
        "2026-12-01",
        "2027-02-28",
        None,
    )


def test_commodity_mapping_only_unambiguous_names() -> None:
    assert ams_source._map_commodity("Yellow Corn")[0] == "Corn"
    assert ams_source._map_commodity("Hard Red Winter Wheat")[0] == "HRW Wheat"
    assert ams_source._map_commodity("Northern Spring Wheat")[0] == "HRS Wheat"
    assert ams_source._map_commodity("NS/DNS Wheat")[0] == "HRS Wheat"
    assert ams_source._map_commodity("Milling Hard Red Spring Wheat")[0] == "HRS Wheat"
    assert ams_source._map_commodity("Soft Red Winter Wheat")[0] == "SRW Wheat"
    assert ams_source._map_commodity("Soft White Wheat")[0] == "White Wheat"
    assert ams_source._map_commodity("Heavy White Oats")[0] == "Oats"
    # Club White Wheat is pinned to itself in the table: it is a
    # distinct class, never folded into White Wheat.
    label, mapped = ams_source._map_commodity("Club White Wheat")
    assert label == "Club White Wheat"
    assert mapped is True
    # Anything unrecognized passes through raw, never guessed.
    label, mapped = ams_source._map_commodity("Some New Grain")
    assert label == "Some New Grain"
    assert mapped is False


def test_no_table_is_unsupported() -> None:
    result = ams_source.parse_ams_text(
        "Ohio Daily Grain Bids\nGrain Report for 11/23/2026 - Final\n"
        "Futures Settlements\nCBOT Corn 4.01\n",
        report_id=2851,
        title="Ohio Daily Grain Bids",
        place="Ohio",
    )
    assert result["status"] == "unsupported"
    assert result["rows"] == []


def test_tables_without_rows_are_empty() -> None:
    result = ams_source.parse_ams_text(
        "Ohio Daily Grain Bids\nGrain Report for 11/23/2026 - Final\n"
        "US #2 Yellow Corn (Bulk)\nCountry Elevators - Conventional\n"
        " Region/Location Sale Type Basis (¢/Bu) Basis Change Price($/Bu) Price Change Average Year Ago Freight Delivery\n",
        report_id=2851,
        title="Ohio Daily Grain Bids",
        place="Ohio",
    )
    assert result["status"] == "empty"
    assert result["rows"] == []


def test_fetch_downloads_the_pdf_url_with_no_auth() -> None:
    calls: list[dict] = []

    class FakeResponse:
        content = b"%PDF-1.4 fake"

        def raise_for_status(self) -> None:
            return None

    def fake_get(url: str, headers: dict | None = None, timeout: int = 60) -> FakeResponse:
        calls.append({"url": url, "headers": headers or {}, "timeout": timeout})
        return FakeResponse()

    with (
        patch.object(ams_source.requests, "get", side_effect=fake_get),
        patch.object(
            ams_source,
            "extract_ams_pdf_text",
            return_value=_read("ams_2850_sample.txt"),
        ),
    ):
        result = ams_source.fetch_ams_iowa()
    assert len(calls) == 1
    assert calls[0]["url"] == "https://www.ams.usda.gov/mnreports/ams_2850.pdf"
    # No key is ever sent: the public PDF needs no auth at all.
    assert "Authorization" not in calls[0]["headers"]
    assert "api_key" not in calls[0]["url"]
    assert result["status"] == "ok"
    assert len(result["rows"]) == 17


# --- Futures Settlements -------------------------------------------

EXPECTED_SETTLEMENTS = {
    ("CBOT", "Corn"): 7,
    ("CBOT", "Soybeans"): 7,
    ("CBOT", "Wheat"): 7,
    ("CBOT", "White Oats"): 7,
    ("KCBT", "Wheat"): 7,
    ("MGE", "Wheat"): 7,
}


def _settlements(name: str) -> dict:
    return ams_source.parse_futures_settlements(_read(name))


def test_all_fixtures_parse_six_settlement_rows() -> None:
    # Original state-report fixtures only: the expansion reports
    # carry partial/no settlement blocks (KC has no oats row,
    # ethanol/organic none) and are not settlement sources.
    for _key, name, _report_id, _title, _place, _expected in ALL_FIXTURES[:8]:
        parsed = _settlements(name)
        found = {(row["exchange"], row["commodity"]): len(row["contracts"]) for row in parsed["rows"]}
        assert found == EXPECTED_SETTLEMENTS, name
        assert parsed["as_of"] is not None, name


def test_iowa_settlement_values_are_live_prices() -> None:
    parsed = _settlements("ams_2850_sample.txt")
    assert parsed["as_of"] == "2026-11-24"
    by_key = {(row["exchange"], row["commodity"]): row for row in parsed["rows"]}
    corn = by_key[("CBOT", "Corn")]["contracts"]
    assert [(c["contract_month"], c["price"]) for c in corn] == [
        ("Dec 2026", 434.00), ("Mar 2027", 450.25), ("May 2027", 459.75),
        ("Jul 2027", 467.75), ("Sep 2027", 465.25), ("Dec 2027", 479.75),
        ("Mar 2028", 493.50),
    ]
    assert by_key[("CBOT", "Soybeans")]["contracts"][0]["price"] == 1234.00
    assert by_key[("CBOT", "Soybeans")]["contracts"][0]["contract_month"] == "Jan 2027"
    assert by_key[("CBOT", "Wheat")]["contracts"][0]["price"] == 569.75
    assert by_key[("CBOT", "White Oats")]["contracts"][0]["price"] == 362.00
    assert by_key[("KCBT", "Wheat")]["contracts"][0]["price"] == 612.50
    assert by_key[("MGE", "Wheat")]["contracts"][0]["price"] == 636.75


def test_texas_settlements_differ_by_report_date() -> None:
    # Texas is dated 11/25, Iowa 11/24: same block shape, different
    # closes — the as-of date, not the report, is what separates them.
    parsed = _settlements("ams_2711_sample.txt")
    assert parsed["as_of"] == "2026-11-25"
    by_key = {(row["exchange"], row["commodity"]): row for row in parsed["rows"]}
    assert by_key[("CBOT", "Corn")]["contracts"][0]["price"] == 439.75


def test_settlements_without_block_is_empty_not_an_error() -> None:
    parsed = ams_source.parse_futures_settlements(
        "Ohio Daily Grain Bids\nGrain Report for 11/23/2026 - Final\n"
        "US #2 Yellow Corn (Bulk)\n"
    )
    assert parsed["as_of"] is None
    assert parsed["rows"] == []
    assert any("no Futures Settlements block" in note for note in parsed["notes"])


def test_partial_settlement_block_is_flagged_not_guessed() -> None:
    text = (
        "Futures Settlements\n"
        "     Exchange               Commodity                                                    Closing Settlement Prices (¢/bu) as of 11/24/2026\n"
        "       CBOT                    Corn             434.00 (Dec 26)       450.25 (Mar 27) 459.75 (May 27)     467.75 (Jul 27)     465.25 (Sep 27)   479.75 (Dec 27)     493.50 (Mar 28)\n"
        "       CBOT                  Soybeans           1234.00 (Jan 27)     1237.25 (Mar 27) 1243.00 (May 27) 1247.50 (Jul 27) 1228.75 (Aug 27)        1191.50 (Sep 27)    1184.50 (Nov 27)\n"
    )
    parsed = ams_source.parse_futures_settlements(text)
    assert parsed["as_of"] == "2026-11-24"
    assert len(parsed["rows"]) == 2
    assert any("incomplete" in note for note in parsed["notes"])
    assert any("KCBT Wheat" in note for note in parsed["notes"])


def test_wrapped_settlement_row_is_rejoined() -> None:
    # A row split across two extraction lines: the first line holds
    # 5 pairs, the continuation line the last 2.
    text = (
        "Futures Settlements\n"
        "     Exchange               Commodity                                                    Closing Settlement Prices (¢/bu) as of 11/24/2026\n"
        "       CBOT                    Corn             434.00 (Dec 26)       450.25 (Mar 27) 459.75 (May 27)     467.75 (Jul 27)     465.25 (Sep 27)\n"
        "                                                                                                                  479.75 (Dec 27)     493.50 (Mar 28)\n"
        "       CBOT                  Soybeans           1234.00 (Jan 27)     1237.25 (Mar 27) 1243.00 (May 27) 1247.50 (Jul 27) 1228.75 (Aug 27)        1191.50 (Sep 27)    1184.50 (Nov 27)\n"
        "       CBOT                   Wheat             569.75 (Dec 26)       589.25 (Mar 27) 596.50 (May 27)     603.75 (Jul 27)     617.00 (Sep 27)   635.50 (Dec 27)     651.75 (Mar 28)\n"
        "       CBOT                 White Oats          362.00 (Dec 26)       377.75 (Mar 27) 382.25 (May 27)     385.00 (Jul 27)     389.75 (Sep 27)   394.00 (Dec 27)     387.25 (Mar 28)\n"
        "       KCBT                   Wheat             612.50 (Dec 26)       632.25 (Mar 27) 637.50 (May 27)     641.25 (Jul 27)     652.00 (Sep 27)   668.00 (Dec 27)     680.50 (Mar 28)\n"
        "        MGE                   Wheat             636.75 (Dec 26)       642.75 (Mar 27) 649.75 (May 27)     658.75 (Jul 27)     667.25 (Sep 27)   680.50 (Dec 27)     687.75 (Mar 28)\n"
    )
    parsed = ams_source.parse_futures_settlements(text)
    assert len(parsed["rows"]) == 6
    corn = [row for row in parsed["rows"] if row["commodity"] == "Corn"][0]
    assert len(corn["contracts"]) == 7
    assert corn["contracts"][-1] == {
        "month": 3, "year": 2028, "contract_month": "Mar 2028", "price": 493.50,
    }


def test_parse_ams_text_carries_settlements() -> None:
    result = _parse("ams_2850_sample.txt", 2850, "Iowa Daily Cash Grain Bids", "Iowa")
    assert result["status"] == "ok"
    assert len(result["rows"]) == 17
    settlements = result["settlements"]
    assert settlements["as_of"] == "2026-11-24"
    assert len(settlements["rows"]) == 6
    # The cash rows are untouched by the settlements block.
    assert all(row["futures_price"] is None for row in result["rows"])


def test_fetch_settlements_tries_iowa_first_then_falls_back() -> None:
    calls: list[str] = []
    seen_headers: list[dict] = []

    class FakeResponse:
        content = b"%PDF-1.4 fake"

        def raise_for_status(self) -> None:
            return None

    def fake_get(url: str, headers: dict | None = None, timeout: int = 60) -> FakeResponse:
        calls.append(url)
        seen_headers.append(headers or {})
        return FakeResponse()

    def extract(pdf_bytes: bytes) -> str:
        # Iowa's PDF is "unreadable" here; Texas parses fine.
        if "ams_2850" in calls[-1]:
            raise RuntimeError("AMS PDF has no extractable text (scanned image?)")
        return _read("ams_2711_sample.txt")

    with (
        patch.object(ams_source.requests, "get", side_effect=fake_get),
        patch.object(ams_source, "extract_ams_pdf_text", side_effect=extract),
    ):
        payload = ams_source.fetch_ams_futures_settlements()
    assert calls[0] == "https://www.ams.usda.gov/mnreports/ams_2850.pdf"
    assert calls[1] == "https://www.ams.usda.gov/mnreports/ams_2711.pdf"
    assert payload["source_report"] == "ams_texas"
    assert payload["as_of"] == "2026-11-25"
    assert len(payload["rows"]) == 6
    # No key is ever sent: the public PDF needs no auth at all.
    assert all("Authorization" not in headers for headers in seen_headers)
    assert all("api_key" not in url for url in calls)


def test_fetch_settlements_raises_when_no_report_parses() -> None:
    class FakeResponse:
        content = b"%PDF-1.4 fake"

        def raise_for_status(self) -> None:
            return None

    with (
        patch.object(ams_source.requests, "get", return_value=FakeResponse()),
        patch.object(
            ams_source, "extract_ams_pdf_text", return_value="no settlements here\n"
        ),
    ):
        try:
            ams_source.fetch_ams_futures_settlements()
        except RuntimeError as exc:
            assert "no AMS report returned a complete Futures Settlements block" in str(exc)
        else:
            raise AssertionError("expected RuntimeError")


def test_gulf_export_wrapped_region_and_footnote_delivery() -> None:
    result = _parse("ams_3147_sample.txt", 3147, "Louisiana and Texas Export Bids", "Louisiana and Texas Gulf")
    assert result["status"] == "ok"
    corn = [r for r in result["rows"] if r["commodity"] == "Corn"]
    assert corn[0]["location"] == "Gulf Coast Ports - LA (Louisiana and Texas Gulf AMS export elevators)"
    assert corn[0]["cash_price"] == 5.1625
    assert corn[0]["basis"] == 0.785
    # Jan¹ / Jan² kept as published, never merged or midpointed.
    assert [r["delivery_label"] for r in corn[1:3]] == ["Jan¹", "Jan²"]
    srw = [r for r in result["rows"] if r["commodity"] == "SRW Wheat"]
    assert srw[0]["location"].startswith("Gulf Coast Ports - LA Ordinary (")


def test_kansas_city_wheat_by_protein() -> None:
    result = _parse("ams_3223_sample.txt", 3223, "Kansas City Board of Trade Daily Wheat Bids", "Kansas City, Missouri")
    assert len(result["rows"]) == 17
    assert all(r["commodity"] == "HRW Wheat" for r in result["rows"])
    ordinary = result["rows"][0]
    assert ordinary["location"] == "Kansas City, Missouri Ordinary (AMS mills and processors)"
    assert ordinary["cash_price"] == 6.8375
    assert ordinary["basis"] == 0.92
    assert "14.0%" in result["rows"][-1]["location"]


def test_national_ethanol_corn_by_state() -> None:
    result = _parse("ams_3617_sample.txt", 3617, "National Daily Ethanol Report", "National")
    assert len(result["rows"]) == 12
    illinois = result["rows"][0]
    assert illinois["location"] == "Illinois (National AMS ethanol plants)"
    assert illinois["commodity"] == "Corn"
    assert illinois["cash_price"] == 4.4632
    assert illinois["basis"] == 0.04
    # The blank second Indiana row is skipped, not invented.
    assert [r["location"] for r in result["rows"]].count(
        "Indiana (National AMS ethanol plants)"
    ) == 1


def test_national_sunflower_cwt_conversion() -> None:
    result = _parse(
        "ams_2887_sample.txt", 2887,
        "National Daily Sunflower, Canola, Millet, and Flaxseed Report", "National",
    )
    assert len(result["rows"]) == 41
    canola = result["rows"][0]
    assert canola["location"] == "Hallock, MN (National AMS terminals/mills/processors)"
    # Published $23.60/Cwt -> $11.80/bu at 50 lb, $520.29/t exact.
    assert canola["cash_price"] == 11.8
    assert canola["cash_price_mt"] == 520.29
    assert canola["unit"] == "$/Cwt"
    assert "published $23.60/Cwt" in canola["note"]
    assert Counter(r["commodity"] for r in result["rows"]) == {
        "Canola": 24,
        "High Oleic Sunflower Seeds": 13,
        "White Millet": 3,
        "Nu Sun Sunflower Seeds": 1,
    }


def test_national_organic_weighted_averages_only() -> None:
    result = _parse(
        "ams_3802_sample.txt", 3802,
        "National Organic Grain and Feedstuff Report", "National",
    )
    assert result["status"] == "ok"
    assert len(result["rows"]) == 83
    first = result["rows"][0]
    assert first["commodity"] == "Organic Feed Grade Corn"
    assert first["cash_price"] == 11.17
    assert first["basis"] is None
    # Bid rows publish no average: skipped, never midpointed.
    assert not any(", Bid," in r["location"] for r in result["rows"])
    # By-product $/Ton meal / $/Lb oil tables are skipped whole.
    assert not any("Meal" in r["commodity"] or "Oil" in r["commodity"] for r in result["rows"])
    # Explicit-year forward windows resolve exactly.
    fwd = [r for r in result["rows"] if r["delivery_label"] == "Dec26 - Sep27"]
    assert fwd and fwd[0]["delivery_start"] == "2026-12-01"
    assert fwd[0]["delivery_end"] == "2027-09-30"
    assert all(r["price_kind"] == "regional_average" for r in result["rows"])
