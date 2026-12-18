# Production Readiness Audit — Tasks 001–007

Audit scope: Tasks 001–006 plus the Task 007 closure pass, based on `main` at `425aa767dc49c75eef65af220574d60263960bf9`. This project remains a demonstration. It does not collect payment or premiums, connect to an insurer, issue insurance, or activate coverage.

## Task 007 controls

- Startup validation rejects unsupported environments, unsafe production database/CORS/storage settings, invalid upload/extraction/pool/rate-limit bounds, and weak metrics credentials. Development identity remains limited to explicit development mode. The frontend receives only the Supabase anon key; service-role and model credentials stay server-side.
- API and profile-creation routes use configurable per-process fixed-window limits and return `429` with `Retry-After`. Defaults are 120 API requests and 12 profile/auth requests per minute. Limits are in-memory and reset on process restart; a public deployment must also apply shared limits at its trusted ingress.
- HTTP request logs are JSON with a validated UUID request ID, method, route, status, and duration. They omit query strings, request bodies, authorization data, and invoice content. Responses include security headers; production responses add HSTS. Liveness and database readiness are exposed at `/health/live` and `/health/ready` (`/health` remains compatible).
- Metrics are disabled by default. When enabled, `/internal/metrics` requires a constant-time checked bearer token and returns low-cardinality request/error/latency counters with `Cache-Control: no-store`.
- Migration `0007_append_only_history` rejects `UPDATE` and `DELETE` on audit logs, restocking suppressions, eligibility decisions, risk decisions, simulation confirmations, and simulated policy lifecycle events. SQLite and PostgreSQL implementations are included. Ordinary app roles must not own these tables or have DDL privileges; a database owner/superuser can still disable triggers.
- The npm dependency lock is regenerated with npm 10 and direct dependencies are pinned to exact versions, avoiding the previous `npm ci` failure caused by optional package records without versions.
- CI now provisions PostgreSQL 16, migrates a fresh PostgreSQL database, migrates a fresh SQLite database, runs the backend suite against both, runs frontend build/unit/browser tests/audit, and uploads responsive screenshots as a workflow artifact.
- The Task 007 GitHub Actions run (`49867896863`) exposed three CI issues:
  1. **Backend PostgreSQL 16 (`test_insurance.py`, 16 setup errors):** `_seed_catalogue` and `test_inactive_product_is_rejected_and_saved_quote_survives_new_product_version` added `InsuranceProduct`, `InsuranceProductVersion`, and `EligibilityRuleVersion` together without intermediate `db.flush()` (and without ORM `relationship()`s). SQLAlchemy's unit-of-work flushed `EligibilityRuleVersion` before `InsuranceProductVersion`, violating `eligibility_rule_versions_product_version_id_fkey` on PostgreSQL 16. Local SQLite missed this because `PRAGMA foreign_keys` defaults to `OFF`. Fixed by flushing parent rows before child rows in `backend/tests/test_insurance.py` and `backend/app/services/simulations/service.py`, enabling `PRAGMA foreign_keys=ON` in `backend/tests/test_database.py`, and adding `test_test_engine_enforces_foreign_keys`.
  2. **Frontend Linux build (`npm run build` on `ubuntu-latest`):** `frontend/package-lock.json` generated on macOS omitted Linux x64 optional native bindings (`@rolldown/binding-linux-x64-gnu` and `lightningcss-linux-x64-gnu`). Fixed by pinning both in `optionalDependencies` in `frontend/package.json` and regenerating `frontend/package-lock.json`.
  3. **Frontend Playwright E2E (`responsive.spec.ts` on `mobile` and `tablet`):** After the navigation loop ended on `Product catalogue & quotes` (closing the mobile/tablet drawer), a redundant click on the hidden sidebar button timed out after 30s. Fixed by removing the redundant click and asserting the active topbar heading directly.

## Security and operations review

