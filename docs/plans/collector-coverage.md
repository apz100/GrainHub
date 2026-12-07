# GrainHub Collector Coverage — Snapshot as of Cycle 39 (2026-11-19)

**Corrected 2026-12-07:** registry verified at **176 adapters,
156 toggle-enabled, 20 off** (`app/services/source_registry.py` +
`[sources]` toggles; only an explicit `false` disables). The +4
since the 2026-12-06 correction is the Farmbucks blocked-4 batch
(branch `feature/farmbucks-blocked-4`, not yet merged): Frenchman
Valley Coop (Barchart Marketplace board, 87 rows, 17 NE/WY
locations), Country Visions Cooperative (modern DTN
content-services widget, 65 rows, 10 WI locations), Ursa Farmers
Coop (DTN AgHost portal, 9 Corn rows, Meyer IL default location)
and Michael Foods (DTN AgHost portal, 3 Corn rows, Wakefield NE
default location). All four are Playwright renders (180s timeout),
verified live 2026-12-07 via a rendered dump (GitHub Actions run
47747756822) — the Ursa run renders `cmid=all` (Corn + Soybeans +
Wheat) and is still to be confirmed live at the adapter level.
Adam relaxed the own-domain adapter rule for these boards
2026-12-05, so their third-party-hosted data (Barchart, DTN) is
collected from the companies' own public boards. Currency: all
four state USD per row (US locations, country rule; no currency
label observed on any board).

**Corrected 2026-12-06:** registry verified at **172 adapters,
152 toggle-enabled, 20 off** (`app/services/source_registry.py` +
`[sources]` toggles). The +5 since the 2026-11-30 correction is
the more-sources boards batch (branch `feature/more-sources-boards`,
not yet merged): Marquis Energy + Dakota Mill & Grain (AgriCharts
cashbids embeds, 5 and 71 rows), Nexus Cooperative (static HTML
tables, 648 rows, 36 locations), Farmers Cooperative Society
(first real Playwright render in `us_dtn_source`, modern DTN
content-services widget) and Cargill Ag Alberta (Playwright render
of the Akamai-guarded location page, Barchart data). Adam relaxed
the own-domain adapter rule for these six boards 2026-12-05, so
their third-party-hosted data (AgriCharts, StoneX, DTN, Barchart,
Bushel) is collected from the companies' own public boards; the
sixth board, Winchester/Wheaton, needed no new adapter (already
registered, Bushel, re-verified live 2026-12-06: 8 + 4 rows).
Marquis, Dakota Mill, Nexus and Winchester verified live
2026-12-06; FCS and Cargill verified in a real browser 2026-12-05
with a GitHub Actions run pending (this VM's Chromium cannot reach
any external site). LAC was disabled 2026-12-05 (87 consecutive
failures), so before this batch the registry stood at 167 / 148 /
19. Currency: Marquis / Dakota Mill / Nexus / FCS state USD per
row; Cargill states no currency and takes CAD by the country rule
(Alberta, Canada).

**Corrected 2026-11-30:** registry verified at **167 adapters,
149 toggle-enabled, 18 off** (`app/services/source_registry.py` +
`[sources]` toggles). The +27 since the 2026-11-29 correction is
the AMS Market News batch (branch `feature/ams-pdf-adapter`, not
yet merged): 27 daily state grain bid reports fetched as public
PDFs from ams.usda.gov and parsed by `ams_source.py` (pypdf,
layout mode). All 27 verified live 2026-11-30, **734 regional
averages** in total (Nov 23–27 editions; California's latest was
Nov 19). They are NOT per-elevator bid boards: they emit
price_kind "regional_average" (migration 0024), like
GrainWiz/PDQ. The authenticated v1.2 JSON API is NOT used — it
needs the key as HTTP Basic base64(key:), which the credential
flow cannot produce; the PDFs need no auth at all. Live count is
TBD pending the next poll (the per-adapter table below does not
yet list the 27 AMS adapters).

**Corrected 2026-11-29:** registry verified at **140 adapters,
122 toggle-enabled, 18 off** (`app/services/source_registry.py` +
`[sources]` toggles). The +8 since the 2026-11-28 correction is
the beyond-Farmbucks top 10 (+5: Scoular, CPI, Arthur, Big River,
Ritzville — merged 2026-11-29) and the Quebec + Prairies top 3
(+3: Johnston's Grain, GrainWiz, PDQ — branch
`feature/quebec-prairies-top3`, not yet merged). The 3 new ones
are NOT per-elevator bid boards: Johnston's emits price_kind
"trade", GrainWiz/PDQ emit "regional_average" (migration 0024).
Live count is TBD pending the next poll.
Family rows for cashbids embed, writeBidRow and Bushel were
corrected to the live registry (plus a `luckey_source` row); their
Status live is TBD for the same reason, and the per-adapter table
now includes the 12 Farmbucks adapters seeded Nov 27–28. Other
rows remain Cycle-39 observations as labelled.

