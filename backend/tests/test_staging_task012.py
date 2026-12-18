import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from test_database import create_test_engine, reset_postgres_data

from app import admin_provision
from app.core.config import Settings
from app.models.platform import PlatformAuditLog
from app.preflight import run_preflight
from scripts.staging_smoke_test import run_smoke_tests


def test_admin_provisioning_and_audit_trail(tmp_path, monkeypatch) -> None:
    engine = create_test_engine(tmp_path, "admin_provision.db")
    reset_postgres_data(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(admin_provision, "SessionLocal", factory)

    uid = uuid.uuid4()
    granted = admin_provision.grant_admin_role(uid, operator="task012-test")
    assert granted["status"] == "granted"
    assert granted["role"] == "ADMIN"

    admins = admin_provision.list_admin_roles()
    assert any(a["auth_user_id"] == str(uid) for a in admins)

    revoked = admin_provision.revoke_admin_role(uid, fallback_role="MERCHANT")
    assert revoked["status"] == "revoked"
    assert revoked["role"] == "MERCHANT"
    assert admin_provision.list_admin_roles() == []

    with factory() as db:
        logs = list(
            db.scalars(
                select(PlatformAuditLog).where(PlatformAuditLog.actor_auth_user_id == uid)
            )
        )
        assert [log.action for log in logs] == ["admin.role_provisioned", "admin.role_revoked"]


def test_preflight_staging_summary_never_exposes_secrets() -> None:
    secret_key = "sk-test-super-secret-value-do-not-leak"
    svc_key = "service-role-super-secret-do-not-leak"
    settings = Settings(
        app_env="staging",
        database_url="postgresql+psycopg://app_user:secret_pass@db.example.com:5432/suraksha?sslmode=require",
        cors_origins="https://staging.suraksha.example.com",
        supabase_url="https://demo.supabase.co",
        supabase_anon_key="anon-public-key",
        supabase_service_role_key=svc_key,
        invoice_storage_provider="supabase",
        ai_mode="real",
        invoice_extraction_provider="openai",
        invoice_extraction_model="gpt-4.1-mini",
        openai_api_key=secret_key,
        admin_user_ids="00000000-0000-4000-8000-000000000099",
        dev_auth_enabled=False,
        metrics_enabled=True,
        metrics_bearer_token="m" * 32,
    )
    summary = run_preflight(settings=settings, check_db=False)
    serialized = json.dumps(summary)
    assert summary["status"] == "ok"
    assert summary["ai_mode"] == "real"
    assert summary["openai_configured"] is True
    assert summary["admin_user_count"] == 1
    assert secret_key not in serialized
    assert svc_key not in serialized
    assert "secret_pass" not in serialized


def test_staging_smoke_test_checks_all_portal_auth_boundaries() -> None:
    seen: list[str] = []

    def fake_requester(url: str, *, headers=None):
        del headers
        seen.append(url)
        if url.endswith(("/health/live", "/health/ready", "/health")):
            return 200, '{"status":"ok"}'
        return 401, '{"detail":"Bearer token required"}'

    results = run_smoke_tests("https://api-staging.suraksha.example.com", requester=fake_requester)
    assert len(results) == 9
    assert all(r.passed for r in results)
    assert any(u.endswith("/api/v1/admin/overview") for u in seen)
    assert any(u.endswith("/api/v1/consumer/me") for u in seen)
    assert any(u.endswith("/api/v1/ai/status") for u in seen)
