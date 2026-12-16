# Production Readiness Audit — Tasks 001–006

Audit branch: `feature/production-readiness-mobile-audit`  
Scope: production controls and responsive experience before Task 007. This review does not authorize payment collection, insurance issuance, or insurer integrations.

## Summary of controls added

- Production startup now rejects SQLite, non-HTTPS Supabase URLs, wildcard/non-HTTPS CORS origins, local invoice storage, invalid environment/log/storage settings, and invalid extraction limits. Production deployments must explicitly configure PostgreSQL, HTTPS origins, Supabase JWT verification, and private Supabase Storage.
- JWT JWKS clients are cached per issuer with a five-minute key-set lifetime instead of being recreated on every request.
- HTTP request logs are JSON and include request ID, method, path, status, duration, and sanitized error type. Query strings, request bodies, authorization headers, and invoice data are excluded. Responses include request IDs and browser security headers; HSTS is enabled in production. Liveness and database readiness endpoints are available at `/health/live` and `/health/ready`; `/health` remains compatible. API documentation routes are disabled in production.
- Invoice multipart uploads require `Content-Length` and reject bodies beyond the configured file limit plus multipart overhead before parsing/spooling. The ingress proxy must enforce the same or a smaller request-body limit.
- Mobile/tablet navigation uses an accessible slide-in drawer through 960 px, touch-sized controls, and a single-column narrow layout. Desktop navigation remains fixed at wider widths.
- GitHub Actions now runs backend lint, PostgreSQL 16 migrations, backend tests, frontend build/tests, and a production dependency audit.

## Audit findings and remaining gaps

| Area | Finding / current control | Status |
| --- | --- | --- |
| Authentication | Supabase JWT signature, issuer, audience, expiry, and UUID subject are validated. Development identity is limited to `APP_ENV=development`. | Controls in place; production Supabase issuer/key rotation not exercised here. |
| Authorization / isolation | Authenticated user resolves to one merchant; route lookups scope records through that merchant. Cross-merchant tests cover profile, invoice, event, quote, and simulated-policy reads/actions in the existing suite. | Application-level scope verified; add PostgreSQL RLS before any client-side database access. |
| Consent | Writes and sensitive processing routes gate on the relevant consent. Retained history/list metadata remains available after revocation where documented; content reads and processing remain gated. Blocked processing attempts are audited. | In place for current flows; review any future route against its purpose-specific consent. |
| Transactions / constraints | SQLAlchemy transactions and row locks protect merchant-scoped state transitions; migrations add uniqueness/FK/index controls for idempotency and related records. | Existing tests and SQLite migrations pass; full PostgreSQL migration execution runs in CI and is not verified locally. |
| Idempotency | Invoice process, quote preview, confirmation, and simulated lifecycle use explicit idempotency/state constraints. | In place for supported operations; no shared distributed idempotency store. |
| Audit trails | Consent, event evaluation, invoice actions, quote decisions, and policy lifecycle events have audit/history records. Simulated policy lifecycle records use ordered event sequence numbers. | Application records exist; production DB role should deny update/delete on append-only audit/event tables. |
| Upload/storage | Signature/content validation, size/page limits, private local-only development storage, private Supabase bucket verification, service-role backend use, consent/merchant scoped downloads, and no-store responses. | Controls in place; production proxy limits, malware scanning/quarantine, retention/deletion policy, and Supabase bucket policy review remain deployment work. |
| Secrets/config | Secrets are read from environment and service-role/OpenAI keys are not sent to the frontend. Production config now fails fast on unsafe deployment defaults. | Use a managed secret store and rotation in deployment; no production secret manager is wired in this repository. |
| Logging/health | Structured logs, request IDs, security headers, liveness and DB readiness checks. | Added; export/retention/alerting and error monitoring remain deployment work. |
| Abuse resistance | Upload bounds exist; login and general API request rate limits are not implemented. | Production blocker before public exposure. Add gateway/app rate limiting and abuse monitoring. |
| Legacy identity | Phase 1 merchant rows are retained but not automatically linked to verified Supabase identities. | Account-linking migration/workflow required before onboarding those records. |
| Dependencies | Frontend offline audit found no vulnerabilities on this installed lockfile. Direct `latest` ranges remain in package metadata. | Pin direct package versions and use automated update review before release. |
| Real integrations | OpenAI extraction, Supabase Auth/Storage against a live project, production ingress, and external insurer/payment integrations were not exercised. | Insurer/payment integrations remain explicitly out of scope. |

