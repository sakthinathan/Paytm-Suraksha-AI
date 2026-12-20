import json

import httpx
import pytest

from app.core.config import Settings
from app.services.invoices.providers.base import ProviderError
from app.services.invoices.providers.multimodal_provider import OpenAIMultimodalProvider

VALID_DOC = {
    "header": {
        "supplier_name": "Demo Wholesale",
        "supplier_gstin": None,
        "invoice_number": "INV-100",
        "invoice_date": "2026-12-19",
        "merchant_name": "Demo Store",
        "merchant_gstin": None,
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
    "items": [],
}

SECRET_KEY = "sk-test-never-log-this-key-1234567890"


def _make_provider() -> OpenAIMultimodalProvider:
    settings = Settings(
        app_env="test",
        ai_mode="real",
        invoice_extraction_provider="openai",
        invoice_extraction_model="gpt-4o-mini",
        openai_api_key=SECRET_KEY,
        invoice_extraction_retries=0,
    )
    return OpenAIMultimodalProvider(settings)


def _mock_response(monkeypatch, response_obj=None, *, exc=None):
    warnings: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        "app.services.invoices.providers.multimodal_provider.logger.warning",
        lambda msg, **kwargs: warnings.append((msg, kwargs)),
    )

    class FakeClient:
        def __init__(self, timeout):
            del timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers, json):
            del url, headers, json
            if exc is not None:
                raise exc
            return response_obj

    monkeypatch.setattr(httpx, "Client", FakeClient)
    return warnings


def test_valid_top_level_output_text(monkeypatch) -> None:
    _mock_response(
        monkeypatch,
        httpx.Response(
            200,
            json={"id": "resp_1", "status": "completed", "output_text": json.dumps(VALID_DOC)},
        ),
    )
    res = _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert res.data.header.invoice_number == "INV-100"
    assert res.provider == "OPENAI_RESPONSES"


def test_valid_structured_output_json_block(monkeypatch) -> None:
    _mock_response(
        monkeypatch,
        httpx.Response(
            200,
            json={
                "id": "resp_2",
                "status": "completed",
                "output": [
                    {"type": "reasoning", "content": []},
                    {"type": "message", "content": [{"type": "output_json", "json": VALID_DOC}]},
                ],
            },
        ),
    )
    res = _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert res.data.header.supplier_name == "Demo Wholesale"


def test_multiple_output_text_blocks_chunked_and_mixed(monkeypatch) -> None:
    raw = json.dumps(VALID_DOC)
    midpoint = len(raw) // 2
    _mock_response(
        monkeypatch,
        httpx.Response(
            200,
            json={
                "id": "resp_3",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "output_text", "text": raw[:midpoint]},
                            {"type": "output_text", "text": raw[midpoint:]},
                        ],
                    }
                ],
            },
        ),
    )
    res = _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert res.data.header.currency == "INR"

    _mock_response(
        monkeypatch,
        httpx.Response(
            200,
            json={
                "id": "resp_4",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "output_text", "text": "Here is the extracted invoice:"},
                            {"type": "output_text", "text": raw},
                        ],
                    }
                ],
            },
        ),
    )
    res2 = _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert res2.data.header.invoice_number == "INV-100"


def test_refusal_response_logs_and_raises_code(monkeypatch) -> None:
    warnings = _mock_response(
        monkeypatch,
        httpx.Response(
            200,
            json={
                "id": "resp_refusal",
                "status": "completed",
                "output": [
                    {"type": "message", "content": [{"type": "refusal", "refusal": "cannot read"}]}
                ],
            },
        ),
    )
    with pytest.raises(ProviderError) as exc:
        _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert exc.value.code == "provider_refusal"
    assert warnings[0][1]["extra"]["refusal"] is True
    assert SECRET_KEY not in json.dumps(warnings)


def test_incomplete_response_logs_reason_and_raises_code(monkeypatch) -> None:
    warnings = _mock_response(
        monkeypatch,
        httpx.Response(
            200,
            json={
                "id": "resp_inc",
                "status": "incomplete",
                "incomplete_details": {"reason": "max_output_tokens"},
                "output": [],
            },
        ),
    )
    with pytest.raises(ProviderError) as exc:
        _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert exc.value.code == "provider_incomplete"
    assert warnings[0][1]["extra"]["incomplete_reason"] == "max_output_tokens"


