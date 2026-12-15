# Low-Level Design

## Repository boundaries

- `frontend/src/pages`: application views; `components`: AuthScreen, MerchantProfileForm, ConsentPreferences and ConsentHistory; `services`: Supabase Auth and typed REST client; `types`: API contracts.
- `backend/app/core/auth.py`: token validation and immutable authenticated-user context.
- `backend/app/api`: protected FastAPI routers; `schemas`: Pydantic validation; `models`: SQLAlchemy tables; `services`: profile and consent rules.
- `backend/migrations`: versioned schema changes; `backend/tests`: API, rule and migration tests.

## Authentication request flow

1. Registration and login go through `@supabase/supabase-js`; passwords are never stored by this application.
2. Supabase persists and refreshes its session in the browser. Logout clears that session.
3. The REST client adds `Authorization: Bearer <access_token>` to every protected call.
4. FastAPI verifies Supabase issuer, `authenticated` audience, expiration and signature. Asymmetric projects use the project JWKS endpoint; `SUPABASE_JWT_SECRET` supports legacy HS256 projects.
5. The validated `sub` UUID scopes profile and consent queries. Missing profiles return 404, and another user's profile is indistinguishable from a missing resource.

When Supabase credentials are unavailable, local development can use the explicit `dev:<uuid>` token only if backend `APP_ENV=development` and `DEV_AUTH_ENABLED=true`, and frontend `VITE_DEV_AUTH_ENABLED=true`. This has no password and is not authentication; never deploy it. `APP_ENV=production` requires `SUPABASE_URL`.

## Merchant profile

`POST /api/v1/auth/profile` creates the caller's one profile. `GET/PATCH /api/v1/merchants/me` operates only on that profile. The legacy `GET /merchants/{id}` endpoint is retained but authenticated and ownership-scoped. Phone is validated and unique. Email and optional location fields are validated. `auth_user_id` is unique and indexed; historical Phase 1 rows have `NULL` owner IDs and are not exposed to newly authenticated users.

## Consent rules

Consent types and purpose copy are defined server-side; clients submit only the type and reviewed text version. `POST /consents` creates an explicit grant, rejects duplicate active grants, and adds an audit entry in the same database transaction. Revocation is an explicit `POST /consents/{id}/revoke` action after UI confirmation; only the owning merchant can revoke an active grant. It records the revocation timestamp and audit entry. A re-consent creates a new consent row. `GET /consents/me` returns the latest status per category; `/history` returns every grant record, including its revocation timestamp. `assert_active_consent` rejects missing/revoked consent and must be called from future processing services before data use.

Consent categories are `payment_event_processing`, `restocking_detection`, `invoice_processing`, and `insurance_offer_notifications`. Consent is not inferred from login, profile creation, or an unchecked browser control.

## Persistence and migration

Migration `0002_identity_consent` adds merchant columns without deleting the Phase 1 table or migration, backfills `owner_name` and `business_type`, and creates consent and audit tables. UUIDs use SQLAlchemy's portable `Uuid` type, backed by PostgreSQL UUID and SQLite text/char storage. PostgreSQL URL forms (`postgres://` and `postgresql://`) are normalized to the installed psycopg 3 driver. A partial unique index allows only one active grant per merchant/category; a composite history index supports current/history lookup. PostgreSQL execution is structurally supported but was not live-tested without a configured database.

## Error handling

- Missing bearer token, malformed signature, invalid issuer/audience, or expired token: 401.
- Missing profile or cross-merchant record: 404.
- Existing profile, duplicate active consent or duplicate unique phone: 409.
- Invalid body: 422.
- Consent-required business rule: `ConsentRequiredError`; map it to 403 in any future processor endpoint.

Do not return signing keys, tokens, database URLs, or raw exception details to the browser.
