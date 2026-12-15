# Paytm Suraksha AI — Data Nova

**Hackathon prototype. Not an official Paytm product.** This prototype uses demo merchant data. It does not connect to payment rails, collect premiums, or issue real policies.

## Task 002 scope

This phase adds Supabase Auth registration/login/logout and session persistence, authenticated merchant profiles, independent consent preferences, revocation/history, audit logging and server-side consent checks. Payment event processing and insurance offers are not implemented.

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

The tests cover protected APIs, invalid/expired JWTs, profile ownership, consent grant/revoke/re-consent, audit records, consent gates, migration backfill, authentication controls and explicit consent controls.

## Security and known limits

- Local development identities are not authentication and are rejected unless the backend is explicitly in development mode.
- Existing Phase 1 merchant rows are retained but remain unlinked to Supabase identities until a verified account-linking flow exists.
- Server-side authorization is implemented; enable Supabase RLS as additional defense if clients later access tables directly.
- SQLite migrations and tests are verified. PostgreSQL/Supabase connectivity was not tested because project credentials/database access were not configured in this workspace.
- JWT verification supports asymmetric JWKS verification and legacy HS256 verification. No custom password storage or live payment/insurance integrations are present.
