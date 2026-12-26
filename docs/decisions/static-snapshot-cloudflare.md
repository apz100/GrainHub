# Static snapshot to Cloudflare — cut Supabase reads hard

Date: 2026-12-23 · Branch: `feature/static-snapshot-cloudflare-dec23` · Status: built, branch-only, NOT merged, nothing uploaded yet (needs Adam's Cloudflare checklist below).

## Why

Supabase egress hit 11.9 GB vs the 5.5 GB free limit; the grace period
ended 2026-12-16, so a restriction/402 is a live risk. The Dec 22 fix
(40bb7b9 + 15a35d4 + 0f4092b, already on master) caches price payloads
in the API process until the next post-ingestion boundary
(10:00/17:00 Toronto) and only re-reads after new captures land. That
cache is per-process memory, though: every Render restart/sleep/wake
starts empty, and the first homepage/board reads after that re-read
every row through the Supabase pooler. Prices only change at ingestion
(~08:05 + ~15:05 Toronto, twice daily), so public reads should be a
saved copy refreshed right after ingestion — which is what this adds,
on top of (not instead of) the Dec 22 cache.

Adam's rule held throughout: the homepage keeps FULL data. Nothing is
shrunk, thinned, or removed; the cut is behind the page, not on it.

## Architecture (plain words)

1. After each ingestion poll, the workflow runs
   `python -m app.jobs.publish_static_snapshot`. It builds the exact
   24 homepage preview pools + facets with the same queries the API
   serves today (`build_public_snapshot` → `_load_preview_payload` /
   `_load_facets_payload`), so Company – Town rows, $/bu, CAD/USD
   separation, capture-date labelling, and never-blank last-good are
   identical to the live homepage.
2. It publishes static JSON to Cloudflare R2:
   `snapshots/homepage-<timestamp>-<hash>.json` and
   `snapshots/facets-<timestamp>-<hash>.json` (immutable, 1-year cache),
   then flips `snapshots/facets-latest.json` and finally
   `snapshots/homepage-latest.json` (the commit point). Latest objects
   carry `s-maxage` to the next 10:00/17:00 Toronto boundary plus
   stale-while-revalidate/stale-if-error, so the CDN serves last-good
   through hiccups.
3. Validation gates the flip: all 24 pools present, na:Corn/Soybeans/
   Wheat non-empty, no capture-date regression vs last-good, no >50%
   row-count collapse. A failed/invalid publish never touches latest —
   last-good keeps serving, labelled by the capture dates in the rows.
4. The homepage reads `${SNAPSHOT_BASE_URL}/snapshots/homepage-latest.json`
   first (server-side env on Vercel), validates schema + pools +
   generated_at age (stale >26h is ignored, never served as live), and
   falls back to the existing API preview-batch, then the legacy
   fetch, on any problem. No wording, section, or tile changes.
5. Until R2 is configured, the publisher writes the same layout to a
   local directory and logs itself unconfigured — nothing uploads,
   nothing breaks.

### Why R2 (free-tier fit)

R2 free tier: 10 GB storage, zero egress fees, S3-compatible PUTs
(signed here with the stdlib only — no new dependency). grainbids.com
DNS is already on Cloudflare, so a custom domain on the bucket puts
the CDN cache in front with no new vendor. KV's free read cap
(100k/day) and Pages' deploy-per-snapshot model fit worse. Two
snapshots/day at ~1.5 MB ≈ 90 MB/month of versioned objects — years
inside the 10 GB free tier; a lifecycle rule can prune old versions.

### Other high-read endpoints (audit, 2026-12-23)

Already payload-cached before this branch: preview, preview-batch,
facets. Found uncached and wrapped in the same single-flight payload
cache + public Cache-Control headers on this branch: preview-grouped
and top-movers (dashboard fetches both no-store per load) and the
radius search behind /best-bids (key rounds coordinates to ~100 m).
Deliberately not cached: summary (carries live alert counts),
source-health / regional / best-bids / daily report (lower volume or
already window-cached on the web side; daily report keeps its
existing 15-min web cache). Facets are in the snapshot for the
board/quotes pages to adopt next; only the homepage reads the
snapshot in this branch.

## Egress estimate (labelled estimate, arithmetic shown)

Measured inputs: one serialized preview row (full field set from
`_serialize_preview_row`, realistic values) = **1,023 bytes**. Homepage
pool limits sum to at most **1,470 rows** (5×60 + 3×200 + 7×30 + 6×30
+ 3×60), so one full homepage board ≈ **1.5 MB** of JSON (upper bound;
WCB/local/mover pools usually return fewer rows than their limits;
facets add a smaller amount on top). Rows pulled through the Supabase
pooler to build that board are at least this large, so payload bytes
are a floor for one full re-read, not an exaggeration. Live payload
could not be measured directly (API requires the org header, which is
not in the repo), so treat these as scenario arithmetic, not observed
usage. The publisher logs the real byte sizes on every run once live.

Before (in-process cache only) — Supabase egress scales with full
board re-reads (cold starts + cache expiries across homepage, board,
dashboard, best-bids), not page views:

| Full board re-reads/day | Board egress/month |
|---|---|
| 10 | ~0.45 GB |
| 50 | ~2.3 GB |
| 100 | ~4.5 GB |
| 500 | ~22.6 GB |

After (snapshot) — Supabase is read only to build the snapshot,
2×/day: 1.5 MB × 2 × 30 ≈ **0.09 GB/month** for the board, and reader
traffic hits Cloudflare (R2 egress is free), so visitor growth no
longer moves Supabase egress at all. That is the structural fix: the
board's Supabase cost becomes fixed and tiny vs the 5.5 GB free limit,
whatever traffic does. (Ingestion writes and non-board reads still
count toward egress as before; this removes the public-read term.)

## What merge turns on

- Ingestion workflow gains the publish step (continue-on-error; with
  no R2 secrets it writes a local fallback and logs unconfigured).
- API: grouped/movers/radius-search payload caching + Cache-Control
  headers on public price GETs (live immediately on deploy).
- Web: snapshot-first homepage fetch, inert until `SNAPSHOT_BASE_URL`
  is set on Vercel.
- Nothing posts, sends, spends, or changes displayed wording.

## Adam's Cloudflare checklist (only steps only he can do, all free)

1. Cloudflare dashboard → R2 → create bucket `grainbids-snapshots`
   (free tier; R2 may ask for a payment method on file but the free
   allowance covers this many times over — no spend without his tap).
2. Bucket → Settings → Custom Domains → connect
   `snapshots.grainbids.com` (DNS already on Cloudflare; this is what
   puts the CDN cache + free egress in front). Do NOT enable the
   public r2.dev URL for production.
3. R2 → Manage API Tokens → create token scoped to this bucket only,
   Object Read & Write. Note the Account ID (R2 overview page),
   Access Key ID, and Secret Access Key.
4. Put the four values in GitHub repo secrets (Settings → Secrets →
   Actions): `SNAPSHOT_R2_ACCOUNT_ID`, `SNAPSHOT_R2_BUCKET`
   (= `grainbids-snapshots`), `SNAPSHOT_R2_ACCESS_KEY_ID`,
   `SNAPSHOT_R2_SECRET_ACCESS_KEY`. Via vault/GitHub UI only — never
   in chat or git.
5. Vercel → grainhub-web → Environment Variables: set
   `SNAPSHOT_BASE_URL=https://snapshots.grainbids.com` (Production),
   redeploy web.
6. Optional: R2 lifecycle rule to delete `snapshots/homepage-20*` /
   `facets-20*` versioned objects after 30 days (latest pointers are
   overwritten, never accumulate).

After step 4 the next ingestion publishes for real; after step 5 the
homepage serves from Cloudflare. Verify: open
`https://snapshots.grainbids.com/snapshots/homepage-latest.json`,
check `generated_at` is after the last ingestion and
`captured_at_max` matches the homepage capture date.

## Update 2026-12-26: GitHub-branch route (no card)

R2 was never activated (no bucket/secrets/Vercel env; publisher wrote
a local fallback dir and the homepage fell back to the API every
time). R2's free tier requires a payment method on file, and Adam
does not want a monthly database bill. Replacement, branch
`feature/github-snapshot-db-measure-dec26`: the ingestion workflow
seeds last-good from the orphan `snapshots` branch, runs the same
publisher/validation, then `scripts/publish_snapshot_to_branch.sh`
force-pushes only `snapshots/homepage-latest.json` +
`snapshots/facets-latest.json` as one parentless commit using the
built-in workflow token (`permissions: contents: write`). The repo
is public and the snapshot is public homepage bid data, so serving
from `raw.githubusercontent.com` changes no privacy. Raw cache is
~5 min (verified `Cache-Control: max-age=300`); the homepage fetch
is server-side, so CORS does not apply, and `res.json()` parses the
body regardless of the text/plain content type. GitHub Pages is not
enabled on the repo and enabling it is a settings change, so raw is
the no-settings route. Activation after merge: set Vercel
`SNAPSHOT_BASE_URL=https://raw.githubusercontent.com/apz100/GrainHub/snapshots`
and redeploy; stale >26h still ignored, API fallback unchanged,
failed publish never touches last-good. Egress estimate unchanged
(labelled): board reads become ~0.09 GB/month of Supabase reads to
build the snapshot twice daily; reader traffic hits GitHub.
