"""Add private invoice upload and extraction history."""

import sqlalchemy as sa
from alembic import op

revision = "0004_invoice_upload_extraction"
down_revision = "0003_simulated_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    uuid_type = sa.Uuid(as_uuid=True)
    op.create_table(
        "invoices",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "merchant_id",
            uuid_type,
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_provider", sa.String(24), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False, unique=True),
        sa.Column("content_type", sa.String(64), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="UPLOADED"),
        sa.Column("reviewed_header", sa.JSON(), nullable=True),
        sa.Column("confirmed_header", sa.JSON(), nullable=True),
        sa.Column("rejection_reason", sa.String(500), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("file_size > 0", name="ck_invoices_file_size_positive"),
        sa.CheckConstraint(
            "content_type IN ('application/pdf', 'image/jpeg', 'image/png')",
            name="ck_invoices_content_type",
        ),
        sa.CheckConstraint(
            "status IN ('UPLOADED', 'PROCESSING', 'REVIEW_REQUIRED', 'CONFIRMED', 'FAILED', 'REJECTED')",
            name="ck_invoices_status",
        ),
    )
    op.create_index(
        "uq_invoices_merchant_sha256", "invoices", ["merchant_id", "file_sha256"], unique=True
    )
    op.create_index("ix_invoices_merchant_uploaded", "invoices", ["merchant_id", "uploaded_at"])
    op.create_index(
        "ix_invoices_merchant_status", "invoices", ["merchant_id", "status", "updated_at"]
    )

    op.create_table(
        "invoice_extractions",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "invoice_id",
            uuid_type,
            sa.ForeignKey("invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("extraction_version", sa.Integer(), nullable=False),
        sa.Column("processing_key", sa.String(128), nullable=True),
        sa.Column("provider", sa.String(48), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("raw_structured_output", sa.JSON(), nullable=False),
        sa.Column("reviewed_output", sa.JSON(), nullable=True),
        sa.Column("reviewed_validation", sa.JSON(), nullable=True),
        sa.Column("overall_confidence", sa.Numeric(5, 4), nullable=True),
        sa.Column("field_confidence", sa.JSON(), nullable=False),
        sa.Column("provider_warnings", sa.JSON(), nullable=False),
        sa.Column("extraction_status", sa.String(32), nullable=False),
        sa.Column("validation_status", sa.String(24), nullable=False),
        sa.Column("validation_errors", sa.JSON(), nullable=False),
        sa.Column("validation_warnings", sa.JSON(), nullable=False),
        sa.Column("reconciliation_differences", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("invoice_id", "id", name="uq_invoice_extractions_invoice_id_id"),
        sa.UniqueConstraint(
            "invoice_id", "extraction_version", name="uq_invoice_extractions_version"
        ),
    )
    op.create_index(
        "ix_invoice_extractions_invoice_created",
        "invoice_extractions",
        ["invoice_id", "created_at"],
    )
    op.create_index(
        "uq_invoice_extractions_process_key",
        "invoice_extractions",
        ["invoice_id", "processing_key"],
        unique=True,
        sqlite_where=sa.text("processing_key IS NOT NULL"),
        postgresql_where=sa.text("processing_key IS NOT NULL"),
    )

    op.create_table(
        "invoice_items",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "invoice_id",
            uuid_type,
            sa.ForeignKey("invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "extraction_id",
            uuid_type,
            sa.ForeignKey("invoice_extractions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("hsn_code", sa.String(32), nullable=True),
        sa.Column("quantity", sa.Numeric(16, 4), nullable=True),
        sa.Column("unit", sa.String(32), nullable=True),
        sa.Column("unit_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("taxable_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("gst_rate", sa.Numeric(7, 4), nullable=True),
        sa.Column("gst_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("line_total", sa.Numeric(14, 2), nullable=True),
        sa.Column("product_category", sa.String(80), nullable=True),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=True),
        sa.Column("merchant_values", sa.JSON(), nullable=True),
        sa.Column("merchant_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint("line_number > 0", name="ck_invoice_items_line_number_positive"),
        sa.CheckConstraint(
            "confidence IS NULL OR confidence BETWEEN 0 AND 1", name="ck_invoice_items_confidence"
        ),
        sa.ForeignKeyConstraint(
            ["invoice_id", "extraction_id"],
            ["invoice_extractions.invoice_id", "invoice_extractions.id"],
            name="fk_invoice_items_extraction_same_invoice",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "extraction_id", "line_number", name="uq_invoice_items_extraction_position"
        ),
    )
    op.create_index("ix_invoice_items_invoice", "invoice_items", ["invoice_id", "extraction_id"])


def downgrade() -> None:
    op.drop_index("ix_invoice_items_invoice", table_name="invoice_items")
    op.drop_table("invoice_items")
    op.drop_index("uq_invoice_extractions_process_key", table_name="invoice_extractions")
    op.drop_index("ix_invoice_extractions_invoice_created", table_name="invoice_extractions")
    op.drop_table("invoice_extractions")
    op.drop_index("ix_invoices_merchant_status", table_name="invoices")
    op.drop_index("ix_invoices_merchant_uploaded", table_name="invoices")
    op.drop_index("uq_invoices_merchant_sha256", table_name="invoices")
    op.drop_table("invoices")
