import base64
import json
import logging
import time
from decimal import Decimal
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.invoices import InvoiceDocumentData
from app.services.invoices.providers.base import ExtractionResult, ProviderError

logger = logging.getLogger(__name__)
RESPONSES_URL = "https://api.openai.com/v1/responses"


def _strict_schema() -> dict[str, Any]:
    schema = InvoiceDocumentData.model_json_schema()

    def normalize(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" and isinstance(node.get("properties"), dict):
                node["required"] = list(node["properties"])
            for unsupported in ("minLength", "maxLength", "minItems", "maxItems", "multipleOf"):
                node.pop(unsupported, None)
            node.pop("default", None)
            node.pop("title", None)
            branches = node.get("anyOf")
            if isinstance(branches, list) and any(
                x.get("type") == "number" for x in branches if isinstance(x, dict)
            ):
                node["anyOf"] = [
                    x for x in branches if not (isinstance(x, dict) and x.get("type") == "string")
                ]
            for child in node.values():
                normalize(child)
        elif isinstance(node, list):
            for child in node:
                normalize(child)

    normalize(schema)
    return schema


class OpenAIMultimodalProvider:
    provider_name = "OPENAI_RESPONSES"

    def __init__(self, settings: Settings):
        self.api_key = settings.openai_api_key
        self.model = settings.invoice_extraction_model
        self.timeout = settings.invoice_extraction_timeout_seconds
        self.retries = settings.invoice_extraction_retries

    def extract(self, content: bytes, content_type: str) -> ExtractionResult:
        encoded = base64.b64encode(content).decode("ascii")
        if content_type == "application/pdf":
            file_part = {
                "type": "input_file",
                "filename": "invoice.pdf",
                "file_data": f"data:application/pdf;base64,{encoded}",
            }
        else:
            file_part = {
                "type": "input_image",
                "image_url": f"data:{content_type};base64,{encoded}",
                "detail": "high",
            }
        request = {
            "model": self.model,
            "store": False,
            "max_output_tokens": 6000,
            "input": [
                {
                    "role": "system",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                "Extract only values visibly present in this GST purchase invoice. "
                                "Use null for missing or unreadable values; never infer or invent "
                                "numbers, dates, GSTINs, products or prices. Confidence is a "
                                "subjective extraction signal, not factual certainty. For GSTIN, "
                                "return only the exact 15-character GSTIN without labels or spaces, "
                                "or null if absent. Return the requested JSON object."
                            ),
                        }
                    ],
                },
                {"role": "user", "content": [file_part]},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "invoice_extraction",
                    "strict": True,
                    "schema": _strict_schema(),
                }
            },
        }
        last_error = "provider request failed"
        for attempt in range(self.retries + 1):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(
                        RESPONSES_URL,
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        json=request,
                    )
                if response.status_code == 429 or response.status_code >= 500:
                    last_error = f"provider temporarily unavailable (HTTP {response.status_code})"
                    if attempt < self.retries:
                        time.sleep(min(0.25 * (2**attempt), 2))
                        continue
                    logger.warning(
                        "openai_extraction_failed",
                        extra={
                            "http_status": response.status_code,
                            "model": self.model,
                            "failure_category": "provider_http_error",
                        },
                    )
                    raise ProviderError(last_error, code="provider_http_error")
                if response.is_error:
                    err_code = "unknown"
                    err_type = "unknown"
                    try:
                        err_body = response.json()
                        if isinstance(err_body, dict) and isinstance(err_body.get("error"), dict):
                            err_code = str(err_body["error"].get("code") or "unknown")[:64]
                            err_type = str(err_body["error"].get("type") or "unknown")[:64]
                    except ValueError:
                        pass
                    logger.warning(
                        "openai_extraction_failed",
                        extra={
                            "http_status": response.status_code,
                            "model": self.model,
                            "error_code": err_code,
                            "error_type": err_type,
                            "failure_category": "provider_http_error",
                        },
                    )
                    raise ProviderError(
                        f"provider rejected the extraction request (HTTP {response.status_code})",
                        code="provider_http_error",
                    )

                try:
                    body = response.json()
                except ValueError as exc:
                    logger.warning(
                        "openai_extraction_failed",
                        extra={
                            "http_status": response.status_code,
                            "model": self.model,
                            "failure_category": "unexpected_response_format",
                        },
                    )
                    raise ProviderError(
                        "provider returned an unreadable response format",
                        code="unexpected_response_format",
                    ) from exc

                data = self._parse_response_body(
                    body,
                    http_status=response.status_code,
                    fallback_model=self.model,
                )
                return ExtractionResult(
                    data=data,
                    provider="OPENAI_RESPONSES",
                    model=self.model,
                    warnings=[
                        "Provider confidence is an extraction signal and must not be treated as factual certainty."
                    ],
                )
            except httpx.TimeoutException as exc:
                last_error = "provider request timed out"
                if attempt >= self.retries:
                    logger.warning(
                        "openai_extraction_failed",
                        extra={"model": self.model, "failure_category": "provider_timeout"},
                    )
                    raise ProviderError(last_error, code="provider_timeout") from exc
            except httpx.TransportError as exc:
                last_error = "provider connection failed"
                if attempt >= self.retries:
                    logger.warning(
                        "openai_extraction_failed",
                        extra={"model": self.model, "failure_category": "provider_connection_error"},
                    )
                    raise ProviderError(last_error, code="provider_connection_error") from exc
            if attempt < self.retries:
                time.sleep(min(0.25 * (2**attempt), 2))
        raise ProviderError(last_error, code="provider_error")

    @classmethod
    def _safe_diagnostics(
        cls,
        body: Any,
        *,
        http_status: int,
        fallback_model: str,
        failure_category: str,
        refusal: bool = False,
        validation_fields: list[str] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(body, dict):
            return {
                "http_status": http_status,
                "response_id": None,
                "model": fallback_model,
                "response_status": None,
                "output_item_types": [],
                "refusal": refusal,
                "incomplete_reason": None,
                "failure_category": failure_category,
            }
        raw_output = body.get("output")
        output_types: list[str] = []
        if isinstance(raw_output, list):
            for item in raw_output:
                if isinstance(item, dict) and item.get("type"):
                    output_types.append(str(item.get("type"))[:32])
        incomplete_details = body.get("incomplete_details")
        incomplete_reason = (
            str(incomplete_details.get("reason"))[:64]
            if isinstance(incomplete_details, dict) and incomplete_details.get("reason")
            else None
        )
        diag: dict[str, Any] = {
            "http_status": http_status,
            "response_id": str(body.get("id"))[:64] if body.get("id") else None,
            "model": str(body.get("model") or fallback_model)[:64],
            "response_status": str(body.get("status"))[:32] if body.get("status") else None,
            "output_item_types": output_types[:10],
            "refusal": refusal,
            "incomplete_reason": incomplete_reason,
            "failure_category": failure_category,
        }
        if validation_fields:
            diag["validation_error_fields"] = validation_fields[:10]
        return diag

    @classmethod
    def _extract_payload(cls, body: dict[str, Any]) -> tuple[dict[str, Any] | str | None, bool]:
        top_text = body.get("output_text")
        if isinstance(top_text, str) and top_text.strip():
            return top_text.strip(), False

        raw_output = body.get("output")
        if raw_output is None:
            return None, False
        if not isinstance(raw_output, list):
            raise TypeError("output field must be a list")

        text_parts: list[str] = []
        for item in raw_output:
            if not isinstance(item, dict):
                continue
            item_type = item.get("type")
            if item_type == "output_text" and isinstance(item.get("text"), str):
                text_parts.append(item["text"])
                continue
            if item_type == "refusal":
                return None, True
            if item_type != "message":
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if not isinstance(part, dict):
                    continue
                part_type = part.get("type")
                if part_type == "refusal":
                    return None, True
                if part_type in {"output_json", "json"}:
                    candidate = part.get("json") if isinstance(part.get("json"), dict) else part.get("data")
                    if isinstance(candidate, dict):
                        return candidate, False
                if part_type == "output_text" and isinstance(part.get("text"), str) and part["text"].strip():
                    text_parts.append(part["text"].strip())

        if not text_parts:
            return None, False
        if len(text_parts) == 1:
            return text_parts[0], False
        # When multiple output_text blocks exist, prefer concatenating if JSON spans chunks,
        # otherwise pick a standalone valid JSON object block if one exists.
        combined = "".join(text_parts)
        try:
            if isinstance(json.loads(combined), dict):
                return combined, False
        except ValueError:
            pass
        for chunk in text_parts:
            try:
                if isinstance(json.loads(chunk), dict):
                    return chunk, False
            except ValueError:
                continue
        return combined, False

    @classmethod
    def _parse_response_body(
        cls, body: Any, *, http_status: int, fallback_model: str
    ) -> InvoiceDocumentData:
        if not isinstance(body, dict):
            logger.warning(
                "openai_extraction_failed",
                extra=cls._safe_diagnostics(
                    body,
                    http_status=http_status,
                    fallback_model=fallback_model,
                    failure_category="unexpected_response_format",
                ),
            )
            raise ProviderError(
                "provider returned an unexpected response structure",
                code="unexpected_response_format",
            )

        if body.get("status") == "incomplete":
            logger.warning(
                "openai_extraction_failed",
                extra=cls._safe_diagnostics(
                    body,
                    http_status=http_status,
                    fallback_model=fallback_model,
                    failure_category="provider_incomplete",
                ),
            )
            raise ProviderError(
                "provider response was incomplete before finishing extraction",
                code="provider_incomplete",
            )

        try:
            payload, refused = cls._extract_payload(body)
        except (TypeError, ValueError) as exc:
            logger.warning(
                "openai_extraction_failed",
                extra=cls._safe_diagnostics(
                    body,
                    http_status=http_status,
                    fallback_model=fallback_model,
                    failure_category="unexpected_response_format",
                ),
            )
            raise ProviderError(
                "provider returned an unexpected response structure",
                code="unexpected_response_format",
            ) from exc

        if refused:
            logger.warning(
                "openai_extraction_failed",
                extra=cls._safe_diagnostics(
                    body,
                    http_status=http_status,
                    fallback_model=fallback_model,
                    failure_category="provider_refusal",
                    refusal=True,
                ),
            )
            raise ProviderError(
                "provider could not extract this document",
                code="provider_refusal",
            )

        if payload is None:
            logger.warning(
                "openai_extraction_failed",
                extra=cls._safe_diagnostics(
                    body,
                    http_status=http_status,
                    fallback_model=fallback_model,
                    failure_category="empty_output",
                ),
            )
            raise ProviderError(
                "provider returned no structured extraction result",
                code="empty_output",
            )

        if isinstance(payload, dict):
            parsed: Any = payload
        else:
            try:
                parsed = json.loads(payload, parse_float=Decimal)
            except ValueError as exc:
                diag = cls._safe_diagnostics(
                    body,
                    http_status=http_status,
                    fallback_model=fallback_model,
                    failure_category="invalid_json",
                )
                diag["exception_class"] = type(exc).__name__
                diag["safe_error"] = str(exc)[:160]
                logger.warning("openai_extraction_failed", extra=diag)
                raise ProviderError(
                    "provider returned invalid JSON for invoice extraction",
                    code="invalid_json",
                ) from exc

        if not isinstance(parsed, dict):
            logger.warning(
                "openai_extraction_failed",
                extra=cls._safe_diagnostics(
                    body,
                    http_status=http_status,
                    fallback_model=fallback_model,
                    failure_category="unexpected_response_format",
                ),
            )
            raise ProviderError(
                "provider structured output must be a JSON object",
                code="unexpected_response_format",
            )

        try:
            return InvoiceDocumentData.model_validate(parsed)
        except ValidationError as exc:
            fields = [
                f"{'.'.join(str(part) for part in err.get('loc', ()))}:{err.get('type', 'invalid')}"
                for err in exc.errors()[:10]
            ]
            diag = cls._safe_diagnostics(
                body,
                http_status=http_status,
                fallback_model=fallback_model,
                failure_category="schema_validation_error",
                validation_fields=fields,
            )
            diag["exception_class"] = type(exc).__name__
            logger.warning("openai_extraction_failed", extra=diag)
            raise ProviderError(
                "provider returned invalid structured extraction data",
                code="schema_validation_error",
            ) from exc

    @classmethod
    def _output_text(cls, body: dict[str, Any]) -> str | None:
        payload, refused = cls._extract_payload(body)
        if refused:
            raise ProviderError(
                "provider could not extract this document",
                code="provider_refusal",
            )
        if isinstance(payload, dict):
            return json.dumps(payload)
        return payload


OpenAIInvoiceExtractionProvider = OpenAIMultimodalProvider
