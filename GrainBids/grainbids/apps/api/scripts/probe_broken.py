"""Temporary probe 6: remaining zero-row boards DOM + parser attempts."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from app.platform.market_data.sources import aghost_source, us_agricharts_source, us_dtn_source
from app.platform.market_data.sources.bushel_source import parse_bushel_html, get_bushel_site

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")

PAGES = [
    ("brubaker", "https://dtn.brubakergrain.com/"),
    ("hoffman", "https://dtn.hoffmanag.com/"),
    ("whiteleather", "https://www.whiteleathergrain.com/"),
    ("gold_eagle", "https://goldeaglecoop.com/grain/cash-bids/"),
    ("ritzville", "https://ritzwhse.com/cashbidssingle-1490"),
    ("wilton_nowww", "https://wiltonfarmerselevator.com/index.cfm?show=11&mid=5&theLocation=1&cmid=all&layout=19"),
    ("ray_home", "https://www.ray-carroll.com"),
]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for name, url in PAGES:
            ctx = browser.new_context(user_agent=UA, viewport={"width": 1400, "height": 1000})
            page = ctx.new_page()
            try:
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                except Exception as exc:  # noqa: BLE001
                    print(f"\n=== {name} goto ERR {exc}")
                page.wait_for_timeout(20_000)
                for _ in range(4):
                    page.mouse.wheel(0, 1200)
                    page.wait_for_timeout(1_000)
                page.wait_for_timeout(5_000)
                html = page.content()
                soup = BeautifulSoup(html, "lxml")
                print(f"\n=== {name} final={page.url} title={page.title()!r} len={len(html)} tables={len(soup.find_all('table'))}")
                for i, tbl in enumerate(soup.find_all("table")):
                    if tbl.find("table") is not None:
                        continue
                    trs = tbl.find_all("tr")
                    rows = [[c.get_text(" ", strip=True)[:36] for c in tr.find_all(["th", "td"], recursive=False)] for tr in trs[:3]]
                    if any("cash" in c.lower() for r in rows for c in r):
                        print(f" table[{i}] rows={len(trs)} {rows}")
                if name in ("brubaker", "hoffman", "wilton_nowww"):
                    df = us_dtn_source._parse_cash_table(html, name)
                    print(f" parse_cash_table rows={len(df)}")
                    if len(df):
                        print(df.head(3).to_string())
                if name == "whiteleather":
                    df = aghost_source.parse_aghost_html(html, "", "Minerva")
                    print(f" parse_aghost rows={len(df)}")
                if name == "gold_eagle":
                    df = us_agricharts_source.parse_gold_eagle_html(html)
                    print(f" parse_gold rows={len(df)}")
                    text = soup.get_text(" ", strip=True)
                    idx = text.lower().find("cash price")
                    print(" text@cash:", text[max(0, idx - 200):idx + 600] if idx >= 0 else text[:600])
                if name == "ritzville":
                    cb = soup.select_one(".cbmod")
                    print(" cbmod text:", cb.get_text(" | ", strip=True)[:1200] if cb else None)
                    print(" parse_bushel:", parse_bushel_html(html, site=get_bushel_site("ritzville"))["status"],
                          len(parse_bushel_html(html, site=get_bushel_site("ritzville"))["rows"]))
                if name == "ray_home":
                    links = [(a.get_text(" ", strip=True), a.get("href")) for a in soup.find_all("a")
                             if "cash" in (a.get_text(" ", strip=True) + str(a.get("href"))).lower()]
                    print(" cash links:", links[:20])
            except Exception as exc:  # noqa: BLE001
                print(f"\n=== {name} ERR {exc}")
            finally:
                ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
