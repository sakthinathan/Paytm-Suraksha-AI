"""Mocked tests for Gemini fallback invoice extraction, orchestration, consent, and audit."""

from __future__ import annotations

import json
import sys
import types
import uuid
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.main import app
from app.models import InvoiceExtraction, InvoiceExtractionAttempt
from app.schemas.invoices import InvoiceDocumentData
from app.services.invoices import extraction_service
from app.services.invoices.providers.base import ExtractionResult, ProviderError
from app.services.invoices.providers.gemini_provider import (
    GeminiInvoiceExtractionProvider,
    _gemini_response_schema,
)
from app.services.invoices.providers.orchestrator import (
    ALL_PROVIDERS_FAILED_MESSAGE,
    InvoiceExtractionOrchestrator,
)
from tests.test_api import ISSUER, SECRET, auth_headers

FAKE_OPENAI_KEY = "sk-test-openai-key-1234567890"
FAKE_GEMINI_KEY = "AIzaTestGeminiKey123456789012345"


def _sample_invoice_payload() -> dict[str, Any]:
    return {
        "header": {
            "supplier_name": "Bharat Wholesale Traders",
            "supplier_gstin": "29ABCDE1234F1Z5",
            "invoice_number": "INV-GEM-001",
            "invoice_date": "2026-12-01",
            "merchant_name": "Sri Lakshmi Mart",
            "merchant_gstin": "29XYZAB5678G1Z2",
            "currency": "INR",
            "subtotal": "1000.00",
            "taxable_amount": "1000.00",
            "cgst": "90.00",
            "sgst": "90.00",
            "igst": "0.00",
            "other_charges": "0.00",
            "total_amount": "1180.00",
            "purchase_category": "inventory_restock",
        },
        "items": [
            {
                "description": "Cooking Oil 1L Carton",
                "product_code_or_hsn": "1512",
                "quantity": "10",
                "unit": "box",
                "unit_price": "100.00",
                "taxable_amount": "1000.00",
                "gst_rate": "18",
                "gst_amount": "180.00",
                "line_total": "1180.00",
                "product_category": "grocery",
                "confidence": "0.94",
            }
        ],
    }


def _sample_invoice_data() -> InvoiceDocumentData:
    return InvoiceDocumentData.model_validate(_sample_invoice_payload())


def _pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "app_env": "test",
        "ai_mode": "real",
        "invoice_extraction_provider": "openai",
        "invoice_extraction_primary_provider": "openai",
        "invoice_extraction_fallback_provider": "gemini",
        "invoice_extraction_fallback_enabled": True,
        "invoice_extraction_model": "gpt-4o-mini",
        "openai_api_key": FAKE_OPENAI_KEY,
        "gemini_api_key": FAKE_GEMINI_KEY,
        "gemini_invoice_extraction_model": "gemini-3.8-flash",
        "invoice_extraction_retries": 0,
        "invoice_extraction_timeout_seconds": 10.0,
    }
    base.update(overrides)
    return Settings(**base)


class _StubProvider:
    def __init__(
        self,
        provider_name: str,
        model: str,
        *,
        result: ExtractionResult | None = None,
        error: ProviderError | None = None,
    ) -> None:
        self.provider_name = provider_name
        self.model = model
        self._result = result
        self._error = error
        self.calls = 0

    def extract(self, content: bytes, content_type: str) -> ExtractionResult:
        del content, content_type
        self.calls += 1
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


def _openai_ok() -> ExtractionResult:
    return ExtractionResult(
        data=_sample_invoice_data(),
        provider="OPENAI_RESPONSES",
        model="gpt-4o-mini",
        response_id="resp_openai_ok",
    )


def _gemini_ok() -> ExtractionResult:
    return ExtractionResult(
        data=_sample_invoice_data(),
        provider="GEMINI",
        model="gemini-3.8-flash",
        response_id="resp_gemini_ok",
    )


# ---------------------------------------------------------------------------
# Unit tests: GeminiInvoiceExtractionProvider & schema conversion
# ---------------------------------------------------------------------------


