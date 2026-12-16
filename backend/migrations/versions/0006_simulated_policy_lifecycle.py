"""Add the mock-only simulated policy lifecycle.

Revision ID: 0006_simulated_policy_lifecycle
Revises: 0005_demo_insurance_catalogue
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_simulated_policy_lifecycle"
down_revision = "0005_demo_insurance_catalogue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulation_confirmations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("merchant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quote_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("confirmation_action", sa.String(length=48), nullable=False),
        sa.Column("disclaimer_version", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("demo_only", sa.Boolean(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("demo_only = true", name="ck_sim_confirmation_demo_only"),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["quote_id"], ["quote_previews.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_version_id"], ["insurance_product_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("merchant_id", "idempotency_key", name="uq_sim_confirm_idempotency"),
        sa.UniqueConstraint("quote_id", name="uq_sim_confirm_quote"),
    )
    op.create_index(
        "ix_sim_confirmations_merchant_created",
        "simulation_confirmations",
        ["merchant_id", "confirmed_at"],
    )
    op.create_table(
        "simulated_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("merchant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quote_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("confirmation_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_snapshot", sa.JSON(), nullable=False),
        sa.Column("quote_snapshot", sa.JSON(), nullable=False),
        sa.Column("simulated_reference_number", sa.String(length=48), nullable=False),
        sa.Column("policy_status", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("disclaimer_version", sa.String(length=40), nullable=False),
        sa.Column("is_real_policy", sa.Boolean(), nullable=False),
        sa.Column("coverage_is_active", sa.Boolean(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("simulated_starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("simulated_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.String(length=240), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "policy_status IN ('SIMULATION_REQUESTED', 'SIMULATED_POLICY_CREATED', "
            "'SIMULATED_POLICY_ACTIVE', 'SIMULATED_POLICY_EXPIRED', "
            "'SIMULATED_POLICY_CANCELLED', 'SIMULATION_FAILED')",
            name="ck_simulated_policy_status",
        ),
        sa.CheckConstraint("is_real_policy = false", name="ck_sim_policy_not_real"),
        sa.CheckConstraint("coverage_is_active = false", name="ck_sim_policy_no_coverage"),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["quote_id"], ["quote_previews.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["confirmation_id"], ["simulation_confirmations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["product_id"], ["insurance_products.id"]),
        sa.ForeignKeyConstraint(["product_version_id"], ["insurance_product_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("quote_id", name="uq_sim_policy_quote"),
        sa.UniqueConstraint("merchant_id", "idempotency_key", name="uq_sim_policy_idempotency"),
        sa.UniqueConstraint("simulated_reference_number", name="uq_sim_policy_reference"),
    )
    op.create_index(
        "ix_sim_policies_merchant_created", "simulated_policies", ["merchant_id", "created_at"]
    )
    op.create_index(
        "ix_sim_policies_merchant_status", "simulated_policies", ["merchant_id", "policy_status"]
    )
    op.create_table(
        "simulated_policy_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("merchant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("demo_only", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "event_type IN ('SIMULATION_REQUESTED', 'SIMULATED_POLICY_CREATED', "
            "'SIMULATED_POLICY_ACTIVE', 'SIMULATED_POLICY_EXPIRED', "
            "'SIMULATED_POLICY_CANCELLED', 'SIMULATION_FAILED')",
            name="ck_sim_policy_event_type",
        ),
        sa.CheckConstraint("sequence_number > 0", name="ck_sim_policy_event_sequence_positive"),
        sa.CheckConstraint("demo_only = true", name="ck_sim_policy_event_demo_only"),
        sa.ForeignKeyConstraint(["policy_id"], ["simulated_policies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("policy_id", "sequence_number", name="uq_sim_policy_event_sequence"),
    )
    op.create_index(
        "ix_sim_policy_events_policy_created",
        "simulated_policy_events",
        ["policy_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_sim_policy_events_policy_created", table_name="simulated_policy_events")
    op.drop_table("simulated_policy_events")
    op.drop_index("ix_sim_policies_merchant_status", table_name="simulated_policies")
    op.drop_index("ix_sim_policies_merchant_created", table_name="simulated_policies")
    op.drop_table("simulated_policies")
    op.drop_index("ix_sim_confirmations_merchant_created", table_name="simulation_confirmations")
    op.drop_table("simulation_confirmations")
