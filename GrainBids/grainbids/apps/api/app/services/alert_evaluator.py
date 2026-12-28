from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
import logging
import uuid

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models.alert import Alert
from app.models.alert_rule import AlertRule
from app.models.company import Company
from app.models.location import Location
from app.models.user import User
from app.models.normalized_price import NormalizedPrice
from app.models.price_snapshot import PriceSnapshot
from app.models.saved_search import SavedSearch
from app.models.source import Source
from app.services.basis_alerts import (
    BasisAlertCrossing,
    BasisAlertEvaluation,
    evaluate_rule_basis_threshold,
)


logger = logging.getLogger(__name__)

OPEN_ALERT_STATUSES = ("new", "open", "pending")
# Only real standing bids may email as a Company - Town bid; regional
# averages and completed trades never do.
EMAILABLE_PRICE_KINDS = ("cash_bid", "posted_cash")


@dataclass
class AlertEvaluationResult:
    source_id: uuid.UUID | None
    snapshot_id: uuid.UUID
    evaluated_rules: int
    evaluated_rows: int
    created_alerts: int
    deduped_alerts: int
    emails_sent: int = 0
    emails_skipped: int = 0
    emails_deduped: int = 0


def evaluate_alert_rules_for_snapshot(
    db: Session,
    *,
    snapshot_id: uuid.UUID,
    email_transport=None,
) -> AlertEvaluationResult:
    snapshot_row = db.execute(
        select(PriceSnapshot, Source)
        .join(Source, Source.id == PriceSnapshot.source_id)
        .where(PriceSnapshot.id == snapshot_id)
    ).first()

    if snapshot_row is None:
        raise ValueError("snapshot not found")

    snapshot, source = snapshot_row
    rules = db.execute(
        select(AlertRule)
        .where(
            AlertRule.org_id == source.org_id,
            AlertRule.is_active.is_(True),
        )
        .order_by(AlertRule.created_at.asc())
    ).scalars().all()

    rows = db.execute(
        select(NormalizedPrice).where(NormalizedPrice.snapshot_id == snapshot.id)
    ).scalars().all()
    saved_search_map = _load_saved_search_map(db, rules)

    created_alerts = 0
    deduped_alerts = 0
    evaluated_rows = 0
    email_triggers: list[tuple[AlertRule, NormalizedPrice, Alert]] = []

    for rule in rules:
        if rule.commodity_id and rule.commodity_id != snapshot.commodity_id:
            continue

        threshold = _to_decimal(rule.threshold_value)
        if threshold is None:
            continue

        for row in rows:
            if not _location_matches(rule.location, row.location):
                continue
            if not _saved_search_matches(saved_search_map.get(rule.saved_search_id), row):
                continue
            if not _month_scope_matches(rule.delivery_months_json, row):
                continue

            metric_value = _extract_metric_value(rule.rule_type, row)
            if metric_value is None:
                continue

            evaluated_rows += 1
            if not _compare(metric_value, threshold, rule.comparison_operator):
                continue

            message = _build_alert_message(
                rule=rule,
                row=row,
                metric_value=metric_value,
                threshold=threshold,
            )

            created = _maybe_create_alert(db, rule=rule, message=message)
            if created is not None:
                created_alerts += 1
                if _is_emailable(rule, row):
                    email_triggers.append((rule, row, created))
            else:
                deduped_alerts += 1

        # Optional basis-threshold path (Cycle 7): a rule that carries
        # a basis_threshold also fires when a scoped row's basis
        # crosses it. Rules without a basis threshold never enter this
        # path, so price-only rules behave exactly as before.
        basis_evaluation = _evaluate_rule_basis_threshold(
            rule, rows, saved_search_map.get(rule.saved_search_id)
        )
        if basis_evaluation is not None:
            evaluated_rows += basis_evaluation.evaluated
            for crossing in basis_evaluation.crossings:
                message = _build_basis_threshold_message(rule=rule, crossing=crossing)
                if _maybe_create_alert(db, rule=rule, message=message) is not None:
                    created_alerts += 1
                else:
                    deduped_alerts += 1

    if created_alerts > 0:
        db.commit()

    # Target-alert email (2026-12-23 part 2). Fail-closed inside
    # dispatch: no Resend account/key/sender yet means every trigger
    # logs "skipped" and nothing sends. Email must never fail
    # ingestion, so any unexpected error is logged and swallowed.
    emails_sent = emails_skipped = emails_deduped = 0
    if email_triggers:
        try:
            emails_sent, emails_skipped, emails_deduped = _dispatch_emails(
                db, snapshot=snapshot, triggers=email_triggers,
                transport=email_transport,
            )
        except Exception:
            logger.exception("alert email dispatch failed; alerts already saved")

    return AlertEvaluationResult(
        source_id=source.id,
        snapshot_id=snapshot.id,
        evaluated_rules=len(rules),
        evaluated_rows=evaluated_rows,
        created_alerts=created_alerts,
        deduped_alerts=deduped_alerts,
        emails_sent=emails_sent,
        emails_skipped=emails_skipped,
        emails_deduped=emails_deduped,
    )


