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

## Whole-amount batch, 2026-12-25 (branch feature/address-whole-batch-dec25)

Batch 1 merged to master 4902f6a and backfilled in production:
1,856 locations = 247 exact / 1,100 town-centre / 509 pending
(before: 163 / 1,072 / 621). Adam: "Make it the whole amount" —
this batch worked through every remaining pending group, largest
first, not a preset cap.

Registry 414 -> 478 (+64 exact): Cooperative Farmers Elevator 15,
Gold Eagle 13, Gateway FS 7, New Vision 6, Mercer Landmark 4,
West-Con 2, Rugby Farmers 2, Centerra 2, and 13 singles (Legacy
Farmers Apex, Smithfield Laurinburg, Heart of Missouri MFA,
Whiteleather, Frontier Adams, ADM East Dubuque, AGP Hastings Soy,
Ace Ethanol, Arthur Companies Beach, Reesor Lindsay, CFS St James,
Country Visions Valders, North Dakota Mill). Streets from company
location/grain pages or cited listings; coordinates OSM/Nominatim
verified in the correct town/state (road-segment geocodes labelled
as such in the registry). Board aliases added for farm names
(LAC Charwen/Greydafton/Hasta/Shawridge/Tara/Van Kessels, Hallview,
Munro, Reesor-Lindsay, South Essex Grain, Ganaraska Grain) so
already-proven entries match their board labels, and street-specific
aliases where one company has two facilities in one town (CFE George
vs George Downtown). Exact matching now requires the registry
company to be the board company: another company's plant named as a
delivery point (CPI board "AGP Hastings") never gets that plant's
exact address.

38 proven street addresses had no verified coordinate geocode
(rural highway/grid addresses; e.g. CFE Allendorf/Bigelow/
Germantown/Rock Valley, Gold Eagle Goldfield/Hawkeye Pride/Holmes/
Woden/Galt, Gateway Chalfin/Ferrin/Kempers/Morrisonville, Mercer
Minster/St Anthony/Latty/St Henry/Sherwood/Elgin, Smithfield
Bladenboro/Deep Run/Kinston, Producer Ag Newport/Rice County/Wild
Horse, ADM Livingston Point, AGP Hastings Terminal, POET Fairmont,
Elite Octane, Hallview, Munro). They stay town-centre via proven
town overrides / company state hints, never guessed exact.

Aggregates classified, not placed: all 183 USDA AMS rows (surveyed
bid averages by region/town bucket, no company facility named),
FMN county/FOB/average labels, Skyland multi-town areas, Heritage
Grain Cooperative cash/company labels, Hensall HC Locations,
Snobelen Northern Locations, Synergy combined label, Midway All
Locations, FS Grain United States, Allied Cooperative company-only,
Gateway STL River Direct, Great Lakes Essex Farm Wet, Mercer HTA
(contract), Central United "To Buy for HCP Sales", Sunrise/FCS
company-only labels. Ontario town+commodity labels with the company
dropped upstream (Alliston Corn etc.) town-centre in Ontario via a
proven Ontario board-town list; no exact company facility is
assigned on town alone. Toledo Elevator town-centres to Toledo, OH
(terminal-area label, not proven exact). North Gower rows stay
town-only per the standing boundary.