**Corrected 2026-11-28:** registry verified at **132 adapters,
114 toggle-enabled, 18 off** (`app/services/source_registry.py` +
`[sources]` toggles). Live count is TBD pending the next poll.
Family rows for cashbids embed, writeBidRow and Bushel were
corrected to the live registry (plus a `luckey_source` row); their
Status live is TBD for the same reason, and the per-adapter table
now includes the 12 Farmbucks adapters seeded Nov 27–28. Other
rows remain Cycle-39 observations as labelled.

**Corrected in Cycle 40 (2026-11-19):** the `andersons` adapter was
toggled OFF (`andersons = false` in `[sources]`) at Adam's request —
Barchart/DTN is parked, do not probe the legacy DTN host — so the
headline is now **101 toggle-enabled / 18 off** (was 102 / 17). The
`collwest` row note and open item 1 are also corrected: `collwest`
has an explicit toggle (`collwest = true`) and the `[us]` disabled
entry is a record by design, not a mismatch. See open items 1–2.

One-page snapshot of every price-source adapter in the FastAPI
registry: what it is, whether its `[sources]` toggle is on, when it
was last verified live, and how many rows it returned then. Row
counts are **at last check, not live prices** — no prices appear in
this document.

**How it was built:** the per-adapter table below was generated by a
script (`/tmp/cycle39_coverage.py`, not kept in the repo) that reads
the live registry (`app/services/source_registry.py`, 167 adapters
as of the 2026-11-30 correction)
and the real toggle loader (`app/services/source_toggles.py`), and
merges a hand-compiled last-verified map drawn from the cycle
reports (Cycles 1–39) and the price-source catalogue. The script
asserts every adapter is in the map — nothing is silently guessed.
"Last verified" means the last cycle that called the adapter (or
its page/proxy) live with one polite GET and recorded the row
count; "Cycle 1" means the Cycle 1 pilot work, not re-verified
since.

**Status vocabulary:** `live` — returned rows at last check.
`stale-watch` — returned rows, but the widget header was one day
behind (exemption list for any future freshness gate; count
unchanged). `closed` — verified to return nothing, toggled off.
`off` — toggle off or stub, never returns rows on schedule.
`pending` — never live-verified; needs a browser render check or
a decision first.

**Headline numbers (corrected 2026-12-06):**
172 adapters; 153 toggle-enabled (seedable); 19 toggled off
(13 DTN via `us_dtn_source` — FCS is now enabled in playwright
mode — plus `andersons`, `bunge`, `lac`, `mapleview`,
`heartland_coop`, `mulvane_coop`). Live count is TBD pending the
next poll. (Corrected 2026-11-30: 167 adapters; 149
toggle-enabled; 18 off. Corrected 2026-11-29: 140 adapters; 122
toggle-enabled; 18 off. Corrected 2026-11-28: 132 adapters; 114
toggle-enabled; 18 off. Cycle 39 snapshot, corrected Cycle 40:
119 adapters; 101 toggle-enabled; 18 off. Of the 101 enabled, 88
were `live` at last check, 5 `stale-watch`, 8 Ontario Playwright
collectors verified in Cycle 1 only.) The `andersons` adapter
targets a legacy DTN host, was never re-verified, and is now
toggled OFF — parked 2026-11-19 at Adam's request; do not probe
that host. The `north_gower` adapter is listed below as one
ordinary adapter among the 167 — public prices only, no special
treatment.

## Coverage by family (as of Cycle 39)

| Family | Adapters | Toggle-enabled | Status live |
|---|---:|---:|---:|
| AgriCharts cashbids embed | 23 | 23 | TBD |
| AgriCharts writeBidRow | 14 | 12 | TBD |
| AMS state grain bid reports (PDF) | 27 | 27 | 27 |
| Bushel `.cbmod` | 65 | 65 | TBD |
| DTN (JS-only) | 14 | 1 | TBD |
| Nexus static tables | 1 | 1 | TBD |
| Cargill Playwright generic | 1 | 1 | TBD |
| USDA mirror | 2 | 2 | 2 |
| agricharts_source | 1 | 1 | 0 |
| andersons_source | 1 | 0 | 0 |
| bunge_source | 1 | 0 | 0 |
| collwest_source | 1 | 1 | 1 |
| dg_global_source | 1 | 1 | 0 |
| fmn_source | 1 | 1 | 1 |
| ganaraska_source | 1 | 1 | 0 |
| glg_source | 1 | 1 | 0 |
| hensall_source | 1 | 1 | 0 |
| lac_source | 1 | 1 | 0 |
| luckey_source | 1 | 1 | TBD |
| mae_mart_source | 1 | 1 | 1 |
| mapleview_source | 1 | 0 | 0 |
| north_gower_source | 1 | 1 | 1 |
| snobelen_source | 1 | 1 | 0 |
| wanstead_source | 1 | 1 | 0 |
| wpdatatables_source | 1 | 1 | 1 |

