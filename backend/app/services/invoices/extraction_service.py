from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.schemas.invoices import ExtractionMetadata, InvoiceDocumentData, InvoiceValidation
from app.services.invoices.providers.base import (
    ExtractionResult,
    InvoiceExtractionProvider,
    ProviderError,
)
from app.services.invoices.providers.mock_provider import MockInvoiceProvider
from app.services.invoices.providers.multimodal_provider import OpenAIMultimodalProvider
from app.services.invoices.validation import validate_invoice


def get_extraction_provider(settings: Settings | None = None) -> InvoiceExtractionProvider:
    settings = settings or get_settings()
    if settings.invoice_extraction_provider == "openai":
        return OpenAIMultimodalProvider(settings)
    return MockInvoiceProvider()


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
