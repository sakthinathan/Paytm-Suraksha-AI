import hashlib
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.core.config import get_settings
from app.models import (
    AuditLog,
    Consent,
    Invoice,
    InvoiceExtraction,
    InvoiceExtractionAttempt,
    InvoiceItem,
    Merchant,
)
from app.schemas.consent import ConsentType, is_multi_provider_consent_version
from app.schemas.invoices import (
    ExtractionAttemptRead,
    ExtractionMetadata,
    InvoiceDeletionResult,
    InvoiceDocumentData,
    InvoiceExtractionView,
    InvoiceRead,
    InvoiceRetentionPolicyRead,
    InvoiceStatus,
    InvoiceValidation,
    ReconciliationDifference,
    RetentionPolicyRule,
)
from app.schemas.invoices import InvoiceLineItem as InvoiceItemSchema
from app.services.consent_service import ConsentRequiredError, get_active_consent
from app.services.invoices.extraction_service import extract_invoice
from app.services.invoices.providers.base import (
    ExtractionAttemptRecord,
    InvoiceExtractionProvider,
    ProviderError,
)
from app.services.invoices.providers.orchestrator import ALL_PROVIDERS_FAILED_MESSAGE
from app.services.invoices.storage import StorageError, get_invoice_storage
from app.services.invoices.validation import validate_invoice
from app.services.merchant_service import lock_merchant_for_user


class InvoiceConflictError(Exception):
    pass


class InvoiceConsentRequiredError(Exception):
    pass


class InvoiceInputError(Exception):
    pass


class InvoiceNotFoundError(Exception):
    pass


logger = logging.getLogger(__name__)
MAX_DISPLAY_NAME = 255
SAFE_NAME = re.compile(r"[^\w .()\-]+", re.UNICODE)


def require_invoice_consent(db: Session, merchant: Merchant) -> Consent:
    try:
        return get_active_consent(db, merchant, ConsentType.INVOICE_PROCESSING)
    except ConsentRequiredError as exc:
        raise InvoiceConsentRequiredError from exc


def record_blocked_attempt(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    entity_id: uuid.UUID,
    operation: str,
) -> None:
    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor_auth_user_id=user.id,
            action="invoice.processing_blocked",
            entity_type="invoice",
            entity_id=entity_id,
            details={"operation": operation, "reason": "INVOICE_PROCESSING_CONSENT_REQUIRED"},
        )
    )
    db.commit()


def _audit(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    invoice_id: uuid.UUID,
    action: str,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            merchant_id=merchant.id,
            actor_auth_user_id=user.id,
            action=action,
            entity_type="invoice",
            entity_id=invoice_id,
            details=details or {},
        )
    )


def _display_filename(filename: str | None) -> str:
    raw = (filename or "invoice").replace("\\", "/").split("/")[-1]
    safe = SAFE_NAME.sub("_", raw).strip(" .") or "invoice"
    return safe[:MAX_DISPLAY_NAME]


def validate_invoice_file(content: bytes, filename: str | None, settings=None) -> tuple[str, str]:
    settings = settings or get_settings()
    if not content:
        raise InvoiceInputError("Invoice file is empty")
    if len(content) > settings.invoice_max_file_size_bytes:
        raise InvoiceInputError("Invoice file exceeds the configured size limit")
    name = _display_filename(filename).lower()
    if content.startswith(b"%PDF-"):
        content_type, suffix = "application/pdf", ".pdf"
    elif content.startswith(b"\xff\xd8\xff"):
        content_type, suffix = "image/jpeg", ".jpg"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        content_type, suffix = "image/png", ".png"
    else:
        raise InvoiceInputError("Unsupported or malformed file signature")
    if not name.endswith(
        {"application/pdf": ".pdf", "image/jpeg": (".jpg", ".jpeg"), "image/png": ".png"}[
            content_type
        ]
    ):
        raise InvoiceInputError("Filename extension does not match the actual file format")
    try:
        if content_type == "application/pdf":
            from io import BytesIO

            from pypdf import PdfReader

            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise InvoiceInputError("Encrypted PDF files are not supported")
            page_count = len(reader.pages)
            if page_count < 1:
                raise InvoiceInputError("PDF contains no pages")
            if page_count > settings.invoice_max_pdf_pages:
                raise InvoiceInputError("PDF exceeds the configured page limit")
        else:
            from io import BytesIO

            from PIL import Image

            Image.MAX_IMAGE_PIXELS = 50_000_000
            with Image.open(BytesIO(content)) as image:
                expected = "JPEG" if content_type == "image/jpeg" else "PNG"
                if image.format != expected or image.width < 1 or image.height < 1:
                    raise InvoiceInputError("Image file is malformed or mismatched")
                image.verify()
    except InvoiceInputError:
        raise
    except Exception as exc:
        raise InvoiceInputError("Invoice file is malformed or unreadable") from exc
    return content_type, suffix


