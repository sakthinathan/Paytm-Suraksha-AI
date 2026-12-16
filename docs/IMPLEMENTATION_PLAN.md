# Development Implementation Plan

1. **Phase 1 — foundation (complete):** Vite/React/TypeScript frontend, FastAPI, settings and DB session, merchant migration/API, health check, onboarding/dashboard shell, setup docs, basic tests.
2. **Phase 2 — identity and consent (Task 002 complete):** Supabase Auth integration, authenticated merchant context, consent grant/revoke, audit events, tests that revoked consent blocks processing.
3. **Phase 3 — simulated event engine:** synthetic UPI events only, deterministic risk rules and frequency limits, dashboard event history.
4. **Phase 4 — invoice workflow:** private upload storage, OCR/LLM adapter behind interface, validated extraction schema, merchant review/confirmation.
5. **Phase 5 — illustrative catalogue and quote preview (Task 005 complete):** versioned demo stock/transit products, deterministic eligibility and Decimal indicative premium, saved/dismissed previews, frontend, audit and migration 0005. No real insurer, sale, checkout or policy issuance.
6. **Phase 6 — simulated policy lifecycle (Task 006 complete):** local mock-only adapter, explicit disclaimer confirmation, idempotent state transitions, append-only DEMO/SIMULATED policy history and cancellation. No checkout, payment collection, real issuance or coverage.
7. **Phase 7 — analytics and hardening (Task 007 controls implemented; CI verification pending):** structured request logs and IDs, health/readiness, environment guardrails, process-local API/auth throttles, optional protected metrics, database append-only triggers, npm lock repair, responsive browser checks, PostgreSQL 16 CI and screenshot artifacts. Local Chromium launch was blocked by the macOS sandbox; local PostgreSQL was unavailable. Review the Task 007 production-readiness report before merging.
8. **Phase 8 — deployment readiness (open):** require green PostgreSQL/browser CI; configure a non-owner DB runtime role, trusted shared ingress rate limits, managed secrets, private storage controls, backups/restore, retention/deletion and alerting; verify live Supabase services and legacy-merchant account linking. Keep payment and insurer integrations out of scope unless separately authorized.

Each phase should ship independently with tests and updated API/data docs. Do not proceed to real payments, premium collection, or policy issuance under this prototype scope.

## Task 002 completed scope

Supabase Auth client and FastAPI JWT verification; merchant identity/profile APIs; consent grant, current view, history, revoke and re-consent; audit log; local-only development identity; SQLite migration/backfill; backend and frontend tests. Payment-event and insurance workflows were added in later tasks.

## Task 003 completed scope

Synthetic `SIMULATOR` event generation, authenticated merchant-scoped event/history APIs, both-consent gate, deterministic versioned restocking rules, duplicate/frequency suppression, audit records, React simulator/history/result screens, and Alembic `0003_simulated_payment_events`. No live payments, credentials, premiums or insurance offers. Defaults (₹5,000, 2 per rolling day, 30-minute spacing) are experimental demo thresholds, not insurer-approved underwriting or regulatory requirements. On consent revocation, processing stops; prior synthetic events, results and audit history are retained.

## Task 004 — invoice upload and multimodal extraction

Completed scope: authenticated invoice upload/history/detail/file APIs; invoice consent and merchant-scoped authorization; signature/page/size validation; private local-dev and Supabase Storage adapters; mock and configurable OpenAI multimodal Responses providers; schema-validated extraction, deterministic reconciliation, versioned history, merchant review/confirmation/rejection, frontend screens, and Alembic 0004. Mock mode is explicit `MOCK_PROVIDER` and returns an empty template without reading document contents. No insurance product, eligibility, premium, offer, checkout, policy or payment integration is included.

Storage/provider controls: `INVOICE_STORAGE_PROVIDER=local|supabase`; local only in development/test. Production uses a private bucket (`INVOICE_STORAGE_BUCKET`), `SUPABASE_URL`, server-only `SUPABASE_SERVICE_ROLE_KEY`. AI defaults to mock; real extraction requires `INVOICE_EXTRACTION_PROVIDER=openai`, `OPENAI_API_KEY`, and `INVOICE_EXTRACTION_MODEL`. Limits default to 10 MB and 10 PDF pages. Consent revocation blocks future upload/process/content access/review while retaining private files, confirmed rows and audit history.

## Task 005 — insurance catalogue, eligibility and indicative quote

