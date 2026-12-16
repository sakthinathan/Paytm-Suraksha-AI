# Database ERD

```mermaid
erDiagram
  MERCHANTS ||--o{ CONSENTS : records
  MERCHANTS ||--o{ AUDIT_LOGS : owns
  CONSENTS ||--o{ AUDIT_LOGS : audited_by
  MERCHANTS ||--o{ PAYMENT_EVENTS : simulates
  PAYMENT_EVENTS ||--o{ RISK_EVENTS : evaluates
  MERCHANTS ||--o{ INVOICES : uploads
  INVOICES ||--o{ INVOICE_EXTRACTIONS : extracts
  INVOICES ||--o{ INVOICE_ITEMS : contains
  INVOICE_EXTRACTIONS ||--o{ INVOICE_ITEMS : versions
  INSURANCE_PRODUCTS ||--o{ INSURANCE_PRODUCT_VERSIONS : versions
  INSURANCE_PRODUCT_VERSIONS ||--o{ ELIGIBILITY_RULE_VERSIONS : governed_by
  MERCHANTS ||--o{ QUOTE_DECISIONS : evaluates
  INSURANCE_PRODUCTS ||--o{ QUOTE_DECISIONS : selected
  INVOICES ||--o{ QUOTE_DECISIONS : source
  RISK_EVENTS o|--o{ QUOTE_DECISIONS : optional_signal
  QUOTE_DECISIONS ||--o{ QUOTE_PREVIEWS : snapshots
  MERCHANTS ||--o{ QUOTE_PREVIEWS : owns
  MERCHANTS ||--o{ SIMULATION_CONFIRMATIONS : confirms
  QUOTE_PREVIEWS ||--o| SIMULATION_CONFIRMATIONS : accepted_for_demo
  SIMULATION_CONFIRMATIONS ||--o| SIMULATED_POLICIES : records
  MERCHANTS ||--o{ SIMULATED_POLICIES : owns
  QUOTE_PREVIEWS ||--o| SIMULATED_POLICIES : simulates
  SIMULATED_POLICIES ||--o{ SIMULATED_POLICY_EVENTS : records
  MERCHANTS ||--o{ SIMULATED_POLICY_EVENTS : audits
```

## Implemented tables

### `merchants`

UUID primary key; nullable unique/indexed `auth_user_id` (UUID from Supabase Auth, no FK because Auth owns that identity table); owner name; existing display name; business name/type; unique phone; optional email, city and state; preferred language/status; UTC created/updated timestamps. Existing rows are retained by migration `0002_identity_consent`; `owner_name` is copied from `display_name`, `business_type` is backfilled to `other`, and `auth_user_id` stays NULL until safely linked.

### `consents`

UUID primary key; merchant FK with cascade; constrained consent type/status; server-approved purpose; consent text version; `granted_at`, nullable `revoked_at`, `created_at`. Composite index supports merchant/category history reads. A PostgreSQL/SQLite partial unique index enforces one `granted` record per merchant and type. Revocation updates the grant row with `status=revoked`/`revoked_at`, while append-only audit records preserve both action events. Re-consent adds a new consent row.

### `audit_logs`

UUID primary key; merchant FK; actor Supabase UUID; action, entity type/id, safe details JSON and timestamp. Consent grant/revoke write audit rows within the same transaction. Index by merchant and time.

## Task 005 implemented tables (migration 0005)

`insurance_products`: stable UUID and unique product code, active flag and timestamps.

`insurance_product_versions`: immutable product version, descriptive/coverage text, covered risks and exclusions JSON, illustrative sum-insured limits and deductible, eligibility and premium configuration JSON, effective start/end, active flag and timestamps. Version uniqueness is scoped to a product. Seeded rates and terms are fictional demo values.

`eligibility_rule_versions`: product-version FK, unique rule version per product version, immutable JSON configuration, active flag and timestamp.

`quote_decisions`: merchant, product/product version, source invoice and nullable confirmed extraction version, optional risk-event FK, structured eligibility status/reasons, product/rule/calculation version labels, requested sum insured, premium breakdown JSON, immutable decision snapshot, merchant-scoped idempotency key and creation time. A decision is recorded for each deterministic evaluation, including ineligible/review outcomes.

`quote_previews`: merchant FK, decision FK, product/invoice/eligibility/premium JSON snapshots, rule/calculation versions, status (`PREVIEWED`, `SAVED`, `DISMISSED`), idempotency key, seven-day expiry, dismissal time and timestamps. Snapshots preserve the values used even if catalogue configuration changes later. No policy, payment or checkout tables are added.