Simulated against the 509 post-batch-1 pending rows with this
branch's code (estimate; only the post-merge production audit
proves the live split): 78 registry-match-ready exact, 197
town-with-state-ready (town overrides, company hints, Ontario board
towns), 233 aggregate/not-a-place, 1 failed (Five Star "Reicks View
Milling" — no public facility town/address found). Town-centre
geocodes can still fail for unproven labels (Producer Ag
Hilton/Hutch Commercial/KSF, Centerra GSI-Brickyard/Hillcrest,
Gold Eagle Clarion which-facility ambiguity), which then stay
pending honestly. Expected after merge + backfill: pending falls
from 509 to roughly the 233 aggregates plus a small failed tail;
exact rises by about 78 minus any already-exact duplicates.

## Exact-address upgrade (2026-12-25, branch-only)

Production queue after suffix backfill: 971 likely-real locations
without exact coordinates of 1,856 total (342 exact / 1,260
town-centre / 254 pending; 543 aggregates excluded from the queue).
Company known 838, company unknown 133; company name + town field
both present 825. Priority per Adam: exact addresses where company
name + town name are already known, largest groups first; the ~23
no-coordinate locations are low-priority tail.

Checkpoint 2026-12-25 late: groups attempted ADM (118),
Central Valley Ag (48), Evergreen FS (37), POET (34),
Smithfield Grain (28) = 265 attempted. Registry 478 -> 625
(+80 ADM, +67 batch 2). Simulation against the production queue:
156 of 971 now match an exact registry entry (153 new in this
upgrade + 3 pre-existing registry-match-ready), 815 remain.
Per group matched: ADM 86/118, Central Valley Ag 26/48,
Evergreen FS 11/37, POET 23/34, Smithfield Grain 7/28.
Unmatched in attempted groups are mostly other-company delivery
points (ADM/Cargill/CGB/CHS/AGP plants on co-op boards — town-centre
only, never exact under the board company; matching now rejects
other-company board prefixes), plus conflicts needing second-pass
proof (CVA Gresham/Stromsburg/Monroe, Smithfield Bladenboro label
conflict), proven streets without verified coordinates (CVA
Daykin/Howells/Waco, Evergreen McLean/Polo, POET Hanlontown/
Hudson/Laddonia/Lake Crystal/Leipsic/Marion/Mitchell/North
Manchester/Portland/Preston/Scotland, most Smithfield NC elevators
on the company page), and ADM variants (Decatur/Marshall/Ottawa
processing plants, Canadian Alvinston/Carberry/Lloydminster/Watson).

Method: company + town Places lookup in the proven operating
state (stored town/state is often wrong-state from earlier
geocoding and must not be trusted), company-name listing required,
locality must equal board town or a proven postal variant, head
offices and other-company plants rejected. FS Grain facilities
serve the Evergreen FS board via company-guarded aliases.

Expected production split after Adam merge tap + backfill
(labelled estimate from queue simulation): exact 342 -> ~498,
town-centre/pending fall correspondingly; aggregates unchanged.
No production backfill or merge without Adam's tap.

## Exact-address upgrade continuation (2026-12-26, branch-only)

Queue regenerated read-only via CI artifact (run 51929104546):
818 likely-real without exact (495 exact / 1,107 town-centre /
254 pending of 1,856; registry 625). Groups attempted this run:
Cooperative Producers, Inc. (27), TGM (23), Nexus Cooperative
(22), Alliance Ag & Grain (22), Producer Ag (22) = 116 attempted,
64 exact matched (CPI 20, TGM 18, Nexus 6, Alliance 11,
Producer Ag 9 incl. 3 alias fixes to existing entries:
Nortonville/Oxford ambiguity from the shared "ag" token, Newton
-> North Newton). Registry 625 -> 686 (+61). Simulation against
the queue: exactly the 64 intended rows plus the 3 pre-existing
registry-match-ready match; no unintended matches. Cumulative:
381 of 971 attempted, 217 exact matched in the upgrade, 164
hard-tail classified, 590 unattempted, 754 still without exact
before any merge/backfill.

Hard tail this run (52): other-company delivery points (CPI AGP
David City/Hastings; Nexus AGP Manning/Mason City, Cargill Iowa
Falls, Poet Fairbank, Golden Grain); ambiguous multi-facility
towns (CPI Hastings incl. HQ, Minden, Hansen postal-Hastings;
Alliance Protection, Wright, Wilroads); no company listing found
(CPI Bloomington/Lewis; TGM Lovington/Neoga/Cadwell; Nexus
Denison/Harlan/Oelwein/Shellrock and MN Emmons/Lansing/Leroy/
Minnesota Lake/Rose Creek/Stacyville/Wells; Alliance
Bloom/Kinsley/Minneola/Sitka; Producer Ag
Albin/Elyria/Hilton/Hutch Commercial/KSF/Metcalf, Goessel
fuel-pumps only); unnumbered/rural-route/no-street listings
(TGM Champaign, Middlesworth; Alliance Centerview, Coldwater,
Haviland, Missler); proven street, coordinates unverified
(Producer Ag Canton Terminal, Liberty, Mayfield, Onaga, Rice
County Sterling, Sumner County Milan — company/MKC locations
pages give the street, Nominatim/place listing gave no verified
point). North Gower untouched, town-only. No merge or production
backfill without Adam's tap.

## Exact-address upgrade continuation run 2 (2026-12-26, branch-only)

Groups attempted: Mid Iowa Coop (21), Farmers Win Coop (18),
Johnston's Grain (18), fvc/Frenchman Valley Coop (16), AGP (15),
fmn (14), London Agricultural Commodities (14), frontier_coop (13)
= 129 attempted, 39 exact matched (Mid Iowa 3, Farmers Win 8,
Johnston's 0, FVC 5, AGP 13 rows over 10 plants, fmn 0, London Ag
4 via aliases to existing Mattice/Reesor/Tara entries, Frontier 6).
Registry 686 -> 717 (+31). Simulation against the Dec 26 queue:
106 matched = 64 previous run + 39 this run + 3 pre-existing
registry-ready; no unintended matches (North Chappell explicitly
denylisted so it cannot claim the Chappell elevator). Cumulative:
510 of 971 attempted, 256 exact matched in the upgrade, 254
hard-tail classified, 461 unattempted, 715 still without exact
before any merge/backfill. Local-search hit 429 after 28 lookups;
remainder used company location pages, place listings via web
search, address geocoding, and EPA TRI facility coordinates
(AGP Sergeant Bluff).

Hard tail this run (90): other-company delivery points (Mid Iowa
ADM/Cargill/POET/Shell Rock Soy; Farmers Win AGP/Valero/Viserion/
POET/SRSP; Frontier Green Plains/Norfolk Crush/Bunge/Sire);
Johnston's Grain is a brokerage (Calgary HQ, Welwyn office, Maple
Creek warehouse only) so all 18 board towns are other companies'
delivery points; fmn is the AgriCharts board with the company
dropped upstream, identity unproven for all 14 Ontario labels;
ambiguous multi-facility/HQ towns (Farmers Win Cresco East/West,
FVC Imperial HQ + McCook/Perry, Frontier Lincoln HQ + Silver
Creek East/West, London Ag Thamesville unproven Base Line
listing); no company listing found (Mid Iowa Buckeye/Klostermann/
State Center milling/enterprise names and processor points
Eddy/Jewell/Lincolnway/Pinelake/Sinclair, Midway own site with no
street found, Farmers Win Granger/Sumner/Homeland, FVC
Burns/Dix/Enders/Lodgepole/North Chappell/Oshkosh/Palisade,
Frontier Cook, London Ag Hallview/Munro/Alliston/Burford/Haley/
Seed Solutions); unnumbered/incomplete street or proven street
without verified coordinates (AGP Cowles/Fairfield, FVC
Culbertson/Venango). North Gower untouched, town-only. No merge
or production backfill without Adam's tap.

## Exact-address upgrade immediate batch (2026-12-26 12:16 EST, branch-only)

Adam: "more addresses now" — run ahead of the 12:35 scheduled
continuation. Groups attempted: farmers_cooperative_elevator (12),
five_star_coop (11), StateLine Coop (11), The Andersons (11),
bartlett_grain (11), centerra (11), central_farmers_coop (11),
cfs (11), Great Lakes Grain (10), mercer_landmark (10) = 109
attempted, 62 new exact matched (FCE 6, Five Star 4, StateLine 7,
Andersons 6, Bartlett 8 incl. Council Bluffs North/South via
street-guarded aliases, Centerra 8, Central Farmers 7, CFS 9,
Great Lakes 3 — Highgate new plus McGregor and Staffordville via
guarded aliases to existing South Essex/Straffordville entries,
Mercer 4). Great Lakes South Essex Grain was already
registry-match-ready before this batch and is not counted as new.
Registry 717 -> 777 (+60 entries). Simulation against the Dec 26
715-row queue: 66 matched = 62 new + South Essex pre-existing +
3 pre-existing registry-ready outside the target groups; no
unintended matches after denylisting Central Farmers Mt Vernon
(its wrong-state "New York" town field substring-matched the York
ND registry city). Cumulative: 619 of 971 attempted, 318 exact
matched in the upgrade, 300 hard-tail classified, 352 unattempted,
653 still without exact before any merge/backfill (715 - 62).
Local-search 429 after ~35 lookups (hard stop that provider);
remainder via company location/contact pages, web place listings,
and paced OSM/Nominatim geocoding of proven street addresses,
rejecting geocodes that resolved to the wrong town/street.

