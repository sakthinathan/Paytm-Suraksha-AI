import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker
from test_database import create_test_engine, reset_postgres_data

from app.core import auth
from app.core.config import Settings
from app.core.database import get_db
from app.main import app
from app.models import (
    AuditLog,
    EligibilityRuleVersion,
    InsuranceProduct,
    InsuranceProductVersion,
    Invoice,
    InvoiceExtraction,
    PaymentEvent,
    QuotePreview,
    RiskEvent,
    SimulatedPolicy,
    SimulatedPolicyEvent,
    SimulationConfirmation,
)
from app.schemas.invoices import InvoiceDocumentData, InvoiceHeader, InvoiceLineItem
from app.services.eligibility.pricing import calculate_indicative_premium

SECRET = "task-005-insurance-test-secret-key-long-32"
ISSUER = "https://insurance-test.supabase.co/auth/v1"
PRODUCT_ID = uuid.UUID("00000000-0000-4000-8000-000000000601")
TRANSIT_PRODUCT_ID = uuid.UUID("00000000-0000-4000-8000-000000000602")


def auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "iss": ISSUER,
            "iat": now - timedelta(minutes=1),
            "exp": now + timedelta(minutes=20),
        },
        SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def insurance_api(tmp_path, monkeypatch):
    from app import main

    main.rate_limiter.reset()
    settings = Settings(
        app_env="test",
        supabase_url=ISSUER.removesuffix("/auth/v1"),
        supabase_jwt_secret=SECRET,
        invoice_storage_provider="local",
        invoice_local_storage_dir=str(tmp_path / "private"),
    )
    engine = create_test_engine(tmp_path, "insurance.db")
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
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    main.rate_limiter.reset()
    reset_postgres_data(engine)
    engine.dispose()


def _seed_catalogue(factory):
    now = datetime.now(UTC)
    config = {
        "currencies": ["INR"],
        "purchase_categories": ["inventory_restock", "inventory_purchase"],
        "max_invoice_age_days": 120,
        "required_fields": [
            "supplier_name",
            "invoice_number",
            "invoice_date",
            "currency",
            "purchase_category",
            "total_amount",
        ],
        "requires_restocking_signal": False,
    }
    pricing = {
        "calculation_version": "indicative-test-v1",
        "currency": "INR",
        "base_rate_bps": 100,
        "category_adjustment_bps": {"inventory_restock": 0, "inventory_purchase": 10},
        "minimum_premium": "50.00",
        "maximum_premium": "5000.00",
        "taxes": [],
    }
    db = factory()
    for product_id, version_id, code, name, requires_signal in [
        (PRODUCT_ID, uuid.uuid4(), "TEST-STOCK", "Test Stock", False),
        (TRANSIT_PRODUCT_ID, uuid.uuid4(), "TEST-TRANSIT", "Test Transit", True),
    ]:
        product_config = {**config, "requires_restocking_signal": requires_signal}
        product = InsuranceProduct(id=product_id, product_code=code, active=True)
        version = InsuranceProductVersion(
            id=version_id,
            product_id=product_id,
            version="1.0",
            name=name,
            description="Illustrative test product",
            category="test",
            demo_status="ILLUSTRATIVE",
            coverage_description="Demo only",
            covered_risks=["Demo risk"],
            exclusions=["Demo exclusion"],
            sum_insured_min=Decimal("1000.00"),
            sum_insured_max=Decimal("500000.00"),
            deductible=Decimal("500.00"),
            eligibility_configuration=product_config,
            premium_configuration=pricing,
            effective_from=now - timedelta(days=1),
            effective_until=None,
            active=True,
        )
        db.add(product)
        db.flush()
        db.add(version)
        db.flush()
        db.add(
            EligibilityRuleVersion(
                product_version_id=version_id,
                rule_version="elig-test-v1",
                configuration=product_config,
                active=True,
            )
        )
    db.commit()
    db.close()


