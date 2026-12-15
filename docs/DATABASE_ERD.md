# Database ERD

```mermaid
erDiagram
  MERCHANTS ||--o{ CONSENTS : grants
  MERCHANTS ||--o{ PAYMENT_EVENTS : generates
  PAYMENT_EVENTS ||--o{ RISK_EVENTS : evaluated_as
  MERCHANTS ||--o{ INVOICES : uploads
  INVOICES ||--|{ INVOICE_ITEMS : contains
  INSURANCE_PRODUCTS ||--o{ PREMIUM_RULES : priced_by
  MERCHANTS ||--o{ INSURANCE_OFFERS : receives
  RISK_EVENTS ||--o{ INSURANCE_OFFERS : triggers
  INVOICES ||--o{ INSURANCE_OFFERS : supports
  INSURANCE_PRODUCTS ||--o{ INSURANCE_OFFERS : describes
  INSURANCE_OFFERS ||--o| POLICIES : accepted_as
  MERCHANTS ||--o{ AUDIT_LOGS : acts
```

## Planned tables

Every table uses UUID primary key and UTC `created_at`; mutable records also use `updated_at`. Foreign keys are indexed. `merchants`: unique normalized phone, business name, language, active status. `consents`: merchant, purpose, version, granted/revoked timestamps and source. `payment_events`: synthetic-only event ID, amount, currency, event time and payload classification. `risk_events`: event reference, rule/version, outcome and reason codes. `invoices`: merchant, private storage key, extraction JSON, review state and confirmation time. `invoice_items`: invoice, description, quantity, unit price, tax and product category. `insurance_products`: approved sample wording, coverage cap, exclusions, waiting period and availability. `premium_rules`: product, deterministic rule version and bounded rate inputs. `insurance_offers`: merchant, product, optional risk/invoice links, eligibility result, premium, expiry and state. `policies`: unique offer, simulated reference, state and issue time. `audit_logs`: actor, action, entity, decision metadata and timestamp; avoid raw sensitive payloads.

## Constraints and access

Use checks for nonnegative amounts, valid states and positive coverage periods; unique constraints for normalized merchant phone and policy offer; cascading deletes only for owned invoice child rows, with audit retention governed separately. Server-authorised access is required for all records. On Supabase, enable RLS and policies keyed to verified `auth.uid()` ownership; privileged service-role access stays in backend only. The Phase 1 migration creates only the merchant table; other tables arrive with their respective implementation phases.
