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

## Task 003 simulated event processing

`POST /events/simulate` validates INR, positive decimal amounts, event enum and timezone-aware timestamp. Ownership comes only from the JWT subject's merchant profile. A caller-provided `Idempotency-Key` is unique per merchant; exact retries return the original event, while changed payload under the same key returns 409. Event creation is separate from evaluation. Both operations call the existing `assert_active_consent` for payment-event and restocking purposes; a denied attempt records `event.processing_blocked` without creating a payment event or opportunity.

`services/events/rules.py` is pure deterministic logic; `service.py` coordinates DB reads/writes. Active `event_rule_versions.configuration` is loaded for each evaluation and copied into immutable `risk_events.rule_configuration`, so later configuration changes do not rewrite old results. Default `demo-v1`: supplier_payment only; INR 5000 minimum; inventory_restock or inventory_purchase category; at most 2 POTENTIAL decisions in a rolling 24 hours; minimum 1800 seconds between surfaced opportunities; one POTENTIAL per origin payment event. Exact duplicate fingerprints and subsequent evaluations are suppressed. Frequency counts use server evaluation timestamps. These values are experimental demo settings, not underwriting or regulatory rules.

Merchant row locking serializes create/evaluate with consent grant/revoke and frequency calculations (SQLite `BEGIN IMMEDIATE`; PostgreSQL `SELECT FOR UPDATE`). Unique event idempotency and `(payment_event_id, rule_version)` evaluation constraints provide database-level idempotency. A partial unique constraint limits a source event to one POTENTIAL across rule versions. Suppression and all decisions have audit rows. Revocation blocks future processing while retaining existing synthetic events, decisions and audit history.

## Task 004 invoice workflow

`api.invoices` resolves the merchant from the validated JWT and reuses `assert_active_consent` for `invoice_processing`. Upload reads at most configured maximum + 1 bytes, checks the request length, verifies `%PDF-`, JPEG or PNG signature, checks extension consistency, parses PDF pages with pypdf (max 10), and fully verifies images with Pillow. The storage path is server-generated as `<merchant UUID>/<invoice UUID>.<verified suffix>`; the original filename is sanitized and used for display only. SHA-256 uniqueness per merchant makes repeated identical uploads idempotent.

`services/invoices/storage.py` defines upload/download/delete/exists/private-reference operations. The local adapter is allowed only in development/tests and writes files/directories with owner-only permissions. The Supabase adapter uses the private Storage object endpoint, checks that the configured bucket exists and is not public, and never emits a public or signed URL; file reads are proxied after API authorization. Storage/database failures return safe messages without object bytes or credentials.

`providers/base.py` defines the extraction protocol. `MockInvoiceProvider` returns only nullable empty fields and a warning that it did not inspect document contents. `OpenAIMultimodalProvider` accepts PDF `input_file.file_data` and image `input_image.image_url` data URLs, uses JSON Schema structured output, sends `store=false`, configured model/key, bounded timeout and retries transient errors only. Structured output is validated again with Pydantic. Refusal, malformed output, timeout and provider errors become sanitized failures and set the invoice to `FAILED`; raw provider body and document data are not logged.

Extraction fields are `InvoiceDocumentData { header, items }`. Header fields include supplier/buyer names and GSTINs, invoice number/date, currency, subtotal/taxable amount, CGST/SGST/IGST, other charges, total and purchase category. Item fields include description, HSN/product code, quantity/unit, price, taxable/GST amounts/rate, line total, category and optional confidence. Monetary/quantity values are Decimal. Unreadable values remain null.

Validation checks GSTIN syntax, invoice date presence/parse, currency format, quantity > 0, nonnegative amounts/rates, precision (2 decimal places for money, 4 for quantity/rates), item extension, GST amount, tax component sums and invoice total. Calculations are returned as differences/warnings; extracted values are never replaced. Any error, missing field or mismatch requires merchant review. Validation does not establish that an invoice is authentic or a tax-compliant record.

Lifecycle transitions are `UPLOADED -> PROCESSING -> REVIEW_REQUIRED | FAILED`; `FAILED` can retry; `REVIEW_REQUIRED` can be reprocessed with a new extraction version, confirmed or rejected. `CONFIRMED` and `REJECTED` are terminal. Confirmed values and merchant item edits are distinct from immutable raw extraction data. The current processing request holds the merchant transaction while provider work runs, preventing concurrent revocation or duplicate processing from passing the same consent gate. The synchronous worker is bounded by provider timeout; reverse proxies should enforce the configured upload limit before multipart parsing.

A normal repeated `POST /process` after REVIEW_REQUIRED returns the current extraction without calling the provider again. An explicit reprocess uses `?reprocess=true` plus an `Idempotency-Key`, uniquely recorded per invoice; duplicate keys do not create another version. Each extraction snapshot remains available through the invoice detail `extraction_history` array.

## Task 005 insurance catalogue and preview

`models/insurance.py` defines stable product records and immutable product/rule versions. Migration `0005_demo_insurance_catalogue` seeds Merchant Stock Protection and Goods-in-Transit Protection as DEMO / ILLUSTRATIVE products. New versions can be added without changing the evaluator.

`services/eligibility/rules.py` is a deterministic evaluator. `service.py` checks consent before reading confirmed invoice content, scopes invoice/event joins to the authenticated merchant, stores immutable `QuoteDecision` records, and creates `QuotePreview` snapshots. Idempotency returns the original result for identical request inputs and 409 for changed inputs. Saved/dismissed state changes append audit records. Product terms, invoice/extraction version, eligibility/rule version and calculation details are kept in the quote snapshot.

`services/eligibility/pricing.py` uses Decimal sum insured, versioned basis-point rates, category adjustments, `ROUND_HALF_UP` paise rounding, configured floors/caps and explicit tax rows. `GET /insurance/signals` returns only qualifying potential restocking events and checks both event consents. Eligibility/quote endpoints require `invoice_processing` and `insurance_offer_notifications`; event joins also require `payment_event_processing` and `restocking_detection`. Denials are audited without copying invoice contents into audit details. A preview has a seven-day expiry and is not a binding offer or policy; no checkout/payment/issuance route exists.

## Task 006 simulated policy lifecycle

`api.simulations` exposes only `/api/v1/simulations/policies` routes. `services/simulations/insurer.py` defines a provider-independent `MockInsurerAdapter`; `LocalMockInsurerAdapter` validates eligibility/saved/expiry/snapshot inputs and creates a deterministic `SIM-` reference locally. It does not make HTTP requests or accept payment data. The service verifies the merchant-owned `QuotePreview` and matching `QuoteDecision`, eligible outcome, premium snapshot and product/invoice version identifiers before creating immutable confirmation and product/quote snapshots.

The explicit `CONTINUE_SIMULATION` action and `simulation-disclaimer-v1` are persisted in `simulation_confirmations`. Idempotency is unique per merchant and bound to a request fingerprint; only one simulation may reference each quote. Allowed transitions are declared in code and invalid changes return 409. The initial request, created, active, failed, expired and cancelled events are append-only rows in `simulated_policy_events`; audit records are written for confirmation, creation, failure, cancellation and status changes. Active records expire after a 30-day demo interval and transition lazily on read. API responses always mark `simulation=true`, `is_real_policy=false` and `coverage_is_active=false`. There is no real policy issuance, payment, checkout or coverage.
