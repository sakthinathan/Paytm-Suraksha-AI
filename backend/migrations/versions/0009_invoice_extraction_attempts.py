"""Add multi-provider extraction metadata and attempt audit table."""

import sqlalchemy as sa
from alembic import op

revision = "0009_invoice_extraction_attempts"
down_revision = "0008_user_roles_and_portals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "invoice_extractions",
        sa.Column("primary_provider", sa.String(length=48), nullable=True),
    )
    op.add_column(
        "invoice_extractions",
        sa.Column(
            "fallback_used",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_table(
        "invoice_extraction_attempts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "invoice_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("invoices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "extraction_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("invoice_extractions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("extraction_version", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=48), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column(
            "is_fallback",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column("validation_status", sa.String(length=24), nullable=False),
        sa.Column("response_id", sa.String(length=64), nullable=True),
        sa.Column("consent_text_version", sa.String(length=32), nullable=True),
        sa.CheckConstraint("attempt_number > 0", name="ck_extraction_attempts_number_positive"),
        sa.CheckConstraint(
            "status IN ('SUCCESS', 'FAILED', 'SKIPPED')",
            name="ck_extraction_attempts_status",
        ),
        sa.CheckConstraint(
            "validation_status IN ('PASSED', 'FAILED', 'SKIPPED')",
            name="ck_extraction_attempts_validation_status",
        ),
    )
    op.create_index(
        "ix_extraction_attempts_invoice_started",
        "invoice_extraction_attempts",
        ["invoice_id", "started_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_extraction_attempts_invoice_started", table_name="invoice_extraction_attempts")
    op.drop_table("invoice_extraction_attempts")
    op.drop_column("invoice_extractions", "fallback_used")
    op.drop_column("invoice_extractions", "primary_provider")
