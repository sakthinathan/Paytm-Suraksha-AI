"""Add simulated payment events and versioned restocking decisions."""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0003_simulated_events"
down_revision = "0002_identity_consent"
branch_labels = None
depends_on = None


DEFAULT_RULE_CONFIGURATION = {
    "minimum_amount": "5000.00",
    "rolling_window_seconds": 86400,
    "daily_opportunity_limit": 2,
    "minimum_interval_seconds": 1800,
    "supported_event_types": ["supplier_payment"],
    "supported_categories": ["inventory_restock", "inventory_purchase"],
}


def upgrade() -> None:
    uuid_type = sa.Uuid(as_uuid=True)
    op.create_table(
        "payment_events",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "merchant_id",
            uuid_type,
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column("category", sa.String(length=48), nullable=True),
        sa.Column("merchant_reference", sa.String(length=120), nullable=True),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False, server_default="SIMULATOR"),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("event_fingerprint", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "event_type IN ('supplier_payment', 'customer_payment', 'refund', 'cash_withdrawal', 'utility_payment', 'other')",
            name="ck_payment_events_type",
        ),
        sa.CheckConstraint("amount > 0", name="ck_payment_events_amount_positive"),
        sa.CheckConstraint("currency = 'INR'", name="ck_payment_events_currency_inr"),
        sa.CheckConstraint("source = 'SIMULATOR'", name="ck_payment_events_source_simulator"),
    )
    op.create_index(
        "ix_payment_events_merchant_time", "payment_events", ["merchant_id", "event_time"]
    )
    op.create_index(
        "ix_payment_events_merchant_type_time",
        "payment_events",
        ["merchant_id", "event_type", "event_time"],
    )
    op.create_index(
        "ix_payment_events_merchant_fingerprint",
        "payment_events",
        ["merchant_id", "event_fingerprint"],
    )
    op.create_index(
        "uq_payment_events_idempotency",
        "payment_events",
        ["merchant_id", "idempotency_key"],
        unique=True,
    )

    op.create_table(
        "event_rule_versions",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("rule_version", sa.String(length=40), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "uq_event_rule_versions_rule_version", "event_rule_versions", ["rule_version"], unique=True
    )
    op.create_index(
        "uq_event_rule_versions_one_active",
        "event_rule_versions",
        ["active"],
        unique=True,
        sqlite_where=sa.text("active = 1"),
        postgresql_where=sa.text("active = true"),
    )
    op.bulk_insert(
        sa.table(
            "event_rule_versions",
            sa.column("id", uuid_type),
            sa.column("rule_version", sa.String()),
            sa.column("configuration", sa.JSON()),
            sa.column("active", sa.Boolean()),
        ),
        [
            {
                "id": uuid.uuid4(),
                "rule_version": "demo-v1",
                "configuration": DEFAULT_RULE_CONFIGURATION,
                "active": True,
            }
        ],
    )

    op.create_table(
        "risk_events",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "merchant_id",
            uuid_type,
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "payment_event_id",
            uuid_type,
            sa.ForeignKey("payment_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reason_codes", sa.JSON(), nullable=False),
        sa.Column("suppression_reason", sa.String(length=240), nullable=True),
        sa.Column("rule_version", sa.String(length=40), nullable=False),
        sa.Column("rule_configuration", sa.JSON(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "decision IN ('POTENTIAL_RESTOCKING', 'NOT_ELIGIBLE', 'SUPPRESSED', 'CONSENT_REQUIRED')",
            name="ck_risk_events_decision",
        ),
    )
    op.create_index(
        "uq_risk_events_event_rule",
        "risk_events",
        ["payment_event_id", "rule_version"],
        unique=True,
    )
    op.create_index(
        "uq_risk_events_one_potential_per_payment",
        "risk_events",
        ["payment_event_id"],
        unique=True,
        sqlite_where=sa.text("decision = 'POTENTIAL_RESTOCKING'"),
        postgresql_where=sa.text("decision = 'POTENTIAL_RESTOCKING'"),
    )
    op.create_index(
        "ix_risk_events_merchant_evaluated", "risk_events", ["merchant_id", "evaluated_at"]
    )
    op.create_index(
        "ix_risk_events_merchant_decision",
        "risk_events",
        ["merchant_id", "decision", "evaluated_at"],
    )

    op.create_table(
        "event_suppressions",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "merchant_id",
            uuid_type,
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "payment_event_id",
            uuid_type,
            sa.ForeignKey("payment_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason_code", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "uq_event_suppressions_event_rule_reason",
        "event_suppressions",
        ["payment_event_id", "rule_version", "reason_code"],
        unique=True,
    )
    op.create_index(
        "ix_event_suppressions_merchant_created",
        "event_suppressions",
        ["merchant_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_event_suppressions_merchant_created", table_name="event_suppressions")
    op.drop_index("uq_event_suppressions_event_rule_reason", table_name="event_suppressions")
    op.drop_table("event_suppressions")
    op.drop_index("ix_risk_events_merchant_decision", table_name="risk_events")
    op.drop_index("ix_risk_events_merchant_evaluated", table_name="risk_events")
    op.drop_index("uq_risk_events_one_potential_per_payment", table_name="risk_events")
    op.drop_index("uq_risk_events_event_rule", table_name="risk_events")
    op.drop_table("risk_events")
    op.drop_index("uq_event_rule_versions_one_active", table_name="event_rule_versions")
    op.drop_index("uq_event_rule_versions_rule_version", table_name="event_rule_versions")
    op.drop_table("event_rule_versions")
    op.drop_index("uq_payment_events_idempotency", table_name="payment_events")
    op.drop_index("ix_payment_events_merchant_fingerprint", table_name="payment_events")
    op.drop_index("ix_payment_events_merchant_type_time", table_name="payment_events")
    op.drop_index("ix_payment_events_merchant_time", table_name="payment_events")
    op.drop_table("payment_events")
