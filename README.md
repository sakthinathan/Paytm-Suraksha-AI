# Paytm Suraksha AI — Data Nova

**Hackathon prototype. Not an official Paytm product.** This prototype uses demo merchant data. It does not connect to payment rails, collect premiums, or issue real policies.

## Task 003 scope

This prototype includes Supabase Auth, authenticated merchant profiles and explicit consent management, plus synthetic payment-event simulation and deterministic restocking detection. Event processing requires both payment-event and restocking consents. Generated events are synthetic (`SIMULATOR`); no live payment credentials or integrations are used. Potential results are demo signals only, not insurance offers or policies.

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

## Configure the frontend

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` to enable real Supabase registration, login and persisted sessions. The anon key is the public client key; never use a service-role key in a `VITE_` variable. For local demo mode set `VITE_DEV_AUTH_ENABLED=true` only while backend `DEV_AUTH_ENABLED=true` and `APP_ENV=development`. Supabase email confirmation may require a verification email before the first sign-in. Vite runs at `http://localhost:5173`.

## Tests and migration checks

```bash
cd backend
.venv/bin/pytest -q
.venv/bin/ruff check app migrations tests
alembic upgrade head
```

```bash
cd frontend
npm test
npm run build
```

The tests cover protected APIs, merchant ownership, consent grant/revoke/re-consent and event gates, audit records, idempotency, deterministic decisions, suppression and concurrency, plus frontend authentication, consent and event screens. Migration 0003 creates event/rule/suppression tables and seeds configurable `demo-v1` rules.

## Security and known limits

- Local development identities are not authentication and are rejected unless the backend is explicitly in development mode.
- Existing Phase 1 merchant rows are retained but remain unlinked to Supabase identities until a verified account-linking flow exists.
- Server-side authorization is implemented; enable Supabase RLS as additional defense if clients later access tables directly.
- SQLite migrations and tests are verified. PostgreSQL/Supabase connectivity was not tested because project credentials/database access were not configured in this workspace.
- JWT verification supports asymmetric JWKS verification and legacy HS256 verification.
- Default experimental demo rules: supplier payments categorized as inventory restock/purchase, minimum ₹5,000, at most 2 potential results in a rolling 24 hours, at least 30 minutes apart, and one potential per payment event. These are not insurer-approved underwriting or regulatory requirements.
- Consent revocation blocks future event creation/evaluation. Previously stored synthetic events, decisions, suppressions and audit records are retained as historical records.
- No custom password storage, real payment processing, premium calculations, insurance offers or policy issuance are implemented.
