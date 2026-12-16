import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.models import (
    AuditLog,
    Merchant,
    QuoteDecision,
    QuotePreview,
    SimulatedPolicy,
    SimulatedPolicyEvent,
    SimulationConfirmation,
)
from app.schemas.simulations import (
    DISCLAIMER_VERSION,
    SimulatedPolicyEventListRead,
    SimulatedPolicyEventRead,
    SimulatedPolicyHistoryRead,
    SimulatedPolicyRead,
    SimulatedPolicyStatus,
    SimulationCancelInput,
    SimulationCreateInput,
)
from app.services.eligibility.service import (
    InsuranceConsentRequiredError,
    InsuranceNotFoundError,
    require_event_consents,
    require_insurance_consents,
)
from app.services.simulations.insurer import (
    LocalMockInsurerAdapter,
    MockInsurerAdapter,
    SimulatedRequestInvalid,
)

_adapter: MockInsurerAdapter = LocalMockInsurerAdapter()
_LIFETIME = timedelta(days=30)
_ALLOWED_TRANSITIONS = {
    SimulatedPolicyStatus.SIMULATION_REQUESTED: {
        SimulatedPolicyStatus.SIMULATED_POLICY_CREATED,
        SimulatedPolicyStatus.SIMULATION_FAILED,
    },
    SimulatedPolicyStatus.SIMULATED_POLICY_CREATED: {
        SimulatedPolicyStatus.SIMULATED_POLICY_ACTIVE,
        SimulatedPolicyStatus.SIMULATION_FAILED,
    },
    SimulatedPolicyStatus.SIMULATED_POLICY_ACTIVE: {
        SimulatedPolicyStatus.SIMULATED_POLICY_EXPIRED,
        SimulatedPolicyStatus.SIMULATED_POLICY_CANCELLED,
    },
    SimulatedPolicyStatus.SIMULATED_POLICY_EXPIRED: set(),
    SimulatedPolicyStatus.SIMULATED_POLICY_CANCELLED: set(),
    SimulatedPolicyStatus.SIMULATION_FAILED: set(),
}


class SimulationConflictError(Exception):
    pass


class SimulationConsentRequiredError(Exception):
    def __init__(self, consent_types: list[str]):
        self.consent_types = consent_types
        super().__init__("Required consent is not active")


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _fingerprint(payload: SimulationCreateInput) -> str:
    content = {
        "quote_id": str(payload.quote_id),
        "explicit_confirmation": payload.explicit_confirmation,
        "disclaimer_version": payload.disclaimer_version,
    }
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def _audit(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    details: dict[str, Any],
) -> None:
    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor_auth_user_id=user.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details={**details, "simulation": True},
        )
    )


def _reject_request(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    quote_id: uuid.UUID,
    reason: str,
) -> None:
    _audit(db, user, merchant, "simulation.failed", "quote_preview", quote_id, {"reason": reason})
    db.commit()
    raise SimulationConflictError(reason)


def _transition(
    current: SimulatedPolicyStatus, target: SimulatedPolicyStatus
) -> SimulatedPolicyStatus:
    if target not in _ALLOWED_TRANSITIONS[current]:
        raise SimulationConflictError(f"Invalid simulated policy transition: {current} → {target}")
    return target


def _add_event(
    db: Session,
    policy: SimulatedPolicy,
    event_type: SimulatedPolicyStatus,
    details: dict[str, Any] | None = None,
) -> None:
    last_sequence = (
        db.scalar(
            select(func.max(SimulatedPolicyEvent.sequence_number)).where(
                SimulatedPolicyEvent.policy_id == policy.id
            )
        )
        or 0
    )
    db.add(
        SimulatedPolicyEvent(
            policy_id=policy.id,
            merchant_id=policy.merchant_id,
            event_type=event_type.value,
            sequence_number=last_sequence + 1,
            details=details or {},
            demo_only=True,
        )
    )
    db.flush()


def _change_status(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    policy: SimulatedPolicy,
    target: SimulatedPolicyStatus,
    *,
    details: dict[str, Any] | None = None,
) -> None:
    current = SimulatedPolicyStatus(policy.policy_status)
    policy.policy_status = _transition(current, target).value
    policy.updated_at = datetime.now(UTC)
    _add_event(db, policy, target, details)
    _audit(
        db,
        user,
        merchant,
        "simulation.policy_status_changed",
        "simulated_policy",
        policy.id,
        {"from_status": current.value, "to_status": target.value},
    )


def _append_event_reads(db: Session, policy: SimulatedPolicy) -> list[SimulatedPolicyEventRead]:
    events = db.scalars(
        select(SimulatedPolicyEvent)
        .where(SimulatedPolicyEvent.policy_id == policy.id)
        .order_by(SimulatedPolicyEvent.sequence_number)
    ).all()
    return [
        SimulatedPolicyEventRead(
            event_id=event.id,
            sequence_number=event.sequence_number,
            event_type=SimulatedPolicyStatus(event.event_type),
            details=event.details,
            demo_only=event.demo_only,
            created_at=event.created_at,
        )
        for event in events
    ]


