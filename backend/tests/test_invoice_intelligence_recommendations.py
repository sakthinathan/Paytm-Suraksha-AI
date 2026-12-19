"""Tests for invoice reconciliation fix, fictional GSTIN handling, and insurance recommendations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.models import AuditLog, Consent, Invoice, InvoiceExtraction, Merchant
from app.models.insurance import InsuranceProduct, InsuranceProductVersion
from app.schemas.invoices import InvoiceDocumentData
from app.services.invoices.validation import is_fictional_demo_gstin, validate_invoice
from app.services.recommendations import (
    build_insurance_recommendations,
    build_purchase_intelligence,
)
from tests.test_api import ISSUER, SECRET, auth_headers


def _demo_invoice_payload() -> dict:
    return {
        "header": {
            "supplier_name": "Demo Wholesale Distributors",
            "supplier_gstin": "NOT APPLICABLE — FICTIONAL DEMO ENTITY",
            "invoice_number": "DEMO-INV-2026-001",
            "invoice_date": "2026-12-18",
            "merchant_name": "Demo Kirana Mart",
            "merchant_gstin": "NOT APPLICABLE — FICTIONAL DEMO ENTITY",
            "currency": "INR",
            "subtotal": "20540.00",
            "taxable_amount": None,
            "cgst": "513.50",
            "sgst": "513.50",
            "igst": None,
            "other_charges": None,
            "total_amount": "21567.00",
            "purchase_category": "inventory_restock",
        },
        "items": [
            {
                "description": "Packaged rice 25 kg",
                "product_code_or_hsn": None,
                "quantity": "10",
                "unit": "bag",
                "unit_price": "1250.00",
                "taxable_amount": None,
                "gst_rate": None,
                "gst_amount": None,
                "line_total": "12500.00",
                "product_category": "packaged_food",
                "confidence": "0.95",
            },
            {
                "description": "Sunflower oil 5 L",
                "product_code_or_hsn": None,
                "quantity": "8",
                "unit": "can",
                "unit_price": "690.00",
                "taxable_amount": None,
                "gst_rate": None,
                "gst_amount": None,
                "line_total": "5520.00",
                "product_category": "cooking_oil",
                "confidence": "0.95",
            },
            {
                "description": "Wheat flour 10 kg",
                "product_code_or_hsn": None,
                "quantity": "6",
                "unit": "bag",
                "unit_price": "420.00",
                "taxable_amount": None,
                "gst_rate": None,
                "gst_amount": None,
                "line_total": "2520.00",
                "product_category": "packaged_food",
                "confidence": "0.95",
            },
        ],
    }


# ---------------------------------------------------------------------------
# PART 1: Invoice reconciliation & fictional GSTIN tests
# ---------------------------------------------------------------------------


def test_demo_invoice_01_reconciles_cleanly_without_false_warnings() -> None:
    doc = InvoiceDocumentData.model_validate(_demo_invoice_payload())
    validation = validate_invoice(doc)
    assert validation.errors == []
    assert validation.differences == []
    assert "LINE_1_UNIT_EXTENSION_MISSING_REVIEW_REQUIRED" not in validation.warnings
    assert "LINE_2_UNIT_EXTENSION_MISSING_REVIEW_REQUIRED" not in validation.warnings
    assert "LINE_3_UNIT_EXTENSION_MISSING_REVIEW_REQUIRED" not in validation.warnings
    assert "LINE_TOTAL_SUM_RECONCILIATION_MISMATCH" not in validation.warnings
    assert "SUBTOTAL_RECONCILIATION_MISMATCH" not in validation.warnings
    assert "INVOICE_TOTAL_RECONCILIATION_MISMATCH" not in validation.warnings
    assert "SUPPLIER_GSTIN_DEMO_NOT_APPLICABLE" in validation.warnings
    assert "MERCHANT_GSTIN_DEMO_NOT_APPLICABLE" in validation.warnings
    assert validation.status == "REVIEW_REQUIRED"  # non-blocking demo GSTIN notice only


def test_fictional_demo_gstin_variants_vs_real_invalid_gstin() -> None:
    assert is_fictional_demo_gstin("NOT APPLICABLE — FICTIONAL DEMO ENTITY") is True
    assert is_fictional_demo_gstin("not applicable - fictional demo entity") is True
    assert is_fictional_demo_gstin("29ABCDE1234F1Z5") is False
    assert is_fictional_demo_gstin("BAD-GSTIN-123") is False

    payload = _demo_invoice_payload()
    payload["header"]["supplier_gstin"] = "INVALID-GSTIN-VALUE"
    payload["header"]["merchant_gstin"] = "29XYZAB5678G1Z2"
    validation = validate_invoice(InvoiceDocumentData.model_validate(payload))
    assert validation.status == "INVALID"
    assert "SUPPLIER_GSTIN_LENGTH_INVALID" in validation.errors
    assert "SUPPLIER_GSTIN_FORMAT_INVALID" in validation.errors
    assert "MERCHANT_GSTIN_FORMAT_INVALID" not in validation.errors


def test_missing_line_amount_and_conflicting_subtotal_warn_without_forcing() -> None:
    payload = _demo_invoice_payload()
    payload["items"][0]["line_total"] = None
    payload["items"][0]["taxable_amount"] = None
    doc = InvoiceDocumentData.model_validate(payload)
    validation = validate_invoice(doc)
    assert "LINE_1_UNIT_EXTENSION_MISSING_REVIEW_REQUIRED" in validation.warnings
    # Original value preserved, never fabricated
    assert doc.items[0].line_total is None

    payload2 = _demo_invoice_payload()
    payload2["header"]["total_amount"] = "22000.00"
    v2 = validate_invoice(InvoiceDocumentData.model_validate(payload2))
    assert "INVOICE_TOTAL_RECONCILIATION_MISMATCH" in v2.warnings
    assert any(d.field == "invoice_total" and d.calculated_value == Decimal("21567.00") for d in v2.differences)


# ---------------------------------------------------------------------------
# PART 2 & 3: Purchase intelligence & insurance recommendations
# ---------------------------------------------------------------------------


@pytest.fixture
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'recs.db'}", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    with Session() as db:
        yield db, Session, engine
    engine.dispose()


def _seed_catalogue(db) -> None:
    now = datetime.now(UTC)
    prod = InsuranceProduct(
        id=uuid.uuid4(),
        product_code="MERCHANT_STOCK_PROTECTION",
        active=True,
    )
    db.add(prod)
    db.flush()
    db.add(
        InsuranceProductVersion(
            id=uuid.uuid4(),
            product_id=prod.id,
            version="v1.0",
            name="Merchant Stock Protection [DEMO]",
            description="Illustrative stock protection cover",
            category="STOCK",
            demo_status="DEMO_ONLY",
            coverage_description="Covers demo stock against fire and burglary",
            covered_risks=["Fire", "Burglary"],
            exclusions=["Wear and tear", "Uninsured perils"],
            sum_insured_min=Decimal("10000.00"),
            sum_insured_max=Decimal("500000.00"),
            deductible=Decimal("1000.00"),
            eligibility_configuration={},
            premium_configuration={},
            effective_from=now,
            active=True,
        )
    )
    db.commit()


def _create_merchant(db, auth_user_id: uuid.UUID, business_type: str, phone: str) -> Merchant:
    merchant = Merchant(
        id=uuid.uuid4(),
        auth_user_id=auth_user_id,
        owner_name="Test Owner",
        display_name="Test Owner",
        business_name="Test Shop",
        business_type=business_type,
        phone=phone,
        preferred_language="en",
        city="Bengaluru",
        state="Karnataka",
    )
    db.add(merchant)
    db.commit()
    return merchant


def _add_invoice(db, merchant: Merchant, *, status: str, sha: str, payload: dict) -> Invoice:
    now = datetime.now(UTC)
    inv = Invoice(
        id=uuid.uuid4(),
        merchant_id=merchant.id,
        original_filename="demo_invoice_01_simple.pdf",
        storage_provider="local",
        storage_path=f"{merchant.id}/{uuid.uuid4()}.pdf",
        content_type="application/pdf",
        file_size=1024,
        file_sha256=sha,
        status=status,
        uploaded_at=now,
        processed_at=now,
        confirmed_at=now if status == "CONFIRMED" else None,
    )
    db.add(inv)
    db.flush()
    db.add(
        InvoiceExtraction(
            id=uuid.uuid4(),
            invoice_id=inv.id,
            extraction_version=1,
            provider="OPENAI_RESPONSES",
            model="gpt-4o-mini",
            raw_structured_output=payload,
            reviewed_output=payload if status == "CONFIRMED" else None,
            validation_status="REVIEW_REQUIRED",
            extraction_status="COMPLETED",
        )
    )
    db.commit()
    return inv


def test_kirana_recommendations_exclude_unconfirmed_and_dedupe(db_session) -> None:
    db, _, _ = db_session
    _seed_catalogue(db)
    uid = uuid.uuid4()
    merchant = _create_merchant(db, uid, "kirana", "9000000001")

    inv1 = _add_invoice(db, merchant, status="CONFIRMED", sha="sha-1", payload=_demo_invoice_payload())
    # Add a second corrected extraction version on the same invoice (must not double-count)
    db.add(
        InvoiceExtraction(
            id=uuid.uuid4(),
            invoice_id=inv1.id,
            extraction_version=2,
            provider="OPENAI_RESPONSES",
            model="gpt-4o-mini",
            raw_structured_output=_demo_invoice_payload(),
            reviewed_output=_demo_invoice_payload(),
            validation_status="REVIEW_REQUIRED",
            extraction_status="COMPLETED",
        )
    )
    db.commit()
    _add_invoice(db, merchant, status="REVIEW_REQUIRED", sha="sha-2", payload=_demo_invoice_payload())  # unconfirmed

    pi = build_purchase_intelligence(db, merchant)
    assert pi["confirmed_invoice_count"] == 1
    assert pi["unconfirmed_invoice_count"] == 1
    assert pi["total_confirmed_purchase_spend"] == "21567.00"
    assert "packaged_food" in pi["detected_categories"]
    assert "cooking_oil" in pi["detected_categories"]

    insights = build_insurance_recommendations(db, merchant, actor_auth_user_id=uid, record_audit=True)
    categories = [r["category"] for r in insights["recommendations"]]
    assert "STOCK_PROTECTION" in categories
    assert "BUSINESS_INTERRUPTION" in categories
    # Never infer refrigeration from grocery invoices alone
    assert "REFRIGERATION" not in " ".join(categories)
    stock = next(r for r in insights["recommendations"] if r["category"] == "STOCK_PROTECTION")
    assert stock["catalogue_available"] is True
    assert stock["quote_available"] is True
    assert stock["demo_only"] is True
    assert "NO ACTIVE INSURANCE COVERAGE" in stock["disclosures"]
    # Business interruption is transparently marked unavailable in demo catalogue
    bi = next(r for r in insights["recommendations"] if r["category"] == "BUSINESS_INTERRUPTION")
    assert bi["catalogue_available"] is False
    assert bi["quote_available"] is False
    assert any(row.action == "insurance.insights_generated" for row in db.scalars(select(AuditLog)).all())


def test_electronics_retailer_recommendation_includes_equipment_protection(db_session) -> None:
    db, _, _ = db_session
    _seed_catalogue(db)
    merchant = _create_merchant(db, uuid.uuid4(), "electronics_retail", "9000000002")
    payload = _demo_invoice_payload()
    payload["items"] = [
        {
            "description": "Smartphone Chargers Pack",
            "quantity": "5",
            "unit": "box",
            "unit_price": "1000.00",
            "line_total": "5000.00",
            "product_category": "electronics",
            "confidence": "0.90",
        }
    ]
    _add_invoice(db, merchant, status="CONFIRMED", sha="sha-elec", payload=payload)
    insights = build_insurance_recommendations(db, merchant)
    categories = [r["category"] for r in insights["recommendations"]]
    assert "EQUIPMENT_PROTECTION" in categories
    assert "STOCK_PROTECTION" in categories


def test_insights_api_enforces_consent(db_session, monkeypatch: pytest.MonkeyPatch) -> None:
    db, Session, _ = db_session
    _seed_catalogue(db)
    from app.core import auth
    from app.core.config import Settings

    uid = uuid.uuid4()
    merchant = _create_merchant(db, uid, "kirana", "9000000003")

    def override_db():
        with Session() as s:
            yield s

    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: Settings(
            app_env="test",
            supabase_url=ISSUER.removesuffix("/auth/v1"),
            supabase_jwt_secret=SECRET,
        ),
    )
    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as tc:
            # Missing consents -> 403
            r1 = tc.get("/api/v1/insurance/insights", headers=auth_headers(uid))
            assert r1.status_code == 403
            # Grant required consents
            now = datetime.now(UTC)
            for ctype in ("invoice_processing", "insurance_offer_notifications"):
                db.add(
                    Consent(
                        id=uuid.uuid4(),
                        merchant_id=merchant.id,
                        consent_type=ctype,
                        purpose="test",
                        status="granted",
                        consent_text_version="v2-multi-ai",
                        granted_at=now,
                        created_at=now,
                    )
                )
            db.commit()
            r2 = tc.get("/api/v1/insurance/insights", headers=auth_headers(uid))
            assert r2.status_code == 200
            assert r2.json()["merchant_business_type"] == "kirana"
    finally:
        app.dependency_overrides.clear()
