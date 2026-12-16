import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_db
from app.models import AuditLog, Merchant
from app.schemas.simulations import (
    SimulatedPolicyEventListRead,
    SimulatedPolicyHistoryRead,
    SimulatedPolicyRead,
    SimulationCancelInput,
    SimulationCreateInput,
)
from app.services.eligibility.service import InsuranceNotFoundError
from app.services.merchant_service import lock_merchant_for_user
from app.services.simulations.service import (
    SimulationConflictError,
    SimulationConsentRequiredError,
    cancel_simulated_policy,
    create_simulated_policy,
    get_simulated_policy,
    list_policy_events,
    list_simulated_policies,
)

router = APIRouter(prefix="/api/v1/simulations/policies", tags=["simulated policies"])


def _merchant(db: Session, user: AuthenticatedUser) -> Merchant:
    merchant = lock_merchant_for_user(db, user.id)
    if merchant is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    return merchant


def _audit(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    details: dict,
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
    db.commit()


def _translate(exc: Exception) -> HTTPException:
    if isinstance(exc, InsuranceNotFoundError):
        return HTTPException(
            status_code=404,
            detail={
                "code": "SIMULATION_NOT_FOUND",
                "message": "Simulated policy or quote not found",
                "simulation": True,
                "policy_status": None,
                "is_real_policy": False,
                "coverage_is_active": False,
            },
        )
    if isinstance(exc, SimulationConflictError):
        return HTTPException(
            status_code=409,
            detail={
                "code": "SIMULATION_CONFLICT",
                "message": str(exc),
                "simulation": True,
                "policy_status": None,
                "is_real_policy": False,
                "coverage_is_active": False,
            },
        )
    raise exc


def _handle_consent(
    exc: SimulationConsentRequiredError,
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    operation: str,
    entity_id: uuid.UUID | None = None,
) -> HTTPException:
    _audit(
        db,
        user,
        merchant,
        "simulation.consent_blocked",
        "simulation_request",
        entity_id or uuid.UUID(int=0),
        {"operation": operation},
    )
    return HTTPException(
        status_code=403,
        detail={
            "code": "SIMULATION_CONSENT_REQUIRED",
            "message": "Active invoice and insurance-notification consents are required; event consents may also apply to event-linked quotes.",
            "required_consents": exc.consent_types,
            "simulation": True,
            "policy_status": None,
            "is_real_policy": False,
            "coverage_is_active": False,
        },
    )


def _handle_not_found(
    exc: InsuranceNotFoundError,
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    operation: str,
) -> HTTPException:
    _audit(
        db,
        user,
        merchant,
        "simulation.access_denied",
        exc.entity_type,
        exc.entity_id or uuid.UUID(int=0),
        {"operation": operation},
    )
    return _translate(exc)


@router.post("", response_model=SimulatedPolicyRead, status_code=status.HTTP_201_CREATED)
def create_policy_simulation(
    payload: SimulationCreateInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulatedPolicyRead:
    merchant = _merchant(db, user)
    try:
        return create_simulated_policy(db, user, merchant, payload, idempotency_key)
    except SimulationConsentRequiredError as exc:
        raise _handle_consent(exc, db, user, merchant, "policy_create", payload.quote_id) from exc
    except InsuranceNotFoundError as exc:
        raise _handle_not_found(exc, db, user, merchant, "policy_create") from exc
    except SimulationConflictError as exc:
        db.rollback()
        raise _translate(exc) from exc


@router.get("", response_model=SimulatedPolicyHistoryRead)
def get_policy_history(
    limit: int = Query(default=50, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulatedPolicyHistoryRead:
    merchant = _merchant(db, user)
    try:
        return list_simulated_policies(db, user, merchant, limit)
    except SimulationConsentRequiredError as exc:
        raise _handle_consent(exc, db, user, merchant, "policy_history") from exc


@router.get("/{policy_id}", response_model=SimulatedPolicyRead)
def get_policy(
    policy_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulatedPolicyRead:
    merchant = _merchant(db, user)
    try:
        return get_simulated_policy(db, user, merchant, policy_id)
    except SimulationConsentRequiredError as exc:
        raise _handle_consent(exc, db, user, merchant, "policy_read", policy_id) from exc
    except InsuranceNotFoundError as exc:
        raise _handle_not_found(exc, db, user, merchant, "policy_read") from exc


@router.post("/{policy_id}/cancel", response_model=SimulatedPolicyRead)
def cancel_policy(
    policy_id: uuid.UUID,
    payload: SimulationCancelInput,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulatedPolicyRead:
    merchant = _merchant(db, user)
    try:
        return cancel_simulated_policy(db, user, merchant, policy_id, payload)
    except SimulationConsentRequiredError as exc:
        raise _handle_consent(exc, db, user, merchant, "policy_cancel", policy_id) from exc
    except InsuranceNotFoundError as exc:
        raise _handle_not_found(exc, db, user, merchant, "policy_cancel") from exc
    except SimulationConflictError as exc:
        db.rollback()
        raise _translate(exc) from exc


@router.get("/{policy_id}/events", response_model=SimulatedPolicyEventListRead)
def get_policy_events(
    policy_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulatedPolicyEventListRead:
    merchant = _merchant(db, user)
    try:
        return list_policy_events(db, user, merchant, policy_id)
    except SimulationConsentRequiredError as exc:
        raise _handle_consent(exc, db, user, merchant, "policy_events", policy_id) from exc
    except InsuranceNotFoundError as exc:
        raise _handle_not_found(exc, db, user, merchant, "policy_events") from exc
