from app.jobs.backfill_location_coords import country_hint
from app.services.location_geocoding import (
    bounding_box,
    haversine_km,
    parse_town_candidate,
    resolve_override,
    resolve_place,
)

OTTAWA = (45.421, -75.697)


def test_ottawa_area_overrides_resolve_inside_100km():
    for name in ["North Gower", "Embrun", "Winchester", "Prescott", "Johnstown",
                 "Brinston", "Cardinal", "Chesterville", "Kars", "Vankleek Hill"]:
        place = resolve_override(name)
        assert place is not None, name
        assert haversine_km(*OTTAWA, place.latitude, place.longitude) <= 100, name


def test_board_aliases_map_to_town():
    assert resolve_override("Wanstead Branch").town == "Wyoming"
    assert resolve_override("Kokomo Grain - T-L Laf").town == "Lafayette"
    assert resolve_override("London").state_province == "ON"


def test_parse_town_candidate_strips_company_and_suffixes():
    assert parse_town_candidate("Snobelen - Brantford") == "Brantford"
    assert parse_town_candidate("Hensall HDC") == "Hensall"
    assert parse_town_candidate("Mitchell (IP Soybeans)") == "Mitchell"
    assert parse_town_candidate("Chatham / Oungah") == "Chatham"


def test_aggregates_unresolvable_never_guessed():
    for name in ["HC Locations", "Quebec FOB", "United States", "London Avg"]:
        assert parse_town_candidate(name) is None
        assert resolve_place(name) is None


def test_no_geocoder_no_network_guess():
    assert resolve_place("Some New Town") is None


def test_bounding_box_contains_radius():
    min_lat, max_lat, min_lng, max_lng = bounding_box(*OTTAWA, 100)
    assert min_lat < OTTAWA[0] < max_lat and min_lng < OTTAWA[1] < max_lng


def test_country_hint():
    assert country_hint("Eastern Ontario") == "CA"
    assert country_hint("Iowa") == "US"
    assert country_hint(None) is None


def test_company_state_hint_company_plus_town():
    from app.services.location_geocoding import company_state_hint
    # Board name is town only; company proves the state (Dec 25).
    assert company_state_hint("Producer Ag", "Abilene") == "KS"
    assert company_state_hint("mkc_producer_ag", "Buhler") == "KS"
    assert company_state_hint("Ag Valley Co-op", "Edison") == "NE"
    assert company_state_hint("Central United Cooperative", "Hector") == "MN"
    assert company_state_hint("Frontier Cooperative", "Avoca") == "NE"
    # Multi-state companies: no hint, never guessed.
    assert company_state_hint("River Valley Cooperative", "Martelle") is None
    assert company_state_hint("Scoular", "Fremont") is None
    # Out-of-state exception towns stay pending.
    assert company_state_hint("Ag Valley Co-op", "Norton") is None
    assert company_state_hint("Producer Ag", "Drexel") is None
    assert company_state_hint(None, "Abilene") is None


def test_parse_strips_feed_mill_shuttle_and_company_prefix():
    assert parse_town_candidate("Laurinburg Feed Mill") == "Laurinburg"
    assert parse_town_candidate("Culbertson Shuttle") == "Culbertson"
    assert parse_town_candidate("AGP Manning") == "Manning"
    assert parse_town_candidate("Rugby Elevator") == "Rugby"


def test_dec25_whole_batch_hints_and_aggregates():
    from app.services.location_geocoding import (
        board_province_hint, company_state_hint, is_aggregate_name,
        resolve_override)
    assert board_province_hint("Alliston Corn") == "ON"
    assert board_province_hint("Toledo Elevator Corn") is None
    assert is_aggregate_name("Minneapolis", "USDA AMS")
    assert is_aggregate_name("Johnson - Ulysses - N Sublette", "Skyland Grain")
    assert is_aggregate_name("Mercer Landmark - HTA", "mercer_landmark")
    # Smithfield NC towns override the Missouri company hint.
    assert company_state_hint("Smithfield Grain", "Kinston") == "NC"
    # Gold Eagle is Iowa except Kiester, MN.
    assert company_state_hint("gold_eagle", "Clarion") == "IA"
    assert company_state_hint("gold_eagle", "Kiester") is None
    # Farm-name label with proven town override (town-centre only).
    assert resolve_override("Hallview").town == "Alliston"
    assert resolve_override("LAC - Mattice/Railview").town == "Hagersville"


