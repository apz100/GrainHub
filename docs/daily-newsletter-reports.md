# Daily newsletter, daily market reports & social posts — 2026-12-04

Adam asked when the daily newsletter, daily market reports and
social posts start. The answer is now: this round built the
generation + storage + staging for all three. **Nothing is sent
and nothing is posted yet** — the two gates at the bottom are
Adam's decisions.

## 1. Inventory (verified from the code, 2026-12-04)

What already existed — real, not scaffold:

- **Weekly market report** — `app/services/market_report.py`
  (`build_market_report` + `deliver_market_report`), job
  `app/jobs/weekly_market_report.py` (`--send` flag; dry run by
  default), delivery tracking table `market_report_deliveries`
  (dedup: one row per subscriber per issue), unsubscribe flow.
- **Daily newsletter draft (preview only)** —
  `app/services/daily_newsletter.py` (`generate_daily_draft`) +
  routes `GET/POST /api/newsletter/daily-draft`. HTML + plain
  text, four sections (top bids, basis movers, USDA today,
  upcoming reports). `DELIVERY_ENABLED = False` by design — no
  send endpoint exists for the daily draft.
- **Newsletter subscribers** — signup + unsubscribe routes,
  `newsletter_subscribers` table (consent version, honeypot).
- **Market report preview** — `GET /api/market-report/preview`
  (admin only).
- **Futures strip** — live on master (AMS end-of-day settlements
  via the research cache); canola null (no free source).
- **Regional prices** — public route, 716 rows live.
- **SMTP sender code exists** — `app/services/smtp_sender.py`
  (smtplib, `ALERT_SMTP_*` config). BUT: `MARKET_REPORT_EMAIL_ENABLED`
  defaults to `False` and no SMTP host is configured anywhere —
  the weekly delivery has never run live. Sending is
  *unconfigured*, not just unwired.

What was missing (this round built it):

- Daily market report: no daily issue (weekly keys only), no
  daily job, no stored daily record, no daily workflow.
- Futures + regional prices appeared in NO report or newsletter
  content.
- Social posts: zero code, zero accounts.

## 2. What this round built (branch `feature/daily-newsletter-reports`)

- **Daily market report service** —
  `app/services/daily_market_report.py`
  (`build_daily_market_report` + `store_daily_market_report`).
  Assembles one report per day from live data: futures
  front-month settlements (AMS block, EOD), best bids (reuses
  the weekly `compile_market_report`), a labelled sample of
  regional averages/trades (full list stays on
  `/regional-prices`), latest USDA research rows. Same honesty
  rules as the weekly report: empty sections render explicit
  empty states, no number is invented, no day-over-day move is
  claimed, every price carries its as-of date and source.
- **Stored daily record** — model `DailyMarketReport`
  (`daily_market_reports` table, migration `0025`, one row per
  org per day, re-runs upsert). The record holds the report
  text/html, the structured sections, the newsletter draft and
  the social drafts.
- **Daily newsletter, extended** — `generate_daily_draft` now
  takes the futures + regional sections, so the daily draft
  (HTML + text) carries the same content as the report. Still
  preview-only: `delivery.enabled: false`, no send endpoint.
- **Social-post drafts** — `app/services/social_posts.py`
  (`build_social_posts`): one staged draft per platform (X ≤280
  chars, Facebook ≤500, LinkedIn ≤700), built only from the
  day's real numbers, each labelled with its as-of date, each
  with a `postable` flag (false when there is nothing worth
  posting). Nothing is posted by this app.
- **Routes** — `app/api/routes/daily_market_report.py`:
  `GET /api/market-report/daily` (latest),
  `GET /api/market-report/daily/{YYYY-MM-DD}`,
  `GET /api/market-report/daily/{YYYY-MM-DD}/social`.
  Read-only; a missing day returns 404 (the route never
  generates on read).
- **Job** — `app/jobs/daily_market_report.py`: `--date`
  (default today, America/Toronto — a Toronto-evening report
  belongs to that Toronto day even after UTC has rolled over),
  `--out-dir` (writes `report-*.txt/html`,
  `newsletter-*.txt/html`, `social-*.txt`), `--no-store`,
  `--send` (delivers the day's newsletter draft to active
  subscribers via the configured SMTP provider, reusing the
  weekly delivery dedup — a re-run for the same day skips
  already-sent subscribers; `--retry-failed` retries only
  failed deliveries). Without `--send` nothing is sent.
- **Workflow** — `.github/workflows/daily-market-report.yml`:
  daily 10:05 America/Toronto (after the 08:05 ingestion poll,
  so the report is built on fresh prices) + manual
  `workflow_dispatch`. Generates, stores, uploads the day's
  files as an artifact (30-day retention). **The scheduled run
  is generation-only. Sending happens only from a manual
  dispatch with `send: true`** — one approved send per run.
  The send needs the `ALERT_SMTP_*` / `MARKET_REPORT_*` repo
  secrets (see §4); without them the job fails loudly instead
  of silently skipping. Needs the existing `DATABASE_URL` repo
  secret; no USDA keys needed.
