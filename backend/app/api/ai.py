"""Authenticated AI status, restocking analysis, and protection explanation routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models import Consent, Invoice, Merchant, PaymentEvent, QuotePreview, RiskEvent
from app.schemas.ai import (
    AIStatusRead,
    ProtectionExplanationRequest,
    ProtectionExplanationResponse,
    RestockingAnalysisRequest,
    RestockingAnalysisResponse,
)
from app.services.ai import AIService, AIUnavailableError

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


def _require_merchant(db: Session, user: AuthenticatedUser) -> Merchant:
    merchant = db.scalar(select(Merchant).where(Merchant.auth_user_id == user.id))
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Merchant profile not found.")
    return merchant


def _require_consents(db: Session, merchant: Merchant, required: tuple[str, ...]) -> None:
    missing: list[str] = []
    for consent_type in required:
        latest = db.scalar(
            select(Consent)
            .where(Consent.merchant_id == merchant.id, Consent.consent_type == consent_type)
            .order_by(Consent.created_at.desc(), Consent.id.desc())
            .limit(1)
        )
        if latest is None or latest.status != "granted":
            missing.append(consent_type)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Active consent is required for AI analysis.", "required_consents": missing},
        )


@router.get("/status", response_model=AIStatusRead)
def get_ai_status(
    user: AuthenticatedUser = Depends(get_current_user),
) -> AIStatusRead:
    del user
    status_obj = AIService(get_settings()).get_status()
    return AIStatusRead(
        mode=status_obj.mode,
        provider=status_obj.provider,
        model=status_obj.model,
        available=status_obj.available,
        status_label=status_obj.status_label,
        reason=status_obj.reason,
        is_simulated=status_obj.is_simulated,
        last_success_at=status_obj.last_success_at,
        last_error_at=status_obj.last_error_at,
        last_error=status_obj.last_error,
    )


@router.post("/restocking-analysis", response_model=RestockingAnalysisResponse)
def analyze_restocking_pattern(
    payload: RestockingAnalysisRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RestockingAnalysisResponse:
    merchant = _require_merchant(db, user)
    _require_consents(db, merchant, ("payment_event_processing", "restocking_detection"))

    event = db.scalar(
        select(PaymentEvent).where(
            PaymentEvent.id == payload.payment_event_id,
            PaymentEvent.merchant_id == merchant.id,
        )
    )
    if event is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment event not found.")

    risk = db.scalar(
        select(RiskEvent)
        .where(RiskEvent.payment_event_id == event.id, RiskEvent.merchant_id == merchant.id)
        .order_by(RiskEvent.evaluated_at.desc())
        .limit(1)
    )
    if risk is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evaluate the payment event with deterministic rules before requesting AI analysis.",
        )

    invoice_summary: dict[str, object] | None = None
    if payload.invoice_id is not None:
        _require_consents(db, merchant, ("invoice_processing",))
        invoice = db.scalar(
            select(Invoice).where(
                Invoice.id == payload.invoice_id,
                Invoice.merchant_id == merchant.id,
                Invoice.status == "CONFIRMED",
            )
        )
        if invoice is not None:
            invoice_summary = {
                "invoice_id": str(invoice.id),
                "confirmed_header": invoice.confirmed_header,
            }

    context = {
        "merchant": {"business_type": merchant.business_type, "city": merchant.city, "state": merchant.state},
        "synthetic_payment_event": {
            "event_type": event.event_type,
            "amount": str(event.amount),
            "currency": event.currency,
            "category": event.category,
            "source": event.source,
            "event_time": event.event_time.isoformat(),
        },
        "deterministic_rule_result": {
            "decision": risk.decision,
            "eligible": risk.eligible,
            "reason_codes": risk.reason_codes,
            "rule_version": risk.rule_version,
        },
        "confirmed_invoice": invoice_summary,
    }
    try:
        analysis, meta = AIService(get_settings()).analyze_restocking(context)
    except AIUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    return RestockingAnalysisResponse(
        payment_event_id=event.id,
        deterministic_decision=risk.decision,
        rule_version=risk.rule_version,
        pattern_summary=analysis.pattern_summary,
        reasoning=analysis.reasoning,
        uncertainty_notes=analysis.uncertainty_notes,
        missing_context=analysis.missing_context,
        ai_generated=True,
        is_simulated=meta.is_simulated,
        provider=meta.provider,
        model=meta.model,
    )


@router.post("/protection-explanation", response_model=ProtectionExplanationResponse)
def explain_protection_quote(
    payload: ProtectionExplanationRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProtectionExplanationResponse:
    merchant = _require_merchant(db, user)
    _require_consents(db, merchant, ("invoice_processing", "insurance_offer_notifications"))

    quote = db.scalar(
        select(QuotePreview).where(
            QuotePreview.id == payload.quote_id,
            QuotePreview.merchant_id == merchant.id,
        )
    )
    if quote is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quote preview not found.")

    eligibility_status = str(quote.eligibility_snapshot.get("status", "NEEDS_REVIEW"))
    indicative_premium = (
        str(quote.premium_snapshot.get("final_indicative_premium"))
        if isinstance(quote.premium_snapshot, dict) and quote.premium_snapshot.get("final_indicative_premium")
        else None
    )
    context = {
        "merchant": {"business_type": merchant.business_type, "city": merchant.city, "state": merchant.state},
        "product": quote.product_snapshot,
        "deterministic_eligibility": quote.eligibility_snapshot,
        "deterministic_premium": quote.premium_snapshot,
        "rule_version": quote.rule_version,
        "calculation_version": quote.calculation_version,
        "demo_only": True,
    }
    try:
        explanation, meta = AIService(get_settings()).explain_protection(context)
    except AIUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    return ProtectionExplanationResponse(
        quote_id=quote.id,
        eligibility_status=eligibility_status,
        indicative_premium=indicative_premium,
        relevance_summary=explanation.relevance_summary,
        coverage_highlights=explanation.coverage_highlights,
        key_exclusions=explanation.key_exclusions,
        ineligibility_reason=explanation.ineligibility_reason,
        missing_information=explanation.missing_information,
        disclaimer=explanation.disclaimer,
        ai_generated=True,
        is_simulated=meta.is_simulated,
        provider=meta.provider,
        model=meta.model,
    )
