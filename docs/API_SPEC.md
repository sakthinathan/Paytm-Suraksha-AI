# API Specification — Task 002

Base path: `/api/v1`. JSON over HTTPS in deployment. All routes below except `GET /health` require `Authorization: Bearer <Supabase access token>`. FastAPI validates signature, issuer, `aud=authenticated`, expiry and UUID `sub`. The browser must not submit a trusted merchant ID for self-service operations.

## Identity and merchant profile

### `POST /api/v1/auth/profile`

Creates one profile for the authenticated Supabase user. Returns `201` with the merchant object. A second profile for the same user or a duplicate phone returns `409`.

```json
{
  "owner_name": "Asha Rao",
  "business_name": "Asha Stores",
  "business_type": "retail",
  "phone": "9876543210",
  "email": "asha@example.com",
  "preferred_language": "en",
  "city": "Chennai",
  "state": "Tamil Nadu"
}
```

Phone accepts 10–15 digits with optional leading `+`; email is optional and validated; preferred language defaults to `en`; city/state are optional. `auth_user_id` is taken only from the validated token.

### `GET /api/v1/merchants/me`

Returns the caller's profile or `404` if onboarding has not been completed.

### `PATCH /api/v1/merchants/me`

Updates only supplied profile fields. `id`, `auth_user_id`, and status cannot be changed. Returns the updated merchant or `404`.

### `GET /api/v1/merchants/{merchant_id}`

Backward-compatible, hidden from OpenAPI; now requires authentication and returns `404` for another merchant's ID.

## Consent

Types: `payment_event_processing`, `restocking_detection`, `invoice_processing`, `insurance_offer_notifications`. Purpose wording is supplied by the server. The caller must take an explicit action for each category.

### `POST /api/v1/consents`

Request: `{"consent_type":"invoice_processing","consent_text_version":"v1"}`. Creates a grant with server timestamp and purpose, writes an audit event, returns `201`. An already-active type returns `409`.

### `GET /api/v1/consents/me`

Returns an entry for each category with `purpose`, status (`not_granted`, `granted`, or `revoked`) and latest `current_record` (or `null`).

### `GET /api/v1/consents/history`

Returns all grant records newest first. Revoked entries keep their original grant time and include `revoked_at`; audit logs separately retain grant and revoke actions.

### `POST /api/v1/consents/{consent_id}/revoke`

Revokes the caller's active grant, writes a revoke audit event, and returns the updated record. Unknown, already-revoked or another merchant's records return `404`.

## Authentication provider

Registration (`signUp`), login (`signInWithPassword`), session persistence/refresh and logout use Supabase Auth from the frontend. Passwords never pass through the FastAPI application. Supabase email confirmation may require the user to verify their address and then sign in.

## Other endpoints

`GET /health` is public and checks database connectivity. Payment-event and invoice endpoints are documented below. Task 005 adds illustrative catalogue, eligibility and quote preview endpoints; Task 006 adds mock-only simulated policy history endpoints. Real offers, policy issuance and payment endpoints are not implemented.

## Task 003 — simulated payment events

All routes require the same authenticated bearer token. Merchant ownership is taken only from the authenticated identity. Both `payment_event_processing` and `restocking_detection` consents must be active before creating or evaluating an event. A blocked request returns 403 with `decision: CONSENT_REQUIRED`, `eligible: false`, reason codes, and required consent types. No event or opportunity is created by a blocked attempt; the attempt is audit logged. Previously stored synthetic events/results/audits remain historical records after revocation; processing stops until re-consent.

### `POST /api/v1/events/simulate`

Requires `Idempotency-Key` header (8–128 chars). Body accepts `event_type` (`supplier_payment`, `customer_payment`, `refund`, `cash_withdrawal`, `utility_payment`, `other`), positive amount up to 2 decimal places, `currency: INR`, optional `category` (`inventory_restock`, `inventory_purchase`, `other`), optional merchant reference/description, and timezone-aware `event_time`. Source is set by server to `SIMULATOR`, and merchant ID is never accepted from caller. Returns 201; identical retry returns 200; key reuse with different data returns 409.

### Event and evaluation endpoints

- `GET /api/v1/events?limit=50`: caller's events, max 100.
- `GET /api/v1/events/{event_id}`: event and latest saved evaluation.
- `POST /api/v1/events/{event_id}/evaluate`: checks consent and stores/reuses the result for active rule version.
- `GET /api/v1/risk-events?limit=50`: caller's saved evaluations.
- `GET /api/v1/risk-events/{risk_event_id}`: one caller-owned evaluation.
- `GET /api/v1/events/summary`: event/evaluation totals and consent-blocked attempt count.

