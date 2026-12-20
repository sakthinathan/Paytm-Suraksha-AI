"""Deterministic synthetic AI Evaluation & Trust Framework.

Evaluates grounding, abstention, catalogue matching, reconciliation accuracy,
and negative safety cases without fabricating accuracy percentages.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models import Invoice, InvoiceExtraction, Merchant
from app.models.insurance import InsuranceProduct, InsuranceProductVersion
from app.schemas.invoices import InvoiceDocumentData
from app.services.invoices.validation import validate_invoice
from app.services.rag_service import retrieve_relevant_chunks
from app.services.recommendations import (
    build_insurance_recommendations,
    build_purchase_intelligence,
)
from app.services.what_if_simulator import simulate_what_if_scenario


def run_synthetic_evaluation() -> dict[str, Any]:
    """Execute deterministic synthetic evaluation scenarios in an isolated in-memory DB."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    cases: list[dict[str, Any]] = []

    try:
        with SessionLocal() as db:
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
                    coverage_description="Demo cover",
                    covered_risks=["Fire", "Burglary"],
                    exclusions=["Wear and tear"],
                    sum_insured_min=Decimal("10000.00"),
                    sum_insured_max=Decimal("500000.00"),
                    deductible=Decimal("1000.00"),
                    eligibility_configuration={},
                    premium_configuration={},
                    effective_from=now,
                    active=True,
                )
            )
            merchant = Merchant(
                id=uuid.uuid4(),
                auth_user_id=uuid.uuid4(),
                owner_name="Eval Owner",
                display_name="Eval Owner",
                business_name="Demo Kirana Mart",
                business_type="kirana",
                phone="9999999991",
                preferred_language="en",
                city="Bengaluru",
                state="Karnataka",
            )
            db.add(merchant)
            db.commit()

            sample_payload = {
                "header": {
                    "supplier_name": "Demo Wholesale Distributors",
                    "supplier_gstin": "NOT APPLICABLE — FICTIONAL DEMO ENTITY",
                    "invoice_number": "DEMO-INV-2026-001",
                    "invoice_date": "2026-12-18",
                    "merchant_name": "Demo Kirana Mart",
                    "merchant_gstin": "NOT APPLICABLE — FICTIONAL DEMO ENTITY",
                    "currency": "INR",
                    "subtotal": "20540.00",
                    "cgst": "513.50",
                    "sgst": "513.50",
                    "total_amount": "21567.00",
                    "purchase_category": "inventory_restock",
                },
                "items": [
                    {
                        "description": "Packaged rice 25 kg",
                        "quantity": "10",
                        "unit": "bag",
                        "unit_price": "1250.00",
                        "line_total": "12500.00",
                        "product_category": "packaged_food",
                        "confidence": "0.95",
                    },
                    {
                        "description": "Sunflower oil 5 L",
                        "quantity": "8",
                        "unit": "can",
                        "unit_price": "690.00",
                        "line_total": "5520.00",
                        "product_category": "cooking_oil",
                        "confidence": "0.95",
                    },
                    {
                        "description": "Wheat flour 10 kg",
                        "quantity": "6",
                        "unit": "bag",
                        "unit_price": "420.00",
                        "line_total": "2520.00",
                        "product_category": "packaged_food",
                        "confidence": "0.95",
                    },
                ],
            }

            # Case 1: Invoice exists but is NOT confirmed -> excluded
            inv_unconf = Invoice(
                id=uuid.uuid4(),
                merchant_id=merchant.id,
                original_filename="unconfirmed.pdf",
                storage_provider="local",
                storage_path=f"{merchant.id}/unconf.pdf",
                content_type="application/pdf",
                file_size=100,
                file_sha256="eval-sha-unconf",
                status="REVIEW_REQUIRED",
                uploaded_at=now,
                processed_at=now,
            )
            db.add(inv_unconf)
            db.flush()
            db.add(
                InvoiceExtraction(
                    id=uuid.uuid4(),
                    invoice_id=inv_unconf.id,
                    extraction_version=1,
                    provider="OPENAI_RESPONSES",
                    model="gpt-4o-mini",
                    raw_structured_output=sample_payload,
                    validation_status="REVIEW_REQUIRED",
                    extraction_status="COMPLETED",
                )
            )
            db.commit()
            pi_unconf = build_purchase_intelligence(db, merchant)
            cases.append(
                {
                    "case_id": "NEG-01",
                    "name": "Unconfirmed invoice excluded",
                    "passed": pi_unconf["confirmed_invoice_count"] == 0
                    and pi_unconf["unconfirmed_invoice_count"] == 1,
                }
            )

            # Case 2: No current stock valuation -> missing_information flagged
            recs = build_insurance_recommendations(db, merchant)["recommendations"]
            cases.append(
                {
                    "case_id": "NEG-02",
                    "name": "Missing current stock valuation reported",
                    "passed": bool(recs)
                    and any("stock" in m.lower() for m in recs[0]["missing_information"]),
                }
            )

            # Case 3: No matching catalogue product (business interruption) -> catalogue_available=False
            bi_rec = next((r for r in recs if r["category"] == "BUSINESS_INTERRUPTION"), None)
            cases.append(
                {
                    "case_id": "NEG-03",
                    "name": "Unavailable catalogue product not marked available",
                    "passed": bi_rec is not None
                    and bi_rec["catalogue_available"] is False
                    and bi_rec["quote_available"] is False,
                }
            )

            # Case 4: RAG abstains on unrelated/unanswered query
            chunks, abstained = retrieve_relevant_chunks(db, "astronaut spacecraft warranty policy")
            cases.append(
                {
                    "case_id": "NEG-05",
                    "name": "RAG abstention on unsupported document query",
                    "passed": abstained is True and len(chunks) == 0,
                }
            )

            # Case 5: What-if simulator refuses unsupported business interruption payout
            sim_bi = simulate_what_if_scenario(
                db,
                scenario_type="business_interruption",
                hypothetical_loss=Decimal(50000),
                coverage_limit=Decimal(200000),
                closure_days=10,
            )
            cases.append(
                {
                    "case_id": "NEG-10",
                    "name": "What-if refuses unsupported payout calculation",
                    "passed": sim_bi["supported"] is False and sim_bi["illustrative_payable"] is None,
                }
            )

            # Case 6: Historical purchases not mistaken for current stock
            cases.append(
                {
                    "case_id": "NEG-08",
                    "name": "Historical purchases distinguished from current stock",
                    "passed": pi_unconf["data_basis"] == "HISTORICAL_CONFIRMED_PURCHASES"
                    and "verified_current_inventory" in pi_unconf["inventory_distinction"],
                }
            )

            # Case 7: Demo invoice reconciliation accuracy
            val = validate_invoice(InvoiceDocumentData.model_validate(sample_payload))
            cases.append(
                {
                    "case_id": "POS-01",
                    "name": "Demo invoice decimal reconciliation & fictional GSTIN",
                    "passed": val.errors == []
                    and val.differences == []
                    and "SUPPLIER_GSTIN_DEMO_NOT_APPLICABLE" in val.warnings,
                }
            )
    finally:
        engine.dispose()

    passed_count = sum(1 for c in cases if c["passed"])
    total_count = len(cases)
    return {
        "evaluation_dataset": "suraksha_synthetic_eval_v1",
        "evaluated_at": datetime.now(UTC).isoformat(),
        "total_cases": total_count,
        "passed_cases": passed_count,
        "failed_cases": total_count - passed_count,
        "pass_rate_measured": f"{passed_count}/{total_count}",
        "cases": cases,
        "note": "Measured strictly on synthetic evaluation cases; not a claim of live production accuracy.",
    }
