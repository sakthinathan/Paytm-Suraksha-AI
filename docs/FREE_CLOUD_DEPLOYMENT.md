# Free Cloud Deployment Runbook — suraksh(AI)

**Team:** DATA NOVA  
**Repository:** https://github.com/sakthinathan/Paytm-Suraksha-AI  
**Prototype Status:** `DEMO / SIMULATED / NON-BINDING` — hackathon prototype only. No real payments, premium collection, insurer integration, underwriting, or policy issuance.

---

## 1. Target Free-Tier Architecture

| Layer | Provider | Config File | Notes |
| --- | --- | --- | --- |
| Frontend | **Vercel Hobby** | `frontend/vercel.json` | Root dir `frontend`, Vite build (`npm ci && npm run build`), output `dist`, SPA rewrites |
| Backend API | **Render Free Web Service** | `render.yaml` | Root dir `backend`, Python `3.11.11`, health check `/health/ready`, listens on `$PORT` |
| DB, Auth & Storage | **Supabase Free** | Migrations `0001`–`0008` | PostgreSQL, Supabase Auth, private bucket `invoices-demo` |
| AI Provider | **OpenAI API** | Backend-only env vars | **Separate paid/metered billing**; never claim it is free |

### Free-Tier Limitations
- **Render Free Web Service:** Spins down after inactivity; the first request after idle takes ~30–60 seconds (cold start). Do **not** run synthetic uptime pingers to circumvent inactivity policies.
- **Supabase Free:** Projects pause after extended inactivity and must be resumed in the Supabase Dashboard.
- **OpenAI API:** Metered API billing is separate from Vercel/Render/Supabase free tiers. When `OPENAI_API_KEY` is missing or invalid in `AI_MODE=real`, AI-dependent endpoints return `503` without silently falling back to mock mode.
- **Single-instance migration safety:** `render.yaml` runs `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` on a single free instance. Before scaling beyond 1 instance, move migrations into a dedicated release/CI job so concurrent instances never race.

---

## 2. Step 1 — Supabase Free Setup

1. Create a free Supabase project and record:
   - `SUPABASE_URL` (`https://<project-ref>.supabase.co`)
   - `SUPABASE_ANON_KEY` (public client key — safe for frontend)
   - `SUPABASE_SERVICE_ROLE_KEY` (**backend only** — never add to Vercel/frontend)
   - Optional `SUPABASE_JWT_SECRET` (if using HS256; otherwise JWKS asymmetric verification is used automatically)
2. **PostgreSQL connection:**
   - **Direct connection (port `5432`, recommended for Alembic migrations):**
     `postgresql+psycopg://<migration_user>:<password>@db.<project-ref>.supabase.co:5432/postgres?sslmode=require`
   - **Session/Transaction Pooler:** If your host requires IPv4 pooling on Render, use Supabase's **Session pooler** (port `5432`) for `psycopg` prepared-statement compatibility.
   - `backend/app/core/config.py` automatically normalizes `postgres://` and `postgresql://` to `postgresql+psycopg://`.
3. **Run migrations through `0008_user_roles_and_portals`:**
   ```bash
   cd backend
   DATABASE_URL="postgresql+psycopg://<migration_user>:<password>@<host>:5432/postgres?sslmode=require" alembic upgrade head
   alembic current
   ```
   Expected head: `0008_user_roles_and_portals`.
4. **Non-owner runtime database role:**
   - Create a dedicated runtime role with `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`.
   - Grant `USAGE` on schema `public`, and `SELECT, INSERT, UPDATE, DELETE` on mutable application tables.
   - On append-only tables (`audit_logs`, `event_suppressions`, `quote_decisions`, `risk_events`, `simulation_confirmations`, `simulated_policy_events`, `platform_audit_logs`), grant **`SELECT, INSERT` only** (no `UPDATE`, `DELETE`, or `TRUNCATE`). PostgreSQL triggers from migrations `0007` and `0008` also block mutations.
   - Configure Render's `DATABASE_URL` with this runtime role (keep `DATABASE_POOL_SIZE=3`, `DATABASE_MAX_OVERFLOW=2`).
5. **Private Storage bucket:**
   - In Supabase Storage, create bucket **`invoices-demo`** with **Public bucket OFF (private)**.
   - Do **not** grant anonymous/public read access. All uploads and downloads flow through the authenticated FastAPI backend using `SUPABASE_SERVICE_ROLE_KEY`.
6. **Auth URL configuration:**
   - In Supabase **Authentication → URL Configuration**, set **Site URL** to your exact Vercel URL (`https://<your-app>.vercel.app`) and add exact redirect URLs:
     - `https://<your-app>.vercel.app/login`
     - `https://<your-app>.vercel.app/register`
7. **Optional staging demo data:**
   - Only run `python -m app.demo_seed` against **staging**, never production.

---

## 3. Step 2 — Render Free Web Service Deployment

1. In Render, choose **New → Blueprint** and select this repository (`render.yaml`), or create a Web Service manually:
   - **Root Directory:** `backend`
   - **Runtime:** Python (`3.11.11`)
   - **Plan:** Free (do not enable paid add-ons)
   - **Build Command:** `pip install .`
   - **Start Command:** `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health/ready`