def create_merchant(client: TestClient, user_id: uuid.UUID, phone: str = "9876543201") -> uuid.UUID:
    response = client.post(
        "/api/v1/auth/profile",
        headers=auth_headers(user_id),
        json={
            "owner_name": "Asha Rao",
            "business_name": "Asha Stores",
            "business_type": "retail",
            "phone": phone,
            "preferred_language": "en",
        },
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


def grant(client: TestClient, user_id: uuid.UUID, kind: str) -> None:
    response = client.post(
        "/api/v1/consents",
        headers=auth_headers(user_id),
        json={"consent_type": kind, "consent_text_version": "v1"},
    )
    assert response.status_code == 201, response.text


def grant_quote_consents(client: TestClient, user_id: uuid.UUID) -> None:
    grant(client, user_id, "insurance_offer_notifications")
    grant(client, user_id, "invoice_processing")


def seed_invoice(
    factory, merchant_id: uuid.UUID, *, status="CONFIRMED", currency="INR"
) -> uuid.UUID:
    invoice_id, extraction_id = uuid.uuid4(), uuid.uuid4()
    confirmed_at = datetime.now(UTC)
    today = datetime.now(UTC).date()
    data = InvoiceDocumentData(
        header=InvoiceHeader(
            supplier_name="Asha Wholesale",
            supplier_gstin=None,
            invoice_number="INV-005",
            invoice_date=today - timedelta(days=4),
            merchant_name="Asha Stores",
            merchant_gstin=None,
            currency=currency,
            subtotal=Decimal("100000.00"),
            taxable_amount=Decimal("100000.00"),
            cgst=Decimal("9000.00"),
            sgst=Decimal("9000.00"),
            igst=Decimal("0.00"),
            other_charges=Decimal("0.00"),
            total_amount=Decimal("118000.00"),
            purchase_category="inventory_restock",
        ),
        items=[
            InvoiceLineItem(
                description="Packaged stock",
                quantity=Decimal(100),
                unit_price=Decimal(1000),
                line_total=Decimal(118000),
            )
        ],
    )
    db = factory()
    db.add(
        Invoice(
            id=invoice_id,
            merchant_id=merchant_id,
            original_filename="confirmed.pdf",
            storage_provider="local",
            storage_path=f"{merchant_id}/{invoice_id}.pdf",
            content_type="application/pdf",
            file_size=64,
            file_sha256=uuid.uuid4().hex,
            status=status,
            confirmed_header=data.header.model_dump(mode="json") if status == "CONFIRMED" else None,
            uploaded_at=confirmed_at,
            processed_at=confirmed_at,
            confirmed_at=confirmed_at if status == "CONFIRMED" else None,
        )
    )
    db.add(
        InvoiceExtraction(
            id=extraction_id,
            invoice_id=invoice_id,
            extraction_version=1,
            processing_key=None,
            provider="MOCK_PROVIDER",
            model="test",
            raw_structured_output=data.model_dump(mode="json"),
            reviewed_output=data.model_dump(mode="json"),
            overall_confidence=None,
            field_confidence={},
            provider_warnings=[],
            extraction_status="COMPLETED",
            validation_status="VALID",
            validation_errors=[],
            validation_warnings=[],
            reconciliation_differences=[],
        )
    )
    db.commit()
    db.close()
    return invoice_id


def request_payload(invoice_id, product_id=PRODUCT_ID, amount="10000.00", risk_event_id=None):
    return {
        "product_id": str(product_id),
        "invoice_id": str(invoice_id),
        "sum_insured": amount,
        "risk_event_id": str(risk_event_id) if risk_event_id else None,
    }


def test_catalogue_is_authenticated_seeded_and_audited(insurance_api):
    client, factory = insurance_api
    assert client.get("/api/v1/insurance/products").status_code == 401
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    response = client.get("/api/v1/insurance/products", headers=auth_headers(user_id))
    assert response.status_code == 200
    assert len(response.json()) == 2
    assert all(item["demo_status"] == "ILLUSTRATIVE" for item in response.json())
    db = factory()
    assert db.scalar(
        select(AuditLog).where(
            AuditLog.merchant_id == merchant_id, AuditLog.action == "insurance.catalogue_read"
        )
    )
    db.close()


def test_eligibility_requires_both_consents_and_revocation_blocks_reuse(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    invoice_id = seed_invoice(factory, merchant_id)
    path = "/api/v1/insurance/eligibility/evaluate"
    headers = {**auth_headers(user_id), "Idempotency-Key": "eligibility-001"}
    blocked = client.post(path, headers=headers, json=request_payload(invoice_id))
    assert blocked.status_code == 403
    assert set(blocked.json()["detail"]["required_consents"]) == {
        "invoice_processing",
        "insurance_offer_notifications",
    }
    grant_quote_consents(client, user_id)
    allowed = client.post(path, headers=headers, json=request_payload(invoice_id))
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["status"] == "ELIGIBLE"
    assert allowed.json()["premium"]["final_indicative_premium"] == "100.00"
    consent = client.get("/api/v1/consents/me", headers=auth_headers(user_id)).json()
    invoice_consent = next(
        x["current_record"]["id"] for x in consent if x["consent_type"] == "invoice_processing"
    )
    assert (
        client.post(
            f"/api/v1/consents/{invoice_consent}/revoke", headers=auth_headers(user_id)
        ).status_code
        == 200
    )
    blocked_again = client.post(path, headers=headers, json=request_payload(invoice_id))
    assert blocked_again.status_code == 403


def test_unconfirmed_invoice_currency_and_sum_insured_limits_are_rejected(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    unconfirmed_id = seed_invoice(factory, merchant_id, status="REVIEW_REQUIRED")
    response = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "unconfirmed-01"},
        json=request_payload(unconfirmed_id),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "NOT_ELIGIBLE"
    assert "INVOICE_NOT_CONFIRMED" in {item["code"] for item in response.json()["reasons"]}
    foreign_currency = seed_invoice(factory, merchant_id, currency="USD")
    response = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "currency-0001"},
        json=request_payload(foreign_currency),
    )
    assert response.status_code == 200
    assert "CURRENCY_UNSUPPORTED" in {item["code"] for item in response.json()["reasons"]}
    out_of_range = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "limit-check-01"},
        json=request_payload(foreign_currency, amount="500.00"),
    )
    assert out_of_range.status_code == 200
    assert "SUM_INSURED_OUT_OF_RANGE" in {item["code"] for item in out_of_range.json()["reasons"]}
    zero_amount = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "zero-sum-insured"},
        json=request_payload(foreign_currency, amount="0.00"),
    )
    assert zero_amount.status_code == 200
    assert "SUM_INSURED_INVALID" in {item["code"] for item in zero_amount.json()["reasons"]}


def test_missing_confirmed_invoice_field_is_explicitly_ineligible(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    invoice_id = seed_invoice(factory, merchant_id)
    db = factory()
    invoice = db.get(Invoice, invoice_id)
    extraction = db.scalar(
        select(InvoiceExtraction).where(InvoiceExtraction.invoice_id == invoice_id)
    )
    invoice.confirmed_header = {**invoice.confirmed_header, "supplier_name": "   "}
    extraction.reviewed_output = {
        **extraction.reviewed_output,
        "header": {**extraction.reviewed_output["header"], "supplier_name": "   "},
    }
    db.commit()
    db.close()
    response = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "missing-supplier-name"},
        json=request_payload(invoice_id),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "NOT_ELIGIBLE"
    assert "INVOICE_FIELD_MISSING" in {item["code"] for item in response.json()["reasons"]}


def test_signal_required_product_returns_needs_review_until_valid_event_linked(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    invoice_id = seed_invoice(factory, merchant_id)
    response = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "transit-review-001"},
        json=request_payload(invoice_id, TRANSIT_PRODUCT_ID, "10000.00"),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "NEEDS_REVIEW"
    assert response.json()["premium"] is None


