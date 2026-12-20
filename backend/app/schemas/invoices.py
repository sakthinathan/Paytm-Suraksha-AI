import re
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CURRENCY_ALIASES: dict[str, str] = {
    "inr": "INR",
    "₹": "INR",
    "rs": "INR",
    "rs.": "INR",
    "indian rupee": "INR",
    "indian rupees": "INR",
    "inr ₹": "INR",
    "₹ inr": "INR",
    "usd": "USD",
    "us dollar": "USD",
    "us dollars": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
}


class InvoiceStatus(StrEnum):
    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"
    DELETED = "DELETED"


class PurchaseCategory(StrEnum):
    INVENTORY_RESTOCK = "inventory_restock"
    INVENTORY_PURCHASE = "inventory_purchase"
    OTHER = "other"


class InvoiceLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(default=None, max_length=500)
    product_code_or_hsn: str | None = Field(default=None, max_length=32)
    quantity: Decimal | None = None
    unit: str | None = Field(default=None, max_length=32)
    unit_price: Decimal | None = None
    taxable_amount: Decimal | None = None
    gst_rate: Decimal | None = None
    gst_amount: Decimal | None = None
    line_total: Decimal | None = None
    product_category: str | None = Field(default=None, max_length=80)
    confidence: Decimal | None = Field(default=None, ge=0, le=1)


class InvoiceHeader(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: str | None = Field(default=None, max_length=240)
    supplier_gstin: str | None = Field(default=None, max_length=64)
    invoice_number: str | None = Field(default=None, max_length=120)
    invoice_date: date | None = None
    merchant_name: str | None = Field(default=None, max_length=240)
    merchant_gstin: str | None = Field(default=None, max_length=64)
    currency: str | None = Field(default=None, max_length=64)
    subtotal: Decimal | None = None
    taxable_amount: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None
    other_charges: Decimal | None = None
    total_amount: Decimal | None = None
    purchase_category: PurchaseCategory | None = None

    @field_validator("invoice_date", mode="before")
    @classmethod
    def parse_invoice_date(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            trimmed = value.strip()
            if not trimmed:
                return None
            for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y"):
                try:
                    return datetime.strptime(trimmed, fmt).date()
                except ValueError:
                    continue
            try:
                return datetime.fromisoformat(trimmed).date()
            except ValueError:
                return trimmed
        return value

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            trimmed = value.strip()
            if not trimmed:
                return None
            collapsed = re.sub(r"\s+", " ", trimmed).lower()
            if collapsed in _CURRENCY_ALIASES:
                return _CURRENCY_ALIASES[collapsed]
            if re.fullmatch(r"[A-Za-z]{3}", trimmed):
                return trimmed.upper()
            # Preserve unknown/ambiguous values so validation flags them without silent conversion.
            return trimmed
        return value

    @field_validator("supplier_gstin", "merchant_gstin", mode="before")
    @classmethod
    def normalize_gstin_whitespace(cls, value: Any) -> Any:
        # Strip surrounding whitespace only; never truncate or invent GSTIN characters.
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class InvoiceDocumentData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    header: InvoiceHeader = Field(default_factory=InvoiceHeader)
    items: list[InvoiceLineItem] = Field(default_factory=list, max_length=500)


class ExtractionMetadata(BaseModel):
    provider: str
    model: str
    extraction_status: str
    primary_provider: str | None = None
    fallback_used: bool = False
    schema_validation_status: str = "PASSED"
    overall_confidence: Decimal | None = Field(default=None, ge=0, le=1)
    field_confidence: dict[str, Decimal] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    extracted_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("extracted_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class ReconciliationDifference(BaseModel):
    field: str
    extracted_value: Decimal | None
    calculated_value: Decimal
    difference: Decimal


class InvoiceValidation(BaseModel):
    status: str
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    differences: list[ReconciliationDifference] = Field(default_factory=list)


class ExtractionAttemptRead(BaseModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    extraction_id: uuid.UUID | None = None
    extraction_version: int | None = None
    provider: str
    model: str
    attempt_number: int
    is_fallback: bool = False
    started_at: datetime
    completed_at: datetime
    status: str
    error_category: str | None = None
    validation_status: str
    response_id: str | None = None
    consent_text_version: str | None = None


class InvoiceExtractionView(BaseModel):
    extraction_id: uuid.UUID
    extraction_version: int
    provider: str
    primary_provider: str | None = None
    fallback_used: bool = False
    model: str
    raw_structured_output: InvoiceDocumentData
    reviewed_output: InvoiceDocumentData | None = None
    metadata: ExtractionMetadata
    validation: InvoiceValidation
    created_at: datetime


class InvoiceRead(BaseModel):
    invoice_id: uuid.UUID
    merchant_id: uuid.UUID
    original_filename: str
    content_type: str
    file_size: int
    file_sha256: str
    status: InvoiceStatus
    uploaded_at: datetime
    processed_at: datetime | None
    confirmed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    extraction: InvoiceExtractionView | None = None
    extraction_history: list[InvoiceExtractionView] = Field(default_factory=list)
    extraction_attempts: list[ExtractionAttemptRead] = Field(default_factory=list)
    confirmed_data: InvoiceDocumentData | None = None
    retention_category: str = "unconfirmed_invoice"
    retention_reason: str = "Platform invoice processing and merchant review"
    retention_review_at: datetime | None = None
    legal_hold: bool = False
    legal_hold_reason: str | None = None
    legal_hold_set_at: datetime | None = None
    deleted_at: datetime | None = None
    deletion_reason: str | None = None


class InvoiceLegalHoldInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    legal_hold: bool
    reason: str | None = Field(default=None, max_length=255)


class InvoiceDeletionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=255)


class InvoiceDeletionResult(BaseModel):
    invoice_id: uuid.UUID
    status: InvoiceStatus
    deleted_at: datetime
    storage_deleted: bool
    extractions_deleted: int
    items_deleted: int
    audit_logs_preserved: bool = True
    message: str


class RetentionPolicyRule(BaseModel):
    category: str
    retention_days: int
    purpose: str
    legal_basis_note: str


class InvoiceRetentionPolicyRead(BaseModel):
    private_storage_enforced: bool = True
    public_urls_allowed: bool = False
    used_for_model_training: bool = False
    external_ai_consent_required: bool = True
    gst_merchant_recordkeeping_note: str
    rules: list[RetentionPolicyRule]


class ReviewInvoiceInput(InvoiceDocumentData):
    """Only merchant-editable extracted invoice fields; provider metadata is excluded."""


class InvoiceRejectInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class UploadInvoiceResult(BaseModel):
    invoice: InvoiceRead
    duplicate: bool = False


def json_value(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return value
