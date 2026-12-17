"""ADM + POET public cash bids via their Gradable-hosted boards.

Both companies publish per-location cash bids on Gradable (FBN)
public market pages — adm.gradable.com/market/<location> and
poet.gradable.com/market/<location> — no login. The pages are a JS
app; the data comes from two public JSON endpoints the app itself
calls (verified live 2026-12-16, one polite GET each):

  GET /api/commodities/merchandising/bootstrap
      Host-scoped partner payload: every market (id, display_name,
      address incl. geocode, enable_gradable_public_site,
      demo_market, num_public_instruments) plus
      bids_offers_ext_commodities (ext id -> display name).
      ADM: 149 markets (136 USA + 13 CAN incl. Windsor ON,
      Lloydminster AB). POET: 36 markets, one demo (Glenville MN,
      returns no public instruments — excluded like the site does).

  GET /api/commodities/v2/merchandising/instruments/market/<id>
      ?offer_type=public
      Per-market bid rows: display_name (delivery label),
      delivery_period_start/end (epoch), ext_commodity_id,
      cash_bid / basis_bid with per-crop units in ``crops``
      (currency + quantity_unit for cash and basis separately),
      option_month, futures delayed price + display net change.

Responses are prefixed ``while(1);`` (JSON hijacking guard).

Units — published, converted only where the schema forces it:
cash is usually $/bu (``cash_price_bu``); when a crop's cash unit
is metric_tons the value goes in ``cash_price_mt`` verbatim and
ingestion infers $/bu. Basis is $/bu except some Canadian crops
(canola basis is CAD/t while cash is CAD/bu) — a per-tonne basis
is converted to $/bu with the standard bushel weight so the
stored basis is never 44x too big; unknown weights keep basis
None with a note rather than guessing. Currency is per crop
(USD U.S. markets, CAD Canadian ADM markets), never converted.

Commodity names come from bids_offers_ext_commodities
instrument_display_name, with "(Canadian)"/"(US)" suffixes
stripped (Corn (Canadian) -> Corn); wheat classes and specialty
names pass through as published.

Return shape matches the other direct_dict collectors:
{"company", "location", "rows", "status", "notes"}.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; GrainBids/1.0; +https://grainbids.com)",
    "Accept": "application/json",
}
BOOTSTRAP_PATH = "/api/commodities/merchandising/bootstrap"
INSTRUMENTS_PATH = "/api/commodities/v2/merchandising/instruments/market/{market_id}"

SITES = {
    "adm": ("ADM", "https://adm.gradable.com"),
    "poet": ("POET", "https://poet.gradable.com"),
}

# Bushels per metric tonne (2204.62 lb/t, standard bushel weights),
# only for converting a published per-tonne BASIS to $/bu.
_BUSHELS_PER_TONNE = {
    "canola": 44.092,       # 50 lb
    "corn": 39.368,         # 56 lb
    "soybeans": 36.744,     # 60 lb
    "wheat": 36.744,        # 60 lb
    "peas": 36.744,
    "lentils": 36.744,
    "chickpeas": 36.744,
    "flaxseed": 39.368,     # 56 lb
    "sorghum": 39.368,
    "barley": 45.930,       # 48 lb
    "oats": 68.894,         # 32 lb
}


def _loads(text: str) -> dict[str, Any]:
    return json.loads(text.removeprefix("while(1);"))


def _commodity_name(raw: str) -> str:
    name = re.sub(r"\s*\((Canadian|US)\)\s*$", "", (raw or "").strip())
    return name or "Unknown"


def _bushels_per_tonne(commodity: str) -> float | None:
    key = commodity.strip().lower()
    if key in _BUSHELS_PER_TONNE:
        return _BUSHELS_PER_TONNE[key]
    for base, factor in _BUSHELS_PER_TONNE.items():
        if key.startswith(base) or base in key:
            return factor
    return None


def _location_name(market: dict[str, Any]) -> str:
    display = (market.get("display_name") or "").strip()
    if "," in display:
        return display
    address = market.get("address") or {}
    locality = (address.get("input_locality") or "").strip()
    short = ((address.get("google_normalized") or {}).get(
        "administrative_area_level_1_short") or "").strip()
    if locality and short:
        return f"{locality}, {short}"
    return display or locality or "Unknown"


def parse_bootstrap(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Public, non-demo markets + ext-commodity-id -> display name."""
    markets = [
        m for m in payload.get("markets") or []
        if m.get("enable_gradable_public_site")
        and not m.get("demo_market")
        and m.get("bids_offers_enabled")
        and (m.get("num_public_instruments") or 0) > 0
    ]
    commodities = {
        ext_id: _commodity_name(info.get("instrument_display_name") or ext_id)
        for ext_id, info in (payload.get("bids_offers_ext_commodities") or {}).items()
    }
    return markets, commodities


