# High-Level Design

## Purpose and scope

Paytm Suraksha AI is a hackathon prototype for a merchant-authorised, moment-of-need stock/transit protection journey. It is not an official Paytm product, a live insurance distribution platform, or a real insurer integration. Phase 1 supplied the Vite/React shell and FastAPI/persistence foundation. Task 002 adds Supabase identity, merchant-scoped authorization, consent and audit history. Payment-event processing and insurance offers remain out of scope.

## System context

```mermaid
flowchart LR
  M[Merchant browser] --> F[React + TypeScript]
  F -->|Supabase Auth SDK| SA[Supabase Auth]
  F -->|REST + access token| API[FastAPI]
  API -->|JWKS or configured legacy HS256 secret| SA
  API -->|merchant scoped queries| DB[(PostgreSQL / Supabase)]
  API -->|consent audit records| DB
```

The browser uses Supabase Auth for email/password registration, login, refresh and logout. It sends the access token to FastAPI over REST. FastAPI verifies signature, issuer, audience, expiry and subject; the subject UUID becomes the authenticated identity. Every merchant and consent operation derives its merchant from that identity, never from a client-selected merchant ID. No Supabase service-role key is sent to the browser. A deliberately opt-in local development identity can be enabled only with `APP_ENV=development` and `DEV_AUTH_ENABLED=true`; production configuration rejects that combination.

## Backend modules

- `core.auth`: bearer token verification and authenticated-user context.
- `api.merchants`: create/read/update the one merchant profile attached to the identity.
- `api.consents` and `services.consent_service`: grant, current state, history, revocation, re-consent and enforcement helper.
- `models.consent.AuditLog`: append-only action records for consent grant/revoke.

Existing service boundaries for invoice processing, deterministic eligibility/pricing, approved-content explanations, offers, mock policy and analytics remain future phases.

## Consent lifecycle

Each consent category has an independent current state. A grant is an explicit action that creates a record with the purpose and text version and writes an audit row. Revocation sets `revoked_at` on that grant record and writes a separate audit row. A later re-consent creates a new grant record; history and audit rows remain available. `assert_active_consent` is the server-side gate for future event, invoice or notification processors. Missing and revoked consent raise `ConsentRequiredError`.

## Security and data access

- Access tokens are validated on all merchant and consent routes.
- Merchant scope is derived from the verified Supabase `sub` UUID; cross-merchant lookups return 404.
- Unique `auth_user_id` enforces one profile per Supabase user. Existing Phase 1 merchant rows are preserved and backfilled with owner/business fields; they remain unlinked until an explicit safe account-linking process is designed.
- Local development authentication is a clearly labeled convenience, disabled by default in application settings and rejected outside development.
- Database access is server-authorised. For Supabase deployments, enable RLS as defense in depth and use policies for direct client access only where needed. Service-role keys stay server-side.
- Do not log credentials, access tokens, invoice contents or unnecessary personal data.

## Deployment notes

Configure TLS, Supabase Auth email/password settings, exact frontend origins, backend secrets and a managed PostgreSQL `DATABASE_URL`. The migration uses SQLAlchemy UUIDs, foreign keys, JSON audit details, indexes and a partial unique index for active consent. SQLite migrations and tests are verified locally; no PostgreSQL/Supabase credentials were available for a live connection test.

## Task 003 — simulated event and detection flow

Synthetic `SIMULATOR` payment events are scoped to the authenticated merchant. The event API serializes merchant writes while checking both `payment_event_processing` and `restocking_detection` consent, then appends safe audit details. Consent revocation is serialized against processing: later requests fail before event creation or evaluation. Previously stored synthetic events, saved risk decisions, suppressions and audit rows are retained as historical demo/audit data; they are not re-evaluated or used for future processing after revocation. Re-consent permits future processing.

```mermaid
sequenceDiagram
  participant M as Merchant
  participant UI as React simulator
  participant API as FastAPI
  participant C as Consent service
  participant DB as Database
  M->>UI: Submit synthetic event
  UI->>API: POST /events/simulate + Idempotency-Key
  API->>DB: Lock merchant row / transaction
  API->>C: Check both required active consents
  alt consent missing or revoked
    C-->>API: Missing consent types
    API->>DB: Append event.processing_blocked audit
    API-->>UI: 403 CONSENT_REQUIRED
  else both active
    API->>DB: Insert SIMULATOR event + event.simulated audit
    API-->>UI: 201 event_id
    M->>UI: Evaluate event
    UI->>API: POST /events/{id}/evaluate
    API->>DB: Lock merchant, check consent and load active rule snapshot
    API->>API: Deterministic rules; duplicate/frequency controls
    API->>DB: Persist immutable risk result + evaluation audit
    opt suppressed
      API->>DB: Persist event_suppressions + event.suppressed audit
    end
    API-->>UI: Decision, reasons, rule version
  end
```

Limits and thresholds are illustrative, configurable demo rules, not insurer-approved underwriting or regulatory requirements. No live Paytm, UPI, bank, insurer, premium, offer or policy integration exists.
