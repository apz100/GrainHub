"""Temporary probe 8: DTN classic host variants + Bartlett headings."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")

URLS = [
    "http://dtn.brubakergrain.com/",
    "https://www.brubakergrain.com/",
    "http://dtn.hoffmanag.com/",
    "https://www.hoffmanag.com/",
    "https://whiteleathergrain.com/",
    "http://www.whiteleathergrain.com/",
    "https://ray-carroll.com/",
    "http://www.ray-carroll.com/",
]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for url in URLS:
            ctx = browser.new_context(user_agent=UA)
            page = ctx.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                page.wait_for_timeout(12_000)
                text = BeautifulSoup(page.content(), "lxml").get_text(" ", strip=True)
                print(f"HOST {url} final={page.url} title={page.title()!r} cash={'Cash Price' in text} len={len(text)}")
            except Exception as exc:  # noqa: BLE001
                print(f"HOST {url} ERR {exc}")
            ctx.close()
        # Bartlett heading structure
        ctx = browser.new_context(user_agent=UA)
        page = ctx.new_page()
        page.goto("https://brt.marketplace.barchart.com/cash-bids",
                  wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_timeout(15_000)
        soup = BeautifulSoup(page.content(), "lxml")
        tbl = soup.find("table")
        if tbl:
            el = tbl
            for _ in range(6):
                el = el.parent
                print("BARTLETT ancestor", el.name, el.get("class"),
                      el.get_text(" ", strip=True)[:220])
        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
