import sys
sys.path.insert(0,"GrainBids/grainbids/apps/api")
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from app.platform.market_data.sources import us_dtn_source as d
sites={k:d.US_DTN_SITES[k][1] for k in ["elite_octane","sunrise","al_corn","green_plains","kanza_coop"]}
sites["gold_eagle"]="https://gold.marketplace.barchart.com/cash-bids"
sites["gold_site"]="https://www.goldeaglecoop.com/grain/cash-bids"
for key,url in sites.items():
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True); pg=b.new_context(user_agent=d._HEADERS_UA).new_page()
        try: pg.goto(url,wait_until="domcontentloaded",timeout=60000)
        except Exception as e: print(key,"goto",e)
        pg.wait_for_timeout(20000)
        s=BeautifulSoup(pg.content(),"lxml")
        print("\n===",key,pg.url)
        print(" selects",[(x.get("id"),x.get("name"),[o.get_text(" ",strip=True) for o in x.find_all("option")][:12]) for x in s.find_all("select")][:10])
        print(" links",[(a.get_text(" ",strip=True)[:40],a.get("href")) for a in s.find_all("a") if any(w in (a.get_text(" ",strip=True)+" "+str(a.get("href"))).lower() for w in ("cash bid","grain bid","corn bid"))][:12])
        print(" buttons",[x.get_text(" ",strip=True)[:50] for x in s.find_all("button")][:20])
        for i,t in enumerate(s.find_all("table")[:6]):
            ctx=[]
            el=t
            for _ in range(5):
                el=el.parent
                if el is None: break
                prev=el.find_previous(["h1","h2","h3","h4","h5"])
                if prev: ctx.append(prev.get_text(" ",strip=True)[:80])
                lab=el.get("id") or " ".join(el.get("class") or [])
                if lab: ctx.append(str(lab)[:80])
            print(" table",i,"ctx",ctx[:6])
        # widget containers
        for x in s.find_all(id=True):
            if any(w in x.get("id").lower() for w in ("dtn","cash","bid","target")):
                print(" container",x.name,x.get("id"),x.get_text(" ",strip=True)[:300])
        b.close()
