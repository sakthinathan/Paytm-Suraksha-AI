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

`GET /health` is public and checks database connectivity. Payment events, invoice processing, offers, eligibility, pricing and policy endpoints are not implemented in Task 002.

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
