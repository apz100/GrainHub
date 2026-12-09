"""Research articles API: one article per USDA release.

``GET /api/research/articles`` lists every article (headline, dek and
availability — cheap, cache-only). ``GET /api/research/articles/{slug}``
returns the full article. Both generate from the warmed research
cache; neither fetches a live upstream. A missing dataset returns an
honest ``available: false`` article, never a 404 or fake numbers.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.research_articles import (
    ARTICLE_TYPE_BY_SLUG,
    article_summaries,
    build_all_articles,
    build_article,
)

router = APIRouter(prefix="/api/research/articles", tags=["research-articles"])


@router.get("")
def list_articles(db: Session = Depends(get_db)) -> dict:
    articles = build_all_articles(db)
    return {
        "articles": article_summaries(articles),
        "unavailable": [
            {
                "slug": article["slug"],
                "title": article["title"],
                "reason": article["unavailable_reason"],
                "url": article["url"],
            }
            for article in articles
            if not article.get("available")
        ],
        "count": len([a for a in articles if a.get("available")]),
        "total": len(articles),
    }


@router.get("/{slug}")
def get_article(slug: str, db: Session = Depends(get_db)) -> dict:
    if slug not in ARTICLE_TYPE_BY_SLUG:
        raise HTTPException(status_code=404, detail=f"Unknown article: {slug}")
    return {"article": build_article(db, slug)}
