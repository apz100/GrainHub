"""Tests for the LAC source — public Bushel board (2026-12-17 repair).

The old DTN portal (londonag-dtn.com) is dead at the backend; LAC
now publishes on Bushel behind londonag.com/bids/. See
test_canada_boards_repair.py for discovery/aggregation coverage.
No live fetching inside pytest.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.platform.market_data.sources import lac_source  # noqa: E402


def test_lac_points_at_public_bushel_board() -> None:
    assert lac_source.LAC_BUSHEL_URL == "https://londonag.o.bushelsites.com/cash-bids"
    assert lac_source.LAC_COMPANY == "London Agricultural Commodities"


def test_lac_fallback_locations_are_the_verified_sixteen() -> None:
    assert len(lac_source.FALLBACK_LOCATIONS) == 16
    assert lac_source.FALLBACK_LOCATIONS["3707"] == "Charwen"
    assert lac_source.FALLBACK_LOCATIONS["3781"] == "Thamesville"
