"""Old-crop vs new-crop classification for best-price picks.

Adam, 2026-12-29: "when showing best prices it should always be
old crop or new crop — old crop is nearby delivery and new crop
is next harvest, which is always October/November delivery for
soybeans traded against November soybean futures, and
November/December delivery for corn always against December corn
futures."

So a "best price" is never a far-deferred row that merely carries
the highest cash number (e.g. Aug 2028 wheat topping a Dec 2026
board). Every best-price pool keeps only:

- ``old_crop`` — nearby delivery: the current month through two
  months out (spot/current labels count as the current month).
  Nearby rolls on the 1st (Adam, 2026-12-29): December delivery
  is nearby through Dec 31; the moment January starts, December
  delivery is expired/deferred and January delivery takes its
  place as nearby (window Jan–Mar). A delivery month already
  past never counts as nearby;
- ``new_crop`` — next-harvest delivery: soybeans Oct/Nov against
  November futures, corn Nov/Dec against December futures. The
  harvest year is the next harvest season that has not started
  yet (on Dec 29, 2026 that is fall 2027; in September 2026 it is
  fall 2026). When a futures month is stated it must match the
  harvest contract, otherwise the row is deferred, not new crop.

Everything else with a known delivery month is ``deferred`` and
is excluded from best-price picks (it still shows in full bid
lists/search). Rows with no parseable delivery month are
``unknown`` — kept, so a board that posts no delivery labels
never goes blank, but never labelled old or new crop.

WHEAT RULE OPEN (flagged for Adam 2026-12-29): no wheat harvest
rule was given (winter wheat harvests Jun/Jul against July
futures; spring wheat Aug/Sep against September). Until Adam
picks, wheat best prices are old-crop nearby only — far-deferred
wheat can no longer top a best-price list. Same for oats,
canola and other commodities.
"""

from __future__ import annotations

import re
from datetime import date

OLD_CROP = "old_crop"
NEW_CROP = "new_crop"
DEFERRED = "deferred"
UNKNOWN = "unknown"

CROP_CLASS_LABELS = {
    OLD_CROP: "Old crop",
    NEW_CROP: "New crop",
    DEFERRED: "Deferred",
    UNKNOWN: "Delivery not stated",
}

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
_MONTH_YEAR_RE = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(\d{4})\b",
    re.IGNORECASE,
)
_ISO_RE = re.compile(r"\b(\d{4})-(\d{1,2})(?:-\d{1,2})?\b")
_SPOT_WORDS = ("spot", "current", "nearby", "prompt", "immediate")

# commodity key -> (harvest delivery months, harvest futures month,
# harvest season start month). Adam 2026-12-29: soy Oct/Nov vs Nov
# futures; corn Nov/Dec vs Dec futures.
_HARVEST_RULES = {
    "soybean": ((10, 11), 11, 10),
    "corn": ((11, 12), 12, 11),
}

# Nearby = current month through this many months out.
NEARBY_MONTHS_OUT = 2


def commodity_key(name: str | None) -> str:
    text = (name or "").lower()
    if "soy" in text:
        return "soybean"
    if "corn" in text:
        return "corn"
    if "wheat" in text:
        return "wheat"
    return text.strip()


def parse_month_year(value: str | None, *, today: date) -> tuple[int, int] | None:
    """First (year, month) named in a delivery/futures label.

    Handles "October 2027", "Nov 2027", ISO "2027-10-31", ranges
    ("Jan 4, 2027 – Mar 31, 2027" -> the start month) and
    spot/current labels (-> today's month). None when unstated.
    """
    if not value:
        return None
    text = str(value).strip().lower()
    if not text or text in {"unspecified", "unknown", "n/a"}:
        return None
    if any(word in text for word in _SPOT_WORDS):
        return (today.year, today.month)
    match = _MONTH_YEAR_RE.search(text)
    if match:
        return (int(match.group(2)), _MONTHS[match.group(1).lower()])
    match = _ISO_RE.search(text)
    if match and 1 <= int(match.group(2)) <= 12:
        return (int(match.group(1)), int(match.group(2)))
    return None


def harvest_year(commodity: str, today: date) -> int | None:
    """Year of the next harvest season that has not started yet."""
    rule = _HARVEST_RULES.get(commodity_key(commodity))
    if rule is None:
        return None
    start_month = rule[2]
    return today.year + 1 if today.month >= start_month else today.year


def classify_crop(
    commodity: str | None,
    delivery: str | None,
    futures_month: str | None = None,
    *,
    today: date | None = None,
) -> str:
    """OLD_CROP / NEW_CROP / DEFERRED / UNKNOWN for one bid row."""
    today = today or date.today()
    delivery_ym = parse_month_year(delivery, today=today)
    if delivery_ym is None:
        # No delivery label: fall back to the futures month only
        # for the nearby check — a nearby futures contract with no
        # stated delivery is still a nearby bid, never new crop.
        futures_ym = parse_month_year(futures_month, today=today)
        if futures_ym is None:
            return UNKNOWN
        delivery_ym = futures_ym
    # New crop first: in September, October soybean delivery is
    # next-harvest new crop even though it is also nearby on the
    # calendar. Once harvest season starts the harvest year rolls
    # forward, so harvest-window delivery then reads old crop
    # (nearby) — e.g. December 2026 corn on Dec 29, 2026.
    rule = _HARVEST_RULES.get(commodity_key(commodity))
    if rule is not None:
        delivery_months, futures_contract_month, _ = rule
        year = harvest_year(commodity or "", today)
        if delivery_ym[0] == year and delivery_ym[1] in delivery_months:
            futures_ym = parse_month_year(futures_month, today=today)
            if futures_ym is None or futures_ym == (year, futures_contract_month):
                return NEW_CROP
    months_out = (delivery_ym[0] - today.year) * 12 + (delivery_ym[1] - today.month)
    # Nearby starts at the current month: on Jan 1 a December
    # delivery is last month's contract, not nearby (Adam Dec 29).
    if 0 <= months_out <= NEARBY_MONTHS_OUT:
        return OLD_CROP
    return DEFERRED


def is_best_price_crop(crop_class: str) -> bool:
    """Best-price pools keep old crop, new crop, and (labelled
    honestly, so boards never blank) delivery-unstated rows."""
    return crop_class != DEFERRED
