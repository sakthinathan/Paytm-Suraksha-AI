"""Authenticated AI status, restocking analysis, and protection explanation routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user, require_role
from app.core.config import get_settings
from app.core.database import get_db
from app.models import (
    Consent,
    Invoice,
    Merchant,
    PaymentEvent,
    QuotePreview,
    RiskEvent,
    SimulatedPolicy,
)
from app.models.insurance import InsuranceProductVersion
from app.models.platform import ConsumerConsent, ConsumerProfile
from app.schemas.ai import (
    AIStatusRead,
    AssistantAnswerResponse,
    AssistantCitation,
    AssistantQuestionRequest,
    ProtectionExplanationRequest,
    ProtectionExplanationResponse,
    RestockingAnalysisRequest,
    RestockingAnalysisResponse,
)
from app.services.ai import AIService, AIUnavailableError
from app.services.rag_service import retrieve_relevant_chunks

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
        fallback_enabled=status_obj.fallback_enabled,
        fallback_provider=status_obj.fallback_provider,
        fallback_model=status_obj.fallback_model,
        fallback_available=status_obj.fallback_available,
        fallback_reason=status_obj.fallback_reason,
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


@router.post("/merchant-assistant", response_model=AssistantAnswerResponse)
def ask_merchant_assistant(
    payload: AssistantQuestionRequest,
    user: AuthenticatedUser = Depends(require_role("MERCHANT")),
    db: Session = Depends(get_db),
) -> AssistantAnswerResponse:
    merchant = _require_merchant(db, user)
    active_consents = list(
        db.scalars(
            select(Consent.consent_type).where(
                Consent.merchant_id == merchant.id, Consent.status == "granted"
            )
        )
    )
    if not active_consents:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please grant at least one merchant consent before using the Merchant AI Assistant.",
        )

    invoices = list(
        db.scalars(
            select(Invoice)
            .where(Invoice.merchant_id == merchant.id)
            .order_by(Invoice.created_at.desc())
            .limit(3)
        )
    )
    quotes = list(
        db.scalars(
            select(QuotePreview)
            .where(QuotePreview.merchant_id == merchant.id)
            .order_by(QuotePreview.created_at.desc())
            .limit(3)
        )
    )
    policies = list(
        db.scalars(
            select(SimulatedPolicy)
            .where(SimulatedPolicy.merchant_id == merchant.id)
            .order_by(SimulatedPolicy.created_at.desc())
            .limit(3)
        )
    )
    products = list(
        db.scalars(
            select(InsuranceProductVersion).where(InsuranceProductVersion.active.is_(True))
        )
    )

    purchase_summary: dict[str, object] | None = None
    recommended_categories: list[dict[str, object]] = []
    if "invoice_processing" in active_consents:
        from app.services.recommendations import build_insurance_recommendations

        insights = build_insurance_recommendations(db, merchant, record_audit=False)
        pi = insights["purchase_intelligence"]
        purchase_summary = {
            "confirmed_invoice_count": pi["confirmed_invoice_count"],
            "unconfirmed_invoice_count": pi["unconfirmed_invoice_count"],
            "total_confirmed_purchase_spend": pi["total_confirmed_purchase_spend"],
            "detected_categories": pi["detected_categories"],
            "suppliers": pi["suppliers"],
            "data_basis": pi["data_basis"],
        }
        recommended_categories = [
            {
                "category": rec["category"],
                "title": rec["title"],
                "catalogue_available": rec["catalogue_available"],
                "matching_product_name": rec["matching_product_name"],
                "relevance_reason": rec["relevance_reason"],
                "key_exclusions": rec["key_exclusions"],
                "missing_information": rec["missing_information"],
            }
            for rec in insights["recommendations"]
        ]

    context = {
        "merchant": {
            "business_name": merchant.business_name,
            "business_type": merchant.business_type,
            "city": merchant.city,
            "state": merchant.state,
            "active_consents": active_consents,
        },
        "confirmed_purchase_intelligence": purchase_summary,
        "recommended_insurance_categories": recommended_categories,
        "recent_invoices": [
            {
                "id": str(inv.id),
                "status": inv.status,
                "confirmed": inv.confirmed_at is not None,
            }
            for inv in invoices
        ],
        "recent_quotes": [
            {
                "id": str(q.id),
                "eligibility_status": q.eligibility_snapshot.get("status") if isinstance(q.eligibility_snapshot, dict) else None,
                "indicative_premium": q.premium_snapshot.get("final_indicative_premium") if isinstance(q.premium_snapshot, dict) else None,
            }
            for q in quotes
        ],
        "simulated_policies": [
            {"reference": p.policy_reference, "status": p.status, "demo_only": True}
            for p in policies
        ],
        "approved_catalogue": [
            {
                "name": prod.name,
                "version": prod.version,
                "summary": prod.description,
                "exclusions": prod.exclusions,
            }
            for prod in products
        ],
    }

    rag_chunks, abstained = retrieve_relevant_chunks(db, payload.question)
    context["rag_retrieved_sections"] = rag_chunks
    context["rag_abstained"] = abstained
    context["requested_language"] = payload.language

    try:
        answer, meta = AIService(get_settings()).merchant_assistant(
            context, payload.question, language=payload.language
        )
    except AIUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "ai_unavailable",
                "message": "AI processing is temporarily unavailable. Your data has been preserved.",
                "reason": str(exc),
            },
        ) from exc

    citations = [
        AssistantCitation(
            doc_id=str(chunk["doc_id"]),
            title=str(chunk["title"]),
            section=str(chunk["section"]),
            version=str(chunk["version"]),
            source_type=str(chunk["source_type"]),
        )
        for chunk in rag_chunks
    ]

    return AssistantAnswerResponse(
        answer=answer.answer,
        grounded_facts=answer.grounded_facts,
        uncertainty_notes=answer.uncertainty_notes,
        suggested_next_steps=answer.suggested_next_steps,
        disclaimer=answer.disclaimer,
        ai_generated=True,
        is_simulated=meta.is_simulated,
        provider=meta.provider,
        model=meta.model,
        language=payload.language,
        abstained=abstained,
        citations=citations,
        untranslated_terms=["Sum Insured", "Deductible", "DEMO ONLY", "NON-BINDING"]
        if payload.language != "en"
        else [],
    )


@router.post("/consumer-assistant", response_model=AssistantAnswerResponse)
def ask_consumer_assistant(
    payload: AssistantQuestionRequest,
    user: AuthenticatedUser = Depends(require_role("CONSUMER")),
    db: Session = Depends(get_db),
) -> AssistantAnswerResponse:
    profile = db.scalar(select(ConsumerProfile).where(ConsumerProfile.auth_user_id == user.id))
    consents: list[str] = []
    if profile is not None:
        consents = list(
            db.scalars(
                select(ConsumerConsent.consent_type).where(
                    ConsumerConsent.consumer_id == profile.id,
                    ConsumerConsent.status == "granted",
                )
            )
        )
    products = list(
        db.scalars(
            select(InsuranceProductVersion).where(InsuranceProductVersion.active.is_(True))
        )
    )
    context = {
        "portal_scope": "Consumer Protection Education (Phase 2 placeholder; MVP covers merchant stock/transit only)",
        "active_consents": consents,
        "approved_catalogue": [
            {"name": prod.name, "version": prod.version, "summary": prod.description}
            for prod in products
        ],
    }
    try:
        answer, meta = AIService(get_settings()).consumer_assistant(context, payload.question)
    except AIUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "ai_unavailable",
                "message": "AI processing is temporarily unavailable. Your data has been preserved.",
                "reason": str(exc),
            },
        ) from exc

    return AssistantAnswerResponse(
        answer=answer.answer,
        grounded_facts=answer.grounded_facts,
        uncertainty_notes=answer.uncertainty_notes,
        suggested_next_steps=answer.suggested_next_steps,
        disclaimer=answer.disclaimer,
        ai_generated=True,
        is_simulated=meta.is_simulated,
        provider=meta.provider,
        model=meta.model,
    )