def test_gemini_response_schema_has_no_defs_or_refs() -> None:
    schema = _gemini_response_schema()
    rendered = json.dumps(schema)
    assert schema["type"] == "OBJECT"
    assert "$defs" not in rendered
    assert "$ref" not in rendered
    assert "properties" in schema
    assert "header" in schema["properties"]
    assert "items" in schema["properties"]
    assert schema["properties"]["header"]["properties"]["supplier_name"]["nullable"] is True


def _install_fake_genai(monkeypatch: pytest.MonkeyPatch, fake_client: Any) -> None:
    fake_genai_mod = types.ModuleType("google.genai")
    fake_types_mod = types.ModuleType("google.genai.types")

    class _FakePart:
        @staticmethod
        def from_bytes(*, data: bytes, mime_type: str) -> dict[str, Any]:
            return {"data_len": len(data), "mime_type": mime_type}

    class _FakeConfig:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    class _FakeHttpOptions:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

    fake_types_mod.Part = _FakePart  # type: ignore[attr-defined]
    fake_types_mod.GenerateContentConfig = _FakeConfig  # type: ignore[attr-defined]
    fake_types_mod.HttpOptions = _FakeHttpOptions  # type: ignore[attr-defined]

    class _FakeGenAI:
        @staticmethod
        def Client(**kwargs: Any) -> Any:
            del kwargs
            return fake_client

    fake_genai_mod.Client = _FakeGenAI.Client  # type: ignore[attr-defined]
    fake_genai_mod.types = fake_types_mod  # type: ignore[attr-defined]

    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai_mod  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai_mod)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types_mod)


def test_gemini_provider_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    class _TimeoutModels:
        def generate_content(self, **kwargs: Any) -> Any:
            del kwargs
            raise TimeoutError("request timed out")

    _install_fake_genai(monkeypatch, types.SimpleNamespace(models=_TimeoutModels()))
    provider = GeminiInvoiceExtractionProvider(_settings())
    with pytest.raises(ProviderError) as exc:
        provider.extract(_pdf_bytes(), "application/pdf")
    assert exc.value.code == "provider_timeout"


def test_gemini_provider_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class _HttpError(Exception):
        code = 503

    class _ErrorModels:
        def generate_content(self, **kwargs: Any) -> Any:
            del kwargs
            raise _HttpError("service unavailable")

    _install_fake_genai(monkeypatch, types.SimpleNamespace(models=_ErrorModels()))
    provider = GeminiInvoiceExtractionProvider(_settings())
    with pytest.raises(ProviderError) as exc:
        provider.extract(_pdf_bytes(), "application/pdf")
    assert exc.value.code == "provider_http_error"


def test_gemini_provider_safety_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    response = types.SimpleNamespace(
        response_id="gem_ref_1",
        text="",
        candidates=[types.SimpleNamespace(finish_reason="SAFETY", content=None)],
        prompt_feedback=None,
    )

    class _Models:
        def generate_content(self, **kwargs: Any) -> Any:
            del kwargs
            return response

    _install_fake_genai(monkeypatch, types.SimpleNamespace(models=_Models()))
    provider = GeminiInvoiceExtractionProvider(_settings())
    with pytest.raises(ProviderError) as exc:
        provider.extract(_pdf_bytes(), "application/pdf")
    assert exc.value.code == "provider_refusal"
    assert exc.value.response_id == "gem_ref_1"


def test_gemini_provider_valid_extraction(monkeypatch: pytest.MonkeyPatch) -> None:
    response = types.SimpleNamespace(
        response_id="gem_ok_1",
        text=json.dumps(_sample_invoice_payload()),
        candidates=[types.SimpleNamespace(finish_reason="STOP", content=None)],
        prompt_feedback=None,
    )

    class _Models:
        def generate_content(self, **kwargs: Any) -> Any:
            del kwargs
            return response

    _install_fake_genai(monkeypatch, types.SimpleNamespace(models=_Models()))
    provider = GeminiInvoiceExtractionProvider(_settings())
    result = provider.extract(_pdf_bytes(), "application/pdf")
    assert result.provider == "GEMINI"
    assert result.model == "gemini-3.8-flash"
    assert result.response_id == "gem_ok_1"
    assert result.data.header.total_amount == Decimal("1180.00")


# ---------------------------------------------------------------------------
# Unit tests: InvoiceExtractionOrchestrator
# ---------------------------------------------------------------------------


