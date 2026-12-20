"""Add merchant discovery and recommendation feedback table."""

import sqlalchemy as sa
from alembic import op

revision = "0010_merchant_feedback"
down_revision = "0009_invoice_extraction_attempts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "merchant_feedback",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "merchant_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("feedback_type", sa.String(length=32), nullable=False),
        sa.Column("recommendation_category", sa.String(length=64), nullable=True),
        sa.Column("usefulness_rating", sa.Integer(), nullable=True),
        sa.Column("is_relevant", sa.Boolean(), nullable=True),
        sa.Column("operational_challenges", sa.JSON(), nullable=False),
        sa.Column("insurance_awareness", sa.String(length=64), nullable=True),
        sa.Column("protection_concerns", sa.String(length=500), nullable=True),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column(
            "consent_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "feedback_type IN ('discovery_survey', 'recommendation_rating', 'irrelevant_report')",
            name="ck_merchant_feedback_type",
        ),
        sa.CheckConstraint(
            "usefulness_rating IS NULL OR usefulness_rating BETWEEN 1 AND 5",
            name="ck_merchant_feedback_rating",
        ),
    )
    op.create_index(
        "ix_merchant_feedback_merchant_created",
        "merchant_feedback",
        ["merchant_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_merchant_feedback_merchant_created", table_name="merchant_feedback")
    op.drop_table("merchant_feedback")
