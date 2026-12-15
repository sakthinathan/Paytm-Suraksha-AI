import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_db
from app.models import AuditLog, Merchant, PaymentEvent, RiskEvent
from app.schemas.events import (
    ConsentBlockedDetail,
    EventSimulationCreate,
    EventSummary,
    PaymentEventDetail,
    PaymentEventRead,
    RiskEventRead,
)
from app.services.events.service import (
    EventConsentRequiredError,
    EventRuleConfigurationError,
    IdempotencyConflictError,
    create_simulated_event,
    evaluate_payment_event,
    get_latest_risk_event,
)
from app.services.merchant_service import lock_merchant_for_user

router = APIRouter(prefix="/api/v1", tags=["simulated events"])


def _locked_merchant(db: Session, user: AuthenticatedUser) -> Merchant:
    merchant = lock_merchant_for_user(db, user.id)
    if merchant is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    return merchant


def _blocked_response(exc: EventConsentRequiredError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=ConsentBlockedDetail(
            reason_codes=[f"CONSENT_REQUIRED_{kind.upper()}" for kind in exc.missing_consents],
            suppression_reason="Grant both required consent types before creating or evaluating simulated events.",
            required_consents=exc.missing_consents,
        ).model_dump(mode="json"),
    )


@router.post(
    "/events/simulate", response_model=PaymentEventRead, status_code=status.HTTP_201_CREATED
)
def simulate_event(
    payload: EventSimulationCreate,
    response: Response,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaymentEvent:
    merchant = _locked_merchant(db, user)
    try:
        event, created = create_simulated_event(db, user, merchant, payload, idempotency_key)
    except EventConsentRequiredError as exc:
        raise _blocked_response(exc) from exc
    except IdempotencyConflictError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Idempotency-Key was already used with different event data"
        ) from exc
    if not created:
        response.status_code = status.HTTP_200_OK
    return event


@router.get("/events", response_model=list[PaymentEventRead])
def list_events(
    limit: int = Query(default=50, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PaymentEvent]:
    merchant = _get_merchant(db, user)
    return list(
        db.scalars(
            select(PaymentEvent)
            .where(PaymentEvent.merchant_id == merchant.id)
            .order_by(PaymentEvent.event_time.desc(), PaymentEvent.created_at.desc())
            .limit(limit)
        ).all()
    )


@router.get("/events/summary", response_model=EventSummary)
def event_summary(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventSummary:
    merchant = _get_merchant(db, user)
    total = (
        db.scalar(
            select(func.count(PaymentEvent.id)).where(PaymentEvent.merchant_id == merchant.id)
        )
        or 0
    )
    counts: dict[str, int] = {}
    for decision in ("POTENTIAL_RESTOCKING", "NOT_ELIGIBLE", "SUPPRESSED"):
        counts[decision] = (
            db.scalar(
                select(func.count(RiskEvent.id)).where(
                    RiskEvent.merchant_id == merchant.id, RiskEvent.decision == decision
                )
            )
            or 0
        )
    blocked = (
        db.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.merchant_id == merchant.id, AuditLog.action == "event.processing_blocked"
            )
        )
        or 0
    )
    return EventSummary(
        total_events=int(total),
        potential_opportunities=counts["POTENTIAL_RESTOCKING"],
        not_eligible=counts["NOT_ELIGIBLE"],
        suppressed=counts["SUPPRESSED"],
        consent_blocked_attempts=int(blocked),
    )


@router.get("/events/{event_id}", response_model=PaymentEventDetail)
def event_detail(
    event_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaymentEventDetail:
    merchant = _get_merchant(db, user)
    event = db.scalar(
        select(PaymentEvent).where(
            PaymentEvent.id == event_id, PaymentEvent.merchant_id == merchant.id
        )
    )
    if event is None:
        raise HTTPException(status_code=404, detail="Payment event not found")
    return PaymentEventDetail.model_validate(
        {
            **PaymentEventRead.model_validate(event).model_dump(),
            "latest_evaluation": get_latest_risk_event(db, event.id),
        }
    )


@router.post("/events/{event_id}/evaluate", response_model=RiskEventRead)
def evaluate_event(
    event_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskEvent:
    merchant = _locked_merchant(db, user)
    event = db.scalar(
        select(PaymentEvent).where(
            PaymentEvent.id == event_id, PaymentEvent.merchant_id == merchant.id
        )
    )
    if event is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Payment event not found")
    try:
        risk_event, _created = evaluate_payment_event(db, user, merchant, event)
        return risk_event
    except EventConsentRequiredError as exc:
        raise _blocked_response(exc) from exc
    except EventRuleConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="No valid active event rule configuration is available"
        ) from exc


@router.get("/risk-events", response_model=list[RiskEventRead])
def list_risk_events(
    limit: int = Query(default=50, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RiskEvent]:
    merchant = _get_merchant(db, user)
    return list(
        db.scalars(
            select(RiskEvent)
            .where(RiskEvent.merchant_id == merchant.id)
            .order_by(RiskEvent.evaluated_at.desc(), RiskEvent.created_at.desc())
            .limit(limit)
        ).all()
    )


@router.get("/risk-events/{risk_event_id}", response_model=RiskEventRead)
def risk_event_detail(
    risk_event_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskEvent:
    merchant = _get_merchant(db, user)
    risk_event = db.scalar(
        select(RiskEvent).where(RiskEvent.id == risk_event_id, RiskEvent.merchant_id == merchant.id)
    )
    if risk_event is None:
        raise HTTPException(status_code=404, detail="Restocking evaluation not found")
    return risk_event


def _get_merchant(db: Session, user: AuthenticatedUser) -> Merchant:
    merchant = db.scalar(select(Merchant).where(Merchant.auth_user_id == user.id))
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    return merchant
