"""Tests for Task 010 AI-first architecture, readiness checks, mode separation, and safety."""

import io
import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from test_database import create_test_engine, reset_postgres_data

from app.core import auth
from app.core.config import Settings
from app.core.database import get_db
from app.main import app
from app.models import EventRuleVersion
from app.services.ai import AIService, reset_ai_tracker
from tests.test_insurance import ISSUER, PRODUCT_ID, SECRET, _seed_catalogue, auth_headers
from tests.test_invoices import pdf_bytes


@pytest.fixture
def ai_api(tmp_path, monkeypatch):
    reset_ai_tracker()
    from app import main

    main.rate_limiter.reset()
    engine = create_test_engine(tmp_path, "ai_core.db")
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    _seed_catalogue(factory)
    with factory() as db:
        if db.scalar(select(EventRuleVersion).where(EventRuleVersion.active.is_(True))) is None:
            db.add(
                EventRuleVersion(
                    rule_version="demo-v1",
                    configuration={
                        "minimum_amount": "5000.00",
                        "rolling_window_seconds": 86400,
                        "daily_opportunity_limit": 2,
                        "minimum_interval_seconds": 1800,
                        "supported_event_types": ["supplier_payment"],
                        "supported_categories": ["inventory_restock", "inventory_purchase"],
                    },
                    active=True,
                )
            )
            db.commit()

    def set_settings(**overrides):
        cfg = Settings(
            app_env="test",
            supabase_url=ISSUER.removesuffix("/auth/v1"),
            supabase_jwt_secret=SECRET,
            invoice_storage_provider="local",
            invoice_local_storage_dir=str(tmp_path / "private"),
            **overrides,
        )
        monkeypatch.setattr(auth, "get_settings", lambda: cfg)
        monkeypatch.setattr("app.api.ai.get_settings", lambda: cfg)
        monkeypatch.setattr("app.services.invoices.extraction_service.get_settings", lambda: cfg, raising=False)
        monkeypatch.setattr("app.services.ai.service.get_settings", lambda: cfg)
        return cfg

    set_settings()
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, factory, set_settings
    app.dependency_overrides.clear()
    main.rate_limiter.reset()
    reset_ai_tracker()
    reset_postgres_data(engine)
    engine.dispose()


def _onboard_with_consents(client: TestClient, user_id: uuid.UUID, phone: str) -> dict[str, str]:
    hdrs = auth_headers(user_id)
    assert (
        client.post(
            "/api/v1/auth/profile",
            headers=hdrs,
            json={
                "owner_name": "AI Merchant",
                "business_name": "AI Kirana [DEMO]",
                "business_type": "retail",
                "phone": phone,
                "email": f"ai-{phone}@example.com",
                "preferred_language": "en",
                "city": "Bengaluru",
                "state": "Karnataka",
            },
        ).status_code
        == 201
    )
    for ctype in (
        "payment_event_processing",
        "restocking_detection",
        "invoice_processing",
        "insurance_offer_notifications",
    ):
        assert (
            client.post(
                "/api/v1/consents",
                headers=hdrs,
                json={"consent_type": ctype, "consent_text_version": "v1"},
            ).status_code
            == 201
        )
    return hdrs


def test_simulated_ai_mode_forbidden_in_production():
    with pytest.raises(ValidationError, match="SIMULATED AI_MODE"):
        Settings(
            app_env="production",
            ai_mode="simulated",
            database_url="postgresql+psycopg://u:p@db.example.com:5432/db",
            cors_origins="https://app.example.com",
            supabase_url="https://proj.supabase.co",
            supabase_service_role_key="service-role-key",
            invoice_storage_provider="supabase",
        )


def test_invalid_or_missing_api_key_marks_real_ai_unavailable_without_mock_fallback(ai_api):
    client, _factory, set_settings = ai_api
    hdrs = _onboard_with_consents(client, uuid.uuid4(), "9876500001")

    # Missing key in real mode
    set_settings(ai_mode="real", invoice_extraction_provider="mock", openai_api_key="", invoice_extraction_model="gpt-4o-mini")
    status_res = client.get("/api/v1/ai/status", headers=hdrs)
    assert status_res.status_code == 200
    assert status_res.json()["available"] is False
    assert status_res.json()["status_label"] == "UNAVAILABLE"
    assert status_res.json()["is_simulated"] is False

    # Invalid/placeholder key
    set_settings(ai_mode="real", invoice_extraction_provider="openai", openai_api_key="<placeholder>", invoice_extraction_model="gpt-4o-mini")
    bad_key_status = client.get("/api/v1/ai/status", headers=hdrs)
    assert bad_key_status.json()["available"] is False

    # Invoice processing must fail safely and NOT fall back to MOCK_PROVIDER
    up = client.post(
        "/api/v1/invoices/upload",
        headers=hdrs,
        files={"file": ("real-fail.pdf", io.BytesIO(pdf_bytes()), "application/pdf")},
    )
    assert up.status_code == 201
    inv_id = up.json()["invoice"]["invoice_id"]
    proc = client.post(f"/api/v1/invoices/{inv_id}/process", headers=hdrs)
    assert proc.status_code == 502

    # Non-AI endpoints remain accessible
    assert client.get("/api/v1/merchants/me", headers=hdrs).status_code == 200
    assert client.get("/api/v1/consents/me", headers=hdrs).status_code == 200
    assert client.get(f"/api/v1/invoices/{inv_id}", headers=hdrs).json()["status"] == "FAILED"