def upload_invoice(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    filename: str | None,
    content: bytes,
    settings=None,
) -> tuple[Invoice, bool]:
    settings = settings or get_settings()
    require_invoice_consent(db, merchant)
    content_type, suffix = validate_invoice_file(content, filename, settings)
    file_hash = hashlib.sha256(content).hexdigest()
    existing = db.scalar(
        select(Invoice).where(Invoice.merchant_id == merchant.id, Invoice.file_sha256 == file_hash)
    )
    if existing:
        db.rollback()
        return existing, True

    invoice_id = uuid.uuid4()
    object_path = f"{merchant.id}/{invoice_id}{suffix}"
    storage = get_invoice_storage(settings)
    try:
        storage.upload(object_path, content, content_type)
    except StorageError as exc:
        db.rollback()
        raise InvoiceInputError("Private invoice storage is unavailable") from exc
    now = datetime.now(UTC)
    invoice = Invoice(
        id=invoice_id,
        merchant_id=merchant.id,
        original_filename=_display_filename(filename),
        storage_provider=storage.provider,
        storage_path=object_path,
        content_type=content_type,
        file_size=len(content),
        file_sha256=file_hash,
        status=InvoiceStatus.UPLOADED.value,
        uploaded_at=now,
        retention_category="unconfirmed_invoice",
        retention_reason="Platform invoice processing and merchant review",
        retention_review_at=now + timedelta(days=settings.invoice_retention_days_unconfirmed),
    )
    db.add(invoice)
    _audit(
        db,
        user,
        merchant,
        invoice_id,
        "invoice.uploaded",
        {"file_size": len(content), "content_type": content_type},
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(object_path)
        duplicate = db.scalar(
            select(Invoice).where(
                Invoice.merchant_id == merchant.id, Invoice.file_sha256 == file_hash
            )
        )
        if duplicate:
            return duplicate, True
        raise
    db.refresh(invoice)
    return invoice, False


def get_owned_invoice(db: Session, merchant: Merchant, invoice_id: uuid.UUID) -> Invoice:
    invoice = db.scalar(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.merchant_id == merchant.id)
    )
    if invoice is None:
        raise InvoiceNotFoundError
    return invoice


def list_invoices(db: Session, merchant: Merchant, limit: int = 50) -> list[Invoice]:
    return list(
        db.scalars(
            select(Invoice)
            .where(
                Invoice.merchant_id == merchant.id,
                Invoice.status != InvoiceStatus.DELETED.value,
                Invoice.deleted_at.is_(None),
            )
            .order_by(Invoice.uploaded_at.desc())
            .limit(limit)
        ).all()
    )


def latest_extraction(db: Session, invoice_id: uuid.UUID) -> InvoiceExtraction | None:
    return db.scalar(
        select(InvoiceExtraction)
        .where(InvoiceExtraction.invoice_id == invoice_id)
        .order_by(InvoiceExtraction.extraction_version.desc())
        .limit(1)
    )


def extraction_history(db: Session, invoice_id: uuid.UUID) -> list[InvoiceExtraction]:
    return list(
        db.scalars(
            select(InvoiceExtraction)
            .where(InvoiceExtraction.invoice_id == invoice_id)
            .order_by(InvoiceExtraction.extraction_version.desc())
        ).all()
    )


def extraction_attempts_history(db: Session, invoice_id: uuid.UUID) -> list[InvoiceExtractionAttempt]:
    return list(
        db.scalars(
            select(InvoiceExtractionAttempt)
            .where(InvoiceExtractionAttempt.invoice_id == invoice_id)
            .order_by(InvoiceExtractionAttempt.started_at.desc(), InvoiceExtractionAttempt.attempt_number.desc())
        ).all()
    )


