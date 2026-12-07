"""TEMP — Farmbucks blocked-4 adapter verification run 2 (delete before merge).

Runs the four new adapters live with Playwright and prints row counts
+ sample rows. Run locally from the api dir with the main venv:
  python /tmp/verify-farmbucks4-run2.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "GrainBids/grainbids/apps/api"))

from playwright.sync_api import sync_playwright

from app.platform.market_data.sources import (
    aghost_source,
    marketplace_source,
    us_dtn_source,
)


def _show(key, frame):
    print(f"\n[{key}] rows={len(frame)}")
    if frame.empty:
        return
    print("  locations:", sorted(frame["Location"].unique().tolist()))
    print("  commodities:", sorted(frame["Name"].unique().tolist()))
    cols = ["Location", "Name", "Delivery", "Futures Month", "Bushel Cash Price", "Basis", "Futures Price", "Change"]
    print(frame[cols].head(4).to_string(index=False))
    print(frame[cols].tail(2).to_string(index=False))


def main() -> int:
    with sync_playwright() as pw:
        _show("fvc", marketplace_source.fetch_fvc(pw))
        _show("country_visions", us_dtn_source.fetch_country_visions(pw))
        _show("ursa", aghost_source.fetch_ursa(pw))
        _show("michael_foods", aghost_source.fetch_michael_foods(pw))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
