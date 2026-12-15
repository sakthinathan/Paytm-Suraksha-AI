# Paytm Suraksha AI — Data Nova

**Hackathon prototype. Not an official Paytm product.** This Phase 1 foundation uses simulated merchant data only. It does not connect to payment rails, collect premiums, or issue real policies.

## Architecture

See [HLD](docs/HLD.md), [LLD](docs/LLD.md), [database ERD](docs/DATABASE_ERD.md), [API specification](docs/API_SPEC.md), and [development plan](docs/IMPLEMENTATION_PLAN.md).

## Prerequisites

- Python 3.11+
- Node.js 20+ and npm
- PostgreSQL 15+ (or Supabase PostgreSQL)

## Run the backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e '.[dev]'
cp ../.env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

The default local database URL uses SQLite so the API can start without credentials. Set `DATABASE_URL` to a PostgreSQL URL for Supabase/local PostgreSQL. Health check: `http://localhost:8000/health`; interactive API docs: `http://localhost:8000/docs`.

## Run the frontend

```bash
cd frontend
npm install
cp ../.env.example .env
npm run dev
```

Vite runs at `http://localhost:5173`. Set `VITE_API_BASE_URL` to the backend URL if it differs from `http://localhost:8000`.

## Phase 1 notes

Merchant onboarding and dashboard are skeleton flows backed by the merchant REST API. The service supports local demo onboarding without authentication; do not deploy it as-is. Consent-gated events, invoice processing, eligibility/pricing, offers, mock policy issuance, and analytics are planned for later phases. No secrets belong in frontend variables; Supabase service-role keys must remain server-side.
