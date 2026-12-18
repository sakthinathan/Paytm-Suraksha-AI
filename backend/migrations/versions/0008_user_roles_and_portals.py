"""Add user roles, consumer profiles/consents, and platform audit logs.

Revision ID: 0008_user_roles_and_portals
Revises: 0007_append_only_history
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_user_roles_and_portals"
down_revision = "0007_append_only_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_roles",
        sa.Column("auth_user_id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("role IN ('MERCHANT', 'CONSUMER', 'ADMIN')", name="ck_user_roles_role"),
    )

    op.create_table(
        "consumer_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("auth_user_id", sa.Uuid(as_uuid=True), nullable=False, unique=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("preferred_language", sa.String(length=32), nullable=False, server_default="en"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "consumer_consents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "consumer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("consumer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("consent_type", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("consent_text_version", sa.String(length=32), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("status IN ('granted', 'revoked')", name="ck_consumer_consents_status"),
        sa.CheckConstraint(
            "consent_type IN ('education_personalization', 'ai_assistant_processing', "
            "'product_discovery_updates')",
            name="ck_consumer_consents_type",
        ),
    )
    op.create_index(
        "ix_consumer_consents_consumer_type_created",
        "consumer_consents",
        ["consumer_id", "consent_type", "created_at"],
    )
    op.create_index(
        "uq_consumer_consents_one_active_per_type",
        "consumer_consents",
        ["consumer_id", "consent_type"],
        unique=True,
        postgresql_where=sa.text("status = 'granted'"),
        sqlite_where=sa.text("status = 'granted'"),
    )

    op.create_table(
        "platform_audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("actor_auth_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(length=16), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_platform_audit_logs_actor_created",
        "platform_audit_logs",
        ["actor_auth_user_id", "created_at"],
    )

    # Backfill existing merchants into user_roles safely
    op.execute(
        "INSERT INTO user_roles (auth_user_id, role) "
        "SELECT DISTINCT auth_user_id, 'MERCHANT' FROM merchants "
        "WHERE auth_user_id IS NOT NULL AND NOT EXISTS ("
        "SELECT 1 FROM user_roles WHERE user_roles.auth_user_id = merchants.auth_user_id"
        ")"
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "CREATE TRIGGER trg_platform_audit_logs_append_only "
            "BEFORE UPDATE OR DELETE ON platform_audit_logs "
            "FOR EACH ROW EXECUTE FUNCTION suraksha_reject_history_mutation()"
        )
    elif bind.dialect.name == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"CREATE TRIGGER trg_platform_audit_logs_reject_{operation.lower()} "
                f"BEFORE {operation} ON platform_audit_logs BEGIN "
                "SELECT RAISE(ABORT, 'append-only history cannot be changed'); END"
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "DROP TRIGGER IF EXISTS trg_platform_audit_logs_append_only ON platform_audit_logs"
        )
    elif bind.dialect.name == "sqlite":
        for operation in ("UPDATE", "DELETE"):
            op.execute(
                f"DROP TRIGGER IF EXISTS trg_platform_audit_logs_reject_{operation.lower()}"
            )

    op.drop_index("ix_platform_audit_logs_actor_created", table_name="platform_audit_logs")
    op.drop_table("platform_audit_logs")
    op.drop_index("uq_consumer_consents_one_active_per_type", table_name="consumer_consents")
    op.drop_index("ix_consumer_consents_consumer_type_created", table_name="consumer_consents")
    op.drop_table("consumer_consents")
    op.drop_table("consumer_profiles")
    op.drop_table("user_roles")
