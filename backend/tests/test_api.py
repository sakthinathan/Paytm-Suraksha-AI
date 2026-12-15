from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_database_connection() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_onboarding_and_read_merchant(tmp_path, monkeypatch) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.core.database import Base, get_db
    from app.models import Merchant  # noqa: F401

    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        created = client.post("/api/v1/merchants", json={
            "display_name": "Asha Rao", "phone": "9876543210",
            "business_name": "Asha Stores", "preferred_language": "en"
        })
        assert created.status_code == 201
        merchant = created.json()
        fetched = client.get(f"/api/v1/merchants/{merchant['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["business_name"] == "Asha Stores"
        duplicate = client.post("/api/v1/merchants", json={
            "display_name": "Other", "phone": "9876543210", "business_name": "Other Stores"
        })
        assert duplicate.status_code == 409
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