Evaluation response includes `decision`, `eligible`, `reason_codes`, `suppression_reason`, `rule_version`, saved `rule_configuration`, and UTC `evaluated_at`. Decisions are `POTENTIAL_RESTOCKING`, `NOT_ELIGIBLE`, `SUPPRESSED`, and `CONSENT_REQUIRED` (the latter is a blocked API response, not a saved opportunity). A potential result is only an experimental demo signal; this phase does not calculate premiums or issue insurance offers/policies. Default configurable demo limits: ₹5,000 minimum, two potential results per rolling 24 hours, 30-minute interval and one potential per source event. These are not insurer-approved underwriting or regulatory requirements.

## Task 004 — invoice upload, extraction and review

All invoice APIs require an authenticated bearer token and derive merchant scope from its verified identity. `invoice_processing` consent is checked before upload, processing, extraction/content access, review, confirm and reject. A blocked attempt returns 403 with code `INVOICE_PROCESSING_CONSENT_REQUIRED` and creates an audit entry; no file bytes are read or processed by the handler. Revocation blocks future operations while stored private files, confirmed data and extraction/audit history remain retained. Re-consent restores access.

### Upload and history

- `POST /api/v1/invoices/upload`: multipart field `file`. Supported PDF, JPEG and PNG; configurable default 10 MB and 10 PDF pages. Actual signature, decoded content and filename extension are validated. Returns `{invoice, duplicate}` with 201; same content for the same merchant returns the existing invoice with 200. The SHA-256 is the upload idempotency key. `merchant_id` is never accepted from the client.
- `GET /api/v1/invoices?limit=50`: merchant-scoped metadata history (maximum 100).
- `GET /api/v1/invoices/{invoice_id}`: merchant-owned invoice, latest extraction/review data, and `extraction_history`; requires active invoice consent.
- `GET /api/v1/invoices/{invoice_id}/file`: authenticated proxy download, private/no-store; no storage URL is returned.

### Processing and merchant decision

- `POST /api/v1/invoices/{invoice_id}/process`: synchronous bounded extraction. UPLOADED and FAILED may process. Repeating a normal call after REVIEW_REQUIRED returns the existing extraction. Explicit reprocessing uses `?reprocess=true` plus a new `Idempotency-Key`; repeated keys do not create new versions. Confirmed/rejected invoices return 409. Safe provider failure returns 502 and status FAILED.
- `GET /api/v1/invoices/{invoice_id}/extraction`: latest structured extraction, provider/model, metadata, validation status/errors/warnings and reconciliation differences.
- `PATCH /api/v1/invoices/{invoice_id}/review`: accepts only editable `header` and `items` fields. Provider/model/confidence/status/ownership fields are forbidden. Saves a separate reviewed snapshot.
- `POST /api/v1/invoices/{invoice_id}/confirm`: confirms the saved review only if required header values and at least one complete line item are supplied and no validation errors remain. Writes confirmed values and audit record; returns 409 if incomplete.
- `POST /api/v1/invoices/{invoice_id}/reject`: optional `reason` string; marks a reviewable invoice REJECTED and preserves its extraction.

Statuses: `UPLOADED`, `PROCESSING`, `REVIEW_REQUIRED`, `CONFIRMED`, `FAILED`, `REJECTED`. Provider extraction values stay in `raw_structured_output`; merchant edits stay in `reviewed_output`/`merchant_values`; confirmed values are separately marked. Reconciliation never silently adjusts extracted numbers.

Processing is idempotent by invoice state: repeating a normal process request after it reaches REVIEW_REQUIRED returns the existing extraction. To explicitly reprocess a REVIEW_REQUIRED invoice, call `POST /process?reprocess=true` with a new `Idempotency-Key` (8–128 characters); repeating the same key returns the existing result. Reprocessing preserves earlier extraction versions, which are available in `extraction_history` and the invoice detail response.

## Task 005 — illustrative insurance catalogue and quote preview

All routes below require a verified bearer token and derive merchant scope from the authenticated identity. Product data is available only inside the authenticated app. Invoice-based eligibility, quote creation and quote snapshot reads require active `invoice_processing` and `insurance_offer_notifications` consents. Any request that reads a restocking event additionally requires `payment_event_processing` and `restocking_detection`. Missing/revoked consent returns 403 and is audited. Cross-merchant invoices, events and quotes return 404 and are audited. Product terms and amounts/rates are DEMO / ILLUSTRATIVE; no endpoint sells insurance, accepts payment, starts checkout or issues a policy.