The catalogue is authenticated; invoice-based eligibility and quote history require active invoice-processing and insurance-notification consents. Event details are queried only with both event consents. Service queries enforce merchant ownership; cross-owner resources return 404 and are audited.

## Access strategy and portability

All present merchant/consent reads and writes are server-authorised from a verified JWT and merchant lookup. Do not let the frontend submit owner IDs. Supabase deployments should enable RLS as defense in depth for direct client access. IDs use portable SQLAlchemy `Uuid` (PostgreSQL UUID; SQLite text/character representation). JSON audit details use PostgreSQL JSON/SQLite-compatible JSON. The SQLite upgrade and backfill were tested; a live PostgreSQL migration could not be run without a configured PostgreSQL/Supabase database.

## Task 003 implemented tables (migration 0003)

`payment_events`: UUID key, merchant FK, typed synthetic event, positive amount check, INR currency, optional category/reference/description, UTC event time, server-fixed `SIMULATOR` source, idempotency key, canonical fingerprint and created time. Unique `(merchant_id, idempotency_key)` and merchant/time/type indexes.

`event_rule_versions`: UUID key, unique version, JSON configuration, active flag and creation time; partial unique index allows one active version.

`risk_events`: UUID key, merchant and payment-event FKs, decision, eligible flag, reason JSON, suppression reason, rule version, immutable JSON configuration snapshot, evaluated/created times. Unique `(payment_event_id, rule_version)` makes evaluation retry safe; partial unique index allows one `POTENTIAL_RESTOCKING` per origin event across versions.

`event_suppressions`: UUID key, merchant and payment-event FKs, reason code, rule version and creation time. Events and decisions are retained after consent revocation as synthetic audit history; future processing is blocked. Demo thresholds are configuration examples only, not underwriting requirements.

## Task 004 implemented tables (migration 0004)

`invoices`: UUID and merchant FK, sanitized display filename, storage provider and private object path (no public URL), verified content type, positive file size, SHA-256, lifecycle status, separately reviewed/confirmed header snapshots, upload/process/confirm timestamps, and optional rejection reason. Unique `(merchant_id,file_sha256)` makes duplicate uploads idempotent; private path is unique.

`invoice_extractions`: UUID, invoice FK, monotonically increasing extraction version, provider/model, immutable raw structured JSON, separately saved reviewed JSON and review validation, confidence/field confidence, provider and validation warnings/errors/differences, status and timestamp. Unique `(invoice_id, extraction_version)` preserves reprocessing history.

`invoice_items`: UUID, invoice and extraction FKs, line number, original extracted item values, optional `merchant_values` JSON for correction deltas and `merchant_confirmed`. A composite FK ensures an item cannot reference an extraction from a different invoice; unique `(extraction_id,line_number)` and confidence/line checks apply. All invoice data is reached through a merchant-owned invoice.

Migration 0004 follows `0003_simulated_events`; no prior migration is modified. Storage object removal is available through the abstraction, but there is no client delete endpoint in this phase. Consent revocation blocks access/processing while historical records and objects remain retained.

## Task 006 implemented tables (migration 0006)

`simulation_confirmations`: immutable merchant and quote references, selected product version, explicit `CONTINUE_SIMULATION` action, disclaimer version, idempotency key and request fingerprint, demo-only check, and confirmation timestamp. One confirmation per quote and per merchant/idempotency key.

`simulated_policies`: one record per quote, merchant-scoped idempotency, unique `SIM-` reference, copied product/quote snapshots, confirmation and disclaimer references, deterministic simulated status, confirmation/start/expiry timestamps, optional cancellation reason, and strict database checks that `is_real_policy=false` and `coverage_is_active=false`.

`simulated_policy_events`: append-only lifecycle event rows with policy and merchant FKs, status transition type, safe event details, demo-only check and creation time. Indexes support merchant history/status and policy event order. No real insurer, payment, checkout or policy issuance data is stored.

## Task 007 append-only controls (migration 0007)

Database triggers reject `UPDATE` and `DELETE` against `audit_logs`, `event_suppressions`, `quote_decisions`, `risk_events`, `simulation_confirmations`, and `simulated_policy_events`. Inserts remain available to the application. The runtime database role must not own these tables or have DDL/trigger-management privileges. Owners/superusers can bypass these protections. Retention and deletion workflows must account for audit references and these triggers; no personal-data purge workflow is implemented yet.
