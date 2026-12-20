import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.database import get_db
from app.models import Merchant
from app.schemas.insurance import (
    EligibilityDecisionRead,
    EligibilityEvaluateInput,
    InsuranceProductRead,
    QuoteDismissInput,
    QuotePreviewRead,
    RestockingSignalRead,
)
from app.services.eligibility.service import (
    InsuranceConfigurationError,
    InsuranceConflictError,
    InsuranceConsentRequiredError,
    InsuranceNotFoundError,
    audit_access_denied,
    audit_blocked_attempt,
    audit_catalogue_read,
    audit_signal_read,
    catalogue_products,
    create_quote_preview,
    evaluate_eligibility,
    get_quote_preview,
    list_quote_previews,
    product_detail,
    require_event_consents,
    require_insurance_consents,
    restocking_signals,
    update_quote_status,
)
from app.services.merchant_service import lock_merchant_for_user

router = APIRouter(prefix="/api/v1/insurance", tags=["demo insurance catalogue"])


def _merchant(db: Session, user: AuthenticatedUser) -> Merchant:
    merchant = lock_merchant_for_user(db, user.id)
    if merchant is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    return merchant


def _require_content_consents(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    operation: str,
    entity_id: uuid.UUID | None = None,
) -> None:
    try:
        require_insurance_consents(db, merchant)
    except InsuranceConsentRequiredError as exc:
        audit_blocked_attempt(db, user, merchant, operation, entity_id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "INSURANCE_CONSENT_REQUIRED",
                "message": "Active invoice_processing and insurance_offer_notifications consents are required.",
                "required_consents": exc.consent_types,
            },
        ) from exc


def _translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, InsuranceNotFoundError):
        return HTTPException(status_code=404, detail="Insurance product or quote preview not found")
    if isinstance(exc, InsuranceConflictError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, InsuranceConfigurationError):
        return HTTPException(
            status_code=503, detail="The demo insurance configuration is unavailable"
        )
    raise exc


