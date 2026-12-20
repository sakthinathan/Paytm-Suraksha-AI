import io
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError
from pypdf import PdfWriter
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from test_database import create_test_engine, reset_postgres_data

from app.core import auth
from app.core.config import Settings
from app.core.database import get_db
from app.main import app
from app.models import AuditLog, Invoice, InvoiceExtraction, InvoiceItem
from app.schemas.invoices import InvoiceDocumentData, InvoiceHeader, InvoiceLineItem
from app.services.invoices.providers.base import ProviderError
from app.services.invoices.providers.multimodal_provider import OpenAIMultimodalProvider
from app.services.invoices.validation import validate_invoice

SECRET = "task-004-invoice-test-key-long-enough-32chars"
ISSUER = "https://invoice-test.supabase.co/auth/v1"


@pytest.fixture
def invoice_api(tmp_path, monkeypatch):
    from app import main

    main.rate_limiter.reset()
    settings = Settings(
        app_env="test",
        supabase_url=ISSUER.removesuffix("/auth/v1"),
        supabase_jwt_secret=SECRET,
        invoice_local_storage_dir=str(tmp_path / "private-invoices"),
        invoice_max_file_size_bytes=1024 * 1024,
        invoice_max_pdf_pages=2,
    )
    engine = create_test_engine(
        tmp_path, "invoice-api.db", connect_args={"check_same_thread": False, "timeout": 15}
    )
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr("app.api.invoices.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.invoices.service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.invoices.extraction_service.get_settings", lambda: settings)
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, test_session, settings
    app.dependency_overrides.clear()
    main.rate_limiter.reset()
    reset_postgres_data(engine)
    engine.dispose()


