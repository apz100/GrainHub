# Facility address system

Started 2026-12-22 (Adam: "i almost need a system as good as where
i have all the location and facility data and addresses and need it
capable of handling someone entering their own location by address";
"why not start it now?").

## What exists

- **Proven facility registry** — `app/services/facility_addresses.py`,
  307 entries (134 CA / 173 US). Every entry: company, street address,
  city, state/province, coordinates, coordinate confidence, and a
  source name/URL. `validate_registry()` enforces provenance, CA/US
  coordinate bounds, no approx/conflicting entries, and no duplicate
  company+city (which would make matching ambiguous).
- **Location indexing** — `locations` rows carry town, state/province,
  country, latitude/longitude, `coordinate_precision`
  (exact | town_centre | pending), street address, city, address
  source, and verification time (migrations 0027/0028).
- **Backfill** — `app/jobs/backfill_location_coords.py`: exact registry
  match first, proven town override second, Nominatim town geocode
  last (town-centre, labelled `~`). Pending rows (no coordinates,
  excluded from radius search) are scanned **before** town-centre
  upgrades; the old unordered query let ~995 town-centre rescans
  consume the limit and starve pending rows.
- **No-guess geocoding** — Nominatim is asked for 5 hits, not 1.
  Hits must agree on state/country and cluster within 50 km, and
  must match the requested state/province/country, or the result is
  None and the row stays pending. "London" never silently becomes
  London, ON or London, KY.
- **User address** — `/best-bids` accepts a street address, town, or
  postal/ZIP code. Ambiguous matches are shown as choices for the
  user to pick; a bare "London" or "London, KY" no longer resolves
  to London, ON. Distances are haversine from the user's origin to
  the facility coordinates: plain for exact, `~… (town centre)` for
  the fallback.

## Pending audit

`python -m app.jobs.audit_pending_locations` (read-only, `--json`,
`--examples N`) classifies every location with a reason and next
action (`app/services/facility_audit.py`): aggregate_not_a_place,
farm_or_branch_name_no_town, ambiguous_registry_match,
town_with_state_ready, town_candidate_no_region_hint, failed_geocode,
registry_match_ready, town_centre_upgrade_ready,
town_centre_no_exact_yet, exact_done. Totals reconcile to the
locations table.

Last verified split (2026-12-18): 1,579 locations = 116 exact /
995 town-centre / 468 pending. The audit job is how that number gets
re-verified and explained instead of asserted.

### Live examples, 2026-12-22 evening (top-cash preview sample)

22 distinct pending locations in the sample:

- **Aggregates, correctly excluded forever** (9): fmn – Kent FOB,
  Huron FOB, Lamb FOB, Mdsx FOB, Essex Cty, Chatham-Kent Avg,
  London Avg; Hensall – HC Locations; Snobelen – Northern Locations.
  Regional averages have no facility to place.
- **Farm/branch names, no town in board name** (9): Great Lakes
  Grain – Bacres; London Agricultural Commodities – Munro, Van
  Kessel, Shawridge Farms, Hasta, Sandison, Greydafton, Charwen,
  L.F Mattice. Coordinates exist in the real world but cannot be
  proven from the name; each needs a company page naming the
  town/address before it can be placed. Guessing is how a facility
  lands in the wrong town.
- **Registry-ready, backfill had not applied it** (2): Great Lakes
  Grain – MacEwen Farms (88321 Toll Gate Line, Gorrie) and South
  Essex Grain (12077 Walker Road, McGregor). Proven addresses were
  already in the registry; the queue starved them.
- **Town+state in the name, should resolve** (1): AGP – David City,
  NE. Now parsed and geocoded with the state hint.
- **Unresolvable name** (1): The Arthur Companies – Beach.

So Adam was partly right: some pending rows were findable and the
system was starving them. The rest genuinely cannot be placed from
the stored name without inventing a town.

## Rules

- Exact only when a facility street address is proven by a company
  page or cited source. Town-centre fallback is labelled `~`.
- Ambiguous matches (several facilities, no company named) stay
  pending/fallback. Never guess.
