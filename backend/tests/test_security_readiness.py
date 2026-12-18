"""Security and staging-readiness verification tests."""

import io
import json
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from test_database import create_test_engine, reset_postgres_data

from app.core import auth
from app.core.config import Settings
from app.core.database import get_db
from app.main import app
from app.preflight import main as preflight_main
from app.preflight import run_preflight
from scripts.staging_smoke_test import main as smoke_main
from scripts.staging_smoke_test import run_smoke_tests
from tests.test_insurance import ISSUER, SECRET, auth_headers
from tests.test_invoices import pdf_bytes


def _valid_remote_kwargs(env: str) -> dict[str, object]:
    return {
        "app_env": env,
        "database_url": "postgresql+psycopg://runtime:secret-db-pass@db.example.com:5432/suraksha",
        "cors_origins": "https://staging.example.com",
        "supabase_url": "https://project-ref.supabase.co",
        "supabase_anon_key": "anon-key",
        "supabase_service_role_key": "super-secret-service-role-key",
        "supabase_jwt_secret": "super-secret-jwt-key-at-least-32-chars",
        "invoice_storage_provider": "supabase",
        "invoice_storage_bucket": "invoices-demo",
        "metrics_enabled": True,
        "metrics_bearer_token": "metrics-secret-token-at-least-32-chars",
        "dev_auth_enabled": False,
    }


@pytest.mark.parametrize("env", ["staging", "production"])
def test_staging_and_production_require_safe_settings(env: str):
    valid = Settings(**_valid_remote_kwargs(env))
    assert valid.app_env == env

    # Missing HTTPS SUPABASE_URL
    with pytest.raises(ValidationError, match="SUPABASE_URL"):
        Settings(**{**_valid_remote_kwargs(env), "supabase_url": "http://project-ref.supabase.co"})

    # Non-PostgreSQL DATABASE_URL
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(**{**_valid_remote_kwargs(env), "database_url": "sqlite:///./suraksha.db"})

    # Wildcard or HTTP CORS_ORIGINS
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(**{**_valid_remote_kwargs(env), "cors_origins": "http://localhost:5173"})
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(**{**_valid_remote_kwargs(env), "cors_origins": "https://*.example.com"})

    # Local invoice storage forbidden
    with pytest.raises(ValidationError, match="Local invoice storage"):
        Settings(**{**_valid_remote_kwargs(env), "invoice_storage_provider": "local"})

    # Dev auth forbidden
    with pytest.raises(ValidationError, match="DEV_AUTH_ENABLED"):
        Settings(**{**_valid_remote_kwargs(env), "dev_auth_enabled": True})


def test_preflight_never_exposes_secrets(capsys, monkeypatch):
    kwargs = _valid_remote_kwargs("staging")
    settings = Settings(**kwargs)
    summary = run_preflight(settings=settings, check_db=False)
    assert summary["status"] == "ok"
    assert summary["app_env"] == "staging"
    assert summary["database_dialect"] == "postgresql"
    serialized = json.dumps(summary)
    for secret in (
        "secret-db-pass",
        "super-secret-service-role-key",
        "super-secret-jwt-key-at-least-32-chars",
        "metrics-secret-token-at-least-32-chars",
    ):
        assert secret not in serialized

    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./suraksha.db")
    assert preflight_main([]) == 1
    captured = capsys.readouterr()
    assert "failed" in captured.err


def test_smoke_test_checks_and_no_token_leak(capsys, monkeypatch):
    def fake_requester(url: str, *, headers=None):
        if url.endswith(("/health/live", "/health/ready", "/health")):
            return 200, '{"status":"ok"}'
        if headers and "Authorization" in headers:
            return 200, "[]"
        return 401, '{"detail":"Unauthorized"}'

    results = run_smoke_tests("https://staging.example.com", token="secret-jwt-token", requester=fake_requester)
    assert all(item.passed for item in results)
    assert len(results) == 13

    monkeypatch.setattr("scripts.staging_smoke_test._http_request", fake_requester)
    assert smoke_main(["--base-url", "https://staging.example.com", "--token", "secret-jwt-token"]) == 0
    out = capsys.readouterr().out
    assert "secret-jwt-token" not in out