def headers(user_id: uuid.UUID) -> dict[str, str]:
    now = datetime.now(UTC)
    value = jwt.encode(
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
    return {"Authorization": f"Bearer {value}"}


def merchant(client: TestClient, user_id: uuid.UUID, suffix: str = "00") -> None:
    response = client.post(
        "/api/v1/auth/profile",
        headers=headers(user_id),
        json={
            "owner_name": "Asha Rao",
            "business_name": "Asha Stores",
            "business_type": "retail",
            "phone": f"98765432{suffix}",
            "email": "asha@example.com",
            "preferred_language": "en",
        },
    )
    assert response.status_code == 201, response.text


def invoice_consent(client: TestClient, user_id: uuid.UUID) -> None:
    response = client.post(
        "/api/v1/consents",
        headers=headers(user_id),
        json={"consent_type": "invoice_processing", "consent_text_version": "v1"},
    )
    assert response.status_code == 201, response.text


def pdf_bytes(pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=300, height=400)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def image_bytes(kind: str) -> bytes:
    image = Image.new("RGB", (24, 24), "white")
    output = io.BytesIO()
    image.save(output, format=kind)
    return output.getvalue()


def upload(client, user_id, filename, content, content_type="application/pdf"):
    return client.post(
        "/api/v1/invoices/upload",
        headers=headers(user_id),
        files={"file": (filename, content, content_type)},
    )


def valid_review() -> dict:
    return {
        "header": {
            "supplier_name": "Asha Wholesale",
            "supplier_gstin": None,
            "invoice_number": "INV-1001",
            "invoice_date": "2026-10-12",
            "merchant_name": "Asha Stores",
            "merchant_gstin": None,
            "currency": "INR",
            "subtotal": "100.00",
            "taxable_amount": "100.00",
            "cgst": "9.00",
            "sgst": "9.00",
            "igst": "0.00",
            "other_charges": "0.00",
            "total_amount": "118.00",
            "purchase_category": "inventory_restock",
        },
        "items": [
            {
                "description": "Rice bag",
                "product_code_or_hsn": "1006",
                "quantity": "2",
                "unit": "bag",
                "unit_price": "50.00",
                "taxable_amount": "100.00",
                "gst_rate": "18",
                "gst_amount": "18.00",
                "line_total": "118.00",
                "product_category": "grocery",
                "confidence": None,
            }
        ],
    }


def test_auth_consent_gates_and_cross_merchant_invoice_access(invoice_api) -> None:
    client, _, _ = invoice_api
    user_id, other_id = uuid.uuid4(), uuid.uuid4()
    merchant(client, user_id, "11")
    merchant(client, other_id, "12")
    assert (
        client.post("/api/v1/invoices/upload", files={"file": ("x.pdf", pdf_bytes())}).status_code
        == 401
    )
    blocked = upload(client, user_id, "x.pdf", pdf_bytes())
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "INVOICE_PROCESSING_CONSENT_REQUIRED"
    blocked_before_multipart_parse = client.post(
        "/api/v1/invoices/upload", headers=headers(user_id), json={"unsupported": "body"}
    )
    assert blocked_before_multipart_parse.status_code == 403
    invoice_consent(client, user_id)
    created = upload(client, user_id, "x.pdf", pdf_bytes())
    assert created.status_code == 201, created.text
    invoice_id = created.json()["invoice"]["invoice_id"]
    assert (
        client.get(f"/api/v1/invoices/{invoice_id}", headers=headers(other_id)).status_code == 404
    )
    assert (
        client.get(f"/api/v1/invoices/{invoice_id}/file", headers=headers(other_id)).status_code
        == 404
    )
    db = invoice_api[1]()
    actions = db.scalars(select(AuditLog.action)).all()
    assert "invoice.processing_blocked" in actions
    db.close()


def test_upload_rejects_invalid_content_length_before_parsing(invoice_api) -> None:
    client, _, _ = invoice_api
    user_id = uuid.uuid4()
    merchant(client, user_id, "19")
    invoice_consent(client, user_id)
    response = client.post(
        "/api/v1/invoices/upload",
        headers={**headers(user_id), "Content-Length": "invalid"},
        files={"file": ("invoice.pdf", pdf_bytes(), "application/pdf")},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Content-Length"


def test_upload_signatures_limits_names_and_duplicates(invoice_api) -> None:
    client, _, settings = invoice_api
    user_id = uuid.uuid4()
    merchant(client, user_id, "21")
    invoice_consent(client, user_id)
    assert upload(client, user_id, "empty.pdf", b"").status_code == 422
    assert upload(client, user_id, "fake.pdf", b"not a pdf").status_code == 415
    assert upload(client, user_id, "file.exe", pdf_bytes()).status_code == 415
    assert (
        upload(
            client, user_id, "large.pdf", b"x" * (settings.invoice_max_file_size_bytes + 1)
        ).status_code
        == 413
    )
    assert upload(client, user_id, "bad.pdf", b"%PDF-not-valid").status_code == 422
    too_many = upload(client, user_id, "many.pdf", pdf_bytes(3))
    assert too_many.status_code == 422
    first = upload(client, user_id, "../../secret.pdf", pdf_bytes())
    assert first.status_code == 201, first.text
    assert first.json()["invoice"]["original_filename"] == "secret.pdf"
    duplicate = upload(client, user_id, "different.pdf", pdf_bytes())
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["invoice"]["invoice_id"] == first.json()["invoice"]["invoice_id"]
    local_root = settings.invoice_local_storage_dir
    assert next(Path(local_root).rglob("*.pdf")).stat().st_mode & 0o077 == 0


@pytest.mark.parametrize(
    ("name", "kind", "mime"), [("one.png", "PNG", "image/png"), ("one.jpg", "JPEG", "image/jpeg")]
)
def test_supported_images_upload_and_proxy_download(invoice_api, name, kind, mime) -> None:
    client, _, _ = invoice_api
    user_id = uuid.uuid4()
    merchant(client, user_id, "31" if kind == "PNG" else "32")
    invoice_consent(client, user_id)
    uploaded = upload(client, user_id, name, image_bytes(kind), mime)
    assert uploaded.status_code == 201, uploaded.text
    invoice_id = uploaded.json()["invoice"]["invoice_id"]
    fetched = client.get(f"/api/v1/invoices/{invoice_id}/file", headers=headers(user_id))
    assert fetched.status_code == 200
    assert fetched.headers["cache-control"] == "private, no-store"
    assert fetched.content == image_bytes(kind)


def test_mock_extraction_review_confirmation_and_history_preservation(invoice_api) -> None:
    client, test_session, _ = invoice_api
    user_id = uuid.uuid4()
    merchant(client, user_id, "41")
    invoice_consent(client, user_id)
    created = upload(client, user_id, "review.pdf", pdf_bytes())
    invoice_id = created.json()["invoice"]["invoice_id"]
    processed = client.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers(user_id))
    assert processed.status_code == 200, processed.text
    invoice = processed.json()
    assert invoice["status"] == "REVIEW_REQUIRED"
    assert invoice["extraction"]["provider"] == "MOCK_PROVIDER"
    assert invoice["extraction"]["metadata"]["provider"] == "MOCK_PROVIDER"
    assert invoice["extraction"]["metadata"]["warnings"]
    assert invoice["extraction"]["raw_structured_output"]["header"]["invoice_number"] is None
    invalid_confirm = client.post(
        f"/api/v1/invoices/{invoice_id}/confirm", headers=headers(user_id)
    )
    assert invalid_confirm.status_code == 409
    reviewed = client.patch(
        f"/api/v1/invoices/{invoice_id}/review", headers=headers(user_id), json=valid_review()
    )
    assert reviewed.status_code == 200, reviewed.text
    assert (
        reviewed.json()["extraction"]["reviewed_output"]["header"]["invoice_number"] == "INV-1001"
    )
    confirmed = client.post(f"/api/v1/invoices/{invoice_id}/confirm", headers=headers(user_id))
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "CONFIRMED"
    assert confirmed.json()["confirmed_data"]["header"]["invoice_number"] == "INV-1001"
    assert (
        confirmed.json()["extraction"]["raw_structured_output"]["header"]["invoice_number"] is None
    )
    assert (
        client.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers(user_id)).status_code
        == 409
    )
    db = test_session()
    assert db.scalar(select(InvoiceItem.merchant_confirmed)) is True
    assert db.scalar(select(InvoiceExtraction.extraction_version)) == 1
    assert db.scalar(select(Invoice.status)) == "CONFIRMED"
    db.close()


