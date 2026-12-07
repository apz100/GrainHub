"""TEMP probe — Farmbucks blocked-4 boards: render + dump (delete before merge).

Renders each board with Playwright and saves the rendered HTML under
the dump dir, printing a short table summary per board. Used to learn
the real rendered table shapes before writing the adapters.
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URLS = {
    "fvc": "https://fvc.marketplace-dev.barchart.com/cash-bids",
    "country_visions": "https://www.countryvisionscoop.com/grain",
    "ursa": "https://www.aghost.net/e0046401/index.cfm?show=11&mid=3",
    "michael_foods": "https://michaelfoodscashbids.com/index.cfm?show=11&mid=3",
}

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "farmbucks4-dumps")
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for key, url in URLS.items():
            ctx = browser.new_context(user_agent=UA)
            page = ctx.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            except Exception as e:
                print(f"[{key}] goto error: {e}")
            try:
                page.wait_for_selector("table", timeout=60_000)
            except Exception:
                print(f"[{key}] no table appeared within 60s")
            # Widgets (DTN content-services, AgHost portal, Marketplace
            # hydration) fill their tables well after first paint.
            page.wait_for_timeout(20_000)
            html = page.content()
            (out / f"{key}.html").write_text(html, encoding="utf-8")
            tables = page.query_selector_all("table")
            print(f"[{key}] title={page.title()!r} tables={len(tables)} html_bytes={len(html)}")
            for i, t in enumerate(tables):
                text = (t.inner_text() or "").strip()
                if len(text) > 60 and any(
                    k in text.lower() for k in ("cash", "basis", "delivery")
                ):
                    print(f"[{key}] table {i} ({len(text)} chars): {text[:400]!r}")
            ctx.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
