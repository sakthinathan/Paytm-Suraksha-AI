import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.models import (
    AuditLog,
    EligibilityRuleVersion,
    InsuranceProduct,
    InsuranceProductVersion,
    Invoice,
    InvoiceExtraction,
    Merchant,
    PaymentEvent,
    QuoteDecision,
    QuotePreview,
    RiskEvent,
)
from app.schemas.consent import ConsentType
from app.schemas.insurance import (
    EligibilityDecisionRead,
    EligibilityEvaluateInput,
    EligibilityReason,
    EligibilityStatus,
    IndicativePremium,
    InsuranceProductRead,
    QuotePreviewRead,
    QuoteStatus,
    RestockingSignalRead,
)
from app.schemas.invoices import InvoiceDocumentData
from app.services.consent_service import ConsentRequiredError, assert_active_consent
from app.services.eligibility.pricing import calculate_indicative_premium
from app.services.eligibility.rules import evaluate_rules

logger = logging.getLogger(__name__)


class InsuranceConsentRequiredError(Exception):
    def __init__(self, consent_types: list[str]):
        self.consent_types = consent_types
        super().__init__("Required insurance consent is not active")


class InsuranceNotFoundError(Exception):
    def __init__(self, entity_type: str = "insurance_resource", entity_id: uuid.UUID | None = None):
        self.entity_type = entity_type
        self.entity_id = entity_id
        super().__init__("Insurance resource not found")


class InsuranceConflictError(Exception):
    pass


class InsuranceConfigurationError(Exception):
    pass


def require_insurance_consents(
    db: Session, merchant: Merchant, *, read_event: bool = False
) -> None:
    required = [ConsentType.INSURANCE_OFFER_NOTIFICATIONS, ConsentType.INVOICE_PROCESSING]
    if read_event:
        required.extend([ConsentType.PAYMENT_EVENT_PROCESSING, ConsentType.RESTOCKING_DETECTION])
    missing: list[str] = []
    for consent_type in required:
        try:
            assert_active_consent(db, merchant, consent_type)
        except ConsentRequiredError:
            missing.append(consent_type.value)
    if missing:
        raise InsuranceConsentRequiredError(missing)


def require_event_consents(db: Session, merchant: Merchant) -> None:
    required = [ConsentType.PAYMENT_EVENT_PROCESSING, ConsentType.RESTOCKING_DETECTION]
    missing: list[str] = []
    for consent_type in required:
        try:
            assert_active_consent(db, merchant, consent_type)
        except ConsentRequiredError:
            missing.append(consent_type.value)
    if missing:
        raise InsuranceConsentRequiredError(missing)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _latest_product_version(db: Session, product_id: uuid.UUID) -> InsuranceProductVersion | None:
    versions = db.scalars(
        select(InsuranceProductVersion)
        .where(InsuranceProductVersion.product_id == product_id)
        .order_by(
            InsuranceProductVersion.effective_from.desc(), InsuranceProductVersion.created_at.desc()
        )
    ).all()
    now = datetime.now(UTC)
    for version in versions:
        if (
            version.active
            and _utc(version.effective_from) <= now
            and (version.effective_until is None or _utc(version.effective_until) >= now)
        ):
            return version
    return versions[0] if versions else None


def _is_current(product: InsuranceProduct, version: InsuranceProductVersion, now: datetime) -> bool:
    start = _utc(version.effective_from)
    end = _utc(version.effective_until) if version.effective_until else None
    return product.active and version.active and start <= now and (end is None or end >= now)


def _product_read(
    product: InsuranceProduct, version: InsuranceProductVersion, now: datetime
) -> InsuranceProductRead:
    return InsuranceProductRead(
        product_id=product.id,
        product_version_id=version.id,
        product_code=product.product_code,
        version=version.version,
        name=version.name,
        description=version.description,
        category=version.category,
        demo_status=version.demo_status,
        coverage_description=version.coverage_description,
        covered_risks=version.covered_risks,
        exclusions=version.exclusions,
        sum_insured_min=version.sum_insured_min,
        sum_insured_max=version.sum_insured_max,
        deductible=version.deductible,
        eligibility_configuration=version.eligibility_configuration,
        premium_configuration=version.premium_configuration,
        effective_from=version.effective_from,
        effective_until=version.effective_until,
        active=product.active and version.active,
        is_current=_is_current(product, version, now),
    )


