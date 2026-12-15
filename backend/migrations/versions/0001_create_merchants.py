"""Create merchants table."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_merchants"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    uuid_type = postgresql.UUID(as_uuid=True).with_variant(sa.String(36), "sqlite")
    op.create_table(
        "merchants",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=16), nullable=False),
        sa.Column("business_name", sa.String(length=160), nullable=False),
        sa.Column("preferred_language", sa.String(length=10), nullable=False, server_default="en"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("phone", name="uq_merchants_phone"),
    )
    op.create_index("ix_merchants_phone", "merchants", ["phone"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_merchants_phone", table_name="merchants")
    op.drop_table("merchants")
