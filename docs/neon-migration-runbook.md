# Neon migration runbook (side project, $0, no rush)

Why: Supabase Free egress quota (5GB) restricted Auth Dec 28;
Neon Free = 1GB storage/project, 5GB egress/project, Postgres
drop-in. Egress ceiling is the same — snapshot serving stays.

## Adam step (only one)
Create free Neon account (neon.tech, no card), new project
`grainbids`, region closest to Render (US East), copy the
**pooled** connection string. Paste it into Render/GitHub
secrets yourself or hand to Dale via secure entry — never chat/git.

## Env checklist (cutover day only)
- Render grainhub-api: `DATABASE_URL` = Neon pooled URL
  (`-pooler` host, `sslmode=require` auto-added by session.py)
- GitHub secrets: `DATABASE_URL` (ingestion/report workflows)
- Vercel: no DB env (web talks to API); Supabase public keys
  become unused once self-hosted auth is sole path
- Keep old Supabase URL saved as `DATABASE_URL_SUPABASE_BACKUP`

## Cutover
1. Pause ingestion (disable workflow), note time.
2. `SOURCE_DATABASE_URL=<supabase> TARGET_DATABASE_URL=<neon direct> scripts/neon_migrate.sh`
3. `python scripts/neon_verify_counts.py` — all OK.
4. Swap Render + GitHub `DATABASE_URL`, redeploy API.
5. Verify: /health, homepage prices, signup+login, one ingestion run.
6. Re-enable ingestion. Keep Supabase untouched 2 weeks.

## Rollback
Swap `DATABASE_URL` back to Supabase value, redeploy. Data
written to Neon after cutover would need re-dump — rollback
cleanest within first day.

## Egress discipline (unchanged)
Public reads via GitHub-branch snapshot, cache headers,
twice-daily ingestion only, retention keeps DB <1GB.
Monitor Neon usage monthly; 5GB egress suspends compute.
