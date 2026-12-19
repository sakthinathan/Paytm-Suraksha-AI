"""Provider-independent AI service contracts and error types."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from app.services.invoices.providers.base import ExtractionResult


class AIUnavailableError(Exception):
    """Raised when a mandatory real AI capability is unavailable or misconfigured."""

    def __init__(self, message: str, *, code: str = "ai_unavailable") -> None:
        super().__init__(message)
        self.code = code


class AIConfigurationError(AIUnavailableError):
    """Raised when real AI provider configuration or API key validation fails."""

    def __init__(self, message: str, *, code: str = "ai_configuration_error") -> None:
        super().__init__(message, code=code)


@dataclass(frozen=True)
class AIStatus:
    mode: str  # "real" | "simulated"
    provider: str
    model: str
    available: bool
    status_label: str  # "READY" | "SIMULATED_DEMO" | "UNAVAILABLE"
    reason: str
    is_simulated: bool
    last_success_at: datetime | None = None
    last_error_at: datetime | None = None
    last_error: str | None = None
    fallback_enabled: bool = False
    fallback_provider: str | None = None
    fallback_model: str | None = None
    fallback_available: bool = False
    fallback_reason: str | None = None


@dataclass(frozen=True)
class StructuredAIResponse:
    data: dict[str, Any]
    provider: str
    model: str
    is_simulated: bool


class AIServiceProvider(Protocol):
    provider_name: str
    model_name: str
    is_simulated: bool

    def check_availability(self) -> tuple[bool, str]: ...

    def extract_invoice(self, content: bytes, content_type: str) -> ExtractionResult: ...

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        schema: dict[str, Any],
    ) -> StructuredAIResponse: ...