def _policy_read(db: Session, policy: SimulatedPolicy) -> SimulatedPolicyRead:
    return SimulatedPolicyRead(
        policy_id=policy.id,
        quote_id=policy.quote_id,
        product_snapshot=policy.product_snapshot,
        quote_snapshot=policy.quote_snapshot,
        simulated_reference_number=policy.simulated_reference_number,
        policy_status=SimulatedPolicyStatus(
            _adapter.get_simulated_policy_status(status=policy.policy_status)
        ),
        disclaimer_version=policy.disclaimer_version,
        simulation=True,
        is_real_policy=False,
        coverage_is_active=False,
        confirmed_at=policy.confirmed_at,
        simulated_starts_at=policy.simulated_starts_at,
        simulated_expires_at=policy.simulated_expires_at,
        cancellation_reason=policy.cancellation_reason,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
        events=_append_event_reads(db, policy),
    )


def _policy_for_merchant(db: Session, merchant: Merchant, policy_id: uuid.UUID) -> SimulatedPolicy:
    policy = db.scalar(
        select(SimulatedPolicy).where(
            SimulatedPolicy.id == policy_id, SimulatedPolicy.merchant_id == merchant.id
        )
    )
    if policy is None:
        raise InsuranceNotFoundError("simulated_policy", policy_id)
    return policy


def _require_consents(db: Session, merchant: Merchant, *, read_event: bool = False) -> None:
    try:
        require_insurance_consents(db, merchant)
        if read_event:
            require_event_consents(db, merchant)
    except InsuranceConsentRequiredError as exc:
        raise SimulationConsentRequiredError(exc.consent_types) from exc


def _load_quote(
    db: Session, merchant: Merchant, quote_id: uuid.UUID
) -> tuple[QuotePreview, QuoteDecision]:
    quote = db.scalar(
        select(QuotePreview).where(
            QuotePreview.id == quote_id, QuotePreview.merchant_id == merchant.id
        )
    )
    if quote is None:
        raise InsuranceNotFoundError("quote_preview", quote_id)
    decision = db.scalar(
        select(QuoteDecision).where(
            QuoteDecision.id == quote.decision_id,
            QuoteDecision.merchant_id == merchant.id,
        )
    )
    if decision is None:
        raise InsuranceNotFoundError("quote_decision", quote.decision_id)
    return quote, decision


def _snapshot_valid(quote: QuotePreview, decision: QuoteDecision) -> bool:
    eligibility = quote.eligibility_snapshot
    request = eligibility.get("request", {})
    product = quote.product_snapshot
    invoice = quote.invoice_snapshot
    premium = quote.premium_snapshot
    return bool(
        quote.decision_id == decision.id
        and quote.merchant_id == decision.merchant_id
        and quote.status == "SAVED"
        and decision.eligibility_status == "ELIGIBLE"
        and eligibility.get("status") == "ELIGIBLE"
        and eligibility.get("product") == product
        and eligibility.get("invoice") == invoice
        and eligibility == decision.eligibility_snapshot
        and premium is not None
        and premium == decision.premium_snapshot
        and product.get("product_id") == str(decision.product_id)
        and product.get("product_version_id") == str(decision.product_version_id)
        and product.get("product_version_id")
        == eligibility.get("product", {}).get("product_version_id")
        and invoice.get("invoice_id") == str(decision.invoice_id)
        and request.get("risk_event_id")
        == (str(decision.risk_event_id) if decision.risk_event_id else None)
    )


def _expire_if_due(
    db: Session, user: AuthenticatedUser, merchant: Merchant, policy: SimulatedPolicy
) -> None:
    if (
        policy.policy_status == SimulatedPolicyStatus.SIMULATED_POLICY_ACTIVE.value
        and policy.simulated_expires_at is not None
        and _utc(policy.simulated_expires_at) <= datetime.now(UTC)
    ):
        _change_status(db, user, merchant, policy, SimulatedPolicyStatus.SIMULATED_POLICY_EXPIRED)
        db.commit()
        db.refresh(policy)


def _needs_event_consent(policies: list[SimulatedPolicy]) -> bool:
    return any(
        (policy.quote_snapshot.get("eligibility", {}).get("request", {}).get("risk_event_id"))
        for policy in policies
    )