@router.get("/products", response_model=list[InsuranceProductRead])
def get_products(
    user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[InsuranceProductRead]:
    merchant = _merchant(db, user)
    products = catalogue_products(db)
    audit_catalogue_read(db, user, merchant, len(products))
    return products


@router.get("/products/{product_id}", response_model=InsuranceProductRead)
def get_product(
    product_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InsuranceProductRead:
    merchant = _merchant(db, user)
    try:
        product = product_detail(db, product_id)
        audit_catalogue_read(db, user, merchant, 1)
        return product
    except InsuranceNotFoundError as exc:
        audit_access_denied(db, user, merchant, "product_read", exc)
        db.rollback()
        raise _translate_error(exc) from exc


@router.get("/signals", response_model=list[RestockingSignalRead])
def get_signals(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RestockingSignalRead]:
    merchant = _merchant(db, user)
    try:
        require_event_consents(db, merchant)
    except InsuranceConsentRequiredError as exc:
        audit_blocked_attempt(db, user, merchant, "signal_list", None)
        raise HTTPException(
            status_code=403,
            detail={
                "code": "EVENT_CONSENT_REQUIRED",
                "message": "Active payment-event and restocking-detection consents are required.",
                "required_consents": exc.consent_types,
            },
        ) from exc
    signals = restocking_signals(db, merchant)
    audit_signal_read(db, user, merchant, len(signals))
    return signals


@router.post("/eligibility/evaluate", response_model=EligibilityDecisionRead)
def evaluate(
    payload: EligibilityEvaluateInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EligibilityDecisionRead:
    merchant = _merchant(db, user)
    try:
        return evaluate_eligibility(db, user, merchant, payload, idempotency_key)
    except InsuranceConsentRequiredError as exc:
        audit_blocked_attempt(db, user, merchant, "eligibility_evaluate", payload.invoice_id)
        raise HTTPException(
            status_code=403,
            detail={
                "code": "INSURANCE_CONSENT_REQUIRED",
                "message": "Active invoice and insurance notification consents are required.",
                "required_consents": exc.consent_types,
            },
        ) from exc
    except InsuranceNotFoundError as exc:
        audit_access_denied(db, user, merchant, "eligibility_evaluate", exc)
        raise _translate_error(exc) from exc
    except (InsuranceConflictError, InsuranceConfigurationError) as exc:
        db.rollback()
        raise _translate_error(exc) from exc


@router.post(
    "/quotes/preview", response_model=QuotePreviewRead, status_code=status.HTTP_201_CREATED
)
def preview_quote(
    payload: EligibilityEvaluateInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuotePreviewRead:
    merchant = _merchant(db, user)
    try:
        return create_quote_preview(db, user, merchant, payload, idempotency_key)
    except InsuranceConsentRequiredError as exc:
        audit_blocked_attempt(db, user, merchant, "quote_preview", payload.invoice_id)
        raise HTTPException(
            status_code=403,
            detail={
                "code": "INSURANCE_CONSENT_REQUIRED",
                "message": "Active invoice and insurance notification consents are required.",
                "required_consents": exc.consent_types,
            },
        ) from exc
    except InsuranceNotFoundError as exc:
        audit_access_denied(db, user, merchant, "quote_preview", exc)
        raise _translate_error(exc) from exc
    except (InsuranceConflictError, InsuranceConfigurationError) as exc:
        db.rollback()
        raise _translate_error(exc) from exc


@router.get("/quotes", response_model=list[QuotePreviewRead])
def get_quotes(
    limit: int = Query(default=50, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[QuotePreviewRead]:
    merchant = _merchant(db, user)
    _require_content_consents(db, user, merchant, "quote_history")
    return list_quote_previews(db, merchant, limit)


@router.get("/quotes/{quote_id}", response_model=QuotePreviewRead)
def get_quote(
    quote_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuotePreviewRead:
    merchant = _merchant(db, user)
    _require_content_consents(db, user, merchant, "quote_read", quote_id)
    try:
        return get_quote_preview(db, merchant, quote_id)
    except InsuranceNotFoundError as exc:
        audit_access_denied(db, user, merchant, "quote_read", exc)
        db.rollback()
        raise _translate_error(exc) from exc


def _change_quote(
    quote_id: uuid.UUID, action: str, user: AuthenticatedUser, db: Session
) -> QuotePreviewRead:
    merchant = _merchant(db, user)
    _require_content_consents(db, user, merchant, f"quote_{action}", quote_id)
    try:
        return update_quote_status(db, user, merchant, quote_id, action)
    except InsuranceNotFoundError as exc:
        audit_access_denied(db, user, merchant, f"quote_{action}", exc)
        raise _translate_error(exc) from exc
    except InsuranceConflictError as exc:
        db.rollback()
        raise _translate_error(exc) from exc


@router.post("/quotes/{quote_id}/save", response_model=QuotePreviewRead)
def save_quote(
    quote_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuotePreviewRead:
    return _change_quote(quote_id, "save", user, db)


@router.post("/quotes/{quote_id}/dismiss", response_model=QuotePreviewRead)
def dismiss_quote(
    quote_id: uuid.UUID,
    payload: QuoteDismissInput | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuotePreviewRead:
    del payload  # A dismissal reason is intentionally not retained in this demo.
    return _change_quote(quote_id, "dismiss", user, db)


@router.get("/insights")
def get_insurance_insights(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.recommendations import build_insurance_recommendations

    merchant = _merchant(db, user)
    _require_content_consents(db, user, merchant, "insurance_insights")
    return build_insurance_recommendations(
        db,
        merchant,
        actor_auth_user_id=user.id,
        record_audit=True,
    )


@router.get("/intelligence")
def get_suraksha_intelligence(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.intelligence_engine import get_full_merchant_intelligence

    merchant = _merchant(db, user)
    _require_content_consents(db, user, merchant, "suraksha_intelligence")
    return get_full_merchant_intelligence(
        db,
        merchant,
        actor_auth_user_id=user.id,
        record_audit=True,
    )


@router.post("/what-if")
def run_what_if_scenario(
    payload: dict,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from decimal import Decimal, InvalidOperation

    from app.services.what_if_simulator import simulate_what_if_scenario

    merchant = _merchant(db, user)
    _require_content_consents(db, user, merchant, "what_if_simulator")
    scenario_type = str(payload.get("scenario_type") or "stock_damage")
    try:
        hypothetical_loss = Decimal(str(payload.get("hypothetical_loss", "100000")))
        coverage_limit = Decimal(str(payload.get("coverage_limit", "200000")))
        custom_deductible = (
            Decimal(str(payload["custom_deductible"]))
            if payload.get("custom_deductible") not in (None, "")
            else None
        )
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="Invalid numeric input for what-if scenario.") from exc
    closure_days_raw = payload.get("closure_days")
    closure_days = int(closure_days_raw) if closure_days_raw not in (None, "") else None
    return simulate_what_if_scenario(
        db,
        scenario_type=scenario_type,
        hypothetical_loss=hypothetical_loss,
        coverage_limit=coverage_limit,
        custom_deductible=custom_deductible,
        closure_days=closure_days,
    )
