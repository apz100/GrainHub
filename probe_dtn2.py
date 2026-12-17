import sys
sys.path.insert(0,"GrainBids/grainbids/apps/api")
from playwright.sync_api import sync_playwright
from app.platform.market_data.sources import us_dtn_source as d, us_agricharts_source as a
with sync_playwright() as p:
    df=d.fetch_green_plains(p); print("green rows",len(df)); print(df.head(8).to_string() if not df.empty else "")
with sync_playwright() as p:
    df=a.fetch_gold_eagle(p); print("gold rows",len(df)); print(df.head(8).to_string() if not df.empty else "")