def create_simulated_policy(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    payload: SimulationCreateInput,
    idempotency_key: str,
) -> SimulatedPolicyRead:
    _require_consents(db, merchant)
    fingerprint = _fingerprint(payload)
    existing = db.scalar(
        select(SimulatedPolicy).where(
            SimulatedPolicy.merchant_id == merchant.id,
            SimulatedPolicy.idempotency_key == idempotency_key,
        )
    )
    if existing:
        if existing.request_fingerprint != fingerprint:
            _reject_request(
                db,
                user,
                merchant,
                payload.quote_id,
                "Idempotency-Key was reused with a different request",
            )
        decision = db.get(QuoteDecision, db.get(QuotePreview, existing.quote_id).decision_id)
        if decision and decision.risk_event_id:
            _require_consents(db, merchant, read_event=True)
        return _policy_read(db, existing)

    quote, decision = _load_quote(db, merchant, payload.quote_id)
    if decision.risk_event_id:
        _require_consents(db, merchant, read_event=True)
    if not payload.explicit_confirmation:
        _reject_request(
            db,
            user,
            merchant,
            quote.id,
            "Explicit confirmation is required to continue the simulation",
        )
    if payload.disclaimer_version != DISCLAIMER_VERSION:
        _reject_request(db, user, merchant, quote.id, "Unsupported simulation disclaimer version")
    now = datetime.now(UTC)
    expired = _utc(quote.expires_at) <= now
    try:
        _adapter.validate_simulated_request(
            eligible=decision.eligibility_status == "ELIGIBLE",
            saved=quote.status == "SAVED",
            expired=expired,
            snapshot_valid=_snapshot_valid(quote, decision),
        )
    except SimulatedRequestInvalid as exc:
        _audit(
            db,
            user,
            merchant,
            "simulation.failed",
            "quote_preview",
            quote.id,
            {"reason": str(exc)},
        )
        db.commit()
        raise SimulationConflictError(str(exc)) from exc

    if db.scalar(select(SimulatedPolicy.id).where(SimulatedPolicy.quote_id == quote.id)):
        _audit(
            db,
            user,
            merchant,
            "simulation.failed",
            "quote_preview",
            quote.id,
            {"reason": "quote_already_simulated"},
        )
        db.commit()
        raise SimulationConflictError("This saved quote already has a simulated policy record")

    product = quote.product_snapshot
    confirmation = SimulationConfirmation(
        id=uuid.uuid4(),
        merchant_id=merchant.id,
        quote_id=quote.id,
        product_version_id=decision.product_version_id,
        confirmation_action="CONTINUE_SIMULATION",
        disclaimer_version=payload.disclaimer_version,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        demo_only=True,
        confirmed_at=now,
    )
    policy_id = uuid.uuid4()
    starts_at = now
    expires_at = now + _LIFETIME
    policy = SimulatedPolicy(
        id=policy_id,
        merchant_id=merchant.id,
        quote_id=quote.id,
        confirmation_id=confirmation.id,
        product_id=decision.product_id,
        product_version_id=decision.product_version_id,
        product_snapshot=product,
        quote_snapshot={
            "quote_id": str(quote.id),
            "decision_id": str(decision.id),
            "invoice": quote.invoice_snapshot,
            "eligibility": quote.eligibility_snapshot,
            "premium": quote.premium_snapshot,
            "rule_version": quote.rule_version,
            "calculation_version": quote.calculation_version,
            "quote_created_at": _utc(quote.created_at).isoformat(),
            "quote_expires_at": _utc(quote.expires_at).isoformat(),
        },
        simulated_reference_number=f"SIM-PENDING-{policy_id.hex[:12].upper()}",
        policy_status=SimulatedPolicyStatus.SIMULATION_REQUESTED.value,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        disclaimer_version=payload.disclaimer_version,
        is_real_policy=False,
        coverage_is_active=False,
        confirmed_at=now,
        simulated_starts_at=starts_at,
        simulated_expires_at=expires_at,
    )
    db.add(confirmation)
    db.flush()
    db.add(policy)
    db.flush()
    _add_event(
        db,
        policy,
        SimulatedPolicyStatus.SIMULATION_REQUESTED,
        {"confirmation_action": "CONTINUE_SIMULATION"},
    )
    try:
        result = _adapter.create_simulated_policy(
            policy_id=str(policy_id), starts_at=starts_at, expires_at=expires_at
        )
        policy.simulated_reference_number = result.reference_number
        policy.simulated_starts_at = result.starts_at
        policy.simulated_expires_at = result.expires_at
        created_status = SimulatedPolicyStatus(result.status)
        if created_status == SimulatedPolicyStatus.SIMULATION_FAILED:
            _change_status(db, user, merchant, policy, created_status)
            _audit(
                db,
                user,
                merchant,
                "simulation.failed",
                "simulated_policy",
                policy.id,
                {"reason": "mock_adapter_rejected_request"},
            )
        else:
            if created_status != SimulatedPolicyStatus.SIMULATED_POLICY_CREATED:
                raise SimulationConflictError("Mock adapter returned an invalid simulated status")
            _change_status(db, user, merchant, policy, created_status)
            _change_status(
                db, user, merchant, policy, SimulatedPolicyStatus.SIMULATED_POLICY_ACTIVE
            )
    except Exception as exc:
        if isinstance(exc, SimulationConflictError):
            db.rollback()
            raise
        _change_status(db, user, merchant, policy, SimulatedPolicyStatus.SIMULATION_FAILED)
        _audit(
            db,
            user,
            merchant,
            "simulation.failed",
            "simulated_policy",
            policy.id,
            {"reason": "mock_adapter_error"},
        )
    _audit(
        db,
        user,
        merchant,
        "simulation.confirmed",
        "simulation_confirmation",
        confirmation.id,
        {
            "quote_id": str(quote.id),
            "product_version_id": str(decision.product_version_id),
            "disclaimer_version": payload.disclaimer_version,
            "confirmation_action": confirmation.confirmation_action,
        },
    )
    if policy.policy_status != SimulatedPolicyStatus.SIMULATION_FAILED.value:
        _audit(
            db,
            user,
            merchant,
            "simulation.policy_created",
            "simulated_policy",
            policy.id,
            {"quote_id": str(quote.id), "policy_status": policy.policy_status},
        )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(SimulatedPolicy).where(
                SimulatedPolicy.merchant_id == merchant.id,
                SimulatedPolicy.idempotency_key == idempotency_key,
            )
        )
        if existing and existing.request_fingerprint == fingerprint:
            return _policy_read(db, existing)
        raise SimulationConflictError(
            "A conflicting simulated-policy request already exists"
        ) from exc
    db.refresh(policy)
    return _policy_read(db, policy)