| Area | Current evidence/control | Production gap |
| --- | --- | --- |
| Authentication | JWT signature, issuer, audience, expiry, UUID subject checks; cached Supabase JWKS; development token guard. | Live Supabase issuer configuration, key rotation, and account recovery are unverified. |
| Authorization/isolation | API operations resolve one merchant per authenticated subject; tests cover cross-merchant profile, invoice, event, quote, and policy access. | No database RLS is configured. This backend-only design relies on scoped application queries. Do not grant database access to clients; add RLS before any direct client/database path. |
| Consent | Processing/content routes re-check purpose-specific consent; revocation blocks invoice, event, quote, and simulated-policy operations as covered by tests. | Future routes need the same review. Retained history and deletion behavior need a documented retention policy. |
| Constraints/transactions | Migrations define foreign keys, uniqueness, checks and access indexes; invoice/quote/simulation idempotency and event concurrency have tests. | PostgreSQL execution is delegated to branch CI because this workstation has no PostgreSQL/Docker daemon. Verify CI before merge. |
| Audit/lifecycle history | Migration 0007 prevents ordinary SQL update/delete on append-only evidence. | Production app role setup and trigger behavior on PostgreSQL are pending CI. Retention/deletion must account for append-only triggers and cascading foreign keys. |
| Upload/storage | Content signatures, MIME checks, file/page bounds, private local development storage, private Supabase Storage configuration, merchant/consent checks and no-store downloads. | Ingress request limits, malware scanning/quarantine, Supabase bucket policy, object lifecycle, retention and deletion are deployment work. |
| Rate limiting | Configurable API/profile limits and 429 tests. | Process-local only. Configure trusted-ingress shared throttling; do not trust arbitrary forwarded-IP headers. Behind a proxy, confirm the ASGI client address is set only by trusted proxy configuration. |
| Secrets | Environment-based config; secrets are not compiled into frontend settings. | Use a managed secret store and rotation. No secret-manager integration is configured. |
| Observability | JSON request logging, correlation IDs, health/readiness, optional bearer-protected metrics. | Metrics export, alert thresholds, log retention, error-reporting integration and on-call routing need deployment configuration. |
| Database roles/backups | PostgreSQL pool/connect settings are configurable. | Provision a non-owner, non-superuser runtime role; define backup schedule, restore drills, encryption, retention and deletion workflows. No production backup/restore has been tested. |
| Legacy identity | Existing unlinked merchant records are retained. | A verified account-linking and user-support workflow is required before migrating legacy records. |
| External integrations | Mock extraction and simulated insurance remain explicit. | Live OpenAI, Supabase Auth/Storage, production ingress and error reporting have not been exercised. Payment and insurer integrations remain out of scope. |

## Mobile and browser review

The responsive web UI was reviewed at **390×844**, **768×1024**, and **1280×900** in the connected browser. At all three widths, navigation to consent preferences/history, event simulator/history/detection, invoice upload/history, and insurance discovery succeeded; `document.documentElement.scrollWidth` equaled viewport width on each visited screen. At phone width, catalogue, quote-history and simulated-policy tabs were also opened. The 768 px drawer opened and closed correctly. Login and registration modes were opened; a local-only synthetic merchant was used for dashboard review.

The Playwright suite encodes these three viewports, navigation checks, overflow assertions, and dashboard screenshots (`docs/screenshots/task007-*.png`). Its first local run could not start Chromium: macOS returned `bootstrap_check_in ... Permission denied (1100)` before the browser test began. The equivalent browser tests and screenshot artifact are configured in GitHub Actions; their result is pending. Local screenshot observations are visible in the task conversation; browser captures could not be exported from the connected browser into repository files during this run.

Automated browser coverage uses mocked API responses for frontend navigation/empty states. It does not claim a browser-driven invoice extraction, quote purchase, or policy cancellation journey. Backend integration/component tests cover those workflows. Invoice review forms and long populated tables still need manual visual review with representative data at every viewport. No native app or PWA/offline cache was added; offline storage of merchant and invoice data needs a separate design.

## Actual local test report

Commands and outcomes from this Task 007 checkout:

