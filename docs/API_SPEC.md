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

`GET /health` is public and checks database connectivity. Payment-event and invoice endpoints are documented below. Offers, eligibility, pricing and policy endpoints are not implemented.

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
