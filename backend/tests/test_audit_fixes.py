import json

import httpx

from app.core.config import Settings
from app.services.ai import AIService, reset_ai_tracker
from app.services.ai.base import AIUnavailableError, StructuredAIResponse
from app.services.ai.openai_service import OpenAIAIProvider


def test_cors_origins_reject_trailing_slashes_in_staging() -> None:
    try:
        Settings(
            app_env="staging",
            database_url="postgresql+psycopg://u:p@db.example.com:5432/app?sslmode=require",
            cors_origins="https://paytm-suraksha-ai.vercel.app/",
            supabase_url="https://demo.supabase.co",
            supabase_anon_key="anon-key",
            supabase_service_role_key="service-role-key",
            invoice_storage_provider="supabase",
            ai_mode="real",
            invoice_extraction_provider="openai",
            invoice_extraction_model="gpt-4o-mini",
            openai_api_key="sk-test-valid-format-key-1234567890",
            dev_auth_enabled=False,
        )
        raise AssertionError("Expected ValueError for trailing slash in CORS_ORIGINS")
    except ValueError as exc:
        assert "explicit HTTPS origins" in str(exc)


def test_ai_status_is_configured_unverified_until_live_success() -> None:
    reset_ai_tracker()
    settings = Settings(
        app_env="test",
        ai_mode="real",
        invoice_extraction_provider="openai",
        invoice_extraction_model="gpt-4o-mini",
        openai_api_key="sk-test-valid-format-key-1234567890",
    )
    service = AIService(settings=settings)
    before = service.get_status()
    assert before.available is True
    assert before.status_label == "CONFIGURED_UNVERIFIED"
    assert before.last_success_at is None

    # Record a successful structured response using a stub provider
    class StubProvider:
        provider_name = "OPENAI_RESPONSES"
        model_name = "gpt-4o-mini"
        is_simulated = False

        def check_availability(self):
            return True, "configured"

        def extract_invoice(self, content: bytes, content_type: str):
            raise NotImplementedError

        def generate_structured(self, *, system_prompt, user_prompt, schema_name, schema):
            del system_prompt, schema_name, schema
            # Verify prompt embeds valid JSON, not Python dict repr
            json_part = user_prompt.split("JSON:\n", 1)[1].split("\n\nMerchant question:", 1)[0]
            parsed = json.loads(json_part)
            assert parsed["merchant"]["city"] == "Pune"
            return StructuredAIResponse(
                data={
                    "answer": "Grounded answer",
                    "grounded_facts": ["Pune"],
                    "uncertainty_notes": [],
                    "suggested_next_steps": [],
                    "disclaimer": "DEMO / NON-BINDING",
                },
                provider=self.provider_name,
                model=self.model_name,
                is_simulated=False,
            )

    service_with_stub = AIService(settings=settings, provider=StubProvider())
    service_with_stub.merchant_assistant({"merchant": {"city": "Pune"}}, "Where am I?")
    after = service.get_status()
    assert after.status_label == "READY"
    assert after.last_success_at is not None


def test_openai_error_logging_sanitizes_secret(monkeypatch, caplog) -> None:
    secret_key = "sk-test-do-not-log-this-secret-value-99999"
    settings = Settings(
        app_env="test",
        ai_mode="real",
        invoice_extraction_provider="openai",
        invoice_extraction_model="invalid-model",
        openai_api_key=secret_key,
        invoice_extraction_retries=0,
    )
    provider = OpenAIAIProvider(settings)

    class FakeClient:
        def __init__(self, timeout):
            del timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers, json):
            del url, headers, json
            return httpx.Response(
                404,
                json={"error": {"code": "model_not_found", "type": "invalid_request_error"}},
            )

    captured_warnings: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        "app.services.ai.openai_service.logger.warning",
        lambda msg, **kwargs: captured_warnings.append((msg, kwargs)),
    )
    monkeypatch.setattr(httpx, "Client", FakeClient)
    try:
        provider.generate_structured(
            system_prompt="sys",
            user_prompt="user",
            schema_name="test_schema",
            schema={"type": "object", "properties": {}, "additionalProperties": False},
        )
        raise AssertionError("Expected AIUnavailableError")
    except AIUnavailableError as exc:
        assert "HTTP 404" in str(exc)
        assert secret_key not in str(exc)

    assert len(captured_warnings) == 1
    msg, kwargs = captured_warnings[0]
    assert msg == "openai_request_rejected"
    assert secret_key not in json.dumps(kwargs)
    assert kwargs["extra"]["error_code"] == "model_not_found"
