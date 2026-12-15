import json
import uuid
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.models import (
    AuditLog,
    EventRuleVersion,
    EventSuppression,
    Merchant,
    PaymentEvent,
    RiskEvent,
)
from app.schemas.consent import ConsentType
from app.schemas.events import EventDecision, EventSimulationCreate
from app.services.consent_service import ConsentRequiredError, assert_active_consent
from app.services.events.rules import EventRuleConfiguration, RuleDecision, evaluate_rules

REQUIRED_EVENT_CONSENTS = (
    ConsentType.PAYMENT_EVENT_PROCESSING,
    ConsentType.RESTOCKING_DETECTION,
)


class EventConsentRequiredError(Exception):
    def __init__(self, missing_consents: list[str], event_id: uuid.UUID):
        self.missing_consents = missing_consents
        self.event_id = event_id
        super().__init__("Active payment processing and restocking detection consent is required")


class IdempotencyConflictError(Exception):
    pass


class EventRuleConfigurationError(Exception):
    pass


def _write_audit(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    action: str,
    entity_id: uuid.UUID,
    details: dict[str, Any],
) -> None:
    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor_auth_user_id=user.id,
            action=action,
            entity_type="payment_event",
            entity_id=entity_id,
            details=details,
        )
    )


def _missing_consents(db: Session, merchant: Merchant) -> list[str]:
    missing = []
    for consent_type in REQUIRED_EVENT_CONSENTS:
        try:
            assert_active_consent(db, merchant, consent_type)
        except ConsentRequiredError:
            missing.append(consent_type.value)
    return missing


def _require_consents(
    db: Session, user: AuthenticatedUser, merchant: Merchant, event_id: uuid.UUID
) -> None:
    missing = _missing_consents(db, merchant)
    if not missing:
        return
    _write_audit(
        db,
        user,
        merchant,
        "event.processing_blocked",
        event_id,
        {"decision": EventDecision.CONSENT_REQUIRED.value, "missing_consents": missing},
    )
    db.commit()
    raise EventConsentRequiredError(missing, event_id)


