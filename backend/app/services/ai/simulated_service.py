"""Explicit SIMULATED DEMO AI provider for local/CI demonstration only."""

from __future__ import annotations

from typing import Any

from app.services.ai.base import StructuredAIResponse
from app.services.invoices.providers.base import ExtractionResult
from app.services.invoices.providers.mock_provider import MockInvoiceProvider


class SimulatedDemoAIProvider:
    provider_name = "MOCK_PROVIDER"
    model_name = "simulated-demo-v1"
    is_simulated = True

    def __init__(self) -> None:
        self._mock_extractor = MockInvoiceProvider()

    def check_availability(self) -> tuple[bool, str]:
        return True, "Explicit SIMULATED DEMO MODE active (not real AI)."

    def extract_invoice(self, content: bytes, content_type: str) -> ExtractionResult:
        return self._mock_extractor.extract(content, content_type)

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        schema: dict[str, Any],
    ) -> StructuredAIResponse:
        del system_prompt, user_prompt, schema
        if schema_name == "restocking_ai_analysis":
            data: dict[str, Any] = {
                "pattern_summary": (
                    "SIMULATED: Synthetic supplier payment matches deterministic inventory restocking criteria."
                ),
                "reasoning": (
                    "SIMULATED: Generated from local demo fixture without invoking a live LLM. "
                    "Deterministic rules evaluated amount, category, and rolling frequency limits."
                ),
                "uncertainty_notes": [
                    "SIMULATED output: no real merchant sales velocity or supplier history was analyzed."
                ],
                "missing_context": [
                    "Live supplier delivery schedule and historical stock turnover."
                ],
            }
        else:
            data = {
                "relevance_summary": (
                    "SIMULATED: Product relevance summary generated from deterministic demo catalogue and quote snapshot."
                ),
                "coverage_highlights": [
                    "SIMULATED: Refer to the deterministic product coverage summary for illustrative scope."
                ],
                "key_exclusions": [
                    "SIMULATED: Standard demo exclusions apply; no real insurer underwriting exists."
                ],
                "ineligibility_reason": None,
                "missing_information": [
                    "Real insurer KYC, physical stock verification, and binding underwriting."
                ],
                "disclaimer": (
                    "SIMULATED DEMO ONLY · NON-BINDING: Not real AI underwriting, not an offer, and no coverage exists."
                ),
            }
        return StructuredAIResponse(
            data=data,
            provider=self.provider_name,
            model=self.model_name,
            is_simulated=True,
        )