def _persist_attempts(
    db: Session,
    invoice_id: uuid.UUID,
    attempts: tuple[ExtractionAttemptRecord, ...],
    *,
    extraction_id: uuid.UUID | None,
    extraction_version: int | None,
) -> None:
    for attempt in attempts:
        db.add(
            InvoiceExtractionAttempt(
                invoice_id=invoice_id,
                extraction_id=extraction_id,
                extraction_version=extraction_version,
                provider=attempt.provider,
                model=attempt.model,
                attempt_number=attempt.attempt_number,
                is_fallback=attempt.is_fallback,
                started_at=attempt.started_at,
                completed_at=attempt.completed_at,
                status=attempt.status,
                error_category=attempt.error_category,
                validation_status=attempt.validation_status,
                response_id=attempt.response_id,
                consent_text_version=attempt.consent_text_version,
            )
        )


def _make_extraction_view(extraction: InvoiceExtraction) -> InvoiceExtractionView:
    raw = InvoiceDocumentData.model_validate(extraction.raw_structured_output)
    reviewed = (
        InvoiceDocumentData.model_validate(extraction.reviewed_output)
        if extraction.reviewed_output
        else None
    )
    if reviewed is not None:
        validation_data = extraction.reviewed_validation
        if validation_data is None or (
            "CURRENCY_FORMAT_INVALID" in (validation_data.get("errors") or [])
            and reviewed.header.currency is not None
            and re.fullmatch(r"[A-Z]{3}", reviewed.header.currency)
        ):
            validation = validate_invoice(reviewed)
        else:
            differences = [
                ReconciliationDifference.model_validate(value)
                for value in (validation_data.get("differences") or [])
            ]
            validation = InvoiceValidation(
                status=validation_data.get("status", "VALID"),
                errors=validation_data.get("errors", []),
                warnings=validation_data.get("warnings", []),
                differences=differences,
            )
    else:
        if (
            "CURRENCY_FORMAT_INVALID" in (extraction.validation_errors or [])
            and raw.header.currency is not None
            and re.fullmatch(r"[A-Z]{3}", raw.header.currency)
        ):
            validation = validate_invoice(raw)
        else:
            differences = [
                ReconciliationDifference.model_validate(value)
                for value in (extraction.reconciliation_differences or [])
            ]
            validation = InvoiceValidation(
                status=extraction.validation_status,
                errors=extraction.validation_errors,
                warnings=extraction.validation_warnings,
                differences=differences,
            )
    metadata = ExtractionMetadata(
        provider=extraction.provider,
        model=extraction.model,
        extraction_status=extraction.extraction_status,
        primary_provider=extraction.primary_provider or extraction.provider,
        fallback_used=bool(extraction.fallback_used),
        schema_validation_status="PASSED" if extraction.extraction_status == "COMPLETED" else "FAILED",
        overall_confidence=extraction.overall_confidence,
        field_confidence=extraction.field_confidence,
        warnings=extraction.provider_warnings,
        extracted_at=extraction.created_at,
    )
    return InvoiceExtractionView(
        extraction_id=extraction.id,
        extraction_version=extraction.extraction_version,
        provider=extraction.provider,
        primary_provider=extraction.primary_provider or extraction.provider,
        fallback_used=bool(extraction.fallback_used),
        model=extraction.model,
        raw_structured_output=raw,
        reviewed_output=reviewed,
        metadata=metadata,
        validation=validation,
        created_at=extraction.created_at,
    )


