# API Specification — Phase 1

Base path: `/api/v1`. JSON over HTTPS in deployment. UUIDs are canonical strings. Authentication is intentionally absent in the local skeleton and must be added before deployment.

## `GET /health`

Returns `200` with `{"status":"ok","database":"connected"}` when database connectivity succeeds; otherwise `503` with a generic error. Does not reveal connection details.

## `POST /api/v1/merchants`

Creates a demo merchant. Request:

```json
{"display_name":"Asha Rao","phone":"9876543210","business_name":"Asha Stores","preferred_language":"en"}
```

`display_name` 1–120 chars; phone 10–15 digits with optional leading `+`; business name 1–160 chars; language defaults to `en` and is a 2–10 char language tag. Returns `201` and `{id, display_name, phone, business_name, preferred_language, status, created_at}`. Duplicate phone returns `409`.

## `GET /api/v1/merchants/{merchant_id}`

Returns the merchant DTO or `404`. In Phase 1 this route is intended for local demo only; production must scope by verified identity and not accept arbitrary IDs.

## Later contract areas

Consent grant/revoke, event simulation, invoice upload/extract/confirm, product catalogue, offer evaluation, explanation, offer acceptance, simulated policy lookup and analytics are intentionally not implemented in Phase 1. Contracts must preserve deterministic eligibility/pricing and explicit consent gates.
