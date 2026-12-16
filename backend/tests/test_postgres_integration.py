"""PostgreSQL-backed integration smoke tests, enabled in CI via TEST_POSTGRES_URL."""

import os
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from test_database import create_test_engine, reset_postgres_data

from app.core import auth
from app.core.config import Settings
from app.core.database import get_db
from app.main import app

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="TEST_POSTGRES_URL is not configured")
JWT_SECRET = "postgres-integration-test-secret-with-32-characters"
ISSUER = "https://project-ref.supabase.co/auth/v1"


def token(user_id: uuid.UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        JWT_SECRET,
        algorithm="HS256",
    )


@pytest.fixture
def postgres_client(monkeypatch, tmp_path):
    engine = create_test_engine(tmp_path, "unused.db")
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: Settings(
            app_env="test",
            supabase_url=ISSUER.removesuffix("/auth/v1"),
            supabase_jwt_secret=JWT_SECRET,
        ),
    )
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, engine
    app.dependency_overrides.clear()
    reset_postgres_data(engine)
    engine.dispose()


def test_postgres_auth_consent_and_merchant_isolation(postgres_client):
    client, engine = postgres_client
    first_user, second_user = uuid.uuid4(), uuid.uuid4()
    first_headers = {"Authorization": f"Bearer {token(first_user)}"}
    second_headers = {"Authorization": f"Bearer {token(second_user)}"}
    profile = {
        "owner_name": "PG Integration",
        "business_name": f"Postgres {first_user.hex[:8]}",
        "business_type": "retail",
        "phone": "9876543210",
        "email": "pg-test@example.com",
        "preferred_language": "en",
        "city": "Chennai",
        "state": "Tamil Nadu",
    }
    assert client.get("/api/v1/merchants/me").status_code == 401
    created = client.post("/api/v1/auth/profile", headers=first_headers, json=profile)
    assert created.status_code == 201, created.text
    merchant_id = created.json()["id"]
    assert client.get("/api/v1/merchants/me", headers=second_headers).status_code == 404
    assert client.get(f"/api/v1/merchants/{merchant_id}", headers=second_headers).status_code == 404

    grant = client.post(
        "/api/v1/consents",
        headers=first_headers,
        json={"consent_type": "invoice_processing", "consent_text_version": "test-v1"},
    )
    assert grant.status_code == 201, grant.text
    history = client.get("/api/v1/consents/history", headers=first_headers)
    assert history.status_code == 200
    assert any(row["consent_type"] == "invoice_processing" for row in history.json())

    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1
