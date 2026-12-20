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
        del system_prompt, schema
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
        if schema_name == "merchant_assistant_response":
            lang_prefix = {
                "ta": "[தமிழ் · SIMULATED] ",
                "hi": "[हिन्दी · SIMULATED] ",
                "kn": "[ಕನ್ನಡ · SIMULATED] ",
                "ml": "[മലയാളം · SIMULATED] ",
                "te": "[తెలుగు · SIMULATED] ",
            }
            prefix = "SIMULATED: "
            for code, tag in lang_prefix.items():
                if f"({code})" in user_prompt:
                    prefix = tag
                    break
            data = {
                "answer": (
                    f"{prefix}Based on your consented demo merchant context and retrieved prototype "
                    "catalogue documentation, your restocking signals, confirmed invoices, and indicative "
                    "quotes are governed by deterministic rules and human confirmation."
                ),
                "grounded_facts": [
                    "SIMULATED: Uses only your authenticated merchant profile, consented events, and approved demo catalogue."
                ],
                "uncertainty_notes": [
                    "SIMULATED output: generated locally without calling a live LLM provider."
                ],
                "suggested_next_steps": [
                    "Review your consent toggles, confirm any extracted invoice fields, and inspect indicative quotes."
                ],
                "disclaimer": (
                    "SIMULATED DEMO ONLY · NON-BINDING: Illustrative guidance only; no real insurance advice or coverage."
                ),
            }
        elif schema_name == "consumer_assistant_response":
            data = {
                "answer": (
                    "SIMULATED: Consumer protection education explains terminology such as sum insured, "
                    "exclusions, and indicative quotes. Full consumer insurance products are scoped for Phase 2."
                ),
                "grounded_facts": [
                    "SIMULATED: Current MVP focuses on illustrative Merchant Stock and Goods-in-Transit concepts."
                ],
                "uncertainty_notes": [
                    "SIMULATED output: generated from local demo fixtures."
                ],
                "suggested_next_steps": [
                    "Explore Protection Education or review your Consumer Consent preferences."
                ],
                "disclaimer": (
                    "SIMULATED DEMO ONLY · NON-BINDING: No consumer insurance policies are currently offered."
                ),
            }
        elif schema_name == "admin_operational_summary":
            data = {
                "operational_summary": (
                    "SIMULATED: Platform services are operating in explicit SIMULATED DEMO MODE using aggregated metrics."
                ),
                "key_observations": [
                    "SIMULATED: All metrics shown distinguish synthetic demo records from live operational telemetry."
                ],
                "recommended_checks": [
                    "Verify PostgreSQL readiness, AI provider configuration, and append-only audit log integrity."
                ],
                "disclaimer": (
                    "SIMULATED AI SUMMARY: Generated from aggregated counts without personal or invoice contents."
                ),
            }
        return StructuredAIResponse(
            data=data,
            provider=self.provider_name,
            model=self.model_name,
            is_simulated=True,
        )