def invoice_read(db: Session, invoice: Invoice, include_extraction: bool = True) -> InvoiceRead:
    history = extraction_history(db, invoice.id) if include_extraction else []
    attempts = extraction_attempts_history(db, invoice.id) if include_extraction else []
    extraction = history[0] if history else None
    return InvoiceRead(
        invoice_id=invoice.id,
        merchant_id=invoice.merchant_id,
        original_filename=invoice.original_filename,
        content_type=invoice.content_type,
        file_size=invoice.file_size,
        file_sha256=invoice.file_sha256,
        status=InvoiceStatus(invoice.status),
        uploaded_at=invoice.uploaded_at,
        processed_at=invoice.processed_at,
        confirmed_at=invoice.confirmed_at,
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
        extraction=_make_extraction_view(extraction) if extraction else None,
        extraction_history=[_make_extraction_view(item) for item in history],
        extraction_attempts=[
            ExtractionAttemptRead(
                id=row.id,
                invoice_id=row.invoice_id,
                extraction_id=row.extraction_id,
                extraction_version=row.extraction_version,
                provider=row.provider,
                model=row.model,
                attempt_number=row.attempt_number,
                is_fallback=bool(row.is_fallback),
                started_at=row.started_at,
                completed_at=row.completed_at,
                status=row.status,
                error_category=row.error_category,
                validation_status=row.validation_status,
                response_id=row.response_id,
                consent_text_version=row.consent_text_version,
            )
            for row in attempts
        ],
        confirmed_data=(
            InvoiceDocumentData.model_validate(extraction.reviewed_output)
            if invoice.status == InvoiceStatus.CONFIRMED.value
            and extraction is not None
            and extraction.reviewed_output is not None
            else None
        ),
        retention_category=invoice.retention_category,
        retention_reason=invoice.retention_reason,
        retention_review_at=invoice.retention_review_at,
        legal_hold=bool(invoice.legal_hold),
        legal_hold_reason=invoice.legal_hold_reason,
        legal_hold_set_at=invoice.legal_hold_set_at,
        deleted_at=invoice.deleted_at,
        deletion_reason=invoice.deletion_reason,
    )


def _persist_items(
    db: Session,
    invoice: Invoice,
    extraction: InvoiceExtraction,
    data: InvoiceDocumentData,
) -> None:
    for index, item in enumerate(data.items, start=1):
        db.add(
            InvoiceItem(
                invoice_id=invoice.id,
                extraction_id=extraction.id,
                line_number=index,
                description=item.description,
                hsn_code=item.product_code_or_hsn,
                quantity=item.quantity,
                unit=item.unit,
                unit_price=item.unit_price,
                taxable_amount=item.taxable_amount,
                gst_rate=item.gst_rate,
                gst_amount=item.gst_amount,
                line_total=item.line_total,
                product_category=item.product_category,
                confidence=item.confidence,
            )
        )