Hard tail this batch (46): other-company delivery points (FCE
ADM Mankato/Marshall, AGP Dawson, Granite Falls Energy, MN Soy
Brewster; Five Star Shell Rock Soy, AGP/GGE Mason City,
Christensen Farms, Valero Charles City; StateLine Emmetsburg-AGP);
HQ-only/ambiguous (Mercer Heartland Celina HQ, Heartland vs MPS
St Henry two board rows one proven address, Great Lakes
Chatham/Oungah combined label); no street address found (FCE
Minnesota Falls, Five Star Homeland/Reicks View Milling,
Andersons Dresden/Kintore, Centerra GSI-Brickyard/GSI-Hillcrest,
Central Farmers Mt Vernon/Springfield, Great Lakes
Grand Valley/Tupperville, Mercer Heartland Minster/St Anthony);
proven street, coordinates unverified or conflicting (StateLine
Blue Earth elevator geocode implausibly far south, Lakota, Marna
road-segment only; Andersons Mitchell/Norwich/Rannoch street
mismatch; Bartlett KC Fairfax/KCT/RR terminals identity unproven;
Centerra Volant; Central Farmers Freeman closed listing, Salem;
CFS Lewisville/Northfield; Great Lakes Harmony/Wheatley x2;
Mercer Latty Grain). North Gower untouched, town-only. No merge
or production backfill without Adam's tap.

## Exact-address upgrade Dec 26 12:35 scheduled batch (branch-only)

Continuation on `feature/exact-address-upgrade-dec26b`, stacking on
the unmerged immediate batch. Groups attempted: Farmward
Cooperative (10), Legacy Farmers (9), sunrise (9), wheaton_dumont
(8), CHS Illinois (8), green_plains (8), gold_eagle (7), Gold
Eagle Coop (7), Luckey Farmers (7) = 73 attempted, 49 new exact
matched (Farmward 9, Legacy 6, Sunrise 6, Wheaton Dumont 1, CHS
Illinois 6, Green Plains 8, gold_eagle 5, Gold Eagle Coop 5,
Luckey 3). Registry 777 -> 821 (+44 entries; Gold Eagle entries
serve both board variants). Simulation against the regenerated
715-row queue (CI run 51985440164, read-only): 115 matched = 63
immediate batch incl. South Essex + 49 new + 3 pre-existing
registry-ready (Arthur Beach, Ganaraska, Brownell); no unintended
matches after denylisting Legacy East/North Findlay (must not
claim the West Findlay facility) and aliasing Green Plains Mount
Vernon (wrong-state "New York" town field substring-matched the
York NE entry). Cumulative: 692 of 971 attempted, 367 exact
matched in the upgrade, 324 hard-tail classified, 279
unattempted, 604 still without exact before any merge/backfill
(715 - 111 branch-matched). Local-search paced at 5-8s intervals,
no 429 this run; remainder via company location pages, web place
listings, EPA TRI addresses, and paced OSM/Nominatim geocoding,
rejecting wrong-town geocodes. Queue-export workflow restored to
master version; diff vs master is registry/tests/docs only.

Hard tail this batch (24): HQ-only (Farmward Morgan, Legacy East
Findlay); no company listing found (Legacy North Findlay/Mt Cory,
Sunrise Clarksfield, Luckey Bascom/Britton/Haskins/Ida, CHS
Newark/Peru, Wheaton Dumont Rutland); ambiguous multi-facility
(Sunrise Crestline two adjacent listings, Sunrise South
Charleston two listings, Gold Eagle Clarion Main/North);
proven street, coordinates unverified (Gold Eagle Holmes
2150 Hancock Ave x2 board variants); combined/aggregate labels
(Wheaton Dumont Browns Valley/Sisseton, Graceville/Tenney, two
multi-town aggregates); other-company delivery points (Wheaton
Dumont AGP DLVD Aberdeen/Dawson). North Gower untouched,
town-only. No merge or production backfill without Adam's tap.

## Dec 26 immediate batch (Adam: run now, not 16:35)

Branch `feature/exact-address-upgrade-dec26c` from master `0fa05c2`
(GitHub snapshot merge on top of exact checkpoint `9062e8b`).
Attempted 99: the 6-groups (new_vision, Ag Plus, Dakota Mill &
Grain, gateway_fs, pro_ag), 5-groups (ag_valley, ALCIVIA, The
Arthur Companies), 4-groups (Ganaraska, west_con, central_united,
Cooperative Farmers Elevator, country_visions, Linn Coop),
3-groups (FAC, Alberta Agriculture, anthony_farmers_coop,
cardinal_ethanol), 2-groups (River Valley, Sunderland, al_corn,
Alliance Grain, DG Global, pilgrims, PRO Coop, Wheaton Grain),
plus 2 identity-proven UNKNOWN Ontario rows (Oakwood-Sunderland
Co-op Corn/Soybeans, same Oakwood elevator). New exact matched
64 rows (62 target + 2 Oakwood commodity); Arthur Beach and
Ganaraska Grain were pre-existing registry-match-ready. Registry
821 -> 882 (+61 entries; Cardinal Colwich entry serves both board
rows). Simulation vs the 715-row queue (CI run 51985440164):
178 matched = 64 new + 110 pre-existing town-centre-upgrade-ready
+ 4 registry-ready; no unintended matches after denylisting
Kempers (proven street 2161 Levee Rd Fults, coordinates
unverified — city+token would claim the Chalfin plant) and
aliasing Anthony Harper/Sharon (board name contains the company
town Anthony) and Gateway Pr Du Rocher / Arthur Pillsbury /
Al-Corn. Cumulative: 791 of 971 attempted, 433 exact matched in
the upgrade, 357 hard-tail classified, 180 unattempted (UNKNOWN
Ontario 125 identity-proven only, singles 52, North Gower 3
town-only), 538 still without exact before merge/backfill
(production still 709 exact). Local-search returned 429 after 9
lookups (hard stop that provider this run); remainder company
location pages, web place listings, paced OSM/Nominatim and US
Census geocoding of proven streets, wrong-town/street geocodes
rejected (ALCIVIA Four Corners Census matched County Road C/T,
not S — rejected).

Hard tail this batch (33): other-company delivery points
(new_vision ADM Mankato/CHS Fairmont/CHS Mankato/AGP Sheldon,
ag_valley AGP, west_con DLVD AGP Aberdeen/Dawson, FAC AGP
Manning, Linn ADM/Cargill Beans/Cargill Starch/Ingredion);
combined/aggregate labels (Pro Ag Eagle Bend/Eagle Bend West,
Alliance Anchor/Cropsey/Colfax, Alberta regional x3, west_con
company label); identity unproven (Ganaraska Grafton x3 — Greydafton
Grafton entry not claimed); proven street, coordinates unverified
(Gateway Kempers, Ag Valley Logan/Orleans, ALCIVIA Four Corners,
Arthur Anamoose, CFE Bigelow); no street found (Ag Plus Garrett —
Auburn listing not proven to be the Garrett site, ALCIVIA Hager
City new terminal, Country Visions Readfield, Wheaton
Connorsville road-only listing); ambiguous duplicate label
(Sunderland board row — grain elevator is Oakwood, head office
1 River St not assigned; Al-Corn Hcp product label not assigned
to the Claremont plant without proof). North Gower untouched,
town-only. No merge or production backfill without Adam's tap.

