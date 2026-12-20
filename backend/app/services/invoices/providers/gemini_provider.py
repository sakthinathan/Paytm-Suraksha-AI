"""Google Gemini multimodal invoice extraction provider using the official google-genai SDK."""

from __future__ import annotations

import json
import logging
import re
import time
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.invoices import InvoiceDocumentData
from app.services.invoices.providers.base import ExtractionResult, ProviderError

logger = logging.getLogger(__name__)

_REFUSAL_FINISH_REASONS = frozenset(
    {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY"}
)
_INCOMPLETE_FINISH_REASONS = frozenset({"MAX_TOKENS"})

_EXTRACTION_PROMPT = (
    "Extract only values visibly present in this GST purchase invoice. "
    "Use null for missing or unreadable values; never infer or invent "
    "numbers, dates, GSTINs, products or prices. Confidence is a "
    "subjective extraction signal, not factual certainty. For GSTIN, "
    "return only the exact 15-character GSTIN without labels or spaces, or null if absent. "
    "Dates must be YYYY-MM-DD when readable. "
    "Currency must be a 3-letter ISO code such as INR when readable. "
    "Return only the JSON object matching the schema."
)


def validate_gemini_api_key(api_key: str) -> tuple[bool, str]:
    cleaned = api_key.strip()
    if not cleaned:
        return False, "GEMINI_API_KEY is not configured."
    if any(ch.isspace() for ch in cleaned) or len(cleaned) < 20:
        return False, "GEMINI_API_KEY format is invalid."
    if cleaned.lower().startswith(("<", "your-", "replace-", "placeholder")):
        return False, "GEMINI_API_KEY contains a placeholder value."
    return True, "Configured"


def _gemini_response_schema() -> dict[str, Any]:
    """Build a Gemini-compatible OpenAPI JSON schema from InvoiceDocumentData."""
    raw = InvoiceDocumentData.model_json_schema()
    defs = raw.pop("$defs", {})

    def convert(node: Any) -> Any:
        if isinstance(node, list):
            return [convert(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            ref_name = str(node["$ref"]).rsplit("/", 1)[-1]
            target = defs.get(ref_name, {})
            return convert(dict(target))
        if "anyOf" in node and isinstance(node["anyOf"], list):
            nullable = any(
                isinstance(branch, dict) and branch.get("type") == "null"
                for branch in node["anyOf"]
            )
            non_null = [
                branch
                for branch in node["anyOf"]
                if not (isinstance(branch, dict) and branch.get("type") == "null")
            ]
            # Prefer number over string for Pydantic Decimal unions.
            preferred = next(
                (b for b in non_null if isinstance(b, dict) and b.get("type") == "number"),
                non_null[0] if non_null else {"type": "string"},
            )
            out = convert(dict(preferred))
            if nullable:
                out["nullable"] = True
            return out

        out: dict[str, Any] = {}
        node_type = node.get("type")
        if node_type == "object":
            out["type"] = "OBJECT"
            props = node.get("properties")
            if isinstance(props, dict):
                out["properties"] = {k: convert(v) for k, v in props.items()}
                out["required"] = list(props.keys())
        elif node_type == "array":
            out["type"] = "ARRAY"
            if "items" in node:
                out["items"] = convert(node["items"])
        elif node_type == "number":
            out["type"] = "NUMBER"
        elif node_type == "integer":
            out["type"] = "INTEGER"
        elif node_type == "boolean":
            out["type"] = "BOOLEAN"
        elif node_type == "string":
            out["type"] = "STRING"
            if isinstance(node.get("enum"), list):
                out["enum"] = [str(v) for v in node["enum"]]
        if node.get("description"):
            out["description"] = str(node["description"])
        return out

    return convert(raw)


def _extract_finish_reason(response: Any) -> str | None:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return None
    reason = getattr(candidates[0], "finish_reason", None)
    if reason is None:
        return None
    name = getattr(reason, "name", None)
    return str(name or reason).upper()


def _extract_block_reason(response: Any) -> str | None:
    feedback = getattr(response, "prompt_feedback", None)
    reason = getattr(feedback, "block_reason", None) if feedback is not None else None
    if reason is None:
        return None
    name = getattr(reason, "name", None)
    return str(name or reason).upper()


def _extract_text(response: Any) -> str | None:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return None
    content = getattr(candidates[0], "content", None)
    parts = getattr(content, "parts", None) or []
    chunks: list[str] = []
    for part in parts:
        part_text = getattr(part, "text", None)
        if isinstance(part_text, str) and part_text.strip():
            chunks.append(part_text.strip())
    return "".join(chunks) if chunks else None


def _is_retryable_status(status_code: int | None) -> bool:
    return status_code in {500, 502, 503, 504}


def _safe_error_text(exc: Exception) -> str:
    text = re.sub(r"([?&]key=)[^&\s]+", r"\1[REDACTED]", str(exc))
    text = re.sub(r"AIza[0-9A-Za-z\-_]{10,}", "[REDACTED]", text)
    return text[:160]


class GeminiInvoiceExtractionProvider:
    """Multimodal invoice extractor backed by Google Gemini via google-genai."""

    provider_name = "GEMINI"

    def __init__(self, settings: Settings):
        self.api_key = settings.gemini_api_key
        self.model = settings.gemini_invoice_extraction_model
        self.timeout = settings.invoice_extraction_timeout_seconds
        # Keep fallback retries tightly bounded to prevent retry storms/cost spikes.
        self.retries = min(settings.invoice_extraction_retries, 1)

    def check_availability(self) -> tuple[bool, str]:
        ok, reason = validate_gemini_api_key(self.api_key)
        if not ok:
            return False, reason
        if not self.model.strip():
            return False, "GEMINI_INVOICE_EXTRACTION_MODEL is not configured."
        return True, "Gemini fallback provider configured (unverified until first live request)."

    def _create_client(self) -> Any:
        from google import genai
        from google.genai import types

        timeout_ms = max(1000, int(self.timeout * 1000))
        return genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )

    def extract(self, content: bytes, content_type: str) -> ExtractionResult:
        ok, reason = self.check_availability()
        if not ok:
            raise ProviderError(reason, code="provider_configuration_error")
        if content_type not in {"application/pdf", "image/jpeg", "image/png"}:
            raise ProviderError(
                "Unsupported content type for Gemini invoice extraction",
                code="unsupported_content_type",
            )

        from google.genai import types

        schema = _gemini_response_schema()
        last_error = "Gemini extraction request failed"
        for attempt in range(self.retries + 1):
            started = time.perf_counter()
            try:
                client = self._create_client()
                response = client.models.generate_content(
                    model=self.model,
                    contents=[
                        types.Part.from_bytes(data=content, mime_type=content_type),
                        _EXTRACTION_PROMPT,
                    ],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=schema,
                        temperature=0,
                        max_output_tokens=6000,
                    ),
                )
                duration_ms = round((time.perf_counter() - started) * 1000, 2)
                data, response_id = self._parse_response(response, duration_ms=duration_ms)
                return ExtractionResult(
                    data=data,
                    provider=self.provider_name,
                    model=self.model,
                    response_id=response_id,
                    warnings=[
                        "Provider confidence is an extraction signal and must not be treated as factual certainty."
                    ],
                )
            except ProviderError:
                raise
            except TimeoutError as exc:
                last_error = "Gemini request timed out"
                if attempt >= self.retries:
                    logger.warning(
                        "gemini_extraction_failed",
                        extra={
                            "provider": self.provider_name,
                            "model": self.model,
                            "failure_category": "provider_timeout",
                            "exception_class": type(exc).__name__,
                            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        },
                    )
                    raise ProviderError(last_error, code="provider_timeout") from exc
            except Exception as exc:
                exc_name = type(exc).__name__
                status_code = getattr(exc, "code", None)
                if not isinstance(status_code, int):
                    status_code = getattr(exc, "status_code", None)
                lowered = str(exc).lower()
                safe_msg = _safe_error_text(exc)
                if "timeout" in exc_name.lower() or "timed out" in lowered:
                    last_error = "Gemini request timed out"
                    if attempt >= self.retries:
                        logger.warning(
                            "gemini_extraction_failed",
                            extra={
                                "provider": self.provider_name,
                                "model": self.model,
                                "failure_category": "provider_timeout",
                                "exception_class": exc_name,
                                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                            },
                        )
                        raise ProviderError(last_error, code="provider_timeout") from exc
                elif status_code == 404 or "no longer available" in lowered or "not found" in lowered:
                    logger.warning(
                        "gemini_extraction_failed",
                        extra={
                            "provider": self.provider_name,
                            "model": self.model,
                            "http_status": 404,
                            "failure_category": "provider_model_not_found",
                            "exception_class": exc_name,
                            "safe_error": safe_msg,
                            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        },
                    )
                    raise ProviderError(
                        "Configured Gemini model is unavailable or retired.",
                        code="provider_model_not_found",
                    ) from exc
                elif (
                    status_code in {401, 403}
                    or "api key" in lowered
                    or "api_key_invalid" in lowered
                    or "permission" in lowered
                    or "unauthorized" in lowered
                    or "unauthenticated" in lowered
                ):
                    logger.warning(
                        "gemini_extraction_failed",
                        extra={
                            "provider": self.provider_name,
                            "model": self.model,
                            "http_status": status_code if isinstance(status_code, int) else 401,
                            "failure_category": "provider_auth_error",
                            "exception_class": exc_name,
                            "safe_error": safe_msg,
                            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        },
                    )
                    raise ProviderError(
                        "Gemini authentication or API key configuration failed.",
                        code="provider_auth_error",
                    ) from exc
                elif (
                    status_code == 429
                    or "quota" in lowered
                    or "resource_exhausted" in lowered
                    or "rate limit" in lowered
                ):
                    logger.warning(
                        "gemini_extraction_failed",
                        extra={
                            "provider": self.provider_name,
                            "model": self.model,
                            "http_status": 429,
                            "failure_category": "provider_quota_exceeded",
                            "exception_class": exc_name,
                            "safe_error": safe_msg,
                            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        },
                    )
                    raise ProviderError(
                        "Gemini quota or rate limit exceeded.",
                        code="provider_quota_exceeded",
                    ) from exc
                elif status_code == 400 or "invalid argument" in lowered or "malformed" in lowered:
                    logger.warning(
                        "gemini_extraction_failed",
                        extra={
                            "provider": self.provider_name,
                            "model": self.model,
                            "http_status": 400,
                            "failure_category": "provider_malformed_request",
                            "exception_class": exc_name,
                            "safe_error": safe_msg,
                            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        },
                    )
                    raise ProviderError(
                        "Gemini rejected the extraction request schema or payload.",
                        code="provider_malformed_request",
                    ) from exc
                elif _is_retryable_status(status_code if isinstance(status_code, int) else None):
                    last_error = f"Gemini temporarily unavailable (HTTP {status_code})"
                    if attempt >= self.retries:
                        logger.warning(
                            "gemini_extraction_failed",
                            extra={
                                "provider": self.provider_name,
                                "model": self.model,
                                "http_status": status_code,
                                "failure_category": "provider_http_error",
                                "exception_class": exc_name,
                                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                            },
                        )
                        raise ProviderError(last_error, code="provider_http_error") from exc
                else:
                    logger.warning(
                        "gemini_extraction_failed",
                        extra={
                            "provider": self.provider_name,
                            "model": self.model,
                            "http_status": status_code if isinstance(status_code, int) else None,
                            "failure_category": "provider_http_error",
                            "exception_class": exc_name,
                            "safe_error": safe_msg,
                            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        },
                    )
                    raise ProviderError(
                        "Gemini extraction request failed",
                        code="provider_http_error",
                    ) from exc
            if attempt < self.retries:
                time.sleep(min(0.25 * (2**attempt), 1.0))
        raise ProviderError(last_error, code="provider_error")

    def _parse_response(self, response: Any, *, duration_ms: float) -> tuple[InvoiceDocumentData, str | None]:
        response_id_raw = getattr(response, "response_id", None)
        response_id = str(response_id_raw)[:64] if response_id_raw else None
        finish_reason = _extract_finish_reason(response)
        block_reason = _extract_block_reason(response)

        if block_reason or (finish_reason and finish_reason in _REFUSAL_FINISH_REASONS):
            logger.warning(
                "gemini_extraction_failed",
                extra={
                    "provider": self.provider_name,
                    "model": self.model,
                    "response_id": response_id,
                    "response_status": block_reason or finish_reason,
                    "refusal": True,
                    "failure_category": "provider_refusal",
                    "duration_ms": duration_ms,
                },
            )
            raise ProviderError(
                "Gemini refused or blocked extraction for this document",
                code="provider_refusal",
                response_id=response_id,
            )

        if finish_reason and finish_reason in _INCOMPLETE_FINISH_REASONS:
            logger.warning(
                "gemini_extraction_failed",
                extra={
                    "provider": self.provider_name,
                    "model": self.model,
                    "response_id": response_id,
                    "response_status": finish_reason,
                    "incomplete_reason": finish_reason,
                    "failure_category": "provider_incomplete",
                    "duration_ms": duration_ms,
                },
            )
            raise ProviderError(
                "Gemini response was incomplete before finishing extraction",
                code="provider_incomplete",
                response_id=response_id,
            )

        raw_text = _extract_text(response)
        if not raw_text:
            logger.warning(
                "gemini_extraction_failed",
                extra={
                    "provider": self.provider_name,
                    "model": self.model,
                    "response_id": response_id,
                    "response_status": finish_reason or "EMPTY",
                    "failure_category": "empty_output",
                    "duration_ms": duration_ms,
                },
            )
            raise ProviderError(
                "Gemini returned no structured extraction result",
                code="empty_output",
                response_id=response_id,
            )

        try:
            parsed = json.loads(raw_text, parse_float=Decimal)
        except ValueError as exc:
            logger.warning(
                "gemini_extraction_failed",
                extra={
                    "provider": self.provider_name,
                    "model": self.model,
                    "response_id": response_id,
                    "response_status": finish_reason,
                    "failure_category": "invalid_json",
                    "exception_class": type(exc).__name__,
                    "safe_error": str(exc)[:160],
                    "duration_ms": duration_ms,
                },
            )
            raise ProviderError(
                "Gemini returned invalid JSON for invoice extraction",
                code="invalid_json",
                response_id=response_id,
            ) from exc

        if not isinstance(parsed, dict):
            logger.warning(
                "gemini_extraction_failed",
                extra={
                    "provider": self.provider_name,
                    "model": self.model,
                    "response_id": response_id,
                    "failure_category": "unexpected_response_format",
                    "duration_ms": duration_ms,
                },
            )
            raise ProviderError(
                "Gemini structured output must be a JSON object",
                code="unexpected_response_format",
                response_id=response_id,
            )

        try:
            return InvoiceDocumentData.model_validate(parsed), response_id
        except ValidationError as exc:
            fields = [
                f"{'.'.join(str(part) for part in err.get('loc', ()))}:{err.get('type', 'invalid')}"
                for err in exc.errors()[:10]
            ]
            logger.warning(
                "gemini_extraction_failed",
                extra={
                    "provider": self.provider_name,
                    "model": self.model,
                    "response_id": response_id,
                    "failure_category": "schema_validation_error",
                    "validation_error_fields": fields,
                    "exception_class": type(exc).__name__,
                    "duration_ms": duration_ms,
                },
            )
            raise ProviderError(
                "Gemini returned invalid structured extraction data",
                code="schema_validation_error",
                response_id=response_id,
            ) from exc
