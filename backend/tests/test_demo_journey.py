"""End-to-end integration tests for demo-data seeding and the 8-stage merchant demo journey."""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from test_database import create_test_engine, reset_postgres_data

from app.core import auth
from app.core.config import Settings
from app.core.database import get_db
from app.demo_seed import DEMO_MERCHANT_ID, DEMO_USER_ID, demo_seed_status, seed_demo_data
from app.main import app
from app.models import AuditLog, Consent, EventRuleVersion, Invoice, PaymentEvent, RiskEvent
from tests.test_insurance import (
    ISSUER,
    PRODUCT_ID,
    SECRET,
    TRANSIT_PRODUCT_ID,
    _seed_catalogue,
    auth_headers,
)
from tests.test_invoices import pdf_bytes


@pytest.fixture
def demo_api(tmp_path, monkeypatch):
    app.dependency_overrides.clear()
    app.state.rate_limiter_reset = True
    from app import main

    main.rate_limiter.reset()
    settings = Settings(
        app_env="test",
        supabase_url=ISSUER.removesuffix("/auth/v1"),
        supabase_jwt_secret=SECRET,
        invoice_storage_provider="local",
        invoice_local_storage_dir=str(tmp_path / "private"),
    )
    engine = create_test_engine(tmp_path, "demo_journey.db")
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    app.dependency_overrides[get_db] = override_db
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
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    main.rate_limiter.reset()
    reset_postgres_data(engine)
    engine.dispose()


def test_demo_seed_is_idempotent_marked_demo_and_blocked_in_production(demo_api):
    _client, factory = demo_api
    with factory() as db:
        with pytest.raises(RuntimeError, match="production"):
            seed_demo_data(db, app_env="production")

        first = seed_demo_data(db, app_env="development")
        second = seed_demo_data(db, app_env="development")
        assert first["merchant_id"] == str(DEMO_MERCHANT_ID)
        assert first["user_id"] == str(DEMO_USER_ID)
        assert second["created"] == {
            "merchant": 0,
            "consents": 0,
            "payment_event": 0,
            "risk_event": 0,
            "invoice": 0,
            "invoice_extraction": 0,
        }
        status_flags = demo_seed_status(db)
        assert all(status_flags.values())
        assert db.query(PaymentEvent).filter(PaymentEvent.merchant_id == DEMO_MERCHANT_ID).count() == 1
        assert db.query(RiskEvent).filter(RiskEvent.merchant_id == DEMO_MERCHANT_ID).count() == 1
        assert db.query(Invoice).filter(Invoice.merchant_id == DEMO_MERCHANT_ID).count() == 1
        assert db.query(Consent).filter(Consent.merchant_id == DEMO_MERCHANT_ID).count() == 4
        audit = db.scalar(
            select(AuditLog).where(
                AuditLog.merchant_id == DEMO_MERCHANT_ID, AuditLog.action == "demo.seed"
            )
        )
        assert audit is not None and audit.details["demo"] is True


