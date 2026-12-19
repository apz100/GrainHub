"""Temporary probe 7: remaining adapters + Ritzville network + Wilton http."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from app.services.source_registry import fetch_with_adapter, get_adapter

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")

KEYS = ["brubaker_grain", "hoffman_ag", "whiteleather", "gold_eagle",
        "wilton_farmers_union_elevator", "ray_carroll", "zeeland", "pdq",
        "bartlett_grain"]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(user_agent=UA)
        page = ctx.new_page()
        page.on("requestfailed", lambda r: print("REQFAIL", r.url[:160], r.failure))
        page.on("response", lambda r: print("RESP", r.status, r.url[:160]) if r.status >= 400 else None)
        try:
            page.goto("https://ritzwhse.com/cashbidssingle-1490",
                      wait_until="domcontentloaded", timeout=60_000)
        except Exception as exc:  # noqa: BLE001
            print("ritz goto ERR", exc)
        page.wait_for_timeout(20_000)
        soup = BeautifulSoup(page.content(), "lxml")
        cb = soup.select_one(".cbmod")
        print("RITZ cbmod html:", str(cb)[:1500] if cb else None)
        print("RITZ scripts:", [s.get("src") for s in soup.find_all("script") if s.get("src")][:20])
        ctx.close()
        for url in ("http://www.wiltonfarmerselevator.com/index.cfm?show=11&mid=5&theLocation=1&cmid=all&layout=19",
                    "http://wiltonfarmerselevator.com/index.cfm?show=11&mid=5&theLocation=1&cmid=all&layout=19"):
            ctx = browser.new_context(user_agent=UA)
            page = ctx.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                page.wait_for_timeout(15_000)
                text = BeautifulSoup(page.content(), "lxml").get_text(" ", strip=True)
                print(f"WILTON {url[:40]} final={page.url} title={page.title()!r} cash={'Cash Price' in text}")
            except Exception as exc:  # noqa: BLE001
                print(f"WILTON {url[:40]} ERR {exc}")
            ctx.close()
        browser.close()
    for key in KEYS:
        try:
            df = fetch_with_adapter(get_adapter(key))
            sample = ""
            if len(df):
                cols = [c for c in ("Location", "Name", "Delivery",
                                    "Bushel Cash Price", "Basis") if c in df.columns]
                sample = str(df[cols].head(2).to_dict("records"))[:350]
            print(f"RESULT {key} rows={len(df)} {sample}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"RESULT {key} ERR {type(exc).__name__}: {exc}", flush=True)


if __name__ == "__main__":
    main()
