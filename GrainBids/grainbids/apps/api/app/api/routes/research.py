from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.request_context import RequestContext, get_request_context, require_admin
from app.services.entitlements import require_silo
from app.db.session import get_db
from app.models.research_report import ResearchReport
from app.services.research import (
    REPORT_TYPES,
    ResearchKeyRequired,
    ResearchUpstreamError,
    fetch_commitments_of_traders_disaggregated,
    fetch_crop_progress,
    fetch_export_inspections,
    fetch_export_sales,
    fetch_fas_psd,
    fetch_fas_psd_attribute_names,
    fetch_fas_psd_country,
    fetch_fas_psd_country_names,
    fetch_fas_psd_unit_names,
    fetch_fas_psd_world,
    fetch_nass_county_quick_stats,
    fetch_nass_quick_stats,
    fetch_public_file_text,
    fetch_wasde_latest,
    filter_nass_acreage_records,
    filter_nass_county_acreage_records,
    parse_commitments_of_traders_text,
    parse_crop_production_text,
    parse_crop_progress_text,
    parse_export_inspections_text,
    parse_export_sales_text,
    parse_fas_psd_rows,
    parse_grain_stocks_text,
    parse_nass_records,
    parse_wasde_text,
    research_status,
)
from app.services.research_cache import get_cached, get_or_fetch

router = APIRouter(prefix="/api/research", tags=["research"])


def _serialize(report: ResearchReport) -> dict[str, object]:
    return {
        "id": str(report.id),
        "report_type": report.report_type,
        "commodity": report.commodity,
        "report_date": report.report_date,
        "vintage": report.vintage,
        "source": report.source,
        "source_url": report.source_url,
        "delay_label": report.delay_label,
        "payload": report.payload,
        "created_at": report.created_at.isoformat() if report.created_at else None,
    }


@router.get("/status")
def status(context: RequestContext = Depends(get_request_context)):
    current = research_status()
    return {
        "nass_configured": current.nass_configured,
        "fas_configured": current.fas_configured,
        "wasde_file_url": current.wasde_file_url,
        "crop_progress_file_url": current.crop_progress_file_url,
        "note": (
            "Keys are never returned. NASS / FAS collectors report "
            "'key required' until a free key is configured in env."
        ),
    }


