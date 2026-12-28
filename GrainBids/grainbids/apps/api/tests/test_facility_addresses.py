from app.services.facility_addresses import FACILITY_ADDRESSES, match_facility


def test_registry_only_proven_exact_entries():
    assert len(FACILITY_ADDRESSES) == 1104  # 1085 + 19 Dec 27 fifth pass
    for f in FACILITY_ADDRESSES:
        assert "approx" not in f.coord_confidence.casefold()
        assert "conflicting" not in f.coord_confidence.casefold()
        assert f.address_source  # provenance per entry
        assert f.latitude is not None and f.longitude is not None


def test_board_alias_and_company_city_match():
    assert match_facility("Windsor Crusher").street_address.startswith("5550 Maplewood")
    assert match_facility("Sarnia", company_name="Cargill").city == "Sarnia"
    assert match_facility("Hamilton", company_name="G3 Canada").street_address.endswith("475 Eastport Blvd")


def test_dec26_singles_and_unknown_ontario():
    # Singles: board town/company variants pinned by guarded aliases.
    assert match_facility("A.C.", company_name="Ag State").city == "Albert City"
    assert match_facility("Trenton", company_name="P&H").street_address == "18262 Telephone Road"
    assert match_facility("Trenton Corn") is None  # UNKNOWN Trenton: multi-elevator town
    assert match_facility("Brownell", company_name="Midland Marketing", town="Brownell", region="Kansas").city == "Brownell"
    # UNKNOWN Ontario identity-proven single-elevator aliases.
    assert match_facility("Brinston Corn").company == "BroadGrain Commodities"
    assert match_facility("Mitchell Thompsons Soybeans").company == "The Andersons"
    assert match_facility("Toledo Elevator Corn").company == "ADM"
    # Multi-elevator / aggregate UNKNOWN towns stay town-centre.
    assert match_facility("Blenheim Corn") is None
    assert match_facility("Sunderland Corn") is None
    assert match_facility("Cargill ON Corn") is None


