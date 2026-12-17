import sys
sys.path.insert(0,"GrainBids/grainbids/apps/api")
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
with sync_playwright() as p:
    b=p.chromium.launch(headless=True); pg=b.new_page()
    pg.goto("https://goldeaglecoop.com/grain/cash-bids/",wait_until="domcontentloaded",timeout=60000)
    pg.wait_for_timeout(25000)
    s=BeautifulSoup(pg.content(),"lxml")
    print("tables",len(s.find_all("table")))
    for t in s.find_all("table")[:3]:
        print([[c.get_text(" ",strip=True) for c in r.find_all(["th","td"])] for r in t.find_all("tr")[:3]])
    print(s.get_text(" ",strip=True)[:500])
    b.close()
