"""Exact facility address registry (Adam correction 2026-12-16).

Distances must be to the exact elevator/processor/export terminal,
not the town centre. This registry holds ONLY proven facility
addresses: entries seeded from the Great Lakes/St Lawrence terminal
geofence dataset (terminal-geofences/terminals.json, built
2026-12-12, 39 terminals) where coord_confidence proves a street
address / named facility point -- "address geocode" or "place
listing" with a numbered street berth, an AIS-catcher named terminal
point with a street address, or an OSM facility point. Every
"approx", "conflicting", harbour/river-only or unnumbered-road entry
stays OUT and keeps the honestly-labelled town-centre fallback.
No invented addresses: add an entry only with a source name/URL.

Matching is conservative: city must match AND a distinctive company
token must appear in the company or board location name (or a proven
board alias). Ambiguous multi-matches return None (fallback), never
a guess -- e.g. plain "Hamilton" matches three terminals.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SOURCE_NAME = "terminal-geofences/terminals.json (built 2026-12-12)"


@dataclass(frozen=True)
class FacilityAddress:
    company: str
    street_address: str | None
    city: str
    state_province: str
    country: str  # CA | US
    latitude: float | None
    longitude: float | None
    coord_confidence: str
    address_source: str = SOURCE_NAME


def _f(company, street, city, prov, country, lat, lng, conf):
    return FacilityAddress(company, street, city, prov, country, lat, lng, conf)


FACILITY_ADDRESSES: tuple[FacilityAddress, ...] = (
    _f('Superior Elevator ULC', '140 Darrel Ave Mission Island', 'Thunder Bay', 'ON', 'CA', 48.35582, -89.23333, 'address geocode'),
    _f('G3 Mission', '200 Darrel Ave', 'Thunder Bay', 'ON', 'CA', 48.35914, -89.25623, 'address geocode'),
    _f('Parrish & Heimbecker', '230 Harbour St', 'Goderich', 'ON', 'CA', 43.74358, -81.72257, 'address geocode'),
    _f('Cargill', '101 Exmouth St', 'Sarnia', 'ON', 'CA', 42.98547, -82.40887, 'address geocode'),
    _f('ADM Agri-Industries', '5550 Maplewood Dr Ojibway', 'Windsor', 'ON', 'CA', 42.26609, -83.10021, 'address geocode'),
    _f('G3', 'Pier 26, 475 Eastport Blvd', 'Hamilton', 'ON', 'CA', 43.27557, -79.78848, 'AIS-catcher named terminal point (checked 2026-12-12); Agrico fertilizer dock ~450 m SE - exclusion geofence applies'),
    _f('Parrish & Heimbecker', 'Pier 10, 231 Burlington St E', 'Hamilton', 'ON', 'CA', 43.27039, -79.8503, 'address geocode'),
    _f('Richardson', 'Pier 25, 155 Eastport Blvd', 'Hamilton', 'ON', 'CA', 43.27123, -79.78295, 'address geocode; Agrico fertilizer dock only ~219 m away - exclusion geofence + nearest-dock rule applies, verify berth face'),
    _f('London Agricultural Commodities', None, 'Port Colborne', 'ON', 'CA', 42.87356, -79.25283, 'OSM point'),
    _f('QSL Canada', '1050 Farewell St', 'Oshawa', 'ON', 'CA', 43.87302, -78.82677, 'place listing'),
    _f('ADM Milling Midland Elevator', '202 First St', 'Midland', 'ON', 'CA', 44.75136, -79.8893, 'address geocode'),
    _f('Port of Johnstown (township, open/tolling)', '3035 County Rd 2', 'Johnstown', 'ON', 'CA', 44.72957, -75.47757, 'address geocode'),
    _f('Richardson International (Quebec)', '10 Rue de la Reine', 'Sorel-Tracy', 'QC', 'CA', 46.04525, -73.11831, 'address geocode'),
    _f('G3 Canada', '300 Rue Dalhousie, Estuaire sector', 'Quebec City', 'QC', 'CA', 46.82096, -71.20313, 'address geocode'),
    _f('Louis Dreyfus Les Silos Port-Cartier', '188 boul Portage-des-Mousses', 'Port-Cartier', 'QC', 'CA', 50.03031, -66.80738, 'address geocode'),
    _f('CHS Inc', '41 Dock St (18M bu)', 'Superior', 'WI', 'US', 46.73909, -92.10134, 'address geocode'),
    _f('The DeLong Co', 'Jones Island 1711 S Carferry Dr', 'Milwaukee', 'WI', 'US', 43.01306, -87.89649, 'address geocode'),
    _f('General Mills Frontier Elevator', '54 S Michigan Ave (4M bu)', 'Buffalo', 'NY', 'US', 42.87226, -78.87606, 'address geocode'),
)

# Proven board-name aliases -> (company, city) registry key.
BOARD_ALIASES: dict[str, tuple[str, str]] = {
    "windsor crusher": ("ADM Agri-Industries", "Windsor"),
    "johnstown": ("Port of Johnstown (township, open/tolling)", "Johnstown"),
    "port colborne transfer": ("London Agricultural Commodities", "Port Colborne"),
}

_GENERIC = {"grain", "elevator", "elevators", "terminal", "terminals", "canada",
            "inc", "ulc", "co", "the", "of", "agri", "industries", "milling",
            "international", "agricultural", "commodities", "frontier", "mission"}


def _norm(text: str | None) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", (text or "").casefold()).split())


def _company_tokens(company: str) -> set[str]:
    return {t for t in _norm(company).split() if t not in _GENERIC and len(t) > 1}


def match_facility(location_name: str | None, *, company_name: str | None = None,
                   town: str | None = None, region: str | None = None) -> FacilityAddress | None:
    """Exact facility for a board location, or None (town-centre fallback)."""
    name = _norm(location_name)
    alias = BOARD_ALIASES.get(name)
    if alias:
        for f in FACILITY_ADDRESSES:
            if (f.company, f.city) == alias:
                return f
    haystack = f" {name} {_norm(company_name)} "
    place = f" {name} {_norm(town)} {_norm(region)} "
    matches = []
    for f in FACILITY_ADDRESSES:
        if f" {_norm(f.city)} " not in place and _norm(f.city) not in name:
            continue
        tokens = _company_tokens(f.company)
        if tokens and any(f" {t} " in haystack or f" {t}" in haystack for t in tokens):
            matches.append(f)
    return matches[0] if len(matches) == 1 else None