def test_ambiguous_or_approx_stays_fallback():
    assert match_facility("Hamilton") is None  # three terminals, no company
    assert match_facility("Thunder Bay", company_name="Richardson") is None  # approx/conflicting only
    # North Gower exact address allowed Dec 26 as an ordinary source
    # elsewhere; homepage pools still exclude it (bid-regions test).
    assert match_facility("North Gower", company_name="North Gower Grains").street_address == "2518 Lockhead Rd W"
    assert match_facility("North Gower Corn").company == "North Gower Grains"
    # Hard-tail second pass run 1 recoveries.
    assert match_facility("Holmes", company_name="gold_eagle").street_address.startswith("2150 Hancock")
    assert match_facility("Clarion Main", company_name="gold_eagle") is None  # ambiguous, not the Holmes plant
    assert match_facility("Meekers Landing", company_name="cgb").street_address.startswith("1477 Meekers")
    assert match_facility("Rice County MKC", company_name="Producer Ag").city == "Sterling"
    assert match_facility("Sumner County", company_name="Producer Ag").city == "Milan"
    assert match_facility("Mitchell SD", company_name="POET").street_address == "40509 247th St"
    assert match_facility("McLean", company_name="Evergreen FS").street_address == "297 N 300 East Rd"
    assert match_facility("McLean", company_name="Central Valley Ag").street_address == "86524 US-81"
    assert match_facility("North Chappell", company_name="fvc") is None  # distinct board site, not the Chappell elevator
    assert match_facility("Chappell", company_name="fvc").street_address == "16515 County Rd 14"
    assert match_facility("Some Town", company_name="Cargill") is None  # city mismatch
    # Hard-tail second pass run 9 recoveries + guards.
    assert match_facility("Cowles, NE", company_name="AGP").street_address == "260 Cowles Main St"
    assert match_facility("Fairfield, NE", company_name="AGP").street_address == "201 West 2nd Street"  # Dec 27 fifth pass, AGP location page
    assert match_facility("HAGER CITY", company_name="ALCIVIA").street_address.startswith("N1464 770th")
    assert match_facility("Lewisville", company_name="cfs").street_address == "305 S Pv St"
    assert match_facility("Northfield", company_name="cfs").street_address == "1600 Hwy 3 S"
    assert match_facility("Newark", company_name="CHS Illinois").street_address == "203 N Johnson St"
    assert match_facility("Peru", company_name="CHS Illinois").street_address == "2830 West Market Street"
    assert match_facility("CFE Bigelow", company_name="Cooperative Farmers Elevator").street_address == "27884 340th St"
    assert match_facility("Readfield", company_name="country_visions").street_address.startswith("E9123 Mill")
    assert match_facility("Princeton Central", company_name="Superior Ag").street_address == "719 Harvest Lane"  # Dec 27 fifth pass
    assert match_facility("Clarion", company_name="gold_eagle") is None  # two Clarion sites, ambiguous
    assert match_facility("Carmangay, AB", company_name="Johnston's Grain") is None  # brokerage delivery point
    # Dec 27 third pass: bare fmn single-elevator towns now proven.
    assert match_facility("Cardinal", company_name="fmn").company == "Ingredion"
    assert match_facility("Amberly", company_name="fmn").city == "Amberley"
    assert match_facility("Grand Valley Corn").street_address.startswith("152551")
    assert match_facility("Blenheim", company_name="fmn") is None  # multi-elevator
    assert match_facility("Bladenboro", company_name="Smithfield Grain").street_address.startswith("255")
    assert match_facility("Bladenboro Feed Mill", company_name="Smithfield Grain").street_address.startswith("232")
    assert match_facility("Ottawa, IL (North Side)", company_name="ADM").street_address.startswith("1912")
    assert match_facility("Missler", company_name="Alliance Ag & Grain").street_address.startswith("11162")
    assert match_facility("Hansen", company_name="Cooperative Producers, Inc.").street_address.startswith("10445")
    assert match_facility("Hastings", company_name="Cooperative Producers, Inc.").street_address.startswith("265")
    assert match_facility("AGP Hastings", company_name="Cooperative Producers, Inc.") is None
    assert match_facility("Almena Cameron Ridgeland", company_name="Synergy Cooperative") is None  # combined label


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
    assert match_facility("Harmony", company_name="Great Lakes Grain").street_address.startswith("2945")  # proven Dec 27 fourth pass
    assert match_facility("Burford", company_name="Great Lakes Grain").street_address == "50 Fairfield Rd"  # proven Dec 26 Agricorp single-elevator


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
    # No duplicate company+city+street (two facilities in one town
    # are allowed only as distinct streets with board aliases).
    keys = [(f.company, f.city, f.street_address) for f in FACILITY_ADDRESSES]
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
    assert match_facility("Moose Jaw", company_name="Bunge").street_address == "2575 Britannia Park Rd"  # proven Dec 26 place listing
    assert match_facility("Becher", company_name="DG Global").street_address.startswith("1504 Lambton")  # exact since Dec 26 immediate batch
    assert match_facility("Princeton", company_name="DG Global").street_address.startswith("235 Second")  # exact since Dec 26 immediate batch


def test_dec22_batch1_live_bid_company_matches():
    # Batch 1 (2026-12-22): live-bid companies that had no exact entry.
    assert match_facility("Vankleek Hill", company_name="Wilson Farms").street_address.startswith("7951 County")
    assert match_facility("Clarks Grove", company_name="CFS").street_address.startswith("201 Main")
    assert match_facility("Delavan", company_name="CFS").street_address.startswith("19411")
    assert match_facility("Fredericksburg", company_name="Farmers Win Coop").street_address.startswith("110 N Jefferson")
    assert match_facility("Waucoma", company_name="Farmers Win Coop").street_address.startswith("211 Riverview")
    assert match_facility("Romney", company_name="Kokomo Grain").street_address.startswith("730 W 1150")
    assert match_facility("Kimball", company_name="Fvc").street_address.startswith("1105 S Chestnut")
    # Dolliver geocoded in-town Dec 26 immediate batch: now exact.
    assert match_facility("Dolliver", company_name="CFS").street_address.startswith("6079 East Main")
    # Bremer proven Dec 26 run 2: place listing phone matches the
    # company Bremer location number; postal town Waverly.
    assert match_facility("Bremer", company_name="Farmers Win Coop").street_address == "1905 Ivory Ave"
    # Bids at another company's plant never get that plant's address.
    assert match_facility("Mason City", company_name="Farmers Win Coop") is None
    assert match_facility("Lafayette", company_name="Kokomo Grain") is None
    assert match_facility("Frankfort", company_name="Kokomo Grain") is None