def test_default_gemini_model_is_3_8_flash() -> None:
    assert Settings(app_env="test").gemini_invoice_extraction_model == "gemini-3.8-flash"


def test_gemini_provider_404_not_retried_and_classified_as_model_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"count": 0}

    class _NotFoundError(Exception):
        code = 404

    class _Models:
        def generate_content(self, **kwargs: Any) -> Any:
            del kwargs
            calls["count"] += 1
            raise _NotFoundError("models/gemini-2.5-flash is no longer available to new users")

    _install_fake_genai(monkeypatch, types.SimpleNamespace(models=_Models()))
    provider = GeminiInvoiceExtractionProvider(_settings(invoice_extraction_retries=1))
    with pytest.raises(ProviderError) as exc:
        provider.extract(_pdf_bytes(), "application/pdf")
    assert exc.value.code == "provider_model_not_found"
    assert calls["count"] == 1  # Never retry a retired/missing model


def test_orchestrator_preserves_gemini_model_not_found_code() -> None:
    primary = _StubProvider(
        "OPENAI_RESPONSES",
        "gpt-4o-mini",
        error=ProviderError("schema validation error", code="schema_validation_error"),
    )
    fallback = _StubProvider(
        "GEMINI",
        "gemini-3.8-flash",
        error=ProviderError("retired model", code="provider_model_not_found"),
    )
    orch = InvoiceExtractionOrchestrator(primary, fallback, fallback_enabled=True)
    with pytest.raises(ProviderError) as exc:
        orch.extract(_pdf_bytes(), "application/pdf")
    assert exc.value.code == "provider_model_not_found"
    assert "configuration error" in str(exc.value).lower()
    assert len(exc.value.attempts) == 2


def test_gstin_normalization_and_reviewable_validation() -> None:
    from app.services.invoices.validation import validate_invoice

    # Surrounding whitespace is normalized cleanly without altering characters
    valid_payload = _sample_invoice_payload()
    valid_payload["header"]["supplier_gstin"] = "  29ABCDE1234F1Z5  "
    valid_payload["header"]["merchant_gstin"] = "  29XYZAB5678G1Z2  "
    valid_doc = InvoiceDocumentData.model_validate(valid_payload)
    assert valid_doc.header.supplier_gstin == "29ABCDE1234F1Z5"
    assert valid_doc.header.merchant_gstin == "29XYZAB5678G1Z2"
    assert validate_invoice(valid_doc).status != "INVALID"

    # Over-length GSTINs are preserved (never truncated) and flagged INVALID for merchant review
    bad_payload = _sample_invoice_payload()
    bad_payload["header"]["supplier_gstin"] = "29ABCDE1234F1Z5 (DEMO)"
    bad_payload["header"]["merchant_gstin"] = "29XYZAB5678G1Z2-TEST"
    bad_doc = InvoiceDocumentData.model_validate(bad_payload)
    assert bad_doc.header.supplier_gstin == "29ABCDE1234F1Z5 (DEMO)"
    assert bad_doc.header.merchant_gstin == "29XYZAB5678G1Z2-TEST"
    validation = validate_invoice(bad_doc)
    assert validation.status == "INVALID"
    assert "SUPPLIER_GSTIN_LENGTH_INVALID" in validation.errors
    assert "SUPPLIER_GSTIN_FORMAT_INVALID" in validation.errors
    assert "MERCHANT_GSTIN_LENGTH_INVALID" in validation.errors
    assert "MERCHANT_GSTIN_FORMAT_INVALID" in validation.errors


def test_orchestrator_openai_success_does_not_call_gemini() -> None:
    primary = _StubProvider("OPENAI_RESPONSES", "gpt-4o-mini", result=_openai_ok())
    fallback = _StubProvider("GEMINI", "gemini-3.8-flash", result=_gemini_ok())
    orch = InvoiceExtractionOrchestrator(primary, fallback, fallback_enabled=True)
    result = orch.extract(_pdf_bytes(), "application/pdf")
    assert result.provider == "OPENAI_RESPONSES"
    assert result.fallback_used is False
    assert primary.calls == 1
    assert fallback.calls == 0
    assert len(result.attempts) == 1
    assert result.attempts[0].status == "SUCCESS"