def _epoch_date(value: Any) -> str | None:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _change_dollars(display: str | None) -> float | None:
    """CME fractional change "+1'6" (cents + eighths) -> dollars."""
    if not display:
        return None
    match = re.fullmatch(r"([+-]?\d+)'(\d)", display.strip())
    if not match:
        try:
            return float(display) / 100.0
        except ValueError:
            return None
    cents = int(match.group(1))
    sign = -1 if cents < 0 else 1
    return (cents + sign * int(match.group(2)) / 8.0) / 100.0


def rows_from_instruments(
    *,
    company: str,
    market: dict[str, Any],
    payload: dict[str, Any],
    commodities: dict[str, str],
) -> list[dict[str, Any]]:
    location = _location_name(market)
    units_by_ext = {
        crop.get("commodity"): crop.get("units") or {}
        for crop in payload.get("crops") or []
    }
    rows: list[dict[str, Any]] = []
    for inst in payload.get("instruments") or []:
        if inst.get("deleted") or inst.get("cash_bid") is None:
            continue
        ext_id = inst.get("ext_commodity_id")
        commodity = commodities.get(ext_id) or _commodity_name(
            next((c.get("crm_display_name") for c in payload.get("crops") or []
                  if c.get("commodity") == ext_id), "") or str(ext_id or "Unknown"))
        units = units_by_ext.get(ext_id) or {}
        cash_units = units.get("cash") or {}
        basis_units = units.get("basis") or {}
        currency = (cash_units.get("currency") or inst.get("currency") or "usd").upper()
        cash_bid = float(inst["cash_bid"])
        note = ""
        if cash_units.get("quantity_unit") == "metric_tons":
            cash_price_bu, cash_price_mt, unit = None, cash_bid, "$/t"
        else:
            cash_price_bu, cash_price_mt, unit = cash_bid, None, "$/bu"
        basis = inst.get("basis_bid")
        if basis is not None:
            basis = float(basis)
            if basis_units.get("quantity_unit") == "metric_tons":
                factor = _bushels_per_tonne(commodity)
                if factor:
                    note = f"Basis published {currency}/t, converted to $/bu"
                    basis = round(basis / factor, 4)
                else:
                    note = f"Basis published {currency}/t ({basis}), no bushel weight known"
                    basis = None
        futures = inst.get("futures") or {}
        delayed = (futures.get("pricing") or {}).get("delayed") or {}
        rows.append({
            "company": company,
            "location": location,
            "commodity": commodity,
            "delivery_label": (inst.get("display_name") or "").strip() or None,
            "delivery_start": _epoch_date(inst.get("delivery_period_start")),
            "delivery_end": _epoch_date(inst.get("delivery_period_end")),
            "cash_price_bu": cash_price_bu,
            "cash_price_mt": cash_price_mt,
            "basis": basis,
            "futures_price": inst.get("futures_bid"),
            "futures_month": inst.get("option_month"),
            "change": _change_dollars(delayed.get("display_net_change")),
            "currency": currency,
            "unit": unit,
            "note": note,
        })
    return rows


def _get_json(session: requests.Session, url: str, **kwargs: Any) -> dict[str, Any]:
    response = session.get(url, headers=HEADERS, timeout=30, **kwargs)
    response.raise_for_status()
    return _loads(response.text)


def fetch_gradable(site_key: str, *, session: requests.Session | None = None) -> dict[str, Any]:
    company, base = SITES[site_key]
    session = session or requests.Session()
    notes: list[str] = []
    bootstrap = _get_json(session, base + BOOTSTRAP_PATH)
    markets, commodities = parse_bootstrap(bootstrap)
    if not markets:
        return {"company": company, "location": None, "rows": [],
                "status": "empty", "notes": ["bootstrap returned no public markets"]}

    def fetch_market(market: dict[str, Any]) -> list[dict[str, Any]]:
        payload = _get_json(
            session,
            base + INSTRUMENTS_PATH.format(market_id=market["id"]),
            params={"offer_type": "public"},
        )
        return rows_from_instruments(
            company=company, market=market, payload=payload, commodities=commodities)

    rows: list[dict[str, Any]] = []
    failures = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for market, result in zip(markets, pool.map(
                lambda m: _safe(fetch_market, m), markets)):
            if result is None:
                failures += 1
                notes.append(f"market {market.get('display_name')} failed to fetch")
            else:
                rows.extend(result)
    notes.append(f"{len(markets)} public markets, {failures} fetch failures")
    return {
        "company": company,
        "location": rows[0]["location"] if rows else None,
        "rows": rows,
        "status": "ok" if rows else "empty",
        "notes": notes,
    }


def _safe(fn, arg):
    try:
        return fn(arg)
    except Exception:
        return None


def fetch_adm() -> dict[str, Any]:
    return fetch_gradable("adm")


def fetch_poet() -> dict[str, Any]:
    return fetch_gradable("poet")
