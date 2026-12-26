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
Expanded again 2026-12-17 (+112 US top companies, -1 superseded OSM
point): Agtegra, CVA, Aurora, Heritage, Nexus, Mid Iowa, Five Star,
Linn, ALCIVIA, Country Visions, Luckey, Evergreen FS, Allied.
Expanded 2026-12-17 (+45 Canada remaining): DG Global, Wanstead,
Snobelen, Parrish & Heimbecker, ADM, Greenfield, Bunge Canada,
Viterra, Paterson, Richardson, G3, Cargill.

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
    # Expanded 2026-12-17 (US top companies): Agtegra, CVA, Aurora,
    # Heritage, Nexus, Mid Iowa, Five Star, Linn, ALCIVIA, Country
    # Visions, Luckey, Evergreen FS, Allied. Street from company
    # location page / cited source per entry (CVA/Aurora NE entries
    # from Nebraska state facility list -- verify elevator site);
    # coordinates OSM/Nominatim geocode, wrong-town matches excluded.
    _f('Agtegra', '250 W. 249th Street', 'Chamberlain', 'SD', 'US', 43.772018, -99.316664, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '124 King Avenue NE', 'Highmore', 'SD', 'US', 44.522726, -99.431547, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '1000 4th Street NW', 'Huron', 'SD', 'US', 44.370873, -98.231131, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '1005 Commercial Lane', 'Redfield', 'SD', 'US', 44.872455, -98.519752, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '111 Elevator Road', 'Willow Lake', 'SD', 'US', 44.625414, -97.635862, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '902 Railway Ave', 'Alpena', 'SD', 'US', 44.181871, -98.363870, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '605 Railroad Street', 'Lebanon', 'SD', 'US', 45.067794, -99.766818, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '13701 US Hwy 12', 'Andover', 'SD', 'US', 45.413975, -97.904124, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '111 S. Main Street', 'Herreid', 'SD', 'US', 45.841935, -100.069140, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '530 2nd Street S', 'Eldridge', 'ND', 'US', 46.903804, -98.852860, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '4020 Main Street', 'Java', 'SD', 'US', 45.506616, -99.886645, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('Agtegra', '200 Railroad Ave North', 'Erwin', 'SD', 'US', 44.489829, -97.442448, 'address geocode (OSM/Nominatim)', 'https://www.agtegra.com/locations'),
    _f('CVA', '340 E Oak St', 'Shelby', 'NE', 'US', 41.193946, -97.422671, 'address geocode (OSM/Nominatim)', 'https://www.mapquest.com/us/nebraska/central-valley-cooperative-350977885'),
    _f('CVA', '204 E. Court', 'Beloit', 'KS', 'US', 39.458157, -98.108862, 'address geocode (OSM/Nominatim)', 'https://alpha.creativecirclecdn.com/beloit/files/20241217-111819-51e-belca_423657_20241024.pdf'),
    _f('CVA', '108 E Cedar St', 'Bancroft', 'NE', 'US', 42.013864, -96.571712, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '303 Sherman', 'Benedict', 'NE', 'US', 41.005773, -97.606504, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '145 W Railway', 'Bradshaw', 'NE', 'US', 40.881977, -97.747874, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '425 Broadway St', 'Fullerton', 'NE', 'US', 41.362055, -97.968660, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '323 Willard Ave', 'Genoa', 'NE', 'US', 41.447164, -97.744045, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '211 A St', 'Hampton', 'NE', 'US', 40.878589, -97.884218, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '203 Oak St', 'Humphrey', 'NE', 'US', 41.692758, -97.483850, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '107 W 2nd St', 'Oakland', 'NE', 'US', 41.834430, -96.466914, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '465 Park Ave', 'Polk', 'NE', 'US', 41.076062, -97.783412, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '201 Main St', 'Stromsburg', 'NE', 'US', 41.112113, -97.598221, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '445 Main', 'West Point', 'NE', 'US', 41.836708, -96.712348, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('CVA', '823 Ave E', 'Wisner', 'NE', 'US', 41.986108, -96.912397, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '372 Midland St', 'Upland', 'NE', 'US', 40.317910, -98.900207, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '401 W Fairfield', 'Clay Center', 'NE', 'US', 40.521790, -98.058686, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '1140 S Lincoln Ave', 'Grand Island', 'NE', 'US', 40.910348, -98.342990, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '410 Railroad', 'Hardy', 'NE', 'US', 40.008164, -97.928565, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '108 N Adams', 'Harvard', 'NE', 'US', 40.617103, -98.095700, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '951 Oak St', 'Henderson', 'NE', 'US', 40.785491, -97.811905, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '223 S Mill St', 'Dannebrog', 'NE', 'US', 41.117968, -98.547261, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '7280 Gibbon Rd', 'Gibbon', 'NE', 'US', 40.744689, -98.855265, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '448 W Burton St', 'Ashton', 'NE', 'US', 41.250025, -98.801959, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '315 Ripley St', 'Elwood', 'NE', 'US', 40.590373, -99.862615, 'address geocode (OSM/Nominatim)', 'https://www.nebraska.gov/revenue/fuels/licenses/retail.txt'),
    _f('Aurora Cooperative', '703 G Street', 'Geneva', 'NE', 'US', 40.525624, -97.606014, 'address geocode (OSM/Nominatim)', 'https://www.manta.com/mb_53_C0_C9S/agriculture/geneva_ne'),
    _f('Heritage Cooperative', '301 Sumner Street', 'Arlington', 'OH', 'US', 40.8906349, -83.6477516, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '364 Lisbon Street', 'Canfield', 'OH', 'US', 41.0194857, -80.7697708, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '701 S Walnut Street', 'Fletcher', 'OH', 'US', 40.1369055, -84.1123217, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '330 S. Lincoln Avenue', 'Lisbon', 'OH', 'US', 40.7683662, -80.7737295, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '15090 Scottslawn Road', 'Marysville', 'OH', 'US', 40.1970394, -83.3261972, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '140 South Main Street', 'Mechanicsburg', 'OH', 'US', 40.0682898, -83.5516798, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '1013 Front Avenue SW', 'New Philadelphia', 'OH', 'US', 40.4909208, -81.4639442, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '520 W Wyandot Avenue', 'Upper Sandusky', 'OH', 'US', 40.8275020, -83.2873070, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '332 West Lincoln Avenue', 'Ada', 'OH', 'US', 40.7694767, -83.8263480, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Nexus Cooperative', '211 William St', 'Carpenter', 'IA', 'US', 43.4149698, -93.0183775, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '136 1st Street', 'Chapin', 'IA', 'US', 42.8363652, -93.2203821, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '1002 Main St', 'Elgin', 'IA', 'US', 42.9564850, -91.6422649, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '533 Bradford Street', 'Marble Rock', 'IA', 'US', 42.9652512, -92.8613402, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '207 14th St N', 'Northwood', 'IA', 'US', 43.4463878, -93.2132799, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '804 1st Ave NW', 'Rockford', 'IA', 'US', 43.0535327, -92.9580129, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '504 5th St', 'Rudd', 'IA', 'US', 43.1270720, -92.9041920, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '4701 Hickory Ave', 'Toeterville', 'IA', 'US', 43.4442360, -92.8908240, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '855 North Grant St', 'Manly', 'IA', 'US', 43.2960732, -93.2069391, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Nexus Cooperative', '24932 150th St', 'Sumner', 'IA', 'US', 42.8474064, -92.0813967, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/nexus'),
    _f('Mid Iowa Coop', '101 Main St', 'Beaman', 'IA', 'US', 42.2178970, -92.8234970, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Mid Iowa Coop', '1520 Rail Way', 'Cedar Falls', 'IA', 'US', 42.5521692, -92.4189536, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Mid Iowa Coop', '201 S Main St', 'Conrad', 'IA', 'US', 42.2239977, -92.8746891, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Mid Iowa Coop', '1986 Highway 3', 'Edgewood', 'IA', 'US', 42.6442588, -91.4173504, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Mid Iowa Coop', '2 Main St', 'Haverhill', 'IA', 'US', 41.9433440, -92.9606050, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Mid Iowa Coop', '602 Washington St', 'Hudson', 'IA', 'US', 42.4077119, -92.4540710, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Mid Iowa Coop', '2326 Benson-Shady Grove Ave', 'Jesup', 'IA', 'US', 42.4638863, -92.0558286, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Mid Iowa Coop', '401 Main St', 'Liscomb', 'IA', 'US', 42.1878860, -93.0070810, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Mid Iowa Coop', '1750 Broadway St', 'Waterloo', 'IA', 'US', 42.5321532, -92.3700558, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/mid-iowa-coop'),
    _f('Five Star Cooperative', '150 N Main St', 'Dougherty', 'IA', 'US', 42.9225297, -93.0420008, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '16 Main St', 'Hanlontown', 'IA', 'US', 43.2797675, -93.3786888, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '302 East Main St', 'Ionia', 'IA', 'US', 43.0340810, -92.4534910, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '205 N 1st St', 'Klemme', 'IA', 'US', 43.0087527, -93.6029690, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '1948 Union Ave', 'Lawler', 'IA', 'US', 43.0789994, -92.1409873, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '120 Center Street', 'Lime Springs', 'IA', 'US', 43.4477210, -92.2814920, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '3 Woodbridge St', 'Nashua', 'IA', 'US', 42.9525329, -92.5352241, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '420 East Main St', 'Rockwell', 'IA', 'US', 42.9851486, -93.1879558, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '101 West 1st St', 'Scarville', 'IA', 'US', 43.4693646, -93.6170146, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Five Star Cooperative', '111 N Weimer St', 'Ventura', 'IA', 'US', 43.1271041, -93.4790144, 'address geocode (OSM/Nominatim)', 'https://www.fivestarcoop.com/locations'),
    _f('Linn Coop', '301 Broadway', 'Springville', 'IA', 'US', 42.0604400, -91.4435890, 'address geocode (OSM/Nominatim)', 'https://www.linncoop.com/locations'),
    _f('Linn Coop', '375 35th St', 'Marion', 'IA', 'US', 42.0305558, -91.5741905, 'address geocode (OSM/Nominatim)', 'https://www.linncoop.com/locations'),
    _f('ALCIVIA', '930 10th Ave', 'Baldwin', 'WI', 'US', 44.967549, -92.375054, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/alcivia'),
    _f('ALCIVIA', '321 5th Ave', 'Belleville', 'WI', 'US', 42.867218, -89.531566, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/alcivia'),
    _f('ALCIVIA', '638 S Kane St', 'Burlington', 'WI', 'US', 42.667746, -88.276627, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/alcivia'),
    _f('ALCIVIA', '2586 Coffeytown Rd', 'Cottage Grove', 'WI', 'US', 43.064909, -89.205796, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/alcivia'),
    _f('ALCIVIA', '420 2nd Ave E', 'Durand', 'WI', 'US', 44.628539, -91.963090, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/alcivia'),
    _f('ALCIVIA', '404 Omaha Ave', 'Elmwood', 'WI', 'US', 44.780290, -92.152102, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/alcivia'),
    _f('ALCIVIA', '6631 N County Road M', 'Evansville', 'WI', 'US', 42.767813, -89.274384, 'address geocode (OSM/Nominatim)', 'https://www.alcivia.com/'),
    _f('ALCIVIA', '211 Miami Ave', 'Fall Creek', 'WI', 'US', 44.764237, -91.273394, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/alcivia'),
    _f('Country Visions Cooperative', 'W2468 County Rd E', 'Chilton', 'WI', 'US', 44.073096, -88.165718, 'address geocode (OSM/Nominatim)', 'https://www.countryvisionscoop.com/news/country-visions-news/covid-19-business-update-for-country-visions-3-24'),
    _f('Country Visions Cooperative', '430 First St', 'Random Lake', 'WI', 'US', 43.550008, -87.962512, 'address geocode (OSM/Nominatim)', 'https://www.countryvisionscoop.com/news/country-visions-news/covid-19-business-update-for-country-visions-3-24'),
    _f('Country Visions Cooperative', '110 Lincoln St', 'Whitelaw', 'WI', 'US', 44.146520, -87.825017, 'address geocode (OSM/Nominatim)', 'https://www.countryvisionscoop.com/news/country-visions-news/covid-19-business-update-for-country-visions-3-24'),
    _f('Country Visions Cooperative', '1220 W Park Ave', 'Kiel', 'WI', 'US', 43.921177, -88.043187, 'address geocode (OSM/Nominatim)', 'https://www.countryvisionscoop.com/'),
    _f('Country Visions Cooperative', '457 W 11th St', 'Fond du Lac', 'WI', 'US', 43.766785, -88.463627, 'address geocode (OSM/Nominatim)', 'https://www.countryvisionscoop.com/news/country-visions-news/covid-19-business-update-for-country-visions-3-24'),
    _f('Country Visions Cooperative', '1185 Willow Rd', 'Plymouth', 'WI', 'US', 43.733321, -87.921239, 'address geocode (OSM/Nominatim)', 'https://www.countryvisionscoop.com/news/country-visions-news/covid-19-business-update-for-country-visions-3-24'),
    _f('Country Visions Cooperative', '305 N 6th St', 'Reedsville', 'WI', 'US', 44.156383, -87.960068, 'address geocode (OSM/Nominatim)', 'https://www.countryvisionscoop.com/news/country-visions-news/covid-19-business-update-for-country-visions-3-24'),
    _f('Luckey Farmers', '12818 E. Gypsy Lane Rd', 'Bowling Green', 'OH', 'US', 41.357585, -83.646659, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/luckey-farmers'),
    _f('Luckey Farmers', '6770 N. Genoa-Clay Center Rd', 'Curtice', 'OH', 'US', 41.614499, -83.357602, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/luckey-farmers'),
    _f('Luckey Farmers', '23615 Lemoyne Rd', 'Lemoyne', 'OH', 'US', 41.493683, -83.473314, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/luckey-farmers'),
    _f('Luckey Farmers', '154 Dewey St', 'Lindsey', 'OH', 'US', 41.421458, -83.222218, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/luckey-farmers'),
    _f('Luckey Farmers', '101 E. State St', 'North Baltimore', 'OH', 'US', 41.180960, -83.678182, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/luckey-farmers'),
    _f('Luckey Farmers', '640 N. Locust St', 'Oak Harbor', 'OH', 'US', 41.519592, -83.145167, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/luckey-farmers'),
    _f('Luckey Farmers', '18675 Wall St', 'Tontogany', 'OH', 'US', 41.417989, -83.740521, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/luckey-farmers'),
    _f('Evergreen FS', '28532 E 200 North Rd', 'Le Roy', 'IL', 'US', 40.312022, -88.716860, 'address geocode (OSM/Nominatim)', 'https://www.evergreen-fs.com/'),
    _f('Evergreen FS', '301 N Chestnut St', 'Wapella', 'IL', 'US', 40.221959, -88.963235, 'address geocode (OSM/Nominatim)', 'https://www.evergreen-fs.com/'),
    _f('Evergreen FS', '1401 IL-54', 'Clinton', 'IL', 'US', 40.148192, -88.958616, 'address geocode (OSM/Nominatim)', 'https://www.evergreen-fs.com/'),
    _f('Evergreen FS', '10769 Quinn St', 'Shirley', 'IL', 'US', 40.405717, -89.063897, 'address geocode (OSM/Nominatim)', 'https://www.evergreen-fs.com/'),
    _f('Evergreen FS', '325 W Scott St', 'Chenoa', 'IL', 'US', 40.746153, -88.721854, 'address geocode (OSM/Nominatim)', 'https://www.evergreen-fs.com/'),
    _f('Evergreen FS', '110 W 7th St', 'Long Point', 'IL', 'US', 41.001402, -88.896404, 'address geocode (OSM/Nominatim)', 'https://www.evergreen-fs.com/'),
    _f('Allied Cooperative', '1015 East Broadway', 'Blair', 'WI', 'US', 44.294388, -91.214462, 'address geocode (OSM/Nominatim)', 'https://www.allied.coop/locations'),
    _f('Allied Cooperative', '440 Morrow Street', 'Seymour', 'WI', 'US', 44.512809, -88.334853, 'address geocode (OSM/Nominatim)', 'https://www.allied.coop/locations'),
    _f('Allied Cooperative', '212931 Legion Street', 'Stratford', 'WI', 'US', 44.801684, -90.076629, 'address geocode (OSM/Nominatim)', 'https://www.allied.coop/locations'),
    _f('Allied Cooperative', '165 South Mill Street', 'West Salem', 'WI', 'US', 43.894586, -91.079770, 'address geocode (OSM/Nominatim)', 'https://www.allied.coop/locations'),
    _f('Allied Cooperative', '4809 Monroe Avenue', 'Plover', 'WI', 'US', 44.445659, -89.606476, 'address geocode (OSM/Nominatim)', 'https://www.allied.coop/locations'),
    _f('Allied Cooperative', '10471 County Road P', 'Auburndale', 'WI', 'US', 44.625319, -90.027028, 'address geocode (OSM/Nominatim)', 'https://www.allied.coop/locations'),
    _f('Allied Cooperative', '70 South State Street', 'Hixton', 'WI', 'US', 44.381521, -91.007439, 'address geocode (OSM/Nominatim)', 'https://www.allied.coop/locations'),
    # Expanded 2026-12-17 (Canada remaining companies, +45): DG Global,
    # Wanstead Inwood, Snobelen Palmerston, P&H remainder, ADM Ontario,
    # Greenfield Tiverton, Bunge Canada, Viterra (renamed Bunge Canada
    # 2025-08-21; board label kept), Paterson, Richardson, G3, Cargill.
    # Street from company/cited page per entry; coordinates OSM/Nominatim
    # geocode of that address ('road segment' = house number not in OSM,
    # coordinate on the correct road in the correct town). Rural Prairie
    # elevators with no civic address / no Nominatim match stay out.
    _f('DG Global', '1122 Shetland Road, Florence', 'Shetland', 'ON', 'CA', 42.675633, -81.9796922, 'address geocode (OSM/Nominatim road segment)', 'https://dgglobal.ca/locations/dg-global-grains/shetland'),
    _f('DG Global', '3062 Essex 8', 'Staples', 'ON', 'CA', 42.1692513, -82.5586132, 'address geocode (OSM/Nominatim road segment)', 'https://dgglobal.ca/locations/dg-global-grains/staples'),
    _f('DG Global', '39109 Talbot Line, St. Thomas', 'Talbotville', 'ON', 'CA', 42.7961822, -81.2692502, 'address geocode (OSM/Nominatim road segment)', 'https://dgglobal.ca/locations/dg-global-grains/talbotville'),
    _f('Wanstead Farmers Co-operative', '6517 James Street', 'Inwood', 'ON', 'CA', 42.8173909, -81.980943, 'address geocode (OSM/Nominatim)', 'https://www.sarnialambton.on.ca/business-directory?6819de79_page=3&6837c7d7_page=30'),
    _f('Snobelen Farms', "5220 King's Hwy 23", 'Palmerston', 'ON', 'CA', 43.8495074, -80.8725582, 'address geocode (OSM/Nominatim road segment)', 'https://snobelenfarms.com/wp-content/uploads/2022/07/Snobelen-Farms-Cover-Crop-Guide-WEB.pdf'),
    _f('Parrish & Heimbecker', '86585B Bluewater Highway 21', 'Amberley', 'ON', 'CA', 44.0494006, -81.7119783, 'address geocode (OSM/Nominatim road segment)', 'https://parrishandheimbecker.com/news/locations/amberley-on/'),
    _f('Parrish & Heimbecker', '45 Church Street West', 'Acton', 'ON', 'CA', 43.6279406, -80.0420661, 'address geocode (OSM/Nominatim)', 'https://www.accessenvironment.ene.gov.on.ca/instruments/0399-8GASC3-14.pdf'),
    _f('Parrish & Heimbecker', '252 14th Street', 'Hanover', 'ON', 'CA', 44.1567994, -81.0312721, 'address geocode (OSM/Nominatim)', 'https://www.jobspider.com/job/apply.asp?JobID=13853780'),
    _f('Parrish & Heimbecker', '69219 Victoria Drive', 'Centralia', 'ON', 'CA', 43.2711642, -81.4697239, 'address geocode (OSM/Nominatim)', 'https://www.linkedin.com/company/parrish-%26-heimbecker-limited'),
    _f('Parrish & Heimbecker', '11489 Queen Street', 'Inkerman', 'ON', 'CA', 45.034185, -75.3953932, 'address geocode (OSM/Nominatim)', 'https://ca.indeed.com/q-parrish-heimbecker,-visa-sponsorship-egg-packer-jobs.html'),
    _f('ADM', '1 King Street', 'Port Colborne', 'ON', 'CA', 42.8741185, -79.251721, 'address geocode (OSM/Nominatim)', 'https://admadvantage.com/contact-us/?location=Port_Colborne%7EOntario'),
    _f('ADM', '300 Industrial Avenue', 'Blenheim', 'ON', 'CA', 42.3364798, -82.0057989, 'address geocode (OSM/Nominatim road segment)', 'https://admadvantage.com/contact-us/?location=Blenheim%7EOntario'),
    _f('ADM', '11632 Talbot Road', 'Maidstone', 'ON', 'CA', 42.2110051, -82.8943537, 'address geocode (OSM/Nominatim road segment)', 'https://admadvantage.com/contact-us/?location=Maidstone%7EOntario'),
    _f('Greenfield Global', '99 Farrell Drive', 'Tiverton', 'ON', 'CA', 44.3078877, -81.5535343, 'address geocode (OSM/Nominatim)', 'https://greenfield.com/about-us/locations'),
    _f('Bunge Canada', '280 2nd Street Northwest', 'Altona', 'MB', 'CA', 49.1153349, -97.5600237, 'address geocode (OSM/Nominatim)', 'https://pollution-waste.canada.ca/sradapi/v2/npri/Details/ReportPdf?npriId=159&reportYear=2024&language=4105'),
    _f('Bunge Canada', '515 Victoria Avenue North', 'Hamilton', 'ON', 'CA', 43.2702435, -79.8495409, 'address geocode (OSM/Nominatim)', 'https://ero.ontario.ca/notice/019-9234'),
    _f('Bunge Canada', '55035 SH 825, Sturgeon County', 'Fort Saskatchewan', 'AB', 'CA', 53.7256875, -113.2347778, 'address geocode (OSM/Nominatim)', 'https://pollution-waste.canada.ca/sradapi/v2/npri/Details/ReportPdf?language=4105&npriId=4468&reportYear=2022'),
    _f('Bunge Canada', '1101 4th Avenue', 'Wainwright', 'AB', 'CA', 52.8340611, -110.8570335, 'address geocode (OSM/Nominatim)', 'https://pollution-waste.canada.ca/sradapi/v2/npri/Details/ReportPdf?npriId=169&reportYear=2014&language=en'),
    _f('Viterra', '479 PR 305', 'Ste. Agathe', 'MB', 'CA', 49.5643115, -97.1758759, 'address geocode (OSM/Nominatim road segment)', 'https://pollution-waste.canada.ca/sradapi/v2/npri/Details/ReportPdf?npriId=31802&reportYear=2024&language=en'),
    _f('Viterra', '4430 47th Ave', 'Vermilion', 'AB', 'CA', 53.3498421, -110.8419537, 'address geocode (OSM/Nominatim)', 'https://pollution-waste.canada.ca/sradapi/v2/npri/Details/ReportPdf?npriId=31788&reportYear=2024&language=en'),
    _f('Viterra', '111 Highway 642', 'Belle Plaine', 'SK', 'CA', 50.4235726, -105.1680136, 'address geocode (OSM/Nominatim road segment)', 'https://pollution-waste.canada.ca/sradapi/v2/npri/Details/ReportPdf?npriId=31803&reportYear=2024&language=4105'),
    _f('Viterra', '801 1st Avenue East', 'Bow Island', 'AB', 'CA', 49.8733251, -111.3520421, 'address geocode (OSM/Nominatim road segment)', 'https://www.agric.gov.ab.ca/app68/foodindustrylisting?id=12&section=coName&cat1=V'),
    _f('Viterra', '609 Maureen Street', 'Thunder Bay', 'ON', 'CA', 48.4135441, -89.2279916, 'address geocode (OSM/Nominatim)', 'https://www.portthunderbay.ca/facilities/port-directory/'),
    _f('Viterra', '3333 New Brighton Road', 'Vancouver', 'BC', 'CA', 49.2907508, -123.0302608, 'address geocode (OSM/Nominatim)', 'https://shippingmatters.ca/the-voyage/ports-terminals/'),
    _f('Paterson Grain', '456 Main St', 'Arborg', 'MB', 'CA', 50.9043101, -97.218431, 'address geocode (OSM/Nominatim)', 'https://www.patersongrain.com/location/arborg/'),
    _f('Paterson Grain', '98 N Railway Ave S', 'Holland', 'MB', 'CA', 49.5991168, -98.8754383, 'address geocode (OSM/Nominatim)', 'https://www.patersongrain.com/location/holland/'),
    _f('Paterson Grain', '8 Stampede Dr', 'Morris', 'MB', 'CA', 49.3435635, -97.3730222, 'address geocode (OSM/Nominatim)', 'https://www.patersongrain.com/location/morris/'),
    _f('Paterson Grain', '691 Saskatchewan Ave', 'Grenfell', 'SK', 'CA', 50.4173436, -102.9457551, 'address geocode (OSM/Nominatim)', 'https://www.patersongrain.com/location/grenfell/'),
    _f('Paterson Grain', '549 Industrial Dr', 'Indian Head', 'SK', 'CA', 50.5273225, -103.664665, 'address geocode (OSM/Nominatim)', 'https://www.patersongrain.com/location/indian-head-terminal/'),
    _f('Paterson Grain', '599 Paterson Dr', 'Swift Current', 'SK', 'CA', 50.2865803, -107.7650061, 'address geocode (OSM/Nominatim)', 'https://www.patersongrain.com/location/swift-current-terminal/'),
    _f('Paterson Grain', '45212 Range Rd 164', 'Daysland', 'AB', 'CA', 52.9451584, -112.2777045, 'address geocode (OSM/Nominatim)', 'https://www.patersongrain.com/location/flagstaff-daysland-terminal/'),
    _f('Richardson International', '103 1st Ave', 'Dunmore', 'AB', 'CA', 49.9696634, -110.5838753, 'address geocode (OSM/Nominatim)', 'https://awsa.ca/wp-content/uploads/2025/02/Accredited-Seed-Treatment-Operators-2.13.2025.pdf'),
    _f('Richardson International', '9200 Yidah Dr', 'High Level', 'AB', 'CA', 58.5182355, -117.1012255, 'address geocode (OSM/Nominatim)', 'https://www.richardson.ca/richardson-pioneer/'),
    _f('Richardson International', '272 Trans-Canada Hwy', 'Balgonie', 'SK', 'CA', 50.49324, -104.2502101, 'address geocode (OSM/Nominatim)', 'http://richardson.ca/'),
    _f('Richardson International', '413 Railway Ave W', 'Kindersley', 'SK', 'CA', 51.4638609, -109.1564293, 'address geocode (OSM/Nominatim road segment)', 'https://kindersley.civicweb.net/document/23459/'),
    _f('G3 Canada', '985 Nolette Rd, Ritchot', 'Glenlea', 'MB', 'CA', 49.6206124, -97.1414981, 'address geocode (OSM/Nominatim)', 'https://www.g3.ca/'),
    _f('G3 Canada', '61004 Highway 16', 'Vermilion', 'AB', 'CA', 53.3412738, -110.8220989, 'address geocode (OSM/Nominatim)', 'http://g3.ca/'),
    _f('G3 Canada', '38568 Highway 835, Stettler County', 'Erskine', 'AB', 'CA', 52.3133558, -112.8856841, 'address geocode (OSM/Nominatim)', 'http://g3.ca/'),
    _f('Cargill', '12202 Durum Ave', 'North Battleford', 'SK', 'CA', 52.7413799, -108.242367, 'address geocode (OSM/Nominatim)', 'https://www.cargillag.ca/locations'),
    _f('Cargill', '709 Ave A West', 'Wynyard', 'SK', 'CA', 51.7711403, -104.1943669, 'address geocode (OSM/Nominatim)', 'https://www.cargillag.ca/locations'),
    _f('Cargill', '50041 Highway 49', 'Rycroft', 'AB', 'CA', 55.7581807, -118.7086566, 'address geocode (OSM/Nominatim)', 'https://www.cargillag.ca/locations'),
    _f('Cargill', '263026 Township Rd 221', 'Carseland', 'AB', 'CA', 50.8487002, -113.4620533, 'address geocode (OSM/Nominatim)', 'https://s14255.pcdn.co/2024/10/15/tmt-newswire/globenewswire/cleanfarms-collecting-unwanted-agricultural-pesticides-and-old-livestockequine-medications-in-southern-alberta-starting-in-october/1984659'),
    _f('Cargill', '49532 Range Rd 262', 'Leduc', 'AB', 'CA', 53.2794516, -113.7081436, 'address geocode (OSM/Nominatim)', 'https://www.cargillag.ca/locations'),
    _f('Cargill', '9805 102nd Ave', 'Fairview', 'AB', 'CA', 56.0663847, -118.3614665, 'address geocode (OSM/Nominatim)', 'https://www.cargillag.ca/locations'),
    _f('Cargill', '1 Railway Ave E', 'Canwood', 'SK', 'CA', 53.3587715, -106.6027392, 'address geocode (OSM/Nominatim road segment)', 'https://www.cargillag.ca/locations'),
    # Expanded 2026-12-22 batch 1: companies with live Dec 22 bids and
    # no exact entry. Street from company/cited page per entry;
    # coordinates OSM/Nominatim geocode of that address ('road segment'
    # = house number not in OSM, coordinate on the correct road in the
    # correct town). Proven-address/no-geocode towns stay pending.
    _f('Wilson Farms', '7951 County Road 10', 'Vankleek Hill', 'ON', 'CA', 45.5272756, -74.6825887, 'address geocode (OSM/Nominatim road segment)', 'http://wilsonfarms.ca/'),
    _f('CFS', '201 Main St', 'Clarks Grove', 'MN', 'US', 43.7637040, -93.3316850, 'address geocode (OSM/Nominatim)', 'https://www.cfscoop.com/locations'),
    _f('CFS', '19411 430th Ave', 'Delavan', 'MN', 'US', 43.7660111, -94.0074609, 'address geocode (OSM/Nominatim)', 'https://www.cfscoop.com/locations'),
    _f('Farmers Win Coop', '110 N Jefferson Ave', 'Fredericksburg', 'IA', 'US', 42.9652951, -92.2023722, 'address geocode (OSM/Nominatim)', 'https://www.farmerswin.com/'),
    _f('Farmers Win Coop', '211 Riverview Dr', 'Waucoma', 'IA', 'US', 43.0568671, -92.0311239, 'address geocode (OSM/Nominatim road segment)', 'https://www.farmerswin.com/'),
    _f('Kokomo Grain', '730 W 1150 S', 'Romney', 'IN', 'US', 40.2514044, -86.9054508, 'address geocode (OSM/Nominatim road segment)', 'https://www.kokomograin.com/'),
    _f('FVC (Frenchman Valley Coop)', '1105 S Chestnut St', 'Kimball', 'NE', 'US', 41.2197273, -103.6632613, 'address geocode (OSM/Nominatim road segment)', 'https://www.fvcoop.com/departments/'),
    # Expanded 2026-12-23 batch 2: Eastern Canada / Western Corn Belt
    # live-bid facilities + documented pending farm/branch names.
    # Street from company/cited page per entry; coordinates OSM/
    # Nominatim geocode of that address ('road segment' = house
    # number not in OSM, coordinate on the correct road in the
    # correct town) or, where Nominatim cannot resolve a rural
    # concession/grid address, the facility's own place listing for
    # that exact street address ('place listing'). Addresses whose
    # geocode resolved to the wrong town/road were excluded and stay
    # pending (see docs/facility-address-system.md).
    _f('Bacres Grain', '3753 Nauvoo Rd', 'Alvinston', 'ON', 'CA', 42.8533555, -81.8725755, 'address geocode (OSM/Nominatim road segment)', 'https://www.linkedin.com/company/bacres-grain'),
    _f('Shawridge Farms', '7556 First Line, Wellington North', 'Arthur', 'ON', 'CA', 43.827994, -80.514485, 'place listing', 'http://www.shawridge.ca/'),
    _f('Hensall Co-op', '23404 Wheatley Road', 'Tilbury', 'ON', 'CA', 42.231618, -82.433808, 'place listing', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Hensall Co-op', '3580 4th Street', 'Owendale', 'MI', 'US', 43.7296728, -83.2668464, 'address geocode (OSM/Nominatim road segment)', 'http://hensallco-op.ca/Our-Locations.htm'),
    _f('Kokomo Grain', '6672 E 650 S', 'Edinburgh', 'IN', 'US', 39.3834334, -85.9698394, 'address geocode (OSM/Nominatim road segment)', 'https://www.linkedin.com/company/kokomograin'),
    _f('Kokomo Grain', '1700 S 50 E', 'Winamac', 'IN', 'US', 41.029063, -86.590899, 'place listing', 'https://www.linkedin.com/company/kokomograin'),
    _f('Kokomo Grain', '3905 W 600 N', 'Anderson', 'IN', 'US', 40.1934749, -85.6799868, 'address geocode (OSM/Nominatim road segment)', 'https://www.linkedin.com/company/kokomograin'),
    _f('Kokomo Grain', '1838 US-36', 'Markleville', 'IN', 'US', 40.004745, -85.635321, 'place listing', 'http://www.kokomograin.com/'),
    _f('Heritage Cooperative', '3770 Renkenberger Road', 'Columbiana', 'OH', 'US', 40.9217854, -80.7223520, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '13118 OH-31', 'Kenton', 'OH', 'US', 40.630303, -83.596955, 'place listing', 'https://www.heritagecooperative.com/locations/kenton-grain'),
    _f('Heritage Cooperative', '8741 State Route 53 N', 'McCutchenville', 'OH', 'US', 40.996306, -83.254311, 'place listing', 'https://www.heritagecooperative.com/locations/mccutchenville'),
    _f('Heritage Cooperative', '304 Bloomfield Avenue', 'Urbana', 'OH', 'US', 40.1188870, -83.7470680, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('Heritage Cooperative', '10790 Newark Road', 'Nashport', 'OH', 'US', 40.0718483, -82.1869803, 'address geocode (OSM/Nominatim)', 'https://www.heritagecooperative.com/locations'),
    _f('ALCIVIA', 'N3220 Seier Rd', 'Fall River', 'WI', 'US', 43.4009017, -89.1045647, 'address geocode (OSM/Nominatim road segment)', 'https://www.alcivia.com/wisconsin-grain-services/'),
    _f('ALCIVIA', '12743 WI-59', 'Whitewater', 'WI', 'US', 42.8315597, -88.7107864, 'address geocode (OSM/Nominatim road segment)', 'https://www.alcivia.com/'),
    _f('The Andersons', '801 S Reynolds Rd', 'Toledo', 'OH', 'US', 41.6280477, -83.6643990, 'address geocode (OSM/Nominatim)', 'https://www.andersonsgrain.com/locations/oh/toledo-edwin/'),
    _f('The Andersons', '3389 W County Rd 300 S, Logansport', 'Clymers', 'IN', 'US', 40.7216799, -86.3765545, 'address geocode (OSM/Nominatim road segment)', 'https://www.andersonsgrain.com/locations/in/clymers/'),
    _f('The Andersons', '430 W Oakville Rd', 'Oakville', 'IN', 'US', 40.0791625, -85.3916880, 'address geocode (OSM/Nominatim road segment)', 'https://graininspection.com/docs/NDGI-IN-locations.pdf'),
    _f('Consolidated Grain & Barge', '750 N 27th Rd', 'North Utica', 'IL', 'US', 41.3272732, -89.0183510, 'address geocode (OSM/Nominatim)', 'https://www.cgbgrain.com/'),
    _f('Nexus Cooperative', '5901 1st St, Waterloo', 'Dewar', 'IA', 'US', 42.52539, -92.222827, 'place listing', 'https://www.nexus.coop/location/dewar-ia/'),
    _f('Nexus Cooperative', '1001 Blunt St', 'Charles City', 'IA', 'US', 43.0672810, -92.6743661, 'address geocode (OSM/Nominatim)', 'http://www.nexus.coop/'),
    # Expanded 2026-12-25 big batch: company+town lookup Adam asked
    # for. Street from company location page per entry; coordinates
    # OSM/Nominatim geocode verified same state + within 25 km of the
    # town centre ('road segment' = house number not in OSM).
    # Addresses with no verified geocode stay town-centre via the
    # company state hint, never guessed.
    _f('Frontier Cooperative', '504 10th Street', 'Auburn', 'NE', 'US', 40.3950221, -95.8321818, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '304 Maiden', 'Avoca', 'NE', 'US', 40.7964218, -96.1214698, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '47271 N 216th Ave', 'Belgrade', 'NE', 'US', 41.4644988, -98.0681713, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '508 Maple Street', 'Bellwood', 'NE', 'US', 41.3423396, -97.2360470, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '355 Hackberry Street', 'Bennet', 'NE', 'US', 40.6783794, -96.5070123, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '211 South Lincoln', 'Brainard', 'NE', 'US', 41.1822601, -97.0004233, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '405 Main Street', 'Brock', 'NE', 'US', 40.4823944, -95.9593721, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '402 S 2nd Street', 'Bruno', 'NE', 'US', 41.2839362, -96.9589218, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '333 Main Street', 'Burr', 'NE', 'US', 40.5355317, -96.2985562, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '204 S Park Street', 'Cedar Bluffs', 'NE', 'US', 41.3943163, -96.6091962, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '321 South 1st Street', 'Ceresco', 'NE', 'US', 41.0579893, -96.6428906, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '1854 14th Avenue', 'Columbus', 'NE', 'US', 41.4332892, -97.3105673, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '405 D. St.', 'David City', 'NE', 'US', 41.2527355, -97.1300668, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '912 Hwy 30', 'Duncan', 'NE', 'US', 41.3996102, -97.4668419, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '400 Railway', 'Eagle', 'NE', 'US', 40.8179260, -96.4306760, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '425 Elk Street', 'Elk Creek', 'NE', 'US', 40.2851771, -96.1284963, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '304 S 3rd Street', 'Elmwood', 'NE', 'US', 40.8400766, -96.2952630, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '219 Highway 6', 'Greenwood', 'NE', 'US', 40.9666121, -96.4370489, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '711 E. 2nd St.', 'Madison', 'NE', 'US', 41.9064942, -97.5961512, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '410 East 3rd Street', 'Mead', 'NE', 'US', 41.2278822, -96.4862791, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '417 Railroad', 'Murdock', 'NE', 'US', 40.9231847, -96.2812577, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '13200 42nd Street', 'Mynard', 'NE', 'US', 40.9719229, -95.9783788, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '1301 8th Corso', 'Nebraska City', 'NE', 'US', 40.6693990, -95.8617930, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '300 Main Street', 'Nehawka', 'NE', 'US', 40.8312538, -95.9915449, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '351 Cottonwood Street', 'North Bend', 'NE', 'US', 41.4567470, -96.7896710, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '810 Central Street', 'Osceola', 'NE', 'US', 41.1774690, -97.5469769, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '125 Front Street', 'Palmyra', 'NE', 'US', 40.7027809, -96.3882976, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '303 Railroad Avenue', 'Prague', 'NE', 'US', 41.2981673, -96.8034417, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '5600 N 148th St', 'Prairie Home', 'NE', 'US', 40.8651923, -96.5210324, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '840 West 13th Street', 'Schuyler', 'NE', 'US', 41.4497110, -97.0686914, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '916 Hwy 30', 'Silver Creek West', 'NE', 'US', 41.3145470, -97.6659615, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '262 Pearl Street', 'St. Mary', 'NE', 'US', 40.4227375, -96.2916285, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '108 1st Street', 'Tarnov', 'NE', 'US', 41.6145950, -97.5010240, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '600 S 10th Street', 'Tecumseh', 'NE', 'US', 40.3667591, -96.1849856, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '700 N Spruce', 'Wahoo', 'NE', 'US', 41.2120100, -96.6125720, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '1621 S 118th Street', 'Walton', 'NE', 'US', 40.7982690, -96.5618239, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations'),
    _f('Frontier Cooperative', '10741 N 142nd Street', 'Waverly', 'NE', 'US', 40.9172728, -96.5286489, 'address geocode (OSM/Nominatim)', 'https://www.frontiercooperative.com/locations'),
    _f('Producer Ag', '800 E 1st St', 'Abilene', 'KS', 'US', 38.9151270, -97.2025600, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '2934 Fair Rd', 'Talmage', 'KS', 'US', 38.9285364, -97.2606950, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '417 Washington Street', 'Alta Vista', 'KS', 'US', 38.8625971, -96.4921400, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '950 E KS Hwy 44', 'Anthony', 'KS', 'US', 37.1533554, -98.0311728, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '146 N Argonia Rd', 'Argonia', 'KS', 'US', 37.2776960, -97.7654890, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '201 S. Struble', 'Bennington', 'KS', 'US', 39.0348100, -97.5924179, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '116 N Main', 'Bluff City', 'KS', 'US', 37.0761526, -97.8747057, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '127 S. Main St', 'Buhler', 'KS', 'US', 38.1338068, -97.7705747, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '301 Main St', 'Burns', 'KS', 'US', 38.0894449, -96.8884205, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '2114 W. Main St', 'Castleton', 'KS', 'US', 37.8670258, -97.9712591, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '128 E 8th', 'Coffeyville', 'KS', 'US', 37.0361464, -95.6139006, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '3239 4 Rd', 'Copeland', 'KS', 'US', 37.5330238, -100.6342000, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '123 W Main', 'Drexel', 'MO', 'US', 38.4795672, -94.6119025, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '151 S. Main St', 'Florence', 'KS', 'US', 38.2371113, -96.9258293, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '172 S Brown St', 'Harwood', 'MO', 'US', 37.9581993, -94.1543767, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '112 W. 2nd', 'Haven', 'KS', 'US', 37.8994488, -97.7827880, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '13160 8 Rd', 'Hobart', 'KS', 'US', 37.2893776, -100.5261082, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '303 Delaware', 'Kismet', 'KS', 'US', 37.2039258, -100.6996722, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '215 E 4th', 'Liberal', 'KS', 'US', 37.0418061, -100.9194439, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '312 E Lincoln St.', 'Lindsborg', 'KS', 'US', 38.5733671, -97.6727472, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '203 Santa Fe', 'Longford', 'KS', 'US', 39.1706126, -97.3312341, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '3384 Excel Road', 'Manhattan', 'KS', 'US', 39.1969235, -96.5013033, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '607 N Swedonia', 'Marquette', 'KS', 'US', 38.5550338, -97.8326660, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '500 W. Marlin', 'McPherson', 'KS', 'US', 38.3704207, -97.6611268, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '154 S Main', 'Metz', 'MO', 'US', 37.9973599, -94.4430808, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '602 Main St', 'Nortonville', 'KS', 'US', 39.4185549, -95.3338002, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '1911 Main St', 'North Newton', 'KS', 'US', 38.0648068, -97.3451170, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '710 S Sumner Ave', 'Oxford', 'KS', 'US', 37.2726435, -97.1689780, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '113 S. Maple', 'Peabody', 'KS', 'US', 38.1642710, -97.1040591, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '206 E. indiana', 'Plains', 'KS', 'US', 37.2588996, -100.5874641, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '403 W Clyde', 'South Haven', 'KS', 'US', 37.0519374, -97.4021215, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '100 S. Main Street', 'Walton', 'KS', 'US', 38.1178930, -97.2626196, 'address geocode (OSM/Nominatim road segment)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '223 S. Ash', 'Whitewater', 'KS', 'US', 37.9623298, -97.1509119, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Producer Ag', '3101 N Washington', 'Wichita', 'KS', 'US', 37.7349390, -97.3263739, 'address geocode (OSM/Nominatim)', 'https://www.producerag.com/locations'),
    _f('Ag Valley Co-op', '33 US-34', 'Atlanta', 'NE', 'US', 40.3683609, -99.4711479, 'address geocode (OSM/Nominatim road segment)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '86 Commercial St', 'Bartley', 'NE', 'US', 40.2493013, -100.3059920, 'address geocode (OSM/Nominatim road segment)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '106 Pine St', 'Big Springs', 'NE', 'US', 41.0614397, -102.0744959, 'address geocode (OSM/Nominatim)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '113 East Railroad', 'Eustis', 'NE', 'US', 40.6624167, -100.0287907, 'address geocode (OSM/Nominatim)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '201 Railroad St', 'Hershey', 'NE', 'US', 41.1597070, -101.0025810, 'address geocode (OSM/Nominatim)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '2549 K-383', 'Jennings', 'KS', 'US', 39.6755253, -100.3179101, 'address geocode (OSM/Nominatim road segment)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '106 Railroad St', 'Maywood', 'NE', 'US', 40.6595981, -100.6206669, 'address geocode (OSM/Nominatim road segment)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '402 E 7th St', 'North Platte', 'NE', 'US', 41.1408436, -100.7582854, 'address geocode (OSM/Nominatim)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '314 W North St', 'Norton', 'KS', 'US', 39.8314323, -99.8931016, 'address geocode (OSM/Nominatim)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '901 Pine St', 'Arapahoe', 'NE', 'US', 40.3010330, -99.9019940, 'address geocode (OSM/Nominatim)', 'https://agvalley.com/locations/'),
    _f('Ag Valley Co-op', '101 S Railway St', 'Oxford', 'NE', 'US', 40.2495757, -99.6336676, 'address geocode (OSM/Nominatim road segment)', 'https://agvalley.com/locations/'),
    _f('Central United Cooperative', '215 North Main St', 'Bird Island', 'MN', 'US', 44.7690469, -94.8948009, 'address geocode (OSM/Nominatim)', 'https://agro-post.com/elevators/minnesota/grain-buyers?page=4'),
    _f('Central United Cooperative', '514 West Yellowstone Trl', 'Buffalo Lake', 'MN', 'US', 44.7374916, -94.6223139, 'address geocode (OSM/Nominatim)', 'https://agro-post.com/elevators/minnesota/grain-buyers?page=4'),
    _f('Central United Cooperative', '206 Mill Street', 'Cologne', 'MN', 'US', 44.7686191, -93.7809107, 'address geocode (OSM/Nominatim)', 'https://fliphtml5.com/MGFANews/MGFA-Directory-5-11-26-FINAL-web/53/'),
    _f('Central United Cooperative', '40 West Park Dr', 'Gibbon', 'MN', 'US', 44.5330539, -94.5306391, 'address geocode (OSM/Nominatim road segment)', 'https://agro-post.com/elevators/minnesota/grain-buyers?page=4'),
    _f('Central United Cooperative', '251 Ash Ave E', 'Hector', 'MN', 'US', 44.7450130, -94.7127090, 'address geocode (OSM/Nominatim)', 'https://agro-post.com/elevators/minnesota?page=6'),
    _f('Central United Cooperative', '40339 State Highway 15', 'Klossner', 'MN', 'US', 44.3638022, -94.4224637, 'address geocode (OSM/Nominatim)', 'https://www.co.nicollet.mn.us/AgendaCenter/ViewFile/Agenda/801?html=true'),
    _f('Central United Cooperative', '316 N Main Street', 'Le Sueur', 'MN', 'US', 44.4637931, -93.9136146, 'address geocode (OSM/Nominatim)', 'https://fliphtml5.com/MGFANews/MGFA-Directory-5-11-26-FINAL-web/89/'),
    _f('Central United Cooperative', '106 East Depot St', 'Litchfield', 'MN', 'US', 45.1261318, -94.5263742, 'address geocode (OSM/Nominatim)', 'https://agro-post.com/elevators/minnesota/grain-buyers?page=4'),
    _f('Central United Cooperative', '200 Water St', 'New Ulm', 'MN', 'US', 44.3191482, -94.4548852, 'address geocode (OSM/Nominatim)', 'https://agro-post.com/elevators/minnesota/grain-buyers?page=4'),
    _f('Central United Cooperative', '225 Oak St NE', 'Sleepy Eye', 'MN', 'US', 44.2984964, -94.7209313, 'address geocode (OSM/Nominatim)', 'https://agro-post.com/elevators/minnesota/grain-buyers?page=4'),
    _f('River Valley Cooperative', '501 Lake St.', 'DeWitt', 'IA', 'US', 41.8148487, -90.5372732, 'address geocode (OSM/Nominatim)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '106 1st St.', 'Donahue', 'IA', 'US', 41.6947590, -90.6737549, 'address geocode (OSM/Nominatim)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '111 W. Davenport St.', 'Eldridge', 'IA', 'US', 41.6565757, -90.5835577, 'address geocode (OSM/Nominatim)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '800 Adams St.', 'Ryan', 'IA', 'US', 42.3508004, -91.4805844, 'address geocode (OSM/Nominatim road segment)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '102 S. Main St.', 'Walcott', 'IA', 'US', 41.5857321, -90.7747545, 'address geocode (OSM/Nominatim)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '303 Walnut St.', 'Altona', 'IL', 'US', 41.1124166, -90.1613293, 'address geocode (OSM/Nominatim)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '427 S. Peoria St.', 'Bradford', 'IL', 'US', 41.1732225, -89.6576511, 'address geocode (OSM/Nominatim)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '1207 SE 2nd St.', 'Galva', 'IL', 'US', 41.1640656, -90.0226250, 'address geocode (OSM/Nominatim)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '101 1st Street', 'Manlius', 'IL', 'US', 41.4565940, -89.6700435, 'address geocode (OSM/Nominatim road segment)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '1 Main Street', 'Mineral', 'IL', 'US', 41.3823456, -89.8366882, 'address geocode (OSM/Nominatim road segment)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '17491 S Valley Rd.', 'Speer', 'IL', 'US', 40.9883188, -89.6482125, 'address geocode (OSM/Nominatim road segment)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '214 W. Greenwood', 'Toulon', 'IL', 'US', 41.0978204, -89.8654512, 'address geocode (OSM/Nominatim road segment)', 'https://www.rivervalleycoop.com/products-services/grain'),
    _f('River Valley Cooperative', '28977 Arrow Road', 'Deer Grove', 'IL', 'US', 41.6072165, -89.6905132, 'address geocode (OSM/Nominatim)', 'https://www.rivervalleycoop.com/locations'),
    _f('Ag Valley Co-op', '72133 State Hwy 136', 'Edison', 'NE', 'US', 40.282236, -99.777867, 'place listing', 'https://agvalley.com/locations/'),
    _f('River Valley Cooperative', '24528 Co Rd E-45', 'Martelle', 'IA', 'US', 42.02276, -91.357147, 'place listing', 'https://www.rivervalleycoop.com/products-services/grain'),
    # Dec 25 whole-amount batch: proven company-page/listing street
    # addresses, coordinates OSM/Nominatim verified in correct town/state.
    _f('Cooperative Farmers Elevator', '304 3rd Street', 'Alvord', 'IA', 'US', 43.3417678, -96.3031879, 'address geocode (OSM/Nominatim)', 'https://www.coopfe.com/locations/'),
    _f('Cooperative Farmers Elevator', '127 1st Avenue', 'Ashton', 'IA', 'US', 43.3135286, -95.7884407, 'address geocode (OSM/Nominatim)', 'https://www.coopfe.com/locations/'),
    _f('Cooperative Farmers Elevator', '2294 Kennedy Avenue', 'George', 'IA', 'US', 43.3171223, -95.9988276, 'address geocode (OSM/Nominatim)', 'https://www.coopfe.com/locations/'),
    _f('Cooperative Farmers Elevator', '206 Main Street', 'George', 'IA', 'US', 43.3449354, -96.0024605, 'address geocode (OSM/Nominatim)', 'https://www.coopfe.com/locations/'),
    _f('Cooperative Farmers Elevator', '305 Main Street South', 'Harris', 'IA', 'US', 43.443764, -95.433954, 'address geocode (OSM/Nominatim)', 'https://www.manta.com/c/mmyztnb/cooperative-farmers-elevator'),
    _f('Cooperative Farmers Elevator', '333 S Central Avenue', 'Hartley', 'IA', 'US', 43.1758272, -95.4769721, 'address geocode (OSM/Nominatim road segment)', 'https://www.coopfe.com/locations/'),
    _f('Cooperative Farmers Elevator', '620 Avenue E', 'Hawarden', 'IA', 'US', 42.9942917, -96.4880492, 'address geocode (OSM/Nominatim)', 'https://www.coopfe.com/locations/'),
    _f('Cooperative Farmers Elevator', '309 Hubbard Street', 'Hudson', 'SD', 'US', 43.1293622, -96.4571955, 'address geocode (OSM/Nominatim road segment)', 'https://www.coopfe.com/locations/'),
    _f('Cooperative Farmers Elevator', '204 E Railroad St', 'Lake Park', 'IA', 'US', 43.4532169, -95.3203876, 'address geocode (OSM/Nominatim)', 'https://www.yellowpages.com/lake-park-ia/mip/cooperative-farmers-elevator-464146306'),
    _f('Cooperative Farmers Elevator', '755 Broadway St', 'Larchwood', 'IA', 'US', 43.4519149, -96.4342034, 'address geocode (OSM/Nominatim road segment)', 'https://www.yellowpages.com/rock-rapids-ia/grain-elevators'),
    _f('Cooperative Farmers Elevator', '2215 Iowa 9', 'Lester', 'IA', 'US', 43.432967, -96.3466003, 'address geocode (OSM/Nominatim)', 'https://www.yellowpages.com/rock-rapids-ia/grain-elevators'),
    _f('Cooperative Farmers Elevator', '823 Main Street', 'Ocheyedan', 'IA', 'US', 43.419268, -95.534812, 'address geocode (OSM/Nominatim)', 'https://www.coopfe.com/locations/'),
    _f('Cooperative Farmers Elevator', '315 N 2nd Ave', 'Rock Rapids', 'IA', 'US', 43.4330901, -96.168354, 'address geocode (OSM/Nominatim)', 'https://rockrapids.com/places/rock-rapids/services/cooperative-farmers-elevator/'),
    _f('Cooperative Farmers Elevator', '101 S Thompson Ave', 'Rushmore', 'MN', 'US', 43.6202787, -95.801095, 'address geocode (OSM/Nominatim road segment)', 'https://m.yellowpages.com/little-rock-ia/fertilizers'),
    _f('Cooperative Farmers Elevator', '1107 2nd Avenue', 'Sibley', 'IA', 'US', 43.3969618, -95.7523014, 'address geocode (OSM/Nominatim)', 'https://www.coopfe.com/locations/'),
    _f('New Vision Co-op', '201 E 1st Ave', 'Beaver Creek', 'MN', 'US', 43.614235, -96.364603, 'address geocode (OSM/Nominatim)', 'https://www.yellowpages.com/sherman%2c%20sd/seeds%20and%20fertilizers'),
    _f('New Vision Co-op', '38438 210th St.', 'Brewster', 'MN', 'US', 43.6885621, -95.4853844, 'address geocode (OSM/Nominatim)', 'https://fliphtml5.com/MGFANews/MGFA-Directory-5-11-26-FINAL-web/45/'),
    _f('New Vision Co-op', '200 N Main St', 'Dundee', 'MN', 'US', 43.845753, -95.466871, 'address geocode (OSM/Nominatim)', 'https://m.yellowpages.com/reading-mn/grain-elevators'),
    _f('New Vision Co-op', '106 S Broadway St', 'Ellsworth', 'MN', 'US', 43.516421, -96.0182186, 'address geocode (OSM/Nominatim road segment)', 'https://www.yellowpages.com/ellsworth-mn/mip/new-vision-co-op-472838382'),
    _f('New Vision Co-op', '101 9th St NW', 'Heron Lake', 'MN', 'US', 43.796821, -95.320242, 'address geocode (OSM/Nominatim)', 'https://newvision.coop/locations/heron-lake/'),
    _f('New Vision Co-op', '412 Peavey St', 'Jeffers', 'MN', 'US', 44.0549483, -95.1934286, 'address geocode (OSM/Nominatim road segment)', 'https://www.cylex.us.com/company/new-vision-co-op-31362323.html'),
    _f('West-Con', '458 S Munsterman St', 'Appleton', 'MN', 'US', 45.193249, -96.0209813, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/west-con/minnesota'),
    _f('West-Con', '47229 US Highway 12', 'Twin Brooks', 'SD', 'US', 45.2223916, -96.7559953, 'address geocode (OSM/Nominatim)', 'https://www.yellowpages.com/twin-brooks-sd/mip/western-consolidated-cooperative-17801079'),
    _f('Rugby Farmers Elevator', '201 Dewey St E', 'Rugby', 'ND', 'US', 48.3697372, -99.9911768, 'address geocode (OSM/Nominatim)', 'https://www.rugbyfarmers.com/markets.aspx?c=ZWZ27&cn=Wheat'),
    _f('Rugby Farmers Elevator', '124 Front St', 'York', 'ND', 'US', 48.3132149, -99.572034, 'address geocode (OSM/Nominatim)', 'https://agro-post.com/elevators/7751-rugby-farmers-elevator-elevator-york'),
    _f('Gold Eagle Coop', '209 1st St', 'Corwith', 'IA', 'US', 42.9937444, -93.9555842, 'address geocode (OSM/Nominatim)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '115 E Broadway', 'Eagle Grove', 'IA', 'US', 42.66421, -93.9005294, 'address geocode (OSM/Nominatim)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '406 E K St', 'Forest City', 'IA', 'US', 43.2642646, -93.6348567, 'address geocode (OSM/Nominatim)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '1501 150th St', 'Lu Verne', 'IA', 'US', 42.9797806, -94.0279361, 'address geocode (OSM/Nominatim road segment)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '117 N Clinton Ave', 'Hardy', 'IA', 'US', 42.8103671, -94.051176, 'address geocode (OSM/Nominatim road segment)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '540 225th St', 'Britt', 'IA', 'US', 43.0961183, -93.8382177, 'address geocode (OSM/Nominatim road segment)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '201 E 1st Street', 'Kanawha', 'IA', 'US', 42.934228, -93.791252, 'address geocode (OSM/Nominatim)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '222 W Broadway', 'Leland', 'IA', 'US', 43.3372635, -93.6376884, 'address geocode (OSM/Nominatim)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '302 4th St', 'Livermore', 'IA', 'US', 42.8683174, -94.1849929, 'address geocode (OSM/Nominatim)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '605 Main St', 'Renwick', 'IA', 'US', 42.8279717, -93.9801961, 'address geocode (OSM/Nominatim)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '425 Harrison St N', 'Thompson', 'IA', 'US', 43.3688583, -93.7737144, 'address geocode (OSM/Nominatim road segment)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '316 Ann St', 'Thor', 'IA', 'US', 42.6894667, -94.0496279, 'address geocode (OSM/Nominatim road segment)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Gold Eagle Coop', '106 W Main St', 'Wesley', 'IA', 'US', 43.0883441, -93.9914688, 'address geocode (OSM/Nominatim)', 'https://goldeaglecoop.com/locations/?filters=grain'),
    _f('Legacy Farmers', '11859 Krouse Rd', 'Defiance', 'OH', 'US', 41.2646495, -84.4380139, 'address geocode (OSM/Nominatim)', 'https://farmbucks.com/grain-prices/legacy-farmers'),
    _f('Gateway FS', '680 N. Mill', 'Nashville', 'IL', 'US', 38.3481445, -89.3807282, 'address geocode (OSM/Nominatim)', 'https://fscooperatives.com/gatewayfs/agriculture/grain-marketing'),
    _f('Gateway FS', '465 E. Main', 'Oakdale', 'IL', 'US', 38.2627475, -89.5121207, 'address geocode (OSM/Nominatim road segment)', 'https://fscooperatives.com/gatewayfs/agriculture/grain-marketing'),
    _f('Gateway FS', '207 Almond St.', 'Percy', 'IL', 'US', 38.015593, -89.6181825, 'address geocode (OSM/Nominatim)', 'https://fscooperatives.com/gatewayfs/agriculture/grain-marketing'),
    _f('Gateway FS', '201 E. Pine St.', 'Red Bud', 'IL', 'US', 38.213742, -89.9929097, 'address geocode (OSM/Nominatim)', 'https://fscooperatives.com/gatewayfs/agriculture/grain-marketing'),
    _f('Gateway FS', '117 Clay St', 'Rosamond', 'IL', 'US', 39.3803796, -89.161392, 'address geocode (OSM/Nominatim road segment)', 'https://www.christiancountyil.gov/wp-content/uploads/06-22-21-ZBA.pdf'),
    _f('Gateway FS', '23860 Bourbon Rd.', 'Ste. Genevieve', 'MO', 'US', 37.949519, -90.0223128, 'address geocode (OSM/Nominatim)', 'https://fscooperatives.com/gatewayfs/agriculture/grain-marketing'),
    _f('Gateway FS', '314 S. Hirons St', 'Waltonville', 'IL', 'US', 38.2113799, -89.0399084, 'address geocode (OSM/Nominatim)', 'https://fscooperatives.com/gatewayfs/agriculture/grain-marketing'),
    _f('Mercer Landmark', '103 S. Cleveland Street', 'Antwerp', 'OH', 'US', 41.1794299, -84.7406915, 'address geocode (OSM/Nominatim road segment)', 'https://www.mercerlandmark.com/locations'),
    _f('Mercer Landmark', '9421 State Route 118', 'Rockford', 'OH', 'US', 40.6951127, -84.6463329, 'address geocode (OSM/Nominatim road segment)', 'https://www.mercerlandmark.com/locations'),
    _f('Mercer Landmark', '301 W. Jackson Street', 'Grover Hill', 'OH', 'US', 41.019144, -84.479245, 'address geocode (OSM/Nominatim)', 'https://www.mercerlandmark.com/locations'),
    _f('Mercer Landmark', '225 N. Laura Street', 'Payne', 'OH', 'US', 41.0843061, -84.7255314, 'address geocode (OSM/Nominatim road segment)', 'https://www.mercerlandmark.com/locations'),
    _f('Centerra', '1242 W Liberty Rd.', 'Slippery Rock', 'PA', 'US', 41.0560088, -80.0511217, 'address geocode (OSM/Nominatim road segment)', 'https://www.centerracoop.com/locations'),
    _f('Centerra', '100 N. Ray Street', 'Baltic', 'OH', 'US', 40.4423278, -81.7012151, 'address geocode (OSM/Nominatim road segment)', 'https://www.gerberandsons.com/grain'),
    _f('Smithfield Grain', '19600 Andrew Jackson Hwy', 'Laurinburg', 'NC', 'US', 34.7568154, -79.4783773, 'address geocode (OSM/Nominatim road segment)', 'https://www.smithfieldgrain.com/fccp-hauler-arena-19664'),
    _f('Heart of Missouri MFA', '1605 Radio Hill Road', 'Boonville', 'MO', 'US', 38.9461003, -92.7739289, 'address geocode (OSM/Nominatim)', 'https://salisburymfa.com/'),
    _f('Whiteleather', '8383 Bayard Rd', 'Minerva', 'OH', 'US', 40.7492715, -81.08942, 'address geocode (OSM/Nominatim road segment)', 'https://ofbf.org/2026/02/26/group-membership-spotlight-whiteleather-grain-llc/'),
    _f('Frontier Cooperative', '531 Main Street', 'Adams', 'NE', 'US', 40.459541, -96.512476, 'address geocode (OSM/Nominatim road segment)', 'https://www.frontiercooperative.com/locations/adams'),
    _f('ADM', '5121 Barge Terminal Road', 'East Dubuque', 'IL', 'US', 42.4648217, -90.5950155, 'address geocode (OSM/Nominatim road segment)', 'https://www.admadvantage.com/e-dubuque-il/'),
    _f('AGP', '2801 East 7th Street', 'Hastings', 'NE', 'US', 40.5898095, -98.3734117, 'address geocode (OSM/Nominatim road segment)', 'https://www.agp.com/locations/hastings-ne-grain/'),
    _f('Ace Ethanol', '815 West Maple St', 'Stanley', 'WI', 'US', 44.9587715, -90.9445426, 'address geocode (OSM/Nominatim road segment)', 'https://www.aceethanol.com/contact-us'),
    _f('The Arthur Companies', '590 E Main St.', 'Beach', 'ND', 'US', 46.9150107, -104.0062273, 'address geocode (OSM/Nominatim road segment)', 'https://arthurcompanies.com/about/locations/'),
    _f('Reesor Seed and Grain', '2749 Highway 35', 'Lindsay', 'ON', 'CA', 44.3057175, -78.7229499, 'address geocode (OSM/Nominatim)', 'https://www.yellowpages.ca/bus/Ontario/Lindsay/Rsg-Elevators/8112937.html'),
    _f('CFS', '34697 720th Ave N.', 'St. James', 'MN', 'US', 43.9724171, -94.6396812, 'address geocode (OSM/Nominatim road segment)', 'https://www.cfscoop.com/locations/st-james-feed-agronomy-grain'),
    _f('Country Visions', '16322 W Washington St', 'Valders', 'WI', 'US', 44.0662009, -87.9037985, 'address geocode (OSM/Nominatim)', 'https://www.cpfeeds.com/wp-content/uploads/2026/04/Welcome-Packet.pdf'),
    _f('North Dakota Mill', '1823 Mill Road', 'Grand Forks', 'ND', 'US', 47.939557, -97.0549725, 'address geocode (OSM/Nominatim)', 'https://www.ndmill.com/about/'),
    # Expanded 2026-12-25 exact-address upgrade: ADM company+town
    # Places listings tied to ADM Advantage location pages.
    _f('ADM', '210 NE 3rd St', 'Abilene', 'KS', 'US', 38.91682456, -97.21126785, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Abilene%7EKansas'),
    _f('ADM', '601 W Division St', 'Altamont', 'IL', 'US', 39.05975296, -88.75239577, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Altamont%7EIllinois'),
    _f('ADM', '1000 Mill Road', 'Arkansas City', 'KS', 'US', 37.05100832, -97.02632053, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Arkansas_City%7EKansas_%28East%29'),
    _f('ADM', '105 E Harrison St', 'Attica', 'IN', 'US', 40.27596903, -87.25776307, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Attica%7EIndiana'),
    _f('ADM', '854 Bethel Ave', 'Beech Grove', 'IN', 'US', 39.73063666, -86.09243635, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Beech_Grove%7EIndiana_%28MILLING%29'),
    _f('ADM', '701 Cash St #4742', 'Burlington', 'IA', 'US', 40.82742626, -91.10587655, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Burlington%7EIowa'),
    _f('ADM', '323 Meridian St', 'Carthage', 'MO', 'US', 37.18219862, -94.3095738, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Carthage%7EMissouri'),
    _f('ADM', '1350 Waconia Ave SW', 'Cedar Rapids', 'IA', 'US', 41.92743631, -91.68723611, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Cedar_Rapids%7EIowa'),
    _f('ADM', '1 E Mill St', 'Charleston', 'MO', 'US', 36.91764089, -89.34914603, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Charleston%7EMissouri'),
    _f('ADM', '410 18th Ave S', 'Clinton', 'IA', 'US', 41.8279927, -90.19317102, 'place listing', 'https://www.adm.com/'),
    _f('ADM', '3000 8th St E', 'Columbus', 'NE', 'US', 41.4198855, -97.2903457, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Columbus%7ENebraska'),
    _f('ADM', '4260 Groves Rd', 'Columbus', 'OH', 'US', 39.933022, -82.883828, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Columbus%7EOhio'),
    _f('ADM', '2502 US-56', 'Copeland', 'KS', 'US', 37.54352707, -100.62781747, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Copeland%7EKansas'),
    _f('ADM', '910 Wesley Rd', 'Creve Coeur', 'IL', 'US', 40.63723787, -89.61651353, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Creve_Coeur%7EIllinois'),
    _f('ADM', '1935 E Euclid Ave', 'Des Moines', 'IA', 'US', 41.62736014, -93.5831475, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Des_Moines%7EIowa'),
    _f('ADM', '701 E Trail St', 'Dodge City', 'KS', 'US', 37.7494067, -100.0096193, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Dodge_City%7EKansas_%28ELEVATOR%29'),
    _f('ADM', '5525 136th Ave SE', 'Enderlin', 'ND', 'US', 46.61372325, -97.57737207, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Enderlin%7ENorth_Dakota'),
    _f('ADM', '1202 E Princeton Ave', 'Enid', 'OK', 'US', 36.42364776, -97.86104482, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Enid%7EOklahoma_%28ELEVATOR%29'),
    _f('ADM', '814 E Uhlhorn St', 'Evansville', 'IN', 'US', 37.99466462, -87.5758681, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Evansville%7EIndiana_%281st_Ave%29'),
    _f('ADM', '2350 Broadway Ave', 'Evansville', 'IN', 'US', 37.97287917, -87.60167128, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Evansville%7EIndiana'),
    _f('ADM', '2000 Ohio St', 'Evansville', 'IN', 'US', 37.97641891, -87.59428313, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Evansville%7EIndiana_%28Ohio_St%29'),
    _f('ADM', '2730 Dixie Flyer Rd', 'Evansville', 'IN', 'US', 37.96052229, -87.60642027, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Evansville%7EIndiana_%28River_South%29'),
    _f('ADM', '500 N Oak St', 'Farina', 'IL', 'US', 38.83556324, -88.76797181, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Farina%7EIllinois'),
    _f('ADM', '608 Findlay St', 'Fostoria', 'OH', 'US', 41.14904901, -83.43465819, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Fostoria%7EOhio'),
    _f('ADM', '2191 W County Rd 0 N/S', 'Frankfort', 'IN', 'US', 40.28529055, -86.54832224, 'place listing (company location page)', 'https://www.admadvantage.com/contact-us/?location=Frankfort%7EIndiana_%28PROCESSING%29'),
    _f('ADM', '4410 W Military Ave', 'Fremont', 'NE', 'US', 41.44765016, -96.55391861, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Fremont%7ENebraska_%28ELEVATOR%29'),
    _f('ADM', '52551 NE-14', 'Fullerton', 'NE', 'US', 41.38697984, -97.97603664, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Fullerton%7ENebraska'),
    _f('ADM', '16994 Wright Rd', 'Grand Ledge', 'MI', 'US', 42.77042837, -84.73972265, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Grand_Ledge%7EMichigan'),
    _f('ADM', '100 Broadway St', 'Gulfport', 'IL', 'US', 40.8149177, -91.0887944, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Gulfport%7EIllinois'),
    _f('ADM', '546 S Water St', 'Havana', 'IL', 'US', 40.294911760272, -90.066609978676, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Havana%7EIllinois'),
    _f('ADM', '3551 Co Rd 89', 'Hebron', 'ND', 'US', 46.89783744, -101.99649114, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Hebron%7ENorth_Dakota'),
    _f('ADM', '445 Phillips 400 Rd', 'Helena', 'AR', 'US', 34.4913444, -90.60167458, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Helena%7EArkansas'),
    _f('ADM', '225 Heloise Loop', 'Heloise', 'TN', 'US', 36.05252199, -89.6738007, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Heloise%7ETN'),
    _f('ADM', '2315 Old Geneva Rd', 'Henderson', 'KY', 'US', 37.8162553, -87.6674113, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Henderson%7EKentucky_%28Geneva%29'),
    _f('ADM', '125 Old Highway 26', 'Hennepin', 'IL', 'US', 41.25783431, -89.3439824, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Hennepin%7EIllinois'),
    _f('ADM', '837 N Market St', 'Hoopeston', 'IL', 'US', 40.47851936, -87.66958121, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Hoopeston%7EIllinois'),
    _f('ADM', '10 Center St', 'Hume', 'IL', 'US', 39.79857512, -87.86808357, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Hume%7EIllinois'),
    _f('ADM', '1700 N Halstead St', 'Hutchinson', 'KS', 'US', 38.0751445, -97.8862143, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Hutchinson%7EKansas'),
    _f('ADM', '1901 S Sherman Dr', 'Indianapolis', 'IN', 'US', 39.73979731, -86.10095128, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Beech_Grove%7EIndiana_%28ELEVATOR%29'),
    _f('ADM', '240 Preston St', 'Jackson', 'TN', 'US', 35.62302883, -88.81172105, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Jackson%7ETennessee'),
    _f('ADM', '807 N Prairie St', 'Lacon', 'IL', 'US', 41.03075611, -89.41243476, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Lacon%7EIllinois'),
    _f('ADM', '2400 Fair St', 'Lincoln', 'NE', 'US', 40.83204001, -96.68580148, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Lincoln%7ENebraska_%28ELEVATOR%29'),
    _f('ADM', '1964 Clarks Ferry Rd', 'Livingston Point', 'KY', 'US', 37.04988565, -88.53563117, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Livingston_Point%7EKentucky'),
    _f('ADM', '2626 S 275 W', 'Logansport', 'IN', 'US', 40.72572542, -86.42636406, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Logansport%7EIndiana'),
    _f('ADM', '910 N Woodcock St', 'Macon', 'IL', 'US', 39.71854226, -88.99739307, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Macon%7EIllinois'),
    _f('ADM', '2019 3rd Ave', 'Mankato', 'MN', 'US', 44.18658145, -93.99476128, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Mankato%7EMinnesota'),
    _f('ADM', '110 E 12th St', 'Mendota', 'IL', 'US', 41.55506588, -89.10321868, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Mendota%7EIllinois_%28ELEVATOR%29'),
    _f('ADM', '581 N 43rd Rd', 'Mendota', 'IL', 'US', 41.55638493, -89.05288085, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Mendota%7EIllinois_%28Northern_Crossing_Rail%29'),
    _f('ADM', '400 E Holt St', 'Mexico', 'MO', 'US', 39.16810825, -91.88062764, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Mexico%7EMissouri'),
    _f('ADM', '28605 Co Rd 12', 'Montezuma', 'KS', 'US', 37.59737636, -100.45392324, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Montezuma%7EKansas'),
    _f('ADM', '6627 N 400 E', 'Montpelier', 'IN', 'US', 40.54599997, -85.29274508, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Montpelier%7EIndiana'),
    _f('ADM', '300 Enterprise', 'Mound City', 'IL', 'US', 37.0858486, -89.15977178, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Mound_City%7EIllinois'),
    _f('ADM', '503 S Augur St', 'Mt. Auburn', 'IL', 'US', 39.76130788, -89.25940345, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Mt._Auburn%7EIllinois'),
    _f('ADM', '1000 Old Highway 69 S', 'Mt. Vernon', 'IN', 'US', 37.918276, -87.916005, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Mount_Vernon%7EIndiana'),
    _f('ADM', '614 W 2nd St', 'Mt. Vernon', 'IN', 'US', 37.92826093, -87.90208339, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Mount_Vernon%7EIndiana_%28MILLING%29'),
    _f('ADM', '356 Hartzell Rd', 'New Haven', 'IN', 'US', 41.0738376, -85.03047205, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=New_Haven%7EIndiana'),
    _f('ADM', '9521 IN-662', 'Newburgh', 'IN', 'US', 37.94650162, -87.42598189, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Newburgh%7EIndiana'),
    _f('ADM', '53915 NE-32', 'Newman Grove', 'NE', 'US', 41.8318349, -97.7339682, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Newman_Grove%7ENebraska'),
    _f('ADM', '391 E Lewis St', 'Niantic', 'IL', 'US', 39.85326001, -89.16272814, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Niantic%7EIllinois'),
    _f('ADM', '110 Locust Dr', 'Paducah', 'KY', 'US', 37.06259675, -88.57523551, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Paducah%7EKentucky'),
    _f('ADM', '9179 W, IN-14', 'Parr', 'IN', 'US', 41.02679098, -87.22253328, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Parr%7EIndiana'),
    _f('ADM', '408 S Railroad St', 'Patoka', 'IL', 'US', 38.74997623, -89.09643594, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Patoka%7EIllinois'),
    _f('ADM', '304 Grand Ave', 'Plains', 'KS', 'US', 37.25926994, -100.58950133, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Plains%7EKansas'),
    _f('ADM', '2100 Gardner Expy', 'Quincy', 'IL', 'US', 39.90643229, -91.40883929, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Quincy%7EIllinois'),
    _f('ADM', '609 IN-66', 'Rockport', 'IN', 'US', 37.89488761, -87.04607186, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Rockport%7EIndiana'),
    _f('ADM', '10 Pitzman Ave', 'Sauget', 'IL', 'US', 38.592979, -90.19191791, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Sauget%7EIllinois'),
    _f('ADM', '974 E 800 Ave', 'Shobonier', 'IL', 'US', 38.850836, -89.072037, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Shobonier%7EIllinois'),
    _f('ADM', '5321 Mary Ingles Hwy', 'Silver Grove', 'KY', 'US', 39.03402555, -84.38228543, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Silver_Grove%7EKentucky'),
    _f('ADM', '3349 94th Ave SE', 'Spiritwood', 'ND', 'US', 46.93157452, -98.48695894, 'place listing', 'Places listing 411473171686980'),
    _f('ADM', '2301 E Trent Ave', 'Spokane', 'WA', 'US', 47.66294342, -117.37670714, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Spokane%7EWashington_%28MILLING%29'),
    _f('ADM', '11470 IL-89', 'Spring Valley', 'IL', 'US', 41.31360017, -89.19822001, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Spring_Valley%7EIllinois'),
    _f('ADM', '8524 Bel Clare Dr', 'St. Cloud', 'MN', 'US', 45.5333824, -94.2831497, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=St._Cloud%7EMinnesota'),
    _f('ADM', '105 E Prairie Ave', 'St. Louis', 'MO', 'US', 38.68174028, -90.19568103, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=St._Louis%7EMissouri_%28ELEVATOR%29'),
    _f('ADM', '5020 Shreve Ave', 'St. Louis', 'MO', 'US', 38.68360821, -90.23808285, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=St._Louis%7EMissouri_%28MILLING%29'),
    _f('ADM', '417 E Water St', 'Sullivan', 'IL', 'US', 39.59721757, -88.60336145, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Sullivan%7EIllinois'),
    _f('ADM', '2349 E 154 S', 'Swanington', 'IN', 'US', 40.58456133, -87.27937392, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Swanington%7EIndiana'),
    _f('ADM', '920 US-36', 'Tuscola', 'IL', 'US', 39.7947007, -88.2973541, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Tuscola%7EIllinois'),
    _f('ADM', '1388 ND-97', 'Velva', 'ND', 'US', 48.02108022, -100.88195579, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Velva%7ENorth_Dakota'),
    _f('ADM', '2700 M-52', 'Webberville', 'MI', 'US', 42.66603485, -84.19461421, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Webberville%7EMichigan'),
    _f('ADM', '1155 Riverview Dr', 'Winona', 'MN', 'US', 44.05914114, -91.66565051, 'place listing (company location page)', 'https://admadvantage.com/contact-us/?location=Winona%7EMinnesota'),
    # Dec 25 exact-address upgrade batch 2: Central Valley Ag /
    # FS Grain (Evergreen FS board) / POET / Smithfield Grain.
    # Company-name Places listings in the proven operating town;
    # other-company delivery points and conflicts excluded.
    _f('Central Valley Ag', '86524 US-81', 'McLean', 'NE', 'US', 42.37098075, -97.42560319, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '87812 US-183', 'Ainsworth', 'NE', 'US', 42.55120198, -99.75476814, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '110 River Rd', 'Akron', 'IA', 'US', 42.82622239, -96.56325891, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '120 Elm St', 'Bee', 'NE', 'US', 41.00647605, -97.06008101, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '312 Crownover St', 'Benedict', 'NE', 'US', 41.00694187, -97.60654548, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '607 Robinson Ave', 'Hartington', 'NE', 'US', 42.628415, -97.268714, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '340 E Railway St', 'Bradshaw', 'NE', 'US', 40.8822721, -97.7419415, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '102 Maple St', 'Elgin', 'NE', 'US', 41.98444118, -98.08500335, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '716 N McClelland St', 'Fullerton', 'NE', 'US', 41.3721386, -97.96519181, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '211 A St', 'Hampton', 'NE', 'US', 40.87855773, -97.88437797, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '105 E Main St', 'Hinton', 'IA', 'US', 42.626715, -96.2905903, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '218 1st St', 'Hordville', 'NE', 'US', 41.0766029, -97.8887176, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '26983 467th St', 'Humphrey', 'NE', 'US', 41.69339323, -97.47190586, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '57148 870th Rd', 'Laurel', 'NE', 'US', 42.43803538, -97.10730899, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '325 Commercial St', 'Oyens', 'IA', 'US', 42.81829432, -96.05653018, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '450 Polk Ave', 'Polk', 'NE', 'US', 41.07963108, -97.78238039, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '130 E Walnut St', 'Rising City', 'NE', 'US', 41.19844984, -97.2955595, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '86288 516th Ave', 'Orchard', 'NE', 'US', 42.33351259, -98.17852419, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '301 Railroad St', 'Scribner', 'NE', 'US', 41.66604705, -96.66812349, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '340 Oak St', 'Shelby', 'NE', 'US', 41.19403327, -97.42216295, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '402 Railroad Ave', 'St Edward', 'NE', 'US', 41.56765646, -97.86317621, 'place listing', 'https://www.cvacoop.com/'),
    _f('Central Valley Ag', '465 S Railroad St', 'Seward', 'NE', 'US', 40.89510789, -97.22453111, 'place listing', 'http://www.cvacoop.com/'),
    _f('Central Valley Ag', '83897 NE-45', 'Tilden', 'NE', 'US', 41.98805859, -97.83515349, 'place listing', 'http://www.cvacoop.com/'),
    _f('Central Valley Ag', '157 4th St', 'Ulysses', 'NE', 'US', 41.070362, -97.202397, 'place listing', 'http://www.cvacoop.com/'),
    _f('Central Valley Ag', '555 1st St', 'Utica', 'NE', 'US', 40.89505872, -97.34318564, 'place listing', 'http://www.cvacoop.com/'),
    _f('Central Valley Ag', '85754 NE-35', 'Wakefield', 'NE', 'US', 42.25935235, -96.86159718, 'place listing', 'https://www.cvacoop.com/'),
    _f('FS Grain', '603 Cartwright Ave', 'Ashton', 'IL', 'US', 41.86621432, -89.21678305, 'place listing', 'http://easterngrainmarketing.com/'),
    _f('FS Grain', '4887 N 1220 E Rd', 'Bourbonnais', 'IL', 'US', 41.19048903, -87.85300005, 'place listing', 'http://fsgrain.com/'),
    _f('FS Grain', '7226 IL-40', 'Buda', 'IL', 'US', 41.25133805, -89.68336727, 'place listing', 'http://www.fsgrain.com/'),
    _f('FS Grain', '3648 Meridian Rd', 'Arlington', 'IL', 'US', 41.461654, -89.16580493, 'place listing', 'http://www.fsgrain.com/'),
    _f('FS Grain', '2490 W Grand Ridge Rd', 'Verona', 'IL', 'US', 41.24133946, -88.46568113, 'place listing', 'https://fscooperatives.com/graincofs'),
    _f('FS Grain', '100 S 1st St', 'Harmon', 'IL', 'US', 41.72023811, -89.5544412, 'place listing', 'http://www.northerngrainmarketing.com/'),
    _f('FS Grain', '11418 Oak St', 'Downs', 'IL', 'US', 40.45113016, -88.80756216, 'place listing', 'https://www.fsgrain.com/'),
    _f('FS Grain', '201 Campbell St', 'Ransom', 'IL', 'US', 41.15789853, -88.65249389, 'place listing', 'http://www.fsgrain.com/'),
    _f('FS Grain', '3807 E 2276th Rd', 'Serena', 'IL', 'US', 41.4866832, -88.7329584, 'place listing', 'http://www.fsgrain.com/'),
    _f('FS Grain', '151 E Station St', 'St Anne', 'IL', 'US', 41.02524888, -87.71192166, 'place listing', 'http://fsgrain.com/'),
    _f('FS Grain', '10903 E 1700 North Rd', 'Bloomington', 'IL', 'US', 40.53183661, -89.06247124, 'place listing', 'https://www.fsgrain.com/'),
    _f('POET', '15300 780th Ave', 'Albert Lea', 'MN', 'US', 43.57617449, -93.30204876, 'place listing', 'http://poet.com/'),
    _f('POET', '13179 N 100 E', 'Alexandria', 'IN', 'US', 40.29354038, -85.65566851, 'place listing', 'http://poet.com/alexandria'),
    _f('POET', '2585 Quail Ave', 'Arthur', 'IA', 'US', 42.33159222, -95.35083961, 'place listing', 'https://poet.com/arthur'),
    _f('POET', '4970 260th St', 'Ashton', 'IA', 'US', 43.2743781, -95.81093796, 'place listing', 'https://poet.com/ashton'),
    _f('POET', '48416 144th St', 'Big Stone City', 'SD', 'US', 45.2991485, -96.5119247, 'place listing', 'https://poet.com/bigstone'),
    _f('POET', '40212 510th Ave', 'Bingham Lake', 'MN', 'US', 43.9016212, -95.0569091, 'place listing', 'https://poet.com/binghamlake'),
    _f('POET', '1551 Empire Dr', 'Caro', 'MI', 'US', 43.47203081, -83.41054271, 'place listing', 'http://poet.com/caro'),
    _f('POET', '27716 462nd Ave', 'Chancellor', 'SD', 'US', 43.37049091, -96.95985388, 'place listing', 'https://poet.com/chancellor'),
    _f('POET', '2265 E County Rd 800 S', 'Cloverdale', 'IN', 'US', 39.5469822, -86.8138743, 'place listing', 'https://poet.com/cloverdale'),
    _f('POET', '1015 Grant Ave', 'Coon Rapids', 'IA', 'US', 41.8608523, -94.63106829, 'place listing', 'https://poet.com/coonrapids'),
    _f('POET', '1680 Brooks Rd', 'Corning', 'IA', 'US', 40.96564209, -94.79432568, 'place listing', 'https://poet.com/corning'),
    _f('POET', '4724 380th St', 'Emmetsburg', 'IA', 'US', 43.09742093, -94.65537193, 'place listing', 'http://poet.com/'),
    _f('POET', '1277 102nd St', 'Fairbank', 'IA', 'US', 42.64089388, -92.0286311, 'place listing', 'https://poet.com/fairbank'),
    _f('POET', '1214 Rd G', 'Fairmont', 'NE', 'US', 40.61368911, -97.60108192, 'place listing', 'https://poet.com/fairmont'),
    _f('POET', '1562 320th St', 'Gowrie', 'IA', 'US', 42.3199134, -94.2883267, 'place listing', 'https://poet.com/gowrie'),
    _f('POET', '40425 133rd St', 'Groton', 'SD', 'US', 45.4538664, -98.1378173, 'place listing', 'http://poet.com/'),
    _f('POET', '21050 140th St', 'Iowa Falls', 'IA', 'US', 42.5055145, -93.2826677, 'place listing', 'https://poet.com/iowafalls'),
    _f('POET', '2601 320th St', 'Jewell', 'IA', 'US', 42.32946287, -93.66444365, 'place listing', 'https://poet.com/jewell'),
    _f('POET', '30211 Major Ave', 'Macon', 'MO', 'US', 39.74792061, -92.38472135, 'place listing', 'https://poet.com/macon'),
    _f('POET', '3363 Talon Ave', 'Beaver', 'IA', 'US', 41.52381617, -94.38209967, 'place listing', 'https://poet.com/menlo'),
    _f('POET', '2098 McDonald Rd', 'Rives', 'TN', 'US', 36.2825042, -89.14987873, 'place listing', 'http://poet.com/obion'),
    _f('POET', '2373 W 300 N', 'Shelby County', 'IN', 'US', 39.564619, -85.82146, 'place listing', 'https://poet.gradable.com/market/Shelbyville--IN'),
    _f('POET', '30750 212th St', 'Shell Rock', 'IA', 'US', 42.7374409, -92.6171641, 'place listing', 'https://poet.com/shellrock'),
    _f('Smithfield Grain', '612 S Brown St', 'Chadbourn', 'NC', 'US', 34.31415687, -78.82662534, 'place listing', 'http://www.smithfieldgrain.com/'),
    _f('Smithfield Grain', '7211 Shawnee St', 'Harpster', 'OH', 'US', 40.73701204, -83.24998137, 'place listing', 'http://www.smithfieldgrain.com/'),
    _f('Smithfield Grain', '4033 Virginia Rd', 'Hobbsville', 'NC', 'US', 36.31043852, -76.62458433, 'place listing', 'http://www.smithfieldgrain.com/'),
    _f('Smithfield Grain', '839 Sandy Rd', 'Elizabeth City', 'NC', 'US', 36.3871509, -76.37665867, 'place listing', 'http://smithfieldgrain.com/'),
    _f('Smithfield Grain', '9 W Neff St', 'Morral', 'OH', 'US', 40.68801834, -83.21288093, 'place listing', 'https://smithfieldgrain.com/'),
    _f('Smithfield Grain', '27404 Cabin Point Rd', 'Waverly', 'VA', 'US', 37.074725, -77.15170833, 'place listing', 'https://smithfieldgrain.com/'),
    _f('Smithfield Grain', '685 Dry Ridge Rd', 'Elizabeth City', 'NC', 'US', 36.180025, -76.20909548, 'place listing', 'https://smithfieldgrain.com/cbloc-1679'),
)

# Proven board-name aliases -> (company, city[, street]) registry key.
# Street disambiguates two proven facilities of one company in one
# town (CFE George vs George Downtown; AGP Hastings terminal vs soy
# plant); without a board alias naming which one, matching stays
# ambiguous and never guesses.
BOARD_ALIASES: dict[str, tuple[str, ...]] = {
    "windsor crusher": ("ADM Agri-Industries", "Windsor"),
    "johnstown": ("Port of Johnstown (township, open/tolling)", "Johnstown"),
    "port colborne transfer": ("London Agricultural Commodities", "Port Colborne"),
    # Farm/branch board names with no town in the name (2026-12-22
    # pending audit): the proven facility exists in the registry but
    # city-in-name matching could never reach it. Each alias is the
    # facility's own name on the company's location/contact page.
    "bacres": ("Bacres Grain", "Alvinston"),
    "shawridge farms": ("Shawridge Farms", "Arthur"),
    "hasta": ("Hasta Farms", "Listowel"),
    "hasta farms": ("Hasta Farms", "Listowel"),
    "van kessel": ("Van Kessel", "Warwick"),
    "l f mattice": ("Mattice Elevators", "Hagersville"),
    "mattice": ("Mattice Elevators", "Hagersville"),
    "sandison": ("Sandison Elevators", "Charing Cross"),
    "greydafton": ("Greydafton Grain", "Grafton"),
    "charwen": ("Charwen Farms", "Thornton"),
    "charwen farms": ("Charwen Farms", "Thornton"),
    # Dec 25 whole-amount batch: LAC board prefix variants and farm
    # names whose registry city differs from the board label.
    "lac charwen": ("Charwen Farms", "Thornton"),
    "lac greydafton": ("Greydafton Grain", "Grafton"),
    "lac hasta farms": ("Hasta Farms", "Listowel"),
    "lac shawridge farms": ("Shawridge Farms", "Arthur"),
    "lac tara farms agri serv": ("Tara Farms", "Kars"),
    "lac vankessels": ("Van Kessel", "Warwick"),
    "hallview": ("Hallview Farms", "Alliston"),
    "munro": ("Munro Farms", "Inwood"),
    "reesor lindsay": ("Reesor Seed and Grain", "Lindsay"),
    "south essex grain": ("Great Lakes Grain", "South Essex"),
    "ganaraska grain": ("Ganaraska Grain", "Port Hope"),
    "apex grain marketing": ("Legacy Farmers", "Defiance"),
    "gene cooper farms": ("Centerra", "Slippery Rock"),
    "gsi baltic": ("Centerra", "Baltic"),
    "cfe george downtown": ("Cooperative Farmers Elevator", "George",
                            "206 Main Street"),
    "cfe george": ("Cooperative Farmers Elevator", "George",
                   "2294 Kennedy Avenue"),
    "hastings ne grain terminal": ("AGP", "Hastings",
                                   "2315 West Highway 6"),
    "hastings ne soy plant": ("AGP", "Hastings",
                              "2801 East 7th Street"),
}

# Board names that are also ordinary town names other companies use:
# the alias fires only when the row's company matches the guard, so
# e.g. Hensall's Mitchell (5334 Line 36, Stratford) can never claim
# Great Lakes Grain's Mitchell board row. Hensall's own location
# names differ from the postal town in the registry entry
# (hensallco-op.ca/Our-Locations.htm, checked 2026-12-23).
COMPANY_GUARDED_ALIASES: dict[str, tuple[str, ...]] = {
    # board name: (registry company, registry city, guard[, street])
    "drayton": ("Hensall Co-op", "Moorefield", "hensall"),
    "kurtzville": ("Hensall Co-op", "Gowanstown", "hensall"),
    "mitchell": ("Hensall Co-op", "Stratford", "hensall"),
    "westfield": ("Hensall Co-op", "Blyth", "hensall"),
    # Dec 25: board town differs from postal/registry town.
    "cfe germantown": ("Cooperative Farmers Elevator", "Paullina",
                       "cooperative farmers"),
    "milbank": ("West-Con", "Twin Brooks", "west con"),
    "galbraith": ("Gold Eagle Coop", "Lu Verne", "gold eagle"),
    "holmes": ("Gold Eagle Coop", "Clarion", "gold eagle"),
    "hutchins": ("Gold Eagle Coop", "Britt", "gold eagle"),
    "hawkeye pride": ("Gold Eagle Coop", "Corwith", "gold eagle"),
    "sunbury": ("River Valley Cooperative", "Wilton", "river valley"),
    "chalfin": ("Gateway FS", "Fults", "gateway", "3145 Maeystown Road"),
    "kempers": ("Gateway FS", "Fults", "gateway", "2161 Levee Road"),
    "ferrin": ("Gateway FS", "Carlyle", "gateway"),
    "coldwater grain north": ("Mercer Landmark", "Rockford", "mercer"),
    "heartland st anthony": ("Mercer Landmark", "Fort Recovery",
                             "mercer"),
    "latty grain": ("Mercer Landmark", "Paulding", "mercer"),
    "yanka": ("Frontier Cooperative", "David City", "frontier"),
    "tecumsech": ("Frontier Cooperative", "Tecumseh", "frontier"),
    "newport": ("Producer Ag", "Anthony", "producer"),
    "rice county mkc": ("Producer Ag", "Sterling", "producer"),
    "wild horse": ("Producer Ag", "Copeland", "producer"),
    "livingston point ky": ("ADM", "Ledbetter", "adm"),
    # ADM board variants, 2026-12-25 exact-address upgrade.
    'abilene ks': ('ADM', 'Abilene', 'adm', '210 NE 3rd St'),
    'altamont il': ('ADM', 'Altamont', 'adm', '601 W Division St'),
    'arkansas city ks east': ('ADM', 'Arkansas City', 'adm', '1000 Mill Road'),
    'attica in': ('ADM', 'Attica', 'adm', '105 E Harrison St'),
    'beech grove in wheat milling': ('ADM', 'Beech Grove', 'adm', '854 Bethel Ave'),
    'burlington ia': ('ADM', 'Burlington', 'adm', '701 Cash St #4742'),
    'carthage mo': ('ADM', 'Carthage', 'adm', '323 Meridian St'),
    'cedar rapids ia': ('ADM', 'Cedar Rapids', 'adm', '1350 Waconia Ave SW'),
    'charleston mo': ('ADM', 'Charleston', 'adm', '1 E Mill St'),
    'clinton ia corn processing': ('ADM', 'Clinton', 'adm', '410 18th Ave S'),
    'columbus ne corn processing': ('ADM', 'Columbus', 'adm', '3000 8th St E'),
    'columbus oh': ('ADM', 'Columbus', 'adm', '4260 Groves Rd'),
    'copeland ks': ('ADM', 'Copeland', 'adm', '2502 US-56'),
    'creve coeur il': ('ADM', 'Creve Coeur', 'adm', '910 Wesley Rd'),
    'des moines ia': ('ADM', 'Des Moines', 'adm', '1935 E Euclid Ave'),
    'dodge city ks terminal': ('ADM', 'Dodge City', 'adm', '701 E Trail St'),
    'enderlin nd': ('ADM', 'Enderlin', 'adm', '5525 136th Ave SE'),
    'enid ok elevator': ('ADM', 'Enid', 'adm', '1202 E Princeton Ave'),
    'evansville in 1st ave': ('ADM', 'Evansville', 'adm', '814 E Uhlhorn St'),
    'evansville in broadway': ('ADM', 'Evansville', 'adm', '2350 Broadway Ave'),
    'evansville in ohio st': ('ADM', 'Evansville', 'adm', '2000 Ohio St'),
    'evansville in river south': ('ADM', 'Evansville', 'adm', '2730 Dixie Flyer Rd'),
    'farina il': ('ADM', 'Farina', 'adm', '500 N Oak St'),
    'fostoria oh': ('ADM', 'Fostoria', 'adm', '608 Findlay St'),
    'frankfort in': ('ADM', 'Frankfort', 'adm', '2191 W County Rd 0 N/S'),
    'fremont ne elevator': ('ADM', 'Fremont', 'adm', '4410 W Military Ave'),
    'fullerton ne': ('ADM', 'Fullerton', 'adm', '52551 NE-14'),
    'grand ledge mi': ('ADM', 'Grand Ledge', 'adm', '16994 Wright Rd'),
    'gulfport il': ('ADM', 'Gulfport', 'adm', '100 Broadway St'),
    'havana il': ('ADM', 'Havana', 'adm', '546 S Water St'),
    'hebron nd': ('ADM', 'Hebron', 'adm', '3551 Co Rd 89'),
    'helena ar': ('ADM', 'Helena', 'adm', '445 Phillips 400 Rd'),
    'heloise tn': ('ADM', 'Heloise', 'adm', '225 Heloise Loop'),
    'henderson ky': ('ADM', 'Henderson', 'adm', '2315 Old Geneva Rd'),
    'hennepin il': ('ADM', 'Hennepin', 'adm', '125 Old Highway 26'),
    'hoopeston il': ('ADM', 'Hoopeston', 'adm', '837 N Market St'),
    'hume il': ('ADM', 'Hume', 'adm', '10 Center St'),
    'hutchinson ks': ('ADM', 'Hutchinson', 'adm', '1700 N Halstead St'),
    'indianapolis in': ('ADM', 'Indianapolis', 'adm', '1901 S Sherman Dr'),
    'jackson tn': ('ADM', 'Jackson', 'adm', '240 Preston St'),
    'lacon il': ('ADM', 'Lacon', 'adm', '807 N Prairie St'),
    'lincoln ne elevator': ('ADM', 'Lincoln', 'adm', '2400 Fair St'),
    'livingston point ky': ('ADM', 'Livingston Point', 'adm', '1964 Clarks Ferry Rd'),
    'logansport in': ('ADM', 'Logansport', 'adm', '2626 S 275 W'),
    'macon il': ('ADM', 'Macon', 'adm', '910 N Woodcock St'),
    'mankato mn soy processing': ('ADM', 'Mankato', 'adm', '2019 3rd Ave'),
    'mendota il': ('ADM', 'Mendota', 'adm', '110 E 12th St'),
    'mendota il in town': ('ADM', 'Mendota', 'adm', '110 E 12th St'),
    'mendota il northern crossing rail': ('ADM', 'Mendota', 'adm', '581 N 43rd Rd'),
    'mexico mo': ('ADM', 'Mexico', 'adm', '400 E Holt St'),
    'montezuma ks': ('ADM', 'Montezuma', 'adm', '28605 Co Rd 12'),
    'montpelier in': ('ADM', 'Montpelier', 'adm', '6627 N 400 E'),
    'mound city il': ('ADM', 'Mound City', 'adm', '300 Enterprise'),
    'mt auburn il': ('ADM', 'Mt. Auburn', 'adm', '503 S Augur St'),
    'mt vernon in elevator': ('ADM', 'Mt. Vernon', 'adm', '1000 Old Highway 69 S'),
    'mt vernon in wheat milling': ('ADM', 'Mt. Vernon', 'adm', '614 W 2nd St'),
    'new haven in': ('ADM', 'New Haven', 'adm', '356 Hartzell Rd'),
    'newburgh in': ('ADM', 'Newburgh', 'adm', '9521 IN-662'),
    'newman grove ne': ('ADM', 'Newman Grove', 'adm', '53915 NE-32'),
    'niantic il': ('ADM', 'Niantic', 'adm', '391 E Lewis St'),
    'paducah ky': ('ADM', 'Paducah', 'adm', '110 Locust Dr'),
    'parr in': ('ADM', 'Parr', 'adm', '9179 W, IN-14'),
    'patoka il': ('ADM', 'Patoka', 'adm', '408 S Railroad St'),
    'plains ks': ('ADM', 'Plains', 'adm', '304 Grand Ave'),
    'quincy il barge dock': ('ADM', 'Quincy', 'adm', '2100 Gardner Expy'),
    'quincy il soy processing': ('ADM', 'Quincy', 'adm', '2100 Gardner Expy'),
    'rockport in': ('ADM', 'Rockport', 'adm', '609 IN-66'),
    'sauget il': ('ADM', 'Sauget', 'adm', '10 Pitzman Ave'),
    'shobonier il': ('ADM', 'Shobonier', 'adm', '974 E 800 Ave'),
    'silver grove ky': ('ADM', 'Silver Grove', 'adm', '5321 Mary Ingles Hwy'),
    'spiritwood nd': ('ADM', 'Spiritwood', 'adm', '3349 94th Ave SE'),
    'spokane wa': ('ADM', 'Spokane', 'adm', '2301 E Trent Ave'),
    'spring valley il': ('ADM', 'Spring Valley', 'adm', '11470 IL-89'),
    'st cloud mn': ('ADM', 'St. Cloud', 'adm', '8524 Bel Clare Dr'),
    'st louis mo elevator': ('ADM', 'St. Louis', 'adm', '105 E Prairie Ave'),
    'st louis mo wheat milling': ('ADM', 'St. Louis', 'adm', '5020 Shreve Ave'),
    'sullivan il': ('ADM', 'Sullivan', 'adm', '417 E Water St'),
    'swanington in': ('ADM', 'Swanington', 'adm', '2349 E 154 S'),
    'tuscola il': ('ADM', 'Tuscola', 'adm', '920 US-36'),
    'velva nd': ('ADM', 'Velva', 'adm', '1388 ND-97'),
    'webberville mi': ('ADM', 'Webberville', 'adm', '2700 M-52'),
    'winona mn': ('ADM', 'Winona', 'adm', '1155 Riverview Dr'),
    # Batch 2 board aliases (guard = board company).
    '81 20': ('Central Valley Ag', 'McLean', 'central valley', '86524 US-81'),
    'ainsworth': ('Central Valley Ag', 'Ainsworth', 'central valley', '87812 US-183'),
    'akron': ('Central Valley Ag', 'Akron', 'central valley', '110 River Rd'),
    'bee': ('Central Valley Ag', 'Bee', 'central valley', '120 Elm St'),
    'benedict': ('Central Valley Ag', 'Benedict', 'central valley', '312 Crownover St'),
    'bow valley': ('Central Valley Ag', 'Hartington', 'central valley', '607 Robinson Ave'),
    'bradshaw': ('Central Valley Ag', 'Bradshaw', 'central valley', '340 E Railway St'),
    'elgin': ('Central Valley Ag', 'Elgin', 'central valley', '102 Maple St'),
    'fullerton': ('Central Valley Ag', 'Fullerton', 'central valley', '716 N McClelland St'),
    'hampton': ('Central Valley Ag', 'Hampton', 'central valley', '211 A St'),
    'hinton': ('Central Valley Ag', 'Hinton', 'central valley', '105 E Main St'),
    'hordville': ('Central Valley Ag', 'Hordville', 'central valley', '218 1st St'),
    'humphrey': ('Central Valley Ag', 'Humphrey', 'central valley', '26983 467th St'),
    'laurel': ('Central Valley Ag', 'Laurel', 'central valley', '57148 870th Rd'),
    'oyens': ('Central Valley Ag', 'Oyens', 'central valley', '325 Commercial St'),
    'polk': ('Central Valley Ag', 'Polk', 'central valley', '450 Polk Ave'),
    'rising city': ('Central Valley Ag', 'Rising City', 'central valley', '130 E Walnut St'),
    'royal': ('Central Valley Ag', 'Orchard', 'central valley', '86288 516th Ave'),
    'scribner': ('Central Valley Ag', 'Scribner', 'central valley', '301 Railroad St'),
    'shelby': ('Central Valley Ag', 'Shelby', 'central valley', '340 Oak St'),
    'st edward': ('Central Valley Ag', 'St Edward', 'central valley', '402 Railroad Ave'),
    'tamora': ('Central Valley Ag', 'Seward', 'central valley', '465 S Railroad St'),
    'tilden': ('Central Valley Ag', 'Tilden', 'central valley', '83897 NE-45'),
    'ulysses': ('Central Valley Ag', 'Ulysses', 'central valley', '157 4th St'),
    'utica': ('Central Valley Ag', 'Utica', 'central valley', '555 1st St'),
    'wakefield': ('Central Valley Ag', 'Wakefield', 'central valley', '85754 NE-35'),
    'ashton': ('FS Grain', 'Ashton', 'evergreen', '603 Cartwright Ave'),
    'bourbonnais': ('FS Grain', 'Bourbonnais', 'evergreen', '4887 N 1220 E Rd'),
    'buda': ('FS Grain', 'Buda', 'evergreen', '7226 IL-40'),
    'fitchmoor': ('FS Grain', 'Arlington', 'evergreen', '3648 Meridian Rd'),
    'grand ridge': ('FS Grain', 'Verona', 'evergreen', '2490 W Grand Ridge Rd'),
    'harmon': ('FS Grain', 'Harmon', 'evergreen', '100 S 1st St'),
    'holder': ('FS Grain', 'Downs', 'evergreen', '11418 Oak St'),
    'ransom': ('FS Grain', 'Ransom', 'evergreen', '201 Campbell St'),
    'serena': ('FS Grain', 'Serena', 'evergreen', '3807 E 2276th Rd'),
    'st anne': ('FS Grain', 'St Anne', 'evergreen', '151 E Station St'),
    'yuton': ('FS Grain', 'Bloomington', 'evergreen', '10903 E 1700 North Rd'),
    'albert lea mn': ('POET', 'Albert Lea', 'poet', '15300 780th Ave'),
    'alexandria in': ('POET', 'Alexandria', 'poet', '13179 N 100 E'),
    'arthur ia': ('POET', 'Arthur', 'poet', '2585 Quail Ave'),
    'ashton ia': ('POET', 'Ashton', 'poet', '4970 260th St'),
    'big stone city sd': ('POET', 'Big Stone City', 'poet', '48416 144th St'),
    'bingham lake mn': ('POET', 'Bingham Lake', 'poet', '40212 510th Ave'),
    'caro mi': ('POET', 'Caro', 'poet', '1551 Empire Dr'),
    'chancellor sd': ('POET', 'Chancellor', 'poet', '27716 462nd Ave'),
    'cloverdale in': ('POET', 'Cloverdale', 'poet', '2265 E County Rd 800 S'),
    'coon rapids ia': ('POET', 'Coon Rapids', 'poet', '1015 Grant Ave'),
    'corning ia': ('POET', 'Corning', 'poet', '1680 Brooks Rd'),
    'emmetsburg ia': ('POET', 'Emmetsburg', 'poet', '4724 380th St'),
    'fairbank ia': ('POET', 'Fairbank', 'poet', '1277 102nd St'),
    'fairmont ne': ('POET', 'Fairmont', 'poet', '1214 Rd G'),
    'gowrie ia': ('POET', 'Gowrie', 'poet', '1562 320th St'),
    'groton sd': ('POET', 'Groton', 'poet', '40425 133rd St'),
    'iowa falls ia': ('POET', 'Iowa Falls', 'poet', '21050 140th St'),
    'jewell ia': ('POET', 'Jewell', 'poet', '2601 320th St'),
    'macon mo': ('POET', 'Macon', 'poet', '30211 Major Ave'),
    'menlo ia': ('POET', 'Beaver', 'poet', '3363 Talon Ave'),
    'obion tn': ('POET', 'Rives', 'poet', '2098 McDonald Rd'),
    'shelbyville in': ('POET', 'Shelby County', 'poet', '2373 W 300 N'),
    'shell rock ia': ('POET', 'Shell Rock', 'poet', '30750 212th St'),
    'chadbourn': ('Smithfield Grain', 'Chadbourn', 'smithfield', '612 S Brown St'),
    'harpster': ('Smithfield Grain', 'Harpster', 'smithfield', '7211 Shawnee St'),
    'hobbsville': ('Smithfield Grain', 'Hobbsville', 'smithfield', '4033 Virginia Rd'),
    'morgans corner': ('Smithfield Grain', 'Elizabeth City', 'smithfield', '839 Sandy Rd'),
    'morral': ('Smithfield Grain', 'Morral', 'smithfield', '9 W Neff St'),
    'waverly': ('Smithfield Grain', 'Waverly', 'smithfield', '27404 Cabin Point Rd'),
    'weeksville': ('Smithfield Grain', 'Elizabeth City', 'smithfield', '685 Dry Ridge Rd'),
}

_GENERIC = {"grain", "elevator", "elevators", "terminal", "terminals", "canada",
            "inc", "ulc", "co", "the", "of", "agri", "industries", "milling",
            "international", "agricultural", "commodities", "mission",
            "coop", "cooperative", "fs", "mid"}


def _norm(text: str | None) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", (text or "").casefold()).split())


def _company_tokens(company: str) -> set[str]:
    return {t for t in _norm(company).split() if t not in _GENERIC and len(t) > 1}


def match_facility_candidates(location_name: str | None, *, company_name: str | None = None,
                              town: str | None = None, region: str | None = None) -> list[FacilityAddress]:
    """All proven registry entries that could match — audit visibility.

    ``match_facility`` uses a candidate only when exactly one exists;
    the pending-location audit uses this list to show *why* a row is
    still pending (e.g. three Hamilton terminals, no company named).
    """
    name = _norm(location_name)
    # "Legacy Farmers - Apex Grain Marketing" -> also try the tail.
    tail = name.rsplit(" ", 0)[0]
    raw_tail = (location_name or "").rsplit(" - ", 1)[-1]
    name_candidates = [name, _norm(raw_tail)]
    company_norm = _norm(company_name)
    # Board row naming another company's plant as a delivery point
    # (e.g. Central Valley Ag board "MG Waldbaum - Wakefield",
    # Evergreen board "ADM - Morris"): never exact under the board
    # company, even if the board company has its own facility in
    # that town. Town-centre by town name remains available.
    _other_prefixes = ("adm", "agp", "bunge", "cargill", "cgb", "chs",
                       "husker ag", "mg waldbaum", "norfolk crush",
                       "plymouth energy", "sandhills renewable",
                       "siouxland ethanol", "incobrasa", "marquis",
                       "rock river", "viserion", "bocker", "poet")
    for prefix in _other_prefixes:
        if name.startswith(prefix + " ") and prefix not in company_norm:
            return []
    alias = next((BOARD_ALIASES[n] for n in name_candidates
                  if n in BOARD_ALIASES), None)
    if alias:
        hits = [f for f in FACILITY_ADDRESSES
                if (f.company, f.city) == alias[:2]
                and (len(alias) < 3 or f.street_address == alias[2])]
        if hits:
            return hits
        # Alias target not in registry yet (address proven but
        # coordinates unverified): fall through to town-centre.
    guarded = next((COMPANY_GUARDED_ALIASES[n] for n in name_candidates
                    if n in COMPANY_GUARDED_ALIASES), None)
    if guarded and guarded[2] in _norm(company_name):
        hits = [f for f in FACILITY_ADDRESSES
                if (f.company, f.city) == guarded[:2]
                and (len(guarded) < 4 or f.street_address == guarded[3])]
        if hits:
            return hits
    company_norm = _norm(company_name)
    haystack = f" {name} {company_norm} "
    place = f" {name} {_norm(town)} {_norm(region)} "
    matches = []
    for f in FACILITY_ADDRESSES:
        if f" {_norm(f.city)} " not in place and _norm(f.city) not in name:
            continue
        tokens = _company_tokens(f.company)
        if not tokens:
            continue
        if company_norm:
            # Exact address belongs to the board company only. A
            # different company's plant named as a delivery point
            # (CPI board "AGP Hastings") never gets that plant's
            # exact address; it can still town-centre by town name.
            if any(f" {t} " in f" {company_norm} " or f" {t}" in f" {company_norm} "
                   for t in tokens):
                matches.append(f)
        elif any(f" {t} " in haystack or f" {t}" in haystack for t in tokens):
            matches.append(f)
    return matches


def match_facility(location_name: str | None, *, company_name: str | None = None,
                   town: str | None = None, region: str | None = None) -> FacilityAddress | None:
    """Exact facility for a board location, or None (town-centre fallback)."""
    matches = match_facility_candidates(
        location_name, company_name=company_name, town=town, region=region)
    return matches[0] if len(matches) == 1 else None


def validate_registry() -> list[str]:
    """Provenance/coordinate problems in the registry; [] means clean.

    Every entry must carry a street address, a source, and
    coordinates inside Canada/US bounds. Duplicate
    company+city+street entries are rejected. Two facilities of one
    company in one town are allowed only as distinct streets; board
    matching then needs a street-specific alias or stays ambiguous.
    """
    problems: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    for f in FACILITY_ADDRESSES:
        label = f"{f.company} – {f.city}"
        if not f.street_address:
            problems.append(f"{label}: no street address")
        if not f.address_source:
            problems.append(f"{label}: no address source")
        if f.latitude is None or f.longitude is None:
            problems.append(f"{label}: no coordinates")
        elif not (18 < f.latitude < 72 and -170 < f.longitude < -50):
            problems.append(f"{label}: coordinates outside CA/US bounds")
        if "approx" in f.coord_confidence.casefold() or "conflicting" in f.coord_confidence.casefold():
            problems.append(f"{label}: unproven coordinate confidence")
        key = (f.company.casefold(), f.city.casefold(),
               (f.street_address or "").casefold())
        if key in seen:
            problems.append(f"{label}: duplicate company+city+street")
        seen.add(key)
    return problems
