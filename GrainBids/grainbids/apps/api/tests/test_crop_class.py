"""Old/new crop best-price rule (Adam, 2026-12-29).

Dec 29, 2026 board: old crop = nearby delivery (Dec 2026–Feb
2027); new crop = fall 2027 harvest (soy Oct/Nov 2027 vs Nov
2027 futures, corn Nov/Dec 2027 vs Dec 2027 futures). The far
rows that topped the Dec 29 Ontario email cards (wheat Jul/Aug
2028, corn Oct 2027, soy Mar 2027) are deferred, never best.
"""
from datetime import date

from app.services.crop_class import classify_crop

TODAY = date(2026, 12, 29)


def test_old_crop_nearby():
    assert classify_crop("Corn", "December 2026", "Dec 2026", today=TODAY) == "old_crop"
    assert classify_crop("Soybeans", "January 2027", "Jan 2027", today=TODAY) == "old_crop"
    assert classify_crop("Wheat", "February 2027", None, today=TODAY) == "old_crop"
    assert classify_crop("Corn", "Spot", None, today=TODAY) == "old_crop"


def test_new_crop_next_harvest():
    assert classify_crop("Soybeans", "October 2027", "Nov 2027", today=TODAY) == "new_crop"
    assert classify_crop("Soybeans", "November 2027", "November 2027", today=TODAY) == "new_crop"
    assert classify_crop("Corn", "November 2027", "Dec 2027", today=TODAY) == "new_crop"
    assert classify_crop("Corn", "December 2027", "December 2027", today=TODAY) == "new_crop"
    # No futures stated: harvest delivery window alone qualifies.
    assert classify_crop("Corn", "Nov 2027", None, today=TODAY) == "new_crop"


def test_new_crop_wrong_futures_is_deferred():
    # Oct 2027 soy against Jan 2028 futures is not the harvest bid.
    assert classify_crop("Soybeans", "October 2027", "Jan 2028", today=TODAY) == "deferred"
    assert classify_crop("Corn", "December 2027", "Mar 2028", today=TODAY) == "deferred"


def test_far_deferred_never_best():
    # Actual Dec 29, 2026 Ontario card toppers.
    assert classify_crop("Wheat", "August 2028", None, today=TODAY) == "deferred"
    assert classify_crop("Wheat", "July 2028", None, today=TODAY) == "deferred"
    assert classify_crop("Corn", "October 2027", None, today=TODAY) == "deferred"
    assert classify_crop("Soybeans", "March 2027", None, today=TODAY) == "deferred"
    assert classify_crop("Corn", "June 2027", None, today=TODAY) == "deferred"


def test_harvest_year_rolls_with_season():
    # September 2026: this fall is the new crop.
    sep = date(2026, 9, 15)
    assert classify_crop("Soybeans", "October 2026", "Nov 2026", today=sep) == "new_crop"
    assert classify_crop("Corn", "December 2026", "Dec 2026", today=sep) == "new_crop"
    assert classify_crop("Soybeans", "September 2026", "Nov 2026", today=sep) == "old_crop"


def test_nearby_rolls_on_the_first():
    # Adam, 2026-12-29: December delivery is replaced by January
    # when January starts — nearby rolls with the calendar.
    jan1 = date(2027, 1, 1)
    assert classify_crop("Corn", "December 2026", "Dec 2026", today=jan1) == "deferred"
    assert classify_crop("Corn", "January 2027", "Jan 2027", today=jan1) == "old_crop"
    assert classify_crop("Soybeans", "March 2027", None, today=jan1) == "old_crop"
    assert classify_crop("Corn", "April 2027", None, today=jan1) == "deferred"
    # Through Dec 31, December delivery is still nearby.
    dec31 = date(2026, 12, 31)
    assert classify_crop("Corn", "December 2026", "Dec 2026", today=dec31) == "old_crop"


def test_wheat_new_crop_by_class():
    # Adam, 2026-12-29 (harvest research): winter wheat harvests
    # Jun/Jul against July futures; spring wheat Aug/Sep against
    # September. December is never wheat new crop.
    assert classify_crop("Wheat", "July 2027", "Jul 2027", today=TODAY) == "new_crop"
    assert classify_crop("SRW Wheat", "June 2027", "Jul 2027", today=TODAY) == "new_crop"
    assert classify_crop("HRW Wheat (New Crop)", "July 2027", "Jul 2027", today=TODAY) == "new_crop"
    # No futures stated: harvest delivery window alone qualifies.
    assert classify_crop("Wheat", "Jul 2027", None, today=TODAY) == "new_crop"
    assert classify_crop("Wheat — HRS", "September 2027", "Sep 2027", today=TODAY) == "new_crop"
    assert classify_crop("Wheat — HRS", "August 2027", "Sep 2027", today=TODAY) == "new_crop"
    assert classify_crop("CWRS Wheat", "September 2027", "Sep 2027", today=TODAY) == "new_crop"
    assert classify_crop("Wheat — CPSR", "September 2027", "Sep 2027", today=TODAY) == "new_crop"
    assert classify_crop("Wheat — DNS", "August 2027", "Sep 2027", today=TODAY) == "new_crop"
    assert classify_crop("Club White Wheat", "July 2027", "Jul 2027", today=TODAY) == "new_crop"


def test_wheat_new_crop_harvest_tails():
    # Adam, 2026-12-29: winter Jul harvest / Sep Aug+, spring Sep
    # harvest / Dec late tail — the tail delivery trades against
    # the next contract once the harvest contract expires.
    assert classify_crop("Wheat", "August 2027", "Sep 2027", today=TODAY) == "new_crop"
    assert classify_crop("Wheat — HRS", "September 2027", "Dec 2027", today=TODAY) == "new_crop"
    assert classify_crop("Wheat — HRS", "October 2027", "Dec 2027", today=TODAY) == "new_crop"


def test_wheat_new_crop_wrong_futures_is_deferred():
    # The bid's stated futures month must match the contract for
    # its delivery tier.
    assert classify_crop("Wheat", "July 2027", "Sep 2027", today=TODAY) == "deferred"
    assert classify_crop("Wheat", "August 2027", "Jul 2027", today=TODAY) == "deferred"
    assert classify_crop("Wheat — HRS", "August 2027", "Dec 2027", today=TODAY) == "deferred"
    assert classify_crop("Wheat — HRS", "July 2027", "Jul 2027", today=TODAY) == "deferred"
    # December delivery is deferred for wheat, never new crop.
    assert classify_crop("Wheat", "December 2027", "Dec 2027", today=TODAY) == "deferred"
    # Durum has no futures contract: no new-crop rule.
    assert classify_crop("Durum Wheat", "September 2027", None, today=TODAY) == "deferred"


def test_wheat_harvest_year_rolls_with_season():
    # August 2027, winter harvest done: Jul 2027 delivery is
    # nearby old crop, next new crop is Jul 2028 vs Jul 2028.
    aug = date(2027, 8, 15)
    assert classify_crop("Wheat", "July 2027", "Jul 2027", today=aug) == "deferred"
    assert classify_crop("Wheat", "July 2028", "Jul 2028", today=aug) == "new_crop"
    # October 2027, spring harvest done: Sep 2028 is next new crop.
    oct_ = date(2027, 10, 15)
    assert classify_crop("Wheat — HRS", "September 2028", "Sep 2028", today=oct_) == "new_crop"


def test_unknown_delivery_kept_unlabelled():
    assert classify_crop("Corn", None, None, today=TODAY) == "unknown"
    assert classify_crop("Corn", "Unspecified", None, today=TODAY) == "unknown"
