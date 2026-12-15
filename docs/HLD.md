# High-Level Design

## Purpose and scope

Paytm Suraksha AI is a hackathon prototype for a merchant-authorised, moment-of-need stock/transit protection journey. It is not an official Paytm product, a live insurance distribution platform, or a real insurer integration. Phase 1 establishes the monorepo, service boundary, persistence setup, health endpoint, and merchant shell.

## System context

```mermaid
flowchart LR
  M[Merchant browser] -->|REST over HTTPS| F[React + TypeScript]
  F -->|JSON REST| API[FastAPI]
  API --> AUTH[Auth / merchant context]
  API --> DB[(PostgreSQL / Supabase)]
  API --> STORE[Supabase Storage: private invoice objects]
  API --> AI[Approved AI/OCR adapter]
  API --> INS[Mock insurer adapter]
```

External payment systems are deliberately absent. Payment events are synthetic and only available after explicit consent. Supabase Auth may provide identity; backend authorization must validate the JWT and derive merchant scope. Database access is server-authorised, with RLS recommended as defense in depth when using Supabase.

## Backend modules

FastAPI routes handle transport and validation. Independent services own auth, merchants, consent, simulated events/risk detection, invoices and extraction, product catalogue, deterministic eligibility/pricing, grounded explanations, offers, mock insurer/policy, audit logging, and analytics. AI adapters return schema-validated extraction or approved-content explanations; deterministic rules own all decisions and policy state transitions.

## Key safeguards

- No payment credentials, real payment connections, premium collection, or live policy issuance.
- Consent must be active before event processing or offer generation; revocation blocks future processing.
- Invoice output is untrusted until validated and merchant-confirmed.
- AI cannot select eligibility, calculate premium, or issue policies.
- Explain coverage, limits, exclusions, and waiting periods using approved sample product data only.
- Label all generated policies `DEMO / SIMULATED`; log key business decisions.
- Secrets and service-role keys stay on the backend.

## Deployment shape

Local development runs Vite and FastAPI separately. A later demo deployment can host static frontend and API separately, with TLS, managed PostgreSQL, private storage, server-side secrets, request logging, rate limits, and explicit demo banners. This prototype has no production security review.