Dec 26 immediate batch 2 (singles + UNKNOWN Ontario, branch
feature/exact-address-upgrade-dec26d): attempted 177 (all 52
singles + 125 UNKNOWN Ontario; Oakwood-Sunderland x2 already
attempted last batch), 115 new exact matched (singles 39,
UNKNOWN 76), 62 hard-tail. Registry 882 -> 925 (+43 entries:
37 singles + Hallview Alliston, Andersons Mitchell, GLG Burford,
Dennis Jackson Dresden, Ondrejicka Exeter, GLG Wheatley).
UNKNOWN identity standard: Agricorp grain-dealer licence list
single elevator in town, or board name contains company
(Mitchell GLG/Thompsons, Chatham Ethanol, Port Colborne/Prescott
Transfer, Windsor Crusher, Toledo Elevator); commodity-suffixed
board aliases only. Multi-elevator towns (Aylmer, Blenheim,
Forest, Guelph, Hagersville, Listowel, London, Norwich,
Palmerston, Seaforth, Straffordville, Tavistock, Thamesville,
Trenton, Winchester, Woodstock), aggregates/combined
(Chatham/Oungah, Cargill ON), identity unproven (Amberly,
Hamilton Transfer, Park Hill/AGRIS mismatch, Putnam Sylvite
fertilizer site, Sunderland - Oakwood elevator vs 1 River St
head office vs Gowanlea licence) and proven-street/no-verified-
coordinates (Grand Valley GLG 152551 County Rd 5) stay
town-centre. Singles hard-tail: Ag Partners/Frontier Ag/Kanza
(no specific facility in label), Cargill/Putnam (no proven
facility; Sylvite Putnam is another company), GrainWiz/
Manitoba/Saskatchewan province averages, Keller ambiguous,
Ritzville Batum no numbered street, Superior Ag Princeton
Central 719 Harvest Lane and CGB Meekers Landing 1477 Meekers
Landing Rd proven streets with no verified coordinates
(Princeton North listing coords rejected), Thornton identity
unproven. Simulation vs 715-row queue: singles 39/52, UNKNOWN
76/125 new (78 incl. Oakwood), plus 6 already-attempted rows
newly matched (ADM Toledo, Andersons Mitchell Thompsons, GLG
Wheatley x2, LAC Hallview x2); no unintended matches.
Cumulative: 968 of 971 attempted, 548 exact matched in the
upgrade, 419 hard-tail classified, 3 unattempted (North Gower,
town-only by boundary). Production still 773 exact before
merge/backfill; expected ~894 after (773 + 115 + 6), audit
decides. No merge or production backfill without Adam's tap.

Hard-tail second pass run 1 (2026-12-26 17:35 EST hourly, branch
feature/exact-hard-tail-dec26, branch-only): North Gower exact
address now allowed as an ordinary source elsewhere (Adam Dec 26
16:23; homepage pools still exclude it — bid-regions
filterHomepageBids + its test unchanged, no web files touched).
North Gower Grains 2518 Lockhead Rd W (company site address,
Nominatim building geocode, place listing corroborates) matches
all 3 North Gower queue rows. Recoverable-first batch attempted
30 hard-tail facilities (proven street/no verified coords first):
recovered 18 facilities / 19 queue rows — POET Hanlontown,
Hudson, Laddonia, Lake Crystal, Leipsic, Marion, Mitchell, North
Manchester, Portland, Preston, Scotland (company/permit street,
place listing or Census/Nominatim geocode of that street);
Producer Ag Canton Terminal, Onaga, Rice County (Sterling),
Sumner County (Milan) via MKC locations page streets + Census
geocode; Gold Eagle Holmes 2150 Hancock Ave Clarion postal +
Census geocode (Clarion Main/North stay ambiguous, not claimed);
CGB Meekers Landing place listing; Evergreen FS McLean place
listing. Registry 925 -> 944 (+19 incl. North Gower). Simulation
vs regenerated 420-row production queue (CI run 52020206551,
read-only): 26 matched = 22 new rows (North Gower 3, Holmes 2,
POET 11, Producer Ag 4, McLean 1, Meekers Landing 1) + 4
pre-existing registry-ready (South Essex, Ganaraska, Beach,
Cameron); no unintended matches. Still hard-tail after this run
(12 facilities): Gateway Kempers (2161 Levee Rd, no verified
coords), Superior Ag Princeton Central (719 Harvest Lane, place
listing is County Rd 225 E — not proven same point), GLG Grand
Valley (152551 County Rd 5, no verified coords), Producer Ag
Liberty (no facility found) and Mayfield (Census matched
169 N Chicaskia Rd, not the listed 169 S Chickaskia — rejected),
CVA Daykin Milling/Howells Milling/Waco, Evergreen Polo (incl.
Bocker Ruff other-company row), Smithfield Bladenboro/Kinston/
Deep Run (no proven street/coords). Local-search 429 after 15
lookups (hard stop that provider); remainder company pages, web
place listings, paced Nominatim + US Census geocoding, wrong
street/town geocodes rejected. No merge/backfill/production
write without Adam's tap; retention execute 22:00 tonight not
raced (finished well before).

Hard-tail second pass run 2 (2026-12-26 18:35 EST hourly, same
branch, branch-only): ADM group (31 queue rows / 29 facilities)
plus Evergreen FS classification. Recovered 19 ADM queue rows via
18 new registry entries (944 -> 962): Curran 5848 Old Route 54
New Berlin postal (ADM Advantage page + Census geocode); Decatur
Corn Processing and Soy Processing both 4666 E Faries Pkwy — one
delivery site proven by ADM Advantage Decatur (CORN) page carrying
Decatur Soybean hours/schedules at that address plus EPA TRI
Decatur Complex (wet corn milling + soybean processing) same
address, Census geocode; Deerfield 17700 South T Highway (ADM
Advantage + MO licensed dealer list, place coords); Enola
83270 553rd Ave Norfolk postal, Hensler 2764 ND-200 ALT Center
postal (ADM Benson Quinn, ND PSC), Lloydminster AB 4805 62 Ave,
Oakland IL 10 N Teeter St, Panhandle 1330 Mile 42 Rd Hooker
postal, Snover 1337 Elevator St, St. Paul Elevator D 575 Drake St
(place listings tied to ADM Advantage location pages); Marshall
Corn Processing 400 W Erie Rd (City of Marshall contract + EPA
FRS, Census geocode) and Marshall South House 701 N 7th St (ADM
Advantage page, place coords) as two distinct plants with
street-pinned guarded aliases; Memphis 1795 Dock St (ADM
Advantage + Univ. of Tennessee elevator list, place coords);
New Madrid board row = 734 County Road 305 Marston postal
(Missouri DNR air permit, Census geocode, guarded alias); Ottawa
Lake MI 6801 E US 223 (Michigan DEQ inspection, Census geocode,
guarded alias so the shared "ottawa" token cannot also claim the
Ottawa IL entry); Ottawa IL (South) 1495 IL-71 place listing,
with Ottawa IL (North Side) denylisted so it cannot claim the
South pin; Valdosta 1841 Clay Road (Georgia EPD Title V permit +
EPA FRS, Census geocode); Vidalia 490 Vidalia Port Road (ADM
Advantage page, place coords; page notes Port of Vidalia owns,
Terral River Service operates, ADM lists it as its Vidalia
location). Simulation vs the same 420-row queue: 45 matched =
26 run-1 baseline + exactly the 19 intended ADM rows, no
unintended matches; validate_registry() == [].

