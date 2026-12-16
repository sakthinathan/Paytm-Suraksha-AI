import base64
import time
from typing import Any

import httpx

from app.core.config import Settings
from app.schemas.invoices import InvoiceDocumentData
from app.services.invoices.providers.base import ExtractionResult, ProviderError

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
                                "preserve the text exactly. Return the requested JSON object."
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
                    raise ProviderError(last_error)
                if response.is_error:
                    raise ProviderError(
                        f"provider rejected the extraction request (HTTP {response.status_code})"
                    )
                body = response.json()
                output_text = body.get("output_text") or self._output_text(body)
                if not output_text:
                    raise ProviderError("provider returned no structured extraction result")
                try:
                    data = InvoiceDocumentData.model_validate_json(output_text)
                except Exception as exc:
                    raise ProviderError(
                        "provider returned invalid structured extraction data"
                    ) from exc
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
                    raise ProviderError(last_error) from exc
            except httpx.TransportError as exc:
                last_error = "provider connection failed"
                if attempt >= self.retries:
                    raise ProviderError(last_error) from exc
            if attempt < self.retries:
                time.sleep(min(0.25 * (2**attempt), 2))
        raise ProviderError(last_error)

    @staticmethod
    def _output_text(body: dict[str, Any]) -> str | None:
        for item in body.get("output", []):
            if item.get("type") != "message":
                continue
            for part in item.get("content", []):
                if part.get("type") == "output_text":
                    return part.get("text")
                if part.get("type") == "refusal":
                    raise ProviderError("provider could not extract this document")
        return None
