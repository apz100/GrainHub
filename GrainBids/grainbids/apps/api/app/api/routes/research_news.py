"""Slice-3 research routes: news, drought, ethanol, barge, river levels, analysis.

The raw dataset routes are free content (Adam, 2026-12-15): public
USDA/EIA/USGS numbers are the shop window, not the product. Only
``/analysis`` — the composed briefing — stays behind Research Pro.

All datasets are served from ``research_cache_entries`` via
``get_or_fetch`` (same envelope as the existing research routes),
except ``/analysis``, which composes a templated briefing from the
already-cached rows and never fetches live. Ethanol returns 503
until the free EIA key is configured (Adam's step).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.request_context import RequestContext, get_request_context
from app.services.entitlements import require_silo
from app.db.session import get_db
from app.services.research import ResearchKeyRequired, ResearchUpstreamError
from app.services.research_cache import get_or_fetch
from app.services.research_news import (
    build_templated_analysis,
    fetch_barge,
    fetch_drought,
    fetch_ethanol,
    fetch_nass_news,
    fetch_river_levels,
)

router = APIRouter(prefix="/api/research", tags=["research"])


def _cache_envelope(cached) -> dict[str, object]:
    return {
        "state": cached.cache_state,
        "fetched_at": cached.fetched_at.isoformat() if cached.fetched_at else None,
    }


def _cached_route(db: Session, *, dataset: str, source: str, fetcher):
    try:
        return get_or_fetch(
            db, dataset=dataset, cache_key="latest", source=source, fetcher=fetcher
        )
    except ResearchKeyRequired as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/news")
def news(
    limit: int = Query(50, ge=1, le=200),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """USDA NASS newsroom feed (cached 6 h)."""
    cached = _cached_route(
        db,
        dataset="research_news",
        source="USDA NASS Newsroom",
        fetcher=lambda: fetch_nass_news(limit=200),
    )
    items = cached.payload.get("items", [])
    return {
        "source": "USDA NASS Newsroom",
        "feed_url": cached.payload.get("feed_url"),
        "items": items[:limit],
        "count": len(items[:limit]),
        "grain_related_count": cached.payload.get("grain_related_count"),
        "cache": _cache_envelope(cached),
    }


@router.get("/drought")
def drought(
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """U.S. Drought Monitor statistics for the grain states + CONUS (cached 7 days)."""
    cached = _cached_route(
        db,
        dataset="research_drought",
        source="U.S. Drought Monitor",
        fetcher=fetch_drought,
    )
    return {
        "map_date": cached.payload.get("map_date"),
        "states": cached.payload.get("states", []),
        "national": cached.payload.get("national"),
        "failed_states": cached.payload.get("failed_states", []),
        "source": "U.S. Drought Monitor (UNL / NOAA / USDA)",
        "note": cached.payload.get("note"),
        "cache": _cache_envelope(cached),
    }


@router.get("/ethanol")
def ethanol(
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Weekly fuel-ethanol production + stocks from EIA v2 (cached 7 days).

    503 until the free EIA key is configured (EIA_API_KEY).
    """
    cached = _cached_route(
        db,
        dataset="research_ethanol",
        source="U.S. Energy Information Administration",
        fetcher=fetch_ethanol,
    )
    return {
        "as_of": cached.payload.get("as_of"),
        "production": cached.payload.get("production", []),
        "stocks": cached.payload.get("stocks", []),
        "source": "U.S. Energy Information Administration (Weekly Petroleum Status Report)",
        "cache": _cache_envelope(cached),
    }


@router.get("/barge")
def barge(
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """GTR barge rates (Table 9) + barged grain movements (Table 10) (cached 7 days)."""
    cached = _cached_route(
        db,
        dataset="research_barge",
        source="USDA AMS Grain Transportation Report",
        fetcher=fetch_barge,
    )
    return {
        "week_ending": cached.payload.get("week_ending"),
        "rates": cached.payload.get("rates", []),
        "movements": cached.payload.get("movements", []),
        "unavailable": cached.payload.get("unavailable", []),
        "source": "USDA AMS Grain Transportation Report",
        "cache": _cache_envelope(cached),
    }


@router.get("/river-levels")
def river_levels(
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Mississippi gauges (USGS) + Rhine/Danube (PEGELONLINE) + Gatun Lake (cached 1 h)."""
    cached = _cached_route(
        db,
        dataset="research_river_levels",
        source="USGS NWIS / PEGELONLINE / Panama Canal Authority",
        fetcher=fetch_river_levels,
    )
    return {
        "gauges": cached.payload.get("gauges", []),
        "unavailable": cached.payload.get("unavailable", []),
        "source": "USGS NWIS / PEGELONLINE / Panama Canal Authority",
        "cache": _cache_envelope(cached),
    }


@router.get("/analysis")
def analysis(
    context: RequestContext = Depends(require_silo("research")),
    db: Session = Depends(get_db),
):
    """Templated research briefing, composed from cached data (no LLM, no live fetch)."""
    return build_templated_analysis(db, context.org_id)
