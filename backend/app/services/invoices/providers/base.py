from dataclasses import dataclass
from typing import Protocol

from app.schemas.invoices import InvoiceDocumentData


class ProviderError(Exception):
    """Safe provider error; never includes document contents or credentials."""

    def __init__(self, message: str, *, code: str = "provider_error") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ExtractionResult:
    data: InvoiceDocumentData
    provider: str
    model: str
    overall_confidence: float | None = None
    field_confidence: dict[str, float] | None = None
    warnings: list[str] | None = None


class InvoiceExtractionProvider(Protocol):
    def extract(self, content: bytes, content_type: str) -> ExtractionResult: ...
