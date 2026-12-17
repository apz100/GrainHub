import sys
sys.path.insert(0,"GrainBids/grainbids/apps/api")
from playwright.sync_api import sync_playwright
from app.platform.market_data.sources import us_dtn_source as d, us_agricharts_source as a
print("gold rows", len(a.fetch_gold_eagle()))
with sync_playwright() as p:
    b=p.chromium.launch(headless=True); pg=b.new_context(user_agent=d._HEADERS_UA).new_page()
    reqs=[]; pg.on("response",lambda r: reqs.append((r.status,r.url[:180])) if any(w in r.url.lower() for w in ("dtn","cashbid","cash-bid")) else None)
    pg.goto("https://gpreinc.com/corn-bids/",wait_until="domcontentloaded",timeout=60000)
    pg.wait_for_timeout(8000)
    try: pg.get_by_role("button",name="Accept").first.click(timeout=3000)
    except Exception: pass
    # try selecting a location
    try:
        pg.select_option("#bidsLocationSelect", index=1); print("selected location 1")
    except Exception as e: print("select err",e)
    pg.wait_for_timeout(25000)
    from bs4 import BeautifulSoup
    s=BeautifulSoup(pg.content(),"lxml"); c=s.find(id="dtn_cashBids_container")
    print("green container",c.get_text(" ",strip=True)[:1000] if c else None,"tables",len(s.find_all("table")))
    print("dtn responses",reqs[:20])
    # inline scripts mentioning widget config
    for sc in s.find_all("script"):
        t=sc.get_text()
        if "dtn" in t.lower() or "cashbid" in t.lower(): print("script",t[:600])
    b.close()