@pytest.mark.parametrize(
    "error_code",
    [
        "provider_timeout",
        "provider_http_error",
        "empty_output",
        "invalid_json",
        "schema_validation_error",
    ],
)
def test_orchestrator_eligible_openai_failures_fallback_to_gemini(error_code: str) -> None:
    primary = _StubProvider(
        "OPENAI_RESPONSES",
        "gpt-4o-mini",
        error=ProviderError(f"openai failed: {error_code}", code=error_code),
    )
    fallback = _StubProvider("GEMINI", "gemini-3.8-flash", result=_gemini_ok())
    orch = InvoiceExtractionOrchestrator(
        primary,
        fallback,
        fallback_enabled=True,
        allow_fallback_for_consent=True,
        consent_text_version="v2-multi-ai",
    )
    result = orch.extract(_pdf_bytes(), "application/pdf")
    assert primary.calls == 1
    assert fallback.calls == 1
    assert result.provider == "GEMINI"
    assert result.primary_provider == "OPENAI_RESPONSES"
    assert result.fallback_used is True
    assert len(result.attempts) == 2
    assert result.attempts[0].status == "FAILED"
    assert result.attempts[0].error_category == error_code
    assert result.attempts[1].status == "SUCCESS"
    assert result.attempts[1].is_fallback is True
    assert result.attempts[1].validation_status == "PASSED"


def test_orchestrator_refusal_does_not_silently_fallback() -> None:
    primary = _StubProvider(
        "OPENAI_RESPONSES",
        "gpt-4o-mini",
        error=ProviderError("refused", code="provider_refusal"),
    )
    fallback = _StubProvider("GEMINI", "gemini-3.8-flash", result=_gemini_ok())
    orch = InvoiceExtractionOrchestrator(primary, fallback, fallback_enabled=True)
    with pytest.raises(ProviderError) as exc:
        orch.extract(_pdf_bytes(), "application/pdf")
    assert exc.value.code == "provider_refusal"
    assert fallback.calls == 0


def test_orchestrator_both_providers_fail_records_both_attempts() -> None:
    primary = _StubProvider(
        "OPENAI_RESPONSES",
        "gpt-4o-mini",
        error=ProviderError("timeout", code="provider_timeout"),
    )
    fallback = _StubProvider(
        "GEMINI",
        "gemini-2.5-flash",
        error=ProviderError("http 500", code="provider_http_error"),
    )
    orch = InvoiceExtractionOrchestrator(primary, fallback, fallback_enabled=True)
    with pytest.raises(ProviderError) as exc:
        orch.extract(_pdf_bytes(), "application/pdf")
    assert exc.value.code == "all_providers_failed"
    assert str(exc.value) == ALL_PROVIDERS_FAILED_MESSAGE
    assert primary.calls == 1
    assert fallback.calls == 1
    assert len(exc.value.attempts) == 2


# ---------------------------------------------------------------------------
# Integration tests: API endpoints, consent, isolation, review, idempotency
# ---------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from sqlalchemy import create_engine

    from app.core.database import Base

    db_file = tmp_path / "gemini_fallback.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    storage_dir = tmp_path / "private-invoices"
    storage_dir.mkdir(parents=True, exist_ok=True)
    cfg = _settings(
        app_env="test",
        dev_auth_enabled=False,
        supabase_url=ISSUER.removesuffix("/auth/v1"),
        supabase_jwt_secret=SECRET,
        invoice_storage_provider="local",
        invoice_local_storage_dir=str(storage_dir),
    )

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    monkeypatch.setattr(get_settings, "__wrapped__", lambda: cfg, raising=False)
    monkeypatch.setattr("app.api.invoices.get_settings", lambda: cfg)
    monkeypatch.setattr("app.services.invoices.service.get_settings", lambda: cfg)
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    get_settings.cache_clear()

    with TestClient(app) as tc:
        yield tc, TestingSession, cfg

    app.dependency_overrides.clear()
    get_settings.cache_clear()
    engine.dispose()


def _auth(user_id: uuid.UUID) -> dict[str, str]:
    return auth_headers(user_id)


