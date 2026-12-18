# Task 012 — Staging Deployment & Verification Report

## 1. Baseline
- **Base `main` commit:** `d9e94ed5f9a48861d62009e142ebfbe3a5640662`
- **GitHub Actions `main` CI run:** `50325990247` (`completed` / `success`)
- **Latest Alembic revision:** `0008_user_roles_and_portals`

## 2. Staging Configuration & Admin Provisioning
- **Backend template:** `.env.staging.example` (now includes `ADMIN_USER_IDS=` for backend-only admin authorization)
- **Frontend template:** `frontend/.env.staging.example` (`VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_DEV_AUTH_ENABLED=false`)
- **Preflight CLI:** `python -m app.preflight --check-db` validates `Settings`, reports `ai_mode`, `openai_configured`, `admin_user_count`, and verifies `alembic_version` without printing any secrets.
- **Admin provisioning CLI:** `python -m app.admin_provision grant --user-id <UUID>` / `revoke` / `list` manages database `user_roles` with append-only `platform_audit_logs` records. No public admin registration route exists (`POST /api/v1/auth/role` rejects `ADMIN` with `403`).
- **Smoke test script:** `python scripts/staging_smoke_test.py --base-url <URL> [--token <JWT>]` checks `/health/live`, `/health/ready`, `/health`, unauthenticated `401` boundaries (`/api/v1/auth/me`, `/api/v1/merchants/me`, `/api/v1/consumer/me`, `/api/v1/admin/overview`, `/api/v1/ai/status`, `/api/v1/insurance/products`), and optional authenticated endpoints.

## 3. Verified vs. Blocked / External Checks

| Area | Status | Evidence / Blocker |
| --- | --- | --- |
| Migration `0001`–`0008` (SQLite) | **Verified locally** | `alembic upgrade head` passed on fresh disposable SQLite DB |
| Migration `0001`–`0008` (PostgreSQL 16) | **Verified in CI** | GitHub Actions `Quality gates/backend` runs against `postgres:16` |
| Admin provisioning & RBAC isolation | **Verified locally** | `backend/tests/test_portals_rbac.py`, `backend/tests/test_staging_task012.py`, and CLI smoke run |
| Preflight & Smoke Test (local uvicorn) | **Verified locally** | `app.preflight --check-db` + `staging_smoke_test.py` against `127.0.0.1:8123` + security headers (`nosniff`, `DENY`, `no-referrer`) |
| Responsive UI (`390×844`, `768×1024`, `1280×900`) | **Verified locally** | Playwright `9 passed`, Vitest `31 passed`, `npm run build` passed, `0` audit vulnerabilities |
| Live OpenAI API (`INVOICE_EXTRACTION_PROVIDER=openai`) | **Blocked (no credentials in env)** | `OPENAI_API_KEY` not set in local/CI workspace; real-mode failure safety (`503` without fallback) verified via unit/integration tests |
| Live Supabase Auth & private Storage bucket | **Blocked (no credentials in env)** | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` not set in workspace |
| Hosted Staging HTTPS Ingress & Non-owner PG Role | **Blocked (no hosted infra in workspace)** | Requires operator provisioning on target staging host |

## 4. Operator Runbook Once Staging Credentials Are Provisioned
1. Populate `.env` on the staging backend host from `.env.staging.example` (never commit real secrets).
2. Run database migrations with the migration role:
   ```bash
   cd backend && alembic upgrade head
   ```
3. Provision initial admin(s) via `ADMIN_USER_IDS` or:
   ```bash
   python -m app.admin_provision grant --user-id <SUPABASE_AUTH_USER_UUID>
   ```
4. Validate readiness without exposing secrets:
   ```bash
   python -m app.preflight --check-db
   ```
5. Start the backend behind HTTPS ingress (`client_max_body_size 10m`, shared rate limits) and run:
   ```bash
   python scripts/staging_smoke_test.py --base-url https://<staging-api-host> --token <MERCHANT_JWT>
   ```
6. Verify live OpenAI extraction and assistants via `GET /api/v1/ai/status` (`mode: "real"`, `available: true`) and test invoice upload/extraction, restocking analysis, and protection explanation.