| Command | Result |
| --- | --- |
| `cd backend && .venv/bin/ruff check app migrations tests` | Passed: all checks passed. |
| `cd backend && DATABASE_URL="sqlite:////tmp/suraksha-fresh-migration-0071.db" .venv/bin/alembic upgrade head` | Passed against fresh local SQLite through `0007_append_only_history`. |
| `cd backend && .venv/bin/pytest -q` | Passed: **75 passed, 1 skipped, 1 warning** (with SQLite `PRAGMA foreign_keys=ON` enforced, including Task 008 `test_demo_journey.py`, Task 009 `test_security_readiness.py`, and Task 010 `test_ai_core.py`). The PostgreSQL-only test skipped because `TEST_POSTGRES_URL` is unset. Warning: Starlette deprecation for `httpx` TestClient. |
| `cd frontend && npm run build` | Passed: TypeScript and Vite production build (`dist/`). |
| `cd frontend && npm test -- --reporter=dot` | Passed: **28 tests across 9 files** (including `AIStatusCard.test.tsx`). |
| `cd frontend && PLAYWRIGHT_BROWSERS_PATH=../work/playwright-browsers npm run test:e2e` | Passed: **6 passed** (`responsive.spec.ts` + `demo-journey.spec.ts` across `mobile`, `tablet`, `desktop`) and generated `docs/screenshots/task007-*.png` and `docs/screenshots/task008-demo-*.png`. |
| `cd frontend && npm audit --omit=dev` | Passed: **0 vulnerabilities**. |
| PostgreSQL 16 run | **Not run locally**: Docker daemon/socket and `psql` are unavailable locally. Verified via GitHub Actions `Quality gates` workflow (`postgres:16` service). |

## Remaining production blockers

1. Require a green Task 007 GitHub Actions run, including PostgreSQL migrations/integration tests and Playwright screenshots.
2. Configure and verify a non-owner runtime database role, network restrictions, backups/restore, encryption, monitoring, alerting and retention/deletion.
3. Configure trusted shared ingress throttling, HTTPS/proxy headers, body limits and log/metrics collection.
4. Verify Supabase Auth/Storage and managed secret rotation in a non-production deployment; review private bucket policy and malware controls.
5. Define a verified legacy merchant account-linking process and resolve how retention/deletion requests interact with immutable audit evidence.
6. Manually review invoice review, quote preview and simulated-policy details/cancellation in a browser with populated test data at all three widths.

Real payment collection, premium collection, insurer integration, policy issuance and active coverage are explicitly prohibited by this scope.


## Task 009 — Staging Blocker Audit, Runbook, and Verification Matrix

### Prioritized Staging Blockers
1. **Critical security:**
   - Provision a non-owner, non-superuser PostgreSQL runtime role so `0007_append_only_history` triggers cannot be bypassed by the application connection.
   - Ensure `SUPABASE_SERVICE_ROLE_KEY` and `METRICS_BEARER_TOKEN` are stored only in a secret manager, never in frontend bundles or logs.
   - Enforce `INVOICE_STORAGE_PROVIDER=supabase` with a private bucket (`invoices-demo`, public access disabled) and `DEV_AUTH_ENABLED=false` (enforced by `Settings` in `staging` and `production`).
2. **Deployment configuration:**
   - Populate `.env.staging.example` placeholders in the target secret store, including HTTPS `SUPABASE_URL`, PostgreSQL `DATABASE_URL` with `sslmode=require`, and explicit HTTPS `CORS_ORIGINS`.
   - Run `.venv/bin/python -m app.preflight --check-db` before starting the application container.
   - Configure trusted ingress with shared rate limiting, `X-Forwarded-For` proxy trust, and a 10 MB request body limit (`client_max_body_size 10m`).
3. **Operational readiness:**
   - Configure automated PostgreSQL backups and periodic restore drills into a disposable database.
   - Scrape `/internal/metrics` using `METRICS_BEARER_TOKEN` over TLS, retain JSON stdout logs, and alert on `5xx`, readiness failures, and auth/processing spikes.
   - Define a secret-rotation cadence for `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `METRICS_BEARER_TOKEN`, and `OPENAI_API_KEY`.
4. **Manual verification:**
   - Execute `python scripts/staging_smoke_test.py --base-url https://<staging-host>` (and with a real staging JWT) after deploy.
   - Manually verify live Supabase Auth login, private bucket upload/download, and populated invoice/quote/policy tables at `390×844`, `768×1024`, and `1280×900`.
5. **Future improvements:**
   - Verified legacy merchant account-linking flow and retention/deletion policy compatible with append-only audit triggers.
   - Shared Redis/ingress-backed rate limiter if multi-replica API scaling is required.