## Per-adapter table

| Adapter | Family | Toggle | Last verified | Rows | Status | Note |
|---|---|---|---|---:|---|---|
| `ace_ethanol` | Bushel `.cbmod` | on | Cycle 33 | 11 | live |  |
| `ag_partners` | DTN (JS-only) | OFF | Cycle — |  | pending | JS-only (modern DTN widget); render check pending |
| `ag_plus` | AgriCharts writeBidRow | on | Cycle 36 | 36 | live |  |
| `ag_state` | AgriCharts cashbids embed | on | Cycle 35 | 11 | live | groups by commodity; location from location_name |
| `agp` | Bushel `.cbmod` | on | Cycle 33 | 8 | live | serves Aberdeen, SD since Cycle 33 (was Chester, NE) |
| `agricharts` | agricharts_source | on | Cycle 1 |  | pending | Ontario Playwright collector (pilot seed); not re-verified since Cycle 1 |
| `agtegra` | AgriCharts cashbids embed | on | Cycle 35 | 8 | live |  |
| `al_corn` | DTN (JS-only) | OFF | Cycle — |  | pending | classic inline CashBidTable — check first (Playwright) |
| `alcivia` | AgriCharts cashbids embed | on | Cycle 35 | 181 | live |  |
| `alliance_grain` | Bushel `.cbmod` | on | Cycle 34 | 10 | live | serves Anchor/Cropsey/Colfax since Cycle 34 (was Gibson City) |
| `allied_cooperative` | DTN (JS-only) | OFF | Cycle — |  | pending | JS-only (modern DTN widget); render check pending |
| `almota` | Bushel `.cbmod` | on | Cycle 37 | 12 | stale-watch | header Nov 18, one day stale (since Cycle 31) |
| `andersons` | andersons_source | OFF | Cycle — |  | off | PARKED 2026-11-19 at Adam's request: toggled off in Cycle 40; targets the legacy DTN API host (dtn-api.andersonscanada.com), not the current GRAINweb site; current site tables are Barchart-licensed (Cycle 16) and are NOT what this adapter reads; do not probe the DTN host; probe-list entry removed Cycle 40 |
| `anthony_farmers_coop` | AgriCharts writeBidRow | on | Cycle 36 | 9 | live |  |
| `aurora_coop` | DTN (JS-only) | OFF | Cycle — |  | pending | JS-only (modern DTN widget); render check pending |
| `brubaker_grain` | DTN (JS-only) | OFF | Cycle — |  | pending | JS-only; render check pending |
| `bunge` | bunge_source | OFF | Cycle — |  | off | do-not-add (locations archive) |
| `cameron_coop` | Bushel `.cbmod` | on | Cycle 37 | 4 | live |  |
| `cargill` | Cargill Playwright generic | OFF | 2026-12-06 |  | off | more-sources boards batch; Playwright render of cargillag.com/locations/alberta-cah (Akamai-guarded, Barchart data); board is live/public, verified in a real browser 2026-12-05 (Corn Dec flat 3.9025, basis -0.70, futures 4.6025) — BUT Akamai 403s the GitHub runner too (direct goto AND the homepage -> /check-prices -> location-page click-through both 403, runs 47607575110, 47608067474), so the adapter is DISABLED (toggle off, code stays) until a different egress works; do NOT chase bot-evasion; CAD by the country rule (no currency label observed) |
| `central_farmers_coop` | AgriCharts writeBidRow | on | Cycle 36 | 75 | live |  |
| `cfs` | DTN (JS-only) | OFF | Cycle — |  | pending | aghost widget + location-cookie flow; render check pending |
| `cgb` | AgriCharts cashbids embed | on | 2026-11-28 | 14 | live | Farmbucks adapter (Nov 2026); USD |
| `cgs` | Bushel `.cbmod` | on | Cycle 37 | 4 | live |  |
| `chandler_feed` | Bushel `.cbmod` | on | Cycle 37 | 17 | live |  |
| `collwest` | collwest_source | on | Cycle 3 | 16 | live | Canadian, CAD; 16 rows cross-checked Cycle 5. Toggle is explicitly on (`collwest = true`, config.toml); the urls-toml entry stays disabled as a record by design — toggle-vs-`[us]` mismatches are normal (see open item 1, resolved Cycle 40) |
| `country_visions` | DTN (JS-only) | on | 2026-12-07 | 65 | live | Farmbucks blocked-4 batch; Playwright render of the modern DTN content-services widget (same as FCS, container #cash-bids-table-widget); one table per location, 10 WI locations (Valders, Whitelaw, Chilton, Kiel, Mishicot, Cedar Grove, Random Lake, Readfield, CP Feeds-Valders, Center Valley), Corn/Soybeans/Wheat/Oats; verified via rendered dump (run 47747756822); Valders Corn Cash Bid 4.02, basis -0.60, futures 462'2; USD by the country rule |
| `dakota_mill` | AgriCharts cashbids embed | on | 2026-12-06 | 71 | live | more-sources boards batch; filter=all on the page's own endpoint, 7 SD locations; USD; Presho Corn Dec 2026 cash 3.77, basis -0.83, futures 4.6025 |
| `dg_global` | dg_global_source | on | Cycle 1 |  | pending | Ontario Playwright collector (pilot seed); not re-verified since Cycle 1 |
| `dorchester` | AgriCharts cashbids embed | on | 2026-11-28 | 32 | live | Farmbucks adapter (Nov 2026); USD |
| `elite_octane` | DTN (JS-only) | OFF | Cycle — |  | pending | CIHedging loader; render check pending |
| `evergreen_fs` | AgriCharts cashbids embed | on | 2026-11-28 | 492 | live | Farmbucks adapter (Nov 2026); USD; 38 locations |
| `fac` | Bushel `.cbmod` | on | Cycle 37 | 45 | live |  |
| `farmers_win_coop` | AgriCharts writeBidRow | on | Cycle 36 | 171 | live |  |
| `farmward` | AgriCharts cashbids embed | on | 2026-11-28 | 200 | live | Farmbucks adapter (Nov 2026); USD; 10 locations |
| `fcs` | DTN (JS-only) | on | 2026-12-06 | 10 | live | more-sources boards batch; FIRST real Playwright render in us_dtn_source (modern DTN content-services widget, ~25s); verified live in GitHub Actions runs 47607575110 + 47608067474: 10 rows, Sioux Center default location only (Corn + Soybeans x 5 delivery labels; widget has no location column, other locations behind a selector are NOT captured). Corn Dec '26 cash 4.23, basis -0.37, futures 4.6025; parser converts the widget's fractional-cent quotes (460'2 -> 4.6025), fills delivery end from the delivery label, maps SYMBOL -> futures month (@C7H -> Mar 2027); USD by the country rule |
| `five_star_coop` | wpdatatables_source | on | Cycle 36 | 299 | live | wpDataTables; 21 locations |
| `fmn` | fmn_source | on | Cycle 36 | 453 | live | 204 tables, 87 delivery points; 449/449 futures-linked rows filled |
| `forest_river` | Bushel `.cbmod` | on | Cycle 33 | 3 | live |  |
| `frontier_coop` | DTN (JS-only) | OFF | Cycle — |  | pending | StoneX, not DTN; no static route; render check pending |
| `fvc` | Barchart Marketplace | on | 2026-12-07 | 87 | live | Farmbucks blocked-4 batch; Playwright render of the Barchart Marketplace cash-bids board (Next.js, JS-rendered); 17 NE/WY locations (Benkelman, Burns, Chappell, Culbertson Shuttle, Dix, Enders, Grant, Imperial, Kimball, Lodgepole, McCook / Perry, North Chappell, Oshkosh, Palisade, Pine Bluffs, Venango, Wauneta), Corn/Milo/Millet/Soybeans/Wheat; verified via rendered dump (run 47747756822); Benkelman Corn Dec 2026 cash 4.52, basis -0.10, futures 4.6225; USD by the country rule |
| `ganaraska` | ganaraska_source | on | Cycle 1 |  | pending | Ontario Playwright collector (pilot seed); not re-verified since Cycle 1 |
| `garden_city` | AgriCharts cashbids embed | on | 2026-11-28 | 7 | live | Farmbucks adapter (Nov 2026); USD |
| `glg` | glg_source | on | Cycle 1 |  | pending | Ontario Playwright collector (pilot seed); not re-verified since Cycle 1 |
| `green_plains` | DTN (JS-only) | OFF | Cycle — |  | pending | JS-only (modern DTN widget); render check pending |
| `heartland_coop` | AgriCharts writeBidRow | OFF | Cycle 25 | 0 | closed | default + filtered views return nothing; jsquote feed empty |
| `hensall` | hensall_source | on | Cycle 1 |  | pending | Ontario Playwright collector (pilot seed); not re-verified since Cycle 1 |
| `heritage_coop` | AgriCharts cashbids embed | on | Cycle 35 | 15 | live | embed site (Ada, OH) — not the AgriCharts Heritage wrapper |
| `heritage_grain_cooperative` | AgriCharts writeBidRow | on | Cycle 36 | 14 | live | writeBidRow site — not the embed Heritage site |
| `hoffman_ag` | DTN (JS-only) | OFF | Cycle — |  | pending | JS-only; render check pending |
| `homeland` | Bushel `.cbmod` | on | Night 2026-11-20 | 13 | live | Homeland Grain, Norwich, ON; CAD; 7-col widget on /cash-bids incl. delivered-Hamilton soybeans + on-farm pick-up wheat sections; generic parser, no code changes needed |
| `hull_coop` | AgriCharts cashbids embed | on | Cycle 35 | 12 | live |  |
| `jennie_o` | Bushel `.cbmod` | on | 2026-11-28 | 13 | live | Farmbucks adapter (Nov 2026); USD |
| `kanza_coop` | DTN (JS-only) | OFF | Cycle — |  | pending | ATLAS shell; render check pending |
| `keller` | AgriCharts writeBidRow | on | Cycle 36 | 14 | live |  |
| `key_coop` | AgriCharts cashbids embed | on | 2026-11-28 | 14 | live | Farmbucks adapter (Nov 2026); USD |
| `kokomo_grain` | AgriCharts writeBidRow | on | Cycle 36 | 63 | live |  |
| `lac` | lac_source | on | Cycle 1 |  | pending | Ontario Playwright collector (pilot seed); base URL fixed to londonag-dtn.com in Cycle 3; not re-verified since Cycle 1 |
| `lake_norden` | Bushel `.cbmod` | on | Cycle 37 | 2 | live |  |
| `legacy_farmers` | AgriCharts writeBidRow | on | Cycle 36 | 66 | live |  |
| `linn_coop` | AgriCharts cashbids embed | on | Cycle 35 | 51 | live |  |
| `luckey` | luckey_source | on | 2026-11-28 | 77 | live | Farmbucks adapter (Nov 2026); USD; own-domain JSON endpoint |
| `mae_mart` | mae_mart_source | on | Cycle 37 | 4 | live | page + proxy verified Cycle 37; full wrapper last live run Cycle 19 |
| `mapleview` | mapleview_source | OFF | Cycle — |  | off | stub; Grain Discovery shell, Playwright pending |
| `marquis` | AgriCharts cashbids embed | on | 2026-12-06 | 5 | live | more-sources boards batch; Hennepin IL, Corn only; USD; Dec 2026 cash 4.49, basis -0.12, futures 4.6025 |
| `michael_foods` | DTN (JS-only) | on | 2026-12-07 | 3 | live | Farmbucks blocked-4 batch; Playwright render of the DTN AgHost portal detail page (Wakefield NE default location, Corn only); verified via rendered dump (run 47747756822); Dec 2026 cash 4.12, basis -0.50, futures 462'2; other locations (Bloomfield, Gaylord) behind the selector are NOT captured; USD by the country rule |
| `mid_iowa` | Bushel `.cbmod` | on | 2026-11-28 | 129 | live | Farmbucks adapter (Nov 2026); USD; 30 locations |
| `midland` | Bushel `.cbmod` | on | 2026-11-28 | 8 | live | Farmbucks adapter (Nov 2026); USD |
| `midway_coop` | AgriCharts cashbids embed | on | Cycle 35 | 8 | live | publishes the single "All Locations" label |
| `mulvane_coop` | AgriCharts writeBidRow | OFF | Cycle 25 | 0 | closed | same as Heartland (empty jsquote symbols) |
| `nexus` | Nexus static tables | on | 2026-12-06 | 648 | live | more-sources boards batch; server-rendered static HTML, 36 IA/MN locations, Corn + Soybeans; market data provided by StoneX (10-min delay); USD; Wells Corn Dec 2026 cash 3.95, basis -0.65, futures 4.6025 |
| `north_gower` | north_gower_source | on | Cycle 3 |  | live | ordinary source (public prices only, no special treatment) |
| `pilgrims` | AgriCharts writeBidRow | on | 2026-11-28 | 12 | live | Farmbucks adapter (Nov 2026); USD |
| `pro_ag` | AgriCharts writeBidRow | on | Cycle 36 | 78 | live |  |
| `pro_coop` | AgriCharts cashbids embed | on | Cycle 35 | 6 | live | Ayrshire (21297) |
| `pro_coop_21302` | AgriCharts cashbids embed | on | Cycle 35 | 12 | live | Manson (21302, first embed) |
| `pro_coop_21302b` | AgriCharts cashbids embed | on | Cycle 35 | 12 | live | Manson (21302, second embed — same view) |
| `rugby` | Bushel `.cbmod` | on | Cycle 37 | 12 | live |  |
| `skyland` | Bushel `.cbmod` | on | Cycle 32 | 6 | live | default page, Cunningham Area |
| `skyland_2730` | Bushel `.cbmod` | on | Cycle 12 | 6 | live | duplicates the default page; not re-fetched since Cycle 12 |
| `skyland_2731` | Bushel `.cbmod` | on | Cycle 29 | 5 | live |  |
| `skyland_2734` | Bushel `.cbmod` | on | Cycle 30 | 5 | live |  |
| `skyland_2740` | Bushel `.cbmod` | on | Cycle 31 | 7 | live |  |
| `skyland_2742` | Bushel `.cbmod` | on | Cycle 32 | 7 | live |  |
| `skyland_2754` | Bushel `.cbmod` | on | Cycle 32 | 5 | live |  |
| `skyland_2761` | Bushel `.cbmod` | on | Cycle 30 | 6 | live |  |
| `skyland_2763` | Bushel `.cbmod` | on | Cycle 32 | 6 | live |  |
| `skyland_2766` | Bushel `.cbmod` | on | Cycle 33 | 5 | live |  |
| `skyland_2770` | Bushel `.cbmod` | on | Cycle 33 | 5 | live |  |
| `skyland_2771` | Bushel `.cbmod` | on | Cycle 33 | 6 | live |  |
| `skyland_2778` | Bushel `.cbmod` | on | Cycle 30 | 6 | live |  |
| `skyland_3370` | Bushel `.cbmod` | on | Cycle 29 | 6 | stale-watch | header Nov 18, one day stale (Hugoton) |
| `skyland_3621` | Bushel `.cbmod` | on | Cycle 31 | 5 | stale-watch | header Nov 18, one day stale (Vilas-Walsh) |
| `smithfield_bentonville` | Bushel `.cbmod` | on | Cycle 33 | 3 | live |  |
| `smithfield_bladenboro` | Bushel `.cbmod` | on | Cycle 31 | 1 | live | Bladenboro (1725) |
| `smithfield_bladenboro_feed_mill` | Bushel `.cbmod` | on | Cycle 33 | 2 | live | Bladenboro Feed Mill (1667) |
| `smithfield_chadbourn` | Bushel `.cbmod` | on | Cycle 31 | 1 | stale-watch | header Nov 18, one day stale (2294) |
| `smithfield_chief_feed_mill` | Bushel `.cbmod` | on | Cycle 34 | 2 | live | live h2 Rose Hill, NC (1681) |
| `smithfield_clarkton` | Bushel `.cbmod` | on | Cycle 32 | 1 | live | Clarkton (1668) |
| `smithfield_clinton` | Bushel `.cbmod` | on | Cycle 33 | 3 | live |  |
| `smithfield_creswell` | Bushel `.cbmod` | on | Cycle 31 | 2 | live |  |
| `smithfield_darlington` | Bushel `.cbmod` | on | Cycle 34 | 1 | live |  |
| `smithfield_deep_run_jch` | Bushel `.cbmod` | on | Cycle 34 | 2 | live |  |
| `smithfield_hamer` | Bushel `.cbmod` | on | Cycle 30 | 1 | stale-watch | header Nov 18, one day stale (2179) |
| `smithfield_harpster` | Bushel `.cbmod` | on | Cycle 34 | 1 | live |  |
| `smithfield_hobbsville` | Bushel `.cbmod` | on | Cycle 30 | 3 | live |  |
| `smithfield_jones_county` | Bushel `.cbmod` | on | Cycle 34 | 3 | live |  |
| `smithfield_kinston` | Bushel `.cbmod` | on | Cycle 29 | 3 | live |  |
| `smithfield_kinston_jch` | Bushel `.cbmod` | on | Cycle 31 | 3 | live |  |
| `smithfield_lagrange` | Bushel `.cbmod` | on | Cycle 32 | 3 | live |  |
| `smithfield_lake_city` | Bushel `.cbmod` | on | Cycle 34 | 1 | live |  |
| `smithfield_lapaz` | Bushel `.cbmod` | on | Cycle 29 | 2 | live |  |
| `smithfield_laurinburg_feed_mill` | Bushel `.cbmod` | on | Cycle 34 | 2 | live |  |
| `smithfield_morgans_corner` | Bushel `.cbmod` | on | Cycle 33 | 2 | live |  |
| `smithfield_morral` | Bushel `.cbmod` | on | Cycle 34 | 1 | live |  |
| `smithfield_mount_olive` | Bushel `.cbmod` | on | Cycle 32 | 3 | live |  |
| `smithfield_nichols` | Bushel `.cbmod` | on | Cycle 29 | 1 | live |  |
| `smithfield_petersburg` | Bushel `.cbmod` | on | Cycle 30 | 4 | live |  |
| `smithfield_red_springs` | Bushel `.cbmod` | on | Cycle 33 | 1 | live |  |
| `smithfield_walstonburg` | Bushel `.cbmod` | on | Cycle 34 | 3 | live |  |
| `smithfield_warsaw` | Bushel `.cbmod` | on | Cycle 34 | 2 | live |  |
| `smithfield_waverly` | Bushel `.cbmod` | on | Cycle 29 | 7 | live |  |
| `smithfield_weeksville` | Bushel `.cbmod` | on | Cycle 34 | 2 | live |  |
| `snobelen` | snobelen_source | on | Cycle 1 |  | pending | Ontario Playwright collector (pilot seed); not re-verified since Cycle 1 |
| `star_of_the_west` | AgriCharts cashbids embed | on | 2026-11-28 | 2 | live | Farmbucks adapter (Nov 2026); USD |
| `stateline_coop` | AgriCharts cashbids embed | on | Cycle 35 | 126 | live |  |
| `sunrise` | DTN (JS-only) | OFF | Cycle — |  | pending | classic CashBidTable — check first (Playwright) |
| `superior_ag` | AgriCharts cashbids embed | on | Cycle 35 | 12 | live | groups by commodity; location from location_name |
| `synergy` | Bushel `.cbmod` | on | Cycle 32 | 4 | live |  |
| `tgm` | AgriCharts cashbids embed | on | Cycle 36 | 362 | live |  |
| `united_coop` | Bushel `.cbmod` | on | Cycle 37 | 12 | live | Webster City, IA (distinct org from Beaver Dam, WI) |
| `ursa` | DTN (JS-only) | on | 2026-12-07 | 9 | live | Farmbucks blocked-4 batch; Playwright render of the DTN AgHost portal detail page (cmid=all, Meyer IL default location, Corn only on the rendered dump — Soybeans/Wheat tables expected from the same page, adapter-level confirmation pending); verified via rendered dump (run 47747756822); Dec 2026 cash 4.3755, basis -0.2470, futures 462'2; other locations (Warsaw, Bowen, Loraine, Camp Point, Canton, Wayland) behind the selector are NOT captured; USD by the country rule |
| `usda_mirror_fsg` | USDA mirror | on | Cycle 36 | 197 | live | FS Grain; same report id 7730, dated Nov 18, 2026 |
| `usda_mirror_jvg` | USDA mirror | on | Cycle 36 | 197 | live | James Valley; report id 7730, dated Nov 18, 2026 |
| `wanstead` | wanstead_source | on | Cycle 1 |  | pending | Ontario Playwright collector (pilot seed); not re-verified since Cycle 1 |
| `west_con` | AgriCharts writeBidRow | on | Cycle 36 | 84 | live |  |
| `wheaton_dumont` | AgriCharts writeBidRow | on | Cycle 36 | 43 | live |  |
| `wheaton_grain` | Bushel `.cbmod` | on | Cycle 32 | 5 | live | tabbed widget; no capturable header date |
| `williams_gin` | Bushel `.cbmod` | on | Cycle 37 | 2 | live |  |
| `wilton_farmers_union_elevator` | DTN (JS-only) | OFF | Cycle — |  | pending | DTN-subdomain/index.cfm; render check pending |
| `winchester` | Bushel `.cbmod` | on | 2026-12-06 | 8 | live | Winchester via 3439 embed; re-verified live 2026-12-06 (Corn Dec 4.45, basis -0.15, futures 4.6025 — matches the 2026-12-05 rendered check) |
| `winchester_3440` | Bushel `.cbmod` | on | 2026-12-06 | 4 | live | serves Georgetown, not Winchester; re-verified live 2026-12-06 (Soybeans Dec 12.43, basis -0.15) |

## Open items (from this snapshot)

1. **Collwest toggle / toml — RESOLVED Cycle 40, no change needed.**
   The Cycle 39 claim was wrong: `collwest` HAS an explicit
   `[sources]` toggle (`collwest = true`, config.toml line 32) — it
   does not default to enabled. Its `us_elevators_urls.toml` entry
   is disabled "as a record" (Canadian, CAD — removed from the US
   list per the catalogue). A name-matched comparison in Cycle 40
   showed toggle-vs-`[us]` mismatches are normal and by design:
   Sunrise, Mulvane, Brubaker Grain, Hoffman Ag and Wilton Farmers
   Union Elevator are `[us]`-enabled + toggle-off (the toggle
   gates collection; the `[us]` list catalogues the source), and
   United Coop is the reverse (`[us]`-off + toggle-on) — the same
   shape as Collwest. The Cycle 18 sync guard deliberately compares
   only name/url/type/enabled between the two `[us]` lists, not
   toggles vs `[us]` enabled. No toggle change made.
2. **Andersons adapter — PARKED Cycle 40, do not probe.**
   `fetch_andersons_all` reads `dtn-api.andersonscanada.com/
   cash-bids/<slug>` — not the current GRAINweb site, whose
   facility tables are Barchart-licensed (Cycle 16) and are NOT
   what this adapter reads. It was built in Cycle 1 and never
   re-verified. Adam parked Barchart/DTN on 2026-11-19: the
   adapter is now toggled OFF (`andersons = false`), the probe-list
   entry for the DTN host was removed, and the host must not be
   probed. Re-enable only if the licensed-feed decision is
   re-opened, following the plug-in checklist in
   `docs/plans/barchart-dtn-integration-design.md` §8.
3. **DTN family (13 adapters) — Playwright render checks
   pending.** All JS-only, all toggled off. Al-Corn and Sunrise
   first (classic `CashBidTable` shape).
4. **Ontario Playwright collectors (8 adapters)** —
   `agricharts`, `dg_global`, `ganaraska`, `glg`, `hensall`,
   `lac`, `snobelen`, `wanstead` — verified in Cycle 1 only.
   No live browser is available in overnight work, so they have
   not been re-verified since.
5. **Heartland / Mulvane — closed** (Cycle 25; default and
   filtered views return nothing, jsquote feed empty).
6. **Staleness watch — five widgets** (Chadbourn, Hamer,
   Hugoton 3370, Vilas-Walsh 3621, Almota): all exactly one day
   behind, all still returning rows. Exemption list for any
   future freshness gate; no further re-checks needed beyond
   the regular sweeps.
7. **Unreachable trio — re-checked Cycle 39, unchanged**
   (CVA 202/0 bytes, Landus 429/Vercel checkpoint, Mercer
   Landmark 522/0 bytes). See the catalogue Cycle 39 section.
   They are toml-only entries, not registry adapters, so they
   do not appear in the table above.

## Phase D re-verification (2026-11-20, marathon)

All 96 plain-HTTP adapters were executed live through the
registry (one polite GET each): **93 returned rows, 0 errors**,
and every row count matches the Cycle 35–37 "last verified"
values in the table above except: `ag_state` 11 → **21** rows,
`agp` 8 → **1** row (site-side fluctuation; was also 1 row in
Cycle 7), `usda_mirror_jvg` / `usda_mirror_fsg` 197 → **182**
rows (new daily report), and `north_gower` now has a first
recorded count of **15 rows**. `heartland_coop` and
`mulvane_coop` re-confirmed closed (0 rows, `jsquote.php` tag
still missing); `mapleview` still a stub. The 8 Ontario
Playwright adapters were re-checked by raw GET of their
catalogue URLs — all HTTP 200 with expected widget markers
(render checks still pending). The 13 DTN adapters and the
parked `andersons` adapter were not probed. No adapter code
changed — no page changed shape. Full table:
`docs/marathon/phase-d-notes.md`.

## Night queue (2026-11-20): Ontario catalogue leads resolved

One polite GET each (`GrainHub-Research/1.0`), Ontario-first, from
the catalogue's remaining no-adapter leads:

- **Homeland Grain (Norwich, ON) — NEW ADAPTER, live.** The
  dedicated `/cash-bids` page serves a standard 7-column Bushel
  `.cbmod` widget (13 rows: corn 3, soybeans 3, soybeans delivered
  Hamilton 1, soft red winter wheat 3, soft red wheat on-farm
  pick-up 3). The generic parser handled it unchanged; wired as
  `BUSHEL_SITES["homeland"]` + `fetch_homeland()` + registry
  adapter `homeland` + `[sources]` toggle on, CAD, with fixture
  tests (`tests/test_bushel_homeland.py`,
  `tests/fixtures/bushel_homeland_sample.html`). **Totals now
  (updated 2026-11-28): 132 registered adapters, 114
  toggle-enabled, live TBD pending the next poll.** (On 2026-11-20,
  when this addendum was written: 120 / 102 / 89 live.)
- **Charwen Farms (Thornton, ON) — ruled out, no adapter.** Its
  own site has no bids (its `/cash-bids/` path 404s); the homepage
  "Cash Bids" link points at LAC's bids page, and LAC's location
  list already includes Charwen as a delivery point — a duplicate
  of existing LAC coverage, as the catalogue suspected.
- **Addis Grain (Simcoe County, ON) — ruled out for plain HTTP.**
  `/markets/` renders its bids through a JS WordPress block
  (`dtn-gd-cash-bids-block`, DTN + Grain Discovery); the static
  HTML carries no table. Same class as Mapleview — needs a
  browser render, out of scope for the static pipeline.
- **St. Lawrence Grains & Farm Supply (slgrainsfs.ca) — ruled
  out for plain HTTP.** `/markets/` uses the same DTN + Grain
  Discovery JS block as Addis; no static bids table.