def process_invoice(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    invoice: Invoice,
    provider: InvoiceExtractionProvider | None = None,
    settings=None,
    processing_key: str | None = None,
    reprocess: bool = False,
) -> Invoice:
    settings = settings or get_settings()
    active_consent = require_invoice_consent(db, merchant)
    consent_version = active_consent.consent_text_version
    allow_fallback_for_consent = is_multi_provider_consent_version(consent_version)
    if processing_key:
        prior_request = db.scalar(
            select(InvoiceExtraction).where(
                InvoiceExtraction.invoice_id == invoice.id,
                InvoiceExtraction.processing_key == processing_key,
            )
        )
        if prior_request is not None:
            db.rollback()
            return get_owned_invoice(db, merchant, invoice.id)
    if invoice.status == InvoiceStatus.CONFIRMED.value:
        raise InvoiceConflictError("Confirmed invoices cannot be reprocessed")
    if invoice.status == InvoiceStatus.REJECTED.value:
        raise InvoiceConflictError("Rejected invoices cannot be processed")
    if invoice.status == InvoiceStatus.PROCESSING.value:
        raise InvoiceConflictError("Invoice processing is already in progress")
    if invoice.status == InvoiceStatus.REVIEW_REQUIRED.value and not reprocess:
        db.rollback()
        return get_owned_invoice(db, merchant, invoice.id)
    if invoice.status == InvoiceStatus.REVIEW_REQUIRED.value and not processing_key:
        raise InvoiceConflictError("Reprocessing requires a new Idempotency-Key")

    invoice.status = InvoiceStatus.PROCESSING.value
    _audit(db, user, merchant, invoice.id, "invoice.processing_started")
    db.commit()
    try:
        storage = get_invoice_storage(settings)
        content = storage.download(invoice.storage_path)
        if hashlib.sha256(content).hexdigest() != invoice.file_sha256:
            raise ProviderError("Stored invoice integrity check failed")
        data, metadata, validation, attempts = extract_invoice(
            content,
            invoice.content_type,
            provider,
            allow_fallback_for_consent=allow_fallback_for_consent,
            consent_text_version=consent_version,
        )
        locked_merchant = lock_merchant_for_user(db, user.id)
        if locked_merchant is None:
            raise ProviderError("Merchant profile is unavailable")
        require_invoice_consent(db, locked_merchant)
        invoice = get_owned_invoice(db, locked_merchant, invoice.id)
        if invoice.status != InvoiceStatus.PROCESSING.value:
            raise InvoiceConflictError("Invoice processing state changed unexpectedly")
        current_version = (
            db.scalar(
                select(func.max(InvoiceExtraction.extraction_version)).where(
                    InvoiceExtraction.invoice_id == invoice.id
                )
            )
            or 0
        )
        next_version = current_version + 1
        extraction = InvoiceExtraction(
            invoice_id=invoice.id,
            extraction_version=next_version,
            processing_key=processing_key,
            provider=metadata.provider,
            primary_provider=metadata.primary_provider or metadata.provider,
            fallback_used=metadata.fallback_used,
            model=metadata.model,
            raw_structured_output=data.model_dump(mode="json"),
            overall_confidence=metadata.overall_confidence,
            field_confidence=metadata.field_confidence,
            provider_warnings=metadata.warnings[: len(metadata.warnings) - len(validation.warnings)]
            if validation.warnings
            else metadata.warnings,
            extraction_status=metadata.extraction_status,
            validation_status=validation.status,
            validation_errors=validation.errors,
            validation_warnings=validation.warnings,
            reconciliation_differences=[
                item.model_dump(mode="json") for item in validation.differences
            ],
        )
        db.add(extraction)
        db.flush()
        _persist_attempts(
            db,
            invoice.id,
            attempts,
            extraction_id=extraction.id,
            extraction_version=next_version,
        )
        _persist_items(db, invoice, extraction, data)
        invoice.status = InvoiceStatus.REVIEW_REQUIRED.value
        invoice.processed_at = datetime.now(UTC)
        invoice.reviewed_header = None
        _audit(
            db,
            user,
            merchant,
            invoice.id,
            "invoice.processing_succeeded",
            {
                "extraction_id": str(extraction.id),
                "extraction_version": next_version,
                "provider": metadata.provider,
                "primary_provider": metadata.primary_provider or metadata.provider,
                "fallback_used": metadata.fallback_used,
                "model": metadata.model,
                "validation_status": validation.status,
                "consent_text_version": consent_version,
            },
        )
        logger.info(
            "invoice_processing_persisted",
            extra={
                "invoice_id": str(invoice.id),
                "extraction_id": str(extraction.id),
                "extraction_version": next_version,
                "provider": metadata.provider,
                "model": metadata.model,
                "validation_status": validation.status,
                "fallback_used": metadata.fallback_used,
            },
        )
        db.commit()
        db.refresh(invoice)
        return invoice
    except InvoiceConsentRequiredError:
        db.rollback()
        invoice = get_owned_invoice(db, merchant, invoice.id)
        invoice.status = InvoiceStatus.FAILED.value
        db.commit()
        raise
    except Exception as exc:
        db.rollback()
        invoice = get_owned_invoice(db, merchant, invoice.id)
        invoice.status = InvoiceStatus.FAILED.value
        attempts = getattr(exc, "attempts", ())
        if attempts:
            _persist_attempts(
                db,
                invoice.id,
                attempts,
                extraction_id=None,
                extraction_version=None,
            )
        error_code = getattr(exc, "code", "provider_error")
        _audit(
            db,
            user,
            merchant,
            invoice.id,
            "invoice.processing_failed",
            {
                "failure_type": "PROVIDER_OR_STORAGE_ERROR",
                "error_code": error_code,
                "consent_text_version": consent_version,
            },
        )
        db.commit()
        if isinstance(exc, ProviderError):
            if error_code in {
                "MULTI_PROVIDER_CONSENT_REQUIRED",
                "provider_model_not_found",
                "provider_configuration_error",
            }:
                raise ProviderError(str(exc), code=error_code) from exc
            raise ProviderError(
                ALL_PROVIDERS_FAILED_MESSAGE,
                code=error_code,
            ) from exc
        if isinstance(exc, StorageError):
            raise ProviderError(
                "Invoice processing failed. Please retry or review manually.",
                code="storage_error",
            ) from exc
        raise ProviderError(ALL_PROVIDERS_FAILED_MESSAGE, code=error_code) from exc


