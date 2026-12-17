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