def _maybe_create_alert(db: Session, *, rule: AlertRule, message: str) -> Alert | None:
    """Create the alert unless an identical open one already exists.

    Returns the new Alert, or None when deduped. Shared by the price
    path and the basis-threshold path so both dedup the same way.
    """
    existing = db.execute(
        select(Alert.id).where(
            and_(
                Alert.alert_rule_id == rule.id,
                Alert.message == message,
                Alert.status.in_(OPEN_ALERT_STATUSES),
            )
        )
    ).first()
    if existing:
        return None
    alert = Alert(alert_rule_id=rule.id, message=message, status="new")
    db.add(alert)
    return alert


def _normalized_price_to_tracker_row(row: NormalizedPrice) -> dict[str, object]:
    """Shape a snapshot row like a basis-tracker ranked row."""
    return {
        "location": row.location,
        "commodity_name": row.commodity_name,
        "basis": row.basis,
        "futures_month": row.futures_month,
        "delivery_label": row.delivery_label,
        "source_status": None,
    }


def _evaluate_rule_basis_threshold(
    rule: AlertRule,
    rows: list[NormalizedPrice],
    saved_search: SavedSearch | None,
) -> BasisAlertEvaluation | None:
    """Run a rule's optional basis threshold over this snapshot's rows.

    Returns ``None`` when the rule has no basis threshold (the common
    case — price-only rules never enter the basis path) or when the
    threshold/operator is invalid: a bad rule must not fail the
    ingestion run, it is skipped and the rule's price path still runs.
    The same location / saved-search / delivery-month scoping as the
    price path applies.
    """
    scoped = [
        row
        for row in rows
        if _location_matches(rule.location, row.location)
        and _saved_search_matches(saved_search, row)
        and _month_scope_matches(rule.delivery_months_json, row)
    ]
    try:
        return evaluate_rule_basis_threshold(
            rule, [_normalized_price_to_tracker_row(row) for row in scoped]
        )
    except ValueError:
        return None


def _build_basis_threshold_message(
    *,
    rule: AlertRule,
    crossing: BasisAlertCrossing,
) -> str:
    location = crossing.location
    commodity = crossing.commodity_name or "n/a"
    delivery = crossing.delivery_label or "n/a"
    return (
        f"Rule {rule.id} triggered: basis {crossing.operator} {crossing.threshold} "
        f"(actual={crossing.basis}) at {location} / {commodity} / {delivery}"
    )


def _extract_metric_value(rule_type: str, row: NormalizedPrice) -> Decimal | None:
    key = rule_type.strip().lower()
    field_map = {
        "basis": row.basis,
        "basis_change": row.basis_change,
        "cash_price_bu": row.cash_price_bu,
        "cash_price_mt": row.cash_price_mt,
        "cash_price_bu_change": row.cash_price_bu_change,
        "cash_price_mt_change": row.cash_price_mt_change,
    }
    return _to_decimal(field_map.get(key))


def _location_matches(rule_location: str | None, row_location: str | None) -> bool:
    if not rule_location:
        return True
    if not row_location:
        return False
    return rule_location.strip().lower() in row_location.strip().lower()


