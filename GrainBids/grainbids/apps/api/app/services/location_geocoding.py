"""Location indexing: board location name -> town + coordinates.

Radius search failed (Ottawa 100 km showed 3 December bids) because
``locations.latitude/longitude`` were never populated and the web
client only knew ~50 hardcoded towns. This module is the single
source of truth for resolving a board location name to a place:

1. ``LOCATION_OVERRIDES`` — proven board-name -> town/coords mapping
   (aliases like "Wanstead Branch" -> Wyoming, ON; ambiguous names
   like "London" pinned to the proven province/state). Applied at
   ingestion time, no network.
2. ``parse_town_candidate`` — strips company prefixes/suffixes
   ("Snobelen - Brantford", "Hensall HDC", "Mitchell (IP Soybeans)")
   to a geocodable town name.
3. ``NominatimGeocoder`` — OpenStreetMap/Nominatim lookup with an
   in-process cache and 1 req/s pacing, used ONLY by the backfill
   job (never in ingestion or request paths). Results are cached
   durably on the ``locations`` row (geocode_status/source/at), so
   each distinct board location is geocoded once, ever.

Unresolvable aggregate names ("HC Locations", "Quebec FOB",
"United States") return None and are marked ``unresolvable`` —
never guessed, so they stay out of radius results honestly.
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class ResolvedPlace:
    town: str
    state_province: str | None
    country: str | None  # "CA" | "US"
    latitude: float
    longitude: float
    source: str  # "override" | "nominatim"


def _p(town, prov, country, lat, lng):
    return ResolvedPlace(town, prov, country, lat, lng, "override")


# Proven board-location -> place. Keys are casefolded board names.
# Town-centre coordinates. Add a row here whenever a board name is
# ambiguous or does not contain its town.
LOCATION_OVERRIDES: dict[str, ResolvedPlace] = {
    # Eastern Ontario / Ottawa radius (the reported failure)
    "north gower": _p("North Gower", "ON", "CA", 45.132, -75.717),
    "embrun": _p("Embrun", "ON", "CA", 45.272, -75.278),
    "winchester": _p("Winchester", "ON", "CA", 45.083, -75.350),
    "prescott": _p("Prescott", "ON", "CA", 44.709, -75.517),
    "johnstown": _p("Johnstown", "ON", "CA", 44.755, -75.470),
    "brinston": _p("Brinston", "ON", "CA", 44.830, -75.320),
    "cardinal": _p("Cardinal", "ON", "CA", 44.790, -75.370),
    "chesterville": _p("Chesterville", "ON", "CA", 45.100, -75.220),
    "kars": _p("Kars", "ON", "CA", 45.130, -75.620),
    "vankleek hill": _p("Vankleek Hill", "ON", "CA", 45.517, -74.650),
    "lansdowne": _p("Lansdowne", "ON", "CA", 44.483, -76.133),
    "ottawa": _p("Ottawa", "ON", "CA", 45.421, -75.697),
    # Board aliases whose name is not the town
    "wanstead branch": _p("Wyoming", "ON", "CA", 42.917, -82.021),
    "hensall hdc": _p("Hensall", "ON", "CA", 43.421, -81.554),
    "hensall thompson": _p("Hensall", "ON", "CA", 43.421, -81.554),
    "mitchell glg": _p("Mitchell", "ON", "CA", 43.462, -81.192),
    "mitchell thompsons": _p("Mitchell", "ON", "CA", 43.462, -81.192),
    "mitchell (ip soybeans)": _p("Mitchell", "ON", "CA", 43.462, -81.192),
    "snobelen - brantford": _p("Brantford", "ON", "CA", 43.139, -80.264),
    "ingredion london": _p("London", "ON", "CA", 42.985, -81.245),
    "windsor crusher": _p("Windsor", "ON", "CA", 42.315, -83.036),
    "port colborne transfer": _p("Port Colborne", "ON", "CA", 42.887, -79.250),
    "hamilton transfer transfer": _p("Hamilton", "ON", "CA", 43.256, -79.871),
    "chatham / oungah": _p("Chatham", "ON", "CA", 42.405, -82.191),
    "chatham ethanol": _p("Chatham", "ON", "CA", 42.405, -82.191),
    "muirkirk / highgate": _p("Highgate", "ON", "CA", 42.536, -81.796),
    "oakwood-sunderland co-op": _p("Sunderland", "ON", "CA", 44.250, -79.050),
    "kokomo grain - t-l laf": _p("Lafayette", "IN", "US", 40.417, -86.875),
    "kokomo grain - adm fkt": _p("Frankfort", "IN", "US", 40.279, -86.511),
    "kokomo grain - kokomo": _p("Kokomo", "IN", "US", 40.486, -86.134),
    # Ambiguous town names pinned to the proven place
    "london": _p("London", "ON", "CA", 42.985, -81.245),
    "wyoming": _p("Wyoming", "ON", "CA", 42.917, -82.021),
    "windsor": _p("Windsor", "ON", "CA", 42.315, -83.036),
    "rochester": _p("Rochester", "IN", "US", 41.064, -86.216),
    "evansville": _p("Evansville", "WI", "US", 42.779, -89.298),
    "elgin": _p("Elgin", "IA", "US", 42.984, -91.632),
}

# Aggregate / regional names that are not a place. Never geocode.
UNRESOLVABLE = {
    "hc locations", "snobelen - northern locations", "quebec fob",
    "huron fob", "kent fob", "lamb fob", "mdsx fob", "us rep",
    "united states", "chatham-kent avg", "london avg", "essex cty",
    "w o feed", "allied cooperative", "ganaraska grain",
    "south essex grain", "beach",
}

_SUFFIX_RE = re.compile(
    r"\s+(branch|hdc|glg|thompsons?|transfer|crusher|ethanol|elevator|terminal|plant|co-?op|feed mill|shuttle|grain)$",
    re.IGNORECASE,
)
# Board prefix that is a company acronym, not part of the town:
# "AGP Manning" -> Manning. Only known acronyms, never generic words.
_PREFIX_RE = re.compile(r"^(AGP|CGB|ADM|CHS|CVA)\s+", re.IGNORECASE)
_PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")


STATE_PROVINCE_NAMES = {
    "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba",
    "NB": "New Brunswick", "NL": "Newfoundland and Labrador",
    "NS": "Nova Scotia", "ON": "Ontario", "PE": "Prince Edward Island",
    "QC": "Quebec", "SK": "Saskatchewan",
    "AL": "Alabama", "AR": "Arkansas", "AZ": "Arizona", "CO": "Colorado",
    "DE": "Delaware", "GA": "Georgia", "IA": "Iowa", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "KS": "Kansas", "KY": "Kentucky",
    "LA": "Louisiana", "MD": "Maryland", "MI": "Michigan", "MN": "Minnesota",
    "MO": "Missouri", "MS": "Mississippi", "MT": "Montana", "NC": "North Carolina",
    "ND": "North Dakota", "NE": "Nebraska", "NY": "New York", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "VA": "Virginia",
    "WA": "Washington", "WI": "Wisconsin", "WY": "Wyoming",
}
_CA_PROVINCES = {"AB", "BC", "MB", "NB", "NL", "NS", "ON", "PE", "QC", "SK"}


# Company -> state/province hint (2026-12-25 big address batch).
# Adam: company + town search finds most addresses; the stored board
# row often has only the town ("ABILENE") with no state, so the
# geocoder rightly refused to guess KS vs TX. The company IS known
# for each bid, and these companies' grain locations sit in one
# state/province (verified against their location pages Dec 25), so
# the hint disambiguates without guessing. Multi-state companies
# (River Valley IA/IL, Scoular, CGB, Andersons, P&H) are NOT listed:
# their towns need exact registry entries or a state in the name.
# Exceptions: towns where the company also operates out-of-state;
# hint returns None there so the row stays pending, never misplaced.
COMPANY_STATE_HINTS: dict[str, str] = {
    "producer ag": "KS", "mkc": "KS", "mid kansas": "KS",
    "ag valley": "NE",
    "central united": "MN", "united farmers cooperative": "MN",
    "frontier cooperative": "NE", "frontier coop": "NE",
    "cfs": "MN", "central farm service": "MN",
    "farmers win": "IA",
    "kokomo grain": "IN",
    "nexus cooperative": "IA", "nexus coop": "IA",
    "five star cooperative": "IA",
    "mid iowa": "IA",
    "linn coop": "IA",
    "alcivia": "WI",
    "country visions": "WI",
    "heritage cooperative": "OH",
    "luckey farmers": "OH",
    "evergreen fs": "IL",
    "allied cooperative": "WI",
    "agtegra": "SD",
    "aurora cooperative": "NE",
    "skyland grain": "KS",
    "smithfield grain": "MO",
    "great lakes grain": "ON",
    "hensall": "ON",
    "snobelen": "ON",
    "wanstead": "ON",
    "dg global": "ON",
    # No LAC hint: its board names are farm names (Munro), not towns.
    "ganaraska": "ON",
    "wilson farms": "ON",
    "collwest": "ON",
    "frenchman valley": "NE", "fvc": "NE",
}
COMPANY_STATE_EXCEPTIONS: dict[str, set[str]] = {
    # Producer Ag also lists MO (Drexel/Harwood/Metz) + OK (Medford).
    "producer ag": {"drexel", "harwood", "metz", "medford"},
    "mkc": {"drexel", "harwood", "metz", "medford"},
    # Ag Valley Norton is KS agronomy; Norton NE exists, never hint it.
    "ag valley": {"norton", "jennings"},  # KS grain sites
    # Agtegra Eldridge is ND.
    "agtegra": {"eldridge"},
    # Hensall Owendale is MI.
    "hensall": {"owendale"},
}


def company_state_hint(company_name: str | None, town: str | None = None) -> str | None:
    """Proven single-state hint for a company, or None.

    Longest key first so "frontier cooperative" wins over shorter
    substrings. Exception towns return None (stay pending).
    """
    name = " ".join((company_name or "").casefold().replace("_", " ").replace("-", " ").split())
    if not name:
        return None
    for key in sorted(COMPANY_STATE_HINTS, key=len, reverse=True):
        if key in name:
            if town and town.casefold().strip() in COMPANY_STATE_EXCEPTIONS.get(key, set()):
                return None
            return COMPANY_STATE_HINTS[key]
    return None


def parse_town_state(location_name: str) -> tuple[str | None, str | None]:
    """(town, state/province abbr) from a board location.

    Handles the common ``"David City, NE"`` board form, which carries
    its own disambiguation and should never sit pending.
    """
    name = " ".join((location_name or "").split()).strip()
    if not name or name.casefold() in UNRESOLVABLE:
        return None, None
    if " - " in name:  # "Company - Town" / "Town - Company"
        name = name.split(" - ", 1)[1].strip()
    if " / " in name:
        name = name.split(" / ", 1)[0].strip()
    name = _PREFIX_RE.sub("", name).strip()
    name = _PAREN_RE.sub("", name).strip()
    state = None
    m = re.match(r"^(?P<town>.+?),\s*(?P<state>[A-Z]{2})$", name)
    if m and m.group("state") in STATE_PROVINCE_NAMES:
        name, state = m.group("town").strip(), m.group("state")
    prev = None
    while prev != name:
        prev = name
        name = _SUFFIX_RE.sub("", name).strip()
    return (name or None), state


def parse_town_candidate(location_name: str) -> str | None:
    """Best geocodable town name from a board location, or None."""
    return parse_town_state(location_name)[0]


def country_for_state(state_province: str | None) -> str | None:
    if not state_province:
        return None
    return "CA" if state_province.upper() in _CA_PROVINCES else "US"


def resolve_override(location_name: str) -> ResolvedPlace | None:
    return LOCATION_OVERRIDES.get(" ".join((location_name or "").split()).casefold())


def haversine_km(a_lat: float, a_lng: float, b_lat: float, b_lng: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp = math.radians(b_lat - a_lat)
    dl = math.radians(b_lng - a_lng)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def bounding_box(lat: float, lng: float, radius_km: float) -> tuple[float, float, float, float]:
    """(min_lat, max_lat, min_lng, max_lng) prefilter for SQL."""
    dlat = radius_km / 111.32
    dlng = radius_km / max(111.32 * math.cos(math.radians(lat)), 1e-6)
    return lat - dlat, lat + dlat, lng - dlng, lng + dlng


class NominatimGeocoder:
    """Cached, paced Nominatim client for the backfill job only.

    Nominatim usage policy: max 1 req/s, identifying User-Agent,
    results cached (we cache on the locations row). Country bias
    comes from the row's region/currency when known.
    """

    def __init__(self, *, min_interval_s: float = 1.05, client: httpx.Client | None = None):
        self._cache: dict[str, ResolvedPlace | None] = {}
        self._min_interval = min_interval_s
        self._last_call = 0.0
        self._client = client or httpx.Client(
            timeout=20,
            headers={"User-Agent": "GrainBids location indexing (grainbids.com)"},
        )

    def geocode(self, town: str, *, country: str | None = None,
                state_province: str | None = None) -> ResolvedPlace | None:
        query = ", ".join(p for p in [town, state_province] if p)
        key = f"{query}|{country or ''}".casefold()
        if key in self._cache:
            return self._cache[key]
        wait = self._min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        # Ask for several hits so ambiguity is visible. Taking hit #1
        # silently is how a facility lands in the wrong town/state.
        params = {"format": "jsonv2", "limit": "5", "addressdetails": "1", "q": query}
        if country:
            params["countrycodes"] = country.lower()
        else:
            params["countrycodes"] = "ca,us"
        try:
            res = self._client.get("https://nominatim.openstreetmap.org/search", params=params)
            self._last_call = time.monotonic()
            hits = res.json() if res.status_code == 200 else []
        except Exception:
            hits = []
        place = self._pick_unambiguous(
            hits, town=town, country=country, state_province=state_province)
        self._cache[key] = place
        return place

    @staticmethod
    def _pick_unambiguous(hits, *, town, country, state_province):
        """One proven hit or None — never a guess between towns.

        Filters to the requested country/state when known, then
        requires the surviving hits to agree on state/country and to
        cluster within 50 km. Distinct same-name towns (London ON vs
        London KY) with no hint return None and stay pending.
        """
        wanted_state = None
        if state_province:
            wanted_state = STATE_PROVINCE_NAMES.get(
                state_province.upper(), state_province).casefold()
        candidates = []
        for hit in hits or []:
            addr = hit.get("address") or {}
            hit_country = (addr.get("country_code") or "").upper() or None
            hit_state = addr.get("state")
            if country and hit_country and hit_country != country.upper():
                continue
            if wanted_state and hit_state and hit_state.casefold() != wanted_state:
                continue
            try:
                lat, lng = float(hit["lat"]), float(hit["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            candidates.append((lat, lng, hit_state, hit_country))
        if not candidates:
            return None
        states = {(s or "").casefold() for _la, _ln, s, _c in candidates if s}
        countries = {c for _la, _ln, _s, c in candidates if c}
        if len(states) > 1 or len(countries) > 1:
            return None
        lat0, lng0 = candidates[0][0], candidates[0][1]
        if any(haversine_km(lat0, lng0, la, ln) > 50 for la, ln, _s, _c in candidates[1:]):
            return None
        return ResolvedPlace(
            town=town,
            state_province=candidates[0][2],
            country=candidates[0][3] or (country.upper() if country else None),
            latitude=lat0,
            longitude=lng0,
            source="nominatim",
        )


    def geocode_address(self, street_address: str, city: str, *,
                        state_province: str | None = None,
                        country: str | None = None) -> ResolvedPlace | None:
        """Geocode a proven exact street address (registry entries
        that carry an address without coordinates)."""
        query = ", ".join(p for p in [street_address, city, state_province] if p)
        place = self.geocode(query, country=country, state_province=state_province)
        if place is None:
            return None
        if state_province and place.state_province:
            wanted = STATE_PROVINCE_NAMES.get(
                state_province.upper(), state_province).casefold()
            if place.state_province.casefold() != wanted:
                return None  # geocoded to the wrong state/province
        return ResolvedPlace(city, state_province or place.state_province,
                             place.country, place.latitude, place.longitude,
                             "nominatim_address")


def resolve_place(location_name: str, *, geocoder: NominatimGeocoder | None = None,
                  country: str | None = None) -> ResolvedPlace | None:
    """Override first; Nominatim only when a geocoder is supplied."""
    override = resolve_override(location_name)
    if override:
        return override
    town, state = parse_town_state(location_name)
    if town is None or geocoder is None:
        return None
    return geocoder.geocode(
        town, country=country or country_for_state(state), state_province=state)
