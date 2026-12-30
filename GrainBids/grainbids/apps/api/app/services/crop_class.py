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

WHEAT RULE (Adam, 2026-12-29, after harvest research): wheat
new crop is set by class, because the classes harvest in
different months and are sold against different contracts:

- winter wheat (HRW, SRW, soft white, and any wheat row whose
  name carries no spring marker — the default, since Ontario /
  Midwest / Plains board wheat is overwhelmingly winter wheat):
  harvest Jun/Jul, new crop is Jun/Jul delivery against JULY
  futures — and the late harvest tail, August delivery after
  the July contract expires, trades against SEPTEMBER;
- spring wheat (name carries HRS, CWRS, "spring" or DNS):
  harvest Aug/Sep, new crop is Aug/Sep delivery against
  SEPTEMBER futures — and the late tail, Sep/Oct delivery
  after September expires, trades against DECEMBER.

December is never a *forward* wheat new-crop contract; it only
counts for the spring-wheat late tail above. As with corn/soy,
a stated futures month must match the contract for its tier or
the row is deferred, not new crop. Durum carries no
futures contract (flat-priced), so durum rows get no new-crop
rule and stay old-crop nearby only. Same for oats, canola and
other commodities.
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

# commodity key -> (tiers, harvest season start month), where each
# tier is (harvest delivery months, futures month those deliveries
# are sold against). Adam 2026-12-29: soy Oct/Nov vs Nov futures;
# corn Nov/Dec vs Dec futures. Wheat has two tiers per class
# (Adam 2026-12-29: "winter Jul harvest / Sep Aug+, spring Sep
# harvest / Dec late tail, match bid futures month"): winter wheat
# sells Jun/Jul delivery against July futures, and the late
# harvest tail (Aug delivery, after July expires mid-July) trades
# against September; spring wheat sells Aug/Sep delivery against
# September futures, and the late tail (Sep/Oct delivery, after
# September expires mid-September) trades against December.
_HARVEST_RULES = {
    "soybean": (((10, 11), 11),),
    "corn": (((11, 12), 12),),
    "wheat_winter": (((6, 7), 7), ((8,), 9)),
    "wheat_spring": (((8, 9), 9), ((9, 10), 12)),
}
_HARVEST_START_MONTH = {
    "soybean": 10,
    "corn": 11,
    "wheat_winter": 6,
    "wheat_spring": 8,
}

# Spring-wheat markers in a board's commodity name ("Wheat — HRS",
# "CWRS Wheat", "Hard Red Spring Wheat", "Wheat — DNS"). Anything
# else wheat is winter wheat (see module docstring).
_SPRING_WHEAT_MARKERS = ("hrs", "cwrs", "cpsr", "spring", "dns")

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


def wheat_class_key(name: str | None) -> str | None:
    """``wheat_winter`` / ``wheat_spring`` for a wheat board name,
    None for durum (no futures contract — no new-crop rule)."""
    text = (name or "").lower()
    if "wheat" not in text or "durum" in text:
        return None
    if any(marker in text for marker in _SPRING_WHEAT_MARKERS):
        return "wheat_spring"
    return "wheat_winter"


def _rule_key(name: str | None) -> str:
    key = commodity_key(name)
    if key == "wheat":
        return wheat_class_key(name) or "wheat"
    return key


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
    start_month = _HARVEST_START_MONTH.get(_rule_key(commodity))
    if start_month is None:
        return None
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
    tiers = _HARVEST_RULES.get(_rule_key(commodity))
    if tiers is not None:
        year = harvest_year(commodity or "", today)
        futures_ym = parse_month_year(futures_month, today=today)
        for delivery_months, futures_contract_month in tiers:
            if delivery_ym[0] == year and delivery_ym[1] in delivery_months:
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
