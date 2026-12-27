from app.services.facility_addresses import validate_registry
from app.services.facility_audit import audit_locations, classify_location
from app.services.location_geocoding import NominatimGeocoder, parse_town_state


def test_registry_provenance_clean():
    assert validate_registry() == []


def test_aggregate_not_a_place():
    for name in ["Kent FOB", "London Avg", "HC Locations", "Chatham-Kent Avg"]:
        assert classify_location(name, company_name="fmn").reason == "aggregate_not_a_place"


def test_farm_name_no_town():
    # Munro: proven town (Inwood, ON) Dec 25 whole-amount batch;
    # street address proven but coordinates unverified, so
    # town-centre ready, not exact.
    assert classify_location("Munro", company_name="London Agricultural Commodities").reason == "town_with_state_ready"
    # Shawridge Farms + Bacres were farm-name pending on 2026-12-22;
    # batch 2 proved their addresses, so the audit now shows them
    # registry-ready instead of farm-name-no-town.
    assert classify_location("Shawridge Farms", company_name="London Agricultural Commodities").reason == "registry_match_ready"
    assert classify_location("Bacres", company_name="Great Lakes Grain").reason == "registry_match_ready"
    assert classify_location("Hasta", company_name="London Agricultural Commodities").reason == "registry_match_ready"
    # MacEwen Farms looks like a farm name but IS in the proven
    # registry — pending only because backfill has not applied it.
    a = classify_location("MacEwen Farms", company_name="Great Lakes Grain")
    assert a.reason == "registry_match_ready"
    assert "88321 Toll Gate" in a.detail


def test_town_with_state_ready_not_starved():
    # David City AGP became registry-exact Dec 26 run 2 and Cowles
    # AGP Dec 27 run 9; Fairfield AGP (street incomplete in source)
    # still exercises the town+state path.
    assert parse_town_state("Fairfield, NE") == ("Fairfield", "NE")
    a = classify_location("Fairfield, NE", company_name="AGP")
    assert a.reason == "town_with_state_ready"
    assert classify_location("David City, NE", company_name="AGP").reason == "registry_match_ready"


def test_ambiguous_registry_match_shows_candidates():
    a = classify_location("Hamilton")
    assert a.reason == "ambiguous_registry_match"
    assert "proven facilities match" in a.detail


def test_registry_match_ready_and_town_centre_upgrade():
    a = classify_location("Vankleek Hill", company_name="Wilson Farms",
                          coordinate_precision="town_centre", has_coordinates=True)
    assert a.reason == "town_centre_upgrade_ready"
    assert "7951 County" in a.detail


def test_audit_totals_reconcile():
    rows = [
        {"name": "Kent FOB", "company_name": "fmn", "coordinate_precision": "pending",
         "geocode_status": "pending", "latitude": None},
        {"name": "David City, NE", "company_name": "AGP", "coordinate_precision": "pending",
         "geocode_status": "pending", "latitude": None},
        {"name": "Windsor Crusher", "company_name": "ADM", "coordinate_precision": "exact",
         "geocode_status": "resolved", "latitude": 42.26609},
    ]
    summary = audit_locations(rows)
    assert summary["total_locations"] == 3
    assert sum(summary["by_reason"].values()) == 3
    assert summary["by_precision"] == {"exact": 1, "pending": 2}
    assert summary["examples"]["aggregate_not_a_place"][0]["name"] == "Kent FOB"


def _hit(lat, lon, state, country="us", name="London", addresstype="city"):
    return {"lat": str(lat), "lon": str(lon), "name": name,
            "addresstype": addresstype, "type": addresstype,
            "address": {"state": state, "country_code": country}}


def test_geocoder_never_guesses_between_same_name_towns():
    hits = [_hit(42.985, -81.245, "Ontario", "ca"), _hit(37.129, -84.083, "Kentucky")]
    assert NominatimGeocoder._pick_unambiguous(
        hits, town="London", country=None, state_province=None) is None
    picked = NominatimGeocoder._pick_unambiguous(
        hits, town="London", country="CA", state_province="ON")
    assert picked is not None and picked.latitude == 42.985


def test_geocoder_rejects_wrong_state_hit():
    hits = [_hit(37.129, -84.083, "Kentucky")]
    assert NominatimGeocoder._pick_unambiguous(
        hits, town="London", country=None, state_province="ON") is None
