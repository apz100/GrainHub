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
    county: str | None = None  # Nominatim address county (Dec 29)


def _p(town, prov, country, lat, lng):
    return ResolvedPlace(town, prov, country, lat, lng, "override")


# Proven board-location -> place. Keys are casefolded board names.
# Town-centre coordinates. Add a row here whenever a board name is
# ambiguous or does not contain its town.
LOCATION_OVERRIDES: dict[str, ResolvedPlace] = {
    # Eastern Ontario / Ottawa radius (the reported failure)
    "north gower": _p("North Gower", "ON", "CA", 45.132, -75.717),
    # Dec 25 whole-amount batch: board label hides the town (farm
    # name, other-company delivery point, company-only label) or the
    # proven street address has unverified coordinates. Town-centre
    # only, labelled as such; never exact.
    'yanka': _p('David City', 'NE', 'US', 41.2527355, -97.1300668),
    'agp sheldon': _p('Sheldon', 'IA', 'US', 43.1816, -95.8533),
    'dlvd agp aberdeen': _p('Aberdeen', 'SD', 'US', 45.4647, -98.4865),
    'agp aberdeen': _p('Aberdeen', 'SD', 'US', 45.4647, -98.4865),
    'dlvd agp dawson': _p('Dawson', 'MN', 'US', 44.932738, -96.054481),
    'heartland st anthony': _p('Fort Recovery', 'OH', 'US', 40.4131, -84.7766),
    'latty grain': _p('Paulding', 'OH', 'US', 41.1384, -84.5783),
    'chatham oungah': _p('Chatham', 'ON', 'CA', 42.4048, -82.1910),
    'shell rock soy proc': _p('Shell Rock', 'IA', 'US', 42.7110823, -92.5820962),
    'cargill iowa falls': _p('Iowa Falls', 'IA', 'US', 42.5214, -93.2624),
    'hallview': _p('Alliston', 'ON', 'CA', 44.1539369, -79.8692321),
    'munro': _p('Inwood', 'ON', 'CA', 42.8180452, -81.9824943),
    'chalfin': _p('Fults', 'IL', 'US', 38.1661647, -90.2159496),
    'kempers': _p('Fults', 'IL', 'US', 38.1661647, -90.2159496),
    'ferrin': _p('Carlyle', 'IL', 'US', 38.6103264, -89.3725796),
    'olin': _p('Olin', 'IA', 'US', 41.9979885, -91.1420071),
    'sunbury': _p('Wilton', 'IA', 'US', 41.5889154, -91.0168179),
    'rice county mkc': _p('Sterling', 'KS', 'US', 38.2100112, -98.2070059),
    'newport': _p('Anthony', 'KS', 'US', 37.1533554, -98.0311728),
    'wild horse': _p('Copeland', 'KS', 'US', 37.5419685, -100.6296),
    'livingston point ky': _p('Ledbetter', 'KY', 'US', 37.056212, -88.4771417),
    'hastings ne grain terminal': _p('Hastings', 'NE', 'US', 40.5861322, -98.3898883),
    'ace ethanol llc': _p('Stanley', 'WI', 'US', 44.9601286, -90.9375004),
    'elite octane': _p('Atlantic', 'IA', 'US', 41.403691, -95.0138705),
    'daykin milling llc': _p('Daykin', 'NE', 'US', 40.322224, -97.298653),
    'howells milling llc': _p('Howells', 'NE', 'US', 41.7250059, -97.0028133),
    'norfolk crush llc': _p('Norfolk', 'NE', 'US', 42.0283379, -97.4169964),
    'sandhills renewable energy llc': _p('Atkinson', 'NE', 'US', 42.5313912, -98.9781525),
    'husker ag plainview': _p('Plainview', 'NE', 'US', 42.349618, -97.7934793),
    'plymouth energy merrill': _p('Merrill', 'IA', 'US', 42.7196653, -96.2481127),
    'christensen farms fc': _p('Forest City', 'IA', 'US', 43.2626747, -93.6376741),
    'gge mason city': _p('Mason City', 'IA', 'US', 43.1524574, -93.2017941),
    'valero charles city': _p('Charles City', 'IA', 'US', 43.0662177, -92.6794258),
    'poet fairbank': _p('Fairbank', 'IA', 'US', 42.639211, -92.0488762),
    'poet shell rock': _p('Shell Rock', 'IA', 'US', 42.7110823, -92.5820962),
    'srsp': _p('Shell Rock', 'IA', 'US', 42.7110823, -92.5820962),
    'bunge cb': _p('Council Bluffs', 'IA', 'US', 41.258841, -95.8519484),
    'sire cb': _p('Council Bluffs', 'IA', 'US', 41.258841, -95.8519484),
    'green plains cc': _p('Central City', 'NE', 'US', 41.1158475, -98.0017249),
    'incobrasa': _p('Gilman', 'IL', 'US', 40.7667015, -87.992262),
    'cargill starch': _p('Cedar Rapids', 'IA', 'US', 41.9758872, -91.6704053),
    'shell rock soy processing': _p('Shell Rock', 'IA', 'US', 42.7110823, -92.5820962),
    'agp manning': _p('Manning', 'IA', 'US', 41.9092293, -95.0650571),
    'agp hastings': _p('Hastings', 'NE', 'US', 40.5861322, -98.3898883),
    'agp dawson': _p('Dawson', 'MN', 'US', 44.932738, -96.054481),
    'granite falls energy': _p('Granite Falls', 'MN', 'US', 44.8099575, -95.5455752),
    'mn soy brewster': _p('Brewster', 'MN', 'US', 43.698573, -95.4686153),
    'agp mason city': _p('Mason City', 'IA', 'US', 43.1524574, -93.2017941),
    'emmetsburg agp': _p('Emmetsburg', 'IA', 'US', 43.1108076, -94.6781897),
    'toledo elevator': _p('Toledo', 'OH', 'US', 41.6529143, -83.5378173),
    'lac mattice railview': _p('Hagersville', 'ON', 'CA', 42.961976, -80.0517133),
    'mattice railview': _p('Hagersville', 'ON', 'CA', 42.961976, -80.0517133),
    'cargill albion': _p('Albion', 'NE', 'US', 41.6929347, -98.0012269),
    'cargill blair': _p('Blair', 'NE', 'US', 41.5438035, -96.1360014),
    'adm fremont': _p('Fremont', 'NE', 'US', 41.4338363, -96.4960449),
    'hawkeye pride': _p('Corwith', 'IA', 'US', 42.9929191, -93.9573642),
    'holmes': _p('Clarion', 'IA', 'US', 42.7317899, -93.7321871),
    'williams gin grain': _p('Frost', 'TX', 'US', 32.0801526, -96.8066612),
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
    "south essex grain", "beach", "any wanstead branch",
    "all locations", "essex farm wet", "stl river direct", "hta",
    "to buy for hcp sales", "sunrise", "farmers cooperative society",
    "heritage grain cooperative - beans - cash",
    "heritage grain cooperative - corn - cash",
    "heritage grain cooperative - wheat - cash",
    "heritage grain cooperative - heritage grain cooperative",
    "heritage grain cooperative - legacy grain",
    "elkhart - hough - rolla area", "johnson - ulysses - n sublette",
    "kendall - midway - lydia",
    "moscow, dermot, kismet, pleasant valley", "olton area",
    "spearman - gruver - texline", "almena cameron ridgeland",
}

