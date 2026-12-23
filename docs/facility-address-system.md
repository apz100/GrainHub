# Facility address system

Started 2026-12-22 (Adam: "i almost need a system as good as where
i have all the location and facility data and addresses and need it
capable of handling someone entering their own location by address";
"why not start it now?").

## What exists

- **Proven facility registry** — `app/services/facility_addresses.py`,
  286 entries (131 CA / 155 US). Every entry: company, street address,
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
