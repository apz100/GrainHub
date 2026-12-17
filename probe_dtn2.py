import sys
sys.path.insert(0,"GrainBids/grainbids/apps/api")
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from app.platform.market_data.sources import us_dtn_source as d, marketplace_source as m
sites={k:d.US_DTN_SITES[k][1] for k in ["elite_octane","sunrise","al_corn","green_plains","kanza_coop"]}
sites["fvc"]="https://fvc.marketplace-dev.barchart.com/cash-bids"
sites["gold_eagle"]="https://gold.marketplace.barchart.com/cash-bids"
for key,url in sites.items():
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True); pg=b.new_context(user_agent=d._HEADERS_UA).new_page()
        msgs=[]; pg.on("console",lambda x:msgs.append(x.text[:200])); pg.on("pageerror",lambda e:msgs.append("PAGEERR "+str(e)[:200]))
        try: pg.goto(url,wait_until="domcontentloaded",timeout=60000)
        except Exception as e: print(key,"goto",e)
        pg.wait_for_timeout(25000)
        print("\n===",key,pg.url,pg.title())
        for fr in pg.frames:
            try:
                html=fr.content(); s=BeautifulSoup(html,"lxml")
                print(" frame",fr.url[:160],"len",len(html),"tables",len(s.find_all("table")))
                for t in s.find_all("table")[:4]:
                    rows=[[c.get_text(" ",strip=True) for c in r.find_all(["th","td"])] for r in t.find_all("tr")[:4]]
                    print("  table",rows)
                txt=s.get_text(" ",strip=True)
                print("  text",txt[:600])
                scripts=[x.get("src") for x in s.find_all("script") if x.get("src")]
                print("  scripts",[x for x in scripts if any(w in x.lower() for w in ("dtn","cash","barchart","marketplace","cihedging","aghost"))][:8])
            except Exception as e: print(" frame err",e)
        print(" console",msgs[:6])
        b.close()
