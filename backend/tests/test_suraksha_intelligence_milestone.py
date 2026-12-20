"""Tests for Suraksha Intelligence Engine, What-If Simulator, Multilingual RAG Copilot, and AI Evaluation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core import auth
from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.main import app
from app.models import Consent, Invoice, InvoiceExtraction, Merchant
from app.models.insurance import InsuranceProduct, InsuranceProductVersion
from app.services.ai_evaluation import run_synthetic_evaluation
from app.services.rag_service import retrieve_relevant_chunks
from app.services.what_if_simulator import simulate_what_if_scenario
from tests.test_api import ISSUER, SECRET, auth_headers


@pytest.fixture
def milestone_api(tmp_path, monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'milestone.db'}", connect_args={"check_same_thread": False}
    )
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    cfg = Settings(
        app_env="test",
        ai_mode="simulated",
        supabase_url=ISSUER.removesuffix("/auth/v1"),
        supabase_jwt_secret=SECRET,
    )

    def override_db():
        with Session() as s:
            yield s

    monkeypatch.setattr(auth, "get_settings", lambda: cfg)
    monkeypatch.setattr(get_settings, "__wrapped__", lambda: cfg, raising=False)
    monkeypatch.setattr("app.api.ai.get_settings", lambda: cfg)
    monkeypatch.setattr("app.api.admin.get_settings", lambda: cfg)
    app.dependency_overrides[get_db] = override_db

    with Session() as db:
        now = datetime.now(UTC)
        prod = InsuranceProduct(id=uuid.uuid4(), product_code="MERCHANT_STOCK_PROTECTION", active=True)
        db.add(prod)
        db.flush()
        db.add(
            InsuranceProductVersion(
                id=uuid.uuid4(),
                product_id=prod.id,
                version="v1.0",
                name="Merchant Stock Protection [DEMO]",
                description="Demo stock protection",
                category="STOCK",
                demo_status="DEMO_ONLY",
                coverage_description="Covers stock against fire and burglary",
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
        uid = uuid.uuid4()
        merchant = Merchant(
            id=uuid.uuid4(),
            auth_user_id=uid,
            owner_name="Demo Owner",
            display_name="Demo Owner",
            business_name="Demo Kirana Mart",
            business_type="kirana",
            phone="9876501234",
            preferred_language="en",
            city="Bengaluru",
            state="Karnataka",
        )
        db.add(merchant)
        db.flush()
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
        inv = Invoice(
            id=uuid.uuid4(),
            merchant_id=merchant.id,
            original_filename="demo_invoice_01_simple.pdf",
            storage_provider="local",
            storage_path=f"{merchant.id}/demo.pdf",
            content_type="application/pdf",
            file_size=1024,
            file_sha256="milestone-sha-1",
            status="CONFIRMED",
            uploaded_at=now,
            processed_at=now,
            confirmed_at=now,
        )
        db.add(inv)
        db.flush()
        payload = {
            "header": {
                "supplier_name": "Demo Wholesale Distributors",
                "invoice_number": "DEMO-INV-2026-001",
                "invoice_date": "2026-12-18",
                "currency": "INR",
                "subtotal": "20540.00",
                "cgst": "513.50",
                "sgst": "513.50",
                "total_amount": "21567.00",
            },
            "items": [
                {
                    "description": "Packaged rice 25 kg",
                    "quantity": "10",
                    "unit": "bag",
                    "unit_price": "1250.00",
                    "line_total": "12500.00",
                    "product_category": "packaged_food",
                }
            ],
        }
        db.add(
            InvoiceExtraction(
                id=uuid.uuid4(),
                invoice_id=inv.id,
                extraction_version=1,
                provider="OPENAI_RESPONSES",
                model="gpt-4o-mini",
                raw_structured_output=payload,
                reviewed_output=payload,
                validation_status="VALID",
                extraction_status="COMPLETED",
            )
        )
        db.commit()

    try:
        with TestClient(app) as tc:
            yield tc, Session, uid, cfg
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_suraksha_intelligence_and_risk_graph(milestone_api) -> None:
    tc, _, uid, _ = milestone_api
    res = tc.get("/api/v1/insurance/intelligence", headers=auth_headers(uid))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["context"]["engine_name"] == "Suraksha Intelligence Engine"
    assert len(body["risk_assessments"]) == 8
    assert all(r["is_confirmed"] is False for r in body["risk_assessments"])
    stages = {node["stage"] for node in body["risk_graph"]["nodes"]}
    assert {"EVIDENCE", "ACTIVITY", "EXPOSURE", "CATEGORY", "PRODUCT"}.issubset(stages)
    assert len(body["risk_graph"]["edges"]) >= 4


def test_what_if_simulator_supported_and_unsupported(milestone_api) -> None:
    tc, Session, uid, _ = milestone_api
    ok = tc.post(
        "/api/v1/insurance/what-if",
        headers=auth_headers(uid),
        json={"scenario_type": "stock_damage", "hypothetical_loss": "200000", "coverage_limit": "300000"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["supported"] is True
    assert ok.json()["illustrative_payable"] == "199000.00"  # 200000 - 1000 deductible

    unsupported = tc.post(
        "/api/v1/insurance/what-if",
        headers=auth_headers(uid),
        json={"scenario_type": "business_interruption", "hypothetical_loss": "50000", "coverage_limit": "200000", "closure_days": 10},
    )
    assert unsupported.status_code == 200
    assert unsupported.json()["supported"] is False
    assert unsupported.json()["illustrative_payable"] is None

    with Session() as db:
        direct = simulate_what_if_scenario(
            db,
            scenario_type="deductible_change",
            hypothetical_loss=Decimal(50000),
            coverage_limit=Decimal(100000),
            custom_deductible=Decimal(5000),
        )
        assert direct["illustrative_payable"] == "45000.00"


def test_rag_retrieval_citations_and_abstention(milestone_api) -> None:
    _, Session, _, _ = milestone_api
    with Session() as db:
        chunks, abstained = retrieve_relevant_chunks(db, "What does Merchant Stock Protection exclude?")
        assert abstained is False
        assert len(chunks) >= 1
        assert any("catalogue-merchant_stock_protection" == c["doc_id"] for c in chunks)

        empty_chunks, empty_abstained = retrieve_relevant_chunks(db, "lunar spacecraft hull insurance")
        assert empty_abstained is True
        assert empty_chunks == []


@pytest.mark.parametrize("lang", ["en", "ta", "hi", "kn", "ml", "te"])
def test_multilingual_copilot_and_citations(milestone_api, lang: str) -> None:
    tc, _, uid, _ = milestone_api
    res = tc.post(
        "/api/v1/ai/merchant-assistant",
        headers=auth_headers(uid),
        json={"question": "What does Merchant Stock Protection exclude?", "language": lang},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["language"] == lang
    assert body["abstained"] is False
    assert len(body["citations"]) >= 1
    if lang == "en":
        assert body["untranslated_terms"] == []
    else:
        assert "NON-BINDING" in body["untranslated_terms"]


def test_synthetic_ai_evaluation_and_admin_rbac(milestone_api, monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _, uid, cfg = milestone_api
    report = run_synthetic_evaluation()
    assert report["total_cases"] == 10
    assert report["passed_cases"] == 10
    assert report["failed_cases"] == 0
    assert report["metrics"]["unsupported_claim_rate"] == "0/10"

    # Non-admin merchant rejected with 403
    forbidden = tc.get("/api/v1/admin/ai-evaluation", headers=auth_headers(uid))
    assert forbidden.status_code == 403
    assert tc.get("/api/v1/admin/feedback-summary", headers=auth_headers(uid)).status_code == 403

    # Provisioned admin succeeds
    admin_uid = uuid.uuid4()
    admin_cfg = Settings(
        app_env="test",
        ai_mode="simulated",
        supabase_url=cfg.supabase_url,
        supabase_jwt_secret=SECRET,
        admin_user_ids=str(admin_uid),
    )
    monkeypatch.setattr(auth, "get_settings", lambda: admin_cfg)
    ok = tc.get("/api/v1/admin/ai-evaluation", headers=auth_headers(admin_uid))
    assert ok.status_code == 200, ok.text
    assert ok.json()["pass_rate_measured"] == "10/10"


def test_merchant_feedback_consent_isolation_and_admin_summary(
    milestone_api, monkeypatch: pytest.MonkeyPatch
) -> None:
    tc, _, uid, cfg = milestone_api

    # Submit discovery survey, rating, and irrelevant report
    r1 = tc.post(
        "/api/v1/merchants/feedback",
        headers=auth_headers(uid),
        json={
            "feedback_type": "discovery_survey",
            "insurance_awareness": "basic",
            "operational_challenges": ["stock_damage"],
            "protection_concerns": "Monsoon water damage",
        },
    )
    assert r1.status_code == 201, r1.text
    r2 = tc.post(
        "/api/v1/merchants/feedback",
        headers=auth_headers(uid),
        json={
            "feedback_type": "recommendation_rating",
            "recommendation_category": "STOCK_PROTECTION",
            "usefulness_rating": 5,
            "is_relevant": True,
        },
    )
    assert r2.status_code == 201
    r3 = tc.post(
        "/api/v1/merchants/feedback",
        headers=auth_headers(uid),
        json={
            "feedback_type": "irrelevant_report",
            "recommendation_category": "BUSINESS_INTERRUPTION",
            "is_relevant": False,
        },
    )
    assert r3.status_code == 201

    mine = tc.get("/api/v1/merchants/feedback", headers=auth_headers(uid))
    assert mine.status_code == 200
    assert len(mine.json()) == 3

    # Admin sees aggregated summary
    admin_uid = uuid.uuid4()
    admin_cfg = Settings(
        app_env="test",
        ai_mode="simulated",
        supabase_url=cfg.supabase_url,
        supabase_jwt_secret=SECRET,
        admin_user_ids=str(admin_uid),
    )
    monkeypatch.setattr(auth, "get_settings", lambda: admin_cfg)
    summary = tc.get("/api/v1/admin/feedback-summary", headers=auth_headers(admin_uid))
    assert summary.status_code == 200, summary.text
    assert summary.json()["total_submissions"] == 3
    assert summary.json()["irrelevant_reports"] == 1
    assert summary.json()["avg_usefulness_rating"] == 5.0
