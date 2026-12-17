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
Expanded 2026-12-17 (+105): Great Lakes Grain, Snobelen, Wanstead,
Hensall, Parrish & Heimbecker, Ingredion, Greenfield, Collwest,
Vanden Bosch, Ganaraska, LAC + partners, Kokomo, Andersons, Scoular,
CGB, Skyland, Smithfield -- street from company/cited page (URL in
address_source), coordinates OSM/Nominatim geocode of that address.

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


def _f(company, street, city, prov, country, lat, lng, conf, source=SOURCE_NAME):
    return FacilityAddress(company, street, city, prov, country, lat, lng, conf, source)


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
    # Expanded 2026-12-17: Ontario first, then top US companies.
    # Street address from company location page / cited source per entry;
    # coordinates geocoded from that proven address via OSM/Nominatim.
    # Entries whose geocode resolved to the wrong town were excluded.
    _f('Great Lakes Grain', '2697 Tottenham Road', 'Beeton', 'ON', 'CA', 44.06012, -79.81588, 'address geocode (OSM/Nominatim)', 'http://myparisontario.ca/employers/central-ontario-fs/about'),
    _f('Great Lakes Grain', '2352 Jane St', 'Brigden', 'ON', 'CA', 42.81388, -82.28638, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/brigden'),
    _f('Great Lakes Grain', '335 Park Ave. E.', 'Chatham', 'ON', 'CA', 42.40162, -82.17058, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/chatham'),
    _f('Great Lakes Grain', '8617 Countryview Line', 'Oungah', 'ON', 'CA', 42.48137, -82.27978, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/oungah'),
    _f('Great Lakes Grain', '184 Windham Rd. 14', 'Delhi', 'ON', 'CA', 42.83556, -80.44577, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/delhi'),
    _f('Great Lakes Grain', '220 Elm St.', 'Aylmer', 'ON', 'CA', 42.78641, -80.98925, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/aylmer'),
    _f('Great Lakes Grain', '1107 Northumberland St.', 'Ayr', 'ON', 'CA', 43.3017, -80.46771, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/ayr'),
    _f('Great Lakes Grain', '211 McKellar St.', 'Glencoe', 'ON', 'CA', 42.75109, -81.70723, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/glencoe'),
    _f('Great Lakes Grain', '3956 Road 160', 'Mitchell', 'ON', 'CA', 43.45533, -81.17914, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/mitchell'),
    _f('Great Lakes Grain', '1261 Notre-Dame St.', 'Embrun', 'ON', 'CA', 45.26954, -75.29396, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/embrun'),
    _f('Great Lakes Grain', '2800 Comber Sideroad', 'Stoney Point', 'ON', 'CA', 42.31036, -82.54773, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/stoney-point'),
    _f('Great Lakes Grain', '1 Priscilla St.', 'Thamesville', 'ON', 'CA', 42.54854, -81.97827, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/thamesville'),
    _f('Great Lakes Grain', '260 Currie Rd.', 'Dutton', 'ON', 'CA', 42.63209, -81.46223, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/dutton'),
    _f('Great Lakes Grain', '190 Mill St.', 'Monkton', 'ON', 'CA', 43.59051, -81.08057, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/monkton'),
    _f('Great Lakes Grain', '6433 Road 131', 'Milverton', 'ON', 'CA', 43.55629, -80.92876, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/milverton'),
    _f('Great Lakes Grain', '2466 Ronald Road', 'Minesing', 'ON', 'CA', 44.44146, -79.84586, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/minesing'),
    _f('Great Lakes Grain', '8 Belle River Rd.', 'Cottam', 'ON', 'CA', 42.15426, -82.73225, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/cottam'),
    _f('Burgessville Grain & Feed', '10 Church St. E', 'Burgessville', 'ON', 'CA', 43.02424, -80.65062, 'address geocode (OSM/Nominatim)', 'https://www.burgessville.ca/_files/ugd/d25a2b_057239311a9442af9a5a46026cc7e919.pdf'),
    _f('Snobelen Farms', '1739 Colborne St E', 'Brantford', 'ON', 'CA', 43.14202, -80.23453, 'address geocode (OSM/Nominatim)', 'https://snobelenfarms.com/company/facilities/'),
    _f('Snobelen Farms', '323 Havelock Street', 'Lucknow', 'ON', 'CA', 43.95564, -81.51551, 'address geocode (OSM/Nominatim)', 'https://snobelenfarms.com/company/facilities/'),
    _f('Snobelen Farms', '36713 Dungannon Rd', 'Dungannon', 'ON', 'CA', 43.85741, -81.60701, 'address geocode (OSM/Nominatim)', 'https://snobelenfarms.com/company/facilities/'),
    _f('Snobelen Farms', '5711 Line 87', 'Listowel', 'ON', 'CA', 43.74595, -80.92009, 'address geocode (OSM/Nominatim)', 'https://snobelenfarms.com/company/facilities/'),
    _f('Wanstead Farmers Co-operative', '5322 Wanstead Road', 'Wyoming', 'ON', 'CA', 42.94896, -82.05083, 'address geocode (OSM/Nominatim)', 'https://fscooperatives.com/wansteadfarmerscoop/contact-us'),
    _f('Wanstead Farmers Co-operative', '3332 Nauvoo Road', 'Alvinston', 'ON', 'CA', 42.85336, -81.87258, 'address geocode (OSM/Nominatim)', 'https://www.sarnialambton.on.ca/business-directory'),
    _f('Hensall Co-op', '26831 New Ontario Road', 'Ailsa Craig', 'ON', 'CA', 43.13009, -81.54587, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '44538 Newry Road', 'Brussels', 'ON', 'CA', 43.72478, -81.19542, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '60 Irwin Street', 'Clinton', 'ON', 'CA', 43.60926, -81.53352, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '7147 Sideroad 12', 'Moorefield', 'ON', 'CA', 43.73969, -80.7368, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '1 Davidson Drive', 'Hensall', 'ON', 'CA', 43.438, -81.50541, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '6663 Perth Line 88', 'Gowanstown', 'ON', 'CA', 43.782, -80.94019, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '5334 Line 36 Perth East', 'Stratford', 'ON', 'CA', 43.39275, -80.98163, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '80085 Hensall Road', 'Seaforth', 'ON', 'CA', 43.54811, -81.3695, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Parrish & Heimbecker', '1106 Hwy 21', 'Kincardine', 'ON', 'CA', 44.30811, -81.48293, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('Parrish & Heimbecker', '1499 1st Av W', 'Owen Sound', 'ON', 'CA', 44.57911, -80.94156, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('Parrish & Heimbecker', '24 White Chapel Road', 'Prince Edward', 'ON', 'CA', 44.0345, -77.13881, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('Parrish & Heimbecker', '18262 Telephone Road', 'Trenton', 'ON', 'CA', 44.11639, -77.59881, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('Parrish & Heimbecker', '669 St Lawrence Street', 'Winchester', 'ON', 'CA', 45.08184, -75.34498, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('Ingredion', '4040 James Street', 'Cardinal', 'ON', 'CA', 44.78664, -75.37695, 'address geocode (OSM/Nominatim)', 'https://preview.ingredion.com/emea/en-uk/company/locations'),
    _f('Ingredion', '1100 Green Valley Road', 'London', 'ON', 'CA', 42.92306, -81.18169, 'address geocode (OSM/Nominatim)', 'https://preview.ingredion.com/emea/en-uk/company/locations'),
    _f('Greenfield Global', '141 Commerce Drive', 'Johnstown', 'ON', 'CA', 44.72928, -75.48268, 'address geocode (OSM/Nominatim)', 'https://greenfield.com/about-us/locations'),
    _f('Greenfield Global', '275 Bloomfield Road', 'Chatham', 'ON', 'CA', 42.38431, -82.22247, 'address geocode (OSM/Nominatim)', 'https://greenfield.com/about-us/locations'),
    _f('Collwest Grain', '2924 Sixth Line', 'Collingwood', 'ON', 'CA', 44.49317, -80.17984, 'address geocode (OSM/Nominatim)', 'https://www.collwestgrain.com/cbloc-2627'),
    _f('Vanden Bosch Elevators', '2809 County Road 7', 'Chesterville', 'ON', 'CA', 45.09367, -75.21919, 'address geocode (OSM/Nominatim)', 'https://www.yellowpages.ca/bus/Ontario/Chesterville/Vanden-Bosch-Elevators-Inc/102294415.html'),
    _f('Ganaraska Grain', '4566 Kellogg Rd', 'Port Hope', 'ON', 'CA', 43.99886, -78.36427, 'address geocode (OSM/Nominatim)', 'https://www.linkedin.com/company/ganaraska-grain'),
    _f('London Agricultural Commodities', '2 Sherwood Forest Lane', 'Port Colborne', 'ON', 'CA', 42.90747, -79.24614, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/port-colborne/'),
    _f('Hasta Farms', '6301 Line 81', 'Listowel', 'ON', 'CA', 43.7035, -80.98724, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/hasta/'),
    _f('Mattice Elevators', '1011 Concession 11', 'Hagersville', 'ON', 'CA', 42.94853, -80.01951, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/mattice/'),
    _f('Reesor Seed and Grain', '1256 Scugog Line 6', 'Port Perry', 'ON', 'CA', 44.08751, -79.003, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/reesor-port-perry/'),
    _f('Tara Farms', '6311 First line Rd.', 'Kars', 'ON', 'CA', 45.17546, -75.66242, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/tara-farms/'),
    _f('Van Kessel', '7515 Birnam Line', 'Warwick', 'ON', 'CA', 43.05344, -81.9109, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/van-kessel/'),
    _f('Kokomo Grain', '1002 W Morgan St', 'Kokomo', 'IN', 'US', 40.50537, -86.14194, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/kokomo-grain'),
    _f('The Andersons', '5728 Sebring Warner Rd', 'Greenville', 'OH', 'US', 40.09052, -84.61347, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/ohio'),
    _f('The Andersons', '515 Illinois Ave', 'Maumee', 'OH', 'US', 41.56836, -83.66619, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/ohio'),
    _f('The Andersons', '3822 SR 120', 'Metamora', 'OH', 'US', 41.71232, -83.91241, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/ohio'),
    _f('The Andersons', '26250 B Drive N', 'Albion', 'MI', 'US', 42.26399, -84.74661, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/michigan'),
    _f('The Andersons', '315 N Auburn Rd', 'Auburn', 'MI', 'US', 43.60709, -84.0693, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/michigan'),
    _f('The Andersons', '485 S Hemlock Road', 'Hemlock', 'MI', 'US', 43.41057, -84.22953, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/michigan'),
    _f('The Andersons', '313 S Ann St', 'Reading', 'MI', 'US', 41.83668, -84.74224, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/michigan'),
    _f('The Andersons', '4198 S Huron Rd', 'Standish', 'MI', 'US', 43.96016, -83.96027, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/michigan'),
    _f('Scoular', '75875 Road 351', 'Grainton', 'NE', 'US', 40.82363, -101.28501, 'address geocode (OSM/Nominatim)', 'https://www.scoular.com/locations/'),
    _f('Scoular', '10333 Northeast 30th Street', 'Pratt', 'KS', 'US', 37.68963, -98.71023, 'address geocode (OSM/Nominatim)', 'https://www.scoular.com/locations/'),
    _f('Scoular', '925 Factory Street', 'Fremont', 'NE', 'US', 41.42563, -96.48971, 'address geocode (OSM/Nominatim)', 'https://www.scoular.com/locations/'),
    _f('Scoular', '218 West Delta Street', 'Hancock', 'IA', 'US', 41.39096, -95.36432, 'address geocode (OSM/Nominatim)', 'https://www.scoular.com/locations/'),
    _f('Consolidated Grain & Barge', '1153 County Hwy 15', 'Gladstone', 'IL', 'US', 40.8621, -90.96742, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '377 West 1st Street', 'Dallas City', 'IL', 'US', 40.63563, -91.17396, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '13 Broadway Street', 'Nauvoo', 'IL', 'US', 40.55675, -91.39311, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '441 S N Front St', 'Oquawka', 'IL', 'US', 40.93403, -90.95721, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '210 George Street', 'Aurora', 'IN', 'US', 39.05892, -84.89899, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '5130 Port Road', 'Jeffersonville', 'IN', 'US', 38.315, -85.67225, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '2701 Bluff Rd', 'Mt. Vernon', 'IN', 'US', 37.9275, -87.87526, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '1035 MO-79', 'Louisiana', 'MO', 'US', 39.44417, -91.04162, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '896 South Walker', 'West Memphis', 'AR', 'US', 35.14291, -90.14949, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Consolidated Grain & Barge', '2301 N 30th St', 'Enid', 'OK', 'US', 36.41895, -97.83675, 'address geocode (OSM/Nominatim)', 'https://cgb.com/find-us/'),
    _f('Skyland Grain', '1125 West Oklahoma Ave', 'Ulysses', 'KS', 'US', 37.5766, -101.37233, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/skyland-grain/kansas'),
    _f('Skyland Grain', '509 NW Ave', 'Hugoton', 'KS', 'US', 37.18354, -101.35609, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/skyland-grain/kansas'),
    _f('Skyland Grain', '308 S Valley', 'Cunningham', 'KS', 'US', 37.64559, -98.42783, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/skyland-grain/kansas'),
    _f('Skyland Grain', '809 E Highland', 'Johnson', 'KS', 'US', 37.56293, -101.74714, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/skyland-grain/kansas'),
    _f('Smithfield Grain', '151 Broadway Ave', 'Gilman City', 'MO', 'US', 40.14124, -93.8715, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/smithfield/missouri'),
    _f('Smithfield Grain', '605 Front St', 'Laclede', 'MO', 'US', 39.7853, -93.16899, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/smithfield/missouri'),
    _f('Smithfield Grain', '1300 Murphy Mill Rd', 'Nevada', 'MO', 'US', 37.86477, -94.32575, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/smithfield/missouri'),
    _f('Smithfield Grain', '915 Shanklin Ave', 'Trenton', 'MO', 'US', 40.07638, -93.6104, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/smithfield/missouri'),
    _f('Great Lakes Grain', '1156 County Rd. 23, Kingsville', 'Arner', 'ON', 'CA', 42.06586, -82.82089, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/arner'),
    _f('Great Lakes Grain', '12077 Walker Road, McGregor', 'South Essex', 'ON', 'CA', 42.17217, -82.96803, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/south-essex-grain'),
    _f('Great Lakes Grain', '151 Lions Club Rd., Belle River', 'Rochester', 'ON', 'CA', 42.25081, -82.70745, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/rochester'),
    _f('Great Lakes Grain', '7708 Bentpath Line, Bothwell', 'Haggerty', 'ON', 'CA', 42.70624, -81.8997, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/haggerty-creek'),
    _f('Great Lakes Grain', '20325 Duart Rd.', 'Muirkirk', 'ON', 'CA', 42.51468, -81.77262, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/muirkirk'),
    _f('Great Lakes Grain', '55720 Jackson Line', 'Straffordville', 'ON', 'CA', 42.72567, -80.7709, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/straffordville'),
    _f('Great Lakes Grain', '88321 Toll Gate Line, Gorrie', 'MacEwen', 'ON', 'CA', 43.84351, -81.05013, 'address geocode (OSM/Nominatim)', 'https://www.greatlakesgrain.com/locations/location-detail/macewen-farms'),
    _f('Snobelen Farms', '2375 Bruce Road 20', 'Tiverton', 'ON', 'CA', 44.26694, -81.4371, 'address geocode (OSM/Nominatim)', 'https://snobelenfarms.com/company/facilities/'),
    _f('Hensall Co-op', '47228 Ron McNeil Line', 'Aylmer', 'ON', 'CA', 42.81105, -81.14942, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '2451 Line 47', 'Gads Hill Station', 'ON', 'CA', 43.46167, -80.79016, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '40376 Londesboro Road', 'Londesborough', 'ON', 'CA', 43.68986, -81.45911, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '39156 Westfield Road', 'Blyth', 'ON', 'CA', 43.7967, -81.4567, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '43269 Amberley Road', 'Bluevale', 'ON', 'CA', 43.87014, -81.29235, 'address geocode (OSM/Nominatim)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Parrish & Heimbecker', '20 Thames Rd.', 'Saint Marys', 'ON', 'CA', 43.26102, -81.16308, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('Parrish & Heimbecker', '40605 Walton Road', 'Blyth', 'ON', 'CA', 43.72798, -81.4094, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('Parrish & Heimbecker', '1855 Shantz Station Road', 'Breslau', 'ON', 'CA', 43.52022, -80.39787, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('Parrish & Heimbecker', '1765 McKenzie Street', 'Kerwood', 'ON', 'CA', 42.94657, -81.74195, 'address geocode (OSM/Nominatim)', 'https://parrishandheimbecker-ag.com/find-a-location/'),
    _f('London Agricultural Commodities', '6 Centre Side Rd', 'Tupperville', 'ON', 'CA', 42.58953, -82.26977, 'address geocode (OSM/Nominatim)', 'https://www.linkedin.com/company/london-agricultural-commodities-inc.'),
    _f('Charwen Farms', '7284 9th Line', 'Thornton', 'ON', 'CA', 44.07612, -79.85727, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/charwen/'),
    _f('Greydafton Grain', '866 Wicklow Road', 'Grafton', 'ON', 'CA', 44.00416, -77.98013, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/greydafton-grain/'),
    _f('Sandison Elevators', '20878 Four Rod Rd.', 'Charing Cross', 'ON', 'CA', 42.24782, -82.10242, 'address geocode (OSM/Nominatim)', 'https://www.londonag.com/contact/sandison/'),
    _f('The Andersons', '13600 Anderson Rd', 'White Pigeon', 'MI', 'US', 41.76565, -85.68357, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/the-andersons/michigan'),
    _f('Scoular', '15 Quail Run', 'Adrian', 'MO', 'US', 38.42073, -94.35016, 'address geocode (OSM/Nominatim)', 'https://www.scoular.com/locations/'),
    _f('Scoular', '5750 Greenville Falls-Clayton Rd', 'Covington', 'OH', 'US', 40.1435, -84.39338, 'address geocode (OSM/Nominatim)', 'https://www.scoular.com/locations/'),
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