def test_real_ai_provider_timeout_retries_and_malformed_response(monkeypatch):
    cfg = Settings(
        app_env="test",
        ai_mode="real",
        invoice_extraction_provider="openai",
        openai_api_key="sk-test-valid-looking-key-1234567890",
        invoice_extraction_model="gpt-4o-mini",
        invoice_extraction_retries=1,
        invoice_extraction_timeout_seconds=5.0,
    )
    service = AIService(cfg)
    assert service.get_status().available is True
    assert service.get_status().status_label == "CONFIGURED_UNVERIFIED"

    calls = {"count": 0}

    class TimeoutClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            calls["count"] += 1
            raise httpx.TimeoutException("timed out")

    monkeypatch.setattr("app.services.ai.openai_service.httpx.Client", TimeoutClient)
    monkeypatch.setattr("app.services.ai.openai_service.time.sleep", lambda _s: None)
    with pytest.raises(Exception, match="timed out"):
        service.analyze_restocking({"event": "test"})
    assert calls["count"] == 2  # 1 initial + 1 retry

    class MalformedClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            return httpx.Response(200, json={"output_text": "{not-valid-json"})

    monkeypatch.setattr("app.services.ai.openai_service.httpx.Client", MalformedClient)
    with pytest.raises(Exception, match="malformed"):
        service.explain_protection({"quote": "test"})