### Catalogue and restocking signals

- `GET /api/v1/insurance/products`: active, in-date product version list from the seeded database catalogue. Authenticated; catalogue access is audited.
- `GET /api/v1/insurance/products/{product_id}`: catalogue detail, including coverage, covered demo risks, exclusions, limits, deductible, effective dates and configured demo assumptions.
- `GET /api/v1/insurance/signals`: up to 50 merchant-owned potential restocking signals from qualifying simulated supplier payments. Requires both event consents.

Seeded products are Merchant Stock Protection and Goods-in-Transit Protection, both explicitly marked illustrative. Stock's sample limits are ₹1,000–₹500,000 with a ₹1,000 deductible; transit's are ₹5,000–₹250,000 with a ₹1,500 deductible. Transit requires a qualifying restocking signal. These details are fictional sample content, not insurer-approved wording or availability.

### Eligibility evaluation

`POST /api/v1/insurance/eligibility/evaluate` requires an `Idempotency-Key` header (8–128 characters) plus invoice and insurance consents. Include event consents when `risk_event_id` is supplied.

```json
{
  "product_id": "<catalogue product UUID>",
  "invoice_id": "<merchant-owned invoice UUID>",
  "sum_insured": "10000.00",
  "risk_event_id": null
}
```

Only confirmed invoices are evaluated. Rules check active merchant/product/effective version, required invoice values, supported INR currency and category, invoice age, positive invoice total, configured sum-insured bounds and invoice-total ceiling. Goods-in-transit requires a qualifying merchant-owned potential restocking signal. Missing required values are never defaulted. Responses contain a `status` (`ELIGIBLE`, `NOT_ELIGIBLE`, `NEEDS_REVIEW`), structured reason codes/messages, product/invoice version, rule/calculation version, requested amount, and a premium breakdown only when eligible. `NEEDS_REVIEW` is not eligible and has no premium. Repeated key with same inputs returns the saved result; changed inputs return 409.

### Quote previews

- `POST /api/v1/insurance/quotes/preview`: same JSON body and consent requirements as eligibility, with required `Idempotency-Key`. Creates a saved snapshot with 201. Repeated identical key/inputs returns the same preview; changed inputs returns 409. Ineligible and `NEEDS_REVIEW` previews retain reasons but have no premium.
- `GET /api/v1/insurance/quotes?limit=50`: merchant quote history; limit 1–100; requires invoice/insurance consents because snapshots include confirmed invoice facts.
- `GET /api/v1/insurance/quotes/{quote_id}`: one merchant-owned snapshot under the same consent gate.
- `POST /api/v1/insurance/quotes/{quote_id}/save`: mark an active preview `SAVED`.
- `POST /api/v1/insurance/quotes/{quote_id}/dismiss`: mark an active preview `DISMISSED`; dismissed previews cannot be reactivated.

Snapshots keep product terms/version, confirmed invoice/extraction version, optional risk-event ID, eligibility/reasons, premium breakdown, rule/calculation versions, status and timestamps. The illustrative preview expires after seven days. Pricing is deterministic Decimal math with configured basis-point rates, category adjustments, round-half-up to paise, minimum/maximum and only explicitly configured taxes; the seeded products configure no taxes. Rates are not real insurance rates or a binding offer. No coverage activates and no money is collected.

## Task 006 simulated policy lifecycle

All routes below require an authenticated merchant and the existing active `invoice_processing` and `insurance_offer_notifications` consents. Event-linked quotes also require `payment_event_processing` and `restocking_detection`. Ownership is resolved from the authenticated identity; no merchant ID is accepted from clients. Responses include `simulation: true`, `is_real_policy: false`, and `coverage_is_active: false`; individual records include a simulated `policy_status`.

