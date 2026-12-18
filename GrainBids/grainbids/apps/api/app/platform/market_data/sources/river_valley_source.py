"""River Valley Cooperative (eastern IA / western IL) cash bids.

Public source verified 2026-12-16: the grain page
https://www.rivervalleycoop.com/products-services/grain links three
daily closing-bid PDFs (IA, IL North, IL South) under /getmedia/.
The PDFs also list third-party buyer columns (ADM, Cargill, CHS…);
only River Valley's own location columns are recorded, so rows are
never misattributed. IA publishes cash $/bu + basis per location;
IL publishes cash cents/bu for own locations (basis only for
third-party columns), so IL basis is None — never derived.

Own locations (column order verified against the Dec 16, 2026 PDFs;
the parser validates the header names appear in order and returns
no rows if the layout changes):
  IA corn: Dewitt Walcott Martelle Olin Ryan Sunbury
  IA soy:  Dewitt Walcott Martelle Olin Ryan Donahue
  IL North: Bradford Cambridge Man/Sheff/Min Sheffield Galva Altona
  IL South: Princeville Putnam Speer Toulon Wyoming Valley Bradford Galva
"""

from __future__ import annotations

import io
import re
from typing import Any

import requests
from pypdf import PdfReader

GRAIN_PAGE = "https://www.rivervalleycoop.com/products-services/grain"
COMPANY = "River Valley Cooperative"
HEADERS = {"User-Agent": "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"}

IA_CORN = ["Dewitt", "Walcott", "Martelle", "Olin", "Ryan", "Sunbury"]
IA_SOY = ["Dewitt", "Walcott", "Martelle", "Olin", "Ryan", "Donahue"]
IL_NORTH = ["Bradford", "Cambridge", "Man/Sheff/Min", "Sheffield", "Galva", "Altona"]
IL_SOUTH = ["Princeville", "Putnam", "Speer", "Toulon", "Wyoming", "Valley", "Bradford", "Galva"]

_DELIVERY_RE = re.compile(
    r"^(Dec \d+-\d+|(?:Jan|Feb|Mar|Apr|May|June|July|Aug|Sep|Oct|Nov|Dec)[ -]?\d{2})\s+(.*)$"
)
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def _header_ok(layout_text: str, names: list[str]) -> bool:
    pos = -1
    for name in names:
        idx = layout_text.find(name, pos + 1)
        if idx < 0:
            return False
        pos = idx
    return True


def _row(location, commodity, delivery, cash, basis, futures_month=""):
    return {
        "company": COMPANY,
        "location": location,
        "commodity": commodity,
        "delivery_month": delivery,
        "cash_price": cash,
        "cash_price_mt": None,
        "basis": basis,
        "futures_price": None,
        "futures_month": futures_month,
        "last_trade": "",
        "change": None,
        "currency": "USD",
        "unit": "$/bu",
        "note": "Daily closing bids PDF",
    }


def parse_ia_text(plain: str, layout: str) -> list[dict[str, Any]]:
    if not (_header_ok(layout, IA_CORN) and _header_ok(layout, IA_SOY)):
        return []
    rows: list[dict[str, Any]] = []
    seen_rows = 0
    for line in plain.splitlines():
        stripped = line.strip()
        m = _DELIVERY_RE.match(stripped)
        if not m:
            continue
        seen_rows += 1
        if seen_rows > 16:
            break  # third combined table is third-party buyers
        nums0 = [float(x) for x in _NUM_RE.findall(m.group(2))]
        commodity = "Soybeans" if nums0 and nums0[0] > 8 else "Corn"
        locations = IA_SOY if commodity == "Soybeans" else IA_CORN
        nums = [float(x) for x in _NUM_RE.findall(m.group(2))]
        # cash/basis pairs for own locations come first
        for i, loc in enumerate(locations):
            if 2 * i + 1 >= len(nums):
                break
            cash, basis = nums[2 * i], nums[2 * i + 1]
            if 1 < cash < 20 and -3 < basis < 3:
                rows.append(_row(loc, commodity, m.group(1), cash, basis))
    return rows


def parse_il_text(plain: str, layout: str, locations: list[str]) -> list[dict[str, Any]]:
    if not _header_ok(layout, locations):
        return []
    rows: list[dict[str, Any]] = []
    seen_rows = 0
    for line in plain.splitlines():
        stripped = line.strip()
        m = _DELIVERY_RE.match(stripped)
        if not m:
            continue
        seen_rows += 1
        if seen_rows > 20:
            break
        nums0 = [float(x) for x in _NUM_RE.findall(m.group(2))]
        commodity = "Soybeans" if nums0 and nums0[0] > 800 else "Corn"
        nums = [float(x) for x in _NUM_RE.findall(m.group(2))]
        for i, loc in enumerate(locations):
            if i >= len(nums):
                break
            cents = nums[i]
            if 100 < cents < 2000:  # own columns are cash cents/bu
                rows.append(_row(loc, commodity, m.group(1), round(cents / 100, 4), None))
    return rows


def _pdf_texts(content: bytes) -> tuple[str, str]:
    reader = PdfReader(io.BytesIO(content))
    plain = "\n".join(p.extract_text() or "" for p in reader.pages)
    layout = "\n".join(
        p.extract_text(extraction_mode="layout") or "" for p in reader.pages
    )
    return plain, layout


def discover_pdf_urls(html: str) -> dict[str, str]:
    urls = re.findall(r'href="(/getmedia/[^"]+\.pdf)"', html, re.I)
    found: dict[str, str] = {}
    for u in urls:
        low = u.lower()
        if "ia-bids" in low:
            found.setdefault("ia", u)
        elif "north" in low:
            found.setdefault("il_north", u)
        elif "south" in low:
            found.setdefault("il_south", u)
    return found


def fetch_river_valley() -> dict[str, Any]:
    page = requests.get(GRAIN_PAGE, headers=HEADERS, timeout=60)
    page.raise_for_status()
    pdfs = discover_pdf_urls(page.text)
    rows: list[dict[str, Any]] = []
    notes: list[str] = []
    for kind, path in pdfs.items():
        try:
            resp = requests.get(
                "https://www.rivervalleycoop.com" + path, headers=HEADERS, timeout=60
            )
            resp.raise_for_status()
            plain, layout = _pdf_texts(resp.content)
            if kind == "ia":
                parsed = parse_ia_text(plain, layout)
            elif kind == "il_north":
                parsed = parse_il_text(plain, layout, IL_NORTH)
            else:
                parsed = parse_il_text(plain, layout, IL_SOUTH)
            notes.append(f"{kind}: {len(parsed)} rows")
            rows.extend(parsed)
        except Exception as exc:
            notes.append(f"{kind}: failed ({exc})")
    return {
        "company": COMPANY,
        "location": rows[0]["location"] if rows else "Dewitt",
        "rows": rows,
        "status": "ok" if rows else "empty",
        "notes": notes,
    }