def test_real_ai_invoked_for_restocking_and_protection_with_consent_and_isolation(ai_api, monkeypatch):
    client, _factory, set_settings = ai_api
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    hdrs_a = _onboard_with_consents(client, user_a, "9876500011")
    hdrs_b = _onboard_with_consents(client, user_b, "9876500012")

    # Configure REAL AI mode
    set_settings(
        ai_mode="real",
        invoice_extraction_provider="openai",
        openai_api_key="sk-test-valid-looking-key-1234567890",
        invoice_extraction_model="gpt-4o-mini",
    )

    class MockRealOpenAIClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, _url, **kwargs):
            body = kwargs.get("json", {})
            schema_name = body["text"]["format"]["name"]
            if schema_name == "restocking_ai_analysis":
                payload = {
                    "pattern_summary": "Supplier restock transfer aligns with inventory replenishment.",
                    "reasoning": "INR 25,000 outbound transfer matches inventory_restock threshold.",
                    "uncertainty_notes": ["Single synthetic event only."],
                    "missing_context": ["Historical sales velocity."],
                }
            elif schema_name == "invoice_extraction":
                payload = {
                    "header": {
                        "supplier_name": "AI Supplier",
                        "supplier_gstin": None,
                        "invoice_number": "AI-100",
                        "invoice_date": datetime.now(UTC).date().isoformat(),
                        "merchant_name": "AI Kirana [DEMO]",
                        "merchant_gstin": None,
                        "currency": "INR",
                        "subtotal": "25000.00",
                        "taxable_amount": "25000.00",
                        "cgst": "0.00",
                        "sgst": "0.00",
                        "igst": "0.00",
                        "other_charges": "0.00",
                        "total_amount": "25000.00",
                        "purchase_category": "inventory_restock",
                    },
                    "items": [
                        {
                            "description": "Rice bags",
                            "product_code_or_hsn": "1006",
                            "quantity": "10",
                            "unit": "bag",
                            "unit_price": "2500.00",
                            "taxable_amount": "25000.00",
                            "gst_rate": "0",
                            "gst_amount": "0.00",
                            "line_total": "25000.00",
                            "product_category": "grocery",
                        }
                    ],
                }
            else:
                payload = {
                    "relevance_summary": "Stock protection aligns with your confirmed INR 25,000 invoice.",
                    "coverage_highlights": ["Illustrative stock protection up to INR 500,000."],
                    "key_exclusions": ["Demo exclusion applies."],
                    "ineligibility_reason": None,
                    "missing_information": ["Physical stock audit."],
                    "disclaimer": "DEMO / NON-BINDING: Not real insurance.",
                }
            return httpx.Response(200, json={"output_text": json.dumps(payload)})

    monkeypatch.setattr("app.services.ai.openai_service.httpx.Client", MockRealOpenAIClient)
    monkeypatch.setattr("app.services.invoices.providers.multimodal_provider.httpx.Client", MockRealOpenAIClient)

    # Create & evaluate synthetic event
    evt = client.post(
        "/api/v1/events/simulate",
        headers={**hdrs_a, "Idempotency-Key": "ai-evt-1"},
        json={
            "event_type": "supplier_payment",
            "amount": "25000.00",
            "currency": "INR",
            "category": "inventory_restock",
            "merchant_reference": "SIM-AI-001",
            "event_time": datetime.now(UTC).isoformat(),
        },
    ).json()
    client.post(f"/api/v1/events/{evt['event_id']}/evaluate", headers=hdrs_a)

    ai_restock = client.post(
        "/api/v1/ai/restocking-analysis",
        headers=hdrs_a,
        json={"payment_event_id": evt["event_id"]},
    )
    assert ai_restock.status_code == 200, ai_restock.text
    assert ai_restock.json()["ai_generated"] is True
    assert ai_restock.json()["is_simulated"] is False
    assert ai_restock.json()["provider"] == "OPENAI_RESPONSES"
    assert ai_restock.json()["deterministic_decision"] == "POTENTIAL_RESTOCKING"

    # Cross-merchant isolation
    assert (
        client.post(
            "/api/v1/ai/restocking-analysis",
            headers=hdrs_b,
            json={"payment_event_id": evt["event_id"]},
        ).status_code
        == 404
    )

    # Upload, process, review, confirm invoice
    up = client.post(
        "/api/v1/invoices/upload",
        headers=hdrs_a,
        files={"file": ("ai-inv.pdf", io.BytesIO(pdf_bytes()), "application/pdf")},
    )
    inv_id = up.json()["invoice"]["invoice_id"]
    today_str = datetime.now(UTC).date().isoformat()
    client.post(f"/api/v1/invoices/{inv_id}/process", headers=hdrs_a)
    client.patch(
        f"/api/v1/invoices/{inv_id}/review",
        headers=hdrs_a,
        json={
            "header": {
                "supplier_name": "AI Supplier",
                "supplier_gstin": None,
                "invoice_number": "AI-100",
                "invoice_date": today_str,
                "merchant_name": "AI Kirana [DEMO]",
                "merchant_gstin": None,
                "currency": "INR",
                "subtotal": "25000.00",
                "taxable_amount": "25000.00",
                "cgst": "0.00",
                "sgst": "0.00",
                "igst": "0.00",
                "other_charges": "0.00",
                "total_amount": "25000.00",
                "purchase_category": "inventory_restock",
            },
            "items": [
                {
                    "description": "Rice bags",
                    "product_code_or_hsn": "1006",
                    "quantity": "10",
                    "unit": "bag",
                    "unit_price": "2500.00",
                    "taxable_amount": "25000.00",
                    "gst_rate": "0",
                    "gst_amount": "0.00",
                    "line_total": "25000.00",
                    "product_category": "grocery",
                }
            ],
        },
    )
    assert client.post(f"/api/v1/invoices/{inv_id}/confirm", headers=hdrs_a).status_code == 200

    # Deterministic quote calculation remains unchanged
    quote = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**hdrs_a, "Idempotency-Key": "ai-quote-1"},
        json={"product_id": str(PRODUCT_ID), "invoice_id": inv_id, "sum_insured": "25000.00"},
    ).json()
    assert quote["premium"]["final_indicative_premium"] == "250.00"

    explain = client.post(
        "/api/v1/ai/protection-explanation",
        headers=hdrs_a,
        json={"quote_id": quote["quote_id"]},
    )
    assert explain.status_code == 200, explain.text
    assert explain.json()["ai_generated"] is True
    assert explain.json()["is_simulated"] is False
    assert explain.json()["indicative_premium"] == "250.00"

    # Cross-merchant isolation on protection explanation
    assert (
        client.post(
            "/api/v1/ai/protection-explanation",
            headers=hdrs_b,
            json={"quote_id": quote["quote_id"]},
        ).status_code
        == 404
    )

    # Consent revocation blocks AI endpoints
    consents = client.get("/api/v1/consents/me", headers=hdrs_a).json()
    restock_cid = next(c["current_record"]["id"] for c in consents if c["consent_type"] == "restocking_detection")
    client.post(f"/api/v1/consents/{restock_cid}/revoke", headers=hdrs_a)
    assert (
        client.post(
            "/api/v1/ai/restocking-analysis",
            headers=hdrs_a,
            json={"payment_event_id": evt["event_id"]},
        ).status_code
        == 403
    )