- `POST /api/v1/simulations/policies`: requires `Idempotency-Key` (8–128 characters) and body `{ "quote_id": "...", "explicit_confirmation": true, "disclaimer_version": "simulation-disclaimer-v1" }`. Only a saved, eligible, unexpired, integrity-checked merchant quote is accepted. Duplicate identical requests return their existing simulated record; conflicting key reuse or another simulation for the quote returns 409.
- `GET /api/v1/simulations/policies?limit=50`: returns an envelope with simulation-only flags and merchant policy history; limit 1–100. Each record includes lifecycle events and the immutable quote/product snapshots.
- `GET /api/v1/simulations/policies/{policy_id}`: read an owned simulated record and its event trail.
- `GET /api/v1/simulations/policies/{policy_id}/events`: read an owned simulated record's append-only event history.
- `POST /api/v1/simulations/policies/{policy_id}/cancel`: body `{ "reason": "..." }` (3–240 characters); requires a confirmation in the frontend and transitions only a currently simulated active record.

Successful state sequence: `SIMULATION_REQUESTED → SIMULATED_POLICY_CREATED → SIMULATED_POLICY_ACTIVE`. An adapter error records `SIMULATION_FAILED`; the 30-day simulation interval may transition an active record to `SIMULATED_POLICY_EXPIRED`; an eligible active record may transition to `SIMULATED_POLICY_CANCELLED`. Invalid state changes, expired/dismissed/unsaved/ineligible quotes and conflicting idempotency return 409. Cross-merchant quote or policy access returns 404. All statuses are simulated data; none means actual insurance, policy issuance or active coverage. The mock adapter is local and deterministic. No payment, checkout, premium collection or real `/policies/issue` route exists.
# Operational endpoints and request controls

- `GET /health/live` reports process liveness without querying the database.
- `GET /health/ready` and backward-compatible `GET /health` return 503 if the configured database cannot answer a readiness query.
- `GET /internal/metrics` is hidden with 404 by default. When `METRICS_ENABLED=true`, it requires `Authorization: Bearer <METRICS_BEARER_TOKEN>` (minimum 32 characters) and returns low-cardinality Prometheus text. Keep the endpoint on a private network; responses disable caching.
- API requests receive a UUID `X-Request-ID` response header. A caller-supplied ID is accepted only when it parses as a UUID; otherwise a new UUID is generated. JSON logs exclude request bodies, query strings and authorization headers.
- API paths use configurable per-process rate limits: `API_RATE_LIMIT_PER_MINUTE` (default 120) and `AUTH_RATE_LIMIT_PER_MINUTE` (default 12 for profile creation), over `RATE_LIMIT_WINDOW_SECONDS` (default 60). A limited request returns 429 and `Retry-After`. These in-memory counters are not shared across workers; public deployments must add trusted ingress throttling.



### AI Service Endpoints (Task 010)
- `GET /api/v1/ai/status` — Authenticated AI readiness check (`mode`, `provider`, `model`, `available`, `status_label`, `is_simulated`, `last_success_at`, `last_error_at`, `last_error`). Never exposes API keys.
- `POST /api/v1/ai/restocking-analysis` — Authenticated, consent-gated (`payment_event_processing`, `restocking_detection`), merchant-scoped AI pattern analysis for an evaluated `payment_event_id` (and optional confirmed `invoice_id`). Returns `503` if real AI is unavailable.
- `POST /api/v1/ai/protection-explanation` — Authenticated, consent-gated (`invoice_processing`, `insurance_offer_notifications`), merchant-scoped AI explanation for a `quote_id` strictly grounded in deterministic eligibility and quote snapshots. Returns `503` if real AI is unavailable.
- `POST /api/v1/ai/merchant-assistant` — `MERCHANT`-role-gated, consent-checked conversational assistant grounded strictly in the authenticated merchant's records and approved demo catalogue.
- `POST /api/v1/ai/consumer-assistant` — `CONSUMER`-role-gated educational assistant grounded in approved terminology and Phase 2 scope limits.

### Role, Consumer & Admin Portal Endpoints
- `GET /api/v1/auth/me` — Returns `{ user_id, email, role, has_merchant_profile, has_consumer_profile }`.
- `POST /api/v1/auth/role` — Assigns `MERCHANT` or `CONSUMER` role (`ADMIN` is rejected with `403`).
- `GET/POST/PATCH /api/v1/consumer/profile`, `GET/POST /api/v1/consumer/consents`, `POST /api/v1/consumer/consents/{id}/revoke`, `GET /api/v1/consumer/catalogue`, `GET /api/v1/consumer/history` — `CONSUMER`-role-gated Phase 2 portal endpoints.
- `GET /api/v1/admin/{overview,merchants,consumers,ai-monitoring,invoices,catalogue,quotes,audit-logs,settings}` and `POST /api/v1/admin/ai-summary` — `ADMIN`-role-gated operational telemetry without exposing raw invoice contents or secrets.