def catalogue_products(db: Session) -> list[InsuranceProductRead]:
    now = datetime.now(UTC)
    products = db.scalars(select(InsuranceProduct).order_by(InsuranceProduct.product_code)).all()
    result = []
    for product in products:
        version = _latest_product_version(db, product.id)
        if version is not None and _is_current(product, version, now):
            result.append(_product_read(product, version, now))
    return result


def product_detail(db: Session, product_id: uuid.UUID) -> InsuranceProductRead:
    product = db.get(InsuranceProduct, product_id)
    if product is None:
        raise InsuranceNotFoundError("insurance_product", product_id)
    version = _latest_product_version(db, product.id)
    if version is None:
        raise InsuranceNotFoundError("insurance_product", product_id)
    return _product_read(product, version, datetime.now(UTC))


def _product_data(product: InsuranceProduct, version: InsuranceProductVersion) -> dict[str, Any]:
    return {
        "product_id": str(product.id),
        "product_code": product.product_code,
        "product_version_id": str(version.id),
        "version": version.version,
        "name": version.name,
        "description": version.description,
        "category": version.category,
        "demo_status": version.demo_status,
        "coverage_description": version.coverage_description,
        "covered_risks": version.covered_risks,
        "exclusions": version.exclusions,
        "sum_insured_min": str(version.sum_insured_min),
        "sum_insured_max": str(version.sum_insured_max),
        "deductible": str(version.deductible),
        "eligibility_configuration": version.eligibility_configuration,
        "premium_configuration": version.premium_configuration,
        "effective_from": _utc(version.effective_from).isoformat(),
        "effective_until": _utc(version.effective_until).isoformat()
        if version.effective_until
        else None,
        "active": product.active and version.active,
    }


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
            details=details,
        )
    )


def audit_catalogue_read(
    db: Session, user: AuthenticatedUser, merchant: Merchant, count: int
) -> None:
    _audit(
        db,
        user,
        merchant,
        "insurance.catalogue_read",
        "insurance_catalogue",
        uuid.UUID(int=0),
        {"product_count": count},
    )
    db.commit()


def audit_signal_read(db: Session, user: AuthenticatedUser, merchant: Merchant, count: int) -> None:
    _audit(
        db,
        user,
        merchant,
        "insurance.signals_read",
        "restocking_signal_list",
        uuid.UUID(int=0),
        {"signal_count": count},
    )
    db.commit()


def audit_blocked_attempt(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    action: str,
    entity_id: uuid.UUID | None,
) -> None:
    _audit(
        db,
        user,
        merchant,
        "insurance.consent_blocked",
        "insurance_request",
        entity_id or uuid.UUID(int=0),
        {"operation": action},
    )
    db.commit()


def audit_access_denied(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    operation: str,
    error: InsuranceNotFoundError,
) -> None:
    _audit(
        db,
        user,
        merchant,
        "insurance.access_denied",
        error.entity_type,
        error.entity_id or uuid.UUID(int=0),
        {"operation": operation},
    )
    db.commit()


def restocking_signals(db: Session, merchant: Merchant) -> list[RestockingSignalRead]:
    rows = db.execute(
        select(RiskEvent, PaymentEvent)
        .join(PaymentEvent, PaymentEvent.id == RiskEvent.payment_event_id)
        .where(
            RiskEvent.merchant_id == merchant.id,
            PaymentEvent.merchant_id == merchant.id,
            RiskEvent.decision == "POTENTIAL_RESTOCKING",
            RiskEvent.eligible.is_(True),
            PaymentEvent.event_type == "supplier_payment",
            PaymentEvent.currency == "INR",
            PaymentEvent.category.in_(["inventory_restock", "inventory_purchase"]),
        )
        .order_by(RiskEvent.evaluated_at.desc())
        .limit(50)
    ).all()
    return [
        RestockingSignalRead(
            risk_event_id=risk.id,
            payment_event_id=event.id,
            category=event.category,
            amount=event.amount,
            currency=event.currency,
            event_time=event.event_time,
            evaluated_at=risk.evaluated_at,
        )
        for risk, event in rows
    ]