def test_event_data_requires_both_consents_and_qualifying_signal_enables_transit(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    invoice_id = seed_invoice(factory, merchant_id)
    event_id, risk_id = uuid.uuid4(), uuid.uuid4()
    db = factory()
    db.add(
        PaymentEvent(
            id=event_id,
            merchant_id=merchant_id,
            event_type="supplier_payment",
            amount=Decimal("12000.00"),
            currency="INR",
            category="inventory_restock",
            merchant_reference="demo-order",
            event_time=datetime.now(UTC),
            source="SIMULATOR",
            description=None,
            idempotency_key="event-task005-01",
            event_fingerprint=uuid.uuid4().hex,
        )
    )
    db.add(
        RiskEvent(
            id=risk_id,
            merchant_id=merchant_id,
            payment_event_id=event_id,
            decision="POTENTIAL_RESTOCKING",
            eligible=True,
            reason_codes=["DEMO_RULE_MATCH"],
            suppression_reason=None,
            rule_version="demo-v1",
            rule_configuration={"demo": True},
            evaluated_at=datetime.now(UTC),
        )
    )
    db.commit()
    db.close()
    payload = request_payload(invoice_id, TRANSIT_PRODUCT_ID, "10000.00", risk_id)
    blocked = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "transit-event-blocked"},
        json=payload,
    )
    assert blocked.status_code == 403
    assert set(blocked.json()["detail"]["required_consents"]) == {
        "payment_event_processing",
        "restocking_detection",
    }
    grant(client, user_id, "payment_event_processing")
    grant(client, user_id, "restocking_detection")
    signals = client.get("/api/v1/insurance/signals", headers=auth_headers(user_id))
    assert signals.status_code == 200 and signals.json()[0]["risk_event_id"] == str(risk_id)
    result = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "transit-event-allowed"},
        json=payload,
    )
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "ELIGIBLE"


def test_inactive_product_is_rejected_and_saved_quote_survives_new_product_version(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    invoice_id = seed_invoice(factory, merchant_id)
    first = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**auth_headers(user_id), "Idempotency-Key": "snapshot-version-one"},
        json=request_payload(invoice_id),
    )
    assert first.status_code == 201, first.text
    db = factory()
    stored_product = db.get(InsuranceProduct, PRODUCT_ID)
    stored_product.active = False
    db.commit()
    db.close()
    inactive = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "product-inactive-01"},
        json=request_payload(invoice_id),
    )
    assert inactive.status_code == 200
    assert inactive.json()["status"] == "NOT_ELIGIBLE"
    assert "PRODUCT_NOT_CURRENT" in {item["code"] for item in inactive.json()["reasons"]}
    db = factory()
    stored_product = db.get(InsuranceProduct, PRODUCT_ID)
    stored_product.active = True
    previous = db.scalar(
        select(InsuranceProductVersion).where(InsuranceProductVersion.product_id == PRODUCT_ID)
    )
    previous.active = False
    new_id = uuid.uuid4()
    config = previous.eligibility_configuration
    db.add(
        InsuranceProductVersion(
            id=new_id,
            product_id=PRODUCT_ID,
            version="2.0",
            name="Test Stock Updated",
            description="Updated demo version",
            category=previous.category,
            demo_status="ILLUSTRATIVE",
            coverage_description="Updated illustrative demo coverage.",
            covered_risks=["Updated demo risk"],
            exclusions=["Updated demo exclusion"],
            sum_insured_min=previous.sum_insured_min,
            sum_insured_max=previous.sum_insured_max,
            deductible=previous.deductible,
            eligibility_configuration=config,
            premium_configuration=previous.premium_configuration,
            effective_from=datetime.now(UTC),
            effective_until=None,
            active=True,
        )
    )
    db.flush()
    db.add(
        EligibilityRuleVersion(
            product_version_id=new_id,
            rule_version="elig-test-v2",
            configuration=config,
            active=True,
        )
    )
    db.commit()
    db.close()
    second = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**auth_headers(user_id), "Idempotency-Key": "snapshot-version-two"},
        json=request_payload(invoice_id),
    )
    assert second.status_code == 201, second.text
    assert first.json()["product"]["version"] == "1.0"
    assert second.json()["product"]["version"] == "2.0"
    old = client.get(
        f"/api/v1/insurance/quotes/{first.json()['quote_id']}", headers=auth_headers(user_id)
    )
    assert old.status_code == 200 and old.json()["product"]["version"] == "1.0"


def test_quote_snapshot_idempotency_history_ownership_and_dismissal(insurance_api):
    client, factory = insurance_api
    owner_id, other_id = uuid.uuid4(), uuid.uuid4()
    merchant_id = create_merchant(client, owner_id, "9876543202")
    other_merchant_id = create_merchant(client, other_id, "9876543203")
    grant_quote_consents(client, owner_id)
    grant_quote_consents(client, other_id)
    invoice_id = seed_invoice(factory, merchant_id)
    path = "/api/v1/insurance/quotes/preview"
    payload = request_payload(invoice_id)
    headers = {**auth_headers(owner_id), "Idempotency-Key": "quote-preview-001"}
    created = client.post(path, headers=headers, json=payload)
    assert created.status_code == 201, created.text
    quote = created.json()
    assert quote["status"] == "PREVIEWED"
    assert quote["product"]["version"] == "1.0"
    assert quote["invoice"]["invoice_version"] == 1
    assert quote["premium"]["calculation_version"] == "indicative-test-v1"
    repeated = client.post(path, headers=headers, json=payload)
    assert repeated.status_code == 201
    assert repeated.json()["quote_id"] == quote["quote_id"]
    conflict = client.post(
        path, headers=headers, json=request_payload(invoice_id, amount="15000.00")
    )
    assert conflict.status_code == 409
    quote_id = quote["quote_id"]
    assert (
        client.get(
            f"/api/v1/insurance/quotes/{quote_id}", headers=auth_headers(other_id)
        ).status_code
        == 404
    )
    other_history = client.get("/api/v1/insurance/quotes", headers=auth_headers(other_id))
    assert other_history.status_code == 200 and other_history.json() == []
    db = factory()
    assert db.scalar(
        select(AuditLog).where(
            AuditLog.merchant_id == other_merchant_id,
            AuditLog.action == "insurance.access_denied",
        )
    )
    db.close()
    saved = client.post(f"/api/v1/insurance/quotes/{quote_id}/save", headers=auth_headers(owner_id))
    assert saved.status_code == 200 and saved.json()["status"] == "SAVED"
    history = client.get("/api/v1/insurance/quotes", headers=auth_headers(owner_id))
    assert history.status_code == 200 and len(history.json()) == 1
    dismissed = client.post(
        f"/api/v1/insurance/quotes/{quote_id}/dismiss", headers=auth_headers(owner_id), json={}
    )
    assert dismissed.status_code == 200 and dismissed.json()["status"] == "DISMISSED"
    assert (
        client.post(
            f"/api/v1/insurance/quotes/{quote_id}/save", headers=auth_headers(owner_id)
        ).status_code
        == 409
    )
    db = factory()
    stored = db.get(QuotePreview, uuid.UUID(quote_id))
    assert stored.product_snapshot["version"] == "1.0"
    assert stored.invoice_snapshot["invoice_version"] == 1
    actions = db.scalars(select(AuditLog.action).where(AuditLog.merchant_id == merchant_id)).all()
    assert "insurance.quote_preview_created" in actions
    assert "insurance.quote_saved" in actions
    assert "insurance.quote_dismissed" in actions
    db.close()