def _fingerprint(payload: EventSimulationCreate) -> str:
    reference = (payload.merchant_reference or "").strip().casefold()
    fingerprint_fields: dict[str, str | None] = {
        "event_type": payload.event_type.value,
        "amount": format(payload.amount, ".2f"),
        "currency": payload.currency,
        "category": payload.category.value if payload.category else None,
        "merchant_reference": reference,
    }
    # A reference is treated as the supplier's synthetic invoice/reference ID. Without one,
    # include timestamp to avoid collapsing two indistinguishable payments into one event.
    if not reference:
        fingerprint_fields["event_time"] = payload.event_time.isoformat()
    canonical = json.dumps(fingerprint_fields, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


def _matches_payload(event: PaymentEvent, payload: EventSimulationCreate, fingerprint: str) -> bool:
    stored_event_time = event.event_time
    if stored_event_time.tzinfo is None or stored_event_time.utcoffset() is None:
        stored_event_time = stored_event_time.replace(tzinfo=UTC)
    else:
        stored_event_time = stored_event_time.astimezone(UTC)
    return (
        event.event_fingerprint == fingerprint
        and event.description == payload.description
        and stored_event_time == payload.event_time
    )


def create_simulated_event(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    payload: EventSimulationCreate,
    idempotency_key: str,
) -> tuple[PaymentEvent, bool]:
    event_id = uuid.uuid4()
    _require_consents(db, user, merchant, event_id)
    fingerprint = _fingerprint(payload)
    existing = db.scalar(
        select(PaymentEvent).where(
            PaymentEvent.merchant_id == merchant.id,
            PaymentEvent.idempotency_key == idempotency_key,
        )
    )
    if existing:
        if not _matches_payload(existing, payload, fingerprint):
            raise IdempotencyConflictError
        db.rollback()
        return existing, False

    event = PaymentEvent(
        id=event_id,
        merchant_id=merchant.id,
        event_type=payload.event_type.value,
        amount=payload.amount,
        currency=payload.currency,
        category=payload.category.value if payload.category else None,
        merchant_reference=payload.merchant_reference,
        event_time=payload.event_time,
        source="SIMULATOR",
        description=payload.description,
        idempotency_key=idempotency_key,
        event_fingerprint=fingerprint,
    )
    db.add(event)
    db.flush()
    _write_audit(
        db,
        user,
        merchant,
        "event.simulated",
        event.id,
        {"event_type": event.event_type, "amount": str(event.amount), "currency": event.currency},
    )
    db.commit()
    db.refresh(event)
    return event, True


def _active_rules(db: Session) -> tuple[EventRuleVersion, EventRuleConfiguration]:
    record = db.scalar(
        select(EventRuleVersion)
        .where(EventRuleVersion.active.is_(True))
        .order_by(EventRuleVersion.created_at.desc())
    )
    if record is None:
        raise EventRuleConfigurationError("No active event rule version is configured")
    try:
        configuration = EventRuleConfiguration.model_validate(record.configuration)
    except Exception as exc:
        raise EventRuleConfigurationError("The active event rule configuration is invalid") from exc
    return record, configuration


def _get_duplicate(db: Session, event: PaymentEvent) -> bool:
    prior = db.scalar(
        select(RiskEvent.id)
        .join(PaymentEvent, RiskEvent.payment_event_id == PaymentEvent.id)
        .where(
            PaymentEvent.merchant_id == event.merchant_id,
            PaymentEvent.event_fingerprint == event.event_fingerprint,
            PaymentEvent.id != event.id,
        )
        .limit(1)
    )
    return prior is not None


def _frequency_state(
    db: Session, merchant_id: uuid.UUID, configuration: EventRuleConfiguration, now: datetime
) -> tuple[int, datetime | None]:
    window_start = now - timedelta(seconds=configuration.rolling_window_seconds)
    count = (
        db.scalar(
            select(func.count(RiskEvent.id)).where(
                RiskEvent.merchant_id == merchant_id,
                RiskEvent.decision == EventDecision.POTENTIAL_RESTOCKING.value,
                RiskEvent.evaluated_at >= window_start,
                RiskEvent.evaluated_at <= now,
            )
        )
        or 0
    )
    latest = db.scalar(
        select(func.max(RiskEvent.evaluated_at)).where(
            RiskEvent.merchant_id == merchant_id,
            RiskEvent.decision == EventDecision.POTENTIAL_RESTOCKING.value,
            RiskEvent.evaluated_at >= window_start,
            RiskEvent.evaluated_at <= now,
        )
    )
    if latest is not None and (latest.tzinfo is None or latest.utcoffset() is None):
        latest = latest.replace(tzinfo=UTC)
    elif latest is not None:
        latest = latest.astimezone(UTC)
    return int(count), latest


def _record_decision(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    event: PaymentEvent,
    rule_record: EventRuleVersion,
    decision: RuleDecision,
    evaluated_at: datetime,
) -> RiskEvent:
    risk_event = RiskEvent(
        merchant_id=merchant.id,
        payment_event_id=event.id,
        decision=decision.decision.value,
        eligible=decision.eligible,
        reason_codes=decision.reason_codes,
        suppression_reason=decision.suppression_reason,
        rule_version=rule_record.rule_version,
        rule_configuration=rule_record.configuration,
        evaluated_at=evaluated_at,
    )
    db.add(risk_event)
    db.flush()
    if decision.decision == EventDecision.SUPPRESSED:
        db.add(
            EventSuppression(
                merchant_id=merchant.id,
                payment_event_id=event.id,
                reason_code=decision.reason_codes[0],
                rule_version=rule_record.rule_version,
            )
        )
    details = {
        "decision": decision.decision.value,
        "eligible": decision.eligible,
        "reason_codes": decision.reason_codes,
        "rule_version": rule_record.rule_version,
    }
    _write_audit(db, user, merchant, "event.evaluated", event.id, details)
    if decision.decision == EventDecision.SUPPRESSED:
        _write_audit(db, user, merchant, "event.suppressed", event.id, details)
    return risk_event


def evaluate_payment_event(
    db: Session, user: AuthenticatedUser, merchant: Merchant, event: PaymentEvent
) -> tuple[RiskEvent, bool]:
    _require_consents(db, user, merchant, event.id)
    rule_record, configuration = _active_rules(db)
    previous = db.scalar(
        select(RiskEvent).where(
            RiskEvent.payment_event_id == event.id,
            RiskEvent.rule_version == rule_record.rule_version,
        )
    )
    if previous:
        db.rollback()
        return previous, False

    now = datetime.now(UTC)
    duplicate = _get_duplicate(db, event)
    previously_surfaced = (
        db.scalar(
            select(RiskEvent.id).where(
                RiskEvent.payment_event_id == event.id,
                RiskEvent.decision == EventDecision.POTENTIAL_RESTOCKING.value,
            )
        )
        is not None
    )
    count, latest = _frequency_state(db, merchant.id, configuration, now)
    decision = evaluate_rules(
        event,
        configuration,
        duplicate=duplicate,
        previously_surfaced=previously_surfaced,
        recent_opportunity_count=count,
        latest_opportunity_at=latest,
        evaluated_at=now,
    )
    try:
        risk_event = _record_decision(db, user, merchant, event, rule_record, decision, now)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(RiskEvent).where(
                RiskEvent.payment_event_id == event.id,
                RiskEvent.rule_version == rule_record.rule_version,
            )
        )
        if existing is None:
            raise
        return existing, False
    db.refresh(risk_event)
    return risk_event, True


def get_latest_risk_event(db: Session, event_id: uuid.UUID) -> RiskEvent | None:
    return db.scalar(
        select(RiskEvent)
        .where(RiskEvent.payment_event_id == event_id)
        .order_by(RiskEvent.evaluated_at.desc(), RiskEvent.created_at.desc())
        .limit(1)
    )