def test_dec23_batch2_pending_farm_names_and_new_exact():
    # Documented 2026-12-22 pending farm/branch names now resolve to
    # their proven registry facilities (board name has no town).
    assert match_facility("Bacres", company_name="Great Lakes Grain").street_address.startswith("3753 Nauvoo")
    assert match_facility("Hasta", company_name="London Agricultural Commodities").city == "Listowel"
    assert match_facility("Van Kessel", company_name="London Agricultural Commodities").city == "Warwick"
    assert match_facility("L.F Mattice", company_name="London Agricultural Commodities").city == "Hagersville"
    assert match_facility("Sandison", company_name="London Agricultural Commodities").city == "Charing Cross"
    assert match_facility("Greydafton", company_name="London Agricultural Commodities").city == "Grafton"
    assert match_facility("Charwen", company_name="London Agricultural Commodities").city == "Thornton"
    assert match_facility("Shawridge Farms", company_name="London Agricultural Commodities").city == "Arthur"
    # Munro: proven Dec 27 fifth pass via LAC Munro contact page.
    assert match_facility("Munro", company_name="London Agricultural Commodities").street_address == "6393 Oilsprings Line"
    # Company-guarded aliases: Hensall location names whose postal
    # town differs; must never claim another company's same-name row.
    assert match_facility("Drayton", company_name="Hensall Co-op").street_address.startswith("7147 Sideroad")
    assert match_facility("Kurtzville", company_name="Hensall Co-op").street_address.startswith("6663 Perth")
    assert match_facility("Mitchell", company_name="Hensall Co-op").street_address.startswith("5334 Line 36")
    assert match_facility("Mitchell", company_name="Great Lakes Grain").street_address.startswith("3956 Road 160")
    assert match_facility("Westfield", company_name="Hensall Co-op").street_address.startswith("39156 Westfield")
    # New exact entries, Eastern Canada / Western Corn Belt first.
    assert match_facility("Tilbury", company_name="Hensall Co-op").street_address.startswith("23404 Wheatley")
    assert match_facility("Owendale", company_name="Hensall Co-op").street_address.startswith("3580 4th")
    assert match_facility("Winamac", company_name="Kokomo Grain").street_address.startswith("1700 S 50")
    assert match_facility("Markleville", company_name="Kokomo Grain").street_address.startswith("1838")
    assert match_facility("Edinburgh", company_name="Kokomo Grain").street_address.startswith("6672")
    assert match_facility("Anderson", company_name="Kokomo Grain").street_address.startswith("3905")
    assert match_facility("Columbiana", company_name="Heritage Cooperative").street_address.startswith("3770")
    assert match_facility("Kenton", company_name="Heritage Cooperative").street_address.startswith("13118")
    assert match_facility("McCutchenville", company_name="Heritage Cooperative").street_address.startswith("8741")
    assert match_facility("Urbana", company_name="Heritage Cooperative").street_address.startswith("304 Bloomfield")
    assert match_facility("Nashport", company_name="Heritage Cooperative").street_address.startswith("10790")
    assert match_facility("Fall River", company_name="ALCIVIA").street_address.startswith("N3220")
    assert match_facility("Whitewater", company_name="ALCIVIA").street_address.startswith("12743")
    assert match_facility("Toledo", company_name="The Andersons").street_address.startswith("801 S Reynolds")
    assert match_facility("Clymers", company_name="The Andersons").street_address.startswith("3389")
    assert match_facility("Oakville", company_name="The Andersons").street_address.startswith("430 W Oakville")
    assert match_facility("North Utica", company_name="Consolidated Grain & Barge").street_address.startswith("750 N 27th")
    assert match_facility("Dewar", company_name="Nexus Cooperative").street_address.startswith("5901")
    assert match_facility("Charles City", company_name="Nexus Cooperative").street_address.startswith("1001 Blunt")
    # Proven street address but no correct-town geocode: stays out.
    assert match_facility("Greenway", company_name="Hensall Co-op") is None
    assert match_facility("Lakeside", company_name="Hensall Co-op") is None
    assert match_facility("Amboy", company_name="Kokomo Grain") is None
    assert match_facility("McLean", company_name="Evergreen FS").street_address == "297 N 300 East Rd"  # recovered Dec 26 hard-tail second pass