Completed scope: `0005_demo_insurance_catalogue` seeds two database-managed DEMO / ILLUSTRATIVE products with versioned terms, eligibility rules and premium configuration. API routes provide catalogue/detail, consent-gated restocking signal list, eligibility evaluation, quote preview, quote history/detail, save and dismiss. Decisions and quote previews snapshot the product terms, confirmed invoice/extraction version, rule version and calculation breakdown. Frontend provides catalogue/detail, confirmed-invoice selection, eligibility outcomes, quote breakdown and history.

Eligibility uses deterministic code only: active merchant, current product version, confirmed invoice, required confirmed fields, INR currency, supported purchase category, invoice age, configured sum-insured bounds and, for transit, a qualifying consented restocking signal. `NEEDS_REVIEW` is not eligible and no premium is calculated. Indicative pricing uses Decimal amounts, configured basis-point rates/adjustments, paise rounding, premium floor/cap and only explicitly configured taxes. The seeded products have no tax lines. All demo values are fictional and non-binding; no insurer approval, actual pricing, policy, checkout or payment is represented. Live PostgreSQL connectivity was not available; migration 0005 was validated on SQLite and PostgreSQL offline SQL generation.

## Task 006 — simulated policy lifecycle

Completed scope: authenticated, merchant-scoped mock continuation for eligible, saved and unexpired quotes; active invoice/insurance consent and conditional event consent gates; explicit confirmation with a recorded disclaimer version; mock-only deterministic reference; immutable quote/product snapshots; migration 0006 confirmation, policy and append-only event tables; status filtering, history, details, event timeline and cancellation in the frontend. State transitions are deterministic and responses always mark `simulation=true`, `is_real_policy=false`, and `coverage_is_active=false`. A simulated record expires after 30 days and transitions lazily on a later read. There is no real insurer connection, payment, checkout, policy issuance or coverage. Migration 0006 upgraded a fresh SQLite database to head and PostgreSQL offline SQL generation succeeded; live PostgreSQL is not configured in this workspace.


## Task 008 — end-to-end merchant demo journey

Completed scope:
- Idempotent synthetic demo-data seeder (`backend/app/demo_seed.py`, disabled when `APP_ENV=production`) seeding `Demo Kirana Mart [DEMO]`, 4 consents, 1 `SIMULATOR` payment event, 1 `POTENTIAL_RESTOCKING` signal, and 1 confirmed synthetic invoice.
- Complete 8-stage integration test (`backend/tests/test_demo_journey.py`) verifying consent gates, cross-merchant isolation, idempotency, invoice review/confirmation, deterministic `Decimal` quote snapshots, explicit disclaimer confirmation, simulated policy creation (`is_real_policy=false`, `coverage_is_active=false`), lifecycle history, and cancellation.
- Frontend 8-step `DemoWalkthrough` component (`frontend/src/components/DemoWalkthrough.tsx`) on the Overview screen with `DEMO / SIMULATED / NON-BINDING` banner, loading/error/progress states, and direct step navigation.
- Playwright E2E test (`frontend/e2e/demo-journey.spec.ts`) exercising the full 8-step journey at `390×844`, `768×1024`, and `1280×900` with controlled synthetic API mocks and screenshot capture (`task008-demo-{mobile,tablet,desktop}.png`).


## Task 009 — staging readiness, security closure and deployment runbook

Completed scope:
- Extended `Settings` validation (`backend/app/core/config.py`) so `APP_ENV=staging` enforces HTTPS `SUPABASE_URL`, PostgreSQL `DATABASE_URL`, and explicit HTTPS `CORS_ORIGINS` identically to `production`.
- Added `.env.staging.example` with safe placeholders, `backend/app/preflight.py` (`python -m app.preflight [--check-db]`) for secret-safe configuration/DB preflight checks, and `backend/scripts/staging_smoke_test.py` for deployed health/readiness/auth smoke verification.
- Added `backend/tests/test_security_readiness.py` verifying staging/production config rejection, `DEV_AUTH_ENABLED` rejection outside development, preflight secret redaction, smoke-test checks, upload size/content validation, invoice isolation & `no-store` headers, consent revocation, `429` rate limits, and `/health/ready` `503` behavior.
- Documented the prioritized 5-category blocker checklist, PostgreSQL non-owner runtime role permissions, migration/rollback, backup/restore drill, ingress limits, monitoring/alerting runbook, and verification status matrix in `docs/PRODUCTION_READINESS.md` and `README.md`.
