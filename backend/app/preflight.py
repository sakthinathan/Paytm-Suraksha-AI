"""Deployment preflight validation command for staging and production environments."""

from __future__ import annotations

import argparse
import json
import sys
from urllib.parse import urlsplit

from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings


def run_preflight(*, settings: Settings | None = None, check_db: bool = False) -> dict[str, object]:
    """Validate application configuration and optionally verify database readiness without exposing secrets."""
    resolved = settings if settings is not None else Settings()
    db_url = resolved.sqlalchemy_database_url
    db_dialect = db_url.split("://", 1)[0].split("+", 1)[0]
    supabase_host = urlsplit(resolved.supabase_url).hostname or ""

    summary: dict[str, object] = {
        "status": "ok",
        "app_env": resolved.app_env.lower(),
        "database_dialect": db_dialect,
        "supabase_configured": bool(supabase_host),
        "supabase_host": supabase_host,
        "invoice_storage_provider": resolved.invoice_storage_provider,
        "ai_mode": resolved.resolved_ai_mode,
        "openai_configured": bool(resolved.openai_api_key.strip()),
        "invoice_extraction_provider": resolved.invoice_extraction_provider,
        "admin_user_count": len(resolved.admin_user_id_set),
        "dev_auth_enabled": resolved.dev_auth_enabled,
        "metrics_enabled": resolved.metrics_enabled,
        "cors_origin_count": len(resolved.cors_origin_list),
        "database_checked": False,
    }

    if check_db:
        engine = create_engine(db_url, pool_pre_ping=True)
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                alembic_rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            summary["database_checked"] = True
            summary["alembic_version"] = str(alembic_rev)
        finally:
            engine.dispose()

    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate deployment environment and database readiness")
    parser.add_argument(
        "--check-db",
        action="store_true",
        help="Verify database connectivity and alembic_version without printing credentials",
    )
    args = parser.parse_args(argv)

    try:
        result = run_preflight(check_db=args.check_db)
    except (ValidationError, SQLAlchemyError, ValueError) as exc:
        print(
            json.dumps({"status": "failed", "error_type": type(exc).__name__, "detail": str(exc)}),
            file=sys.stderr,
        )
        return 1

    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
