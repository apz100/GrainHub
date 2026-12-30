from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
import sys
from typing import Callable

import pandas as pd

from app.platform.market_data.service import get_sources_path


@dataclass(frozen=True)
class SourceAdapter:
    key: str
    module: str
    function: str
    mode: str
    source_class: str
    default_poll_minutes: int
    default_timeout_seconds: int


ADAPTERS: dict[str, SourceAdapter] = {
    "agricharts": SourceAdapter("agricharts", "agricharts_source", "fetch_agricharts_bids", "playwright", "scraper", 15, 90),
    "andersons": SourceAdapter("andersons", "andersons_source", "fetch_andersons_all", "direct", "api", 10, 60),
    "bunge": SourceAdapter("bunge", "bunge_source", "fetch_bunge_all", "playwright", "scraper", 15, 90),
    "dg_global": SourceAdapter("dg_global", "dg_global_source", "fetch_dg_global", "direct_dict", "scraper", 15, 90),
    "ganaraska": SourceAdapter("ganaraska", "ganaraska_source", "fetch_ganaraska", "playwright", "scraper", 15, 90),
    "glg": SourceAdapter("glg", "glg_source", "fetch_glg_all", "playwright", "scraper", 15, 90),
    "hensall": SourceAdapter("hensall", "hensall_source", "fetch_hensall", "playwright", "scraper", 15, 180),
    "lac": SourceAdapter("lac", "lac_source", "fetch_lac_all", "direct_dict", "scraper", 15, 180),
    "snobelen": SourceAdapter("snobelen", "snobelen_source", "fetch_snobelen_all", "playwright", "scraper", 15, 90),
    "wanstead": SourceAdapter("wanstead", "wanstead_source", "fetch_wanstead_all", "playwright", "scraper", 15, 90),
    "collwest": SourceAdapter("collwest", "collwest_source", "fetch_collwest", "direct_dict", "scraper", 15, 90),
    "mae_mart": SourceAdapter("mae_mart", "mae_mart_source", "fetch_mae_mart", "direct_dict", "scraper", 15, 90),
    "north_gower": SourceAdapter("north_gower", "north_gower_source", "fetch_north_gower_latest", "direct_dict", "scraper", 15, 90),
    "mapleview": SourceAdapter("mapleview", "mapleview_source", "fetch_mapleview", "direct_dict", "scraper", 15, 90),
    "fac": SourceAdapter("fac", "bushel_source", "fetch_fac", "direct_dict", "scraper", 15, 90),
    "homeland": SourceAdapter("homeland", "bushel_source", "fetch_homeland", "direct_dict", "scraper", 15, 90),
    "chandler_feed": SourceAdapter("chandler_feed", "bushel_source", "fetch_chandler_feed", "direct_dict", "scraper", 15, 90),
    "cameron_coop": SourceAdapter("cameron_coop", "bushel_source", "fetch_cameron_coop", "direct_dict", "scraper", 15, 90),
    "cgs": SourceAdapter("cgs", "bushel_source", "fetch_cgs", "direct_dict", "scraper", 15, 90),
    "almota": SourceAdapter("almota", "bushel_source", "fetch_almota", "direct_dict", "scraper", 15, 90),
    "williams_gin": SourceAdapter("williams_gin", "bushel_source", "fetch_williams_gin", "direct_dict", "scraper", 15, 90),
    "rugby": SourceAdapter("rugby", "bushel_source", "fetch_rugby", "direct_dict", "scraper", 15, 90),
    "lake_norden": SourceAdapter("lake_norden", "bushel_source", "fetch_lake_norden", "direct_dict", "scraper", 15, 90),
    "united_coop": SourceAdapter("united_coop", "bushel_source", "fetch_united_coop", "direct_dict", "scraper", 15, 90),
    "forest_river": SourceAdapter("forest_river", "bushel_source", "fetch_forest_river", "direct_dict", "scraper", 15, 90),
    "ace_ethanol": SourceAdapter("ace_ethanol", "bushel_source", "fetch_ace_ethanol", "direct_dict", "scraper", 15, 90),
    "alliance_grain": SourceAdapter("alliance_grain", "bushel_source", "fetch_alliance_grain", "direct_dict", "scraper", 15, 90),
    "agp": SourceAdapter("agp", "bushel_source", "fetch_agp", "direct_dict", "scraper", 15, 180),
    "river_valley": SourceAdapter("river_valley", "river_valley_source", "fetch_river_valley", "direct_dict", "scraper", 15, 120),
    "synergy": SourceAdapter("synergy", "bushel_source", "fetch_synergy", "direct_dict", "scraper", 15, 90),
    "wheaton_grain": SourceAdapter("wheaton_grain", "bushel_source", "fetch_wheaton_grain", "direct_dict", "scraper", 15, 90),
    "skyland": SourceAdapter("skyland", "bushel_source", "fetch_skyland", "direct_dict", "scraper", 15, 90),
    "winchester": SourceAdapter("winchester", "bushel_source", "fetch_winchester", "direct_dict", "scraper", 15, 90),
    "winchester_3440": SourceAdapter("winchester_3440", "bushel_source", "fetch_winchester_3440", "direct_dict", "scraper", 15, 90),
    "skyland_2730": SourceAdapter("skyland_2730", "bushel_source", "fetch_skyland_2730", "direct_dict", "scraper", 15, 90),
    "smithfield_bentonville": SourceAdapter("smithfield_bentonville", "bushel_source", "fetch_smithfield_bentonville", "direct_dict", "scraper", 15, 90),
    "agtegra": SourceAdapter("agtegra", "cashbids_embed_source", "fetch_agtegra", "direct_dict", "scraper", 15, 90),
    "heritage_coop": SourceAdapter("heritage_coop", "cashbids_embed_source", "fetch_heritage_coop", "direct_dict", "scraper", 15, 90),
    "linn_coop": SourceAdapter("linn_coop", "cashbids_embed_source", "fetch_linn_coop", "direct_dict", "scraper", 15, 90),
    "midway_coop": SourceAdapter("midway_coop", "cashbids_embed_source", "fetch_midway_coop", "direct_dict", "scraper", 15, 90),
    "ag_state": SourceAdapter("ag_state", "cashbids_embed_source", "fetch_ag_state", "direct_dict", "scraper", 15, 90),
    "superior_ag": SourceAdapter("superior_ag", "cashbids_embed_source", "fetch_superior_ag", "direct_dict", "scraper", 15, 90),
    "alcivia": SourceAdapter("alcivia", "cashbids_embed_source", "fetch_alcivia", "direct_dict", "scraper", 15, 90),
    "tgm": SourceAdapter("tgm", "cashbids_embed_source", "fetch_tgm", "direct_dict", "scraper", 15, 90),
    "pro_coop": SourceAdapter("pro_coop", "cashbids_embed_source", "fetch_pro_coop", "direct_dict", "scraper", 15, 90),
    "hull_coop": SourceAdapter("hull_coop", "cashbids_embed_source", "fetch_hull_coop", "direct_dict", "scraper", 15, 90),
    "stateline_coop": SourceAdapter("stateline_coop", "cashbids_embed_source", "fetch_stateline_coop", "direct_dict", "scraper", 15, 90),
    "evergreen_fs": SourceAdapter("evergreen_fs", "cashbids_embed_source", "fetch_evergreen_fs", "direct_dict", "scraper", 15, 90),
    "star_of_the_west": SourceAdapter("star_of_the_west", "cashbids_embed_source", "fetch_star_of_the_west", "direct_dict", "scraper", 15, 90),
    # More-sources boards batch (2026-12-06; Adam relaxed the
    # own-domain adapter rule for these six boards 2026-12-05 — their
    # bid data comes from third-party hosts: AgriCharts, StoneX,
    # DTN, Barchart, Bushel). Marquis + Dakota Mill are AgriCharts
    # cashbids embeds (verified live, direct_dict); Nexus is a static
    # HTML table board (verified live, direct_dict); FCS + Cargill
    # are JS-rendered boards needing a real browser (mode
    # "playwright", 180s — the widgets take ~20-25s to render).
    # Winchester is already registered (bushel_source, Cycle 11) and
    # verified live again 2026-12-06, so it needs no new entry here.
    "marquis": SourceAdapter("marquis", "cashbids_embed_source", "fetch_marquis", "direct_dict", "scraper", 15, 90),
    "dakota_mill": SourceAdapter("dakota_mill", "cashbids_embed_source", "fetch_dakota_mill", "direct_dict", "scraper", 15, 90),
    "nexus": SourceAdapter("nexus", "nexus_source", "fetch_nexus", "direct_dict", "scraper", 15, 90),
    "fcs": SourceAdapter("fcs", "us_dtn_source", "fetch_fcs", "playwright", "scraper", 15, 180),
    "cargill": SourceAdapter("cargill", "cargill_source", "fetch_cargill", "playwright", "scraper", 15, 180),
    # Farmbucks blocked-4 batch (2026-12-07): the four Farmbucks names
    # blocked by the old own-domain rule, built under Adam's Dec 5
    # relaxation ("scrape the public boards"). All four are
    # JS-rendered boards needing a real browser (mode "playwright",
    # 180s): FVC is a Barchart Marketplace Next.js board (17
    # locations), Country Visions is the modern DTN content-services
    # widget (10 locations), Ursa + Michael Foods are DTN AgHost
    # portal boards (default location only: Meyer / Wakefield).
    "fvc": SourceAdapter("fvc", "marketplace_source", "fetch_fvc", "playwright", "scraper", 15, 180),
    "country_visions": SourceAdapter("country_visions", "us_dtn_source", "fetch_country_visions", "playwright", "scraper", 15, 180),
    "ursa": SourceAdapter("ursa", "aghost_source", "fetch_ursa", "playwright", "scraper", 15, 180),
    "michael_foods": SourceAdapter("michael_foods", "aghost_source", "fetch_michael_foods", "playwright", "scraper", 15, 180),
    # Gold Eagle's own-site AgriCharts board only: the Marketplace
    # slug gold.* is Golden Belt Cooperative with no bids
    # (2026-12-18 probe) — a duplicate marketplace entry here used
    # to overwrite this adapter and return no rows every poll.
    "gold_eagle": SourceAdapter("gold_eagle", "us_agricharts_source", "fetch_gold_eagle", "playwright", "scraper", 15, 180),
    # Overnight batch 2026-12-17 (Ray Carroll / NEW Coop / New
    # Vision / Mercer / Cardinal / Frontier Ag): Mercer is a static
    # AgriCharts writeBidRow page (152 rows verified live, direct);
    # the other five are JS/challenge boards rendered in playwright
    # mode (180s) — New Vision Barchart Marketplace, Frontier Ag
    # modern DTN widget, Ray Carroll classic DTN iframes, Cardinal
    # CIH widget (two plant pages), NEW Coop Cloudflare page.
    "mercer_landmark": SourceAdapter("mercer_landmark", "us_agricharts_source", "fetch_mercer_landmark", "direct", "scraper", 15, 90),
    "new_vision": SourceAdapter("new_vision", "marketplace_source", "fetch_new_vision", "playwright", "scraper", 15, 180),
    "frontier_ag": SourceAdapter("frontier_ag", "us_dtn_source", "fetch_frontier_ag", "playwright", "scraper", 15, 180),
    "ray_carroll": SourceAdapter("ray_carroll", "us_dtn_source", "fetch_ray_carroll", "playwright", "scraper", 15, 180),
    "cardinal_ethanol": SourceAdapter("cardinal_ethanol", "us_dtn_source", "fetch_cardinal_ethanol", "playwright", "scraper", 15, 180),
    "new_coop": SourceAdapter("new_coop", "new_coop_source", "fetch_new_coop", "playwright", "scraper", 15, 180),
    # Next-shortlist batch 2026-12-17: Bartlett Grain (Barchart
    # Marketplace public board), Gateway FS (FS Cooperatives DTN
    # widget), Heart of Missouri MFA (classic DTN town tables).
    # All JS-rendered, Playwright mode; first production ingestion
    # after merge + seed proves rows.
    "bartlett_grain": SourceAdapter("bartlett_grain", "marketplace_source", "fetch_bartlett_grain", "playwright", "scraper", 15, 180),
    "gateway_fs": SourceAdapter("gateway_fs", "us_dtn_source", "fetch_gateway_fs", "playwright", "scraper", 15, 180),
    "heart_of_missouri_mfa": SourceAdapter("heart_of_missouri_mfa", "us_dtn_source", "fetch_heart_of_missouri_mfa", "playwright", "scraper", 15, 180),
    "cfe": SourceAdapter("cfe", "cashbids_embed_source", "fetch_cfe", "direct_dict", "scraper", 15, 90),
    "cva": SourceAdapter("cva", "cashbids_embed_source", "fetch_cva", "direct_dict", "scraper", 15, 90),
    "ias": SourceAdapter("ias", "cashbids_embed_source", "fetch_ias", "direct_dict", "scraper", 15, 90),
    # Shortlist boards batch (2026-12-17).
    "one_earth": SourceAdapter("one_earth", "bushel_source", "fetch_one_earth", "direct_dict", "scraper", 15, 90),
    "north_dakota_mill": SourceAdapter("north_dakota_mill", "bushel_source", "fetch_north_dakota_mill", "direct_dict", "scraper", 15, 90),
    "siouxland_energy": SourceAdapter("siouxland_energy", "us_agricharts_source", "fetch_siouxland_energy", "direct", "scraper", 15, 90),
    "farmers_cooperative_elevator": SourceAdapter("farmers_cooperative_elevator", "us_agricharts_source", "fetch_farmers_cooperative_elevator", "direct", "scraper", 15, 90),
    "alliance_ag": SourceAdapter("alliance_ag", "cashbids_embed_source", "fetch_alliance_ag", "direct_dict", "scraper", 15, 90),
    "mkc_producer_ag": SourceAdapter("mkc_producer_ag", "cashbids_embed_source", "fetch_mkc_producer_ag", "direct_dict", "scraper", 15, 90),
    "centerra": SourceAdapter("centerra", "us_dtn_source", "fetch_centerra", "playwright", "scraper", 15, 180),
    "zeeland": SourceAdapter("zeeland", "us_dtn_source", "fetch_zeeland", "playwright", "scraper", 15, 180),
    "whiteleather": SourceAdapter("whiteleather", "aghost_source", "fetch_whiteleather", "playwright", "scraper", 15, 180),
    "tharaldson": SourceAdapter("tharaldson", "aghost_source", "fetch_tharaldson", "playwright", "scraper", 15, 180),
    "chs_illinois": SourceAdapter("chs_illinois", "chs_illinois_source", "fetch_chs_illinois", "direct_dict", "scraper", 15, 90),
    "luckey": SourceAdapter("luckey", "luckey_source", "fetch_luckey", "direct_dict", "scraper", 15, 90),
    "cpi": SourceAdapter("cpi", "cpi_source", "fetch_cpi", "direct_dict", "scraper", 15, 90),
    "arthur": SourceAdapter("arthur", "arthur_source", "fetch_arthur", "direct_dict", "scraper", 15, 90),
    # Quebec + Prairies batch (2026-11-29): NOT per-elevator bid
    # boards — johnstons emits price_kind "trade", grainwiz/pdq
    # emit "regional_average" (migration 0024).
    "johnstons": SourceAdapter("johnstons", "johnstons_source", "fetch_johnstons", "direct_dict", "scraper", 15, 90),
    "grainwiz": SourceAdapter("grainwiz", "grainwiz_source", "fetch_grainwiz", "direct_dict", "scraper", 15, 90),
    "pdq": SourceAdapter("pdq", "pdq_source", "fetch_pdq", "direct_dict", "scraper", 15, 90),
    # Non-AMS expansion (2026-12-17): PGQ Quebec FAB-ferme monthly
    # averages (regional_average); Bunge Moose Jaw terminal net
    # cash via SaskAgToday republication (posted_cash — Bunge's
    # own board is account-only myBunge).
    "pgq": SourceAdapter("pgq", "pgq_source", "fetch_pgq", "direct_dict", "scraper", 15, 90),
    "bunge_moose_jaw": SourceAdapter("bunge_moose_jaw", "bunge_moose_jaw_source", "fetch_bunge_moose_jaw", "direct_dict", "scraper", 15, 90),
    # Prairie provincial weekly tables (2026-12-17): SK dashboard,
    # AB Weekly Crop Market Review PDF, MB Grain and Oilseed Prices
    # PDF — provincial/regional quotes, price_kind
    # "regional_average", never per-elevator bids.
    "saskatchewan_weekly": SourceAdapter("saskatchewan_weekly", "prairie_provincial_source", "fetch_saskatchewan_weekly", "direct_dict", "scraper", 15, 120),
    "alberta_weekly": SourceAdapter("alberta_weekly", "prairie_provincial_source", "fetch_alberta_weekly", "direct_dict", "scraper", 15, 90),
    "manitoba_weekly": SourceAdapter("manitoba_weekly", "prairie_provincial_source", "fetch_manitoba_weekly", "direct_dict", "scraper", 15, 90),
    # AMS Market News state grain bid reports (2026-11-30): 27 daily
    # state/regional-average PDFs from ams.usda.gov — NOT per-elevator
    # bids. They emit price_kind "regional_average" (migration 0024).
    # The v1.2 JSON API is NOT used: it needs the key as HTTP Basic
    # base64(key:), which the credential flow cannot produce. These
    # fetch the public PDFs with no auth at all (ams_source.py).
    "ams_arkansas": SourceAdapter("ams_arkansas", "ams_source", "fetch_ams_arkansas", "direct_dict", "scraper", 15, 90),
    "ams_california": SourceAdapter("ams_california", "ams_source", "fetch_ams_california", "direct_dict", "scraper", 15, 90),
    "ams_colorado": SourceAdapter("ams_colorado", "ams_source", "fetch_ams_colorado", "direct_dict", "scraper", 15, 90),
    "ams_illinois": SourceAdapter("ams_illinois", "ams_source", "fetch_ams_illinois", "direct_dict", "scraper", 15, 90),
    "ams_indiana": SourceAdapter("ams_indiana", "ams_source", "fetch_ams_indiana", "direct_dict", "scraper", 15, 90),
    "ams_iowa": SourceAdapter("ams_iowa", "ams_source", "fetch_ams_iowa", "direct_dict", "scraper", 15, 90),
    "ams_kansas": SourceAdapter("ams_kansas", "ams_source", "fetch_ams_kansas", "direct_dict", "scraper", 15, 90),
    "ams_kentucky": SourceAdapter("ams_kentucky", "ams_source", "fetch_ams_kentucky", "direct_dict", "scraper", 15, 90),
    "ams_maryland": SourceAdapter("ams_maryland", "ams_source", "fetch_ams_maryland", "direct_dict", "scraper", 15, 90),
    "ams_minneapolis": SourceAdapter("ams_minneapolis", "ams_source", "fetch_ams_minneapolis", "direct_dict", "scraper", 15, 90),
    "ams_mississippi": SourceAdapter("ams_mississippi", "ams_source", "fetch_ams_mississippi", "direct_dict", "scraper", 15, 90),
    "ams_missouri": SourceAdapter("ams_missouri", "ams_source", "fetch_ams_missouri", "direct_dict", "scraper", 15, 90),
    "ams_montana": SourceAdapter("ams_montana", "ams_source", "fetch_ams_montana", "direct_dict", "scraper", 15, 90),
    "ams_nebraska": SourceAdapter("ams_nebraska", "ams_source", "fetch_ams_nebraska", "direct_dict", "scraper", 15, 90),
    "ams_north_carolina": SourceAdapter("ams_north_carolina", "ams_source", "fetch_ams_north_carolina", "direct_dict", "scraper", 15, 90),
    "ams_north_dakota": SourceAdapter("ams_north_dakota", "ams_source", "fetch_ams_north_dakota", "direct_dict", "scraper", 15, 90),
    "ams_ohio": SourceAdapter("ams_ohio", "ams_source", "fetch_ams_ohio", "direct_dict", "scraper", 15, 90),
    "ams_oklahoma": SourceAdapter("ams_oklahoma", "ams_source", "fetch_ams_oklahoma", "direct_dict", "scraper", 15, 90),
    "ams_pennsylvania": SourceAdapter("ams_pennsylvania", "ams_source", "fetch_ams_pennsylvania", "direct_dict", "scraper", 15, 90),
    "ams_portland": SourceAdapter("ams_portland", "ams_source", "fetch_ams_portland", "direct_dict", "scraper", 15, 90),
    "ams_south_carolina": SourceAdapter("ams_south_carolina", "ams_source", "fetch_ams_south_carolina", "direct_dict", "scraper", 15, 90),
    "ams_south_dakota": SourceAdapter("ams_south_dakota", "ams_source", "fetch_ams_south_dakota", "direct_dict", "scraper", 15, 90),
    "ams_southern_minnesota": SourceAdapter("ams_southern_minnesota", "ams_source", "fetch_ams_southern_minnesota", "direct_dict", "scraper", 15, 90),
    "ams_tennessee": SourceAdapter("ams_tennessee", "ams_source", "fetch_ams_tennessee", "direct_dict", "scraper", 15, 90),
    "ams_texas": SourceAdapter("ams_texas", "ams_source", "fetch_ams_texas", "direct_dict", "scraper", 15, 90),
    "ams_virginia": SourceAdapter("ams_virginia", "ams_source", "fetch_ams_virginia", "direct_dict", "scraper", 15, 90),
    "ams_wyoming": SourceAdapter("ams_wyoming", "ams_source", "fetch_ams_wyoming", "direct_dict", "scraper", 15, 90),
    # AMS expansion (2026-12-16): Gulf export, Kansas City wheat,
    # national ethanol/sunflower/organic — regional averages only.
    "ams_gulf_export": SourceAdapter("ams_gulf_export", "ams_source", "fetch_ams_gulf_export", "direct_dict", "scraper", 15, 90),
    "ams_kansas_city_wheat": SourceAdapter("ams_kansas_city_wheat", "ams_source", "fetch_ams_kansas_city_wheat", "direct_dict", "scraper", 15, 90),
    "ams_national_ethanol": SourceAdapter("ams_national_ethanol", "ams_source", "fetch_ams_national_ethanol", "direct_dict", "scraper", 15, 90),
    "ams_national_sunflower": SourceAdapter("ams_national_sunflower", "ams_source", "fetch_ams_national_sunflower", "direct_dict", "scraper", 15, 90),
    "ams_national_organic": SourceAdapter("ams_national_organic", "ams_source", "fetch_ams_national_organic", "direct_dict", "scraper", 15, 90),
    "bigriver": SourceAdapter("bigriver", "bushel_source", "fetch_bigriver", "direct_dict", "scraper", 15, 90),
    # TVC + Bunge Decatur (2026-12-29): Tennessee Valley Commodities'
    # own public Bushel board (Lawrenceburg, TN — the only public
    # bids within ~50 mi of Lawrenceburg) and Bunge's Decatur, AL
    # location page (~47 mi from Lawrenceburg; the legacy `bunge`
    # adapter stays disabled — its Canadian location URLs are dead,
    # see bunge_source.py docstring). Bunge Decatur states no
    # currency; US/USD by the country rule (currency_rules.py).
    "tvc": SourceAdapter("tvc", "bushel_source", "fetch_tvc", "direct_dict", "scraper", 15, 90),
    "bunge_decatur": SourceAdapter("bunge_decatur", "bunge_source", "fetch_bunge_decatur", "playwright", "scraper", 15, 90),
    "ritzville": SourceAdapter("ritzville", "bushel_source", "fetch_ritzville", "playwright", "scraper", 15, 180),
    "pro_coop_21302": SourceAdapter("pro_coop_21302", "cashbids_embed_source", "fetch_pro_coop_21302", "direct_dict", "scraper", 15, 90),
    "pro_coop_21302b": SourceAdapter("pro_coop_21302b", "cashbids_embed_source", "fetch_pro_coop_21302b", "direct_dict", "scraper", 15, 90),
    "cgb": SourceAdapter("cgb", "cashbids_embed_source", "fetch_cgb", "direct_dict", "scraper", 15, 90),
    "key_coop": SourceAdapter("key_coop", "cashbids_embed_source", "fetch_key_coop", "direct_dict", "scraper", 15, 90),
    "garden_city": SourceAdapter("garden_city", "cashbids_embed_source", "fetch_garden_city", "direct_dict", "scraper", 15, 90),
    "farmward": SourceAdapter("farmward", "cashbids_embed_source", "fetch_farmward", "direct_dict", "scraper", 15, 90),
    "dorchester": SourceAdapter("dorchester", "cashbids_embed_source", "fetch_dorchester", "direct_dict", "scraper", 15, 90),
    "mid_iowa": SourceAdapter("mid_iowa", "cashbids_embed_source", "fetch_mid_iowa", "direct_dict", "scraper", 15, 90),
    "skyland_2731": SourceAdapter("skyland_2731", "bushel_source", "fetch_skyland_2731", "direct_dict", "scraper", 15, 90),
    "skyland_2734": SourceAdapter("skyland_2734", "bushel_source", "fetch_skyland_2734", "direct_dict", "scraper", 15, 90),
    "skyland_2740": SourceAdapter("skyland_2740", "bushel_source", "fetch_skyland_2740", "direct_dict", "scraper", 15, 90),
    "skyland_2742": SourceAdapter("skyland_2742", "bushel_source", "fetch_skyland_2742", "direct_dict", "scraper", 15, 90),
    "skyland_2754": SourceAdapter("skyland_2754", "bushel_source", "fetch_skyland_2754", "direct_dict", "scraper", 15, 90),
    "skyland_2761": SourceAdapter("skyland_2761", "bushel_source", "fetch_skyland_2761", "direct_dict", "scraper", 15, 90),
    "smithfield_bladenboro": SourceAdapter("smithfield_bladenboro", "bushel_source", "fetch_smithfield_bladenboro", "direct_dict", "scraper", 15, 90),
    "smithfield_bladenboro_feed_mill": SourceAdapter("smithfield_bladenboro_feed_mill", "bushel_source", "fetch_smithfield_bladenboro_feed_mill", "direct_dict", "scraper", 15, 90),
    "smithfield_chadbourn": SourceAdapter("smithfield_chadbourn", "bushel_source", "fetch_smithfield_chadbourn", "direct_dict", "scraper", 15, 90),
    "smithfield_clarkton": SourceAdapter("smithfield_clarkton", "bushel_source", "fetch_smithfield_clarkton", "direct_dict", "scraper", 15, 90),
    "skyland_2763": SourceAdapter("skyland_2763", "bushel_source", "fetch_skyland_2763", "direct_dict", "scraper", 15, 90),
    "skyland_2766": SourceAdapter("skyland_2766", "bushel_source", "fetch_skyland_2766", "direct_dict", "scraper", 15, 90),
    "skyland_2770": SourceAdapter("skyland_2770", "bushel_source", "fetch_skyland_2770", "direct_dict", "scraper", 15, 90),
    "skyland_2771": SourceAdapter("skyland_2771", "bushel_source", "fetch_skyland_2771", "direct_dict", "scraper", 15, 90),
    "skyland_2778": SourceAdapter("skyland_2778", "bushel_source", "fetch_skyland_2778", "direct_dict", "scraper", 15, 90),
    "skyland_3370": SourceAdapter("skyland_3370", "bushel_source", "fetch_skyland_3370", "direct_dict", "scraper", 15, 90),
    "skyland_3621": SourceAdapter("skyland_3621", "bushel_source", "fetch_skyland_3621", "direct_dict", "scraper", 15, 90),
    "smithfield_clinton": SourceAdapter("smithfield_clinton", "bushel_source", "fetch_smithfield_clinton", "direct_dict", "scraper", 15, 90),
    "smithfield_hobbsville": SourceAdapter("smithfield_hobbsville", "bushel_source", "fetch_smithfield_hobbsville", "direct_dict", "scraper", 15, 90),
    "smithfield_kinston": SourceAdapter("smithfield_kinston", "bushel_source", "fetch_smithfield_kinston", "direct_dict", "scraper", 15, 90),
    "smithfield_lagrange": SourceAdapter("smithfield_lagrange", "bushel_source", "fetch_smithfield_lagrange", "direct_dict", "scraper", 15, 90),
    "smithfield_morgans_corner": SourceAdapter("smithfield_morgans_corner", "bushel_source", "fetch_smithfield_morgans_corner", "direct_dict", "scraper", 15, 90),
    "smithfield_mount_olive": SourceAdapter("smithfield_mount_olive", "bushel_source", "fetch_smithfield_mount_olive", "direct_dict", "scraper", 15, 90),
    "smithfield_red_springs": SourceAdapter("smithfield_red_springs", "bushel_source", "fetch_smithfield_red_springs", "direct_dict", "scraper", 15, 90),
    "smithfield_walstonburg": SourceAdapter("smithfield_walstonburg", "bushel_source", "fetch_smithfield_walstonburg", "direct_dict", "scraper", 15, 90),
    "smithfield_weeksville": SourceAdapter("smithfield_weeksville", "bushel_source", "fetch_smithfield_weeksville", "direct_dict", "scraper", 15, 90),
    "smithfield_chief_feed_mill": SourceAdapter("smithfield_chief_feed_mill", "bushel_source", "fetch_smithfield_chief_feed_mill", "direct_dict", "scraper", 15, 90),
    "smithfield_laurinburg_feed_mill": SourceAdapter("smithfield_laurinburg_feed_mill", "bushel_source", "fetch_smithfield_laurinburg_feed_mill", "direct_dict", "scraper", 15, 90),
    "smithfield_creswell": SourceAdapter("smithfield_creswell", "bushel_source", "fetch_smithfield_creswell", "direct_dict", "scraper", 15, 90),
    "smithfield_warsaw": SourceAdapter("smithfield_warsaw", "bushel_source", "fetch_smithfield_warsaw", "direct_dict", "scraper", 15, 90),
    "smithfield_harpster": SourceAdapter("smithfield_harpster", "bushel_source", "fetch_smithfield_harpster", "direct_dict", "scraper", 15, 90),
    "smithfield_morral": SourceAdapter("smithfield_morral", "bushel_source", "fetch_smithfield_morral", "direct_dict", "scraper", 15, 90),
    "smithfield_darlington": SourceAdapter("smithfield_darlington", "bushel_source", "fetch_smithfield_darlington", "direct_dict", "scraper", 15, 90),
    "smithfield_lake_city": SourceAdapter("smithfield_lake_city", "bushel_source", "fetch_smithfield_lake_city", "direct_dict", "scraper", 15, 90),
    "jennie_o": SourceAdapter("jennie_o", "bushel_source", "fetch_jennie_o", "direct_dict", "scraper", 15, 90),
    "midland": SourceAdapter("midland", "bushel_source", "fetch_midland", "direct_dict", "scraper", 15, 90),
    "scoular": SourceAdapter("scoular", "bushel_source", "fetch_scoular", "direct_dict", "scraper", 15, 90),
    "ag_plus": SourceAdapter("ag_plus", "us_agricharts_source", "fetch_ag_plus", "direct", "scraper", 15, 90),
    "anthony_farmers_coop": SourceAdapter("anthony_farmers_coop", "us_agricharts_source", "fetch_anthony_farmers_coop", "direct", "scraper", 15, 90),
    "central_farmers_coop": SourceAdapter("central_farmers_coop", "us_agricharts_source", "fetch_central_farmers_coop", "direct", "scraper", 15, 90),
    "farmers_win_coop": SourceAdapter("farmers_win_coop", "us_agricharts_source", "fetch_farmers_win_coop", "direct", "scraper", 15, 90),
    "heartland_coop": SourceAdapter("heartland_coop", "us_agricharts_source", "fetch_heartland_coop", "direct", "scraper", 15, 90),
    "heritage_grain_cooperative": SourceAdapter("heritage_grain_cooperative", "us_agricharts_source", "fetch_heritage_grain_cooperative", "direct", "scraper", 15, 90),
    "keller": SourceAdapter("keller", "us_agricharts_source", "fetch_keller", "direct", "scraper", 15, 90),
    "kokomo_grain": SourceAdapter("kokomo_grain", "us_agricharts_source", "fetch_kokomo_grain", "direct", "scraper", 15, 90),
    "legacy_farmers": SourceAdapter("legacy_farmers", "us_agricharts_source", "fetch_legacy_farmers", "direct", "scraper", 15, 90),
    "mulvane_coop": SourceAdapter("mulvane_coop", "us_agricharts_source", "fetch_mulvane_coop", "direct", "scraper", 15, 90),
    "pilgrims": SourceAdapter("pilgrims", "us_agricharts_source", "fetch_pilgrims", "direct", "scraper", 15, 90),
    "pro_ag": SourceAdapter("pro_ag", "us_agricharts_source", "fetch_pro_ag", "direct", "scraper", 15, 90),
    "west_con": SourceAdapter("west_con", "us_agricharts_source", "fetch_west_con", "direct", "scraper", 15, 90),
    "wheaton_dumont": SourceAdapter("wheaton_dumont", "us_agricharts_source", "fetch_wheaton_dumont", "direct", "scraper", 15, 90),
    "ag_partners": SourceAdapter("ag_partners", "us_dtn_source", "fetch_ag_partners", "playwright", "scraper", 15, 180),
    "al_corn": SourceAdapter("al_corn", "us_dtn_source", "fetch_al_corn", "playwright", "scraper", 15, 180),
    "allied_cooperative": SourceAdapter("allied_cooperative", "us_dtn_source", "fetch_allied_cooperative", "playwright", "scraper", 15, 180),
    "aurora_coop": SourceAdapter("aurora_coop", "us_dtn_source", "fetch_aurora_coop", "playwright", "scraper", 15, 180),
    "brubaker_grain": SourceAdapter("brubaker_grain", "us_dtn_source", "fetch_brubaker_grain", "playwright", "scraper", 15, 180),
    "cfs": SourceAdapter("cfs", "us_dtn_source", "fetch_cfs", "playwright", "scraper", 15, 180),
    "elite_octane": SourceAdapter("elite_octane", "us_dtn_source", "fetch_elite_octane", "playwright", "scraper", 15, 180),
    "frontier_coop": SourceAdapter("frontier_coop", "stonex_source", "fetch_frontier_coop_stonex", "playwright", "scraper", 15, 180),
    # StoneX family (2026-12-17): Ag Valley + Central United embed the
    # StoneX component iframe; Frontier carries the StoneX widget.
    # JS-rendered boards, Playwright mode like FCS/Country Visions.
    "ag_valley": SourceAdapter("ag_valley", "stonex_source", "fetch_ag_valley", "playwright", "scraper", 15, 180),
    "central_united": SourceAdapter("central_united", "stonex_source", "fetch_central_united", "playwright", "scraper", 15, 180),
    "green_plains": SourceAdapter("green_plains", "us_dtn_source", "fetch_green_plains", "playwright", "scraper", 15, 180),
    "hoffman_ag": SourceAdapter("hoffman_ag", "us_dtn_source", "fetch_hoffman_ag", "playwright", "scraper", 15, 180),
    "kanza_coop": SourceAdapter("kanza_coop", "us_dtn_source", "fetch_kanza_coop", "playwright", "scraper", 15, 180),
    "sunrise": SourceAdapter("sunrise", "us_dtn_source", "fetch_sunrise", "playwright", "scraper", 15, 180),
    "wilton_farmers_union_elevator": SourceAdapter("wilton_farmers_union_elevator", "us_dtn_source", "fetch_wilton_farmers_union_elevator", "playwright", "scraper", 15, 180),
    "smithfield_nichols": SourceAdapter("smithfield_nichols", "bushel_source", "fetch_smithfield_nichols", "direct_dict", "scraper", 15, 90),
    "smithfield_petersburg": SourceAdapter("smithfield_petersburg", "bushel_source", "fetch_smithfield_petersburg", "direct_dict", "scraper", 15, 90),
    "smithfield_waverly": SourceAdapter("smithfield_waverly", "bushel_source", "fetch_smithfield_waverly", "direct_dict", "scraper", 15, 90),
    "smithfield_kinston_jch": SourceAdapter("smithfield_kinston_jch", "bushel_source", "fetch_smithfield_kinston_jch", "direct_dict", "scraper", 15, 90),
    "smithfield_jones_county": SourceAdapter("smithfield_jones_county", "bushel_source", "fetch_smithfield_jones_county", "direct_dict", "scraper", 15, 90),
    "smithfield_deep_run_jch": SourceAdapter("smithfield_deep_run_jch", "bushel_source", "fetch_smithfield_deep_run_jch", "direct_dict", "scraper", 15, 90),
    "smithfield_lapaz": SourceAdapter("smithfield_lapaz", "bushel_source", "fetch_smithfield_lapaz", "direct_dict", "scraper", 15, 90),
    "smithfield_hamer": SourceAdapter("smithfield_hamer", "bushel_source", "fetch_smithfield_hamer", "direct_dict", "scraper", 15, 90),
    "five_star_coop": SourceAdapter("five_star_coop", "wpdatatables_source", "fetch_five_star_coop", "direct_dict", "scraper", 15, 90),
    # FMN sweeps every dropdown location missing from the default
    # view (~120 paced GETs, Adam 2026-12-28) — needs the long timeout.
    "fmn": SourceAdapter("fmn", "fmn_source", "fetch_fmn_cash", "direct_dict", "scraper", 15, 300),
    "usda_mirror_jvg": SourceAdapter("usda_mirror_jvg", "usda_mirror_source", "fetch_usda_mirror", "direct_dict", "scraper", 15, 90),
    "usda_mirror_fsg": SourceAdapter("usda_mirror_fsg", "usda_mirror_source", "fetch_usda_mirror_fs_grain", "direct_dict", "scraper", 15, 90),
    "adm": SourceAdapter("adm", "gradable_source", "fetch_adm", "direct_dict", "scraper", 15, 300),
    "poet": SourceAdapter("poet", "gradable_source", "fetch_poet", "direct_dict", "scraper", 15, 300),
}
PILOT_ADAPTER_KEYS = ("agricharts", "glg", "hensall", "snobelen", "andersons")


