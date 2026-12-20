"""Schemas for AI status, restocking analysis, and protection explanation endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AIStatusRead(BaseModel):
    mode: str
    provider: str
    model: str
    available: bool
    status_label: str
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


class RestockingAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payment_event_id: uuid.UUID
    invoice_id: uuid.UUID | None = None


class RestockingAnalysisResponse(BaseModel):
    payment_event_id: uuid.UUID
    deterministic_decision: str
    rule_version: str
    pattern_summary: str
    reasoning: str
    uncertainty_notes: list[str]
    missing_context: list[str]
    ai_generated: bool
    is_simulated: bool
    provider: str
    model: str


class ProtectionExplanationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote_id: uuid.UUID


class ProtectionExplanationResponse(BaseModel):
    quote_id: uuid.UUID
    eligibility_status: str
    indicative_premium: str | None = None
    relevance_summary: str
    coverage_highlights: list[str]
    key_exclusions: list[str]
    ineligibility_reason: str | None = None
    missing_information: list[str]
    disclaimer: str
    ai_generated: bool
    is_simulated: bool
    provider: str
    model: str


class AssistantQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=2, max_length=1000)
    language: str = Field(default="en", pattern="^(en|ta|hi|kn|ml|te)$")


class AssistantCitation(BaseModel):
    doc_id: str
    title: str
    section: str
    version: str
    source_type: str


class AssistantAnswerResponse(BaseModel):
    answer: str
    grounded_facts: list[str]
    uncertainty_notes: list[str]
    suggested_next_steps: list[str]
    disclaimer: str
    ai_generated: bool
    is_simulated: bool
    provider: str
    model: str
    language: str = "en"
    abstained: bool = False
    citations: list[AssistantCitation] = Field(default_factory=list)
    untranslated_terms: list[str] = Field(default_factory=list)