def _load_confirmed_invoice(
    db: Session, merchant: Merchant, invoice_id: uuid.UUID
) -> tuple[Invoice, InvoiceExtraction | None, InvoiceDocumentData | None]:
    invoice = db.scalar(
        select(Invoice).where(
            Invoice.id == invoice_id,
            Invoice.merchant_id == merchant.id,
            Invoice.status != "DELETED",
            Invoice.deleted_at.is_(None),
        )
    )
    if invoice is None:
        raise InsuranceNotFoundError("invoice", invoice_id)
    extraction = db.scalar(
        select(InvoiceExtraction)
        .where(InvoiceExtraction.invoice_id == invoice.id)
        .order_by(InvoiceExtraction.extraction_version.desc())
        .limit(1)
    )
    data = None
    if extraction and extraction.reviewed_output:
        data = InvoiceDocumentData.model_validate(extraction.reviewed_output)
    if invoice.confirmed_header and data:
        data.header = type(data.header).model_validate(invoice.confirmed_header)
    return invoice, extraction, data


def _request_snapshot(payload: EligibilityEvaluateInput) -> dict[str, str | None]:
    return {
        "product_id": str(payload.product_id),
        "invoice_id": str(payload.invoice_id),
        "sum_insured": format(payload.sum_insured, "f"),
        "risk_event_id": str(payload.risk_event_id) if payload.risk_event_id else None,
    }


def _decision_read(decision: QuoteDecision) -> EligibilityDecisionRead:
    premium = (
        IndicativePremium.model_validate(decision.premium_snapshot)
        if decision.premium_snapshot
        else None
    )
    snapshot = decision.eligibility_snapshot
    return EligibilityDecisionRead(
        decision_id=decision.id,
        product_id=decision.product_id,
        product_version=snapshot["product_version"],
        invoice_id=decision.invoice_id,
        invoice_version=snapshot["invoice_version"],
        risk_event_id=decision.risk_event_id,
        status=EligibilityStatus(decision.eligibility_status),
        reasons=[EligibilityReason.model_validate(item) for item in decision.reason_codes],
        rule_version=decision.rule_version,
        calculation_version=decision.calculation_version,
        sum_insured=decision.requested_sum_insured,
        premium=premium,
        created_at=decision.created_at,
    )


def _preview_read(preview: QuotePreview) -> QuotePreviewRead:
    premium = (
        IndicativePremium.model_validate(preview.premium_snapshot)
        if preview.premium_snapshot
        else None
    )
    return QuotePreviewRead(
        quote_id=preview.id,
        decision_id=preview.decision_id,
        product=preview.product_snapshot,
        invoice=preview.invoice_snapshot,
        eligibility=preview.eligibility_snapshot,
        premium=premium,
        rule_version=preview.rule_version,
        calculation_version=preview.calculation_version,
        status=QuoteStatus(preview.status),
        expires_at=preview.expires_at,
        dismissed_at=preview.dismissed_at,
        created_at=preview.created_at,
        updated_at=preview.updated_at,
    )