# Ontario board labels stored as "<town> Corn/Soybeans" with the
# company dropped upstream (Dec 25 whole-amount audit: 134 rows).
# The town is in Ontario in this board context; exact company
# facility is NOT proven by the label alone, so these resolve only
# to labelled town-centre, never to a guessed company address.
ONTARIO_BOARD_TOWNS = {
    "alliston", "amberly", "arner", "aylmer", "ayr", "beeton",
    "belmore", "blenheim", "brigden", "brinston", "burford",
    "cardinal", "cargill on", "chatham ethanol", "chatham/oungah",
    "collingwood", "dalkeith", "delhi", "dresden", "exeter",
    "forest", "grand valley", "guelph", "hagersville", "haggerty",
    "hamilton transfer transfer", "kent bridge", "lansdowne",
    "lindsay", "listowel", "london", "lucknow", "mcgregor",
    "milverton", "mitchell glg", "mitchell thompsons", "monkton",
    "north gower", "norwich", "oakwood-sunderland co-op",
    "palmerston", "park hill", "pontypool", "port albert",
    "port colborne transfer", "port perry", "prescott",
    "prescott transfer", "putnam", "rochester", "seaforth",
    "straffordville", "sunderland", "tavistock", "thamesville",
    "thornton", "trenton", "tupperville", "varna", "wheatley",
    "winchester", "windsor crusher", "woodstock", "wyoming",
}