def test_premium_uses_decimal_half_up_minimum_maximum_and_invalid_checks():
    config = {
        "calculation_version": "test-v1",
        "currency": "INR",
        "base_rate_bps": 101,
        "category_adjustment_bps": {"inventory_restock": 0},
        "minimum_premium": "50.00",
        "maximum_premium": "100.00",
        "taxes": [{"name": "Demo tax", "rate_bps": 1800}],
    }
    rounded = calculate_indicative_premium(
        sum_insured=Decimal("1234.56"), category="inventory_restock", configuration=config
    )
    assert rounded.base_premium_before_limits == Decimal("12.47")
    assert rounded.base_premium == Decimal("50.00")
    assert rounded.tax_breakdown[0].amount == Decimal("9.00")
    assert rounded.final_indicative_premium == Decimal("59.00")
    assert rounded.limit_adjustment == "MINIMUM_PREMIUM_APPLIED"
    maximum = calculate_indicative_premium(
        sum_insured=Decimal("500000.00"), category="inventory_restock", configuration=config
    )
    assert maximum.base_premium == Decimal("100.00")
    assert maximum.limit_adjustment == "MAXIMUM_PREMIUM_APPLIED"
    exact_boundary = calculate_indicative_premium(
        sum_insured=Decimal("5000.00"),
        category="inventory_restock",
        configuration={**config, "minimum_premium": "0.00", "maximum_premium": "1000.00"},
    )
    assert exact_boundary.base_premium == Decimal("50.50")
    half_up = calculate_indicative_premium(
        sum_insured=Decimal("500.50"),
        category="inventory_restock",
        configuration={**config, "minimum_premium": "0.00", "maximum_premium": "1000.00"},
    )
    assert half_up.base_premium_before_limits == Decimal("5.06")
    with pytest.raises(ValueError):
        calculate_indicative_premium(
            sum_insured=Decimal(0), category="inventory_restock", configuration=config
        )
    with pytest.raises(ValueError):
        calculate_indicative_premium(
            sum_insured=Decimal(10),
            category="inventory_restock",
            configuration={**config, "maximum_premium": "-1"},
        )
    with pytest.raises(ValueError):
        calculate_indicative_premium(
            sum_insured=Decimal("5000.00"),
            category="inventory_restock",
            configuration={**config, "base_rate_bps": "1.5"},
        )


def _saved_quote_for_simulation(client, user_id, invoice_id, key="simulation-quote-001"):
    headers = {**auth_headers(user_id), "Idempotency-Key": key}
    preview = client.post(
        "/api/v1/insurance/quotes/preview",
        headers=headers,
        json=request_payload(invoice_id),
    )
    assert preview.status_code == 201, preview.text
    quote_id = preview.json()["quote_id"]
    saved = client.post(f"/api/v1/insurance/quotes/{quote_id}/save", headers=auth_headers(user_id))
    assert saved.status_code == 200 and saved.json()["status"] == "SAVED"
    return quote_id


def _create_simulation(client, user_id, quote_id, key="simulation-create-001", **overrides):
    return client.post(
        "/api/v1/simulations/policies",
        headers={**auth_headers(user_id), "Idempotency-Key": key},
        json={
            "quote_id": quote_id,
            "explicit_confirmation": True,
            "disclaimer_version": "simulation-disclaimer-v1",
            **overrides,
        },
    )


def test_simulation_requires_auth_explicit_confirmation_and_a_saved_eligible_quote(insurance_api):
    client, factory = insurance_api
    assert client.get("/api/v1/simulations/policies").status_code == 401
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    invoice_id = seed_invoice(factory, merchant_id)
    preview = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**auth_headers(user_id), "Idempotency-Key": "simulation-unsaved-quote"},
        json=request_payload(invoice_id),
    )
    assert preview.status_code == 201
    quote_id = preview.json()["quote_id"]
    unsaved = _create_simulation(client, user_id, quote_id, "simulation-unsaved-001")
    assert unsaved.status_code == 409 and "Save" in unsaved.json()["detail"]["message"]
    assert unsaved.json()["detail"]["simulation"] is True
    assert unsaved.json()["detail"]["is_real_policy"] is False
    assert unsaved.json()["detail"]["coverage_is_active"] is False
    no_confirmation = _create_simulation(
        client, user_id, quote_id, "simulation-confirm-no", explicit_confirmation=False
    )
    assert no_confirmation.status_code == 409
    wrong_disclaimer = _create_simulation(
        client, user_id, quote_id, "simulation-disclaimer-no", disclaimer_version="v0"
    )
    assert wrong_disclaimer.status_code == 409
    db = factory()
    assert (
        db.scalar(select(SimulatedPolicy).where(SimulatedPolicy.merchant_id == merchant_id)) is None
    )
    db.close()


