# Low-Level Design

## Repository boundaries

- `frontend/src/pages`: route-level screens; `services`: typed REST client; `components`: reusable UI; `types`: API contracts.
- `backend/app/api`: FastAPI routers; `schemas`: Pydantic contracts; `models`: SQLAlchemy persistence; `services`: business modules; `core`: settings, DB, logging.
- `backend/migrations`: Alembic revisions; `backend/tests`: API and unit tests.

## Phase 1 request flow

1. Browser submits merchant display name, phone, business name and preferred language to `POST /api/v1/merchants`.
2. Pydantic validates input; the merchant service persists a merchant row and returns a public merchant DTO.
3. Dashboard requests `GET /api/v1/merchants/{id}` and displays the returned state.
4. `GET /health` reports process readiness and database connectivity without exposing credentials.

Phase 1 onboarding is an unauthenticated local demo convenience only. Before deployment, integrate Supabase Auth, verify tokens server-side, require an authenticated merchant context, and scope every database read/write to it.

## Data and state

UUIDs identify entities. UTC timestamps record creation/update. Merchant status and preferred language are constrained; phone is indexed and unique for the prototype. Future consent records are append-only state changes with revocation timestamps. Offers and policies require deterministic state machines and audit events.

## Error handling and observability

Request validation returns FastAPI 422 responses. Missing merchant returns 404; database failures are logged server-side and return a generic 503. Structured logs must omit phone numbers, invoice contents, tokens, and secrets. Add correlation IDs and audit event IDs in the event/offer phases.

## Security plan

Use private storage buckets and signed short-lived upload URLs; validate MIME type, size, malware status, and extraction schema. Use Supabase RLS plus backend authorization. Never trust a client-supplied merchant ID without binding it to a verified user. Keep service-role keys server-only.
