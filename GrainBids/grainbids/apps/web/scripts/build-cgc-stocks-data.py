#!/usr/bin/env python3
"""Build public/data/cgc-stocks.json from the CGC weekly archive extract.

Input: cgc_weekly_all_years.json (CGC Grain Statistics Weekly open CSVs,
crop years 2013-14..2026-27) produced by the grain-data warehouse extract.
Output: compact arrays [metric][region][grain] -> per-week kt values
(null = not published that week), fetched client-side by /research/cgc-stocks.

Usage: build-cgc-stocks-data.py [input.json] [output.json]
"""
import json
import sys

src = sys.argv[1] if len(sys.argv) > 1 else "cgc_weekly_all_years.json"
dst = sys.argv[2] if len(sys.argv) > 2 else "public/data/cgc-stocks.json"

d = json.load(open(src))
weeks = d["weeks"]
regions = sorted({k.split("|")[1] for k in d["stocks"]})
grains = sorted({k.split("|")[2] for k in d["stocks"]})
metrics = ["stocks", "receipts", "exports", "domestic"]
wi = {w: i for i, w in enumerate(weeks)}

data = {}
for m in metrics:
    grid = {r: {g: [None] * len(weeks) for g in grains} for r in regions}
    for key, val in d[m].items():
        w, r, g = key.split("|")
        if w in wi and r in grid and g in grid[r]:
            grid[r][g][wi[w]] = round(val, 1)
    data[m] = grid

out = {
    "source": d["source"],
    "units": d["units"],
    "latest": d["latest"],
    "weeks": weeks,
    "regions": regions,
    "grains": grains,
    "metrics": metrics,
    "data": data,
}
with open(dst, "w") as f:
    json.dump(out, f, separators=(",", ":"))
print(f"{dst}: {len(weeks)} weeks {weeks[0]}..{weeks[-1]}, "
      f"{len(regions)} regions, {len(grains)} grains, {len(metrics)} metrics")