def test_backfill_company_hint_geocodes_town_plus_state():
    # Town-only board row, company Producer Ag -> geocode town, KS.
    # Failed rows retry now that a hint exists. (Hilton has no proven
    # exact facility, so town-centre via hint.)
    import uuid
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.jobs.backfill_location_coords import backfill
    from app.services.location_geocoding import ResolvedPlace

    row = SimpleNamespace(
        id=uuid.uuid4(), company_id=uuid.uuid4(), name="HILTON", region=None,
        town=None, state_province=None, country=None,
        latitude=None, longitude=None, geocode_status="failed",
        geocode_source=None, geocoded_at=None, street_address=None,
        city=None, address_source=None, address_verified_at=None,
        coordinate_precision="pending")
    db = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = [row]
    db.execute.return_value.scalar_one_or_none.return_value = "Producer Ag"
    geocoder = MagicMock()
    geocoder.geocode.return_value = ResolvedPlace(
        "HILTON", "Kansas", "US", 38.917, -97.213, "nominatim")
    stats = backfill(db, apply=True, limit=10, retry_failed=False, geocoder=geocoder)
    assert stats["nominatim"] == 1
    geocoder.geocode.assert_called_once_with(
        "HILTON", country="US", state_province="KS")
    assert row.coordinate_precision == "town_centre"
    assert row.latitude == 38.917


def test_dec25_big_batch_company_town_matches():
    # Adam Dec 25: company + town lookup. Board rows are town-only.
    assert match_facility("ABILENE", company_name="Producer Ag").street_address.startswith("800 E 1st")
    assert match_facility("Buhler", company_name="Producer Ag").city == "Buhler"
    assert match_facility("Coffeyville", company_name="Producer Ag").state_province == "KS"
    assert match_facility("Edison", company_name="Ag Valley Co-op").street_address.startswith("72133")
    assert match_facility("Bartley", company_name="Ag Valley Co-op").city == "Bartley"
    assert match_facility("Hector", company_name="Central United Cooperative").street_address.startswith("251 Ash")
    assert match_facility("Bird Island", company_name="Central United Cooperative").city == "Bird Island"
    assert match_facility("Avoca", company_name="Frontier Cooperative").street_address.startswith("304 Maiden")
    assert match_facility("Burr", company_name="Frontier Coop").city == "Burr"
    assert match_facility("Martelle", company_name="River Valley Cooperative").street_address.startswith("24528")
    assert match_facility("Ryan", company_name="River Valley Cooperative").city == "Ryan"
    # Same town, wrong company: no claim.
    assert match_facility("Avoca", company_name="Producer Ag") is None


def test_dec25_whole_batch_aliases_and_guards():
    from app.services.facility_addresses import match_facility
    # Same company+town, board alias picks the right street.
    george = match_facility("CFE George", company_name="Cooperative Farmers Elevator")
    downtown = match_facility("CFE George Downtown",
                              company_name="Cooperative Farmers Elevator")
    assert george.street_address == "2294 Kennedy Avenue"
    assert downtown.street_address == "206 Main Street"
    # LAC farm-name board labels resolve to existing proven entries.
    assert match_facility("LAC - Charwen").city == "Thornton"
    assert match_facility("South Essex Grain",
                          company_name="Great Lakes Grain").city == "South Essex"
    # Other-company delivery point never gets that plant's exact address.
    assert match_facility("AGP Hastings",
                          company_name="Cooperative Producers, Inc.") is None
    # Board town differs from postal town (guarded alias).
    milbank = match_facility("West-Con - MILBANK", company_name="west_con")
    assert milbank.city == "Twin Brooks"


