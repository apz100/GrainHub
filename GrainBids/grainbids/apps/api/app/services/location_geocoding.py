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
    r"\s+(branch|hdc|glg|thompsons?|transfer|crusher|ethanol|elevator|terminal|plant|co-?op)$",
    re.IGNORECASE,
)
_PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")


def parse_town_candidate(location_name: str) -> str | None:
    """Best geocodable town name from a board location, or None."""
    name = " ".join((location_name or "").split()).strip()
    if not name or name.casefold() in UNRESOLVABLE:
        return None
    if " - " in name:  # "Company - Town" / "Town - Company"
        # Dominant board pattern is "Company - Town".
        name = name.split(" - ", 1)[1].strip()
    if " / " in name:
        name = name.split(" / ", 1)[0].strip()
    name = _PAREN_RE.sub("", name)
    prev = None
    while prev != name:
        prev = name
        name = _SUFFIX_RE.sub("", name).strip()
    return name or None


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
        params = {"format": "jsonv2", "limit": "1", "addressdetails": "1", "q": query}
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
        place = None
        if hits:
            hit = hits[0]
            addr = hit.get("address") or {}
            place = ResolvedPlace(
                town=town,
                state_province=addr.get("state"),
                country=(addr.get("country_code") or country or "").upper() or None,
                latitude=float(hit["lat"]),
                longitude=float(hit["lon"]),
                source="nominatim",
            )
        self._cache[key] = place
        return place


    def geocode_address(self, street_address: str, city: str, *,
                        state_province: str | None = None,
                        country: str | None = None) -> ResolvedPlace | None:
        """Geocode a proven exact street address (registry entries
        that carry an address without coordinates)."""
        query = ", ".join(p for p in [street_address, city, state_province] if p)
        place = self.geocode(query, country=country)
        if place is None:
            return None
        return ResolvedPlace(city, state_province or place.state_province,
                             place.country, place.latitude, place.longitude,
                             "nominatim_address")


def resolve_place(location_name: str, *, geocoder: NominatimGeocoder | None = None,
                  country: str | None = None) -> ResolvedPlace | None:
    """Override first; Nominatim only when a geocoder is supplied."""
    override = resolve_override(location_name)
    if override:
        return override
    town = parse_town_candidate(location_name)
    if town is None or geocoder is None:
        return None
    return geocoder.geocode(town, country=country)
