# Paytm Suraksha AI — Data Nova

**Hackathon prototype. Not an official Paytm product.** This prototype uses demo merchant data. It does not connect to payment rails, collect premiums, or issue real policies. Its simulated policy records are not proof of insurance and create no coverage.

## Current demo scope (Tasks 001–006)

The prototype includes authenticated merchant profiles and consent management, simulated payment events and deterministic restocking signals, private invoice upload with schema-guided extraction and merchant review, a versioned demo insurance catalogue with deterministic eligibility and indicative premium previews, and a mock-only simulated policy lifecycle. Invoice-based eligibility requires explicit `invoice_processing` and `insurance_offer_notifications` consent. Event data is read only when both event consents are active. Local mock extraction works without AI credentials and is clearly labeled `MOCK_PROVIDER`; it returns a blank review template and does not read document contents. Real multimodal extraction is opt-in through a configured provider, API key and model.

Every insurance product term, exclusion, limit and rate is DEMO / ILLUSTRATIVE. Quote previews are non-binding and do not create coverage. Simulated policy records are marked `SIMULATED` / `DEMO ONLY`, are not real policies, do not activate coverage and are not proof of insurance. No insurer partnership or product approval is claimed. The app cannot issue real policies, collect premiums, start checkout or accept payments.

Read the [HLD](docs/HLD.md), [LLD](docs/LLD.md), [database ERD](docs/DATABASE_ERD.md), [API specification](docs/API_SPEC.md), and [implementation plan](docs/IMPLEMENTATION_PLAN.md).

## Prerequisites

- Python 3.11+
- Node.js 20.19+ or 22.12+ and npm
- Supabase project for real Supabase Auth; local demo identity mode is available for development
- PostgreSQL/Supabase database for deployment (SQLite is used by default for local development)

## Configure the backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .\.venv\Scripts\activate
pip install -e '.[dev]'
cp ../.env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

The example disables local identity mode by default. If Supabase credentials are unavailable, explicitly set `DEV_AUTH_ENABLED=true` in the backend `.env` and `VITE_DEV_AUTH_ENABLED=true` in the frontend `.env.local`; this mode is accepted only when `APP_ENV=development` and is not password authentication. For Supabase Auth verification, set `SUPABASE_URL` to the project URL. Projects using legacy HS256 JWTs may set `SUPABASE_JWT_SECRET`; asymmetric Supabase projects are verified through the project's JWKS endpoint. `SUPABASE_SERVICE_ROLE_KEY` is backend-only and is not needed for these APIs. Never copy it into the frontend environment.

The default `DATABASE_URL` is SQLite. Replace it with a PostgreSQL URL for Supabase deployment. Health check: `http://localhost:8000/health`; API docs: `http://localhost:8000/docs`.

Invoice processing defaults to private local storage and mock extraction in development. Local files are kept under `INVOICE_LOCAL_STORAGE_DIR` (default `./private-invoices`) with owner-only filesystem permissions. For deployment, create a **private** Supabase Storage bucket named by `INVOICE_STORAGE_BUCKET`, set `INVOICE_STORAGE_PROVIDER=supabase`, and set server-only `SUPABASE_SERVICE_ROLE_KEY`. The backend verifies the bucket is private and proxies file access after authentication and consent checks. Never expose the service-role key in frontend environment variables.

To enable real OpenAI multimodal extraction, set `INVOICE_EXTRACTION_PROVIDER=openai`, `OPENAI_API_KEY`, and `INVOICE_EXTRACTION_MODEL` to a model available to your API project that supports Responses API structured outputs and PDF/image inputs. The API key stays on the backend. Set timeout/retry controls with `INVOICE_EXTRACTION_TIMEOUT_SECONDS` and `INVOICE_EXTRACTION_RETRIES`. The provider request disables response storage. Model output remains untrusted until the merchant reviews and confirms it.