Still hard-tail ADM (12 rows): Country Store KS (proven street
492 WW Road Copeland, KDHE cleanup record; Census/Nominatim/
place listings gave no verified coords — when coords land it
also needs guarded aliases so plain Copeland keeps 2502 US-56)
and Taylorville IL (proven street 1463 N Route 48, USDA AMS
FGIS list; no verified coords) — proven-street/no-coords pair.
No numbered street found: Carberry MB (legal land SE 1/4
30-10-14 WPM only), Laotto IN (licensed, no street), Leoti KS
(place listing "KS-25" unnumbered), Morris IL ("End of Calhoun
St" / North River Road unnumbered), Ottawa IL (North Side) (no
address found; South pin not claimed), State Line OK (identity/
location unproven), Watson SK (legal land NW 29-36-18 W2, PO box
only), Wisner NE (ADM elevator exists, no street; Wisner Farmers
Elevator LLC 1015 Railroad Ave is a different company, not used).
Structural other-company, never exact under ADM: Alvinston ON
(Bacres Grain owns/operates, ADM markets), Fremont NE (Lincoln
Premium Poultry) (Costco plant, ADM bid point named for it;
stays ambiguous/unmatched).

Evergreen FS (23 rows attempted for classification; McLean
recovered run 1, Polo/Bocker Ruff-Polo attempted run 1, excluded):
16 other-company delivery-point rows classified structural
never-exact under Evergreen FS — ADM-Hennepin, ADM-Morris,
ADM-Northern Crossing, ADM-Ottawa, Cargill-Spring Valley,
CGB-Albany, CGB-Dwight, CGB-Hennepin, CHS-Annawan/Patriot,
CHS-Elburn/Morris, CHS-Peru, CHS-Rochelle, Incobrasa (Gilman),
Marquis, Rock River-Sterling, Viserion-Savanna (prefix guard
already returns no candidates for all). Own-name rows Creston, Kentland, Lehigh, Lisbon
Center, Mazon, Ohio, Route 30 attempted: no proof any is an
Evergreen-owned facility — Evergreen's own grain locations are
Yuton/Holder/Arrowsmith/Towanda/McLean/Shirley and its grain
assets transferred to FS Grain 2026-09-01, so these read as FS
Grain network / other-operator delivery points; identity
unproven, still hard-tail, no pins guessed. No local-search 429
this run (9 paced lookups, all answered, logged); sources ADM
Advantage location pages, EPA TRI/FRS, state permits/inspections
(MO DNR, Michigan DEQ, Georgia EPD, KDHE), place listings, US
Census geocoding of proven streets. No merge/backfill/production
write without Adam's tap.

Dec 26 hard-tail second pass, run 3 (19:35 EST, branch-only):
attempted/classified 71 queue rows — ADM proven-street pair (2),
Central Valley Ag 19 (Daykin/Howells/Waco excluded, run 1),
Smithfield Grain 16 (Bladenboro/Kinston/Deep Run excluded, run 1),
Mid Iowa Coop 18, Nexus Cooperative 16. Recovered 12 queue rows /
12 registry entries (962 -> 974). Simulation vs the 420-row queue:
57 matched = 45 run-2 baseline + exactly the 12 intended rows, no
unintended; validate_registry() == []; tests 36 passed unpiped.
Local-search 429 on the Gresham lookup (hard stop that provider
this run, logged); remainder company/directory pages, place
listings, state permits, EPA-derived listings, US Census
geocoding. No merge/backfill/production write without Adam's tap.

Recovered: ADM Taylorville IL 1463 N IL-48 (place listing coords;
street corroborated by USDA AMS FGIS 1463 N Route 48 from run 2).
Smithfield Clinton NC 202 Westover Road (NC DEQ permit for MB
Grain LLC dba Smithfield Grain - Clinton; Census exact geocode).
Mid Iowa acquired milling sites, phone-matched place listings:
Buckeye 402 Market St, State Center 408 3rd St NW (Mid-State
Milling, acquired Feb 2026), Klostermann 2998 197th St Earlville
postal (guarded alias; Klostermann Brothers acquired). Nexus
single-site towns from the company location list / MGFA Directory
2026, Census exact geocode or place listing: Denison IA 1023 5th
Ave S, Emmons MN 248 State St E, Harlan IA 2008 6th St, Lansing
MN 53872 270th St, Le Roy MN 108 S Everett St (board "Leroy",
guarded alias), Oelwein IA 18862 60th St, Rose Creek MN 100
Railway St SW.

Still hard-tail, non-structural (26 rows): ADM Country Store KS
(proven street 492 WW Road Copeland, KDHE record; Census/Nominatim
no match, no place listing — plain Copeland 2502 US-56 is a
different facility, not used). Central Valley Ag: East Hub
(proven street 1007 County Road O Oakland NE, no verified coords;
Census matched wrong county roads only), Gresham (two CVA sites
2317 NE-69 fueling / 500 Depot St, grain site unproven), Monroe
(two sites 36262 Highway 22 / 158 Webster St, shuttle elevator
address unproven), Stromsburg (201 Main St is the fueling site,
grain facility unproven). Smithfield: Mount Olive (EPA street 191
Country Road geocodes only to Country Club Road — mismatch
rejected), LaGrange (EPA street Willie Measley Road unnumbered),
Hamer SC (place coords, no street), Bentonville, Clarkton,
Creswell (Lake Phelps Grain is another company, not used),
Darlington, Jones County, Lake City, Lapaz, Nichols, Petersburg,
Red Springs, Walstonburg, Warsaw (no proven numbered street;
Warsaw permit addresses read as office/contact). Mid Iowa: Midway
(own location, no numbered street), Sinclair (32746 Sinclair Ave
Parkersburg proven, but Mid-Iowa holds only a minority stake —
ownership/identity unproven, not pinned). Nexus: Minnesota Lake
(715 State Hwy 22, no geocode match; PO box rejected), Stacyville
(two Nexus sites 615 Union / 308 N Broad St lumber, grain site
unproven — lumber pin not used), Wells (390 First Street NE
geocodes only as 390 1st Ave NE — mismatch rejected), Shellrock
(no Nexus facility proven; POET/Shell Rock Soy Processing town).

