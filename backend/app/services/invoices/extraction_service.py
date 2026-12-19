from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.schemas.invoices import ExtractionMetadata, InvoiceDocumentData, InvoiceValidation
from app.services.ai import AIService, AIUnavailableError
from app.services.invoices.providers.base import (
    ExtractionResult,
    InvoiceExtractionProvider,
    ProviderError,
)
from app.services.invoices.validation import validate_invoice


class _AIServiceExtractionAdapter:
    def __init__(self, settings: Settings | None = None):
        self._ai = AIService(settings or get_settings())

    def extract(self, content: bytes, content_type: str) -> ExtractionResult:
        try:
            return self._ai.extract_invoice(content, content_type)
        except AIUnavailableError as exc:
            raise ProviderError(str(exc), code=exc.code) from exc


def get_extraction_provider(settings: Settings | None = None) -> InvoiceExtractionProvider:
    return _AIServiceExtractionAdapter(settings)


def extract_invoice(
    content: bytes,
    content_type: str,
    provider: InvoiceExtractionProvider | None = None,
) -> tuple[InvoiceDocumentData, ExtractionMetadata, InvoiceValidation]:
    result: ExtractionResult = (provider or get_extraction_provider()).extract(
        content, content_type
    )
    validation = validate_invoice(result.data)
    warnings = list(result.warnings or []) + validation.warnings
    metadata = ExtractionMetadata(
        provider=result.provider,
        model=result.model,
        extraction_status="COMPLETED",
        overall_confidence=result.overall_confidence,
        field_confidence=result.field_confidence or {},
        warnings=warnings,
        extracted_at=datetime.now(UTC),
    )
    return result.data, metadata, validation


__all__ = ["ProviderError", "extract_invoice", "get_extraction_provider"]
