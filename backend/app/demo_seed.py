"""Reproducible, idempotent synthetic demo-data seeder for local development and demos."""

from __future__ import annotations

import argparse
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import (
    AuditLog,
    Consent,
    Invoice,
    InvoiceExtraction,
    Merchant,
    PaymentEvent,
    RiskEvent,
)
from app.schemas.consent import CONSENT_PURPOSES

DEMO_USER_ID = uuid.UUID("00000000-0000-4000-8000-000000000800")
DEMO_MERCHANT_ID = uuid.UUID("00000000-0000-4000-8000-000000000801")
DEMO_EVENT_ID = uuid.UUID("00000000-0000-4000-8000-000000000802")
DEMO_RISK_ID = uuid.UUID("00000000-0000-4000-8000-000000000803")
DEMO_INVOICE_ID = uuid.UUID("00000000-0000-4000-8000-000000000804")
DEMO_EXTRACTION_ID = uuid.UUID("00000000-0000-4000-8000-000000000805")

DEMO_CONSENT_VERSION = "demo-seed-v1"
DEMO_EVENT_IDEMPOTENCY_KEY = "demo-seed-payment-001"
DEMO_INVOICE_FILENAME = "demo-restock-invoice.pdf"
DEMO_INVOICE_STORAGE_PATH = "demo-seed/demo-restock-invoice.pdf"


