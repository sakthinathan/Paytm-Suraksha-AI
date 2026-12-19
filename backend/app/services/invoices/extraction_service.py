from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.schemas.invoices import ExtractionMetadata, InvoiceDocumentData, InvoiceValidation
from app.services.ai import AIService, AIUnavailableError
from app.services.invoices.providers.base import (
    ExtractionAttemptRecord,
    ExtractionResult,
    InvoiceExtractionProvider,
    ProviderError,
)
from app.services.invoices.providers.gemini_provider import GeminiInvoiceExtractionProvider
from app.services.invoices.providers.orchestrator import InvoiceExtractionOrchestrator
from app.services.invoices.validation import validate_invoice


class _AIServiceExtractionAdapter:
    def __init__(self, settings: Settings | None = None):
        self._settings = settings or get_settings()
        self._ai = AIService(self._settings)
        self.provider_name = self._ai.provider.provider_name
        self.model = self._ai.provider.model_name

    def extract(self, content: bytes, content_type: str) -> ExtractionResult:
        try:
            return self._ai.extract_invoice(content, content_type)
        except AIUnavailableError as exc:
            raise ProviderError(str(exc), code=exc.code) from exc


def get_extraction_provider(
    settings: Settings | None = None,
    *,
    allow_fallback_for_consent: bool = True,
    consent_text_version: str | None = None,
) -> InvoiceExtractionProvider:
    cfg = settings or get_settings()
    primary_mode = cfg.resolved_primary_extraction_provider
    if primary_mode == "gemini":
        primary: InvoiceExtractionProvider = GeminiInvoiceExtractionProvider(cfg)
    else:
        primary = _AIServiceExtractionAdapter(cfg)

    fallback_provider: InvoiceExtractionProvider | None = None
    fallback_enabled = False
    if (
        cfg.invoice_extraction_fallback_enabled
        and cfg.resolved_fallback_extraction_provider == "gemini"
        and primary_mode != "gemini"
        and cfg.resolved_ai_mode == "real"
    ):
        candidate = GeminiInvoiceExtractionProvider(cfg)
        ok, _ = candidate.check_availability()
        if ok:
            fallback_provider = candidate
            fallback_enabled = True

    return InvoiceExtractionOrchestrator(
        primary_provider=primary,
        fallback_provider=fallback_provider,
        fallback_enabled=fallback_enabled,
        allow_fallback_for_consent=allow_fallback_for_consent,
        consent_text_version=consent_text_version,
    )


def extract_invoice(
    content: bytes,
    content_type: str,
    provider: InvoiceExtractionProvider | None = None,
    *,
    settings: Settings | None = None,
    allow_fallback_for_consent: bool = True,
    consent_text_version: str | None = None,
) -> tuple[
    InvoiceDocumentData,
    ExtractionMetadata,
    InvoiceValidation,
    tuple[ExtractionAttemptRecord, ...],
]:
    active_provider = provider or get_extraction_provider(
        settings,
        allow_fallback_for_consent=allow_fallback_for_consent,
        consent_text_version=consent_text_version,
    )
    result: ExtractionResult = active_provider.extract(content, content_type)
    validation = validate_invoice(result.data)
    warnings = list(result.warnings or []) + validation.warnings
    metadata = ExtractionMetadata(
        provider=result.provider,
        model=result.model,
        extraction_status="COMPLETED",
        primary_provider=result.primary_provider or result.provider,
        fallback_used=result.fallback_used,
        schema_validation_status="PASSED",
        overall_confidence=result.overall_confidence,
        field_confidence=result.field_confidence or {},
        warnings=warnings,
        extracted_at=datetime.now(UTC),
    )
    return result.data, metadata, validation, result.attempts


__all__ = ["ProviderError", "extract_invoice", "get_extraction_provider"]
