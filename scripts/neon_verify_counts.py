#!/usr/bin/env python3
"""Row-count parity check source vs target (env URLs, never printed)."""
import os, sys
import psycopg

TABLES = ["users", "organizations", "sources", "normalized_prices",
          "locations", "price_alert_rules", "newsletter_subscribers"]

def counts(url):
    with psycopg.connect(url) as c, c.cursor() as cur:
        out = {}
        for t in TABLES:
            try:
                cur.execute(f'SELECT count(*) FROM "{t}"')
                out[t] = cur.fetchone()[0]
            except Exception as e:
                out[t] = f"ERR {type(e).__name__}"
                c.rollback()
        return out

src, dst = counts(os.environ["SOURCE_DATABASE_URL"]), counts(os.environ["TARGET_DATABASE_URL"])
bad = 0
for t in TABLES:
    ok = src[t] == dst[t]
    bad += not ok
    print(f"{t}: source={src[t]} target={dst[t]} {'OK' if ok else 'MISMATCH'}")
sys.exit(1 if bad else 0)