def test_dec25_exact_upgrade_batches():
    # ADM company+town batch, street-specific variants.
    assert match_facility("Abilene, KS", company_name="ADM").street_address == "210 NE 3rd St"
    assert match_facility("Mendota, IL (Northern Crossing Rail)", company_name="ADM").street_address == "581 N 43rd Rd"
    assert match_facility("Mendota, IL", company_name="ADM").street_address == "110 E 12th St"
    # Batch 2: CVA / FS Grain (Evergreen board) / POET / Smithfield.
    assert match_facility("Ainsworth", company_name="Central Valley Ag").street_address == "87812 US-183"
    assert match_facility("Bow Valley", company_name="Central Valley Ag").city == "Hartington"
    assert match_facility("Ashton", company_name="Evergreen FS").street_address == "603 Cartwright Ave"
    assert match_facility("Holder", company_name="Evergreen FS").city == "Downs"
    assert match_facility("Arthur, IA", company_name="POET").street_address == "2585 Quail Ave"
    assert match_facility("Hobbsville", company_name="Smithfield Grain").street_address == "4033 Virginia Rd"
    # Other-company delivery points stay town-centre, never exact.
    assert match_facility("MG Waldbaum - Wakefield", company_name="Central Valley Ag") is None
    assert match_facility("ADM - Morris", company_name="Evergreen FS") is None
    assert match_facility("Cargill Iowa Falls, IA", company_name="Nexus Cooperative") is None
    # Conflicts / unproven stay out.
    assert match_facility("Gresham", company_name="Central Valley Ag").street_address.startswith("2317")  # proven Dec 27 fourth pass
    assert match_facility("Hanlontown, IA", company_name="POET").street_address == "3638 Fir Avenue"  # recovered Dec 26 hard-tail second pass


