"""Protect audit and lifecycle evidence from update or deletion.

Revision ID: 0007_append_only_history
Revises: 0006_simulated_policy_lifecycle
"""

from alembic import op

revision = "0007_append_only_history"
down_revision = "0006_simulated_policy_lifecycle"
branch_labels = None
depends_on = None

TABLES = (
    "audit_logs",
    "event_suppressions",
    "quote_decisions",
    "risk_events",
    "simulation_confirmations",
    "simulated_policy_events",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "CREATE FUNCTION suraksha_reject_history_mutation() RETURNS trigger "
            "LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION "
            "'append-only history cannot be changed'; END; $$"
        )
        for table in TABLES:
            op.execute(
                f"CREATE TRIGGER trg_{table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION suraksha_reject_history_mutation()"
            )
    elif bind.dialect.name == "sqlite":
        for table in TABLES:
            for operation in ("UPDATE", "DELETE"):
                op.execute(
                    f"CREATE TRIGGER trg_{table}_reject_{operation.lower()} "
                    f"BEFORE {operation} ON {table} BEGIN "
                    "SELECT RAISE(ABORT, 'append-only history cannot be changed'); END"
                )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_append_only ON {table}")
        op.execute("DROP FUNCTION IF EXISTS suraksha_reject_history_mutation()")
    elif bind.dialect.name == "sqlite":
        for table in TABLES:
            for operation in ("UPDATE", "DELETE"):
                op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_reject_{operation.lower()}")
