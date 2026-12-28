from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.request_context import RequestContext, require_admin
from app.services.entitlements import require_silo
from app.db.session import get_db
from app.models.alert import Alert
from app.models.alert_rule import AlertRule
from app.models.saved_search import SavedSearch


router = APIRouter(prefix="/api/alerts", tags=["alerts"])
OPEN_ALERT_STATUSES = {"new", "open", "pending"}
ALERT_CHANNELS = {"in_app", "email"}
DEFAULT_CHANNELS = ["in_app", "email"]


def rule_channels(rule: AlertRule) -> list[str]:
    """Channels for a rule; NULL/empty = both (pre-channel rules)."""
    raw = rule.notification_channels_json or []
    channels = [c for c in raw if c in ALERT_CHANNELS]
    return channels or list(DEFAULT_CHANNELS)


def _parse_channels(raw: str | None) -> list[str]:
    if raw is None:
        return list(DEFAULT_CHANNELS)
    channels = [c.strip().lower() for c in raw.split(",") if c.strip()]
    if not channels or any(c not in ALERT_CHANNELS for c in channels):
        raise HTTPException(status_code=400, detail="channels must be in_app and/or email")
    return sorted(set(channels), key=DEFAULT_CHANNELS.index)
ALERT_STATUSES = OPEN_ALERT_STATUSES | {"acknowledged", "resolved"}


@router.get("/module")
def module_info():
    return {
        "module": "alerts",
        "primary_routes": ["/api/alerts/rules", "/api/alerts/recent"],
    }


