import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core import auth
from app.core.config import Settings
from app.core.database import Base, get_db
from app.main import app
from app.models import AuditLog, Merchant
from app.schemas.consent import ConsentType
from app.services.consent_service import ConsentRequiredError, assert_active_consent

SECRET = "task-002-test-only-secret-key-which-is-very-long-32chars"
ISSUER = "https://project-ref.supabase.co/auth/v1"


def make_token(user_id: uuid.UUID, *, expired: bool = False, secret: str = SECRET) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "iss": ISSUER,
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(minutes=1) if expired else now + timedelta(minutes=30),
            "email": "merchant@example.com",
        },
        secret,
        algorithm="HS256",
    )


@pytest.fixture
def api(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: Settings(
            app_env="test", supabase_url=ISSUER.removesuffix("/auth/v1"), supabase_jwt_secret=SECRET
        ),
    )
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, test_session
    app.dependency_overrides.clear()
    engine.dispose()


def auth_headers(user_id: uuid.UUID, **token_options) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(user_id, **token_options)}"}


def profile_payload(phone: str = "9876543210") -> dict[str, str]:
    return {
        "owner_name": "Asha Rao",
        "business_name": "Asha Stores",
        "business_type": "retail",
        "phone": phone,
        "email": "asha@example.com",
        "preferred_language": "en",
        "city": "Chennai",
        "state": "Tamil Nadu",
    }


