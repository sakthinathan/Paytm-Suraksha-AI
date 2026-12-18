"""Central AI service orchestrator with readiness tracking and strict mode separation."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from threading import Lock
from typing import Any

from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.services.ai.base import (
    AIServiceProvider,
    AIStatus,
    AIUnavailableError,
    StructuredAIResponse,
)
from app.services.ai.openai_service import OpenAIAIProvider
from app.services.ai.simulated_service import SimulatedDemoAIProvider
from app.services.invoices.providers.base import ExtractionResult

logger = logging.getLogger(__name__)


class RestockingAnalysisPayload(BaseModel):
    pattern_summary: str
    reasoning: str
    uncertainty_notes: list[str]
    missing_context: list[str]


class ProtectionExplanationPayload(BaseModel):
    relevance_summary: str
    coverage_highlights: list[str]
    key_exclusions: list[str]
    ineligibility_reason: str | None = None
    missing_information: list[str]
    disclaimer: str


class _AIStatusTracker:
    def __init__(self) -> None:
        self._lock = Lock()
        self.last_success_at: datetime | None = None
        self.last_error_at: datetime | None = None
        self.last_error: str | None = None

    def record_success(self) -> None:
        with self._lock:
            self.last_success_at = datetime.now(UTC)
            self.last_error = None

    def record_error(self, message: str) -> None:
        with self._lock:
            self.last_error_at = datetime.now(UTC)
            self.last_error = message[:240]

    def reset(self) -> None:
        with self._lock:
            self.last_success_at = None
            self.last_error_at = None
            self.last_error = None


_tracker = _AIStatusTracker()


def _strict_json_schema(model_cls: type[BaseModel]) -> dict[str, Any]:
    schema = model_cls.model_json_schema()

    def normalize(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" and isinstance(node.get("properties"), dict):
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            node.pop("default", None)
            node.pop("title", None)
            for child in node.values():
                normalize(child)
        elif isinstance(node, list):
            for child in node:
                normalize(child)

    normalize(schema)
    return schema


class AIService:
    def __init__(self, settings: Settings | None = None, provider: AIServiceProvider | None = None):
        self.settings = settings or get_settings()
        self.mode = self.settings.resolved_ai_mode
        if provider is not None:
            self.provider: AIServiceProvider = provider
        elif self.mode == "real":
            self.provider = OpenAIAIProvider(self.settings)
        else:
            self.provider = SimulatedDemoAIProvider()

    def get_status(self) -> AIStatus:
        available, reason = self.provider.check_availability()
        if self.provider.is_simulated:
            label = "SIMULATED_DEMO"
        elif available:
            label = "READY"
        else:
            label = "UNAVAILABLE"
        return AIStatus(
            mode="simulated" if self.provider.is_simulated else "real",
            provider=self.provider.provider_name,
            model=self.provider.model_name,
            available=available,
            status_label=label,
            reason=reason,
            is_simulated=self.provider.is_simulated,
            last_success_at=_tracker.last_success_at,
            last_error_at=_tracker.last_error_at,
            last_error=_tracker.last_error,
        )

    def extract_invoice(self, content: bytes, content_type: str) -> ExtractionResult:
        try:
            result = self.provider.extract_invoice(content, content_type)
            _tracker.record_success()
            return result
        except Exception as exc:
            _tracker.record_error(str(exc))
            logger.warning("ai_invoice_extraction_failed", extra={"error_type": type(exc).__name__})
            raise

    def analyze_restocking(self, context: dict[str, Any]) -> tuple[RestockingAnalysisPayload, StructuredAIResponse]:
        schema = _strict_json_schema(RestockingAnalysisPayload)
        system_prompt = (
            "You are an assistant for Paytm Suraksha AI (a hackathon prototype). "
            "Analyze the provided synthetic payment event, deterministic restocking rule decision, "
            "and optional confirmed invoice summary. Explain why a restocking pattern may or may not exist, "
            "explicitly highlight uncertainty and missing context, and never override deterministic rules or invent facts."
        )
        user_prompt = f"Merchant restocking context JSON:\n{context}"
        try:
            raw = self.provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema_name="restocking_ai_analysis",
                schema=schema,
            )
            validated = RestockingAnalysisPayload.model_validate(raw.data)
            _tracker.record_success()
            return validated, raw
        except AIUnavailableError:
            raise
        except Exception as exc:
            _tracker.record_error(str(exc))
            logger.warning("ai_restocking_analysis_failed", extra={"error_type": type(exc).__name__})
            raise AIUnavailableError("AI restocking analysis could not be completed.") from exc

    def explain_protection(self, context: dict[str, Any]) -> tuple[ProtectionExplanationPayload, StructuredAIResponse]:
        schema = _strict_json_schema(ProtectionExplanationPayload)
        system_prompt = (
            "You are an assistant for Paytm Suraksha AI (a hackathon prototype). "
            "Explain the provided demo insurance product, deterministic eligibility result, and indicative quote "
            "in clear merchant-friendly language. Strictly use only the provided facts. Never invent coverage, "
            "eligibility, premium amounts, or insurer approval, and always include a non-binding demo disclaimer."
        )
        user_prompt = f"Protection quote context JSON:\n{context}"
        try:
            raw = self.provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema_name="protection_ai_explanation",
                schema=schema,
            )
            validated = ProtectionExplanationPayload.model_validate(raw.data)
            _tracker.record_success()
            return validated, raw
        except AIUnavailableError:
            raise
        except Exception as exc:
            _tracker.record_error(str(exc))
            logger.warning("ai_protection_explanation_failed", extra={"error_type": type(exc).__name__})
            raise AIUnavailableError("AI protection explanation could not be completed.") from exc


def reset_ai_tracker() -> None:
    _tracker.reset()