def review_invoice(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    invoice: Invoice,
    reviewed: InvoiceDocumentData,
) -> Invoice:
    require_invoice_consent(db, merchant)
    if invoice.status != InvoiceStatus.REVIEW_REQUIRED.value:
        raise InvoiceConflictError("Only invoices awaiting review can be edited")
    extraction = latest_extraction(db, invoice.id)
    if extraction is None:
        raise InvoiceConflictError("Invoice has no extraction to review")
    validation = validate_invoice(reviewed)
    extraction.reviewed_output = reviewed.model_dump(mode="json")
    extraction.reviewed_validation = validation.model_dump(mode="json")
    invoice.reviewed_header = reviewed.header.model_dump(mode="json")
    items = db.scalars(
        select(InvoiceItem)
        .where(InvoiceItem.extraction_id == extraction.id)
        .order_by(InvoiceItem.line_number)
    ).all()
    while len(items) < len(reviewed.items):
        position = len(items) + 1
        item = InvoiceItem(
            invoice_id=invoice.id,
            extraction_id=extraction.id,
            line_number=position,
            description=None,
        )
        db.add(item)
        items.append(item)
    for index, item in enumerate(items):
        if index >= len(reviewed.items):
            item.merchant_values = {"removed": True}
            continue
        item_data = reviewed.items[index]
        original = InvoiceItemSchema(
            description=item.description,
            product_code_or_hsn=item.hsn_code,
            quantity=item.quantity,
            unit=item.unit,
            unit_price=item.unit_price,
            taxable_amount=item.taxable_amount,
            gst_rate=item.gst_rate,
            gst_amount=item.gst_amount,
            line_total=item.line_total,
            product_category=item.product_category,
            confidence=item.confidence,
        )
        item.merchant_values = (
            item_data.model_dump(mode="json")
            if item_data.model_dump(mode="json") != original.model_dump(mode="json")
            else None
        )
        item.merchant_confirmed = False
    _audit(
        db,
        user,
        merchant,
        invoice.id,
        "invoice.reviewed",
        {
            "extraction_id": str(extraction.id),
            "extraction_version": extraction.extraction_version,
            "validation_status": validation.status,
        },
    )
    logger.info(
        "invoice_reviewed_persisted",
        extra={
            "invoice_id": str(invoice.id),
            "extraction_id": str(extraction.id),
            "extraction_version": extraction.extraction_version,
            "validation_status": validation.status,
        },
    )
    db.commit()
    db.refresh(invoice)
    return invoice


def confirm_invoice(
    db: Session, user: AuthenticatedUser, merchant: Merchant, invoice: Invoice
) -> Invoice:
    require_invoice_consent(db, merchant)
    if invoice.status == InvoiceStatus.CONFIRMED.value:
        raise InvoiceConflictError("Invoice is already confirmed")
    if invoice.status != InvoiceStatus.REVIEW_REQUIRED.value:
        raise InvoiceConflictError("Only invoices awaiting review can be confirmed")
    extraction = latest_extraction(db, invoice.id)
    if extraction is None or extraction.reviewed_output is None:
        raise InvoiceConflictError("Review the extracted values before confirming")
    reviewed = InvoiceDocumentData.model_validate(extraction.reviewed_output)
    validation = validate_invoice(reviewed)
    extraction.reviewed_output = reviewed.model_dump(mode="json")
    extraction.reviewed_validation = validation.model_dump(mode="json")
    required_header = {
        "supplier_name": reviewed.header.supplier_name,
        "invoice_number": reviewed.header.invoice_number,
        "invoice_date": reviewed.header.invoice_date,
        "currency": reviewed.header.currency,
        "total_amount": reviewed.header.total_amount,
    }
    missing = [key for key, value in required_header.items() if value is None]
    incomplete_items = [
        index
        for index, item in enumerate(reviewed.items, start=1)
        if not item.description or item.quantity is None or item.unit_price is None
    ]
    if not reviewed.items or missing or incomplete_items or validation.errors:
        raise InvoiceConflictError(
            "Review is incomplete or invalid; correct required fields before confirmation"
        )
    settings = get_settings()
    now = datetime.now(UTC)
    invoice.status = InvoiceStatus.CONFIRMED.value
    invoice.confirmed_header = reviewed.header.model_dump(mode="json")
    invoice.confirmed_at = now
    invoice.retention_category = "confirmed_invoice"
    invoice.retention_reason = (
        "Confirmed invoice supporting merchant intelligence and illustrative quote audit"
    )
    if not invoice.legal_hold:
        invoice.retention_review_at = now + timedelta(days=settings.invoice_retention_days_confirmed)
    items = db.scalars(select(InvoiceItem).where(InvoiceItem.extraction_id == extraction.id)).all()
    for item in items:
        item.merchant_confirmed = True
    _audit(
        db,
        user,
        merchant,
        invoice.id,
        "invoice.confirmed",
        {
            "extraction_version": extraction.extraction_version,
            "items_confirmed": len(reviewed.items),
        },
    )
    db.commit()
    db.refresh(invoice)
    return invoice


