from app.schemas.invoices import InvoiceDocumentData
from app.services.invoices.providers.base import ExtractionResult


class MockInvoiceProvider:
    def extract(self, content: bytes, content_type: str) -> ExtractionResult:
        del content, content_type
        return ExtractionResult(
            data=InvoiceDocumentData(),
            provider="MOCK_PROVIDER",
            model="empty-review-template-v1",
            overall_confidence=None,
            field_confidence={},
            warnings=[
                "Mock mode does not read document contents. Enter invoice values manually before confirmation."
            ],
        )