def test_saved_quote_creates_only_a_simulated_record_with_snapshots_and_audit(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    invoice_id = seed_invoice(factory, merchant_id)
    quote_id = _saved_quote_for_simulation(client, user_id, invoice_id)
    created = _create_simulation(client, user_id, quote_id)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["simulation"] is True
    assert body["is_real_policy"] is False
    assert body["coverage_is_active"] is False
    assert body["policy_status"] == "SIMULATED_POLICY_ACTIVE"
    assert body["simulated_reference_number"].startswith("SIM-")
    assert body["disclaimer_version"] == "simulation-disclaimer-v1"
    assert body["product_snapshot"]["version"] == "1.0"
    assert body["quote_snapshot"]["premium"]["final_indicative_premium"] == "100.00"
    assert [event["event_type"] for event in body["events"]] == [
        "SIMULATION_REQUESTED",
        "SIMULATED_POLICY_CREATED",
        "SIMULATED_POLICY_ACTIVE",
    ]
    db = factory()
    assert db.scalar(
        select(SimulationConfirmation).where(SimulationConfirmation.quote_id == uuid.UUID(quote_id))
    )
    record = db.scalar(
        select(SimulatedPolicy).where(SimulatedPolicy.id == uuid.UUID(body["policy_id"]))
    )
    assert record and not record.is_real_policy and not record.coverage_is_active
    actions = db.scalars(select(AuditLog.action).where(AuditLog.merchant_id == merchant_id)).all()
    assert "simulation.confirmed" in actions
    assert "simulation.policy_created" in actions
    assert "simulation.policy_status_changed" in actions
    db.close()


def test_simulation_idempotency_conflicts_ownership_and_history(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    other_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id, "9876543211")
    other_merchant_id = create_merchant(client, other_id, "9876543212")
    grant_quote_consents(client, user_id)
    grant_quote_consents(client, other_id)
    quote_id = _saved_quote_for_simulation(client, user_id, seed_invoice(factory, merchant_id))
    created = _create_simulation(client, user_id, quote_id)
    assert created.status_code == 201
    policy_id = created.json()["policy_id"]
    repeat = _create_simulation(client, user_id, quote_id)
    assert repeat.status_code == 201 and repeat.json()["policy_id"] == policy_id
    conflict = _create_simulation(client, user_id, quote_id, explicit_confirmation=False)
    assert conflict.status_code == 409
    foreign = client.get(
        f"/api/v1/simulations/policies/{policy_id}", headers=auth_headers(other_id)
    )
    assert foreign.status_code == 404
    foreign_quote = _create_simulation(client, other_id, quote_id, "foreign-quote-simulation")
    assert foreign_quote.status_code == 404
    history = client.get("/api/v1/simulations/policies", headers=auth_headers(user_id))
    assert history.status_code == 200 and len(history.json()["policies"]) == 1
    assert history.json()["policies"][0]["simulation"] is True
    empty_history = client.get(
        "/api/v1/simulations/policies", headers=auth_headers(other_id)
    ).json()
    assert empty_history["policies"] == []
    assert empty_history["simulation"] is True
    assert empty_history["is_real_policy"] is False and empty_history["coverage_is_active"] is False
    db = factory()
    assert db.scalar(
        select(AuditLog).where(
            AuditLog.merchant_id == other_merchant_id,
            AuditLog.action == "simulation.access_denied",
        )
    )
    db.close()


def test_simulation_requires_active_consents_and_revocation_blocks_policy_access(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    quote_id = _saved_quote_for_simulation(client, user_id, seed_invoice(factory, merchant_id))
    consent_rows = client.get("/api/v1/consents/me", headers=auth_headers(user_id)).json()
    consent_id = next(
        item["current_record"]["id"]
        for item in consent_rows
        if item["consent_type"] == "invoice_processing"
    )
    revoked = client.post(f"/api/v1/consents/{consent_id}/revoke", headers=auth_headers(user_id))
    assert revoked.status_code == 200
    blocked = _create_simulation(client, user_id, quote_id)
    assert blocked.status_code == 403
    assert "invoice_processing" in blocked.json()["detail"]["required_consents"]
    db = factory()
    assert (
        db.scalar(select(SimulatedPolicy.id).where(SimulatedPolicy.merchant_id == merchant_id))
        is None
    )
    assert db.scalar(select(AuditLog).where(AuditLog.action == "simulation.consent_blocked"))
    db.close()


def test_simulated_policy_cancellation_is_explicit_and_audited(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    quote_id = _saved_quote_for_simulation(client, user_id, seed_invoice(factory, merchant_id))
    created = _create_simulation(client, user_id, quote_id)
    policy_id = created.json()["policy_id"]
    events = client.get(
        f"/api/v1/simulations/policies/{policy_id}/events", headers=auth_headers(user_id)
    )
    assert events.status_code == 200
    assert events.json()["simulation"] is True and events.json()["coverage_is_active"] is False
    cancelled = client.post(
        f"/api/v1/simulations/policies/{policy_id}/cancel",
        headers=auth_headers(user_id),
        json={"reason": "Demo complete"},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["policy_status"] == "SIMULATED_POLICY_CANCELLED"
    assert cancelled.json()["cancellation_reason"] == "Demo complete"
    assert cancelled.json()["coverage_is_active"] is False
    again = client.post(
        f"/api/v1/simulations/policies/{policy_id}/cancel",
        headers=auth_headers(user_id),
        json={"reason": "Repeated cancellation"},
    )
    assert again.status_code == 409
    db = factory()
    stored_events = db.scalars(
        select(SimulatedPolicyEvent).where(SimulatedPolicyEvent.policy_id == uuid.UUID(policy_id))
    ).all()
    assert [event.event_type for event in stored_events][-1] == "SIMULATED_POLICY_CANCELLED"
    assert db.scalar(
        select(AuditLog).where(
            AuditLog.merchant_id == merchant_id, AuditLog.action == "simulation.policy_cancelled"
        )
    )
    db.close()


def test_dismissed_and_expired_quotes_cannot_be_simulated(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    dismissed_quote_id = _saved_quote_for_simulation(
        client, user_id, seed_invoice(factory, merchant_id), "simulation-dismissed-quote"
    )
    dismissed = client.post(
        f"/api/v1/insurance/quotes/{dismissed_quote_id}/dismiss",
        headers=auth_headers(user_id),
        json={},
    )
    assert dismissed.status_code == 200
    denied = _create_simulation(client, user_id, dismissed_quote_id, "simulation-dismissed-001")
    assert denied.status_code == 409
    second_quote_id = _saved_quote_for_simulation(
        client, user_id, seed_invoice(factory, merchant_id), "simulation-expired-quote"
    )
    db = factory()
    quote = db.get(QuotePreview, uuid.UUID(second_quote_id))
    quote.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    db.close()
    expired = _create_simulation(client, user_id, second_quote_id, "simulation-expired-001")
    assert expired.status_code == 409 and "expired" in expired.json()["detail"]["message"].lower()


def test_mock_adapter_failure_is_recorded_without_external_actions(insurance_api, monkeypatch):
    from app.services.simulations import service as simulation_service

    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    quote_id = _saved_quote_for_simulation(client, user_id, seed_invoice(factory, merchant_id))

    def fail_adapter(**kwargs):
        raise RuntimeError("local mock unavailable")

    monkeypatch.setattr(simulation_service._adapter, "create_simulated_policy", fail_adapter)
    response = _create_simulation(client, user_id, quote_id)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["policy_status"] == "SIMULATION_FAILED"
    assert body["simulation"] is True and body["is_real_policy"] is False
    assert body["coverage_is_active"] is False
    assert body["events"][-1]["event_type"] == "SIMULATION_FAILED"
    db = factory()
    assert db.scalar(
        select(AuditLog).where(
            AuditLog.merchant_id == merchant_id, AuditLog.action == "simulation.failed"
        )
    )
    db.close()


def test_policy_read_requires_event_consent_for_event_linked_quote(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    invoice_id = seed_invoice(factory, merchant_id)
    event_id, risk_id = uuid.uuid4(), uuid.uuid4()
    db = factory()
    db.add(
        PaymentEvent(
            id=event_id,
            merchant_id=merchant_id,
            event_type="supplier_payment",
            amount=Decimal("12000.00"),
            currency="INR",
            category="inventory_restock",
            merchant_reference="demo-order-policy",
            event_time=datetime.now(UTC),
            source="SIMULATOR",
            description=None,
            idempotency_key="event-policy-task006-01",
            event_fingerprint=uuid.uuid4().hex,
        )
    )
    db.add(
        RiskEvent(
            id=risk_id,
            merchant_id=merchant_id,
            payment_event_id=event_id,
            decision="POTENTIAL_RESTOCKING",
            eligible=True,
            reason_codes=["DEMO_RULE_MATCH"],
            suppression_reason=None,
            rule_version="demo-v1",
            rule_configuration={"demo": True},
            evaluated_at=datetime.now(UTC),
        )
    )
    db.commit()
    db.close()
    payload = request_payload(invoice_id, TRANSIT_PRODUCT_ID, "10000.00", risk_id)
    preview = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**auth_headers(user_id), "Idempotency-Key": "task006-event-quote"},
        json=payload,
    )
    assert preview.status_code == 403
    grant(client, user_id, "payment_event_processing")
    grant(client, user_id, "restocking_detection")
    preview = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**auth_headers(user_id), "Idempotency-Key": "task006-event-quote-ok"},
        json=payload,
    )
    assert preview.status_code == 201
    quote_id = preview.json()["quote_id"]
    assert (
        client.post(
            f"/api/v1/insurance/quotes/{quote_id}/save", headers=auth_headers(user_id)
        ).status_code
        == 200
    )
    created = _create_simulation(client, user_id, quote_id, "task006-event-simulation")
    assert created.status_code == 201, created.text
    consent_rows = client.get("/api/v1/consents/me", headers=auth_headers(user_id)).json()
    restock_consent_id = next(
        item["current_record"]["id"]
        for item in consent_rows
        if item["consent_type"] == "restocking_detection"
    )
    assert (
        client.post(
            f"/api/v1/consents/{restock_consent_id}/revoke", headers=auth_headers(user_id)
        ).status_code
        == 200
    )
    blocked = client.get(
        f"/api/v1/simulations/policies/{created.json()['policy_id']}",
        headers=auth_headers(user_id),
    )
    assert blocked.status_code == 403
    assert "restocking_detection" in blocked.json()["detail"]["required_consents"]


def test_test_engine_enforces_foreign_keys(insurance_api):
    _client, factory = insurance_api
    db = factory()
    try:
        if db.bind is not None and db.bind.dialect.name == "sqlite":
            assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
    finally:
        db.close()


def test_unconfirmed_invoices_excluded_from_eligibility_and_quotes(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)

    for status in ("UPLOADED", "REVIEW_REQUIRED"):
        invoice_id = seed_invoice(factory, merchant_id, status=status)
        payload = request_payload(invoice_id, PRODUCT_ID, "10000.00")
        eval_res = client.post(
            "/api/v1/insurance/eligibility/evaluate",
            headers={**auth_headers(user_id), "Idempotency-Key": f"eval-{status}"},
            json=payload,
        )
        assert eval_res.status_code == 200, eval_res.text
        assert eval_res.json()["status"] == "NOT_ELIGIBLE"
        assert any(
            r.get("code") == "INVOICE_NOT_CONFIRMED"
            for r in eval_res.json()["reasons"]
        )

        quote_res = client.post(
            "/api/v1/insurance/quotes/preview",
            headers={**auth_headers(user_id), "Idempotency-Key": f"quote-{status}"},
            json=payload,
        )
        assert quote_res.status_code == 201
        assert quote_res.json()["eligibility"]["status"] == "NOT_ELIGIBLE"
        assert quote_res.json()["premium"] is None


def test_signals_and_eligibility_require_qualifying_restocking_event(insurance_api):
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)
    grant(client, user_id, "payment_event_processing")
    grant(client, user_id, "restocking_detection")
    invoice_id = seed_invoice(factory, merchant_id, status="CONFIRMED")

    qualifying_event_id, qualifying_risk_id = uuid.uuid4(), uuid.uuid4()
    non_qualifying_event_id, non_qualifying_risk_id = uuid.uuid4(), uuid.uuid4()
    db = factory()
    db.add_all(
        [
            PaymentEvent(
                id=qualifying_event_id,
                merchant_id=merchant_id,
                event_type="supplier_payment",
                amount=Decimal("15000.00"),
                currency="INR",
                category="inventory_restock",
                merchant_reference="demo-qualifying",
                event_time=datetime.now(UTC),
                source="SIMULATOR",
                description=None,
                idempotency_key="qualifying-event-key",
                event_fingerprint=uuid.uuid4().hex,
            ),
            RiskEvent(
                id=qualifying_risk_id,
                merchant_id=merchant_id,
                payment_event_id=qualifying_event_id,
                decision="POTENTIAL_RESTOCKING",
                eligible=True,
                reason_codes=["DEMO_RULE_MATCH"],
                suppression_reason=None,
                rule_version="demo-v1",
                rule_configuration={"demo": True},
                evaluated_at=datetime.now(UTC),
            ),
            PaymentEvent(
                id=non_qualifying_event_id,
                merchant_id=merchant_id,
                event_type="customer_payment",
                amount=Decimal("15000.00"),
                currency="INR",
                category="utilities",
                merchant_reference="demo-non-qualifying",
                event_time=datetime.now(UTC),
                source="SIMULATOR",
                description=None,
                idempotency_key="non-qualifying-event-key",
                event_fingerprint=uuid.uuid4().hex,
            ),
            RiskEvent(
                id=non_qualifying_risk_id,
                merchant_id=merchant_id,
                payment_event_id=non_qualifying_event_id,
                decision="SUPPRESSED",
                eligible=False,
                reason_codes=["NON_QUALIFYING"],
                suppression_reason="NOT_SUPPLIER_PAYMENT",
                rule_version="demo-v1",
                rule_configuration={"demo": True},
                evaluated_at=datetime.now(UTC),
            ),
        ]
    )
    db.commit()
    db.close()

    signals_res = client.get("/api/v1/insurance/signals", headers=auth_headers(user_id))
    assert signals_res.status_code == 200, signals_res.text
    signal_ids = [item["risk_event_id"] for item in signals_res.json()]
    assert str(qualifying_risk_id) in signal_ids
    assert str(non_qualifying_risk_id) not in signal_ids

    missing_signal_eval = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "eval-missing-sig"},
        json=request_payload(invoice_id, TRANSIT_PRODUCT_ID, "10000.00", None),
    )
    assert missing_signal_eval.status_code == 200
    assert missing_signal_eval.json()["status"] == "NEEDS_REVIEW"

    bad_signal_eval = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "eval-bad-sig"},
        json=request_payload(invoice_id, TRANSIT_PRODUCT_ID, "10000.00", non_qualifying_risk_id),
    )
    assert bad_signal_eval.status_code == 200
    assert bad_signal_eval.json()["status"] in ("NOT_ELIGIBLE", "NEEDS_REVIEW")

    bad_signal_quote = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**auth_headers(user_id), "Idempotency-Key": "quote-bad-sig"},
        json=request_payload(invoice_id, TRANSIT_PRODUCT_ID, "10000.00", non_qualifying_risk_id),
    )
    assert bad_signal_quote.status_code == 201
    assert bad_signal_quote.json()["eligibility"]["status"] in ("NOT_ELIGIBLE", "NEEDS_REVIEW")
    assert bad_signal_quote.json()["premium"] is None

    ok_eval = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "eval-ok-sig"},
        json=request_payload(invoice_id, TRANSIT_PRODUCT_ID, "10000.00", qualifying_risk_id),
    )
    assert ok_eval.status_code == 200, ok_eval.text
    assert ok_eval.json()["status"] == "ELIGIBLE"

    ok_quote = client.post(
        "/api/v1/insurance/quotes/preview",
        headers={**auth_headers(user_id), "Idempotency-Key": "quote-ok-sig"},
        json=request_payload(invoice_id, TRANSIT_PRODUCT_ID, "10000.00", qualifying_risk_id),
    )
    assert ok_quote.status_code == 201, ok_quote.text
    assert ok_quote.json()["eligibility"]["status"] == "ELIGIBLE"


