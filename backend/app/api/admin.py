from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, require_role
from app.core.config import get_settings
from app.core.database import get_db
from app.models import (
    AuditLog,
    Consent,
    ConsumerConsent,
    ConsumerProfile,
    InsuranceProduct,
    InsuranceProductVersion,
    Invoice,
    InvoiceExtractionAttempt,
    Merchant,
    MerchantFeedback,
    PlatformAuditLog,
    QuotePreview,
    RiskEvent,
    SimulatedPolicy,
)
from app.services.ai.base import AIUnavailableError
from app.services.ai.service import AIService, get_ai_metrics

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/overview")
def admin_overview(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    del user
    merchants_count = db.scalar(select(func.count(Merchant.id))) or 0
    synthetic_demo_merchants = (
        db.scalar(
            select(func.count(Merchant.id)).where(
                Merchant.business_name.ilike("%demo%")
            )
        )
        or 0
    )
    consumers_count = db.scalar(select(func.count(ConsumerProfile.id))) or 0
    invoices_count = db.scalar(select(func.count(Invoice.id))) or 0
    failed_invoices = (
        db.scalar(select(func.count(Invoice.id)).where(Invoice.status == "FAILED")) or 0
    )
    restocking_signals = db.scalar(select(func.count(RiskEvent.id))) or 0
    quotes_count = db.scalar(select(func.count(QuotePreview.id))) or 0
    simulated_policies = db.scalar(select(func.count(SimulatedPolicy.id))) or 0
    ai_metrics = get_ai_metrics()

    return {
        "metrics_note": "Aggregated counts distinguish synthetic demo merchants from total platform records. All policies are SIMULATED.",
        "counts": {
            "merchants": merchants_count,
            "synthetic_demo_merchants": synthetic_demo_merchants,
            "consumers": consumers_count,
            "invoices": invoices_count,
            "failed_invoices": failed_invoices,
            "restocking_signals": restocking_signals,
            "quotes": quotes_count,
            "simulated_policies": simulated_policies,
        },
        "ai": ai_metrics,
    }


@router.get("/merchants")
def admin_merchants(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    del user
    merchants = list(db.scalars(select(Merchant).order_by(Merchant.created_at.desc()).limit(100)))
    result: list[dict[str, object]] = []
    for m in merchants:
        active_consents = (
            db.scalar(
                select(func.count(Consent.id)).where(
                    Consent.merchant_id == m.id, Consent.status == "granted"
                )
            )
            or 0
        )
        invoice_count = (
            db.scalar(select(func.count(Invoice.id)).where(Invoice.merchant_id == m.id)) or 0
        )
        result.append(
            {
                "id": str(m.id),
                "business_name": m.business_name,
                "business_type": m.business_type,
                "city": m.city,
                "state": m.state,
                "status": m.status,
                "active_consents": active_consents,
                "invoice_count": invoice_count,
                "created_at": m.created_at.isoformat(),
            }
        )
    return result


@router.get("/consumers")
def admin_consumers(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    del user
    consumers = list(
        db.scalars(select(ConsumerProfile).order_by(ConsumerProfile.created_at.desc()).limit(100))
    )
    result: list[dict[str, object]] = []
    for c in consumers:
        active_consents = (
            db.scalar(
                select(func.count(ConsumerConsent.id)).where(
                    ConsumerConsent.consumer_id == c.id, ConsumerConsent.status == "granted"
                )
            )
            or 0
        )
        result.append(
            {
                "id": str(c.id),
                "city": c.city,
                "preferred_language": c.preferred_language,
                "status": c.status,
                "active_consents": active_consents,
                "created_at": c.created_at.isoformat(),
            }
        )
    return result


@router.get("/ai-monitoring")
def admin_ai_monitoring(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    del user
    ai_status = AIService(get_settings()).get_status()
    total_attempts = db.scalar(select(func.count(InvoiceExtractionAttempt.id))) or 0
    fallback_attempts = (
        db.scalar(
            select(func.count(InvoiceExtractionAttempt.id)).where(
                InvoiceExtractionAttempt.is_fallback.is_(True)
            )
        )
        or 0
    )
    fallback_successes = (
        db.scalar(
            select(func.count(InvoiceExtractionAttempt.id)).where(
                InvoiceExtractionAttempt.is_fallback.is_(True),
                InvoiceExtractionAttempt.status == "SUCCESS",
            )
        )
        or 0
    )
    failed_categories_rows = db.execute(
        select(
            InvoiceExtractionAttempt.error_category,
            func.count(InvoiceExtractionAttempt.id),
        )
        .where(
            InvoiceExtractionAttempt.status == "FAILED",
            InvoiceExtractionAttempt.error_category.is_not(None),
        )
        .group_by(InvoiceExtractionAttempt.error_category)
    ).all()
    return {
        "provider": ai_status.provider,
        "model": ai_status.model,
        "mode": ai_status.mode,
        "available": ai_status.available,
        "status_label": ai_status.status_label,
        "reason": ai_status.reason,
        "last_success_at": ai_status.last_success_at.isoformat() if ai_status.last_success_at else None,
        "last_error_at": ai_status.last_error_at.isoformat() if ai_status.last_error_at else None,
        "last_error": ai_status.last_error,
        "fallback_enabled": ai_status.fallback_enabled,
        "fallback_provider": ai_status.fallback_provider,
        "fallback_model": ai_status.fallback_model,
        "fallback_available": ai_status.fallback_available,
        "extraction_telemetry": {
            "total_attempts": total_attempts,
            "fallback_attempts": fallback_attempts,
            "fallback_successes": fallback_successes,
            "failure_categories": {str(cat): count for cat, count in failed_categories_rows},
        },
        "telemetry": get_ai_metrics(),
    }


@router.get("/invoices")
def admin_invoice_monitoring(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    del user
    # Privacy-first: do NOT expose full invoice contents or PII by default.
    invoices = list(db.scalars(select(Invoice).order_by(Invoice.created_at.desc()).limit(100)))
    return [
        {
            "id": str(inv.id),
            "merchant_id": str(inv.merchant_id),
            "content_type": inv.content_type,
            "file_size_bytes": inv.file_size,
            "extraction_status": inv.status,
            "confirmed": inv.confirmed_at is not None,
            "failure_reason": inv.rejection_reason,
            "created_at": inv.created_at.isoformat(),
        }
        for inv in invoices
    ]


@router.get("/catalogue")
def admin_catalogue_monitoring(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    del user
    products = list(db.scalars(select(InsuranceProduct).order_by(InsuranceProduct.product_code.asc())))
    result: list[dict[str, object]] = []
    for prod in products:
        versions = list(
            db.scalars(
                select(InsuranceProductVersion).where(InsuranceProductVersion.product_id == prod.id)
            )
        )
        latest = versions[0] if versions else None
        result.append(
            {
                "id": str(prod.id),
                "code": prod.product_code,
                "name": latest.name if latest else prod.product_code,
                "description": latest.description if latest else "",
                "is_active": prod.active,
                "version_count": len(versions),
                "demo_only": True,
            }
        )
    return result


@router.get("/quotes")
def admin_quote_monitoring(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    del user
    quotes = list(db.scalars(select(QuotePreview).order_by(QuotePreview.created_at.desc()).limit(100)))
    return [
        {
            "id": str(q.id),
            "merchant_id": str(q.merchant_id),
            "status": q.status,
            "rule_version": q.rule_version,
            "calculation_version": q.calculation_version,
            "eligibility_status": q.eligibility_snapshot.get("status")
            if isinstance(q.eligibility_snapshot, dict)
            else None,
            "indicative_premium": q.premium_snapshot.get("final_indicative_premium")
            if isinstance(q.premium_snapshot, dict)
            else None,
            "non_binding": True,
            "created_at": q.created_at.isoformat(),
        }
        for q in quotes
    ]


@router.get("/audit-logs")
def admin_audit_logs(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    del user
    merchant_logs = list(
        db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(50))
    )
    platform_logs = list(
        db.scalars(select(PlatformAuditLog).order_by(PlatformAuditLog.created_at.desc()).limit(50))
    )
    combined = [
        {
            "id": str(item.id),
            "source": "merchant_audit",
            "actor_auth_user_id": str(item.actor_auth_user_id),
            "action": item.action,
            "entity_type": item.entity_type,
            "created_at": item.created_at.isoformat(),
        }
        for item in merchant_logs
    ] + [
        {
            "id": str(item.id),
            "source": "platform_audit",
            "actor_auth_user_id": str(item.actor_auth_user_id),
            "action": item.action,
            "entity_type": item.entity_type,
            "created_at": item.created_at.isoformat(),
        }
        for item in platform_logs
    ]
    combined.sort(key=lambda row: row["created_at"], reverse=True)
    return combined[:75]


@router.get("/settings")
def admin_system_settings(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
) -> dict[str, object]:
    del user
    settings = get_settings()
    ai_status = AIService(settings).get_status()
    return {
        "app_name": settings.app_name,
        "app_env": settings.app_env,
        "log_level": settings.log_level,
        "ai_mode": settings.resolved_ai_mode,
        "ai_provider": ai_status.provider,
        "ai_available": ai_status.available,
        "invoice_storage_provider": settings.invoice_storage_provider,
        "dev_auth_enabled": settings.dev_auth_enabled,
        "api_rate_limit_per_minute": settings.api_rate_limit_per_minute,
        "auth_rate_limit_per_minute": settings.auth_rate_limit_per_minute,
        "metrics_enabled": settings.metrics_enabled,
        "secrets_exposed": False,
    }


@router.post("/ai-summary")
def admin_generate_ai_summary(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    overview = admin_overview(user=user, db=db)
    try:
        summary, meta = AIService(get_settings()).admin_operational_summary(overview)
    except AIUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "ai_unavailable",
                "message": "AI processing is temporarily unavailable. Operational metrics remain accessible.",
                "reason": str(exc),
            },
        ) from exc

    db.add(
        PlatformAuditLog(
            actor_auth_user_id=user.id,
            actor_role="ADMIN",
            action="admin.ai_summary_generated",
            entity_type="ai_summary",
            entity_id=None,
            details={"provider": meta.provider, "is_simulated": meta.is_simulated},
        )
    )
    db.commit()
    return {
        "operational_summary": summary.operational_summary,
        "key_observations": summary.key_observations,
        "recommended_checks": summary.recommended_checks,
        "disclaimer": summary.disclaimer,
        "ai_generated": True,
        "is_simulated": meta.is_simulated,
        "provider": meta.provider,
        "model": meta.model,
    }


@router.get("/ai-evaluation")
def admin_ai_evaluation(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.services.ai_evaluation import run_synthetic_evaluation

    report = run_synthetic_evaluation()
    db.add(
        PlatformAuditLog(
            actor_auth_user_id=user.id,
            actor_role="ADMIN",
            action="admin.ai_evaluation_viewed",
            entity_type="ai_evaluation",
            entity_id=None,
            details={
                "dataset": report["evaluation_dataset"],
                "passed_cases": report["passed_cases"],
                "total_cases": report["total_cases"],
            },
        )
    )
    db.commit()
    return report


@router.get("/feedback-summary")
def admin_feedback_summary(
    user: AuthenticatedUser = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    del user
    rows = list(db.scalars(select(MerchantFeedback)).all())
    ratings = [r.usefulness_rating for r in rows if r.usefulness_rating is not None]
    irrelevant_count = sum(
        1 for r in rows if r.feedback_type == "irrelevant_report" or r.is_relevant is False
    )
    challenge_counts: dict[str, int] = {}
    awareness_counts: dict[str, int] = {}
    for r in rows:
        for ch in r.operational_challenges or []:
            challenge_counts[ch] = challenge_counts.get(ch, 0) + 1
        if r.insurance_awareness:
            awareness_counts[r.insurance_awareness] = awareness_counts.get(r.insurance_awareness, 0) + 1
    return {
        "total_submissions": len(rows),
        "discovery_surveys": sum(1 for r in rows if r.feedback_type == "discovery_survey"),
        "recommendation_ratings": len(ratings),
        "avg_usefulness_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "irrelevant_reports": irrelevant_count,
        "top_operational_challenges": challenge_counts,
        "awareness_breakdown": awareness_counts,
        "note": "Aggregated prototype merchant feedback only; does not represent field-study statistics unless recorded from real interviews.",
    }