@pytest.fixture
def security_client(tmp_path, monkeypatch):
    from app import main

    main.rate_limiter.reset()
    settings = Settings(
        app_env="test",
        supabase_url=ISSUER.removesuffix("/auth/v1"),
        supabase_jwt_secret=SECRET,
        invoice_storage_provider="local",
        invoice_local_storage_dir=str(tmp_path / "private"),
        invoice_max_file_size_bytes=1024,
        api_rate_limit_per_minute=20,
        auth_rate_limit_per_minute=5,
    )
    engine = create_test_engine(tmp_path, "security_readiness.db")
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "settings", settings)
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, engine
    app.dependency_overrides.clear()
    main.rate_limiter.reset()
    reset_postgres_data(engine)
    engine.dispose()


def test_dev_auth_rejected_outside_development_and_health_readiness(security_client, monkeypatch):
    client, _engine = security_client
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200

    # Dev token header/bearer rejected in non-development env
    rejected = client.get(
        "/api/v1/merchants/me",
        headers={"Authorization": "Bearer dev:00000000-0000-4000-8000-000000000800"},
    )
    assert rejected.status_code == 401

    # Readiness returns 503 when database check fails
    from app import main

    class BrokenEngine:
        def connect(self):
            raise SQLAlchemyError("db down")

    monkeypatch.setattr(main, "engine", BrokenEngine())
    assert client.get("/health/ready").status_code == 503


def test_upload_validation_invoice_isolation_consent_revocation_and_rate_limit(security_client):
    client, _engine = security_client
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    headers_a = auth_headers(user_a)
    headers_b = auth_headers(user_b)

    for idx, hdrs in enumerate((headers_a, headers_b)):
        res = client.post(
            "/api/v1/auth/profile",
            headers=hdrs,
            json={
                "owner_name": f"Owner {idx}",
                "business_name": f"Store {idx}",
                "business_type": "retail",
                "phone": f"987654320{idx}",
                "email": f"owner{idx}@example.com",
                "preferred_language": "en",
                "city": "Chennai",
                "state": "Tamil Nadu",
            },
        )
        assert res.status_code == 201

    consent = client.post(
        "/api/v1/consents",
        headers=headers_a,
        json={"consent_type": "invoice_processing", "consent_text_version": "v1"},
    )
    assert consent.status_code == 201
    consent_id = consent.json()["id"]

    # Invalid file content rejected
    bad_content = client.post(
        "/api/v1/invoices/upload",
        headers=headers_a,
        files={"file": ("fake.pdf", io.BytesIO(b"not-a-pdf"), "application/pdf")},
    )
    assert bad_content.status_code in (400, 415, 422)

    # Oversized upload rejected (> 1024 bytes in test settings)
    oversized = client.post(
        "/api/v1/invoices/upload",
        headers=headers_a,
        files={"file": ("big.pdf", io.BytesIO(b"%PDF-1.4\n" + b"0" * 2048), "application/pdf")},
    )
    assert oversized.status_code in (400, 413, 422)

    # Valid upload -> download has no-store -> cross-merchant blocked -> consent revocation blocks download
    uploaded = client.post(
        "/api/v1/invoices/upload",
        headers=headers_a,
        files={"file": ("valid.pdf", io.BytesIO(pdf_bytes()), "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    invoice_id = uploaded.json()["invoice"]["invoice_id"]

    downloaded = client.get(f"/api/v1/invoices/{invoice_id}/file", headers=headers_a)
    assert downloaded.status_code == 200
    assert "no-store" in downloaded.headers.get("cache-control", "")

    assert client.get(f"/api/v1/invoices/{invoice_id}/file", headers=headers_b).status_code in (403, 404)

    revoked = client.post(f"/api/v1/consents/{consent_id}/revoke", headers=headers_a)
    assert revoked.status_code == 200
    assert client.get(f"/api/v1/invoices/{invoice_id}/file", headers=headers_a).status_code == 403

    # Rate limit triggers 429 with Retry-After
    statuses = [client.get("/api/v1/merchants/me", headers=headers_a).status_code for _ in range(25)]
    assert 429 in statuses