@pytest.mark.parametrize(
    "raw_date",
    ["2026-12-15", "15-12-2026", "15/12/2026", "15-Dec-2026"],
)
def test_invoice_date_formats_and_dec15_passes_120_day_window(raw_date: str) -> None:
    from datetime import date

    from app.services.eligibility.rules import evaluate_rules

    parsed = InvoiceDocumentData.model_validate(
        {
            "header": {
                "supplier_name": "Demo Wholesale Distributors",
                "invoice_number": "DEMO-INV-2026-001",
                "invoice_date": raw_date,
                "currency": "INR",
                "purchase_category": "inventory_restock",
                "total_amount": "21567.00",
            },
            "items": [],
        }
    )
    assert parsed.header.invoice_date == date(2026, 12, 15)
    status, reasons = evaluate_rules(
        merchant_active=True,
        product_current=True,
        invoice_confirmed=True,
        invoice=parsed,
        sum_insured=Decimal("15000.00"),
        sum_insured_min=Decimal("1000.00"),
        sum_insured_max=Decimal("500000.00"),
        configuration={
            "currencies": ["INR"],
            "purchase_categories": ["inventory_restock", "inventory_purchase"],
            "max_invoice_age_days": 120,
        },
        risk_event_required=False,
        risk_event_supplied=False,
        risk_event_qualified=False,
        today=date(2026, 12, 20),
    )
    assert status.value == "ELIGIBLE"
    assert reasons == []