- **Tests** — `tests/test_daily_market_report.py` (12 tests:
  exact futures settles incl. canola honestly absent, regional
  sample, newsletter sections, social char limits + postable
  flags, empty-data honesty, SQLite store/upsert round-trip,
  route 404/400s, file output) + `tests/test_daily_market_report_send.py`
  (8 tests: one delivery per active subscriber, dedup on a
  second run, unconfigured provider fails loudly, empty draft
  fails loudly, no subscribers is a clean no-op, no `--send`
  sends nothing, SMTP_SSL on port 465, STARTTLS on 587).
  Full suite: 1021 passed, 5 skipped, 2 failed — the failures
  are `test_report_calendar.py::test_endpoint_returns_next_event_and_upcoming`,
  which also fails on clean master (pre-existing, date-sensitive,
  unrelated), and `test_quotes_export_loader_volume_capped`,
  the documented flake (passes in isolation, unrelated).

## 3. How it runs

```bash
# Manual (from GrainBids/grainbids/apps/api):
python -m app.jobs.daily_market_report --date 2026-12-04 --out-dir daily-output
# Read back:
curl https://grainhub-api.onrender.com/api/market-report/daily
```

**Watchdog (2026-12-06, branch `feature/daily-report-watchdog`):**
`.github/workflows/daily-report-watchdog.yml` runs 11:05 Toronto and
dispatches `daily-market-report.yml` only if no report run succeeded
in the last 90 minutes and none is still going — a run that started
but failed does not count as covered. A watchdog dispatch can never
send (the `send` input defaults to false). Same best-effort caveat
as the ingestion watchdog: the watchdog itself can be dropped, so
this halves the miss rate rather than eliminating it; the paid
alternative is Render Cron Jobs (~$2/mo), Adam's call.

## 4. Gate 1 — email (DECIDED: Resend free tier)

**Provider chosen 2026-12-04 (Adam): Resend free tier** —
verified live from resend.com/pricing + docs the same day
(crawled 2026-12-05 03:33 UTC). The free tier covers what the
daily newsletter needs:

- **$0/mo, 3,000 emails/mo, 100 emails/day, 3 domains**,
  free-forever. Pro ($20/mo, 50,000/mo, no daily cap) is the
  step when the list passes 100 subscribers/day — one email
  per subscriber per day, so free covers up to 100 subscribers.
- **No credit card at signup** (email + password only; no
  phone, no manual review; first test email ~4.5 min after
  signup, per independent signup tests).
- **Custom domain allowed on Free** (3 domains) — but a domain
  must be verified before Resend sends to anyone other than
  the account owner; without a verified domain, sending from
  `onboarding@resend.dev` only reaches the owner's own email.
- **SMTP:** `smtp.resend.com`, username `resend`, password =
  the API key; port 465 (implicit TLS) or 587 (STARTTLS).
  The sender uses `SMTP_SSL` on ports 465/2465 and STARTTLS
  elsewhere.
- **Domain verification** (values are generated per-domain in
  the Resend Dashboard Records tab — never invent them): a
  sending subdomain (default `send.<domain>`) with an MX record
  (priority 10), an SPF TXT record on that subdomain, and a
  DKIM TXT record at `resend._domainkey.<sending-subdomain>`.
  Verification usually completes within 15 minutes of adding
  the records, up to 72 hours for DNS propagation. DMARC is a
  separate step after verification (TXT at `_dmarc.<domain>`,
  start at `p=none`).

**The `--send` mode is built** (`--send` on the daily job,
`deliver_daily_market_report` in `app/services/daily_market_report.py`):
it sends the stored day's newsletter draft via the existing
SMTP delivery path and the weekly dedup (`MarketReportDelivery`
subscriber + issue_key — a re-run for the same day skips
already-sent subscribers instead of re-sending). The sent
email is the draft with its "Preview only" markers stripped.
`--send` without a configured provider fails loudly (exit 1,
no silent skip), and so does an empty draft. The scheduled
10:05 run stays generation-only; sending runs only from a
manual dispatch with `send: true`.

**What Adam must do before the first send** (nothing is
bought or signed up here):

1. **Create the free Resend account** at resend.com/signup
   (email + password, no card).
2. **Verify grainbids.com in Resend** — add the three DNS
   records above (MX, SPF, DKIM on `send.grainbids.com`) from
   the Dashboard Records tab; wait for verification (usually
   ~15 min, up to 72h).
