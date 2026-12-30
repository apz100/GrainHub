# Who owns the FMN "Port Colborne Transfer" bid? — Investigation (Dec 29, 2026)

## Question

GrainBids rows for the FMN/AgriCharts delivery point **"Port Colborne
Transfer"** are stored with company **Richardson International**, and
those rows were winning best-bid / local cards (e.g. Dec 29 cards:
corn $6.46, soybeans $17.33, wheat $7.22 at "Richardson – Port
Colborne"). Adam asked why Richardson, and ordered the Richardson
label removed and the real owner found.

## Verdict

**The bid is London Agricultural Commodities' (LAC).** Richardson
International has no Port Colborne facility. The Richardson label was
in our stored data only — FMN's own page names no company for this
delivery point (checked live Dec 29, 2026: the pages say only
"Port Colborne Transfer", region "Hamilton/Niagara"; the word
"Richardson" does not appear).

## Evidence

### 1. LAC owns and operates the Port Colborne grain terminal

- LAC announcement, Feb 22, 2023 — LAC bought Ceres Global Ag's Port
  Colborne terminal (the former Robin Hood flour mill, end of
  Sherwood Forest Lane) for US$4 million; all Ceres terminal staff
  rehired under LAC; LAC had already been the terminal's main user
  under a storage/handling agreement since 2019.
  https://www.londonag.com/resources/news-announcements/portcolborne/
- Sale completion reported independently:
  https://www.world-grain.com/articles/18147-ceres-completes-port-colborne-sale
  https://www.grainews.ca/daily/lake-erie-grain-terminal-sold-to-main-tenant/
- Canadian Grain Commission elevator listing: **Ontario | PORT
  COLBORNE | London Agricultural Commodities, Inc. | Terminal |
  62,500 tonnes** — the same 62,500 t capacity the CGC's 2019 list
  showed for this station under the previous owner, Ceres.
  https://www.grainscanada.gc.ca/application/GEICOWeb/GEICOSearchReport-en?company=London%20Agricultural%20Commodities%2C%20Inc.
- In our own repo, `facility_addresses.py` already proved this
  facility: LAC, **2 Sherwood Forest Lane, Port Colborne** (source:
  https://www.londonag.com/contact/port-colborne/), and its
  `BOARD_ALIASES` already map `"port colborne transfer"` →
  London Agricultural Commodities. The price-row company label was
  the only place still saying Richardson.

### 2. The FMN transfer price IS LAC's Port Colborne price (basis match)

Same day, Dec 29, 2026 — FMN "Port Colborne Transfer" vs LAC's own
published Port Colborne board (Bushel,
https://londonag.o.bushelsites.com/cashbidssingle-3775?embed=y):

| Row | FMN Transfer basis | FMN cash | LAC Port Colborne basis | LAC cash |
|---|---|---|---|---|
| Corn, nearby | +2.00 | $6.45 | +2.00 | $6.44 |
| Corn, 2027 crop | +1.70 | $6.52 | +1.70 | $6.52 |
| Soybeans, nearby | +4.72 | $17.31 | +4.72 | $17.31 |
| Soybeans, 2027 crop | +4.49 | $16.56 | +4.49 | $16.56 |

Basis matches to the cent on all four rows; cash matches exactly on
three, and nearby corn is 1¢ apart only because the two pages
snapshotted the futures price minutes apart (FMN 4.45 vs LAC
4.4450). FMN pages checked:
https://fmn1.agricharts.com/markets/cash.php?location_filter=61006
(corn) and
https://fmn1.agricharts.com/markets/cash.php?location_filter=61004
(soybeans).

### 3. Against Richardson

- CGC licensed-elevator lists place Richardson International at
  Hamilton (44,300 t), Sorel-Tracy, Thunder Bay and its
  Johnstown/Sorel email bids — never Port Colborne. In the CGC's
  2019 list, Port Colborne is Ceres (62,500 t), the terminal LAC
  then bought.
  https://www.grainscanada.gc.ca/en/grain-research/statistics/grain-elevators/reports/pdf/2019-05-01.pdf
- No direct Richardson collector exists in GrainBids (Richardson
  Pioneer is a gated app; no public Ontario web bids) — these rows
  only ever arrived through the FMN/AgriCharts collector, whose
  company field is "Farm Market News", so the Richardson company
  link was attached in our stored data, not published by FMN or
  Richardson. (Saved production snapshot, Nov 19, 2026:
  `docs/marathon/snapshots/market-search-corn-trimmed.json` —
  `"location":"Port Colborne Transfer","company_name":"Richardson
  International","source_name":"Agricharts"`.)

### Checked and distinguished

The City of Port Colborne's 2025 consultation about a vacant
municipal "grain terminal" property is a different site (south end
of the Welland Canal, vacant since end of 2024); the LAC terminal
on Sherwood Forest Lane is active (vessel loadings, hiring, harvest
hours in 2026). It does not affect the bid ownership above.

## Fix on this branch (not merged)

Same vehicle as the Prescott → Wilson Farms Grain fix:

- API: `LOCATION_COMPANY_DISPLAY_OVERRIDES` gains
  `"port colborne transfer": "London Agricultural Commodities"` in
  `normalized_prices.py` — every API surface that uses
  `_display_company_name_for_row` (best bids, basis, history,
  regional prices, snapshot, daily newsletter, market report) now
  shows **LAC – Port Colborne** for these rows, never Richardson.
- Web: `bid-regions.ts` — `FACILITY_COMPANY` gains the same mapping,
  a proven facility location now beats a wrong stored company in
  `buyerName()`, and the town displays as **Port Colborne, ON**.
- Stored DB rows are unchanged (display-layer fix, like Prescott);
  a data-level company relink is a separate decision.
- Richardson Intl shortening and Richardson's real rows (Hamilton,
  Sorel, Johnstown, Thunder Bay) are untouched.

## Remaining caveat

FMN itself publishes no company name for this delivery point, so —
exactly as with Prescott, where FMN confirmed Wilson Farms Grain to
Adam directly — an FMN confirmation would be the final proof. The
terminal-ownership record plus the basis-for-basis price match
above is the evidence on file until then.
