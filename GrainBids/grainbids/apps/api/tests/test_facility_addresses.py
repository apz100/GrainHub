from app.services.facility_addresses import FACILITY_ADDRESSES, match_facility


def test_registry_only_proven_exact_entries():
    assert len(FACILITY_ADDRESSES) == 286  # 279 prior + 7 Dec 22 batch 1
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


def test_us_top_company_matches():
    assert match_facility("Huron", company_name="Agtegra").street_address.startswith("1000 4th")
    assert match_facility("Shelby", company_name="CVA").street_address.startswith("340 E Oak")
    assert match_facility("Geneva", company_name="Aurora Cooperative").street_address.startswith("703 G")
    assert match_facility("Klemme", company_name="Five Star Cooperative").street_address.startswith("205 N 1st")
    assert match_facility("Elgin", company_name="Nexus Cooperative").street_address.startswith("1002 Main")
    assert match_facility("Beaman", company_name="Mid Iowa Coop").street_address.startswith("101 Main")
    assert match_facility("Chilton", company_name="Country Visions Cooperative").street_address.startswith("W2468")
    assert match_facility("Evansville", company_name="ALCIVIA").street_address.startswith("6631")
    assert match_facility("Oak Harbor", company_name="Luckey Farmers").street_address.startswith("640")
    assert match_facility("Clinton", company_name="Evergreen FS").street_address.startswith("1401")
    assert match_facility("Blair", company_name="Allied Cooperative").street_address.startswith("1015")
    assert match_facility("Marysville", company_name="Heritage Cooperative").street_address.startswith("15090")
    assert match_facility("Marion", company_name="Linn Coop").street_address.startswith("375")
    # No duplicate company+city (would make match ambiguous -> fallback)
    keys = [(f.company, f.city) for f in FACILITY_ADDRESSES]
    assert len(keys) == len(set(keys))


def test_canada_remaining_company_matches():
    assert match_facility("Shetland", company_name="DG Global").street_address.startswith("1122 Shetland")
    assert match_facility("Talbotville", company_name="DG Global").street_address.startswith("39109 Talbot")
    assert match_facility("Inwood", company_name="Wanstead Farmers Co-operative").street_address.startswith("6517 James")
    assert match_facility("Palmerston", company_name="Snobelen Farms").city == "Palmerston"
    assert match_facility("Amberley", company_name="Parrish & Heimbecker").street_address.startswith("86585B")
    assert match_facility("Blenheim", company_name="ADM").street_address.startswith("300 Industrial")
    assert match_facility("Tiverton", company_name="Greenfield Global").street_address.startswith("99 Farrell")
    assert match_facility("Altona", company_name="Bunge").street_address.startswith("280 2nd")
    assert match_facility("Hamilton", company_name="Bunge Canada").street_address.startswith("515 Victoria")
    # Same town, different Prairie companies stay distinct
    assert match_facility("Vermilion", company_name="Viterra").street_address.startswith("4430")
    assert match_facility("Vermilion", company_name="G3 Canada").street_address.startswith("61004")
    assert match_facility("Morris", company_name="Paterson Grain").street_address.startswith("8 Stampede")
    assert match_facility("Kindersley", company_name="Richardson International").street_address.startswith("413 Railway")
    assert match_facility("Wynyard", company_name="Cargill").street_address.startswith("709 Ave")
    # Unproven / no civic address stays town-centre fallback, never guessed
    assert match_facility("Moose Jaw", company_name="Bunge") is None
    assert match_facility("Becher", company_name="DG Global") is None
    assert match_facility("Princeton", company_name="DG Global") is None


def test_dec22_batch1_live_bid_company_matches():
    # Batch 1 (2026-12-22): live-bid companies that had no exact entry.
    assert match_facility("Vankleek Hill", company_name="Wilson Farms").street_address.startswith("7951 County")
    assert match_facility("Clarks Grove", company_name="CFS").street_address.startswith("201 Main")
    assert match_facility("Delavan", company_name="CFS").street_address.startswith("19411")
    assert match_facility("Fredericksburg", company_name="Farmers Win Coop").street_address.startswith("110 N Jefferson")
    assert match_facility("Waucoma", company_name="Farmers Win Coop").street_address.startswith("211 Riverview")
    assert match_facility("Romney", company_name="Kokomo Grain").street_address.startswith("730 W 1150")
    assert match_facility("Kimball", company_name="Fvc").street_address.startswith("1105 S Chestnut")
    # Proven street address but no Nominatim match in the correct town:
    # stays pending/town-centre, never a guessed coordinate.
    assert match_facility("Dolliver", company_name="CFS") is None
    assert match_facility("Winamac", company_name="Kokomo Grain") is None
    assert match_facility("Bremer", company_name="Farmers Win Coop") is None
    # Bids at another company's plant never get that plant's address.
    assert match_facility("Mason City", company_name="Farmers Win Coop") is None
    assert match_facility("Lafayette", company_name="Kokomo Grain") is None
    assert match_facility("Frankfort", company_name="Kokomo Grain") is None