def list_simulated_policies(
    db: Session, user: AuthenticatedUser, merchant: Merchant, limit: int = 50
) -> SimulatedPolicyHistoryRead:
    _require_consents(db, merchant)
    policies = db.scalars(
        select(SimulatedPolicy)
        .where(SimulatedPolicy.merchant_id == merchant.id)
        .order_by(SimulatedPolicy.created_at.desc())
        .limit(limit)
    ).all()
    if _needs_event_consent(policies):
        _require_consents(db, merchant, read_event=True)
    for policy in policies:
        _expire_if_due(db, user, merchant, policy)
    return SimulatedPolicyHistoryRead(
        policy_status="SIMULATED_POLICY_HISTORY",
        simulation=True,
        is_real_policy=False,
        coverage_is_active=False,
        policies=[_policy_read(db, policy) for policy in policies],
    )


def get_simulated_policy(
    db: Session, user: AuthenticatedUser, merchant: Merchant, policy_id: uuid.UUID
) -> SimulatedPolicyRead:
    _require_consents(db, merchant)
    policy = _policy_for_merchant(db, merchant, policy_id)
    if _needs_event_consent([policy]):
        _require_consents(db, merchant, read_event=True)
    _expire_if_due(db, user, merchant, policy)
    return _policy_read(db, policy)


def cancel_simulated_policy(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    policy_id: uuid.UUID,
    payload: SimulationCancelInput,
) -> SimulatedPolicyRead:
    _require_consents(db, merchant)
    policy = _policy_for_merchant(db, merchant, policy_id)
    if _needs_event_consent([policy]):
        _require_consents(db, merchant, read_event=True)
    _expire_if_due(db, user, merchant, policy)
    if policy.policy_status != SimulatedPolicyStatus.SIMULATED_POLICY_ACTIVE.value:
        raise SimulationConflictError("Only an active simulated record can be cancelled")
    policy.cancellation_reason = payload.reason.strip()
    if len(policy.cancellation_reason) < 3:
        raise SimulationConflictError("A cancellation reason of at least 3 characters is required")
    _change_status(
        db,
        user,
        merchant,
        policy,
        SimulatedPolicyStatus.SIMULATED_POLICY_CANCELLED,
        details={"reason": policy.cancellation_reason},
    )
    _audit(
        db,
        user,
        merchant,
        "simulation.policy_cancelled",
        "simulated_policy",
        policy.id,
        {"reason": policy.cancellation_reason},
    )
    db.commit()
    db.refresh(policy)
    return _policy_read(db, policy)


def list_policy_events(
    db: Session, user: AuthenticatedUser, merchant: Merchant, policy_id: uuid.UUID
) -> SimulatedPolicyEventListRead:
    _require_consents(db, merchant)
    policy = _policy_for_merchant(db, merchant, policy_id)
    if _needs_event_consent([policy]):
        _require_consents(db, merchant, read_event=True)
    _expire_if_due(db, user, merchant, policy)
    return SimulatedPolicyEventListRead(
        policy_id=policy.id,
        policy_status=SimulatedPolicyStatus(policy.policy_status),
        simulation=True,
        is_real_policy=False,
        coverage_is_active=False,
        events=_append_event_reads(db, policy),
    )
