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

def test_edition_selection():
    from app.services.daily_email import edition_for_subscriber
    mk = lambda **kw: NewsletterSubscriber(email="a@example.com", **kw)
    assert edition_for_subscriber(mk(postal_code="K4R1E5")) == "ca"
    assert edition_for_subscriber(mk(postal_code="38477")) == "us"
    assert edition_for_subscriber(mk(location_label="Prospect, TN")) == "us"
    assert edition_for_subscriber(mk(location_label="Winchester, ON")) == "ca"
    # Signup default region must not force Canada on a U.S. subscriber.
    assert edition_for_subscriber(mk(region="Eastern Ontario", latitude=35.0, longitude=-86.0)) == "us"
    assert edition_for_subscriber(mk(region="Eastern Ontario")) == "ca"
    # Explicit edition override wins over every inference signal.
    assert edition_for_subscriber(mk(region="Eastern Ontario", edition="us")) == "us"
    assert edition_for_subscriber(mk(postal_code="38477", edition="ca")) == "ca"

def test_render_us_edition_categories_and_currency():
    sub = NewsletterSubscriber(email="a@example.com", first_name="John", postal_code="38477")
    bids = {"personalized": True, "origin_label": "Prospect, TN", "radius_km": 100,
            "note": None, "bids": [
                {"commodity": "Corn", "company": "Test Coop", "town": "Prospect",
                 "state_province": "TN", "cash_price_bu": 4.5, "basis": -0.2,
                 "currency": "USD", "delivery": "January 2027", "distance_km": 5},
                {"commodity": "Corn", "company": "Ontario Co", "town": "Windsor",
                 "state_province": "ON", "cash_price_bu": 6.8, "basis": 2.1,
                 "currency": "CAD", "delivery": "June 2027", "distance_km": 900}]}
    data = _data()
    data.futures = {"items": [{"commodity": "Corn", "contract_month": "Mar 2027", "settle": 4.61}],
                    "as_of": "2026-12-24", "source": "USDA AMS"}
    with patch.object(settings, "daily_email_visual_base_url", "https://grainbids.com/email-visuals"):
        releases = collect_releases(data, DAY)
    from app.services.daily_email import Release
    releases = [Release("inventory-draw", "Eastern soybean stocks down", "CGC",
                        "2026-12-27", "https://grainbids.com/research", None),
                Release("supply", "AAFC supply outlook", "AAFC",
                        "2026-12-27", "https://grainbids.com/research", None)] + releases
    subject, text, html = render_daily_email(data, sub, bids, releases)
    assert "DAILY REPORT · U.S." in html
    # v9: no "Also in Canada" — Canadian releases never render in U.S. edition.
    assert "ALSO IN CANADA" not in html and "also in Canada" not in html
    assert "Eastern soybean stocks down" not in html and "AAFC supply outlook" not in text
    assert "Test Coop – Prospect, TN — $4.50/bu USD" in text
    assert "Ontario Co" not in text  # CAD never blended into U.S. edition
    assert html.index("letter-spacing:3px") < html.index("BASIS MOVERS") < html.rindex("letter-spacing:3px")
    assert "Prior-day settlement, labelled" in html and "$4.61/bu" in html
    assert "IN TODAY'S REPORT" in html
    assert "{{postal_address}}" in html  # placeholder until Adam confirms

def test_send_fails_closed_without_visuals_or_postal():
    from app.services.daily_email import deliver_daily_email
    from unittest.mock import MagicMock
    db = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = []
    with patch.object(settings, "daily_email_visual_base_url", ""):
        with pytest.raises(RuntimeError, match="DAILY_EMAIL_VISUAL_BASE_URL|MARKET_REPORT"):
            deliver_daily_email(db, org_id=uuid.uuid4(), data=_data(), send=True, approved=True)