Structural never-exact under the board company, classified once
(33 rows): Central Valley Ag other-company delivery points ADM
Columbus/Fremont/Lincoln, AGP Sergeant Bluff, Bunge Council
Bluffs, Cargill Albion/Blair/Sioux City, Husker Ag Plainview, MG
Waldbaum Bloomfield/Wakefield, Norfolk Crush, Sandhills
Renewable Atkinson, Siouxland Ethanol, Plymouth Energy-Merrill
(15). Mid Iowa: ADM Cedar Rapids/DSM, Cargill Cedar Rapids/Iowa
Falls/Starch, POET Fairbank/Iowa Falls/Shell Rock, Shell Rock Soy
Processing, Lincolnway (Lincolnway Energy ethanol, Nevada),
Pinelake (Innovative Ag Pine Lake, Steamboat Rock), Eddy
(Cargill Eddyville), Jewell (Central Iowa Coop) (13). Nexus: AGP
Manning/Mason City, Cargill Iowa Falls, Poet Fairbank, Golden
Grain (Golden Grain Energy, Mason City) (5). Prefix guard already
returns no candidates for the ADM/AGP/Bunge/Cargill/Husker Ag/MG
Waldbaum/Norfolk Crush/Plymouth Energy/Sandhills Renewable/
Siouxland Ethanol/POET rows; the rest are documentary
classifications, simulation shows no unintended matches.

### Dec 26 hard-tail second pass, run 4 (Alliance / Producer Ag /
Farmers Win / Five Star / Frontier / Cooperative Producers)

Attempted 49 queue rows, recovered 8 (registry 974 -> 982):
Alliance Ag & Grain Coldwater 207 W 4th St, Haviland 108 Mulberry
St, Protection 108 W Chestnut St, Wilroads 11769 Lariat Way
(Dodge City postal), Wright 10881 Main St (2020 Kansas license
list identity + company pages; place-listing/Census coords);
Farmers Win Coop Cresco 120 5th St SW (second Cresco site is a
garden centre) and Sumner 1502 W 1st St (predecessor-name listing,
farmerswin.com website); Cooperative Producers Minden 815 N
Brown Ave (CPI-listed main site; 1350 Industrial Dr second site
not used).

Still hard-tail, non-structural (21): Alliance Bloom (Minneola
Coop elevator in 2020 list, current Alliance ownership unproven),
Centerview (Alliance identity proven, no numbered street),
Kinsley (identity unproven), Minneola (501 W Front St is the auto
service center; grain main elevator 500 W Front St was Minneola
Coop, ownership unproven — not pinned), Missler (place coords, no
numbered street; reverse-geocode road not sufficient), Sitka
(identity proven, no numbered street). Producer Ag Albin/KSF/
Metcalf (identity unproven), Elyria/Hilton (Team Marketing
Alliance elevators, no numbered street, not on MKC locations
page), Goessel (700 Centennial Dr labelled fuel pumps only),
Hutch Commercial Elv (specific Hutchinson facility unproven).
Farmers Win Granger (Florenceville/Granger MN border site proven,
no numbered street). Frontier Cook (own licensed warehouse, no
numbered street), Lincoln (own bid point, only HQ/office addresses
proven — rejected), Silver Creek (East 3221 35th Road and West
916 Hwy 30 both own elevators; single board bid point unassigned,
ambiguous). CPI Bloomington (1445 Chestnut St proven street, no
verified coords), Hansen (10445 N Apple Ave Hastings linkage is
geography only; a Hastings-city entry would claim the CPI Hastings
board row — not pinned), Hastings (ambiguous multi-site/HQ),
Lewis (bid point, no facility address found).

Structural never-exact under the board company, classified once
(20 rows): Farmers Win AGP Mason City, Homeland (Homeland Energy),
Valero, Viserion, POET Fairbank, POET Shell Rock, SRSP (Shell Rock
Soy Processing) (7). Five Star Homeland, Reicks View Milling
(Reicks View Farms' own feed mill), Shell Rock Soy Processing,
AGP Mason City, Christensen Farms FC, GGE Mason City (Golden
Grain Energy), Valero Charles City (7). Frontier Green Plains CC,
Norfolk Crush, Bunge CB, Sire CB (Frontier's own bid sheet lists
these under Terminal Direct Bids) (4). CPI AGP David City, AGP
Hastings (2). Other companies' addresses deliberately not
recovered for these rows.

### Dec 26 hard-tail second pass, run 7 (FVC / London Ag / Wheaton
Dumont / FCE / Mercer / TGM)

Attempted/classified 43 queue rows, recovered 18 (registry
982 -> 995, +13 entries, 5 alias-only): Mercer Landmark all 6
from the company locations page, Census-geocoded — Heartland
Celina 417 W Market St (grain dump; corporate office 426 W
Market is separate), Heartland Minster 292 W Fourth St,
Heartland St Anthony 5458 State Route 49 Fort Recovery,
Heartland St Henry 281 W Main St, MPS Feed St Henry 2930
State Route 118 (two grain-receiving St Henry sites,
street-guarded aliases), Latty Grain 14260 State Route 613
Paulding. FVC Burns WY 419 Coop Rd (Panhandle Coop site),
Palisade 102 N Dean St, Venango 31090 Highway 23 (place
listings). London Ag partner rows: Alliston = Hallview Farms,
Burford and LAC-Haley = Haley's Elevator Burford (50 Fairfield
Rd; Central Ontario FS/GLG acquisition Jul 2026), Seed
Solutions x2 = Lansdowne licensed elevator affiliated with
LAC, LAC-Thamesville 13205 Base Line (LAC-owned site, place
listing). TGM Champaign 3515 N Staley Road (company location
page, Census). FCE Minnesota Falls 11091 840th Ave (Sacred
Heart postal, place listing). Wheaton-Dumont Rutland ND
105 Front St W (company location list, Census).