def test_complete_end_to_end_merchant_demo_journey(demo_api):
    client, _factory = demo_api
    primary_user = uuid.uuid4()
    other_user = uuid.uuid4()
    headers = auth_headers(primary_user)
    other_headers = auth_headers(other_user)

    # 1. Merchant login/profile and consent gates
    profile_res = client.post(
        "/api/v1/auth/profile",
        headers=headers,
        json={
            "owner_name": "Asha Rao",
            "business_name": "Asha Kirana [DEMO]",
            "business_type": "retail",
            "phone": "9876543210",
            "email": "asha-demo@example.com",
            "preferred_language": "en",
            "city": "Chennai",
            "state": "Tamil Nadu",
        },
    )
    assert profile_res.status_code == 201, profile_res.text

    other_profile = client.post(
        "/api/v1/auth/profile",
        headers=other_headers,
        json={
            "owner_name": "Other Merchant",
            "business_name": "Other Store [DEMO]",
            "business_type": "retail",
            "phone": "9876543219",
            "email": "other-demo@example.com",
            "preferred_language": "en",
            "city": "Pune",
            "state": "Maharashtra",
        },
    )
    assert other_profile.status_code == 201

    event_time_iso = datetime.now(UTC).isoformat()
    # Simulated payment is blocked until payment_event_processing consent is granted
    blocked_event = client.post(
        "/api/v1/events/simulate",
        headers={**headers, "Idempotency-Key": "demo-journey-evt-1"},
        json={
            "event_type": "supplier_payment",
            "amount": "25000.00",
            "currency": "INR",
            "category": "inventory_restock",
            "merchant_reference": "SIM-JOURNEY-001",
            "event_time": event_time_iso,
            "description": "Synthetic restock transfer",
        },
    )
    assert blocked_event.status_code == 403

    for consent_type in (
        "payment_event_processing",
        "restocking_detection",
        "invoice_processing",
        "insurance_offer_notifications",
    ):
        granted = client.post(
            "/api/v1/consents",
            headers=headers,
            json={"consent_type": consent_type, "consent_text_version": "demo-v1"},
        )
        assert granted.status_code == 201, granted.text

    # 2. Simulated supplier payment event + idempotency check
    event_payload = {
        "event_type": "supplier_payment",
        "amount": "25000.00",
        "currency": "INR",
        "category": "inventory_restock",
        "merchant_reference": "SIM-JOURNEY-001",
        "event_time": event_time_iso,
        "description": "Synthetic restock transfer",
    }
    evt_res = client.post(
        "/api/v1/events/simulate",
        headers={**headers, "Idempotency-Key": "demo-journey-evt-1"},
        json=event_payload,
    )
    assert evt_res.status_code == 201, evt_res.text
    event_id = evt_res.json()["event_id"]

    evt_dup = client.post(
        "/api/v1/events/simulate",
        headers={**headers, "Idempotency-Key": "demo-journey-evt-1"},
        json=event_payload,
    )
    assert evt_dup.status_code == 200
    assert evt_dup.json()["event_id"] == event_id

    # 3. Deterministic restocking opportunity detection
    eval_res = client.post(f"/api/v1/events/{event_id}/evaluate", headers=headers)
    assert eval_res.status_code == 200, eval_res.text
    assert eval_res.json()["decision"] == "POTENTIAL_RESTOCKING"
    risk_event_id = eval_res.json()["risk_event_id"]

    # Cross-merchant isolation for event
    assert client.get(f"/api/v1/events/{event_id}", headers=other_headers).status_code == 404

    # 4. Invoice upload, extraction, review, and confirmation
    upload_res = client.post(
        "/api/v1/invoices/upload",
        headers=headers,
        files={"file": ("demo-invoice.pdf", pdf_bytes(), "application/pdf")},
    )
    assert upload_res.status_code == 201, upload_res.text
    invoice_id = upload_res.json()["invoice"]["invoice_id"]

    process_res = client.post(
        f"/api/v1/invoices/{invoice_id}/process",
        headers={**headers, "Idempotency-Key": "demo-journey-extract-1"},
    )
    assert process_res.status_code == 200, process_res.text

    # Unconfirmed invoice cannot be quoted
    unconfirmed_quote = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**headers, "Idempotency-Key": "demo-journey-quote-unconfirmed"},
        json={
            "product_id": str(PRODUCT_ID),
            "invoice_id": invoice_id,
            "sum_insured": "25000.00",
        },
    )
    assert unconfirmed_quote.status_code == 201
    assert unconfirmed_quote.json()["eligibility"]["status"] == "NOT_ELIGIBLE"

    today_str = datetime.now(UTC).date().isoformat()
    reviewed_payload = {
        "header": {
            "supplier_name": "Demo Wholesale Suppliers",
            "supplier_gstin": None,
            "invoice_number": "DEMO-2026-800",
            "invoice_date": today_str,
            "merchant_name": "Asha Kirana [DEMO]",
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
                "description": "Synthetic stock lot",
                "product_code_or_hsn": "1006",
                "quantity": "10",
                "unit": "box",
                "unit_price": "2500.00",
                "taxable_amount": "25000.00",
                "gst_rate": "0",
                "gst_amount": "0.00",
                "line_total": "25000.00",
                "product_category": "grocery",
            }
        ],
    }
    review_res = client.patch(
        f"/api/v1/invoices/{invoice_id}/review",
        headers=headers,
        json=reviewed_payload,
    )
    assert review_res.status_code == 200, review_res.text

    confirm_res = client.post(f"/api/v1/invoices/{invoice_id}/confirm", headers=headers)
    assert confirm_res.status_code == 200, confirm_res.text
    assert confirm_res.json()["status"] == "CONFIRMED"
    assert client.get(f"/api/v1/invoices/{invoice_id}", headers=other_headers).status_code == 404

    # 5. Insurance product discovery
    products_res = client.get("/api/v1/insurance/products", headers=headers)
    assert products_res.status_code == 200, products_res.text
    products = products_res.json()
    assert len(products) >= 2
    assert all(p["demo_status"] == "ILLUSTRATIVE" for p in products)

    # 6. Deterministic eligibility and indicative quote preview + save
    quote_req = {
        "product_id": str(TRANSIT_PRODUCT_ID),
        "invoice_id": invoice_id,
        "risk_event_id": risk_event_id,
        "sum_insured": "25000.00",
    }
    quote_res = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**headers, "Idempotency-Key": "demo-journey-quote-1"},
        json=quote_req,
    )
    assert quote_res.status_code == 201, quote_res.text
    quote = quote_res.json()
    assert quote["eligibility"]["status"] == "ELIGIBLE"
    assert quote["premium"]["final_indicative_premium"] == "250.00"
    quote_id = quote["quote_id"]

    # Duplicate quote preview idempotency
    quote_dup = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**headers, "Idempotency-Key": "demo-journey-quote-1"},
        json=quote_req,
    )
    assert quote_dup.status_code in (200, 201)
    assert quote_dup.json()["quote_id"] == quote_id

    save_res = client.post(f"/api/v1/insurance/quotes/{quote_id}/save", headers=headers)
    assert save_res.status_code == 200, save_res.text
    assert save_res.json()["status"] == "SAVED"
    assert client.get(f"/api/v1/insurance/quotes/{quote_id}", headers=other_headers).status_code in (403, 404)

    # 7. Explicit disclaimer confirmation required before simulation
    missing_disclaimer = client.post(
        "/api/v1/simulations/policies",
        headers={**headers, "Idempotency-Key": "demo-journey-sim-bad"},
        json={
            "quote_id": quote_id,
            "explicit_confirmation": False,
            "disclaimer_version": "simulation-disclaimer-v1",
        },
    )
    assert missing_disclaimer.status_code in (409, 422)

    sim_payload = {
        "quote_id": quote_id,
        "explicit_confirmation": True,
        "disclaimer_version": "simulation-disclaimer-v1",
    }
    sim_res = client.post(
        "/api/v1/simulations/policies",
        headers={**headers, "Idempotency-Key": "demo-journey-sim-1"},
        json=sim_payload,
    )
    assert sim_res.status_code == 201, sim_res.text
    policy = sim_res.json()
    assert policy["simulation"] is True
    assert policy["is_real_policy"] is False
    assert policy["coverage_is_active"] is False
    assert policy["policy_status"] == "SIMULATED_POLICY_ACTIVE"
    policy_id = policy["policy_id"]

    # Duplicate simulation idempotency
    sim_dup = client.post(
        "/api/v1/simulations/policies",
        headers={**headers, "Idempotency-Key": "demo-journey-sim-1"},
        json=sim_payload,
    )
    assert sim_dup.status_code in (200, 201)
    assert sim_dup.json()["policy_id"] == policy_id

    # Cross-merchant isolation for simulated policy
    assert client.get(f"/api/v1/simulations/policies/{policy_id}", headers=other_headers).status_code in (403, 404)

    # 8. Simulated policy lifecycle history and cancellation
    events_res = client.get(f"/api/v1/simulations/policies/{policy_id}/events", headers=headers)
    assert events_res.status_code == 200, events_res.text
    statuses = [item["event_type"] for item in events_res.json()["events"]]
    assert statuses == [
        "SIMULATION_REQUESTED",
        "SIMULATED_POLICY_CREATED",
        "SIMULATED_POLICY_ACTIVE",
    ]

    cancel_res = client.post(
        f"/api/v1/simulations/policies/{policy_id}/cancel",
        headers=headers,
        json={"reason": "Demo walkthrough completed"},
    )
    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["policy_status"] == "SIMULATED_POLICY_CANCELLED"
    assert cancel_res.json()["coverage_is_active"] is False

    events_after_cancel = client.get(
        f"/api/v1/simulations/policies/{policy_id}/events", headers=headers
    )
    assert events_after_cancel.status_code == 200
    assert events_after_cancel.json()["events"][-1]["event_type"] == "SIMULATED_POLICY_CANCELLED"
