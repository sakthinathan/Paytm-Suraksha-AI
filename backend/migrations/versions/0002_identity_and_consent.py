"""Link merchant profiles to auth users and record consent history."""

import sqlalchemy as sa
from alembic import op

revision = "0002_identity_consent"
down_revision = "0001_merchants"
branch_labels = None
depends_on = None


CONSENT_TYPES = (
    "payment_event_processing",
    "restocking_detection",
    "invoice_processing",
    "insurance_offer_notifications",
)


def upgrade() -> None:
    uuid_type = sa.Uuid(as_uuid=True)
    op.add_column("merchants", sa.Column("auth_user_id", uuid_type, nullable=True))
    op.add_column("merchants", sa.Column("owner_name", sa.String(length=120), nullable=True))
    op.add_column("merchants", sa.Column("business_type", sa.String(length=80), nullable=True))
    op.add_column("merchants", sa.Column("email", sa.String(length=254), nullable=True))
    op.add_column("merchants", sa.Column("city", sa.String(length=120), nullable=True))
    op.add_column("merchants", sa.Column("state", sa.String(length=120), nullable=True))
    op.execute("UPDATE merchants SET owner_name = display_name WHERE owner_name IS NULL")
    op.execute("UPDATE merchants SET business_type = 'other' WHERE business_type IS NULL")
    with op.batch_alter_table("merchants") as batch:
        batch.alter_column("owner_name", existing_type=sa.String(length=120), nullable=False)
        batch.alter_column("business_type", existing_type=sa.String(length=80), nullable=False)
    op.create_index("ix_merchants_auth_user_id", "merchants", ["auth_user_id"], unique=True)

    op.create_table(
        "consents",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "merchant_id",
            uuid_type,
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("consent_type", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("consent_text_version", sa.String(length=32), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("status IN ('granted', 'revoked')", name="ck_consents_status"),
        sa.CheckConstraint(
            "consent_type IN (" + ", ".join(repr(item) for item in CONSENT_TYPES) + ")",
            name="ck_consents_type",
        ),
    )
    op.create_index(
        "ix_consents_merchant_type_created",
        "consents",
        ["merchant_id", "consent_type", "created_at"],
    )
    op.create_index(
        "uq_consents_one_active_per_type",
        "consents",
        ["merchant_id", "consent_type"],
        unique=True,
        sqlite_where=sa.text("status = 'granted'"),
        postgresql_where=sa.text("status = 'granted'"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "merchant_id",
            uuid_type,
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("actor_auth_user_id", uuid_type, nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", uuid_type, nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_audit_logs_merchant_created", "audit_logs", ["merchant_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_merchant_created", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("uq_consents_one_active_per_type", table_name="consents")
    op.drop_index("ix_consents_merchant_type_created", table_name="consents")
    op.drop_table("consents")
    op.drop_index("ix_merchants_auth_user_id", table_name="merchants")
    with op.batch_alter_table("merchants") as batch:
        batch.drop_column("state")
        batch.drop_column("city")
        batch.drop_column("email")
        batch.drop_column("business_type")
        batch.drop_column("owner_name")
        batch.drop_column("auth_user_id")