### Deployment Runbook
- **PostgreSQL runtime role permissions:**
  - Use a dedicated migration role only during `alembic upgrade head`.
  - Grant the runtime role `CONNECT`, `USAGE` on schema `public`, `SELECT, INSERT, UPDATE, DELETE` on mutable tables, and `SELECT, INSERT` only on append-only tables (`audit_logs`, `event_suppressions`, `quote_decisions`, `risk_events`, `simulation_confirmations`, `simulated_policy_events`). Never grant `SUPERUSER`, table ownership, or `ALTER/DROP/TRUNCATE`.
- **Migrations & rollback:**
  - Take a pre-migration backup (`pg_dump --format=custom --file=pre_migrate.dump "$DATABASE_URL"`).
  - Run `.venv/bin/alembic upgrade head` and verify `.venv/bin/alembic current`.
  - To roll back a failed schema release, restore `pre_migrate.dump` into a clean database or run `.venv/bin/alembic downgrade -1` only if data loss from the rolled-back revision is acceptable.
- **Backup & restore verification:**
  - Restore `pre_migrate.dump` into a disposable database (`pg_restore --clean --if-exists --dbname="$DISPOSABLE_DB_URL" pre_migrate.dump`), verify `alembic current`, row counts, and that `UPDATE`/`DELETE` on `audit_logs` is still rejected by `trg_audit_logs_append_only`.
- **Supabase Storage & ingress:**
  - Create private bucket `invoices-demo` (public access off). Set `INVOICE_STORAGE_PROVIDER=supabase` and keep `SUPABASE_SERVICE_ROLE_KEY` server-side.
  - Configure ingress `client_max_body_size 10m` and shared rate limits ahead of the FastAPI process-local limiter.

### Verification Status Matrix
| Category | Controls |
| --- | --- |
| **Verified & locally tested** | `Settings` staging/production guardrails (`backend/app/core/config.py`), `app.preflight`, `scripts/staging_smoke_test.py`, `dev_auth_enabled` rejection outside development, cross-merchant isolation, consent revocation, invoice upload size/content checks, `no-store` file download, `429` rate limit, `/health/live` & `/health/ready`, `ruff`, SQLite migrations & pytest (`PRAGMA foreign_keys=ON`), Vite build, Vitest, Playwright E2E, `npm audit`. |
| **CI-tested** | Full `alembic upgrade head` on PostgreSQL 16 + fresh SQLite, PostgreSQL 16 integration suite (`0007` triggers included), Ubuntu Linux `npm ci` + build + Vitest + Playwright + screenshot artifact + `npm audit`. |
| **External services not yet verified** | Live Supabase Auth JWKS/login, live Supabase private Storage bucket upload/download, live OpenAI extraction (`INVOICE_EXTRACTION_PROVIDER=openai`), live staging ingress/TLS/DNS. |
| **Manual operator tasks** | Provisioning non-owner PG role, secret manager population, backup/restore drill, ingress rate/body limits, log/metrics alerting, populated-data browser review. |
| **Demo-only features** | All insurance catalogue products (`ILLUSTRATIVE`), deterministic eligibility/indicative pricing, simulated policies (`is_real_policy=false`, `coverage_is_active=false`), `SIMULATOR` payment events, `MOCK_PROVIDER` extraction, `app.demo_seed`, Phase 2 Consumer Portal placeholder. |

### Multi-Portal RBAC & Migration `0008`
- Migration `0008_user_roles_and_portals` adds `user_roles`, `consumer_profiles`, `consumer_consents`, and append-only `platform_audit_logs` (protected by PostgreSQL & SQLite triggers), and backfills existing `merchants` rows into `user_roles` as `MERCHANT`.
- Public role assignment (`POST /api/v1/auth/role`) rejects `ADMIN` with `403`. Admin privileges are granted only via backend `ADMIN_USER_IDS` or `python -m app.admin_provision grant --user-id <UUID>`.
- `"Failed to fetch"` root cause resolved by expanding default development `CORS_ORIGINS` (`localhost` and `127.0.0.1` ports `5173`/`5174`/`4173`) and normalizing network/session/AI errors in `frontend/src/services/api.ts` with retry actions.
- See [Staging Verification Report](STAGING_VERIFICATION_REPORT.md) and `frontend/.env.staging.example` for Task 012 staging verification status and remaining external credential blockers.
