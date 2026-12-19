"""Temporary probe 3: exact DOM for StoneX/Gateway/Ray/Ritzville/Marketplace."""
from __future__ import annotations

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")


def main() -> None:
    r = requests.get("https://ritzwhse.com/cashbidssingle-1490",
                     headers={"User-Agent": UA}, timeout=30)
    soup = BeautifulSoup(r.text, "lxml")
    cb = soup.select_one(".cbmod")
    print("RITZVILLE cbmod text:", cb.get_text(" | ", strip=True)[:1500] if cb else None)
    print("RITZVILLE cbmod html:", str(cb)[:2500] if cb else None)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        def page_for(url):
            ctx = browser.new_context(user_agent=UA, viewport={"width": 1400, "height": 1000})
            page = ctx.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            except Exception as exc:  # noqa: BLE001
                print("goto err", exc)
            page.wait_for_timeout(10_000)
            return ctx, page

        # StoneX structure via Ag Valley frame
        ctx, page = page_for("https://agvalley.com/cash-bids/")
        for frame in page.frames:
            if "stonehedge" in frame.url:
                html = frame.content()
                s = BeautifulSoup(html, "lxml")
                for cls in ("bid-group", "bid-table"):
                    el = s.select_one(f".{cls}")
                    print(f"\nSTONEX .{cls} html:", str(el)[:3000] if el else None)
        ctx.close()

        # Gateway DOM around first location heading
        ctx, page = page_for("https://fscooperatives.com/gatewayfs/agriculture/cash-bids")
        for _ in range(4):
            page.mouse.wheel(0, 1200)
            page.wait_for_timeout(1_500)
        s = BeautifulSoup(page.content(), "lxml")
        node = s.find(string=lambda t: t and t.strip() == "Chalfin")
        print("\nGATEWAY Chalfin node:", node)
        if node:
            el = node.parent
            for _ in range(5):
                el = el.parent
                print(" ancestor", el.name, el.get("class"), el.get("id"))
            print("GATEWAY html:", str(el)[:4000])
        ctx.close()

        # Marketplace card/table structure
        for name, url in (("fvc", "https://fvc.marketplace.barchart.com/cash-bids"),
                          ("bartlett", "https://brt.marketplace.barchart.com/cash-bids")):
            ctx, page = page_for(url)
            s = BeautifulSoup(page.content(), "lxml")
            tbl = s.find("table")
            print(f"\n{name} tables={len(s.find_all('table'))} first table html:", str(tbl)[:2000] if tbl else None)
            if tbl:
                card = tbl.find_parent("div", class_=lambda c: c and "rounded-2xl" in c)
                print(f"{name} card text:", card.get_text(" ", strip=True)[:600] if card else None)
            ctx.close()

        # Ray Carroll frame URL variants (basis / futures columns?)
        ctx, page = page_for("https://www.ray-carroll.com")
        base = ("https://www.ray-carroll.com/index.cfm?show=87&showMenu=false"
                "&layout=combined_table_by_location&commodity=corn&formatted=true")
        for cols in ("cash-price,basis", "basis,cash-price", "cash-price,basis,futures-month",
                     "all", ""):
            url = base + (f"&showColumns={cols}" if cols else "")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30_000)
                page.wait_for_timeout(3_000)
                text = BeautifulSoup(page.content(), "lxml").get_text(" ", strip=True)
                print(f"\nRAY cols={cols!r} title={page.title()!r} text={text[:700]!r}")
            except Exception as exc:  # noqa: BLE001
                print(f"\nRAY cols={cols!r} ERR {exc}")
        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
