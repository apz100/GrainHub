"""Pending-location audit: why each location has no coordinates.

Adam, 2026-12-22: 468 pending locations excluded from radius search
"without permission" — and he did not believe coordinates could not
be found. Both things are partly true, and this module proves which
is which, row by row, instead of asserting a single number:

- ``aggregate_not_a_place`` — "Kent FOB", "London Avg", "HC
  Locations": regional averages/aggregates. There is no facility to
  place; excluding them from radius search is correct and permanent.
- ``farm_or_branch_name_no_town`` — "Bacres", "MacEwen Farms",
  "Munro": a farm/branch name with no town in the board name.
  Coordinates exist in the real world but cannot be proven from the
  name; needs a company location page naming the town/address.
- ``ambiguous_registry_match`` — proven facilities exist in that
  town but the board row does not name which company (e.g. plain
  "Hamilton" = three terminals). Never guessed.
- ``town_with_state_ready`` — "David City, NE": town and state are
  in the name. This should resolve on the next backfill run; if it
  is still pending, the backfill queue starved it.
- ``town_candidate_no_region_hint`` — a plausible town name with no
  state/province/country hint; geocoding is allowed only when
  Nominatim hits agree (see NominatimGeocoder._pick_unambiguous).
- ``failed_geocode`` — tried, no unambiguous hit. Retry only with
  a better hint (state/province from the source) or a proven address.
- ``registry_match_ready`` / ``town_centre_upgrade_ready`` — a proven
  exact facility already matches; the backfill just has not run.
- ``exact_done`` — already exact; listed so totals reconcile.

Classification is pure (no DB, no network) so it is unit-testable and
the audit job can run read-only against production.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from app.services.facility_addresses import FACILITY_ADDRESSES, match_facility_candidates
from app.services.location_geocoding import (
    UNRESOLVABLE,
    board_province_hint,
    is_aggregate_name,
    company_state_hint,
    parse_town_state,
    resolve_override,
)

_AGGREGATE_RE = re.compile(
    r"\b(fob|avg|average|locations|county|cty|region|regional|all|"
    r"northern|southern|eastern|western)\b",
    re.IGNORECASE,
)
_FARM_NAME_RE = re.compile(
    r"\b(farms?|acres|ranch|homestead|enterprises?)\b", re.IGNORECASE
)

NEXT_ACTIONS = {
    "aggregate_not_a_place": "Permanent exclusion — not a facility. Keep out of radius search.",
    "farm_or_branch_name_no_town": "Find the company's location page naming town/street address; add proven registry entry.",
    "ambiguous_registry_match": "Board row must name the company, or add a proven board alias. Never guess.",
    "town_with_state_ready": "Backfill should resolve next run (town+state in name). Investigate queue starvation if it persists.",
    "town_candidate_no_region_hint": "Geocode only if Nominatim hits agree; otherwise get state/province from the source board.",
    "failed_geocode": "Retry with state/province hint or proven street address; do not force a match.",
    "registry_match_ready": "Run backfill --apply; proven exact facility already in registry.",
    "town_centre_upgrade_ready": "Run backfill --apply; upgrades town-centre to exact facility.",
    "exact_done": "None.",
    "town_centre_no_exact_yet": "Add proven facility address for this company/town to the registry.",
}


@dataclass(frozen=True)
class LocationAudit:
    name: str
    company_name: str | None
    precision: str
    geocode_status: str
    reason: str
    detail: str

    @property
    def next_action(self) -> str:
        return NEXT_ACTIONS.get(self.reason, "")


def classify_location(
    name: str | None,
    *,
    company_name: str | None = None,
    region: str | None = None,
    town: str | None = None,
    coordinate_precision: str | None = None,
    geocode_status: str | None = None,
    has_coordinates: bool = False,
) -> LocationAudit:
    precision = coordinate_precision or "pending"
    status = geocode_status or "pending"
    label = (name or "").strip()
    candidates = match_facility_candidates(
        label, company_name=company_name, town=town, region=region)
    if not candidates and not company_name:
        # Board row names only a town with several proven terminals
        # (plain "Hamilton"): ambiguous, never guessed.
        city_matches = [f for f in FACILITY_ADDRESSES
                        if f.city.casefold() == label.casefold()]
        if len(city_matches) > 1:
            candidates = city_matches

    def make(reason: str, detail: str) -> LocationAudit:
        return LocationAudit(label, company_name, precision, status, reason, detail)

    if precision == "exact" and has_coordinates:
        return make("exact_done", "Proven facility coordinates stored.")
    if len(candidates) == 1:
        f = candidates[0]
        reason = ("town_centre_upgrade_ready" if has_coordinates
                  else "registry_match_ready")
        return make(reason, f"Proven: {f.company}, {f.street_address}, {f.city}, {f.state_province}.")
    if is_aggregate_name(label, company_name):
        return make("aggregate_not_a_place",
                    "Regional aggregate/average name — no single facility exists to place.")
    if len(candidates) > 1:
        names = "; ".join(f"{f.company} ({f.street_address})" for f in candidates)
        return make("ambiguous_registry_match",
                    f"{len(candidates)} proven facilities match: {names}.")
    if precision == "town_centre" and has_coordinates:
        return make("town_centre_no_exact_yet",
                    "Town-centre coordinates stored; no proven facility address yet.")
    if resolve_override(label) is not None:
        return make("town_with_state_ready",
                    "Proven town override exists; backfill has not applied it.")
    if _AGGREGATE_RE.search(label):
        return make("aggregate_not_a_place",
                    "Regional aggregate/average name — no single facility exists to place.")
    town_name, state = parse_town_state(label)
    state = (state or company_state_hint(company_name, town_name)
             or board_province_hint(label))
    if status == "failed" and not state:
        return make("failed_geocode",
                    f"Geocode attempted for {town_name or label!r}; no unambiguous hit.")
    if town_name and state:
        return make("town_with_state_ready",
                    f"Town {town_name}, {state} (state in board name or "
                    "proven single-state company hint).")
    if _FARM_NAME_RE.search(label):
        return make("farm_or_branch_name_no_town",
                    "Farm/branch name; board name contains no town.")
    if town_name and len(town_name.split()) <= 2 and not region:
        # "Bacres", "Munro", "Beach": could be a farm/branch name or
        # an unhinted town — the stored data cannot prove which, and
        # geocoding it anyway is how facilities land in wrong towns.
        return make("farm_or_branch_name_no_town",
                    f"{label!r} has no town/state/region proof stored; "
                    "cannot prove whether it is a farm/branch name or a town.")
    if town_name:
        return make("town_candidate_no_region_hint",
                    f"Plausible town {town_name!r} but no state/province/country hint stored.")
    return make("farm_or_branch_name_no_town",
                "Board name contains no provable town.")


def audit_locations(rows, *, examples_per_reason: int = 10) -> dict:
    """Summarize an iterable of location dicts/objects.

    Each row needs name/company_name/region/town/coordinate_precision/
    geocode_status/latitude (dict keys or attributes). Returns totals
    that reconcile to the row count, per-reason counts, and examples
    so a human can spot-check the classification instead of trusting it.
    """
    audits: list[LocationAudit] = []
    for row in rows:
        get = (lambda k: row.get(k)) if isinstance(row, dict) else (
            lambda k: getattr(row, k, None))
        audits.append(classify_location(
            get("name"),
            company_name=get("company_name"),
            region=get("region"),
            town=get("town"),
            coordinate_precision=get("coordinate_precision"),
            geocode_status=get("geocode_status"),
            has_coordinates=get("latitude") is not None,
        ))
    by_reason = Counter(a.reason for a in audits)
    by_precision = Counter(a.precision for a in audits)
    examples: dict[str, list[dict]] = {}
    for a in audits:
        bucket = examples.setdefault(a.reason, [])
        if len(bucket) < examples_per_reason:
            bucket.append({
                "name": a.name, "company_name": a.company_name,
                "precision": a.precision, "geocode_status": a.geocode_status,
                "detail": a.detail, "next_action": a.next_action,
            })
    return {
        "total_locations": len(audits),
        "by_precision": dict(sorted(by_precision.items())),
        "by_reason": dict(sorted(by_reason.items(), key=lambda kv: -kv[1])),
        "examples": examples,
    }