def _to_decimal(value: Decimal | float | int | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    parsed = Decimal(str(value))
    return parsed if parsed.is_finite() else None


def _compare(value: Decimal, threshold: Decimal, operator: str) -> bool:
    normalized = operator.strip()
    if normalized == ">":
        return value > threshold
    if normalized == "<":
        return value < threshold
    if normalized == ">=":
        return value >= threshold
    if normalized == "<=":
        return value <= threshold
    if normalized == "=":
        return value == threshold
    return False


def _build_alert_message(
    *,
    rule: AlertRule,
    row: NormalizedPrice,
    metric_value: Decimal,
    threshold: Decimal,
) -> str:
    location = row.location
    commodity = row.commodity_name
    delivery = row.delivery_label or "n/a"
    return (
        f"Rule {rule.id} triggered: {rule.rule_type} {rule.comparison_operator} {threshold} "
        f"(actual={metric_value}) at {location} / {commodity} / {delivery}"
    )


def _load_saved_search_map(db: Session, rules: list[AlertRule]) -> dict[uuid.UUID, SavedSearch]:
    ids = [rule.saved_search_id for rule in rules if rule.saved_search_id is not None]
    if not ids:
        return {}
    rows = db.execute(select(SavedSearch).where(SavedSearch.id.in_(ids), SavedSearch.is_active.is_(True))).scalars().all()
    return {row.id: row for row in rows}


def _saved_search_matches(saved_search: SavedSearch | None, row: NormalizedPrice) -> bool:
    if saved_search is None:
        return True
    filters = saved_search.filters_json or {}
    location_filter = str(filters.get("location", "") or "").strip().lower()
    commodity_filter = str(filters.get("commodity_name", "") or "").strip().lower()
    source_filter = str(filters.get("source_name", "") or "").strip().lower()
    region_filter = str(filters.get("region", "") or "").strip().lower()
    location_id_filter = str(filters.get("location_id", "") or "").strip()
    company_id_filter = str(filters.get("company_id", "") or "").strip()

    if location_filter and not _contains_casefold(row.location, location_filter):
        return False
    if commodity_filter and not _contains_casefold(row.commodity_name, commodity_filter):
        return False
    if source_filter and not _contains_casefold(row.source_name, source_filter):
        return False
    if region_filter and not _contains_casefold(row.source_name, region_filter):
        return False
    if location_id_filter and (row.location_id is None or str(row.location_id) != location_id_filter):
        return False
    if company_id_filter and (row.company_id is None or str(row.company_id) != company_id_filter):
        return False
    return True


def _month_scope_matches(month_scope: list[str] | None, row: NormalizedPrice) -> bool:
    values = [token.strip().lower() for token in (month_scope or []) if token and token.strip()]
    if not values:
        return True
    row_tokens = " ".join(
        [
            (row.delivery_label or "").lower(),
            (row.delivery_end or "").lower(),
            (row.delivery_start or "").lower(),
            (row.futures_month or "").lower(),
        ]
    )
    if not row_tokens.strip():
        return False
    return any(token in row_tokens for token in values)


def _contains_casefold(value: str | None, needle: str) -> bool:
    if not value:
        return False
    return needle in value.strip().lower()


def _is_emailable(rule: AlertRule, row: NormalizedPrice) -> bool:
    """Only a cash $/bu target hit on a real standing bid with a known
    currency emails. Basis/other metrics, regional averages, trades,
    and currency-less rows create the in-app alert only -- an email
    must never guess a currency or present a non-bid as a bid."""
    return (
        rule.rule_type.strip().lower() == "cash_price_bu"
        and (row.price_kind or "cash_bid") in EMAILABLE_PRICE_KINDS
        and (row.currency or "").strip().upper() in ("CAD", "USD")
        and _to_decimal(row.cash_price_bu) is not None
    )


def _dispatch_emails(db, *, snapshot, triggers, transport=None) -> tuple[int, int, int]:
    """Compose/send via alert_email.dispatch_alert_email per trigger.

    Recipients are the org's active users. Company - Town comes from
    the companies/locations rows when linked, else the row's own
    source/location labels. NOTE: alert_rules has no currency column,
    so the target is labelled in the bid's own currency (the same
    comparison the evaluator already makes); CAD/USD are never
    converted or blended in the email.
    """
    from app.services.alert_email import CompanyBid, TargetAlert, dispatch_alert_email

    org_ids = {rule.org_id for rule, _row, _alert in triggers}
    recipients_by_org: dict[uuid.UUID, list[str]] = {}
    for org_id in org_ids:
        recipients_by_org[org_id] = [
            email
            for email in db.execute(
                select(User.email).where(
                    User.org_id == org_id, User.is_active.is_(True)
                )
            ).scalars().all()
            if email
        ]

    company_ids = {row.company_id for _r, row, _a in triggers if row.company_id}
    companies = {}
    if company_ids:
        companies = {
            c.id: c.name
            for c in db.execute(
                select(Company).where(Company.id.in_(company_ids))
            ).scalars().all()
        }
    location_ids = {row.location_id for _r, row, _a in triggers if row.location_id}
    towns = {}
    if location_ids:
        towns = {
            loc.id: (loc.town or loc.city or loc.name)
            for loc in db.execute(
                select(Location).where(Location.id.in_(location_ids))
            ).scalars().all()
        }

    captured = snapshot.captured_at
    capture_date = (
        captured.date()
        if isinstance(captured, datetime)
        else captured if isinstance(captured, date)
        else datetime.now(timezone.utc).date()
    )

    sent = skipped = deduped = 0
    for rule, row, alert in triggers:
        channels = [c for c in (rule.notification_channels_json or []) if c in ("in_app", "email")]
        if channels and "email" not in channels:
            skipped += 1  # in-app only rule: no email by user choice
            continue
        currency = (row.currency or "").strip().upper()
        target = TargetAlert(
            rule_id=rule.id,
            org_id=rule.org_id,
            commodity=row.commodity_name,
            target_cash_bu=_to_decimal(rule.threshold_value) or Decimal("0"),
            currency=currency,
            operator=rule.comparison_operator or ">=",
        )
        bid = CompanyBid(
            company=companies.get(row.company_id) or row.source_name or "Buyer",
            town=towns.get(row.location_id) or row.location,
            commodity=row.commodity_name,
            cash_bu=_to_decimal(row.cash_price_bu) or Decimal("0"),
            basis_bu=_to_decimal(row.basis),
            currency=currency,
            capture_date=capture_date,
            delivery_month=row.delivery_label or row.futures_month or "not shown",
        )
        for result in dispatch_alert_email(
            db,
            alert=target,
            bid=bid,
            recipients=recipients_by_org.get(rule.org_id, []),
            alert_id=alert.id,
            transport=transport,
        ):
            if result.status == "sent":
                sent += 1
            elif result.status == "deduped":
                deduped += 1
            else:
                skipped += 1
    return sent, skipped, deduped
