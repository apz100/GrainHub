import sys
sys.path.insert(0,"GrainBids/grainbids/apps/api")
from playwright.sync_api import sync_playwright
from app.platform.market_data.sources import us_dtn_source as d, marketplace_source as m
# verify fixed fetchers
for key in ["elite_octane","sunrise","al_corn","kanza_coop","green_plains"]:
    with sync_playwright() as p:
        df=getattr(d,"fetch_"+key)(p)
        print(key,"rows",len(df))
        if not df.empty: print(df.head(5).to_string())
with sync_playwright() as p:
    df=m.fetch_fvc(p); print("fvc rows",len(df)); print(df.head(5).to_string() if not df.empty else "")
# green plains interaction
with sync_playwright() as p:
    b=p.chromium.launch(headless=True); pg=b.new_context(user_agent=d._HEADERS_UA).new_page()
    pg.goto("https://gpreinc.com/corn-bids/",wait_until="domcontentloaded",timeout=60000)
    pg.wait_for_timeout(5000)
    for label in ["Accept","Allow all","Accept All"]:
        try: pg.get_by_role("button",name=label).first.click(timeout=3000); print("clicked",label); break
        except Exception: pass
    pg.wait_for_timeout(20000)
    from bs4 import BeautifulSoup
    s=BeautifulSoup(pg.content(),"lxml")
    c=s.find(id="dtn_cashBids_container")
    print("green container",c.get_text(" ",strip=True)[:800] if c else None,"tables",len(s.find_all("table")))
    b.close()