@router.get("/reports")
def list_reports(
    report_type: str | None = Query(None),
    commodity: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    query = select(ResearchReport).where(ResearchReport.org_id == context.org_id)
    if report_type:
        query = query.where(ResearchReport.report_type == report_type)
    if commodity:
        query = query.where(ResearchReport.commodity.ilike(f"%{commodity.strip()}%"))
    rows = db.execute(query.order_by(ResearchReport.report_date.desc()).limit(limit)).scalars().all()
    return {"reports": [_serialize(row) for row in rows], "count": len(rows)}


@router.get("/wasde")
def wasde(
    commodity: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    return list_reports(
        report_type="wasde", commodity=commodity, limit=limit, context=context, db=db
    )


@router.get("/wasde/latest")
def wasde_latest(
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Latest WASDE U.S. ending stocks, auto-collected monthly.

    A separate path from ``/wasde`` (which lists stored report rows
    from manual ingest-file): this discovers the current release on
    ESMIS, parses the headline ending-stocks lines and caches them
    24 h, warmed twice daily by the ingestion workflow — so the page
    no longer depends on a manual admin ingest that never happened.
    Ungated, matching the existing ``/wasde`` route; the free-vs-
    Research-Pro call for dataset pages is still Adam's to make.
    """
    try:
        cached = get_or_fetch(
            db,
            dataset="wasde_latest",
            cache_key="latest",
            source="USDA WASDE",
            fetcher=fetch_wasde_latest,
        )
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "source": "USDA WASDE",
        "report_month": cached.payload.get("report_month"),
        "source_url": cached.payload.get("source_url"),
        "rows": cached.payload.get("rows", []),
        "cache": _cache_envelope(cached),
    }


@router.get("/crop-progress")
def crop_progress(
    commodity: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    return list_reports(
        report_type="crop_progress", commodity=commodity, limit=limit, context=context, db=db
    )


@router.get("/nass")
def nass(
    commodity: str = Query(...),
    year: int = Query(...),
    context: RequestContext = Depends(get_request_context),
):
    try:
        records = fetch_nass_quick_stats(commodity=commodity, year=year)
    except ResearchKeyRequired as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "commodity": commodity,
        "year": year,
        "source": "USDA NASS Quick Stats",
        "records": parse_nass_records(records),
    }


def _cache_envelope(cached) -> dict[str, object]:
    return {
        "state": cached.cache_state,
        "fetched_at": cached.fetched_at.isoformat() if cached.fetched_at else None,
    }


def _psd_names(db: Session, kind: str) -> dict[int, str]:
    """PSD attribute/unit name tables, cached for a week.

    Payloads store {str(id): name} (JSON keys are strings); the
    decoder wants {int(id): name}, so keys are converted back here.
    """
    if kind == "attributes":
        dataset, fetcher = "fas_psd_attributes", fetch_fas_psd_attribute_names
    else:
        dataset, fetcher = "fas_psd_units", fetch_fas_psd_unit_names
    cached = get_or_fetch(
        db,
        dataset=dataset,
        cache_key="all",
        source="USDA FAS PSD",
        fetcher=lambda: {"names": {str(k): v for k, v in fetcher().items()}},
    )
    return {int(k): str(v) for k, v in cached.payload.get("names", {}).items()}


def _psd_country_names(db: Session) -> dict[str, str]:
    """PSD country-code → country-name table, cached for a week.

    Unlike the attribute/unit tables the keys are two-letter codes,
    not ids, so they stay strings (no int conversion).
    """
    cached = get_or_fetch(
        db,
        dataset="fas_psd_countries",
        cache_key="all",
        source="USDA FAS PSD",
        fetcher=lambda: {"names": fetch_fas_psd_country_names()},
    )
    return {str(k): str(v) for k, v in cached.payload.get("names", {}).items()}


@router.get("/fas-psd/commodities")
def fas_psd_commodities(
    commodity_code: str = Query(...),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """PSD commodity catalogue rows for one commodity code (cached 24 h)."""
    try:
        cached = get_or_fetch(
            db,
            dataset="fas_psd_commodities",
            cache_key=commodity_code,
            source="USDA FAS PSD",
            fetcher=lambda: {"rows": fetch_fas_psd(commodity_code=commodity_code)},
        )
    except ResearchKeyRequired as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "commodity_code": commodity_code,
        "source": "USDA FAS PSD",
        "rows": cached.payload.get("rows", []),
        "cache": _cache_envelope(cached),
    }


@router.get("/fas-psd/world")
def fas_psd_world(
    commodity_code: str = Query("0440000"),
    year: int = Query(2026),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Decoded world PSD table for one commodity + marketing year.

    Live shape verified 2026-11-20: /api/psd/commodity/{code}/world/
    year/{year}; rows are decoded with the runtime attribute/unit
    lookups (never hardcoded ids). Cached 24 h; the response carries
    the cache state and fetch time so staleness is never hidden.
    """

    def _fetch_world() -> dict[str, object]:
        raw_rows = fetch_fas_psd_world(commodity_code=commodity_code, market_year=year)
        attributes = _psd_names(db, "attributes")
        units = _psd_names(db, "units")
        return {
            "rows": parse_fas_psd_rows(
                raw_rows, attribute_names=attributes, unit_names=units
            )
        }

    try:
        cached = get_or_fetch(
            db,
            dataset="fas_psd_world",
            cache_key=f"{commodity_code}/{year}",
            source="USDA FAS PSD",
            fetcher=_fetch_world,
        )
    except ResearchKeyRequired as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "commodity_code": commodity_code,
        "market_year": year,
        "source": "USDA FAS PSD",
        "rows": cached.payload.get("rows", []),
        "cache": _cache_envelope(cached),
    }


@router.get("/fas-psd/country")
def fas_psd_country(
    commodity_code: str = Query("0440000"),
    year: int = Query(2026),
    country: str | None = Query(None),
    context: RequestContext = Depends(require_silo("research")),
    db: Session = Depends(get_db),
):
    """Decoded per-country PSD table for one commodity + marketing year.

    The WASDE-depth fill: the full balance sheet (area, stocks,
    production, trade, consumption, ending stocks) for every country
    the FAS PSD publishes — corn 2026 is 125 countries — from
    /api/psd/commodity/{code}/country/all/year/{year}, decoded with
    the runtime attribute / unit / country-name lookups. The warmup
    caches the whole country=all table (key ``{code}/{year}/all``)
    and a ``country`` filter selects one code (e.g. ``BR``) or name
    (e.g. ``Brazil``) from it, exactly as the commodities route
    filters the catalogue client-side. Cached 24 h.
    """

    def _fetch_country() -> dict[str, object]:
        raw_rows = fetch_fas_psd_country(
            commodity_code=commodity_code, country_code="all", market_year=year
        )
        attributes = _psd_names(db, "attributes")
        units = _psd_names(db, "units")
        countries = _psd_country_names(db)
        return {
            "rows": parse_fas_psd_rows(
                raw_rows,
                attribute_names=attributes,
                unit_names=units,
                country_names=countries,
            )
        }

    try:
        cached = get_or_fetch(
            db,
            dataset="fas_psd_country",
            cache_key=f"{commodity_code}/{year}/all",
            source="USDA FAS PSD",
            fetcher=_fetch_country,
        )
    except ResearchKeyRequired as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    rows = cached.payload.get("rows", [])
    if country:
        wanted = country.strip()
        rows = [
            row
            for row in rows
            if str(row.get("country_code", "")).upper() == wanted.upper()
            or str(row.get("country", "")).lower() == wanted.lower()
        ]
    return {
        "commodity_code": commodity_code,
        "market_year": year,
        "country": country,
        "source": "USDA FAS PSD",
        "rows": rows,
        "cache": _cache_envelope(cached),
    }


@router.get("/nass/series")
def nass_series(
    commodity: str = Query(...),
    year: int = Query(...),
    limit: int = Query(500, ge=1, le=5000),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Cached variant of /nass (24 h) with a bounded record count.

    /nass stays the always-live passthrough; this route exists for
    pages that reload often. ``truncated`` says plainly when the
    parsed series was cut to ``limit``.
    """

    def _fetch_series() -> dict[str, object]:
        records = parse_nass_records(fetch_nass_quick_stats(commodity=commodity, year=year))
        return {"records": records, "total_records": len(records)}

    try:
        cached = get_or_fetch(
            db,
            dataset="nass_series",
            cache_key=f"{commodity.upper()}/{year}",
            source="USDA NASS Quick Stats",
            fetcher=_fetch_series,
        )
    except ResearchKeyRequired as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    records = cached.payload.get("records", [])
    total = cached.payload.get("total_records", len(records))
    return {
        "commodity": commodity,
        "year": year,
        "source": "USDA NASS Quick Stats",
        "records": records[:limit],
        "total_records": total,
        "truncated": total > limit,
        "cache": _cache_envelope(cached),
    }


@router.get("/acreage")
def acreage(
    commodity: str = Query(...),
    year: int = Query(...),
    state: str | None = Query(None),
    measure: str | None = Query(None),
    level: str | None = Query(None),
    county: str | None = Query(None),
    limit: int = Query(500, ge=1, le=5000),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Planted / harvested acreage for one commodity + year (cached 24 h).

    The NASS half of the acreage dataset: national ("US TOTAL") +
    state rows, unit ACRES, with wheat / rice classes kept apart by
    ``short_desc`` (e.g. "WHEAT, WINTER - ACRES PLANTED"). Derived
    from the cached ``nass_series`` row when one is in place (the
    warmup writes both), so the route rarely reaches the upstream.
    ``state`` filters to one state (or "US TOTAL" for the national
    row); ``measure`` filters to planted / harvested. FSA acreage is
    not served here yet — the FSA Crop Acreage Data files are
    confirmed live on fsa.usda.gov, but fsa.usda.gov serves zero
    bytes to this host, so no live download could be verified and
    no FSA parser was written; see the fsa-acreage report.

    County level (``level=county``, ``state`` required; ``county``
    narrows to one county): county planted / harvested acres from
    the ``nass_county_acreage`` dataset, key
    ``{COMMODITY}/{year}/{STATE}``, fetched on demand per state —
    county rows for every county x 7 commodities are far too many
    to warm, but one state x one commodity is a few hundred rows.
    County rows lag the state figures by about a year (verified
    live 2026-12-09: 2026 county is 0 rows for every commodity,
    2025 is the latest county year), so a county request for a
    year with no county rows yet returns ``records: []`` — an
    honest empty result, not an error.
    """
    if measure is not None and measure.strip().lower() not in ("planted", "harvested"):
        raise HTTPException(
            status_code=400, detail="measure must be planted or harvested."
        )
    county_level = (level is not None and level.strip().lower() == "county") or (
        county is not None and county.strip() != ""
    )
    if level is not None and level.strip().lower() not in ("state", "county"):
        raise HTTPException(status_code=400, detail="level must be state or county.")
    if county_level and (state is None or state.strip() == ""):
        raise HTTPException(
            status_code=400, detail="state is required for county-level acreage."
        )

    if county_level:
        wanted_state = state.strip()  # type: ignore[union-attr]

        def _fetch_county_acreage() -> dict[str, object]:
            # Same derivation as the state level: the cached series
            # row already holds this state's county rows when one
            # is in place (the series fetch is level-unfiltered);
            # otherwise one county-scoped upstream request.
            cached_series = get_cached(
                db, dataset="nass_series", cache_key=f"{commodity.upper()}/{year}"
            )
            if cached_series is not None:
                records = cached_series.payload.get("records", [])
            else:
                records = parse_nass_records(
                    fetch_nass_county_quick_stats(
                        commodity=commodity, year=year, state_name=wanted_state
                    )
                )
            rows = filter_nass_county_acreage_records(records, wanted_state)
            return {"records": rows, "total_records": len(rows)}

        try:
            cached = get_or_fetch(
                db,
                dataset="nass_county_acreage",
                cache_key=f"{commodity.upper()}/{year}/{wanted_state.upper()}",
                source="USDA NASS Quick Stats",
                fetcher=_fetch_county_acreage,
            )
        except ResearchKeyRequired as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ResearchUpstreamError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        records = cached.payload.get("records", [])
        total = cached.payload.get("total_records", len(records))
        if county:
            wanted_county = county.strip().lower()
            records = [
                row
                for row in records
                if str(row.get("county", "")).strip().lower() == wanted_county
            ]
        if measure:
            wanted_measure = measure.strip().lower()
            records = [
                row
                for row in records
                if str(row.get("measure", "")).lower() == wanted_measure
            ]
        return {
            "commodity": commodity,
            "year": year,
            "state": state,
            "county": county,
            "level": "county",
            "measure": measure,
            "source": "USDA NASS Quick Stats",
            "records": records[:limit],
            "total_records": total,
            "filtered_records": len(records),
            "truncated": len(records) > limit,
            "cache": _cache_envelope(cached),
        }

    def _fetch_acreage() -> dict[str, object]:
        # The warmup's _fetch_nass_acreage verbatim: derive from the
        # cached series row when it exists, live-fetch (and parse)
        # only when it does not.
        cached_series = get_cached(
            db, dataset="nass_series", cache_key=f"{commodity.upper()}/{year}"
        )
        if cached_series is not None:
            records = cached_series.payload.get("records", [])
        else:
            records = parse_nass_records(
                fetch_nass_quick_stats(commodity=commodity, year=year)
            )
        rows = filter_nass_acreage_records(records)
        return {"records": rows, "total_records": len(rows)}

    try:
        cached = get_or_fetch(
            db,
            dataset="nass_acreage",
            cache_key=f"{commodity.upper()}/{year}",
            source="USDA NASS Quick Stats",
            fetcher=_fetch_acreage,
        )
    except ResearchKeyRequired as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    records = cached.payload.get("records", [])
    total = cached.payload.get("total_records", len(records))
    if state:
        wanted_state = state.strip().lower()
        records = [
            row for row in records if str(row.get("state", "")).lower() == wanted_state
        ]
    if measure:
        wanted_measure = measure.strip().lower()
        records = [
            row
            for row in records
            if str(row.get("measure", "")).lower() == wanted_measure
        ]
    return {
        "commodity": commodity,
        "year": year,
        "state": state,
        "level": "state",
        "measure": measure,
        "source": "USDA NASS Quick Stats",
        "records": records[:limit],
        "total_records": total,
        "filtered_records": len(records),
        "truncated": len(records) > limit,
        "cache": _cache_envelope(cached),
    }


@router.get("/export-sales")
def export_sales(
    commodity: str | None = Query(None),
    country: str | None = Query(None),
    context: RequestContext = Depends(require_silo("research")),
    db: Session = Depends(get_db),
):
    """Weekly FAS Export Sales, per destination country + national TOTAL.

    One row per (commodity, type, country, metric) for the latest
    week-ending date in the AgTransport mirror, plus a summed TOTAL
    row per (commodity, type, metric). Cached 24 h (the publication
    is weekly); the response carries the week-ending date on every
    row so staleness is never hidden.
    """
    try:
        cached = get_or_fetch(
            db,
            dataset="fas_export_sales",
            cache_key="latest",
            source="USDA FAS Export Sales",
            fetcher=lambda: {"rows": fetch_export_sales()},
        )
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    rows = cached.payload.get("rows", [])
    if commodity:
        rows = [row for row in rows if str(row.get("commodity", "")).lower() == commodity.strip().lower()]
    if country:
        rows = [row for row in rows if str(row.get("country", "")).lower() == country.strip().lower()]
    return {
        "commodity": commodity,
        "country": country,
        "source": "USDA FAS Export Sales",
        "rows": rows,
        "cache": _cache_envelope(cached),
    }


@router.get("/export-inspections")
def export_inspections(
    commodity: str | None = Query(None),
    context: RequestContext = Depends(require_silo("research")),
    db: Session = Depends(get_db),
):
    """Weekly AMS / FGIS export-inspection report (wa_gr101.txt).

    The five tables — summary by grain, soybeans by port area +
    country, wheat by class / region / port area, grains by region +
    port area, grains by region + country — as one row per (grain,
    metric) / (grain, port area / country). Cached 24 h (the
    publication is weekly, Mondays). Rows flagged
    ``excluded_from_total`` are wheat shipped for storage in Canada
    and are not part of the inspection totals.
    """
    try:
        cached = get_or_fetch(
            db,
            dataset="export_inspections",
            cache_key="latest",
            source="USDA AMS Export Grain Inspections",
            fetcher=lambda: {"rows": fetch_export_inspections()},
        )
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    rows = cached.payload.get("rows", [])
    if commodity:
        rows = [row for row in rows if str(row.get("commodity", "")).lower() == commodity.strip().lower()]
    return {
        "commodity": commodity,
        "source": "USDA AMS Export Grain Inspections",
        "rows": rows,
        "cache": _cache_envelope(cached),
    }


@router.get("/commitments-of-traders")
def commitments_of_traders(
    commodity: str | None = Query(None),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Weekly CFTC Disaggregated COT, futures+options combined.

    The four trader categories (Producer/Merchant, Swap Dealers,
    Managed Money, Other Reportables) long/short/spread plus open
    interest, for the latest week in the CFTC Disaggregated dataset
    (``kh3c-gbw2``), grain markets only — including Canola, which the
    CFTC already covers, so no second canola feed exists. Cached
    7 days (the publication is weekly, Fridays); the response
    carries the report date on every row so staleness is never
    hidden. The Legacy futures-only COT is NOT served here: it stays
    manual-only via POST /ingest-file and the /reports listing the
    page already reads — this endpoint extends that page with the
    auto-ingested Disaggregated view, it does not replace it.
    """
    try:
        cached = get_or_fetch(
            db,
            dataset="cot_disaggregated",
            cache_key="latest",
            source="CFTC Commitments of Traders (Disaggregated)",
            fetcher=lambda: {"rows": fetch_commitments_of_traders_disaggregated()},
        )
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    rows = cached.payload.get("rows", [])
    if commodity:
        rows = [row for row in rows if str(row.get("commodity", "")).lower() == commodity.strip().lower()]
    return {
        "commodity": commodity,
        "source": "CFTC Commitments of Traders (Disaggregated)",
        "rows": rows,
        "cache": _cache_envelope(cached),
    }


@router.get("/crop-progress/latest")
def crop_progress_latest(
    commodity: str | None = Query(None),
    state: str | None = Query(None),
    context: RequestContext = Depends(require_silo("research")),
    db: Session = Depends(get_db),
):
    """Latest NASS Crop Progress week, state by state.

    A separate path from ``/crop-progress`` (which lists stored
    report rows): this is the live weekly file parsed into state x
    stage progress, state conditions, topsoil / subsoil moisture and
    days suitable for fieldwork. Cached 24 h (the publication is
    weekly); every row carries its week-ending date.
    """
    try:
        cached = get_or_fetch(
            db,
            dataset="crop_progress",
            cache_key="latest",
            source="USDA NASS Crop Progress",
            fetcher=lambda: {"rows": fetch_crop_progress()},
        )
    except ResearchUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    rows = cached.payload.get("rows", [])
    if commodity:
        rows = [row for row in rows if str(row.get("commodity", "")).lower() == commodity.strip().lower()]
    if state:
        rows = [row for row in rows if str(row.get("state", "")).lower() == state.strip().lower()]
    return {
        "commodity": commodity,
        "state": state,
        "source": "USDA NASS Crop Progress",
        "rows": rows,
        "cache": _cache_envelope(cached),
    }


@router.post("/ingest-file")
def ingest_file(
    payload: dict,
    context: RequestContext = Depends(require_admin),
    db: Session = Depends(get_db),
):
    report_type = str(payload.get("report_type") or "").strip()
    if report_type not in REPORT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"report_type must be one of {', '.join(REPORT_TYPES)}.",
        )
    url = str(payload.get("url") or "").strip()
    text = payload.get("text")
    report_date = str(payload.get("report_date") or "").strip() or "unknown"
    if text is None:
        if not url:
            raise HTTPException(status_code=400, detail="Provide url or text for the report file.")
        try:
            text = fetch_public_file_text(url)
        except ResearchUpstreamError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    if report_type == "wasde":
        values = parse_wasde_text(str(text))
        source = "USDA WASDE"
    elif report_type == "crop_progress":
        values = parse_crop_progress_text(str(text))
        source = "USDA NASS Crop Progress"
    elif report_type == "grain_stocks":
        values = parse_grain_stocks_text(str(text))
        source = "USDA NASS Grain Stocks"
    elif report_type == "export_sales":
        values = parse_export_sales_text(str(text))
        source = "USDA FAS Export Sales"
    elif report_type == "export_inspections":
        values = parse_export_inspections_text(str(text))
        source = "USDA AMS Export Grain Inspections"
    elif report_type == "commitments_of_traders":
        values = parse_commitments_of_traders_text(str(text))
        source = "CFTC Commitments of Traders"
    elif report_type == "crop_production":
        values = parse_crop_production_text(str(text))
        source = "USDA NASS Crop Production"
    else:
        values = []
        source = f"USDA {report_type.replace('_', ' ').title()}"
    commodities = sorted({str(v.get("commodity")) for v in values if v.get("commodity")})
    stored = 0
    for commodity in commodities or ["All"]:
        rows = [v for v in values if str(v.get("commodity")) == commodity] or values
        report = ResearchReport(
            org_id=context.org_id,
            report_type=report_type,
            commodity=commodity,
            report_date=report_date,
            vintage=report_date,
            source=source,
            source_url=url or None,
            delay_label="Public release file; no delay beyond the release itself.",
            payload={"values": rows},
        )
        db.add(report)
        stored += 1
    db.commit()
    return {
        "report_type": report_type,
        "report_date": report_date,
        "source": source,
        "values_found": len(values),
        "reports_stored": stored,
        "note": "Only values present in the file were stored. Nothing was invented.",
    }
