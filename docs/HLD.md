# High-Level Design

## Purpose and scope

Paytm Suraksha AI is a hackathon prototype for a merchant-authorised, moment-of-need stock/transit protection journey. It is not an official Paytm product, a live insurance distribution platform, or a real insurer integration. Phase 1 supplied the Vite/React shell and FastAPI/persistence foundation. Task 002 adds Supabase identity, merchant-scoped authorization, consent and audit history. Tasks 005–006 add an illustrative database catalogue, non-binding quote previews and a mock-only simulated policy lifecycle; real insurance offers remain out of scope.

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

Task 004 added the private invoice workflow. Task 005 adds a database-managed illustrative insurance catalogue, deterministic eligibility and indicative quote previews. Task 006 adds an isolated local mock adapter and simulated policy history. Real offers, policy issuance, coverage and analytics remain out of scope.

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

## Task 006 — mock-only simulated policy lifecycle

Only a merchant-owned saved, eligible and unexpired quote can enter simulation. The API rechecks invoice and insurance-notification consent and checks event consents when the saved quote used an event. The user confirms an explicit versioned disclaimer; the confirmation, quote/product snapshots, simulated reference and append-only lifecycle events are persisted in migration `0006_simulated_policy_lifecycle`.

`LocalMockInsurerAdapter` implements a provider-independent interface and performs deterministic local validation and reference creation. It has no network client, insurer credentials or payment capability. A successful demonstration follows `SIMULATION_REQUESTED → SIMULATED_POLICY_CREATED → SIMULATED_POLICY_ACTIVE`; the simulated record may later transition to `SIMULATED_POLICY_EXPIRED` or `SIMULATED_POLICY_CANCELLED`. Adapter failures are recorded as `SIMULATION_FAILED`. These labels describe demo data only; `is_real_policy=false` and `coverage_is_active=false` are enforced by schema constraints and returned by the API. The illustrative record expires after 30 days and is lazily transitioned to the expired state on read. It never represents insurance or proof of coverage.

## Task 004 — private invoice extraction and review

Invoice files are accepted only after authenticated merchant resolution and active `invoice_processing` consent. The server validates the actual file signature, file size, page count/image decode, then assigns a UUID-only private object path and stores a SHA-256 fingerprint. Duplicate content for the same merchant returns its existing invoice. Files are never exposed through public URLs; authenticated download streams the object through FastAPI after an ownership and consent check. Local storage is limited to development/tests and uses owner-only permissions. Deployed storage uses a verified private Supabase Storage bucket with a server-only service-role key.

```mermaid
sequenceDiagram
  participant M as Merchant
  participant UI as React dashboard
  participant API as FastAPI
  participant C as Consent service
  participant S as Private storage
  participant AI as Extraction provider
  participant DB as Database
  M->>UI: Choose PDF, JPEG or PNG
  UI->>API: POST /invoices/upload (multipart)
  API->>DB: Lock merchant from verified identity
  API->>C: Check invoice_processing consent
  alt consent missing or revoked
    C-->>API: Denied
    API->>DB: Audit invoice.processing_blocked
    API-->>UI: 403
  else consent active
    API->>API: Check size, signature, decode and PDF pages
    API->>S: Store under generated private object path
    API->>DB: Insert UPLOADED invoice + audit
    API-->>UI: Invoice ID and UPLOADED
    M->>UI: Process invoice
    UI->>API: POST /invoices/{id}/process
    API->>C: Recheck consent and merchant ownership
    API->>S: Read private file and verify SHA-256
    API->>AI: Structured multimodal extraction request
    AI-->>API: Candidate invoice data
    API->>API: Validate schema, GSTIN, amounts and reconciliation
    API->>DB: Save immutable extraction version, items and validation; set REVIEW_REQUIRED
    API-->>UI: Provider label, candidate values, validation warnings
    M->>UI: Correct and save fields
    UI->>API: PATCH /invoices/{id}/review
    API->>DB: Save merchant edits separately from original extraction
    M->>UI: Confirm or reject
    UI->>API: POST confirm/reject
    API->>DB: Persist explicit final decision and audit
  end
```

Processing runs synchronously in the API worker with a bounded provider timeout/retry policy. The processing service can later move to a background worker without changing the storage/provider boundaries. `MOCK_PROVIDER` returns a blank template and never claims to read the document. OpenAI mode uses a configurable Responses API model with structured output; the backend sends PDF or image bytes and `store=false`. Provider/model metadata and raw extraction snapshots are retained. Model confidence is a signal, not factual certainty. Merchant-confirmed data is stored separately; no invoice values become confirmed until the user confirms. Invoices and extraction history are retained after consent revocation; new content reads, uploads, processing and review operations are blocked until re-consent.

## Task 004 storage and provider boundaries

```mermaid
flowchart LR
  B[Merchant browser] -->|bearer + multipart| API[Invoice API]
  API --> AUTH[JWT identity]
  API --> CONSENT[Existing consent service]
  API --> STORE[Private storage interface]
  STORE --> LOCAL[Local dev/test filesystem]
  STORE --> SB[Private Supabase Storage]
  API --> EXTRACT[Extraction provider interface]
  EXTRACT --> MOCK[Explicit blank-template mock]
  EXTRACT --> AI[Configured multimodal Responses API]
  API --> DB[(Invoices + versioned extractions + review snapshots)]
```

The browser never sees service-role credentials or object paths. Local storage is a development/test adapter. Production storage must be private and is checked as private by the Supabase adapter. The AI adapter is provider-boundary isolated, uses configurable model/key, and returns only schema-validated candidate data. The API keeps raw extraction, merchant corrections and confirmation records distinct.

## Task 005 — demo catalogue and quote preview

Migration `0005_demo_insurance_catalogue` seeds two illustrative products in `insurance_products` and `insurance_product_versions`; `eligibility_rule_versions` stores deterministic rule configuration. Product coverage/exclusions, limits, deductibles, effective dates, eligibility and premium settings are served from versioned database records.

Eligibility resolves the authenticated merchant, checks active invoice and insurance-notification consent, reads only a merchant-owned confirmed invoice, and conditionally reads a merchant-owned restocking signal after both event consents are active. Rules check account/product state and dates, required invoice fields, INR currency, category, invoice age, total and sum-insured limits. A missing qualifying transit signal yields `NEEDS_REVIEW`; no premium is computed for `NEEDS_REVIEW` or `NOT_ELIGIBLE`. No LLM participates in underwriting or price logic.

Indicative premium uses Decimal, configured basis-point rates and category adjustments, rounding to paise with `ROUND_HALF_UP`, min/max premiums, and tax rows only where configured. The seeded products specify no taxes. Quote decisions and previews store product, confirmed invoice/extraction, rule and calculation snapshots. Quote previews expire after seven days and can be saved or dismissed. All product terms and values are fictional illustrative demo content; no insurer approved them, no binding offer is made, and no policy or payment action is possible.