def test_dec26_hard_tail_run2_adm():
    # Decatur Corn/Soy board rows are one proven delivery site.
    assert match_facility("Decatur, IL (Corn Processing)", company_name="ADM").street_address == "4666 E Faries Pkwy"
    assert match_facility("Decatur, IL (Soy Processing)", company_name="ADM").street_address == "4666 E Faries Pkwy"
    # Marshall variants are two distinct plants, street-pinned.
    assert match_facility("Marshall, MN (Corn Processing)", company_name="ADM").street_address == "400 W Erie Rd"
    assert match_facility("Marshall, MN (South House)", company_name="ADM").street_address == "701 N 7th St"
    # Ottawa Lake must not candidate-match Ottawa IL (South), and
    # Ottawa IL (North Side) must not claim the South pin.
    assert match_facility("Ottawa Lake, MI", company_name="ADM").street_address == "6801 E US 223"
    assert match_facility("Ottawa, IL (South)", company_name="ADM").street_address == "1495 IL-71"
    assert match_facility("Ottawa, IL (North Side)", company_name="ADM").street_address == "1912 North 2753 Rd"  # proven Dec 27 third pass
    # Board town differs from postal town (guarded alias).
    assert match_facility("New Madrid, MO", company_name="ADM").city == "Marston"
    # Structural other-company / unproven stay out.
    assert match_facility("Fremont, NE (Lincoln Premium Poultry)", company_name="ADM") is None
    assert match_facility("Country Store, KS", company_name="ADM").street_address.startswith("492")  # proven Dec 27 third pass
    # Run 3: Taylorville proven street now has place-listing coords.
    assert match_facility("Taylorville, IL", company_name="ADM").street_address == "1463 N IL-48"
    assert match_facility("Clinton", company_name="Smithfield Grain").street_address == "202 Westover Road"
    assert match_facility("KLOSTERMANN", company_name="Mid Iowa Coop").city == "Earlville"
    assert match_facility("Leroy, MN", company_name="Nexus Cooperative").city == "Le Roy"
    # Other-company delivery points / unproven stay out.
    assert match_facility("ADM Columbus", company_name="Central Valley Ag") is None
    assert match_facility("SINCLAIR", company_name="Mid Iowa Coop").city == "Parkersburg"  # proven Dec 27 fourth pass
    assert match_facility("Stacyville, IA", company_name="Nexus Cooperative").street_address == "615 Union"
    assert match_facility("ADM - Ottawa", company_name="Evergreen FS") is None
    # Run 4: Alliance Kansas, Farmers Win, CPI Minden recovered.
    assert match_facility("Coldwater", company_name="Alliance Ag & Grain").street_address == "207 W 4th St"
    assert match_facility("Wilroads", company_name="Alliance Ag & Grain").city == "Wilroads"
    assert match_facility("Farmers Win Coop - Cresco", company_name="Farmers Win Coop").street_address == "120 5th St SW"
    assert match_facility("Minden", company_name="Cooperative Producers, Inc.").street_address == "815 N Brown Ave"
    # Caveated/unproven and other-company delivery points stay out.
    assert match_facility("Minneola", company_name="Alliance Ag & Grain").street_address == "500 W Front St"
    assert match_facility("Hansen", company_name="Cooperative Producers, Inc.").street_address.startswith("10445")
    assert match_facility("Hastings", company_name="Cooperative Producers, Inc.").street_address.startswith("265")
    assert match_facility("Farmers Win Coop - Poet Shell Rock", company_name="Farmers Win Coop") is None
    assert match_facility("AGP Mason City", company_name="five_star_coop") is None
    assert match_facility("Silver Creek", company_name="frontier_coop") is None
    # Run 7: Mercer company-page sites; two St Henry sites pinned.
    assert match_facility("Mercer Landmark - Heartland Celina", company_name="mercer_landmark").street_address == "417 W Market Street"
    assert match_facility("Mercer Landmark - Heartland St Henry", company_name="mercer_landmark").street_address == "281 W Main Street"
    assert match_facility("Mercer Landmark - MPS St Henry", company_name="mercer_landmark").street_address == "2930 State Route 118"
    assert match_facility("Mercer Landmark - Latty Grain", company_name="mercer_landmark").city == "Paulding"
    # LAC partner rows resolve to proven partner facilities.
    assert match_facility("Alliston", company_name="London Agricultural Commodities").city == "Alliston"
    assert match_facility("LAC - Haley", company_name="London Agricultural Commodities").street_address == "50 Fairfield Rd"
    assert match_facility("Seed Solutions", company_name="London Agricultural Commodities").city == "Lansdowne"
    assert match_facility("LAC - Thamesville", company_name="London Agricultural Commodities").street_address == "13205 Base Line"
    # FVC Wyoming Burns, TGM Champaign, FCE Minnesota Falls, Rutland.
    assert match_facility("Burns", company_name="fvc").city == "Burns"
    assert match_facility("Champaign", company_name="TGM").street_address == "3515 N Staley Road"
    assert match_facility("Farmers Cooperative Elevator - Minnesota Falls", company_name="farmers_cooperative_elevator").city == "Minnesota Falls"
    assert match_facility("Wheaton Dumont - Rutland, ND", company_name="wheaton_dumont").street_address == "105 Front St W"
    # Proven street/no coords, combined and structural stay out.
    assert match_facility("Culbertson Shuttle", company_name="fvc").street_address.startswith("37252")
    assert match_facility("Imperial", company_name="fvc") is None
    assert match_facility("Neoga", company_name="TGM").street_address.startswith("397")  # proven Dec 27 fourth pass
    assert match_facility("Wheaton Dumont - AGP DLVD ABERDEEN, SD", company_name="wheaton_dumont") is None
    assert match_facility("Farmers Cooperative Elevator - ADM, Mankato", company_name="farmers_cooperative_elevator") is None