def seed_demo_data(db: Session, *, app_env: str | None = None) -> dict[str, object]:
    """Idempotently seed synthetic merchant, consents, event, risk signal, and confirmed invoice."""
    resolved_env = (app_env or get_settings().app_env).lower()
    if resolved_env == "production":
        raise RuntimeError("Demo seeding is disabled in production environments.")

    now = datetime.now(UTC)
    created_counts = {
        "merchant": 0,
        "consents": 0,
        "payment_event": 0,
        "risk_event": 0,
        "invoice": 0,
        "invoice_extraction": 0,
    }

    merchant = db.get(Merchant, DEMO_MERCHANT_ID)
    if merchant is None:
        merchant = db.scalar(select(Merchant).where(Merchant.auth_user_id == DEMO_USER_ID))
    if merchant is None:
        merchant = Merchant(
            id=DEMO_MERCHANT_ID,
            auth_user_id=DEMO_USER_ID,
            owner_name="Asha Rao (Demo)",
            display_name="Demo Kirana Mart [DEMO]",
            business_name="Demo Kirana Mart [DEMO]",
            business_type="retail",
            phone="9000000801",
            email="demo-merchant@suraksha.example.invalid",
            preferred_language="en",
            city="Bengaluru",
            state="Karnataka",
        )
        db.add(merchant)
        db.flush()
        created_counts["merchant"] = 1

    for consent_type, purpose in CONSENT_PURPOSES.items():
        latest_consent = db.scalar(
            select(Consent)
            .where(
                Consent.merchant_id == merchant.id,
                Consent.consent_type == consent_type.value,
            )
            .order_by(Consent.created_at.desc(), Consent.id.desc())
            .limit(1)
        )
        if latest_consent is None or latest_consent.status != "granted":
            db.add(
                Consent(
                    merchant_id=merchant.id,
                    consent_type=consent_type.value,
                    purpose=purpose,
                    status="granted",
                    consent_text_version=DEMO_CONSENT_VERSION,
                    granted_at=now,
                    created_at=now,
                )
            )
            created_counts["consents"] += 1

    db.flush()

    event = db.get(PaymentEvent, DEMO_EVENT_ID)
    if event is None:
        event = db.scalar(
            select(PaymentEvent).where(
                PaymentEvent.merchant_id == merchant.id,
                PaymentEvent.idempotency_key == DEMO_EVENT_IDEMPOTENCY_KEY,
            )
        )
    if event is None:
        fingerprint = hashlib.sha256(
            f"{merchant.id}:{DEMO_EVENT_IDEMPOTENCY_KEY}".encode()
        ).hexdigest()
        event = PaymentEvent(
            id=DEMO_EVENT_ID,
            merchant_id=merchant.id,
            event_type="supplier_payment",
            amount=Decimal("25000.00"),
            currency="INR",
            category="inventory_restock",
            merchant_reference="SIM-DEMO-SEED-001",
            event_time=now - timedelta(hours=2),
            source="SIMULATOR",
            description="Synthetic demo supplier restock payment [DEMO]",
            idempotency_key=DEMO_EVENT_IDEMPOTENCY_KEY,
            event_fingerprint=fingerprint,
        )
        db.add(event)
        db.flush()
        created_counts["payment_event"] = 1

    risk_event = db.get(RiskEvent, DEMO_RISK_ID)
    if risk_event is None:
        risk_event = db.scalar(
            select(RiskEvent).where(
                RiskEvent.merchant_id == merchant.id,
                RiskEvent.payment_event_id == event.id,
            )
        )
    if risk_event is None:
        risk_event = RiskEvent(
            id=DEMO_RISK_ID,
            merchant_id=merchant.id,
            payment_event_id=event.id,
            decision="POTENTIAL_RESTOCKING",
            eligible=True,
            reason_codes=["DEMO_SEED_SUPPLIER_RESTOCK"],
            suppression_reason=None,
            rule_version="v1",
            rule_configuration={"min_amount_inr": "5000.00", "category": "inventory_restock"},
            evaluated_at=now - timedelta(hours=2),
        )
        db.add(risk_event)
        db.flush()
        created_counts["risk_event"] = 1

    invoice_bytes = b"%PDF-1.4\n% Synthetic demo invoice placeholder\n"
    demo_header = {
        "supplier_name": "Demo Wholesale Distributors [DEMO]",
        "invoice_number": "DEMO-INV-2026-001",
        "invoice_date": (now - timedelta(days=2)).date().isoformat(),
        "currency": "INR",
        "purchase_category": "inventory_restock",
        "subtotal_amount": "25000.00",
        "tax_amount": "0.00",
        "total_amount": "25000.00",
    }
    demo_doc = {
        "header": demo_header,
        "line_items": [
            {
                "description": "Synthetic packaged FMCG stock lot [DEMO]",
                "quantity": "10",
                "unit_price": "2500.00",
                "line_total": "25000.00",
            }
        ],
    }

    invoice = db.get(Invoice, DEMO_INVOICE_ID)
    if invoice is None:
        invoice = Invoice(
            id=DEMO_INVOICE_ID,
            merchant_id=merchant.id,
            original_filename=DEMO_INVOICE_FILENAME,
            storage_provider="local",
            storage_path=DEMO_INVOICE_STORAGE_PATH,
            content_type="application/pdf",
            file_size=len(invoice_bytes),
            file_sha256=hashlib.sha256(invoice_bytes).hexdigest(),
            status="CONFIRMED",
            reviewed_header=demo_header,
            confirmed_header=demo_header,
            uploaded_at=now - timedelta(hours=2),
            processed_at=now - timedelta(hours=1, minutes=30),
            confirmed_at=now - timedelta(hours=1),
        )
        db.add(invoice)
        db.flush()
        created_counts["invoice"] = 1

    extraction = db.get(InvoiceExtraction, DEMO_EXTRACTION_ID)
    if extraction is None:
        extraction = InvoiceExtraction(
            id=DEMO_EXTRACTION_ID,
            invoice_id=invoice.id,
            extraction_version=1,
            processing_key="demo-seed-extract-001",
            provider="MOCK_PROVIDER",
            model="demo-seed",
            raw_structured_output=demo_doc,
            reviewed_output=demo_doc,
            reviewed_validation={"valid": True, "errors": [], "warnings": []},
            overall_confidence=Decimal("0.9900"),
            field_confidence={"supplier_name": 0.99, "total_amount": 0.99},
            provider_warnings=[],
            extraction_status="CONFIRMED",
            validation_status="VALID",
            validation_errors=[],
            validation_warnings=[],
            reconciliation_differences=[],
        )
        db.add(extraction)
        db.flush()
        created_counts["invoice_extraction"] = 1

    if any(created_counts.values()):
        db.add(
            AuditLog(
                merchant_id=merchant.id,
                actor_auth_user_id=DEMO_USER_ID,
                action="demo.seed",
                entity_type="merchant",
                entity_id=merchant.id,
                details={"demo": True, "created": created_counts},
            )
        )

    db.commit()
    return {
        "merchant_id": str(merchant.id),
        "user_id": str(DEMO_USER_ID),
        "event_id": str(event.id),
        "risk_event_id": str(risk_event.id),
        "invoice_id": str(invoice.id),
        "created": created_counts,
    }


def demo_seed_status(db: Session) -> dict[str, bool]:
    """Return presence flags for synthetic demo-seed records."""
    return {
        "merchant": db.get(Merchant, DEMO_MERCHANT_ID) is not None,
        "payment_event": db.get(PaymentEvent, DEMO_EVENT_ID) is not None,
        "risk_event": db.get(RiskEvent, DEMO_RISK_ID) is not None,
        "invoice": db.get(Invoice, DEMO_INVOICE_ID) is not None,
        "invoice_extraction": db.get(InvoiceExtraction, DEMO_EXTRACTION_ID) is not None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Paytm Suraksha AI synthetic demo data utility")
    parser.add_argument("command", choices=["seed", "status"], default="seed", nargs="?")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        if args.command == "status":
            print(demo_seed_status(db))
        else:
            print(seed_demo_data(db))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