## Configure the frontend

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` to enable real Supabase registration, login and persisted sessions. The anon key is the public client key; never use a service-role key in a `VITE_` variable. For local demo mode set `VITE_DEV_AUTH_ENABLED=true` only while backend `DEV_AUTH_ENABLED=true` and `APP_ENV=development`. Supabase email confirmation may require a verification email before the first sign-in. Vite runs at `http://localhost:5173`.

## Tests, migrations and CI

```bash
cd backend
.venv/bin/ruff check app migrations tests
.venv/bin/pytest -q
.venv/bin/alembic upgrade head
```

```bash
cd frontend
npm ci
npm test
npm run build
npm run test:e2e
npm audit --omit=dev
```

The tests cover protected APIs, merchant ownership, consent gates, event rules, invoice upload/review, deterministic insurance eligibility and premium, quote snapshots/idempotency, and simulated policy confirmation/lifecycle. Migration 0003 adds events; migration 0004 adds invoices and extraction history; migration 0005 seeds versioned illustrative products and stores decisions/quote previews; migration 0006 adds confirmations and simulated policies; migration 0007 protects append-only audit and decision history from update/delete.

Pull requests run SQLite and PostgreSQL 16 migration/regression suites, Ruff, frontend build, Vitest, Playwright responsive and 8-step demo journey checks, and a production dependency audit. PostgreSQL tests require an isolated disposable `TEST_POSTGRES_URL`; CI provisions one. Playwright writes dashboard and demo-walkthrough screenshots at phone/tablet/desktop sizes and uploads them as an Actions artifact. See the [production-readiness audit](docs/PRODUCTION_READINESS.md) for commands, actual local results, CI status and remaining limits. Health endpoints: `/health/live` (process liveness), `/health/ready` (database readiness), and backward-compatible `/health`. Optional bearer-protected metrics are exposed at `/internal/metrics` only when enabled.

## Synthetic Demo Seeding and Walkthrough

For local development/demo only (`APP_ENV` must not be `production`), seed or inspect reproducible synthetic merchant data (`Demo Kirana Mart [DEMO]`):

```bash
cd backend
.venv/bin/python -m app.demo_seed seed
.venv/bin/python -m app.demo_seed status
```

Seeding is idempotent and creates a synthetic merchant, 4 active consents, 1 `SIMULATOR` payment event (`INR 25,000`), 1 `POTENTIAL_RESTOCKING` signal, and 1 confirmed synthetic invoice (`demo-restock-invoice.pdf`). To reset a disposable local SQLite demo database without bypassing append-only triggers (`0007_append_only_history`):

```bash
rm -f backend/suraksha.db && cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -m app.demo_seed seed
```

The **Overview** screen displays the **8-step merchant demo walkthrough** (`DEMO / SIMULATED / NON-BINDING`), guiding through: (1) login & consents, (2) simulated payment event, (3) restocking detection, (4) invoice upload & confirmation, (5) demo product discovery, (6) deterministic quote preview, (7) explicit disclaimer confirmation, and (8) simulated policy lifecycle & cancellation.

## Staging Preflight and Smoke Checks

See `.env.staging.example` for safe staging placeholders and [the production-readiness runbook](docs/PRODUCTION_READINESS.md) for PostgreSQL runtime role permissions, migration/rollback, backup/restore, and ingress setup:

```bash
cd backend
.venv/bin/python -m app.preflight --check-db
.venv/bin/python scripts/staging_smoke_test.py --base-url https://<staging-host>
```

## Security and known limits