def test_empty_response_raises_empty_output(monkeypatch) -> None:
    warnings = _mock_response(
        monkeypatch,
        httpx.Response(200, json={"id": "resp_empty", "status": "completed", "output": []}),
    )
    with pytest.raises(ProviderError) as exc:
        _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert exc.value.code == "empty_output"
    assert warnings[0][1]["extra"]["failure_category"] == "empty_output"


def test_invalid_json_output_raises_invalid_json(monkeypatch) -> None:
    warnings = _mock_response(
        monkeypatch,
        httpx.Response(
            200,
            json={"id": "resp_bad_json", "status": "completed", "output_text": "{not valid json"},
        ),
    )
    with pytest.raises(ProviderError) as exc:
        _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert exc.value.code == "invalid_json"
    assert warnings[0][1]["extra"]["failure_category"] == "invalid_json"


def test_invalid_invoice_schema_logs_field_paths_only(monkeypatch) -> None:
    bad_doc = json.loads(json.dumps(VALID_DOC))
    bad_doc["header"]["invoice_date"] = "INVALID_SECRET_VALUE"
    warnings = _mock_response(
        monkeypatch,
        httpx.Response(
            200,
            json={
                "id": "resp_bad_schema",
                "status": "completed",
                "output_text": json.dumps(bad_doc),
            },
        ),
    )
    with pytest.raises(ProviderError) as exc:
        _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert exc.value.code == "schema_validation_error"
    extra = warnings[0][1]["extra"]
    assert any(item.startswith("header.invoice_date:") for item in extra["validation_error_fields"])
    assert extra["exception_class"] == "ValidationError"
    assert "INVALID_SECRET_VALUE" not in json.dumps(warnings)


def test_http_error_does_not_leak_secret(monkeypatch) -> None:
    warnings = _mock_response(
        monkeypatch,
        httpx.Response(
            404,
            json={"error": {"code": "model_not_found", "type": "invalid_request_error"}},
        ),
    )
    with pytest.raises(ProviderError) as exc:
        _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert exc.value.code == "provider_http_error"
    assert warnings[0][1]["extra"]["error_code"] == "model_not_found"
    assert SECRET_KEY not in json.dumps(warnings)


def test_provider_timeout_raises_timeout_code(monkeypatch) -> None:
    _mock_response(monkeypatch, exc=httpx.TimeoutException("timed out"))
    with pytest.raises(ProviderError) as exc:
        _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert exc.value.code == "provider_timeout"


@pytest.mark.parametrize(
    "body",
    [
        ["not", "a", "dict"],
        {"id": "resp_bad_out", "status": "completed", "output": "not-a-list"},
        {"id": "resp_list_json", "status": "completed", "output_text": "[1, 2, 3]"},
    ],
)
def test_unexpected_response_format_raises_code(monkeypatch, body) -> None:
    _mock_response(monkeypatch, httpx.Response(200, json=body))
    with pytest.raises(ProviderError) as exc:
        _make_provider().extract(b"%PDF-1.4", "application/pdf")
    assert exc.value.code == "unexpected_response_format"


def test_json_log_formatter_emits_safe_diagnostics_and_drops_secrets() -> None:
    import logging

    from app.main import JsonLogFormatter

    record = logging.LogRecord(
        name="app.services.invoices.providers.multimodal_provider",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="openai_extraction_failed",
        args=(),
        exc_info=None,
    )
    record.http_status = 200
    record.response_id = "resp_abc123"
    record.model = "gpt-4o-mini"
    record.response_status = "completed"
    record.output_item_types = ["message"]
    record.failure_category = "schema_validation_error"
    record.validation_error_fields = ["header.currency:string_too_long"]
    record.exception_class = "ValidationError"
    record.error_code = "schema_validation_error"
    # Sensitive fields must never appear in serialized log output
    record.openai_api_key = SECRET_KEY
    record.authorization = f"Bearer {SECRET_KEY}"

    formatted = json.loads(JsonLogFormatter().format(record))
    assert formatted["failure_category"] == "schema_validation_error"
    assert formatted["response_id"] == "resp_abc123"
    assert formatted["model"] == "gpt-4o-mini"
    assert formatted["output_item_types"] == ["message"]
    assert formatted["validation_error_fields"] == ["header.currency:string_too_long"]
    assert formatted["exception_class"] == "ValidationError"
    assert formatted["error_code"] == "schema_validation_error"
    assert SECRET_KEY not in json.dumps(formatted)
    assert "openai_api_key" not in formatted
    assert "authorization" not in formatted