def reject_invoice(
    db: Session, user: AuthenticatedUser, merchant: Merchant, invoice: Invoice, reason: str | None
) -> Invoice:
    require_invoice_consent(db, merchant)
    if invoice.status != InvoiceStatus.REVIEW_REQUIRED.value:
        raise InvoiceConflictError("Only invoices awaiting review can be rejected")
    invoice.status = InvoiceStatus.REJECTED.value
    invoice.rejection_reason = (reason or "").strip()[:500] or None
    _audit(db, user, merchant, invoice.id, "invoice.rejected")
    db.commit()
    db.refresh(invoice)
    return invoice


def read_invoice_file(invoice: Invoice, settings=None) -> bytes:
    if invoice.status == InvoiceStatus.DELETED.value or invoice.deleted_at is not None:
        raise StorageError("Invoice file has been deleted")
    settings = settings or get_settings()
    storage = get_invoice_storage(settings)
    if not storage.exists(invoice.storage_path):
        raise StorageError("Private object is unavailable")
    content = storage.download(invoice.storage_path)
    if hashlib.sha256(content).hexdigest() != invoice.file_sha256:
        raise StorageError("Stored invoice integrity check failed")
    return content


def display_filename(invoice: Invoice) -> str:
    return PurePosixPath(invoice.original_filename).name


def get_retention_policy(settings=None) -> InvoiceRetentionPolicyRead:
    cfg = settings or get_settings()
    return InvoiceRetentionPolicyRead(
        private_storage_enforced=True,
        public_urls_allowed=False,
        used_for_model_training=False,
        external_ai_consent_required=True,
        gst_merchant_recordkeeping_note=(
            "Platform retention is configurable by data category and operational purpose. "
            "Merchants remain responsible for their own statutory GST recordkeeping; "
            "this prototype does not hardcode a 6-year platform retention period."
        ),
        rules=[
            RetentionPolicyRule(
                category="unconfirmed_invoice",
                retention_days=cfg.invoice_retention_days_unconfirmed,
                purpose="Temporary private storage and AI-assisted merchant review of uploaded invoices",
                legal_basis_note="Merchant consent and operational review lifecycle",
            ),
            RetentionPolicyRule(
                category="confirmed_invoice",
                retention_days=cfg.invoice_retention_days_confirmed,
                purpose="Confirmed merchant purchase context and illustrative quote auditability",
                legal_basis_note="Merchant consent and contractual/audit traceability",
            ),
            RetentionPolicyRule(
                category="deleted_tombstone",
                retention_days=cfg.invoice_retention_days_deleted_tombstone,
                purpose="Minimal redacted deletion record and immutable audit trail without invoice contents",
                legal_basis_note="Accountability and append-only audit preservation",
            ),
        ],
    )