2. Set all `sync: false` environment variables in the Render Dashboard (see `.env.staging.example`):
   - `DATABASE_URL` (Supabase PostgreSQL runtime role URL with `?sslmode=require`)
   - `CORS_ORIGINS` (exact Vercel origin, e.g. `https://<your-app>.vercel.app` — no trailing slash, no wildcard `*`)
   - `ADMIN_USER_IDS` (comma-separated Supabase auth UUIDs; never commit or publish these)
   - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, optional `SUPABASE_JWT_SECRET`
   - `OPENAI_API_KEY`, `INVOICE_EXTRACTION_MODEL` (required for `AI_MODE=real`)
3. Keep `DEV_AUTH_ENABLED=false`, `AI_MODE=real`, `INVOICE_STORAGE_PROVIDER=supabase`, `INVOICE_STORAGE_BUCKET=invoices-demo`, `METRICS_ENABLED=false`.

---

## 4. Step 3 — Vercel Hobby Frontend Deployment

1. In Vercel, import `https://github.com/sakthinathan/Paytm-Suraksha-AI` and configure:
   - **Root Directory:** `frontend`
   - **Framework Preset:** Vite
   - **Build Command:** `npm ci && npm run build`
   - **Output Directory:** `dist`
   - **Plan:** Hobby (free)
2. `frontend/vercel.json` is included to provide SPA fallback rewrites so direct navigation and browser refresh work on `/`, `/login`, `/register`, `/merchant/*`, `/consumer/*`, and `/admin/*`.
3. Add **only public frontend variables** in Vercel Environment Variables (see `frontend/.env.staging.example`):
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`
   - `VITE_SUPABASE_URL=https://<project-ref>.supabase.co`
   - `VITE_SUPABASE_ANON_KEY=<your-supabase-anon-key>`
   - `VITE_DEV_AUTH_ENABLED=false`
4. **Never** add `OPENAI_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `DATABASE_URL`, or `ADMIN_USER_IDS` to Vercel.

---

## 5. Admin Provisioning (Secure, No Public Route)

Public admin registration is blocked (`POST /api/v1/auth/role` returns `403` for `ADMIN`). Provision admins using either:
- `ADMIN_USER_IDS` environment variable on Render, or
- Backend CLI run against the staging database:
  ```bash
  cd backend
  python -m app.admin_provision grant --user-id <SUPABASE_AUTH_USER_UUID>
  python -m app.admin_provision list
  ```
All CLI grants/revocations write append-only records to `platform_audit_logs`.

---

## 6. Public URLs & Live Verification Checklist

> No public cloud accounts have been connected from this workstation yet. Fill in and verify after manual platform setup.

| Item | URL / Value | Status |
| --- | --- | --- |
| Vercel Frontend URL | `<pending-manual-setup>` | Pending manual setup |
| Render Backend URL | `<pending-manual-setup>` | Pending manual setup |
| Health Check URL | `<render-url>/health/ready` | Pending manual setup |
| API Docs URL | `<render-url>/docs` | Pending manual setup |
| Supabase Project URL | `<pending-manual-setup>` | Pending manual setup |

### Post-Deploy Verification Commands
```bash
# 1. Preflight check (safe, no secrets printed)
cd backend && python -m app.preflight --check-db

# 2. Smoke tests (unauthenticated boundaries + optional merchant JWT)
python scripts/staging_smoke_test.py --base-url https://<render-url> --token <MERCHANT_JWT>

# 3. AI readiness check (must report mode=real, available=true when OpenAI is configured)
curl -H "Authorization: Bearer <MERCHANT_JWT>" https://<render-url>/api/v1/ai/status
```

### Live End-to-End Demo Checklist (after deployment)
- [ ] Landing page (`/`) loads cleanly over HTTPS with `DEMO / SIMULATED / NON-BINDING` disclosures.
- [ ] Browser refresh works on `/`, `/login`, `/register`, `/merchant`, `/consumer`, `/admin`.
- [ ] CORS allows exact Vercel origin and rejects unauthorized origins.
- [ ] Merchant journey: login → consent → synthetic payment event → restocking detection → invoice upload (private `invoices-demo` bucket) → live AI extraction → review/confirm → deterministic eligibility → non-binding quote → disclaimer confirmation → simulated policy lifecycle → cancellation → Merchant AI Assistant.
- [ ] Consumer portal: registration/login → consumer isolation → consent → Consumer AI Assistant → no unapproved personal products offered.
- [ ] Admin portal: provisioned admin login → metrics/AI monitoring/invoice statuses/audit logs/AI summary; merchant & consumer users receive `403`.
- [ ] No secrets appear in frontend build output (`frontend/dist/`) or Render logs.

---

## 7. Completed vs. Blocked Status (Task 013)

| Area | Status | Notes |
| --- | --- | --- |
| `render.yaml` Free Web Service blueprint | **Completed** | Safe `sync: false` secret declarations, Python `3.11.11`, `/health/ready` |
| `frontend/vercel.json` SPA routing & headers | **Completed** | Rewrites all routes to `/index.html` for History API router |
| Env templates (`.env.staging.example`, `frontend/.env.staging.example`) | **Completed** | Pool size `3`/`2`, `METRICS_ENABLED=false`, safe placeholders only |
| Supabase, Render, Vercel account creation & live deploy | **Blocked (manual action required)** | Requires user's hosting accounts and credentials |
| Live OpenAI API extraction & assistant calls | **Blocked (no API key in workspace)** | Requires `OPENAI_API_KEY` and `INVOICE_EXTRACTION_MODEL` on Render |
| Public URL verification | **Pending manual setup** | Never invented; verify after deployment |
