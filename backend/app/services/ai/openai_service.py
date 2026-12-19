"""OpenAI Responses API provider for multimodal extraction and structured reasoning."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpx

from app.core.config import Settings
from app.services.ai.base import AIConfigurationError, AIUnavailableError, StructuredAIResponse
from app.services.invoices.providers.base import ExtractionResult, ProviderError
from app.services.invoices.providers.multimodal_provider import (
    RESPONSES_URL,
    OpenAIMultimodalProvider,
)

logger = logging.getLogger(__name__)


def validate_openai_api_key(api_key: str) -> tuple[bool, str]:
    cleaned = api_key.strip()
    if not cleaned:
        return False, "OPENAI_API_KEY is not configured."
    if any(ch.isspace() for ch in cleaned) or len(cleaned) < 20:
        return False, "OPENAI_API_KEY format is invalid."
    if cleaned.lower().startswith(("<", "your-", "replace-", "placeholder")):
        return False, "OPENAI_API_KEY contains a placeholder value."
    return True, "Configured"


class OpenAIAIProvider:
    provider_name = "OPENAI_RESPONSES"
    is_simulated = False

    def __init__(self, settings: Settings):
        self.settings = settings
        self.api_key = settings.openai_api_key
        self.model_name = settings.invoice_extraction_model or "gpt-4o-mini"
        self.timeout = settings.invoice_extraction_timeout_seconds
        self.retries = settings.invoice_extraction_retries
        self._extractor = OpenAIMultimodalProvider(settings)

    def check_availability(self) -> tuple[bool, str]:
        ok, reason = validate_openai_api_key(self.api_key)
        if not ok:
            return False, reason
        if not self.settings.invoice_extraction_model:
            return False, "INVOICE_EXTRACTION_MODEL is not configured."
        return True, "OpenAI provider configured (unverified until first live request completes)."

    def extract_invoice(self, content: bytes, content_type: str) -> ExtractionResult:
        ok, reason = self.check_availability()
        if not ok:
            raise AIConfigurationError(reason)
        try:
            return self._extractor.extract(content, content_type)
        except ProviderError as exc:
            raise AIUnavailableError(str(exc), code=exc.code) from exc

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        schema: dict[str, Any],
    ) -> StructuredAIResponse:
        ok, reason = self.check_availability()
        if not ok:
            raise AIConfigurationError(reason)

        request = {
            "model": self.model_name,
            "store": False,
            "max_output_tokens": 1500,
            "input": [
                {"role": "system", "content": [{"type": "input_text", "text": system_prompt}]},
                {"role": "user", "content": [{"type": "input_text", "text": user_prompt}]},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                }
            },
        }
        last_error = "AI provider request failed"
        for attempt in range(self.retries + 1):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(
                        RESPONSES_URL,
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        json=request,
                    )
                if response.status_code == 429 or response.status_code >= 500:
                    last_error = f"AI provider temporarily unavailable (HTTP {response.status_code})"
                    if attempt < self.retries:
                        time.sleep(min(0.25 * (2**attempt), 2))
                        continue
                    raise AIUnavailableError(last_error)
                if response.is_error:
                    err_code = "unknown"
                    err_type = "unknown"
                    try:
                        err_obj = response.json().get("error", {})
                        if isinstance(err_obj, dict):
                            err_code = str(err_obj.get("code") or "unknown")[:64]
                            err_type = str(err_obj.get("type") or "unknown")[:64]
                    except ValueError:
                        pass
                    logger.warning(
                        "openai_request_rejected",
                        extra={
                            "status_code": response.status_code,
                            "error_code": err_code,
                            "error_type": err_type,
                            "model": self.model_name,
                            "schema_name": schema_name,
                        },
                    )
                    raise AIUnavailableError(
                        f"AI provider rejected the request (HTTP {response.status_code})"
                    )
                body = response.json()
                output_text = body.get("output_text") or OpenAIMultimodalProvider._output_text(body)
                if not output_text:
                    logger.warning(
                        "openai_empty_response",
                        extra={
                            "response_status": str(body.get("status") or "unknown")[:32],
                            "model": self.model_name,
                            "schema_name": schema_name,
                        },
                    )
                    raise AIUnavailableError("AI provider returned an empty structured response")
                try:
                    parsed = json.loads(output_text)
                except ValueError as exc:
                    raise AIUnavailableError(
                        "AI provider returned malformed structured JSON"
                    ) from exc
                if not isinstance(parsed, dict):
                    raise AIUnavailableError("AI provider structured output must be a JSON object")
                return StructuredAIResponse(
                    data=parsed,
                    provider=self.provider_name,
                    model=self.model_name,
                    is_simulated=False,
                )
            except httpx.TimeoutException as exc:
                last_error = "AI provider request timed out"
                if attempt >= self.retries:
                    raise AIUnavailableError(last_error) from exc
            except httpx.TransportError as exc:
                last_error = "AI provider connection failed"
                if attempt >= self.retries:
                    raise AIUnavailableError(last_error) from exc
            if attempt < self.retries:
                time.sleep(min(0.25 * (2**attempt), 2))
        raise AIUnavailableError(last_error)
