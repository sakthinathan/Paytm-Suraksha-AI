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