def test_commodity_suffix_stripping_dec25():
    from app.services.location_geocoding import board_province_hint
    # Proven FMN Ontario pattern; town + ON hint, never exact company.
    assert parse_town_candidate("Amberly Corn") == "Amberly"
    assert board_province_hint("Amberly Corn") == "ON"
    assert parse_town_candidate("Blenheim Soybeans") == "Blenheim"
    assert board_province_hint("Blenheim Soybeans") == "ON"
    # Commodity/facility suffixes in either order, dash form.
    assert parse_town_candidate("Amberly Corn Elevator") == "Amberly"
    assert parse_town_candidate("Amberly Elevator Corn") == "Amberly"
    assert parse_town_candidate("Amberly - Corn") == "Amberly"
    # Other board commodity words (catalogue: Beans/Milo/Canola).
    assert parse_town_candidate("Ada Beans") == "Ada"
    assert parse_town_candidate("Anthony Milo") == "Anthony"
    assert parse_town_candidate("Some Town Canola") == "Some Town"
    # Missing FMN towns hint ON only with the suffix pattern;
    # plain Glencoe (also MN) gets no hint and stays unguessed.
    assert board_province_hint("Glencoe Corn") == "ON"
    assert board_province_hint("Brantford Soybeans") == "ON"
    assert board_province_hint("Glencoe") is None
    assert board_province_hint("Durham") is None
    # Aggregates stay aggregate: "- Cash" is never stripped.
    assert parse_town_candidate(
        "Heritage Grain Cooperative - Corn - Cash") is None
    assert parse_town_candidate("Quebec FOB Corn") is None


def test_geocoder_exact_settlement_ignores_fuzzy_namesakes():
    from app.services.location_geocoding import NominatimGeocoder

    def hit(name, addresstype, lat, lon, state="Ontario", cc="ca"):
        return {"name": name, "addresstype": addresstype, "type": addresstype,
                "lat": str(lat), "lon": str(lon),
                "address": {"state": state, "country_code": cc}}

    # Real Dec 25 Blenheim hits: town + Blandford-Blenheim township
    # ~100 km away previously failed the cluster check together.
    picked = NominatimGeocoder._pick_unambiguous(
        [hit("Blenheim", "town", 42.3354182, -81.9974055),
         hit("Blandford-Blenheim", "city", 43.2462916, -80.5986309)],
        town="Blenheim", country="CA", state_province="ON")
    assert picked is not None and picked.latitude == 42.3354182
    # Real Dec 25 Amberly hits: farmyard/streets, no settlement.
    # Never accept a namesake as the town; stays pending.
    assert NominatimGeocoder._pick_unambiguous(
        [hit("Amberly Acres", "farmyard", 45.2257309, -75.4085765),
         hit("Amberly Place", "residential", 45.4478162, -75.6140437)],
        town="Amberly", country="CA", state_province="ON") is None
    # Ambiguity guard: two exact settlements, no state hint -> None;
    # wrong-state exact settlement with ON hint -> None.
    londons = [hit("London", "city", 42.985, -81.245),
               hit("London", "city", 37.129, -84.083, "Kentucky", "us")]
    assert NominatimGeocoder._pick_unambiguous(
        londons, town="London", country=None, state_province=None) is None
    assert NominatimGeocoder._pick_unambiguous(
        londons[1:], town="London", country=None,
        state_province="ON") is None


def test_county_captured_from_address_details():
    from app.services.location_geocoding import NominatimGeocoder, county_from_address

    assert county_from_address({"county": "Norfolk County"}) == "Norfolk County"
    assert county_from_address({"state_district": "Prescott and Russell Counties"}) \
        == "Prescott and Russell Counties"
    assert county_from_address({"city": "London"}) is None  # single-tier, honest null
    assert county_from_address(None) is None
    picked = NominatimGeocoder._pick_unambiguous(
        [{"name": "Delhi", "addresstype": "town", "type": "town",
          "lat": "42.83556", "lon": "-80.44577",
          "address": {"state": "Ontario", "country_code": "ca",
                      "county": "Norfolk County"}}],
        town="Delhi", country="CA", state_province="ON")
    assert picked is not None and picked.county == "Norfolk County"