def test_consent_revocation_blocks_processing_and_content_access(invoice_api) -> None:
    client, _, _ = invoice_api
    user_id = uuid.uuid4()
    merchant(client, user_id, "51")
    invoice_consent(client, user_id)
    created = upload(client, user_id, "revoke.pdf", pdf_bytes())
    invoice_id = created.json()["invoice"]["invoice_id"]
    record = next(
        value["current_record"]
        for value in client.get("/api/v1/consents/me", headers=headers(user_id)).json()
        if value["consent_type"] == "invoice_processing"
    )
    assert (
        client.post(f"/api/v1/consents/{record['id']}/revoke", headers=headers(user_id)).status_code
        == 200
    )
    assert (
        client.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers(user_id)).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/invoices/{invoice_id}/file", headers=headers(user_id)).status_code
        == 403
    )
    assert client.get(f"/api/v1/invoices/{invoice_id}", headers=headers(user_id)).status_code == 403


def test_reprocess_preserves_previous_extraction_version_and_reject_transition(invoice_api) -> None:
    client, test_session, _ = invoice_api
    user_id = uuid.uuid4()
    merchant(client, user_id, "61")
    invoice_consent(client, user_id)
    invoice_id = upload(client, user_id, "versions.pdf", pdf_bytes()).json()["invoice"][
        "invoice_id"
    ]
    first = client.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers(user_id))
    assert first.status_code == 200
    retry = client.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers(user_id))
    assert retry.json()["extraction"]["extraction_version"] == 1
    reprocess_headers = {**headers(user_id), "Idempotency-Key": "reprocess-key-001"}
    second = client.post(
        f"/api/v1/invoices/{invoice_id}/process?reprocess=true", headers=reprocess_headers
    )
    assert second.status_code == 200, second.text
    repeated_reprocess = client.post(
        f"/api/v1/invoices/{invoice_id}/process?reprocess=true", headers=reprocess_headers
    )
    assert repeated_reprocess.status_code == 200
    db = test_session()
    versions = db.scalars(
        select(InvoiceExtraction.extraction_version)
        .where(InvoiceExtraction.invoice_id == uuid.UUID(invoice_id))
        .order_by(InvoiceExtraction.extraction_version)
    ).all()
    assert versions == [1, 2]
    db.close()
    rejected = client.post(
        f"/api/v1/invoices/{invoice_id}/reject",
        headers=headers(user_id),
        json={"reason": "Wrong supplier"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"


def test_provider_failure_moves_invoice_to_failed_and_keeps_error_safe(
    invoice_api, monkeypatch
) -> None:
    client, _, _ = invoice_api
    user_id = uuid.uuid4()
    merchant(client, user_id, "71")
    invoice_consent(client, user_id)
    invoice_id = upload(client, user_id, "failure.pdf", pdf_bytes()).json()["invoice"]["invoice_id"]

    class FailedProvider:
        def extract(self, content, content_type):
            raise ProviderError("provider failed with private content and secret")

    monkeypatch.setattr(
        "app.services.invoices.extraction_service.get_extraction_provider",
        lambda: FailedProvider(),
    )
    response = client.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers(user_id))
    assert response.status_code == 502
    assert "private content" not in response.text and "secret" not in response.text
    record = client.get(f"/api/v1/invoices/{invoice_id}", headers=headers(user_id))
    assert record.status_code == 200
    assert record.json()["status"] == "FAILED"


def test_validation_low_confidence_negative_values_and_invalid_date() -> None:
    with pytest.raises(ValidationError):
        InvoiceHeader(invoice_date="2026-99-99")
    data = InvoiceDocumentData(
        header=InvoiceHeader(currency="INR"),
        items=[
            InvoiceLineItem(
                quantity=Decimal(0),
                unit_price=Decimal(-1),
                confidence=Decimal("0.20"),
            )
        ],
    )
    checked = validate_invoice(data)
    assert "LINE_1_QUANTITY_NOT_POSITIVE" in checked.errors
    assert "LINE_1_UNIT_PRICE_NEGATIVE" in checked.errors
    assert "LOW_CONFIDENCE_LINE_ITEMS_REVIEW_CAREFULLY" in checked.warnings


def test_validation_gstin_precision_and_reconciliation() -> None:
    data = InvoiceDocumentData(
        header=InvoiceHeader(
            supplier_gstin="INVALID",
            invoice_date=date(2026, 1, 1),
            currency="INR",
            subtotal=Decimal("10.001"),
            taxable_amount=Decimal(10),
            cgst=Decimal(1),
            sgst=Decimal(1),
            igst=Decimal(0),
            total_amount=Decimal(12),
        ),
        items=[
            InvoiceLineItem(
                description="Item",
                quantity=Decimal(2),
                unit_price=Decimal(4),
                taxable_amount=Decimal(10),
                gst_rate=Decimal(18),
                gst_amount=Decimal(1),
                line_total=Decimal(11),
            )
        ],
    )
    checked = validate_invoice(data)
    assert checked.status == "INVALID"
    assert "SUPPLIER_GSTIN_FORMAT_INVALID" in checked.errors
    assert "SUBTOTAL_PRECISION_EXCEEDED" in checked.errors
    assert checked.differences
    assert "LINE_1_UNIT_EXTENSION_RECONCILIATION_MISMATCH" in checked.warnings


def test_openai_provider_structured_success_timeout_and_safe_error(monkeypatch) -> None:
    settings = Settings(
        app_env="test",
        invoice_extraction_provider="openai",
        openai_api_key="test-secret",
        invoice_extraction_model="configured-vision-model",
        invoice_extraction_retries=1,
        invoice_extraction_timeout_seconds=0.01,
    )

    class Response:
        status_code = 200
        is_error = False

        @staticmethod
        def json():
            return {"output_text": '{"header":{"supplier_name":"A"},"items":[]}'}

    class SuccessClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            assert kwargs["json"]["store"] is False
            assert kwargs["headers"]["Authorization"] == "Bearer test-secret"
            return Response()

    monkeypatch.setattr(
        "app.services.invoices.providers.multimodal_provider.httpx.Client", SuccessClient
    )
    result = OpenAIMultimodalProvider(settings).extract(b"%PDF-", "application/pdf")
    assert result.provider == "OPENAI_RESPONSES"
    assert result.model == "configured-vision-model"
    assert result.data.header.supplier_name == "A"

    class TimeoutClient(SuccessClient):
        def post(self, *args, **kwargs):
            raise httpx.ReadTimeout("secret document and key must not appear")

    monkeypatch.setattr(
        "app.services.invoices.providers.multimodal_provider.httpx.Client", TimeoutClient
    )
    with pytest.raises(ProviderError, match="timed out") as error:
        OpenAIMultimodalProvider(settings).extract(b"file", "image/png")
    assert "secret" not in str(error.value)

    class InvalidOutputClient(SuccessClient):
        def post(self, *args, **kwargs):
            class InvalidResponse(Response):
                @staticmethod
                def json():
                    return {"output_text": '{"header":{"unknown":"value"},"items":[]}'}

            return InvalidResponse()

    monkeypatch.setattr(
        "app.services.invoices.providers.multimodal_provider.httpx.Client", InvalidOutputClient
    )
    with pytest.raises(ProviderError, match="invalid structured"):
        OpenAIMultimodalProvider(settings).extract(b"file", "image/png")


def test_extraction_schema_rejects_extra_metadata_from_merchant() -> None:
    schema = valid_review()
    schema["provider"] = "FORGED"
    with pytest.raises(ValidationError):
        InvoiceDocumentData.model_validate(schema)


@pytest.mark.parametrize(
    ("raw_currency", "expected"),
    [
        ("INR", "INR"),
        ("inr", "INR"),
        (" ₹ ", "INR"),
        ("Rs", "INR"),
        ("Rs.", "INR"),
        ("Indian Rupees", "INR"),
        ("INR ₹", "INR"),
        ("USD", "USD"),
        ("usd", "USD"),
        ("US Dollars", "USD"),
        ("EUR", "EUR"),
        ("Euro", "EUR"),
    ],
)
def test_currency_normalization_and_validation(raw_currency: str, expected: str) -> None:
    payload = valid_review()
    payload["header"]["currency"] = raw_currency
    parsed = InvoiceDocumentData.model_validate(payload)
    assert parsed.header.currency == expected
    validation = validate_invoice(parsed)
    assert "CURRENCY_FORMAT_INVALID" not in validation.errors


def test_unknown_or_missing_currency_is_not_silently_converted() -> None:
    unknown_payload = valid_review()
    unknown_payload["header"]["currency"] = "Dollars"
    unknown_parsed = InvoiceDocumentData.model_validate(unknown_payload)
    assert unknown_parsed.header.currency == "Dollars"
    unknown_validation = validate_invoice(unknown_parsed)
    assert "CURRENCY_FORMAT_INVALID" in unknown_validation.errors

    missing_payload = valid_review()
    missing_payload["header"]["currency"] = "   "
    missing_parsed = InvoiceDocumentData.model_validate(missing_payload)
    assert missing_parsed.header.currency is None
    missing_validation = validate_invoice(missing_parsed)
    assert "CURRENCY_FORMAT_INVALID" not in missing_validation.errors


def test_review_recalculates_validation_and_blocks_invalid_confirmation(invoice_api) -> None:
    client, _, _ = invoice_api
    user_id = uuid.uuid4()
    merchant(client, user_id, "88")
    invoice_consent(client, user_id)
    up = upload(client, user_id, "currency.pdf", pdf_bytes())
    assert up.status_code == 201
    invoice_id = up.json()["invoice"]["invoice_id"]
    assert (
        client.post(
            f"/api/v1/invoices/{invoice_id}/process",
            headers={**headers(user_id), "Idempotency-Key": "proc-currency"},
        ).status_code
        == 200
    )

    bad_review = valid_review()
    bad_review["header"]["currency"] = "Dollars"
    saved_bad = client.patch(
        f"/api/v1/invoices/{invoice_id}/review",
        headers=headers(user_id),
        json=bad_review,
    )
    assert saved_bad.status_code == 200
    assert "CURRENCY_FORMAT_INVALID" in saved_bad.json()["extraction"]["validation"]["errors"]
    assert (
        client.post(
            f"/api/v1/invoices/{invoice_id}/confirm", headers=headers(user_id)
        ).status_code
        == 409
    )

    good_review = valid_review()
    good_review["header"]["currency"] = "Rs."
    saved_good = client.patch(
        f"/api/v1/invoices/{invoice_id}/review",
        headers=headers(user_id),
        json=good_review,
    )
    assert saved_good.status_code == 200
    assert saved_good.json()["extraction"]["reviewed_output"]["header"]["currency"] == "INR"
    assert saved_good.json()["extraction"]["validation"]["errors"] == []

    confirmed = client.post(
        f"/api/v1/invoices/{invoice_id}/confirm", headers=headers(user_id)
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"

    fetched = client.get(f"/api/v1/invoices/{invoice_id}", headers=headers(user_id))
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "CONFIRMED"
    assert fetched.json()["confirmed_data"]["header"]["currency"] == "INR"


def test_retention_policy_legal_hold_and_authorized_deletion(invoice_api) -> None:
    from pathlib import Path

    client, factory, settings = invoice_api
    storage_dir = Path(settings.invoice_local_storage_dir)
    owner_uid = uuid.uuid4()
    other_uid = uuid.uuid4()
    merchant(client, owner_uid, "71")
    merchant(client, other_uid, "72")
    invoice_consent(client, owner_uid)
    invoice_consent(client, other_uid)

    policy_res = client.get("/api/v1/invoices/retention-policy", headers=headers(owner_uid))
    assert policy_res.status_code == 200
    policy = policy_res.json()
    assert policy["private_storage_enforced"] is True
    assert policy["public_urls_allowed"] is False
    assert policy["used_for_model_training"] is False
    assert policy["external_ai_consent_required"] is True
    assert all(rule["retention_days"] < 6 * 365 for rule in policy["rules"])

    raw_pdf = pdf_bytes()
    up = upload(client, owner_uid, "privacy-test.pdf", raw_pdf)
    assert up.status_code == 201
    invoice_id = up.json()["invoice"]["invoice_id"]
    assert up.json()["invoice"]["retention_category"] == "unconfirmed_invoice"
    assert up.json()["invoice"]["retention_review_at"] is not None

    # Cross-merchant isolation on download, legal hold, and deletion
    assert (
        client.get(f"/api/v1/invoices/{invoice_id}/file", headers=headers(other_uid)).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/invoices/{invoice_id}/legal-hold",
            headers=headers(other_uid),
            json={"legal_hold": True, "reason": "Unauthorized"},
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/invoices/{invoice_id}", headers=headers(other_uid)).status_code
        == 404
    )

    # Process invoice so extractions and items exist
    assert (
        client.post(
            f"/api/v1/invoices/{invoice_id}/process",
            headers={**headers(owner_uid), "Idempotency-Key": "proc-privacy"},
        ).status_code
        == 200
    )

    # Legal hold blocks deletion
    hold_res = client.post(
        f"/api/v1/invoices/{invoice_id}/legal-hold",
        headers=headers(owner_uid),
        json={"legal_hold": True, "reason": "Tax dispute review"},
    )
    assert hold_res.status_code == 200
    assert hold_res.json()["legal_hold"] is True
    assert hold_res.json()["retention_category"] == "legal_obligation"

    blocked_del = client.delete(f"/api/v1/invoices/{invoice_id}", headers=headers(owner_uid))
    assert blocked_del.status_code == 409

    # Release legal hold and delete
    release_res = client.post(
        f"/api/v1/invoices/{invoice_id}/legal-hold",
        headers=headers(owner_uid),
        json={"legal_hold": False},
    )
    assert release_res.status_code == 200
    assert release_res.json()["legal_hold"] is False

    stored_files = list(storage_dir.rglob("*.pdf"))
    assert len(stored_files) == 1

    del_res = client.delete(f"/api/v1/invoices/{invoice_id}", headers=headers(owner_uid))
    assert del_res.status_code == 200
    del_body = del_res.json()
    assert del_body["status"] == "DELETED"
    assert del_body["storage_deleted"] is True
    assert del_body["extractions_deleted"] >= 1
    assert del_body["audit_logs_preserved"] is True

    # Storage file is deleted and invoice is excluded from list & file download
    assert list(storage_dir.rglob("*.pdf")) == []
    listed = client.get("/api/v1/invoices", headers=headers(owner_uid)).json()
    assert all(row["invoice_id"] != invoice_id for row in listed)
    assert (
        client.get(f"/api/v1/invoices/{invoice_id}/file", headers=headers(owner_uid)).status_code
        == 503
    )

    # Immutable audit log preserves deletion event without retaining invoice contents
    db = factory()
    try:
        from app.models import AuditLog

        logs = db.scalars(
            select(AuditLog).where(
                AuditLog.entity_id == uuid.UUID(invoice_id),
                AuditLog.action == "invoice.deleted",
            )
        ).all()
        assert len(logs) == 1
        assert logs[0].details["storage_deleted"] is True
        assert "privacy-test.pdf" not in str(logs[0].details)
    finally:
        db.close()

    # Re-uploading same file after deletion succeeds as a fresh invoice
    reup = upload(client, owner_uid, "privacy-test.pdf", raw_pdf)
    assert reup.status_code == 201
    assert reup.json()["duplicate"] is False
    assert reup.json()["invoice"]["invoice_id"] != invoice_id
