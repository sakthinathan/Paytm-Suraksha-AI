from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.schemas.invoices import InvoiceDocumentData


@dataclass(frozen=True)
class ExtractionAttemptRecord:
    provider: str
    model: str
    attempt_number: int
    is_fallback: bool
    started_at: datetime
    completed_at: datetime
    status: str  # "SUCCESS" | "FAILED" | "SKIPPED"
    validation_status: str  # "PASSED" | "FAILED" | "SKIPPED"
    error_category: str | None = None
    response_id: str | None = None
    consent_text_version: str | None = None


class ProviderError(Exception):
    """Safe provider error; never includes document contents or credentials."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        response_id: str | None = None,
        attempts: tuple[ExtractionAttemptRecord, ...] = (),
    ) -> None:
        super().__init__(message)
        self.code = code
        self.response_id = response_id
        self.attempts = attempts


@dataclass(frozen=True)
class ExtractionResult:
    data: InvoiceDocumentData
    provider: str
    model: str
    overall_confidence: float | None = None
    field_confidence: dict[str, float] | None = None
    warnings: list[str] | None = None
    primary_provider: str | None = None
    fallback_used: bool = False
    response_id: str | None = None
    attempts: tuple[ExtractionAttemptRecord, ...] = ()


CommonInvoiceExtractionResult = ExtractionResult


class InvoiceExtractionProvider(Protocol):
    def extract(self, content: bytes, content_type: str) -> ExtractionResult: ...