def _setup_merchant(
    tc: TestClient, user_id: uuid.UUID, consent_version: str | None = "v2-multi-ai"
) -> str | None:
    headers = _auth(user_id)
    phone = f"9{str(user_id.int)[:9]}"
    r = tc.post(
        "/api/v1/auth/profile",
        headers=headers,
        json={
            "owner_name": "Merchant Owner",
            "business_name": f"Shop {str(user_id)[:6]}",
            "business_type": "kirana",
            "phone": phone,
            "preferred_language": "en",
            "city": "Bengaluru",
            "state": "Karnataka",
        },
    )
    assert r.status_code in (200, 201), r.text
    if consent_version is None:
        return None
    cr = tc.post(
        "/api/v1/consents",
        headers=headers,
        json={"consent_type": "invoice_processing", "consent_text_version": consent_version},
    )
    assert cr.status_code == 201, cr.text
    return cr.json()["id"]


def test_api_fallback_extraction_review_confirm_and_idempotency(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    tc, TestingSession, _ = client
    uid = uuid.uuid4()
    headers = _auth(uid)
    _setup_merchant(tc, uid, consent_version="v2-multi-ai")

    primary = _StubProvider(
        "OPENAI_RESPONSES",
        "gpt-4o-mini",
        error=ProviderError("empty output", code="empty_output"),
    )
    fallback = _StubProvider("GEMINI", "gemini-3.8-flash", result=_gemini_ok())

    def _fake_get_provider(
        settings=None, *, allow_fallback_for_consent=True, consent_text_version=None
    ):
        del settings
        return InvoiceExtractionOrchestrator(
            primary,
            fallback,
            fallback_enabled=True,
            allow_fallback_for_consent=allow_fallback_for_consent,
            consent_text_version=consent_text_version,
        )

    monkeypatch.setattr(extraction_service, "get_extraction_provider", _fake_get_provider)

    up = tc.post(
        "/api/v1/invoices/upload",
        headers=headers,
        files={"file": ("demo_invoice_01_simple.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert up.status_code == 201, up.text
    invoice_id = up.json()["invoice"]["invoice_id"]

    proc = tc.post(
        f"/api/v1/invoices/{invoice_id}/process",
        headers={**headers, "Idempotency-Key": "gem-fallback-key-1"},
    )
    assert proc.status_code == 200, proc.text
    body = proc.json()
    assert body["status"] == "REVIEW_REQUIRED"  # Never auto-confirmed
    assert body["extraction"]["provider"] == "GEMINI"
    assert body["extraction"]["primary_provider"] == "OPENAI_RESPONSES"
    assert body["extraction"]["fallback_used"] is True
    assert len(body["extraction_attempts"]) == 2
    assert body["extraction_attempts"][0]["provider"] == "GEMINI"
    assert body["extraction_attempts"][0]["is_fallback"] is True

    # Retry with same Idempotency-Key does not create duplicate extraction versions
    dup = tc.post(
        f"/api/v1/invoices/{invoice_id}/process",
        headers={**headers, "Idempotency-Key": "gem-fallback-key-1"},
    )
    assert dup.status_code == 200, dup.text
    assert len(dup.json()["extraction_history"]) == 1
    assert primary.calls == 1
    assert fallback.calls == 1

    # Confirm requires review first
    before_review = tc.post(f"/api/v1/invoices/{invoice_id}/confirm", headers=headers)
    assert before_review.status_code == 409

    # Merchant reviews & saves
    reviewed_payload = body["extraction"]["raw_structured_output"]
    rev = tc.patch(f"/api/v1/invoices/{invoice_id}/review", headers=headers, json=reviewed_payload)
    assert rev.status_code == 200, rev.text

    # Now merchant can confirm
    conf = tc.post(f"/api/v1/invoices/{invoice_id}/confirm", headers=headers)
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "CONFIRMED"

    with TestingSession() as db:
        ext_count = len(db.scalars(select(InvoiceExtraction)).all())
        att_count = len(db.scalars(select(InvoiceExtractionAttempt)).all())
        assert ext_count == 1
        assert att_count == 2


def test_api_v1_consent_blocks_gemini_fallback(client, monkeypatch: pytest.MonkeyPatch) -> None:
    tc, _, _ = client
    uid = uuid.uuid4()
    headers = _auth(uid)
    _setup_merchant(tc, uid, consent_version="v1")

    primary = _StubProvider(
        "OPENAI_RESPONSES",
        "gpt-4o-mini",
        error=ProviderError("timeout", code="provider_timeout"),
    )
    fallback = _StubProvider("GEMINI", "gemini-3.8-flash", result=_gemini_ok())

    def _fake_get_provider(
        settings=None, *, allow_fallback_for_consent=True, consent_text_version=None
    ):
        del settings
        return InvoiceExtractionOrchestrator(
            primary,
            fallback,
            fallback_enabled=True,
            allow_fallback_for_consent=allow_fallback_for_consent,
            consent_text_version=consent_text_version,
        )

    monkeypatch.setattr(extraction_service, "get_extraction_provider", _fake_get_provider)

    up = tc.post(
        "/api/v1/invoices/upload",
        headers=headers,
        files={"file": ("demo.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert up.status_code == 201
    invoice_id = up.json()["invoice"]["invoice_id"]

    proc = tc.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers)
    assert proc.status_code == 502
    assert proc.json()["detail"]["code"] == "MULTI_PROVIDER_CONSENT_REQUIRED"
    assert primary.calls == 1
    assert fallback.calls == 0


def test_consent_upgrade_v1_to_v2_preserves_history_and_enables_gemini(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.models import AuditLog

    tc, TestingSession, _ = client
    uid = uuid.uuid4()
    headers = _auth(uid)
    _setup_merchant(tc, uid, consent_version="v1")

    me_v1 = tc.get("/api/v1/consents/me", headers=headers)
    assert me_v1.status_code == 200
    inv_v1 = next(item for item in me_v1.json() if item["consent_type"] == "invoice_processing")
    assert inv_v1["current_version"] == "v1"
    assert inv_v1["upgrade_required"] is True
    assert inv_v1["multi_provider_authorized"] is False
    assert inv_v1["provider_scope"] == ["OpenAI"]

    # Explicit upgrade from v1 to v2-multi-ai
    upgraded = tc.post(
        "/api/v1/consents",
        headers=headers,
        json={"consent_type": "invoice_processing", "consent_text_version": "v2-multi-ai"},
    )
    assert upgraded.status_code == 201, upgraded.text
    v2_id = upgraded.json()["id"]
    assert upgraded.json()["consent_text_version"] == "v2-multi-ai"

    # Duplicate grant of same active version returns 409
    dup = tc.post(
        "/api/v1/consents",
        headers=headers,
        json={"consent_type": "invoice_processing", "consent_text_version": "v2-multi-ai"},
    )
    assert dup.status_code == 409

    me_v2 = tc.get("/api/v1/consents/me", headers=headers)
    inv_v2 = next(item for item in me_v2.json() if item["consent_type"] == "invoice_processing")
    assert inv_v2["current_version"] == "v2-multi-ai"
    assert inv_v2["upgrade_required"] is False
    assert inv_v2["multi_provider_authorized"] is True
    assert inv_v2["provider_scope"] == ["OpenAI", "Google Gemini"]

    # History preserves BOTH the original v1 record and the new v2-multi-ai record
    hist = tc.get("/api/v1/consents/history", headers=headers).json()
    versions = [(r["consent_text_version"], r["status"]) for r in hist]
    assert ("v2-multi-ai", "granted") in versions
    assert ("v1", "revoked") in versions

    # Audit log records superseded + granted events
    with TestingSession() as db:
        actions = [row.action for row in db.scalars(select(AuditLog)).all()]
        assert "consent.superseded" in actions
        assert actions.count("consent.granted") == 2

    # Gemini fallback is now allowed
    primary = _StubProvider(
        "OPENAI_RESPONSES",
        "gpt-4o-mini",
        error=ProviderError("timeout", code="provider_timeout"),
    )
    fallback = _StubProvider("GEMINI", "gemini-3.8-flash", result=_gemini_ok())

    def _fake_get_provider(
        settings=None, *, allow_fallback_for_consent=True, consent_text_version=None
    ):
        del settings
        return InvoiceExtractionOrchestrator(
            primary,
            fallback,
            fallback_enabled=True,
            allow_fallback_for_consent=allow_fallback_for_consent,
            consent_text_version=consent_text_version,
        )

    monkeypatch.setattr(extraction_service, "get_extraction_provider", _fake_get_provider)
    up = tc.post(
        "/api/v1/invoices/upload",
        headers=headers,
        files={"file": ("upgrade-demo.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert up.status_code == 201
    invoice_id = up.json()["invoice"]["invoice_id"]
    proc = tc.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers)
    assert proc.status_code == 200
    assert proc.json()["extraction"]["provider"] == "GEMINI"
    assert fallback.calls == 1

    # Revoking v2-multi-ai blocks further processing
    rev = tc.post(f"/api/v1/consents/{v2_id}/revoke", headers=headers)
    assert rev.status_code == 200
    blocked = tc.post(f"/api/v1/invoices/{invoice_id}/process", headers=headers)
    assert blocked.status_code == 403
    assert fallback.calls == 1


@pytest.mark.parametrize(
    ("status_code", "message", "expected_code"),
    [
        (401, "API_KEY_INVALID for key=AIzaSyDummySecret12345", "provider_auth_error"),
        (429, "RESOURCE_EXHAUSTED quota exceeded", "provider_quota_exceeded"),
        (400, "INVALID_ARGUMENT malformed schema", "provider_malformed_request"),
    ],
)
def test_gemini_permanent_errors_are_classified_and_not_retried(
    monkeypatch: pytest.MonkeyPatch,
    status_code: int,
    message: str,
    expected_code: str,
) -> None:
    calls = {"count": 0}

    class FakeError(Exception):
        def __init__(self, code: int, msg: str) -> None:
            super().__init__(msg)
            self.code = code

    class _Models:
        def generate_content(self, **kwargs: Any) -> Any:
            del kwargs
            calls["count"] += 1
            raise FakeError(status_code, message)

    _install_fake_genai(monkeypatch, types.SimpleNamespace(models=_Models()))
    provider = GeminiInvoiceExtractionProvider(_settings(invoice_extraction_retries=1))
    with pytest.raises(ProviderError) as exc_info:
        provider.extract(b"%PDF-1.4", "application/pdf")
    assert exc_info.value.code == expected_code
    assert calls["count"] == 1
    assert "AIza" not in str(exc_info.value)


def test_api_invalid_pdf_missing_consent_revoked_consent_and_isolation(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    tc, _, _ = client
    calls = {"count": 0}

    def _forbidden_provider(*args: Any, **kwargs: Any):
        calls["count"] += 1
        raise AssertionError("No AI provider should be invoked")

    monkeypatch.setattr(extraction_service, "get_extraction_provider", _forbidden_provider)

    # 1. Missing consent
    no_consent_uid = uuid.uuid4()
    _setup_merchant(tc, no_consent_uid, consent_version=None)
    no_c = tc.post(
        "/api/v1/invoices/upload",
        headers=_auth(no_consent_uid),
        files={"file": ("x.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert no_c.status_code == 403

    # 2. Invalid PDF
    valid_uid = uuid.uuid4()
    consent_id = _setup_merchant(tc, valid_uid, consent_version="v2-multi-ai")
    bad = tc.post(
        "/api/v1/invoices/upload",
        headers=_auth(valid_uid),
        files={"file": ("broken.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert bad.status_code == 415

    # Upload valid PDF, then revoke consent before processing
    ok = tc.post(
        "/api/v1/invoices/upload",
        headers=_auth(valid_uid),
        files={"file": ("ok.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert ok.status_code == 201
    invoice_id = ok.json()["invoice"]["invoice_id"]

    # 3. Cross-merchant ownership enforcement
    other_uid = uuid.uuid4()
    _setup_merchant(tc, other_uid, consent_version="v2-multi-ai")
    iso = tc.post(f"/api/v1/invoices/{invoice_id}/process", headers=_auth(other_uid))
    assert iso.status_code == 404

    # 4. Consent revocation blocks processing
    rev = tc.post(f"/api/v1/consents/{consent_id}/revoke", headers=_auth(valid_uid))
    assert rev.status_code == 200
    blocked = tc.post(f"/api/v1/invoices/{invoice_id}/process", headers=_auth(valid_uid))
    assert blocked.status_code == 403

    assert calls["count"] == 0