@router.get("/rules")
def list_alert_rules(
    context: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    rules = db.execute(
        select(AlertRule).where(AlertRule.org_id == context.org_id).order_by(desc(AlertRule.created_at))
    ).scalars().all()
    rows = []
    for rule in rules:
        last_trigger = db.execute(
            select(func.max(Alert.triggered_at)).where(Alert.alert_rule_id == rule.id)
        ).scalar_one_or_none()
        open_count = db.execute(
            select(func.count(Alert.id)).where(Alert.alert_rule_id == rule.id, Alert.status.in_(OPEN_ALERT_STATUSES))
        ).scalar_one()
        rows.append(
            {
                "id": str(rule.id),
                "rule_type": rule.rule_type,
                "threshold_value": float(rule.threshold_value),
                "comparison_operator": rule.comparison_operator,
                "basis_threshold": float(rule.basis_threshold)
                if rule.basis_threshold is not None
                else None,
                "basis_threshold_operator": rule.basis_threshold_operator,
                "location": rule.location,
                "saved_search_id": str(rule.saved_search_id) if rule.saved_search_id else None,
                "delivery_months": rule.delivery_months_json or [],
                "channels": rule_channels(rule),
                "is_active": rule.is_active,
                "last_triggered_at": last_trigger.isoformat() if last_trigger else None,
                "open_alert_count": int(open_count or 0),
            }
        )
    return {"rows": rows}


@router.get("/recent")
def list_recent_alerts(
    limit: int = Query(20, ge=1, le=200),
    open_only: bool = Query(False),
    context: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    query = (
        select(Alert, AlertRule)
        .join(AlertRule, AlertRule.id == Alert.alert_rule_id)
        .where(AlertRule.org_id == context.org_id)
    )
    if open_only:
        query = query.where(Alert.status.in_(OPEN_ALERT_STATUSES))
    rows = db.execute(query.order_by(desc(Alert.triggered_at)).limit(limit)).all()
    # In-app inbox: rules with in_app off still record alerts (dedupe/
    # email log) but never surface here or in the unread badge.
    rows = [(a, r) for a, r in rows if "in_app" in rule_channels(r)]
    return {
        "rows": [
            {
                "id": str(alert.id),
                "alert_rule_id": str(alert.alert_rule_id),
                "triggered_at": alert.triggered_at.isoformat() if alert.triggered_at else None,
                "status": alert.status,
                "message": alert.message,
                "rule_type": rule.rule_type,
                "comparison_operator": rule.comparison_operator,
                "threshold_value": float(rule.threshold_value),
                "basis_threshold": float(rule.basis_threshold)
                if rule.basis_threshold is not None
                else None,
                "basis_threshold_operator": rule.basis_threshold_operator,
                "location": rule.location,
                "saved_search_id": str(rule.saved_search_id) if rule.saved_search_id else None,
                "delivery_months": rule.delivery_months_json or [],
                "channels": rule_channels(rule),
            }
            for alert, rule in rows
        ]
    }


@router.patch("/{alert_id}/status")
def update_alert_status(
    alert_id: uuid.UUID,
    status: str = Query(..., min_length=2, max_length=50),
    context: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    normalized_status = status.strip().lower()
    if normalized_status not in ALERT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")

    row = db.execute(
        select(Alert, AlertRule)
        .join(AlertRule, AlertRule.id == Alert.alert_rule_id)
        .where(Alert.id == alert_id, AlertRule.org_id == context.org_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="alert not found")

    alert, rule = row
    alert.status = normalized_status
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return {
        "id": str(alert.id),
        "alert_rule_id": str(alert.alert_rule_id),
        "triggered_at": alert.triggered_at.isoformat() if alert.triggered_at else None,
        "status": alert.status,
        "message": alert.message,
        "rule_type": rule.rule_type,
        "comparison_operator": rule.comparison_operator,
        "threshold_value": float(rule.threshold_value),
        "basis_threshold": float(rule.basis_threshold)
        if rule.basis_threshold is not None
        else None,
        "basis_threshold_operator": rule.basis_threshold_operator,
        "location": rule.location,
        "saved_search_id": str(rule.saved_search_id) if rule.saved_search_id else None,
        "delivery_months": rule.delivery_months_json or [],
        "channels": rule_channels(rule),
    }


@router.post("/{alert_id}/ack")
def acknowledge_alert(
    alert_id: uuid.UUID,
    context: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    return update_alert_status(
        alert_id=alert_id,
        status="acknowledged",
        context=context,
        db=db,
    )


@router.get("/unread-count")
def unread_alert_count(
    context: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Alert.id, AlertRule.notification_channels_json)
        .join(AlertRule, AlertRule.id == Alert.alert_rule_id)
        .where(AlertRule.org_id == context.org_id, Alert.status.in_(OPEN_ALERT_STATUSES))
    ).all()
    count = sum(
        1 for _id, channels in rows
        if "in_app" in ([c for c in (channels or []) if c in ALERT_CHANNELS] or DEFAULT_CHANNELS)
    )
    return {"unread": count}


@router.post("/ack-all")
def acknowledge_all_alerts(
    context: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Alert)
        .join(AlertRule, AlertRule.id == Alert.alert_rule_id)
        .where(AlertRule.org_id == context.org_id, Alert.status.in_(OPEN_ALERT_STATUSES))
    ).scalars().all()
    for alert in rows:
        alert.status = "acknowledged"
        db.add(alert)
    db.commit()
    return {"acknowledged": len(rows)}


@router.post("/rules")
def create_alert_rule(
    rule_type: str = Query(..., min_length=2, max_length=50),
    threshold_value: float = Query(...),
    comparison_operator: str = Query(">", pattern="^(>|<|>=|<=|=)$"),
    basis_threshold: float | None = Query(None, description="Optional second trigger: alert when basis crosses this value"),
    basis_threshold_operator: str | None = Query(None, pattern="^(>|<|>=|<=)$"),
    location: str | None = Query(None),
    commodity_id: uuid.UUID | None = Query(None),
    saved_search_id: uuid.UUID | None = Query(None),
    delivery_months: str | None = Query(None, description="Comma-separated month labels"),
    channels: str | None = Query(None, description="Comma-separated: in_app,email (default both)"),
    context: RequestContext = Depends(require_admin),
    _entitlements: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    saved_search: SavedSearch | None = None
    if saved_search_id is not None:
        saved_search = db.execute(
            select(SavedSearch).where(SavedSearch.id == saved_search_id, SavedSearch.org_id == context.org_id)
        ).scalar_one_or_none()
        if saved_search is None:
            raise HTTPException(status_code=404, detail="saved search not found")

    month_scope = _parse_delivery_months(delivery_months)
    row = AlertRule(
        org_id=context.org_id,
        commodity_id=commodity_id,
        saved_search_id=saved_search.id if saved_search else None,
        rule_type=rule_type.strip(),
        threshold_value=threshold_value,
        comparison_operator=comparison_operator,
        basis_threshold=basis_threshold,
        basis_threshold_operator=basis_threshold_operator,
        location=location.strip() if location else None,
        delivery_months_json=month_scope,
        notification_channels_json=_parse_channels(channels),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": str(row.id)}


@router.patch("/rules/{rule_id}")
def update_alert_rule(
    rule_id: uuid.UUID,
    threshold_value: float | None = Query(None),
    comparison_operator: str | None = Query(None, pattern="^(>|<|>=|<=|=)$"),
    basis_threshold: float | None = Query(None),
    basis_threshold_operator: str | None = Query(None, pattern="^(>|<|>=|<=)$"),
    is_active: bool | None = Query(None),
    location: str | None = Query(None),
    saved_search_id: uuid.UUID | None = Query(None),
    delivery_months: str | None = Query(None, description="Comma-separated month labels"),
    channels: str | None = Query(None, description="Comma-separated: in_app,email"),
    context: RequestContext = Depends(require_admin),
    _entitlements: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    row = db.execute(
        select(AlertRule).where(AlertRule.id == rule_id, AlertRule.org_id == context.org_id)
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="alert rule not found")
    if threshold_value is not None:
        row.threshold_value = threshold_value
    if comparison_operator is not None:
        row.comparison_operator = comparison_operator
    if basis_threshold is not None:
        row.basis_threshold = basis_threshold
    if basis_threshold_operator is not None:
        row.basis_threshold_operator = basis_threshold_operator
    if is_active is not None:
        row.is_active = is_active
    if location is not None:
        row.location = location.strip() or None
    if saved_search_id is not None:
        saved_search = db.execute(
            select(SavedSearch).where(SavedSearch.id == saved_search_id, SavedSearch.org_id == context.org_id)
        ).scalar_one_or_none()
        if saved_search is None:
            raise HTTPException(status_code=404, detail="saved search not found")
        row.saved_search_id = saved_search.id
    if delivery_months is not None:
        row.delivery_months_json = _parse_delivery_months(delivery_months)
    if channels is not None:
        row.notification_channels_json = _parse_channels(channels)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": str(row.id), "is_active": row.is_active}


@router.delete("/rules/{rule_id}")
def delete_alert_rule(
    rule_id: uuid.UUID,
    context: RequestContext = Depends(require_admin),
    _entitlements: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    row = db.execute(
        select(AlertRule).where(AlertRule.id == rule_id, AlertRule.org_id == context.org_id)
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="alert rule not found")
    db.delete(row)
    db.commit()
    return {"deleted": str(rule_id)}


def _parse_delivery_months(raw: str | None) -> list[str] | None:
    if raw is None:
        return None
    values = [chunk.strip() for chunk in raw.split(",")]
    normalized = [value for value in values if value]
    return normalized or None


@router.get("/unsubscribe")
def unsubscribe_alerts(token: str = Query(...), db: Session = Depends(get_db)):
    """No-login unsubscribe from a signed email link (2026-12-22).

    Token scope decides: one rule, or every alert rule for the org.
    Invalid/tampered tokens change nothing. Copy is draft for Adam's
    approval before alert email ever sends."""
    from app.services.alert_email import verify_unsubscribe_token

    payload = verify_unsubscribe_token(token)
    if payload is None:
        raise HTTPException(status_code=400, detail="invalid unsubscribe link")
    org_id = uuid.UUID(payload["org"])
    query = select(AlertRule).where(AlertRule.org_id == org_id)
    if payload.get("rule"):
        query = query.where(AlertRule.id == uuid.UUID(payload["rule"]))
    rules = db.execute(query).scalars().all()
    for rule in rules:
        rule.is_active = False
    db.commit()
    return {
        "unsubscribed": len(rules),
        "scope": "one alert" if payload.get("rule") else "all alerts",
    }
