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
  (default today UTC), `--out-dir` (writes `report-*.txt/html`,
  `newsletter-*.txt/html`, `social-*.txt`), `--no-store`.
  **There is deliberately no `--send` flag.**
- **Workflow** — `.github/workflows/daily-market-report.yml`:
  daily 10:05 America/Toronto (after the 08:05 ingestion poll,
  so the report is built on fresh prices) + manual
  `workflow_dispatch`. Generates, stores, uploads the day's
  files as an artifact (30-day retention). **Generation only —
  no send step exists in the workflow.** Needs the existing
  `DATABASE_URL` repo secret; no USDA keys needed.
- **Tests** — `tests/test_daily_market_report.py` (12 tests:
  exact futures settles incl. canola honestly absent, regional
  sample, newsletter sections, social char limits + postable
  flags, empty-data honesty, SQLite store/upsert round-trip,
  route 404/400s, file output). Full suite: 1012 passed, 5
  skipped, 1 failed — the single failure is
  `test_report_calendar.py::test_endpoint_returns_next_event_and_upcoming`,
  which also fails on clean master (pre-existing, date-sensitive,
  unrelated to this change).

## 3. How it runs

```bash
# Manual (from GrainBids/grainbids/apps/api):
python -m app.jobs.daily_market_report --date 2026-12-04 --out-dir daily-output
# Read back:
curl https://grainhub-api.onrender.com/api/market-report/daily
```

## 4. Gate 1 — email (what sending needs)

Sending the daily newsletter needs three things Adam must do
(nothing is bought or signed up here):

1. **An email provider.** The code already speaks plain SMTP
   (`smtplib`), so any SMTP provider works — but no provider is
   configured. The $0 candidates are Resend (free tier) or the
   existing Outlook mailbox pattern used for Trades outreach.
   Pick one; the code needs `ALERT_SMTP_HOST` (+ port/user/pass)
   and `MARKET_REPORT_EMAIL_ENABLED=true`.
2. **A sender address** (`MARKET_REPORT_EMAIL_FROM`) — e.g.
   `reports@grainbids.com` — plus `MARKET_REPORT_UNSUBSCRIBE_URL`
   (the web unsubscribe page).
3. **A subscriber list** — the `newsletter_subscribers` table
   already stores signups from the website; the weekly delivery
   code reads it. The daily send path (a `--send` mode on the
   daily job, reusing `deliver_market_report`'s dedup) still
   needs to be built once 1 + 2 exist.

Until then: the daily job stores a send-ready draft and the
workflow artifact is the review copy.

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
