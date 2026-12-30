# Wheat new-crop rule — coverage audit (Dec 29, 2026)

Rule (Adam, Dec 29, after harvest research): wheat new crop is
by class, two tiers each, and the bid's stated futures month must
match its tier:

- **Winter wheat** (HRW, SRW, soft white, club white, and any
  wheat row with no spring marker — the default): Jun/Jul
  delivery vs **July** futures; late tail Aug delivery vs
  **September** futures.
- **Spring wheat** (name carries HRS, CWRS, CPSR, "spring",
  DNS or NS/DNS): Aug/Sep delivery vs **September** futures;
  late tail Sep/Oct delivery vs **December** futures.
- December is never a forward wheat new-crop contract — only
  the spring late tail. Durum has no futures contract: no rule.

Implemented in both mirrors, kept in step:
`apps/api/app/services/crop_class.py` and
`apps/web/app/_components/bid-regions.ts` (`cropRuleKey`).

## Where the rule applies (best-price picks)

| Surface | Classifier | Covered |
|---|---|---|
| API `/api/best-bids` (`crop_class` per bid) | Python | Yes |
| Daily email best-bids-near-you + regional picks (`daily_email.py`) | Python | Yes |
| Homepage regional top bids, Western Corn Belt tile, static snapshot, regional-best-bids component | TS (`topPerCommodity` / `topBidsByRegion` skip `deferred`) | Yes |
| `/api/regional-prices` | — | By design no: regional averages/trades, never shown as company bids |
| Daily market report / social post picks (`daily_market_report.py`, `market_report.py`, `social_posts.py`) | — | **Gap**: these pick rows without crop classification; wheat far-deferred rows could still surface there |

## Classes seen in real labels (tests, fixtures, normalization)

- Winter ✓: HRW (all forms), SRW (all forms), SWW / White
  Wheat / Soft White (Winter), Club White Wheat, Hard Red
  Winter, Soft Red (Winter).
- Spring ✓: HRS (all forms), CWRS, CPSR, DNS, NS/DNS, Hard Red
  Spring, Northern Spring, plain "Spring Wheat".
  (CPSR was a miss in the first pass — added Dec 29.)
- No rule (deliberate): Durum / Durum Wheat.
- **Flagged ambiguity**: bare "Wheat", "Hard Red Wheat",
  "Red Wheat", "Feed Wheat" carry no class. Commodity
  normalization deliberately leaves them unguessed; the
  classifier defaults them to **winter** (right for Ontario /
  Midwest / South boards, which dominate the wheat pool). A
  Northern Plains board posting bare "Hard Red Wheat" for
  spring wheat would be misread as winter — the futures-month
  match still protects the pick (a Sep-futures Aug-delivery
  row classifies new crop under neither winter tier and falls
  to deferred/nearby, never a wrong new-crop label).

## Regions

The rule is region-blind and applies in every `BID_REGIONS`
region (Eastern Canada, Western Canada, Eastern/Western Corn
Belt, South, and the rest) because all regional top-bid picks
route through the two classifiers. It matters most in Western
Canada / Northern Plains (CWRS/HRS spring) and Eastern Canada
(SRW winter).

## Sources

Every wheat bid source feeds the same normalized pool, so the
rule covers all of them without per-source code: FMN/AgriCharts
Ontario boards (SRW/HRW/white), Bushel boards (ND/MN HRS,
WA Ritzville HRW/DNS/soft-white/white-club), Wheaton Dumont
(HRS), Arthur Companies (HRS + durum), Barchart Marketplace
boards, North Gower sheet (SRW/HRW/HRS). AMS wheat reports are
regional averages → `/api/regional-prices`, out of scope above.
