"""Temporary probe: render broken boards, print title/headers/snippet. No DB."""
from __future__ import annotations

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")

PAGES = [
    ("fvc", "https://fvc.marketplace-dev.barchart.com/cash-bids"),
    ("bartlett", "https://brt.marketplace-dev.barchart.com/cash-bids"),
    ("new_vision", "https://new.marketplace.barchart.com/cash-bids"),
    ("gold_eagle", "https://gold.marketplace.barchart.com/cash-bids"),
    ("ag_valley", "https://agvalley.com/cash-bids/"),
    ("central_united", "https://www.centralunitedcoop.com"),
    ("frontier_coop", "https://www.frontiercooperative.com/grain/cash-bids"),
    ("brubaker", "https://dtn.brubakergrain.com/"),
    ("hoffman", "https://dtn.hoffmanag.com/"),
    ("wilton", "https://www.wiltonfarmerselevator.com/index.cfm?show=11&mid=5&theLocation=1&cmid=all&layout=19"),
    ("ray_carroll", "https://www.ray-carroll.com"),
    ("gateway_fs", "https://fscooperatives.com/gatewayfs/agriculture/cash-bids"),
    ("heart_missouri", "http://www.heartofmissourimfa.com/index.cfm"),
    ("zeeland", "https://www.zfsinc.com/grain-bids/"),
    ("whiteleather", "https://www.whiteleathergrain.com/"),
    ("new_coop", "https://newcoop.com/cash-bids"),
]

GETS = [
    ("kokomo", "https://www.kokomograin.com/markets/cash.php?location_filter="),
    ("kokomo_agricharts", "https://kokomograin.agricharts.com/markets/cash.php"),
    ("pilgrims", "https://gnpcograin.com/markets/cash.php"),
    ("pilgrims_agricharts", "https://gnpcograin.agricharts.com/markets/cash.php"),
    ("ritzville", "https://ritzwhse.com/cashbidssingle-1490"),
    ("pdq_feed", "https://www.grainews.ca/market-update/feed/"),
]


def describe(name: str, html: str, url: str) -> None:
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else ""
    tables = soup.find_all("table")
    print(f"\n=== {name} url={url} title={title!r} len={len(html)} tables={len(tables)}")
    for i, tbl in enumerate(tables[:14]):
        trs = tbl.find_all("tr", recursive=False) or tbl.find_all("tr")
        rows = []
        for tr in trs[:3]:
            rows.append([c.get_text(" ", strip=True)[:40] for c in tr.find_all(["th", "td"], recursive=False)])
        print(f" table[{i}] rows={len(trs)} nested={tbl.find('table') is not None} {rows}")
    text = soup.get_text(" ", strip=True)
    print(f" text[:600]={text[:600]!r}")


def main() -> None:
    for name, url in GETS:
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
            print(f"\nGET {name} status={r.status_code} final={r.url} len={len(r.text)}")
            describe(name, r.text, r.url)
        except Exception as exc:  # noqa: BLE001
            print(f"\nGET {name} ERR {exc}")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for name, url in PAGES:
            ctx = browser.new_context(user_agent=UA)
            page = ctx.new_page()
            try:
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                except Exception as exc:  # noqa: BLE001
                    print(f"\n=== {name} goto ERR {exc}")
                page.wait_for_timeout(15_000)
                print(f"\n--- {name} final={page.url} title={page.title()!r} frames={len(page.frames)}")
                for fi, frame in enumerate(page.frames):
                    try:
                        describe(f"{name}/frame{fi}", frame.content(), frame.url)
                    except Exception as exc:  # noqa: BLE001
                        print(f" frame{fi} ERR {exc}")
            except Exception as exc:  # noqa: BLE001
                print(f"\n=== {name} ERR {exc}")
            finally:
                ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