## Mobile responsiveness audit

Browser review performed at 390×844 phone, 768×1024 tablet, and 1280×900 desktop viewports. Main dashboard content was visually inspected; mobile navigation was opened and closed and navigation to invoice upload was exercised in the automated UI test. Narrow/tablet widths now use the same drawer navigation, while the desktop sidebar remains fixed.

| Screen | Responsive treatment | Review |
| --- | --- | --- |
| Dashboard | Single-column cards at phone width; compact top bar and slide-in navigation | Phone and desktop screenshots inspected in the browser; tablet menu breakpoint adjusted. |
| Invoice upload/review/history | Narrow grids, wrapping, scrollable history/table containers, 44 px controls and 16 px form text | CSS and component structure audited; manual upload/review at all widths not exercised. |
| Product catalogue/quote preview/history | Single-column product cards and wrapping quote rows/tabs | CSS and component structure audited; manual quote creation at all widths not exercised. |
| Simulated policy history/details | One-column review and event layouts; stacked status/actions at narrow widths | CSS and existing component tests reviewed; manual policy lifecycle at all widths not exercised. |
| Profile, consent, event screens | Narrow forms/cards and single-column layouts; drawer supports all destinations | CSS audit and menu test; manual field-by-field test at each width not exercised. |

Known remaining mobile work: replace legacy hand-compressed CSS with component-scoped styles, add true browser visual regression tests, and manually test long invoice rows/dialogs with representative production data. No PWA was added because offline storage of merchant/invoice data would introduce unnecessary sensitive-data risk for this architecture.

## Automated test report

Commands executed locally from the repository root unless specified:

| Command | Result |
| --- | --- |
| `cd backend && .venv/bin/ruff check --fix app migrations tests && .venv/bin/ruff format app migrations tests && .venv/bin/ruff check app migrations tests` | Passed; Ruff reported all checks passed. |
| `cd backend && .venv/bin/pytest -q` | **51 passed, 1 skipped, 1 warning**. PostgreSQL integration test skipped because `TEST_POSTGRES_URL` is unset. Warning: Starlette deprecation for httpx TestClient integration. |
| `cd backend && .venv/bin/alembic upgrade head` | Passed against local SQLite; current head `0006_simulated_policy_lifecycle`. |
| `cd frontend && npm run build` | Passed (TypeScript and Vite production build). |
| `cd frontend && npm test -- --reporter=dot` | **7 test files passed, 24 tests passed**, including mobile navigation. |
| `cd frontend && npm audit --offline` | Passed; 0 vulnerabilities reported from the installed lockfile/cache. |
| `cd backend && TEST_POSTGRES_URL=... .venv/bin/pytest -q tests/test_postgres_integration.py` | Not run locally: Docker daemon and PostgreSQL binaries/server are unavailable. GitHub Actions provisions PostgreSQL 16, applies all migrations, and runs this integration test. CI result is pending PR execution. |

The PostgreSQL smoke test covers real database auth, consent persistence, and merchant isolation. Invoice, quote, and simulated-policy test suites currently execute against SQLite in the local test fixtures; expanding those workflows to run against PostgreSQL remains an explicit follow-up. Do not treat offline PostgreSQL SQL compilation as a substitute for a live run.

## Production blockers before public deployment

1. Run and record successful PostgreSQL 16 CI results for the complete migration chain; expand PostgreSQL integration coverage to invoice, quote, and simulated-policy flows.
2. Configure and verify live Supabase Auth and private Storage, deployment HTTPS/CORS/proxy body limits, managed secrets/rotation, backup/restore, retention/deletion, and production database least-privilege roles/RLS.
3. Add API/login rate limiting, operational alerting, error reporting, and an append-only database permission policy for audit/lifecycle records.
4. Decide and implement verified identity linkage for retained legacy merchant rows.
5. Pin frontend direct dependencies and add a maintained dependency update process.
6. Complete manual visual verification for invoice review, catalogue/quotes, and policy history at all three breakpoints, and publish image files with the PR before calling the screenshot deliverable complete.

No payment collection, checkout, premium collection, real policy issuance, active coverage, or insurer integration has been added.
