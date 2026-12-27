from __future__ import annotations
from datetime import date
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import uuid
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.api.routes.newsletter import NewsletterSignup
from app.core.config import settings
from app.models.newsletter_subscriber import NewsletterSubscriber
from app.services.daily_email import collect_releases, render_daily_email

DAY = date(2026, 12, 27)

def _data():
    return SimpleNamespace(
        report_date=DAY, issue_key="daily-2026-12-27",
        articles=[
            {"slug": "wasde", "title": "WASDE", "headline": "Corn carryout up",
             "url": "https://grainbids.com/research/articles/wasde",
             "as_of": "2026-12-27", "available": True, "source": "USDA"},
            {"slug": "barge", "title": "Barge", "headline": "Old",
             "url": "x", "as_of": "2026-12-20", "available": True},
        ],
        research=[{"report_type": "commitments_of_traders", "commodity": "Corn",
                   "report_date": "2026-12-27", "vintage": "2026-12-27",
                   "source": "CFTC", "source_url": "https://example.com/cot"}],
        futures={"items": [{"commodity": "Corn"}], "as_of": "2026-12-27", "source": "USDA AMS"},
        best_bids={"sections": []},
    )

def test_signup_optional_approx_location():
    p = NewsletterSignup(email="a@example.com", consent=True,
                         location_label=" Russell, ON ", postal_code="k4r 1e5",
                         latitude=45.258, longitude=-75.359, radius_km=100)
    assert p.location_label == "Russell, ON"
    assert p.postal_code == "K4R1E5"
    assert (p.latitude, p.longitude) == (45.3, -75.4)  # approximate grid
    assert NewsletterSignup(email="a@example.com", consent=True).location_label is None
    with pytest.raises(Exception):
        NewsletterSignup(email="a@example.com", consent=True, latitude=45.0)

def test_collect_all_new_releases_with_visuals():
    with patch.object(settings, "daily_email_visual_base_url", "https://grainbids.com/email-visuals"):
        releases = collect_releases(_data(), DAY)
    assert [r.slug for r in releases] == ["wasde", "cot", "futures"]
    assert releases[0].visual_url == "https://grainbids.com/email-visuals/2026-12-27/wasde.png"

def test_render_personalized_bids_and_release_visual():
    sub = NewsletterSubscriber(email="a@example.com", first_name="Adam",
                               location_label="Russell, ON", radius_km=100)
    bids = {"personalized": True, "origin_label": "Russell, ON", "radius_km": 100,
            "note": None, "bids": [{"commodity": "Corn", "company": "Test Co",
            "town": "Winchester", "cash_price_bu": 6.5, "basis": 1.9,
            "currency": "CAD", "delivery": "January 2027", "distance_km": 18}]}
    with patch.object(settings, "daily_email_visual_base_url", "https://grainbids.com/email-visuals"):
        releases = collect_releases(_data(), DAY)
    subject, text, html = render_daily_email(_data(), sub, bids, releases)
    assert subject == "GrainBids Daily — December 27, 2026"
    assert "Best bids within 100 km of Russell, ON" in text
    assert "Test Co – Winchester — $6.50/bu CAD" in text
    assert "Corn carryout up" in text and "wasde.png" in html
