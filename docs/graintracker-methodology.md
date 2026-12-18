# GrainTracker methodology

Snapshot rules for vessel lineup, terminal capacity, commodity naming, rail
receipts, basis and CGC calibration. The goal is directional market
information with the evidence level visible on every number.

## Terminal capacity

- Store capacity in the unit the source publishes. U.S. bushel capacity is
  storage volume and is not converted to metric tonnes without a named
  commodity/test-weight scenario.
- Capacity share is calculated only within one port, one unit, and operating
  terminals. If an operating terminal at the port has no defensible current
  capacity, shares are withheld instead of using a partial denominator.
- Closed, idle, inactive and unverified terminals are excluded from operating
  denominators.
- CME regularity capacity is delivery-certificate capacity, not physical
  storage, and is noted separately.
- Capacity share is not inventory share. Terminals are not assumed equally
  full, and regional stocks are not allocated to companies.

## Draught tonnes

- Preferred: cargo tonnes = absolute draught change in centimetres ×
  published tonnes-per-centimetre immersion (TPC).
- Fallback: estimate TPC from length × beam × waterplane coefficient × water
  density / 100, and publish a range.
- Changes below 0.10 m are treated as AIS rounding/noise.
- Ballast, fuel, stores, trim, water density and manually entered AIS
  draught are not separated. Draught tonnes remain estimates.

## Commodity naming

Evidence tiers, strongest first:

1. **Named by source** — a vessel-specific public report names the commodity.
2. **Grain not typed** — grain is confirmed, commodity is not named.
3. **Allocated mix estimate** — published port/regional mix applied to total
   lineup tonnes.
4. **Unknown** — held out of typed totals.

Sources to check for each vessel: port authority schedules/berth reports,
BoatNerd passages and watcher reports, Seaway vessel/traffic information,
and company/terminal/local releases. A named vessel never types an unnamed
vessel by association.

## Rail and terminal receipts

- CGC terminal receipts are regional, all-mode receipts by grain. They are
  not rail-only, port-level or company-level.
- CPKC destination tonnes are one railway's tonnes destined to a place, not
  terminal receipts or receiving-company receipts.
- Quorum port car unloads are cars at a port, not tonnes by commodity or
  company.
- No public source currently splits Canadian rail receipts by individual
  receiving terminal company, so GrainTracker does not allocate them.

## Basis

Basis is shown only when an actual GrainBids standing cash-bid row matches
the terminal company exactly (including the P&H / Parrish & Heimbecker
alias). Regional averages, Quebec FOB and other companies' bids are not
substitutes. If no matching bid is returned, the company card says no basis
is shown.

## CGC calibration

Calibration requires matched region/window observations:

- predictor: vessel lineup booked to load in the window;
- outcome: CGC exports + domestic shipments in the same window;
- context: CGC receipts and stock change, kept separate.

Stock change alone is not vessel loading because receipts replenish stocks
and domestic shipments are not vessel loadings. Report observation count,
coverage, mean absolute error and bias. Fewer than 12 matched windows is
exploratory; no calibration multiplier is applied until the sample is
defensible and the ledger is a census-like record for the window.

Exploratory local check for CGC weeks ending Oct 11–Dec 6, 2026: Thunder Bay
ledger outbound was 705 kt vs 995.9 kt CGC disposition (71% pooled capture),
but four of nine weeks had zero ledger rows and the five sampled weeks
exceeded disposition (705 vs 516.5 kt). Bay & Lakes ledger outbound was
216 kt vs 1,352.4 kt disposition (16%), because the historical ledger covered
Johnstown only. St. Lawrence had no historical outbound ledger rows. These
are coverage/capture diagnostics, not calibration factors.
