import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("file_size > 0", name="ck_invoices_file_size_positive"),
        CheckConstraint(
            "content_type IN ('application/pdf', 'image/jpeg', 'image/png')",
            name="ck_invoices_content_type",
        ),
        CheckConstraint(
            "status IN ('UPLOADED', 'PROCESSING', 'REVIEW_REQUIRED', 'CONFIRMED', 'FAILED', 'REJECTED', 'DELETED')",
            name="ck_invoices_status",
        ),
        Index("uq_invoices_merchant_sha256", "merchant_id", "file_sha256", unique=True),
        Index("ix_invoices_merchant_uploaded", "merchant_id", "uploaded_at"),
        Index("ix_invoices_merchant_status", "merchant_id", "status", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(24), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="UPLOADED")
    reviewed_header: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confirmed_header: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    retention_category: Mapped[str] = mapped_column(
        String(64), nullable=False, default="unconfirmed_invoice"
    )
    retention_reason: Mapped[str] = mapped_column(
        String(255), nullable=False, default="Platform invoice processing and merchant review"
    )
    retention_review_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    legal_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    legal_hold_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    legal_hold_set_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deletion_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class InvoiceExtraction(Base):
    __tablename__ = "invoice_extractions"
    __table_args__ = (
        UniqueConstraint("invoice_id", "id", name="uq_invoice_extractions_invoice_id_id"),
        Index(
            "uq_invoice_extractions_process_key",
            "invoice_id",
            "processing_key",
            unique=True,
            postgresql_where=text("processing_key IS NOT NULL"),
            sqlite_where=text("processing_key IS NOT NULL"),
        ),
        Index("uq_invoice_extractions_version", "invoice_id", "extraction_version", unique=True),
        Index("ix_invoice_extractions_invoice_created", "invoice_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    extraction_version: Mapped[int] = mapped_column(Integer, nullable=False)
    processing_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    primary_provider: Mapped[str | None] = mapped_column(String(48), nullable=True)
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    raw_structured_output: Mapped[dict] = mapped_column(JSON, nullable=False)
    reviewed_output: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reviewed_validation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    overall_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    field_confidence: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    provider_warnings: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    extraction_status: Mapped[str] = mapped_column(String(32), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    validation_errors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    validation_warnings: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reconciliation_differences: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InvoiceItem(Base):
    __tablename__ = "invoice_items"
    __table_args__ = (
        Index("uq_invoice_items_extraction_position", "extraction_id", "line_number", unique=True),
        Index("ix_invoice_items_invoice", "invoice_id", "extraction_id"),
        CheckConstraint("line_number > 0", name="ck_invoice_items_line_number_positive"),
        CheckConstraint(
            "confidence IS NULL OR confidence BETWEEN 0 AND 1", name="ck_invoice_items_confidence"
        ),
        ForeignKeyConstraint(
            ["invoice_id", "extraction_id"],
            ["invoice_extractions.invoice_id", "invoice_extractions.id"],
            name="fk_invoice_items_extraction_same_invoice",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    extraction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoice_extractions.id", ondelete="CASCADE"), nullable=False
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    hsn_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 4), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    taxable_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    gst_rate: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    gst_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    line_total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    product_category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    merchant_values: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    merchant_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class InvoiceExtractionAttempt(Base):
    __tablename__ = "invoice_extraction_attempts"
    __table_args__ = (
        CheckConstraint("attempt_number > 0", name="ck_extraction_attempts_number_positive"),
        CheckConstraint(
            "status IN ('SUCCESS', 'FAILED', 'SKIPPED')",
            name="ck_extraction_attempts_status",
        ),
        CheckConstraint(
            "validation_status IN ('PASSED', 'FAILED', 'SKIPPED')",
            name="ck_extraction_attempts_validation_status",
        ),
        Index("ix_extraction_attempts_invoice_started", "invoice_id", "started_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False
    )
    extraction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("invoice_extractions.id", ondelete="SET NULL"),
        nullable=True,
    )
    extraction_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    response_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    consent_text_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
