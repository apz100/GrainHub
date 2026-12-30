from __future__ import annotations

import re


NULL_LIKE = {"nan", "none", "null", "na", "n/a", "-"}
REGION_SOURCE_LABELS = {
    "eastern ontario cash bids": "Eastern Ontario",
    "ontario cash bids": "Ontario",
    # Quebec + Prairies batch (2026-11-29): regional-average
    # publishers, not buyers. GrainWiz publishes the Quebec
    # province average; PDQ publishes the 10-region Prairie
    # averages. Region scope means the source creates no Company
    # identity and the API shows it as region attribution, not a
    # company a farmer could sell to.
    "grainwiz": "Quebec",
    "pdq": "Prairies",
    "pgq": "Quebec",
    "saskatchewan agriculture": "Saskatchewan",
    "alberta agriculture": "Alberta",
    "manitoba agriculture": "Manitoba",
}
REGION_CANONICAL_SOURCE_LABELS = {
    "eastern ontario": ("Eastern Ontario Cash Bids",),
    "ontario": ("Ontario Cash Bids",),
    "quebec": ("GrainWiz", "PGQ"),
    "prairies": ("PDQ",),
    "saskatchewan": ("Saskatchewan Agriculture",),
    "alberta": ("Alberta Agriculture",),
    "manitoba": ("Manitoba Agriculture",),
}
LOCATION_CANONICAL_OVERRIDES = {
    # Known deterministic typo/variant cleanups
    "starffordville": "Straffordville",
    "staffordville": "Straffordville",
    # User-approved location label canonical display
    "prescott transfer": "Prescott",
    "prescott (transfer)": "Prescott",
    "ingredion cardinal": "Cardinal",
    "johnstown ethanol": "Johnstown",
    "johnstown (ethanol)": "Johnstown",
    "embrun elevator": "Embrun",
    "embrun co-op": "Embrun",
    "embrun coop": "Embrun",
    # Source-emitted variants that should map to one market location label
    "toledo": "Toledo Elevator",
    "toledo corn": "Toledo Elevator",
    "toledo soybeans": "Toledo Elevator",
}


def normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(value).strip())
    if not cleaned:
        return None
    if cleaned.casefold() in NULL_LIKE:
        return None
    return cleaned


def canonical_key(value: str | None) -> str | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None
    return normalized.casefold()


def is_benchmark_location_label(value: str | None) -> bool:
    """True for region / benchmark labels that are not a single elevator.

    Restored in Cycle 1: ``location_company_seed_docx`` imports this name
    but it was missing from this module, which broke test collection.
    A label is a benchmark when it names a region aggregate (see
    ``REGION_SOURCE_LABELS``) or contains a benchmark/average/index
    marker. Town-level elevator labels such as "Mitchell GLG Corn"
    do not match.
    """
    normalized = normalize_text(value)
    if normalized is None:
        return False
    lowered = normalized.casefold()
    if lowered in REGION_SOURCE_LABELS:
        return True
    return any(
        token in lowered
        for token in (
            "benchmark",
            "average",
            "price index",
            "regional price",
            "regional",
            "index",
        )
    )


def canonical_source_name(source_name: str | None) -> str | None:
    normalized = normalize_text(source_name)
    if normalized is None:
        return None
    aliases = {
        # Company/source aliases collapsed to one user-facing company label.
        "glg": "Great Lakes Grain",
        "g.l.g.": "Great Lakes Grain",
        "great lakes grain": "Great Lakes Grain",
        "agris": "Great Lakes Grain",
        "agris co-operative": "Great Lakes Grain",
        "agris cooperative": "Great Lakes Grain",
        "central ontario fs": "Great Lakes Grain",
        "lac": "London Agricultural Commodities",
        "london ag commodities": "London Agricultural Commodities",
        "london agricultural commodities": "London Agricultural Commodities",
        "hensall": "Hensall Co-operative",
        "hensall hdc": "Hensall Co-operative",
        "hdc": "Hensall Co-operative",
        "hensall co-op": "Hensall Co-operative",
        "hensall co-operative": "Hensall Co-operative",
        "hensall cooperative": "Hensall Co-operative",
        "snobelen": "Snobelen Farms",
        "snobelen farms": "Snobelen Farms",
        "port of prescott grain terminal": "Wilson Farms Grain",
        "port of prescott": "Wilson Farms Grain",
        "wilson farms grain": "Wilson Farms Grain",
        "wilson farm grain": "Wilson Farms Grain",
        "agricharts": "Agricharts",
        "andersons": "The Andersons",
        "the andersons": "The Andersons",
        "thompsons": "The Andersons",
        "thompsons ltd": "The Andersons",
        "thompsons limited": "The Andersons",
        "wanstead": "Wanstead",
        "eastern ontario cash bids": "Eastern Ontario Cash Bids",
        "eastern ontario daily file": "Eastern Ontario Cash Bids",
        "ontario cash bids": "Ontario Cash Bids",
        "ontario daily file": "Ontario Cash Bids",
    }
    return aliases.get(normalized.casefold(), normalized)


def canonical_commodity_name(commodity_name: str | None) -> str | None:
    normalized = normalize_text(commodity_name)
    if normalized is None:
        return None
    # Marathon Phase B (2026-11-20): resolution lives in
    # app.services.commodity_normalization — a conservative rule set
    # (crop-tag aware) plus optional commodity_aliases DB overrides.
    # Ambiguous labels (bare "Wheat", "Hard Red Wheat", "GLG Cash")
    # deliberately fall through with their raw label unchanged.
    from app.services.commodity_normalization import canonical_display_name

    return canonical_display_name(normalized) or normalized


def canonical_location_name(location_name: str | None) -> str | None:
    normalized = normalize_text(location_name)
    if normalized is None:
        return None
    value = re.sub(r"\s*/\s*", " / ", normalized).strip()
    # Drop trailing commodity suffixes when they are just labeling rows (e.g. "Blenheim Corn"),
    # but keep explicit crop-condition labels like "Wet Corn".
    if not re.search(r"\bwet\s+corn$", value, flags=re.IGNORECASE):
        value = re.sub(r"\s+(corn|soybeans?|wheat|barley|oats|milo)$", "", value, flags=re.IGNORECASE).strip()
    # Drop trailing ", <company>" artifacts from sheet labels (e.g. "Thamesford, GLG").
    value = re.sub(
        r",\s*(glg|g\.l\.g\.|agricharts|andersons|the andersons|hensall|snobelen|wanstead)$",
        "",
        value,
        flags=re.IGNORECASE,
    ).strip()
    # Normalize "Any <X> Branch" into "<X> Branch" so filter facets do not duplicate.
    value = re.sub(r"^any\s+(.+?)\s+branch$", r"\1 Branch", value, flags=re.IGNORECASE).strip()
    # Normalize duplicate separators/spaces again after substitutions.
    value = normalize_text(value)
    if value is None:
        return None
    override = LOCATION_CANONICAL_OVERRIDES.get(value.casefold())
    return override or value


def source_scope(source_name: str | None) -> tuple[str, str | None]:
    canonical = canonical_source_name(source_name)
    if canonical is None:
        return "company", None
    lowered = canonical.casefold()
    region_name = REGION_SOURCE_LABELS.get(lowered)
    if region_name:
        return "region", region_name
    return "company", canonical


def region_source_names(region_name: str | None) -> tuple[str, ...]:
    normalized = normalize_text(region_name)
    if normalized is None:
        return ()
    return REGION_CANONICAL_SOURCE_LABELS.get(normalized.casefold(), ())