Still hard-tail (25): structural never-exact classified once
(9): FCE ADM Mankato/Marshall, AGP Dawson, Granite Falls
Energy, MN Soy Brewster (5); Wheaton-Dumont AGP delivered
Aberdeen/Dawson (2) and two multi-town aggregate labels (2).
Combined/ambiguous (3): Wheaton-Dumont Browns Valley/Sisseton
and Graceville/Tenney (two proven facilities each, one board
bid point), FVC McCook/Perry (two sites). Proven street, no
verified coords (2): FVC Culbertson Shuttle 37252 US Hwy 34
(company page; two Culbertson listings disagree on the point),
TGM Neoga 397 S Locust St (company location list; Census/
Nominatim no match). No numbered street / identity unproven
(11): FVC Dix (own elevator, only Farmers Elevator Co
100 Spruce St found, linkage unproven), Enders (Pioneer and
1st Street, unnumbered), Imperial (HQ 202 Broadway, agronomy
101 Douglas, gas station 103 W 3rd — grain street unproven),
Lodgepole and Oshkosh (own elevators, no street found), North
Chappell (separate board site, denylisted); London Ag Munro
x2 (Munro Farms Inwood alias target, no address found); TGM
Cadwell (identity unproven, possible Arthur site), Lovington
(own facility, no street found), Middlesworth (RR 4 Box 64B
rural route only).

### Dec 27 hard-tail second pass, run 8 (smaller groups)

Attempted/classified 49 queue rows (Great Lakes 4, StateLine 4,
Central Farmers 4, Linn 4, Luckey 4, Andersons 4, new_vision 4,
Ganaraska 3, west_con 3, ag_valley 3, Bartlett 3, Centerra 3,
Legacy 3, Sunrise 3), recovered 14 rows / 14 entries (registry
995 -> 1009): Sunrise Clarksfield Grain 1981 Fitchville River Rd
Wakeman, Crestline Grain 2155 State Route 598 Galion (agronomy
3000 W Bucyrus is separate), South Charleston Grain 21 Woodward
St (agronomy Huntington Rd separate) — company location list;
Legacy Mt Cory 400 S Main St; Central Farmers Salem elevator
320 Rutan Ave; StateLine Blue Earth elevator 34125 110th St
(office 407 S Grove separate) and Marna 8335 430th Ave, both
Blue Earth postal, street-guarded aliases; Andersons Rannoch
1833 Perth Rd 163, Norwich 345539 Quaker St; Bartlett KC
Fairfax 940 Kindelberger Rd, KCT 5801 NE Birmingham Rd, River
Rail 1310 Fairfax Trafficway — three distinct terminals,
street-guarded aliases; Ag Valley Orleans 10876 US Hwy 136;
Centerra Volant 193 Black Rd. Simulation vs 420-row queue:
97 matched = 83 baseline + exactly 14 intended, no unintended.

Still hard-tail (35): structural never-exact classified once
(12): Linn ADM/Cargill Beans/Cargill Starch/Ingredion (4),
new_vision ADM Mankato/CHS Fairmont/CHS Mankato/AGP Sheldon
(4), west_con DLVD AGP Aberdeen/Dawson (2), ag_valley AGP (1),
StateLine Emmetsburg-AGP (1). Combined label (1): Great Lakes
Chatham/Oungah. Identity unproven / no numbered street /
proven street no verified coords (22): Great Lakes Grand
Valley (152551 County Rd 5, geocode still fails), Harmony,
Tupperville (AGRIS branch, no street; LAC Tupperville alias not
claimed); StateLine Lakota (own elevator, no street found);
Central Farmers Freeman (600 US-81 listing permanently closed),
Mt Vernon (Railroad St unnumbered, Farmers Elevator Co of Mt
Vernon identity), Springfield (no street); Luckey Bascom
(Bascom Elevator & Supply 6100 W Poplar linkage unproven),
Britton, Haskins, Ida (Ida/Mid-Wood merger sites, no street
proven); Andersons Dresden, Kintore (no street found);
Ganaraska Grafton x3 (Greydafton linkage unproven, Port Hope
main site not assigned); west_con company label; Ag Valley
Logan (Stapleton/Logan County linkage unproven); Centerra
GSI-Brickyard, GSI-Hillcrest (no facility identity found);
Legacy East Findlay (main office 6566 County Rd 236, grain
site unproven, denylisted), North Findlay (denylisted).

### Dec 27 hard-tail second pass, run 9 (Johnston's / fmn / UNKNOWN / small groups)

Attempted/classified 118 queue rows (Johnston's Grain 18, fmn 14,
UNKNOWN/no-company 55, remaining small 2/1 groups 31), recovered
8 rows / 8 entries (registry 1009 -> 1017): AGP Cowles 260 Cowles
Main St (phone-matched place listing, Nominatim/Census agree);
ALCIVIA Hager City Grain N1464 770th St, Trenton postal (place
listing, grain/rail offerings); CFS Lewisville Grain 305 S Pv St
and Northfield Grain 1600 Hwy 3 S (company locations page;
Northfield 1500 office/agronomy separate, Census geocode); CHS
Newark 203 N Johnson St (place listing) and Peru Market Street
Terminal 2830 West Market Street (IL fire marshal facility
address, Census); CFE Bigelow 27884 340th St (place listing,
phone matches location manager, agronomy 1st Ave separate);
Country Visions Readfield E9123 Mill Rd, Caledonia township
(place listing, WI DOR business location agrees). Simulation vs
420-row queue: 105 matched = 97 baseline + exactly 8 intended, no
unintended.

Still hard-tail (110): structural never-exact classified once —
Johnston's Grain all 18 (brokerage: Calgary head office, Welwyn
office, Maple Creek warehouse only per company site; board towns
are other companies' delivery points, Moosomin warehouse mention
has no grain-receiving address proven); regional/province
averages 6 (Alberta x3, Quebec, Manitoba, Saskatchewan);
FAC AGP Manning (other-company delivery point); combined labels
(Alliance Anchor/Cropsey/Colfax, Pro Ag Eagle Bend/Eagle Bend
West, Chatham/Oungah x3, Cargill ON x2). Identity unproven —
fmn all 14 (AgriCharts board, company dropped upstream; Ontario
town labels overlap UNKNOWN commodity rows, not assigned to the
known elevators in those towns); UNKNOWN multi-elevator towns
(Aylmer, Blenheim, Forest, Guelph, Hagersville, Listowel, London,
Norwich, Palmerston, Seaforth, Straffordville, Tavistock,
Thamesville, Trenton, Winchester, Woodstock commodity pairs),
Amberly, Hamilton Transfer x2, Park Hill (AGRIS mismatch),
Putnam (Sylvite fertilizer site is another company), Sunderland
x4 (Oakwood elevator vs 1 River St head office, bulk grain
delivered from Oakwood per company page — board label not
assigned); small-group identity/no-street (Arthur Anamoose,
Ag Partners/Frontier Ag/Kanza company labels, Ag Plus Garrett
(Auburn site not proven Garrett), Al-Corn Hcp, Keller,
Parkhill Grain/AGRIS, Ritzville Batum unnumbered, Thornton,
Wheaton Connorsville road-only, Farmward Morgan HQ-only —
711 Front St W is headquarters, Morgan not in outlet list).
Ambiguous multi-facility: Gold Eagle Clarion x2 (221 4th Ave NW
and 1300 1st Ave SE both own sites, Main/North unassigned).
Proven street, no verified coordinates: AGP Fairfield (source
street truncated "201 W 2", direction unproven), Superior Ag
Princeton Central 719 Harvest Lane (geocoders no match, County
Rd 225 E listing phone differs), Gateway Kempers 2161 Levee Rd
Fults (geocoders still no match), Great Lakes Grand Valley
152551 County Rd 5 (UNKNOWN Grand Valley pair, geocode fails),
ALCIVIA Four Corners (no facility listing found).