def _build_decision(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    payload: EligibilityEvaluateInput,
    idempotency_key: str,
    *,
    commit: bool,
) -> QuoteDecision:
    product = db.get(InsuranceProduct, payload.product_id)
    if product is None:
        raise InsuranceNotFoundError("insurance_product", payload.product_id)
    version = _latest_product_version(db, product.id)
    if version is None:
        raise InsuranceConfigurationError("Demo catalogue product has no version")
    current = _is_current(product, version, datetime.now(UTC))
    rule = db.scalar(
        select(EligibilityRuleVersion)
        .where(
            EligibilityRuleVersion.product_version_id == version.id,
            EligibilityRuleVersion.active.is_(True),
        )
        .order_by(EligibilityRuleVersion.created_at.desc())
        .limit(1)
    )
    if rule is None:
        raise InsuranceConfigurationError("No active eligibility rule is configured")

    invoice, extraction, data = _load_confirmed_invoice(db, merchant, payload.invoice_id)
    confirmed_data = data
    if data is None:
        data = InvoiceDocumentData()
    event_qualified = False
    if payload.risk_event_id:
        row = db.execute(
            select(RiskEvent, PaymentEvent)
            .join(PaymentEvent, PaymentEvent.id == RiskEvent.payment_event_id)
            .where(
                RiskEvent.id == payload.risk_event_id,
                RiskEvent.merchant_id == merchant.id,
                PaymentEvent.merchant_id == merchant.id,
            )
        ).first()
        if row is None:
            raise InsuranceNotFoundError("risk_event", payload.risk_event_id)
        risk, event = row
        event_qualified = (
            risk.decision == "POTENTIAL_RESTOCKING"
            and risk.eligible
            and event.event_type == "supplier_payment"
            and event.currency == "INR"
            and event.category in {"inventory_restock", "inventory_purchase"}
        )
    evaluated_today = datetime.now(UTC).date()
    max_age_days = int(rule.configuration.get("max_invoice_age_days", 120))
    logger.info(
        "eligibility_date_evaluated",
        extra={
            "product_id": str(product.id),
            "invoice_id": str(invoice.id),
            "extraction_version": extraction.extraction_version if extraction else None,
            "invoice_date": data.header.invoice_date.isoformat()
            if data.header.invoice_date
            else None,
            "evaluated_today_utc": evaluated_today.isoformat(),
            "max_invoice_age_days": max_age_days,
        },
    )
    status, reasons = evaluate_rules(
        merchant_active=merchant.status == "active",
        product_current=current,
        invoice_confirmed=(
            invoice.status == "CONFIRMED" and confirmed_data is not None and extraction is not None
        ),
        invoice=data,
        sum_insured=payload.sum_insured,
        sum_insured_min=Decimal(version.sum_insured_min),
        sum_insured_max=Decimal(version.sum_insured_max),
        configuration=rule.configuration,
        risk_event_required=bool(rule.configuration.get("requires_restocking_signal", False)),
        risk_event_supplied=payload.risk_event_id is not None,
        risk_event_qualified=event_qualified,
        today=evaluated_today,
    )
    premium = None
    calculation_version = None
    if status == EligibilityStatus.ELIGIBLE:
        try:
            premium = calculate_indicative_premium(
                sum_insured=payload.sum_insured,
                category=data.header.purchase_category.value,
                configuration=version.premium_configuration,
            )
            calculation_version = premium.calculation_version
        except ValueError as exc:
            raise InsuranceConfigurationError(
                "Indicative premium configuration is unavailable"
            ) from exc

    now = datetime.now(UTC)
    invoice_snapshot = {
        "invoice_id": str(invoice.id),
        "invoice_version": extraction.extraction_version if extraction else 0,
        "confirmed_at": _utc(invoice.confirmed_at).isoformat() if invoice.confirmed_at else None,
        "supplier_name": data.header.supplier_name,
        "invoice_number": data.header.invoice_number,
        "invoice_date": data.header.invoice_date.isoformat() if data.header.invoice_date else None,
        "currency": data.header.currency,
        "purchase_category": data.header.purchase_category.value
        if data.header.purchase_category
        else None,
        "total_amount": str(data.header.total_amount)
        if data.header.total_amount is not None
        else None,
    }
    eligibility_snapshot = {
        "request": _request_snapshot(payload),
        "status": status.value,
        "reasons": [item.model_dump(mode="json") for item in reasons],
        "product_version": version.version,
        "invoice_version": extraction.extraction_version if extraction else 0,
        "invoice": invoice_snapshot,
        "product": _product_data(product, version),
        "evaluated_at": now.isoformat(),
    }
    decision = QuoteDecision(
        id=uuid.uuid4(),
        merchant_id=merchant.id,
        product_id=product.id,
        product_version_id=version.id,
        invoice_id=invoice.id,
        invoice_extraction_id=extraction.id if extraction else None,
        risk_event_id=payload.risk_event_id,
        eligibility_status=status.value,
        reason_codes=[item.model_dump(mode="json") for item in reasons],
        eligibility_snapshot=eligibility_snapshot,
        rule_version=rule.rule_version,
        calculation_version=calculation_version,
        requested_sum_insured=payload.sum_insured,
        premium_snapshot=premium.model_dump(mode="json") if premium else None,
        idempotency_key=idempotency_key,
    )
    db.add(decision)
    db.flush()
    _audit(
        db,
        user,
        merchant,
        "insurance.eligibility_evaluated",
        "quote_decision",
        decision.id,
        {
            "product_code": product.product_code,
            "product_version": version.version,
            "status": status.value,
            "rule_version": rule.rule_version,
        },
    )
    if commit:
        db.commit()
        db.refresh(decision)
    return decision


