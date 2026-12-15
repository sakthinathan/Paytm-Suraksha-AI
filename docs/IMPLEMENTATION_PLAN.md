# Development Implementation Plan

1. **Phase 1 — foundation (complete):** Vite/React/TypeScript frontend, FastAPI, settings and DB session, merchant migration/API, health check, onboarding/dashboard shell, setup docs, basic tests.
2. **Phase 2 — identity and consent (Task 002 complete):** Supabase Auth integration, authenticated merchant context, consent grant/revoke, audit events, tests that revoked consent blocks processing.
3. **Phase 3 — simulated event engine:** synthetic UPI events only, deterministic risk rules and frequency limits, dashboard event history.
4. **Phase 4 — invoice workflow:** private upload storage, OCR/LLM adapter behind interface, validated extraction schema, merchant review/confirmation.
5. **Phase 5 — products and offers:** sample product catalogue, deterministic eligibility/premium rules, approved-content multilingual explanation, coverage disclosures.
6. **Phase 6 — simulated checkout and policy:** mock insurer adapter, idempotent state transitions, DEMO/SIMULATED policy history.
7. **Phase 7 — analytics and hardening:** admin aggregates, API/component/contract tests, accessibility, rate limits, observability, RLS review and demo rehearsal.

Each phase should ship independently with tests and updated API/data docs. Do not proceed to real payments, premium collection, or policy issuance under this prototype scope.

## Task 002 completed scope

Supabase Auth client and FastAPI JWT verification; merchant identity/profile APIs; consent grant, current view, history, revoke and re-consent; audit log; local-only development identity; SQLite migration/backfill; backend and frontend tests. Payment events and insurance offers remain future phases.

## Task 003 completed scope

Synthetic `SIMULATOR` event generation, authenticated merchant-scoped event/history APIs, both-consent gate, deterministic versioned restocking rules, duplicate/frequency suppression, audit records, React simulator/history/result screens, and Alembic `0003_simulated_payment_events`. No live payments, credentials, premiums or insurance offers. Defaults (₹5,000, 2 per rolling day, 30-minute spacing) are experimental demo thresholds, not insurer-approved underwriting or regulatory requirements. On consent revocation, processing stops; prior synthetic events, results and audit history are retained.
