"""TEMP verification script for the more-sources boards batch.

DELETE BEFORE MERGE (with .github/workflows/verify-more-sources-
boards-temp.yml). Runs the six boards' fetch functions against the
live pages from a GitHub runner and prints a per-board summary.
No database, no secrets, no writes.

Exit 0 only when every board returns rows; exit 1 otherwise, with
a diagnostic render (page title + table headers) for any Playwright
board that came back empty, so the parser can be fixed from the log.
"""

from __future__ import annotations

import sys
import traceback

sys.path.insert(0, ".")

from playwright.sync_api import sync_playwright

from app.platform.market_data.sources import (
    bushel_source,
    cargill_source,
    cashbids_embed_source,
    nexus_source,
    us_dtn_source,
)


def _sample(rows, keys=("location", "commodity", "delivery_month", "cash_price", "basis", "futures_price")):
    if not rows:
        return None
    row = rows[0]
    return {key: row.get(key) for key in keys if key in row}


def _diag_render(playwright, url: str, label: str) -> None:
    """Best-effort diagnostic: what tables does the rendered page have?"""
    print(f"[DIAG {label}] re-rendering {url}")
    try:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            )
        )
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except Exception as exc:  # noqa: BLE001 — goto timeout tolerated
            print(f"[DIAG {label}] goto error: {exc!r}")
        page.wait_for_timeout(30_000)
        print(f"[DIAG {label}] title={page.title()!r}")
        tables = page.locator("table")
        print(f"[DIAG {label}] tables on page: {tables.count()}")
        for i in range(min(tables.count(), 3)):
            text = tables.nth(i).inner_text()[:600].replace("\n", " | ")
            print(f"[DIAG {label}] table {i}: {text}")
        body = page.locator("body").inner_text()[:400].replace("\n", " | ") if page.locator("body").count() else ""
        print(f"[DIAG {label}] body start: {body}")
        browser.close()
    except Exception:  # noqa: BLE001 — diagnostics must not mask the result
        traceback.print_exc()


def main() -> int:
    results: dict[str, int] = {}
    ok = True

    # Direct (no browser) boards — re-run live for one consolidated log.
    for label, fn in (
        ("marquis", cashbids_embed_source.fetch_marquis),
        ("dakota_mill", cashbids_embed_source.fetch_dakota_mill),
        ("nexus", nexus_source.fetch_nexus),
        ("winchester", bushel_source.fetch_winchester),
        ("winchester_3440", bushel_source.fetch_winchester_3440),
    ):
        try:
            result = fn()
            count = len(result["rows"])
            results[label] = count
            print(f"[VERIFY {label}] status={result['status']} rows={count} sample={_sample(result['rows'])}")
            if count == 0:
                ok = False
        except Exception:  # noqa: BLE001 — report, don't crash the run
            traceback.print_exc()
            results[label] = 0
            ok = False

    # Playwright boards.
    with sync_playwright() as playwright:
        for label, fn, url in (
            ("fcs", us_dtn_source.fetch_fcs, "https://www.farmerscoopsociety.com/cash-bids"),
            ("cargill", cargill_source.fetch_cargill, cargill_source.CARGILL_URL),
        ):
            try:
                frame = fn(playwright)
                count = len(frame)
                results[label] = count
                if count:
                    first = frame.iloc[0].to_dict()
                    print(f"[VERIFY {label}] rows={count} sample={first}")
                else:
                    print(f"[VERIFY {label}] rows=0")
                    ok = False
                    _diag_render(playwright, url, label)
            except Exception:  # noqa: BLE001 — report, don't crash the run
                traceback.print_exc()
                results[label] = 0
                ok = False

    print(f"[VERIFY SUMMARY] {results}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
