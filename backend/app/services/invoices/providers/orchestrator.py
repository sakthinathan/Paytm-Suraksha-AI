"""Orchestrates primary (OpenAI) and single bounded fallback (Gemini) invoice extraction."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime

from app.services.invoices.providers.base import (
    ExtractionAttemptRecord,
    ExtractionResult,
    InvoiceExtractionProvider,
    ProviderError,
)

logger = logging.getLogger(__name__)

ELIGIBLE_FALLBACK_ERROR_CODES = frozenset(
    {
        "provider_timeout",
        "provider_connection_error",
        "provider_http_error",
        "empty_output",
        "invalid_json",
        "schema_validation_error",
        "provider_incomplete",
        "unexpected_response_format",
    }
)

ALL_PROVIDERS_FAILED_MESSAGE = (
    "AI extraction could not be completed. Your original invoice is safely retained. "
    "You can retry or review manually."
)


class InvoiceExtractionOrchestrator:
    """Runs primary extraction with at most one bounded fallback provider attempt."""

    def __init__(
        self,
        primary_provider: InvoiceExtractionProvider,
        fallback_provider: InvoiceExtractionProvider | None = None,
        *,
        fallback_enabled: bool = False,
        allow_fallback_for_consent: bool = True,
        consent_text_version: str | None = None,
    ) -> None:
        self.primary_provider = primary_provider
        self.fallback_provider = fallback_provider
        self.fallback_enabled = fallback_enabled
        self.allow_fallback_for_consent = allow_fallback_for_consent
        self.consent_text_version = consent_text_version

    def _provider_name(self, provider: InvoiceExtractionProvider, default: str) -> str:
        return str(getattr(provider, "provider_name", default))

    def _provider_model(self, provider: InvoiceExtractionProvider, default: str = "unknown") -> str:
        return str(getattr(provider, "model", None) or getattr(provider, "model_name", default))

    def extract(self, content: bytes, content_type: str) -> ExtractionResult:
        attempts: list[ExtractionAttemptRecord] = []
        primary_name = self._provider_name(self.primary_provider, "PRIMARY")
        primary_model = self._provider_model(self.primary_provider)
        primary_started_at = datetime.now(UTC)
        primary_perf = time.perf_counter()

        try:
            primary_result = self.primary_provider.extract(content, content_type)
            primary_completed_at = datetime.now(UTC)
            duration_ms = round((time.perf_counter() - primary_perf) * 1000, 2)
            attempts.append(
                ExtractionAttemptRecord(
                    provider=primary_result.provider,
                    model=primary_result.model,
                    attempt_number=1,
                    is_fallback=False,
                    started_at=primary_started_at,
                    completed_at=primary_completed_at,
                    status="SUCCESS",
                    validation_status="PASSED",
                    response_id=primary_result.response_id,
                    consent_text_version=self.consent_text_version,
                )
            )
            logger.info(
                "invoice_extraction_attempt",
                extra={
                    "provider": primary_result.provider,
                    "model": primary_result.model,
                    "attempt_number": 1,
                    "response_status": "SUCCESS",
                    "response_id": primary_result.response_id,
                    "validation_status": "PASSED",
                    "fallback_used": False,
                    "fallback_decision": "not_needed",
                    "duration_ms": duration_ms,
                },
            )
            return ExtractionResult(
                data=primary_result.data,
                provider=primary_result.provider,
                model=primary_result.model,
                overall_confidence=primary_result.overall_confidence,
                field_confidence=primary_result.field_confidence,
                warnings=primary_result.warnings,
                primary_provider=primary_result.provider,
                fallback_used=False,
                response_id=primary_result.response_id,
                attempts=tuple(attempts),
            )
        except ProviderError as primary_exc:
            primary_completed_at = datetime.now(UTC)
            duration_ms = round((time.perf_counter() - primary_perf) * 1000, 2)
            error_code = getattr(primary_exc, "code", "provider_error")
            validation_status = "FAILED" if error_code == "schema_validation_error" else "SKIPPED"
            attempts.append(
                ExtractionAttemptRecord(
                    provider=primary_name,
                    model=primary_model,
                    attempt_number=1,
                    is_fallback=False,
                    started_at=primary_started_at,
                    completed_at=primary_completed_at,
                    status="FAILED",
                    error_category=error_code,
                    validation_status=validation_status,
                    response_id=getattr(primary_exc, "response_id", None),
                    consent_text_version=self.consent_text_version,
                )
            )

            can_fallback = (
                self.fallback_enabled
                and self.fallback_provider is not None
                and self.allow_fallback_for_consent
                and error_code in ELIGIBLE_FALLBACK_ERROR_CODES
            )
            if not can_fallback:
                decision = (
                    "disabled"
                    if not self.fallback_enabled or self.fallback_provider is None
                    else "consent_not_authorized"
                    if not self.allow_fallback_for_consent
                    else "ineligible_error"
                )
                logger.warning(
                    "invoice_extraction_attempt",
                    extra={
                        "provider": primary_name,
                        "model": primary_model,
                        "attempt_number": 1,
                        "response_status": "FAILED",
                        "error_code": error_code,
                        "validation_status": validation_status,
                        "fallback_used": False,
                        "fallback_decision": decision,
                        "consent_version": self.consent_text_version,
                        "duration_ms": duration_ms,
                    },
                )
                if (
                    self.fallback_enabled
                    and self.fallback_provider is not None
                    and not self.allow_fallback_for_consent
                    and error_code in ELIGIBLE_FALLBACK_ERROR_CODES
                ):
                    raise ProviderError(
                        "Updated multi-provider AI consent (v2-multi-ai) is required before using Google Gemini fallback.",
                        code="MULTI_PROVIDER_CONSENT_REQUIRED",
                        response_id=getattr(primary_exc, "response_id", None),
                        attempts=tuple(attempts),
                    ) from primary_exc
                raise ProviderError(
                    str(primary_exc),
                    code=error_code,
                    response_id=getattr(primary_exc, "response_id", None),
                    attempts=tuple(attempts),
                ) from primary_exc

            logger.info(
                "invoice_extraction_fallback_triggered",
                extra={
                    "provider": primary_name,
                    "model": primary_model,
                    "attempt_number": 1,
                    "response_status": "FAILED",
                    "error_code": error_code,
                    "validation_status": validation_status,
                    "fallback_decision": "invoke_fallback",
                    "duration_ms": duration_ms,
                },
            )

        assert self.fallback_provider is not None
        fallback_name = self._provider_name(self.fallback_provider, "GEMINI")
        fallback_model = self._provider_model(self.fallback_provider)
        fallback_started_at = datetime.now(UTC)
        fallback_perf = time.perf_counter()

        try:
            fallback_result = self.fallback_provider.extract(content, content_type)
            fallback_completed_at = datetime.now(UTC)
            duration_ms = round((time.perf_counter() - fallback_perf) * 1000, 2)
            attempts.append(
                ExtractionAttemptRecord(
                    provider=fallback_result.provider,
                    model=fallback_result.model,
                    attempt_number=2,
                    is_fallback=True,
                    started_at=fallback_started_at,
                    completed_at=fallback_completed_at,
                    status="SUCCESS",
                    validation_status="PASSED",
                    response_id=fallback_result.response_id,
                    consent_text_version=self.consent_text_version,
                )
            )
            logger.info(
                "invoice_extraction_attempt",
                extra={
                    "provider": fallback_result.provider,
                    "model": fallback_result.model,
                    "attempt_number": 2,
                    "response_status": "SUCCESS",
                    "response_id": fallback_result.response_id,
                    "validation_status": "PASSED",
                    "fallback_used": True,
                    "fallback_decision": "fallback_succeeded",
                    "consent_version": self.consent_text_version,
                    "duration_ms": duration_ms,
                },
            )
            warnings = list(fallback_result.warnings or [])
            warnings.append(
                f"Extracted using fallback provider {fallback_result.provider} after {primary_name} failed."
            )
            return ExtractionResult(
                data=fallback_result.data,
                provider=fallback_result.provider,
                model=fallback_result.model,
                overall_confidence=fallback_result.overall_confidence,
                field_confidence=fallback_result.field_confidence,
                warnings=warnings,
                primary_provider=primary_name,
                fallback_used=True,
                response_id=fallback_result.response_id,
                attempts=tuple(attempts),
            )
        except ProviderError as fallback_exc:
            fallback_completed_at = datetime.now(UTC)
            duration_ms = round((time.perf_counter() - fallback_perf) * 1000, 2)
            fb_error_code = getattr(fallback_exc, "code", "provider_error")
            fb_validation_status = (
                "FAILED" if fb_error_code == "schema_validation_error" else "SKIPPED"
            )
            attempts.append(
                ExtractionAttemptRecord(
                    provider=fallback_name,
                    model=fallback_model,
                    attempt_number=2,
                    is_fallback=True,
                    started_at=fallback_started_at,
                    completed_at=fallback_completed_at,
                    status="FAILED",
                    error_category=fb_error_code,
                    validation_status=fb_validation_status,
                    response_id=getattr(fallback_exc, "response_id", None),
                    consent_text_version=self.consent_text_version,
                )
            )
            logger.warning(
                "invoice_extraction_attempt",
                extra={
                    "provider": fallback_name,
                    "model": fallback_model,
                    "attempt_number": 2,
                    "response_status": "FAILED",
                    "error_code": fb_error_code,
                    "validation_status": fb_validation_status,
                    "fallback_used": True,
                    "fallback_decision": "fallback_failed",
                    "consent_version": self.consent_text_version,
                    "duration_ms": duration_ms,
                },
            )
            if fb_error_code in {"provider_model_not_found", "provider_configuration_error"}:
                raise ProviderError(
                    "AI provider configuration error: the configured fallback model is unavailable. "
                    "Your original invoice is safely retained.",
                    code=fb_error_code,
                    response_id=getattr(fallback_exc, "response_id", None),
                    attempts=tuple(attempts),
                ) from fallback_exc
            if fb_error_code in {
                "provider_auth_error",
                "provider_quota_exceeded",
                "provider_malformed_request",
            }:
                raise ProviderError(
                    str(fallback_exc),
                    code=fb_error_code,
                    response_id=getattr(fallback_exc, "response_id", None),
                    attempts=tuple(attempts),
                ) from fallback_exc
            raise ProviderError(
                ALL_PROVIDERS_FAILED_MESSAGE,
                code="all_providers_failed",
                response_id=getattr(fallback_exc, "response_id", None),
                attempts=tuple(attempts),
            ) from fallback_exc