### Dec 27 third pass (Adam: "More addresses", branch-only)

Production queue regenerated read-only (CI run 52183982246, ops
branch ops/queue-exact-more-dec27 workflow-only, do not merge):
1,856 = 995 exact / 608 town-centre / 253 pending; 542 aggregates
excluded; queue 319 (297 town-centre-no-exact + 15 town-ready +
4 registry-ready + 2 ambiguous + 1 failed).

Recovered 51 queue rows in simulation, registry 1017 -> 1053
(+36 entries): Smithfield 18 + ADM 6 (Farmbucks/company pages;
Bladenboro/Kinston two sites street-pinned, Ottawa North/South
street-pinned, Country Store place pin), coops 11 (Nexus
Minnesota Lake/Stacyville/Wells, Producer Ag Mayfield, FVC
Culbertson Shuttle, Alliance Kinsley/Minneola/Missler, CPI
Hansen/Hastings street-pinned, Frontier Cook), Ontario 13 rows
(bare fmn single-elevator aliases Amberly/Cardinal/Exeter/
Hagersville/Port Colborne/Prescott + commodity rows, new GLG
Grand Valley entry + GLG Grand Valley row), plus 3 registry-ready
rows stranded pending/unresolvable (South Essex, Ganaraska,
Beach) via backfill fix: unresolvable no-coordinate rows are now
rescanned so a later registry entry upgrades them. Combined
label Almena Cameron Ridgeland denylisted (was substring-matching
Cameron alone; audit registry-ready count was really 3, not 4).

Still hard-tail 268 queue rows: structural other-company/
brokerage/aggregate/combined, multi-elevator Ontario towns,
identity unproven, proven street/no verified coords (CPI
Bloomington, Alliance Bloom, Producer Ag Liberty, TGM Neoga,
Gateway Kempers, Superior Princeton Central, AGP Fairfield),
ambiguous multi-site (Silver Creek, Clarion, Mount Olive).
Simulation vs 319-row queue: exactly 51 intended matched, no
unintended. Tests 36 passed unpiped. North Gower homepage
exclusion untouched, no web files. Merge/backfill only on Adam
tap; expected ~1046 exact after merge + backfill (995 + 51),
production audit decides.

### Dec 27 fourth pass (Adam: "More address indexing", branch-only)

Production after third-pass merge/backfill: 1,046 exact / 562
town-centre / 248 pending of 1,856; 268 hard-tail queue rows.
Recovered 35 queue rows in simulation vs the Dec 27 queue,
registry 1053 -> 1085 (+32 entries): FS Grain 8 (Evergreen FS
board; Creston/Kentland/Lehigh/Lisbon Center/Mazon/Ohio/Polo/
Route 30, postal towns differ, guarded aliases), Central Valley
Ag 5 (Gresham/Monroe/Stromsburg/Waco/East Hub), Mid Iowa own
sites 2 (Midway, Sinclair; Eddy/Jewell/Lincolnway/Pinelake are
other-company delivery points, stay structural), Producer Ag 2
(Albin OK, Elyria), FVC 3 (Dix/Enders/McCook-Perry), Alliance
Bloom, CPI Lewis, TGM 3 (Cadwell/Lovington/Neoga), Luckey 3
(Bascom/Haskins/Ida), ADM Alvinston (Bacres site, guarded alias)
+ Watson SK, Great Lakes Harmony/Tupperville, Ganaraska Grafton
x3 (Port Hope address). Johnston's Grain 18 rows proven
brokerage FOB-farm seller locations, not facilities -- no
entries, never exact. Excluded caveats: Goessel fuel pumps,
Imperial HQ, Lodgepole convenience, Liberty/Bloomington
street-level geocodes, Metcalf permanently-closed listing.
Simulation: exactly 35 intended matched, 233 queue rows remain,
no unintended. Tests 36 passed unpiped. North Gower homepage
exclusion untouched, no web files. Merge/backfill only on Adam
tap; expected ~1081 exact after merge + backfill (1046 + 35),
production audit decides.

### Dec 27 fifth pass (Adam: "Keep going", branch-only stacking)

Stacked on fourth pass (`feature/exact-address-pass5-dec27` on
`feature/exact-address-pass4-dec27` @ 2076578, neither merged).
Recovered 20 queue rows in simulation vs the Dec 27 queue
(233 -> 213 remain), registry 1085 -> 1104 (+19 entries):
Central Farmers Freeman/Mt Vernon/Springfield (Mt Vernon
denylist removed, merger proven), Alliance Centerview,
StateLine Lakota, Ag Valley Logan, TGM Middlesworth
(street-pinned vs Shelbyville), LAC Munro x2, Ag Plus Garrett,
AGP Fairfield, ALCIVIA Four Corners, Gateway Kempers
(denylist removed, coords now verified), Superior Princeton
Central, Thornton (North Iowa Coop), Wheaton Connorsville
(Boyceville WI), Producer Ag Metcalf, CPI Bloomington,
CVA Daykin/Howells Milling. Ontario UNKNOWN/fmn multi-elevator
towns rechecked against the Agricorp licence list: still
identity-unproven, none added. Skipped as ambiguous plain
labels: Frontier Silver Creek (East/West), Gold Eagle Clarion
(Main/North). Still no proven street/coords: FVC
Imperial/Lodgepole/North Chappell/Oshkosh, Alliance Sitka,
Luckey Britton, Arthur Anamoose (street proven, no coords),
Smithfield Mount Olive/Red Springs, Andersons Dresden/Kintore,
Ritzville Batum, Producer Ag Goessel/Hilton/Hutch/KSF/Liberty,
Frontier Lincoln, ADM Laotto/State Line, Nexus Shellrock,
Farmers Win Granger. Remaining 213 are mostly structural
(other-company/brokerage/aggregate/combined/multi-elevator
Ontario). Simulation: exactly 20 intended matched, no
unintended; validate_registry() == []. Merge/backfill only on
Adam tap; expected ~1101 exact after fourth+fifth merge +
backfill (1046 + 35 + 20), production audit decides.
