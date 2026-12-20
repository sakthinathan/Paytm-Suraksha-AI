"""Add invoice retention, legal hold, and deletion metadata.

Revision ID: 0011_invoice_privacy_retention_deletion
Revises: 0010_merchant_feedback
"""

import sqlalchemy as sa
from alembic import op

revision = "0011_invoice_privacy_retention_deletion"
down_revision = "0010_merchant_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("invoices") as batch_op:
        batch_op.add_column(
            sa.Column(
                "retention_category",
                sa.String(64),
                nullable=False,
                server_default="unconfirmed_invoice",
            )
        )
        batch_op.add_column(
            sa.Column(
                "retention_reason",
                sa.String(255),
                nullable=False,
                server_default="Platform invoice processing and merchant review",
            )
        )
        batch_op.add_column(
            sa.Column("retention_review_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "legal_hold",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            )
        )
        batch_op.add_column(sa.Column("legal_hold_reason", sa.String(255), nullable=True))
        batch_op.add_column(
            sa.Column("legal_hold_set_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("deletion_reason", sa.String(255), nullable=True))
        batch_op.drop_constraint("ck_invoices_status", type_="check")
        batch_op.create_check_constraint(
            "ck_invoices_status",
            "status IN ('UPLOADED', 'PROCESSING', 'REVIEW_REQUIRED', 'CONFIRMED', 'FAILED', 'REJECTED', 'DELETED')",
        )


def downgrade() -> None:
    with op.batch_alter_table("invoices") as batch_op:
        batch_op.drop_constraint("ck_invoices_status", type_="check")
        batch_op.create_check_constraint(
            "ck_invoices_status",
            "status IN ('UPLOADED', 'PROCESSING', 'REVIEW_REQUIRED', 'CONFIRMED', 'FAILED', 'REJECTED')",
        )
        batch_op.drop_column("deletion_reason")
        batch_op.drop_column("deleted_at")
        batch_op.drop_column("legal_hold_set_at")
        batch_op.drop_column("legal_hold_reason")
        batch_op.drop_column("legal_hold")
        batch_op.drop_column("retention_review_at")
        batch_op.drop_column("retention_reason")
        batch_op.drop_column("retention_category")
