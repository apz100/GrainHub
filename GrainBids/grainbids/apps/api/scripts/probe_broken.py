"""Temporary probe 2: DOM structure for remaining broken boards. No DB."""
from __future__ import annotations

import re

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")

GETS = [
    ("fvc_prod", "https://fvc.marketplace.barchart.com/cash-bids"),
    ("brt_prod", "https://brt.marketplace.barchart.com/cash-bids"),
    ("gold_own", "https://www.goldeaglecoop.com/grain/cash-bids"),
    ("ritzville", "https://ritzwhse.com/cashbidssingle-1490"),
    ("ray_basis", "https://www.ray-carroll.com/index.cfm?show=87&showMenu=false&layout=combined_table_by_location&commodity=corn&showColumns=cash-price,basis"),
    ("ray_all", "https://www.ray-carroll.com/index.cfm?show=87&showMenu=false&layout=combined_table_by_location&commodity=corn"),
]

PAGES = [
    ("ag_valley", "https://agvalley.com/cash-bids/"),
    ("frontier_coop", "https://www.frontiercooperative.com/grain/cash-bids"),
    ("central_united", "https://www.centralunitedcoop.com"),
    ("gateway_fs", "https://fscooperatives.com/gatewayfs/agriculture/cash-bids"),
    ("brubaker", "https://dtn.brubakergrain.com/"),
    ("fvc_prod", "https://fvc.marketplace.barchart.com/cash-bids"),
    ("brt_prod", "https://brt.marketplace.barchart.com/cash-bids"),
]


def snippet(name: str, html: str) -> None:
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ", strip=True)
    print(f"\n=== {name} len={len(html)} title={soup.title.get_text(strip=True) if soup.title else ''!r}")
    print(" iframes:", [i.get("src") for i in soup.find_all("iframe")][:8])
    print(" scripts:", [s.get("src") for s in soup.find_all("script") if s.get("src") and any(k in s.get("src") for k in ("cash", "bid", "dtn", "stonex", "bushel", "widget"))][:8])
    for kw in ("Cash Bids", "Basis", "cbmod", "cashbid", "stonehedge", "No cash bids"):
        idx = text.lower().find(kw.lower())
        if idx >= 0:
            print(f" text@{kw}: {text[max(0,idx-100):idx+500]!r}")
    # class names containing bid/cash
    classes = set()
    for el in soup.find_all(True):
        for c in el.get("class") or []:
            if any(k in c.lower() for k in ("bid", "cash", "stonex")):
                classes.add(c)
    print(" bid classes:", sorted(classes)[:40])


def main() -> None:
    for name, url in GETS:
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
            print(f"\nGET {name} status={r.status_code} final={r.url} len={len(r.text)}")
            snippet(name, r.text)
            if name == "ritzville":
                for m in re.finditer(r".{0,120}cbmod.{0,200}", r.text):
                    print(" cbmod:", m.group(0)[:320])
                    break
                print(" bushel mentions:", [m.group(0)[:200] for m in re.finditer(r".{0,60}bushel.{0,120}", r.text, re.I)][:4])
        except Exception as exc:  # noqa: BLE001
            print(f"\nGET {name} ERR {exc}")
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
                page.wait_for_timeout(8_000)
                # accept cookies / scroll to trigger lazy widgets
                for label in ("Accept all", "ACCEPT ALL COOKIES", "Accept All", "I Accept"):
                    try:
                        page.get_by_text(label, exact=False).first.click(timeout=2_000)
                        print(f" clicked {label!r}")
                        break
                    except Exception:
                        continue
                for _ in range(6):
                    page.mouse.wheel(0, 1200)
                    page.wait_for_timeout(1_500)
                page.wait_for_timeout(8_000)
                print(f"\n--- {name} final={page.url} frames={[f.url for f in page.frames]}")
                for fi, frame in enumerate(page.frames):
                    try:
                        snippet(f"{name}/frame{fi}", frame.content())
                    except Exception as exc:  # noqa: BLE001
                        print(f" frame{fi} ERR {exc}")
                if name == "brubaker":
                    soup = BeautifulSoup(page.content(), "lxml")
                    for i, tbl in enumerate(soup.find_all("table")):
                        if tbl.find("table") is not None:
                            continue
                        trs = tbl.find_all("tr")
                        rows = [[c.get_text(" ", strip=True)[:40] for c in tr.find_all(["th", "td"], recursive=False)] for tr in trs[:3]]
                        if any("cash" in c.lower() or "basis" in c.lower() for r in rows for c in r):
                            print(f" inner table[{i}] rows={len(trs)} {rows}")
            except Exception as exc:  # noqa: BLE001
                print(f"\n=== {name} ERR {exc}")
            finally:
                ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
