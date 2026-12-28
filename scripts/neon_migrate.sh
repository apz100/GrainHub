#!/usr/bin/env bash
# Supabase -> Neon migration (side-project pace, Adam Dec 28). $0.
# Usage: SOURCE_DATABASE_URL=... TARGET_DATABASE_URL=... scripts/neon_migrate.sh
# URLs come from env only, never commit/print them. Dump is custom
# format, public schema only (no Supabase auth/storage schemas;
# self-hosted auth lives in public.users since Dec 28).
set -euo pipefail
: "${SOURCE_DATABASE_URL:?set SOURCE_DATABASE_URL (Supabase direct/session pooler)}"
: "${TARGET_DATABASE_URL:?set TARGET_DATABASE_URL (Neon direct, not -pooler, for restore)}"
DUMP="${DUMP_FILE:-/tmp/grainbids-neon-migration.dump}"
pg_dump "$SOURCE_DATABASE_URL" --format=custom --schema=public \
  --no-owner --no-privileges --file="$DUMP"
pg_restore --dbname="$TARGET_DATABASE_URL" --no-owner --no-privileges \
  --exit-on-error "$DUMP"
echo "restore done; verify: SOURCE_DATABASE_URL=.. TARGET_DATABASE_URL=.. python scripts/neon_verify_counts.py"
