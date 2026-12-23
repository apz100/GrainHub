"""Publish the static homepage/board snapshot after ingestion.

Runs as the last data step of the twice-daily ingestion workflow
(~08:05 + ~15:05 Toronto), once new bids have landed. Builds the
exact homepage pools + facets the API serves today and publishes
them as static JSON to Cloudflare R2 (versioned objects first,
``*-latest.json`` pointers last), so public reads come from the CDN
instead of re-reading Supabase on every cold API process
(2026-12-23 egress fix; see app/services/static_snapshot.py).

Exit codes: 0 = published, or R2 not configured yet (snapshot
written to the local fallback dir, clearly logged -- Adam's
Cloudflare checklist is in docs/decisions/static-snapshot-cloudflare.md).
1 = configured publish failed or the candidate snapshot failed
validation; in both cases the previous latest is untouched and
last-good keeps serving, labelled by capture date.
"""

from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import select

from app.api.routes.normalized_prices import build_public_snapshot
from app.core.config import settings
from app.db.session import get_sessionmaker
from app.models.organization import Organization
from app.services.static_snapshot import (
    LocalDirStore,
    R2Store,
    SnapshotValidationError,
    egress_estimate,
    publish_snapshot,
)

logger = logging.getLogger(__name__)


def _store() -> tuple[object, bool]:
    r2 = R2Store(
        account_id=settings.snapshot_r2_account_id,
        bucket=settings.snapshot_r2_bucket,
        access_key_id=settings.snapshot_r2_access_key_id,
        secret_access_key=settings.snapshot_r2_secret_access_key,
    )
    if r2.configured:
        return r2, True
    return LocalDirStore(root=Path(settings.snapshot_local_dir)), False


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    session_local = get_sessionmaker()
    with session_local() as db:
        organization = db.execute(
            select(Organization).order_by(Organization.created_at.asc()).limit(1)
        ).scalar_one_or_none()
        if organization is None:
            logger.error("static snapshot: no organization in DB; nothing published")
            return 1
        context = SimpleNamespace(org_id=organization.id)
        pools, facets = build_public_snapshot(context=context, db=db)

    store, r2_configured = _store()
    try:
        result = publish_snapshot(store, pools=pools, facets=facets)
    except SnapshotValidationError as exc:
        logger.error(
            "static snapshot: candidate rejected (%s); last-good latest untouched",
            exc,
        )
        return 1
    except Exception:
        logger.exception(
            "static snapshot: publish failed; last-good latest untouched"
        )
        return 1

    estimate = egress_estimate(
        homepage_bytes=result.homepage_bytes, facets_bytes=result.facets_bytes
    )
    logger.info(
        "static snapshot: %s rows, captured_at_max=%s, homepage=%d bytes, "
        "facets=%d bytes, versioned=%s",
        result.total_rows,
        result.captured_at_max,
        result.homepage_bytes,
        result.facets_bytes,
        result.homepage_key,
    )
    logger.info(
        "static snapshot egress estimate (labelled): one full board "
        "re-read ~= %d bytes; snapshot mode reads Supabase ~%d/day = "
        "%.3f GB/month for the board (reader traffic hits Cloudflare, "
        "R2 egress free)",
        estimate["board_bytes"],
        estimate["publishes_per_day"],
        estimate["after_gb_per_month"],
    )
    if not r2_configured:
        logger.warning(
            "static snapshot: R2 NOT configured (SNAPSHOT_R2_* env empty); "
            "wrote local fallback under %s only -- nothing uploaded. "
            "See docs/decisions/static-snapshot-cloudflare.md for the "
            "Cloudflare checklist.",
            settings.snapshot_local_dir,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