- Bids at another company's plant never get that plant's address.
- Head offices and direct-ship points are not delivery facilities.
- No backfill `--apply` against production without Adam's merge tap.

## Next

1. Merge, then run audit against production for the true current
   split and per-reason counts; run backfill `--apply` pending-first.
2. Exact-address batches by live-bid priority from the audit queue
   (farm/branch names first — company location pages).
3. Store region/state hints at ingestion so town candidates carry
   disambiguation instead of relying on geocoder agreement.
4. Radius response: report excluded pending count so users see
   coverage honestly (aggregate count only — egress-safe).

## Batch 2, 2026-12-23 (branch feature/exact-address-batch2-dec23)

+21 registry entries (286 -> 307) and the farm/branch alias fix:
board names with no town (Bacres, Hasta, Van Kessel, L.F Mattice,
Sandison, Greydafton, Charwen, Shawridge Farms) now resolve to
their proven facilities — several were already in the registry but
city-in-name matching could never reach them. Company-guarded
aliases cover Hensall location names whose postal town differs
(Drayton/Moorefield, Kurtzville/Gowanstown, Mitchell/Stratford,
Westfield/Blyth) without ever claiming another company's
same-name row. New exact: Bacres-Alvinston, Shawridge-Arthur,
Hensall Tilbury + Owendale MI, Kokomo Edinburgh/Winamac/Anderson/
Markleville IN, Heritage Columbiana/Kenton/McCutchenville/Urbana/
Nashport OH, ALCIVIA Fall River/Whitewater WI, Andersons Toledo OH
+ Clymers/Oakville IN, CGB North Utica IL, Nexus Dewar/Charles
City IA. Coordinates: Nominatim address/road-segment geocode, or
the facility's place listing for that exact street address where
Nominatim cannot resolve a rural concession/grid address (labelled
per entry).

Stayed pending, honestly: Munro (no proven link from the LAC board
name to a facility address); Hensall Greenway/Lakeside/Miami/
Rignold/Portage la Prairie, Snobelen Ripley/Blyth, DG Princeton,
Kokomo Amboy, Evergreen McLean, Country Visions Oostburg/Valders,
CGB Amboy/Carthage IL — proven street addresses, but Nominatim
resolved them to the wrong town/road or not at all, so no
coordinate was guessed. Satellite receiving at another company's
plant (Hensall Carman/Brummelhuis/Lepine/Northern Tier/Stoneridge)
stays out per the rules above.

## Big batch, 2026-12-25 (branch feature/address-big-batch-dec25)

Adam: company + town search finds most addresses; do the lookup
batches. Registry 307 -> 414 (+107 exact): Producer Ag 34, Frontier
Cooperative 37, River Valley 14, Ag Valley 12, Central United 10.
Street from company location pages (Central United grain towns from
company page, streets from cited grain listings); coordinates
OSM/Nominatim geocode verified same state + within 25 km of town
centre, or place listing for that exact street address (Edison,
Martelle). 46 proven addresses had no verified Nominatim geocode
(rural highway/grid addresses) and stay town-centre, never guessed.

Plus the system fix behind the 584 pending: **company state hints**.
The company is known for each bid; single-state companies
(Producer Ag KS, Ag Valley NE, Central United MN, Frontier NE, and
20+ others in `COMPANY_STATE_HINTS`) prove the state the board name
omitted, so backfill geocodes town+state ("ABILENE" + Producer Ag =
Abilene, KS, never TX). Multi-state companies (River Valley IA/IL,
Scoular, CGB) get no hint. Out-of-state exception towns (Ag Valley
Norton/Jennings KS, Producer Ag Drexel/Harwood/Metz/Medford) return
no hint and stay pending. Ingestion now stores the hint
(state/country/region) on new location rows; backfill retries failed
rows (pending first, then failed, then town-centre upgrades) so
previously-failed towns resolve with the hint. Suffix stripping
extended: Feed Mill / Shuttle / Grain, AGP-style company prefixes.

After merge: run audit + backfill `--apply` (pending-first). Exact
registry matches upgrade first; hint towns land town-centre labelled
`~`; aggregates stay excluded. True remaining pending only the
production audit can state.
