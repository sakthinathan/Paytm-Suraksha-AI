# AI Architecture — Paytm Suraksha AI (Task 010)

## Overview

Paytm Suraksha AI separates **AI-generated intelligence**, **deterministic business rules**, and **explicit simulated demo mode**:

1. **Provider-Independent AI Core (`backend/app/services/ai/`)**:
   - `base.py`: `AIServiceProvider` protocol, `AIStatus`, `StructuredAIResponse`, `AIUnavailableError`, and `AIConfigurationError`.
   - `openai_service.py`: `OpenAIAIProvider` calling the OpenAI Responses API (`https://api.openai.com/v1/responses`) for multimodal invoice extraction and strict JSON-schema structured reasoning, with API-key format validation, bounded retries, timeouts, and secret-safe error logging.
   - `simulated_service.py`: `SimulatedDemoAIProvider`, enabled only in explicit `SIMULATED` demo mode (forbidden in `production`), clearly marking all outputs `SIMULATED`.
   - `service.py`: `AIService` orchestrator tracking `last_success_at`, `last_error_at`, and `last_error`.

2. **Real AI Mode vs. Simulated Demo Mode**:
   - **Real AI Mode (`AI_MODE=real`, or `auto` in `staging`/`production`, or `INVOICE_EXTRACTION_PROVIDER=openai`)**:
     - Requires valid `OPENAI_API_KEY` and `INVOICE_EXTRACTION_MODEL`.
     - Never silently falls back to mock/simulated AI when unavailable or failing; returns `502`/`503` and marks invoice processing `FAILED` without fabricating data.
     - Non-AI features (account profile, consent management, saved history) remain accessible.
   - **Simulated Demo Mode (`AI_MODE=simulated`, or `auto` in `development`/`test` with `mock`)**:
     - Explicitly labeled `SIMULATED DEMO MODE` (`MOCK_PROVIDER`, `is_simulated=true`). Forbidden in `production`.

3. **Essential AI Capabilities & Boundaries**:
   - **Multimodal Invoice Intelligence**: Extracts supplier, header, line items, and taxes into Pydantic-validated `InvoiceDocumentData`, reconciled deterministically with `Decimal`, requiring human review and explicit confirmation.
   - **Intelligent Restocking Analysis (`POST /api/v1/ai/restocking-analysis`)**: Explains synthetic payment & confirmed invoice patterns, uncertainty, and missing context without overriding deterministic restocking rules, rate limits, or consent gates.
   - **AI-Powered Protection Explanation (`POST /api/v1/ai/protection-explanation`)**: Summarizes relevance, coverage, exclusions, ineligibility, and missing info strictly from deterministic eligibility & quote snapshots. Never invents coverage, eligibility, or premiums.
   - **Merchant & Consumer AI Assistants (`POST /api/v1/ai/merchant-assistant`, `POST /api/v1/ai/consumer-assistant`)**: Context-grounded assistants with prompt-injection guardrails, consent enforcement, and strict merchant/consumer data isolation.
   - **Admin Operational AI Summary (`POST /api/v1/admin/ai-summary`)**: Summarizes aggregated operational counts and AI telemetry (`request_count`, `success_count`, `failure_count`, `avg_latency_ms`) without sending PII, invoice contents, or secrets.