- Local development identities are not authentication and are rejected unless the backend is explicitly in development mode.
- Existing Phase 1 merchant rows are retained but remain unlinked to Supabase identities until a verified account-linking flow exists.
- Server-side authorization is implemented; enable Supabase RLS as additional defense if clients later access tables directly.
- SQLite migrations and tests (with `PRAGMA foreign_keys=ON` in test engines) are verified locally. This workstation's PostgreSQL service is unavailable; CI runs PostgreSQL 16 migration and integration checks. Live Supabase project connectivity remains unverified.
- JWT verification supports asymmetric JWKS verification and legacy HS256 verification.
- Default experimental demo rules: supplier payments categorized as inventory restock/purchase, minimum ₹5,000, at most 2 potential results in a rolling 24 hours, at least 30 minutes apart, and one potential per payment event. These are not insurer-approved underwriting or regulatory requirements.
- Consent revocation blocks future event creation/evaluation. Previously stored synthetic events, decisions, suppressions and audit records are retained as historical records.
- Invoice revocation blocks future processing, content reads, downloads and review actions. Stored private files and extraction history are retained; access resumes only after re-consent.
- Default extraction mode is an explicit blank-template mock. Extraction confidence is a model signal, not certainty; AI output is untrusted until merchant confirmation.
- Local file storage is restricted to development and tests. Production must use a private Supabase Storage bucket; production ingress should also enforce a 10 MB request-body limit.
- No custom password storage, real payment processing, insurer-approved products, real underwriting/pricing, binding offers, checkout, real policy issuance or actual coverage are implemented. Indicative premium math and the 30-day simulated record lifetime are demo logic only.
- Production settings require PostgreSQL, explicit HTTPS CORS origins, HTTPS Supabase configuration, and private Supabase invoice storage. Configure these values through a managed secret store; do not deploy the development `.env.example` values. API/auth throttles are process-local; public deployments need shared ingress limits, a non-owner runtime DB role, alerting, backup/restore, retention/deletion, and verified legacy merchant linking.


## AI Core Engine and Modes (Task 010)

Paytm Suraksha AI supports two explicitly distinguishable modes (see [AI Architecture](docs/AI_ARCHITECTURE.md)):

- **REAL AI MODE** (`AI_MODE=real`, mandatory in `staging`/`production`): Requires `OPENAI_API_KEY` and `INVOICE_EXTRACTION_MODEL` (`INVOICE_EXTRACTION_PROVIDER=openai`). Processes invoices via OpenAI multimodal Responses API and generates structured restocking/protection explanations. Never silently falls back to mock AI; if unavailable, AI-dependent operations return `502`/`503` while account, consent, and saved history remain accessible.
- **SIMULATED DEMO MODE** (`AI_MODE=simulated` in `development`/`test`, forbidden in `production`): Uses deterministic synthetic fixtures (`MOCK_PROVIDER`) and clearly labels all outputs `SIMULATED`.

Verify AI readiness via:
```bash
curl -H "Authorization: Bearer <TOKEN>" http://127.0.0.1:8000/api/v1/ai/status
```

## Multi-Portal Architecture & RBAC (`suraksh(AI)`)

`suraksh(AI)` ("Intelligent protection for every merchant", Team DATA NOVA) provides:
- `/` — Public landing page (no login required)
- `/login` & `/register` — Role-aware authentication (`MERCHANT` or `CONSUMER`; `ADMIN` registration is blocked publicly and granted only via backend `ADMIN_USER_IDS` or `user_roles`)
- `/merchant/*` — Primary 8-stage Merchant Portal + contextual **Merchant AI Assistant** (`POST /api/v1/ai/merchant-assistant`)
- `/consumer/*` — Separate Consumer Portal architecture (Phase 2 educational placeholder + **Consumer AI Assistant**; no personal/health/life insurance products offered)
- `/admin/*` — RBAC-protected internal operations dashboard (metrics, AI monitoring, privacy-safe invoice statuses, append-only audit logs, safe system settings without secret exposure, AI operational summary)

## Free Cloud Deployment

See [Free Cloud Deployment Runbook](docs/FREE_CLOUD_DEPLOYMENT.md) for Vercel Hobby (`frontend/vercel.json`), Render Free (`render.yaml`), and Supabase Free setup instructions.