def create_profile(client: TestClient, user_id: uuid.UUID, phone: str = "9876543210") -> dict:
    response = client.post(
        "/api/v1/auth/profile", headers=auth_headers(user_id), json=profile_payload(phone)
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_health_remains_available(api) -> None:
    client, _ = api
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-request-id"]
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").status_code == 200


def test_production_settings_reject_unsafe_defaults() -> None:
    with pytest.raises(ValueError, match="PostgreSQL"):
        Settings(
            app_env="production",
            supabase_url="https://example.supabase.co",
            invoice_storage_provider="supabase",
            supabase_service_role_key="test-only",
        )
    with pytest.raises(ValueError, match="explicit HTTPS"):
        Settings(
            app_env="production",
            database_url="postgresql://user:pass@localhost/db",
            supabase_url="https://example.supabase.co",
            cors_origins="http://localhost:5173",
            invoice_storage_provider="supabase",
            supabase_service_role_key="test-only",
        )


def test_local_development_auth_cannot_be_enabled_outside_development() -> None:
    with pytest.raises(ValueError, match="only when APP_ENV=development"):
        Settings(
            app_env="production", dev_auth_enabled=True, supabase_url="https://example.supabase.co"
        )


def test_postgres_urls_use_psycopg_v3_driver() -> None:
    assert (
        Settings(database_url="postgres://user:pass@host/db").sqlalchemy_database_url
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert (
        Settings(database_url="postgresql://user:pass@host/db").sqlalchemy_database_url
        == "postgresql+psycopg://user:pass@host/db"
    )


def test_local_token_is_accepted_only_with_explicit_development_settings() -> None:
    user_id = uuid.uuid4()
    settings = Settings(app_env="development", dev_auth_enabled=True)
    assert auth.verify_access_token(f"dev:{user_id}", settings).id == user_id
    with pytest.raises(jwt.InvalidTokenError):
        auth.verify_access_token(
            f"dev:{user_id}", Settings(app_env="development", dev_auth_enabled=False)
        )


def test_unauthenticated_requests_and_invalid_or_expired_tokens_are_rejected(api) -> None:
    client, _ = api
    user_id = uuid.uuid4()
    assert client.get("/api/v1/merchants/me").status_code == 401
    assert client.post("/api/v1/auth/profile", json=profile_payload()).status_code == 401
    assert (
        client.get("/api/v1/merchants/me", headers={"Authorization": "Bearer junk"}).status_code
        == 401
    )
    assert (
        client.get("/api/v1/merchants/me", headers=auth_headers(user_id, expired=True)).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/merchants/me",
            headers=auth_headers(user_id, secret="wrong-secret-that-is-also-32-characters-long"),
        ).status_code
        == 401
    )


def test_profile_creation_update_and_cross_merchant_access_are_scoped(api) -> None:
    client, _ = api
    owner_id, other_id = uuid.uuid4(), uuid.uuid4()
    created = create_profile(client, owner_id)
    assert created["auth_user_id"] == str(owner_id)
    assert created["business_name"] == "Asha Stores"
    assert client.get("/api/v1/merchants/me", headers=auth_headers(owner_id)).status_code == 200
    assert client.get("/api/v1/merchants/me", headers=auth_headers(other_id)).status_code == 404
    assert (
        client.get(f"/api/v1/merchants/{created['id']}", headers=auth_headers(other_id)).status_code
        == 404
    )
    assert (
        client.patch(
            "/api/v1/merchants/me", headers=auth_headers(other_id), json={"city": "Delhi"}
        ).status_code
        == 404
    )
    updated = client.patch(
        "/api/v1/merchants/me", headers=auth_headers(owner_id), json={"city": "Madurai"}
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Madurai"


def test_only_one_profile_can_be_created_for_a_supabase_user(api) -> None:
    client, _ = api
    user_id = uuid.uuid4()
    create_profile(client, user_id)
    response = client.post(
        "/api/v1/auth/profile", headers=auth_headers(user_id), json=profile_payload("9876543211")
    )
    assert response.status_code == 409


def test_invalid_profile_input_is_rejected(api) -> None:
    client, _ = api
    response = client.post(
        "/api/v1/auth/profile", headers=auth_headers(uuid.uuid4()), json=profile_payload("abc")
    )
    assert response.status_code == 422


def test_consent_grant_revoke_history_reconsent_and_audit(api) -> None:
    client, test_session = api
    user_id = uuid.uuid4()
    profile = create_profile(client, user_id)
    headers = auth_headers(user_id)

    db = test_session()
    merchant = db.get(Merchant, uuid.UUID(profile["id"]))
    with pytest.raises(ConsentRequiredError):
        assert_active_consent(db, merchant, ConsentType.PAYMENT_EVENT_PROCESSING)
    db.close()

    grant = client.post(
        "/api/v1/consents",
        headers=headers,
        json={"consent_type": "payment_event_processing", "consent_text_version": "v1"},
    )
    assert grant.status_code == 201, grant.text
    first_id = grant.json()["id"]
    assert grant.json()["purpose"]

    current = client.get("/api/v1/consents/me", headers=headers)
    assert current.status_code == 200
    selected = next(
        row for row in current.json() if row["consent_type"] == "payment_event_processing"
    )
    assert selected["status"] == "granted"
    assert all(
        row["status"] == "not_granted"
        for row in current.json()
        if row["consent_type"] != "payment_event_processing"
    )

    db = test_session()
    merchant = db.get(Merchant, uuid.UUID(profile["id"]))
    assert_active_consent(db, merchant, ConsentType.PAYMENT_EVENT_PROCESSING)
    db.close()

    duplicate = client.post(
        "/api/v1/consents",
        headers=headers,
        json={"consent_type": "payment_event_processing", "consent_text_version": "v1"},
    )
    assert duplicate.status_code == 409
    revoked = client.post(f"/api/v1/consents/{first_id}/revoke", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    assert revoked.json()["revoked_at"]

    db = test_session()
    merchant = db.get(Merchant, uuid.UUID(profile["id"]))
    with pytest.raises(ConsentRequiredError):
        assert_active_consent(db, merchant, ConsentType.PAYMENT_EVENT_PROCESSING)
    db.close()

    history = client.get("/api/v1/consents/history", headers=headers)
    assert history.status_code == 200
    assert len(history.json()) == 1
    reconsent = client.post(
        "/api/v1/consents",
        headers=headers,
        json={"consent_type": "payment_event_processing", "consent_text_version": "v2"},
    )
    assert reconsent.status_code == 201
    assert reconsent.json()["id"] != first_id
    assert reconsent.json()["consent_text_version"] == "v2"
    history = client.get("/api/v1/consents/history", headers=headers)
    assert len(history.json()) == 2
    assert {row["status"] for row in history.json()} == {"granted", "revoked"}

    db = test_session()
    actions = db.scalars(
        select(AuditLog).where(AuditLog.merchant_id == uuid.UUID(profile["id"]))
    ).all()
    assert [item.action for item in actions].count("consent.granted") == 2
    assert [item.action for item in actions].count("consent.revoked") == 1
    db.close()


def test_user_cannot_revoke_another_merchants_consent(api) -> None:
    client, _ = api
    owner, other = uuid.uuid4(), uuid.uuid4()
    profile = create_profile(client, owner)
    grant = client.post(
        "/api/v1/consents",
        headers=auth_headers(owner),
        json={"consent_type": "invoice_processing", "consent_text_version": "v1"},
    ).json()
    response = client.post(f"/api/v1/consents/{grant['id']}/revoke", headers=auth_headers(other))
    assert response.status_code == 404
    assert profile["auth_user_id"] == str(owner)


def test_consent_endpoints_require_authentication(api) -> None:
    client, _ = api
    assert client.get("/api/v1/consents/me").status_code == 401
    assert client.get("/api/v1/consents/history").status_code == 401
    assert (
        client.post(
            "/api/v1/consents",
            json={"consent_type": "invoice_processing", "consent_text_version": "v1"},
        ).status_code
        == 401
    )


def test_identity_migration_preserves_existing_merchant_rows(tmp_path, monkeypatch) -> None:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    database_path = tmp_path / "legacy.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    auth.get_settings.cache_clear()
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "0001_merchants")
    legacy_engine = create_engine(f"sqlite:///{database_path}")
    with legacy_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO merchants (id, display_name, phone, business_name, preferred_language, status) "
                "VALUES ('f5a2e31e-0407-4a45-b829-f9aa94940599', 'Legacy Owner', '9876543210', "
                "'Legacy Shop', 'en', 'active')"
            )
        )
    legacy_engine.dispose()

    command.upgrade(cfg, "head")
    migrated_engine = create_engine(f"sqlite:///{database_path}")
    with migrated_engine.connect() as connection:
        row = connection.execute(
            text("SELECT owner_name, business_type, auth_user_id FROM merchants")
        ).one()
        assert row.owner_name == "Legacy Owner"
        assert row.business_type == "other"
        assert row.auth_user_id is None
    migrated_engine.dispose()
    auth.get_settings.cache_clear()