# Commodity words boards append to the town ("Amberly Corn",
# "Ada Beans", "Anthony Milo" — price-source catalogue). Only
# words evidenced on boards; never strip "- Cash" etc., which is
# what keeps Heritage "- Corn - Cash" aggregates aggregate.
_COMMODITY_SUFFIX_RE = re.compile(
    r"\s+(corn|soybeans?|beans|wheat|barley|oats|canola|milo|"
    r"sorghum|rye|flax)$", re.IGNORECASE)

# FMN Ontario delivery points missing from ONTARIO_BOARD_TOWNS
# (catalogue 86-point list + dropdown-only Sarnia/Goderich/Kintore/
# Maxville/Chatham/Durham). Several names also exist in the US
# (Glencoe MN, Grafton ND, Durham NC), so these hint Ontario ONLY
# when a commodity suffix was stripped — the proven FMN
# "<town> Corn/Soybeans" label pattern. A plain "Glencoe" board
# row gets no hint and stays pending rather than risk wrong state.
ONTARIO_BOARD_TOWNS_SUFFIXED = {
    "brantford", "burgessville", "chatham", "durham", "glencoe",
    "goderich", "grafton", "highgate", "kintore", "maxville",
    "port colborne", "sarnia",
}


def strip_commodity_suffix(name: str | None) -> str:
    text = " ".join((name or "").split()).strip()
    prev = None
    while prev != text:
        prev = text
        # "Amberly - Corn" -> "Amberly -" -> "Amberly"
        text = _COMMODITY_SUFFIX_RE.sub("", text).strip().rstrip("-").strip()
    return text


def board_province_hint(location_name: str | None) -> str | None:
    """ON for proven Ontario town+commodity board labels, else None."""
    raw = " ".join((location_name or "").split()).strip()
    base = strip_commodity_suffix(raw).casefold()
    if base in ONTARIO_BOARD_TOWNS:
        return "ON"
    if base != raw.casefold() and base in ONTARIO_BOARD_TOWNS_SUFFIXED:
        return "ON"
    return None


def is_aggregate_name(location_name: str | None,
                      company_name: str | None = None) -> bool:
    """Regional/area average or multi-location label: no facility."""
    label = " ".join((location_name or "").split()).strip()
    base = strip_commodity_suffix(label).casefold()
    tail = strip_commodity_suffix(label.rsplit(" - ", 1)[-1]).casefold()
    if base in UNRESOLVABLE or label.casefold() in UNRESOLVABLE:
        return True
    if tail in UNRESOLVABLE:
        return True
    company = (company_name or "").casefold()
    if "usda ams" in company:
        # AMS reports are simple averages of surveyed bids in a
        # region/town bucket; no company facility is named.
        return True
    if "skyland" in company and ("area" in base or base.count("-") >= 1
                                  or "," in base):
        return True
    return False

_SUFFIX_RE = re.compile(
    r"\s+(branch|hdc|glg|thompsons?|transfer|crusher|ethanol|elevator|terminal|plant|co-?op|feed ?mill|shuttle|grain|downtown|jch|grain north)$",
    re.IGNORECASE,
)
# Board prefix that is a company acronym, not part of the town:
# "AGP Manning" -> Manning. Only known acronyms, never generic words.
_PREFIX_RE = re.compile(
    r"^(AGP|CGB|ADM|CHS|CVA|CFE|MPS|DLVD|Heartland)\s+", re.IGNORECASE)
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
    # Dec 25 whole-amount batch (company pages checked in research):
    "gold eagle": "IA", "gateway fs": "IL", "mercer landmark": "OH",
    "new vision": "MN", "rugby farmers": "ND", "whiteleather": "OH",
    "centerra": "OH", "legacy farmers": "OH",
    "cooperative farmers elevator": "IA", "west con": "MN",
    "central valley ag": "NE", "arthur companies": "ND",
    "north dakota mill": "ND", "ace ethanol": "WI",
    "elite octane": "IA", "poet": "NE",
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
    # Gold Eagle also has Kiester, MN; Gateway Ste. Genevieve is MO;
    # CFE Bigelow/Rushmore MN, Hudson SD, Germantown->Paullina IA;
    # West-Con Milbank terminal is Twin Brooks, SD; Centerra Gene
    # Cooper is PA; Smithfield NC feed mills are not the MO hint.
    "gold eagle": {"kiester"},
    "gateway fs": {"ste. genevieve", "chalfin", "ferrin", "kempers"},
    "cooperative farmers elevator": {"bigelow", "rushmore", "hudson"},
    "west con": {"milbank"},
    "centerra": {"gene cooper farms"},
    "smithfield grain": {"bladenboro", "deep run", "kinston",
                         "laurinburg"},
    "central valley ag": {"plymouth energy-merrill", "merrill"},
}


