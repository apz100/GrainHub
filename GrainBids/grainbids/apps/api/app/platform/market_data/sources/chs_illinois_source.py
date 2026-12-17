"""CHS Illinois daily closing-bids PDF collector.

The public closing-bids page lists one PDF per day. The PDF is a
three-panel layout (verified live 2026-12-17 against the
2026-12-16 sheet): Corn/Soybeans/Wheat panels for Meredith Road /
Newark / Steward, Morris / Seneca / Peru, and Rochelle (Corn) /
Rt 47 (Soybeans). Ingredion and Joliet Mkt columns are reference
markets, not CHS Illinois locations, and are excluded.

Cash is dollars/bu as printed; Basis is cents/bu as printed and is
converted to dollars. Delivery labels are kept verbatim ("Dec",
"Jan 2027", "Dec 11-20", "Fall 2027").
"""

from __future__ import annotations

import io
import re
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

CLOSING_BIDS_URL = "https://www.chs-illinois.com/grain/grain-closing-bids/"
COMPANY = "CHS Illinois"
_HEADERS = {"User-Agent": "GrainHub-Research/1.0 (+https://grainbids.com)"}

# Panel column spans in pypdf layout text (verified 2026-12-17).
_PANELS = [(0, 110), (110, 222), (218, None)]
_COMMODITIES = {"CORN": "Corn", "SOYBEANS": "Soybeans", "WHEAT": "Wheat"}
_LOCATIONS = [
    "Meredith Road", "Newark", "Steward", "Morris", "Seneca", "Peru",
    "Rochelle", "Rt 47", "Ingredion", "Joliet Mkt",
]
_EXCLUDED = {"Ingredion", "Joliet Mkt"}
_MONTH_CODES = {
    "F": "Jan", "G": "Feb", "H": "Mar", "J": "Apr", "K": "May",
    "M": "Jun", "N": "Jul", "Q": "Aug", "U": "Sep", "V": "Oct",
    "X": "Nov", "Z": "Dec",
}
_ROW_RE = re.compile(
    r"^\s*(?P<delivery>[A-Za-z]{3,9}(?:\s+\d{1,2}-\d{1,2}|\s+\d{2,4})?)\s+"
    r"(?P<symbol>Z[A-Z]{2}[FGHJKMNQUVXZ]\d{2})\b(?P<rest>.*)$"
)
_PAIR_RE = re.compile(r"\$(\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)")


def _futures_month(symbol: str) -> str | None:
    match = re.match(r"^Z[A-Z]{2}([FGHJKMNQUVXZ])(\d{2})$", symbol or "")
    if not match:
        return None
    return f"{_MONTH_CODES[match.group(1)]} 20{match.group(2)}"


def parse_chs_illinois_text(text: str) -> list[dict[str, Any]]:
    """Parse pypdf layout text from one closing-bids sheet."""
    lines = text.splitlines()
    rows: list[dict[str, Any]] = []
    for start, end in _PANELS:
        commodity: str | None = None
        locations: list[str] = []
        for line in lines:
            panel = line[start:end] if end else line[start:]
            upper = panel.upper()
            heading_commodity = next(
                (label for key, label in _COMMODITIES.items() if re.search(rf"\b{key}\b", upper)),
                None,
            )
            heading_locations = [loc for loc in _LOCATIONS if loc.lower() in panel.lower()]
            # A heading names a commodity and at least one location,
            # and carries no cash prices.
            if heading_commodity and heading_locations and "$" not in panel:
                commodity = heading_commodity
                locations = heading_locations
                continue
            if commodity is None or not locations:
                continue
            match = _ROW_RE.match(panel)
            if not match:
                continue
            pairs = _PAIR_RE.findall(match.group("rest"))
            if not pairs:
                continue
            delivery = match.group("delivery").strip()
            symbol = match.group("symbol")
            for location, (cash_raw, basis_raw) in zip(locations, pairs):
                if location in _EXCLUDED:
                    continue
                cash = float(cash_raw)
                basis = round(float(basis_raw) / 100.0, 4)
                rows.append(
                    {
                        "company": COMPANY,
                        "location": location,
                        "commodity": commodity,
                        "delivery_month": delivery,
                        "delivery_start": None,
                        "delivery_end": delivery,
                        "cash_price": cash,
                        "cash_price_mt": None,
                        "basis": basis,
                        "futures_price": round(cash - basis, 4),
                        "futures_month": _futures_month(symbol),
                        "futures_symbol": symbol,
                        "futures_change": None,
                        "change": None,
                        "currency": "USD",
                        "unit": "$/bu",
                        "note": "Daily closing bids PDF; Ingredion/Joliet reference columns excluded.",
                    }
                )
    return rows


def latest_pdf_url(html: str, base_url: str = CLOSING_BIDS_URL) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    candidates: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if re.search(r"bids\d{6}\.pdf$", href, re.IGNORECASE):
            candidates.append(urljoin(base_url, href))
    return candidates[0] if candidates else None


def fetch_chs_illinois() -> dict[str, Any]:
    """Fetch the latest CHS Illinois closing-bids PDF and parse it."""
    page = requests.get(CLOSING_BIDS_URL, headers=_HEADERS, timeout=30)
    page.raise_for_status()
    pdf_url = latest_pdf_url(page.text)
    if not pdf_url:
        return {
            "company": COMPANY,
            "location": None,
            "rows": [],
            "status": "unsupported",
            "notes": ["No bidsMMDDYY.pdf link found on closing-bids page."],
        }
    response = requests.get(pdf_url, headers=_HEADERS, timeout=60)
    response.raise_for_status()
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(response.content))
    text = "\n".join(
        page.extract_text(extraction_mode="layout") or "" for page in reader.pages
    )
    rows = parse_chs_illinois_text(text)
    return {
        "company": COMPANY,
        "location": None,
        "rows": rows,
        "status": "ok" if rows else "unsupported",
        "notes": [f"Parsed {len(rows)} rows from {pdf_url}"],
    }