def test_invoice_date_rules_age_future_override_and_missing_review() -> None:
    from datetime import date

    from app.services.eligibility.rules import evaluate_rules

    base_config = {
        "currencies": ["INR"],
        "purchase_categories": ["inventory_restock"],
        "max_invoice_age_days": 120,
    }

    def make_doc(inv_date: date | None) -> InvoiceDocumentData:
        return InvoiceDocumentData.model_validate(
            {
                "header": {
                    "supplier_name": "Demo Wholesale",
                    "invoice_number": "INV-1",
                    "invoice_date": inv_date,
                    "currency": "INR",
                    "purchase_category": "inventory_restock",
                    "total_amount": "20000.00",
                },
                "items": [],
            }
        )

    # Older than 120 days fails with age and allowed age
    status_old, reasons_old = evaluate_rules(
        merchant_active=True,
        product_current=True,
        invoice_confirmed=True,
        invoice=make_doc(date(2026, 8, 21)),
        sum_insured=Decimal("10000.00"),
        sum_insured_min=Decimal("1000.00"),
        sum_insured_max=Decimal("500000.00"),
        configuration=base_config,
        risk_event_required=False,
        risk_event_supplied=False,
        risk_event_qualified=False,
        today=date(2026, 12, 20),
    )
    assert status_old.value == "NOT_ELIGIBLE"
    assert reasons_old[0].code == "INVOICE_TOO_OLD"
    assert "121 days old" in reasons_old[0].message
    assert "120-day limit" in reasons_old[0].message

    # Future-dated invoice fails
    status_fut, reasons_fut = evaluate_rules(
        merchant_active=True,
        product_current=True,
        invoice_confirmed=True,
        invoice=make_doc(date(2026, 12, 25)),
        sum_insured=Decimal("10000.00"),
        sum_insured_min=Decimal("1000.00"),
        sum_insured_max=Decimal("500000.00"),
        configuration=base_config,
        risk_event_required=False,
        risk_event_supplied=False,
        risk_event_qualified=False,
        today=date(2026, 12, 20),
    )
    assert status_fut.value == "NOT_ELIGIBLE"
    assert reasons_fut[0].code == "INVOICE_DATE_IN_FUTURE"

    # Product-specific override (max_invoice_age_days=3) is respected
    status_ovr, reasons_ovr = evaluate_rules(
        merchant_active=True,
        product_current=True,
        invoice_confirmed=True,
        invoice=make_doc(date(2026, 12, 15)),
        sum_insured=Decimal("10000.00"),
        sum_insured_min=Decimal("1000.00"),
        sum_insured_max=Decimal("500000.00"),
        configuration={**base_config, "max_invoice_age_days": 3},
        risk_event_required=False,
        risk_event_supplied=False,
        risk_event_qualified=False,
        today=date(2026, 12, 20),
    )
    assert status_ovr.value == "NOT_ELIGIBLE"
    assert reasons_ovr[0].code == "INVOICE_TOO_OLD"
    assert "5 days old" in reasons_ovr[0].message
    assert "3-day limit" in reasons_ovr[0].message

    # Missing invoice date produces a clear review requirement when not hard-required
    status_miss, reasons_miss = evaluate_rules(
        merchant_active=True,
        product_current=True,
        invoice_confirmed=True,
        invoice=make_doc(None),
        sum_insured=Decimal("10000.00"),
        sum_insured_min=Decimal("1000.00"),
        sum_insured_max=Decimal("500000.00"),
        configuration={
            **base_config,
            "required_fields": ["supplier_name", "invoice_number", "currency", "total_amount"],
        },
        risk_event_required=False,
        risk_event_supplied=False,
        risk_event_qualified=False,
        today=date(2026, 12, 20),
    )
    assert status_miss.value == "NEEDS_REVIEW"
    assert reasons_miss[0].code == "INVOICE_DATE_NEEDS_REVIEW"