# Proven out-of-state facilities for otherwise single-state companies:
# (company key, board town) -> state. Checked before exceptions so a
# town-centre fallback still lands in the right state if the exact
# registry entry cannot be geocoded.
COMPANY_TOWN_STATE_OVERRIDES: dict[tuple[str, str], str] = {
    ("smithfield grain", "bladenboro"): "NC",
    ("smithfield grain", "deep run"): "NC",
    ("smithfield grain", "kinston"): "NC",
    ("smithfield grain", "laurinburg"): "NC",
    ("gateway fs", "ste. genevieve"): "MO",
    ("cooperative farmers elevator", "bigelow"): "MN",
    ("cooperative farmers elevator", "rushmore"): "MN",
    ("cooperative farmers elevator", "hudson"): "SD",
    ("west con", "milbank"): "SD",
    ("centerra", "gene cooper farms"): "PA",
    ("central valley ag", "merrill"): "IA",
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
            if town:
                override = COMPANY_TOWN_STATE_OVERRIDES.get(
                    (key, town.casefold().strip()))
                if override:
                    return override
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
    if not name or is_aggregate_name(name):
        return None, None
    name = strip_commodity_suffix(name)
    if name.casefold() in UNRESOLVABLE:
        return None, None
    if " - " in name:  # "Company - Town" / "Town - Company"
        head, tail = (p.strip() for p in name.split(" - ", 1))
        # "Amberly - Corn": tail is the commodity, head is the town.
        name = head if _COMMODITY_SUFFIX_RE.fullmatch(f" {tail}") else tail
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
        # Interleave: "Amberly Corn Elevator" and "Amberly Elevator
        # Corn" both reduce to Amberly; either strip alone stalls.
        name = _SUFFIX_RE.sub("", name).strip()
        name = strip_commodity_suffix(name)
    if name.casefold() in UNRESOLVABLE:
        return None, None
    return (name or None), state


def parse_town_candidate(location_name: str) -> str | None:
    """Best geocodable town name from a board location, or None."""
    return parse_town_state(location_name)[0]


def country_for_state(state_province: str | None) -> str | None:
    if not state_province:
        return None
    return "CA" if state_province.upper() in _CA_PROVINCES else "US"


def _override_key(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", (text or "").casefold())
    return " ".join(cleaned.split())


def resolve_override(location_name: str) -> ResolvedPlace | None:
    raw = " ".join((location_name or "").split()).casefold()
    candidates = [raw, strip_commodity_suffix(raw).casefold(),
                  _override_key(raw),
                  _override_key(strip_commodity_suffix(raw))]
    # "Company - AGP, Dawson" -> try the part after the dash too.
    if " - " in raw:
        tail = raw.rsplit(" - ", 1)[1]
        candidates += [tail, _override_key(tail)]
    for key in candidates:
        hit = LOCATION_OVERRIDES.get(key)
        if hit is not None:
            return hit
    return None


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


def county_from_address(addr: dict | None) -> str | None:
    """County name from Nominatim addressdetails (Dec 29).

    US: "Howard County". Ontario: "Norfolk County",
    "Prescott and Russell Counties", regional municipalities under
    ``county`` too. Single-tier cities (London, Windsor, Hamilton)
    return None honestly — never invent a county for them.
    ``state_district`` is a fallback only where OSM uses it for the
    county-equivalent; blank stays None.
    """
    addr = addr or {}
    for key in ("county", "state_district"):
        value = str(addr.get(key) or "").strip()
        if value:
            return value
    return None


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
                state_province: str | None = None,
                settlement_only: bool = True) -> ResolvedPlace | None:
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
            hits, town=town, country=country, state_province=state_province,
            settlement_only=settlement_only)
        self._cache[key] = place
        return place

    _SETTLEMENT_TYPES = {"city", "town", "village", "hamlet", "suburb",
                         "municipality", "borough", "township"}

    @staticmethod
    def _pick_unambiguous(hits, *, town, country, state_province,
                          settlement_only=True):
        """One proven hit or None — never a guess between towns.

        Filters to the requested country/state when known, then
        requires the surviving hits to agree on state/country and to
        cluster within 50 km. Distinct same-name towns (London ON vs
        London KY) with no hint return None and stay pending.

        Town lookups (settlement_only) first restrict to exact-name
        settlement hits: Nominatim fuzzy hits polluted the candidate
        set and failed real towns twice (Dec 25: "Blenheim, ON"
        returned Blenheim town plus Blandford-Blenheim township
        ~100 km away; "Amberly, ON" returned a farmyard and streets,
        no Amberly settlement at all). With no exact-name settlement
        hit the town stays pending — a street/farmyard namesake is
        never accepted as the town. Street-address geocoding passes
        settlement_only=False and keeps the cluster/state checks.
        """
        if settlement_only and hits:
            wanted = _override_key(town)
            exact = [h for h in hits
                     if _override_key(h.get("name") or "") == wanted
                     and (h.get("addresstype") in NominatimGeocoder._SETTLEMENT_TYPES
                          or h.get("type") in NominatimGeocoder._SETTLEMENT_TYPES)]
            if not exact:
                return None
            hits = exact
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
            candidates.append((lat, lng, hit_state, hit_country, county_from_address(addr)))
        if not candidates:
            return None
        states = {(s or "").casefold() for _la, _ln, s, _c, _co in candidates if s}
        countries = {c for _la, _ln, _s, c, _co in candidates if c}
        if len(states) > 1 or len(countries) > 1:
            return None
        lat0, lng0 = candidates[0][0], candidates[0][1]
        if any(haversine_km(lat0, lng0, la, ln) > 50 for la, ln, _s, _c, _co in candidates[1:]):
            return None
        return ResolvedPlace(
            town=town,
            state_province=candidates[0][2],
            country=candidates[0][3] or (country.upper() if country else None),
            latitude=lat0,
            longitude=lng0,
            source="nominatim",
            county=candidates[0][4],
        )


    def geocode_address(self, street_address: str, city: str, *,
                        state_province: str | None = None,
                        country: str | None = None) -> ResolvedPlace | None:
        """Geocode a proven exact street address (registry entries
        that carry an address without coordinates)."""
        query = ", ".join(p for p in [street_address, city, state_province] if p)
        place = self.geocode(query, country=country, state_province=state_province,
                             settlement_only=False)
        if place is None:
            return None
        if state_province and place.state_province:
            wanted = STATE_PROVINCE_NAMES.get(
                state_province.upper(), state_province).casefold()
            if place.state_province.casefold() != wanted:
                return None  # geocoded to the wrong state/province
        return ResolvedPlace(city, state_province or place.state_province,
                             place.country, place.latitude, place.longitude,
                             "nominatim_address", county=place.county)

    def reverse_county(self, latitude: float, longitude: float) -> str | None:
        """County for already-stored coordinates (Dec 29 backfill).

        One paced Nominatim /reverse call; result cached on the
        locations row by the caller, so each location is reversed
        once ever. Exact facility coords give the facility's county;
        town-centre coords give the town's county.
        """
        key = f"rev|{latitude:.5f},{longitude:.5f}"
        if key in self._cache:
            cached = self._cache[key]
            return cached.county if cached else None
        wait = self._min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        try:
            res = self._client.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={"format": "jsonv2", "lat": latitude, "lon": longitude,
                        "zoom": 10, "addressdetails": "1"})
            self._last_call = time.monotonic()
            addr = (res.json().get("address") or {}) if res.status_code == 200 else {}
        except Exception:
            addr = {}
        county = county_from_address(addr)
        self._cache[key] = ResolvedPlace(
            "", None, None, latitude, longitude, "nominatim_reverse",
            county=county) if county else None
        return county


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
