from app.services.facility_addresses import FACILITY_ADDRESSES, match_facility


def test_registry_only_proven_exact_entries():
    assert len(FACILITY_ADDRESSES) == 123  # 18 terminal + 105 expanded 2026-12-17
    for f in FACILITY_ADDRESSES:
        assert "approx" not in f.coord_confidence.casefold()
        assert "conflicting" not in f.coord_confidence.casefold()
        assert f.address_source  # provenance per entry
        assert f.latitude is not None and f.longitude is not None


def test_board_alias_and_company_city_match():
    assert match_facility("Windsor Crusher").street_address.startswith("5550 Maplewood")
    assert match_facility("Sarnia", company_name="Cargill").city == "Sarnia"
    assert match_facility("Hamilton", company_name="G3 Canada").street_address.endswith("475 Eastport Blvd")


def test_ambiguous_or_approx_stays_fallback():
    assert match_facility("Hamilton") is None  # three terminals, no company
    assert match_facility("Thunder Bay", company_name="Richardson") is None  # approx/conflicting only
    assert match_facility("North Gower") is None
    assert match_facility("Some Town", company_name="Cargill") is None  # city mismatch


def test_backfill_upgrades_town_centre_to_exact():
    import uuid
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.jobs.backfill_location_coords import backfill

    row = SimpleNamespace(
        id=uuid.uuid4(), company_id=None, name="Windsor Crusher", region="Ontario",
        town="Windsor", state_province="ON", country="CA",
        latitude=42.315, longitude=-83.036, geocode_status="resolved",
        geocode_source="override", geocoded_at=None, street_address=None,
        city=None, address_source=None, address_verified_at=None,
        coordinate_precision="town_centre")
    db = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = [row]
    stats = backfill(db, apply=True, limit=10, retry_failed=False, geocoder=MagicMock())
    assert stats["exact"] == 1
    assert row.coordinate_precision == "exact"
    assert row.street_address.startswith("5550 Maplewood")
    assert row.latitude == 42.26609

def test_expanded_ontario_and_us_matches():
    assert match_facility("Embrun", company_name="Great Lakes Grain").street_address.startswith("1261 Notre-Dame")
    assert match_facility("Snobelen - Brantford", company_name="Snobelen Farms").city == "Brantford"
    assert match_facility("Wyoming", company_name="Wanstead Farmers Co-operative").street_address.startswith("5322 Wanstead")
    assert match_facility("Cardinal", company_name="Ingredion").street_address.startswith("4040 James")
    assert match_facility("Kokomo", company_name="Kokomo Grain").street_address.startswith("1002 W Morgan")
    # Same town, different companies stay distinct
    assert match_facility("Glencoe", company_name="Great Lakes Grain").street_address.startswith("211 McKellar")
    assert match_facility("Chatham", company_name="Greenfield Global").street_address.startswith("275 Bloomfield")
    assert match_facility("Chatham", company_name="Great Lakes Grain").street_address.startswith("335 Park")
    # Wrong-town geocodes were excluded, not guessed
    assert match_facility("Harmony", company_name="Great Lakes Grain") is None
    assert match_facility("Burford", company_name="Great Lakes Grain") is None