3. **Hand the Resend API key to Dale via the secure vault**
   (it becomes the SMTP password — never in chat or git).
   Dale then sets the repo secrets: `ALERT_SMTP_HOST=smtp.resend.com`,
   `ALERT_SMTP_PORT=465`, `ALERT_SMTP_USERNAME=resend`,
   `ALERT_SMTP_PASSWORD=<key>`, `ALERT_SMTP_USE_TLS=true`,
   `MARKET_REPORT_EMAIL_ENABLED=true`,
   `MARKET_REPORT_EMAIL_FROM=reports@grainbids.com`,
   `MARKET_REPORT_UNSUBSCRIBE_URL=https://grainhub-api.onrender.com/api/newsletter/unsubscribe`
   (the existing API unsubscribe route — `GET ...?token=...`
   serves the confirmation page, `POST` unsubscribes; the web
   app has no unsubscribe page).
4. **Confirm the sender address** (`reports@grainbids.com`)
   **and the unsubscribe URL** above.

**Warm-up rule:** a brand-new sending domain starts small —
the first sends go to a handful of subscribers, then ramp
gradually (Resend has a "new domain warm up plan"). Never a
big blast on day one; a sudden large send from a fresh domain
hurts deliverability.

**Subscriber list** — the `newsletter_subscribers` table
already stores signups from the website; the send reads it
(active subscribers only).

## 5. Gate 2 — social accounts (what posting needs)

Drafts are written for three platforms; GrainBids has accounts
on none of them yet, so there is nowhere to post to:

- **X** (@GrainBids or similar) — 280-char drafts.
- **Facebook** — GrainBids page (the Trades project has a Page
  pattern to copy; GrainHub has no Page).
- **LinkedIn** — GrainBids company page.

Posting also needs a posting step (account credentials in the
secure vault + a poster job) — not built, deliberately. Until
then: drafts are staged on the daily record and in the workflow
artifact; copy them out by hand.

## 6. Known limits (honest)

- **Dates are Toronto dates** (fixed 2026-12-05,
  `fix/daily-report-date`): the issue date is the
  America/Toronto calendar date at generation time, and the
  'Data as of' line carries the AMS settlements date, falling
  back to the latest bid/regional date actually used — omitted
  entirely when no section carries a date, never 'not
  available'. Before the fix, a report generated on a Toronto
  evening was dated by UTC (the Dec 5 report was generated
  Dec 4 21:40 EST and printed 'Data as of: not available'
  despite its futures being dated Dec 4).
- The best-bids loader uses Postgres-only JSON operators, so
  the daily job runs on Postgres (production) only — it cannot
  run against a local SQLite database.
- Futures are end-of-day settlements (previous trading day),
  not live quotes. Canola stays blank: no free settlement
  source (ICE CSV 404; only licensed Barchart covers it).
- The verified report calendar covers 2026 only; outside it the
  upcoming-reports section renders an explicit empty state.
- The daily workflow writes one DB row per day; the weekly
  delivery dedup (`subscriber_id + issue_key`) is reused in
  shape (`daily-YYYY-MM-DD`) for the future send path.

## 6. Daily email pipeline (Dec 27, 2026)

Ready for the first signup; **nothing sends without explicit approval**.

- Signup (web + `POST /api/newsletter/subscribers`): optional approximate
  location — town and/or postal/ZIP + haul radius (50/100/200/300 km).
  Coordinates, if ever supplied, are rounded to a ~11 km grid. No street
  address is asked for. Migration `0030`.
- Per subscriber (`app/services/daily_email.py`): best corn/soy/wheat/
  canola bids within radius (last 3 days, cash/posted bids only, rows
  without coordinates excluded, Company – Town, $/bu + basis + distance,
  currencies never blended). Town/postal resolves against known elevator
  towns. No location = daily top bids + prompt to add location.
- Every new release that day: research articles + research rows dated
  that day + new futures settlements, each headline + source/date +
  link + visual card at
  `DAILY_EMAIL_VISUAL_BASE_URL/<YYYY-MM-DD>/<slug>.png`
  (slugs: wasde, cot, export-sales, export-inspections, crop-progress,
  drought, barge, nass-stocks, crop-production, inventory-draw, supply,
  statcan-production, ethanol, crush, cattle-on-feed, futures, top-bids,
  basis-movers). Same PNG cards as social. No base URL = no `<img>`,
  never a broken image. Daily job writes `daily-email-releases-<date>.json`
  manifest so visuals can be published/checked before approval.
- Resend: existing SMTP path (`smtp.resend.com:465`, username `resend`,
  password = API key in secrets only), from `reports@grainbids.com`,
  List-Unsubscribe one-click, dedup subscriber+issue. Daily email is
  free (no BidsPro gate).
- Approval gate: scheduled 10:05 Toronto run generates/stores only.
  Send requires manual workflow dispatch `send: true`, which passes
  `--send --approved`; `--send` alone refuses. First send warm-up small.
- Remaining before first real send: merge + migration 0030 on prod,
  confirm GitHub secrets (ALERT_SMTP_*, MARKET_REPORT_*), publish visuals
  + set `DAILY_EMAIL_VISUAL_BASE_URL`, Adam approves first issue.