def evaluate_eligibility(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    payload: EligibilityEvaluateInput,
    idempotency_key: str,
) -> EligibilityDecisionRead:
    require_insurance_consents(db, merchant, read_event=payload.risk_event_id is not None)
    previous = db.scalar(
        select(QuoteDecision).where(
            QuoteDecision.merchant_id == merchant.id,
            QuoteDecision.idempotency_key == idempotency_key,
        )
    )
    if previous:
        if previous.eligibility_snapshot.get("request") != _request_snapshot(payload):
            raise InsuranceConflictError("Idempotency-Key was already used with different inputs")
        return _decision_read(previous)
    decision = _build_decision(db, user, merchant, payload, idempotency_key, commit=True)
    return _decision_read(decision)


def create_quote_preview(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    payload: EligibilityEvaluateInput,
    idempotency_key: str,
) -> QuotePreviewRead:
    require_insurance_consents(db, merchant, read_event=payload.risk_event_id is not None)
    existing = db.scalar(
        select(QuotePreview).where(
            QuotePreview.merchant_id == merchant.id,
            QuotePreview.idempotency_key == idempotency_key,
        )
    )
    if existing:
        if existing.eligibility_snapshot.get("request") != _request_snapshot(payload):
            raise InsuranceConflictError("Idempotency-Key was already used with different inputs")
        return _preview_read(existing)
    decision_key = "preview-" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:58]
    decision = _build_decision(db, user, merchant, payload, decision_key, commit=False)
    snapshot = decision.eligibility_snapshot
    preview = QuotePreview(
        id=uuid.uuid4(),
        merchant_id=merchant.id,
        decision_id=decision.id,
        product_snapshot=snapshot["product"],
        invoice_snapshot=snapshot["invoice"],
        eligibility_snapshot=snapshot,
        premium_snapshot=decision.premium_snapshot,
        rule_version=decision.rule_version,
        calculation_version=decision.calculation_version,
        status="PREVIEWED",
        idempotency_key=idempotency_key,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    db.add(preview)
    db.flush()
    _audit(
        db,
        user,
        merchant,
        "insurance.quote_preview_created",
        "quote_preview",
        preview.id,
        {
            "eligibility_status": decision.eligibility_status,
            "product_version": snapshot["product_version"],
        },
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(QuotePreview).where(
                QuotePreview.merchant_id == merchant.id,
                QuotePreview.idempotency_key == idempotency_key,
            )
        )
        if existing and existing.eligibility_snapshot.get("request") == _request_snapshot(payload):
            return _preview_read(existing)
        raise InsuranceConflictError("Idempotency-Key conflicted with another quote request")
    db.refresh(preview)
    return _preview_read(preview)


def list_quote_previews(db: Session, merchant: Merchant, limit: int = 50) -> list[QuotePreviewRead]:
    records = db.scalars(
        select(QuotePreview)
        .where(QuotePreview.merchant_id == merchant.id)
        .order_by(QuotePreview.created_at.desc())
        .limit(limit)
    ).all()
    return [_preview_read(record) for record in records]


def get_quote_preview(db: Session, merchant: Merchant, quote_id: uuid.UUID) -> QuotePreviewRead:
    quote = db.scalar(
        select(QuotePreview).where(
            QuotePreview.id == quote_id,
            QuotePreview.merchant_id == merchant.id,
        )
    )
    if quote is None:
        raise InsuranceNotFoundError("quote_preview", quote_id)
    return _preview_read(quote)


def update_quote_status(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    quote_id: uuid.UUID,
    action: str,
) -> QuotePreviewRead:
    quote = db.scalar(
        select(QuotePreview).where(
            QuotePreview.id == quote_id,
            QuotePreview.merchant_id == merchant.id,
        )
    )
    if quote is None:
        raise InsuranceNotFoundError("quote_preview", quote_id)
    if quote.status == "DISMISSED":
        raise InsuranceConflictError("A dismissed quote preview cannot be changed")
    now = datetime.now(UTC)
    if action == "dismiss":
        quote.status = "DISMISSED"
        quote.dismissed_at = now
        audit_action = "insurance.quote_dismissed"
    elif action == "save":
        quote.status = "SAVED"
        audit_action = "insurance.quote_saved"
    else:
        raise InsuranceConflictError("Unsupported quote action")
    quote.updated_at = now
    _audit(db, user, merchant, audit_action, "quote_preview", quote.id, {"status": quote.status})
    db.commit()
    db.refresh(quote)
    return _preview_read(quote)