def list_adapters() -> list[SourceAdapter]:
    return [ADAPTERS[key] for key in sorted(ADAPTERS.keys())]


def list_pilot_adapter_keys() -> list[str]:
    return [key for key in PILOT_ADAPTER_KEYS if key in ADAPTERS]


def get_adapter(key: str) -> SourceAdapter:
    normalized = key.strip().lower()
    if normalized not in ADAPTERS:
        raise KeyError(f"Unsupported source adapter '{key}'")
    return ADAPTERS[normalized]


def fetch_with_adapter(adapter: SourceAdapter) -> pd.DataFrame:
    _ensure_sources_path_on_sys_path()
    fetch_fn = _load_fetch_fn(adapter)
    result = fetch_fn()
    if result is None:
        return pd.DataFrame()
    if isinstance(result, pd.DataFrame):
        return result
    raise TypeError(f"Unexpected adapter output type for {adapter.key}: {type(result)!r}")


def _ensure_sources_path_on_sys_path() -> None:
    path = get_sources_path()
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def _load_fetch_fn(adapter: SourceAdapter) -> Callable[[], pd.DataFrame]:
    module = import_module(f"app.platform.market_data.sources.{adapter.module}")
    target = getattr(module, adapter.function)

    if adapter.mode == "direct":
        return target

    if adapter.mode == "direct_dict":
        # Cycle 3 plain-HTML collectors return {"rows": [...], "status": ...}
        # instead of a DataFrame; convert rows to a DataFrame here.
        def _dict_runner() -> pd.DataFrame:
            result = target()
            if result is None:
                return pd.DataFrame()
            if isinstance(result, pd.DataFrame):
                return result
            if isinstance(result, dict):
                rows = result.get("rows") or []
                return pd.DataFrame(rows)
            raise TypeError(f"Unexpected adapter output type for {adapter.key}: {type(result)!r}")

        return _dict_runner

    if adapter.mode == "playwright":
        def _runner() -> pd.DataFrame:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                return target(playwright)

        return _runner

    raise ValueError(f"Unsupported adapter mode: {adapter.mode}")