def set_invoice_legal_hold(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    invoice: Invoice,
    *,
    legal_hold: bool,
    reason: str | None = None,
) -> Invoice:
    if invoice.status == InvoiceStatus.DELETED.value or invoice.deleted_at is not None:
        raise InvoiceConflictError("Deleted invoices cannot be placed on or released from legal hold")
    now = datetime.now(UTC)
    cleaned_reason = (reason or "").strip()[:255] or None
    if legal_hold:
        if not cleaned_reason:
            raise InvoiceInputError("A documented reason is required to place an invoice on legal hold")
        invoice.legal_hold = True
        invoice.legal_hold_reason = cleaned_reason
        invoice.legal_hold_set_at = now
        invoice.retention_category = "legal_obligation"
        invoice.retention_reason = f"Legal hold: {cleaned_reason}"
    else:
        settings = get_settings()
        invoice.legal_hold = False
        invoice.legal_hold_reason = None
        invoice.legal_hold_set_at = None
        if invoice.status == InvoiceStatus.CONFIRMED.value:
            invoice.retention_category = "confirmed_invoice"
            invoice.retention_reason = (
                "Confirmed invoice supporting merchant intelligence and illustrative quote audit"
            )
            invoice.retention_review_at = now + timedelta(
                days=settings.invoice_retention_days_confirmed
            )
        else:
            invoice.retention_category = "unconfirmed_invoice"
            invoice.retention_reason = "Platform invoice processing and merchant review"
            invoice.retention_review_at = now + timedelta(
                days=settings.invoice_retention_days_unconfirmed
            )
    _audit(
        db,
        user,
        merchant,
        invoice.id,
        "invoice.legal_hold_updated",
        {"legal_hold": invoice.legal_hold, "reason": cleaned_reason},
    )
    db.commit()
    db.refresh(invoice)
    return invoice


def delete_invoice(
    db: Session,
    user: AuthenticatedUser,
    merchant: Merchant,
    invoice: Invoice,
    *,
    reason: str | None = None,
    settings=None,
) -> InvoiceDeletionResult:
    settings = settings or get_settings()
    if invoice.status == InvoiceStatus.DELETED.value or invoice.deleted_at is not None:
        raise InvoiceConflictError("Invoice has already been deleted")
    if invoice.legal_hold:
        raise InvoiceConflictError(
            "Invoice is under an active legal hold and cannot be deleted until the hold is released"
        )
    if invoice.status == InvoiceStatus.PROCESSING.value:
        raise InvoiceConflictError("Invoice is currently processing and cannot be deleted")

    storage = get_invoice_storage(settings)
    storage.delete(invoice.storage_path)

    items_result = db.execute(delete(InvoiceItem).where(InvoiceItem.invoice_id == invoice.id))
    extractions_result = db.execute(
        delete(InvoiceExtraction).where(InvoiceExtraction.invoice_id == invoice.id)
    )
    items_deleted = int(items_result.rowcount or 0)
    extractions_deleted = int(extractions_result.rowcount or 0)

    now = datetime.now(UTC)
    cleaned_reason = (reason or "").strip()[:255] or "Merchant requested deletion"
    invoice.status = InvoiceStatus.DELETED.value
    invoice.deleted_at = now
    invoice.deletion_reason = cleaned_reason
    invoice.original_filename = "[DELETED]"
    invoice.file_sha256 = hashlib.sha256(f"deleted:{invoice.id}".encode()).hexdigest()
    invoice.reviewed_header = None
    invoice.confirmed_header = None
    invoice.rejection_reason = None
    invoice.retention_category = "deleted_tombstone"
    invoice.retention_reason = f"Redacted deletion tombstone: {cleaned_reason}"[:255]
    invoice.retention_review_at = now + timedelta(
        days=settings.invoice_retention_days_deleted_tombstone
    )

    _audit(
        db,
        user,
        merchant,
        invoice.id,
        "invoice.deleted",
        {
            "reason": cleaned_reason,
            "storage_deleted": True,
            "extractions_deleted": extractions_deleted,
            "items_deleted": items_deleted,
            "audit_logs_preserved": True,
        },
    )
    db.commit()
    return InvoiceDeletionResult(
        invoice_id=invoice.id,
        status=InvoiceStatus.DELETED,
        deleted_at=now,
        storage_deleted=True,
        extractions_deleted=extractions_deleted,
        items_deleted=items_deleted,
        audit_logs_preserved=True,
        message=(
            "Private invoice file and extracted data deleted. "
            "Immutable audit logs are preserved without invoice contents."
        ),
    )