def test_eligibility_uses_latest_confirmed_extraction_version(insurance_api) -> None:
    client, factory = insurance_api
    user_id = uuid.uuid4()
    merchant_id = create_merchant(client, user_id)
    grant_quote_consents(client, user_id)

    invoice_id = seed_invoice(factory, merchant_id, status="CONFIRMED")
    db = factory()
    try:
        v1 = db.scalar(
            select(InvoiceExtraction).where(InvoiceExtraction.invoice_id == invoice_id)
        )
        assert v1 is not None
        old_data = dict(v1.reviewed_output)
        old_data["header"] = {**old_data["header"], "invoice_date": "2020-01-01"}
        v1.reviewed_output = old_data

        recent_date = (datetime.now(UTC).date() - timedelta(days=5)).isoformat()
        new_data = dict(old_data)
        new_data["header"] = {**new_data["header"], "invoice_date": recent_date}
        db.add(
            InvoiceExtraction(
                invoice_id=invoice_id,
                extraction_version=2,
                provider="MOCK_PROVIDER",
                model="test-v2",
                raw_structured_output=new_data,
                reviewed_output=new_data,
                extraction_status="COMPLETED",
                validation_status="VALID",
            )
        )
        inv = db.get(Invoice, invoice_id)
        assert inv is not None
        inv.confirmed_header = new_data["header"]
        db.commit()
    finally:
        db.close()

    res = client.post(
        "/api/v1/insurance/eligibility/evaluate",
        headers={**auth_headers(user_id), "Idempotency-Key": "eval-latest-version"},
        json=request_payload(invoice_id, PRODUCT_ID, "10000.00"),
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "ELIGIBLE"
    assert res.json()["invoice_version"] == 2
